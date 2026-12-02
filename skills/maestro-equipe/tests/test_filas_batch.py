import io
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch


class TestFilasBatch(unittest.TestCase):
    def test_sem_rodape_recusa_terminal_repetido_antes_da_avaliacao(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            despacho = raiz / "fila.md"
            despacho.write_text("### Neblina | A1\nPrimeira.\n### Neblina | A2\nSegunda.\n", encoding="utf-8")
            args = SimpleNamespace(arquivo=str(despacho), sem_rodape=True)
            saida = io.StringIO()
            with (
                patch.object(batch, "maestri_exe") as cli,
                patch.object(batch, "avaliar_equilibrio") as avaliar,
                patch.object(batch, "enviar_tudo") as enviar,
                redirect_stdout(saida),
            ):
                self.assertEqual(batch.despachar(args, raiz, None), 2)
            self.assertIn("ERRO: --sem-rodape exige uma seção por terminal. Neblina", saida.getvalue())
            cli.assert_not_called()
            avaliar.assert_not_called()
            enviar.assert_not_called()

    def test_alertas_inicializa_contagem_de_substituidos_sob_lock(self):
        alertas = batch.Alertas(Path("alertas.log"), "fila", 2, 10)
        trava = alertas.trava

        class Contagens(dict):
            def setdefault(self, chave, valor):
                if not trava.locked():
                    raise AssertionError("setdefault fora do lock")
                return super().setdefault(chave, valor)

        alertas.contagens = Contagens(alertas.contagens)
        alertas.contagens["sem relatório"] = 1
        alertas.contar("substituído")
        self.assertEqual(alertas.contagens["substituído"], 1)
        self.assertEqual(alertas.contagens["sem relatório"], 0)

    def despachar(self, enviar, esperar, *, segunda="Tamanho: P\nRoteamento: Sol high"):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            despacho = raiz / "fila.md"
            despacho.write_text(
                "## Plano\nPedido: fila\n"
                "Tarefas: A1 (autoria, Neblina, Gemini), B1 (autoria, Cinza, Gemini), A2 (autoria, Neblina, Gemini), A2-R (revisão, B, GPT)\n"
                "Sequência: A2 depois de A1 porque usa o relatório da primeira etapa\n"
                "Conjunto: fila de teste\n"
                "### Neblina | A1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Hydrogen medium\nPrimeira tarefa.\n"
                "### Cinza | B1\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nTarefa independente.\n"
                f"### Neblina | A2\nPronto quando: teste concluido.\n{segunda}\nSegunda tarefa.\n", encoding="utf-8",
            )
            args = SimpleNamespace(
                arquivo=str(despacho), maestro=None, mostrar=False, sem_rodape=False,
                timeout=1, espera=0, linhas=4,
            )
            alertas = batch.Alertas(raiz / ".maestri" / "alertas.log", "fila", 2, 10)
            listagem = 'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n  - name: "Neblina"\n  - name: "Cinza"\n'
            saida = io.StringIO()
            with (
                patch.object(batch, "maestri_exe", return_value="maestri"),
                patch.object(batch, "ler_list", return_value=("Maestro", {"Neblina", "Cinza"}, listagem)),
                patch.object(batch, "ler_cotas", return_value=([], [])),
                patch.object(batch, "destino_do_agente", return_value=("GPT", "desconhecido", "sol")),
                patch.object(batch, "avisar_criterios"),
                patch.object(batch, "esperar_pronto", return_value=None),
                patch.object(batch, "garantir_effort", side_effect=lambda exe, agente, cli, pedido: ("", pedido)),
                patch.object(batch, "sondar_tela", return_value=""),
                patch.object(batch, "enviar_tudo", side_effect=enviar),
                patch.object(batch, "esperar_terminar", side_effect=esperar),
                redirect_stdout(saida),
            ):
                codigo = batch.despachar(args, raiz, alertas)
            return codigo, saida.getvalue(), alertas.caminho.read_text(encoding="utf-8")

    def test_fila_avanca_em_ordem_sem_esperar_outro_terminal(self):
        independente_entrou = threading.Event()
        segundo_terminou = threading.Event()
        primeiro_terminou = threading.Event()

        def enviar(exe, prompts, timeout, *, ids, relatorios, desde):
            agente, = prompts
            ident = ids[agente]
            self.assertIn(ident, prompts[agente])
            if ident == "A1":
                return {agente: ("", None)}
            if ident == "B1":
                independente_entrou.set()
                self.assertTrue(segundo_terminou.wait(5), "A fila ficou presa ao terminal independente")
            else:
                self.assertTrue(primeiro_terminou.is_set())
                segundo_terminou.set()
            relatorios[agente][0].write_text("STATUS: pronto\n", encoding="utf-8")
            return {agente: ("", None)}

        def esperar(exe, pendentes, *args, **kwargs):
            self.assertTrue(independente_entrou.wait(5), "O terminal independente esperou pelo primeiro relatório")
            self.assertFalse(segundo_terminou.is_set())
            pendentes["Neblina"][0].write_text("STATUS: parcial\n", encoding="utf-8")
            primeiro_terminou.set()
            return set()

        codigo, saida, log = self.despachar(enviar, esperar)
        self.assertEqual(codigo, 0, saida)
        self.assertLess(log.index("ENVIO Neblina A1"), log.index("ENVIO Neblina A2"))
        self.assertIn("== Neblina (A1): parcial", saida)
        self.assertIn("== Neblina (A2): pronto", saida)
        self.assertIn("== Cinza (B1): pronto", saida)
        self.assertIn("--espera de até 0 min por etapa", saida)

    def test_bloqueio_ou_falta_de_relatorio_interrompe_so_a_fila_afetada(self):
        for status in ("bloqueado", None):
            with self.subTest(status=status):
                enviados = []

                def enviar(exe, prompts, timeout, *, ids, relatorios, desde):
                    for agente, ident in ids.items():
                        enviados.append(ident)
                        estado = status if ident == "A1" else "pronto"
                        if estado is not None:
                            relatorios[agente][0].write_text(f"STATUS: {estado}\n", encoding="utf-8")
                    return {agente: ("", None) for agente in prompts}

                codigo, saida, _ = self.despachar(enviar, lambda exe, pendentes, *a, **kw: set(pendentes))
                self.assertEqual(codigo, 1)
                self.assertCountEqual(enviados, ["A1", "B1"])
                self.assertIn("== Neblina (A2): NÃO ENVIADO (anterior A1 falhou)", saida)

    def test_trava_de_custo_da_segunda_secao_preserva_primeira(self):
        enviados = []

        def enviar(exe, prompts, timeout, *, ids, relatorios, desde):
            for agente, ident in ids.items():
                enviados.append(ident)
                relatorios[agente][0].write_text("STATUS: pronto\n", encoding="utf-8")
            return {agente: ("", None) for agente in prompts}

        codigo, saida, _ = self.despachar(enviar, None, segunda="Tamanho: M\nRoteamento: Sol medium")
        self.assertEqual(codigo, 1)
        self.assertCountEqual(enviados, ["A1", "B1"])
        self.assertIn("RETIDO (custo): Neblina | A2", saida)
        self.assertIn("Neblina (A1) custo", saida)
        self.assertIn("Neblina (A2) custo", saida)
