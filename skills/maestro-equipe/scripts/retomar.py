"""Retoma o contexto compartilhado do Maestro em uma saída limitada."""
import argparse
import os
import re
import sys
import time
from pathlib import Path

# Uma consulta manual não deve criar arquivos no projeto.
if __name__ == "__main__":
    sys.dont_write_bytecode = True

from inventario import diagnosticar_equipe, rodar
from magi_estado import (
    LockOcupado, ler_cursor, ler_diario, listar_locks, marca_diario, marcar_cursor,
    resolver_raiz,
)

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
        cwd = resolver_raiz(Path.cwd())
        ancestrais = (cwd, *cwd.parents)
        # O caminho comum evita rev-parse no turno, inclusive em workspaces sem Git.
        for pasta in ancestrais:
            if (pasta / ".git").exists():
                return resolver_raiz(pasta)
        casa = Path.home().resolve()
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


def retomar(raiz, terminal, sessao, *, delta):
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
    locks = [lock for lock in listar_locks(raiz) if not lock["recurso"].startswith("cursor-")]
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

    roster = anterior["roster"] if usar_roster else diagnosticar_equipe(raiz)
    if not usar_roster:
        ts = agora
    nome, diretos, esperados, diagnosticos, acao = roster
    mostrar_diario = not delta or diario_mudou or ha_replay
    eventos = ler_diario(raiz) if mostrar_diario else []
    ultimo_seq = eventos[-1]["seq"] if eventos else anterior.get("ultimo_seq", 0)
    marcas = dict(pendencias_sig=pend_sig, locks_sig=locks_sig, roster_cache_ts=ts,
                  equipe_sig=dict(arquivo=marca_equipe, roster=roster, diario=diario_sig,
                                  versao_diagnostico=VERSAO_DIAGNOSTICO_EQUIPE,
                                  ultimo_seq=ultimo_seq, git=git_sig))

    inicio = f"RAIZ: {_texto(raiz, 245 if delta else 500)}\nMAESTRO: {_texto(nome or terminal, 60)}\n"
    secoes = []
    if not delta or pend_mudou:
        secoes.append(f"PENDENCIAS: {_pendencias(raiz / SEC_PENDENCIAS)}\n")
    if not usar_roster:
        equipe = [*diagnosticos, "Diretos: " + (", ".join(diretos) or "nenhum"),
                  "Formação: " + (", ".join(esperados) or "nenhum terminal registrado")]
        teto = 200 if delta else 580
        secoes.append(_secao("EQUIPE:", [_texto(linha, teto - 12) for linha in equipe], teto))
    if not delta or locks_mudaram:
        linhas = [_texto(f"{lock['recurso']}: {lock.get('dono', '?')}", 95) for lock in locks]
        secoes.append(_secao("LOCKS:", linhas or ["nenhum"], 86 if delta else 220))
    if not delta or diario_mudou:
        secoes.append(_secao("RODADAS ABERTAS:", _rodadas_abertas(eventos) or ["nenhuma"],
                             95 if delta else 220))
    if not delta or git_mudou:
        commits, _ = rodar(["git", "log", "-5", "--oneline"], timeout=3, cwd=raiz)
        linhas = [_texto(linha, 96 if delta else 80) for linha in (commits or "").splitlines()]
        secoes.append(_secao("COMMITS:", linhas or ["indisponíveis"], 125 if delta else 445))
    fim = f"PROXIMA ACAO: {_texto(acao or SEC_PENDENCIAS, 88)}\n"
    restante = (1200 if delta else 2800) - len(inicio) - len(fim) - sum(map(len, secoes))
    diario, seq = _diario(eventos, cursor, restante) if mostrar_diario else ("", cursor.get("seq", 0))
    return inicio + diario + "".join(secoes) + fim, (seq, marcas)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raiz", type=Path)
    parser.add_argument("--como")
    parser.add_argument("--sessao", default="manual")
    parser.add_argument("--marcar", action="store_true")
    parser.add_argument("--delta", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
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
