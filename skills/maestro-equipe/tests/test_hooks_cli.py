import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1]
KIT = SKILL / "maestro"
CLIS = ("claude", "codex", "agy")
INVENTARIO = f'python "{(SKILL / "scripts" / "inventario.py").as_posix()}"'


def payload(cli, cwd, evento, nome=None, entrada=None, **extras):
    # Wire examples from the CLI hook references with sanitized session/tool IDs.
    if cli == "agy":
        chamada = {"hookEventName": evento, "conversationId": "conv-123",
                   "workspacePaths": [str(cwd)], "cwd": str(cwd)}
        if nome is not None:
            chamada["toolCall"] = {"id": "toolu_01", "name": nome, "args": entrada}
        return {**chamada, **extras}
    chamada = {"hook_event_name": evento, "session_id": "session-123", "cwd": str(cwd)}
    if nome is not None:
        chamada.update(tool_name=nome, tool_input=entrada, tool_use_id="toolu_01")
    if cli == "codex" and nome is not None:
        chamada["turn_id"] = "turn-123"
    return {**chamada, **extras}


def shell(cli, comando):
    if cli == "agy":
        return "run_command", {"CommandLine": comando, "WaitMsBeforeAsync": 5000}
    nome = "PowerShell" if cli == "claude" and os.name == "nt" else "Bash"
    return nome, {"command": comando}


class TestHooksCli(unittest.TestCase):
    def hook(self, cli, cwd, evento, nome=None, entrada=None, *, portao=False, **extras):
        script = "inicio.py" if evento == "SessionStart" else "guarda.py"
        cmd = [sys.executable, str(KIT / script), "--cli", cli]
        if portao:
            cmd.append("--portao")
        return subprocess.run(
            cmd, input=json.dumps(payload(cli, cwd, evento, nome, entrada, **extras)),
            capture_output=True, encoding="utf-8", env={**os.environ, "MAESTRO_GUARDA": ""},
        )

    def assert_decisao(self, resultado, cli, permitir):
        if cli == "agy":
            self.assertEqual(resultado.returncode, 0, resultado.stderr)
            saida = json.loads(resultado.stdout)
            self.assertEqual(saida["decision"], "allow" if permitir else "deny")
            if not permitir:
                self.assertIn("BLOQUEADO pelo kit do Maestro", saida["reason"])
                self.assertNotIn("errorMessage", saida)
        else:
            self.assertEqual(resultado.returncode, 0 if permitir else 2, resultado.stderr)
            if not permitir:
                self.assertIn("BLOQUEADO pelo kit do Maestro", resultado.stderr)

    def test_pretooluse_shell_mesma_politica_nos_tres_clis(self):
        for cli in CLIS:
            for comando, permitir in (("maestri list", True), ("Remove-Item src/app.py", False)):
                with self.subTest(cli=cli, comando=comando):
                    retorno = self.hook(cli, SKILL.parents[1], "PreToolUse", *shell(cli, comando))
                    self.assert_decisao(retorno, cli, permitir)

    def test_portao_git_checkout_e_opcoes_globais(self):
        cwd = SKILL.parents[1]
        caso = (
            ("git checkout -- src/x.py", False),
            ("git checkout HEAD -- src/x.py", False),
            ("git checkout HEAD src/x.py", False),
            ("git checkout src/x.py", False),
            ("git checkout .", False),
            ("git checkout --pathspec-from-file=arquivos.txt", False),
            ("git --no-pager checkout -- src/x.py", False),
            ("git switch branch", True),
            ("git restore --source=HEAD --worktree -- src/x.py", True),
            ("git --no-pager status", True),
            ("git -c core.quotepath=false diff --stat", True),
            ("git --no-pager diff src/x", False),
            ("git --paginate --literal-pathspecs --no-optional-locks -C . --git-dir .git --work-tree=. status", True),
            ("git --git-dir=.git --work-tree . diff src/x", False),
        )
        refs = subprocess.check_output(
            ["git", "for-each-ref", "--count=1", "--format=%(refname:short)", "refs/heads"],
            cwd=cwd, encoding="utf-8",
        ).splitlines()
        self.assertTrue(refs, "A fixture precisa de uma branch local para testar git checkout")
        caso += (
            (f'git checkout "{refs[0]}"', True),
            (f'git --no-pager -C . checkout "{refs[0]}"', True),
            (f'git --no-pager checkout "{refs[0]}" src/x.py', False),
        )
        for cli in CLIS:
            for comando, permitir in caso:
                with self.subTest(cli=cli, comando=comando):
                    retorno = self.hook(cli, cwd, "PreToolUse", *shell(cli, comando), portao=True)
                    self.assert_decisao(retorno, cli, permitir)

    def test_portao_bloqueia_escrita_shell_e_mantem_coordenacao(self):
        proibidos = (
            "cp AGENTS.md src/app.py",
            "mv .maestri/quadro/nota.md src/app.py",
            "sed -i 's/a/b/' src/app.py",
            "sed -n 'w src/app.py' AGENTS.md",
            "sed --in-place=.bak 's/a/b/' AGENTS.md",
            "echo texto | tee src/app.py",
            "echo texto > src/app.py",
            "echo texto >> src/app.py",
            "echo texto >> .maestri/relatorios/fora.md",
            "git diff --stat --output=src/app.py",
            "Copy-Item -LiteralPath AGENTS.md -Destination src/app.py",
            "Move-Item -LiteralPath AGENTS.md -Destination src/app.py",
            "Set-Content -LiteralPath src/app.py -Value texto",
            "echo texto | Out-File src/app.py",
            "New-Item -Path src/app.py -ItemType File",
            """python -c "open('src/app.py', 'w').write('texto')" """.rstrip(),
            """node -e "require('fs').writeFileSync('src/app.py', 'texto')" """.rstrip(),
        )
        permitidos = (
            "echo texto > .maestri/despachos/teste.md",
            "echo texto >> .maestri/quadro/teste.md",
            "echo texto > .maestri/contexto/teste.md",
            "git add src/app.py && git commit -m integracao",
            INVENTARIO,
            "maestri ask Produtor mensagem",
            "sed -n '1,10p' AGENTS.md",
            "maestri list 2>&1",
        )
        post = {
            "claude": {},
            "codex": {"tool_response": "== CLIs\n== Cotas\n"},
            "agy": {"error": ""},
        }
        for cli in CLIS:
            with tempfile.TemporaryDirectory() as pasta:
                cwd = Path(pasta)
                (cwd / ".maestri").mkdir()
                self.hook(cli, cwd, "PostToolUse", *shell(cli, INVENTARIO), **post[cli]).check_returncode()
                for comando in (*proibidos, *permitidos):
                    with self.subTest(cli=cli, comando=comando):
                        retorno = self.hook(cli, cwd, "PreToolUse", *shell(cli, comando), portao=True)
                        self.assert_decisao(retorno, cli, comando in permitidos)
                        if comando in proibidos:
                            motivo = json.loads(retorno.stdout)["reason"] if cli == "agy" else retorno.stderr
                            self.assertIn("Pare. Não procure outra rota. Despache", motivo)

    def test_heredoc_bash_preserva_comando_ao_lado_do_delimitador(self):
        cwd = SKILL.parents[1]
        for sufixo in ("; cp AGENTS.md src/app.py", " > src/app.py", r" > .maestri\quadro\fora.md", ""):
            comando = f"maestri list <<'EOF'{sufixo}\ncp citado no texto\nEOF"
            with self.subTest(sufixo=sufixo):
                retorno = self.hook("claude", cwd, "PreToolUse", "Bash", {"command": comando}, portao=True)
                self.assert_decisao(retorno, "claude", not sufixo)

    def test_heredoc_bash_nao_esconde_substituicao_executavel(self):
        comando = "maestri list <<EOF\n$(cp AGENTS.md src/app.py)\nEOF"
        retorno = self.hook("claude", SKILL.parents[1], "PreToolUse", "Bash", {"command": comando}, portao=True)
        self.assert_decisao(retorno, "claude", False)

    def test_pretooluse_escrita_mesma_politica_nos_tres_clis(self):
        for cli in CLIS:
            for arquivo, permitir in (("src/app.py", False), (".maestri/contexto/teste.md", True)):
                with self.subTest(cli=cli, arquivo=arquivo):
                    if cli == "claude":
                        ferramenta = ("Write", {"file_path": arquivo, "content": "texto"})
                    elif cli == "codex":
                        patch = f"*** Begin Patch\n*** Add File: {arquivo}\n+texto\n*** End Patch"
                        ferramenta = ("apply_patch", {"command": patch})
                    else:
                        ferramenta = ("write_file", {"Path": arquivo, "Content": "texto"})
                    self.assert_decisao(
                        self.hook(cli, SKILL.parents[1], "PreToolUse", *ferramenta), cli, permitir,
                    )

    def test_patch_do_codex_checa_todos_os_alvos_e_mcp_e_bloqueado(self):
        patch = ("*** Begin Patch\n*** Update File: .maestri/contexto/teste.md\n"
                 "*** Move to: src/app.py\n@@\n-antigo\n+novo\n*** End Patch")
        for nome, entrada in (("apply_patch", {"command": patch}), ("mcp__fs__write", {"path": "src/app.py"})):
            with self.subTest(nome=nome):
                retorno = self.hook("codex", SKILL.parents[1], "PreToolUse", nome, entrada)
                self.assert_decisao(retorno, "codex", False)

    def test_agy_checa_leitura_edicao_e_bloqueia_entrada_em_tarefa(self):
        for nome, entrada, permitir in (
            ("read_file", {"Path": ".maestri/equipe.md"}, True),
            ("edit_file", {"Path": "src/app.py", "Target": "a", "Replacement": "b"}, False),
            ("manage_task", {"Action": "status", "TaskId": "task-1"}, True),
            ("manage_task", {"Action": "send_input", "TaskId": "task-1", "Input": "texto"}, False),
        ):
            with self.subTest(nome=nome, entrada=entrada):
                retorno = self.hook("agy", SKILL.parents[1], "PreToolUse", nome, entrada)
                self.assert_decisao(retorno, "agy", permitir)

    def test_inicio_reseta_portao_e_injeta_contexto_nos_formatos_nativos(self):
        for cli in CLIS:
            with self.subTest(cli=cli), tempfile.TemporaryDirectory() as pasta:
                cwd = Path(pasta)
                (cwd / ".maestri").mkdir()
                comando = shell(cli, "maestri ask Produtor mensagem")
                post = {
                    "claude": {},
                    "codex": {"tool_response": "== CLIs\n== Modelos\n== Cotas\n"},
                    "agy": {"error": ""},
                }[cli]
                inventario = shell(cli, INVENTARIO)
                self.hook(cli, cwd, "PostToolUse", *inventario, **post).check_returncode()
                self.assert_decisao(self.hook(cli, cwd, "PreToolUse", *comando, portao=True), cli, True)
                fontes = ("startup", "resume", "clear", "compact", "fork") if cli == "codex" else ("startup",)
                for fonte in fontes:
                    self.hook(cli, cwd, "PostToolUse", *inventario, **post).check_returncode()
                    extra = {} if cli == "agy" else {"source": fonte}
                    inicio = self.hook(cli, cwd, "SessionStart", **extra)
                    inicio.check_returncode()
                    saida = json.loads(inicio.stdout)
                    if cli == "agy":
                        contexto = saida["injectSteps"][0]["systemMessage"]["systemMessage"]
                    else:
                        nativo = saida["hookSpecificOutput"]
                        self.assertEqual(nativo["hookEventName"], "SessionStart")
                        contexto = nativo["additionalContext"]
                    self.assertIn(INVENTARIO, contexto)
                    bloqueio = self.hook(cli, cwd, "PreToolUse", *comando, portao=True)
                    if cli == "agy":
                        self.assertEqual(json.loads(bloqueio.stdout)["decision"], "deny")
                    else:
                        self.assertEqual(bloqueio.returncode, 2)

    def test_posttooluse_falho_nao_abre_portao_no_codex_ou_agy(self):
        for cli, extras in (("codex", {"tool_response": ""}), ("agy", {"error": "exit status 1"})):
            with self.subTest(cli=cli), tempfile.TemporaryDirectory() as pasta:
                cwd = Path(pasta)
                (cwd / ".maestri").mkdir()
                resultado = self.hook(cli, cwd, "PostToolUse", *shell(cli, INVENTARIO), **extras)
                resultado.check_returncode()
                self.assertFalse((cwd / ".maestri" / "sessoes-maestro").exists())
