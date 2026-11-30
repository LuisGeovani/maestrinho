import io
import runpy
import subprocess
import tempfile
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "maestro" / "instalar.py"


class TestInstalar(unittest.TestCase):
    def test_dry_run_imprime_sem_gravar_ou_chamar_subprocess(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        saida = io.StringIO()
        with patch.object(sys, "argv", [str(SCRIPT), "--dry-run"]), \
             patch.object(Path, "write_text") as gravar, \
             patch.object(Path, "open") as abrir_path, \
             patch("builtins.open") as abrir_builtin, \
             patch.object(subprocess, "run") as executar, \
             redirect_stdout(saida):
            self.assertEqual(instalar["main"](), 0)

        texto = saida.getvalue()
        caminho = SCRIPT.parent.as_posix()
        self.assertIn(
            f'claude --model opus --append-system-prompt-file "{caminho}/sistema.md" '
            f'--settings "{caminho}/settings.gerado.json"',
            texto,
        )
        self.assertNotIn("--effort", texto)
        gravar.assert_not_called()
        abrir_path.assert_not_called()
        abrir_builtin.assert_not_called()
        executar.assert_not_called()
        self.assertIn("PreToolUse", texto)
        self.assertIn("guarda.py", texto)

    def test_instalacao_normal_grava_settings_sem_effort(self):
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
            self.assertNotIn("--effort", comando)

    def test_effort_explicito_aparece_no_comando(self):
        instalar = runpy.run_path(str(SCRIPT), run_name="instalar_test")
        saida = io.StringIO()
        with patch.object(sys, "argv", [str(SCRIPT), "--effort", "high"]), \
             patch.object(Path, "write_text"), redirect_stdout(saida):
            self.assertEqual(instalar["main"](), 0)
        comando = next(line.strip() for line in saida.getvalue().splitlines()
                       if line.strip().startswith("claude --model"))
        self.assertIn("--effort high", comando)


if __name__ == "__main__":
    unittest.main()
