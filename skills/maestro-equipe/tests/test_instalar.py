import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "maestro" / "instalar.py"


class TestInstalar(unittest.TestCase):
    def setUp(self):
        patch_env = patch.dict(os.environ)
        patch_env.start()
        self.addCleanup(patch_env.stop)
        os.environ.pop("MAESTRI_DATA_DIR", None)

    def test_tres_presets_coexistem_e_repeticao_preserva_backup_e_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            raiz = Path(temp)
            arquivo = raiz / "preferences.json"
            original = b'{"payload":{"agentPresets":[{"name":"Shell","id":"shell"}],"other":true},"schemaVersion":1}'
            arquivo.write_bytes(original)
            for hooks in ("claude/settings.gerado.json", "codex/.codex/hooks.json", "agy/.agents/hooks.json"):
                destino = raiz / hooks
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_text("{}", encoding="utf-8")
            instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
            instalar["main"].__globals__["AQUI"] = raiz / "claude"
            backup = arquivo.with_name(arquivo.name + ".bak-MST-T6")
            for cli in ("claude", "codex", "agy", "codex"):
                args = [str(SCRIPT), "--cli", cli, "--raiz", str(raiz),
                        "--pasta-papel", str(raiz / cli), "--somente-preset",
                        "--sufixo-backup", ".bak-MST-T6"]
                with patch.dict(os.environ, {"MAESTRI_DATA_DIR": str(raiz)}), \
                     patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
                    self.assertEqual(instalar["main"](), 0)
                if cli == "agy":
                    primeira_versao = arquivo.read_bytes()
            self.assertEqual(arquivo.read_bytes(), primeira_versao)
            self.assertEqual(backup.read_bytes(), original)
            dados = json.loads(primeira_versao)["payload"]
            self.assertTrue(dados["other"])
            shell, *maestros = dados["agentPresets"]
            self.assertEqual(shell, {"name": "Shell", "id": "shell"})
            self.assertEqual(
                [p["name"] for p in maestros],
                ["Maestro", "Melchior", "Maestro GPT", "Casper", "Casper (fallback)", "Maestro Gemini", "Balthasar"],
            )
            self.assertEqual(len({p["id"] for p in maestros}), 7)
            self.assertTrue(all(p["isActive"] and p["maestroMode"] for p in maestros))
            self.assertEqual(maestros[3]["agentType"], "codex")
            self.assertIn("--model gpt-6.3-astra", maestros[3]["command"])
            self.assertIn("--model gpt-6.2-sol", maestros[4]["command"])
            self.assertEqual(maestros[6]["agentType"], "antigravity_cli")

    def test_dry_run_imprime_sem_gravar_ou_chamar_subprocess(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        saida = io.StringIO()
        with patch.object(sys, "argv", [str(SCRIPT), "--dry-run"]), \
             patch.dict(os.environ, {"MAESTRO_PROJETO": str(SCRIPT.parents[1])}), \
             patch.object(Path, "write_text") as gravar, \
             patch.object(Path, "open") as abrir_path, \
             patch("builtins.open") as abrir_builtin, \
             patch.object(subprocess, "run") as executar, \
             redirect_stdout(saida):
            self.assertEqual(instalar["main"](), 0)

        texto = saida.getvalue()
        caminho = SCRIPT.parent.as_posix()
        self.assertIn(
            f'claude --model opus --effort medium --append-system-prompt-file "{caminho}/sistema.md" '
            f'--settings "{caminho}/settings.gerado.json"',
            texto,
        )
        self.assertIn('maestri preset create "Maestro"', texto)
        self.assertIn("--effort medium", texto)
        gravar.assert_not_called()
        abrir_path.assert_not_called()
        abrir_builtin.assert_not_called()
        executar.assert_not_called()
        self.assertIn("PreToolUse", texto)
        self.assertIn("guarda.py", texto)

    def test_instalacao_normal_grava_settings_com_effort_padrao(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        with tempfile.TemporaryDirectory() as temp:
            destino = Path(temp) / "settings.gerado.json"
            saida = io.StringIO()
            instalar["main"].__globals__["AQUI"] = Path(temp)
            with patch.object(sys, "argv", [str(SCRIPT)]), \
                 patch.object(instalar["Path"], "write_text", autospec=True) as gravar, \
                 redirect_stdout(saida):
                self.assertEqual(instalar["main"](), 0)
            self.assertEqual(gravar.call_count, 1)
            self.assertEqual(gravar.call_args.args[0], destino)
            self.assertIn('"PreToolUse"', gravar.call_args.args[1])
            comando = next(line.strip() for line in saida.getvalue().splitlines()
                           if line.strip().startswith("claude --model"))
            self.assertIn("--effort medium", comando)

    def test_atualiza_hooks_sem_duplicar_e_preserva_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            pasta = Path(temp)
            instalador = pasta / SCRIPT.name
            shutil.copy2(SCRIPT, instalador)
            shutil.copy2(SCRIPT.parent / "inicio.py", pasta / "inicio.py")
            shutil.copy2(SCRIPT.parent.parent / "scripts" / "bastao.py", pasta / "bastao.py")
            destino = pasta / "settings.gerado.json"
            anterior = '{"hooks": {"PreToolUse": []}}'
            destino.write_text(anterior, encoding="utf-8")
            resultados = []
            for _ in range(2):
                subprocess.run([sys.executable, str(instalador)], cwd=pasta,
                               capture_output=True, check=True)
                resultados.append(destino.read_bytes())

            self.assertEqual(resultados[0], resultados[1])
            hooks = json.loads(resultados[0])["hooks"]
            self.assertEqual(set(hooks), {"PreToolUse", "PostToolUse", "SessionStart", "UserPromptSubmit"})
            for regras in hooks.values():
                self.assertEqual(len(regras), 1)
                self.assertEqual(len(regras[0]["hooks"]), 1)
            self.assertTrue(hooks["PreToolUse"][0]["hooks"][0]["command"].endswith(" --portao"))
            self.assertEqual(hooks["PostToolUse"][0]["matcher"], "Bash|PowerShell")
            inicio = hooks["SessionStart"][0]
            self.assertEqual(inicio["matcher"], "startup|resume|clear|compact")
            self.assertIn("inicio.py", inicio["hooks"][0]["command"])
            self.assertIn("--evento inicio", inicio["hooks"][0]["command"])
            self.assertIn("--evento turno", hooks["UserPromptSubmit"][0]["hooks"][0]["command"])
            self.assertEqual(destino.with_suffix(".json.bak").read_text(encoding="utf-8"), anterior)

    def test_effort_explicito_aparece_no_comando(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        saida = io.StringIO()
        with patch.object(sys, "argv", [str(SCRIPT), "--effort", "high"]), \
             patch.object(Path, "write_text"), redirect_stdout(saida):
            self.assertEqual(instalar["main"](), 0)
        comando = next(line.strip() for line in saida.getvalue().splitlines()
                       if line.strip().startswith("claude --model"))
        self.assertIn("--effort high", comando)

    def test_dry_run_codex_e_agy_imprimem_arquivos_e_presets_sem_gravar(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        with tempfile.TemporaryDirectory() as temp:
            raiz = Path(temp) / "proj"
            casa = Path(temp) / "home"
            for cli, modelo, preset, arq_instr, arq_hook, arq_skill in (
                ("codex", "gpt-6.2-sol", "Maestro GPT", "AGENTS.md", ".codex/hooks.json", ".agents/skills/maestro-equipe"),
                ("agy", "gemini-4-neon-medium", "Maestro Gemini", ".agents/rules/maestro.md", ".agents/hooks.json", ".gemini/config/skills/maestro-equipe"),
            ):
                with self.subTest(cli=cli):
                    saida = io.StringIO()
                    env = {k: v for k, v in os.environ.items() if k != "CODEX_HOME"}
                    with patch.dict(os.environ, env, clear=True), \
                         patch.object(Path, "home", return_value=casa), \
                         patch.object(sys, "argv", [str(SCRIPT), "--cli", cli, "--raiz", str(raiz), "--dry-run"]), \
                         patch.object(Path, "write_text") as gravar, \
                         patch.object(subprocess, "run") as executar, \
                         redirect_stdout(saida):
                        self.assertEqual(instalar["main"](), 0)
                    texto = saida.getvalue()
                    self.assertIn(arq_instr, texto)
                    self.assertIn(arq_hook, texto)
                    self.assertIn(arq_skill, texto)
                    self.assertIn(f"--cli {cli}", texto)
                    self.assertIn(modelo, texto)
                    if cli == "codex":
                        self.assertIn("model_reasoning_effort=medium", texto)
                        self.assertIn("--dangerously-bypass-approvals-and-sandbox", texto)
                        self.assertIn("--enable hooks", texto)
                        self.assertNotIn("--sandbox workspace-write", texto)
                        self.assertNotIn("--ask-for-approval on-request", texto)
                    self.assertNotIn("maestro-ativo.md", texto)
                    self.assertNotIn("passar_bastao.py", texto)
                    self.assertIn("retomar.py", texto)
                    self.assertIn("magi_pedido.py", texto)
                    self.assertIn("80%", texto)
                    self.assertIn("consulta N4:", texto)
                    self.assertIn(f'maestri preset create "{preset}"', texto)
                    if cli == "agy":
                        self.assertIn("maestro-gemini", next(
                            l for l in texto.splitlines() if f'maestri preset create "{preset}"' in l
                        ))
                    gravar.assert_not_called()
                    executar.assert_not_called()
                    self.assertFalse(raiz.exists())
                    self.assertFalse(casa.exists())

    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell.exe"), "requer Windows PowerShell")
    def test_presets_globais_usam_workspace_de_abertura_e_preservam_variaveis(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            pasta_papel = base / "Maestro global"
            pasta_papel.mkdir()
            var_pipe = r"\\.\pipe\maestri-probe"
            env = {**os.environ, "MAESTRI_PIPE": var_pipe}
            for cli, binario in (("codex", "codex"), ("agy", "agy")):
                comando = instalar["_comando_preset"](cli, "modelo", "medium", base / "hooks.json", pasta_papel)
                self.assertIn('--add-dir "$ws"', comando)
                self.assertIn("$env:MAESTRO_PROJETO = $ws", comando)
                fake = (
                    f'function {binario} {{ '
                    '@{cwd=(Get-Location).Path; workspace=$env:MAESTRO_PROJETO; '
                    'argumentos=@($args)} | ConvertTo-Json -Compress }; '
                )
                for nome in ("Projeto A", "Projeto d'Agua"):
                    raiz = base / nome
                    raiz.mkdir(exist_ok=True)
                    self.assertNotIn(str(raiz), comando)
                    resultado = subprocess.run(
                        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", fake + comando],
                        cwd=raiz, env=env, capture_output=True, timeout=15,
                    )
                    self.assertEqual(resultado.returncode, 0, resultado.stderr)
                    dados = json.loads(resultado.stdout)
                    self.assertEqual(Path(dados["workspace"]).resolve(), raiz.resolve())
                    args = dados["argumentos"]
                    self.assertEqual(Path(args[args.index("--add-dir") + 1]).resolve(), raiz.resolve())
                    if cli == "codex":
                        self.assertEqual(Path(args[args.index("--cd") + 1]).resolve(), pasta_papel.resolve())
                        regras = [tomllib.loads(arg)["shell_environment_policy"]["set"]
                                  for arg in args if arg.startswith("shell_environment_policy.set.")]
                        valores = {chave: valor for regra in regras for chave, valor in regra.items()}
                        self.assertEqual(valores["MAESTRI_PIPE"], var_pipe)
                        self.assertEqual(valores["MAESTRO_PROJETO"], dados["workspace"])
                        for variavel in ("MAESTRI_TERMINAL_ID", "MAESTRI_WORKSPACE_ID",
                                         "MAESTRI_DATA_DIR", "MAESTRI_CLI"):
                            self.assertTrue(any(a.startswith(f"shell_environment_policy.set.{variavel}=")
                                                for a in args))
                    else:
                        self.assertEqual(Path(dados["cwd"]).resolve(), pasta_papel.resolve())
                        self.assertIn("--dangerously-skip-permissions", args)

    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell.exe"), "requer Windows PowerShell")
    def test_hooks_codex_executam_no_powershell_e_preservam_exit_code(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        comandos = instalar["_hooks_para_cli"]("codex", Path(sys.executable).as_posix())["hooks"]
        casos = (
            ("SessionStart", {}, 0),
            ("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "git status --short"}}, 0),
            ("PreToolUse", {"tool_name": "unknown_probe_tool", "tool_input": {}}, 2),
        )
        with tempfile.TemporaryDirectory() as temp:
            for evento, entrada, esperado in casos:
                with self.subTest(evento=evento, esperado=esperado):
                    payload = {"cwd": temp, "session_id": "installer-test",
                               "hook_event_name": evento, **entrada}
                    comando = comandos[evento][0]["hooks"][0]["command"]
                    resultado = subprocess.run(
                        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", comando],
                        cwd=temp, input=json.dumps(payload).encode("utf-8"), capture_output=True,
                        timeout=15,
                    )
                    self.assertEqual(resultado.returncode, esperado, resultado.stderr)
                    if evento == "SessionStart":
                        saida = json.loads(resultado.stdout)
                        self.assertEqual(saida["hookSpecificOutput"]["hookEventName"], evento)
                    if esperado == 2:
                        self.assertIn(b"unknown_probe_tool", resultado.stderr)
                    else:
                        self.assertEqual(resultado.stderr, b"")

    def test_instalacao_codex_e_agy_em_pasta_temporaria_e_nao_sobrescreve_skill(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        sistema_txt = (SCRIPT.parent / "sistema.md").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as temp:
            raiz = Path(temp) / "proj"
            casa = Path(temp) / "home"
            raiz.mkdir()
            casa.mkdir()
            env = {k: v for k, v in os.environ.items() if k != "CODEX_HOME"}

            # Codex install in temp dir + temp home
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(Path, "home", return_value=casa), \
                 patch.object(sys, "argv", [str(SCRIPT), "--cli", "codex", "--raiz", str(raiz)]), \
                 redirect_stdout(io.StringIO()):
                self.assertEqual(instalar["main"](), 0)

            papel_codex = casa / ".maestri" / "maestro-gpt"
            self.assertEqual((papel_codex / "AGENTS.md").read_text(encoding="utf-8"), sistema_txt)
            hooks_codex = json.loads((papel_codex / ".codex" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
            self.assertEqual(hooks_codex["SessionStart"][0]["matcher"], "startup|resume|clear|compact")
            self.assertIn("--cli codex --evento inicio", hooks_codex["SessionStart"][0]["hooks"][0]["command"])
            self.assertIn("--cli codex --evento turno", hooks_codex["UserPromptSubmit"][0]["hooks"][0]["command"])
            self.assertEqual(hooks_codex["PreToolUse"][0]["matcher"], "*")
            self.assertIn("--cli codex --portao", hooks_codex["PreToolUse"][0]["hooks"][0]["command"])
            self.assertEqual(hooks_codex["PostToolUse"][0]["matcher"], "Bash|PowerShell")
            self.assertIn("--cli codex", hooks_codex["PostToolUse"][0]["hooks"][0]["command"])
            self.assertTrue((casa / ".agents" / "skills" / "maestro-equipe" / "SKILL.md").is_file())

            # Unrelated existing folder for agy skill must NOT be overwritten
            skill_agy = casa / ".gemini" / "config" / "skills" / "maestro-equipe"
            skill_agy.mkdir(parents=True)
            marcador = skill_agy / "CUSTOM.txt"
            marcador.write_text("nao apagar", encoding="utf-8")

            saida_agy = io.StringIO()
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(Path, "home", return_value=casa), \
                 patch.object(sys, "argv", [str(SCRIPT), "--cli", "agy", "--raiz", str(raiz)]), \
                 redirect_stdout(saida_agy):
                self.assertEqual(instalar["main"](), 0)

            papel_agy = casa / ".maestri" / "maestro-gemini"
            self.assertEqual((papel_agy / ".agents" / "rules" / "maestro.md").read_text(encoding="utf-8"), sistema_txt)
            hooks_agy = json.loads((papel_agy / ".agents" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
            self.assertEqual(len(hooks_agy["SessionStart"]), 1)
            self.assertNotIn("matcher", hooks_agy["SessionStart"][0])
            self.assertNotIn("hooks", hooks_agy["SessionStart"][0])
            self.assertIn("--cli agy --evento inicio", hooks_agy["SessionStart"][0]["command"])
            self.assertEqual(len(hooks_agy["PreInvocation"]), 1)
            self.assertIn("--cli agy --evento turno", hooks_agy["PreInvocation"][0]["command"])
            self.assertEqual(hooks_agy["PreToolUse"][0]["matcher"], "*")
            self.assertIn("--cli agy --portao", hooks_agy["PreToolUse"][0]["hooks"][0]["command"])
            self.assertEqual(hooks_agy["PostToolUse"][0]["matcher"], "run_command")
            self.assertIn("--cli agy", hooks_agy["PostToolUse"][0]["hooks"][0]["command"])
            self.assertEqual(marcador.read_text(encoding="utf-8"), "nao apagar")
            self.assertIn("não relacionada mantida", saida_agy.getvalue())

    def test_recusa_pasta_papel_existente_nao_maestro_e_aceita_maestro(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        with tempfile.TemporaryDirectory() as temp:
            raiz = Path(temp) / "proj"
            casa = Path(temp) / "home"
            produtor = raiz / ".maestri" / "roles" / "produtor-1"
            produtor.mkdir(parents=True)
            (produtor / "AGENTS.md").write_text("Você é Cinza, produtor.", encoding="utf-8")

            # Existing producer role must be refused in both normal and dry-run modes
            for extra in ([], ["--dry-run"]):
                stderr = io.StringIO()
                with patch.object(Path, "home", return_value=casa), \
                     patch.object(sys, "argv", [str(SCRIPT), "--cli", "codex", "--raiz", str(raiz),
                                                "--pasta-papel", str(produtor), *extra]), \
                     patch("sys.stderr", stderr):
                    self.assertNotEqual(instalar["main"](), 0)
                self.assertIn("outro papel", stderr.getvalue())
            self.assertEqual((produtor / "AGENTS.md").read_text(encoding="utf-8"), "Você é Cinza, produtor.")
            self.assertFalse((produtor / ".codex").exists())

            # Empty unrelated directory (e.g. .maestri/roles) must also be refused
            roles_dir = raiz / ".maestri" / "roles"
            stderr_vazio = io.StringIO()
            with patch.object(Path, "home", return_value=casa), \
                 patch.object(sys, "argv", [str(SCRIPT), "--cli", "codex", "--raiz", str(raiz),
                                            "--pasta-papel", str(roles_dir), "--dry-run"]), \
                 patch("sys.stderr", stderr_vazio):
                self.assertNotEqual(instalar["main"](), 0)
            self.assertIn("sem identificação", stderr_vazio.getvalue())

            # Fresh Maestro role folder installs and subsequent re-run updates cleanly
            maestro_dir = casa / ".maestri" / "maestro-gpt"
            with patch.object(Path, "home", return_value=casa), \
                 patch.object(sys, "argv", [str(SCRIPT), "--cli", "codex", "--raiz", str(raiz)]), \
                 redirect_stdout(io.StringIO()):
                self.assertEqual(instalar["main"](), 0)
            hooks = maestro_dir / ".codex" / "hooks.json"
            antes = hooks.stat().st_mtime_ns
            outra_raiz = Path(temp) / "outro projeto"
            with patch.object(Path, "home", return_value=casa), \
                 patch.object(sys, "argv", [str(SCRIPT), "--cli", "codex", "--raiz", str(outra_raiz)]), \
                 redirect_stdout(io.StringIO()):
                self.assertEqual(instalar["main"](), 0)
            self.assertEqual(hooks.stat().st_mtime_ns, antes)
            self.assertFalse(outra_raiz.exists())

    def _criar_link_dir(self, link: Path, alvo: Path) -> None:
        if os.name == "nt":
            res = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(alvo)],
                capture_output=True, text=True,
            )
            if res.returncode != 0:
                self.skipTest(f"OS recusou criação de junção: {res.stderr.strip() or res.stdout.strip()}")
            return
        try:
            os.symlink(alvo, link, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"OS recusou criação de symlink de diretório: {exc}")

    def test_recusa_link_ou_juncao_escapando_pasta_papel(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        with tempfile.TemporaryDirectory() as temp:
            raiz = Path(temp) / "proj"
            casa = Path(temp) / "home"
            fora = Path(temp) / "fora"
            fora.mkdir()
            (fora / "AGENTS.md").write_text("# You are this team's Maestro in Maestri\n", encoding="utf-8")

            # 1. Explicit role path is itself a real link/junction (must fail even with --dry-run)
            atalho = raiz / ".maestri" / "role-link"
            atalho.parent.mkdir(parents=True)
            self._criar_link_dir(atalho, fora)
            for extra in ([], ["--dry-run"]):
                stderr = io.StringIO()
                with patch.object(Path, "home", return_value=casa), \
                     patch.object(sys, "argv", [str(SCRIPT), "--cli", "codex", "--raiz", str(raiz),
                                                "--pasta-papel", str(atalho), *extra]), \
                     patch("sys.stderr", stderr):
                    self.assertNotEqual(instalar["main"](), 0)
                self.assertIn("link/junção", stderr.getvalue())
            self.assertFalse((fora / ".codex").exists())

            # 2. Component inside role folder is a real link/junction escaping to 'fora'
            maestro_dir = raiz / ".maestri" / "maestro-gemini"
            maestro_dir.mkdir(parents=True)
            self._criar_link_dir(maestro_dir / ".agents", fora)
            stderr_comp = io.StringIO()
            with patch.object(Path, "home", return_value=casa), \
                 patch.object(sys, "argv", [str(SCRIPT), "--cli", "agy", "--raiz", str(raiz),
                                            "--pasta-papel", str(maestro_dir)]), \
                 patch("sys.stderr", stderr_comp):
                self.assertNotEqual(instalar["main"](), 0)
            self.assertIn("link/junção", stderr_comp.getvalue())
            self.assertFalse((fora / "hooks.json").exists())

    def test_recusa_bak_como_symlink(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        with tempfile.TemporaryDirectory() as temp:
            raiz = Path(temp) / "proj"
            casa = Path(temp) / "home"
            fora = Path(temp) / "fora"
            fora.mkdir()
            alvo_fora = fora / "vazou.bak"
            alvo_fora.write_text("intacto", encoding="utf-8")

            maestro_dir = casa / ".maestri" / "maestro-gpt"
            (maestro_dir / ".codex").mkdir(parents=True)
            (maestro_dir / "AGENTS.md").write_text("# You are this team's Maestro in Maestri\n", encoding="utf-8")
            (maestro_dir / ".codex" / "hooks.json").write_text('{"hooks": "guarda.py"}', encoding="utf-8")
            bak_link = maestro_dir / ".codex" / "hooks.json.bak"
            try:
                os.symlink(alvo_fora, bak_link)
            except OSError as exc:
                self.skipTest(f"OS recusou criação de symlink de arquivo: {exc}")

            stderr = io.StringIO()
            with patch.object(Path, "home", return_value=casa), \
                 patch.object(sys, "argv", [str(SCRIPT), "--cli", "codex", "--raiz", str(raiz),
                                            "--pasta-papel", str(maestro_dir)]), \
                 patch("sys.stderr", stderr):
                self.assertNotEqual(instalar["main"](), 0)
            self.assertIn("link/junção", stderr.getvalue())
            self.assertEqual(alvo_fora.read_text(encoding="utf-8"), "intacto")

    def test_mescla_preserva_hooks_customizados_do_usuario_em_duas_instalacoes(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            casa = base / "home"
            raiz = base / "proj"
            raiz.mkdir()

            # Claude: settings.gerado.json com hooks customizados
            claude_dir = base / "claude"
            claude_dir.mkdir()
            claude_cfg = claude_dir / "settings.gerado.json"
            claude_cfg.write_text(json.dumps({
                "permissions": {"allow": ["Read"]},
                "hooks": {
                    "Notification": [{"matcher": "*", "hooks": [{"type": "command", "command": "echo notify"}]}],
                    "PreToolUse": [{"matcher": "Write", "hooks": [{"type": "command", "command": "echo custom-pre"}]}],
                },
            }), encoding="utf-8")
            instalar["main"].__globals__["AQUI"] = claude_dir
            try:
                for _ in range(2):
                    with patch.object(sys, "argv", [str(SCRIPT), "--cli", "claude"]):
                        with redirect_stdout(io.StringIO()):
                            self.assertEqual(instalar["main"](), 0)
            finally:
                instalar["main"].__globals__["AQUI"] = SCRIPT.parent

            dados_claude = json.loads(claude_cfg.read_text(encoding="utf-8"))
            self.assertEqual(dados_claude["permissions"], {"allow": ["Read"]})
            self.assertEqual(dados_claude["hooks"]["Notification"][0]["hooks"][0]["command"], "echo notify")
            self.assertEqual(len(dados_claude["hooks"]["PreToolUse"]), 2)
            self.assertEqual(dados_claude["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo custom-pre")

            # Codex & agy: hooks customizados (incl. homônimos inicio.py/guarda.py do usuário) preservados em 2 instalações
            user_inicio = f'python "{(base / "meu-hook" / "inicio.py").as_posix()}"'
            user_guarda = f'python "{(base / "meu-hook" / "guarda.py").as_posix()}"'
            kit_antigo_inicio = f'python "{(SCRIPT.parent / "inicio.py").as_posix()}" --cli'
            for cli, rel_hooks, rel_instr in (
                ("codex", ".codex/hooks.json", "AGENTS.md"),
                ("agy", ".agents/hooks.json", ".agents/rules/maestro.md"),
            ):
                papel = casa / ".maestri" / f"maestro-{'gpt' if cli == 'codex' else 'gemini'}"
                (papel / rel_hooks).parent.mkdir(parents=True, exist_ok=True)
                (papel / rel_instr).parent.mkdir(parents=True, exist_ok=True)
                (papel / rel_instr).write_text("# You are this team's Maestro in Maestri\n", encoding="utf-8")
                custom = (
                    {"SessionStart": [{"command": f"{kit_antigo_inicio} agy", "timeout": 15}, {"command": user_inicio}],
                     "Notification": [{"command": "echo custom-agy"}],
                     "PreInvocation": [{"command": user_guarda}]}
                    if cli == "agy" else
                    {"SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": f"{kit_antigo_inicio} codex"}, {"type": "command", "command": user_inicio}]}],
                     "Notification": [{"matcher": "*", "hooks": [{"type": "command", "command": "echo custom-codex"}]}],
                     "PreToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": user_guarda}]}]}
                )
                (papel / rel_hooks).write_text(json.dumps({"hooks": custom}), encoding="utf-8")
                env = {k: v for k, v in os.environ.items() if k != "CODEX_HOME"}
                for _ in range(2):
                    with patch.dict(os.environ, env, clear=True), \
                         patch.object(Path, "home", return_value=casa), \
                         patch.object(sys, "argv", [str(SCRIPT), "--cli", cli, "--raiz", str(raiz)]), \
                         redirect_stdout(io.StringIO()):
                        self.assertEqual(instalar["main"](), 0)
                lido = json.loads((papel / rel_hooks).read_text(encoding="utf-8"))["hooks"]
                self.assertIn("Notification", lido)
                if cli == "agy":
                    self.assertEqual([h["command"] for h in lido["SessionStart"] if "maestro/inicio.py" not in h["command"]],
                                     [user_inicio])
                    self.assertEqual([h["command"] for h in lido["PreInvocation"] if "maestro/inicio.py" not in h["command"]],
                                     [user_guarda])
                    self.assertEqual(sum(1 for h in lido["PreInvocation"] if "maestro/inicio.py" in h["command"]), 1)
                else:
                    self.assertEqual(lido["SessionStart"][0]["hooks"][0]["command"], user_inicio)
                    self.assertEqual(len(lido["PreToolUse"]), 2)
                    self.assertEqual(lido["PreToolUse"][0]["hooks"][0]["command"], user_guarda)
                self.assertTrue((papel / rel_hooks).with_suffix(".json.bak").is_file())


if __name__ == "__main__":
    unittest.main()
