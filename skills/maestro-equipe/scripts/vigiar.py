"""Imprime os alertas de uma rodada e das suas sub-rodadas até o seu FIM."""

import argparse
import re
import sys
import time
from datetime import datetime
from pathlib import Path

TIPOS = "PERMISSAO_PENDENTE|OCIOSO_SEM_RELATORIO|PARADO|REINICIADO|ERRO|INICIO|FIM"


def prefixo_da_rodada(rodada):
    return re.compile(rf"^\d{{2}}:\d{{2}}:\d{{2}} {re.escape(rodada)} ({TIPOS}) ")


def campos_da_linha():
    return re.compile(rf"^\d{{2}}:\d{{2}}:\d{{2}} (\S+) ({TIPOS}) ")


def posicao_inicial(caminho, prefixo):
    inicio, fim = None, 0
    try:
        with caminho.open("rb") as log:
            limite = log.seek(0, 2)
            log.seek(0)
            while log.tell() < limite:
                bruta = log.readline(limite - log.tell())
                if not bruta.endswith(b"\n"):
                    break
                evento = prefixo.match(bruta.decode("utf-8", "replace"))
                if evento and evento[1] == "INICIO":
                    inicio = log.tell()
                elif evento and evento[1] == "FIM":
                    fim = log.tell()
    except FileNotFoundError:
        pass
    return fim if inicio is None else inicio


def vigiar(caminho, rodada, timeout=60):
    limite = time.monotonic() + timeout * 60
    prefixo = prefixo_da_rodada(rodada)
    linha = campos_da_linha()
    posicao = posicao_inicial(caminho, prefixo)
    sub_rodadas = set()
    while True:
        try:
            with caminho.open("rb") as log:
                tamanho = log.seek(0, 2)
                if tamanho < posicao:
                    posicao = 0
                    sub_rodadas.clear()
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
        except FileNotFoundError:
            posicao = 0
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
