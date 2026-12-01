import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "criar_papel.py"
sys.path.insert(0, str(SCRIPT.parent))
import criar_papel


class TestCriarPapel(unittest.TestCase):
    def test_raiz_sem_agents_md_e_regras_antigravity(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            self.assertFalse((raiz / "AGENTS.md").exists())
            self.assertFalse((raiz / "CLAUDE.md").exists())
            self.assertFalse((raiz / "GEMINI.md").exists())

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "Teste",
                    "--projeto",
                    "proj-teste",
                    "--raiz",
                    str(raiz),
                    "--modelo",
                    "Gemini 4 Hydrogen",
                    "--familia",
                    "Gemini",
                    "--perfis",
                    "Volume,Revisor",
                    "--ferramenta",
                    "agy",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)

            destino = raiz / ".maestri" / "papeis" / "Teste.md"
            self.assertTrue(destino.is_file())
            texto = destino.read_text(encoding="utf-8")

            self.assertIn("leia os que existirem entre AGENTS.md, CLAUDE.md e GEMINI.md", texto)
            self.assertIn("insumo indispensável citado no despacho", texto)
            self.assertIn("AGENTS.md, CLAUDE.md e GEMINI.md nunca são insumo indispensável", texto)
            self.assertNotIn("arquivo faltando", texto.lower())
            self.assertIsNone(re.search(r"arquivo\s+(?:faltando|ausente).{0,30}pare", texto, re.I))
            for frase in re.split(r"[.;\n]", texto):
                if any(doc in frase for doc in ("AGENTS.md", "CLAUDE.md", "GEMINI.md")):
                    self.assertNotIn("pare", frase.lower())

            self.assertIn("Comandos de leitura e teste dentro da raiz do projeto", texto)
            self.assertIn("a aprovação vale só para os comandos da lista, dentro da raiz", texto)
            self.assertIn("python -m unittest", texto)
            self.assertIn("git status/diff/log", texto)
            self.assertIn("Continuam proibidos git de escrita, instalar pacote, rede para hosts não citados no despacho e escrita fora da raiz.", texto)

            self.assertNotIn("até 5 apontamentos", texto)
            self.assertIn("Se o plugin superpowers estiver disponível, use as skills de método", texto)
            self.assertIn("não use subagent-driven-development, dispatching-parallel-agents nem finishing-a-development-branch", texto)
            self.assertIn("nunca faça commit, merge, worktree ou PR por conta de uma skill: o despacho e o Maestro mandam.", texto)
            self.assertIn("O effort de cada tarefa é definido pelo Maestro no despacho (linha `Roteamento:`)", texto)
            self.assertNotIn("<EFFORT>", texto)

    def test_rejeita_effort_com_erro_claro(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "Teste",
                    "--projeto",
                    "proj-teste",
                    "--raiz",
                    tmp,
                    "--modelo",
                    "Gemini 4 Hydrogen",
                    "--effort",
                    "medium",
                    "--familia",
                    "Gemini",
                    "--perfis",
                    "Volume",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("--effort", proc.stderr)
            self.assertIn("definido pelo Maestro em cada despacho", proc.stderr)

    def _gerar_claude(self, raiz, ferramenta=None):
        cmd = [
            sys.executable,
            str(SCRIPT),
            "Cedro",
            "--projeto",
            "proj-teste",
            "--raiz",
            str(raiz),
            "--modelo",
            "Sonnet 5.5",
            "--familia",
            "Claude",
            "--perfis",
            "Revisor",
        ]
        if ferramenta:
            cmd.extend(["--ferramenta", ferramenta])
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return (raiz / ".maestri" / "papeis" / "Cedro.md").read_text(encoding="utf-8")

    def test_claude_importa_agents_md_somente_sem_claude_md_na_raiz(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            texto_sem = self._gerar_claude(raiz)
            self.assertNotIn("@../../../AGENTS.md", texto_sem)

            (raiz / "AGENTS.md").write_text("# Regras\n", encoding="utf-8")
            texto_so_agents = self._gerar_claude(raiz)
            self.assertIn("\n@../../../AGENTS.md\n", texto_so_agents)

            (raiz / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
            texto_com_claude = self._gerar_claude(raiz)
            self.assertNotIn("@../../../AGENTS.md", texto_com_claude)

    def test_claude_antigravity_nao_importa_agents_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "AGENTS.md").write_text("# Regras\n", encoding="utf-8")
            texto = self._gerar_claude(raiz, ferramenta="agy")
            self.assertNotIn("@../../../AGENTS.md", texto)

    def test_aplicar_papel_claude_desativa_sugestoes_preservando_settings(self):
        for ferramenta, settings_iniciais in (
            (None, None), (None, {"enabledPlugins": {"plugin": True}, "promptSuggestionEnabled": True}),
            ("agy", {"promptSuggestionEnabled": True}),
        ):
            with (
                self.subTest(ferramenta=ferramenta, settings_iniciais=settings_iniciais),
                tempfile.TemporaryDirectory() as tmp,
            ):
                raiz = Path(tmp)
                outra_pasta = raiz / ".maestri" / "roles" / "outro"
                outra_pasta.mkdir(parents=True)
                (outra_pasta / "role.json").write_text('{"name":"Cedro 2"}', encoding="utf-8")
                pasta = raiz / ".maestri" / "roles" / "id-cedro"
                settings = pasta / ".claude" / "settings.local.json"
                argv = [
                    str(SCRIPT), "Cedro", "--projeto", "proj-teste", "--raiz", tmp, "--modelo", "Sonnet 5.5",
                    "--familia", "Claude", "--perfis", "Revisor", "--aplicar",
                ]
                if ferramenta:
                    argv.extend(["--ferramenta", ferramenta])

                def aplicar(*_):
                    pasta.mkdir()
                    (pasta / "role.json").write_text('{"name":"Cedro"}', encoding="utf-8")
                    if settings_iniciais is not None:
                        settings.parent.mkdir()
                        settings.write_text(json.dumps(settings_iniciais), encoding="utf-8")
                    return "create", None

                with (
                    patch.object(sys, "argv", argv),
                    patch.object(sys.stdout, "reconfigure"),
                    patch("builtins.print"),
                    patch.object(criar_papel, "aplicar", side_effect=aplicar),
                ):
                    self.assertEqual(criar_papel.principal(), 0)
                esperado = dict(settings_iniciais or {})
                if not ferramenta:
                    esperado["promptSuggestionEnabled"] = False
                self.assertEqual(json.loads(settings.read_text(encoding="utf-8")), esperado)
                self.assertFalse((outra_pasta / ".claude").exists())


if __name__ == "__main__":
    unittest.main()
