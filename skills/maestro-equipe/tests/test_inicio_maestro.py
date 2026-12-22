import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SKILL = Path(__file__).resolve().parents[1]
KIT = SKILL / "maestro"
INVENTARIO = f'python "{(SKILL / "scripts" / "inventario.py").as_posix()}"'
EXEMPLOS = (SKILL / "references" / "exemplos.md").as_posix()
BATCH = f'python "{(SKILL / "scripts" / "maestri_batch.py").as_posix()}"'
COTAS = f'python "{(SKILL / "scripts" / "cotas.py").as_posix()}"'
# Mesmo hook, sem o prazo de 1,5 s: para asserções sobre conteúdo, que não dependem da carga da máquina.
SEM_PRESSA = (f"import sys; sys.path.insert(0, {str(KIT)!r}); import inicio; "
              "inicio.LIMITE_FILHOS = 30; sys.exit(inicio.main())")
LISTAGEM_CMD = ('echo You:\r\necho   - name: "Maestro", maestro: true\r\n'
                'echo Connected agents:\r\necho   - name: "Sol"\r\n')


def criar_cmd(caminho, corpo):
    # Sem chcp, o cmd não acha caminhos acentuados e o filho "lento" termina na hora.
    caminho.write_text("@echo off\r\nchcp 65001 >nul\r\n" + corpo, encoding="utf-8", newline="")


def projeto_com_evento(base):
    sys.path.insert(0, str(SKILL / "scripts"))
    import magi_estado

    casa, proj = base / "home", base / "proj"
    (proj / ".maestri" / "quadro").mkdir(parents=True)
    (proj / ".git").mkdir()
    (proj / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    magi_estado.append_diario(proj, {"tipo": "despacho", "rodada": "M1", "tentativa": "t1",
                                     "tarefa": "T1", "terminal": "Sol", "por": "Maestro"})
    maestri = base / "maestri.cmd"
    criar_cmd(maestri, LISTAGEM_CMD)
    # maestri_exe olha o PATH antes de MAESTRI_CLI: o falso vai na frente.
    env = {**os.environ, "HOME": str(casa), "USERPROFILE": str(casa), "MAESTRI_TERMINAL_ID": "Maestro",
           "PATH": f"{base}{os.pathsep}{os.environ.get('PATH', '')}"}
    return casa, proj, env


def rodar_turno(proj, env, sessao, *, sem_pressa=False):
    alvo = ["-c", SEM_PRESSA] if sem_pressa else [str(KIT / "inicio.py")]
    return subprocess.run(
        [sys.executable, *alvo, "--cli", "claude", "--evento", "turno"],
        cwd=proj, env=env, input=json.dumps({"cwd": str(proj), "session_id": sessao}),
        capture_output=True, encoding="utf-8",
    )


class TestInicioMaestro(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raiz = Path(temp.name)
        (self.raiz / ".maestri").mkdir()
        self.cwd = self.raiz / "subpasta"
        self.cwd.mkdir()

    def hook(self, script="guarda.py", sessao="A", evento="PreToolUse",
             ferramenta="Bash", entrada=None, portao=True, **extras):
        payload = {"cwd": str(self.cwd), "hook_event_name": evento,
                   "tool_name": ferramenta, "tool_input": entrada or {}, **extras}
        if sessao is not None:
            payload["session_id"] = sessao
        comando = [sys.executable, str(KIT / script)]
        if script == "guarda.py" and portao and evento == "PreToolUse":
            comando.append("--portao")
        return subprocess.run(
            comando, cwd=self.cwd,
            env={**os.environ, "MAESTRO_GUARDA": ""},
            input=json.dumps(payload), capture_output=True, encoding="utf-8",
        )

    def bash(self, comando, **kwargs):
        return self.hook(entrada={"command": comando}, **kwargs)

    def test_contexto_e_reset_em_cada_inicio(self):
        (self.raiz / "graphify-out").mkdir()
        self.bash(INVENTARIO, evento="PostToolUse", sessao="B").check_returncode()
        for source in ("startup", "resume", "clear", "compact"):
            with self.subTest(source=source):
                self.bash(INVENTARIO, evento="PostToolUse").check_returncode()
                self.bash(BATCH).check_returncode()
                inicio = self.hook("inicio.py", evento="SessionStart", source=source)
                inicio.check_returncode()
                saida = json.loads(inicio.stdout)["hookSpecificOutput"]
                self.assertEqual(saida["hookEventName"], "SessionStart")
                for trecho in ("maestro-equipe", INVENTARIO, "maestri list", ".maestri/equipe.md",
                               'graphify query "<termo>"', "os produtores usar o graphify"):
                    self.assertIn(trecho, saida["additionalContext"])
                self.assertEqual(self.bash(BATCH).returncode, 2)
                self.bash(BATCH, sessao="B").check_returncode()


    def test_pendencias_presentes_no_contexto(self):
        quadro = self.raiz / ".maestri" / "quadro"
        quadro.mkdir(exist_ok=True)
        (quadro / "pendencias.md").write_text("## Próximo\n- Revisar T1", encoding="utf-8")
        resultado = self.hook("inicio.py", evento="SessionStart")
        resultado.check_returncode()
        contexto = json.loads(resultado.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Pendências da sessão anterior:\n## Próximo\n- Revisar T1", contexto)

    def test_bloco_como_planejar_curto_e_cita_exemplos(self):
        resultado = self.hook("inicio.py", evento="SessionStart")
        resultado.check_returncode()
        contexto = json.loads(resultado.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Como planejar:", contexto)
        self.assertIn(EXEMPLOS, contexto)
        bloco = contexto.split("Como planejar:", 1)[1].split("\n\n", 1)[0]
        linhas_bloco = [l for l in bloco.splitlines() if l.strip()]
        self.assertLessEqual(len(linhas_bloco) + 1, 10)
        for trecho in ("Em qualquer tarefa", "partes separáveis", "poupar tempo ou custo", "terminais livres aptos",
                       "famílias diferentes", "Aceite final compartilhado", "Canais:", "Integra: <IDs>",
                       "entregas parciais ao Maestro", "Indivisível:", "Única:", "mais barato apto"):
            self.assertIn(trecho, bloco)

    def test_pendencias_ausentes_e_vazias_nao_alteram_contexto(self):
        ausente = self.hook("inicio.py", evento="SessionStart")
        ausente.check_returncode()
        quadro = self.raiz / ".maestri" / "quadro"
        quadro.mkdir(exist_ok=True)
        (quadro / "pendencias.md").write_text(" \n", encoding="utf-8")
        vazio = self.hook("inicio.py", evento="SessionStart")
        vazio.check_returncode()
        self.assertEqual(
            json.loads(ausente.stdout)["hookSpecificOutput"]["additionalContext"].split("RAIZ:", 1)[0].strip(),
            json.loads(vazio.stdout)["hookSpecificOutput"]["additionalContext"].split("RAIZ:", 1)[0].strip(),
        )
        self.assertNotIn("Pendências da sessão anterior", ausente.stdout)
        self.assertNotIn("Pendências da sessão anterior", vazio.stdout)

    def test_pendencias_longas_sao_cortadas(self):
        quadro = self.raiz / ".maestri" / "quadro"
        quadro.mkdir(exist_ok=True)
        arquivo = quadro / "pendencias.md"
        for conteudo, esperado in (("".join(f"linha {i}\n" for i in range(45)), "linha 40"),
                                    ("x" * 3100, "x" * 3001)):
            with self.subTest(tamanho=len(conteudo)):
                arquivo.write_text(conteudo, encoding="utf-8")
                resultado = self.hook("inicio.py", evento="SessionStart")
                resultado.check_returncode()
                contexto = json.loads(resultado.stdout)["hookSpecificOutput"]["additionalContext"]
                self.assertIn("[Pendências cortadas:", contexto)
                self.assertNotIn(esperado, contexto)

    def test_pendencias_ilegiveis_nao_impedem_hook(self):
        quadro = self.raiz / ".maestri" / "quadro"
        quadro.mkdir(exist_ok=True)
        (quadro / "pendencias.md").mkdir()
        resultado = self.hook("inicio.py", evento="SessionStart")
        resultado.check_returncode()
        self.assertNotIn("Pendências da sessão anterior", resultado.stdout)

    def test_portao_marca_somente_depois_do_inventario(self):
        for comando in (BATCH, "maestri ask Produtor mensagem", "maestri recruit X",
                        "echo tarefa > ../.maestri/despachos/X.md"):
            with self.subTest(comando=comando):
                bloqueio = self.bash(comando)
                self.assertEqual(bloqueio.returncode, 2)
                self.assertIn(INVENTARIO, bloqueio.stderr)
        entrada = {"file_path": "../.maestri/despachos/X.md"}
        self.assertEqual(self.hook(ferramenta="Write", entrada=entrada).returncode, 2)
        self.bash(INVENTARIO).check_returncode()
        self.bash(INVENTARIO, evento="PostToolUseFailure").check_returncode()
        self.bash("echo " + INVENTARIO, evento="PostToolUse").check_returncode()
        self.assertEqual(self.bash(BATCH).returncode, 2)
        self.bash(INVENTARIO, evento="PostToolUse").check_returncode()
        self.bash(BATCH).check_returncode()
        self.hook(ferramenta="Write", entrada=entrada).check_returncode()
        self.assertEqual(self.bash(BATCH, sessao="B").returncode, 2)

    def test_preset_antigo_preserva_guarda_sem_travar_despachos(self):
        self.bash(BATCH, portao=False).check_returncode()
        self.assertEqual(self.bash("npm run build", portao=False).returncode, 2)

    def test_inventario_em_comandos_compostos(self):
        raiz_kit = SKILL.parents[1].as_posix()
        for sessao, (ferramenta, comando) in enumerate((
            ("Bash", f'cd "{raiz_kit}"; python skills/maestro-equipe/scripts/inventario.py 2>&1 | tail -60'),
            ("Bash", f"{INVENTARIO} > /dev/null; echo saida=$?"),
            ("Bash", f'cd "{raiz_kit}" && python -u skills/maestro-equipe/scripts/inventario.py >> /dev/null'),
            ("Bash", "test -f /inexistente || " + INVENTARIO),
            ("PowerShell", f'Set-Location "{raiz_kit}"; python skills/maestro-equipe/scripts/inventario.py > $null'),
        )):
            with self.subTest(comando=comando, ferramenta=ferramenta):
                sessao = str(sessao)
                self.bash(comando, ferramenta=ferramenta, sessao=sessao).check_returncode()
                self.bash(comando, ferramenta=ferramenta, sessao=sessao,
                          evento="PostToolUse").check_returncode()
                self.bash(BATCH, sessao=sessao).check_returncode()

    def test_referencias_ao_inventario_nao_abrem_portao(self):
        script = INVENTARIO.removeprefix("python ")
        for comando in (f"cat {script}", f"echo {script}", f"grep busca {script}",
                        f"python -m inventario {script}", f"python -c 'print(1)' {script}",
                        f"python -minventario {script}", f"python -c'print(1)' {script}",
                        f"python -X {script}",
                        f'echo ";" {INVENTARIO}', f'echo ok # ; {INVENTARIO}',
                        "python inventario.py", f"python outro.py {script}"):
            with self.subTest(comando=comando):
                self.bash(comando, evento="PostToolUse").check_returncode()
                self.assertEqual(self.bash(BATCH).returncode, 2)
        self.hook(evento="PostToolUse", ferramenta="Bash",
                  entrada={"command": INVENTARIO, "run_in_background": True}).check_returncode()
        self.assertEqual(self.bash(BATCH).returncode, 2)

    def test_sem_sessao_libera_portao_com_aviso(self):
        resultado = self.bash(BATCH, sessao=None)
        resultado.check_returncode()
        self.assertIn("payload sem session_id", resultado.stderr)

    def test_consultas_livres_e_dica_para_busca_bloqueada(self):
        (self.raiz / "graphify-out").mkdir()
        for comando in ("maestri list", "maestri check Produtor", "git status --short", COTAS,
                        'graphify query "termo"', "graphify path origem destino",
                        "graphify explain no"):
            with self.subTest(comando=comando):
                self.bash(comando).check_returncode()
        self.hook(ferramenta="Read", entrada={"file_path": "../.maestri/equipe.md"}).check_returncode()
        for resultado in (self.bash("find ."), self.hook(ferramenta="Glob"),
                          self.hook(ferramenta="Grep")):
            self.assertEqual(resultado.returncode, 2)
            self.assertIn('graphify query "<termo>"', resultado.stderr)
        self.assertEqual(self.bash("graphify extract .").returncode, 2)

    def test_leitura_em_maestri_com_grafo(self):
        (self.raiz / "graphify-out").mkdir()
        maestri = self.raiz / ".maestri"
        (maestri / "despachos").mkdir()
        for comando in (f'cd "{maestri.as_posix()}"; cat despachos/INI-1.md',
                        'cd ../.maestri && ls'):
            self.bash(comando).check_returncode()
        for ferramenta, entrada in (
            ("Glob", {"pattern": "../.maestri/relatorios/*.md"}),
            ("Glob", {"path": "../.maestri", "pattern": "relatorios/*.md"}),
            ("Grep", {"path": "../.maestri", "pattern": "STATUS: .*"}),
        ):
            with self.subTest(ferramenta=ferramenta, entrada=entrada):
                self.hook(ferramenta=ferramenta, entrada=entrada).check_returncode()
        self.cwd = maestri / "despachos"
        self.bash("ls").check_returncode()

    def test_busca_fora_de_area_liberada(self):
        (self.raiz / "graphify-out").mkdir()
        with patch.object(sys, "path", [str(KIT), *sys.path]):
            decidir = runpy.run_path(str(KIT / "guarda.py"))["decidir"]
        # A fixture está em TEMP, que o guarda libera em execuções reais.
        with patch.dict(decidir.__globals__, {"_temporarios": list}):
            for ferramenta, entrada, permitido in (
                ("Glob", {"pattern": "../.maestri/relatorios/*.md"}, True),
                ("Grep", {"path": "../.maestri", "pattern": "STATUS: .*"}, True),
                ("Glob", {"pattern": "../src/*.py"}, False),
                ("Glob", {"path": "../.maestri", "pattern": "../src/*.py"}, False),
                ("Grep", {"path": "../src", "pattern": ".maestri"}, False),
                ("Bash", {"command": "ls"}, False),
                ("Bash", {"command": "cd ../.maestri; ls"}, True),
                ("Bash", {"command": "cd ../.maestri; cat despachos/INI-1.md"}, True),
                ("Bash", {"command": "cd ../.maestri; cat ../src/main.py"}, False),
            ):
                with self.subTest(ferramenta=ferramenta, entrada=entrada):
                    motivo = decidir({"tool_name": ferramenta, "tool_input": entrada, "cwd": self.cwd})
                    self.assertEqual(motivo is None, permitido, motivo)

    def test_caminho_absoluto_batch_em_inicio_e_guarda(self):
        batch_abs = (SKILL / "scripts" / "maestri_batch.py").as_posix()
        equipe_abs = (self.raiz.resolve() / ".maestri" / "equipe.md").as_posix()
        inicio = self.hook("inicio.py", evento="SessionStart")
        inicio.check_returncode()
        contexto = json.loads(inicio.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn(batch_abs, contexto)
        self.assertIn(equipe_abs, contexto)

        bloqueio = self.bash("npm run build", portao=False)
        self.assertEqual(bloqueio.returncode, 2)
        self.assertIn(batch_abs, bloqueio.stderr)

    def test_maestro_projeto_em_escrita_shell_guarda(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            base = Path(pasta).resolve()
            fake_home = base / "home"
            pasta_gpt = fake_home / ".maestri" / "maestro-gpt"
            pasta_gpt.mkdir(parents=True)
            proj = base / "projeto"
            (proj / ".maestri" / "despachos").mkdir(parents=True)
            destino = (proj / ".maestri" / "despachos" / "T1.md").as_posix()
            with patch.object(sys, "path", [str(KIT), *sys.path]):
                escrita_shell_permitida = runpy.run_path(str(KIT / "guarda.py"))["escrita_shell_permitida"]
            with (
                patch.dict(os.environ, {"MAESTRO_PROJETO": str(proj), "MAESTRI_WORKSPACE_PATH": ""}),
                patch.object(Path, "home", return_value=fake_home),
            ):
                self.assertTrue(escrita_shell_permitida(destino, str(pasta_gpt), proj))

    def test_turno_por_cli_noop_marcador_falha_e_caminho_acentuado(self):
        import hashlib
        import time
        sys.path.insert(0, str(SKILL / "scripts"))
        import magi_estado

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            base = Path(pasta).resolve()
            casa = base / "home"
            proj = base / "Criação em equipe"
            quadro = proj / ".maestri" / "quadro"
            quadro.mkdir(parents=True)
            (proj / ".git").mkdir()
            (proj / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            (proj / ".maestri" / "equipe.md").write_text("| Terminal |\n|---|\n| Sol |\n", encoding="utf-8")
            magi_estado.append_diario(proj, {"tipo": "despacho", "rodada": "M1", "tentativa": "t1", "tarefa": "T1", "terminal": "Sol", "por": "Maestro"})

            for cli, sessao_chave, evento_esperado in (
                ("claude", "session_id", "UserPromptSubmit"),
                ("codex", "session_id", "UserPromptSubmit"),
                ("agy", "conversationId", None),
            ):
                with self.subTest(cli=cli):
                    sessao_id = f"sessao-{cli}"
                    chave_hash = hashlib.sha256(sessao_id.encode("utf-8")).hexdigest()
                    marcador = proj / ".maestri" / "sessoes-maestro" / chave_hash
                    marcador.parent.mkdir(parents=True, exist_ok=True)
                    marcador.write_text("ok", encoding="utf-8")

                    payload = {"cwd": str(proj), sessao_chave: sessao_id}
                    bin_rapido = base / "bin_rapido"
                    bin_rapido.mkdir(exist_ok=True)
                    maestri_ok = bin_rapido / "maestri.cmd"
                    maestri_ok.write_text(
                        '@echo off\r\necho You:\r\necho   - name: "Maestro", maestro: true\r\necho Connected agents:\r\necho   - name: "Sol"\r\n',
                        encoding="utf-8",
                    )
                    env_hook = {
                        **os.environ, "HOME": str(casa), "USERPROFILE": str(casa),
                        "MAESTRI_TERMINAL_ID": "Maestro", "MAESTRI_CLI": str(maestri_ok),
                        "PATH": f"{bin_rapido}{os.pathsep}{os.environ.get('PATH', '')}",
                    }
                    # Sem prazo curto: o refresh termina nesta chamada, então as seguintes não têm pendência.
                    res1 = subprocess.run(
                        [sys.executable, "-c", SEM_PRESSA, "--cli", cli, "--evento", "turno"],
                        cwd=proj, env=env_hook, input=json.dumps(payload), capture_output=True, encoding="utf-8",
                    )
                    self.assertEqual(res1.returncode, 0, res1.stderr)
                    self.assertTrue(marcador.exists())
                    dados = json.loads(res1.stdout)
                    if cli == "agy":
                        texto = dados["injectSteps"][0]["systemMessage"]["systemMessage"]
                    else:
                        self.assertEqual(dados["hookSpecificOutput"]["hookEventName"], evento_esperado)
                        texto = dados["hookSpecificOutput"]["additionalContext"]
                    self.assertIn("DIARIO (+1):", texto)

                    # Dois prompts iguais seguidos -> segundo devolve {}; em agy, 3 chamadas -> 1 injeção
                    chamadas_extra = 2 if cli == "agy" else 1
                    for _ in range(chamadas_extra):
                        t0 = time.perf_counter()
                        res2 = subprocess.run(
                            [sys.executable, str(KIT / "inicio.py"), "--cli", cli, "--evento", "turno"],
                            cwd=proj, env=env_hook, input=json.dumps(payload), capture_output=True, encoding="utf-8",
                        )
                        ms = (time.perf_counter() - t0) * 1000
                        print(f"Unchanged turno ({cli}) full process: {ms:.1f} ms")
                        self.assertEqual(res2.returncode, 0, res2.stderr)
                        self.assertEqual(json.loads(res2.stdout), {})
                        self.assertTrue(marcador.exists())

            # Compactação gera nova chave de cursor e emite checkpoint completo
            res_compact = subprocess.run(
                [sys.executable, "-c", SEM_PRESSA, "--cli", "claude", "--evento", "inicio"],
                cwd=proj, env={**os.environ, "HOME": str(casa), "USERPROFILE": str(casa), "MAESTRI_TERMINAL_ID": "Maestro"},
                input=json.dumps({"cwd": str(proj), "session_id": "sessao-claude", "source": "compact"}),
                capture_output=True, encoding="utf-8",
            )
            self.assertEqual(res_compact.returncode, 0)
            ctx_compact = json.loads(res_compact.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("DIARIO (+1):", ctx_compact)

            # Failure in hook (bad JSON) never blocks
            for cli in ("claude", "codex", "agy"):
                bad = subprocess.run(
                    [sys.executable, str(KIT / "inicio.py"), "--cli", cli, "--evento", "turno"],
                    cwd=proj, env={**os.environ, "HOME": str(casa), "USERPROFILE": str(casa)},
                    input="{invalid", capture_output=True, encoding="utf-8",
                )
                self.assertEqual(bad.returncode, 0)
                self.assertEqual(json.loads(bad.stdout), {})

    def test_pasta_de_papel_nao_resolvida_recusa_sem_gravar_fora(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            base = Path(pasta).resolve()
            externo = base / "externo"
            (externo / ".git").mkdir(parents=True)
            casa = externo / "home_falso"
            papel = casa / ".maestri" / "maestro-gpt"
            papel.mkdir(parents=True)
            antes = set(base.rglob("*"))
            env = {k: v for k, v in os.environ.items() if k != "MAESTRO_PROJETO"}
            env.update({"HOME": str(casa), "USERPROFILE": str(casa)})
            for evento in ("inicio", "turno"):
                res = subprocess.run(
                    [sys.executable, str(KIT / "inicio.py"), "--cli", "codex", "--evento", evento],
                    cwd=papel, env=env, input=json.dumps({"cwd": str(papel), "session_id": "s-papel"}),
                    capture_output=True, encoding="utf-8",
                )
                self.assertEqual(res.returncode, 0)
                self.assertEqual(json.loads(res.stdout), {})
            self.assertEqual(set(base.rglob("*")), antes)

    def test_morte_antes_do_flush_reproduz_e_lento_fica_em_1500ms(self):
        import time
        sys.path.insert(0, str(SKILL / "scripts"))
        import magi_estado

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            base = Path(pasta).resolve()
            casa = base / "home"
            proj = base / "proj"
            (proj / ".maestri" / "quadro").mkdir(parents=True)
            (proj / ".git").mkdir()
            (proj / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            magi_estado.append_diario(proj, {"tipo": "despacho", "rodada": "M1", "tentativa": "t1", "tarefa": "T1", "terminal": "Sol", "por": "Maestro"})

            inicio_mod = runpy.run_path(str(KIT / "inicio.py"))
            with patch.object(Path, "home", return_value=casa), \
                 patch.dict(os.environ, {"MAESTRI_TERMINAL_ID": "Maestro"}), \
                 patch.object(sys, "argv", ["inicio.py", "--cli", "claude", "--evento", "turno"]), \
                 patch.object(sys, "stdin", type("S", (), {"buffer": type("B", (), {"read": lambda _s: json.dumps({"cwd": str(proj), "session_id": "s-flush"}).encode("utf-8")})()})()), \
                 patch.dict(inicio_mod["main"].__globals__, {"_emitir": lambda *_a, **_k: (_ for _ in ()).throw(BrokenPipeError("pipe"))}):
                self.assertEqual(inicio_mod["main"](), 0)
            self.assertEqual(magi_estado.ler_cursor(proj, "Maestro", "s-flush")["confirmado"], 0)

            # Replay na chamada normal seguinte
            res = rodar_turno(proj, {**os.environ, "HOME": str(casa), "USERPROFILE": str(casa),
                                     "MAESTRI_TERMINAL_ID": "Maestro"}, "s-flush", sem_pressa=True)
            self.assertEqual(res.returncode, 0)
            self.assertIn("DIARIO (+1):", json.loads(res.stdout)["hookSpecificOutput"]["additionalContext"])

            # maestri e git demorando 3 s: turno responde em <= 1.5 s e não deixa filho vivo
            bin_dir = base / "bin"
            bin_dir.mkdir()
            for nome in ("maestri", "git"):
                (bin_dir / f"lento_{nome}.py").write_text(
                    "import pathlib, time\n"
                    "time.sleep(3)\n"
                    f"pathlib.Path({str(bin_dir / (nome + '_sobreviveu'))!r}).touch()\n",
                    encoding="utf-8",
                )
            criar_cmd(bin_dir / "maestri.cmd", f'"{sys.executable}" "%~dp0lento_maestri.py"\r\n')
            # O subprocess do Windows só resolve git.exe no PATH; a troca é feita no processo do hook.
            (bin_dir / "sitecustomize.py").write_text(
                "import subprocess, sys\n"
                "_iniciar = subprocess.Popen.__init__\n"
                "def iniciar(self, args, *resto, **opcoes):\n"
                "    if isinstance(args, list) and str(args[0]).lower().endswith('maestri.cmd'):\n"
                f"        open({str(bin_dir / 'maestri_iniciou')!r}, 'w').close()\n"
                "    if isinstance(args, list) and args[:1] == ['git']:\n"
                f"        open({str(bin_dir / 'git_iniciou')!r}, 'w').close()\n"
                f"        args = [sys.executable, {str(bin_dir / 'lento_git.py')!r}, *args[1:]]\n"
                "    _iniciar(self, args, *resto, **opcoes)\n"
                "subprocess.Popen.__init__ = iniciar\n",
                encoding="utf-8",
            )
            env_lento = {
                **os.environ, "HOME": str(casa), "USERPROFILE": str(casa), "PYTHONPATH": str(bin_dir),
                "MAESTRI_TERMINAL_ID": "Maestro",
                "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
            }
            lancados = [bin_dir / "maestri_iniciou", bin_dir / "git_iniciou"]
            # O limite vale em toda tentativa. Repetir só garante que os dois filhos lentos foram lançados:
            # com a máquina carregada, o arranque sozinho pode gastar o prazo e o hook nem chega neles.
            for tentativa in range(5):
                t0 = time.perf_counter()
                res_lento = rodar_turno(proj, env_lento, f"s-lento-{tentativa}")
                decorrido = time.perf_counter() - t0
                self.assertEqual(res_lento.returncode, 0)
                self.assertLessEqual(decorrido, 1.5)
                self.assertEqual(len(res_lento.stdout.splitlines()), 1)
                json.loads(res_lento.stdout)
                if all(marca.exists() for marca in lancados):
                    break
            self.assertTrue(all(marca.exists() for marca in lancados), lancados)
            time.sleep(3.2)
            for nome in ("maestri", "git"):
                self.assertFalse((bin_dir / f"{nome}_sobreviveu").exists(), nome)

    def test_trava_tomada_durante_o_turno_nao_prende_o_hook(self):
        for tipo in ("cursor", "diario"):
            with self.subTest(trava=tipo):
                # Só conta a tentativa em que o turno chegou ao maestri; o limite vale em todas.
                self.assertTrue(any(self._turno_com_trava_tardia(tipo) for _ in range(5)),
                                "o turno nunca chegou ao maestri")

    def _turno_com_trava_tardia(self, tipo):
        import threading
        import time

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            base = Path(pasta).resolve()
            _casa, proj, env = projeto_com_evento(base)
            import magi_estado
            caminho = magi_estado._caminho_cursor(proj, "Maestro", "s-tarde")
            recurso = "cursor-" + magi_estado._hash(caminho.name)[:24] if tipo == "cursor" else "diario"
            (base / "lento").mkdir()
            lento = base / "lento" / "maestri.cmd"
            # O hook já está no meio do turno quando o maestri roda: só então a trava é tomada.
            criar_cmd(lento, 'type nul > "%~dp0..\\chegou"\r\n:espera\r\n'
                             'if not exist "%~dp0..\\tomada" goto espera\r\n' + LISTAGEM_CMD)
            soltar = threading.Event()

            def segurar():
                fim = time.monotonic() + 2
                while not (base / "chegou").exists():
                    if time.monotonic() >= fim or soltar.wait(0.005):
                        return
                with magi_estado.adquirir_lock(proj, recurso, dono="outro", timeout=2):
                    (base / "tomada").touch()
                    soltar.wait(3)

            fio = threading.Thread(target=segurar)
            fio.start()
            try:
                t0 = time.perf_counter()
                preso = rodar_turno(
                    proj, {**env, "PATH": f"{lento.parent}{os.pathsep}{env['PATH']}"}, "s-tarde")
                decorrido = time.perf_counter() - t0
                tomada = (base / "tomada").exists()
            finally:
                soltar.set()
                fio.join()
            self.assertEqual(preso.returncode, 0, preso.stderr)
            self.assertLessEqual(decorrido, 1.5)
            if not tomada:
                return False
            self.assertEqual(preso.stdout.splitlines(), ["{}"])
            seguinte = rodar_turno(proj, env, "s-tarde", sem_pressa=True)
            self.assertIn("DIARIO (+1):", seguinte.stdout)
            return True

    def test_trava_do_cursor_disputada_na_hora_da_saida_nao_prende_o_hook(self):
        import io
        import threading
        import time

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            base = Path(pasta).resolve()
            casa, proj, env = projeto_com_evento(base)
            import magi_estado
            caminho = magi_estado._caminho_cursor(proj, "Maestro", "s-saida")
            recurso = "cursor-" + magi_estado._hash(caminho.name)[:24]
            inicio_mod = runpy.run_path(str(KIT / "inicio.py"))
            decidido, soltar, saidas, fios = threading.Event(), threading.Event(), [], []

            def segurar():
                try:
                    with magi_estado.adquirir_lock(proj, recurso, dono="outro"):
                        decidido.set()
                        soltar.wait(3)
                except magi_estado.LockOcupado:
                    decidido.set()

            def emitir(_cli, _evento, texto):
                # Outro dono pede a trava depois de o hook já ter decidido o que entregar.
                fios.append(threading.Thread(target=segurar))
                fios[0].start()
                decidido.wait(3)
                saidas.append(texto)

            entrada = json.dumps({"cwd": str(proj), "session_id": "s-saida"}).encode("utf-8")
            try:
                with patch.object(Path, "home", return_value=casa), \
                     patch.dict(os.environ, env), \
                     patch.object(sys, "argv", ["inicio.py", "--cli", "claude", "--evento", "turno"]), \
                     patch.object(sys, "stdin", type("S", (), {"buffer": io.BytesIO(entrada)})()), \
                     patch.dict(inicio_mod["main"].__globals__, {"_emitir": emitir}):
                    t0 = time.perf_counter()
                    self.assertEqual(inicio_mod["main"](), 0)
                    decorrido = time.perf_counter() - t0
            finally:
                soltar.set()
                for fio in fios:
                    fio.join()
            self.assertLessEqual(decorrido, 1.5)
            self.assertIn("DIARIO (+1):", saidas[0])
            self.assertEqual(magi_estado.ler_cursor(proj, "Maestro", "s-saida")["confirmado"], 1)

    def test_lock_cursor_ocupado_paralelo_agy_e_sem_session_id(self):
        import time
        sys.path.insert(0, str(SKILL / "scripts"))
        import magi_estado

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            base = Path(pasta).resolve()
            casa = base / "home"
            proj = base / "proj"
            (proj / ".maestri" / "quadro").mkdir(parents=True)
            (proj / ".git").mkdir()
            (proj / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            magi_estado.append_diario(proj, {"tipo": "despacho", "rodada": "M1", "tentativa": "t1", "tarefa": "T1", "terminal": "Sol", "por": "Maestro"})
            bin_rapido = base / "bin_rapido"
            bin_rapido.mkdir(exist_ok=True)
            maestri_ok = bin_rapido / "maestri.cmd"
            maestri_ok.write_text(
                '@echo off\r\necho You:\r\necho   - name: "Maestro", maestro: true\r\necho Connected agents:\r\necho   - name: "Sol"\r\n',
                encoding="utf-8",
            )
            env_base = {
                **os.environ, "HOME": str(casa), "USERPROFILE": str(casa),
                "MAESTRI_TERMINAL_ID": "Maestro", "MAESTRI_CLI": str(maestri_ok),
                "PATH": f"{bin_rapido}{os.pathsep}{os.environ.get('PATH', '')}",
            }

            # 1. Sem session_id / conversationId: inicio emite checkpoint read-only, turno devolve {}, zero cursor gravado
            for cli in ("claude", "codex", "agy"):
                r_ini = subprocess.run(
                    [sys.executable, "-c", SEM_PRESSA, "--cli", cli, "--evento", "inicio"],
                    cwd=proj, env=env_base, input=json.dumps({"cwd": str(proj)}),
                    capture_output=True, encoding="utf-8",
                )
                self.assertEqual(r_ini.returncode, 0)
                self.assertIn("DIARIO (+1):", r_ini.stdout)
                r_trn = subprocess.run(
                    [sys.executable, str(KIT / "inicio.py"), "--cli", cli, "--evento", "turno"],
                    cwd=proj, env=env_base, input=json.dumps({"cwd": str(proj)}),
                    capture_output=True, encoding="utf-8",
                )
                self.assertEqual(r_trn.returncode, 0)
                self.assertEqual(json.loads(r_trn.stdout), {})
            cursores_dir = proj / ".maestri" / "quadro" / "cursores"
            self.assertEqual(list(cursores_dir.glob("*.json")) if cursores_dir.exists() else [], [])

            # 2. Cursor lock segurado por 5 s em outro processo: turno devolve {} em <= 1.5 s com 1 linha JSON e evento pendente
            caminho_cur = magi_estado._caminho_cursor(proj, "Maestro", "s-lock")
            recurso_cur = "cursor-" + magi_estado._hash(caminho_cur.name)[:24]
            holder_code = (
                f"import sys, time; sys.path.insert(0, {str(SKILL / 'scripts')!r}); import magi_estado; "
                f"l = magi_estado.adquirir_lock({str(proj)!r}, {recurso_cur!r}, dono='outro'); "
                f"print('locked', flush=True); time.sleep(5); l.liberar()"
            )
            holder = subprocess.Popen(
                [sys.executable, "-c", holder_code],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                self.assertEqual(holder.stdout.readline().strip(), "locked")
                t0 = time.perf_counter()
                r_busy = subprocess.run(
                    [sys.executable, str(KIT / "inicio.py"), "--cli", "claude", "--evento", "turno"],
                    cwd=proj, env=env_base, input=json.dumps({"cwd": str(proj), "session_id": "s-lock"}),
                    capture_output=True, encoding="utf-8",
                )
                decorrido = time.perf_counter() - t0
                self.assertEqual(r_busy.returncode, 0)
                self.assertLessEqual(decorrido, 1.5)
                self.assertEqual(len(r_busy.stdout.splitlines()), 1)
                self.assertEqual(json.loads(r_busy.stdout), {})
            finally:
                holder.terminate()
                holder.wait(timeout=5)
                holder.stdout.close()
                holder.stderr.close()

            # 3. Duas chamadas agy paralelas na mesma sessão: exatamente uma injeta, outra devolve {}
            p1 = subprocess.Popen(
                [sys.executable, "-c", SEM_PRESSA, "--cli", "agy", "--evento", "turno"],
                cwd=proj, env=env_base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                encoding="utf-8",
            )
            p2 = subprocess.Popen(
                [sys.executable, "-c", SEM_PRESSA, "--cli", "agy", "--evento", "turno"],
                cwd=proj, env=env_base, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                encoding="utf-8",
            )
            payload_agy = json.dumps({"cwd": str(proj), "conversationId": "agy-par"})
            out1, _ = p1.communicate(payload_agy, timeout=10)
            out2, _ = p2.communicate(payload_agy, timeout=10)
            self.assertEqual((p1.returncode, p2.returncode), (0, 0))
            d1, d2 = json.loads(out1), json.loads(out2)
            injetados = [d for d in (d1, d2) if "injectSteps" in d]
            vazios = [d for d in (d1, d2) if d == {}]
            self.assertEqual(len(injetados), 1, (d1, d2))
            self.assertEqual(len(vazios), 1, (d1, d2))
