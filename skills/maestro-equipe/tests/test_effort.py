import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch


CODEX_MEDIUM = "›\n  GPT-6.2 Sol medium · 98% left"
CODEX_HIGH = "›\n  GPT-6.2 Sol high · 98% left"
CODEX_MODELO = "Select Model and Effort\n\n› 1. GPT-6.2 Sol (current)\n  2. GPT-6.2 Astra"
CODEX_SEM_RODAPE = "  ? for shortcuts"
CODEX_ATUALIZACAO_LUA = """
  Update available · 0.175.0 → 0.178.0
  Release notes: https://github.com/openai/codex/releases/latest

› 1. Update now (runs `npm install -g @openai/codex`)
  2. Skip
  3. Skip until next version

  enter continue · esc skip
"""
RODAPE_SEIXO = r"""⚠ Heads up, you have less than 50% of your 5h limit left. Run /status for a breakdown.

                                                            ⚠ 5h limit: 44% left · resets at 19:48 · /status

› Ask Codex to do anything

  GPT-6.1 Terra medium · ~\Documents\Desenvolvimento Web\maestrinho\.maestri\roles\18e898a0-4995-43ac-b407-
  b60b34e2ef18
  ← for agents · ? for shortcuts                                                   ⚠ 2 warnings · f2 to view
"""
CLAUDE_355_SEM_EFFORT = "❯\n⏵⏵ auto mode on (shift+tab to cycle)"
CLAUDE_355_MENU = """▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔▔
  Effort

                        Faster                             Smarter
                        ──────────▲───────────────────────────────      Ultracode  off
                        low     medium     high     xhigh      max      tab to toggle

                                      The default effort for this model


  ←/→ to adjust · s to use this session only · enter to save · esc to cancel
"""
AGY_TAREFA_RUNNING = """─────────────────────────────────────────────────────
>
  ● [11:47:31] cd "..."; python -m unittest ... running
─────────────────────────────────────────────────────
? for shortcuts   auto · Gemini Hydrogen · medium · 1 task(s) · /tasks
"""


def claude_355_menu(coluna):
    trilho = next(linha for linha in CLAUDE_355_MENU.splitlines() if "▲" in linha)
    base = trilho.replace("▲", "─")
    return CLAUDE_355_MENU.replace(trilho, base[:coluna] + "▲" + base[coluna + 1:])


AGY_CINZA_LOW = """  Antigravity CLI 1.5.20
  luisgeovanixl@gmail.com (Google AI Pro)
  Gemini 4 Hydrogen (Low)
  ~/Documents/Desenvolvimento Web/maestrinho/.maestri/roles/b1d7e238-28f1-44f6-baea-67b438d80ab5


 ┃ Gemini 4 Carbon now available!
 ┃ Both Carbon and Argon are now included as part of the entire Gemini entitlement, so you can use them for
 ┃ much longer.
 ┃ esc to dismiss
─────────────────────────────────────────────────────────────────────────────────────────────────────────────
> Auto mode: edits & safe commands auto-approved (shift+tab to cycle)
─────────────────────────────────────────────────────────────────────────────────────────────────────────────
? for shortcuts                                                                auto · Gemini 4 Hydrogen · low
"""
AGY_CINZA_MENU = """Switch Model

  Search:\x20\x20
          ────────────────────

  Gemini 4 Neon
  Gemini 4 Carbon
  Gemini 4 Argon
> Gemini 4 Hydrogen     (current)
  Orchestrator
  Gemini 3.8 Flash
  Claude Opus 5.5
  Claude Sonnet 5.5
  GPT-OSS 120B (Medium)

  Effort  ◂      ◉──────────○──────────○──────────○      ▸
                low      medium      high       xhigh\x20\x20\x20
            Faster responses, lighter reasoning — great for simpler tasks

Keyboard: ↑/↓ Navigate  ←/→ Effort  enter Select  esc Go Back

                                                                               auto · Gemini 4 Hydrogen · low
"""
AGY_CINZA_MENU_MEDIUM = """> /model
  ⎿  Exited /model command

─────────────────────────────────────────────────────────────────────────────────────────────────────────────
>
─────────────────────────────────────────────────────────────────────────────────────────────────────────────
""" + AGY_CINZA_MENU.replace(
    "◉──────────○", "●━━━━━━━━━━◉", 1,
).replace(
    "Faster responses, lighter reasoning — great for simpler tasks",
    "Balanced speed and reasoning quality for most tasks",
)
AGY_CINZA_APOS_ESC = AGY_CINZA_LOW.replace(
    "\n ┃ Gemini 4 Carbon", "\n> /model\n  ⎿  Exited /model command\n\n ┃ Gemini 4 Carbon",
)
AGY_162_OCIOSO = """  Antigravity CLI 1.6.2
  Gemini Hydrogen (Medium)

 ┃ Introducing Gemini Helium
 ┃ The next evolution of Gemini models for efficient, fast tasks.
 ┃ esc to dismiss
─────────────────────────────────────────────────────────────────────────────────────────────
> Auto mode: edits & safe commands auto-approved (shift+tab to cycle)
─────────────────────────────────────────────────────────────────────────────────────────────
? for shortcuts                                                                auto · Gemini Hydrogen · medium
"""
AGY_162_MENU = """Switch Model

  Search:\x20\x20
          ────────────────────

  Gemini Neon
  Gemini Carbon
  Gemini Helium
> Gemini Hydrogen   (current)
  Orchestrator
  Claude Opus 5.5
  Claude Sonnet 5.5

  Effort  ◂      ◉──────────○──────────○──────────○      ▸
                low      medium      high       xhigh\x20\x20\x20
            Faster responses, lighter reasoning — great for simpler tasks

Keyboard: ↑/↓ Navigate  ←/→ Effort  enter Select  esc Go Back

                                                                                 auto · Gemini Hydrogen · low
"""
CAPTURAS_REAIS = (
    ("Seixo caminho completo", "codex",
     r"  GPT-6.1 Terra medium · ~\Documents\Desenvolvimento Web\maestrinho\.maestri\roles\18e898a0-4995-43ac-b407-b60b34e2ef18",
     "medium"),
    ("Seixo caminho quebrado", "codex",
     r"  GPT-6.1 Terra medium · ~\Documents\Desenvolvimento Web\maestrinho\.maestri\roles\18e898a0-4995-43ac-b407-" "\n"
     r"b60b34e2ef18",
     "medium"),
    ("Seixo status extra", "codex",
     r"  GPT-6.1 Terra medium · ~\...\roles\18e898a0-... · Defina effort por tarefa",
     "medium"),
    ("Luna após /clear", "codex",
     r"  GPT-6-Luna high · ~\...",
     "high"),
    ("Sol sem atalhos", "codex",
     r"  GPT-6.2-Sol medium · ~\...",
     "medium"),
    ("Brasa banner", "claude",
     r"▝▜██████▀  Haiku 5.5 with medium effort · Claude Pro",
     "medium"),
    ("Brasa ocioso", "claude",
     r"  ⏵⏵ auto mode on (shift+tab to cycle)                                                   ◐ medium · /effort",
     "medium"),
    ("Brasa low", "claude",
     r"○ low · /effort",
     "low"),
    ("Brasa executando", "claude",
     r"  ⏵⏵ auto mode on (shift+tab to cycle) · esc to interrupt                                   ○ low · /effort",
     "low"),
)


def codex_nivel(cursor):
    linhas = ["Select Reasoning Level for GPT-6.2 Sol", ""]
    for numero, nivel in enumerate(("Low", "Medium (current)", "High", "Extra high", "More reasoning…"), 1):
        marca = "›" if numero == cursor else " "
        linhas.append(f"{marca} {numero}. {nivel}")
    return "\n".join(linhas + ["", "enter default · s session · esc back"])


class TerminalSimulado:
    def __init__(self, tela, passos=()):
        self.tela = tela
        self.passos = iter(passos)

    def executar(self, comando):
        if comando[1] == "check":
            return subprocess.CompletedProcess(comando, 0, self.tela.encode("utf-8"), b"")
        _, esperado, agente, modo, tecla = comando
        if (esperado, modo) != ("ask", "--raw"):
            raise AssertionError(comando)
        proxima, texto, codigo = next(self.passos)
        if tecla != proxima:
            raise AssertionError(f"{agente}: tecla esperada {proxima!r}, recebida {tecla!r}")
        self.tela = texto
        return subprocess.CompletedProcess(comando, codigo, b"", b"")


class TestEffort(unittest.TestCase):
    def test_codex_low_com_caminho_quebrado_e_titulo(self):
        rodape = (
            "› Ask Codex to do anything\n"
            r"  GPT-6.2-Sol low · ~\Documents\Desenvolvimento Web\maestrinho\.maestri\roles\18e898a0-4995-43ac-b407-"
            "\n  b60b34e2ef18 · MGP-T4 · audit\n  ? for shortcuts"
        )
        for tela in (rodape, rodape.replace("low · ~", "low ·\n  ~"),
                     rodape.replace("GPT-6.2-Sol low", "GPT-6.2-Sol\n  low")):
            with self.subTest(tela=tela):
                self.assertEqual(batch.effort_atual(tela, "codex"), "low")
                self.assertEqual(self.verificar("codex", "low", tela), (tela, "low"))
        self.assertIsNone(batch.effort_atual(rodape + "\n› Ask Codex\n  ? for shortcuts", "codex"))

    def test_codex_so_com_atalhos_confirma_effort_pelo_menu(self):
        self.assertIsNone(batch.effort_atual(CODEX_SEM_RODAPE, "codex"))
        final = "• Model changed to gpt-6.2-sol medium for this session only\n›\n  ? for shortcuts"
        self.assertEqual(self.verificar(
            "codex", "medium", CODEX_SEM_RODAPE,
            (r"/model\r", CODEX_MODELO, 0),
            (r"\r", codex_nivel(2), 0),
            ("s", final, 0),
        ), (final, "medium"))
        self.assertEqual(self.verificar(
            "codex", "medium", "› rascunho\n" + CODEX_SEM_RODAPE,
        ), (None, None))

    def test_codex_atualizacao_lua_pula_com_esc_antes_do_modelo(self):
        terminal = TerminalSimulado(CODEX_ATUALIZACAO_LUA, (
            (r"\e", CODEX_SEM_RODAPE, 0),
            (r"/model\r", CODEX_MODELO, 0),
            (r"\r", codex_nivel(2), 0),
            ("s", CODEX_MEDIUM, 0),
        ))
        saida = io.StringIO()
        with (patch.object(batch.subprocess, "run", side_effect=lambda args, **_: terminal.executar(args)),
              patch.object(batch.time, "sleep"), redirect_stdout(saida)):
            self.assertIsNone(batch.esperar_pronto("maestri", "Lua"))
            self.assertEqual(batch.garantir_effort("maestri", "Lua", None, "medium", inferir_codex=True),
                             (CODEX_MEDIUM, "medium"))
        self.assertIn("Codex update skipped for Lua (Esc)", saida.getvalue())
        self.assertIsNone(batch.effort_atual(CODEX_MEDIUM + CODEX_ATUALIZACAO_LUA, "codex"))

    def verificar(self, cli, alvo, inicial, *passos):
        terminal = TerminalSimulado(inicial, passos)
        with (patch.object(batch.subprocess, "run", side_effect=lambda args, **_: terminal.executar(args)) as exe,
              patch.object(batch.time, "sleep")):
            resultado = batch.garantir_effort("maestri", "Sol", cli, alvo)
        self.assertEqual([chamada.args[0][-1] for chamada in exe.call_args_list
                          if chamada.args[0][1] == "ask"], [passo[0] for passo in passos])
        return resultado

    def test_effort_igual_le_status_sem_enviar_tecla(self):
        casos = (
            ("codex", CODEX_MEDIUM),
            ("codex", "GPT-6.1 Terra medium"),
            ("claude code", "❯\n  ◐ medium · /effort"),
            ("claude", "│ Haiku 5.5 with medium effort │\n❯"),
            ("antigravity", "›\n  auto · Gemini 4 Hydrogen · medium"),
        )
        for cli, texto in casos:
            with self.subTest(cli=cli, texto=texto):
                self.assertEqual(self.verificar(cli, "medium", texto), (texto, "medium"))

    def test_capturas_reais_confirmam_o_effort_sem_enviar_teclas(self):
        for nome, cli, texto, effort in CAPTURAS_REAIS:
            with self.subTest(captura=nome):
                self.assertEqual(self.verificar(cli, effort, texto), (texto, effort))

    def test_antigravity_le_effort_com_tasks_e_nao_envia_teclas(self):
        for total in (1, 3):
            with self.subTest(total=total):
                tela = (
                    '● [15:14:52] maestri ask "Maestro" "INI-R1 pronto: ..." running\n'
                    f"auto · Gemini 4 Hydrogen · medium · {total} task(s) · /tasks"
                )
                self.assertEqual(batch.effort_atual(tela, "agy"), "medium")
                self.assertEqual(list(batch._modelos_rodape(tela)), ["Gemini 4 Hydrogen"])
                self.assertEqual(self.verificar("antigravity", "medium", tela), (tela, "medium"))

    def test_codex_le_rodape_com_avisos_no_prompt_atual(self):
        extras = "".join(f"  ⚠ aviso adicional {i}\n" for i in range(1, 5))
        for texto in (RODAPE_SEIXO, RODAPE_SEIXO + extras):
            with self.subTest(linhas=len(texto.splitlines())):
                self.assertEqual(batch.effort_atual(texto, "codex"), "medium")
                self.assertTrue(batch.prompt_ocioso(texto))
                self.assertEqual(self.verificar("codex", "medium", texto), (texto, "medium"))
        self.assertIsNone(batch.effort_atual(RODAPE_SEIXO + "› Ask Codex\n", "codex"))

    def test_rodape_do_claude_prevalece_e_banner_so_entra_na_leitura_inicial(self):
        banner, rodape = (
            "▝▜██████▀  Haiku 5.5 with medium effort · Claude Pro",
            "○ low · /effort",
        )
        self.assertEqual(batch.effort_atual(f"{banner}\n{rodape}", "claude", aceitar_banner=True), "low")
        self.assertIsNone(batch.effort_atual(banner, "claude"))
        self.assertIsNone(batch.effort_atual(f"Exemplo: {banner}", "claude", aceitar_banner=True))

    def test_codex_muda_nivel_com_s_e_rele_tela_entre_setas(self):
        inicial = "›\n  GPT-6.2 Sol low · 98% left"
        resultado = self.verificar(
            "codex", "xhigh", inicial,
            (r"/model\r", "› /model", 0),
            (r"\r", CODEX_MODELO, 0),
            (r"\r", codex_nivel(1), 0),
            ("\x1b[B", codex_nivel(2), 0),
            ("\x1b[B", codex_nivel(3), 0),
            ("\x1b[B", codex_nivel(4), 0),
            ("s", "›\n  GPT-6.2 Sol xhigh · 98% left", 0),
        )
        self.assertEqual(resultado, ("›\n  GPT-6.2 Sol xhigh · 98% left", "xhigh"))

    def test_codex_abre_niveis_avancados_pelo_numero_da_linha(self):
        texto = "›\n  GPT-6.2 Sol max"
        self.assertEqual(self.verificar(
            "codex", "max", CODEX_HIGH,
            (r"/model\r", CODEX_MODELO, 0),
            (r"\r", codex_nivel(4), 0),
            ("\x1b[B", codex_nivel(5), 0),
            ("5", "Advanced Reasoning\n  1. Max\n› 2. Ultra", 0),
            ("\x1b[A", "Advanced Reasoning\n› 1. Max\n  2. Ultra", 0),
            ("s", texto, 0),
        ), (texto, "max"))

    def test_codex_diante_de_menu_inesperado_nunca_envia_enter(self):
        self.assertEqual(self.verificar(
            "codex", "high", CODEX_MEDIUM,
            (r"/model\r", codex_nivel(3), 0),
        ), (None, "medium"))
        self.assertEqual(self.verificar(
            "codex", "high", CODEX_MEDIUM,
            (r"/model\r", CODEX_MODELO.replace("Sol (current)", "Sol"), 0),
        ), (None, "medium"))

    def test_claude_muda_effort_no_slider_so_para_a_sessao(self):
        dica = "s use this session only · enter save · esc cancel"
        inicial = "│ Haiku 5.5 with low effort │\n❯"
        final = "│ Haiku 5.5 with low effort │\n❯\n ◐ high · /effort"
        self.assertEqual(self.verificar(
            "claude", "high", inicial,
            (r"/effort\r", f"Effort\n──▲────────────────────\nlow     medium   high\n{dica}", 0),
            ("\x1b[C", f"Effort\n‹ medium ›\n{dica}", 0),
            ("\x1b[C", f"Effort\n‹ high\n{dica}", 0),
            ("s", final, 0),
        ), (final, "high"))

    def test_claude_confirma_effort_por_mensagem_nova_sem_rodape(self):
        menu = "Effort\n‹ medium ›\ns use this session only · enter save · esc cancel"
        baixo = menu.replace("medium", "low")
        final = "❯ /effort\nSet effort level to medium (this session only)\n❯"
        self.assertEqual(self.verificar(
            "claude", "medium", "❯", (r"/effort\r", baixo, 0), ("\x1b[C", menu, 0), ("s", final, 0),
        ), (final, "medium"))

    def test_claude_ignora_mensagens_que_nao_confirmam_a_troca(self):
        menu = "Effort\n‹ medium ›\ns use this session only · enter save · esc cancel"
        sessao = "Set effort level to medium (this session only)"
        for antes, aberto, final, esperado in (
            ("❯", f"{sessao}\n{menu}", f"{sessao}\n❯", None),
            (f"{sessao}\n❯", menu, f"{sessao}\n❯", None),
            (f"{sessao}\n❯", menu, f"  ⎿  {sessao}: Balanced approach\n     testing\n❯", None),
            ("❯", menu, "Set effort level to high (this session only)\n❯", None),
            ("❯", menu, "Set effort level to medium (saved as your default for new sessions)\n❯", None),
            ("❯", menu, f"{sessao}\n  ⎿  Set effort level to high (this session only): More effort\n❯", None),
            (
                f"{sessao}\n❯", f"{sessao}\n{menu}",
                f"{sessao}\n  ⎿  Set effort level to medium (saved as your default for new sessions): Balanced approach\n❯",
                None,
            ),
            ("❯", menu, f"{sessao}\n{menu}", None),
            ("❯", menu, f"{sessao}\n❯\n○ low · /effort", "low"),
        ):
            with self.subTest(antes=antes, aberto=aberto, final=final):
                fechamento = (("\x1b", "❯", 0),) if menu in final else ()
                self.assertEqual(self.verificar(
                    "claude", "medium", antes, (r"/effort\r", aberto.replace(menu, menu.replace("medium", "low")), 0),
                    ("\x1b[C", aberto, 0), ("s", final, 0), *fechamento,
                ), (None, esperado))

    def test_claude_confirma_repeticao_do_mesmo_nivel_sem_rodape(self):
        menu = "Effort\n‹ medium ›\ns use this session only · enter save · esc cancel"
        tela = (
            "                                                                     ~130k uncached · /clear to start fresh\n"
            "─────────────────────────────────────────\n"
            "❯ \n"
            "─────────────────────────────────────────\n"
            "⏵⏵ auto mode on (shift+tab to cycle)"
        )
        for resposta in (
            "Set effort level to medium (this session only)\n",
            "  ⎿  Set effort level to medium (this session only): Balanced approach with standard implementation and\n"
            "     testing\n",
        ):
            with self.subTest(resposta=resposta):
                confirmacao = "❯ /effort\n" + resposta
                inicial = confirmacao + tela
                final = confirmacao + confirmacao + tela
                self.assertEqual(self.verificar(
                    "claude", "medium", inicial, (r"/effort\r", confirmacao + menu.replace("medium", "low"), 0),
                    ("\x1b[C", confirmacao + menu, 0), ("s", final, 0),
                ), (final, "medium"))

    def test_claude_355_cinco_niveis_ja_corretos_saem_com_esc(self):
        for nivel, coluna in (("low", 25), ("medium", 34), ("high", 44), ("xhigh", 54), ("max", 64)):
            with self.subTest(nivel=nivel):
                self.assertEqual(self.verificar(
                    "claude", nivel, CLAUDE_355_SEM_EFFORT,
                    (r"/effort\r", claude_355_menu(coluna), 0), ("\x1b", CLAUDE_355_SEM_EFFORT, 0),
                ), (CLAUDE_355_SEM_EFFORT, nivel))

    def test_claude_355_ajusta_e_confirma_so_para_sessao(self):
        final = "❯ /effort\nSet effort level to high (this session only)\n" + CLAUDE_355_SEM_EFFORT
        self.assertEqual(self.verificar(
            "claude", "high", CLAUDE_355_SEM_EFFORT,
            (r"/effort\r", CLAUDE_355_MENU, 0), ("\x1b[C", claude_355_menu(44), 0), ("s", final, 0),
        ), (final, "high"))

    def test_claude_355_fecha_menu_nas_falhas(self):
        inicial = CLAUDE_355_SEM_EFFORT
        fechar = ("\x1b", inicial, 0)
        ilegivel = CLAUDE_355_MENU.replace("▲", "─")
        trocar = (r"/effort\r", CLAUDE_355_MENU, 0)
        mover = ("\x1b[C", claude_355_menu(44), 0)
        for passos in (
            ((r"/effort\r", ilegivel, 0), fechar),
            ((r"/effort\r", "", 0), fechar),
            ((r"/effort\r", CLAUDE_355_MENU, 1), fechar),
            (trocar, ("\x1b[C", CLAUDE_355_MENU, 1), fechar),
            (trocar, mover, ("s", claude_355_menu(44), 1), fechar),
            (trocar, mover, ("s", claude_355_menu(44), 0), fechar),
            (trocar, mover, ("s", "", 0), fechar),
        ):
            with self.subTest(teclas=[tecla for tecla, _, _ in passos]):
                self.assertEqual(self.verificar("claude", "high", inicial, *passos), (None, None))

    def test_alertas_agy_espera_tarefa_background_antes_de_indicar_ocioso(self):
        with tempfile.TemporaryDirectory() as pasta:
            alertas = batch.Alertas(Path(pasta) / "alertas.log", "R", 2, 10)
            # The old signal sees an empty prompt even with a background task.
            self.assertTrue(batch.prompt_ocioso(AGY_TAREFA_RUNNING))
            sem_tarefa = AGY_TAREFA_RUNNING.replace("1 task(s)", "0 task(s)")
            with (patch.object(batch.time, "monotonic", side_effect=[0, 121, 122, 243]),
                  patch.object(alertas, "gravar") as gravar):
                alertas.observar("Neblina", "T", AGY_TAREFA_RUNNING)
                alertas.observar("Neblina", "T", AGY_TAREFA_RUNNING)
                gravar.assert_not_called()
                alertas.observar("Neblina", "T", sem_tarefa)
                alertas.observar("Neblina", "T", sem_tarefa)
                gravar.assert_called_once_with("OCIOSO_SEM_RELATORIO", "Neblina", "T", "prompt pronto há 2 min")

    def test_agy_162_slider_usa_marcador_e_confirma_no_rodape(self):
        trilho_low = "◉──────────○──────────○──────────○"
        trilho_medium = "●━━━━━━━━━━◉──────────○──────────○"
        trilho_high = "●━━━━━━━━━━●━━━━━━━━━━◉──────────○"

        def menu(trilho, rodape):
            return AGY_162_MENU.replace(trilho_low, trilho).replace(" · low", f" · {rodape}")

        for anterior, pedido, teclas in (
            ("low", "medium", (("\x1b[C", trilho_medium),)),
            ("low", "high", (("\x1b[C", trilho_medium), ("\x1b[C", trilho_high))),
            ("high", "low", (("\x1b[D", trilho_medium), ("\x1b[D", trilho_low))),
        ):
            with self.subTest(anterior=anterior, pedido=pedido):
                inicial = AGY_162_OCIOSO.replace(" · medium", f" · {anterior}")
                final = AGY_162_OCIOSO.replace(" · medium", f" · {pedido}")
                inicio = trilho_low if anterior == "low" else trilho_high
                passos = [(r"/model\r", menu(inicio, anterior), 0)]
                passos.extend((tecla, menu(trilho, anterior), 0) for tecla, trilho in teclas)
                passos.append((r"\r", final, 0))
                self.assertEqual(self.verificar("agy", pedido, inicial, *passos), (final, pedido))

    def test_agy_162_banner_alvo_nao_substitui_rodape_antigo_apos_troca(self):
        inicial = AGY_162_OCIOSO.replace(" · medium", " · low")
        menu_medium = AGY_162_MENU.replace("◉──────────○", "●━━━━━━━━━━◉", 1)
        self.assertEqual(self.verificar(
            "agy", "medium", inicial, (r"/model\r", AGY_162_MENU, 0),
            ("\x1b[C", menu_medium, 0), (r"\r", inicial, 0),
        ), (None, "low"))

    def test_agy_162_effort_ja_confirmado_nao_envia_tecla(self):
        for tela in (AGY_162_OCIOSO, AGY_162_OCIOSO.replace("? for shortcuts", "")):
            self.assertEqual(self.verificar("antigravity", "medium", tela), (tela, "medium"))

    def test_agy_ignora_texto_identico_ao_rodape_na_conversa(self):
        for texto in ("Gemini Hydrogen · high", "auto · Gemini Hydrogen · high"):
            with self.subTest(texto=texto):
                conversa = f"{texto}\n>\n"
                self.assertIsNone(batch.effort_atual(conversa, "agy"))
                for rodape in ("? for shortcuts    auto · Gemini Hydrogen · low",
                               "Gemini 4 Hydrogen (Low) auto shift+tab"):
                    self.assertEqual(batch.effort_atual(conversa + rodape, "agy"), "low")

    def test_banner_agy_sem_rodape_informa_effort_sem_confirmar_envio(self):
        for nome in ("Gemini Hydrogen", "Gemini 4 Hydrogen"):
            tela = f"  Antigravity CLI 1.6.2\n  {nome} (Medium)\n>\n"
            with self.subTest(nome=nome):
                self.assertEqual(batch.effort_atual(tela, "agy", aceitar_banner=True), "medium")
                self.assertIsNone(batch.effort_atual(tela, "agy"))
                self.assertEqual(list(batch._modelos_rodape(tela)), [nome])
                self.assertEqual(self.verificar("agy", "medium", tela), (None, None))

    def test_antigravity_le_a_posicao_do_slider_em_cada_passo(self):
        inicial = "›\n  auto · Gemini 4 Hydrogen · high"
        final = "›\n  auto · Gemini 4 Hydrogen · low"
        menu = "Select Model\n› Gemini 4 Hydrogen ({}) (current)\n  Gemini 4 Neon"
        self.assertEqual(self.verificar(
            "agy", "low", inicial,
            (r"/model\r", menu.format("High"), 0),
            ("\x1b[D", menu.format("Medium"), 0),
            ("\x1b[D", menu.format("Low"), 0),
            (r"\r", final, 0),
        ), (final, "low"))

    def test_antigravity_cinza_abre_menu_sem_dispensar_aviso(self):
        final = AGY_CINZA_LOW.replace("Hydrogen (Low)", "Hydrogen (Medium)").replace(" · low", " · medium")
        for inicial in (AGY_CINZA_LOW, AGY_CINZA_APOS_ESC):
            with self.subTest(apos_esc=inicial == AGY_CINZA_APOS_ESC):
                self.assertEqual(self.verificar(
                    "agy", "medium", inicial,
                    (r"/model\r", AGY_CINZA_MENU, 0),
                    ("\x1b[C", AGY_CINZA_MENU_MEDIUM, 0),
                    (r"\r", final, 0),
                ), (final, "medium"))

    def test_antigravity_confirma_effort_apos_troca_com_prompt_ocupado(self):
        final = "esc to interrupt\nauto · Gemini 4 Hydrogen · medium · 1 task(s) · /tasks"
        self.assertEqual(self.verificar(
            "agy", "medium", AGY_CINZA_LOW,
            (r"/model\r", AGY_CINZA_MENU, 0),
            ("\x1b[C", AGY_CINZA_MENU_MEDIUM, 0),
            (r"\r", final, 0),
        ), (final, "medium"))

    def test_antigravity_effort_igual_fecha_menu_e_confirma_sem_troca(self):
        inicial = AGY_CINZA_MENU_MEDIUM.replace(" · low", " · medium")
        final = AGY_CINZA_LOW.replace(" · low", " · medium")
        self.assertEqual(self.verificar("agy", "medium", inicial, ("\x1b", final, 0)), (final, "medium"))

    def test_antigravity_cinza_le_apenas_o_marcador_selecionado_pela_coluna(self):
        self.assertEqual(batch._nivel_slider(AGY_CINZA_MENU, "agy"), "low")
        self.assertEqual(batch._nivel_slider(AGY_CINZA_MENU_MEDIUM, "agy"), "medium")
        menu_high = AGY_CINZA_MENU_MEDIUM.replace("◉──────────○", "●━━━━━━━━━━◉", 1)
        self.assertEqual(batch._nivel_slider(menu_high, "agy"), "high")
        self.assertIsNone(batch._nivel_slider(AGY_CINZA_MENU_MEDIUM.replace("◉", "●"), "agy"))

    def test_antigravity_cinza_fecha_menu_quando_a_troca_falha(self):
        menu_ilegivel = AGY_CINZA_MENU_MEDIUM.replace("◉", "●")
        outro_modelo = AGY_CINZA_MENU.replace("> Gemini 4 Hydrogen", "  Gemini 4 Hydrogen").replace(
            "  Orchestrator", "> Orchestrator",
        )
        abrir = (r"/model\r", AGY_CINZA_MENU, 0)
        mover = ("\x1b[C", AGY_CINZA_MENU_MEDIUM, 0)
        fechar = ("\x1b", AGY_CINZA_APOS_ESC, 0)
        casos = {
            "menu anterior à troca": (AGY_CINZA_MENU_MEDIUM, fechar),
            "outro modelo": (AGY_CINZA_LOW, (r"/model\r", outro_modelo, 0), fechar),
            "falha ao abrir com menu visível": (AGY_CINZA_LOW, (r"/model\r", AGY_CINZA_MENU, 1), fechar),
            "slider ilegível": (AGY_CINZA_LOW, abrir, ("\x1b[C", menu_ilegivel, 0), fechar),
            "slider parado": (AGY_CINZA_LOW, abrir, ("\x1b[C", AGY_CINZA_MENU, 0), fechar),
            "falha ao mover": (AGY_CINZA_LOW, abrir, ("\x1b[C", AGY_CINZA_MENU, 1), fechar),
            "falha ao enviar Enter": (AGY_CINZA_LOW, abrir, mover, (r"\r", AGY_CINZA_MENU_MEDIUM, 1), fechar),
            "menu persistiu após Enter": (AGY_CINZA_LOW, abrir, mover, (r"\r", AGY_CINZA_MENU_MEDIUM, 0), fechar),
            "menu fechou sem confirmar": (AGY_CINZA_LOW, abrir, mover, (r"\r", AGY_CINZA_APOS_ESC, 0)),
        }
        for caso, (inicial, *passos) in casos.items():
            with self.subTest(caso=caso):
                self.assertEqual(self.verificar("agy", "medium", inicial, *passos), (None, "low"))

    def test_antigravity_cinza_preserva_rascunho_e_prompt_ocupado(self):
        rascunho = AGY_CINZA_LOW.replace(" (shift+tab to cycle)", " (shift+tab to cycle) rascunho")
        ocupado = AGY_CINZA_LOW.replace("esc to dismiss", "esc to interrupt")
        for tela in (rascunho, ocupado):
            with self.subTest(tela=tela):
                self.assertEqual(self.verificar("agy", "medium", tela), (None, "low"))

    def test_falhas_de_tecla_rodape_ausente_e_ferramenta_sem_suporte(self):
        self.assertEqual(self.verificar("opencode", "low", "┃ Build · DeepSeek Free OpenCode"),
                         ("┃ Build · DeepSeek Free OpenCode", None))
        self.assertEqual(self.verificar(None, "high", CODEX_HIGH), (None, None))
        self.assertEqual(self.verificar("codex", "medium", f"{CODEX_MEDIUM}\n{codex_nivel(3)}"),
                         (None, None))
        self.assertEqual(self.verificar("codex", "high", "› rascunho\nGPT-6.2 Sol medium"), (None, "medium"))
        self.assertEqual(self.verificar(
            "codex", "high", CODEX_MEDIUM,
            (r"/model\r", "", 1),
        ), (None, "medium"))
        for final in ("›\n• Model changed to gpt-6.2-sol high for this session only", CODEX_MEDIUM):
            with self.subTest(tela=final):
                self.assertEqual(self.verificar(
                    "codex", "high", CODEX_MEDIUM,
                    (r"/model\r", CODEX_MODELO, 0),
                    (r"\r", codex_nivel(3), 0),
                    ("s", final, 0),
                ), (None, "medium"))

    def test_antigravity_nao_confirma_outro_modelo(self):
        inicial = "›\n  auto · Gemini 4 Hydrogen · high"
        menu = "Select Model\n  Gemini 4 Hydrogen (Low) (current)\n› Gemini 4 Neon (Low)"
        self.assertEqual(self.verificar(
            "agy", "low", inicial,
            (r"/model\r", menu, 0),
            ("\x1b", inicial, 0),
        ), (None, "high"))

    def test_batch_retem_so_a_secao_sem_confirmacao_e_registra_alerta(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            despacho = raiz / "teste.md"
            despacho.write_text(
                "### Incerto | E1\nTamanho: P\nRoteamento: Sol high\n"
                "### Certo | E2\nTamanho: P\nRoteamento: Terra medium\n"
                "### Grátis | E3\nTamanho: P\nRoteamento: deepseek-v4.1-flash-free low\n"
                "### SemEffort | E4\nTamanho: P\nRoteamento: Sol\n"
                "### Cinza | E5\nTamanho: P\nRoteamento: Gemini 4 Hydrogen medium\n",
                encoding="utf-8",
            )
            (raiz / ".maestri").mkdir()
            (raiz / ".maestri" / "equipe.md").write_text(
                "| Terminal | Ferramenta | Modelo |\n|---|---|---|\n"
                "| Grátis | OpenCode | deepseek-v4.1-flash-free |\n"
                "| Cinza | Antigravity | Gemini 4 Hydrogen |\n",
                encoding="utf-8",
            )
            listagem = ('You:\n  - name: "Maestro", maestro: true\nConnected agents:\n'
                        '  - name: "Incerto", cli: "codex"\n  - name: "Certo", cli: "codex"\n'
                        '  - name: "Grátis", cli: "opencode"\n  - name: "SemEffort", cli: "codex"\n'
                        '  - name: "Cinza", cli: "antigravity"\n')
            incerto = TerminalSimulado(CODEX_MEDIUM, (
                (r"/model\r", CODEX_MODELO, 0),
                (r"\r", codex_nivel(3), 0),
                ("s", CODEX_MEDIUM, 0),
            ))
            cinza = TerminalSimulado(AGY_CINZA_LOW, (
                (r"/model\r", AGY_CINZA_MENU, 0),
                ("\x1b[C", AGY_CINZA_MENU, 0),
                ("\x1b", AGY_CINZA_APOS_ESC, 0),
            ))
            terminais = {
                "Cinza": cinza,
                "Incerto": incerto, "Certo": TerminalSimulado(RODAPE_SEIXO),
                "Grátis": TerminalSimulado("┃ Build · DeepSeek Free OpenCode"),
                "SemEffort": TerminalSimulado(""),
            }
            envios = []

            def cli(args, **_):
                if args[1:3] == ["ask", "--batch"]:
                    envios.append(json.loads(args[3]))
                    self.assertIn("SemEffort | E4: section has no effort in Roteamento: and will not be sent",
                                  saida.getvalue())
                    respostas = [{"name": agente, "output": "ok"} for agente in envios[-1]]
                    return subprocess.CompletedProcess(args, 0, json.dumps(respostas).encode("utf-8"), b"")
                return terminais[args[2]].executar(args)

            argv = ["maestri_batch.py", str(despacho), "--raiz", pasta, "--sem-rodape"]
            with (patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as saida,
                  patch.object(sys.stdout, "reconfigure", create=True),
                  patch.object(batch, "maestri_exe", return_value="maestri"),
                  patch.object(batch, "ler_list", return_value=("Maestro", set(terminais), listagem)),
                  patch.object(batch, "ler_cotas", return_value=([], [])),
                  patch.object(batch, "esperar_pronto", return_value=None),
                  patch.object(batch.subprocess, "run", side_effect=cli),
                  patch.object(batch.time, "sleep")):
                self.assertEqual(batch.main(), 1)
            log = (raiz / ".maestri" / "alertas.log").read_text(encoding="utf-8")
            for alerta in (
                "EFFORT pendente Incerto: atual medium, pedido high",
                "EFFORT pendente Cinza: atual low, pedido medium",
            ):
                self.assertIn(alerta, saida.getvalue())
                self.assertIn(alerta, log)
            self.assertEqual(cinza.tela, AGY_CINZA_APOS_ESC)
            self.assertCountEqual([list(lote) for lote in envios], [["Certo"], ["Grátis"]])
            self.assertIn("Grátis (E3) custo 0 (P)", saida.getvalue())
            self.assertNotIn("EFFORT pendente Grátis", saida.getvalue())

    def test_alertas_com_threads_e_dois_processos_nao_perde_nem_quebra_linha(self):
        codigo = (
            "import pathlib, sys, threading, time\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import maestri_batch as batch\n"
            "log, nome = pathlib.Path(sys.argv[2]), sys.argv[3]\n"
            "alertas = batch.Alertas(log, nome, 5, 10)\n"
            "(log.parent / nome).touch()\n"
            "while not (log.parent / 'vai').exists(): time.sleep(0.005)\n"
            "def escrever(i):\n"
            "    for n in range(150): alertas.gravar('ERRO', f'T{i}', str(n), 'x' * 40)\n"
            "fios = [threading.Thread(target=escrever, args=(i,)) for i in range(4)]\n"
            "for fio in fios: fio.start()\n"
            "for fio in fios: fio.join()\n"
        )
        scripts = str(Path(__file__).resolve().parents[1] / "scripts")
        with tempfile.TemporaryDirectory() as pasta:
            log = Path(pasta) / "alertas.log"
            processos = [subprocess.Popen(
                [sys.executable, "-c", codigo, scripts, str(log), nome],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            ) for nome in ("P1", "P2")]
            limite = time.monotonic() + 30
            while not all((log.parent / nome).exists() for nome in ("P1", "P2")):
                self.assertLess(time.monotonic(), limite, "processos não arrancaram")
                time.sleep(0.01)
            (log.parent / "vai").touch()
            for processo in processos:
                _, erro = processo.communicate(timeout=120)
                self.assertEqual((processo.returncode, erro), (0, b""))
            linhas = log.read_bytes().decode("utf-8").splitlines()
        lidas = [linha.split(" ", 1)[-1] for linha in linhas]
        esperadas = [f"{nome} ERRO T{i} {n}: {'x' * 40}"
                     for nome in ("P1", "P2") for i in range(4) for n in range(150)]
        self.assertEqual(len(lidas), len(esperadas))
        self.assertCountEqual(lidas, esperadas)

    def test_batch_preserva_caixa_claude_com_texto_e_informa_o_motivo(self):
        mensagem = (
            "caixa de entrada com texto (pode ser sugestão do Claude Code); "
            "desative sugestões no papel ou limpe a caixa"
        )
        status = "\n✔ Update installed · Restart to update\n⏵⏵ auto mode on"
        for rodape in ("", "   ◐ medium · /effort"):
            with self.subTest(rodape=rodape), tempfile.TemporaryDirectory() as pasta:
                raiz = Path(pasta)
                despacho = raiz / "teste.md"
                despacho.write_text("### Cedro | E1\nTamanho: P\nRoteamento: Sonnet medium\nRevise.\n", encoding="utf-8")
                listagem = (
                    'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n'
                    '  - name: "Cedro", cli: "claude"\n'
                )
                terminal = TerminalSimulado("❯ Aguardando o próximo despacho." + status + rodape)
                argv = ["maestri_batch.py", str(despacho), "--raiz", pasta, "--sem-rodape"]
                with (
                    patch.object(sys, "argv", argv),
                    redirect_stdout(io.StringIO()) as saida,
                    patch.object(sys.stdout, "reconfigure", create=True),
                    patch.object(batch, "maestri_exe", return_value="maestri"),
                    patch.object(batch, "ler_list", return_value=("Maestro", {"Cedro"}, listagem)),
                    patch.object(batch, "ler_cotas", return_value=([], [])),
                    patch.object(batch, "esperar_pronto", return_value=None),
                    patch.object(batch.subprocess, "run", side_effect=lambda args, **_: terminal.executar(args)) as cli,
                ):
                    self.assertEqual(batch.main(), 1)
                self.assertIn(f"NÃO ENVIADO, {mensagem}", saida.getvalue())
                self.assertNotIn("EFFORT pendente", saida.getvalue())
                self.assertTrue(cli.called)
                self.assertTrue(all(chamada.args[0][1] == "check" for chamada in cli.call_args_list))
        tela = "❯" + status
        menu = "Effort\n‹ medium ›\ns use this session only · enter save · esc cancel"
        final = "Set effort level to medium (this session only)\n❯"
        self.assertEqual(self.verificar(
            "claude", "medium", tela, (r"/effort\r", menu.replace("medium", "low"), 0),
            ("\x1b[C", menu, 0), ("s", final, 0),
        ), (final, "medium"))

    def test_codex_rodape_terra_uma_e_duas_linhas(self):
        uma_linha = (
            "  › Ask Codex to do anything\n"
            r"  GPT-6.1 Terra medium · ~\Documents\Desenvolvimento Web\regex\.maestri\roles\04c1403a-b6ea-445f-ac9c-a16094451a08" "\n"
            "  ← for agents · ? for shortcuts      ⚠ 2 warnings · f2 to view"
        )
        duas_linhas = uma_linha.replace("04c1403a-", "04c1403a-\n  ")
        com_titulo = (
            "  › Ask Codex to do anything\n"
            r"  GPT-6.1 Terra medium · ~\Documents\Desenvolvimento Web\regex\.maestri\roles\04c1403a-b6ea-445f-ac9c-a16094451a08 ·" "\n"
            "  Resuma conceitos dos documentos\n"
            "  ← for agents · ? for shortcuts                                                           ⚠ 2 warnings · f2 to view"
        )
        sem_modelo = "  › Ask Codex to do anything\n  ← for agents · ? for shortcuts      ⚠ 2 warnings · f2 to view"
        self.assertEqual(batch.effort_atual(uma_linha, "codex"), "medium")
        self.assertEqual(batch.effort_atual(duas_linhas, "codex"), "medium")
        self.assertEqual(batch.effort_atual(com_titulo, "codex"), "medium")
        self.assertEqual(next(batch._modelos_rodape(com_titulo), None), "GPT-6.1 Terra")
        self.assertIsNone(batch.effort_atual(sem_modelo, "codex"))
        self.assertEqual(batch.ferramenta("GPT-6.1 Terra"), "codex")

    def _rodar_batch_cumaru(self, tela, equipe_md):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            (raiz / ".maestri").mkdir()
            (raiz / ".maestri" / "equipe.md").write_text(equipe_md, encoding="utf-8")
            despacho = raiz / "teste.md"
            despacho.write_text(
                "### Cumaru | GRF-T3\nTamanho: P\nRoteamento: GPT-6.1 Terra medium\n"
                "Pronto quando: ok\nValide com: `python -m py_compile a.py`\n",
                encoding="utf-8",
            )
            listagem = 'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n  - name: "Cumaru"\n'
            envios = []

            def cli(args, **_):
                if args[1:3] == ["check", "Cumaru"]:
                    return subprocess.CompletedProcess(args, 0, tela.encode("utf-8"), b"")
                if args[1:4] == ["ask", "Cumaru", "--raw"]:
                    return subprocess.CompletedProcess(args, 1, b"", b"")
                if args[1:3] == ["ask", "--batch"]:
                    envios.append(json.loads(args[3]))
                    respostas = [{"name": a, "output": "ok"} for a in envios[-1]]
                    return subprocess.CompletedProcess(args, 0, json.dumps(respostas).encode("utf-8"), b"")
                raise AssertionError(args)

            argv = ["maestri_batch.py", str(despacho), "--raiz", pasta, "--sem-rodape"]
            with (patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as saida,
                  patch.object(sys.stdout, "reconfigure", create=True),
                  patch.object(batch, "maestri_exe", return_value="maestri"),
                  patch.object(batch, "ler_list", return_value=("Maestro", {"Cumaru"}, listagem)),
                  patch.object(batch, "ler_cotas", return_value=([], [])),
                  patch.object(batch, "esperar_pronto", return_value=None),
                  patch.object(batch.subprocess, "run", side_effect=cli),
                  patch.object(batch.time, "sleep")):
                rc = batch.main()
            return rc, saida.getvalue(), envios

    def test_codex_fora_de_equipe_e_sem_cli_no_list_infere_codex_e_despacha(self):
        equipe_quebrada = (
            "| Terminal | Ferramenta | Modelo | Effort |\n|---|---|---|---|\n"
            "| Buriti | Codex | gpt-6.2-sol | medium |\n"
            "Cotas: Codex 0%.\n"
            "| Cumaru | Codex (recrutar.py) | gpt-6-luna | medium |\n"
        )
        tela = (
            "  >_ OpenAI Codex (v0.172.0)\n"
            "› Ask Codex to do anything\n"
            r"  GPT-6.1 Terra medium · ~\Documents\Desenvolvimento Web\regex\.maestri\roles\04c1403a-b6ea-445f-ac9c-a16094451a08" "\n"
            "  ← for agents · ? for shortcuts                                                           ⚠ 2 warnings · f2 to view"
        )
        rc, out, envios = self._rodar_batch_cumaru(tela, equipe_quebrada)
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(envios), 1)
        self.assertEqual(list(envios[0]), ["Cumaru"])

    def test_codex_sem_rodape_de_modelo_continua_bloqueando(self):
        tela_sem_modelo = (
            "  › Ask Codex to do anything\n"
            "  ← for agents · ? for shortcuts                                                           ⚠ 2 warnings · f2 to view"
        )
        rc, out, envios = self._rodar_batch_cumaru(tela_sem_modelo, "")
        self.assertEqual(rc, 1)
        self.assertEqual(envios, [])
        self.assertIn("EFFORT pendente Cumaru: atual desconhecido, pedido medium", out)

    def test_codex_pool_resolvido_sem_cli_e_rodape_sem_effort_bloqueia(self):
        equipe_sem_cli = "| Terminal | Ferramenta | Modelo |\n|---|---|---|\n| Cumaru | | Terra |\n"
        self.assertIsNone(batch.ferramenta("Terra"))
        casos = (
            ("sem_effort",
             "  › Ask Codex to do anything\n"
             r"  GPT-6.1 Terra · ~\Documents\Desenvolvimento Web\regex\.maestri\roles\04c1403a-b6ea-445f-ac9c-a16094451a08" "\n"
             "  ← for agents · ? for shortcuts",
             1, "EFFORT pendente Cumaru: atual desconhecido, pedido medium"),
            ("linha_solta",
             "  › Ask Codex to do anything\n  GPT-6.1 Terra · medium\n  ← for agents · ? for shortcuts",
             1, "EFFORT pendente Cumaru: atual desconhecido, pedido medium"),
            ("rodape_valido_effort_igual",
             "  › Ask Codex to do anything\n"
             r"  GPT-6.1 Terra medium · ~\Documents\Desenvolvimento Web\regex\.maestri\roles\04c1403a-b6ea-445f-ac9c-a16094451a08 ·" "\n"
             "  Resuma conceitos dos documentos\n"
             "  ← for agents · ? for shortcuts                                                           ⚠ 2 warnings · f2 to view",
             0, None),
            ("rodape_valido_effort_diferente_nao_alterado",
             "  › Ask Codex to do anything\n"
             r"  GPT-6.1 Terra low · ~\Documents\Desenvolvimento Web\regex\.maestri\roles\04c1403a-b6ea-445f-ac9c-a16094451a08" "\n"
             "  ← for agents · ? for shortcuts",
             1, "EFFORT pendente Cumaru: atual low, pedido medium"),
        )
        for nome, tela, esperado_rc, esperado_msg in casos:
            with self.subTest(caso=nome):
                rc, out, envios = self._rodar_batch_cumaru(tela, equipe_sem_cli)
                self.assertEqual(rc, esperado_rc, out)
                if esperado_rc == 0:
                    self.assertEqual(len(envios), 1)
                    self.assertEqual(list(envios[0]), ["Cumaru"])
                else:
                    self.assertEqual(envios, [])
                    self.assertIn(esperado_msg, out)

    def test_pool_gratis_ou_gemini_sem_cli_nao_infere_e_bloqueia(self):
        casos = (
            ("Gratis", "deepseek-v4.1-flash-free low", "| Gratis | | gratis |\n", "┃ Build · DeepSeek Free OpenCode"),
            ("Gem", "Gemini 4 Hydrogen medium", "| Gem | | Gemini 4 Hydrogen |\n", AGY_CINZA_LOW.replace("low", "medium")),
        )
        for nome, roteamento, linha_eq, tela in casos:
            with self.subTest(agente=nome):
                with tempfile.TemporaryDirectory() as pasta:
                    raiz = Path(pasta)
                    (raiz / ".maestri").mkdir()
                    (raiz / ".maestri" / "equipe.md").write_text(
                        f"| Terminal | Ferramenta | Modelo |\n|---|---|---|\n{linha_eq}", encoding="utf-8",
                    )
                    despacho = raiz / "teste.md"
                    despacho.write_text(
                        f"### {nome} | T1\nTamanho: P\nRoteamento: {roteamento}\n", encoding="utf-8",
                    )
                    listagem = f'You:\n  - name: "Maestro", maestro: true\nConnected agents:\n  - name: "{nome}"\n'
                    envios = []
                    def cli(args, **_):
                        if args[1:3] == ["check", nome]:
                            return subprocess.CompletedProcess(args, 0, tela.encode("utf-8"), b"")
                        if args[1:3] == ["ask", "--batch"]:
                            envios.append(json.loads(args[3]))
                            return subprocess.CompletedProcess(args, 0, b"[]", b"")
                        raise AssertionError(args)
                    argv = ["maestri_batch.py", str(despacho), "--raiz", pasta, "--sem-rodape"]
                    with (patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as saida,
                          patch.object(sys.stdout, "reconfigure", create=True),
                          patch.object(batch, "maestri_exe", return_value="maestri"),
                          patch.object(batch, "ler_list", return_value=("Maestro", {nome}, listagem)),
                          patch.object(batch, "ler_cotas", return_value=([], [])),
                          patch.object(batch, "esperar_pronto", return_value=None),
                          patch.object(batch.subprocess, "run", side_effect=cli),
                          patch.object(batch.time, "sleep")):
                        rc = batch.main()
                    self.assertEqual(rc, 1)
                    self.assertEqual(envios, [])
                    self.assertIn(f"EFFORT pendente {nome}: atual desconhecido", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
