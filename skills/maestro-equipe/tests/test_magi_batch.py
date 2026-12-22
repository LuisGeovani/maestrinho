"""Process-boundary coverage for batch locks, role folders and journal."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import maestri_batch as batch
from magi_estado import ERRO_RAIZ, ler_diario, listar_locks


FAKE = r"""
import json
import os
from pathlib import Path
import sys

root = Path(os.environ["MAESTRO_PROJETO"])
assert Path.cwd() == root, Path.cwd()
cmd = sys.argv[1:]
if cmd == ["list"]:
    print(f'You:\n  - name: "{os.environ["BATCH_OWNER"]}", maestro: true')
    print('Connected agents:\n  - name: "Alpha"\n  - name: "Beta"')
elif cmd[0] == "check":
    print("> ")
elif cmd[:2] == ["ask", "--batch"]:
    lote = json.loads(cmd[2])
    for terminal in lote:
        (root / f'{os.environ["BATCH_RUN"]}.{terminal}.sent').touch()
    print(json.dumps([{"name": terminal, "output": "ok"} for terminal in lote]))
else:
    raise AssertionError(cmd)
"""

LAUNCHER = r"""
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

sys.path.insert(0, sys.argv.pop(1))
fake = sys.argv.pop(1)
import maestri_batch as batch

run = subprocess.run
def run_cli(args, **kwargs):
    if args[0] == "<fake maestri>":
        args = [sys.executable, fake, *args[1:]]
    return run(args, **kwargs)

def preflight(exe, terminal):
    held = {item["recurso"]: item for item in batch.listar_locks(Path.cwd())}
    assert held[batch.recurso_terminal(terminal)]["pid"] == os.getpid(), held
    assert any(item["pid"] == os.getpid() and resource.startswith("rodada-")
               for resource, item in held.items()), held

def wait_report(exe, reports, *args, **kwargs):
    terminal, (report, _) = next(iter(reports.items()))
    if terminal == os.environ.get("BATCH_HOLD"):
        started = Path(f'{os.environ["BATCH_RUN"]}.{terminal}.waiting')
        started.touch()
        deadline = time.monotonic() + 25
        while not started.with_suffix(".release").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
    report.write_text("STATUS: pronto\n", encoding="utf-8")
    return set()

# Keep timeouts short only for process fixtures. Real lock acquisition is used.
batch.ESPERA_LOCK_TERMINAL = 0.4
with (patch.object(batch, "maestri_exe", return_value="<fake maestri>"),
      patch.object(batch.subprocess, "run", side_effect=run_cli),
      patch.object(batch, "ler_cotas", return_value=([], [])),
      patch.object(batch, "esperar_pronto", side_effect=preflight),
      patch.object(batch, "garantir_effort", side_effect=lambda exe, agent, cli, level: ("> ", level)),
      patch.object(batch, "esperar_terminar", side_effect=wait_report)):
    sys.exit(batch.main())
"""


class TestBatchProcesses(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="magi batch ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "projeto com acento é"
        self.dispatches = self.root / ".maestri" / "despachos"
        self.dispatches.mkdir(parents=True)
        self.home = self.base / "home"
        self.role = self.home / ".maestri" / "maestro-gpt"
        self.role.mkdir(parents=True)
        self.scripts = Path(__file__).resolve().parents[1] / "scripts"
        self.fake = self.base / "fake_maestri.py"
        self.fake.write_text(FAKE, encoding="utf-8")
        self.launcher = self.base / "launcher.py"
        self.launcher.write_text(LAUNCHER, encoding="utf-8")

    def test_registro_lideres_concorrente_preserva_50_chaves_e_leituras(self):
        registro = {"id": "LID-1", "equipe": ["Autor"], "orcamento": 40}
        self.assertIsNone(batch.registrar_lideres(
            self.root, {"Lider": registro}, dono="Maestro", rodada="Inicial",
        ))
        sub = self.dispatches / "LID-1-sub.md"
        sub.write_text("### Autor | T1\nTamanho: P\nRoteamento: Sol medium\n", encoding="utf-8")
        script = self.scripts / "maestri_batch.py"
        autorizar = batch.autorizador_sub(
            self.root, {"Lider": registro}, lambda _: ("GPT", "Codex", "sol"), None,
        )
        escritor = """
from pathlib import Path
import sys
import time
sys.path.insert(0, sys.argv[1])
from maestri_batch import registrar_lideres
from magi_estado import adquirir_lock, recurso_rodada, recurso_terminal

raiz, nome = Path(sys.argv[2]), sys.argv[3]
with adquirir_lock(raiz, recurso_rodada(nome), dono=nome, rodada=nome):
    with adquirir_lock(raiz, recurso_terminal(nome), dono=nome, rodada=nome):
        (raiz / f"{nome}.ready").touch()
        limite = time.monotonic() + 15
        while not (raiz / "ler-e-gravar").exists():
            assert time.monotonic() < limite, "reader did not start"
            time.sleep(0.01)
        for i in range(25):
            chave = f"{nome}-{i}"
            erro = registrar_lideres(
                raiz, {chave: {"id": chave, "equipe": ["Autor"], "orcamento": 40}},
                dono=nome, rodada=nome,
            )
            assert erro is None, erro
            time.sleep(0.01)
"""
        processos = []
        for nome in ("Casper", "Melchior"):
            proc = subprocess.Popen(
                [sys.executable, "-c", escritor, str(self.scripts), str(self.root), nome],
                cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            self.addCleanup(self.stop, proc)
            processos.append(proc)
            self.wait_marker(f"{nome}.ready", proc)

        (self.root / "ler-e-gravar").touch()
        completos = range(1, 51)
        vistos = set()
        prazo = time.monotonic() + 20
        caminho = self.root / ".maestri" / "lideres.json"
        while any(proc.poll() is None for proc in processos):
            self.assertLess(time.monotonic(), prazo)
            self.assertEqual(batch.ler_lider_sub(self.root, "Lider", sub), ({"Autor"}, 40))
            self.assertTrue(autorizar("Lider", "LID-1", str(script)))
            vistos.add(len(batch._ler_registros_lideres(caminho)))
            time.sleep(0.01)
        for proc in processos:
            self.result(proc, 0)

        self.assertTrue(vistos.intersection(completos), vistos)
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        self.assertEqual(set(dados), {"Lider"} | {f"{nome}-{i}" for nome in ("Casper", "Melchior") for i in range(25)})
        self.assertEqual(dados["Lider"], registro)

    def start(self, round_id, *terminals, run=None, owner="Casper", hold="", root=True):
        run = run or round_id
        path = self.dispatches / f"{round_id}.md"
        if not path.exists():
            tasks = ", ".join(f"{round_id}-{terminal} (autoria, {terminal}, GPT)" for terminal in terminals)
            relation = (f"Paralelo: {', '.join(f'{round_id}-{terminal}' for terminal in terminals)}"
                        if len(terminals) > 1 else "Única: one target")
            plan = f"## Plano\nPedido: teste\nTarefas: {tasks}\n{relation}\nConjunto: teste\n"
            path.write_text(plan + "".join(
                f"### {terminal} | {round_id}-{terminal}\nTamanho: P\nRoteamento: Luna low\nPronto quando: feito.\nAção: teste\n"
                for terminal in terminals
            ), encoding="utf-8")
        env = {**os.environ, "USERPROFILE": str(self.home), "HOME": str(self.home),
               "BATCH_RUN": run, "BATCH_OWNER": owner, "BATCH_HOLD": hold, "PYTHONIOENCODING": "utf-8"}
        env.pop("MAESTRO_PROJETO", None)
        if root:
            env["MAESTRO_PROJETO"] = str(self.root)
        args = [sys.executable, str(self.launcher), str(self.scripts), str(self.fake),
                str(path.relative_to(self.root))]
        if not hold:
            args.append("--sem-rodape")
        proc = subprocess.Popen(args, cwd=self.role, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, encoding="utf-8")
        self.addCleanup(self.stop, proc)
        return proc

    @staticmethod
    def stop(proc):
        if proc.poll() is None:
            proc.kill()
        proc.communicate(timeout=10)

    def result(self, proc, code):
        out, _ = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, code, out)
        return out

    def wait_marker(self, marker, proc):
        until = time.monotonic() + 12
        while time.monotonic() < until:
            if (self.root / marker).exists():
                return
            if proc.poll() is not None:
                out, _ = proc.communicate()
                self.fail(f"Batch exited before {marker}: {out}")
            time.sleep(0.02)
        self.fail(f"Missing marker: {marker}")

    def test_busy_terminal_names_owner_and_round_while_other_terminal_sends(self):
        first = self.start("R1", "Alpha", hold="Alpha")
        self.wait_marker("R1.Alpha.waiting", first)
        duplicate = self.start("R1", run="duplicate", owner="Melchior")
        self.assertIn("rodada-r1 (Casper)", self.result(duplicate, 2))
        second = self.start("R2", "Alpha", "Beta", owner="Melchior")
        out = self.result(second, 1)
        self.assertIn("Alpha (R2-Alpha): NÃO ENVIADO", out)
        self.assertIn("terminal-alpha (Casper). Rodada: R1.", out)
        self.assertFalse((self.root / "R2.Alpha.sent").exists())
        self.assertFalse((self.root / "duplicate.Alpha.sent").exists())
        self.assertTrue((self.root / "R2.Beta.sent").exists())
        self.assertIsNone(first.poll())

    def test_terminal_is_released_after_its_own_queue(self):
        first = self.start("R1", "Alpha", "Beta", hold="Beta")
        self.wait_marker("R1.Beta.waiting", first)
        self.wait_marker("R1.Alpha.sent", first)
        second = self.start("R2", "Alpha", owner="Melchior")
        self.result(second, 0)
        self.assertTrue((self.root / "R2.Alpha.sent").exists())
        self.assertIsNone(first.poll())
        (self.root / "R1.Beta.release").touch()
        self.result(first, 0)

    def test_killed_batch_releases_terminal_and_round(self):
        first = self.start("R1", "Alpha", hold="Alpha")
        self.wait_marker("R1.Alpha.waiting", first)
        self.assertEqual({item["recurso"] for item in listar_locks(self.root)}, {"rodada-r1", "terminal-alpha"})
        self.stop(first)
        self.assertEqual(listar_locks(self.root), [])
        retry = self.start("R1", run="retry", owner="Melchior")
        self.result(retry, 0)
        self.assertTrue((self.root / "retry.Alpha.sent").exists())
        events = ler_diario(self.root)
        self.assertEqual([item["tipo"] for item in events], ["despacho", "despacho", "retorno"])
        self.assertNotEqual(events[0]["tentativa"], events[1]["tentativa"])
        self.assertEqual(events[1]["tentativa"], events[2]["tentativa"])
        self.assertEqual({item["rodada"] for item in events}, {"R1"})
        self.assertIn(events[2]["tentativa"], (self.root / ".maestri" / "alertas.log").read_text(encoding="utf-8"))

    def test_role_folder_requires_root_and_resolves_relative_dispatch(self):
        self.assertEqual(self.result(self.start("R1", "Alpha", root=False), 2).strip(), ERRO_RAIZ)
        self.assertFalse((self.root / ".maestri" / "quadro").exists())
        self.result(self.start("R1"), 0)
        self.assertTrue((self.root / "R1.Alpha.sent").exists())

    def test_journal_failure_warns_but_sends(self):
        journal = self.root / ".maestri" / "quadro" / "diario.jsonl"
        journal.mkdir(parents=True)
        out = self.result(self.start("R1", "Alpha"), 0)
        self.assertIn("aviso: diário MAGI (despacho, R1-Alpha)", out)
        self.assertIn("aviso: diário MAGI (retorno, R1-Alpha)", out)
        self.assertTrue((self.root / "R1.Alpha.sent").exists())


if __name__ == "__main__":
    unittest.main()
