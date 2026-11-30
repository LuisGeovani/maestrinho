"""Imprime os alertas de uma rodada e das suas sub-rodadas até o seu FIM."""

import argparse
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

TIPOS = "PERMISSAO_PENDENTE|OCIOSO_SEM_RELATORIO|PARADO|REINICIADO|ERRO|INICIO|FIM"
TAMANHO_AMOSTRA = 256
TAMANHO_ANCORA = 64


def campos_da_linha():
    return re.compile(rf"^\d{{2}}:\d{{2}}:\d{{2}} (\S+) ({TIPOS}) ")


def _identidade(log):
    st = os.fstat(log.fileno())
    return (st.st_dev, st.st_ino) if st.st_ino else None


def _ler_ancora(log, posicao):
    if posicao <= 0:
        return b""
    inicio = max(0, posicao - TAMANHO_ANCORA)
    log.seek(inicio)
    return log.read(posicao - inicio)


def _estado_inicial(caminho):
    try:
        with caminho.open("rb") as log:
            tamanho = log.seek(0, 2)
            log.seek(0)
            prefixo = log.read(min(tamanho, TAMANHO_AMOSTRA))
            return tamanho, _identidade(log), prefixo, _ler_ancora(log, tamanho)
    except FileNotFoundError:
        return 0, None, b"", b""


def vigiar(caminho, rodada, timeout=60):
    limite = time.monotonic() + timeout * 60
    linha = campos_da_linha()
    posicao, identidade, prefixo, ancora = _estado_inicial(caminho)
    sub_rodadas = set()
    while True:
        try:
            with caminho.open("rb") as log:
                tamanho = log.seek(0, 2)
                identidade_atual = _identidade(log)
                log.seek(0)
                amostra = log.read(min(tamanho, TAMANHO_AMOSTRA))
                ancora_mudou = False
                if ancora and tamanho >= posicao >= len(ancora):
                    log.seek(posicao - len(ancora))
                    ancora_mudou = log.read(len(ancora)) != ancora
                trocado = (
                    tamanho < posicao
                    or (identidade is not None and identidade_atual is not None and identidade_atual != identidade)
                    or (prefixo and not amostra.startswith(prefixo))
                    or ancora_mudou
                )
                if trocado:
                    posicao = 0
                    sub_rodadas.clear()
                identidade = identidade_atual
                prefixo = amostra
                log.seek(posicao)
                while posicao < tamanho:
                    bruta = log.readline(tamanho - posicao)
                    if not bruta.endswith(b"\n"):
                        break
                    posicao = log.tell()
                    texto = bruta.decode("utf-8", "replace").rstrip("\r\n")
                    if not (evento := linha.match(texto)):
                        continue
                    nome, tipo = evento[1], evento[2]
                    if tipo == "INICIO":
                        # Sub-rodada só entra depois do último INICIO da rodada principal.
                        if nome.endswith("-sub"):
                            sub_rodadas.add(nome)
                        continue
                    if nome != rodada and not nome.startswith(rodada + "-") and nome not in sub_rodadas:
                        continue
                    print(texto, flush=True)
                    if nome == rodada and tipo == "FIM":
                        return 0
                ancora = _ler_ancora(log, posicao)
        except FileNotFoundError:
            posicao = 0
            identidade = None
            prefixo = b""
            ancora = b""
            sub_rodadas.clear()
        restante = limite - time.monotonic()
        if restante <= 0:
            print(f"{datetime.now():%H:%M:%S} {rodada} VIGIA_TIMEOUT - -: sem FIM em {timeout} min", flush=True)
            return 2
        time.sleep(min(1, restante))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rodada", help="nome do despacho sem extensão")
    parser.add_argument("--timeout", type=int, default=60, metavar="MIN", help="minutos de espera pelo FIM (padrão 60)")
    args = parser.parse_args()
    if args.timeout < 0:
        parser.error("--timeout deve ser maior ou igual a zero")
    sys.stdout.reconfigure(encoding="utf-8")
    cwd = Path.cwd()
    raiz = next((p for p in (cwd, *cwd.parents) if (p / ".maestri").is_dir()), cwd)
    return vigiar(raiz / ".maestri" / "alertas.log", args.rodada, timeout=args.timeout)


if __name__ == "__main__":
    sys.exit(main())
