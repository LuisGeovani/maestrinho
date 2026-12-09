"""Transfere ou inicializa o bastão do Conselho de Maestros."""
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from bastao import (
    CAMINHO_BASTAO_REL,
    ERRO_IDENTIDADE_MAESTRO,
    caminho_bastao,
    escrever_atomico,
    formatar_bastao,
    ler_bastao,
    maestros_na_listagem,
)
from maestri_batch import agentes_list, ler_list, maestri_exe


def _motivo_valido(motivo: str) -> str | None:
    limpo = motivo.strip()
    if not limpo:
        return None
    if any(ord(c) < 32 or ord(c) == 127 for c in limpo):
        return None
    return limpo


def _resolver_raiz(raiz_arg: str | None) -> Path:
    if raiz_arg:
        return Path(raiz_arg).resolve()
    p = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True)
    if p.returncode == 0:
        topo = p.stdout.decode("utf-8", "replace").strip()
        if topo:
            return Path(topo).resolve()
    return Path.cwd().resolve()


def _acrescentar_pendencias(pendencias_arq: Path, linha: str) -> None:
    if pendencias_arq.exists():
        existente = pendencias_arq.read_text(encoding="utf-8-sig")
    else:
        existente = ""
    base = existente.rstrip("\r\n")
    if base:
        novo = f"{base}\n\n{linha}\n"
    else:
        novo = f"{linha}\n"
    escrever_atomico(pendencias_arq, novo)


def _erro(msg: str, codigo: int = 2) -> int:
    print(msg, file=sys.stderr)
    return codigo


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(description="Transfere ou inicializa o bastão do Conselho de Maestros.")
    ap.add_argument("--para", required=True, help="nome do Maestro que receberá o bastão")
    ap.add_argument("--motivo", required=True, help="motivo em uma linha")
    ap.add_argument("--raiz", help="raiz compartilhada do projeto")
    ap.add_argument("--iniciar", action="store_true", help="inicializa o bastão na geração 1")
    ap.add_argument("--forcar", action="store_true", help="recuperação de bastão após perda de sessão")
    args = ap.parse_args(argv)

    if args.iniciar and args.forcar:
        return _erro("ERRO: --iniciar e --forcar não podem ser usados juntos.")

    motivo = _motivo_valido(args.motivo)
    if motivo is None:
        return _erro("ERRO: --motivo deve ser uma linha não vazia sem caracteres de controle.")

    para = args.para
    if not para or para != para.strip() or any(ord(c) < 32 or ord(c) == 127 for c in para):
        return _erro("ERRO: --para deve ser um nome de terminal válido.")

    raiz = _resolver_raiz(args.raiz)

    try:
        exe = maestri_exe()
        _, conectados, listagem = ler_list(exe, obrigatoria=True)
    except SystemExit:
        return 2

    you_nome, you_eh_maestro, maestros = maestros_na_listagem(listagem)
    if not you_nome or not you_eh_maestro:
        return _erro(ERRO_IDENTIDADE_MAESTRO)

    try:
        atual = ler_bastao(raiz)
    except ValueError as exc:
        return _erro(str(exc))

    quadro_dir = raiz / ".maestri" / "quadro"
    pendencias_arq = quadro_dir / "pendencias.md"

    if args.iniciar:
        if atual is not None:
            return _erro(f"ERRO: bastão já existe em {CAMINHO_BASTAO_REL}.")
        if para != you_nome:
            return _erro(f"ERRO: na inicialização (--iniciar), --para deve ser igual ao You: ({you_nome}).")
        ativo = you_nome
        anterior = "-"
        geracao = 1
    else:
        if atual is None:
            return _erro("ERRO: bastão ausente; use --iniciar para inicializar.")
        if not args.forcar and you_nome != atual["ativo"]:
            return _erro(f"ERRO: despacho recusado: {you_nome} não é o Maestro ativo ({atual['ativo']}).")
        if para == atual["ativo"]:
            return _erro(f"ERRO: sucessor (--para) deve ser diferente do Maestro ativo ({atual['ativo']}).")
        conectados_reais = conectados | agentes_list(listagem)
        if args.forcar:
            sucessor_valido = para == you_nome or (para in conectados_reais and para in maestros)
        else:
            sucessor_valido = para in conectados_reais and para in maestros
        if not sucessor_valido:
            return _erro(f"ERRO: sucessor {para} não está conectado como Maestro no maestri list.")
        if not quadro_dir.is_dir() or not pendencias_arq.is_file():
            return _erro("ERRO: quadro/pendencias.md ausente; prepare .maestri/quadro/pendencias.md antes de transferir.")
        ativo = para
        anterior = atual["ativo"]
        geracao = atual["geracao"] + 1

    agora_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sufixo = " (forçado)" if args.forcar else ""
    linha_pendencias = f"- Bastão g{geracao} | {agora_utc} | {anterior} → {ativo} | {motivo}{sufixo}"
    conteudo_bastao = formatar_bastao(ativo, anterior, geracao, agora_utc)

    try:
        if args.iniciar:
            quadro_dir.mkdir(parents=True, exist_ok=True)
        _acrescentar_pendencias(pendencias_arq, linha_pendencias)
        escrever_atomico(caminho_bastao(raiz), conteudo_bastao)
    except (OSError, UnicodeError) as exc:
        return _erro(f"ERRO: falha ao transferir bastão: {exc}.", codigo=1)

    print(f"Bastão g{geracao}: {anterior} → {ativo}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
