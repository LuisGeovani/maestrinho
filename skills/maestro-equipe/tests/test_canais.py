import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch
import vigiar


class TestCanais(unittest.TestCase):
    def ler_canais(self, corpo, *, agente="Revisor", ident="CAN-1-R"):
        _, secoes = batch.ler_despacho(f"### {agente} | {ident}\n{corpo}")
        return batch.ler_canais(secoes[0], {"Revisor", "Autor", "Fonte", "Maestro"}, "Maestro")

    def test_canais_le_pares_motivos_e_teto_padrao(self):
        canal = self.ler_canais("Canais: Autor (interface, versão), Fonte (contrato)")
        self.assertEqual(canal, {
            "pares": {"Autor": "interface, versão", "Fonte": "contrato"},
            "max": 2, "ciclo_direto": None,
        })
        self.assertIsNone(self.ler_canais("Ação: conferir.\n```md\nCanais: Autor (interface)\n```"))
        self.assertIsNone(self.ler_canais("Autor: Fonte"))

    def test_canais_recusa_par_invalido_e_campo_malformado(self):
        for linha in (
            "Canais: Ausente (motivo)", "Canais: Revisor (motivo)", "Canais: Maestro (motivo)",
            "Canais: Autor", "Canais: Autor ( )", "Canais: Autor (a),", "Canais: Autor (a) | max 0",
            "Canais: Autor (a), Autor (b)", "Canais: Autor (a)\nCanais: Fonte (b)",
        ):
            with self.subTest(linha=linha), self.assertRaises(ValueError):
                self.ler_canais(linha)

    def test_list_distingue_agentes_de_outros_itens(self):
        self.assertEqual(batch.agentes_list(
            'You:\n  - name: "Maestro"\nConnected agents:\n  - name: "Autor", role: "Prisma"\n'
            'Connected notes:\n  - name: "Nota"\nConnected portals:\n  - name: "Portal"\n'
        ), {"Autor"})

    def test_ciclo_direto_exige_revisor_de_baixo_risco_e_autor_autorizado(self):
        declaracao = "Canais: Autor (apontamentos) | max 3\nCiclo direto: Autor\n"
        canal = self.ler_canais(declaracao + "Papel e limites: Revisor, N2, risco baixo.")
        self.assertEqual((canal["max"], canal["ciclo_direto"]), (3, "Autor"))
        rodape = batch.rodape_canais("CAN-1", "Revisor", canal, Path.cwd())
        self.assertIn("CAN-1-C1", rodape)
        self.assertIn("CAN-1 pergunta: .maestri/conversas/CAN-1.md", rodape)
        self.assertIn("300 s", rodape)
        for sufixo in ("-R", "-R2"):
            with self.subTest(sufixo=sufixo):
                ident = f"CAN-1{sufixo}"
                rodape = batch.rodape_canais(ident, "Revisor", canal, Path.cwd())
                self.assertIn("corrige a tarefa original como CAN-1-C1", rodape)
                self.assertIn(f"{ident} pergunta: .maestri/conversas/{ident}.md", rodape)
        with self.assertRaisesRegex(ValueError, "Papel e limites: revisor, N1 de risco baixo"):
            self.ler_canais(declaracao + "Papel e limites: Revisor, N1")
        for papel in ("revisor, N1 de risco baixo", "revisora, N2\nRisco: baixo"):
            with self.subTest(papel=papel):
                self.assertEqual(self.ler_canais(declaracao + "Papel e limites: " + papel)["ciclo_direto"], "Autor")
        for papel in ("Revisor, N3, risco baixo", "Revisor, N2, risco alto", "Volume, N1, risco baixo"):
            with self.subTest(papel=papel), self.assertRaises(ValueError):
                self.ler_canais(declaracao + "Papel e limites: " + papel)
        with self.assertRaises(ValueError):
            self.ler_canais("Ciclo direto: Autor")
        with self.assertRaises(ValueError):
            self.ler_canais(declaracao.replace("Ciclo direto: Autor", "Ciclo direto: Fonte")
                            + "Papel e limites: Revisor, N2, risco baixo.")

    def test_contagem_e_log_de_distribuicao(self):
        canal = self.ler_canais("Canais: Autor (contrato)")
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            self.assertEqual(batch.contar_perguntas(raiz, "CAN-1"), 0)
            conversas = raiz / ".maestri" / "conversas"
            conversas.mkdir(parents=True)
            (conversas / "CAN-1.md").write_text(
                "## PERGUNTA 1 | Revisor -> Autor | 10:00\n"
                "## RESPOSTA 1 | Autor | 10:01\n"
                "## PERGUNTA 2 | Revisor -> Autor | 10:02\n"
                "## PERGUNTA 3 | Revisor -> Autor | 10:03\n", encoding="utf-8",
            )
            self.assertEqual(batch.contar_perguntas(raiz, "CAN-1"), 3)
            envios = {"Revisor": ("CAN-1", "GPT", "desc", ""), "Outro": ("LEG", "GPT", "desc", "")}
            batch.registrar_envios(raiz, 0, envios, canais={"Revisor": canal})
            linhas = (raiz / batch.LOG_DISTRIBUICAO).read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(linhas[0].split("\t")[9]), canal)
            self.assertEqual(len(linhas[1].split("\t")), 10)

    def test_ciclo_direto_autor_e_correcao_autorizam_revisor_nomeado(self):
        for ident, papel in (("T1", "autor, N1"), ("T1-C1", "autora, N1"), ("T1", "Volume, N1")):
            with self.subTest(ident=ident, papel=papel):
                canal = self.ler_canais(
                    f"Papel e limites: {papel}\nCanais: Revisor (ajuste)\nCiclo direto: Revisor",
                    agente="Autor", ident=ident,
                )
                self.assertEqual(canal["ciclo_direto_autor"], "Revisor")
                self.assertIsNone(canal["ciclo_direto"])
                rodape = batch.rodape_canais(ident, "Autor", canal, Path.cwd())
                self.assertIn("se o despacho de revisão também autorizar o ciclo", rodape)
                self.assertIn("aplique a correção T1-C1 solicitada por Revisor", rodape)
                self.assertIn("responda no próprio turno", rodape)
                self.assertNotIn("T1-C1-C1", rodape)

    def test_ciclo_direto_preserva_exigencias_do_revisor_e_do_canal(self):
        with self.assertRaisesRegex(ValueError, "Papel e limites: revisor"):
            self.ler_canais("Canais: Autor (ajuste)\nCiclo direto: Autor", ident="T1-R2")
        for corpo in ("Ciclo direto: Revisor", "Canais: Fonte (consulta)\nCiclo direto: Revisor"):
            with self.subTest(corpo=corpo), self.assertRaisesRegex(ValueError, "Canais"):
                self.ler_canais(corpo, agente="Autor", ident="T1-C1")

    def rodar_batch(self, raiz, *, previa=False, retornos=(), enviar_tudo=None, pools=(), destinos=None,
                   sondar_tela=None):
        despacho = raiz / "teste.md"
        nomes = ("Autor", "Fonte", "Revisor", "Outro")
        argv = ["maestri_batch.py", str(despacho), "--raiz", str(raiz), "--espera", "0"]
        listagem = 'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n' + "\n".join(
            f'  - name: "{nome}"' for nome in nomes
        )
        with (
            patch.object(sys, "argv", argv + (["--mostrar"] if previa else [])),
            patch.object(batch, "maestri_exe", return_value="maestri"),
            patch.object(batch, "ler_list", return_value=("Maestro", set(nomes), listagem)),
            patch.object(batch, "ler_cotas", return_value=(pools, [])),
            patch.object(batch, "destino_do_agente", return_value=("GPT", "desconhecido", None),
                         side_effect=destinos),
            patch.object(batch, "avisar_criterios"),
            patch.object(batch, "esperar_pronto", return_value=None),
            patch.object(batch, "garantir_effort", return_value=("", "low")),
            patch.object(batch, "sondar_tela", return_value="", side_effect=sondar_tela),
            patch.object(batch.subprocess, "run", side_effect=retornos) as cli,
            patch.object(batch, "enviar_tudo", side_effect=enviar_tudo) as enviar,
            redirect_stdout(io.StringIO()) as saida,
            patch.object(sys.stdout, "reconfigure", create=True),
        ):
            codigo = batch.main()
        return codigo, saida.getvalue(), cli, enviar

    def test_batch_previa_mostra_canais_sem_conectar_e_rejeita_par_ausente(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: previa\n"
                "Tarefas: CAN-1 (autoria, Revisor, GPT), CAN-1-R (revisão, Autor, Gemini), CAN-2 (autoria, Outro, GPT), CAN-2-R (revisão, Autor, Gemini)\n"
                "Conjunto: teste de canais\n"
                "### Revisor | CAN-1\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nCanais: Autor (contrato)\n"
                "### Outro | CAN-2\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nCanais: Ausente (dados)\n", encoding="utf-8",
            )
            codigo, saida, cli, enviar = self.rodar_batch(raiz, previa=True)
            self.assertEqual(codigo, 1)
            self.assertIn("Outro (CAN-2): NÃO ENVIADO", saida)
            self.assertIn("CANAIS AUTORIZADOS: Autor (contrato) | max 2", saida)
            self.assertFalse((raiz / ".maestri" / "canais.log").exists())
            self.assertFalse((raiz / ".maestri" / "alertas.log").exists())
            cli.assert_not_called()
            enviar.assert_not_called()

    def test_vigia_encerra_quando_batch_ja_recusou_o_despacho(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: vigia\n"
                "Tarefas: CAN-1 (autoria, Revisor, GPT), CAN-1-R (revisão, Autor, Gemini)\n"
                "Conjunto: teste\n"
                "### Revisor | CAN-1\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nCanais: Ausente (contrato)\n", encoding="utf-8",
            )
            log = raiz / ".maestri" / "alertas.log"
            resultado = {}

            def rodar(_):
                resultado["ret"] = self.rodar_batch(raiz)

            with (patch.object(vigiar.time, "sleep", side_effect=rodar),
                  redirect_stdout(io.StringIO()) as monitor):
                self.assertEqual(vigiar.vigiar(log, "teste"), 0)

            codigo, saida, cli, enviar = resultado["ret"]
            self.assertEqual(codigo, 1)
            self.assertIn("NÃO ENVIADO", saida)
            cli.assert_not_called()
            enviar.assert_not_called()
            linhas = log.read_text(encoding="utf-8").splitlines()
            self.assertRegex(linhas[0], r"^\d{2}:\d{2}:\d{2} teste INICIO - -: 1 seções$")
            self.assertEqual(len(linhas), 2)
            self.assertEqual(monitor.getvalue(), linhas[1] + "\n")

    def test_batch_retido_por_equilibrio_ou_custo_nao_conecta_nem_grava_log(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "teste.md").write_text(
                "### Revisor | CAN-EQ\nTamanho: M\nRoteamento: Sol medium\nCanais: Autor (contrato)\n"
                "### Outro | CAN-CUSTO\nTamanho: M\nRoteamento: Astra medium\n"
                "Pesado: escalada — fixture de teste da trava de custo.\n"
                "Canais: Fonte (interface)\n", encoding="utf-8",
            )
            cota = {"estado": "ready", "via_claude": "", "provedor": "Codex",
                    "plano": "Plus", "veto_despacho": None}
            pools = [
                dict(cota, medidor="Codex Principal", uso_max=40),
                dict(cota, medidor="Codex Reserva", uso_max=5),
            ]
            destinos = {
                "Revisor": ("GPT", "Codex Principal", "sol"),
                "Outro": ("GPT", "Codex Reserva", "astra"),
            }

            def destino(_exe, _linha, _plano, _medidores, _comandos, _telas, agente, **_):
                return destinos.get(agente, ("desconhecido", "desconhecido", None))

            codigo, saida, cli, enviar = self.rodar_batch(raiz, pools=pools, destinos=destino)
            self.assertEqual(codigo, 1)
            self.assertIn("RETIDO (equilíbrio): Revisor | CAN-EQ:", saida)
            self.assertIn("RETIDO (custo): Outro | CAN-CUSTO:", saida)
            self.assertFalse((raiz / ".maestri" / "canais.log").exists())
            cli.assert_not_called()
            enviar.assert_not_called()

    def test_batch_conecta_pares_antes_de_enviar_e_registra_os_dois_resultados(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: teste canais\n"
                "Tarefas: CAN-1 (autoria, Revisor, GPT), CAN-1-R (revisão, Autor, Gemini), LEG-1 (autoria, Outro, GPT), LEG-1-R (revisão, Autor, Gemini)\n"
                "Conjunto: teste de canais\n"
                "### Revisor | CAN-1\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nCanais: Autor (contrato), Fonte (interface)\n"
                "### Outro | LEG-1\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nExecute a tarefa.\n", encoding="utf-8",
            )
            log = raiz / ".maestri" / "canais.log"

            def enviar_tudo(exe, prompts, timeout, *, relatorios, **kwargs):
                if "Revisor" in prompts:
                    registros = [json.loads(linha) for linha in log.read_text(encoding="utf-8").splitlines()]
                    self.assertEqual([(r["id"], r["de"], r["para"], r["status"]) for r in registros], [
                        ("CAN-1", "Revisor", "Autor", "criada"),
                        ("CAN-1", "Revisor", "Fonte", "existente"),
                    ])
                    self.assertTrue(all(r["hora"].endswith("+00:00") for r in registros))
                    conversas = raiz / ".maestri" / "conversas"
                    conversas.mkdir()
                    (conversas / "CAN-1.md").write_text(
                        "".join(f"## PERGUNTA {n} | Revisor -> Autor | 10:00\n" for n in range(1, 4)),
                        encoding="utf-8",
                    )
                for arq, _ in relatorios.values():
                    arq.write_text("STATUS: pronto", encoding="utf-8")
                return {agente: (None, None) for agente in prompts}

            retornos = [
                subprocess.CompletedProcess([], 0, 'Connected "Revisor" ↔ "Autor".\n'.encode(), b""),
                subprocess.CompletedProcess([], 0, b'"Revisor" and "Fonte" are already connected.\n', b""),
            ]
            codigo, saida, cli, enviar = self.rodar_batch(raiz, retornos=retornos, enviar_tudo=enviar_tudo)
            self.assertEqual(codigo, 1)  # O relatório registrou três perguntas para um teto de duas.
            self.assertEqual([chamada.args[0] for chamada in cli.call_args_list], [
                ["maestri", "connect", "Revisor", "Autor"], ["maestri", "connect", "Revisor", "Fonte"],
            ])
            self.assertIn("conexões criadas (permanecem no canvas; remova manualmente se quiser): Revisor ↔ Autor\n", saida)
            self.assertIn("CANAL estourou teto", saida)
            self.assertCountEqual([list(c.args[1]) for c in enviar.call_args_list], [["Revisor"], ["Outro"]])

    def test_batch_bloqueia_secao_quando_connect_falha_e_lista_ligacao_parcial(self):
        casos = [
            (subprocess.CompletedProcess([], 1, b"", b"rejected"), "exit 1, 'rejected'"),
            (subprocess.CompletedProcess([], 0, b"unexpected", b""), "saída inesperada 'unexpected'"),
            (subprocess.TimeoutExpired("maestri", 10), "timed out"),
        ]
        for falha, motivo in casos:
            with self.subTest(motivo=motivo), tempfile.TemporaryDirectory() as pasta:
                raiz = Path(pasta)
                (raiz / "teste.md").write_text(
                    "## Plano\nPedido: teste falha connect\n"
                    "Tarefas: CAN-1 (autoria, Revisor, GPT), CAN-1-R (revisão, Autor, Gemini)\n"
                    "Conjunto: teste de falha\n"
                    "### Revisor | CAN-1\nTamanho: P\nPronto quando: teste concluido.\nRoteamento: Sol low\nCanais: Autor (contrato), Fonte (interface)\n",
                    encoding="utf-8",
                )
                criado = subprocess.CompletedProcess([], 0, 'Connected "Revisor" ↔ "Autor".'.encode(), b"")
                codigo, saida, cli, enviar = self.rodar_batch(raiz, retornos=[criado, falha])
                self.assertEqual(codigo, 1)
                self.assertIn("Revisor (CAN-1): NÃO ENVIADO", saida)
                self.assertIn(motivo, saida)
                self.assertIn("conexões criadas (permanecem no canvas; remova manualmente se quiser): Revisor ↔ Autor", saida)
                self.assertEqual(cli.call_count, 2)
                enviar.assert_not_called()

    def test_alerta_durante_envio_bloqueado_e_fim_depois_do_resumo(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            nomes = ("Revisor", "Outro", "Autor", "Fonte")
            (raiz / "teste.md").write_text(
                "## Plano\nPedido: teste vigia\n"
                "Tarefas: ID0 (autoria, Revisor, GPT), ID1 (autoria, Outro, GPT), ID2 (autoria, Autor, GPT), ID3 (autoria, Fonte, GPT)\n"
                "Conjunto: teste de vigia\n"
                + "".join(f"### {agente} | ID{i}\nTamanho: P\nPronto quando: teste concluido.\nTamanho: P\nRoteamento: Sol low\nExecute.\n"
                          for i, agente in enumerate(nomes)),
                encoding="utf-8",
            )
            log = raiz / ".maestri" / "alertas.log"
            primeira_sondagem = batch.vigiar_envio

            def vigiar(exe, relatorios, desde, ferramentas, maestro, canais, alertas, terminou, **kwargs):
                sondou = threading.Event()

                class PrimeiraSondagem:
                    is_set = terminou.is_set

                    def wait(self, segundos):
                        if not sondou.is_set():
                            sondou.set()
                            return False
                        return terminou.wait(segundos)

                primeira_sondagem(exe, relatorios, desde, ferramentas, maestro, canais, alertas, PrimeiraSondagem(),
                                   **kwargs)

            observar = batch.Alertas.gravar
            alerta_gravado = threading.Event()

            def gravar(alertas, tipo, terminal, ident, detalhe):
                if tipo == "FIM":
                    self.assertIn("Distribuição do lote:", sys.stdout.getvalue())
                observar(alertas, tipo, terminal, ident, detalhe)
                if tipo == "PERMISSAO_PENDENTE":
                    alerta_gravado.set()

            def enviar_tudo(exe, prompts, timeout, *, relatorios, **kwargs):
                if "Revisor" in prompts:
                    self.assertTrue(alerta_gravado.wait(2))
                    self.assertIn("teste PERMISSAO_PENDENTE Revisor ID0:", log.read_text(encoding="utf-8"))
                for agente, status in zip(nomes, ("pronto", "parcial", "bloqueado")):
                    if agente in relatorios:
                        relatorios[agente][0].write_text(f"STATUS: {status}", encoding="utf-8")
                return {agente: (None, None) for agente in prompts}

            def tela(exe, agente):
                return "Permission required\n1. Allow once\n2. Deny" if agente == "Revisor" else ""

            with (patch.object(batch, "vigiar_envio", side_effect=vigiar),
                  patch.object(batch.Alertas, "gravar", gravar)):
                codigo, _, cli, _ = self.rodar_batch(raiz, enviar_tudo=enviar_tudo, sondar_tela=tela)
            self.assertEqual(codigo, 1)
            cli.assert_not_called()
            self.assertEqual(log.read_text(encoding="utf-8").splitlines()[-1][9:].split(" | tentativa ")[0],
                             "teste FIM - -: pronto 1 | parcial 1 | bloqueado 1 | sem relatório 1")
