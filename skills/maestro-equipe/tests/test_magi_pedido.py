"""Testes para scripts/magi_pedido.py (claim, handoff, voto do Conselho e estado)."""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import magi_estado as estado
import magi_pedido as pedido


def _listagem(you: str, *, you_maestro: bool = True, conectados: tuple[tuple[str, bool], ...] = ()) -> str:
    marca_you = ", maestro: true" if you_maestro else ""
    linhas = ["You:", f'  - name: "{you}"{marca_you}', "Connected agents:"]
    for nome, eh_maestro in conectados:
        marca = ", maestro: true" if eh_maestro else ""
        linhas.append(f'  - name: "{nome}"{marca}')
    return "\n".join(linhas) + "\n"


class TestMagiPedido(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="magi pedido ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.raiz = self.base / "projeto com acento é"
        self.raiz.mkdir()
        self.script = Path(__file__).resolve().parents[1] / "scripts" / "magi_pedido.py"

    def _rodar(self, argv: list[str], listagem: str | None = None, rc: int = 0) -> tuple[int, list[str], list[str]]:
        def runner(raiz_arg: Path):
            self.assertEqual(raiz_arg, self.raiz)
            return rc, listagem or "", ""

        return pedido.executar(["--raiz", str(self.raiz), *argv], runner=runner)

    def test_ciclo_assumir_oferecer_aceitar_cancelar_e_estado_somente_leitura(self):
        # estado antes de qualquer registro: somente leitura (não cria .maestri)
        code, out, err = pedido.executar(["--raiz", str(self.raiz), "estado", "MAGI-1"])
        self.assertEqual(code, 0, err)
        self.assertEqual(out, ["Estado de MAGI-1: sem registro."])
        self.assertFalse((self.raiz / ".maestri").exists())

        list_casper = _listagem("Casper", conectados=[("Melchior", True), ("Balthasar", True), ("Sol", False)])
        list_melchior = _listagem("Melchior", conectados=[("Casper", True), ("Balthasar", True)])

        code, out, err = self._rodar(["assumir", "MAGI-1"], list_casper)
        self.assertEqual(code, 0, err)
        self.assertIn("Assumido MAGI-1 por Casper (geração 1", out[0])

        code, out, err = self._rodar(["oferecer", "MAGI-1", "--para", "Melchior"], list_casper)
        self.assertEqual(code, 0, err)
        esperado = 'maestri ask "Melchior" "MAGI-1 handoff g2 Casper -> Melchior: .maestri/quadro/diario.jsonl"'
        self.assertEqual(out, [esperado])
        msg_interna = out[0].split('" "', 1)[1][:-1]
        self.assertNotIn('"', msg_interna)
        self.assertNotIn("\\", msg_interna)

        # Cancelar na geração 2 e oferecer novamente
        code, out, err = self._rodar(["cancelar", "MAGI-1", "--geracao", "2"], list_casper)
        self.assertEqual(code, 0, err)
        self.assertIn("Cancelado handoff de MAGI-1 por Casper (geração 2", out[0])

        code, out, err = self._rodar(["oferecer", "MAGI-1", "--para", "Melchior"], list_casper)
        self.assertEqual(code, 0, err)
        self.assertIn("MAGI-1 handoff g3 Casper -> Melchior:", out[0])

        # Aceitar e repetir aceite da mesma geração (no-op)
        code, out1, err = self._rodar(["aceitar", "MAGI-1", "--geracao", "3"], list_melchior)
        self.assertEqual(code, 0, err)
        self.assertIn("Aceito MAGI-1 por Melchior (geração 3", out1[0])

        code, out2, err = self._rodar(["aceitar", "MAGI-1", "--geracao", "3"], list_melchior)
        self.assertEqual(code, 0, err)
        self.assertEqual(out1, out2)

        code, out, err = pedido.executar(["--raiz", str(self.raiz), "estado", "MAGI-1"])
        self.assertEqual(code, 0, err)
        self.assertIn("handoff_aceite | dono=Melchior | geração=3", out[0])

    def test_recusa_produtor_e_destino_desconhecido_ou_nao_maestro(self):
        list_prod = _listagem("Sol", you_maestro=False, conectados=[("Casper", True)])
        code, _, err = self._rodar(["assumir", "MAGI-2"], list_prod)
        self.assertEqual(code, 2)
        self.assertIn("apenas um terminal marcado como Maestro", err[0])
        self.assertFalse((self.raiz / ".maestri" / "quadro" / "diario.jsonl").exists())

        list_casper = _listagem("Casper", conectados=[("Melchior", True), ("Sol", False)])
        self._rodar(["assumir", "MAGI-2"], list_casper)

        for destino in ("Desconhecido", "Sol", "Casper"):
            with self.subTest(destino=destino):
                code, _, err = self._rodar(["oferecer", "MAGI-2", "--para", destino], list_casper)
                self.assertEqual(code, 2)
                self.assertIn("destino", err[0])

    def test_oferta_expirada_retorna_conflito_3(self):
        list_casper = _listagem("Casper", conectados=[("Melchior", True)])
        list_melchior = _listagem("Melchior", conectados=[("Casper", True)])
        self._rodar(["assumir", "MAGI-3"], list_casper)
        with patch.object(estado.time, "time", return_value=1000.0):
            code, _, err = self._rodar(["oferecer", "MAGI-3", "--para", "Melchior"], list_casper)
            self.assertEqual(code, 0, err)
        with patch.object(estado.time, "time", return_value=2000.0):
            code, _, err = self._rodar(["aceitar", "MAGI-3", "--geracao", "2"], list_melchior)
            self.assertEqual(code, 3)
            self.assertIn("expirada", err[0])

    def test_dois_processos_aceitando_mesma_oferta_apenas_um_dono(self):
        list_casper = _listagem("Casper", conectados=[("Melchior", True), ("Balthasar", True)])
        self._rodar(["assumir", "MAGI-4"], list_casper)
        code, _, err = self._rodar(["oferecer", "MAGI-4", "--para", "Melchior"], list_casper)
        self.assertEqual(code, 0, err)

        fake = self.base / "fake_maestri.py"
        fake.write_text(
            "import os, sys\n"
            "if sys.argv[1:] == ['list']:\n"
            "    print('You:')\n"
            "    print(f'  - name: \"{os.environ[\"WHO\"]}\", maestro: true')\n"
            "    print('Connected agents:')\n"
            "    print('  - name: \"Casper\", maestro: true')\n"
            "    print('  - name: \"Melchior\", maestro: true')\n"
            "    print('  - name: \"Balthasar\", maestro: true')\n",
            encoding="utf-8",
        )
        procs = []
        for who in ("Melchior", "Balthasar"):
            bindir = self.base / f"bin_{who}"
            bindir.mkdir()
            bat = bindir / "maestri.cmd"
            bat.write_text(f'@echo off\n"{sys.executable}" "{fake}" %*\n', encoding="utf-8")
            env = {
                **os.environ,
                "WHO": who,
                "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}",
                "PYTHONIOENCODING": "utf-8",
            }
            env.pop("MAESTRO_PROJETO", None)
            p = subprocess.Popen(
                [sys.executable, str(self.script), "--raiz", str(self.raiz), "aceitar", "MAGI-4", "--geracao", "2"],
                cwd=self.raiz, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
            )
            procs.append((who, p))

        resultados = {who: (p.wait(timeout=15), *p.communicate()) for who, p in procs}
        self.assertEqual(resultados["Melchior"][0], 0, resultados["Melchior"])
        self.assertEqual(resultados["Balthasar"][0], 3, resultados["Balthasar"])
        self.assertEqual(estado.estado_claim(self.raiz, "MAGI-4")["dono"], "Melchior")

    def test_voto_conselho_reversivel_irreversivel_e_validacoes(self):
        list_casper = _listagem("Casper", conectados=[("Melchior", True), ("Balthasar", True), ("Sol", False)])

        # Reversível 2 de 3 aprovar -> aprovado
        code, out, err = self._rodar([
            "voto", "DEC-1", "--versao", "1", "--mocao", "Trocar lock",
            "--voto", "Casper=aprovar", "--voto", "Melchior=aprovar", "--voto", "Balthasar=rejeitar",
        ], list_casper)
        self.assertEqual(code, 0, err)
        self.assertIn("Resultado: aprovado (2/3 aprovar).", out[0])

        # Reversível 1 de 3 aprovar -> sem quórum
        code, out, err = self._rodar([
            "voto", "DEC-2", "--versao", "1", "--mocao", "Adiar",
            "--voto", "Casper=aprovar", "--voto", "Melchior=rejeitar", "--voto", "Balthasar=ausente",
        ], list_casper)
        self.assertEqual(code, 0, err)
        self.assertIn("sem quórum (1/3 aprovar; exige 2 de 3)", out[0])

        # Irreversível 2 de 3 -> sem unanimidade, exige usuário
        code, out, err = self._rodar([
            "voto", "DEC-3", "--versao", "1", "--mocao", "Apagar legado",
            "--voto", "Casper=aprovar", "--voto", "Melchior=aprovar", "--voto", "Balthasar=rejeitar",
            "--irreversivel",
        ], list_casper)
        self.assertEqual(code, 0, err)
        self.assertIn("sem unanimidade (2/3 aprovar; exige 3 de 3 e aprovação explícita do usuário)", out[0])

        # Irreversível 3 de 3 -> unanimidade, mas ainda exige aprovação do usuário
        code, out, err = self._rodar([
            "voto", "DEC-3", "--versao", "2", "--mocao", "Apagar legado",
            "--voto", "Casper=aprovar", "--voto", "Melchior=aprovar", "--voto", "Balthasar=aprovar",
            "--irreversivel",
        ], list_casper)
        self.assertEqual(code, 0, err)
        self.assertIn("unanimidade 3/3 aprovar; aprovação explícita do usuário ainda é obrigatória.", out[0])

        # Eleitor repetido, não-Maestro, formato inválido e >3 votos -> exit 2
        for bad in (
            ["--voto", "Casper=aprovar", "--voto", "Casper=rejeitar"],
            ["--voto", "Sol=aprovar"],
            ["--voto", "Casper"],
            ["--voto", "Casper=talvez"],
            ["--voto", "Casper=aprovar", "--voto", "Melchior=aprovar",
             "--voto", "Balthasar=aprovar", "--voto", "Outro=aprovar"],
        ):
            with self.subTest(bad=bad):
                code, _, err = self._rodar(["voto", "DEC-4", "--versao", "1", "--mocao", "X", *bad], list_casper)
                self.assertEqual(code, 2)
                self.assertTrue(err)

    def test_pasta_de_papel_sem_raiz_recusa_com_codigo_2(self):
        home = self.base / "home"
        role = home / ".maestri" / "maestro-gpt"
        role.mkdir(parents=True)
        env = {**os.environ, "USERPROFILE": str(home), "HOME": str(home)}
        env.pop("MAESTRO_PROJETO", None)
        proc = subprocess.run(
            [sys.executable, str(self.script), "estado", "MAGI-1"],
            cwd=role, env=env, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("ERRO: raiz do projeto não resolvida", proc.stderr)

    def test_gramatica_ids_e_nomes_recusa_caracteres_inseguros_antes_de_gravar(self):
        list_ok = _listagem("Maestro José_1.2-a", conectados=[("Melchior", True)])
        code, _, err = self._rodar(["assumir", "P_1.2-a"], list_ok)
        self.assertEqual(code, 0, err)

        for bad_id in ("$DOLLAR", "`TICK`", "SEMI;", 'id"aspas', "id\\barra", "id espaco", "id\nx", "-hifen", "a" * 65):
            for cmd in (["assumir", bad_id], ["estado", bad_id]):
                with self.subTest(bad_id=bad_id, cmd=cmd[0]):
                    code, _, err = self._rodar(cmd, list_ok)
                    self.assertEqual(code, 2)
                    self.assertTrue(err[0].startswith("ERRO:"), err)

        for bad_nome in ("Casper$x", "Casper`x", "Casper;x", 'Casper"x', "Casper\\x"):
            with self.subTest(bad_nome=bad_nome):
                code, _, err = self._rodar(["oferecer", "P_1.2-a", "--para", bad_nome], list_ok)
                self.assertEqual(code, 2)
                self.assertIn("inválido", err[0])

    def test_segunda_linha_you_sem_conexao_direta_nao_pode_votar(self):
        listagem_forjada = (
            'You:\n  - name: "Casper", maestro: true\n  - name: "Fantasma", maestro: true\n'
            'Connected agents:\n  - name: "Melchior", maestro: true\n'
        )
        code, _, err = self._rodar([
            "voto", "DEC-FORJADO", "--versao", "1", "--mocao", "Teste",
            "--voto", "Casper=aprovar", "--voto", "Fantasma=aprovar",
        ], listagem_forjada)
        self.assertEqual(code, 2)
        self.assertIn("mais de um terminal na seção You:", err[0])
        self.assertFalse((self.raiz / ".maestri" / "quadro" / "diario.jsonl").exists())

    def test_listagem_real_sem_flag_nos_pares_aceita_maestros_diretos_e_recusa_sem_corda_ou_produtor(self):
        listagem_real = (
            'You:\n  - name: "Maestro", maestro: true\n\n'
            'Connected agents:\n'
            '  - name: "Cinza", role: "Cinza"\n'
            '    ⎿ agent: "Lua"\n'
            '    ⎿ agent: "Sol"\n'
            '    ⎿ agent: "Maestro Gemini"\n'
            '    ⎿ agent: "Maestro GPT"\n'
            '  - name: "Maestro Gemini"\n'
            '    ⎿ agent: "Brasa"\n'
            '    ⎿ agent: "Maestro GPT"\n'
            '  - name: "Maestro GPT"\n'
            '    ⎿ agent: "Brasa"\n'
            '    ⎿ agent: "Maestro Gemini"\n'
        )
        code, out, err = self._rodar(["assumir", "MAGI-REAL"], listagem_real)
        self.assertEqual(code, 0, err)
        code, out, err = self._rodar(["oferecer", "MAGI-REAL", "--para", "Maestro GPT"], listagem_real)
        self.assertEqual(code, 0, err)
        self.assertEqual(
            out,
            ['maestri ask "Maestro GPT" "MAGI-REAL handoff g2 Maestro -> Maestro GPT: .maestri/quadro/diario.jsonl"'],
        )
        code, out, err = self._rodar([
            "voto", "DEC-REAL", "--versao", "1", "--mocao", "Seguir",
            "--voto", "Maestro=aprovar", "--voto", "Maestro Gemini=aprovar", "--voto", "Maestro GPT=aprovar",
        ], listagem_real)
        self.assertEqual(code, 0, err)
        self.assertIn("aprovado (3/3 aprovar)", out[0])

        for produtor in ("Cinza", "Lua", "Sol", "Brasa"):
            with self.subTest(produtor=produtor):
                c1, _, e1 = self._rodar(["oferecer", "MAGI-REAL", "--para", produtor], listagem_real)
                self.assertEqual(c1, 2)
                self.assertIn("destino", e1[0])
                c2, _, e2 = self._rodar([
                    "voto", "DEC-REAL", "--versao", "2", "--mocao", "Produtor",
                    "--voto", f"{produtor}=aprovar",
                ], listagem_real)
                self.assertEqual(c2, 2)
                self.assertIn("não é um Maestro diretamente conectado", e2[0])

        sem_corda = (
            'You:\n  - name: "Maestro", maestro: true\n'
            'Connected agents:\n'
            '  - name: "Cinza", role: "Cinza"\n'
            '    ⎿ agent: "Maestro Gemini"\n'
        )
        c3, _, e3 = self._rodar(["oferecer", "MAGI-REAL", "--para", "Maestro Gemini"], sem_corda)
        self.assertEqual(c3, 2)
        self.assertIn("destino", e3[0])
        c4, _, e4 = self._rodar([
            "voto", "DEC-REAL", "--versao", "2", "--mocao", "Sem corda",
            "--voto", "Maestro Gemini=aprovar",
        ], sem_corda)
        self.assertEqual(c4, 2)
        self.assertIn("não é um Maestro diretamente conectado", e4[0])

    def test_erros_em_portugues_ajuda_e_diario_invalido_sem_traceback(self):
        code, out, err = pedido.executar(["--help"])
        self.assertEqual(code, 0, err)
        ajuda = "\n".join(out)
        self.assertIn("uso:", ajuda)
        self.assertIn("opções:", ajuda)
        self.assertIn("mostra esta ajuda e sai", ajuda)
        self.assertNotIn("usage:", ajuda)

        for bad_args, snippet in (
            (["aceitar", "MAGI-1", "--geracao", "texto"], "valor inteiro inválido"),
            (["inexistente"], "escolha entre"),
            (["assumir", "MAGI-1", "--opcao-ruim"], "argumentos não reconhecidos"),
        ):
            with self.subTest(bad_args=bad_args):
                code, _, err = pedido.executar(["--raiz", str(self.raiz), *bad_args])
                self.assertEqual(code, 2)
                self.assertTrue(err[0].startswith("ERRO:"), err)
                self.assertIn(snippet, err[0])
                self.assertNotIn("choose from", err[0])

        with patch.object(pedido, "ler_diario", side_effect=PermissionError(13, "Permission denied")):
            code, _, err = pedido.executar(["--raiz", str(self.raiz), "estado", "MAGI-1"])
        self.assertEqual(code, 2)
        self.assertIn("sem permissão de acesso", err[0])
        self.assertNotIn("Permission denied", err[0])
        self.assertNotIn("Traceback", "\n".join(err))

        diario = self.raiz / ".maestri" / "quadro" / "diario.jsonl"
        (self.raiz / ".maestri" / "quadro" / "locks").mkdir(parents=True)
        (self.raiz / ".maestri" / "quadro" / "locks" / "diario.lock").touch()
        for corrompido in ('{"seq": 1}\n', "123\n", "{invalido\n"):
            diario.write_text(corrompido, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(self.script), "--raiz", str(self.raiz), "estado", "MAGI-1"],
                cwd=self.raiz, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("registro inválido no diário", proc.stderr.casefold())
            self.assertNotIn("Traceback", proc.stderr)

        list_casper = _listagem("Casper", conectados=[("Melchior", True)])
        with patch.object(pedido, "claim", side_effect=estado.LockOcupado("ocupado")):
            code, _, err = self._rodar(["assumir", "MAGI-LOCK"], list_casper)
        self.assertEqual(code, 3)
        self.assertIn("ocupado", err[0])

    def test_voto_vincula_mocao_e_irreversibilidade_por_versao_e_recusa_conflito_entre_processos(self):
        list_casper = _listagem("Casper", conectados=[("Melchior", True), ("Balthasar", True)])
        code, _, err = self._rodar([
            "voto", "DEC-M", "--versao", "1", "--mocao", "Alternativa A",
            "--voto", "Casper=aprovar", "--voto", "Melchior=aprovar", "--irreversivel",
        ], list_casper)
        self.assertEqual(code, 0, err)

        code, _, err = self._rodar([
            "voto", "DEC-M", "--versao", "1", "--mocao", "Alternativa B",
            "--voto", "Casper=aprovar", "--voto", "Melchior=aprovar", "--irreversivel",
        ], list_casper)
        self.assertEqual(code, 3)
        self.assertIn("outra moção ou classificação", err[0])

        # Mesma moção e mesma versão reclassificada de irreversível para reversível -> conflito!
        code, _, err = self._rodar([
            "voto", "DEC-M", "--versao", "1", "--mocao", "Alternativa A",
            "--voto", "Casper=aprovar", "--voto", "Melchior=aprovar",
        ], list_casper)
        self.assertEqual(code, 3)
        self.assertIn("outra moção ou classificação", err[0])

        code, out, err = pedido.executar(["--raiz", str(self.raiz), "estado", "DEC-M"])
        self.assertEqual(code, 0, err)
        self.assertIn("irreversível", out[0])
        self.assertIn("moção=Alternativa A", out[0])

        # Dois processos concorrentes submetendo moções diferentes para a mesma versão
        fake = self.base / "fake_maestri_voto.py"
        fake.write_text(
            "import os, sys\n"
            "if sys.argv[1:] == ['list']:\n"
            "    print('You:')\n"
            "    print(f'  - name: \"{os.environ[\"WHO\"]}\", maestro: true')\n"
            "    print('Connected agents:')\n"
            "    print('  - name: \"Casper\", maestro: true')\n"
            "    print('  - name: \"Melchior\", maestro: true')\n",
            encoding="utf-8",
        )
        procs = []
        for who, mocao in (("Casper", "Mocao Um"), ("Melchior", "Mocao Dois")):
            bindir = self.base / f"vbin_{who}"
            bindir.mkdir()
            bat = bindir / "maestri.cmd"
            bat.write_text(f'@echo off\n"{sys.executable}" "{fake}" %*\n', encoding="utf-8")
            env = {
                **os.environ,
                "WHO": who,
                "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}",
                "PYTHONIOENCODING": "utf-8",
            }
            env.pop("MAESTRO_PROJETO", None)
            p = subprocess.Popen(
                [
                    sys.executable, str(self.script), "--raiz", str(self.raiz),
                    "voto", "DEC-RACE", "--versao", "1", "--mocao", mocao,
                    "--voto", "Casper=aprovar", "--voto", "Melchior=aprovar",
                ],
                cwd=self.raiz, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
            )
            procs.append((who, mocao, p))

        res = [(who, mocao, p.wait(timeout=15), *p.communicate()) for who, mocao, p in procs]
        codigos = sorted(item[2] for item in res)
        self.assertEqual(codigos, [0, 3], res)
        vencedora = next(item[1] for item in res if item[2] == 0)
        gravados = [e for e in estado.ler_diario(self.raiz) if e.get("rodada") == "DEC-RACE"]
        self.assertEqual(len(gravados), 1)
        self.assertEqual(gravados[0]["mocao"], vencedora)


if __name__ == "__main__":
    unittest.main()
