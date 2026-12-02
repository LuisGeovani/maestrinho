import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch


class TestTravasReg(unittest.TestCase):
    def avaliar(self, texto, *, modelo="luna", agentes=None, pools=None, **opcoes):
        _, secoes = batch.ler_despacho(texto)
        saida = io.StringIO()

        def destino(_exe, _linha, _plano, _medidores, _comandos, _telas, agente="", **_):
            if agente == "Author":
                return "GPT", "Codex", "sol"
            return "GPT", "grátis", modelo

        with patch.object(batch, "destino_do_agente", side_effect=destino), redirect_stdout(saida):
            aceitas, retidas = batch.avaliar_equilibrio(
                None, {}, secoes, pools or [], agentes_maestri=agentes, **opcoes
            )
        return aceitas, retidas, saida.getvalue()

    def test_pronto_exige_campo_literal_na_secao(self):
        prefixo = "### Luna | T1\nTamanho: P\nRoteamento: Luna high\n"
        for campo in ("Pronto quando: teste passa", "Aceite: relatório gravado", "Valide com: python -V"):
            with self.subTest(campo=campo):
                aceitas, retidas, _ = self.avaliar(prefixo + campo, exigir_pronto=True)
                self.assertIn("Luna", aceitas)
                self.assertEqual(retidas, [])
        for campo in ("", "Aceite:   ", "Ação: use Pronto quando: X", "```md\nPronto quando: X\n```"):
            with self.subTest(campo=campo):
                aceitas, retidas, _ = self.avaliar(prefixo + campo, exigir_pronto=True)
                self.assertEqual(aceitas, {})
                self.assertEqual(retidas, ["RETIDO (pronto): Luna | T1 is missing a literal completion criterion"])
        for opcoes in ({}, {"exigir_pronto": True, "orcamento_sub": 20}):
            with self.subTest(opcoes=opcoes):
                aceitas, retidas, _ = self.avaliar(prefixo, **opcoes)
                self.assertIn("Luna", aceitas)
                self.assertEqual(retidas, [])

    def test_batedor_avisa_somente_acima_do_basico_sem_justificativa(self):
        for tipo, rota, adicional, esperado in (
            ("leitura", "Sol low", "", True),
            ("coleta", "Sol low", "", True),
            ("script", "Sol low", "", True),
            ("pesquisa", "Sol low", "", True),
            ("pesquisa", "Luna low", "", False),
            ("pesquisa", "Sol low", "Motivo pool: acesso exclusivo\n", False),
            ("pesquisa", "Sol low", "Motivo: leitura com shell\n", False),
            ("pesquisa", "Sol low | descartado: Luna low porque exige contexto amplo", "", False),
            ("pesquisa", "Sol low | descartado: Luna low porque ", "Motivo pool: \n", True),
            ("revisao", "Sol low", "", False),
        ):
            with self.subTest(tipo=tipo, rota=rota, adicional=adicional):
                aceitas, retidas, saida = self.avaliar(
                    f"### Sol | T1\nTamanho: P\nRoteamento: {rota}\n{adicional}",
                    tipos_tarefa={"t1": tipo}, modelo="sol",
                )
                self.assertIn("Sol", aceitas)
                self.assertEqual(retidas, [])
                self.assertEqual("Consider using a Batedor" in saida, esperado)

    def test_autor_com_anotacao_usa_apenas_primeiro_token(self):
        for valor, aviso in (
            ("Author (relatório no disco)", False), ("Author(anotação)", False),
            ("Author outra anotação", False), ("Desconhecido (relatório)", True),
        ):
            with self.subTest(valor=valor):
                _, _, saida = self.avaliar(
                    f"### Luna | T1-R\nTamanho: P\nRoteamento: Luna high\nAutor: {valor}\n",
                    agentes={"Luna", "Author"},
                )
                self.assertEqual("is missing from maestri list" in saida, aviso)

    def test_custo_99_sem_descartado_passa_e_100_retem(self):
        prefixo = "### Luna | LIMIAR\nTamanho: P\nRoteamento: Luna high | custo {custo}\n"
        with patch.dict(batch.PESOS_MODELO, {"luna": 33}), patch.dict(batch.PESOS_EFFORT, {"high": 3}):
            aceitas, retidas, _ = self.avaliar(prefixo.format(custo=99))
            self.assertIn("Luna", aceitas)
            self.assertEqual(retidas, [])
        with patch.dict(batch.PESOS_MODELO, {"luna": 25}), patch.dict(batch.PESOS_EFFORT, {"high": 4}):
            aceitas, retidas, _ = self.avaliar(prefixo.format(custo=100))
            self.assertNotIn("Luna", aceitas)
            self.assertIn("RETIDO (custo): Luna | LIMIAR: luna high P (custo 100 ≥ 100)", retidas[0])

    def test_motivo_fraco_retem_e_motivo_com_logica_passa(self):
        base = "### Sol | MOTIVO\nTamanho: M\nRoteamento: Sol medium | custo 120 | descartado: Luna high porque {}\n"
        aceitas, retidas, _ = self.avaliar(base.format("contexto carregado"), modelo="sol")
        self.assertNotIn("Sol", aceitas)
        self.assertEqual(retidas, [
            'RETIDO (custo): "contexto carregado" does not justify a higher tier. Split the task or use the cheaper pair'
        ])
        _, retidas, _ = self.avaliar(base.format("Mesmo terminal carregado"), modelo="sol")
        self.assertEqual(len(retidas), 1)
        self.assertIn('RETIDO (custo): "contexto carregado"', retidas[0])
        aceitas, retidas, _ = self.avaliar(
            base.format("contexto carregado e lógica de trava"), modelo="sol"
        )
        self.assertIn("Sol", aceitas)
        self.assertEqual(retidas, [])

    def test_quebra_conta_lista_somente_no_trecho_da_acao_para_m_e_g(self):
        texto = (
            "### Luna | QUEBRA\nTamanho: M\nRoteamento: Luna high\nAção: faça o trabalho\n"
            "1. primeiro passo\n2) segundo passo\nAceite e prova:\n3. não contar\n"
        )
        aceitas, retidas, _ = self.avaliar(texto)
        self.assertNotIn("Luna", aceitas)
        self.assertEqual(retidas, [
            "RETIDO (quebra): 2 numbered items in a section with Tamanho: M. Split into P sections at the lowest suitable tier "
            "or declare 'Indivisível: <motivo>'"
        ])
        indivisivel = texto.replace("Ação:", "Indivisível: x\nAção:")
        aceitas, retidas, _ = self.avaliar(indivisivel)
        self.assertIn("Luna", aceitas)
        self.assertEqual(retidas, [])

    def test_quebra_nao_retem_p_nem_lista_depois_do_aceite(self):
        aceitas, retidas, _ = self.avaliar(
            "### Luna | P\nTamanho: P\nRoteamento: Luna high\nAção: passos\n1. a\n2. b\n3. c\n4. d\n5. e\n"
        )
        self.assertIn("Luna", aceitas)
        self.assertEqual(retidas, [])

    def test_quebra_encerra_ao_comecar_contexto_intencao_formato_ou_separador(self):
        for marcador in ("Contexto:", "Intenção:", "Formato:", "---"):
            with self.subTest(marcador=marcador):
                aceitas, retidas, _ = self.avaliar(
                    "### Luna | MARCADOR\nTamanho: M\nRoteamento: Luna high\nAção: uma tarefa simples\n"
                    f"{marcador}\n1. contexto\n2. contexto adicional\n"
                )
                self.assertIn("Luna", aceitas)
                self.assertFalse(any("RETIDO (quebra)" in linha for linha in retidas))
        aceitas, retidas, _ = self.avaliar(
            "### Luna | ACEITE\nTamanho: M\nRoteamento: Luna high\nAção: uma tarefa\nAceite e prova:\n1. a\n2. b\n"
        )
        self.assertIn("Luna", aceitas)
        self.assertEqual(retidas, [])

    def test_autor_fora_de_revisao_avisa_e_nao_altera_equilibrio(self):
        pools = [
            {"via_claude": "Claude Code", "plano": "pro", "provedor": "claude", "medidor": "Claude",
             "estado": "ready", "uso_max": 40, "veto_despacho": None},
            {"via_claude": "Codex", "plano": "plus", "provedor": "codex", "medidor": "Codex",
             "eh_codex": True, "estado": "ready", "uso_max": 5, "veto_despacho": None},
        ]
        def destino(_exe, _linha, _plano, _medidores, _comandos, _telas, agente="", **_kwargs):
            if agente == "Target":
                return "Claude", "Claude Pro", "sonnet"
            return "GPT", "Codex", "sol"

        with patch.object(batch, "destino_do_agente", side_effect=destino):
            texto = "### Target | T1\nTamanho: P\nRoteamento: Sonnet medium\nAutor: Author\n"
            _, secoes = batch.ler_despacho(texto)
            saida = io.StringIO()
            with redirect_stdout(saida):
                aceitas, retidas = batch.avaliar_equilibrio(
                    None, {}, secoes, pools, agentes_maestri={"Target", "Author"}
                )
        self.assertNotIn("Target", aceitas)
        self.assertTrue(any("RETIDO (equilíbrio): Target | T1" in linha for linha in retidas))
        self.assertIn("aviso: Autor: ignored for T1 (review sections only)", saida.getvalue())
        _, secoes = batch.ler_despacho("### Target | T1\nRoteamento: Sonnet low\nAutor:\n")
        saida_vazio = io.StringIO()
        with patch.object(batch, "destino_do_agente", side_effect=destino), redirect_stdout(saida_vazio):
            batch.avaliar_equilibrio(None, {}, secoes, pools, agentes_maestri={"Target"})
        self.assertIn("aviso: Autor: ignored for T1 (review sections only)", saida_vazio.getvalue())

        def revisar(corpo, lista):
            _, secoes = batch.ler_despacho(corpo)
            capturada = io.StringIO()
            with patch.object(batch, "destino_do_agente", side_effect=destino), redirect_stdout(capturada):
                aceitas_local, retidas_local = batch.avaliar_equilibrio(
                    None, {}, secoes, pools, agentes_maestri=lista
                )
            return aceitas_local, retidas_local, capturada.getvalue()

        aceitas, retidas, _ = revisar(
            "### Target | T1\nTamanho: P\nRoteamento: Sonnet medium\nPapel e limites: revisora, N1\nAutor: Author\n",
            {"Target", "Author"},
        )
        self.assertIn("Target", aceitas)
        self.assertEqual(retidas, [])
        _, retidas, avisos = revisar(
            "### Target | T2-R\nTamanho: P\nRoteamento: Sonnet medium\nAutor: Ghost\n", {"Target", "Author"}
        )
        self.assertTrue(any("RETIDO (equilíbrio): Target | T2-R" in linha for linha in retidas))
        self.assertIn("Autor: 'Ghost' is missing from maestri list and was ignored", avisos)
        _, retidas, avisos = revisar(
            "### Target | T3-R\nTamanho: P\nRoteamento: Sonnet medium\nAutor: Target\n", {"Target", "Author"}
        )
        self.assertTrue(any("RETIDO (equilíbrio): Target | T3-R" in linha for linha in retidas))
        self.assertIn("Autor: 'Target' is the destination and was ignored", avisos)

    def test_degrau_modelo_esforco_e_free(self):
        for texto, esperado in (
            ("Luna high", "básico"), ("Hydrogen low", "básico"),
            ("Hydrogen medium", "intermediário"), ("Sol medium", "intermediário"),
            ("Neon medium", "pesado"), ("deepseek-v4.1-flash-free", "básico"),
        ):
            with self.subTest(texto=texto):
                self.assertEqual(batch.classificar_degrau(texto), esperado)

    def test_degrau_do_destino_usa_modelo_da_formacao(self):
        for modelo, esperado in (
            ("luna", "básico"),
            ("hydrogen", "intermediário"),
            ("neon", "pesado"),
            ("orchestrator", "pesado"),
            ("opencode grátis", "básico"),
        ):
            with self.subTest(modelo=modelo):
                self.assertEqual(batch.classificar_degrau(None, modelo), esperado)

    def test_degrau_aparece_no_resumo_e_no_log_de_envios(self):
        saida = io.StringIO()
        with redirect_stdout(saida):
            batch.imprimir_equilibrio([], [], {"Luna": ("L1", 4, "P", "básico")})
        self.assertIn("Custo por degrau: básico 1 · intermediário 0 · pesado 0", saida.getvalue())
        with tempfile.TemporaryDirectory() as diretorio:
            batch.registrar_envios(Path(diretorio), 0, {
                "Luna": ("L1", "GPT", "Codex", "", 4, "P", 1, "básico")
            })
            campos = (Path(diretorio) / batch.LOG_DISTRIBUICAO).read_text(encoding="utf-8").strip().split("\t")
        self.assertEqual(campos[-1], "básico")

    def test_pesado_retem_neon_orchestrator_opus_e_astra_sem_motivo(self):
        for modelo in ("Neon medium", "Orchestrator Neon medium", "Opus 5.5 high", "Astra medium"):
            with self.subTest(modelo=modelo):
                _, retidas, _ = self.avaliar(
                    f"### Rota | PESADO\nTamanho: P\nRoteamento: {modelo}\n"
                )
                self.assertEqual(len(retidas), 1)
                self.assertIn(f"RETIDO (pesado): {modelo.rsplit(' ', 1)[0]} needs a reason", retidas[0])

    def test_pesado_aceita_motivo_de_categoria_valida_e_rejeita_categoria_invalida(self):
        aceitas, retidas, _ = self.avaliar(
            "### Rota | PESADO\nTamanho: P\nRoteamento: Neon medium\n"
            "Pesado: N3 de risco — concorrência no pagamento\n"
        )
        self.assertIn("Rota", aceitas)
        self.assertEqual(retidas, [])
        aceitas, retidas, _ = self.avaliar(
            "### Rota | PESADO\nTamanho: P\nRoteamento: Neon medium\nPesado: porque sim\n"
        )
        self.assertNotIn("Rota", aceitas)
        self.assertIn("RETIDO (pesado): Neon needs a reason", retidas[0])

    def test_ausencia_de_effort_retem_o_despacho(self):
        for rota in ("", "Roteamento: Neon\n", "Roteamento: Neon rápido | descartado: Sol high porque integra\n",
                     "Roteamento: deepseek-v4.1-flash-free\n"):
            with self.subTest(rota=rota):
                aceitas, retidas, _ = self.avaliar(
                    "### Formação | SEM-EFFORT\nTamanho: P\n"
                    "Pesado: escalada — fixture de formação pesada\n" + rota,
                    modelo="neon",
                )
                self.assertEqual(aceitas, {})
                self.assertEqual(retidas, [
                    "RETIDO (effort): Formação | SEM-EFFORT: declare the effort in Roteamento:"
                ])

    def test_modelos_nao_pesados_nao_ativam_c6_e_desconhecido_atrasa(self):
        for modelo in ("Sonnet medium", "Sol medium", "Hydrogen medium"):
            with self.subTest(modelo=modelo):
                aceitas, retidas, _ = self.avaliar(
                    f"### Rota | MODELO\nTamanho: P\nRoteamento: {modelo}\n"
                )
                self.assertIn("Rota", aceitas)
                self.assertEqual(retidas, [])
        aceitas, retidas, _ = self.avaliar(
            "### Rota | DESCONHECIDO\nTamanho: P\nRoteamento: Zeta 9 medium\n"
        )
        self.assertNotIn("Rota", aceitas)
        self.assertEqual(retidas, [
            "RETIDO (modelo desconhecido): Zeta 9; add the weight and tier to references/modelos.md "
            "and the maestri_batch.py list"
        ])
        aceitas, retidas, _ = self.avaliar(
            "### Rota | FREE\nTamanho: P\nRoteamento: deepseek-v4.1-flash-free low\n"
        )
        self.assertIn("Rota", aceitas)
        self.assertEqual(retidas, [])


if __name__ == "__main__":
    unittest.main()
