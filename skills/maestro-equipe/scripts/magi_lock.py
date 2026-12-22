"""Git transaction frontend and independent lock-owning supervisor."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

from magi_estado import LockOcupado, adquirir_lock, escrever_atomico, resolver_raiz

_SCRIPT = Path(__file__).resolve()


def _git_leitura(raiz, *args):
    return subprocess.run(["git", *args], cwd=raiz, capture_output=True, timeout=10, check=True).stdout


def _head_git(raiz):
    try:
        return _git_leitura(raiz, "rev-parse", "--verify", "HEAD").decode("ascii").strip()
    except subprocess.CalledProcessError:
        # Distinguish an unborn branch from cwd outside a repository.
        _git_leitura(raiz, "rev-parse", "--git-dir")
        return ""


def index_git(raiz) -> str:
    caminho = Path(os.fsdecode(_git_leitura(raiz, "rev-parse", "--git-path", "index").rstrip(b"\r\n")))
    try:
        conteudo = (Path(raiz) / caminho).read_bytes()
    except FileNotFoundError:
        return "ausente"
    return hashlib.sha256(conteudo).hexdigest()


def _caminho_git(raiz, caminho):
    raiz = Path(raiz).resolve()
    relativo = Path(caminho)
    if (relativo.is_absolute() or relativo.drive or ".." in relativo.parts
            or caminho.startswith(":") or not relativo.parts or relativo.parts[0].casefold() == ".git"):
        raise ValueError(f"Caminho Git fora do escopo: {caminho}")
    alvo = raiz / relativo
    if alvo.is_dir() or alvo.parent.resolve() != alvo.parent:
        raise ValueError(f"Caminho Git deve identificar um arquivo sem alias de diretório: {caminho}")
    return os.path.normcase(relativo.as_posix())


def _validar_commit(argumentos):
    argumentos = iter(argumentos)
    for arg in argumentos:
        if arg in ("-m", "--message", "-F", "--file"):
            if next(argumentos, None) is None:
                raise ValueError(f"Opção sem valor: {arg}")
        elif not (arg.startswith(("--message=", "--file=")) or arg in ("-q", "--quiet")):
            raise ValueError(f"Opção de commit fora do contrato: {arg}")


def _validar_push(argumentos):
    # Git accepts abbreviated long options and combined short options.
    longas = {
        "--all", "--branches", "--tags", "--follow-tags", "--atomic", "--porcelain",
        "--dry-run", "--quiet", "--verbose", "--progress", "--no-progress",
        "--set-upstream", "--verify", "--signed", "--no-signed",
        "--signed=true", "--signed=false", "--signed=if-asked",
    }
    opcoes = True
    remoto = None
    for arg in argumentos:
        if opcoes and arg == "--":
            opcoes = False
        elif arg.startswith(("+", ":")):
            raise ValueError(f"Refspec de push fora do contrato: {arg}")
        elif arg.startswith("-"):
            if not opcoes or (arg not in longas and not (arg[1:] and set(arg[1:]) <= set("nquv46"))):
                raise ValueError(f"Opção de push fora do contrato: {arg}")
        elif remoto is None:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", arg):
                raise ValueError("git push exige um nome simples de remoto.")
            remoto = arg
    if remoto is None:
        raise ValueError("git push exige um remoto explícito.")


def _worktrees_git(raiz):
    try:
        saida = _git_leitura(raiz, "worktree", "list", "--porcelain", "-z")
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(
            "Não foi possível listar as worktrees do repositório para validar -C."
        ) from exc
    worktrees = set()
    for item in saida.split(b"\0"):
        if item.startswith(b"worktree "):
            caminho = Path(os.fsdecode(item[9:]))
            if caminho.is_dir():
                worktrees.add(caminho.resolve())
    return worktrees


def _subcomando_sintatico(comando):
    if len(comando) >= 4 and comando[0] == "git" and comando[1] == "-C":
        return comando[3], comando[4:]
    if len(comando) >= 2 and comando[0] == "git":
        return comando[1], comando[2:]
    return None, []


def _analisar_comando_git(raiz, comando):
    if len(comando) < 2 or comando[0] != "git":
        raise ValueError("A transação aceita somente comandos git explícitos.")
    if comando[1] == "-C":
        if len(comando) < 4 or not comando[2] or comando[2].startswith("-"):
            raise ValueError(
                "git -C exige <caminho> e <subcomando>; aceita apenas um único -C <caminho> "
                "logo após git, apontando para a raiz do projeto ou uma worktree registrada."
            )
        caminho_c, subcomando, argumentos = comando[2], comando[3], comando[4:]
        if subcomando.startswith("-"):
            raise ValueError(
                f"Opção global Git fora do contrato: {subcomando}. Aceita apenas um único "
                "-C <caminho> logo após git, apontando para a raiz do projeto ou uma worktree registrada."
            )
        p = Path(caminho_c)
        alvo = p if p.is_absolute() else Path(raiz) / p
        try:
            alvo = alvo.resolve(strict=True)
        except OSError as exc:
            raise ValueError(
                f"Caminho de -C inválido ({caminho_c}); aceita apenas a raiz do projeto "
                "ou uma worktree registrada neste repositório."
            ) from exc
        if alvo not in _worktrees_git(raiz):
            raise ValueError(
                f"Caminho de -C fora das worktrees registradas ({caminho_c}); aceita apenas "
                "a raiz do projeto ou uma worktree registrada neste repositório."
            )
        try:
            topo_alvo = Path(
                os.fsdecode(_git_leitura(alvo, "rev-parse", "--show-toplevel").rstrip(b"\r\n"))
            ).resolve()
            comum_raiz = Path(
                os.fsdecode(_git_leitura(raiz, "rev-parse", "--git-common-dir").rstrip(b"\r\n"))
            )
            comum_alvo = Path(
                os.fsdecode(_git_leitura(alvo, "rev-parse", "--git-common-dir").rstrip(b"\r\n"))
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError(
                f"Caminho de -C não é uma worktree Git válida ({caminho_c}); aceita apenas "
                "a raiz do projeto ou uma worktree registrada neste repositório."
            ) from exc
        comum_raiz = (comum_raiz if comum_raiz.is_absolute() else Path(raiz) / comum_raiz).resolve()
        comum_alvo = (comum_alvo if comum_alvo.is_absolute() else alvo / comum_alvo).resolve()
        if topo_alvo != alvo or comum_alvo != comum_raiz:
            raise ValueError(
                f"Caminho de -C não pertence ao mesmo repositório ({caminho_c}); aceita apenas "
                "a raiz do projeto ou uma worktree registrada neste repositório."
            )
        return alvo, subcomando, argumentos
    if comando[1].startswith("-"):
        raise ValueError(
            f"Opção global Git fora do contrato: {comando[1]}. Aceita apenas um único "
            "-C <caminho> logo após git, apontando para a raiz do projeto ou uma worktree registrada."
        )
    return Path(raiz).resolve(), comando[1], comando[2:]


def mensagem_commit_utf8(comandos, mensagem_hex):
    """Validate the ASCII transport used for literal commit messages."""
    if mensagem_hex is None:
        return None
    if len(comandos) != 1:
        raise ValueError("--mensagem-utf8 é exclusiva de um commit sem -m ou -F.")
    subcomando, argumentos = _subcomando_sintatico(comandos[0])
    if subcomando != "commit" or not set(argumentos) <= {"-q", "--quiet"}:
        raise ValueError("--mensagem-utf8 é exclusiva de um commit sem -m ou -F.")
    try:
        if not re.fullmatch(r"(?:[0-9a-fA-F]{2})+", mensagem_hex):
            raise ValueError
        dados = bytes.fromhex(mensagem_hex)
        if b"\x00" in dados or not dados.decode("utf-8").strip():
            raise ValueError
    except ValueError as exc:
        raise ValueError("--mensagem-utf8 exige uma mensagem não vazia em UTF-8 hexadecimal.") from exc
    return dados


def _alvo_e_escopo(raiz, comandos, caminhos):
    alvo_comum = None
    escopo = None
    for comando in comandos:
        alvo, subcomando, argumentos = _analisar_comando_git(raiz, comando)
        if alvo_comum is None:
            alvo_comum = alvo
            escopo = {_caminho_git(alvo_comum, caminho) for caminho in caminhos}
        elif alvo != alvo_comum:
            raise ValueError("Transação Git não pode misturar pastas -C diferentes.")
        if subcomando == "commit":
            _validar_commit(argumentos)
        elif subcomando in ("add", "restore", "stash"):
            if "--" not in argumentos:
                raise ValueError(f"git {subcomando} exige caminhos após --.")
            separador = argumentos.index("--")
            opcoes, alvos = argumentos[:separador], argumentos[separador + 1:]
            if subcomando == "stash":
                permitidas = opcoes == ["push"]
            elif subcomando == "restore":
                permitidas = all(opcao in ("--staged", "--worktree", "--source=HEAD") for opcao in opcoes)
            else:
                permitidas = not opcoes
            if not permitidas or not alvos or not {_caminho_git(alvo_comum, a) for a in alvos} <= escopo:
                raise ValueError(f"git {subcomando} fora do escopo declarado.")
        elif subcomando == "push":
            _validar_push(argumentos)
        else:
            raise ValueError(f"Subcomando Git fora do contrato: {subcomando}")
    return alvo_comum or Path(raiz).resolve(), set() if escopo is None else escopo


def _validar_git(raiz, comandos, caminhos):
    _, escopo = _alvo_e_escopo(raiz, comandos, caminhos)
    return escopo


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class _IOCounters(ctypes.Structure):
        _fields_ = [(nome, ctypes.c_ulonglong) for nome in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
        )]


    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]


    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits), ("IoInfo", _IOCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]


    class _Accounting(ctypes.Structure):
        _fields_ = [
            ("TotalUserTime", ctypes.c_longlong), ("TotalKernelTime", ctypes.c_longlong),
            ("ThisPeriodTotalUserTime", ctypes.c_longlong), ("ThisPeriodTotalKernelTime", ctypes.c_longlong),
            ("TotalPageFaultCount", wintypes.DWORD), ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD), ("TotalTerminatedProcesses", wintypes.DWORD),
        ]


    class _JobWindows:
        """An anonymous, non-inherited job handle owned by the supervisor only."""

        def __enter__(self):
            self.api = ctypes.WinDLL("kernel32", use_last_error=True)
            assinaturas = {
                "CreateJobObjectW": ((ctypes.c_void_p, wintypes.LPCWSTR), wintypes.HANDLE),
                "SetInformationJobObject": ((wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD), wintypes.BOOL),
                "QueryInformationJobObject": ((wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                              ctypes.c_void_p), wintypes.BOOL),
                "OpenProcess": ((wintypes.DWORD, wintypes.BOOL, wintypes.DWORD), wintypes.HANDLE),
                "AssignProcessToJobObject": ((wintypes.HANDLE, wintypes.HANDLE), wintypes.BOOL),
                "CloseHandle": ((wintypes.HANDLE,), wintypes.BOOL),
            }
            for nome, (args, retorno) in assinaturas.items():
                funcao = getattr(self.api, nome)
                funcao.argtypes, funcao.restype = args, retorno
            self.handle = self.api.CreateJobObjectW(None, None)
            if not self.handle:
                raise ctypes.WinError(ctypes.get_last_error())
            limites = _ExtendedLimits()
            limites.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(limites), ctypes.sizeof(limites)):
                erro = ctypes.WinError(ctypes.get_last_error())
                self.api.CloseHandle(self.handle)
                raise erro
            return self

        def __exit__(self, *exc):
            self.api.CloseHandle(self.handle)

        def anexar(self, pid):
            processo = self.api.OpenProcess(0x0001 | 0x0100, False, pid)  # TERMINATE | SET_QUOTA
            if not processo:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                if not self.api.AssignProcessToJobObject(self.handle, processo):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                self.api.CloseHandle(processo)

        def aguardar(self):
            dados = _Accounting()
            while True:
                if not self.api.QueryInformationJobObject(self.handle, 1, ctypes.byref(dados),
                                                           ctypes.sizeof(dados), None):
                    raise ctypes.WinError(ctypes.get_last_error())
                if not dados.ActiveProcesses:
                    return
                time.sleep(0.05)


def _executar_arvore(raiz, comando, env=None):
    if os.name == "nt":
        with _JobWindows() as job:
            # The bootstrap cannot start Git until assigned to the job. EOF means abort.
            with subprocess.Popen([sys.executable, str(_SCRIPT), "_child"], cwd=raiz,
                                  env=env, stdin=subprocess.PIPE) as filho:
                try:
                    job.anexar(filho.pid)
                except OSError:
                    filho.stdin.close()
                    raise
                filho.stdin.write(json.dumps(comando).encode("utf-8"))
                filho.stdin.close()
                codigo = filho.wait()
            job.aguardar()
            return codigo
    with subprocess.Popen(comando, cwd=raiz, env=env, stdin=subprocess.DEVNULL, start_new_session=True) as filho:
        codigo = filho.wait()
        while True:
            try:
                os.killpg(filho.pid, 0)
            except ProcessLookupError:
                return codigo
            time.sleep(0.05)


def _executar_protegido(raiz, comandos, dono, timeout, *, git=None):
    pendente = Path(raiz) / ".maestri" / "quadro" / "git-transacao.json"
    mensagem = mensagem_commit_utf8(comandos, git.get("mensagem_utf8") if git is not None else None)
    with adquirir_lock(raiz, "git", dono=dono, timeout=timeout):
        if pendente.exists():
            raise ValueError("ERRO: transação Git interrompida; reconcilie os processos e o índice antes de liberar.")
        if git is not None:
            alvo, escopo = _alvo_e_escopo(raiz, comandos, git["caminhos"])
            esperados = git["head"], git["index"]
            if (_head_git(alvo), index_git(alvo)) != esperados:
                raise ValueError("ERRO: HEAD ou índice mudou antes da transação Git.")
            ambiente = {**os.environ, "GIT_LITERAL_PATHSPECS": "1"}
        else:
            alvo, escopo, ambiente = raiz, set(), None
        # A surviving marker prevents new writers after abnormal supervisor death,
        # even while Windows is still terminating job processes asynchronously.
        escrever_atomico(pendente, json.dumps({"dono": dono, "pid": os.getpid()}) + "\n")
        for comando in comandos:
            if git is not None:
                subcomando, _ = _subcomando_sintatico(comando)
                if subcomando == "commit":
                    nomes = _git_leitura(alvo, "diff", "--cached", "--no-renames", "--name-only", "-z").split(b"\0")
                    if not {_caminho_git(alvo, os.fsdecode(p)) for p in nomes if p} <= escopo:
                        pendente.unlink()
                        raise ValueError("ERRO: o índice contém caminhos fora do escopo declarado.")
            if mensagem is None:
                codigo = _executar_arvore(raiz, comando, ambiente)
            else:
                with tempfile.TemporaryDirectory(prefix="git-mensagem-", dir=pendente.parent) as pasta:
                    arquivo = Path(pasta) / "mensagem.txt"
                    arquivo.write_bytes(mensagem)
                    codigo = _executar_arvore(raiz, [*comando, "--cleanup=verbatim", "--file", str(arquivo)], ambiente)
            if codigo:
                pendente.unlink()
                return codigo
        pendente.unlink()
        return 0


def _supervisor(raiz, comandos, dono, timeout, *, git=None):
    comando = [sys.executable, str(_SCRIPT), "_supervisor"]
    dados = json.dumps({"raiz": str(raiz), "comandos": comandos, "dono": dono,
                        "timeout": timeout, "git": git}).encode("utf-8")
    opcoes = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
              else {"start_new_session": True})
    return subprocess.run(comando, cwd=raiz, input=dados, **opcoes).returncode


def executar_git(raiz, comandos, *, dono, head=None, index=None, caminhos=(), timeout=15, mensagem_utf8=None) -> int:
    raiz = resolver_raiz(raiz)
    comandos = [list(comando) for comando in comandos]
    caminhos = list(caminhos)
    if not comandos:
        raise ValueError("A transação Git está vazia.")
    alvo, _ = _alvo_e_escopo(raiz, comandos, caminhos)
    mensagem_commit_utf8(comandos, mensagem_utf8)
    git = {"head": _head_git(alvo) if head is None else head,
           "index": index_git(alvo) if index is None else index, "caminhos": caminhos,
           "mensagem_utf8": mensagem_utf8}
    return _supervisor(raiz, comandos, dono, timeout, git=git)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["_child"]:
        texto = sys.stdin.buffer.read()
        if not texto:
            return 2
        return subprocess.call(json.loads(texto), stdin=subprocess.DEVNULL)
    try:
        if argv == ["_supervisor"]:
            dados = json.load(sys.stdin)
            if dados["git"] is None:
                raise ValueError("ERRO: supervisor CLI exige um contrato Git.")
            return _executar_protegido(**dados)
        parser = argparse.ArgumentParser(description="Executa uma transação Git sob lock do MAGI.")
        parser.add_argument("--raiz")
        sub = parser.add_subparsers(dest="acao", required=True)
        run = sub.add_parser("run")
        run.add_argument("--recurso", choices=["git"], required=True)
        run.add_argument("--dono", required=True)
        run.add_argument("--head")
        run.add_argument("--index")
        run.add_argument("--caminho", action="append", default=[])
        run.add_argument("--mensagem-utf8", help="mensagem de commit em UTF-8 hexadecimal")
        run.add_argument("comando", nargs=argparse.REMAINDER)
        args = parser.parse_args(argv)
        comando = args.comando[1:] if args.comando[:1] == ["--"] else args.comando
        return executar_git(resolver_raiz(args.raiz), [comando], dono=args.dono,
                            head=args.head, index=args.index, caminhos=args.caminho,
                            mensagem_utf8=args.mensagem_utf8)
    except LockOcupado as exc:
        print(exc, file=sys.stderr)
        return 3
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

