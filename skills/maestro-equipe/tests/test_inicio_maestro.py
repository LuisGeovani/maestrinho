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
        quadro.mkdir()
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
        quadro.mkdir()
        (quadro / "pendencias.md").write_text(" \n", encoding="utf-8")
        vazio = self.hook("inicio.py", evento="SessionStart")
        vazio.check_returncode()
        self.assertEqual(json.loads(ausente.stdout), json.loads(vazio.stdout))
        self.assertNotIn("Pendências da sessão anterior", ausente.stdout)

    def test_pendencias_longas_sao_cortadas(self):
        quadro = self.raiz / ".maestri" / "quadro"
        quadro.mkdir()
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
        quadro.mkdir()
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
        with tempfile.TemporaryDirectory() as pasta:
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
                self.assertTrue(escrita_shell_permitida(destino, str(pasta_gpt)))
