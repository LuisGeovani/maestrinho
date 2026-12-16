import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch


class TestRodapeGraphify(unittest.TestCase):
    def _rodar_mostrar(self, raiz: Path, texto: str):
        despacho = raiz / "despacho.md"
        despacho.write_text(texto, encoding="utf-8")
        listagem = 'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n  - name: "Autor"\n'
        argv = ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--mostrar"]
        saida = io.StringIO()
        with (
            patch.object(sys, "argv", argv),
            patch.object(batch, "maestri_exe", return_value="maestri"),
            patch.object(batch, "ler_list", return_value=("Maestro", {"Autor"}, listagem)),
            patch.object(batch, "ler_cotas", return_value=([], [])),
            patch.object(batch, "destino_do_agente", return_value=("GPT", "desconhecido", None)),
            patch.object(batch, "avisar_criterios"),
            redirect_stdout(saida),
            patch.object(sys.stdout, "reconfigure", create=True),
        ):
            codigo = batch.main()
        return codigo, saida.getvalue()

    def test_grafo_presente_injeta_comando_absoluto_e_proibe_update(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta).resolve()
            (raiz / "graphify-out").mkdir()
            (raiz / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
            codigo, saida = self._rodar_mostrar(
                raiz,
                "## Plano\nPedido: t\nTarefas: G-1 (autoria, Autor, GPT)\nÚnica: x\nConjunto: y\n"
                "### Autor | G-1\nTamanho: P\nPronto quando: feito.\nRoteamento: Sol low\nAção: editar src/app.py.\n",
            )
            self.assertEqual(codigo, 0, saida)
            esperado = str(raiz / "graphify-out" / "graph.json")
            self.assertIn(f'--graph "{esperado}"', saida)
            self.assertIn("do NOT run `graphify update`", saida)
            self.assertNotIn("aviso: grafo ausente", saida)

    def test_grafo_ausente_imprime_aviso_e_orienta_relatorio(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta).resolve()
            (raiz / "graphify-out").mkdir()
            codigo, saida = self._rodar_mostrar(
                raiz,
                "## Plano\nPedido: t\nTarefas: G-2 (autoria, Autor, GPT)\nÚnica: x\nConjunto: y\n"
                "### Autor | G-2\nTamanho: P\nPronto quando: feito.\nRoteamento: Sol low\nAção: editar src/app.py.\n",
            )
            self.assertEqual(codigo, 0, saida)
            self.assertIn(f'aviso: grafo ausente em {raiz}; rode graphify update "{raiz}"', saida)
            self.assertIn("GRAPHIFY: grafo ausente", saida)
            self.assertIn("do NOT run `graphify update`", saida)

    def test_isencao_pesquisa_web(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta).resolve()
            (raiz / "graphify-out").mkdir()
            (raiz / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
            codigo, saida = self._rodar_mostrar(
                raiz,
                "## Plano\nPedido: t\nTarefas: G-3 (pesquisa, Autor, GPT)\nÚnica: x\nConjunto: y\n"
                "### Autor | G-3\nTamanho: P\nTipo: pesquisa web\nPronto quando: feito.\nRoteamento: Sol low\nAção: pesquisar benchmarks.\n",
            )
            self.assertEqual(codigo, 0, saida)
            self.assertIn("GRAPHIFY: n/a (sem código do projeto)", saida)
            self.assertNotIn("GRAPHIFY (required)", saida)

    def test_isencao_exige_tipo_explicito_e_recusa_acao_web_ou_mista(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta).resolve()
            (raiz / "graphify-out").mkdir()
            (raiz / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
            for ident, acao in (
                ("G-4", "web-only research at https://example.org/docs"),
                ("G-5", "pesquisa web e revise o código do projeto."),
            ):
                with self.subTest(ident=ident):
                    codigo, saida = self._rodar_mostrar(
                        raiz,
                        f"## Plano\nPedido: t\nTarefas: {ident} (pesquisa, Autor, GPT)\nÚnica: x\nConjunto: y\n"
                        f"### Autor | {ident}\nTamanho: P\nPronto quando: feito.\nRoteamento: Sol low\nAção: {acao}\n",
                    )
                    self.assertEqual(codigo, 0, saida)
                    self.assertIn("GRAPHIFY (required)", saida)
                    self.assertNotIn("GRAPHIFY (web-only)", saida)
                    self.assertNotIn("web-only Ação", saida)

            codigo_misto, saida_misto = self._rodar_mostrar(
                raiz,
                "## Plano\nPedido: t\nTarefas: G-5b (pesquisa, Autor, GPT)\nÚnica: x\nConjunto: y\n"
                "### Autor | G-5b\nTamanho: P\nTipo: pesquisa web + código\nPronto quando: feito.\nRoteamento: Sol low\nAção: pesquisar e editar.\n",
            )
            self.assertEqual(codigo_misto, 0, saida_misto)
            self.assertIn("GRAPHIFY (required)", saida_misto)
            self.assertNotIn("GRAPHIFY (web-only)", saida_misto)

    def test_caminho_com_chaves_nao_quebra_formatacao_do_rodape(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = (Path(pasta) / "{demo}").resolve()
            (raiz / "graphify-out").mkdir(parents=True)
            (raiz / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
            codigo, saida = self._rodar_mostrar(
                raiz,
                "## Plano\nPedido: t\nTarefas: G-6 (autoria, Autor, GPT)\nÚnica: x\nConjunto: y\n"
                "### Autor | G-6\nTamanho: P\nPronto quando: feito.\nRoteamento: Sol low\nAção: editar src/app.py.\n",
            )
            self.assertEqual(codigo, 0, saida)
            esperado = str(raiz / "graphify-out" / "graph.json")
            self.assertIn(f'--graph "{esperado}"', saida)

    def test_web_nao_dispara_aviso_graphify_ausente_mesmo_com_grafo(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta).resolve()
            (raiz / "graphify-out").mkdir()
            (raiz / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
            despacho = raiz / "despacho.md"
            despacho.write_text(
                "## Plano\nPedido: t\nTarefas: G-7 (pesquisa, Autor, GPT)\nÚnica: x\nConjunto: y\n"
                "### Autor | G-7\nTamanho: P\nTipo: pesquisa web\nPronto quando: feito.\nRoteamento: Sol low\nAção: pesquisar.\n",
                encoding="utf-8",
            )
            listagem = 'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n  - name: "Autor"\n'

            def escrever(_exe, prompts, *_args, **_kwargs):
                arq = raiz / ".maestri" / "relatorios" / "G-7.md"
                arq.write_text("TAREFA: G-7\nSTATUS: pronto\n", encoding="utf-8")
                return {a: (None, "") for a in prompts}

            saida = io.StringIO()
            with (
                patch.object(sys, "argv", ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--espera", "0"]),
                patch.object(batch, "maestri_exe", return_value="maestri"),
                patch.object(batch, "ler_list", return_value=("Maestro", {"Autor"}, listagem)),
                patch.object(batch, "ler_cotas", return_value=([], [])),
                patch.object(batch, "destino_do_agente", return_value=("GPT", "desconhecido", None)),
                patch.object(batch, "avisar_criterios"),
                patch.object(batch, "esperar_pronto", return_value=None),
                patch.object(batch, "garantir_effort", return_value=("", "low")),
                patch.object(batch, "sondar_tela", return_value=""),
                patch.object(batch, "enviar_tudo", side_effect=escrever),
                redirect_stdout(saida),
                patch.object(sys.stdout, "reconfigure", create=True),
            ):
                codigo = batch.main()
            self.assertEqual(codigo, 0, saida.getvalue())
            self.assertNotIn("aviso: report is missing GRAPHIFY:", saida.getvalue())
