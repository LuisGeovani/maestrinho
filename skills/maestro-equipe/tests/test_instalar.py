import io
import json
import shutil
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

    def test_atualiza_hooks_sem_duplicar_e_preserva_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            pasta = Path(temp)
            instalador = pasta / SCRIPT.name
            shutil.copy2(SCRIPT, instalador)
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
            self.assertEqual(set(hooks), {"PreToolUse", "PostToolUse", "SessionStart"})
            for regras in hooks.values():
                self.assertEqual(len(regras), 1)
                self.assertEqual(len(regras[0]["hooks"]), 1)
            self.assertTrue(hooks["PreToolUse"][0]["hooks"][0]["command"].endswith(" --portao"))
            self.assertEqual(hooks["PostToolUse"][0]["matcher"], "Bash|PowerShell")
            inicio = hooks["SessionStart"][0]
            self.assertEqual(inicio["matcher"], "startup|resume|clear|compact")
            self.assertIn("inicio.py", inicio["hooks"][0]["command"])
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


if __name__ == "__main__":
    unittest.main()
