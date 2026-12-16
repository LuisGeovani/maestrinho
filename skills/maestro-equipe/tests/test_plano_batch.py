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
            ("sem_bloco", "### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "the '## Plano' block is missing"),
            ("sem_pedido", "## Plano\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: x\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "missing Pedido:"),
            ("sem_tarefas", "## Plano\nPedido: p\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "missing Tarefas:"),
            ("sem_conjunto", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "missing Conjunto:"),
            ("secao_fora_tarefas", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: x\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n### Outro | T2\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "section T2 is missing from Tarefas:"),
            ("paralelo_ausente", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT), T2 (autoria, Outro, GPT)\nParalelo: T1, T9\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "ID T9 in Paralelo: does not identify a section"),
            ("paralelo_mesmo_terminal", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT), T2 (autoria, Autor, GPT)\nParalelo: T1, T2\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n### Autor | T2\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "share the same terminal"),
            ("unica_obrigatoria", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "requires 'Única: <motivo>'"),
            ("unica_id_duplicado", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT), t1 (autoria, Autor, GPT)\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n", "requires 'Única: <motivo>'"),
            ("m_sem_revisao", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: só uma\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: M\nRoteamento: Sol low\nFazer.\n", "T1 (Tamanho: M) requires 'T1-R'"),
            ("m_revisao_como_autoria", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT), T1-R (autoria, Autor, GPT)\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: M\nRoteamento: Sol low\nFazer.\n", "T1 (Tamanho: M) requires 'T1-R' (revisão)"),
            ("g_sem_revisao", "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\nÚnica: só uma\nConjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: G\nIndivisível: consulta única\nRoteamento: Sol low\nFazer.\n", "T1 (Tamanho: G) requires 'T1-R'"),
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
            "### Autor | T1\nPronto quando: teste concluido.\nTamanho: M\nRoteamento: Sol low\nFazer parte 1.\n"
            "### Outro | T2\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer parte 2.\n"
        )
        codigo, saida = self.rodar(texto)
        self.assertEqual(codigo, 0)
        self.assertNotIn("RETIDO (plano)", saida)
        self.assertIn("===== Autor", saida)
        self.assertIn("===== Outro", saida)
        corpo = saida.split("===== Autor", 1)[1]
        self.assertNotIn("## Plano", corpo)
        self.assertNotIn("Conjunto: GPT escreve", corpo)

    def rodada_paralela(self, *, canais_a="", canais_b="", texto_a=None, texto_b=None):
        plano = (
            "## Plano\nPedido: testar duas partes\nConjunto: dois terminais\n"
            "Tarefas: DIV-A (autoria, Autor, GPT), DIV-B (autoria, Outro, Gemini)\nParalelo: DIV-A, DIV-B\n"
        )
        a = "### Autor | DIV-A\nTamanho: P\nRoteamento: Sol low\n"
        b = "### Outro | DIV-B\nTamanho: P\nRoteamento: Sol low\n"
        if texto_a is None:
            texto_a = "Ação: use div-b.\nPronto quando: o teste passar.\n"
        if texto_b is None:
            texto_b = "Ação: atualize o outro módulo.\nPronto quando: o teste integrado passar.\n- use o resultado de (DIV-A).\n"
        return self.rodar(plano + a + canais_a + texto_a + b + canais_b + texto_b)

    def test_paralelo_dependente_aceita_canais_reciprocos(self):
        _, saida = self.rodada_paralela(
            canais_a="Canais: Outro (acertar interface) | max 3\n",
            canais_b="Canais: Autor (confirmar integração)\n",
        )
        self.assertNotIn("RETIDO", saida)
        self.assertIn("===== Autor", saida)
        self.assertIn("===== Outro", saida)
        self.assertIn("CANAIS AUTORIZADOS: Outro (acertar interface)", saida)
        self.assertIn("CANAIS AUTORIZADOS: Autor (confirmar integração)", saida)

    def test_paralelo_dependente_retem_canais_em_um_lado_so(self):
        for canal_a, canal_b in (
            ("Canais: Outro (acertar interface)\n", ""),
            ("", "Canais: Autor (confirmar integração)\n"),
            ("Canais: Outro (acertar interface)\n", "Canais: Terceiro (fonte)\n"),
        ):
            with self.subTest(canal_a=canal_a, canal_b=canal_b):
                _, saida = self.rodada_paralela(canais_a=canal_a, canais_b=canal_b)
                self.assertIn("RETIDO (paralelo dependente): DIV-A depende de DIV-B.", saida)
                self.assertNotIn("===== Autor", saida)
                self.assertNotIn("===== Outro", saida)

    def test_paralelo_dependente_sem_canais_retem_com_nova_mensagem(self):
        for corpo in (
            "Ação: use div-b.\nPronto quando: o teste passar.\n",
            "Ação: atualize a regra.\nPronto quando: o teste integrado passar.\n- use o resultado de (DIV-B).\n",
        ):
            with self.subTest(corpo=corpo):
                _, saida = self.rodada_paralela(texto_a=corpo)
                self.assertIn(
                    "RETIDO (paralelo dependente): DIV-A depende de DIV-B. "
                    "Autorize Canais: entre eles (entrega integrada ou parcial), use Sequência: "
                    "ou junte numa seção com Indivisível:.", saida,
                )
                self.assertNotIn("===== Autor", saida)
                self.assertNotIn("===== Outro", saida)

    def test_paralelo_independente_sem_canais_continua_aceito(self):
        _, saida = self.rodada_paralela(
            texto_a="Contexto: leia DIV-B.\nAção: use DIV-B.2.\nPronto quando: o teste da regra passar.\n",
            texto_b="Ação: atualize o outro módulo.\nPronto quando: o teste do outro módulo passar.\n",
        )
        self.assertNotIn("RETIDO", saida)
        self.assertIn("===== Autor", saida)
        self.assertIn("===== Outro", saida)

    def test_escopo_de_quatro_arquivos_exige_revisao_no_plano(self):
        texto = (
            "## Plano\nPedido: revisar escopo\nConjunto: execução conjunta\n"
            "Tarefas: T1 (autoria, Autor, GPT)\nÚnica: um único critério de aceite\n"
            "### Autor | T1\nTamanho: P (a.py, b.py)\nAlteração: c.py, d.py\n"
            "Roteamento: Sol low\nPronto quando: teste passa.\n"
        )
        _, saida = self.rodar(texto)
        self.assertIn("T1 (Tamanho: M) requires 'T1-R'", saida)
        self.assertIn("custo 60 (M)", saida)

    def test_rodada_so_revisao_ou_correcao_passa_sem_plano(self):
        texto = (
            "### Autor | T1-R\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nRevisar T1.\n"
            "### Outro | T2-C1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nCorrigir T2.\n"
        )
        codigo, saida = self.rodar(texto)
        self.assertEqual(codigo, 0)
        self.assertNotIn("RETIDO (plano)", saida)
        self.assertIn("===== Autor", saida)
        self.assertIn("===== Outro", saida)

    def test_fila_exige_dependencia_anterior_por_etapa(self):
        for sequencia, retido in (
            ("", True),
            ("Sequência: T2 depois de T1\n", True),
            ("Sequência: T1 depois de T2 porque integra a saída\n", True),
            ("Sequência: T2 depois de T9 porque integra a saída\n", True),
            ("Sequência: T2 depois de T1 porque mantém o cache\n", True),
            ("Sequência: t2 depois de t1 porque integra a saída no mesmo terminal\n", False),
        ):
            with self.subTest(sequencia=sequencia):
                _, saida = self.rodar(
                    "## Plano\nPedido: etapas\n"
                    "Tarefas: T1 (autoria, Autor, GPT), T2 (autoria, Autor, GPT)\n"
                    f"{sequencia}Conjunto: etapas\n"
                    "### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nGerar saída.\n"
                    "### Autor | T2\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nUsar saída.\n"
                )
                self.assertEqual("RETIDO (plano)" in saida, retido)
                if retido:
                    self.assertIn("Use a free terminal", saida)
                else:
                    self.assertEqual(saida.count("===== Autor"), 2)

    def test_unica_rejeita_os_mesmos_motivos_fracos_da_fila(self):
        for motivo, retido in (
            ("conveniência", True), ("contexto", True), ("mesmo terminal", True), ("cache", True),
            ("cache e risco da alteração concorrente", False),
        ):
            with self.subTest(motivo=motivo):
                _, saida = self.rodar(
                    "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\n"
                    f"Única: {motivo}\nConjunto: x\n"
                    "### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n"
                )
                self.assertEqual("weak reason in Única:" in saida, retido)
                self.assertEqual("===== Autor" in saida, not retido)

    def test_revisao_planejada_compara_familias_e_avisa_quando_omitidas(self):
        for autor, revisor, retido, aviso in (
            ("GPT", "gpt", True, False), ("GPT", "Gemini", False, False),
            ("GPT", "", False, True), ("", "Gemini", False, True),
        ):
            with self.subTest(autor=autor, revisor=revisor):
                _, saida = self.rodar(
                    "## Plano\nPedido: p\n"
                    f"Tarefas: T1 (autoria, Autor, {autor}), T1-R2 (revisão, Outro, {revisor})\n"
                    "Conjunto: x\n### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n"
                )
                self.assertEqual("RETIDO (plano)" in saida, retido)
                self.assertEqual("aviso: declare the family" in saida, aviso)
                self.assertEqual("===== Autor" in saida, not retido)

    def test_livres_opcional_fica_fora_do_prompt(self):
        for livres in ("", "Livres: Outro (Gemini, básico)\n"):
            with self.subTest(livres=livres):
                _, saida = self.rodar(
                    "## Plano\nPedido: p\nTarefas: T1 (autoria, Autor, GPT)\n"
                    f"{livres}Única: ajuste em um arquivo\nConjunto: x\n"
                    "### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nFazer.\n"
                )
                self.assertNotIn("RETIDO (plano)", saida)
                self.assertIn("===== Autor", saida)
                self.assertNotIn("Livres:", saida)

    def test_avisos_de_distribuicao_respeitam_formacao_e_lote(self):
        for familias, alternativas, perfis, degrau, avisos in (
            (("GPT", "GPT"), {"Gemini"}, "Batedor N0", "intermediário", (True, True)),
            (("GPT", "GPT"), {"GPT"}, "Volume", "básico", (False, False)),
            (("GPT", "Gemini"), {"Claude"}, "Batedor", "básico", (False, False)),
            (("GPT",), {"Gemini"}, "Batedor", "intermediário", (False, False)),
        ):
            with self.subTest(familias=familias, alternativas=alternativas, degrau=degrau):
                distribuicao = [(f"T{i}", familia) for i, familia in enumerate(familias)]
                custos = {f"A{i}": (ident, 10, "P", degrau) for i, (ident, _) in enumerate(distribuicao)}
                saida = io.StringIO()
                with redirect_stdout(saida):
                    batch.imprimir_equilibrio([], iter(distribuicao), custos,
                                              formacao={"Outro": {"perfis": perfis}},
                                              familias_formacao=alternativas)
                texto = saida.getvalue()
                self.assertEqual("aviso: all authorship sections use" in texto, avisos[0])
                self.assertEqual("aviso: the batch has no basic-tier section" in texto, avisos[1])
                self.assertNotIn("RETIDO", texto)

    def test_rodada_unica_com_motivo_e_sem_rodape_passam(self):
        unica = (
            "## Plano\nPedido: ajuste único\nTarefas: T1 (autoria, Autor, GPT)\n"
            "Única: alteração em um arquivo pequeno\nConjunto: revisão depois\n"
            "### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nAjustar.\n"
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
        texto = "### Autor | T1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: ModeloInventado low\nFazer.\n"
        codigo, saida = self.rodar(texto)
        self.assertEqual(codigo, 0)
        self.assertIn("RETIDO (modelo desconhecido)", saida)
        self.assertIn("RETIDO (plano)", saida)
        self.assertLess(saida.index("RETIDO (modelo desconhecido)"), saida.index("RETIDO (plano)"))


if __name__ == "__main__":
    unittest.main()
