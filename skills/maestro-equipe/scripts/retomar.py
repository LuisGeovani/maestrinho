"""Retoma o contexto compartilhado do Maestro em uma saída limitada."""
import ctypes
import os
import re
import signal
import subprocess
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path

# Uma consulta manual não deve criar arquivos no projeto.
if __name__ == "__main__":
    sys.dont_write_bytecode = True

from magi_estado import (
    LockOcupado, ler_cursor, ler_diario, listar_locks, marca_diario, marcar_cursor,
    resolver_raiz,
)


def diagnosticar_equipe(raiz):
    import inventario
    return inventario.diagnosticar_equipe(raiz)


def rodar(args, timeout=30, *, cwd=None):
    import inventario
    return inventario.rodar(args, timeout=timeout, cwd=cwd)


_ORIGINAL_SUBPROCESS_RUN = subprocess.run
_ORIGINAL_DIAGNOSTICAR_EQUIPE = diagnosticar_equipe
_ORIGINAL_RODAR = rodar

TTL_ROSTER = 60
VERSAO_DIAGNOSTICO_EQUIPE = 1
LIMITE_BACKLOG = 2000
SEC_PENDENCIAS = ".maestri/quadro/pendencias.md"


def _stat(caminho):
    try:
        info = caminho.stat()
    except FileNotFoundError:
        return None
    return [info.st_mtime_ns, info.st_size, info.st_ino]


def _marca_git(raiz):
    git = raiz / ".git"
    try:
        if git.is_file():
            git = git.parent / git.read_text(encoding="utf-8").strip().removeprefix("gitdir: ")
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        comum = git / "commondir"
        refs = git / comum.read_text(encoding="utf-8").strip() if comum.is_file() else git
    except (OSError, UnicodeError):
        return None
    ref = head.removeprefix("ref: ")
    return [head, _stat(refs / ref) if head.startswith("ref: ") else None,
            _stat(refs / "packed-refs")]


def _resolver_raiz(raiz_arg, delta):
    if delta and raiz_arg is None and not any(
        os.environ.get(nome) for nome in ("MAESTRO_PROJETO", "GIT_DIR", "GIT_WORK_TREE",
                                          "GIT_CEILING_DIRECTORIES")
    ):
        cwd = Path.cwd()
        casa = Path.home()
        papeis = casa / ".maestri"
        try:
            partes = cwd.relative_to(papeis).parts
            if partes and partes[0].casefold().startswith("maestro-"):
                return resolver_raiz(cwd)
        except ValueError:
            pass
        ancestrais = (cwd, *cwd.parents)
        # O caminho comum evita rev-parse no turno, inclusive em workspaces sem Git.
        for pasta in ancestrais:
            if (pasta / ".git").exists():
                return pasta
        return next((p for p in ancestrais if p != casa and (p / ".maestri").is_dir()), cwd)
    return resolver_raiz(raiz_arg)


def _texto(valor, limite):
    limpo = " ".join(str(valor).split())
    limpo = "".join(c for c in limpo if c.isprintable())
    return limpo if len(limpo) <= limite else limpo[:limite - 1] + "…"


def _secao(titulo, linhas, limite):
    texto = titulo + "\n"
    for linha in linhas:
        if len(texto) + len(linha) + 3 > limite:
            return texto + "…\n"
        texto += linha + "\n"
    return texto


def _linha_evento(evento):
    campos = [("tipo", 18), ("por", 16), ("rodada", 24), ("tarefa", 22), ("terminal", 16)]
    detalhes = " ".join(_texto(evento[campo], limite) for campo, limite in campos if evento.get(campo))
    ref = evento.get("ref", "")
    caminho = ref if isinstance(ref, str) and re.fullmatch(r"\.maestri/[\w./-]+", ref) else ""
    return _texto(f"#{evento['seq']} {detalhes} {caminho}", 130)


def _rodadas_abertas(eventos):
    abertas = {}
    for evento in eventos:
        rodada, tentativa = evento.get("rodada"), evento.get("tentativa")
        if not rodada or not tentativa:
            continue
        chave = rodada, tentativa
        tipo = evento.get("tipo")
        tarefa = evento.get("tarefa"), evento.get("terminal")
        if tipo == "despacho":
            abertas.setdefault(chave, set()).add(tarefa)
        elif tipo == "FIM" or (tipo == "retorno" and tarefa == (None, None)):
            abertas.pop(chave, None)
        elif tipo == "retorno" and chave in abertas:
            abertas[chave].discard(tarefa)
            if not abertas[chave]:
                del abertas[chave]
    return [_texto(f"{rodada} ({tentativa}): {len(tarefas)} pendente(s)", 100)
            for (rodada, tentativa), tarefas in abertas.items()]


def _pendencias(caminho):
    try:
        texto = caminho.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return f"{SEC_PENDENCIAS} ausente"
    secoes = len(re.findall(r"(?m)^#{1,6}\s+", texto))
    itens = len(re.findall(r"(?m)^\s*[-*+]\s+\[ \]", texto))
    return f"{SEC_PENDENCIAS} ({secoes} seções, {itens} caixas abertas)"


def _diario(eventos, cursor, limite):
    confirmacao = cursor.get("confirmado", 0)
    novos = [evento for evento in eventos if evento["seq"] > confirmacao]
    frio = not cursor.get("seq")
    checkpoint = not frio and novos and (
        len(novos) > LIMITE_BACKLOG or novos[0]["seq"] > confirmacao + 1
    )
    fila = novos[-8:] if frio or checkpoint else novos
    titulo = f"DIARIO (+{len(novos)}):"
    if checkpoint:
        titulo += " checkpoint"
    linhas = titulo + "\n"
    seq = cursor.get("seq", 0)
    for evento in fila:
        linha = _linha_evento(evento) + "\n"
        if len(linhas) + len(linha) + 2 > limite:
            return linhas + "…\n", seq
        linhas += linha
        seq = max(seq, evento["seq"])
    return linhas, seq


def _iniciar_job_nt(proc):
    if os.name != "nt":
        return None
    try:
        kernel = ctypes.windll.kernel32
        job = kernel.CreateJobObjectW(None, None)
        if not job:
            return None
        if not kernel.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(int(proc._handle))):
            kernel.CloseHandle(ctypes.c_void_p(job))
            return None
        return job
    except Exception:
        return None


def _matar_arvore(proc, job=None):
    if os.name == "nt":
        if job:
            with suppress(Exception):
                ctypes.windll.kernel32.TerminateJobObject(ctypes.c_void_p(job), 1)
        else:
            with suppress(OSError, subprocess.TimeoutExpired):
                _ORIGINAL_SUBPROCESS_RUN(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL, timeout=5,
                )
    else:
        with suppress(ProcessLookupError, OSError):
            os.killpg(proc.pid, signal.SIGKILL)
    with suppress(OSError):
        proc.kill()
    with suppress(OSError, subprocess.TimeoutExpired):
        proc.communicate(timeout=0.3)


def _executar_subprocesso(args, timeout, *, cwd=None):
    if timeout <= 0:
        return None, "timed out"
    if rodar is not _ORIGINAL_RODAR:
        ok, res = _com_prazo(lambda: rodar(args, timeout=timeout, cwd=cwd), timeout)
        return res if ok else (None, "timed out")
    if subprocess.run is not _ORIGINAL_SUBPROCESS_RUN:
        return rodar(args, timeout=timeout, cwd=cwd)
    kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
          "stdin": subprocess.DEVNULL, "cwd": cwd}
    if os.name != "nt":
        kw["start_new_session"] = True
    try:
        proc = subprocess.Popen(args, **kw)
    except OSError as exc:
        return None, str(exc)
    job = _iniciar_job_nt(proc)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _matar_arvore(proc, job)
        return None, "timed out"
    finally:
        if job:
            with suppress(Exception):
                ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(job))
    saida = out.decode("utf-8", "replace")
    erro = err.decode("utf-8", "replace")
    return (saida, erro) if proc.returncode == 0 else (None, erro or saida)


def _diagnosticar_com_prazo(raiz, limite):
    import inventario
    esperados = inventario.nomes_da_equipe(raiz)
    try:
        exe = inventario.maestri_exe()
    except FileNotFoundError:
        return True, (None, [], sorted(esperados), ["maestri indisponível."], "Verifique PATH e MAESTRI_CLI.")
    saida, erro = _executar_subprocesso([exe, "list"], limite, cwd=raiz)
    if saida is None and erro == "timed out":
        return False, None
    try:
        topo = inventario.parsear_listagem(saida or "")
    except ValueError:
        topo = None
    if topo is None or not topo.you_nome:
        return True, (
            None, [], sorted(esperados),
            ["maestri list falhou ou retornou uma listagem sem identidade."],
            "Execute maestri list em um terminal do Maestri.",
        )
    diretos = sorted(topo.conexoes_diretas)
    esperados = (esperados | topo.produtores) - topo.maestros - {topo.you_nome}
    if not topo.you_eh_maestro:
        aviso = "Este terminal não está marcado como Maestro no Maestri. Se deveria ser Maestro, marque-o no canvas."
        return True, (topo.you_nome, diretos, sorted(esperados), [aviso], "")
    if topo.zero_cordas_you and not topo.remotos_excluidos:
        return True, (
            topo.you_nome, diretos, sorted(esperados), ["Maestro com zero cordas."],
            "Ligue um terminal pelo botão Connect na tela do Maestri.",
        )
    faltam = sorted(esperados - topo.conexoes_diretas)
    diagnosticos = [f"FALTA conexão direta: {nome}" for nome in faltam]
    acao = "Execute montar_magi.py --mostrar a partir de um Maestro conectado." if faltam else ""
    return True, (topo.you_nome, diretos, sorted(esperados), diagnosticos, acao)


def _com_prazo(fn, limite):
    if limite is None:
        return True, fn()
    if limite < 0.15:
        return False, None
    resultado, erro = [], []

    def correr():
        try:
            resultado.append(fn())
        except Exception as exc:
            erro.append(exc)

    t = threading.Thread(target=correr, daemon=True)
    t.start()
    t.join(timeout=limite)
    if t.is_alive():
        return False, None
    if erro:
        raise erro[0]
    return True, resultado[0]


def retomar(raiz, terminal, sessao, *, delta, orcamento_s=None):
    prazo = (time.monotonic() + orcamento_s) if orcamento_s is not None else None

    def restante_s(teto=3.0):
        return teto if prazo is None else max(0.0, min(teto, prazo - time.monotonic()))

    quadro = raiz / ".maestri" / "quadro"
    cursor = ler_cursor(raiz, terminal, sessao)
    anterior = cursor.get("equipe_sig")
    anterior = anterior if isinstance(anterior, dict) else {}
    agora = time.time()
    ts = cursor.get("roster_cache_ts") or 0
    marca_equipe = _stat(raiz / ".maestri" / "equipe.md")
    usar_roster = (delta and anterior.get("versao_diagnostico") == VERSAO_DIAGNOSTICO_EQUIPE
                   and "roster" in anterior and anterior.get("arquivo") == marca_equipe
                   and 0 <= agora - ts < TTL_ROSTER)
    pend_sig = _stat(raiz / SEC_PENDENCIAS)
    locks = ([lock for lock in listar_locks(raiz) if not lock["recurso"].startswith("cursor-")]
             if (quadro / "locks").is_dir() else [])
    locks_sig = [[lock["recurso"], lock.get("token")] for lock in locks]
    diario_sig = [list(marca) if marca is not None else None for marca in marca_diario(raiz)[:2]]
    diario_sig.append(sorted(p.name for p in quadro.glob("diario-*.jsonl")))
    git_sig = _marca_git(raiz)
    diario_mudou = anterior.get("diario") != diario_sig
    pend_mudou = "pendencias_sig" not in cursor or cursor["pendencias_sig"] != pend_sig
    locks_mudaram = cursor.get("locks_sig") != locks_sig
    git_mudou = "git" not in anterior or anterior["git"] != git_sig
    alterado = not usar_roster or diario_mudou or pend_mudou or locks_mudaram or git_mudou
    ha_replay = cursor.get("confirmado", 0) < anterior.get("ultimo_seq", 0)
    if delta and not alterado and not ha_replay:
        return "", None

    # O git roda em paralelo com o roster: um git lento não consome o prazo dele.
    pede_git, resposta_git, fio_git = not delta or git_mudou, [], None
    if pede_git:
        limite_git = restante_s(3.0)
        if prazo is None or limite_git >= 0.15:
            fio_git = threading.Thread(target=lambda: resposta_git.append(_executar_subprocesso(
                ["git", "log", "-5", "--oneline"], limite_git, cwd=raiz)), daemon=True)
            fio_git.start()

    roster_ok = True
    if usar_roster:
        roster = anterior["roster"]
    else:
        limite_roster = None if prazo is None else restante_s(3.0)
        if limite_roster is not None and limite_roster < 0.15:
            roster_ok, roster = False, None
        elif (diagnosticar_equipe is _ORIGINAL_DIAGNOSTICAR_EQUIPE
              and subprocess.run is _ORIGINAL_SUBPROCESS_RUN
              and rodar is _ORIGINAL_RODAR):
            roster_ok, roster = _diagnosticar_com_prazo(raiz, 3.0 if limite_roster is None else limite_roster)
        else:
            roster_ok, roster = _com_prazo(lambda: diagnosticar_equipe(raiz), limite_roster)
        if roster_ok:
            ts = agora
        else:
            roster = (None, [], [], ["equipe pendente (tempo esgotado)."], "")
    if fio_git is not None:
        fio_git.join()
    commits, erro_git = resposta_git[0] if resposta_git else (None, "timed out")
    git_ok = not pede_git or commits is not None or "timed out" not in (erro_git or "").lower()
    commits_linhas = [_texto(linha, 96 if delta else 80) for linha in (commits or "").splitlines()]

    nome, diretos, esperados, diagnosticos, acao = roster
    mostrar_diario = not delta or diario_mudou or ha_replay
    try:
        # Com orçamento, a própria aquisição leva o tempo que resta.
        eventos = ler_diario(raiz, timeout=None if prazo is None else restante_s(3.0)) if mostrar_diario else []
    except LockOcupado:
        if prazo is None:
            raise
        return "", None
    ultimo_seq = eventos[-1]["seq"] if eventos else anterior.get("ultimo_seq", 0)
    equipe_sig = dict(arquivo=marca_equipe, diario=diario_sig,
                      versao_diagnostico=VERSAO_DIAGNOSTICO_EQUIPE, ultimo_seq=ultimo_seq)
    if roster_ok:
        equipe_sig["roster"] = roster

    inicio = f"RAIZ: {_texto(raiz, 245 if delta else 500)}\nMAESTRO: {_texto(nome or terminal, 60)}\n"
    secoes = []
    if not delta or pend_mudou:
        secoes.append(f"PENDENCIAS: {_pendencias(raiz / SEC_PENDENCIAS)}\n")
    if not usar_roster:
        if roster_ok:
            equipe = [*diagnosticos, "Diretos: " + (", ".join(diretos) or "nenhum"),
                      "Formação: " + (", ".join(esperados) or "nenhum terminal registrado")]
        else:
            # Consulta expirada não prova que não há terminais: não imprimir "nenhum".
            equipe = ["Equipe pendente: consulta expirou (não significa sem terminais; será repetida no próximo turno)."]
        teto = 200 if delta else 580
        secoes.append(_secao("EQUIPE:", [_texto(linha, teto - 12) for linha in equipe], teto))
    if not delta or locks_mudaram:
        linhas = [_texto(f"{lock['recurso']}: {lock.get('dono', '?')}", 95) for lock in locks]
        secoes.append(_secao("LOCKS:", linhas or ["nenhum"], 86 if delta else 220))
    if not delta or diario_mudou:
        secoes.append(_secao("RODADAS ABERTAS:", _rodadas_abertas(eventos) or ["nenhuma"],
                             95 if delta else 220))
    if not delta or git_mudou:
        secoes.append(_secao("COMMITS:", commits_linhas or (["pendentes"] if not git_ok else ["indisponíveis"]),
                             125 if delta else 445))
    if git_ok:
        equipe_sig["git"] = git_sig
    elif "git" in anterior:
        equipe_sig["git"] = anterior["git"]
    if delta and not diario_mudou and not pend_mudou and not locks_mudaram and not ha_replay and (
        (not usar_roster and not roster_ok) or (git_mudou and not git_ok)
    ):
        return "", None
    marcas = dict(pendencias_sig=pend_sig, locks_sig=locks_sig,
                  roster_cache_ts=ts if roster_ok else 0, equipe_sig=equipe_sig)
    fim = f"PROXIMA ACAO: {_texto(acao or SEC_PENDENCIAS, 88)}\n"
    restante = (1200 if delta else 2800) - len(inicio) - len(fim) - sum(map(len, secoes))
    diario, seq = _diario(eventos, cursor, restante) if mostrar_diario else ("", cursor.get("seq", 0))
    return inicio + diario + "".join(secoes) + fim, (seq, marcas)


def main(argv=None):
    import argparse  # o hook não passa por aqui e não paga a importação

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raiz", type=Path)
    parser.add_argument("--como")
    parser.add_argument("--sessao", default="manual")
    parser.add_argument("--marcar", action="store_true")
    parser.add_argument("--delta", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    terminal = args.como or os.environ.get("MAESTRI_TERMINAL_ID") or "Maestro"
    try:
        raiz = _resolver_raiz(args.raiz, args.delta)
        texto, marca = retomar(raiz, terminal, args.sessao, delta=args.delta)
        if texto:
            print(texto, end="", flush=True)
        if args.marcar and marca is not None:
            seq, marcas = marca
            marcar_cursor(raiz, terminal, args.sessao, seq, **marcas)
    except (LockOcupado, OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
