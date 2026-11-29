import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(SKILL / "maestro"))
import guarda
import vigiar


class TestVigiar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.log = self.raiz / ".maestri" / "alertas.log"
        self.log.parent.mkdir()

    def test_imprime_linhas_antigas_e_novas_da_rodada_ate_fim(self):
        antiga = "07:00:00 VIG ERRO Sol T1: erro anterior\n"
        nova = "07:00:02 VIG OCIOSO_SEM_RELATORIO Sol T1: terminal ocioso\n"
        fim = "07:00:03 VIG FIM - -: pronto 1\n"
        self.log.write_bytes(("07:00:00 VIG outra FIM - -: ignorar\n" + antiga + nova[:10]).encode())

        def completar(_):
            with self.log.open("ab") as log:
                log.write((nova[10:] + fim + antiga).encode())

        with (patch.object(vigiar.time, "sleep", side_effect=completar) as dormir,
              patch("builtins.print") as imprimir):
            self.assertEqual(vigiar.vigiar(self.log, "VIG"), 0)
        dormir.assert_called_once_with(1)
        self.assertEqual([c.args[0] for c in imprimir.call_args_list], [antiga.strip(), nova.strip(), fim.strip()])
        self.assertTrue(all(c.kwargs == {"flush": True} for c in imprimir.call_args_list))

    def test_espera_arquivo_ausente_e_resolve_log_a_partir_da_pasta_do_papel(self):
        papel = self.log.parent / "roles" / "sol"
        papel.mkdir(parents=True)
        fim = "07:00:03 VIG FIM - -: pronto 1\n"
        with (patch.object(sys, "argv", ["vigiar.py", "VIG"]),
              patch.object(vigiar.Path, "cwd", return_value=papel),
              patch.object(vigiar.time, "sleep", side_effect=lambda _: self.log.write_bytes(fim.encode())) as dormir,
              redirect_stdout(io.StringIO()) as saida,
              patch.object(sys.stdout, "reconfigure", create=True)):
            self.assertEqual(vigiar.main(), 0)
        dormir.assert_called_once_with(1)
        self.assertEqual(saida.getvalue(), fim)

    def test_rodada_reutilizada_reexibe_so_alertas_apos_ultimo_fim_existente(self):
        alerta_atual = "07:03:03 VIG PERMISSAO_PENDENTE Sol T1: curl x\n"
        fim_novo = "07:04:01 VIG FIM - -: pronto 1\n"
        self.log.write_text(
            "07:01:00 VIG FIM - -: pronto 1\n"
            "07:02:00 VIG ERRO Sol T1: execução anterior\n"
            "07:02:01 VIG FIM - -: bloqueado 1\n"
            + alerta_atual + "07:03:04 OUTRA FIM - -: pronto 1\n",
            encoding="utf-8",
        )

        def completar(_):
            with self.log.open("a", encoding="utf-8") as log:
                log.write(fim_novo)

        with (patch.object(vigiar.time, "sleep", side_effect=completar) as dormir,
              redirect_stdout(io.StringIO()) as saida):
            self.assertEqual(vigiar.vigiar(self.log, "VIG"), 0)
        dormir.assert_called_once_with(1)
        self.assertEqual(saida.getvalue(), alerta_atual + fim_novo)

    def test_fim_historico_sem_fim_novo_expira_por_timeout_configurado(self):
        self.log.write_text("07:01:00 VIG FIM - -: pronto 1\n", encoding="utf-8")
        with (patch.object(sys, "argv", ["vigiar.py", "VIG", "--timeout", "3"]),
              patch.object(vigiar.Path, "cwd", return_value=self.raiz),
              patch.object(vigiar.time, "monotonic", side_effect=[100, 279.5, 280]),
              patch.object(vigiar.time, "sleep") as dormir,
              redirect_stdout(io.StringIO()) as saida,
              patch.object(sys.stdout, "reconfigure", create=True)):
            self.assertEqual(vigiar.main(), 2)
        dormir.assert_called_once_with(0.5)
        self.assertRegex(saida.getvalue(), r"^\d{2}:\d{2}:\d{2} VIG VIGIA_TIMEOUT - -: sem FIM em 3 min\n$")

    def test_usa_o_primeiro_fim_apos_o_ultimo_inicio_da_rodada(self):
        alerta = "07:03:02 VIG ERRO Sol T2: erro atual\n"
        fim = "07:03:03 VIG FIM - -: sem relatório 1\n"
        self.log.write_text(
            "07:00:00 VIG INICIO - -: 1 seções\n"
            "07:01:00 VIG ERRO Sol T1: erro anterior\n"
            "07:02:00 VIG FIM - -: pronto 1\n"
            "07:03:00 VIG INICIO - -: 1 seções\n"
            "07:03:01 OUTRA INICIO - -: 2 seções\n"
            "07:03:01 OUTRA FIM - -: pronto 2\n"
            + alerta + fim + "07:04:00 VIG FIM - -: pronto 1\n",
            encoding="utf-8",
        )
        with redirect_stdout(io.StringIO()) as saida:
            self.assertEqual(vigiar.vigiar(self.log, "VIG", timeout=0), 0)
        self.assertEqual(saida.getvalue(), alerta + fim)

    def test_imprime_linha_de_sub_rodada_posterior_ao_inicio_da_rodada(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        alerta = "07:00:02 R1-T2-sub PERMISSAO_PENDENTE Sol T1: curl x\n"
        fim = "07:00:03 R1 FIM - -: pronto 1\n"
        self.log.write_text(inicio + alerta + fim, encoding="utf-8")
        with redirect_stdout(io.StringIO()) as saida:
            self.assertEqual(vigiar.vigiar(self.log, "R1", timeout=0), 0)
        self.assertEqual(saida.getvalue(), alerta + fim)

    def test_fim_de_sub_rodada_nao_encerra_o_vigia(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        inicio_sub = "07:00:01 R1-T2-sub INICIO - -: 1 seções\n"
        fim_sub = "07:00:02 R1-T2-sub FIM - -: pronto 1\n"
        self.log.write_text(inicio + inicio_sub + fim_sub, encoding="utf-8")
        with redirect_stdout(io.StringIO()) as saida:
            self.assertEqual(vigiar.vigiar(self.log, "R1", timeout=0), 2)
        self.assertIn(fim_sub, saida.getvalue())
        self.assertRegex(saida.getvalue(), r"R1 VIGIA_TIMEOUT - -: sem FIM em 0 min\n$")

    def test_fim_da_rodada_principal_encerra_mesmo_com_sub_ativa(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        alerta_sub = "07:00:02 R1-T2-sub ERRO Sol T1: falhou\n"
        fim = "07:00:03 R1 FIM - -: bloqueado 1\n"
        self.log.write_text(inicio + alerta_sub + fim, encoding="utf-8")
        with redirect_stdout(io.StringIO()) as saida:
            self.assertEqual(vigiar.vigiar(self.log, "R1", timeout=0), 0)
        self.assertEqual(saida.getvalue(), alerta_sub + fim)

    def test_nao_imprime_linhas_de_outra_rodada(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        outra = "07:00:02 R9 ERRO Sol T9: outra rodada\n"
        fim = "07:00:03 R1 FIM - -: pronto 1\n"
        self.log.write_text(inicio + outra + fim, encoding="utf-8")
        with redirect_stdout(io.StringIO()) as saida:
            self.assertEqual(vigiar.vigiar(self.log, "R1", timeout=0), 0)
        self.assertEqual(saida.getvalue(), fim)

    def test_sub_rodada_de_outro_id_so_entra_apos_o_proprio_inicio(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        antes = "07:00:01 T9-sub PERMISSAO_PENDENTE Sol T1: antes do INICIO\n"
        inicio_sub = "07:00:02 T9-sub INICIO - -: 1 seções\n"
        depois = "07:00:03 T9-sub ERRO Sol T1: depois do INICIO\n"
        fim = "07:00:04 R1 FIM - -: pronto 1\n"
        self.log.write_text(inicio + antes + inicio_sub + depois + fim, encoding="utf-8")
        with redirect_stdout(io.StringIO()) as saida:
            self.assertEqual(vigiar.vigiar(self.log, "R1", timeout=0), 0)
        self.assertEqual(saida.getvalue(), depois + fim)

    def test_guarda_permite_o_comando_do_monitor(self):
        for ferramenta in ("Monitor", "Bash", "PowerShell"):
            with self.subTest(ferramenta=ferramenta):
                self.assertIsNone(guarda.decidir({
                    "tool_name": ferramenta,
                    "tool_input": {"command": f'python "{SKILL / "scripts" / "vigiar.py"}" VIG-R1'},
                    "cwd": str(self.raiz),
                }))

    def test_guarda_libera_so_graph_report_dentro_de_graphify_out(self):
        graphify = self.raiz / "projeto" / "graphify-out"
        graphify.mkdir(parents=True)
        relatorio = graphify / "GRAPH_REPORT.md"
        relatorio.write_text("relatorio", encoding="utf-8")
        ler = lambda caminho: guarda.decidir({
            "tool_name": "Read", "tool_input": {"file_path": str(caminho)}, "cwd": str(self.raiz),
        })
        with patch.object(guarda, "_temporarios", return_value=[]):
            self.assertIsNone(ler(relatorio))
            self.assertIsNotNone(ler(graphify / "graph.json"))
            self.assertIsNotNone(ler(graphify / "outra-coisa.md"))
            self.assertIsNotNone(ler(graphify / "aninhado" / "GRAPH_REPORT.md"))
            self.assertIsNotNone(ler(self.raiz / "projeto" / "GRAPH_REPORT.md"))
