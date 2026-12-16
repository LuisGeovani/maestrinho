"""Hook SessionStart e estado local do início de sessão do Maestro."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

_SKILL = Path(__file__).resolve().parent.parent
_SCRIPTS = _SKILL / "scripts"

INVENTARIO = _SCRIPTS / "inventario.py"
EXEMPLOS = _SKILL / "references" / "exemplos.md"
BATCH = _SCRIPTS / "maestri_batch.py"
COMANDO = f'python "{INVENTARIO.as_posix()}"'


def parser_cli():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli", choices=("claude", "codex", "agy"), default="claude")
    return parser


def normalizar_sessao(chamada, cli):
    if cli != "agy":
        return chamada
    return {
        **chamada,
        "session_id": chamada.get("conversationId"),
        "hook_event_name": chamada.get("hookEventName"),
    }


def raiz(cwd):
    if _SCRIPTS.is_dir() and str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    from bastao import resolver_raiz
    return resolver_raiz(cwd=cwd)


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


def main():
    cli = parser_cli().parse_args().cli
    chamada = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    chamada = normalizar_sessao(chamada, cli)
    projeto = raiz(chamada.get("cwd") or Path.cwd())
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
    if cli == "agy":
        saida = {"injectSteps": [{"systemMessage": {"systemMessage": contexto}}]}
    else:
        saida = {"hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": contexto,
        }}
    print(json.dumps(saida))


if __name__ == "__main__":
    main()
