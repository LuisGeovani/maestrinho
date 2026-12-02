import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch
import destravar
from destravar import assinatura_banner, classificar_comando, pedido_permissao, prompt_ocioso


BANNER_CODEX = "╭─ >_ OpenAI Codex (v0.172.0) ─╮\n│ model: sol                  │\n╰─────────────────────────────╯\n› Ask Codex"


def menu_agy(comando, titulo="Run this command outside the sandbox?"):
    return f"{titulo}\nCommand: {comando}\n❯ 1. Allow once\n  2. Always allow\n  3. Deny"


class TestConfiancaDePasta(unittest.TestCase):
    def esperar(self, *telas):
        with (patch.object(batch, "tela", side_effect=telas),
              patch.object(batch.time, "sleep"),
              patch.object(batch.subprocess, "run") as raw,
              redirect_stdout(io.StringIO())):
            motivo = batch.esperar_pronto("maestri", "Seixo")
        return motivo, raw

    def test_citacao_no_historico_nao_impede_prompt_ocioso(self):
        tela = (
            'references/setup.md:102:- Primeira vez numa pasta de papel: "Trust this folder?" '
            '(aprove com --raw "\\r"…)\n'
            "Mais uma linha da busca.\n\n› Ask Codex\n"
        )
        motivo, raw = self.esperar(tela, tela)
        self.assertIsNone(motivo)
        raw.assert_not_called()

    def test_dialogo_no_fim_da_tela_bloqueia_pasta_externa(self):
        tela = (
            "Folder access\n"
            "  C:\\projeto\n\n"
            "  Trust this folder? Codex can read, edit, and run files here.\n\n"
            "› 1. Trust and continue\n"
            "  2. Quit\n\n"
            "  enter continue · esc quit\n"
        )
        motivo, raw = self.esperar(tela)
        self.assertIn("pedido de confiança de pasta fora de .maestri/roles", motivo)
        raw.assert_not_called()

    def test_dialogo_antigo_com_opcoes_nao_e_ativo_com_prompt_abaixo(self):
        tela = (
            "  Do you trust the contents of this directory?\n"
            "› 1. Yes, continue\n"
            "  2. No, quit\n"
            "  Press enter to continue\n\n"
            "› Ask Codex\n"
        )
        motivo, raw = self.esperar(tela, tela)
        self.assertIsNone(motivo)
        raw.assert_not_called()

    def test_so_aprova_se_a_pasta_de_papel_estiver_no_dialogo_ativo(self):
        pasta = r"C:\projeto\.maestri\roles\18e898a0-4995-43ac-b407-b60b34e2ef18"
        opcoes = "Trust this folder?\n› 1. Yes, trust\n  2. No, quit\n"
        caminho_quebrado = pasta.replace("roles\\", "roles\\\n").replace("4995-", "4995-\n")
        tela = f"Folder access\n{caminho_quebrado}\n\n{opcoes}"
        motivo, raw = self.esperar(tela, "› Ask Codex", "› Ask Codex")
        self.assertIsNone(motivo)
        self.assertEqual(raw.call_args.args[0], ["maestri", "ask", "Seixo", "--raw", r"\r"])

        tela = f"Resultado anterior: {pasta}\nFolder access\nC:\\externa\n\n{opcoes}"
        motivo, raw = self.esperar(tela, tela, tela)
        self.assertIn("pedido de confiança", motivo)
        raw.assert_not_called()

        tela = f"Folder access\n{pasta}\n\nTrust this folder?\n  1. Trust and continue\n› 2. Quit"
        motivo, raw = self.esperar(tela)
        self.assertIn("pedido de confiança", motivo)
        raw.assert_not_called()

    def test_dialogo_de_tres_opcoes_aprova_com_cursor_no_primeiro_sim(self):
        tela = self.dialogo_de_tres_opcoes(1)
        motivo, raw = self.esperar(tela, "› Ask Codex", "› Ask Codex")
        self.assertIsNone(motivo)
        self.assertEqual(raw.call_args.args[0], ["maestri", "ask", "Seixo", "--raw", r"\r"])

    def test_dialogo_de_tres_opcoes_retem_com_cursor_negativo_ou_ambiguo(self):
        for cursor, segunda in ((3, "Yes, for this session"), (2, "More information"), (0, "Yes, for this session")):
            with self.subTest(cursor=cursor, segunda=segunda):
                motivo, raw = self.esperar(self.dialogo_de_tres_opcoes(cursor, segunda))
                self.assertIn("pedido de confiança", motivo)
                raw.assert_not_called()

    def test_confianca_global_ou_permanente_requer_conferencia_manual(self):
        for opcao in (
            "Yes, trust any folder",
            "Yes, trust all folders",
            "Yes, trust all workspaces",
            "Yes, always trust",
            "Yes, don't ask again",
            "Yes, don’t ask again",
            "Sim, confiar em todas as pastas",
            "Sim, confiar sempre",
            "Sim, não perguntar de novo",
            "Sim, nunca perguntar",
        ):
            with self.subTest(opcao=opcao):
                motivo, raw = self.esperar(self.dialogo_de_tres_opcoes(2, opcao))
                self.assertIn("conferência manual", motivo)
                self.assertIn('maestri check "Seixo"', motivo)
                raw.assert_not_called()

    def test_confianca_desta_pasta_ou_sessao_aprova_pasta_de_papel(self):
        for cursor in (1, 2):
            with self.subTest(cursor=cursor):
                tela = self.dialogo_de_tres_opcoes(cursor)
                motivo, raw = self.esperar(tela, "› Ask Codex", "› Ask Codex")
                self.assertIsNone(motivo)
                raw.assert_called_once()
                self.assertEqual(raw.call_args.args[0], ["maestri", "ask", "Seixo", "--raw", r"\r"])

    def dialogo_de_tres_opcoes(self, cursor, segunda="Yes, for this session"):
        pasta = r"C:\projeto\.maestri\roles\18e898a0-4995-43ac-b407-b60b34e2ef18"
        opcoes = ("Yes, trust this folder", segunda, "No, exit")
        menu = "\n".join(f"{'›' if i == cursor else ' '} {i}. {opcao}" for i, opcao in enumerate(opcoes, 1))
        return f"Folder access\n{pasta}\n\nTrust this folder?\n{menu}\nPress enter to continue"

class TestDestravar(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        self.relatorio = self.raiz / "TESTE.md"
        self.log = self.raiz / "permissoes.log"
        self.alertas = self.raiz / "alertas.log"

    def monitorar(self, telas, cli="agy", falha=None, *, banner_anterior=None, falha_reenvio=None,
                  canais=None, ocioso_min=2, parado_min=10):
        relogio = [0]

        def avancar(segundos):
            relogio[0] += segundos

        saida = io.StringIO()
        with (patch.object(batch.time, "time", side_effect=lambda: relogio[0]),
              patch.object(batch.time, "monotonic", side_effect=lambda: relogio[0]),
              patch.object(batch.time, "sleep", side_effect=avancar),
              patch.object(batch, "tela", side_effect=telas),
              patch.object(batch.subprocess, "run", return_value=subprocess.CompletedProcess([], 0),
                           side_effect=falha) as raw,
              patch.object(batch, "enviar_um", return_value=(None, None), side_effect=falha_reenvio) as reenviar,
              redirect_stdout(saida)):
            sem_relatorio = batch.esperar_terminar(
                "maestri", {"Sol": (self.relatorio, None)}, 0, len(telas) / 2,
                prompts={"Sol": "Despacho TESTE\nGrave o relatório."}, ferramentas={"Sol": cli}, log=self.log,
                banners_anteriores={"Sol": banner_anterior},
                maestro="Maestro", canais=canais,
                alertas=batch.Alertas(self.alertas, "VIG-TESTE", ocioso_min, parado_min),
            )
        self.assertEqual(sem_relatorio, {"Sol"})
        return saida.getvalue(), raw, reenviar

    def ler_log(self):
        return [json.loads(linha) for linha in self.log.read_text(encoding="utf-8").splitlines()]

    def ler_alertas(self):
        return [linha[9:] for linha in self.alertas.read_text(encoding="utf-8").splitlines()]

    def test_agy_aprova_git_status_na_raiz_e_nega_push_uma_vez_por_pedido(self):
        status = "git -C ../../.. status --short"
        push = "git push"
        telas = [menu_agy(status), "", menu_agy(status, "Allow this command?"), menu_agy(push), menu_agy(push)]
        saida, raw, reenviar = self.monitorar(telas, "antigravity")
        self.assertEqual([chamada.args[0] for chamada in raw.call_args_list], [
            ["maestri", "ask", "Sol", "--raw", "1"],
            ["maestri", "ask", "Sol", "--raw", "3"],
        ])
        self.assertIn(f"PERMISSAO aprovado: Sol: {status}", saida)
        self.assertIn(f"PERMISSAO negado: Sol: {push}", saida)
        registros = self.ler_log()
        self.assertEqual([(r["terminal"], r["comando"], r["decisao"]) for r in registros],
                         [("Sol", status, "aprovado"), ("Sol", push, "negado")])
        self.assertTrue(all(r["hora"].endswith("+00:00") for r in registros))
        self.assertFalse(self.alertas.exists())
        reenviar.assert_not_called()

    def test_alerta_permissao_deduplica_menu_e_repete_a_cada_cinco_minutos(self):
        tela = menu_agy("curl http://x")
        novo_menu = tela.replace("3. Deny", "3. Cancel")
        telas = [tela] * 21 + [novo_menu, novo_menu, "tela sem menu", novo_menu]
        _, raw, _ = self.monitorar(telas)
        raw.assert_not_called()
        prefixo = "VIG-TESTE PERMISSAO_PENDENTE Sol TESTE: curl http://x"
        self.assertEqual(self.ler_alertas(), [
            prefixo, prefixo + " (ainda pendente há 5 min)",
            prefixo + " (ainda pendente há 10 min)", prefixo, prefixo,
        ])

    def test_alerta_menu_de_ferramenta_desconhecida_sem_comando(self):
        self.monitorar(["Permission required\n1. Allow once\n2. Deny"], cli=None)
        self.assertEqual(self.ler_alertas(), [
            "VIG-TESTE PERMISSAO_PENDENTE Sol TESTE: menu sem comando legível",
        ])

    def test_alertas_de_tela_estavel_com_prompt_ocioso_e_parado(self):
        tela = BANNER_CODEX + "\ngpt-6.2-sol medium · 94% context left"
        self.monitorar([tela] * 22, cli="codex", banner_anterior=assinatura_banner(tela, "codex"))
        self.assertEqual(self.ler_alertas(), [
            "VIG-TESTE OCIOSO_SEM_RELATORIO Sol TESTE: prompt pronto há 2 min",
            "VIG-TESTE PARADO Sol TESTE: tela idêntica há 10 min",
        ])

    def test_prompt_ocioso_ignora_moldura_e_status_mas_procura_atividade_na_cauda(self):
        # O banner de Codex vem da suíte, a tela ociosa do Claude é do Maestro
        # e o spinner e rodapé do OpenCode vêm de CAN-T2. Os demais trechos são simulados.
        telas_ociosas = {
            "Antigravity": "╭────────────────╮\n│ > Ask anything │\n╰────────────────╯\nshift+tab",
            "Claude Code": (
                "✻ Worked for 38s · done 3:02 PM · 1 shell still running\n"
                "────────────────────────────────────────────────────────── comunicacao-direta-entre-agentes ─\n"
                "❯ \n─────────────────────────────────────────────────────────────────────────────────────────────\n"
                "  ⏵⏵ auto mode on · 1 shell · ↓ to manage"
            ),
            "Codex": BANNER_CODEX + "\ngpt-6.2-sol medium · 94% context left",
            "OpenCode": "┃ >\n┃ Build · DeepSeek V4.1 Flash Free OpenCode",
        }
        sinais = {
            "Antigravity": "Thinking…\n",
            "Claude Code": "✻ Fermenting…\n",
            "Codex": "• Working (esc to interrupt)\n",
            "OpenCode": "⠦ 1 thought\n",
        }
        for cli, tela in telas_ociosas.items():
            with self.subTest(cli=cli):
                self.assertTrue(prompt_ocioso(tela))
                self.assertFalse(prompt_ocioso(sinais[cli] + tela))
                self.assertFalse(prompt_ocioso(tela + "\nesc to interrupt"))
        self.assertFalse(prompt_ocioso("› Ask Codex\n› comando ainda no compositor\nmodelo · idle"))
        self.assertFalse(prompt_ocioso("┃ Build · DeepSeek V4.1 Flash Free OpenCode"))

    def test_tela_ativa_estavel_so_alerta_parado_com_limiar_alterado(self):
        self.monitorar(["• Working (esc to interrupt)"] * 6, cli="codex", parado_min=1)
        self.assertEqual(self.ler_alertas(), ["VIG-TESTE PARADO Sol TESTE: tela idêntica há 1 min"])

    def test_tela_mudando_reinicia_a_contagem_de_ociosidade(self):
        self.monitorar(["A\n› Ask Codex", "B\n› Ask Codex", "B\n› Ask Codex"], ocioso_min=1)
        self.assertFalse(self.alertas.exists())

    def test_comando_fora_das_listas_e_menu_desconhecido_ficam_pendentes(self):
        comandos = ["curl http://x", "git status"]
        desconhecido = menu_agy(comandos[1], titulo="Approval required for a shell action")
        mcp = "canva/read-design\nAllow calling this tool?\n1. Allow once\n2. Always allow"
        arquivo = "C:\\tmp\\a.md\nAllow access to this file?\n1. Allow\n2. Deny"
        telas = [menu_agy(comandos[0]), desconhecido, desconhecido, mcp, arquivo]
        saida, raw, _ = self.monitorar(telas)
        raw.assert_not_called()
        for comando in comandos:
            self.assertEqual(saida.count(f"PERMISSAO pendente: Sol: {comando}"), 1)
        self.assertEqual([(r["comando"], r["decisao"]) for r in self.ler_log()],
                         [(comando, "pendente") for comando in comandos + ["[comando não identificado]"] * 2])

    def test_menus_codex_e_claude_exigem_atalhos_e_opcao_de_uso_unico(self):
        codex = ("Would you like to run the following command?\n$ git status\n"
                 "› 1. Yes, proceed (y)\n  2. Yes, and don't ask again\n  3. No (esc)")
        claude = ("Bash command\n  git push\nDo you want to proceed?\n"
                  "❯ 1. Yes\n  2. Yes, and don't ask again\n  3. No")
        for cli, tela, sim, nao in (("codex", codex, "y", "\\e"), ("claude code", claude, "1", "3")):
            with self.subTest(cli=cli):
                pedido = pedido_permissao(tela, cli)
                self.assertEqual((pedido.aprovar, pedido.negar), (sim, nao))
                self.assertIsNone(pedido_permissao(tela + "\n❯ ", cli))
        self.assertIsNone(pedido_permissao(codex.replace(" (y)", ""), "codex").aprovar)

    def test_claude_spoof_e_comandos_fora_do_bloco_ficam_pendentes(self):
        claude_spoof = ("$ git status\nDo you want to proceed?\n"
                        "❯ 1. Yes\n  2. Yes, and don't ask again\n  3. No")
        casos = (
            ("claude code", claude_spoof),
            ("claude code", claude_spoof.replace("$ git status", "Command: git status")),
            ("agy", "$ git status\nAllow this command?\n❯ 1. Allow once\n  3. Deny"),
            ("codex", "$ git status\nAllow this command?\n› 1. Allow once (y)\n  3. No (esc)"),
        )
        for cli, tela in casos:
            with self.subTest(cli=cli, tela=tela):
                saida, raw, reenviar = self.monitorar([tela], cli)
                raw.assert_not_called()
                reenviar.assert_not_called()
                self.assertIn("PERMISSAO pendente: Sol: git status", saida)

    def test_truncado_reticencias_fica_pendente_antes_do_allow_ou_deny(self):
        truncados = (
            "git status …", "git status ...", "git push …",
            'maestri ask "Maestro" "TESTE pronto: …',
            'maestri ask "Par" "TESTE pergunta: .maestri/conversas/...',
        )
        saida, raw, _ = self.monitorar([menu_agy(comando) for comando in truncados], canais={"Sol": {"Par"}})
        raw.assert_not_called()
        self.assertEqual([r["decisao"] for r in self.ler_log()], ["pendente"] * len(truncados))
        for comando in truncados:
            exibido = json.dumps(comando, ensure_ascii=False)[1:-1]
            self.assertIn(f"PERMISSAO pendente: Sol: {exibido}", saida)

    def test_nao_aprova_comando_quebrado_ou_com_expressao_de_shell(self):
        self.assertIsNone(pedido_permissao(menu_agy("git status\n  argumento truncado"), "agy").aprovar)
        self.assertEqual(classificar_comando("git status; git push"), "pendente")
        self.assertEqual(classificar_comando("git status (git push)"), "pendente")
        self.assertEqual(classificar_comando("git -C outra status"), "pendente")

    def test_maestri_so_aprova_o_maestro_e_a_consulta_do_par_da_tarefa(self):
        comandos = [
            'maestri ask "Maestro" "TESTE pronto: .maestri/relatorios/TESTE.md"',
            'maestri ask "Par" "TESTE pergunta: .maestri/conversas/TESTE.md"',
            'maestri ask "Outro" "TESTE pergunta: .maestri/conversas/TESTE.md"',
            'maestri ask "Par" "OUTRA pergunta: .maestri/conversas/OUTRA.md"',
            'maestri ask "Par" "TESTE respondido"',
            'maestri ask "Par" --raw "y"',
            'maestri ask --batch "{}"',
            'maestri connect "Sol" "Par"',
            'maestri recruit "Par"',
            'maestri band add "Banda" "Par"',
            '& "C:\\bin\\maestri.exe" disconnect "Sol" "Par"',
            'maestri ask "Maestro" "ok"; git push',
        ]
        _, raw, _ = self.monitorar([menu_agy(c) for c in comandos], canais={"Sol": {"Par"}})
        decisoes = ["aprovado"] * 2 + ["negado"] * (len(comandos) - 2)
        self.assertEqual([(r["comando"], r["decisao"]) for r in self.ler_log()],
                         list(zip(comandos, decisoes)))
        self.assertEqual([chamada.args[0][-1] for chamada in raw.call_args_list],
                         ["1"] * 2 + ["3"] * (len(comandos) - 2))
        self.assertEqual(classificar_comando(comandos[1], maestro="Maestro", tarefa="TESTE"), "negado")

    def test_falha_ao_enviar_tecla_fica_pendente_sem_repetir(self):
        tela = menu_agy("git status")
        falha = subprocess.TimeoutExpired("maestri", 5)
        saida, raw, _ = self.monitorar([tela, tela], falha=falha)
        raw.assert_called_once()
        self.assertIn("PERMISSAO pendente: Sol: git status", saida)
        self.assertEqual(self.ler_log()[0]["motivo"], "envio da tecla não confirmado")

    def test_reinicio_reenvia_prompt_uma_vez_e_segundo_banner_so_avisa(self):
        banner = BANNER_CODEX
        antigo = banner.replace("0.172.0", "0.171.0")
        # A tela ativa com o ID não indica reinício, mesmo se ainda mostrar o banner.
        telas = [antigo + "\nTESTE em andamento", banner, banner, "Executando TESTE", banner]
        saida, raw, reenviar = self.monitorar(telas, "codex", banner_anterior=assinatura_banner(antigo, "codex"))
        raw.assert_not_called()
        reenviar.assert_called_once()
        exe, agente, prompt = reenviar.call_args.args
        self.assertEqual((exe, agente), ("maestri", "Sol"))
        aviso, original = prompt.split("\n\n", 1)
        self.assertIn("seu terminal reiniciou", aviso)
        self.assertEqual(original, "Despacho TESTE\nGrave o relatório.")
        self.assertIn("REINICIADO: Sol: reenviando o despacho uma vez", saida)
        self.assertIn("REINICIADO: Sol: novo banner; sem reenvio automático adicional", saida)
        self.assertEqual(self.ler_alertas(), [
            "VIG-TESTE REINICIADO Sol TESTE: reenviando o despacho uma vez",
            "VIG-TESTE REINICIADO Sol TESTE: novo banner; sem reenvio automático adicional",
        ])

    def test_banner_colapsado_atividade_e_banner_anterior_nao_disparam_reenvio(self):
        banner_colapsado = BANNER_CODEX.replace("› Ask Codex", "› [Pasted text +42 lines]\n› Ask Codex")
        atividade = BANNER_CODEX.replace("› Ask Codex", "• Working (esc to interrupt)\n› Ask Codex")
        for telas, anterior in (
            ([banner_colapsado, BANNER_CODEX], None),
            ([atividade], None),
            ([BANNER_CODEX], assinatura_banner(BANNER_CODEX, "codex")),
        ):
            with self.subTest(telas=telas):
                saida, raw, reenviar = self.monitorar(telas, "codex", banner_anterior=anterior)
                raw.assert_not_called()
                reenviar.assert_not_called()
                self.assertNotIn("REINICIADO", saida)

    def test_excecoes_inesperadas_ficam_pendentes_e_nao_repetem_automacao(self):
        menu = menu_agy("git status")
        casos = (
            ("pedido_permissao", menu, "agy", "permissão"),
            ("tratar_permissao", menu, "agy", "permissão"),
            ("banner_abertura", BANNER_CODEX, "codex", "reinício"),
        )
        for funcao, tela, cli, etapa in casos:
            with self.subTest(funcao=funcao), patch.object(batch, funcao, side_effect=RuntimeError("forçada")) as falha:
                saida, raw, reenviar = self.monitorar([tela, tela], cli)
                falha.assert_called_once()
                raw.assert_not_called()
                reenviar.assert_not_called()
                self.assertIn(f"ERRO destravador: Sol: {etapa}", saida)
                if etapa == "permissão":
                    self.assertIn("PERMISSAO pendente: Sol:", saida)
                registro = self.ler_log()[-1]
                self.assertEqual((registro["decisao"], registro["etapa"]), ("pendente", etapa))

        telas = [BANNER_CODEX, "tela sem banner", BANNER_CODEX]
        saida, raw, reenviar = self.monitorar(telas, "codex", falha_reenvio=RuntimeError("forçada"))
        raw.assert_not_called()
        reenviar.assert_called_once()
        self.assertIn("ERRO destravador: Sol: reenvio", saida)
        self.assertEqual(self.ler_log()[-1]["etapa"], "reenvio")
        self.assertIn("VIG-TESTE ERRO Sol TESTE: reenvio: RuntimeError: forçada", self.ler_alertas())

    def test_excecao_em_um_terminal_nao_interrompe_o_outro(self):
        outro = self.raiz / "OUTRO.md"

        def tela_por_destino(exe, agente, timeout):
            if agente == "Sol":
                return "tela que força o erro"
            outro.write_text("STATUS: pronto", encoding="utf-8")
            return "Outro gravou o relatório"

        saida = io.StringIO()
        with (patch.object(batch, "tela", side_effect=tela_por_destino),
              patch.object(batch, "pedido_permissao", side_effect=RuntimeError("forçada")),
              patch.object(batch.subprocess, "run") as raw,
              patch.object(batch.time, "time", side_effect=[0, 0, 0, 60]),
              patch.object(batch.time, "sleep"),
              redirect_stdout(saida)):
            faltam = batch.esperar_terminar(
                "maestri", {"Sol": (self.relatorio, None), "Outro": (outro, None)}, 0, 1,
                prompts={}, ferramentas={}, log=self.log,
            )
        self.assertEqual(faltam, {"Sol"})
        self.assertEqual(self.ler_log()[0]["terminal"], "Sol")
        raw.assert_not_called()

    def test_relatorio_novo_tem_prioridade_sobre_banner(self):
        self.relatorio.write_text("STATUS: pronto", encoding="utf-8")
        with patch.object(batch, "tela") as tela:
            sem_relatorio = batch.esperar_terminar(
                "maestri", {"Sol": (self.relatorio, None)}, 0, 1,
                prompts={}, ferramentas={}, log=self.log,
            )
        self.assertEqual(sem_relatorio, set())
        tela.assert_not_called()

    def test_rodape_respeita_o_escopo_do_despacho(self):
        rodape = batch.RODAPE.format(arquivo=self.relatorio, id="TESTE", maestro="Maestro")
        self.assertNotIn("unica escrita permitida", rodape)
        self.assertIn("Write other files only as authorized by the dispatch.", rodape)

    def test_rodape_exige_fechamento_mesmo_em_falha(self):
        rodape = batch.RODAPE.format(arquivo=self.relatorio, id="TESTE", maestro="Maestro")
        self.assertIn("always required, including on failure", rodape)
        passos = [linha for linha in rodape.splitlines() if linha[:2] in ("1.", "2.", "3.")]
        self.assertEqual([passo[:2] for passo in passos], ["1.", "2.", "3."])
        tentar, relatar, avisar = passos
        self.assertIn("try once with a different technique, then continue", tentar)
        self.assertIn("STATUS: pronto, parcial or bloqueado", relatar)
        self.assertIn("verbatim error output", relatar)
        self.assertIn("You must file the report even if evidence is missing.", relatar)
        self.assertIn("before your final response", avisar)
        self.assertIn("Write the report prose in English; keep the labels above exactly as written.", rodape)
        self.assertIn("STATUS: pronto, parcial ou bloqueado", rodape)
        self.assertIn("VEREDITO: aprovado, aprovado com ajustes or reprovado", rodape)
        self.assertTrue(rodape.rstrip().splitlines()[-1].strip().startswith("O aviso e curto de proposito:"))
        self.assertIn('maestri ask "Maestro" "TESTE pronto: .maestri/relatorios/TESTE.md"', rodape)
        self.assertTrue(batch.texto_nao_enviado(rodape))


    def test_batch_principal_de_outro_arquivo_e_negado_e_registrado(self):
        comando = "python skills/maestro-equipe/scripts/maestri_batch.py .maestri/despachos/CAN-R2.md"
        saida, raw, reenviar = self.monitorar([menu_agy(comando), menu_agy(comando)])
        self.assertEqual([chamada.args[0] for chamada in raw.call_args_list], [
            ["maestri", "ask", "Sol", "--raw", "3"],
        ])
        reenviar.assert_not_called()
        self.assertIn(f"PERMISSAO negado: Sol: {comando}", saida)
        registro = self.ler_log()[-1]
        self.assertEqual(registro["decisao"], "negado")
        self.assertIn(comando, json.dumps(registro, ensure_ascii=False))


class TestLiderDeFrente(unittest.TestCase):
    """L3: só o Líder registrado com o próprio ID dispara a sub-rodada."""

    SUB = ".maestri/despachos/{}-sub.md"
    SCRIPT = "skills/maestro-equipe/scripts/maestri_batch.py"

    def classificar(self, comando, terminal, autorizar=True):
        def validar(agente, ident, script):
            return (agente, ident) == ("Sol", "R1")

        return classificar_comando(comando, maestro="Maestro", terminal=terminal,
                                   autorizar_sub=validar if autorizar else None)

    def comando(self, ident, script=None, aspas=False):
        script = script or self.SCRIPT
        caminho = f'"{script}"' if aspas else script
        return f"python {caminho} {self.SUB.format(ident)}"

    def test_lider_com_entrada_e_arquivo_proprio_e_aprovado(self):
        for comando in (self.comando("R1"), self.comando("R1", aspas=True),
                        self.comando("R1", r"C:\proj\skills\maestro-equipe\scripts\maestri_batch.py", aspas=True)):
            with self.subTest(comando=comando):
                self.assertEqual(self.classificar(comando, "Sol"), "aprovado")

    def test_mesmo_lider_com_outro_arquivo_e_negado(self):
        for ident in ("R2", "R1-T2", "R1-sub"):
            with self.subTest(ident=ident):
                self.assertEqual(self.classificar(self.comando(ident), "Sol"), "negado")

    def test_terminal_sem_entrada_e_negado(self):
        self.assertEqual(self.classificar(self.comando("R1"), "Musgo"), "negado")
        self.assertEqual(self.classificar(self.comando("R1"), None), "negado")

    def test_sem_autorizador_do_maestro_e_negado(self):
        self.assertEqual(self.classificar(self.comando("R1"), "Sol", autorizar=False), "negado")

    def test_comando_encadeado_ou_outro_script_nao_usa_a_regra_do_lider(self):
        for comando in (self.comando("R1") + "; git status", self.comando("R1") + " && git status"):
            with self.subTest(comando=comando):
                self.assertEqual(self.classificar(comando, "Sol"), "pendente")
        # Fora do molde do Líder, vale a allowlist comum.
        self.assertEqual(self.classificar(self.comando("R1").replace("maestri_batch.py", "vigiar.py"), "Sol"),
                         "aprovado")
        self.assertEqual(self.classificar(self.comando("R1", "tools/maestri_batch.py"), "Sol"), "negado")
        # O despacho principal do Maestro continua na allowlist, sem depender do Líder.
        comando_principal = f"python {self.SCRIPT} .maestri/despachos/R1.md"
        self.assertEqual(self.classificar(comando_principal, "Maestro"), "aprovado")
        self.assertEqual(self.classificar(comando_principal, "Sol"), "negado")

    def test_batch_principal_de_outro_arquivo_e_negado_e_registrado(self):
        comando = f"python {self.SCRIPT} .maestri/despachos/CAN-R2.md"
        self.assertEqual(self.classificar(comando, "Sol"), "negado")
