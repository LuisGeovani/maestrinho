import io
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import magi_estado
import retomar


LISTAGEM = """\
You:
  - name: "Maestro GPT", maestro: true
Connected agents:
  - name: "Maestro", maestro: true
    ⎿ agent: "Ágata"
  - name: "Exterior @ Outro Workspace"
  - name: "Sol"
"""


class TestRetomar(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.home = Path(pasta.name).resolve()
        self.raiz = self.home / "Criação em equipe"
        self.quadro = self.raiz / ".maestri" / "quadro"
        self.quadro.mkdir(parents=True)
        (self.raiz / ".git").mkdir()
        (self.raiz / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        self.equipe = self.raiz / ".maestri" / "equipe.md"
        self.equipe.write_text(
            "| Terminal | Ferramenta |\n|---|---|\n| Ágata | Codex |\n| Sol | Codex |\n",
            encoding="utf-8",
        )
        self.pendencias = self.quadro / "pendencias.md"
        self.pendencias.write_text("# Marco\n- [ ] TEXTO QUE NÃO DEVE SER INJETADO\n", encoding="utf-8")
        self.listagem = LISTAGEM
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch("inventario.maestri_exe", return_value="maestri"))
        self.subprocessos = self.enterContext(patch.object(subprocess, "run", side_effect=self._subprocesso))

    def _subprocesso(self, args, **opcoes):
        self.assertEqual(opcoes["cwd"], self.raiz)
        if args == ["maestri", "list"]:
            self.assertEqual(opcoes["timeout"], 3)
            return subprocess.CompletedProcess(args, 0, self.listagem.encode("utf-8"), b"")
        self.assertEqual(args, ["git", "log", "-5", "--oneline"])
        return subprocess.CompletedProcess(args, 0, b"0123456 Commit observado\n", b"")

    def _executar(self, *opcoes, explicita=True):
        stdout, stderr = io.StringIO(), io.StringIO()
        args = ["--como", "Maestro GPT", "--sessao", "sessão de teste", *opcoes]
        if explicita:
            args += ["--raiz", str(self.raiz)]
        with redirect_stdout(stdout), redirect_stderr(stderr):
            codigo = retomar.main(args)
        return codigo, stdout.getvalue(), stderr.getvalue()

    def _evento(self, tipo="despacho", **campos):
        return magi_estado.append_diario(self.raiz, {
            "tipo": tipo, "rodada": "R1", "tentativa": "a1", "tarefa": "R1-T1",
            "terminal": "Ágata", "por": "Maestro GPT", **campos,
        })["seq"]

    def _cursor(self):
        return magi_estado.ler_cursor(self.raiz, "Maestro GPT", "sessão de teste")

    def _confirmar(self, seq):
        magi_estado.confirmar_cursor(self.raiz, "Maestro GPT", "sessão de teste", seq)

    def test_full_frio_oito_eventos_respeita_orcamento_e_so_le(self):
        for _ in range(12):
            self._evento()
        antes = {p: p.read_bytes() for p in self.raiz.rglob("*") if p.is_file()}
        codigo, texto, erro = self._executar()
        self.assertEqual((codigo, erro), (0, ""))
        self.assertLessEqual(len(texto), 2800)
        self.assertEqual(re.findall(r"(?m)^#(\d+)", texto), list(map(str, range(5, 13))))
        for trecho in (f"RAIZ: {self.raiz}", "MAESTRO: Maestro GPT", "DIARIO (+12):",
                       "PENDENCIAS:", "1 caixas abertas", "EQUIPE:", "LOCKS:", "RODADAS ABERTAS:",
                       "R1 (a1): 1 pendente(s)", "COMMITS:", "0123456 Commit observado",
                       "PROXIMA ACAO:", "FALTA conexão direta: Ágata", "montar_magi.py"):
            self.assertIn(trecho, texto)
        self.assertNotIn("Exterior", "\n".join(l for l in texto.splitlines() if l.startswith("FALTA")))
        self.assertNotIn("TEXTO QUE NÃO DEVE SER INJETADO", texto)
        self.assertEqual({p: p.read_bytes() for p in self.raiz.rglob("*") if p.is_file()}, antes)

    def test_delta_truncado_marca_ultima_linha_e_reproduz_ate_confirmar(self):
        inicio = self._evento()
        self._executar("--marcar")
        self._confirmar(inicio)
        for n in range(24):
            ultimo = self._evento(tarefa=f"T-{n:02d}-" + "x" * 40,
                                  ref=".maestri/despachos/" + "y" * 70 + ".md")
        self.subprocessos.reset_mock()
        codigo, texto, erro = self._executar("--delta", "--marcar")
        self.assertEqual((codigo, erro), (0, ""))
        self.assertLessEqual(len(texto), 1200)
        self.assertNotIn("PENDENCIAS:", texto)
        exibidos = [int(seq) for seq in re.findall(r"(?m)^#(\d+)", texto)]
        self.assertEqual(exibidos, list(range(inicio + 1, exibidos[-1] + 1)))
        self.assertLess(exibidos[-1], ultimo)
        self.assertEqual(self._cursor()["seq"], exibidos[-1])
        self.assertEqual(self._cursor()["confirmado"], inicio)
        _, replay, _ = self._executar("--delta")
        self.assertIn(f"\n#{exibidos[0]} ", replay)
        self._confirmar(exibidos[-1])
        _, proximo, _ = self._executar("--delta")
        self.assertIn(f"\n#{exibidos[-1] + 1} ", proximo)
        self.subprocessos.assert_not_called()

    def test_delta_inalterado_sem_subprocesso_mede_tempo_em_processo(self):
        seq = self._evento()
        self.assertEqual(self._executar("--marcar")[0], 0)
        self._confirmar(seq)
        self.subprocessos.reset_mock()
        tempos = []
        with patch.object(Path, "cwd", return_value=self.raiz):
            for _ in range(20):
                antes = time.perf_counter()
                resultado = self._executar("--delta", "--marcar", explicita=False)
                tempos.append((time.perf_counter() - antes) * 1000)
                self.assertEqual(resultado, (0, "", ""))
        self.subprocessos.assert_not_called()
        mediana = statistics.median(tempos)
        print(f"Unchanged delta (20 in-process runs): median={mediana:.3f} ms; max={max(tempos):.3f} ms; target <20 ms.")
        self.assertLess(mediana, 20)

    def test_delta_detecta_pendencias_e_atualiza_roster_apos_ttl(self):
        self._executar("--marcar")
        self.subprocessos.reset_mock()
        self.pendencias.write_text("# Novo marco", encoding="utf-8")
        codigo, texto, erro = self._executar("--delta", "--marcar")
        self.assertEqual((codigo, erro), (0, ""))
        self.assertIn("PENDENCIAS:", texto)
        self.assertNotIn("EQUIPE:", texto)
        self.subprocessos.assert_not_called()
        with patch.object(retomar.time, "time", return_value=time.time() + 61):
            codigo, texto, erro = self._executar("--delta")
        self.assertEqual((codigo, erro), (0, ""))
        self.assertIn("EQUIPE:", texto)
        self.assertIn("FALTA conexão direta: Ágata", texto)
        self.assertEqual(self.subprocessos.call_args.args[0], ["maestri", "list"])
        self.assertEqual(self.subprocessos.call_count, 1)

    def test_delta_inalterado_de_subpasta_sem_git(self):
        (self.raiz / ".git" / "HEAD").unlink()
        (self.raiz / ".git").rmdir()
        subpasta = self.raiz / "subpasta"
        subpasta.mkdir()
        seq = self._evento()
        self.assertEqual(self._executar("--marcar")[0], 0)
        self._confirmar(seq)
        self.subprocessos.reset_mock()
        with patch.object(Path, "cwd", return_value=subpasta):
            self.assertEqual(self._executar("--delta", explicita=False), (0, "", ""))
        self.subprocessos.assert_not_called()

    def test_retorno_e_fim_fecham_a_tentativa_correspondente(self):
        self._evento(tentativa="a1")
        self._evento(tentativa="a2")
        self._evento(tentativa="a2", tarefa="R1-T2", terminal="Sol")
        self._evento(tipo="retorno", tentativa="a1")
        self._evento(tipo="retorno", tentativa="a2")
        _, texto, _ = self._executar()
        self.assertNotIn("R1 (a1)", texto)
        self.assertIn("R1 (a2): 1 pendente(s)", texto)
        eventos = magi_estado.ler_diario(self.raiz)
        eventos.append({"tipo": "FIM", "rodada": "R1", "tentativa": "a2"})
        self.assertEqual(retomar._rodadas_abertas(eventos), [])

    def test_lock_ativo_e_bastao_valido_ou_malformado_ignorado(self):
        bastao = self.quadro / "maestro-ativo.md"
        with magi_estado.adquirir_lock(self.raiz, "rodada-r1", dono="Maestro Gemini"):
            _, base, _ = self._executar()
            self.assertIn("rodada-r1: Maestro Gemini", base)
            for conteudo in ("ATIVO: Maestro Gemini\nGERAÇÃO: 2\n", "{{ inválido"):
                bastao.write_text(conteudo, encoding="utf-8")
                self.assertEqual(self._executar(), (0, base, ""))

    def test_cli_quebrado_indisponivel_e_zero_cordas(self):
        self.listagem = 'You:\n  - name: "Maestro GPT", maestro: true\n'
        _, zero, _ = self._executar()
        self.assertIn("zero cordas", zero)
        self.assertIn("botão Connect", zero)
        self.assertNotIn("montar_magi.py", zero)
        self.listagem = ""
        _, falhou, _ = self._executar()
        self.assertIn("maestri list falhou", falhou)
        self.assertIn("Execute maestri list", falhou)
        with patch("inventario.maestri_exe", side_effect=FileNotFoundError):
            _, indisponivel, _ = self._executar()
        self.assertIn("maestri indisponível", indisponivel)
        self.assertIn("MAESTRI_CLI", indisponivel)

    def test_terminal_sem_flag_recebe_um_aviso_na_equipe(self):
        self.listagem = LISTAGEM.replace('"Maestro GPT", maestro: true', '"Ferro"')
        codigo, texto, erro = self._executar()
        self.assertEqual((codigo, erro), (0, ""))
        self.assertIn("MAESTRO: Ferro\n", texto)
        aviso = "Este terminal não está marcado como Maestro no Maestri. Se deveria ser Maestro, marque-o no canvas."
        self.assertIn(f"EQUIPE:\n{aviso}\n", texto)
        self.assertEqual(texto.count(aviso), 1)
        self.assertNotIn("FALTA conexão direta:", texto)
        self.assertNotIn("montar_magi.py", texto)

    def test_pasta_de_papel_com_e_sem_maestro_projeto(self):
        papel = self.home / ".maestri" / "maestro-gpt"
        papel.mkdir(parents=True)
        with patch.object(Path, "cwd", return_value=papel):
            codigo, texto, erro = self._executar("--marcar", explicita=False)
            self.assertEqual((codigo, texto), (2, ""))
            self.assertIn(magi_estado.ERRO_RAIZ, erro)
            self.subprocessos.assert_not_called()
            self.assertEqual(self._cursor()["seq"], 0)
            with patch.dict(os.environ, {"MAESTRO_PROJETO": str(self.raiz)}):
                codigo, texto, erro = self._executar(explicita=False)
            self.assertEqual((codigo, erro), (0, ""))
            self.assertIn(f"RAIZ: {self.raiz}", texto)

    def test_orcamento_tempo_limita_roster_e_git_lento_e_mantem_pendencia(self):
        self._evento()

        def lento_roster(*_args, **_kwargs):
            time.sleep(3)
            return None, [], [], [], ""

        def lento_rodar(*_args, **_kwargs):
            time.sleep(3)
            return None, "timed out"

        with patch.object(retomar, "diagnosticar_equipe", side_effect=lento_roster), \
             patch.object(retomar, "rodar", side_effect=lento_rodar):
            t0 = time.perf_counter()
            texto, marca = retomar.retomar(self.raiz, "Maestro GPT", "sessao-lenta", delta=True, orcamento_s=0.4)
            decorrido = time.perf_counter() - t0
        self.assertLess(decorrido, 1.2)
        self.assertIn("Equipe pendente: consulta expirou", texto)
        self.assertNotIn("Diretos:", texto)
        self.assertIsNotNone(marca)
        seq, marcas = marca
        self.assertNotIn("roster", marcas["equipe_sig"])
        self.assertEqual(marcas["roster_cache_ts"], 0)
        magi_estado.marcar_cursor(self.raiz, "Maestro GPT", "sessao-lenta", seq, **marcas)
        magi_estado.confirmar_cursor(self.raiz, "Maestro GPT", "sessao-lenta", seq)
        # Na chamada seguinte, roster/git pendentes voltam a ser consultados.
        texto2, _ = retomar.retomar(self.raiz, "Maestro GPT", "sessao-lenta", delta=True, orcamento_s=1.0)
        self.assertIn("EQUIPE:", texto2)
        self.assertIn("0123456 Commit observado", texto2)

    def test_consulta_expirada_nao_afirma_equipe_vazia(self):
        self.listagem = LISTAGEM
        pendente = "Equipe pendente: consulta expirou (não significa sem terminais; será repetida no próximo turno)."
        with patch.object(retomar, "_com_prazo", return_value=(False, None)):
            codigo, texto, erro = self._executar()
        self.assertEqual((codigo, erro), (0, ""))
        self.assertIn(f"EQUIPE:\n{pendente}\n", texto)
        self.assertNotIn("Diretos:", texto)
        self.assertNotIn("Formação:", texto)
        self.assertNotIn("nenhum terminal registrado", texto)

    def test_resposta_real_sem_cordas_mantem_diretos_e_formacao_nenhum(self):
        self.listagem = 'You:\n  - name: "Maestro GPT", maestro: true\n'
        self.equipe.write_text("| Terminal | Ferramenta |\n|---|---|\n", encoding="utf-8")
        codigo, texto, erro = self._executar()
        self.assertEqual((codigo, erro), (0, ""))
        self.assertIn("Diretos: nenhum\n", texto)
        self.assertIn("Formação: nenhum terminal registrado\n", texto)
        self.assertNotIn("Equipe pendente", texto)


if __name__ == "__main__":
    unittest.main()
