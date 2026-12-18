import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import montar_magi  # noqa: E402

# Fixture copiada literalmente de .maestri/relatorios/MGP-T1.md ("Connection snapshots", A:220)
FIXTURE_MGP_T1_ANINHADO = """\
You:
  - name: "Maestro GPT", maestro: true

Connected agents:
  - name: "Maestro"
    ⎿ agent: "Colibri"
    ⎿ agent: "Harpia"
    ⎿ agent: "Andorinha"
    ⎿ agent: "Tucano"
    ⎿ agent: "Uirapuru"
    ⎿ agent: "Periquito"
    ⎿ agent: "Picapau"
    ⎿ agent: "Coruja"
    ⎿ agent: "Maritaca"
    ⎿ agent: "Bentevi"
    ⎿ agent: "Terminal"
"""

# Fixture copiada de .maestri/relatorios/MGP-T1.md (B:37 / B:90)
FIXTURE_MGP_T1_ZERO_CORDAS = """\
You:
  - name: "Maestro GPT", maestro: true

No connected agents, notes, or portals. Use the Connect button in the terminal toolbar to connect to another terminal, note, or portal.
"""

# Fixture com role: e account: baseada em MGP-T1.md (B:104 / C:384) e nomes MAGI
FIXTURE_MAGI_COM_ATRIBUTOS = """\
You:
  - name: "Melchior", role: "Melchior", maestro: true

Connected agents:
  - name: "Balthasar", maestro: true
    ⎿ agent: "Casper", account: "Padrão", maestro: true
    ⎿ agent: "Arara", role: "Uirapuru", account: "Padrão"
  - name: "Sabia", role: "Periquito"
  - name: "Bemtevi", account: "lm"
"""

# Fixture real de band no canvas (2026-12-17)
FIXTURE_BAND_REAL = """\
You:
  - name: "Maestro", maestro: true

Connected agents:
  - band: "Equipe", with you
    - name: "Musgo", role: "Musgo"
      ⎿ agent: "Maestro Gemini"
      ⎿ agent: "Maestro GPT"
  - name: "Maestro Gemini"
    ⎿ agent: "Brasa"
"""


class FakeMaestriRunner:
    """Simulador em memória para `maestri list` e `maestri connect` (sem tocar o canvas real)."""

    def __init__(
        self,
        you: str,
        *,
        maestros: set[str],
        arestas: set[tuple[str, str]],
        atributos: dict[str, str] | None = None,
        falhar_sem_conexao: set[tuple[str, str]] | None = None,
    ) -> None:
        self.you = you
        self.maestros = set(maestros)
        self.arestas = {tuple(sorted(par)) for par in arestas}
        self.atributos = dict(atributos or {})
        self.falhar_sem_conexao = {tuple(sorted(par)) for par in (falhar_sem_conexao or set())}
        self.chamadas: list[list[str]] = []

    def _linha_attrs(self, nome: str) -> str:
        partes = []
        if nome in self.atributos:
            partes.append(self.atributos[nome])
        if nome in self.maestros:
            partes.append("maestro: true")
        return (", " + ", ".join(partes)) if partes else ""

    def render_list(self) -> str:
        linhas = ["You:", f'  - name: {json.dumps(self.you, ensure_ascii=False)}{self._linha_attrs(self.you)}', ""]
        diretos = sorted(
            {b if a == self.you else a for a, b in self.arestas if self.you in (a, b)}
        )
        if not diretos:
            linhas.append(
                "No connected agents, notes, or portals. Use the Connect button in the terminal toolbar to connect to another terminal, note, or portal."
            )
            return "\n".join(linhas) + "\n"

        linhas.append("Connected agents:")
        for d in diretos:
            linhas.append(f'  - name: {json.dumps(d, ensure_ascii=False)}{self._linha_attrs(d)}')
            aninhados = sorted(
                {b if a == d else a for a, b in self.arestas if d in (a, b) and self.you not in (a, b)}
            )
            for n in aninhados:
                linhas.append(f'    ⎿ agent: {json.dumps(n, ensure_ascii=False)}{self._linha_attrs(n)}')
        return "\n".join(linhas) + "\n"

    def __call__(self, args: list[str], cwd: Path) -> tuple[int, str, str]:
        self.chamadas.append(list(args))
        if args == ["list"]:
            return 0, self.render_list(), ""
        if len(args) == 3 and args[0] == "connect":
            par = tuple(sorted((args[1], args[2])))
            if par in self.falhar_sem_conexao:
                return (
                    1,
                    "",
                    f"maestri: No connection to '{args[2]}'. You can only target what's wired into your team tree (run 'maestri list' to see it).",
                )
            self.arestas.add(par)
            return 0, f"Connected {args[1]} <-> {args[2]}\n", ""
        return 2, "", f"unexpected command: {args!r}"


class TestMontarMagi(unittest.TestCase):
    def test_parsear_listagem_fixture_mgp_t1_aninhado(self):
        topo = montar_magi.parsear_listagem(FIXTURE_MGP_T1_ANINHADO)
        self.assertEqual(topo.you_nome, "Maestro GPT")
        self.assertTrue(topo.you_eh_maestro)
        self.assertEqual(topo.maestros, {"Maestro GPT", "Maestro"})
        self.assertIn("Tucano", topo.produtores)
        self.assertIn("Colibri", topo.produtores)
        self.assertEqual(len(topo.produtores), 11)
        self.assertEqual(topo.conexoes_diretas, {"Maestro"})
        self.assertIn(("Maestro", "Maestro GPT"), topo.cordas_existentes)
        self.assertIn(("Maestro", "Tucano"), topo.cordas_existentes)
        self.assertNotIn(("Maestro GPT", "Tucano"), topo.cordas_existentes)
        self.assertFalse(topo.zero_cordas_you)

    def test_parsear_listagem_com_role_e_account(self):
        topo = montar_magi.parsear_listagem(FIXTURE_MAGI_COM_ATRIBUTOS)
        self.assertEqual(topo.you_nome, "Melchior")
        self.assertEqual(topo.maestros, {"Melchior", "Balthasar", "Casper"})
        self.assertEqual(topo.produtores, {"Arara", "Sabia", "Bemtevi"})
        self.assertEqual(topo.conexoes_diretas, {"Balthasar", "Sabia", "Bemtevi"})
        self.assertIn(("Balthasar", "Casper"), topo.cordas_existentes)
        self.assertIn(("Arara", "Balthasar"), topo.cordas_existentes)

    def test_f1_band_listing_real_nao_cria_corda_direta_nem_herda_pai(self):
        topo = montar_magi.parsear_listagem(FIXTURE_BAND_REAL)
        self.assertEqual(topo.you_nome, "Maestro")
        self.assertTrue(topo.you_eh_maestro)
        self.assertEqual(topo.maestros, {"Maestro", "Maestro Gemini", "Maestro GPT"})
        self.assertEqual(topo.produtores, {"Musgo", "Brasa"})
        # Apenas "Maestro Gemini" está ligado diretamente; "Musgo" veio de `- band: "Equipe", with you`
        self.assertEqual(topo.conexoes_diretas, {"Maestro Gemini"})
        self.assertNotIn(("Maestro", "Musgo"), topo.cordas_existentes)
        self.assertIn(("Maestro", "Maestro Gemini"), topo.cordas_existentes)
        self.assertIn(("Brasa", "Maestro Gemini"), topo.cordas_existentes)

        faltantes = montar_magi.planejar_cordas(topo)
        self.assertIn(("Maestro", "Musgo"), faltantes)
        self.assertIn(("Maestro", "Maestro GPT"), faltantes)
        self.assertIn(("Maestro", "Brasa"), faltantes)

        # Linha aninhada sem pai na mesma indentação não herda agente anterior
        listagem_orfa = """\
You:
  - name: "Maestro", maestro: true

Connected agents:
  - name: "Maestro Gemini"
  - band: "Equipe", with you
  ⎿ agent: "Orfao"
"""
        topo_orfa = montar_magi.parsear_listagem(listagem_orfa)
        self.assertNotIn(("Maestro Gemini", "Orfao"), topo_orfa.cordas_existentes)
        self.assertNotIn("Orfao", topo_orfa.produtores)

    def test_f2_locais_planejados_sem_incerteza_e_remotos_excluidos(self):
        listagem_local = """\
You:
  - name: "Melchior", maestro: true

Connected agents:
  - name: "Balthasar", maestro: true
    ⎿ agent: "Casper", maestro: true
  - name: "Arara", role: "Uirapuru"
"""
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            runner_local = lambda args, cwd: (0, listagem_local, "")
            cod_local, linhas_local = montar_magi.executar_montagem(
                aplicar=False, raiz=raiz, runner=runner_local
            )
            self.assertEqual(cod_local, 1)
            texto_local = "\n".join(linhas_local)
            self.assertNotIn("AVISO (escopo)", texto_local)
            self.assertIn('["maestri", "connect", "Melchior", "Casper"]', texto_local)

            listagem_remota = """\
You:
  - name: "Melchior", maestro: true

Connected agents:
  - name: "Balthasar", maestro: true
    ⎿ agent: "Casper", maestro: true
    ⎿ agent: "Ana Maria @ Outro Workspace"
  - name: "Pedro @ Espaço > Outro"
  - name: "Arara", role: "Uirapuru"
"""
            runner_remota = lambda args, cwd: (0, listagem_remota, "")
            cod_remota, linhas_remota = montar_magi.executar_montagem(
                aplicar=False, raiz=raiz, runner=runner_remota
            )
            self.assertEqual(cod_remota, 1)
            texto_remota = "\n".join(linhas_remota)
            plano_linhas = "\n".join(l for l in linhas_remota if l.startswith("  ["))
            self.assertNotIn("Ana Maria @ Outro Workspace", plano_linhas)
            self.assertNotIn("Pedro @ Espaço > Outro", plano_linhas)
            self.assertIn("AVISO (escopo): endpoint(s) remoto(s) excluído(s)", texto_remota)

    def test_f2_aviso_e_plano_impressos_antes_do_primeiro_connect_em_aplicar(self):
        listagem_remota = """\
You:
  - name: "Melchior", maestro: true

Connected agents:
  - name: "Balthasar", maestro: true
    ⎿ agent: "Casper", maestro: true
    ⎿ agent: "Ana Maria @ Outro Workspace"
  - name: "Arara", role: "Uirapuru"
"""
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            eventos: list[str] = []

            def fake_subproc(cmd, **kwargs):
                if cmd[1] == "list":
                    return type("P", (), {"returncode": 0, "stdout": listagem_remota.encode("utf-8"), "stderr": b""})()
                eventos.append(f"CONNECT:{stdout.getvalue()}")
                return type("P", (), {"returncode": 0, "stdout": b"ok", "stderr": b""})()

            stdout = io.StringIO()
            stderr = io.StringIO()
            with (
                patch.object(montar_magi, "maestri_exe", return_value="maestri"),
                patch.object(montar_magi.subprocess, "run", side_effect=fake_subproc),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                codigo = montar_magi.main(["--aplicar", "--raiz", str(raiz)])

            self.assertEqual(codigo, 0)
            self.assertGreater(len(eventos), 0)
            primeiro_snapshot = eventos[0]
            self.assertIn("AVISO (escopo): endpoint(s) remoto(s) excluído(s)", primeiro_snapshot)
            self.assertIn("PLANO (--aplicar,", primeiro_snapshot)
            self.assertNotIn("LIGADA:", primeiro_snapshot)

    def test_f3_preview_argv_serializado_e_execucao_nativa_com_metacaracteres(self):
        nome_especial = 'Prod "A"\\B & C'
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            runner = FakeMaestriRunner(
                "Melchior",
                maestros={"Melchior", "Balthasar", "Casper"},
                arestas={
                    ("Melchior", "Balthasar"),
                    ("Balthasar", "Casper"),
                    ("Balthasar", nome_especial),
                },
            )
            cod_mostrar, linhas_mostrar = montar_magi.executar_montagem(
                aplicar=False, raiz=raiz, runner=runner
            )
            self.assertEqual(cod_mostrar, 1)
            esperado_json = json.dumps(["maestri", "connect", "Melchior", nome_especial], ensure_ascii=False)
            self.assertTrue(any(esperado_json in l for l in linhas_mostrar))

            # Execução real via subprocess.run preservando argv nativo
            argv_capturados = []

            def fake_subproc(cmd, **kwargs):
                argv_capturados.append(cmd)
                if cmd[1] == "list":
                    return type("P", (), {"returncode": 0, "stdout": runner.render_list().encode("utf-8"), "stderr": b""})()
                return type("P", (), {"returncode": 0, "stdout": b"ok", "stderr": b""})()

            stdout = io.StringIO()
            stderr = io.StringIO()
            with (
                patch.object(montar_magi, "maestri_exe", return_value="maestri"),
                patch.object(montar_magi.subprocess, "run", side_effect=fake_subproc),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                cod_cli = montar_magi.main(["--aplicar", "--raiz", str(raiz)])
            self.assertEqual(cod_cli, 0)
            self.assertIn(["maestri", "connect", "Melchior", nome_especial], argv_capturados)
            self.assertIn(f"LIGADA: {esperado_json}", stdout.getvalue())

    def test_f4_usa_magi_estado_e_recusa_raiz_invalida(self):
        self.assertEqual(montar_magi.resolver_raiz.__module__, "magi_estado")
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch.object(montar_magi, "resolver_raiz", side_effect=ValueError("ERRO: raiz do projeto não resolvida")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            codigo = montar_magi.main(["--mostrar"])
        self.assertEqual(codigo, 2)
        self.assertIn("ERRO: raiz do projeto não resolvida", stderr.getvalue())

    def test_f5_recusa_aplicar_sem_maestro_true_no_you(self):
        listagem_sem_flag = """\
You:
  - name: "Ferro", role: "Ferro"

Connected agents:
  - name: "Maestro"
  - name: "Maestro GPT"
  - name: "Maestro Gemini"
"""
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            chamadas = []

            def runner(args, cwd):
                chamadas.append(args)
                return 0, listagem_sem_flag, ""

            cod_mostrar, linhas_mostrar = montar_magi.executar_montagem(
                aplicar=False, raiz=raiz, runner=runner
            )
            self.assertEqual(cod_mostrar, 1)
            self.assertIn("maestro: true", "\n".join(linhas_mostrar))

            chamadas.clear()
            cod_aplicar, linhas_aplicar = montar_magi.executar_montagem(
                aplicar=True, raiz=raiz, runner=runner
            )
            self.assertEqual(cod_aplicar, 1)
            self.assertEqual(chamadas, [["list"]])
            self.assertIn("APLICACAO: recusada porque o chamador não é um Maestro confirmado", "\n".join(linhas_aplicar))

    def test_f6_erro_os_ao_lancar_maestri_retorna_2(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            stdout = io.StringIO()
            stderr = io.StringIO()
            with (
                patch.object(montar_magi, "maestri_exe", return_value="maestri"),
                patch.object(
                    montar_magi.subprocess,
                    "run",
                    side_effect=PermissionError("executable access denied"),
                ),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                codigo = montar_magi.main(["--mostrar", "--raiz", str(raiz)])
            self.assertEqual(codigo, 2)
            self.assertIn("executable access denied", stderr.getvalue())

    def test_mostrar_dry_run_nao_chama_connect_e_sai_1(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            runner = FakeMaestriRunner(
                "Melchior",
                maestros={"Melchior", "Balthasar", "Casper"},
                arestas={
                    ("Melchior", "Balthasar"),
                    ("Balthasar", "Casper"),
                    ("Balthasar", "Arara"),
                    ("Melchior", "Sabia"),
                },
                atributos={
                    "Arara": 'role: "Uirapuru", account: "Padrão"',
                    "Sabia": 'role: "Periquito"',
                },
            )
            codigo, linhas = montar_magi.executar_montagem(aplicar=False, raiz=raiz, runner=runner)
            self.assertEqual(codigo, 1)
            self.assertEqual(runner.chamadas, [["list"]])
            texto = "\n".join(linhas)
            self.assertIn('["maestri", "connect", "Melchior", "Casper"]', texto)
            self.assertIn('["maestri", "connect", "Melchior", "Arara"]', texto)
            self.assertIn('["maestri", "connect", "Balthasar", "Sabia"]', texto)
            self.assertIn('["maestri", "connect", "Casper", "Arara"]', texto)
            self.assertIn('["maestri", "connect", "Casper", "Sabia"]', texto)
            self.assertNotIn("band", texto.casefold())

    def test_aplicar_liga_cordas_e_reexecucao_idempotente_sai_0(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            runner = FakeMaestriRunner(
                "Melchior",
                maestros={"Melchior", "Balthasar", "Casper"},
                arestas={
                    ("Melchior", "Balthasar"),
                    ("Balthasar", "Casper"),
                    ("Balthasar", "Arara"),
                    ("Melchior", "Sabia"),
                },
                atributos={
                    "Arara": 'role: "Uirapuru", account: "Padrão"',
                    "Sabia": 'role: "Periquito"',
                },
            )
            codigo1, linhas1 = montar_magi.executar_montagem(aplicar=True, raiz=raiz, runner=runner)
            self.assertEqual(codigo1, 0)
            connects_1 = [c for c in runner.chamadas if c[0] == "connect"]
            self.assertEqual(len(connects_1), 5)
            self.assertFalse(any(c[0] == "band" for c in runner.chamadas))
            self.assertIn("RESUMO: 5 ligada(s), 0 falha(s).", "\n".join(linhas1))

            # Reexecução idempotente: nada faltando, nenhum connect novo, saída 0
            runner.chamadas.clear()
            codigo2, linhas2 = montar_magi.executar_montagem(aplicar=True, raiz=raiz, runner=runner)
            self.assertEqual(codigo2, 0)
            self.assertEqual(runner.chamadas, [["list"]])
            self.assertIn("PLANO: nenhuma corda faltante (tudo ligado).", "\n".join(linhas2))

            # Dry-run após montagem também sai 0
            runner.chamadas.clear()
            codigo3, _ = montar_magi.executar_montagem(aplicar=False, raiz=raiz, runner=runner)
            self.assertEqual(codigo3, 0)

    def test_aplicar_falha_no_connection_reporta_orientacao_e_sai_1(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            runner = FakeMaestriRunner(
                "Maestro GPT",
                maestros={"Maestro GPT", "Maestro", "Maestro Gemini"},
                arestas={
                    ("Maestro GPT", "Maestro"),
                    ("Maestro", "Maestro Gemini"),
                    ("Maestro", "Tucano"),
                },
                falhar_sem_conexao={("Maestro GPT", "Tucano")},
            )
            codigo, linhas = montar_magi.executar_montagem(aplicar=True, raiz=raiz, runner=runner)
            self.assertEqual(codigo, 1)
            texto = "\n".join(linhas)
            self.assertIn("No connection to 'Tucano'", texto)
            self.assertIn("apenas um Maestro já ligado às duas pontas", texto)

    def test_diagnostico_maestro_zero_cordas_mgp_t1(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            runner = lambda args, cwd: (0, FIXTURE_MGP_T1_ZERO_CORDAS, "")

            cod_mostrar, linhas_mostrar = montar_magi.executar_montagem(
                aplicar=False, raiz=raiz, runner=runner
            )
            self.assertEqual(cod_mostrar, 1)
            texto_mostrar = "\n".join(linhas_mostrar)
            self.assertIn("zero cordas", texto_mostrar)
            self.assertNotIn("tudo ligado", texto_mostrar)

            cod_aplicar, linhas_aplicar = montar_magi.executar_montagem(
                aplicar=True, raiz=raiz, runner=runner
            )
            self.assertEqual(cod_aplicar, 1)
            self.assertIn("zero cordas", "\n".join(linhas_aplicar))

    def test_diagnostico_menos_de_tres_maestros_visiveis(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            runner = FakeMaestriRunner(
                "Melchior",
                maestros={"Melchior", "Balthasar"},
                arestas={("Melchior", "Balthasar"), ("Melchior", "Arara")},
            )
            codigo, linhas = montar_magi.executar_montagem(aplicar=True, raiz=raiz, runner=runner)
            self.assertEqual(codigo, 1)
            texto = "\n".join(linhas)
            self.assertIn("apenas 2 Maestro(s) visível(is)", texto)
            self.assertIn('LIGADA: ["maestri", "connect", "Balthasar", "Arara"]', texto)

    def test_cli_main_via_runner_padrao_mockado(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            stdout = io.StringIO()
            stderr = io.StringIO()
            with (
                patch.object(montar_magi, "maestri_exe", return_value="maestri"),
                patch.object(
                    montar_magi.subprocess,
                    "run",
                    return_value=type("P", (), {"returncode": 0, "stdout": FIXTURE_MAGI_COM_ATRIBUTOS.encode("utf-8"), "stderr": b""})(),
                ),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                codigo = montar_magi.main(["--mostrar", "--raiz", str(raiz)])
            self.assertEqual(codigo, 1)
            self.assertIn("PLANO (--mostrar", stdout.getvalue())
            self.assertEqual(stderr.getvalue(), "")

    def test_sem_corrupcao_utf8_nos_arquivos(self):
        for arq in (SCRIPTS_DIR / "montar_magi.py", Path(__file__).resolve()):
            texto = arq.read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"\w\?\w", texto), [], f"Corrupção detectada em {arq}")


if __name__ == "__main__":
    unittest.main()
