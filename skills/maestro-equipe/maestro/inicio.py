"""Hook SessionStart/turno e estado local do início de sessão do Maestro."""
import hashlib
import json
import os
import sys
import threading
import time
from contextlib import contextmanager, nullcontext, suppress
from pathlib import Path

_INICIO_PROCESSO = time.monotonic()
# Segundos desde a criação do processo: quando filhos e travas desistem, e quando o hook sai de qualquer jeito.
LIMITE_FILHOS = 1.15
LIMITE_DURO = 1.35
_SAIDA_TRAVA = threading.Lock()
_SAIDA = {"feita": False, "cli": "claude", "evento": "inicio", "reserva": ""}

_SKILL = Path(__file__).resolve().parent.parent
_SCRIPTS = _SKILL / "scripts"

INVENTARIO = _SCRIPTS / "inventario.py"
EXEMPLOS = _SKILL / "references" / "exemplos.md"
BATCH = _SCRIPTS / "maestri_batch.py"
COMANDO = f'python "{INVENTARIO.as_posix()}"'


def parser_cli():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", choices=("claude", "codex", "agy"), default="claude")
    parser.add_argument("--evento", choices=("inicio", "turno"), default="inicio")
    return parser


def _parse_args_rapido(argv):
    cli, evento = "claude", "inicio"
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--cli" and i + 1 < len(argv) and argv[i + 1] in ("claude", "codex", "agy"):
            cli = argv[i + 1]
            i += 2
        elif arg == "--evento" and i + 1 < len(argv) and argv[i + 1] in ("inicio", "turno"):
            evento = argv[i + 1]
            i += 2
        else:
            ns = parser_cli().parse_args(argv)
            return ns.cli, ns.evento
    return cli, evento


def normalizar_sessao(chamada, cli):
    if cli != "agy":
        return chamada
    return {
        **chamada,
        "session_id": chamada.get("conversationId"),
        "hook_event_name": chamada.get("hookEventName"),
    }


def _pasta_maestro(pasta):
    pasta_papeis = (Path.home() / ".maestri").resolve()
    try:
        partes = pasta.resolve().relative_to(pasta_papeis).parts
    except ValueError:
        return False
    return bool(partes and partes[0].casefold().startswith("maestro-"))


def raiz(cwd, *, rapido=False):
    if _SCRIPTS.is_dir() and str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    from magi_estado import ERRO_RAIZ, resolver_raiz
    base = Path(cwd or Path.cwd()).resolve()
    if rapido and not any(
        os.environ.get(nome) for nome in ("MAESTRO_PROJETO", "GIT_DIR", "GIT_WORK_TREE",
                                          "GIT_CEILING_DIRECTORIES")
    ):
        if _pasta_maestro(base):
            raise ValueError(ERRO_RAIZ)
        casa = Path.home().resolve()
        ancestrais = (base, *base.parents)
        for pasta in ancestrais:
            if pasta == casa:
                break
            if (pasta / ".git").exists():
                return resolver_raiz(pasta)
        for pasta in ancestrais:
            if pasta == casa:
                break
            if (pasta / ".maestri").is_dir():
                return resolver_raiz(pasta)
    return resolver_raiz(cwd=base)


def marcador(chamada, projeto):
    sessao = chamada.get("session_id")
    if not isinstance(sessao, str) or not sessao.strip():
        aviso = "AVISO do kit do Maestro: payload sem session_id; portão de início desativado.\n"
        sys.stderr.buffer.write(aviso.encode("utf-8"))
        return None
    chave = hashlib.sha256(sessao.encode("utf-8")).hexdigest()
    return projeto / ".maestri" / "sessoes-maestro" / chave


def pendencias(projeto):
    try:
        texto = (projeto / ".maestri" / "quadro" / "pendencias.md").read_text(
            encoding="utf-8", errors="replace"
        )
    except (OSError, ValueError):
        return ""
    if not texto.strip():
        return ""
    linhas = texto.splitlines(keepends=True)
    limitado = "".join(linhas[:40])
    cortado = len(linhas) > 40 or len(limitado) > 3000
    limitado = limitado[:3000].rstrip()
    aviso = "\n[Pendências cortadas: limite de 40 linhas ou 3000 caracteres.]" if cortado else ""
    return "\n\nPendências da sessão anterior:\n" + limitado + aviso


def _emitir(cli, evento, texto):
    if not texto:
        print("{}", flush=True)
        return
    if cli == "agy":
        saida = {"injectSteps": [{"systemMessage": {"systemMessage": texto}}]}
    else:
        nome_evento = "SessionStart" if evento == "inicio" else "UserPromptSubmit"
        saida = {"hookSpecificOutput": {"hookEventName": nome_evento, "additionalContext": texto}}
    print(json.dumps(saida), flush=True)


def _sessao_cursor(projeto, sessao, *, compact=False):
    bruto = sessao.strip()
    gen_arq = projeto / ".maestri" / "quadro" / "cursores" / f"{hashlib.sha256(bruto.encode('utf-8')).hexdigest()[:24]}.gen"
    gen = 0
    try:
        gen = int(gen_arq.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        gen = 0
    if compact:
        gen += 1
        from magi_estado import escrever_atomico
        gen_arq.parent.mkdir(parents=True, exist_ok=True)
        escrever_atomico(gen_arq, f"{gen}\n")
    return f"{bruto}#g{gen}" if gen else bruto


@contextmanager
def _trava_turno(caminho, timeout):
    from magi_estado import _destravar, _travar
    caminho.parent.mkdir(parents=True, exist_ok=True)
    prazo = time.monotonic() + max(0.0, timeout)
    fd = None
    try:
        while True:
            try:
                if fd is None:
                    fd = os.open(caminho, os.O_RDWR | os.O_CREAT, 0o600)
                _travar(fd)
            except OSError:
                restante = prazo - time.monotonic()
                if restante <= 0:
                    if fd is not None:
                        os.close(fd)
                        fd = None
                    yield False
                    return
                time.sleep(min(0.025, restante))
            else:
                break
        try:
            yield True
        finally:
            try:
                _destravar(fd)
            finally:
                os.close(fd)
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


def _idade_processo():
    """Tempo gasto antes da primeira linha: o prazo conta desde a criação do processo."""
    try:
        if os.name == "nt":
            import ctypes
            kernel = ctypes.WinDLL("kernel32")
            kernel.GetCurrentProcess.restype = ctypes.c_void_p
            tempos = [ctypes.c_uint64() for _ in range(5)]
            kernel.GetProcessTimes(ctypes.c_void_p(kernel.GetCurrentProcess()),
                                   *(ctypes.byref(t) for t in tempos[:4]))
            kernel.GetSystemTimeAsFileTime(ctypes.byref(tempos[4]))
            idade = (tempos[4].value - tempos[0].value) / 1e7
        else:
            campos = Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()
            ligado = float(Path("/proc/uptime").read_text().split()[0])
            idade = ligado - int(campos[19]) / os.sysconf("SC_CLK_TCK")
        if 0 <= idade < 60:
            return idade
    except (OSError, ValueError, AttributeError, IndexError):
        pass
    return 0.25


def _conter_filhos():
    """No Windows, todo processo criado daqui em diante morre junto com o hook."""
    if os.name != "nt":
        return
    import ctypes
    u32, i64, u64, tam = ctypes.c_uint32, ctypes.c_int64, ctypes.c_uint64, ctypes.c_size_t

    class Limites(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("tempo_processo", i64), ("tempo_job", i64), ("LimitFlags", u32),
                    ("minimo", tam), ("maximo", tam), ("ativos", u32), ("afinidade", tam),
                    ("prioridade", u32), ("escalonamento", u32), ("io", u64 * 6),
                    ("memoria_processo", tam), ("memoria_job", tam),
                    ("pico_processo", tam), ("pico_job", tam)]

    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateJobObjectW.restype = kernel.GetCurrentProcess.restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    limites = Limites(LimitFlags=0x2000)  # KILL_ON_JOB_CLOSE
    if job and kernel.SetInformationJobObject(job, 9, ctypes.byref(limites), ctypes.sizeof(limites)):
        kernel.AssignProcessToJobObject(job, ctypes.c_void_p(kernel.GetCurrentProcess()))


def _responder(texto):
    """Uma única saída por execução, venha do fluxo normal ou do fim do prazo."""
    with _SAIDA_TRAVA:
        if not _SAIDA["feita"]:
            _SAIDA["feita"] = True
            _emitir(_SAIDA["cli"], _SAIDA["evento"], texto)


def _estourar():
    """Fim do prazo: entrega a reserva se nada saiu e encerra o hook e os filhos."""
    livre = _SAIDA_TRAVA.acquire(timeout=0.1)
    try:
        if livre and not _SAIDA["feita"]:
            _emitir(_SAIDA["cli"], _SAIDA["evento"], _SAIDA["reserva"])
    finally:
        os._exit(0)


def _armar_prazo():
    _conter_filhos()
    vigia = threading.Timer(max(0.0, _INICIO_PROCESSO + LIMITE_DURO - time.monotonic()), _estourar)
    vigia.daemon = True
    vigia.start()


def main(armar=lambda: None):
    _SAIDA.update(feita=False, reserva="")
    try:
        cli, evento = _parse_args_rapido(sys.argv[1:])
        _SAIDA.update(cli=cli, evento=evento)
        if evento == "turno":
            armar()  # antes do stdin: daqui em diante nada segura a mensagem
        chamada = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(chamada, dict):
            chamada = {}
        chamada = normalizar_sessao(chamada, cli)
        bruto_sessao = chamada.get("session_id")
        tem_sessao = isinstance(bruto_sessao, str) and bool(bruto_sessao.strip())
        if evento == "turno" and not tem_sessao:
            _responder("")
            return 0
        projeto = raiz(chamada.get("cwd") or Path.cwd(), rapido=True)
        terminal = os.environ.get("MAESTRI_TERMINAL_ID") or "Maestro"
        prazo = _INICIO_PROCESSO + LIMITE_FILHOS

        def resta():
            return max(0.0, prazo - time.monotonic())

        if evento == "turno":
            import retomar
            from magi_estado import (LockOcupado, _caminho_cursor, confirmar_cursor,
                                     marcar_cursor, travar_cursor)
            sessao = _sessao_cursor(projeto, bruto_sessao)
            turnlock = _caminho_cursor(projeto, terminal, sessao).with_suffix(".turnlock")

            with _trava_turno(turnlock, max(0.0, resta() - 0.15)) as obtida:
                texto, marca = "", None
                if obtida:
                    texto, marca = retomar.retomar(projeto, terminal, sessao, delta=True,
                                                   orcamento_s=resta())
                if not texto:
                    _responder("")
                    return 0
                # A trava do cursor vem antes da saída: sem ela nada sai e o conteúdo fica para depois.
                try:
                    trava = travar_cursor(projeto, terminal, sessao, resta())
                except LockOcupado:
                    _responder("")
                    return 0
                with trava:
                    _responder(texto)
                    if marca is not None:
                        seq, marcas = marca
                        marcar_cursor(projeto, terminal, sessao, seq, trava=trava, **marcas)
                        confirmar_cursor(projeto, terminal, sessao, seq, trava=trava)
            return 0

        import uuid
        sessao = (
            _sessao_cursor(projeto, bruto_sessao, compact=(chamada.get("source") == "compact"))
            if tem_sessao else f"sem-id-{uuid.uuid4().hex}"
        )
        estado = marcador(chamada, projeto)
        if estado is not None:
            estado.unlink(missing_ok=True)
        contexto = (
            "Início de sessão (sempre, antes do primeiro pedido)\n"
            "1. Carregue a skill `maestro-equipe`.\n"
            f"2. Rode `{COMANDO}` (scripts/inventario.py).\n"
            f"3. Rode `maestri list` e leia a formação em `{(projeto / '.maestri' / 'equipe.md').as_posix()}`.\n"
            f"Antes de cada despacho: escreva o `## Plano` no arquivo da rodada (tarefas, paralelo, revisão por outra família); o batch (`{BATCH.as_posix()}`) retém sem ele.\n"
            "Como planejar:\n"
            "- Decompor o pedido no `## Plano` antes de qualquer seção `### `.\n"
            "- Em qualquer tarefa, divida partes separáveis quando poupar tempo ou custo após coordenação e revisão; use terminais livres aptos.\n"
            "- Autor e revisor sempre de famílias diferentes em N2+.\n"
            "- Aceite final compartilhado permite partes em paralelo com `Canais:`: entrega integrada com `Integra: <IDs>` ou entregas parciais ao Maestro. Um terminal só se inseparáveis ou sem ganho; registre o motivo em `Indivisível:` ou `Única:`. Escolha o par modelo×effort mais barato apto; trabalho básico vai ao degrau básico.\n"
            "- Fatias paralelas dependentes: contrato primeiro num arquivo; correção pequena com `Ciclo direto:`.\n"
            f"- Ler `{EXEMPLOS.as_posix()}` antes do primeiro despacho."
        )
        if (projeto / "graphify-out").is_dir():
            contexto += (
                '\nPara localizar um arquivo ou conceito, use `graphify query "<termo>"` '
                '(somente leitura do grafo). Os despachos devem mandar os produtores usar o graphify.'
            )
        contexto += pendencias(projeto)
        _SAIDA["reserva"] = contexto
        armar()  # as instruções saem mesmo que o resumo atrase
        trava, marca = None, None
        try:
            import retomar
            from magi_estado import confirmar_cursor, marcar_cursor, travar_cursor
            resumo, marca = retomar.retomar(projeto, terminal, sessao, delta=False, orcamento_s=resta())
            if resumo and marca is not None and tem_sessao:
                trava = travar_cursor(projeto, terminal, sessao, resta())
            if resumo:
                contexto += "\n\n" + resumo.rstrip()
        except Exception:
            trava, marca = None, None  # sem a trava o resumo fica para o próximo turno
        with trava or nullcontext():
            _responder(contexto)
            if trava is not None:
                seq, marcas = marca
                marcar_cursor(projeto, terminal, sessao, seq, trava=trava, **marcas)
                confirmar_cursor(projeto, terminal, sessao, seq, trava=trava)
    except Exception as exc:
        try:
            sys.stderr.buffer.write(
                f"AVISO do kit do Maestro: falha no hook ({type(exc).__name__}: {exc}).\n".encode("utf-8", "replace")
            )
        except OSError:
            pass
        _responder(_SAIDA["reserva"])
    return 0


if __name__ == "__main__":
    _INICIO_PROCESSO -= _idade_processo()
    codigo = main(armar=_armar_prazo)
    with _SAIDA_TRAVA, suppress(OSError):
        sys.stdout.flush()
        sys.stderr.flush()
    os._exit(codigo)  # sem a finalização do interpretador, que não cabe no prazo
