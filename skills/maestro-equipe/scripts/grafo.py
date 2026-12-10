"""Gerencia .graphifyignore e atualização AST (direta ou em segundo plano) do Graphify.

Uso:
    python grafo.py atualizar <raiz> [--fundo]
    python grafo.py estado <raiz>
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl

ENTRADAS_IGNORE = (".maestri/", "node_modules/", ".godot/")
TRAVA_NOME = ".atualizar.lock"


def _entradas_faltantes(ignore_path: Path) -> list[str]:
    if not ignore_path.is_file():
        return list(ENTRADAS_IGNORE)
    existentes = {
        linha.strip()
        for linha in ignore_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    }
    return [e for e in ENTRADAS_IGNORE if e not in existentes and e.rstrip("/") not in existentes]


def garantir_graphifyignore(raiz: Path) -> tuple[Path, list[str]]:
    """Garante as entradas de exclusão em <raiz>/.graphifyignore preservando bytes existentes."""
    ignore_path = raiz / ".graphifyignore"
    faltam = _entradas_faltantes(ignore_path)
    if not faltam:
        return ignore_path, []
    bruto = ignore_path.read_bytes() if ignore_path.is_file() else b""
    prefixo = b"\n" if bruto and not bruto.endswith(b"\n") else b""
    acrescimo = ("\n".join(faltam) + "\n").encode("utf-8")
    ignore_path.write_bytes(bruto + prefixo + acrescimo)
    return ignore_path, faltam


def _comando_atualizacao(raiz: Path) -> tuple[list[str], str]:
    atualizar_py = raiz / "graphify-out" / "atualizar.py"
    if atualizar_py.is_file():
        return [sys.executable, str(atualizar_py)], f"Delegando para atualizador próprio: {atualizar_py}"
    exe = shutil.which("graphify")
    if exe:
        return [exe, "update", str(raiz)], ""
    return [sys.executable, "-m", "graphify", "update", str(raiz)], ""


def _adquirir_trava(lock_path: Path) -> int | None:
    """Abre o arquivo de trava e tenta bloqueio não-bloqueante do SO; devolve o fd ou None."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if os.name == "nt":
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"0")
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def _soltar_trava(fd: int) -> None:
    try:
        if os.name == "nt":
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass
    finally:
        os.close(fd)


def _popen_kwargs() -> dict:
    if os.name == "nt":
        flags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        return {"creationflags": flags}
    return {"start_new_session": True}


def atualizar(raiz: Path, *, fundo: bool = False, _worker: bool = False) -> int:
    raiz = raiz.resolve()
    out_dir = raiz / "graphify-out"

    if fundo:
        out_dir.mkdir(parents=True, exist_ok=True)
        log_path = out_dir / "atualizar.log"
        try:
            with log_path.open("ab") as log_f:
                subprocess.Popen(
                    [sys.executable, str(Path(__file__).resolve()), "atualizar", str(raiz), "--_worker"],
                    cwd=raiz,
                    stdin=subprocess.DEVNULL,
                    stdout=log_f,
                    stderr=subprocess.STDOUT,
                    **_popen_kwargs(),
                )
        except OSError as exc:
            print(f"erro ao iniciar atualização em segundo plano: {exc}", file=sys.stderr)
            return 1
        print(f"Atualização iniciada em segundo plano (log: {log_path})")
        return 0

    lock_path = out_dir / TRAVA_NOME
    fd = _adquirir_trava(lock_path)
    if fd is None:
        print(f"atualização já em andamento em {raiz}")
        return 0

    try:
        ignore_path, adicionadas = garantir_graphifyignore(raiz)
        if adicionadas:
            print(f".graphifyignore atualizado ({ignore_path}): +{', '.join(adicionadas)}")
        else:
            print(f".graphifyignore ok ({ignore_path})")

        cmd, aviso = _comando_atualizacao(raiz)
        if aviso:
            print(aviso)
        kw = {"stdin": subprocess.DEVNULL, "stdout": sys.stdout, "stderr": sys.stderr} if _worker else {}
        res = subprocess.run(cmd, cwd=raiz, **kw)
        return res.returncode
    finally:
        _soltar_trava(fd)


def estado(raiz: Path) -> int:
    raiz = raiz.resolve()
    ignore_path = raiz / ".graphifyignore"
    faltam = _entradas_faltantes(ignore_path)
    if not ignore_path.is_file():
        print(f".graphifyignore: ausente (criaria {ignore_path} com {', '.join(faltam)})")
    elif faltam:
        print(f".graphifyignore: parcial (adicionaria {', '.join(faltam)} em {ignore_path})")
    else:
        print(f".graphifyignore: ok ({ignore_path})")

    atualizar_py = raiz / "graphify-out" / "atualizar.py"
    grafo = raiz / "graphify-out" / "graph.json"
    if atualizar_py.is_file():
        print(f"Grafo: delegaria para {atualizar_py}")
    else:
        acao_grafo = "atualizaria" if grafo.is_file() else "criaria"
        print(f'Grafo: {acao_grafo} via `graphify update "{raiz}"` (somente AST)')

    lock_path = raiz / "graphify-out" / TRAVA_NOME
    if not lock_path.is_file():
        print("Trava: livre")
    else:
        fd = _adquirir_trava(lock_path)
        if fd is None:
            print("Trava: ocupada")
        else:
            _soltar_trava(fd)
            print("Trava: livre")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Gerencia .graphifyignore e atualização do Graphify.")
    sub = ap.add_subparsers(dest="comando", required=True)
    p_upd = sub.add_parser("atualizar")
    p_upd.add_argument("raiz", nargs="?", default=".")
    p_upd.add_argument("--fundo", action="store_true", help="executa atualização em segundo plano sem shell")
    p_upd.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    p_est = sub.add_parser("estado")
    p_est.add_argument("raiz", nargs="?", default=".")
    args = ap.parse_args()
    raiz = Path(args.raiz)
    if args.comando == "atualizar":
        return atualizar(raiz, fundo=args.fundo, _worker=args._worker)
    return estado(raiz)


if __name__ == "__main__":
    raise SystemExit(main())
