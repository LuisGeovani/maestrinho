import io
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import recrutar


FIXTURE = Path(__file__).resolve().parents[3] / ".maestri" / "contexto" / "presets-base.md"


class TestRecrutar(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {recrutar.FIXTURE_ENV: str(FIXTURE)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def executar(self, argv):
        saida, erro = io.StringIO(), io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erro):
            codigo = recrutar.main(argv)
        return codigo, saida.getvalue().strip(), erro.getvalue()

    def test_dry_run_claude(self):
        codigo, saida, _ = self.executar([
            "Faisca", "--ferramenta", "claude", "--modelo", "sonnet", "--effort", "high", "--dry-run",
        ])
        self.assertEqual(codigo, 0)
        self.assertEqual(
            saida,
            'maestri recruit "Faisca" --command "claude --model sonnet --effort high --add-dir ../../.."',
        )

    @patch.object(recrutar.inventario, "modelos_codex_cache")
    def test_dry_run_codex_mantem_bloco_maestri_do_preset(self, cache):
        cache.return_value = [{
            "slug": "gpt-6.2-sol",
            "supported_reasoning_levels": [{"effort": "low"}, {"effort": "medium"}, {"effort": "high"}],
        }]
        codigo, saida, _ = self.executar([
            "Faisca", "--ferramenta", "codex", "--modelo", "gpt-6.2-sol", "--effort", "high", "--dry-run",
        ])
        self.assertEqual(codigo, 0)
        self.assertEqual(
            saida,
            'maestri recruit "Faisca" --command "codex -m gpt-6.2-sol -c model_reasoning_effort=high '
            '--add-dir ../../.. -c \\"shell_environment_policy.set.MAESTRI_PIPE=\'$env:MAESTRI_PIPE\'\\" '
            '-c \\"shell_environment_policy.set.MAESTRI_TERMINAL_ID=\'$env:MAESTRI_TERMINAL_ID\'\\" '
            '-c \\"shell_environment_policy.set.MAESTRI_WORKSPACE_ID=\'$env:MAESTRI_WORKSPACE_ID\'\\" '
            '-c \\"shell_environment_policy.set.MAESTRI_DATA_DIR=\'$env:MAESTRI_DATA_DIR\'\\" '
            '-c \\"shell_environment_policy.set.MAESTRI_CLI=\'$env:MAESTRI_CLI\'\\""',
        )

    @patch.object(recrutar.inventario, "modelos_agy", return_value="gemini-4-neon[medium,high]")
    def test_dry_run_agy_acrescenta_effort_em_modelo_com_variante(self, _modelos):
        codigo, saida, _ = self.executar([
            "Faisca", "--ferramenta", "agy", "--modelo", "gemini-4-neon", "--effort", "high", "--dry-run",
        ])
        self.assertEqual(codigo, 0)
        self.assertEqual(
            saida,
            'maestri recruit "Faisca" --command "agy --model gemini-4-neon-high --dangerously-skip-permissions --add-dir ../../.."',
        )

    def test_dry_run_opencode_usa_preset_sem_effort(self):
        codigo, saida, _ = self.executar([
            "Faisca", "--ferramenta", "opencode", "--modelo", "deepseek-v4.1-flash-free", "--dry-run",
        ])
        self.assertEqual(codigo, 0)
        self.assertEqual(
            saida,
            'maestri recruit "Faisca" --command "$env:OPENCODE_CONFIG=\\"'
            'C:/Users/Usuário/Documents/Desenvolvimento Web/maestrinho/skills/maestro-equipe/'
            'maestro/opencode-gratis.json\\"; opencode --standalone"',
        )

    def test_modelo_agy_sem_variante_nao_recebe_sufixo(self):
        with patch.object(recrutar.inventario, "modelos_agy", return_value="gemini-pro-orchestrator-neon"):
            codigo, saida, _ = self.executar([
                "Faisca", "--ferramenta", "agy", "--modelo", "gemini-pro-orchestrator-neon",
                "--effort", "medium", "--dry-run",
            ])
        self.assertEqual(codigo, 0)
        self.assertIn("agy --model gemini-pro-orchestrator-neon --dangerously-skip-permissions --add-dir ../../..", saida)

    def test_falha_de_preset_show_da_mensagem_clara_sem_executar_recruit(self):
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(recrutar.subprocess, "run", return_value=type("Proc", (), {
                 "returncode": 1, "stdout": "", "stderr": "não é terminal Maestro",
             })()) as run:
            codigo, _, erro = self.executar([
                "Faisca", "--ferramenta", "opencode", "--modelo", "free", "--dry-run",
            ])
        self.assertEqual(codigo, 2)
        self.assertIn('`maestri preset show "OpenCode Gratis"` falhou', erro)
        self.assertIn("não é terminal Maestro", erro)
        run.assert_called_once_with(
            ["maestri", "preset", "show", "OpenCode Gratis"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20, check=False,
        )

    @patch.object(recrutar.inventario, "modelos_codex_cache")
    def test_execucao_real_chama_maestri_com_papel_conta_e_replace(self, cache):
        cache.return_value = [{
            "slug": "gpt-6.2-sol",
            "supported_reasoning_levels": [{"effort": "high"}],
        }]
        comando = (
            'codex -m gpt-6.2-sol -c model_reasoning_effort=high --add-dir ../../.. '
            '-c "shell_environment_policy.set.MAESTRI_PIPE=\'$env:MAESTRI_PIPE\'" '
            '-c "shell_environment_policy.set.MAESTRI_TERMINAL_ID=\'$env:MAESTRI_TERMINAL_ID\'" '
            '-c "shell_environment_policy.set.MAESTRI_WORKSPACE_ID=\'$env:MAESTRI_WORKSPACE_ID\'" '
            '-c "shell_environment_policy.set.MAESTRI_DATA_DIR=\'$env:MAESTRI_DATA_DIR\'" '
            '-c "shell_environment_policy.set.MAESTRI_CLI=\'$env:MAESTRI_CLI\'"'
        )
        chamada = [
            "maestri", "recruit", "Faisca", "--command", comando,
            "--role", "Worker", "--account", "lm", "--replace", "Faisca",
        ]
        with patch.object(recrutar.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
            codigo, _, erro = self.executar([
                "Faisca", "--ferramenta", "codex", "--modelo", "gpt-6.2-sol", "--effort", "high",
                "--papel", "Worker", "--conta", "lm", "--replace",
            ])
        self.assertEqual(codigo, 0, erro)
        run.assert_called_once_with(chamada, check=False)

    def test_execucao_real_opencode_preserva_comando_completo_do_preset(self):
        comando = (
            '$env:OPENCODE_CONFIG="C:/Users/Usuário/Documents/Desenvolvimento Web/maestrinho/'
            'skills/maestro-equipe/maestro/opencode-gratis.json"; opencode --standalone'
        )
        chamada = ["maestri", "recruit", "Faisca", "--command", comando]
        with patch.object(recrutar.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
            codigo, _, erro = self.executar([
                "Faisca", "--ferramenta", "opencode", "--modelo", "deepseek-v4.1-flash-free",
            ])
        self.assertEqual(codigo, 0, erro)
        run.assert_called_once_with(chamada, check=False)
        self.assertEqual(run.call_args.args[0][4], comando)

    def test_esforco_ausente_e_exigido_nas_tres_ferramentas(self):
        for ferramenta, modelo in (
            ("claude", "sonnet"), ("codex", "gpt-6.2-sol"), ("agy", "gemini-4-neon"),
        ):
            with self.subTest(ferramenta=ferramenta):
                erro = io.StringIO()
                with patch.object(recrutar.subprocess, "run") as run, redirect_stderr(erro):
                    with self.assertRaises(SystemExit) as exc:
                        recrutar.main([
                            "Faisca", "--ferramenta", ferramenta, "--modelo", modelo, "--dry-run",
                        ])
                self.assertEqual(exc.exception.code, 2)
                self.assertIn("--effort é obrigatório", erro.getvalue())
                run.assert_not_called()

    def test_esforco_nao_e_aceito_em_opencode(self):
        codigo, _, erro = self.executar([
            "Faisca", "--ferramenta", "opencode", "--modelo", "free", "--effort", "high", "--dry-run",
        ])
        self.assertEqual(codigo, 2)
        self.assertIn("OpenCode Gratis não aceita --effort", erro)

    @patch.object(recrutar.inventario, "modelos_codex_cache")
    @patch.object(recrutar.inventario, "modelos_agy", return_value="gemini-4-neon[medium,high]")
    def test_esforco_invalido_e_rejeitado_por_claude_codex_e_agy(self, _agy, cache):
        cache.return_value = [{
            "slug": "gpt-6.2-sol",
            "supported_reasoning_levels": [{"effort": "high"}],
        }]
        casos = (
            ("claude", "sonnet", "gpt-6.2-sol", "invalid"),
            ("codex", "gpt-6.2-sol", "gpt-6.2-sol", "medium"),
            ("agy", "gemini-4-neon", "gpt-6.2-sol", "invalid"),
        )
        for ferramenta, modelo, _, effort in casos:
            with self.subTest(ferramenta=ferramenta):
                codigo, _, erro = self.executar([
                    "Faisca", "--ferramenta", ferramenta, "--modelo", modelo,
                    "--effort", effort, "--dry-run",
                ])
                self.assertEqual(codigo, 2)
                self.assertIn("effort", erro)

    @patch.object(recrutar.inventario, "modelos_agy", return_value="falhou (agy offline)")
    def test_falha_de_modelos_agy_da_erro_claro(self, _agy):
        codigo, _, erro = self.executar([
            "Faisca", "--ferramenta", "agy", "--modelo", "gemini-4-neon", "--effort", "high", "--dry-run",
        ])
        self.assertEqual(codigo, 2)
        self.assertIn("não foi possível validar o modelo Antigravity", erro)
        self.assertIn("agy offline", erro)


if __name__ == "__main__":
    unittest.main()
