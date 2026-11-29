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


if __name__ == "__main__":
    unittest.main()
