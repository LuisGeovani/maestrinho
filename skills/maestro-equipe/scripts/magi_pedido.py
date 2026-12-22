"""Gerencia posse de pedidos, handoffs e votos do Conselho MAGI via diário compartilhado."""
from __future__ import annotations

import argparse
import errno
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from magi_estado import (
    ConflitoClaim,
    LockOcupado,
    aceitar_handoff,
    cancelar_handoff,
    claim,
    estado_claim,
    ler_diario,
    oferecer_handoff,
    registrar_voto_conselho,
    resolver_raiz,
)
from montar_magi import parsear_listagem as parsear_listagem_topologia

RunnerList = Callable[[Path], tuple[int, str, str]]
ESCOLHAS_VOTO = frozenset(("aprovar", "rejeitar", "ausente"))
_RE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_RE_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_RE_SECAO = re.compile(r"^\S.*:\s*$")
_RE_ITEM_NOME = re.compile(r'^\s*-\s+name:\s*"')


class _AjudaSolicitada(Exception):
    """Sinaliza pedido de ajuda sem encerrar o processo com traceback."""

    def __init__(self, texto: str) -> None:
        super().__init__(texto)
        self.texto = texto


def _traduzir_argparse(mensagem: str) -> str:
    trocas = (
        ("the following arguments are required:", "argumentos obrigatórios ausentes:"),
        ("unrecognized arguments:", "argumentos não reconhecidos:"),
        ("invalid int value:", "valor inteiro inválido:"),
        ("invalid choice:", "opção inválida:"),
        ("choose from ", "escolha entre "),
        ("expected one argument", "esperava um argumento"),
        ("expected at least one argument", "esperava pelo menos um argumento"),
        ("not allowed with argument", "não permitido com argumento"),
        ("ambiguous option:", "opção ambígua:"),
        ("argument ", "argumento "),
    )
    texto = mensagem.strip()
    for origem, destino in trocas:
        texto = texto.replace(origem, destino)
    return texto


def _traduzir_ajuda(texto: str) -> str:
    for origem, destino in (
        ("usage:", "uso:"),
        ("positional arguments:", "argumentos posicionais:"),
        ("options:", "opções:"),
        ("show this help message and exit", "mostra esta ajuda e sai"),
    ):
        texto = texto.replace(origem, destino)
    return texto


class _ParserPT(argparse.ArgumentParser):
    def format_help(self) -> str:
        return _traduzir_ajuda(super().format_help())

    def print_help(self, file=None) -> None:
        raise _AjudaSolicitada(self.format_help())

    def error(self, message: str) -> None:
        raise ValueError(f"ERRO: argumentos inválidos: {_traduzir_argparse(message)}")

    def exit(self, status: int = 0, message: str | None = None) -> None:
        if status == 0:
            raise _AjudaSolicitada(_traduzir_ajuda(message or ""))
        raise ValueError(f"ERRO: argumentos inválidos: {_traduzir_argparse(message or '')}")


def _formatar_erro_sistema(exc: Exception) -> str:
    if isinstance(exc, PermissionError) or getattr(exc, "errno", None) in (errno.EACCES, errno.EPERM):
        alvo = f" ({exc.filename})" if getattr(exc, "filename", None) else ""
        return f"ERRO: sem permissão de acesso ao sistema de arquivos{alvo}."
    if isinstance(exc, FileNotFoundError):
        alvo = f" ({exc.filename})" if getattr(exc, "filename", None) else ""
        return f"ERRO: arquivo ou diretório não encontrado{alvo}."
    if isinstance(exc, IsADirectoryError):
        alvo = f" ({exc.filename})" if getattr(exc, "filename", None) else ""
        return f"ERRO: caminho esperado como arquivo é um diretório{alvo}."
    if isinstance(exc, OSError):
        return f"ERRO: falha de entrada/saída ({type(exc).__name__})."
    if isinstance(exc, UnicodeError):
        return "ERRO: arquivo com codificação UTF-8 inválida."
    if isinstance(exc, json.JSONDecodeError):
        return "ERRO: registro inválido no diário (JSON malformado)."
    return "ERRO: registro inválido no diário."


def _maestri_exe() -> str | None:
    return shutil.which("maestri") or os.environ.get("MAESTRI_CLI")


def _runner_padrao(raiz: Path) -> tuple[int, str, str]:
    exe = _maestri_exe()
    if not exe:
        raise ValueError("ERRO: executável 'maestri' não encontrado no PATH nem em MAESTRI_CLI.")
    proc = subprocess.run(
        [exe, "list"],
        cwd=raiz,
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=10,
    )
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def _validar_id(ident: str) -> str:
    if not _RE_ID.fullmatch(ident):
        raise ValueError(
            f"ERRO: ID inválido {ident!r}; use apenas letras/dígitos ASCII e . _ - (1 a 64 caracteres)."
        )
    return ident


def _validar_terminal(nome: str, campo: str) -> str:
    if (not nome or nome != nome.strip()
            or not all(ch.isalpha() or ch.isdigit() or ch in " ._-" for ch in nome)):
        raise ValueError(
            f"ERRO: {campo} inválido {nome!r}; use apenas letras, dígitos, espaço, ponto, _ ou -."
        )
    return nome


def _validar_secao_you(texto: str) -> None:
    limpo = _RE_ANSI.sub("", texto)
    secao = ""
    linhas_you: list[str] = []
    for linha in limpo.splitlines():
        if _RE_SECAO.match(linha):
            secao = linha.strip().rstrip(":").casefold()
            continue
        if secao == "you" and linha.strip():
            linhas_you.append(linha)
    if not linhas_you:
        raise ValueError("ERRO: chamador não identificado em `maestri list` (seção You:).")
    if len(linhas_you) > 1:
        raise ValueError("ERRO: listagem inválida: mais de um terminal na seção You:.")
    if not _RE_ITEM_NOME.match(linhas_you[0]):
        raise ValueError("ERRO: seção You: inválida em `maestri list`.")


def _obter_chamador(raiz: Path, runner: RunnerList) -> tuple[str, frozenset[str], frozenset[str]]:
    try:
        rc, out, err = runner(raiz)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"ERRO: falha ao executar maestri list: {type(exc).__name__}.") from exc
    if rc != 0:
        detalhe = (err or out).strip()
        raise ValueError(f"ERRO: maestri list falhou (código {rc}): {detalhe}")
    _validar_secao_you(out)
    topo = parsear_listagem_topologia(out)
    if not topo.you_nome:
        raise ValueError("ERRO: chamador não identificado em `maestri list` (seção You:).")
    if not topo.you_eh_maestro:
        raise ValueError(
            f"ERRO: apenas um terminal marcado como Maestro pode escrever ({topo.you_nome} não tem maestro: true)."
        )
    chamador = _validar_terminal(topo.you_nome, "nome do chamador")
    conectados = frozenset(topo.maestros & topo.conexoes_diretas)
    return chamador, conectados, conectados | {chamador}


def _parsear_votos(itens: list[str], permitidos: frozenset[str]) -> dict[str, str]:
    if not itens or len(itens) > 3:
        raise ValueError("ERRO: informe de 1 a 3 votos (--voto Maestro=aprovar|rejeitar|ausente).")
    votos: dict[str, str] = {}
    for item in itens:
        if "=" not in item:
            raise ValueError(f"ERRO: formato inválido em --voto {item!r}; use Maestro=aprovar|rejeitar|ausente.")
        eleitor, escolha = item.split("=", 1)
        eleitor = _validar_terminal(eleitor.strip(), "nome do eleitor")
        escolha = escolha.strip().casefold()
        if eleitor in votos:
            raise ValueError(f"ERRO: eleitor repetido em --voto: {eleitor}.")
        if escolha not in ESCOLHAS_VOTO:
            raise ValueError(f"ERRO: voto inválido para {eleitor}: {escolha!r} (use aprovar, rejeitar ou ausente).")
        if eleitor not in permitidos:
            raise ValueError(f"ERRO: {eleitor!r} não é um Maestro diretamente conectado ao chamador.")
        votos[eleitor] = escolha
    return votos


def _avaliar_votos(votos: dict[str, str], irreversivel: bool) -> tuple[str, str]:
    aprovar = sum(1 for v in votos.values() if v == "aprovar")
    rejeitar = sum(1 for v in votos.values() if v == "rejeitar")
    if irreversivel:
        if aprovar == 3:
            return (
                "aprovado_conselho",
                "Resultado: unanimidade 3/3 aprovar; aprovação explícita do usuário ainda é obrigatória.",
            )
        return (
            "sem_unanimidade",
            f"Resultado: sem unanimidade ({aprovar}/3 aprovar; exige 3 de 3 e aprovação explícita do usuário).",
        )
    if aprovar >= 2:
        return "aprovado", f"Resultado: aprovado ({aprovar}/3 aprovar)."
    if rejeitar >= 2:
        return "rejeitado", f"Resultado: rejeitado ({rejeitar}/3 rejeitar)."
    return "sem_quorum", f"Resultado: sem quórum ({aprovar}/3 aprovar; exige 2 de 3)."


def _construir_parser() -> _ParserPT:
    ap = _ParserPT(
        prog="magi_pedido.py",
        description="Gerencia posse de pedidos, handoffs e votos do Conselho MAGI.",
        allow_abbrev=False,
        add_help=False,
    )
    ap.add_argument("-h", "--help", action="help", help="mostra esta ajuda e sai")
    ap.add_argument("--raiz", help="raiz do projeto")
    sub = ap.add_subparsers(dest="comando", required=True, metavar="COMANDO")

    def add_sub(nome: str, ajuda: str) -> _ParserPT:
        p = sub.add_parser(nome, help=ajuda, add_help=False)
        p.add_argument("--help", action="help", help="mostra esta ajuda e sai")
        return p

    p_assumir = add_sub("assumir", "assume a posse de um pedido")
    p_assumir.add_argument("id", help="identificador do pedido/rodada")

    p_oferecer = add_sub("oferecer", "registra oferta de handoff e imprime o comando maestri ask")
    p_oferecer.add_argument("id", help="identificador do pedido")
    p_oferecer.add_argument("--para", required=True, dest="destino", help="Maestro de destino")

    p_aceitar = add_sub("aceitar", "aceita uma oferta de handoff")
    p_aceitar.add_argument("id", help="identificador do pedido")
    p_aceitar.add_argument("--geracao", type=int, required=True, help="geração da oferta")

    p_cancelar = add_sub("cancelar", "cancela uma oferta de handoff pendente")
    p_cancelar.add_argument("id", help="identificador do pedido")
    p_cancelar.add_argument("--geracao", type=int, required=True, help="geração da oferta")

    p_voto = add_sub("voto", "registra voto do Conselho MAGI")
    p_voto.add_argument("id", help="identificador do pedido/rodada")
    p_voto.add_argument("--versao", type=int, required=True, help="versão da moção")
    p_voto.add_argument("--mocao", required=True, help="texto da moção")
    p_voto.add_argument("--voto", action="append", required=True, dest="votos",
                        help="voto no formato Maestro=aprovar|rejeitar|ausente (1 a 3)")
    p_voto.add_argument("--irreversivel", action="store_true", help="exige unanimidade 3/3 e aprovação do usuário")

    p_estado = add_sub("estado", "consulta o estado atual do pedido (somente leitura)")
    p_estado.add_argument("id", help="identificador do pedido")
    return ap


def executar(
    argv: list[str] | None = None,
    *,
    runner: RunnerList | None = None,
) -> tuple[int, list[str], list[str]]:
    """Executa um subcomando de magi_pedido e retorna (codigo, linhas_stdout, linhas_stderr)."""
    try:
        args = _construir_parser().parse_args(argv)
        _validar_id(args.id)
        raiz = resolver_raiz(args.raiz)

        if args.comando == "estado":
            atual = estado_claim(raiz, args.id)
            votos = [
                e for e in ler_diario(raiz)
                if e.get("tipo") == "voto_conselho" and e.get("rodada") == args.id
            ]
            if not atual and not votos:
                return 0, [f"Estado de {args.id}: sem registro."], []
            linhas = []
            if atual:
                extra = f" -> {atual['para']}" if atual.get("para") else ""
                linhas.append(
                    f"Estado de {args.id}: {atual['tipo']} | dono={atual['dono']}{extra} "
                    f"| geração={atual['geracao']} | rodada={atual['rodada']} | seq={atual['seq']}"
                )
            if votos:
                ultimo = votos[-1]
                if not isinstance(ultimo.get("irreversivel"), bool) or "versao" not in ultimo:
                    raise ValueError("ERRO: registro inválido no diário.")
                classe = "irreversível" if ultimo["irreversivel"] else "reversível"
                linhas.append(
                    f"Último voto: v{ultimo['versao']} | {classe} | resultado={ultimo.get('resultado')} "
                    f"| moção={ultimo.get('mocao')} | votos={ultimo.get('votos')} | seq={ultimo.get('seq')}"
                )
            return 0, linhas, []

        chamador, conectados, permitidos_voto = _obter_chamador(raiz, runner or _runner_padrao)

        if args.comando == "assumir":
            ev = claim(raiz, args.id, chamador, args.id)
            return 0, [
                f"Assumido {args.id} por {ev['dono']} (geração {ev['geracao']}, seq {ev['seq']})."
            ], []

        if args.comando == "oferecer":
            destino = _validar_terminal(args.destino.strip(), "destino")
            if destino == chamador or destino not in conectados:
                raise ValueError(
                    f"ERRO: destino {args.destino!r} deve ser outro Maestro diretamente conectado a {chamador}."
                )
            atual = estado_claim(raiz, args.id)
            if not atual:
                raise ConflitoClaim(f"Pedido {args.id!r} sem claim.")
            geracao = atual["geracao"] - 1 if atual["tipo"] == "handoff_oferta" else atual["geracao"]
            if geracao < 1:
                raise ConflitoClaim("Geração inválida para oferta.")
            ev = oferecer_handoff(raiz, args.id, chamador, geracao, destino)
            msg = f"{args.id} handoff g{ev['geracao']} {chamador} -> {destino}: .maestri/quadro/diario.jsonl"
            return 0, [f'maestri ask "{destino}" "{msg}"'], []

        if args.comando == "aceitar":
            if args.geracao < 1:
                raise ValueError("ERRO: --geracao deve ser >= 1.")
            ev = aceitar_handoff(raiz, args.id, chamador, args.geracao)
            return 0, [
                f"Aceito {args.id} por {ev['dono']} (geração {ev['geracao']}, rodada {ev['rodada']}, seq {ev['seq']})."
            ], []

        if args.comando == "cancelar":
            if args.geracao < 1:
                raise ValueError("ERRO: --geracao deve ser >= 1.")
            ev = cancelar_handoff(raiz, args.id, chamador, args.geracao)
            return 0, [
                f"Cancelado handoff de {args.id} por {ev['dono']} (geração {ev['geracao']}, seq {ev['seq']})."
            ], []

        if args.comando == "voto":
            if args.versao < 1 or not args.mocao.strip():
                raise ValueError("ERRO: --versao deve ser >= 1 e --mocao não pode ser vazia.")
            votos = _parsear_votos(args.votos, permitidos_voto)
            resultado, mensagem = _avaliar_votos(votos, args.irreversivel)
            ev = registrar_voto_conselho(
                raiz,
                por=chamador,
                rodada=args.id,
                versao=args.versao,
                mocao=args.mocao.strip(),
                irreversivel=bool(args.irreversivel),
                votos=votos,
                resultado=resultado,
            )
            return 0, [
                f"Voto registrado em {args.id} v{args.versao} (seq {ev['seq']}). {mensagem}"
            ], []
    except _AjudaSolicitada as exc:
        return 0, exc.texto.splitlines(), []
    except (ConflitoClaim, LockOcupado) as exc:
        return 3, [], [f"ERRO: {exc}"]
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
        return 2, [], [_formatar_erro_sistema(exc)]
    except ValueError as exc:
        texto = str(exc)
        return 2, [], [texto if texto.startswith("ERRO:") else f"ERRO: {texto}"]

    return 2, [], ["ERRO: comando inválido."]


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    codigo, saida, erro = executar(argv)
    for linha in saida:
        print(linha)
    for linha in erro:
        print(linha, file=sys.stderr)
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
