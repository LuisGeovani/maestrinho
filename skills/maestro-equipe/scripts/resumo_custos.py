"""Soma o custo registrado em .maestri/distribuicao.log por degrau, família e terminal.

Lê o TSV do log de distribuição (data ISO UTC, ID, terminal, família, pool, motivo,
custo, tamanho, uso, JSON de canais opcional e degrau final) e imprime cinco linhas
de resumo. Sem o log, avisa e sai com 0. Filtros: --desde AAAA-MM-DD e --rodada PREFIXO.
"""

import argparse
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

DEGRAUS = ("básico", "intermediário", "pesado")
SEM_DEGRAU = "sem degrau"
SEPARADOR = " · "
AUSENTE = "Arquivo de distribuição ausente."
CAMPOS_ESSENCIAIS = 6


def _data(texto):
    """Data do campo 0, ou None se o ISO não for válido."""
    try:
        valor = datetime.fromisoformat(texto.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if valor.tzinfo is not None:
        valor = valor.astimezone(timezone.utc)
    return valor


def _custo(texto):
    """Custo ausente ou desconhecido contribui zero."""
    try:
        valor = float(texto)
    except (TypeError, ValueError):
        return 0.0
    return valor if math.isfinite(valor) else 0.0


def _degrau(campos):
    """Último campo, quando é um degrau; qualquer outra coisa (JSON, uso, vazio) é sem degrau."""
    ultimo = campos[-1].strip()
    return ultimo if ultimo in DEGRAUS else SEM_DEGRAU


def _fmt(valor):
    if abs(valor - round(valor)) < 1e-9:
        return str(int(round(valor)))
    texto = f"{valor:.6f}".rstrip("0").rstrip(".")
    return texto or "0"


def _dia(texto):
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"data inválida: {texto!r} (use AAAA-MM-DD)")


def _registro(campos, desde, rodada):
    """Campos agregáveis da linha, ou None para linha vazia/malformada/filtrada."""
    if len(campos) < CAMPOS_ESSENCIAIS:
        return None
    data = _data(campos[0])
    if data is None:
        return None
    ident, terminal, familia = campos[1], campos[2], campos[3]
    if not (ident.strip() and terminal.strip() and familia.strip()):
        return None
    if desde is not None and data.date() < desde:
        return None
    if rodada and not ident.startswith(rodada):
        return None
    custo = _custo(campos[6]) if len(campos) > 6 else 0.0
    if custo < 0:
        return None
    return ident, terminal, familia, custo, _degrau(campos)


def resumir(caminho, desde=None, rodada=None):
    """Devolve (total, seções, degraus, famílias, terminais) ou None se o log não existe."""
    total = 0.0
    secoes = 0
    degraus = dict.fromkeys((*DEGRAUS, SEM_DEGRAU), 0.0)
    familias = {}
    terminais = {}
    try:
        with caminho.open(encoding="utf-8-sig", errors="replace") as linhas:
            for linha in linhas:
                registro = _registro(linha.rstrip("\r\n").split("\t"), desde, rodada)
                if registro is None:
                    continue
                _, terminal, familia, custo, degrau = registro
                secoes += 1
                total += custo
                degraus[degrau] += custo
                familias[familia] = familias.get(familia, 0.0) + custo
                terminais[terminal] = terminais.get(terminal, 0.0) + custo
    except FileNotFoundError:
        return None
    return total, secoes, degraus, familias, terminais


def _grupos(contagem):
    if not contagem:
        return "nenhum"
    return SEPARADOR.join(f"{nome} {_fmt(valor)}" for nome, valor in sorted(contagem.items()))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desde", type=_dia, metavar="AAAA-MM-DD",
                        help="inclui a data UTC indicada e as seguintes")
    parser.add_argument("--rodada", metavar="PREFIXO",
                        help="só IDs que começam com o prefixo (distingue maiúsculas/minúsculas)")
    args = parser.parse_args()
    cwd = Path.cwd()
    raiz = next((p for p in (cwd, *cwd.parents) if (p / ".maestri").is_dir()), cwd)
    try:
        resumo = resumir(raiz / ".maestri" / "distribuicao.log", args.desde, args.rodada)
    except OSError as erro:
        print(f"Erro de leitura do arquivo de distribuição: {erro}", file=sys.stderr)
        return 1
    if resumo is None:
        print(AUSENTE)
        return 0
    total, secoes, degraus, familias, terminais = resumo
    print(f"Total de custo: {_fmt(total)}")
    print(f"Seções: {secoes}")
    print("Por degrau: " + SEPARADOR.join(f"{degrau} {_fmt(degraus[degrau])}"
                                         for degrau in (*DEGRAUS, SEM_DEGRAU)))
    print("Por família: " + _grupos(familias))
    print("Por terminal: " + _grupos(terminais))
    return 0


if __name__ == "__main__":
    sys.exit(main())
