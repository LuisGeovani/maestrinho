import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch


class TestPlanoBatch(unittest.TestCase):
    def rodar(self, texto, *, extra_args=()):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            despacho = raiz / "teste.md"
            despacho.write_text(texto, encoding="utf-8")
            listagem = (
                'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n'
                '  - name: "Autor"\n  - name: "Outro"\n'
            )
            argv = ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--mostrar", *extra_args]
            saida = io.StringIO()
            with (
                patch.object(sys, "argv", argv),
                patch.object(batch, "maestri_exe", return_value="maestri"),
                patch.object(batch, "ler_list", return_value=("Maestro", {"Autor", "Outro"}, listagem)),
                patch.object(batch, "ler_cotas", return_value=([], [])),
                patch.object(batch, "destino_do_agente", return_value=("GPT", "desconhecido", "sol")),
                patch.object(batch, "avisar_criterios"),
                redirect_stdout(saida),
                patch.object(sys.stdout, "reconfigure", create=True),
            ):
                codigo = batch.main()
            return codigo, saida.getvalue()

    def test_retem_cada_motivo_de_plano(self):
        casos = [
            ("sem_bloco", "### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "falta o bloco '## Plano'"),
            ("sem_pedido", "## Plano\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: x\nConjunto: x\n### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "falta Pedido:"),
            ("sem_tarefas", "## Plano\nPedido: p\nConjunto: x\n### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "falta Tarefas:"),
            ("sem_conjunto", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: x\n### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "falta Conjunto:"),
            ("secao_fora_tarefas", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: x\nConjunto: x\n### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n### Outro | T2\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "seção T2 não aparece em Tarefas:"),
            ("paralelo_ausente", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT), T2 (autoria, Outro, GPT)\nParalelo: T1, T9\nConjunto: x\n### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "ID T9 em Paralelo: não é seção"),
            ("paralelo_mesmo_terminal", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT), T2 (autoria, Autor, GPT)\nParalelo: T1, T2\nConjunto: x\n### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n### Autor | T2\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "usam o mesmo terminal"),
            ("unica_obrigatoria", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nConjunto: x\n### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "exige 'Única: <motivo>'"),
            ("unica_id_duplicado", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT), t1 (autoria, Autor, GPT)\nConjunto: x\n### Autor | T1\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "exige 'Única: <motivo>'"),
            ("m_sem_revisao", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: só uma\nConjunto: x\n### Autor | T1\nTamanho: M\nRoteamento: Sol low\nFazer.\n", "T1 (Tamanho M) exige 'T1-R'"),
            ("m_revisao_como_autoria", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT), T1-R (autoria, Autor, GPT)\nConjunto: x\n### Autor | T1\nTamanho: M\nRoteamento: Sol low\nFazer.\n", "T1 (Tamanho M) exige 'T1-R' (revisão)"),
            ("g_sem_revisao", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: só uma\nConjunto: x\n### Autor | T1\nTamanho: G\nIndivisível: consulta única\nRoteamento: Sol low\nFazer.\n", "T1 (Tamanho G) exige 'T1-R'"),
        ]
        for nome, texto, esperado in casos:
            with self.subTest(caso=nome):
                codigo, saida = self.rodar(texto)
                self.assertEqual(codigo, 0)  # --mostrar retorna 0 quando não há bloqueio de seção
                self.assertIn("RETIDO (plano):", saida)
                self.assertIn(esperado, saida)
                self.assertNotIn("===== Autor", saida)

    def test_rodada_valida_com_paralelo_nao_envia_bloco_plano(self):
        texto = (
            "## Plano\n"
            "Pedido: implementar duas fatias\n"
            "Tarefas: T1 (autoria, Autor, GPT), T2 (autoria, Outro, Gemini), T1-R (revisão, Outro, Gemini)\n"
            "Paralelo: T1, T2\n"
            "Sequência: T1-R depois de T1 porque revisa\n"
            "Conjunto: GPT escreve, Gemini revisa\n"
            "### Autor | T1\nTamanho: M\nRoteamento: Sol low\nFazer parte 1.\n"
            "### Outro | T2\nTamanho: P\nRoteamento: Sol low\nFazer parte 2.\n"
        )
        codigo, saida = self.rodar(texto)
        self.assertEqual(codigo, 0)
        self.assertNotIn("RETIDO (plano)", saida)
        self.assertIn("===== Autor", saida)
        self.assertIn("===== Outro", saida)
        corpo = saida.split("===== Autor", 1)[1]
        self.assertNotIn("## Plano", corpo)
        self.assertNotIn("Conjunto: GPT escreve", corpo)

    def test_rodada_so_revisao_ou_correcao_passa_sem_plano(self):
        texto = (
            "### Autor | T1-R\nTamanho: P\nRoteamento: Sol low\nRevisar T1.\n"
            "### Outro | T2-C1\nTamanho: P\nRoteamento: Sol low\nCorrigir T2.\n"
        )
        codigo, saida = self.rodar(texto)
        self.assertEqual(codigo, 0)
        self.assertNotIn("RETIDO (plano)", saida)
        self.assertIn("===== Autor", saida)
        self.assertIn("===== Outro", saida)

    def test_rodada_unica_com_motivo_e_sem_rodape_passam(self):
        unica = (
            "## Plano\nPedido: ajuste único\nTarefas: T1 (autoria, Autor, GPT)\n"
            "Única: alteração em um arquivo pequeno\nConjunto: revisão depois\n"
            "### Autor | T1\nTamanho: P\nRoteamento: Sol low\nAjustar.\n"
        )
        codigo, saida = self.rodar(unica)
        self.assertEqual(codigo, 0)
        self.assertNotIn("RETIDO (plano)", saida)
        self.assertIn("===== Autor", saida)

        sem_rodape = "### Autor\nTamanho: P\nRoteamento: Sol low\nAviso rápido.\n"
        codigo_sr, saida_sr = self.rodar(sem_rodape, extra_args=("--sem-rodape",))
        self.assertEqual(codigo_sr, 0)
        self.assertNotIn("RETIDO (plano)", saida_sr)
        self.assertIn("===== Autor", saida_sr)

    def test_separar_plano_remove_todos_os_blocos_e_preserva_contexto_comum(self):
        comum = (
            "Contexto comum.\n"
            "## Plano\nPedido: primeiro\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: x\nConjunto: x\n"
            "## Plano\nPedido: segundo\n"
        )
        restante, plano = batch.separar_plano(comum)
        self.assertEqual(restante, "Contexto comum.")
        self.assertIn("Pedido: primeiro", plano)
        self.assertNotIn("## Plano", restante)

    def test_ordem_das_travas_plano_vem_depois_das_existentes(self):
        texto = "### Autor | T1\nTamanho: P\nRoteamento: ModeloInventado low\nFazer.\n"
        codigo, saida = self.rodar(texto)
        self.assertEqual(codigo, 0)
        self.assertIn("RETIDO (modelo desconhecido)", saida)
        self.assertIn("RETIDO (plano)", saida)
        self.assertLess(saida.index("RETIDO (modelo desconhecido)"), saida.index("RETIDO (plano)"))


if __name__ == "__main__":
    unittest.main()
