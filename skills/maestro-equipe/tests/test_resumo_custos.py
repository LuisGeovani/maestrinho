import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[3]
SCRIPT = RAIZ / "skills" / "maestro-equipe" / "scripts" / "resumo_custos.py"


class TestResumoCustos(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.temp.name)
        (self.raiz / ".maestri").mkdir()
        self.subdir = self.raiz / "sub" / "pasta"
        self.subdir.mkdir(parents=True)

    def tearDown(self):
        self.temp.cleanup()

    def executar(self, *args):
        ambiente = os.environ.copy()
        ambiente["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.subdir,
            text=True,
            encoding="utf-8",
            env=ambiente,
            capture_output=True,
            check=False,
        )

    def gravar_log(self, *linhas):
        (self.raiz / ".maestri" / "distribuicao.log").write_text(
            "\n".join(linhas) + "\n", encoding="utf-8"
        )

    def test_layouts_atuais_e_antigos_agregam_em_cinco_linhas(self):
        self.gravar_log(
            "2026-06-01T12:00:00Z\tA1\tLua\tGPT\tpool-a\tmotivo\t12\tP\t40\t{}\tbásico",
            "2026-06-02T12:00:00Z\tA2\tCedro\tClaude\tpool-b\tmotivo\t8\tM\t50\tintermediário",
            "2026-06-03T12:00:00Z\tA3\tCinza\tGemini\tpool-c\tmotivo",
            "2026-06-04T12:00:00Z\tA4\tMusgo\tOpen\tfree\tmotivo\tdesconhecido\tP\t0",
            "2026-06-05T12:00:00Z\tA5\tLua\tGPT\tpool-a\tmotivo\t3\tP\t0\t{\"pares\": []}",
            "linha-malformada",
            "data-inválida\tA6\tN\tF\tP\tmotivo\t99\tP\t0\t{}\tbásico",
        )

        resultado = self.executar()

        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(
            resultado.stdout.splitlines(),
            [
                "Total de custo: 23",
                "Seções: 5",
                "Por degrau: básico 12 · intermediário 8 · pesado 0 · sem degrau 3",
                "Por família: Claude 8 · GPT 15 · Gemini 0 · Open 0",
                "Por terminal: Cedro 8 · Cinza 0 · Lua 15 · Musgo 0",
            ],
        )
        self.assertEqual(resultado.stderr, "")

    def test_filtros_data_inclusiva_e_prefixo_combinam_com_case_sensitivity(self):
        self.gravar_log(
            "2026-06-01T00:00:00Z\tREG-A\tT1\tF1\tpool\tm\t9\tP\t0\t{}\tbásico",
            "2026-06-02T00:00:00Z\tREG-B\tT2\tF2\tpool\tm\t3\tP\t0\t{}\tintermediário",
            "2026-06-03T00:00:00Z\treg-A\tT3\tF3\tpool\tm\t11\tP\t0\t{}\tpesado",
            "2026-06-02T23:59:59Z\tREG-A2\tT4\tF4\tpool\tm\t4\tP\t0\t{}\tpesado",
        )

        resultado = self.executar("--desde", "2026-06-02", "--rodada", "REG")

        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(
            resultado.stdout.splitlines(),
            [
                "Total de custo: 7",
                "Seções: 2",
                "Por degrau: básico 0 · intermediário 3 · pesado 4 · sem degrau 0",
                "Por família: F2 3 · F4 4",
                "Por terminal: T2 3 · T4 4",
            ],
        )

    def test_data_desde_invalida_e_erro_de_argumento(self):
        self.gravar_log()

        resultado = self.executar("--desde", "2026-02-30")

        self.assertNotEqual(resultado.returncode, 0)
        self.assertIn("--desde", resultado.stderr)

    def test_log_ausente_imprime_aviso_e_encerra_com_sucesso(self):
        (self.raiz / ".maestri" / "distribuicao.log").unlink(missing_ok=True)

        resultado = self.executar()

        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(resultado.stdout, "Arquivo de distribuição ausente.\n")
        self.assertEqual(resultado.stderr, "")

    def test_outro_erro_de_leitura_retorna_codigo_um(self):
        (self.raiz / ".maestri" / "distribuicao.log").mkdir()

        resultado = self.executar()

        self.assertEqual(resultado.returncode, 1)
        self.assertEqual(resultado.stdout, "")
        self.assertIn("Erro de leitura do arquivo de distribuição:", resultado.stderr)

    def test_custo_negativo_malformado_e_ignorado(self):
        self.gravar_log(
            "2026-06-01T12:00:00Z\tOK\tLua\tGPT\tpool\tmotivo\t4\tP\t0\t{}\tbásico",
            "2026-06-02T12:00:00Z\tNEG\tSol\tClaude\tpool\tmotivo\t-3\tP\t0\t{}\tintermediário",
        )

        resultado = self.executar()

        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertEqual(
            resultado.stdout.splitlines(),
            [
                "Total de custo: 4",
                "Seções: 1",
                "Por degrau: básico 4 · intermediário 0 · pesado 0 · sem degrau 0",
                "Por família: GPT 4",
                "Por terminal: Lua 4",
            ],
        )

if __name__ == "__main__":
    unittest.main()
