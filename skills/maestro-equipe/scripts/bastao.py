"""Leitura, validação e escrita atômica do bastão do Conselho de Maestros."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

CAMINHO_BASTAO_REL = ".maestri/quadro/maestro-ativo.md"
ARQUIVO_BASTAO = Path(".maestri") / "quadro" / "maestro-ativo.md"

ERRO_BASTAO_INVALIDO = f"ERRO: bastão inválido ou ilegível em {CAMINHO_BASTAO_REL}."
ERRO_IDENTIDADE_MAESTRO = "ERRO: identidade do Maestro não confirmada pelo maestri list."

_RE_GERACAO = re.compile(r"^[1-9][0-9]*$")
_RE_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def caminho_bastao(raiz: Path) -> Path:
    """Retorna o caminho completo do arquivo de bastão na raiz informada."""
    return Path(raiz) / ARQUIVO_BASTAO


def resolver_raiz(
    raiz_arg: str | Path | None = None, cwd: str | Path | None = None
) -> Path:
    """Resolve a raiz do projeto (--raiz, MAESTRO_PROJETO, git top-level ou busca por .maestri/)."""
    if raiz_arg:
        return Path(raiz_arg).resolve()
    env_proj = os.environ.get("MAESTRO_PROJETO", "").strip()
    if env_proj:
        cand = Path(env_proj)
        if cand.is_dir():
            return cand.resolve()
    base = Path(cwd).resolve() if cwd is not None else Path.cwd().resolve()
    p = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=base,
        capture_output=True,
    )
    if p.returncode == 0:
        topo = p.stdout.decode("utf-8", "replace").strip()
        if topo:
            return Path(topo).resolve()
    try:
        home = Path.home().resolve()
    except RuntimeError:
        home = None
    for pasta in (base, *base.parents):
        if home is not None and pasta == home:
            continue
        if (pasta / ".maestri").is_dir():
            return pasta
    return base


def maestros_na_listagem(texto: str) -> tuple[str | None, bool, set[str]]:
    """Extrai (you_nome, you_eh_maestro, nomes_maestro) a partir da saída de `maestri list`."""
    you_nome: str | None = None
    you_eh_maestro = False
    maestros: set[str] = set()
    secao = ""
    for linha in texto.splitlines():
        if re.match(r"^\S.*:\s*$", linha):
            secao = linha.strip().rstrip(":").casefold()
            continue
        if not re.match(r'^\s*-\s+name:\s*"', linha):
            continue
        m = re.search(r'name:\s*"([^"]+)"', linha)
        if not m:
            continue
        nome = m.group(1)
        campos = re.sub(r'"(?:\\.|[^"\\])*"', '""', linha)
        eh_maestro = bool(re.search(r",\s*maestro:\s*true\s*(?:,|$)", campos))
        if eh_maestro:
            maestros.add(nome)
        if secao == "you" and you_nome is None:
            you_nome = nome
            you_eh_maestro = eh_maestro
    return you_nome, you_eh_maestro, maestros


def nome_valido(nome: str, maestros_validos: set[str] | None = None) -> bool:
    """Valida se o nome do terminal é não vazio, de uma linha e sem caracteres de controle."""
    if not nome or nome != nome.strip() or nome == "-":
        return False
    if any(ord(c) < 32 or ord(c) == 127 for c in nome):
        return False
    if maestros_validos is not None and nome not in maestros_validos:
        return False
    return True


def parsear_bastao(conteudo: bytes | str, *, maestros_validos: set[str] | None = None) -> dict:
    """Valida e interpreta o conteúdo v1 do bastão; lança ValueError em qualquer desvio."""
    if isinstance(conteudo, bytes):
        if conteudo.startswith(b"\xef\xbb\xbf"):
            raise ValueError(ERRO_BASTAO_INVALIDO)
        try:
            texto = conteudo.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(ERRO_BASTAO_INVALIDO) from exc
    else:
        texto = conteudo
        if texto.startswith("\ufeff"):
            raise ValueError(ERRO_BASTAO_INVALIDO)

    if "\r" in texto or not texto.endswith("\n"):
        raise ValueError(ERRO_BASTAO_INVALIDO)

    linhas = texto[:-1].split("\n")
    if len(linhas) != 5:
        raise ValueError(ERRO_BASTAO_INVALIDO)

    if linhas[0] != "Versão: 1":
        raise ValueError(ERRO_BASTAO_INVALIDO)
    if not linhas[1].startswith("Ativo: "):
        raise ValueError(ERRO_BASTAO_INVALIDO)
    if not linhas[2].startswith("Anterior: "):
        raise ValueError(ERRO_BASTAO_INVALIDO)
    if not linhas[3].startswith("Geração: "):
        raise ValueError(ERRO_BASTAO_INVALIDO)
    if not linhas[4].startswith("Atualizado em: "):
        raise ValueError(ERRO_BASTAO_INVALIDO)

    ativo = linhas[1][len("Ativo: "):]
    anterior = linhas[2][len("Anterior: "):]
    geracao_str = linhas[3][len("Geração: "):]
    atualizado_em = linhas[4][len("Atualizado em: "):]

    if not nome_valido(ativo, maestros_validos):
        raise ValueError(ERRO_BASTAO_INVALIDO)
    if not _RE_GERACAO.match(geracao_str):
        raise ValueError(ERRO_BASTAO_INVALIDO)
    geracao = int(geracao_str)

    if geracao == 1:
        if anterior != "-":
            raise ValueError(ERRO_BASTAO_INVALIDO)
    else:
        if not nome_valido(anterior, maestros_validos) or anterior == ativo:
            raise ValueError(ERRO_BASTAO_INVALIDO)

    if not _RE_UTC.match(atualizado_em):
        raise ValueError(ERRO_BASTAO_INVALIDO)
    try:
        datetime.strptime(atualizado_em, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise ValueError(ERRO_BASTAO_INVALIDO) from exc

    return {
        "versao": 1,
        "ativo": ativo,
        "anterior": anterior,
        "geracao": geracao,
        "atualizado_em": atualizado_em,
    }


def ler_bastao(raiz: Path, *, maestros_validos: set[str] | None = None) -> dict | None:
    """Lê o bastão da raiz; retorna None somente se ausente (link quebrado ou erro recusa)."""
    arq = caminho_bastao(raiz)
    if not arq.exists():
        if arq.is_symlink():
            raise ValueError(ERRO_BASTAO_INVALIDO)
        return None
    try:
        bruto = arq.read_bytes()
    except OSError as exc:
        raise ValueError(ERRO_BASTAO_INVALIDO) from exc
    return parsear_bastao(bruto, maestros_validos=maestros_validos)


def formatar_bastao(
    ativo: str, anterior: str, geracao: int, atualizado_em: str | None = None
) -> str:
    """Formata o conteúdo v1 de 5 linhas com LF final."""
    if atualizado_em is None:
        atualizado_em = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        f"Versão: 1\n"
        f"Ativo: {ativo}\n"
        f"Anterior: {anterior}\n"
        f"Geração: {geracao}\n"
        f"Atualizado em: {atualizado_em}\n"
    )


def escrever_atomico(caminho: Path, conteudo: str) -> None:
    """Grava arquivo UTF-8 sem BOM com LF via arquivo temporário no mesmo diretório e os.replace."""
    caminho = Path(caminho)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=caminho.parent,
            prefix=f".{caminho.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(conteudo)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, caminho)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
