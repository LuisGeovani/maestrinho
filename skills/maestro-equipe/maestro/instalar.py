"""Prepara o kit do Maestro nesta máquina e imprime o comando do preset.

Uso:
    python instalar.py [--cli {claude,codex,agy}] [--modelo M] [--effort E]
                       [--nome NOME] [--raiz PASTA] [--pasta-papel PASTA] [--dry-run]

Para `--cli claude` (padrão), gera settings.gerado.json ao lado deste arquivo.
Para `--cli codex` e `--cli agy`, cria/atualiza a pasta de papel do Maestro
com instruções (`AGENTS.md` ou `.agents/rules/maestro.md`), hooks com `--cli`
escopados só à pasta do Maestro, e disponibiliza a skill (junction ou cópia)
sem sobrescrever pasta não relacionada.
"""
import argparse
import json
import os
import re
import shutil
import shlex
import subprocess
import sys
import tempfile
import uuid
from contextlib import suppress
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SKILL = AQUI.parent

DEFAULTS_CLI = {
    "claude": {"modelo": "opus", "effort": "medium", "nome": "Maestro"},
    "codex": {"modelo": "gpt-6.2-sol", "effort": "medium", "nome": "Maestro GPT"},
    "agy": {"modelo": "gemini-4-neon", "effort": "medium", "nome": "Maestro Gemini"},
}
PRESETS_MAGI = {
    "claude": ({"nome": "Melchior", "modelo": "opus", "effort": "medium"},),
    "agy": ({"nome": "Balthasar", "modelo": "gemini-4-neon", "effort": "medium"},),
    "codex": (
        {"nome": "Casper", "modelo": "gpt-6.3-astra", "effort": "medium"},
        {"nome": "Casper (fallback)", "modelo": "gpt-6.2-sol", "effort": "medium"},
    ),
}


def caminho(p: Path) -> str:
    return p.as_posix()  # barras normais funcionam no Windows e evitam escapes


def _hooks_para_cli(cli: str, python: str) -> dict:
    def comando(script: str, *flags: str) -> str:
        args = (python, caminho(AQUI / script))
        opcoes = (() if cli == "claude" else ("--cli", cli)) + flags
        if cli == "codex" and os.name == "nt":
            # PowerShell needs the call operator and otherwise maps exit 2 to 1.
            executavel, caminho_script = ("'" + arg.replace("'", "''") + "'" for arg in args)
            return f"& {executavel} {caminho_script} {' '.join(opcoes)}; exit $LASTEXITCODE"
        return " ".join([*(f'"{arg}"' for arg in args), *opcoes])

    inicio_cmd = comando("inicio.py", "--evento", "inicio")
    turno_cmd = comando("inicio.py", "--evento", "turno")
    guarda_cmd = comando("guarda.py")
    portao_cmd = comando("guarda.py", "--portao")

    if cli == "agy":
        hooks_inicio = {
            "SessionStart": [{"command": inicio_cmd, "timeout": 15}],
            "PreInvocation": [{"command": turno_cmd, "timeout": 15}],
        }
    else:
        hooks_inicio = {
            "SessionStart": [{
                "matcher": "startup|resume|clear|compact",
                "hooks": [{"type": "command", "command": inicio_cmd, "timeout": 15}],
            }],
            "UserPromptSubmit": [{
                "hooks": [{"type": "command", "command": turno_cmd, "timeout": 15}],
            }],
        }

    if cli == "agy":
        pre_matcher, post_matcher = "*", "run_command"
    else:
        pre_matcher, post_matcher = "*", "Bash|PowerShell"

    return {"hooks": {
        **hooks_inicio,
        "PreToolUse": [{
            "matcher": pre_matcher,
            "hooks": [{"type": "command", "command": portao_cmd, "timeout": 15}],
        }],
        "PostToolUse": [{
            "matcher": post_matcher,
            "hooks": [{"type": "command", "command": guarda_cmd, "timeout": 15}],
        }],
    }}


def _eh_link_ou_juncao(p: Path) -> bool:
    if p.is_symlink() or getattr(os.path, "isjunction", lambda _p: False)(p):
        return True
    if not p.exists():
        return False
    try:
        esperado = p.parent.resolve() / p.name
        return p.resolve() != esperado
    except OSError:
        return True


def _validar_destino_sem_escape(pasta_papel: Path, destino: Path) -> None:
    """Reject links/junctions inside the role folder that escape it."""
    base_res = pasta_papel.resolve()
    atual = pasta_papel
    for parte in destino.relative_to(pasta_papel).parts:
        atual = atual / parte
        if _eh_link_ou_juncao(atual):
            raise ValueError(f"destino escapa da pasta de papel por link/junção: {caminho(atual)}")
        if atual.exists():
            try:
                atual.resolve().relative_to(base_res)
            except ValueError as exc:
                raise ValueError(f"destino resolve fora da pasta de papel: {caminho(atual)}") from exc


def _validar_pasta_papel_maestro(pasta_papel: Path, cli: str) -> None:
    """Require positive Maestro ownership on an existing role folder and block link/junction escapes."""
    alvo = pasta_papel
    while not alvo.exists() and not _eh_link_ou_juncao(alvo) and alvo.parent != alvo:
        alvo = alvo.parent
    if _eh_link_ou_juncao(pasta_papel) or _eh_link_ou_juncao(alvo):
        raise ValueError(f"pasta de papel é ou atravessa link/junção (recusada): {caminho(pasta_papel)}")
    if not pasta_papel.exists():
        return
    if not pasta_papel.is_dir():
        raise ValueError(f"pasta de papel não é diretório: {caminho(pasta_papel)}")

    instr = pasta_papel / ("AGENTS.md" if cli == "codex" else ".agents/rules/maestro.md")
    hooks = pasta_papel / (".codex/hooks.json" if cli == "codex" else ".agents/hooks.json")
    for destino in (instr, instr.with_suffix(instr.suffix + ".bak"),
                    hooks, hooks.with_suffix(hooks.suffix + ".bak")):
        _validar_destino_sem_escape(pasta_papel, destino)

    marcadores_instr = ("# You are this team's Maestro in Maestri", "# Você é o Maestro")
    tem_instr_maestro = False
    if instr.exists():
        if not instr.is_file():
            raise ValueError(f"arquivo de instruções inválido em pasta existente: {caminho(instr)}")
        texto_instr = instr.read_text(encoding="utf-8", errors="replace")
        if not any(m in texto_instr for m in marcadores_instr):
            raise ValueError(f"pasta de papel existente pertence a outro papel/arquivo: {caminho(instr)}")
        tem_instr_maestro = True

    tem_hooks_maestro = False
    if hooks.exists():
        if not hooks.is_file():
            raise ValueError(f"arquivo de hooks inválido em pasta existente: {caminho(hooks)}")
        texto_hooks = hooks.read_text(encoding="utf-8", errors="replace")
        if "guarda.py" not in texto_hooks and "inicio.py" not in texto_hooks:
            raise ValueError(f"hooks existentes não pertencem ao kit do Maestro: {caminho(hooks)}")
        tem_hooks_maestro = True

    if not (tem_instr_maestro or tem_hooks_maestro):
        raise ValueError(
            f"pasta de papel existente sem identificação do Maestro (recusada): {caminho(pasta_papel)}"
        )


def _tokens_comando_hook(cmd: str) -> list[str]:
    tokens = []
    for bruto in re.findall(r'"([^"]+)"|\'([^\']+)\'|([^\s;&|]+)', cmd):
        tok = next((parte for parte in bruto if parte), "")
        if tok:
            tokens.append(tok.replace("\\", "/"))
    return tokens


def _eh_hook_gerenciado(entrada: dict) -> bool:
    cmd = entrada.get("command", "")
    if not isinstance(cmd, str) or not cmd.strip():
        return False
    conhecidos = set()
    for base in (AQUI, Path(__file__).resolve().parent):
        for nome in ("inicio.py", "guarda.py"):
            alvo = base / nome
            conhecidos.add(os.path.normcase(alvo.as_posix()))
            with suppress(OSError):
                conhecidos.add(os.path.normcase(alvo.resolve().as_posix()))
    for tok in _tokens_comando_hook(cmd):
        norm = os.path.normcase(tok)
        if norm.endswith(("/maestro-equipe/maestro/inicio.py", "/maestro-equipe/maestro/guarda.py")):
            return True
        if norm in conhecidos:
            return True
        if tok.lower().endswith(("inicio.py", "guarda.py")):
            with suppress(OSError):
                if os.path.normcase(Path(tok).resolve().as_posix()) in conhecidos:
                    return True
    return False


def _mesclar_hooks(anterior: str | None, novos_hooks: dict) -> str:
    try:
        doc = json.loads(anterior) if anterior else {}
    except json.JSONDecodeError:
        doc = {}
    if not isinstance(doc, dict):
        doc = {}
    hooks_atuais = doc.get("hooks")
    if not isinstance(hooks_atuais, dict):
        hooks_atuais = {}
    mesclados = {}
    for evento, regras in hooks_atuais.items():
        if not isinstance(regras, list):
            mesclados[evento] = regras
            continue
        limpas = []
        for regra in regras:
            if not isinstance(regra, dict):
                limpas.append(regra)
                continue
            if isinstance(regra.get("hooks"), list):
                restantes = [h for h in regra["hooks"] if not (isinstance(h, dict) and _eh_hook_gerenciado(h))]
                if restantes:
                    limpas.append({**regra, "hooks": restantes})
            elif not _eh_hook_gerenciado(regra):
                limpas.append(regra)
        if limpas:
            mesclados[evento] = limpas
    for evento, novas_regras in novos_hooks["hooks"].items():
        mesclados[evento] = [*mesclados.get(evento, []), *novas_regras]
    doc["hooks"] = mesclados
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def _gravar_texto(destino: Path, conteudo: str, *, dry_run: bool, rotulo: str,
                  pasta_papel: Path | None = None) -> None:
    if dry_run:
        print(f"Prévia de {rotulo}: {caminho(destino)}")
        print(conteudo, end="" if conteudo.endswith("\n") else "\n")
        return
    bak = destino.with_suffix(destino.suffix + ".bak")
    if pasta_papel is not None:
        _validar_destino_sem_escape(pasta_papel, destino)
        _validar_destino_sem_escape(pasta_papel, bak)
    elif _eh_link_ou_juncao(destino) or _eh_link_ou_juncao(bak):
        raise ValueError(f"destino ou backup é link/junção (recusado): {caminho(destino)}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        if destino.read_text(encoding="utf-8") == conteudo:
            print(f"J? configurado ({rotulo}): {caminho(destino)}")
            return
        shutil.copy2(destino, bak)
    destino.write_text(conteudo, encoding="utf-8", newline="\n")
    print(f"Gerado ({rotulo}): {caminho(destino)}")


def _destino_skill(cli: str) -> Path:
    if cli == "codex":
        codex_home = os.environ.get("CODEX_HOME")
        if codex_home:
            return Path(codex_home) / "skills" / "maestro-equipe"
        return Path.home() / ".agents" / "skills" / "maestro-equipe"
    return Path.home() / ".gemini" / "config" / "skills" / "maestro-equipe"


def _disponibilizar_skill(destino: Path, *, dry_run: bool) -> None:
    if dry_run:
        print(f"Prévia de skill: {caminho(destino)} -> {caminho(SKILL)}")
        return
    try:
        origem_res = SKILL.resolve()
        if destino.exists() or destino.is_symlink():
            if destino.resolve() == origem_res:
                print(f"Skill ok: {caminho(destino)}")
                return
            print(f"aviso: pasta de skill existente não relacionada mantida: {caminho(destino)}")
            return
        destino.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            res = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(destino), str(SKILL)],
                capture_output=True, text=True,
            )
            if res.returncode == 0 and destino.exists():
                print(f"Skill (junction): {caminho(destino)} -> {caminho(SKILL)}")
                return
        else:
            os.symlink(SKILL, destino, target_is_directory=True)
            print(f"Skill (symlink): {caminho(destino)} -> {caminho(SKILL)}")
            return
        shutil.copytree(SKILL, destino)
        print(f"Skill (cópia): {caminho(destino)}")
    except OSError as exc:
        print(f"aviso: não foi possível disponibilizar skill em {caminho(destino)}: {exc}")


def _comando_preset(cli: str, modelo: str, effort: str | None, destino_cfg: Path,
                    pasta_papel: Path) -> str:
    if cli == "claude":
        ef = f" --effort {effort}" if effort else ""
        return (
            f'claude --model {modelo}{ef} '
            f'--append-system-prompt-file "{caminho(AQUI / "sistema.md")}" '
            f'--settings "{caminho(destino_cfg)}"'
        )

    variaveis = ("MAESTRI_PIPE", "MAESTRI_TERMINAL_ID", "MAESTRI_WORKSPACE_ID",
                 "MAESTRI_DATA_DIR", "MAESTRI_CLI", "MAESTRO_PROJETO")
    if os.name == "nt":
        inicio = '$ws = (Get-Location).Path; $env:MAESTRO_PROJETO = $ws; '
        papel = "'" + caminho(pasta_papel).replace("'", "''") + "'"
        env = "$env:"
    else:
        inicio = 'ws=$(pwd -P); export MAESTRO_PROJETO="$ws"; '
        papel = shlex.quote(caminho(pasta_papel))
        env = "$"

    if cli == "codex":
        ef_flag = f" -c model_reasoning_effort={effort}" if effort else ""
        literal = "'" * 3  # TOML literal string preserves Windows backslashes and apostrophes.
        propagacao = " ".join(
            f"-c \"shell_environment_policy.set.{nome}={literal}{env}{nome}{literal}\""
            for nome in variaveis
        )
        return (
            f'{inicio}codex --no-alt-screen --cd {papel} --add-dir "$ws" '
            f'--model {modelo}{ef_flag} --dangerously-bypass-approvals-and-sandbox '
            f'{propagacao} --enable hooks -c web_search=disabled'
        )
    modelo_agy = f"{modelo}-{effort}" if effort else modelo
    agy_cmd = f'agy --model {modelo_agy} --dangerously-skip-permissions --add-dir "$ws"'
    if os.name == "nt":
        return f'{inicio}Set-Location -LiteralPath {papel}; if ($?) {{ {agy_cmd} }}'
    return f'{inicio}cd {papel} && {agy_cmd}'


def _gravar_preset(arquivo: Path, cli: str, nome: str, comando: str, sufixo: str) -> None:
    backup = arquivo.with_name(arquivo.name + sufixo)
    if _eh_link_ou_juncao(arquivo) or _eh_link_ou_juncao(backup):
        raise ValueError("prefer?ncias ou backup do preset s?o link/jun??o")
    anterior = arquivo.read_bytes()
    documento = json.loads(anterior.decode("utf-8-sig"))
    try:
        presets = documento["payload"]["agentPresets"]
    except (KeyError, TypeError) as exc:
        raise ValueError("prefer?ncias do Maestri sem payload.agentPresets") from exc
    if not isinstance(presets, list) or any(not isinstance(preset, dict) for preset in presets):
        raise ValueError("payload.agentPresets inv?lido")
    matches = [preset for preset in presets if preset.get("name") == nome]
    if len(matches) > 1:
        raise ValueError(f"mais de um preset com o nome {nome!r}")
    tipo, icone = {
        "claude": ("claude_code", "seal"),
        "codex": ("codex", "brain"),
        "agy": ("antigravity_cli", "sparkle"),
    }[cli]
    campos = {"agentType": tipo, "command": comando, "maestroMode": True, "isActive": True}
    if matches:
        preset = matches[0]
        if all(preset.get(chave) == valor for chave, valor in campos.items()):
            print(f"Preset j? cadastrado: {nome}")
            return
        preset.update(campos)
    else:
        presets.append({
            "id": str(uuid.uuid4()).upper(), "name": nome, "icon": icone,
            "startInChatMode": False, "codexDaemonMigration": "untouched", **campos,
        })

    if not backup.exists():
        with backup.open("xb") as copia:
            copia.write(anterior)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=arquivo.parent, delete=False) as gravacao:
            tmp = Path(gravacao.name)
            json.dump(documento, gravacao, ensure_ascii=False, indent=2)
            gravacao.write("\n")
        if arquivo.read_bytes() != anterior:
            raise ValueError("prefer?ncias mudaram durante a instala??o; tente novamente")
        os.replace(tmp, arquivo)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    print(f"Preset cadastrado: {nome} ({caminho(arquivo)})")
    print(f"Backup: {caminho(backup)}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cli", choices=("claude", "codex", "agy"), default="claude")
    ap.add_argument("--modelo", help="modelo padrão do Maestro para a CLI escolhida")
    ap.add_argument("--effort", help="effort explícito para incluir no comando")
    ap.add_argument("--nome", help="nome do preset no Maestri")
    ap.add_argument("--raiz", help="argumento legado; o preset usa o diret?rio de abertura")
    ap.add_argument("--pasta-papel", help="pasta de papel do Maestro (codex/agy)")
    ap.add_argument("--dry-run", action="store_true", help="imprime o que seria gerado sem gravar ou cadastrar")
    ap.add_argument("--somente-preset", action="store_true", help="cadastra o preset usando os arquivos do kit existente")
    ap.add_argument("--arquivo-presets", type=Path, help="preferences.json (padr?o: MAESTRI_DATA_DIR/preferences.json)")
    ap.add_argument("--sufixo-backup", default=".bak-instalar", help="sufixo do backup das prefer?ncias")
    args = ap.parse_args()
    if not args.sufixo_backup.startswith(".bak") or any(c in args.sufixo_backup for c in "/\\:"):
        ap.error("--sufixo-backup deve come?ar com .bak e ser um sufixo de arquivo")
    arquivo_presets = args.arquivo_presets
    if arquivo_presets is None and (dados_maestri := os.environ.get("MAESTRI_DATA_DIR")):
        arquivo_presets = Path(dados_maestri) / "preferences.json"
    if args.somente_preset and arquivo_presets is None and not args.dry_run:
        ap.error("--somente-preset requer --arquivo-presets ou MAESTRI_DATA_DIR")

    padrao = DEFAULTS_CLI[args.cli]
    modelo = args.modelo or padrao["modelo"]
    effort = args.effort if args.effort is not None else padrao["effort"]
    nome = args.nome or padrao["nome"]

    python = caminho(Path(sys.executable))
    novos_hooks = _hooks_para_cli(args.cli, python)
    settings_json = json.dumps(novos_hooks, indent=2, ensure_ascii=False) + "\n"

    pasta_papel_bruta = (
        Path(os.path.abspath(args.pasta_papel))
        if args.pasta_papel
        else Path.home() / ".maestri" / f"maestro-{'gpt' if args.cli == 'codex' else 'gemini'}"
    )

    if args.somente_preset:
        pasta_papel = pasta_papel_bruta.resolve()
        destino = {
            "claude": AQUI / "settings.gerado.json",
            "codex": pasta_papel / ".codex" / "hooks.json",
            "agy": pasta_papel / ".agents" / "hooks.json",
        }[args.cli]
        if not args.dry_run and not destino.is_file():
            print(f"erro: kit do Maestro ausente: {caminho(destino)}", file=sys.stderr)
            return 2
    elif args.cli == "claude":
        pasta_papel = pasta_papel_bruta.resolve()
        destino = AQUI / "settings.gerado.json"
        anterior = destino.read_text(encoding="utf-8") if (destino.exists() and not args.dry_run) else None
        settings_json = _mesclar_hooks(anterior, novos_hooks)
        if not args.dry_run:
            bak = destino.with_suffix(".json.bak")
            if _eh_link_ou_juncao(destino) or _eh_link_ou_juncao(bak):
                print(f"erro: destino ou backup é link/junção (recusado): {caminho(destino)}", file=sys.stderr)
                return 2
            if anterior is not None:
                if anterior != settings_json:
                    shutil.copy2(destino, bak)
            destino.write_text(settings_json, encoding="utf-8")
            print(f"Gerado: {caminho(destino)}")
        else:
            print(f"Prévia de settings: {caminho(destino)}")
            print(settings_json, end="")
    else:
        try:
            _validar_pasta_papel_maestro(pasta_papel_bruta, args.cli)
            pasta_papel = pasta_papel_bruta.resolve()
            sistema = (AQUI / "sistema.md").read_text(encoding="utf-8")
            if args.cli == "codex":
                _gravar_texto(pasta_papel / "AGENTS.md", sistema, dry_run=args.dry_run,
                              rotulo="instruções (AGENTS.md)", pasta_papel=pasta_papel)
                destino = pasta_papel / ".codex" / "hooks.json"
            else:
                _gravar_texto(pasta_papel / ".agents" / "rules" / "maestro.md", sistema,
                              dry_run=args.dry_run, rotulo="instruções (maestro.md)", pasta_papel=pasta_papel)
                destino = pasta_papel / ".agents" / "hooks.json"
            anterior = destino.read_text(encoding="utf-8") if destino.exists() else None
            settings_json = _mesclar_hooks(anterior, novos_hooks)
            _gravar_texto(destino, settings_json, dry_run=args.dry_run, rotulo="hooks", pasta_papel=pasta_papel)
        except ValueError as exc:
            print(f"erro: {exc}", file=sys.stderr)
            return 2
        _disponibilizar_skill(_destino_skill(args.cli), dry_run=args.dry_run)

    comando = _comando_preset(args.cli, modelo, effort, destino, pasta_papel)
    presets_alvo = [(nome, comando)]
    if not args.nome:
        for magi in PRESETS_MAGI[args.cli]:
            cmd_magi = _comando_preset(
                args.cli, args.modelo or magi["modelo"],
                args.effort if args.effort is not None else magi["effort"],
                destino, pasta_papel,
            )
            presets_alvo.append((magi["nome"], cmd_magi))

    print("\nComando do terminal do Maestro:")
    print(f"  {comando}")
    if arquivo_presets is not None and not args.dry_run:
        try:
            for nome_p, cmd_p in presets_alvo:
                _gravar_preset(arquivo_presets, args.cli, nome_p, cmd_p, args.sufixo_backup)
        except (ValueError, OSError) as exc:
            print(f"erro ao cadastrar preset: {exc}", file=sys.stderr)
            return 2
    else:
        print("\nCadastrar o preset a partir de um terminal Maestro:")
        for nome_p, cmd_p in presets_alvo:
            argumento = "'" + cmd_p.replace("'", "''") + "'" if os.name == "nt" else shlex.quote(cmd_p)
            print(f'  maestri preset create "{nome_p}" --command {argumento} --maestro on')
            if args.cli != "claude":
                print(f'  maestri preset set "{nome_p}" --command {argumento}')
    print("\nTestar o guarda: python " + caminho(AQUI / "guarda.py") + " --teste")
    return 0


if __name__ == "__main__":
    sys.exit(main())
