"""Liga explicitamente os três Maestros MAGI e os produtores do andar atual."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from magi_estado import (
    parsear_listagem as _parsear_listagem_s1,
    resolver_raiz,
)

NOMES_MAESTRO_CONHECIDOS = frozenset(
    {
        "melchior",
        "balthasar",
        "casper",
        "maestro",
        "maestro gpt",
        "maestro gemini",
    }
)

_RE_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_RE_SECAO = re.compile(r"^\S.*:\s*$")
_RE_BAND = re.compile(r'^(\s*)-\s+band:\s*"((?:\\.|[^"\\])*)"(.*)$')
_RE_DIRETO = re.compile(r'^(\s*)-\s+name:\s*"((?:\\.|[^"\\])*)"(.*)$')
_RE_ANINHADO = re.compile(r'^(\s*)[⎿└]\s*agent:\s*"((?:\\.|[^"\\])*)"(.*)$')
_RE_ASPAS = re.compile(r'"(?:\\.|[^"\\])*"')
_RE_MAESTRO_TRUE = re.compile(r",\s*maestro:\s*true\s*(?:,|$)")


@dataclass(frozen=True)
class NoListagem:
    """Representa um agente listado em `maestri list`."""

    nome: str
    eh_maestro: bool
    direto: bool
    pai: str | None = None
    em_band: bool = False


@dataclass
class TopologiaListagem:
    """Estrutura extraída da saída de `maestri list`."""

    you_nome: str | None
    you_eh_maestro: bool
    nos: list[NoListagem] = field(default_factory=list)
    maestros: set[str] = field(default_factory=set)
    produtores: set[str] = field(default_factory=set)
    cordas_existentes: set[tuple[str, str]] = field(default_factory=set)
    conexoes_diretas: set[str] = field(default_factory=set)
    remotos_excluidos: set[str] = field(default_factory=set)
    zero_cordas_you: bool = False


@dataclass(frozen=True)
class ResultadoConnect:
    """Resultado da execução de `maestri connect`."""

    origem: str
    destino: str
    ok: bool
    returncode: int
    saida: str
    erro_sem_conexao: bool = False


RunnerMaestri = Callable[[list[str], Path], tuple[int, str, str]]


def _eh_nome_maestro(nome: str, flag_maestro: bool) -> bool:
    return flag_maestro or nome.strip().casefold() in NOMES_MAESTRO_CONHECIDOS


def _eh_endereco_remoto(nome: str) -> bool:
    return "@" in nome


def _par_canonico(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def _tem_flag_maestro(linha: str) -> bool:
    campos = _RE_ASPAS.sub('""', linha)
    return bool(_RE_MAESTRO_TRUE.search(campos))


def _decodificar_nome(bruto: str) -> str:
    try:
        return json.loads(f'"{bruto}"')
    except json.JSONDecodeError:
        return bruto.replace('\\"', '"').replace("\\\\", "\\")


def _formatar_argv(args: list[str]) -> str:
    return json.dumps(args, ensure_ascii=False)


def parsear_listagem(texto: str) -> TopologiaListagem:
    """Interpreta `maestri list`, rastreando contêineres (band vs direto) e indentação."""
    limpo = _RE_ANSI.sub("", texto)
    s1 = _parsear_listagem_s1(limpo)
    you_nome: str | None = s1.you
    # F5: caller identity strictly requires `maestro: true` from S1 (`s1.you_maestro`).
    you_eh_maestro: bool = s1.you_maestro

    nos: list[NoListagem] = []
    maestros: set[str] = set()
    todos_locais: set[str] = set()
    remotos_excluidos: set[str] = set()
    cordas: set[tuple[str, str]] = set()
    diretos: set[str] = set()

    secao = ""
    band_indent: int | None = None
    agente_atual: str | None = None
    agente_indent: int = -1

    for linha in limpo.splitlines():
        if _RE_SECAO.match(linha):
            secao = linha.strip().rstrip(":").casefold()
            band_indent = None
            agente_atual = None
            agente_indent = -1
            continue

        if secao != "connected agents":
            continue

        m_band = _RE_BAND.match(linha)
        if m_band:
            indent = len(m_band.group(1))
            band_indent = indent
            agente_atual = None
            agente_indent = -1
            continue

        m_dir = _RE_DIRETO.match(linha)
        if m_dir:
            indent = len(m_dir.group(1))
            if band_indent is not None and indent <= band_indent:
                band_indent = None
            if indent <= agente_indent:
                agente_atual = None
                agente_indent = -1

            nome = _decodificar_nome(m_dir.group(2))
            if _eh_endereco_remoto(nome):
                remotos_excluidos.add(nome)
                agente_atual = None
                agente_indent = -1
                continue

            em_band = band_indent is not None and indent > band_indent
            eh_m = _eh_nome_maestro(nome, _tem_flag_maestro(linha))
            nos.append(
                NoListagem(
                    nome=nome,
                    eh_maestro=eh_m,
                    direto=not em_band,
                    pai=None if em_band else you_nome,
                    em_band=em_band,
                )
            )
            todos_locais.add(nome)
            if eh_m:
                maestros.add(nome)
            if not em_band:
                diretos.add(nome)
                if you_nome:
                    cordas.add(_par_canonico(you_nome, nome))
            agente_atual = nome
            agente_indent = indent
            continue

        m_ani = _RE_ANINHADO.match(linha)
        if m_ani:
            indent = len(m_ani.group(1))
            if agente_atual is None or indent <= agente_indent:
                continue
            nome = _decodificar_nome(m_ani.group(2))
            if _eh_endereco_remoto(nome):
                remotos_excluidos.add(nome)
                continue
            eh_m = _eh_nome_maestro(nome, _tem_flag_maestro(linha))
            nos.append(
                NoListagem(
                    nome=nome,
                    eh_maestro=eh_m,
                    direto=False,
                    pai=agente_atual,
                    em_band=band_indent is not None,
                )
            )
            todos_locais.add(nome)
            if eh_m:
                maestros.add(nome)
            cordas.add(_par_canonico(agente_atual, nome))

    if you_nome:
        if _eh_endereco_remoto(you_nome):
            remotos_excluidos.add(you_nome)
        else:
            todos_locais.add(you_nome)
            if you_eh_maestro:
                maestros.add(you_nome)

    produtores = todos_locais - maestros
    zero_cordas_you = len(diretos) == 0 and not any(n.em_band for n in nos)

    return TopologiaListagem(
        you_nome=you_nome,
        you_eh_maestro=you_eh_maestro,
        nos=nos,
        maestros=maestros,
        produtores=produtores,
        cordas_existentes=cordas,
        conexoes_diretas=diretos,
        remotos_excluidos=remotos_excluidos,
        zero_cordas_you=zero_cordas_you,
    )


def planejar_cordas(topo: TopologiaListagem) -> list[tuple[str, str]]:
    """Calcula as cordas explícitas faltantes (Maestro<->Maestro e Maestro<->Produtor)."""
    faltantes: list[tuple[str, str]] = []
    maestros_ord = sorted(
        topo.maestros,
        key=lambda n: (0 if n == topo.you_nome else 1, n.casefold(), n),
    )

    # Maestro <-> Maestro
    for i, m1 in enumerate(maestros_ord):
        for m2 in maestros_ord[i + 1 :]:
            if _par_canonico(m1, m2) not in topo.cordas_existentes:
                faltantes.append((m1, m2))

    # Maestro <-> Produtor (nunca cria bands nem Produtor <-> Produtor)
    produtores_ord = sorted(topo.produtores, key=lambda n: (n.casefold(), n))
    for maestro in maestros_ord:
        for prod in produtores_ord:
            if _par_canonico(maestro, prod) not in topo.cordas_existentes:
                faltantes.append((maestro, prod))

    return faltantes


def diagnosticar_topologia(topo: TopologiaListagem) -> list[str]:
    """Retorna diagnósticos sobre identidade, escopo e Maestros sem cordas."""
    diagnosticos: list[str] = []
    if not topo.you_nome or not topo.you_eh_maestro:
        diagnosticos.append(
            f"DIAGNOSTICO: chamador '{topo.you_nome or '-'}' não é um Maestro confirmado (maestro: true) no maestri list; "
            "--aplicar será recusado."
        )
    if topo.you_nome and topo.zero_cordas_you and not topo.conexoes_diretas:
        diagnosticos.append(
            f"DIAGNOSTICO: Maestro '{topo.you_nome}' está com zero cordas (sem agentes conectados). "
            "Ligue ao menos um nó na tela do Maestri (botão Connect ou partitura MAGI) ou peça a um Maestro já conectado para ligar este terminal."
        )
    elif len(topo.maestros) < 3:
        visiveis = ", ".join(sorted(topo.maestros)) or "nenhum"
        diagnosticos.append(
            f"DIAGNOSTICO: apenas {len(topo.maestros)} Maestro(s) visível(is) no maestri list ({visiveis}). "
            "Se houver outro Maestro no andar com zero cordas ou isolado desta árvore, ligue-o na tela ou por um Maestro já conectado."
        )
    if topo.remotos_excluidos:
        remotos = ", ".join(sorted(topo.remotos_excluidos))
        diagnosticos.append(
            f"AVISO (escopo): endpoint(s) remoto(s) excluído(s) do plano do andar atual: {remotos}."
        )
    return diagnosticos


def maestri_exe() -> str:
    """Localiza o executável `maestri` no PATH ou em MAESTRI_CLI."""
    exe = shutil.which("maestri") or os.environ.get("MAESTRI_CLI")
    if not exe:
        raise FileNotFoundError("ERRO: maestri não encontrado no PATH nem em MAESTRI_CLI.")
    return exe


def runner_padrao(args: list[str], cwd: Path) -> tuple[int, str, str]:
    """Executa o CLI `maestri` com subprocesso em UTF-8."""
    exe = maestri_exe()
    proc = subprocess.run(
        [exe, *args],
        cwd=cwd,
        capture_output=True,
        stdin=subprocess.DEVNULL,
    )
    stdout = proc.stdout.decode("utf-8", "replace")
    stderr = proc.stderr.decode("utf-8", "replace")
    return proc.returncode, stdout, stderr


def executar_montagem(
    *,
    aplicar: bool = False,
    raiz: Path | None = None,
    runner: RunnerMaestri | None = None,
    emit: Callable[[str], None] | None = None,
) -> tuple[int, list[str]]:
    """Executa o fluxo completo de `montar_magi.py` e retorna (exit_code, linhas_saida)."""
    raiz_res = resolver_raiz(raiz)
    executar = runner or runner_padrao

    try:
        rc, stdout, stderr = executar(["list"], raiz_res)
    except OSError as exc:
        return 2, [f"ERRO ao executar maestri list: {exc}"]

    if rc != 0:
        detalhe = (stderr or stdout).strip()
        return 2, [f"ERRO em maestri list (código {rc}): {detalhe}"]

    topo = parsear_listagem(stdout)
    diagnosticos = diagnosticar_topologia(topo)
    faltantes = planejar_cordas(topo)
    bloqueios_criticos = [d for d in diagnosticos if d.startswith("DIAGNOSTICO:")]

    linhas: list[str] = []

    def registrar(linha: str) -> None:
        linhas.append(linha)
        if emit is not None:
            emit(linha)

    registrar(f"RAIZ: {raiz_res}")
    registrar(f"YOU: {topo.you_nome or '-'} (maestro={'sim' if topo.you_eh_maestro else 'não'})")
    registrar(f"MAESTROS ({len(topo.maestros)}): {', '.join(sorted(topo.maestros)) or '-'}")
    registrar(f"PRODUTORES ({len(topo.produtores)}): {', '.join(sorted(topo.produtores)) or '-'}")
    for diag in diagnosticos:
        registrar(diag)

    if not faltantes:
        if bloqueios_criticos:
            registrar("PLANO: nenhuma corda planejável com a visibilidade atual.")
            return 1, linhas
        registrar("PLANO: nenhuma corda faltante (tudo ligado).")
        return 0, linhas

    modo_label = "--aplicar" if aplicar else "--mostrar"
    registrar(f"PLANO ({modo_label}, {len(faltantes)} corda(s) faltante(s)):")
    for origem, destino in faltantes:
        registrar(f"  {_formatar_argv(['maestri', 'connect', origem, destino])}")

    if not aplicar:
        return 1, linhas

    if not topo.you_nome or not topo.you_eh_maestro:
        registrar("APLICACAO: recusada porque o chamador não é um Maestro confirmado (maestro: true).")
        return 1, linhas

    if topo.zero_cordas_you:
        registrar("APLICACAO: abortada porque o Maestro chamador tem zero cordas.")
        return 1, linhas

    ligadas: list[tuple[str, str]] = []
    falhas: list[ResultadoConnect] = []

    for origem, destino in faltantes:
        argv_cmd = _formatar_argv(["maestri", "connect", origem, destino])
        try:
            c_rc, c_out, c_err = executar(["connect", origem, destino], raiz_res)
        except OSError as exc:
            erro_linha = f"ERRO ao executar {argv_cmd}: {exc}"
            linhas.append(erro_linha)
            return 2, linhas

        combinado = "\n".join(p for p in (c_err.strip(), c_out.strip()) if p)
        if c_rc == 0:
            ligadas.append((origem, destino))
            registrar(f"LIGADA: {argv_cmd}")
        else:
            sem_conexao = "no connection to" in combinado.casefold()
            res = ResultadoConnect(
                origem=origem,
                destino=destino,
                ok=False,
                returncode=c_rc,
                saida=combinado,
                erro_sem_conexao=sem_conexao,
            )
            falhas.append(res)
            if sem_conexao:
                registrar(
                    f"FALHA: {argv_cmd} -> {combinado} "
                    "| O chamador não alcança uma das pontas; apenas um Maestro já ligado às duas pontas ou o usuário pode corrigir."
                )
            else:
                registrar(f"FALHA: {argv_cmd} (código {c_rc}): {combinado}")

    registrar(f"RESUMO: {len(ligadas)} ligada(s), {len(falhas)} falha(s).")
    codigo = 0 if not falhas and not bloqueios_criticos else 1
    return codigo, linhas


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(
        description="Liga explicitamente os Maestros MAGI e produtores no andar atual (sem bands)."
    )
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument("--mostrar", action="store_true", help="apenas exibe o plano (padrão)")
    modo.add_argument("--aplicar", action="store_true", help="executa os maestri connect faltantes")
    ap.add_argument("--raiz", help="raiz do projeto")
    args = ap.parse_args(argv)

    try:
        codigo, linhas = executar_montagem(
            aplicar=args.aplicar,
            raiz=Path(args.raiz) if args.raiz else None,
            emit=lambda linha: print(linha, flush=True),
        )
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if codigo == 2 and linhas:
        print(linhas[-1], file=sys.stderr)
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
