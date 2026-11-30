"""Hook SessionStart e estado local do início de sessão do Maestro."""
import hashlib
import json
import sys
from pathlib import Path

INVENTARIO = Path(__file__).resolve().parent.parent / "scripts" / "inventario.py"
COMANDO = f'python "{INVENTARIO.as_posix()}"'


def raiz(cwd):
    pasta = Path(cwd).resolve()
    return next(
        (p for p in (pasta, *pasta.parents)
         if (p / ".maestri").is_dir() or (p / ".git").exists()),
        pasta,
    )


def marcador(chamada, projeto):
    sessao = chamada.get("session_id")
    if not isinstance(sessao, str) or not sessao.strip():
        aviso = "AVISO do kit do Maestro: payload sem session_id; portão de início desativado.\n"
        sys.stderr.buffer.write(aviso.encode("utf-8"))
        return None
    chave = hashlib.sha256(sessao.encode("utf-8")).hexdigest()
    return projeto / ".maestri" / "sessoes-maestro" / chave


def main():
    chamada = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    projeto = raiz(chamada.get("cwd") or Path.cwd())
    estado = marcador(chamada, projeto)
    if estado is not None:
        estado.unlink(missing_ok=True)
    contexto = (
        "Início de sessão (sempre, antes do primeiro pedido)\n"
        "1. Carregue a skill `maestro-equipe`.\n"
        f"2. Rode `{COMANDO}` (scripts/inventario.py).\n"
        "3. Rode `maestri list` e leia a formação em `.maestri/equipe.md`."
    )
    if (projeto / "graphify-out").is_dir():
        contexto += (
            '\nPara localizar um arquivo ou conceito, use `graphify query "<termo>"` '
            '(somente leitura do grafo). Os despachos devem mandar os produtores usar o graphify.'
        )
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "SessionStart", "additionalContext": contexto,
    }}))


if __name__ == "__main__":
    main()
