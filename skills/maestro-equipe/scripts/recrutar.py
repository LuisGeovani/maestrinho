"""Recruta um terminal Maestri usando o modelo e o effort escolhidos na tarefa."""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import inventario


FIXTURE_ENV = "MAESTRI_RECRUTAR_PRESETS_FIXTURE"


class ErroRecrutar(ValueError):
    pass


def _command_from_section(texto):
    comando = inventario.comando_preset(texto)
    if not comando:
        raise ErroRecrutar("saída do preset sem campo Command:")
    return comando


def _preset_fixture(path, nome):
    try:
        linhas = Path(path).read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        raise ErroRecrutar(f"não foi possível ler fixture de presets: {exc}") from exc

    inicio = None
    secao = []
    for linha in linhas:
        m = re.match(r"^Preset:\s*(.*?)\s*$", linha, re.I)
        if m:
            if inicio == nome:
                break
            inicio = m.group(1)
            secao = [linha]
        elif inicio is not None:
            secao.append(linha)
    if inicio != nome:
        raise ErroRecrutar(f'preset "{nome}" não encontrado na fixture')
    return _command_from_section("\n".join(secao))


def _preset_command(nome):
    fixture = os.environ.get(FIXTURE_ENV)
    if fixture:
        return _preset_fixture(fixture, nome)
    try:
        proc = subprocess.run(
            ["maestri", "preset", "show", nome],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ErroRecrutar(f'falha ao consultar `maestri preset show "{nome}"`: {exc}') from exc
    if proc.returncode:
        detalhe = (proc.stderr or proc.stdout or "sem detalhe").strip()
        raise ErroRecrutar(
            f'`maestri preset show "{nome}"` falhou (código {proc.returncode}): {detalhe}'
        )
    try:
        return _command_from_section(proc.stdout)
    except ErroRecrutar as exc:
        raise ErroRecrutar(f'`maestri preset show "{nome}"`: {exc}') from exc


def _effort_conhecido(modelo, effort):
    if not effort or effort != effort.lower():
        return False
    agrupado = inventario.agrupar_por_effort([f"{modelo}-{effort}"])
    return agrupado == [f"{modelo}[{effort}]"]


def _validar_codex(modelo, effort):
    try:
        modelos = inventario.modelos_codex_cache()
    except (OSError, ValueError) as exc:
        raise ErroRecrutar(f"não foi possível ler os níveis Codex de inventario.py: {exc}") from exc
    item = next((m for m in modelos if m.get("slug") == modelo and m.get("visibility") != "hide"), None)
    if not item:
        raise ErroRecrutar(f'modelo Codex "{modelo}" não está disponível nos dados de inventario.py')
    niveis = {
        nivel.get("effort")
        for nivel in item.get("supported_reasoning_levels", [])
        if nivel.get("effort")
    }
    if effort not in niveis:
        disponiveis = ", ".join(sorted(niveis)) or "nenhum informado"
        raise ErroRecrutar(f'effort "{effort}" não disponível para {modelo}; níveis: {disponiveis}')


def _dados_agy(modelo):
    exe = shutil.which("agy") or "agy"
    dados = inventario.modelos_agy(exe)
    if dados.startswith("falhou (") or dados == "nenhum":
        raise ErroRecrutar(f"não foi possível validar o modelo Antigravity com inventario.py: {dados}")
    for item in dados.split(", "):
        if item == modelo:
            return set(), False
        if item.startswith(modelo + "[") and item.endswith("]"):
            return set(item[len(modelo) + 1:-1].split(",")), True
    raise ErroRecrutar(f'modelo Antigravity "{modelo}" não está disponível nos dados de inventario.py')


def _comando_ferramenta(ferramenta, modelo, effort):
    if ferramenta == "claude":
        if not _effort_conhecido(modelo, effort):
            raise ErroRecrutar(f'effort "{effort}" inválido segundo inventario.py')
        return f"claude --model {modelo} --effort {effort} --add-dir ../../.."

    if ferramenta == "codex":
        _validar_codex(modelo, effort)
        base = _preset_command("Codex")
        if not re.match(r"^codex(?:\s|$)", base):
            raise ErroRecrutar('o preset "Codex" não começa com o comando codex')
        bloco_maestri = re.sub(r"^codex\s*", "", base, count=1).strip()
        comando = f"codex -m {modelo} -c model_reasoning_effort={effort} --add-dir ../../.."
        return f"{comando} {bloco_maestri}" if bloco_maestri else comando

    if ferramenta == "agy":
        if not _effort_conhecido(modelo, effort):
            raise ErroRecrutar(f'effort "{effort}" inválido segundo inventario.py')
        niveis, tem_variante = _dados_agy(modelo)
        if tem_variante and effort not in niveis:
            disponiveis = ", ".join(sorted(niveis)) or "nenhum informado"
            raise ErroRecrutar(f'effort "{effort}" não disponível para {modelo}; níveis: {disponiveis}')
        modelo_agy = f"{modelo}-{effort}" if tem_variante else modelo
        return f"agy --model {modelo_agy} --dangerously-skip-permissions --add-dir ../../.."

    if ferramenta == "opencode":
        if effort is not None:
            raise ErroRecrutar("OpenCode Gratis não aceita --effort")
        return _preset_command("OpenCode Gratis")

    raise ErroRecrutar(f"ferramenta inválida: {ferramenta}")


def _argumentos_recruit(nome, comando, conta=None, papel=None, replace=False):
    args = ["maestri", "recruit", nome, "--command", comando]
    if papel:
        args.extend(["--role", papel])
    if conta:
        args.extend(["--account", conta])
    if replace:
        args.extend(["--replace", nome])
    return args


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nome")
    parser.add_argument("--ferramenta", required=True, choices=("claude", "codex", "agy", "opencode"))
    parser.add_argument("--modelo", required=True, help="ID base do modelo")
    parser.add_argument("--effort", help="nível do modelo; omitido em OpenCode Gratis")
    parser.add_argument("--conta", metavar="A")
    parser.add_argument("--papel", metavar="R")
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    if args.ferramenta != "opencode" and not args.effort:
        parser.error("--effort é obrigatório para claude, codex e agy")
    try:
        comando = _comando_ferramenta(args.ferramenta, args.modelo, args.effort)
        chamada = _argumentos_recruit(args.nome, comando, args.conta, args.papel, args.replace)
    except ErroRecrutar as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        inicio = f'maestri recruit "{args.nome.replace(chr(34), chr(92) + chr(34))}"'
        print(f"{inicio} {subprocess.list2cmdline(chamada[3:])}")
        return 0
    try:
        proc = subprocess.run(chamada, check=False)
    except OSError as exc:
        print(f"erro ao executar maestri recruit: {exc}", file=sys.stderr)
        return 2
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
