"""Prepara o kit do Maestro nesta máquina e imprime o comando do preset.

Uso:
    python instalar.py [--modelo opus] [--effort EFFORT (opcional; omitido por padrão)] [--nome Maestro]

Gera settings.gerado.json (ao lado deste arquivo) com os hooks do kit
apontando para os scripts com caminhos absolutos, e imprime:
- o comando do terminal do Maestro (claude com --append-system-prompt-file e --settings);
- a linha `maestri preset create` para cadastrar o preset com o modo Maestro ligado.
Não altera nada fora desta pasta. Rode de novo se mover a skill de lugar.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def caminho(p: Path) -> str:
    return p.as_posix()  # barras normais funcionam no Windows e evitam escapes


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default="opus")
    ap.add_argument("--effort", help="effort explícito para incluir no comando")
    ap.add_argument("--nome", default="Maestro")
    ap.add_argument("--dry-run", action="store_true", help="imprime o que seria gerado sem gravar ou cadastrar")
    args = ap.parse_args()

    python = caminho(Path(sys.executable))
    eventos = {
        "SessionStart": ("startup|resume|clear|compact", "inicio.py"),
        "PreToolUse": ("*", "guarda.py"),
        "PostToolUse": ("Bash|PowerShell", "guarda.py"),
    }
    settings = {"hooks": {
        evento: [{
            "matcher": matcher,
            "hooks": [{
                "type": "command",
                "command": f'"{python}" "{caminho(AQUI / script)}"'
                + (" --portao" if evento == "PreToolUse" else ""),
                "timeout": 15,
            }],
        }]
        for evento, (matcher, script) in eventos.items()
    }}
    destino = AQUI / "settings.gerado.json"
    settings_json = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"
    if not args.dry_run:
        if destino.exists():
            if destino.read_text(encoding="utf-8") != settings_json:
                shutil.copy2(destino, destino.with_suffix(".json.bak"))
        destino.write_text(settings_json, encoding="utf-8")

    effort = f" --effort {args.effort}" if args.effort else ""
    comando = (
        f'claude --model {args.modelo}{effort} '
        f'--append-system-prompt-file "{caminho(AQUI / "sistema.md")}" '
        f'--settings "{caminho(destino)}"'
    )
    if args.dry_run:
        print(f"Prévia de settings: {caminho(destino)}")
        print(settings_json, end="")
    else:
        print(f"Gerado: {caminho(destino)}")
    print("\nComando do terminal do Maestro:")
    print(f"  {comando}")
    print("\nCadastrar o preset (rode num terminal com o modo Maestro ligado, ou peça ao usuário):")
    linha_preset = f'maestri preset create "{args.nome}" --command ' + repr(comando) + " --maestro on"
    print(f"  {linha_preset}")
    print("\nTestar o guarda: python " + caminho(AQUI / "guarda.py") + " --teste")
    return 0


if __name__ == "__main__":
    sys.exit(main())

