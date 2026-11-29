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
    def avaliar(self, texto, *, modelo="luna", effort="high", agentes=None, pools=None):
        _, secoes = batch.ler_despacho(texto)
        saida = io.StringIO()

        def destino(_exe, _linha, _plano, _medidores, _comandos, _telas, agente="", **_):
            if agente == "Author":
                return "GPT", "Codex", "sol", "medium"
            return "GPT", "grátis", modelo, effort

        with patch.object(batch, "destino_do_agente", side_effect=destino), redirect_stdout(saida):
            aceitas, retidas = batch.avaliar_equilibrio(
                None, {}, secoes, pools or [], agentes_maestri=agentes
            )
        return aceitas, retidas, saida.getvalue()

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
        aceitas, retidas, _ = self.avaliar(base.format("contexto carregado"), modelo="sol", effort="medium")
        self.assertNotIn("Sol", aceitas)
        self.assertEqual(retidas, [
            'RETIDO (custo): "contexto carregado" não justifica degrau acima; quebre a tarefa ou use o par mais barato'
        ])
        _, retidas, _ = self.avaliar(base.format("Mesmo terminal carregado"), modelo="sol", effort="medium")
        self.assertEqual(len(retidas), 1)
        self.assertIn('RETIDO (custo): "contexto carregado"', retidas[0])
        aceitas, retidas, _ = self.avaliar(
            base.format("contexto carregado e lógica de trava"), modelo="sol", effort="medium"
        )
        self.assertIn("Sol", aceitas)
        self.assertEqual(retidas, [])

    def test_quebra_conta_lista_somente_no_trecho_da_acao_para_m_e_g(self):
        texto = (
            "### Luna | QUEBRA\nTamanho: M\nAção: faça o trabalho\n"
            "1. primeiro passo\n2) segundo passo\nAceite e prova:\n3. não contar\n"
        )
        aceitas, retidas, _ = self.avaliar(texto)
        self.assertNotIn("Luna", aceitas)
        self.assertEqual(retidas, [
            "RETIDO (quebra): 2 itens numerados numa seção M; quebre em seções P no menor degrau apto "
            "ou declare 'Indivisível: <motivo>'"
        ])
        indivisivel = texto.replace("Ação:", "Indivisível: x\nAção:")
        aceitas, retidas, _ = self.avaliar(indivisivel)
        self.assertIn("Luna", aceitas)
        self.assertEqual(retidas, [])

    def test_quebra_nao_retem_p_nem_lista_depois_do_aceite(self):
        aceitas, retidas, _ = self.avaliar(
            "### Luna | P\nTamanho: P\nAção: passos\n1. a\n2. b\n3. c\n4. d\n5. e\n"
        )
        self.assertIn("Luna", aceitas)
        self.assertEqual(retidas, [])

    def test_quebra_encerra_ao_comecar_contexto_intencao_formato_ou_separador(self):
        for marcador in ("Contexto:", "Intenção:", "Formato:", "---"):
            with self.subTest(marcador=marcador):
                aceitas, retidas, _ = self.avaliar(
                    "### Luna | MARCADOR\nTamanho: M\nAção: uma tarefa simples\n"
                    f"{marcador}\n1. contexto\n2. contexto adicional\n"
                )
                self.assertIn("Luna", aceitas)
                self.assertFalse(any("RETIDO (quebra)" in linha for linha in retidas))
        aceitas, retidas, _ = self.avaliar(
            "### Luna | ACEITE\nTamanho: M\nAção: uma tarefa\nAceite e prova:\n1. a\n2. b\n"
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
                return "Claude", "Claude Pro", "sonnet", "medium"
            return "GPT", "Codex", "sol", "medium"

        with patch.object(batch, "destino_do_agente", side_effect=destino):
            texto = "### Target | T1\nTamanho: P\nAutor: Author\n"
            _, secoes = batch.ler_despacho(texto)
            saida = io.StringIO()
            with redirect_stdout(saida):
                aceitas, retidas = batch.avaliar_equilibrio(
                    None, {}, secoes, pools, agentes_maestri={"Target", "Author"}
                )
        self.assertNotIn("Target", aceitas)
        self.assertTrue(any("RETIDO (equilíbrio): Target | T1" in linha for linha in retidas))
        self.assertIn("aviso: Autor: ignorado em T1 (só vale em revisão)", saida.getvalue())
        _, secoes = batch.ler_despacho("### Target | T1\nAutor:\n")
        saida_vazio = io.StringIO()
        with patch.object(batch, "destino_do_agente", side_effect=destino), redirect_stdout(saida_vazio):
            batch.avaliar_equilibrio(None, {}, secoes, pools, agentes_maestri={"Target"})
        self.assertIn("aviso: Autor: ignorado em T1 (só vale em revisão)", saida_vazio.getvalue())

        def revisar(corpo, lista):
            _, secoes = batch.ler_despacho(corpo)
            capturada = io.StringIO()
            with patch.object(batch, "destino_do_agente", side_effect=destino), redirect_stdout(capturada):
                aceitas_local, retidas_local = batch.avaliar_equilibrio(
                    None, {}, secoes, pools, agentes_maestri=lista
                )
            return aceitas_local, retidas_local, capturada.getvalue()

        aceitas, retidas, _ = revisar(
            "### Target | T1\nTamanho: P\nPapel e limites: revisora, N1\nAutor: Author\n",
            {"Target", "Author"},
        )
        self.assertIn("Target", aceitas)
        self.assertEqual(retidas, [])
        _, retidas, avisos = revisar(
            "### Target | T2-R\nTamanho: P\nAutor: Ghost\n", {"Target", "Author"}
        )
        self.assertTrue(any("RETIDO (equilíbrio): Target | T2-R" in linha for linha in retidas))
        self.assertIn("Autor 'Ghost' não está no maestri list; ignorado", avisos)
        _, retidas, avisos = revisar(
            "### Target | T3-R\nTamanho: P\nAutor: Target\n", {"Target", "Author"}
        )
        self.assertTrue(any("RETIDO (equilíbrio): Target | T3-R" in linha for linha in retidas))
        self.assertIn("Autor 'Target' é o próprio destino; ignorado", avisos)

    def test_degrau_modelo_esforco_e_free(self):
        for texto, esperado in (
            ("Luna high", "básico"), ("Hydrogen low", "básico"),
            ("Hydrogen medium", "intermediário"), ("Sol medium", "intermediário"),
            ("Neon medium", "pesado"), ("deepseek-v4.1-flash-free", "básico"),
        ):
            with self.subTest(texto=texto):
                self.assertEqual(batch.classificar_degrau(texto), esperado)

    def test_degrau_sem_roteamento_usa_modelo_e_effort_da_formacao(self):
        for modelo, effort, esperado in (
            ("luna", "high", "básico"),
            ("hydrogen", "low", "básico"),
            ("hydrogen", "medium", "intermediário"),
            ("neon", "medium", "pesado"),
            ("orchestrator", "medium", "pesado"),
            ("opencode grátis", None, "básico"),
        ):
            with self.subTest(modelo=modelo, effort=effort):
                self.assertEqual(batch.classificar_degrau(None, modelo, effort), esperado)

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
                self.assertIn(f"RETIDO (pesado): {modelo.rsplit(' ', 1)[0]} sem motivo", retidas[0])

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
        self.assertIn("RETIDO (pesado): Neon sem motivo", retidas[0])

    def test_pesado_sem_roteamento_usa_modelo_da_formacao(self):
        aceitas, retidas, _ = self.avaliar(
            "### Formação | C6-SEM-ROTA\nTamanho: P\n", modelo="neon", effort="medium"
        )
        self.assertNotIn("Formação", aceitas)
        self.assertEqual(retidas[0].split(";")[0], "RETIDO (pesado): Neon sem motivo")
        aceitas, retidas, _ = self.avaliar(
            "### Formação | C6-COM-MOTIVO\nTamanho: P\n"
            "Pesado: escalada — fixture de formação pesada\n",
            modelo="neon",
            effort="medium",
        )
        self.assertIn("Formação", aceitas)
        self.assertEqual(retidas, [])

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
            "RETIDO (modelo desconhecido): Zeta 9; cadastre peso e degrau em references/modelos.md "
            "e na lista do maestri_batch.py"
        ])
        aceitas, retidas, _ = self.avaliar(
            "### Rota | FREE\nTamanho: P\nRoteamento: deepseek-v4.1-flash-free\n"
        )
        self.assertIn("Rota", aceitas)
        self.assertEqual(retidas, [])


if __name__ == "__main__":
    unittest.main()
