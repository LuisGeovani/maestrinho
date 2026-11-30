import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import inventario


class TestGraphifyInventario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def test_graphify_imprime_versao_e_detecta_skill_ou_plugin_das_quatro_ferramentas(self):
        for rel in (
            ".claude/skills/graphify",
            ".codex/skills/graphify",
            ".config/opencode/plugins",
            ".gemini/config/skills/graphify",
        ):
            (self.home / rel).mkdir(parents=True, exist_ok=True)
        (self.home / ".config/opencode/plugins/graphify.js").write_text("plugin", encoding="utf-8")
        with patch.object(inventario.shutil, "which", return_value="graphify"), \
             patch.object(inventario, "versao", return_value="0.9.123"):
            linha, faltam = inventario.graphify_status(self.home)
        self.assertEqual(
            linha,
            "Graphify: 0.9.123 | skill em claude/codex/opencode/antigravity: sim/sim/sim/sim",
        )
        self.assertEqual(faltam, [])

    def test_graphify_avisa_quando_cli_ou_skills_estao_ausentes(self):
        user_base = self.home / "user-base"
        scripts = user_base / f"Python{sys.version_info.major}{sys.version_info.minor}" / "Scripts"
        scripts.mkdir(parents=True)
        (scripts / "graphify.exe").write_text("fake", encoding="utf-8")
        with patch.object(inventario.shutil, "which", return_value=None), \
             patch.object(inventario.site, "USER_BASE", str(user_base)), \
             patch.object(inventario, "versao", return_value="?") as obter_versao:
            linha, faltam = inventario.graphify_status(self.home)
        obter_versao.assert_called_once()
        self.assertIn("skill em claude/codex/opencode/antigravity: não/não/não/não", linha)
        self.assertEqual(faltam, ["graphify CLI", "claude", "codex", "opencode", "antigravity"])


class TestPresetsInventario(unittest.TestCase):
    def linhas_do_preset_codex(self, *, omitir=None):
        variaveis = (
            "MAESTRI_CLI", "MAESTRI_DATA_DIR", "MAESTRI_PIPE", "MAESTRI_TERMINAL_ID", "MAESTRI_WORKSPACE_ID",
        )
        opcoes = " ".join(f'-c "shell_environment_policy.set.{nome}=x"' for nome in variaveis if nome != omitir)
        with patch.object(inventario, "rodar", side_effect=[
            ('Presets:\n"Codex"\n', ""),
            (f"Command: codex {opcoes}\n", ""),
        ]):
            return inventario.presets_com_caminho_fixo("maestri", "Pro")

    def test_codex_com_todas_as_variaveis_maestri(self):
        self.assertIn('  "Codex" → Codex → Codex | MAESTRI_* presentes', self.linhas_do_preset_codex())

    def test_codex_avisa_qual_variavel_maestri_falta(self):
        linhas = self.linhas_do_preset_codex(omitir="MAESTRI_WORKSPACE_ID")
        self.assertIn('  "Codex" → Codex → Codex | aviso: faltam MAESTRI_WORKSPACE_ID', linhas)

    def test_presets_nao_verificados_fora_do_maestro(self):
        with patch.object(inventario, "rodar", return_value=(None, "not the Maestro")) as rodar:
            linhas = inventario.presets_com_caminho_fixo("maestri", "Pro")
        self.assertEqual(linhas, ["Presets: não verificado (só o terminal Maestro lê os presets)"])
        rodar.assert_called_once_with(["maestri", "preset", "list"], timeout=20)

    def test_lista_presets_basicos_sem_sugerir_pares_effort_e_indica_recrutar(self):
        with patch.object(inventario, "rodar", side_effect=[
            ('Presets:\n"Codex"\n"OpenCode Gratis"\n', ""),
            ('Command: codex -c "shell_environment_policy.set.MAESTRI_PIPE=x"\n', ""),
            ("Command: opencode --model deepseek-v4.1-flash-free\n", ""),
        ]):
            linhas = inventario.presets_com_caminho_fixo("maestri", "Pro")

        texto = "\n".join(linhas)
        self.assertIn('"Codex" → Codex → Codex', texto)
        self.assertIn('"OpenCode Gratis" → OpenCode → grátis', texto)
        self.assertIn("scripts/recrutar.py", texto)
        self.assertNotIn("Preset sugerido", texto)
        self.assertNotIn("Codex Luna", texto)
        self.assertNotIn("Agy Flash", texto)


if __name__ == "__main__":
    unittest.main()
