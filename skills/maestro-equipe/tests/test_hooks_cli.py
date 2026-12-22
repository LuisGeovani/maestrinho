import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SKILL = Path(__file__).resolve().parents[1]
KIT = SKILL / "maestro"
CLIS = ("claude", "codex", "agy")
INVENTARIO = f'python "{(SKILL / "scripts" / "inventario.py").as_posix()}"'
BATCH = (SKILL / "scripts" / "maestri_batch.py").as_posix()
MAGI_LOCK = f'python "{(SKILL / "scripts" / "magi_lock.py").as_posix()}"'
MAGI_PEDIDO = f'python "{(SKILL / "scripts" / "magi_pedido.py").as_posix()}"'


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
            ("git restore --source=HEAD --worktree -- src/x.py", False),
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
            "git add src/app.py && git commit -m integracao",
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

    def test_magi_scripts_por_caminho_e_argumentos(self):
        comandos = {
            "retomar.py": "--delta",
            "montar_magi.py": "--mostrar",
            "magi_lock.py": "--help",
        }
        with tempfile.TemporaryDirectory() as pasta:
            cwd = Path(pasta)
            for nome, argumentos in comandos.items():
                fora = cwd / nome
                fora.write_text("", encoding="utf-8")
                for shell_nome in ("Bash", "PowerShell"):
                    for caminho, permitir in ((SKILL / "scripts" / nome, True), (fora, False)):
                        with self.subTest(shell=shell_nome, caminho=caminho):
                            cmd = f'python "{caminho.as_posix()}" {argumentos}'
                            r = self.hook("claude", cwd, "PreToolUse", shell_nome, {"command": cmd})
                            self.assert_decisao(r, "claude", permitir)

    def test_git_lock_valida_escrita_e_recusa_outros_payloads(self):
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {"MAESTRO_PROJETO": ""}):
            cwd = Path(pasta)
            prefixo = f"{MAGI_LOCK} run --recurso git --dono Maestro"
            casos = (
                (f"{prefixo} --caminho src/app.py -- git add -- src/app.py", True),
                (f"{prefixo} --caminho src/app.py -- git restore --staged -- src/app.py", True),
                (f"{prefixo} --caminho src/app.py -- git stash push -- src/app.py", True),
                (f"{prefixo} -- git commit -m integracao", True),
                (f"{prefixo} -- git push origin main", True),
                (f"{prefixo} -- git push --force", False),
                (f"{prefixo} -- git reset --hard", False),
                (f"{prefixo} -- git add -A", False),
                (f"{prefixo} -- git add -- src/app.py", False),
                (f"{prefixo} --caminho src/app.py -- git add -- src/outro.py", False),
                (f"{prefixo} -- echo ok", False),
                (f"{MAGI_LOCK} _child", False),
                (f"{MAGI_LOCK} _supervisor", False),
                ("git reset --hard", False),
                ("git add -A", False),
                ("git status --short", True),
            )
            for shell_nome in ("Bash", "PowerShell"):
                for cmd, permitir in casos:
                    with self.subTest(shell=shell_nome, comando=cmd):
                        r = self.hook("claude", cwd, "PreToolUse", shell_nome, {"command": cmd})
                        self.assert_decisao(r, "claude", permitir)
                for cmd, sub in (
                    ("git add src/app.py", "add"),
                    ("git restore --staged -- src/app.py", "restore"),
                    ("git stash push -- src/app.py", "stash"),
                    ("git push origin main", "push"),
                ):
                    with self.subTest(shell=shell_nome, comando=cmd):
                        r = self.hook("claude", cwd, "PreToolUse", shell_nome, {"command": cmd})
                        self.assert_decisao(r, "claude", False)
                        sugestoes = [linha for linha in r.stderr.splitlines() if linha.startswith("python ")]
                        self.assertEqual(len(sugestoes), 1, r.stderr)
                        self.assertIn(f"-- git {sub} ", sugestoes[0])
                        r = self.hook("claude", cwd, "PreToolUse", shell_nome, {"command": sugestoes[0]})
                        self.assert_decisao(r, "claude", True)

    def test_git_add_e_commit_reais_pela_sugestao_em_raiz_acentuada(self):
        shell_exe = (shutil.which("pwsh") or shutil.which("powershell")) if os.name == "nt" else shutil.which("bash")
        self.assertIsNotNone(shell_exe)
        shell_nome = "PowerShell" if os.name == "nt" else "Bash"
        shell_args = ["-NoProfile", "-Command"] if os.name == "nt" else ["-c"]
        identidade = {f"GIT_{papel}_{campo}": valor for papel in ("AUTHOR", "COMMITTER")
                      for campo, valor in (("NAME", "Maestro"), ("EMAIL", "maestro@example.invalid"))}
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {
            "MAESTRO_PROJETO": "", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            **identidade,
        }):
            cwd = Path(pasta) / "Integração de teste"
            cwd.mkdir()
            arquivo = cwd / "edição local.txt"
            arquivo.write_text("integração\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=cwd, check=True, capture_output=True)
            direta = 'git add "edição local.txt" && git commit -qm "Integração conferida"'
            for sintaxe in ("Bash", "PowerShell"):
                r = self.hook("claude", cwd, "PreToolUse", sintaxe, {"command": direta})
                self.assert_decisao(r, "claude", False)
                sugestoes = [linha for linha in r.stderr.splitlines() if linha.startswith("python ")]
                self.assertEqual(len(sugestoes), 2, r.stderr)
                for sugestao in sugestoes:
                    aprovado = self.hook("claude", cwd, "PreToolUse", sintaxe, {"command": sugestao})
                    self.assert_decisao(aprovado, "claude", True)
            for sugestao in sugestoes:
                r = subprocess.run([shell_exe, *shell_args, sugestao], cwd=cwd, capture_output=True, timeout=30)
                self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", errors="replace"))
            commit = subprocess.check_output(["git", "log", "-1", "--format=%s"], cwd=cwd, encoding="utf-8").strip()
            estado = subprocess.check_output(
                ["git", "status", "--short", "--", arquivo.name], cwd=cwd, encoding="utf-8",
            )
            self.assertEqual(commit, "Integração conferida")
            self.assertEqual(estado, "")
            self.assertTrue((cwd / ".maestri" / "quadro" / "locks" / "git.lock").is_file())
            print(f'Git lock ({shell_nome}, {cwd.name}): git log -1 --format=%s → {commit}; '
                  f'git status --short -- "{arquivo.name}" → {estado!r}; git.lock exists')

    def test_git_lock_worktree_com_c_permitido_apenas_pelo_lock(self):
        identidade = {f"GIT_{papel}_{campo}": valor for papel in ("AUTHOR", "COMMITTER")
                      for campo, valor in (("NAME", "Maestro"), ("EMAIL", "maestro@example.invalid"))}
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {
            "MAESTRO_PROJETO": "", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            **identidade,
        }):
            cwd = Path(pasta).resolve()
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=cwd, check=True, capture_output=True)
            (cwd / "base.txt").write_text("base\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "base.txt"], cwd=cwd, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-qm", "inicial"], cwd=cwd, check=True, capture_output=True)
            wt = cwd / ".maestri" / "wt-rpr"
            subprocess.run(["git", "worktree", "add", "-b", "mvp-frontend", str(wt)],
                           cwd=cwd, check=True, capture_output=True)

            prefixo = f"{MAGI_LOCK} run --recurso git --dono Melchior"
            casos = (
                (f"{prefixo} --caminho app/pois.ts -- git -C .maestri/wt-rpr add -- app/pois.ts", True),
                (f'{prefixo} -- git -C .maestri/wt-rpr commit -m "feat: x"', True),
                (f"{prefixo} -- git -C .maestri/wt-rpr push origin mvp-frontend", True),
                (f'{prefixo} -- git -C .maestri/wt-rpr commit', False),
                (f"{prefixo} -- git -C .maestri/wt-rpr push --force origin mvp-frontend", False),
                (f"{prefixo} -- git -C ../fora commit -m x", False),
                (f"{prefixo} -- git -c user.name=X commit -m x", False),
                ('git -C .maestri/wt-rpr commit -m "direto"', False),
                ("git -C .maestri/wt-rpr push origin mvp-frontend", False),
            )
            for cli in CLIS:
                for cmd, permitir in casos:
                    with self.subTest(cli=cli, comando=cmd):
                        r = self.hook(cli, cwd, "PreToolUse", *shell(cli, cmd))
                        self.assert_decisao(r, cli, permitir)
                        if cmd == 'git -C .maestri/wt-rpr commit -m "direto"':
                            motivo = json.loads(r.stdout)["reason"] if cli == "agy" else r.stderr
                            self.assertIn("magi_lock.py", motivo)
                            self.assertIn("git -C", motivo)

            import importlib.util
            spec = importlib.util.spec_from_file_location("guarda_teste_f", KIT / "guarda.py")
            guarda_mod = importlib.util.module_from_spec(spec)
            sys.path.insert(0, str(KIT))
            spec.loader.exec_module(guarda_mod)

            wt_fora = cwd / ".worktrees" / "wt1"
            subprocess.run(["git", "worktree", "add", "-b", "wt1", str(wt_fora)],
                           cwd=cwd, check=True, capture_output=True)
            (cwd / ".maestri" / "despachos").mkdir(parents=True, exist_ok=True)
            (cwd / ".maestri" / "despachos" / "msg.txt").write_text("ok\n", encoding="utf-8")
            (cwd / "fora.txt").write_text("no\n", encoding="utf-8")
            (wt_fora / "local.txt").write_text("no\n", encoding="utf-8")
            casos_f = (
                (f"{prefixo} -- git -C .worktrees/wt1 commit -F ../../.maestri/despachos/msg.txt", True),
                (f"{prefixo} -- git -C .worktrees/wt1 commit -F local.txt", False),
                (f"{prefixo} -- git -C .maestri/wt-rpr commit -F ../../fora.txt", False),
            )
            with patch.object(guarda_mod, "_temporarios", return_value=[]):
                for cmd, permitir in casos_f:
                    with self.subTest(comando=cmd):
                        motivo = guarda_mod.checar_comando(cmd, str(cwd), cwd)
                        self.assertEqual(motivo is None, permitir, motivo)

    def test_onze_formas_sensiveis_e_remoto_direto_sao_recusados(self):
        # The hook only classifies these commands. The payload values are inert fixtures.
        casos = [
            ("Bash", "git -c core.fsmonitor=fixture status"),
            ("PowerShell", "git -c core.fsmonitor=fixture status"),
            ("Bash", "git --paginate -c core.pager=fixture status"),
            ("PowerShell", "git -c core.hooksPath=.maestri status"),
            ("Bash", "git -c alias.status=fixture status"),
            ("Bash", 'echo "$( (echo fixture) )"'),
            ("PowerShell", 'echo "$( (echo fixture) )"'),
            ("Bash", 'maestri list "$( (echo fixture) )"'),
            ("Bash", "GIT_CONFIG_COUNT=1 git status"),
            ("Bash", "GIT_EXEC_PATH=fixture git status"),
            ("Bash", "GIT_DIR=fixture git status"),
            ("PowerShell", f'{MAGI_LOCK} run --recurso git --dono Maestro -- git push ext::fixture main'),
        ]
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {"MAESTRO_PROJETO": ""}):
            for nome, cmd in casos:
                with self.subTest(shell=nome, comando=cmd):
                    self.assert_decisao(self.hook("claude", pasta, "PreToolUse", nome, {"command": cmd}), "claude", False)
        print(f"Revisão adversarial: {len(casos)}/{len(casos)} recusas (classificação sem execução).")

    def test_substituicao_ambiente_e_remoto_em_formas_adicionais(self):
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {"MAESTRO_PROJETO": ""}):
            casos = (
                ("Bash", "echo `echo fixture`", False),
                ("Bash", 'maestri list "$(' + '(echo fixture))"', False),
                ("PowerShell", 'echo "$(' + '(echo fixture))"', False),
                ("Bash", r"echo '$('", True),
                ("PowerShell", r"echo '`$('", True),
                ("Bash", f"PYTHONPATH=fixture {INVENTARIO}", False),
                ("Bash", "MAESTRI_CLI=fixture maestri list", False),
                ("Bash", "GIT_DIR=fixture; git status", False),
                ("Bash", "LC_ALL=C git status", True),
                ("Bash", f"PYTHONUTF8=1 {INVENTARIO}", True),
                ("Bash", f'{MAGI_LOCK} run --recurso git --dono Maestro -- git push https://example.invalid/repo main', False),
                ("Bash", f'{MAGI_LOCK} run --recurso git --dono Maestro -- git push --dry-run', False),
                ("Bash", f'{MAGI_LOCK} run --recurso git --dono Maestro -- git push backup-1 main', True),
            )
            for nome, cmd, permitir in casos:
                with self.subTest(shell=nome, comando=cmd):
                    r = self.hook("claude", pasta, "PreToolUse", nome, {"command": cmd})
                    self.assert_decisao(r, "claude", permitir)

    def test_doze_comandos_usuais_de_coordenacao(self):
        scripts = SKILL / "scripts"
        inventario = INVENTARIO
        retomar = f'python "{(scripts / "retomar.py").as_posix()}" --delta'
        montar = f'python "{(scripts / "montar_magi.py").as_posix()}" --mostrar'
        cotas = f'python "{(scripts / "cotas.py").as_posix()}"'
        batch = f'python "{BATCH}" .maestri/despachos/MAGI-27.md'
        casos = (
            ("Bash", "git status --short"), ("PowerShell", "git diff --stat"),
            ("Bash", "git -c core.quotepath=false log --oneline -5"),
            ("Bash", batch), ("PowerShell", batch), ("Bash", inventario),
            ("PowerShell", inventario), ("Bash", retomar), ("PowerShell", retomar),
            ("PowerShell", montar), ("Bash", cotas),
            ("PowerShell", "Get-Content -Encoding UTF8 .maestri/relatorios/MAGI-S6-R.md"),
        )
        for nome, cmd in casos:
            with self.subTest(shell=nome, comando=cmd):
                r = self.hook("claude", SKILL.parents[1], "PreToolUse", nome, {"command": cmd})
                self.assert_decisao(r, "claude", True)
        print(f"Coordenacao habitual: {len(casos)}/{len(casos)} permitidos.")

    def test_magi_pedido_exige_caminho_raiz_e_interface_literais(self):
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {"MAESTRO_PROJETO": ""}):
            raiz = Path(pasta) / "projeto"
            outro = Path(pasta) / "fora"
            raiz.mkdir()
            outro.mkdir()
            copia = outro / "magi_pedido.py"
            copia.write_text("", encoding="utf-8")
            votos = '--versao 1 --mocao "Revisar escopo" --voto Casper=aprovar --voto Melchior=ausente'
            casos = (
                (f"{MAGI_PEDIDO} assumir MAGI-27", True),
                (f"{MAGI_PEDIDO} estado MAGI-27", True),
                (f'{MAGI_PEDIDO} --raiz "." oferecer MAGI-27 --para "Maestro GPT"', True),
                (f"{MAGI_PEDIDO} aceitar MAGI-27 --geracao 2", True),
                (f"{MAGI_PEDIDO} cancelar MAGI-27 --geracao 2", True),
                (f"{MAGI_PEDIDO} voto MAGI-27 {votos} --irreversivel", True),
                (f'{MAGI_PEDIDO} --raiz "{outro.as_posix()}" assumir MAGI-27', False),
                (f'python "{copia.as_posix()}" assumir MAGI-27', False),
                (f"{MAGI_PEDIDO} assumir ../MAGI-27", False),
                (f"{MAGI_PEDIDO} aceitar MAGI-27 --geracao 0", False),
                (f"{MAGI_PEDIDO} estado MAGI-27 --para Melchior", False),
                (f"{MAGI_PEDIDO} voto MAGI-27 {votos} --voto A=aprovar --voto B=aprovar", False),
            )
            for nome in ("Bash", "PowerShell"):
                for cmd, permitir in casos:
                    with self.subTest(shell=nome, comando=cmd):
                        r = self.hook("claude", raiz, "PreToolUse", nome, {"command": cmd})
                        self.assert_decisao(r, "claude", permitir)
        print("magi_pedido.py: 12/12 resultados esperados por shell, incluindo raiz e homonimo recusados.")

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell 5.1 is required")
    def test_mensagem_de_commit_literal_em_bash_e_powershell_51(self):
        git = Path(shutil.which("git"))
        bash = git.parent.parent / "bin" / "bash.exe"
        powershell = shutil.which("powershell")
        self.assertTrue(bash.is_file())
        self.assertIsNotNone(powershell)
        psversao = subprocess.check_output(
            [powershell, "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"], text=True,
        ).strip()
        self.assertTrue(psversao.startswith("5.1."), psversao)
        texto = 'Integração: "citação" e d\'água'
        formas = (
            ("Bash", [str(bash), "--noprofile", "--norc", "-c"], r'''"Integração: \"citação\" e d'água"'''),
            ("PowerShell", [powershell, "-NoProfile", "-Command"], """'Integração: "citação" e d''água'"""),
        )
        identidade = {f"GIT_{papel}_{campo}": valor for papel in ("AUTHOR", "COMMITTER")
                      for campo, valor in (("NAME", "Maestro"), ("EMAIL", "maestro@example.invalid"))}
        for nome, interpretador, argumento in formas:
            with self.subTest(shell=nome), tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {
                "MAESTRO_PROJETO": "", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                **identidade,
            }):
                raiz = Path(pasta).resolve() / "Integração C1"
                raiz.mkdir()
                (raiz / "edição.txt").write_text("prova", encoding="utf-8")
                subprocess.run(["git", "init", "-q"], cwd=raiz, check=True, capture_output=True)
                cmd = f'git add "edição.txt" && git commit -m {argumento}'
                r = self.hook("claude", raiz, "PreToolUse", nome, {"command": cmd})
                self.assert_decisao(r, "claude", False)
                sugestoes = [linha for linha in r.stderr.splitlines() if linha.startswith("python ")]
                self.assertEqual(len(sugestoes), 2, r.stderr)
                for sugestao in sugestoes:
                    aceito = self.hook("claude", raiz, "PreToolUse", nome, {"command": sugestao})
                    self.assert_decisao(aceito, "claude", True)
                    execucao = subprocess.run([*interpretador, sugestao], cwd=raiz, capture_output=True, timeout=30)
                    self.assertEqual(execucao.returncode, 0, execucao.stderr.decode("utf-8", errors="replace"))
                log = subprocess.check_output(["git", "log", "-1", "--format=%s"], cwd=raiz, encoding="utf-8")
                self.assertEqual(log.rstrip("\n"), texto)
                print(f'{nome} ({psversao if nome == "PowerShell" else "Git Bash"}): git log -1 → {log.strip()}')

    def test_raiz_na_pasta_de_papel_falha_fechada(self):
        papel = Path.home() / ".maestri" / "maestro-s6-fixture"
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {"MAESTRO_PROJETO": ""}):
            for sintaxe in ("Bash", "PowerShell"):
                argumentos = ("claude", papel, "PreToolUse", sintaxe, {"command": "git status"})
                r = self.hook(*argumentos)
                self.assert_decisao(r, "claude", False)
                self.assertIn("raiz do projeto não resolvida a partir da pasta de papel", r.stderr)
                with patch.dict(os.environ, {"MAESTRO_PROJETO": pasta}):
                    self.assert_decisao(self.hook(*argumentos), "claude", True)
                    r = self.hook("claude", papel, "PreToolUse", sintaxe, {"command": "git add src/app.py"})
                    self.assert_decisao(r, "claude", False)
                    sugestoes = [linha for linha in r.stderr.splitlines() if linha.startswith("python ")]
                    self.assertEqual(len(sugestoes), 1, r.stderr)
                    r = self.hook("claude", papel, "PreToolUse", sintaxe, {"command": sugestoes[0]})
                    self.assert_decisao(r, "claude", True)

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

    def test_codex_batch_com_opcao_utf8_respeita_portao_e_limites(self):
        with tempfile.TemporaryDirectory() as pasta:
            cwd = Path(pasta)
            (cwd / ".maestri").mkdir()
            comando = f'python -X utf8 "{BATCH}" ".maestri/despachos/R1.md" --mostrar'

            def pre(comando):
                return self.hook("codex", cwd, "PreToolUse", *shell("codex", comando), portao=True)

            bloqueio = pre(comando)
            self.assertEqual(bloqueio.returncode, 2, bloqueio.stderr)
            self.assertIn("Inicie a sessão", bloqueio.stderr)
            inventario = INVENTARIO.replace("python ", "python -X utf8 ", 1)
            self.assert_decisao(pre(inventario), "codex", True)
            self.hook(
                "codex", cwd, "PostToolUse", *shell("codex", inventario),
                tool_response="== CLIs\n== Cotas\n",
            ).check_returncode()
            self.assert_decisao(pre(comando), "codex", True)
            for proibido in (
                'python -X utf8 "src/run.py"',
                'python -X utf8 -c "print(1)"',
                comando.replace("-X utf8", "-X dev", 1),
                "npm run build",
                comando + " > src/app.py",
            ):
                with self.subTest(comando=proibido):
                    self.assert_decisao(pre(proibido), "codex", False)

    def test_powershell_opcoes_com_valor_e_listas_de_arquivos(self):
        quadro = ".maestri/quadro/maestro-ativo.md"
        casos = (
            (f"Get-Content -Encoding UTF8 {quadro}, .maestri/equipe.md", True),
            (f"Get-Content {quadro} -Encoding utf8", True),
            (f"Get-Content -Encoding UTF8 -LiteralPath '{quadro}' -TotalCount 45", True),
            (f"Get-Content -Raw -LiteralPath '{quadro}'", True),
            (f"Get-Content -LiteralPath '{quadro}' | Select-String 'EFFORT|desconhecid' -Context 0,2", True),
            (f"Get-Content -Encoding UTF8 {quadro}, src/app.py", False),
            (f"Get-Content -LiteralPath '{quadro}','src/app.py' -Encoding UTF8", False),
            ("Select-String -Pattern 'EFFORT' -Context 0,2 -LiteralPath 'src/app.py'", False),
            ("Select-String -Context 0,2 -Pattern 'EFFORT' src/app.py", False),
            ("Get-Content -Encoding -LiteralPath src/app.py", False),
            ("Get-Content -Raw -LiteralPath src/app.py", False),
        )
        for comando, permitir in casos:
            with self.subTest(comando=comando):
                resultado = self.hook("codex", SKILL.parents[1], "PreToolUse", "PowerShell", {"command": comando})
                self.assert_decisao(resultado, "codex", permitir)

    def test_leituras_de_coordenacao_e_skill_real_sem_liberar_codigo(self):
        caminhos = [
            ".maestri/equipe.md", "AGENTS.md", "CLAUDE.md",
            (SKILL / "references" / "roteamento.md").as_posix(),
        ]
        # Use os caminhos do incidente quando os respectivos links estiverem instalados.
        atalhos = (
            ".codex/skills/maestro-equipe/SKILL.md",
            ".agents/skills/maestro-equipe/SKILL.md",
            ".agents/skills/maestri-manager/SKILL.md",
        )
        caminhos.extend(f"$HOME/{a}" for a in atalhos if (Path.home() / a).is_file())
        for caminho in caminhos:
            comando = f'Get-Content -Encoding UTF8 "{caminho}" -TotalCount 45'
            with self.subTest(caminho=caminho):
                resultado = self.hook("codex", SKILL.parents[1], "PreToolUse", "PowerShell", {"command": comando})
                self.assert_decisao(resultado, "codex", True)
        for cli in CLIS:
            for comando in (
                'Get-Content -Encoding UTF8 "src/app.py"',
                'Set-Content -LiteralPath "src/app.py" -Value texto',
            ):
                with self.subTest(cli=cli, comando=comando):
                    resultado = self.hook(cli, SKILL.parents[1], "PreToolUse", *shell(cli, comando))
                    self.assert_decisao(resultado, cli, False)

    def test_powershell_setup_literal_e_filtros_de_leitura(self):
        quadro = ".maestri/quadro/maestro-ativo.md"
        exemplos = (SKILL / "references" / "setup.md").as_posix()
        casos = (
            (f"[Console]::OutputEncoding=[Text.Encoding]::UTF8; $s='{SKILL.as_posix()}'; "
             f"$c='{SKILL.parents[1].as_posix()}'; Get-Content -Encoding UTF8 -Raw {quadro}", True),
            (f"$s = '{SKILL.as_posix()}'; " + 'Get-Content -Encoding UTF8 -Raw "$s/SKILL.md"', True),
            (f"Get-Item -LiteralPath '{quadro}' | Select-Object FullName; "
             f"Get-Content -Encoding UTF8 -LiteralPath '{quadro}'", True),
            (f'Get-Content "{exemplos}" | Select-String "Within each workspace" -Context 0,5', True),
            ('maestri help | Select-String "connect |wire |team tree|reaches|rope|unwire" -Context 0,1', True),
            ("Get-Item -LiteralPath 'src/app.py' | Select-Object FullName", False),
            (f"$c='{SKILL.parents[1].as_posix()}'; " + 'Get-Content "$c/src/app.py"', False),
            (f"$s='{SKILL.as_posix()}'; " + 'python "$s/scripts/inventario.py"', False),
            (f"Get-Content '{quadro}' | Set-Content src/app.py", False),
            ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; npm run build", False),
        )
        for comando, permitir in casos:
            with self.subTest(comando=comando):
                resultado = self.hook("codex", SKILL.parents[1], "PreToolUse", "PowerShell", {"command": comando})
                self.assert_decisao(resultado, "codex", permitir)

    def test_posttooluse_inventario_explicito_e_diagnostico_do_portao(self):
        casos = (
            ("codex", ("PowerShell", {"command": INVENTARIO}),
             {"tool_response": {"exit_code": 0, "output": "== CLIs\n== Modelos\n"}}),
            ("codex", ("PowerShell", {"command": INVENTARIO}),
             {"tool_response": json.dumps({"exit_code": 0, "output": "== CLIs\n"})}),
            ("agy", shell("agy", INVENTARIO), {"error": ""}),
        )
        for cli, inventario, resposta in casos:
            with self.subTest(cli=cli, resposta=resposta), tempfile.TemporaryDirectory() as pasta:
                cwd = Path(pasta)
                (cwd / ".maestri").mkdir()
                batch = shell(cli, f'python "{BATCH}" --help')
                antes = self.hook(cli, cwd, "PreToolUse", *batch, portao=True)
                printado = json.loads(antes.stdout)["reason"] if cli == "agy" else antes.stderr
                self.assertIn("ainda não registrou o PostToolUse", printado)
                falha = self.hook(
                    cli, cwd, "PostToolUse", *inventario, error="exit status 1",
                    tool_response={"exit_code": 1, "output": "== CLIs\n== Cotas\n"},
                )
                self.assertIn("sem confirmação de término bem-sucedido", falha.stderr)
                if cli == "codex":
                    falha_estruturada = self.hook(
                        cli, cwd, "PostToolUse", *inventario,
                        tool_response={"exit_code": 1, "output": "== CLIs\n== Cotas\n"},
                    )
                    self.assertIn("sem confirmação de término bem-sucedido", falha_estruturada.stderr)
                self.assertFalse((cwd / ".maestri" / "sessoes-maestro").exists())
                self.hook(cli, cwd, "PostToolUse", *inventario, **resposta).check_returncode()
                self.assert_decisao(self.hook(cli, cwd, "PreToolUse", *batch, portao=True), cli, True)

    def test_leitores_qualificados_e_entre_aspas_validam_todos_os_caminhos(self):
        casos = (
            (r"Microsoft.PowerShell.Management\Get-Content .maestri/equipe.md,src/app.py", False),  # V7
            ('& "Get-Content" .maestri/equipe.md,src/app.py', False),  # E1
            (r"Microsoft.PowerShell.Utility\Select-String -Pattern x src/app.py", False),  # V12
            ('& "Select-String" -Pattern x src/app.py', False),  # E2
            (r"Microsoft.PowerShell.Management\Get-Content -Encoding UTF8 .maestri/equipe.md", True),
            ('& "Get-Content" -Encoding UTF8 .maestri/equipe.md,AGENTS.md', True),
            (r"Microsoft.PowerShell.Utility\Select-String -Pattern x -Context 0,2 .maestri/equipe.md", True),
            ('& "Select-String" -Pattern x .maestri/equipe.md', True),
        )
        for comando, permitir in casos:
            with self.subTest(comando=comando):
                r = self.hook("codex", SKILL.parents[1], "PreToolUse", "PowerShell", {"command": comando})
                self.assert_decisao(r, "codex", permitir)

    def test_leitura_fallback_nao_descarta_caminhos_apos_padrao_nomeado(self):
        casos = (
            ("select-string -Pattern x src/app.py", False),
            ("grep -e x src/app.py", False),
            ("grep 123 -e x src/app.py", False),
            ("grep -e x .maestri/equipe.md", True),
            ("cat .maestri/equipe.md,src/app.py", False),
        )
        for comando, permitir in casos:
            with self.subTest(comando=comando):
                r = self.hook("claude", SKILL.parents[1], "PreToolUse", "Bash", {"command": comando})
                self.assert_decisao(r, "claude", permitir)

    def test_python_valida_prefixos_nos_dois_shells(self):
        script = (SKILL / "scripts" / "cotas.py").as_posix()
        prefixos = (
            ('-c"print(1)"', ("PowerShell", "Bash")),  # V18, E4
            ("-mhttp.server", ("PowerShell", "Bash")),  # V19, E5
            ('-Xutf8 -c"print(1)"', ("PowerShell",)),  # V20
            ("-uc", ("PowerShell", "Bash")),
            ('-u -c"print(1)"', ("PowerShell", "Bash")),
            ("-Xutf8", ("PowerShell", "Bash")),
            ("-X dev", ("PowerShell", "Bash")),
            ("-m", ("PowerShell", "Bash")),
            ("-", ("PowerShell", "Bash")),
            ("-u -u", ("PowerShell", "Bash")),
            ("-u -X utf8 -u", ("PowerShell", "Bash")),
        )
        for prefixo, shells in prefixos:
            comando = f'python {prefixo} "{script}"'
            for nome in shells:
                with self.subTest(shell=nome, comando=comando):
                    r = self.hook("claude", SKILL.parents[1], "PreToolUse", nome, {"command": comando})
                    self.assert_decisao(r, "claude", False)
        for nome in ("PowerShell", "Bash"):
            for prefixo in ("", "-u ", "-X utf8 ", "-u -X utf8 ", "-X utf8 -u "):
                comando = f'python {prefixo}"{script}"'
                with self.subTest(shell=nome, comando=comando):
                    r = self.hook("claude", SKILL.parents[1], "PreToolUse", nome, {"command": comando})
                    self.assert_decisao(r, "claude", True)
            r = self.hook("claude", SKILL.parents[1], "PreToolUse", nome, {"command": 'python -u "src/app.py"'})
            self.assert_decisao(r, "claude", False)

    def test_portao_so_registra_inventario_com_prefixos_permitidos(self):
        casos = (
            ("-u", True), ("-X utf8", True), ("-u -X utf8", True), ("-X utf8 -u", True),
            ("-uc", False), ('-u -c"print(1)"', False), ("-Xutf8", False),
            ("-X dev", False), ("-m", False), ("-", False),
        )
        with patch.dict(os.environ, {"MAESTRO_PROJETO": ""}), tempfile.TemporaryDirectory() as pasta:
            cwd = Path(pasta)
            (cwd / ".maestri").mkdir()
            for indice, (prefixo, permitir) in enumerate(casos):
                with self.subTest(prefixo=prefixo):
                    sessao = f"prefixo-{indice}"
                    comando = INVENTARIO.replace("python ", f"python {prefixo} ", 1)
                    self.hook(
                        "codex", cwd, "PostToolUse", "PowerShell", {"command": comando},
                        session_id=sessao, tool_response={"exit_code": 0, "output": "== CLIs\n"},
                    ).check_returncode()
                    r = self.hook(
                        "codex", cwd, "PreToolUse", "PowerShell", {"command": f'python "{BATCH}" --help'},
                        session_id=sessao, portao=True,
                    )
                    self.assertEqual(r.returncode, 0 if permitir else 2, r.stderr)
                    if not permitir:
                        self.assertIn("Inicie a sessão", r.stderr)

    def test_powershell_encoding_aceita_apenas_nomes_conhecidos(self):
        casos = (
            ("Get-Content -Encoding src/app.py .maestri/equipe.md", False),  # V3
            ("Get-Content -Encoding UTF8 .maestri/equipe.md", True),
            ("Get-Content .maestri/equipe.md -Encoding 'Latin1'", True),
        )
        for comando, permitir in casos:
            with self.subTest(comando=comando):
                r = self.hook("codex", SKILL.parents[1], "PreToolUse", "PowerShell", {"command": comando})
                self.assert_decisao(r, "codex", permitir)

    def test_codex_portao_usa_workdir_da_ferramenta(self):
        with patch.dict(os.environ, {"MAESTRO_PROJETO": ""}), tempfile.TemporaryDirectory() as pasta:
            cwd = Path(pasta)
            projeto = cwd / "projeto"
            (cwd / ".maestri").mkdir()
            (projeto / ".maestri").mkdir(parents=True)
            inventario = {"command": INVENTARIO, "workdir": "projeto"}
            batch = {"command": f'python "{BATCH}" --help'}
            self.hook(
                "codex", cwd, "PostToolUse", "PowerShell", inventario,
                tool_response={"exit_code": 0, "output": "== CLIs\n"},
            ).check_returncode()
            self.assertTrue((projeto / ".maestri" / "sessoes-maestro").is_dir())
            self.assertFalse((cwd / ".maestri" / "sessoes-maestro").exists())
            r = self.hook("codex", cwd, "PreToolUse", "PowerShell", batch, portao=True)
            self.assertIn("Inicie a sessão", r.stderr)
            r = self.hook("codex", cwd, "PreToolUse", "PowerShell", {**batch, "workdir": "projeto"}, portao=True)
            self.assert_decisao(r, "codex", True)
