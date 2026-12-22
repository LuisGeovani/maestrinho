"""MAGI state and process-boundary regression tests."""
import builtins
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import magi_estado as estado
import magi_lock


AUXILIAR = """
import os, sys, time
from pathlib import Path
import magi_estado as e
raiz = Path(sys.argv[1])
acao = sys.argv[2]
if acao == 'segurar':
    with e.adquirir_lock(raiz, 'git', dono='filho'):
        (raiz / 'travado').touch()
        while not (raiz / 'liberar').exists():
            time.sleep(.02)
elif acao == 'diario':
    for i in range(8):
        e.append_diario(raiz, {'tipo': 'decisao', 'por': str(os.getpid()), 'resumo': str(i)})
elif acao == 'claim':
    try:
        e.claim(raiz, 'evento-42', sys.argv[3], 'MAGI-3')
    except e.ConflitoClaim:
        sys.exit(3)
elif acao == 'cair':
    original = e.escrever_atomico
    def interromper(path, texto):
        if path.name == 'diario.meta.json':
            os._exit(42)
        original(path, texto)
    e.escrever_atomico = interromper
    e.append_diario(raiz, {'tipo': 'decisao', 'por': 'filho'})
elif acao == 'emitir_sem_entregar':
    eventos = e.ler_delta(raiz, 'Casper', 'um', limite=1)
    e.marcar_cursor(raiz, 'Casper', 'um', eventos[-1]['seq'], equipe_sig='e1')
    os._exit(43)
"""

SUPERVISOR_TESTE = """
import json
import sys
import magi_lock
sys.exit(magi_lock._executar_protegido(**json.load(sys.stdin)))
"""

GIT_FALSO = """
import os, subprocess, sys, time
programa = '''
import os, time
from pathlib import Path
Path('neto.pid.tmp').write_text(str(os.getpid()), encoding='ascii')
Path('neto.pid.tmp').replace('neto.pid')
while not Path('finalizar-neto').exists():
    time.sleep(.02)
Path('neto-finalizado').touch()
'''
subprocess.Popen([sys.executable, '-c', programa], stdin=subprocess.DEVNULL)
"""


class TestMagiEstado(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._limpar_pasta, pasta)
        self.raiz = Path(pasta.name).resolve()
        self.quadro = self.raiz / ".maestri" / "quadro"
        self.ambiente = {**os.environ, "PYTHONPATH": str(SCRIPTS), "PYTHONDONTWRITEBYTECODE": "1"}

    @staticmethod
    def _limpar_pasta(pasta):
        prazo = time.monotonic() + 20
        while True:
            try:
                pasta.cleanup()
            except PermissionError as exc:
                if getattr(exc, "winerror", None) != 32 or time.monotonic() >= prazo:
                    raise
                time.sleep(.05)
            else:
                return

    def _esperar(self, condicao):
        prazo = time.monotonic() + 20
        while time.monotonic() < prazo:
            if condicao():
                return
            time.sleep(.025)
        self.fail("Condição esperada não ocorreu em 20 s.")

    def _executar(self, argv, ambiente=None):
        processo = subprocess.Popen(argv, cwd=self.raiz, env=ambiente or self.ambiente,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        self.addCleanup(self._finalizar, processo)
        return processo

    @staticmethod
    def _finalizar(processo):
        if processo.poll() is None:
            processo.kill()
        processo.wait(timeout=10)

    def _filho(self, acao, *args):
        return self._executar([sys.executable, "-c", AUXILIAR, str(self.raiz), acao, *args])

    def _evento(self):
        return {"tipo": "decisao", "por": "Casper", "resumo": "Verificação"}

    def test_resolver_git_nao_git_piso_acentos_e_pasta_de_papel(self):
        casa = self.raiz / "casa"
        papel = casa / ".maestri" / "maestro-gpt"
        piso = self.raiz / "Piso Árvore"
        sub = piso / "sub"
        papel.mkdir(parents=True)
        sub.mkdir(parents=True)
        (piso / ".maestri").mkdir()
        with patch.object(estado.Path, "home", return_value=casa), patch.dict(
                os.environ, {"MAESTRO_PROJETO": ""}):
            with self.assertRaisesRegex(ValueError, "raiz do projeto"):
                estado.resolver_raiz(cwd=papel)
            self.assertEqual(estado.resolver_raiz(piso, cwd=papel), piso)
            self.assertEqual(estado.resolver_raiz(cwd=sub), piso)
            with patch.dict(os.environ, {"MAESTRO_PROJETO": str(piso)}):
                self.assertEqual(estado.resolver_raiz(cwd=papel), piso)
            with patch.object(estado.subprocess, "run", return_value=subprocess.CompletedProcess(
                    [], 0, (str(piso) + "\n").encode("utf-8"), b"")) as git:
                self.assertEqual(estado.resolver_raiz(cwd=sub), piso)
                self.assertEqual(git.call_args.kwargs["cwd"], sub)

    def test_listagem_distingue_terminais_conectados_aninhados_e_notas(self):
        dados = estado.parsear_listagem(
            'You:\n  - name: "Casper", maestro: true\n'
            'Connected agents:\n  - name: "Melchior", maestro: true\n'
            '    ⎿ agent: "Canário"\n    ⎿ agent: "Sol"\n  - name: "Sol"\n'
            'Connected notes:\n  - name: "Nota", maestro: true\n'
        )
        self.assertEqual(dados.you, "Casper")
        self.assertTrue(dados.you_maestro)
        self.assertEqual(dados.maestros, {"Casper", "Melchior"})
        self.assertEqual(dados.diretos, {"Melchior", "Sol"})
        self.assertEqual(dados.aninhados, {"Canário"})

    def test_magi_lock_importa_sem_ctypes_no_posix_simulado(self):
        caminho = SCRIPTS / "magi_lock.py"
        codigo = compile(caminho.read_text(encoding="utf-8"), str(caminho), "exec")
        importar = builtins.__import__

        def sem_ctypes(nome, *args, **kwargs):
            if nome.split(".")[0] == "ctypes":
                raise AssertionError(f"Import Windows em POSIX: {nome}")
            return importar(nome, *args, **kwargs)

        modulo = {"__name__": "magi_lock_posix_teste", "__file__": str(caminho)}
        with patch.object(os, "name", "posix"), patch("pathlib.Path", return_value=caminho), patch.object(
                builtins, "__import__", side_effect=sem_ctypes):
            exec(codigo, modulo)
        self.assertNotIn("_JobWindows", modulo)
        self.assertTrue(callable(modulo["executar_git"]))

    def test_limpeza_da_pasta_repetida_apenas_em_winerror_32(self):
        erro = PermissionError("Pasta temporariamente em uso.")
        erro.winerror = 32
        pasta = Mock()
        pasta.cleanup.side_effect = (erro, None)
        self._limpar_pasta(pasta)
        self.assertEqual(pasta.cleanup.call_count, 2)
        negado = PermissionError("Acesso negado.")
        negado.winerror = 5
        pasta.reset_mock()
        pasta.cleanup.side_effect = negado
        with self.assertRaises(PermissionError):
            self._limpar_pasta(pasta)
        pasta.cleanup.assert_called_once()

    def test_resolver_raiz_recupera_sonda_git_e_decodifica_saida_parcial(self):
        (self.raiz / ".maestri").mkdir()
        sub = self.raiz / "sub"
        sub.mkdir()
        with patch.dict(os.environ, {"MAESTRO_PROJETO": ""}):
            for falha in (PermissionError("git inacessível"), subprocess.TimeoutExpired("git", 5)):
                with self.subTest(falha=falha), patch.object(estado.subprocess, "run", side_effect=falha):
                    self.assertEqual(estado.resolver_raiz(cwd=sub), self.raiz)
            saida = str(self.raiz).encode("utf-8") + b"/git-\xff\n"
            with patch.object(estado.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, saida)):
                self.assertEqual(estado.resolver_raiz(cwd=sub), self.raiz / "git-\ufffd")

    def test_lock_windows_contencao_crash_metadados_residuais_e_release_antigo(self):
        filho = self._filho("segurar")
        self._esperar((self.raiz / "travado").exists)
        arquivo = self.quadro / "locks" / "git.lock"
        meta = arquivo.with_suffix(".owner.json")
        self.assertEqual(estado.listar_locks(self.raiz)[0]["dono"], "filho")
        with self.assertRaises(estado.LockOcupado):
            estado.adquirir_lock(self.raiz, "git", dono="pai", timeout=.12)
        if os.name == "nt":
            self.assertIsInstance(estado.identidade_processo(filho.pid), int)
        filho.kill()
        filho.wait(timeout=10)
        if os.name == "nt":
            self.assertIsNone(estado.identidade_processo(filho.pid))
        self.assertTrue(meta.exists())
        self.assertEqual(estado.listar_locks(self.raiz), [])
        antigo = estado.adquirir_lock(self.raiz, "git", dono="antigo")
        antigo.liberar()
        with estado.adquirir_lock(self.raiz, "git", dono="novo"):
            antigo.liberar()
            self.assertEqual(estado.listar_locks(self.raiz)[0]["dono"], "novo")
        self.assertTrue(arquivo.exists())

    def test_diario_ultimo_lock_e_append_concorrente(self):
        with estado.adquirir_lock(self.raiz, "diario", dono="Casper"):
            with self.assertRaisesRegex(RuntimeError, "Ordem"):
                estado.adquirir_lock(self.raiz, "git", dono="Casper")
        filhos = [self._filho("diario") for _ in range(3)]
        self.assertEqual([filho.wait(timeout=15) for filho in filhos], [0, 0, 0])
        eventos = estado.ler_diario(self.raiz)
        self.assertEqual([evento["seq"] for evento in eventos], list(range(1, 25)))
        self.assertEqual(len({evento["por"] for evento in eventos}), 3)

    def test_expiracao_diagnostica_registra_uma_vez_sem_tomar_o_lock(self):
        with estado.adquirir_lock(self.raiz, "git", dono="Casper", ttl=-1):
            prazo = estado.datetime.fromisoformat(estado.listar_locks(self.raiz)[0]["expira_em"])
            with patch.object(estado, "datetime", wraps=estado.datetime) as relogio:
                relogio.now.return_value = prazo
                primeiro, = estado.alertar_locks_expirados(self.raiz, por="Casper")
            self.assertEqual(primeiro["tipo"], "lock_alerta")
            self.assertEqual(estado.alertar_locks_expirados(self.raiz, por="Casper"), [])
            self.assertEqual(estado.listar_locks(self.raiz)[0]["dono"], "Casper")
        self.assertEqual(estado.alertar_locks_expirados(self.raiz, por="Casper"), [])
        with patch.object(estado, "adquirir_lock") as adquirir:
            estado._lock_diario(self.raiz, "Casper")
        adquirir.assert_called_once_with(self.raiz, "diario", dono="Casper", timeout=6)

    def test_diario_recupera_fsync_antes_do_meta_e_rotacao_com_cauda_parcial(self):
        estado.append_diario(self.raiz, self._evento())
        anterior = estado.marca_diario(self.raiz)
        self.assertEqual(self._filho("cair").wait(timeout=10), 42)
        self.assertEqual(json.loads((self.quadro / "diario.meta.json").read_text())["seq"], 1)
        self.assertNotEqual(estado.marca_diario(self.raiz), anterior)
        self.assertEqual([e["seq"] for e in estado.ler_diario(self.raiz)], [1, 2])
        with (self.quadro / "diario.jsonl").open("ab") as diario:
            diario.write(b'{"seq":3')
        with self.assertWarns(RuntimeWarning), patch.object(estado, "LIMITE_ROTACAO", 2):
            terceiro = estado.append_diario(self.raiz, self._evento())
        self.assertEqual(terceiro["seq"], 3)
        self.assertEqual(len(list(self.quadro.glob("diario-*-3.jsonl"))), 1)
        self.assertEqual(next(self.quadro.glob("diario-parcial-*.bin")).read_bytes(), b'{"seq":3')
        self.assertEqual(estado.append_diario(self.raiz, self._evento())["seq"], 4)
        self.assertEqual([e["seq"] for e in estado.ler_diario(self.raiz, 1)], [2, 3, 4])

    def test_cursores_repetem_emissao_perdida_ate_confirmacao(self):
        for _ in range(3):
            estado.append_diario(self.raiz, self._evento())
        primeira = estado.ler_delta(self.raiz, "Casper", "um", limite=1)
        self.assertEqual([e["seq"] for e in primeira], [1])
        self.assertFalse((self.quadro / "cursores").exists())
        self.assertEqual(self._filho("emitir_sem_entregar").wait(timeout=10), 43)
        self.assertEqual([e["seq"] for e in estado.ler_delta(self.raiz, "Casper", "um")], [1, 2, 3])
        estado.confirmar_cursor(self.raiz, "Casper", "um", 1)
        self.assertEqual([e["seq"] for e in estado.ler_delta(self.raiz, "Casper", "um")], [2, 3])
        self.assertEqual([e["seq"] for e in estado.ler_delta(self.raiz, "Casper", "dois")], [1, 2, 3])
        with self.assertRaises(ValueError):
            estado.confirmar_cursor(self.raiz, "Casper", "um", 3)

    def test_claim_concorrente_e_handoff_confere_dono_geracao_e_expiracao(self):
        filhos = [self._filho("claim", nome) for nome in ("Melchior", "Casper")]
        self.assertEqual(sorted(filho.wait(timeout=10) for filho in filhos), [0, 3])
        atual = estado.estado_claim(self.raiz, "evento-42")
        dono = atual["dono"]
        self.assertEqual(estado.claim(self.raiz, "evento-42", dono, "MAGI-3"), atual)
        oferta = estado.oferecer_handoff(self.raiz, "evento-42", dono, 1, "Balthasar")
        self.assertEqual(oferta["geracao"], 2)
        with self.assertRaises(estado.ConflitoClaim):
            estado.aceitar_handoff(self.raiz, "evento-42", "Balthasar", 1)
        aceito = estado.aceitar_handoff(self.raiz, "evento-42", "Balthasar", 2)
        self.assertEqual(estado.aceitar_handoff(self.raiz, "evento-42", "Balthasar", 2), aceito)
        with self.assertRaises(estado.ConflitoClaim):
            estado.cancelar_handoff(self.raiz, "evento-42", dono, 2)
        estado.oferecer_handoff(self.raiz, "evento-42", "Balthasar", 2, dono, ttl=.01)
        with patch.object(estado.time, "time", return_value=time.time() + 1):
            with self.assertRaisesRegex(estado.ConflitoClaim, "expirada"):
                estado.aceitar_handoff(self.raiz, "evento-42", dono, 3)
        estado.cancelar_handoff(self.raiz, "evento-42", "Balthasar", 3)
        with self.assertRaises(estado.ConflitoClaim):
            estado.aceitar_handoff(self.raiz, "evento-42", dono, 3)

    def test_git_valida_escopo_sem_executar_git(self):
        with self.assertRaises(ValueError):
            magi_lock.executar_git(self.raiz, [["git", "add", "-A"]], dono="Casper")
        with self.assertRaises(ValueError):
            magi_lock.executar_git(self.raiz, [["git", "commit", "-am", "x"]], dono="Casper")
        self.assertEqual(magi_lock._validar_git(
            self.raiz, [["git", "add", "--", "a.txt"], ["git", "commit", "-m", "x"]], ["a.txt"],
        ), {os.path.normcase("a.txt")})

    def test_push_recusa_opcoes_destrutivas_abreviacoes_e_refspecs(self):
        for argumentos in (
            ["-f"], ["-uf"], ["--force"], ["--force-with-lease"],
            ["--force-with-lease=main:abc"], ["--delete"], ["-d"], ["--mirror"],
            ["--prune"], ["--mir"], ["--force-with-l"], ["--del"], ["origin", ":main"],
            ["origin", "+main:main"], ["--", "origin", "+main"], ["--", "origin", ":refs/heads/main"],
        ):
            with self.subTest(argumentos=argumentos), self.assertRaises(ValueError):
                magi_lock._validar_git(self.raiz, [["git", "push", *argumentos]], [])
        for argumentos in (["origin", "main"], ["-uq", "--follow-tags", "origin", "main:release"],
                           ["--dry-run", "--", "origin", "main"]):
            with self.subTest(argumentos=argumentos):
                self.assertEqual(magi_lock._validar_git(self.raiz, [["git", "push", *argumentos]], []), set())

    def test_caminho_git_normaliza_raiz_e_handoff_recusa_geracao_invalida(self):
        self.assertEqual(magi_lock._caminho_git(self.raiz / "alias" / "..", "a.txt"), "a.txt")
        for geracao in (True, False, 0, -1, 1.0, "1", None):
            with self.subTest(geracao=geracao):
                for acao in (
                    lambda: estado.oferecer_handoff(self.raiz, "pedido", "Casper", geracao, "Melchior"),
                    lambda: estado.aceitar_handoff(self.raiz, "pedido", "Melchior", geracao),
                    lambda: estado.cancelar_handoff(self.raiz, "pedido", "Casper", geracao),
                ):
                    with self.assertRaisesRegex(ValueError, "Geração"):
                        acao()
        with self.assertRaisesRegex(ValueError, "prazo"):
            estado.oferecer_handoff(self.raiz, "pedido", "Casper", 1, "Melchior", ttl=True)

    def _abrir_git_falso(self):
        filho = self.raiz / "git_falso.py"
        supervisor = self.raiz / "supervisor.py"
        filho.write_text(GIT_FALSO, encoding="utf-8")
        supervisor.write_text(SUPERVISOR_TESTE, encoding="utf-8")
        frente = self._executar([sys.executable, "-c", (
            "import sys, magi_lock; from pathlib import Path; "
            "magi_lock._SCRIPT = Path(sys.argv[1]); "
            "raise SystemExit(magi_lock._supervisor(Path.cwd(), [[sys.executable, sys.argv[2]]], 'Casper', 2))"
        ), str(supervisor), str(filho)])
        self.addCleanup((self.raiz / "finalizar-neto").touch)
        self._esperar((self.raiz / "neto.pid").exists)
        pid = json.loads((self.quadro / "git-transacao.json").read_text(encoding="utf-8"))["pid"]
        neto = int((self.raiz / "neto.pid").read_text(encoding="ascii"))
        self.addCleanup(self._encerrar_arvore_teste, pid, neto)
        return frente, pid

    def _encerrar_arvore_teste(self, supervisor, neto):
        (self.raiz / "finalizar-neto").touch()
        self._esperar(lambda: all(estado.identidade_processo(pid) is None for pid in (supervisor, neto)))

    @unittest.skipUnless(os.name == "nt", "The Windows job test requires Win32.")
    def test_morte_do_frontend_nao_libera_lock_com_neto_git_vivo(self):
        frente, supervisor = self._abrir_git_falso()
        frente.kill()
        frente.wait(timeout=10)
        with self.assertRaises(estado.LockOcupado):
            estado.adquirir_lock(self.raiz, "git", dono="concorrente", timeout=.12)
        (self.raiz / "finalizar-neto").touch()
        self._esperar((self.raiz / "neto-finalizado").exists)
        self._esperar(lambda: not (self.quadro / "git-transacao.json").exists())
        with estado.adquirir_lock(self.raiz, "git", dono="concorrente", timeout=2):
            self.assertTrue((self.raiz / "neto-finalizado").exists())
        self._esperar(lambda: estado.identidade_processo(supervisor) is None)

    @unittest.skipUnless(os.name == "nt", "The kill-on-close test requires Win32.")
    def test_morte_do_supervisor_encerra_job_e_bloqueia_nova_transacao(self):
        frente, supervisor = self._abrir_git_falso()
        marcador = self.quadro / "git-transacao.json"
        neto = int((self.raiz / "neto.pid").read_text(encoding="ascii"))
        self.assertIsNotNone(estado.identidade_processo(neto))
        # Signal a known test process, never use signal delivery as a liveness probe.
        os.kill(supervisor, signal.SIGTERM)
        self.assertNotEqual(frente.wait(timeout=10), 0)
        self._esperar(lambda: estado.identidade_processo(neto) is None)
        with self.assertRaisesRegex(ValueError, "transação Git interrompida"):
            magi_lock._executar_protegido(self.raiz, [], "concorrente", timeout=2)
        self.assertTrue(marcador.exists())

    def test_voto_conselho_vincula_mocao_por_versao_atomicamente(self):
        ev1 = estado.registrar_voto_conselho(
            self.raiz, por="Casper", rodada="DEC-1", versao=1, mocao="Alternativa A",
            irreversivel=False, votos={"Casper": "aprovar", "Melchior": "aprovar"}, resultado="aprovado",
        )
        self.assertEqual(ev1["seq"], 1)
        ev2 = estado.registrar_voto_conselho(
            self.raiz, por="Melchior", rodada="DEC-1", versao=1, mocao="Alternativa A",
            irreversivel=False, votos={"Casper": "aprovar", "Melchior": "aprovar"}, resultado="aprovado",
        )
        self.assertEqual(ev2["seq"], 2)
        with self.assertRaises(estado.ConflitoClaim):
            estado.registrar_voto_conselho(
                self.raiz, por="Balthasar", rodada="DEC-1", versao=1, mocao="Alternativa B",
                irreversivel=False, votos={"Balthasar": "aprovar"}, resultado="sem_quorum",
            )
        with self.assertRaises(estado.ConflitoClaim):
            estado.registrar_voto_conselho(
                self.raiz, por="Balthasar", rodada="DEC-1", versao=1, mocao="Alternativa A",
                irreversivel=True, votos={"Balthasar": "aprovar"}, resultado="sem_unanimidade",
            )
        ev3 = estado.registrar_voto_conselho(
            self.raiz, por="Balthasar", rodada="DEC-1", versao=2, mocao="Alternativa B",
            irreversivel=False, votos={"Balthasar": "aprovar"}, resultado="sem_quorum",
        )
        self.assertEqual(ev3["seq"], 3)

    def test_worktree_com_c_add_commit_push_remoto_bare_e_lock_unico(self):
        identidade = {f"GIT_{papel}_{campo}": valor for papel in ("AUTHOR", "COMMITTER")
                      for campo, valor in (("NAME", "Maestro"), ("EMAIL", "maestro@example.invalid"))}
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **identidade}
        remoto = self.raiz / "remoto.git"
        repo = self.raiz / "repo"
        outro_repo = self.raiz / "outro-repo"
        nao_registrada = repo / "pasta-solta"
        wt = repo / ".maestri" / "wt-rpr"
        repo.mkdir()
        outro_repo.mkdir()
        nao_registrada.mkdir(parents=True)
        with patch.dict(os.environ, env):
            subprocess.run(["git", "init", "--bare", "-q", str(remoto)], check=True, capture_output=True)
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True, capture_output=True)
            (repo / "base.txt").write_text("base\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "base.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-qm", "inicial"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "remote", "add", "origin", str(remoto)], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "init", "-q"], cwd=outro_repo, check=True, capture_output=True)
            subprocess.run(["git", "worktree", "add", "-b", "mvp-frontend", str(wt)],
                           cwd=repo, check=True, capture_output=True)
            self.addCleanup(subprocess.run, ["git", "worktree", "remove", "--force", str(wt)],
                            cwd=repo, capture_output=True)

            arquivo = wt / "app" / "pois.ts"
            arquivo.parent.mkdir(parents=True)
            arquivo.write_text("export const x = 1;\n", encoding="utf-8")

            # (a) & (c): add, commit and push in .maestri/wt-rpr via magi_lock.py -C
            self.assertEqual(magi_lock.executar_git(
                repo, [["git", "-C", ".maestri/wt-rpr", "add", "--", "app/pois.ts"]],
                dono="Melchior", caminhos=["app/pois.ts"],
            ), 0)
            self.assertEqual(magi_lock.executar_git(
                repo, [["git", "-C", ".maestri/wt-rpr", "commit", "-q", "-m", "feat: pois"]],
                dono="Melchior", caminhos=["app/pois.ts"],
            ), 0)
            self.assertEqual(magi_lock.executar_git(
                repo, [["git", "-C", ".maestri/wt-rpr", "push", "origin", "mvp-frontend"]],
                dono="Melchior",
            ), 0)
            log_remoto = subprocess.check_output(
                ["git", "--git-dir", str(remoto), "log", "-1", "--format=%s", "mvp-frontend"],
                encoding="utf-8",
            ).strip()
            self.assertEqual(log_remoto, "feat: pois")

            # Shared lock between main repo and worktree
            with estado.adquirir_lock(repo, "git", dono="Casper"):
                self.assertEqual(magi_lock.executar_git(
                    repo, [["git", "-C", ".maestri/wt-rpr", "push", "origin", "mvp-frontend"]],
                    dono="Melchior", timeout=0.1,
                ), 3)

            # (b): refused cases
            recusados = (
                (["git", "-C", str(outro_repo), "commit", "-m", "x"], []),
                (["git", "-C", "pasta-solta", "commit", "-m", "x"], []),
                (["git", "-C", "../outro-repo", "commit", "-m", "x"], []),
                (["git", "-C", ".maestri/wt-rpr", "-C", ".", "commit", "-m", "x"], []),
                (["git", "-c", "user.name=X", "commit", "-m", "x"], []),
                (["git", "--git-dir=.git", "commit", "-m", "x"], []),
                (["git", "--work-tree=.", "commit", "-m", "x"], []),
                (["git", "-C", ".maestri/wt-rpr", "push", "--force", "origin", "mvp-frontend"], []),
                (["git", "-C", ".maestri/wt-rpr", "push", "-f", "origin", "mvp-frontend"], []),
                (["git", "-C", ".maestri/wt-rpr", "push", "origin", ":mvp-frontend"], []),
                (["git", "-C", ".maestri/wt-rpr", "push", "origin", "+mvp-frontend:mvp-frontend"], []),
                (["git", "-C", ".maestri/wt-rpr", "add", "--", "../base.txt"], ["../base.txt"]),
            )
            for comando, caminhos in recusados:
                with self.subTest(comando=comando), self.assertRaises(ValueError):
                    magi_lock._validar_git(repo, [comando], caminhos)

    def test_worktree_removida_e_recriada_ou_com_git_init_e_recusada(self):
        import shutil
        identidade = {f"GIT_{papel}_{campo}": valor for papel in ("AUTHOR", "COMMITTER")
                      for campo, valor in (("NAME", "Maestro"), ("EMAIL", "maestro@example.invalid"))}
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **identidade}
        repo = self.raiz / "repo-stale"
        wt = repo / ".maestri" / "wt-velha"
        repo.mkdir()
        with patch.dict(os.environ, env):
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True, capture_output=True)
            (repo / "base.txt").write_text("base\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "base.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-qm", "inicial"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "worktree", "add", "-b", "ramo-wt", str(wt)],
                           cwd=repo, check=True, capture_output=True)

            # Case 1: deleted worktree without prune, folder recreated
            shutil.rmtree(wt)
            wt.mkdir()
            (repo / "n.txt").write_text("n\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "n.txt"], cwd=repo, check=True, capture_output=True)
            head_main = magi_lock._head_git(repo)
            with self.assertRaises(ValueError):
                magi_lock.executar_git(
                    repo, [["git", "-C", ".maestri/wt-velha", "commit", "-m", "stale"]],
                    dono="Melchior", caminhos=["n.txt"],
                )
            self.assertEqual(magi_lock._head_git(repo), head_main)

            # Case 2: same folder after git init
            subprocess.run(["git", "init", "-q", "-b", "alheio"], cwd=wt, check=True, capture_output=True)
            (wt / "a.txt").write_text("a\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "a.txt"], cwd=wt, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-qm", "alheio1"], cwd=wt, check=True, capture_output=True)
            (wt / "a.txt").write_text("a2\n", encoding="utf-8")
            subprocess.run(["git", "add", "--", "a.txt"], cwd=wt, check=True, capture_output=True)
            head_wt = magi_lock._head_git(wt)
            with self.assertRaises(ValueError):
                magi_lock.executar_git(
                    repo, [["git", "-C", ".maestri/wt-velha", "commit", "-m", "alheio2"]],
                    dono="Melchior", caminhos=["a.txt"],
                )
            self.assertEqual(magi_lock._head_git(wt), head_wt)
            self.assertEqual(magi_lock._head_git(repo), head_main)


if __name__ == "__main__":
    unittest.main()

