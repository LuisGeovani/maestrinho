import io
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import grafo

GRAFO_PY = Path(__file__).resolve().parents[1] / "scripts" / "grafo.py"


class TestGrafo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def _criar_fake_graphify(self, bin_dir: Path, log_path: Path, *, sleep_seg: float = 0.0) -> None:
        bin_dir.mkdir(parents=True, exist_ok=True)
        py_script = bin_dir / "fake_graphify.py"
        py_script.write_text(
            "import sys, time\n"
            f"if {sleep_seg} > 0: time.sleep({sleep_seg})\n"
            "print('fake graphify ok', flush=True)\n"
            f"with open({str(log_path)!r}, 'a', encoding='utf-8') as f:\n"
            "    f.write(' '.join(sys.argv[1:]) + '\\n')\n",
            encoding="utf-8",
        )
        if os.name == "nt":
            cmd = bin_dir / "graphify.cmd"
            cmd.write_text(f'@echo off\nchcp 65001 >nul\n"{sys.executable}" "{py_script}" %*\n', encoding="utf-8")
        else:
            sh = bin_dir / "graphify"
            sh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py_script}" "$@"\n', encoding="utf-8", newline="\n")
            os.chmod(sh, stat.S_IRWXU)

    def test_atualizar_preserva_bytes_graphifyignore_e_aceita_espacos_cifrao_crase(self):
        proj = self.base / "proj $foo `bar`"
        proj.mkdir()
        original = b"# custom\r\n.maestri/\r\ndist/\r\n"
        (proj / ".graphifyignore").write_bytes(original)
        bin_dir = self.base / "bin"
        log_path = self.base / "calls.log"
        self._criar_fake_graphify(bin_dir, log_path)

        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
        with patch.dict(os.environ, env, clear=True), redirect_stdout(io.StringIO()):
            self.assertEqual(grafo.atualizar(proj), 0)
            self.assertEqual(grafo.atualizar(proj), 0)

        novo_bytes = (proj / ".graphifyignore").read_bytes()
        self.assertTrue(novo_bytes.startswith(original))
        self.assertEqual(novo_bytes.decode("utf-8").splitlines().count(".maestri/"), 1)
        self.assertEqual(novo_bytes.decode("utf-8").splitlines().count("node_modules/"), 1)
        self.assertEqual(novo_bytes.decode("utf-8").splitlines().count(".godot/"), 1)

        chamadas = log_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(chamadas), 2)
        self.assertEqual(chamadas[0], f"update {proj.resolve()}")

    def test_dois_processos_concorrentes_apenas_um_executa(self):
        proj = self.base / "proj-concurrent"
        (proj / "graphify-out").mkdir(parents=True)
        count_file = proj / "runs.txt"
        started = proj / "started"
        finish = proj / "finish"
        (proj / "graphify-out" / "atualizar.py").write_text(
            "import time\n"
            "from pathlib import Path\n"
            f"p = Path({str(count_file)!r})\n"
            "p.write_text((p.read_text() if p.exists() else '') + '1\\n', encoding='utf-8')\n"
            f"Path({str(started)!r}).touch()\n"
            f"while not Path({str(finish)!r}).exists():\n"
            "    time.sleep(0.05)\n",
            encoding="utf-8",
        )

        p1 = subprocess.Popen(
            [sys.executable, str(GRAFO_PY), "atualizar", str(proj)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        for _ in range(80):
            if started.is_file():
                break
            time.sleep(0.05)
        self.assertTrue(started.is_file())

        p2 = subprocess.run(
            [sys.executable, str(GRAFO_PY), "atualizar", str(proj)],
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(p2.returncode, 0)
        self.assertIn(f"atualização já em andamento em {proj.resolve()}", p2.stdout)

        finish.touch()
        p1.communicate(timeout=10)
        self.assertEqual(p1.returncode, 0)
        self.assertEqual(len(count_file.read_text(encoding="utf-8").splitlines()), 1)
        self.assertTrue((proj / "graphify-out" / grafo.TRAVA_NOME).is_file())

    def test_trava_ocupada_pula_e_apos_kill_proximo_prossegue(self):
        proj = self.base / "proj-kill"
        (proj / "graphify-out").mkdir(parents=True)
        lock_path = proj / "graphify-out" / grafo.TRAVA_NOME
        holder_ready = proj / "holder_ready"
        holder = subprocess.Popen(
            [
                sys.executable, "-c",
                "import sys, time; from pathlib import Path\n"
                f"sys.path.insert(0, {str(GRAFO_PY.parent)!r}); import grafo\n"
                f"fd = grafo._adquirir_trava(Path({str(lock_path)!r}))\n"
                "assert fd is not None\n"
                f"Path({str(holder_ready)!r}).touch()\n"
                "time.sleep(30)\n",
            ],
        )
        self.addCleanup(lambda: (holder.kill(), holder.wait(timeout=3)) if holder.poll() is None else None)
        for _ in range(80):
            if holder_ready.is_file():
                break
            time.sleep(0.05)
        self.assertTrue(holder_ready.is_file())

        # Held lock in another process -> skipped and estado reports ocupada
        est_busy = subprocess.run(
            [sys.executable, str(GRAFO_PY), "estado", str(proj)],
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(est_busy.returncode, 0)
        self.assertIn("Trava: ocupada", est_busy.stdout)

        skip = subprocess.run(
            [sys.executable, str(GRAFO_PY), "atualizar", str(proj)],
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(skip.returncode, 0)
        self.assertIn(f"atualização já em andamento em {proj.resolve()}", skip.stdout)

        # Kill holder abruptly -> OS releases lock and next run proceeds
        holder.kill()
        holder.wait(timeout=5)
        ran_file = proj / "ran_after_kill"
        (proj / "graphify-out" / "atualizar.py").write_text(
            f"from pathlib import Path; Path({str(ran_file)!r}).write_text('ok', encoding='utf-8')\n",
            encoding="utf-8",
        )
        nxt = subprocess.run(
            [sys.executable, str(GRAFO_PY), "atualizar", str(proj)],
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        self.assertEqual(nxt.returncode, 0)
        self.assertEqual(ran_file.read_text(encoding="utf-8"), "ok")
        self.assertTrue(lock_path.is_file())

    def test_delega_para_atualizar_py_quando_presente(self):
        proj = self.base / "proj-regex"
        (proj / "graphify-out").mkdir(parents=True)
        marca = proj / "regex_ran.txt"
        (proj / "graphify-out" / "atualizar.py").write_text(
            "from pathlib import Path\n"
            f"Path({str(marca)!r}).write_text('ok', encoding='utf-8')\n",
            encoding="utf-8",
        )
        bin_dir = self.base / "bin-regex"
        log_path = self.base / "regex-calls.log"
        self._criar_fake_graphify(bin_dir, log_path)

        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"}
        out = io.StringIO()
        with patch.dict(os.environ, env, clear=True), redirect_stdout(out):
            self.assertEqual(grafo.atualizar(proj), 0)
        self.assertIn("atualizar.py", out.getvalue())
        self.assertEqual(marca.read_text(encoding="utf-8"), "ok")
        self.assertFalse(log_path.exists())

    def test_atualizar_fundo_worker_segura_trava_e_pai_retorna_rapido(self):
        proj = self.base / "proj-bg"
        (proj / "graphify-out").mkdir(parents=True)
        started = proj / "started"
        finish = proj / "finish"
        (proj / "graphify-out" / "atualizar.py").write_text(
            "import time\n"
            "from pathlib import Path\n"
            "print('worker bg ok', flush=True)\n"
            f"Path({str(started)!r}).touch()\n"
            f"while not Path({str(finish)!r}).exists():\n"
            "    time.sleep(0.05)\n",
            encoding="utf-8",
        )

        t0 = time.monotonic()
        out = io.StringIO()
        with redirect_stdout(out):
            rc = grafo.atualizar(proj, fundo=True)
        elapsed = time.monotonic() - t0
        self.assertEqual(rc, 0)
        self.assertLess(elapsed, 1.0)
        self.assertIn("segundo plano", out.getvalue())

        for _ in range(80):
            if started.is_file():
                break
            time.sleep(0.05)
        self.assertTrue(started.is_file())

        # Worker holds the OS lock while running; estado reports ocupada
        est_busy = subprocess.run(
            [sys.executable, str(GRAFO_PY), "estado", str(proj)],
            capture_output=True, text=True, encoding="utf-8", timeout=10,
        )
        self.assertIn("Trava: ocupada", est_busy.stdout)

        finish.touch()
        for _ in range(80):
            est_free = subprocess.run(
                [sys.executable, str(GRAFO_PY), "estado", str(proj)],
                capture_output=True, text=True, encoding="utf-8", timeout=10,
            )
            if "Trava: livre" in est_free.stdout:
                break
            time.sleep(0.05)
        self.assertIn("Trava: livre", est_free.stdout)
        self.assertTrue((proj / "graphify-out" / grafo.TRAVA_NOME).is_file())
        self.assertIn("worker bg ok", (proj / "graphify-out" / "atualizar.log").read_text(encoding="utf-8"))

    def test_estado_relata_ignore_atualizador_e_trava(self):
        proj = self.base / "proj-est"
        proj.mkdir()
        res1 = subprocess.run(
            [sys.executable, str(GRAFO_PY), "estado", str(proj)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(res1.returncode, 0)
        self.assertIn(".graphifyignore: ausente", res1.stdout)
        self.assertIn("Trava: livre", res1.stdout)
        self.assertFalse((proj / "graphify-out" / grafo.TRAVA_NOME).exists())

        (proj / "graphify-out").mkdir()
        (proj / "graphify-out" / "atualizar.py").write_text("print('ok')\n", encoding="utf-8")
        res2 = subprocess.run(
            [sys.executable, str(GRAFO_PY), "estado", str(proj)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(res2.returncode, 0)
        self.assertIn("delegaria para", res2.stdout)


if __name__ == "__main__":
    unittest.main()
