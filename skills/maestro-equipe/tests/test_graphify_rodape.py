import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch


class TestGraphifyRodape(unittest.TestCase):
    def rodar_batch(self, raiz, *, previa=False, enviar_tudo=None):
        despacho = raiz / "teste.md"
        listagem = 'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n  - name: "Autor"\n'
        argv = ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--espera", "0"]
        if previa:
            argv.append("--mostrar")
        with (
            patch.object(sys, "argv", argv),
            patch.object(batch, "maestri_exe", return_value="maestri"),
            patch.object(batch, "ler_list", return_value=("Maestro", {"Autor"}, listagem)),
            patch.object(batch, "ler_cotas", return_value=([], [])),
            patch.object(batch, "destino_do_agente", return_value=("GPT", "desconhecido", None)),
            patch.object(batch, "avisar_criterios"),
            patch.object(batch, "esperar_pronto", return_value=None),
            patch.object(batch, "garantir_effort", return_value=("", "low")),
            patch.object(batch, "sondar_tela", return_value=""),
            patch.object(batch, "enviar_tudo", side_effect=enviar_tudo),
            redirect_stdout(io.StringIO()) as saida,
            patch.object(sys.stdout, "reconfigure", create=True),
        ):
            codigo = batch.main()
        return codigo, saida.getvalue()

    def test_rodape_sem_e_com_graphify_out(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: teste\nTarefas: G-1 (autoria, Autor, GPT), G-1-R (revisão, Revisor, Gemini)\n"
                "Única: teste\nConjunto: teste\n"
                "### Autor | G-1\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nFazer algo.\n",
                encoding="utf-8",
            )

            codigo_sem, saida_sem = self.rodar_batch(raiz, previa=True)
            self.assertEqual(codigo_sem, 0)
            self.assertNotIn("GRAPHIFY (required)", saida_sem)
            self.assertIn("GRAPHIFY: grafo ausente", saida_sem)
            self.assertIn(batch.FIM_RODAPE, saida_sem)

            (raiz / "graphify-out").mkdir()
            (raiz / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
            codigo_com, saida_com = self.rodar_batch(raiz, previa=True)
            self.assertEqual(codigo_com, 0)
            self.assertIn("GRAPHIFY (required)", saida_com)
            self.assertIn("--graph", saida_com)
            self.assertIn("python -m graphify", saida_com)
            self.assertIn("GRAPHIFY:", saida_com)
            self.assertIn(batch.FIM_RODAPE, saida_com)

    def test_aviso_graphify_ausente_nao_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "graphify-out").mkdir()
            (raiz / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: teste\nTarefas: G-2 (autoria, Autor, GPT), G-2-R (revisão, Revisor, Gemini)\n"
                "Única: teste\nConjunto: teste\n"
                "### Autor | G-2\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nFazer algo.\n",
                encoding="utf-8",
            )

            def escrever_relatorio(_exe, prompts, *_args, **_kwargs):
                arq = raiz / ".maestri" / "relatorios" / "G-2.md"
                arq.write_text("TAREFA: G-2\nSTATUS: pronto\n", encoding="utf-8")
                return {a: (None, "") for a in prompts}

            codigo, saida = self.rodar_batch(raiz, enviar_tudo=escrever_relatorio)
            self.assertEqual(codigo, 0)
            self.assertIn("aviso: report is missing GRAPHIFY:", saida)

    def test_sem_aviso_quando_graphify_citado_ou_pasta_ausente(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "graphify-out").mkdir()
            (raiz / "graphify-out" / "graph.json").write_text("{}", encoding="utf-8")
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: teste\nTarefas: G-3 (autoria, Autor, GPT), G-3-R (revisão, Revisor, Gemini)\n"
                "Única: teste\nConjunto: teste\n"
                "### Autor | G-3\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nFazer algo.\n",
                encoding="utf-8",
            )

            def escrever_com_graphify(_exe, prompts, *_args, **_kwargs):
                arq = raiz / ".maestri" / "relatorios" / "G-3.md"
                arq.write_text("TAREFA: G-3\nSTATUS: pronto\nGRAPHIFY: graphify query \"algo\"\n", encoding="utf-8")
                return {a: (None, "") for a in prompts}

            codigo, saida = self.rodar_batch(raiz, enviar_tudo=escrever_com_graphify)
            self.assertEqual(codigo, 0)
            self.assertNotIn("aviso: report is missing GRAPHIFY:", saida)

        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: teste\nTarefas: G-4 (autoria, Autor, GPT), G-4-R (revisão, Revisor, Gemini)\n"
                "Única: teste\nConjunto: teste\n"
                "### Autor | G-4\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nFazer algo.\n",
                encoding="utf-8",
            )

            def escrever_sem_pasta(_exe, prompts, *_args, **_kwargs):
                arq = raiz / ".maestri" / "relatorios" / "G-4.md"
                arq.write_text("TAREFA: G-4\nSTATUS: pronto\n", encoding="utf-8")
                return {a: (None, "") for a in prompts}

            codigo, saida = self.rodar_batch(raiz, enviar_tudo=escrever_sem_pasta)
            self.assertEqual(codigo, 0)
            self.assertNotIn("aviso: report is missing GRAPHIFY:", saida)

    def test_papeis_md_contem_regra_graphify(self):
        papeis = Path(__file__).resolve().parents[1] / "references" / "papeis.md"
        texto = papeis.read_text(encoding="utf-8")
        self.assertIn("GRAPHIFY:", texto)
        self.assertIn("Antes de abrir arquivos de código ou docs", texto)


if __name__ == "__main__":
    unittest.main()
