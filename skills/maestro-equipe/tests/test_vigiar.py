import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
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

    def _rodar_apos_abertura(self, rodada, lotes, *, timeout=60, monotonic=None):
        """Executa vigiar.vigiar escrevendo cada lote de bytes a cada sleep."""
        fila = list(lotes)

        def escrever(_):
            if fila:
                with self.log.open("ab") as log:
                    log.write(fila.pop(0))

        patch_mono = (
            patch.object(vigiar.time, "monotonic", side_effect=monotonic)
            if monotonic is not None
            else patch.object(vigiar.time, "monotonic", return_value=0)
        )
        with (patch.object(vigiar.time, "sleep", side_effect=escrever) as dormir,
              patch_mono,
              redirect_stdout(io.StringIO()) as saida):
            codigo = vigiar.vigiar(self.log, rodada, timeout=timeout)
        return codigo, saida.getvalue(), dormir

    def test_ignora_linha_anterior_e_completa_linha_parcial_ate_fim(self):
        antiga = "07:00:00 VIG ERRO Sol T1: erro anterior\n"
        nova = "07:00:02 VIG OCIOSO_SEM_RELATORIO Sol T1: terminal ocioso\n"
        fim = "07:00:03 VIG FIM - -: pronto 1\n"
        self.log.write_bytes(("07:00:00 VIG outra FIM - -: ignorar\n" + antiga).encode())

        lotes = [nova[:10].encode(), (nova[10:] + fim + antiga).encode()]

        def completar(_):
            with self.log.open("ab") as log:
                log.write(lotes.pop(0))

        with (patch.object(vigiar.time, "sleep", side_effect=completar) as dormir,
              patch("builtins.print") as imprimir):
            self.assertEqual(vigiar.vigiar(self.log, "VIG"), 0)
        self.assertEqual(dormir.call_count, 2)
        self.assertEqual([c.args[0] for c in imprimir.call_args_list], [nova.strip(), fim.strip()])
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

    def test_rodada_reutilizada_ignora_historico_e_imprime_so_novos(self):
        alerta_atual = "07:03:03 VIG PERMISSAO_PENDENTE Sol T1: curl x\n"
        fim_novo = "07:04:01 VIG FIM - -: pronto 1\n"
        self.log.write_text(
            "07:01:00 VIG FIM - -: pronto 1\n"
            "07:02:00 VIG ERRO Sol T1: execução anterior\n"
            "07:02:01 VIG FIM - -: bloqueado 1\n",
            encoding="utf-8",
        )
        codigo, saida, dormir = self._rodar_apos_abertura(
            "VIG", [(alerta_atual + "07:03:04 OUTRA FIM - -: pronto 1\n" + fim_novo).encode()],
        )
        self.assertEqual(codigo, 0)
        dormir.assert_called_once_with(1)
        self.assertEqual(saida, alerta_atual + fim_novo)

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

    def test_usa_o_primeiro_fim_apos_abertura(self):
        alerta = "07:03:02 VIG ERRO Sol T2: erro atual\n"
        fim = "07:03:03 VIG FIM - -: sem relatório 1\n"
        self.log.write_text(
            "07:00:00 VIG INICIO - -: 1 seções\n"
            "07:01:00 VIG ERRO Sol T1: erro anterior\n"
            "07:02:00 VIG FIM - -: pronto 1\n",
            encoding="utf-8",
        )
        codigo, saida, _ = self._rodar_apos_abertura(
            "VIG",
            [(
                "07:03:00 VIG INICIO - -: 1 seções\n"
                "07:03:01 OUTRA INICIO - -: 2 seções\n"
                "07:03:01 OUTRA FIM - -: pronto 2\n"
                + alerta + fim + "07:04:00 VIG FIM - -: pronto 1\n"
            ).encode()],
        )
        self.assertEqual(codigo, 0)
        self.assertEqual(saida, alerta + fim)

    def test_imprime_linha_de_sub_rodada_posterior_ao_inicio_da_rodada(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        alerta = "07:00:02 R1-T2-sub PERMISSAO_PENDENTE Sol T1: curl x\n"
        fim = "07:00:03 R1 FIM - -: pronto 1\n"
        codigo, saida, _ = self._rodar_apos_abertura("R1", [(inicio + alerta + fim).encode()])
        self.assertEqual(codigo, 0)
        self.assertEqual(saida, alerta + fim)

    def test_fim_de_sub_rodada_nao_encerra_o_vigia(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        inicio_sub = "07:00:01 R1-T2-sub INICIO - -: 1 seções\n"
        fim_sub = "07:00:02 R1-T2-sub FIM - -: pronto 1\n"
        codigo, saida, _ = self._rodar_apos_abertura(
            "R1", [(inicio + inicio_sub + fim_sub).encode()], timeout=1, monotonic=[0, 59, 60],
        )
        self.assertEqual(codigo, 2)
        self.assertIn(fim_sub, saida)
        self.assertRegex(saida, r"R1 VIGIA_TIMEOUT - -: sem FIM em 1 min\n$")

    def test_fim_da_rodada_principal_encerra_mesmo_com_sub_ativa(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        alerta_sub = "07:00:02 R1-T2-sub ERRO Sol T1: falhou\n"
        fim = "07:00:03 R1 FIM - -: bloqueado 1\n"
        codigo, saida, _ = self._rodar_apos_abertura("R1", [(inicio + alerta_sub + fim).encode()])
        self.assertEqual(codigo, 0)
        self.assertEqual(saida, alerta_sub + fim)

    def test_nao_imprime_linhas_de_outra_rodada(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        outra = "07:00:02 R9 ERRO Sol T9: outra rodada\n"
        fim = "07:00:03 R1 FIM - -: pronto 1\n"
        codigo, saida, _ = self._rodar_apos_abertura("R1", [(inicio + outra + fim).encode()])
        self.assertEqual(codigo, 0)
        self.assertEqual(saida, fim)

    def test_sub_rodada_de_outro_id_so_entra_apos_o_proprio_inicio(self):
        inicio = "07:00:00 R1 INICIO - -: 1 seções\n"
        antes = "07:00:01 T9-sub PERMISSAO_PENDENTE Sol T1: antes do INICIO\n"
        inicio_sub = "07:00:02 T9-sub INICIO - -: 1 seções\n"
        depois = "07:00:03 T9-sub ERRO Sol T1: depois do INICIO\n"
        fim = "07:00:04 R1 FIM - -: pronto 1\n"
        codigo, saida, _ = self._rodar_apos_abertura("R1", [(inicio + antes + inicio_sub + depois + fim).encode()])
        self.assertEqual(codigo, 0)
        self.assertEqual(saida, depois + fim)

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

    def test_ignora_eventos_antigos_de_outra_rodada(self):
        self.log.write_text(
            "17:56:17 LID-T5-sub INICIO - -: 1 seções\n"
            "17:56:19 LID-T5-sub FIM - -: pronto 1\n"
            "17:58:17 LID-T5-sub FIM - -: pronto 1\n",
            encoding="utf-8",
        )
        fim_novo = "18:37:05 EFF-2 FIM - -: pronto 1\n"
        codigo, saida, dormir = self._rodar_apos_abertura("EFF-2", [fim_novo.encode()])
        self.assertEqual(codigo, 0)
        dormir.assert_called_once_with(1)
        self.assertEqual(saida, fim_novo)

    def test_ignora_fim_antigo_da_mesma_rodada_inclusive_mesmo_segundo_e_meia_noite(self):
        casos = [
            ("mesmo segundo", (12, 0, 0), "12:00:00 EFF-3 FIM - -: antigo\n", "12:00:00 EFF-3 FIM - -: novo\n"),
            ("virada meia-noite", (0, 0, 5), "23:59:59 EFF-3 FIM - -: antigo\n", "00:00:06 EFF-3 FIM - -: novo\n"),
        ]
        for nome, relogio, fim_antigo, fim_novo in casos:
            with self.subTest(caso=nome):
                self.log.write_text("23:59:50 EFF-3 INICIO - -: 1 seções\n" + fim_antigo, encoding="utf-8")
                with patch.object(vigiar, "datetime") as mock_dt:
                    mock_dt.now.return_value = datetime(2026, 11, 29, *relogio)
                    codigo, saida, dormir = self._rodar_apos_abertura("EFF-3", [fim_novo.encode()])
                self.assertEqual(codigo, 0)
                dormir.assert_called_once_with(1)
                self.assertEqual(saida, fim_novo)

    def test_sub_rodada_antiga_antes_da_abertura_e_ignorada(self):
        self.log.write_text("17:56:17 T9-sub INICIO - -: 1 seções\n", encoding="utf-8")
        alerta_antiga_sub = "18:37:01 T9-sub ERRO Sol T1: deve ignorar\n"
        fim_novo = "18:37:05 R1 FIM - -: pronto 1\n"
        codigo, saida, _ = self._rodar_apos_abertura("R1", [(alerta_antiga_sub + fim_novo).encode()])
        self.assertEqual(codigo, 0)
        self.assertEqual(saida, fim_novo)

    def test_truncamento_volta_para_zero_e_limpa_sub_rodadas(self):
        self.log.write_text(
            "18:00:00 R1 INICIO - -: 1 seções\n"
            "18:00:01 R1 ERRO Sol T1: preenchimento para aumentar tamanho do arquivo\n",
            encoding="utf-8",
        )
        fim_apos_truncar = "18:05:00 R1 FIM - -: pronto 1\n"

        def truncar(_):
            self.log.write_bytes(fim_apos_truncar.encode())

        with (patch.object(vigiar.time, "sleep", side_effect=truncar) as dormir,
              redirect_stdout(io.StringIO()) as saida):
            self.assertEqual(vigiar.vigiar(self.log, "R1"), 0)
        dormir.assert_called_once_with(1)
        self.assertEqual(saida.getvalue(), fim_apos_truncar)

    def test_truncamento_seguido_de_crescimento_maior_entrega_primeiro_fim(self):
        self.log.write_bytes(b"old history\n")
        primeiro_fim = b"12:00:01 VIG FIM - -: novo apos truncamento\n"
        segundo_fim = b"12:00:02 VIG FIM - -: seguinte\n"
        chamadas = 0

        def trocar_e_crescer(_):
            nonlocal chamadas
            chamadas += 1
            if chamadas == 1:
                self.log.write_bytes(primeiro_fim)
            else:
                with self.log.open("ab") as log:
                    log.write(segundo_fim)

        with (patch.object(vigiar.time, "sleep", side_effect=trocar_e_crescer) as dormir,
              redirect_stdout(io.StringIO()) as saida):
            self.assertEqual(vigiar.vigiar(self.log, "VIG"), 0)
        dormir.assert_called_once_with(1)
        self.assertEqual(saida.getvalue(), primeiro_fim.decode("utf-8"))

    def test_crescimento_normal_por_append_nao_rele_historico(self):
        historico = b"12:00:00 VIG ERRO Sol T1: historico anterior\n"
        fim_novo = b"12:00:01 VIG FIM - -: fim novo\n"
        self.log.write_bytes(historico)
        codigo, saida, dormir = self._rodar_apos_abertura("VIG", [fim_novo])
        self.assertEqual(codigo, 0)
        dormir.assert_called_once_with(1)
        self.assertEqual(saida, fim_novo.decode("utf-8"))

    def test_truncamento_preservando_prefixo_e_detectado_pela_ancora(self):
        self.log.write_bytes(b"x" * 256 + b"\n" + b"h" * 100 + b"\n")
        fim_novo = b"12:00:01 VIG FIM - -: recuperado\n"

        def regravar(_):
            self.log.write_bytes(b"x" * 256 + b"\n" + fim_novo + b"z" * 100 + b"\n")

        with (patch.object(vigiar.time, "sleep", side_effect=regravar) as dormir,
              patch.object(vigiar.time, "monotonic", side_effect=[0, 0, 61]),
              redirect_stdout(io.StringIO()) as saida):
            codigo = vigiar.vigiar(self.log, "VIG", timeout=1)
        self.assertEqual(codigo, 0)
        dormir.assert_called_once_with(1)
        self.assertEqual(saida.getvalue(), fim_novo.decode("utf-8"))
