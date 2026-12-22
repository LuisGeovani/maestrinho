"""Shared MAGI state. Resource locks protect operations; the journal records ownership."""
from __future__ import annotations

import errno
import hashlib
import json
import math
import os
import re
import socket
import subprocess
import tempfile
import threading
import time
import unicodedata
import warnings
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

if os.name == "nt":
    import msvcrt
else:
    import fcntl

ERRO_RAIZ = ("ERRO: raiz do projeto não resolvida a partir da pasta de papel; "
             "defina MAESTRO_PROJETO ou passe --raiz.")
TIPOS = frozenset((
    "claim", "despacho", "retorno", "decisao", "commit", "handoff_oferta",
    "handoff_aceite", "handoff_cancelado", "voto_conselho", "lock_alerta", "pausa",
))
LIMITE_ROTACAO = 2000
TIMEOUT_DIARIO = 6
_RE_ARQUIVO = re.compile(r"diario-\d{8}-\d{6}-(\d+)\.jsonl")
_RE_RECURSO = re.compile(r"(?:diario|git|lideres|(?:rodada|terminal|cursor)-[a-z0-9][a-z0-9-]{0,99})")
_RE_NOME = r'"(?:\\.|[^"\\])*"'
_ativos = threading.local()


class LockOcupado(RuntimeError):
    """Another owner holds the OS lock."""


class ConflitoClaim(RuntimeError):
    """A claim or handoff no longer matches its owner or generation."""


def resolver_raiz(raiz_arg=None, cwd=None) -> Path:
    """Resolve launch context using the legacy search order, with a role-folder guard."""
    base = Path(cwd or Path.cwd()).resolve()
    pasta_papeis = (Path.home() / ".maestri").resolve()

    def pasta_maestro(pasta):
        try:
            partes = pasta.relative_to(pasta_papeis).parts
        except ValueError:
            return False
        return bool(partes and partes[0].casefold().startswith("maestro-"))

    if raiz_arg is not None:
        raiz = Path(raiz_arg).resolve()
        if not raiz.is_dir() or pasta_maestro(raiz):
            raise ValueError(ERRO_RAIZ if pasta_maestro(base) else f"ERRO: raiz inválida: {raiz}")
        return raiz
    if valor := os.environ.get("MAESTRO_PROJETO", "").strip():
        raiz = Path(valor).resolve()
        if raiz.is_dir() and not pasta_maestro(raiz) and raiz != pasta_papeis:
            return raiz
    if pasta_maestro(base):
        raise ValueError(ERRO_RAIZ)
    try:
        git = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=base,
                             capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        git = None
    if git is not None and git.returncode == 0:
        topo = git.stdout.decode("utf-8", errors="replace").strip()
        if topo:
            return Path(topo).resolve()
    for pasta in (base, *base.parents):
        if pasta != pasta_papeis.parent and (pasta / ".maestri").is_dir():
            return pasta
    return base


@dataclass(frozen=True)
class Listagem:
    you: str | None
    you_maestro: bool
    diretos: frozenset[str]
    aninhados: frozenset[str]
    maestros: frozenset[str]


def parsear_listagem(texto: str) -> Listagem:
    texto = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", texto)
    you, you_maestro, secao = None, False, ""
    diretos, aninhados, maestros = set(), set(), set()
    for linha in texto.splitlines():
        if re.fullmatch(r"\S.*:\s*", linha):
            secao = linha.strip().rstrip(":").casefold()
            continue
        if secao not in ("you", "connected agents", "connected bands"):
            continue
        registro = re.match(rf"\s*-\s+name:\s*({_RE_NOME})(.*)$", linha)
        if registro and secao != "connected bands":
            nome = json.loads(registro[1])
            campos = re.sub(_RE_NOME, '""', registro[2])
            maestro = bool(re.search(r",\s*maestro:\s*true\s*(?:,|$)", campos))
            if secao == "you" and you is None:
                you, you_maestro = nome, maestro
            elif secao == "connected agents":
                diretos.add(nome)
            if maestro:
                maestros.add(nome)
        elif secao != "you" and (filho := re.match(rf"\s*[⎿└]\s*agent:\s*({_RE_NOME})", linha)):
            aninhados.add(json.loads(filho[1]))
    return Listagem(you, you_maestro, frozenset(diretos),
                    frozenset(aninhados - diretos), frozenset(maestros))


def maestros_na_listagem(texto: str) -> tuple[str | None, bool, set[str]]:
    dados = parsear_listagem(texto)
    return dados.you, dados.you_maestro, set(dados.maestros)


def escrever_atomico(destino, texto: str) -> None:
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=destino.parent, delete=False) as arquivo:
            temporario = Path(arquivo.name)
            arquivo.write(texto)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        limite = time.monotonic() + 1
        while True:
            try:
                os.replace(temporario, destino)
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or time.monotonic() >= limite:
                    raise
                time.sleep(0.025)
            else:
                break
    finally:
        if temporario is not None:
            temporario.unlink(missing_ok=True)


def _quadro(raiz) -> Path:
    return Path(raiz).resolve() / ".maestri" / "quadro"


def _json(valor) -> str:
    return json.dumps(valor, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _ler_json(caminho, padrao):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return padrao


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _slug(texto: str) -> str:
    normal = unicodedata.normalize("NFC", texto).casefold()
    simples = re.sub(r"[^a-z0-9]+", "-", normal).strip("-")
    if simples == normal and simples and len(simples) <= 70:
        return simples
    return f"{simples[:60] or 'id'}-{_hash(normal)[:16]}"


def recurso_terminal(nome: str) -> str:
    return "terminal-" + _slug(nome)


def recurso_rodada(identificador: str) -> str:
    return "rodada-" + _slug(identificador)


def _ordem(recurso):
    prefixo = recurso.split("-", 1)[0]
    return ("rodada", "terminal", "lideres", "git", "cursor", "diario").index(prefixo), recurso


def _travar(fd):
    if os.name == "nt":
        # msvcrt uses the current offset. Byte zero is reserved, even on an empty file.
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _destravar(fd):
    if os.name == "nt":
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)


def _contencao(exc):
    return (getattr(exc, "winerror", None) in (32, 33)
            or exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK))


def _diagnostico_lock(arquivo):
    try:
        dados = _ler_json(arquivo.with_suffix(".owner.json"), {})
    except (OSError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def identidade_processo(pid: int) -> int | None:
    """Return Windows process creation FILETIME, or None if inaccessible/dead."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    kernel.GetProcessTimes.restype = wintypes.BOOL
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    processo = kernel.OpenProcess(0x1000 | 0x00100000, False, pid)
    if not processo:
        return None
    try:
        tempos = [wintypes.FILETIME() for _ in range(4)]
        if kernel.WaitForSingleObject(processo, 0) != 258 or not kernel.GetProcessTimes(
                processo, *(ctypes.byref(valor) for valor in tempos)):
            return None
        return (tempos[0].dwHighDateTime << 32) | tempos[0].dwLowDateTime
    finally:
        kernel.CloseHandle(processo)


class Lock:
    def __init__(self, arquivo, fd, recurso, pilha):
        self.arquivo, self.recurso = arquivo, recurso
        self._fd, self._pilha = fd, pilha

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.liberar()

    def liberar(self):
        if self._fd is None:
            return
        if self._pilha is not getattr(_ativos, "pilha", None) or self._pilha[-1] is not self:
            raise RuntimeError("Libere os locks na ordem inversa da aquisição e na mesma thread.")
        try:
            self.arquivo.with_suffix(".owner.json").unlink(missing_ok=True)
        finally:
            try:
                _destravar(self._fd)
            finally:
                os.close(self._fd)
                self._fd = None
                self._pilha.pop()


def adquirir_lock(raiz, recurso: str, *, dono: str, rodada: str = "",
                  motivo: str = "", timeout: float = 0, ttl: float | None = None) -> Lock:
    if not _RE_RECURSO.fullmatch(recurso):
        raise ValueError(f"Recurso inválido: {recurso}")
    if timeout < 0 or not math.isfinite(timeout):
        raise ValueError("Timeout do lock inválido.")
    if not hasattr(_ativos, "pilha"):
        _ativos.pilha = []
    pilha = _ativos.pilha
    if pilha and _ordem(recurso) <= _ordem(pilha[-1].recurso):
        raise RuntimeError(f"Ordem de locks inválida: {pilha[-1].recurso} → {recurso}")
    arquivo = _quadro(raiz) / "locks" / f"{recurso}.lock"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    limite = time.monotonic() + timeout
    while True:
        fd = None
        try:
            fd = os.open(arquivo, os.O_RDWR | os.O_CREAT, 0o600)
            _travar(fd)
        except OSError as exc:
            if fd is not None:
                os.close(fd)
            if not _contencao(exc):
                raise
            restante = limite - time.monotonic()
            if restante <= 0:
                dono_atual = _diagnostico_lock(arquivo).get("dono", "desconhecido")
                raise LockOcupado(f"ERRO: recurso ocupado: {recurso} ({dono_atual}).") from exc
            time.sleep(min(0.05, restante))
        else:
            break
    lock = Lock(arquivo, fd, recurso, pilha)
    pilha.append(lock)
    try:
        escrever_atomico(arquivo.with_suffix(".owner.json"), _json({
            "recurso": recurso, "dono": dono, "token": uuid4().hex,
            "host": socket.gethostname(), "pid": os.getpid(),
            "pid_criado_em": identidade_processo(os.getpid()), "rodada": rodada,
            "adquirido_em": _utc(), "expira_em": None if ttl is None else
            datetime.fromtimestamp(time.time() + ttl, timezone.utc).isoformat(),
            "motivo": motivo,
        }) + "\n")
    except BaseException:
        lock.liberar()
        raise
    return lock


def liberar_lock(lock: Lock) -> None:
    lock.liberar()


def listar_locks(raiz) -> list[dict]:
    ativos = []
    for arquivo in sorted((_quadro(raiz) / "locks").glob("*.lock")):
        if not _RE_RECURSO.fullmatch(arquivo.stem):
            continue
        if any(arquivo == lock.arquivo for lock in getattr(_ativos, "pilha", ())):
            ocupado = True
        else:
            try:
                fd = os.open(arquivo, os.O_RDWR)
            except FileNotFoundError:
                continue
            try:
                _travar(fd)
            except OSError as exc:
                if not _contencao(exc):
                    raise
                ocupado = True
            else:
                _destravar(fd)
                ocupado = False
            finally:
                os.close(fd)
        if ocupado:
            ativos.append({**_diagnostico_lock(arquivo), "recurso": arquivo.stem})
    return ativos


def _arquivos_diario(quadro):
    arquivos = []
    for arquivo in quadro.glob("diario-*.jsonl"):
        if nome := _RE_ARQUIVO.fullmatch(arquivo.name):
            arquivos.append((int(nome[1]), arquivo))
    return sorted(arquivos)


def _ler_segmento(arquivo):
    try:
        dados = arquivo.read_bytes()
    except FileNotFoundError:
        return [], b"", 0
    fim = dados.rfind(b"\n") + 1
    completos = [json.loads(linha) for linha in dados[:fim].splitlines()]
    return completos, dados[fim:], fim


def _diario_travado(quadro, apos=0, limite=None):
    arquivos = [p for ultima, p in _arquivos_diario(quadro) if ultima > apos]
    arquivos.append(quadro / "diario.jsonl")
    eventos = []
    for arquivo in arquivos:
        completos, _, _ = _ler_segmento(arquivo)
        for evento in completos:
            if not isinstance(evento, dict) or type(evento.get("seq")) is not int or not isinstance(evento.get("tipo"), str):
                raise ValueError("Registro inválido no diário.")
            if evento["seq"] > apos:
                eventos.append(evento)
                if limite is not None and len(eventos) == limite:
                    return eventos
    return eventos


def _lock_diario(raiz, dono):
    return adquirir_lock(raiz, "diario", dono=dono, timeout=TIMEOUT_DIARIO)


def ler_diario(raiz, apos: int = 0, *, limite: int | None = None,
               timeout: float | None = None) -> list[dict]:
    if limite is not None and limite <= 0:
        return []
    quadro = _quadro(raiz)
    if any(lock.recurso == "diario" for lock in getattr(_ativos, "pilha", ())):
        raise RuntimeError("Leia o snapshot antes de adquirir o lock do diário.")
    try:
        fd = os.open(quadro / "locks" / "diario.lock", os.O_RDWR)
    except FileNotFoundError:
        return []
    try:
        prazo = time.monotonic() + (TIMEOUT_DIARIO if timeout is None else timeout)
        while True:
            try:
                _travar(fd)
            except OSError as exc:
                if not _contencao(exc):
                    raise
                if time.monotonic() >= prazo:
                    raise LockOcupado("ERRO: diário em atualização; tente novamente.") from exc
                time.sleep(0.025)
            else:
                break
        try:
            return _diario_travado(quadro, apos, limite)
        finally:
            _destravar(fd)
    finally:
        os.close(fd)


def _marca(caminho):
    try:
        info = caminho.stat()
    except FileNotFoundError:
        return None
    return info.st_size, info.st_mtime_ns, info.st_ino


def marca_diario(raiz) -> tuple:
    quadro = _quadro(raiz)
    return tuple(_marca(quadro / nome) for nome in ("diario.jsonl", "diario.meta.json", ""))


def _anexar_travado(quadro, evento):
    atual = quadro / "diario.jsonl"
    completos, cauda, fim = _ler_segmento(atual)
    arquivos = _arquivos_diario(quadro)
    ultima = max(completos[-1]["seq"] if completos else 0, arquivos[-1][0] if arquivos else 0)
    registro = {**evento, "ts": evento.get("ts") or _utc(), "seq": ultima + 1}
    linha = (_json(registro) + "\n").encode("utf-8")
    if len(linha) > 1024:
        raise ValueError("Registro do diário excede 1 KB.")
    if cauda:
        quarentena = quadro / f"diario-parcial-{uuid4().hex}.bin"
        with quarentena.open("xb") as parcial:
            parcial.write(cauda)
            parcial.flush()
            os.fsync(parcial.fileno())
        with atual.open("r+b") as arquivo:
            arquivo.truncate(fim)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        warnings.warn(f"Linha parcial do diário preservada em {quarentena.name}", RuntimeWarning)
    with atual.open("ab") as arquivo:
        arquivo.write(linha)
        arquivo.flush()
        os.fsync(arquivo.fileno())
    if len(completos) + 1 > LIMITE_ROTACAO:
        data = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        atual.rename(quadro / f"diario-{data}-{registro['seq']}.jsonl")
    # Metadata is a cache only. Recovery derives the sequence from durable records.
    escrever_atomico(quadro / "diario.meta.json", _json({"seq": registro["seq"]}) + "\n")
    return registro


def append_diario(raiz, evento: dict) -> dict:
    tipo = evento.get("tipo")
    if tipo not in TIPOS or not evento.get("por"):
        raise ValueError("Registro do diário sem tipo ou autor válido.")
    if tipo in ("despacho", "retorno") and not evento.get("tentativa"):
        raise ValueError("Registro de despacho ou retorno sem tentativa.")
    if tipo in ("claim", "handoff_oferta", "handoff_aceite", "handoff_cancelado"):
        raise ValueError("Use a API de claim/handoff para alterar a coordenação.")
    with _lock_diario(raiz, evento["por"]):
        return _anexar_travado(_quadro(raiz), evento)


def alertar_locks_expirados(raiz, *, por: str) -> list[dict]:
    """Log each observed expired owner once, without changing any lock's ownership."""
    expirados = []
    agora = datetime.now(timezone.utc)
    for lock in listar_locks(raiz):
        expira = lock.get("expira_em")
        if not lock.get("token") or not isinstance(expira, str):
            continue
        try:
            prazo = datetime.fromisoformat(expira)
        except ValueError:
            continue
        if prazo.tzinfo is not None and prazo <= agora:
            expirados.append(lock)
    if not expirados:
        return []
    quadro = _quadro(raiz)
    with _lock_diario(raiz, por):
        registrados = {evento["token"] for evento in _diario_travado(quadro)
                        if evento["tipo"] == "lock_alerta" and "token" in evento}
        return [_anexar_travado(quadro, {
            "tipo": "lock_alerta", "por": por, "token": lock["token"],
            "recurso": lock["recurso"], "dono": lock["dono"], "rodada": lock.get("rodada", ""),
        }) for lock in expirados if lock["token"] not in registrados]


def _caminho_cursor(raiz, terminal, sessao):
    raiz = Path(raiz).resolve()
    chave = f"{_hash(os.path.normcase(str(raiz)))[:16]}__{_slug(terminal)}__{_hash(sessao)[:24]}"
    return _quadro(raiz) / "cursores" / f"{chave}.json"


def ler_cursor(raiz, terminal: str, sessao: str) -> dict:
    return _ler_json(_caminho_cursor(raiz, terminal, sessao), {"seq": 0, "confirmado": 0})


def _recurso_cursor(caminho):
    return "cursor-" + _hash(caminho.name)[:24]


def travar_cursor(raiz, terminal: str, sessao: str, timeout: float = 3) -> Lock:
    """Hold one cursor across emit and mark; pass the lock back as `trava`."""
    recurso = _recurso_cursor(_caminho_cursor(raiz, terminal, sessao))
    return adquirir_lock(raiz, recurso, dono=terminal, timeout=timeout)


def _atualizar_cursor(raiz, terminal, sessao, seq, confirmar, marcas, trava=None):
    if type(seq) is not int or seq < 0:
        raise ValueError("Sequência do cursor inválida.")
    caminho = _caminho_cursor(raiz, terminal, sessao)
    if trava is not None and (trava._fd is None or trava.recurso != _recurso_cursor(caminho)):
        raise ValueError("Trava de outro cursor ou já liberada.")
    with nullcontext() if trava is not None else travar_cursor(raiz, terminal, sessao):
        dados = ler_cursor(raiz, terminal, sessao)
        if confirmar:
            if seq > dados["seq"]:
                raise ValueError("Sequência ainda não emitida.")
            dados["confirmado"] = max(dados["confirmado"], seq)
        elif seq >= dados["seq"]:
            dados["seq"] = seq
            dados.update(marcas)
        escrever_atomico(caminho, _json(dados) + "\n")
        return dados


def marcar_cursor(raiz, terminal: str, sessao: str, seq: int, *,
                  trava: Lock | None = None, **marcas) -> dict:
    if set(marcas) - {"pendencias_sig", "locks_sig", "equipe_sig", "roster_cache_ts"}:
        raise ValueError("Marca de cursor inválida.")
    return _atualizar_cursor(raiz, terminal, sessao, seq, False, marcas, trava)


def confirmar_cursor(raiz, terminal: str, sessao: str, seq: int, *,
                     trava: Lock | None = None) -> dict:
    return _atualizar_cursor(raiz, terminal, sessao, seq, True, {}, trava)


def ler_delta(raiz, terminal: str, sessao: str, *, limite: int | None = None) -> list[dict]:
    cursor = ler_cursor(raiz, terminal, sessao)
    return ler_diario(raiz, cursor["confirmado"], limite=limite)


def _claims(eventos):
    estados = {}
    for evento in eventos:
        if not isinstance(evento, dict) or not isinstance(evento.get("tipo"), str):
            raise ValueError("Registro inválido no diário.")
        if evento["tipo"] in ("claim", "handoff_oferta", "handoff_aceite", "handoff_cancelado"):
            if not isinstance(evento.get("pedido"), str):
                raise ValueError("Registro inválido no diário.")
            estados[evento["pedido"]] = evento
    return estados


def estado_claim(raiz, pedido: str) -> dict | None:
    return _claims(ler_diario(raiz)).get(pedido)


def claim(raiz, pedido: str, dono: str, rodada: str) -> dict:
    if not all(isinstance(campo, str) and campo.strip() for campo in (pedido, dono, rodada)):
        raise ValueError("Claim exige pedido, dono e rodada.")
    with _lock_diario(raiz, dono):
        quadro = _quadro(raiz)
        estados = _claims(_diario_travado(quadro))
        if atual := estados.get(pedido):
            if atual["dono"] == dono and atual["rodada"] == rodada and atual["tipo"] != "handoff_oferta":
                return atual
            raise ConflitoClaim("Pedido já tem dono ou oferta pendente.")
        if any(recurso_rodada(estado["rodada"]) == recurso_rodada(rodada) for estado in estados.values()):
            raise ConflitoClaim("Rodada já pertence a outro pedido.")
        return _anexar_travado(quadro, {
            "tipo": "claim", "pedido": pedido, "dono": dono, "por": dono,
            "rodada": rodada, "geracao": 1,
        })


def _handoff(raiz, pedido, autor, geracao, tipo, destino=None, ttl=None):
    if type(geracao) is not int or geracao < 1:
        raise ValueError("Geração do handoff inválida.")
    with _lock_diario(raiz, autor):
        quadro = _quadro(raiz)
        atual = _claims(_diario_travado(quadro)).get(pedido)
        if not atual:
            raise ConflitoClaim("Pedido sem claim.")
        if tipo == "handoff_oferta":
            if (atual["tipo"] == tipo and atual["dono"] == autor and atual["para"] == destino
                    and atual["geracao"] == geracao + 1 and atual["expira_em"] > time.time()):
                return atual
            if atual["dono"] != autor or atual["geracao"] != geracao or atual["tipo"] == tipo:
                raise ConflitoClaim("Dono ou geração da oferta divergente.")
            return _anexar_travado(quadro, {
                "tipo": tipo, "pedido": pedido, "rodada": atual["rodada"], "por": autor,
                "dono": autor, "para": destino, "geracao": geracao + 1, "expira_em": time.time() + ttl,
            })
        if atual["tipo"] == tipo and atual["dono"] == autor and atual["geracao"] == geracao:
            return atual
        esperado = atual.get("para") if tipo == "handoff_aceite" else atual["dono"]
        if atual["tipo"] != "handoff_oferta" or atual["geracao"] != geracao or esperado != autor:
            raise ConflitoClaim("Oferta, destinatário ou geração divergente.")
        if tipo == "handoff_aceite" and atual["expira_em"] <= time.time():
            raise ConflitoClaim("Oferta expirada.")
        return _anexar_travado(quadro, {
            "tipo": tipo, "pedido": pedido, "rodada": atual["rodada"], "por": autor,
            "dono": autor, "geracao": geracao,
        })


def oferecer_handoff(raiz, pedido, dono, geracao, destino, *, ttl=300) -> dict:
    if not destino or destino == dono or type(ttl) not in (int, float) or not math.isfinite(ttl) or ttl <= 0:
        raise ValueError("Destino ou prazo de handoff inválido.")
    return _handoff(raiz, pedido, dono, geracao, "handoff_oferta", destino, ttl)


def aceitar_handoff(raiz, pedido, destino, geracao) -> dict:
    return _handoff(raiz, pedido, destino, geracao, "handoff_aceite")


def cancelar_handoff(raiz, pedido, dono, geracao) -> dict:
    return _handoff(raiz, pedido, dono, geracao, "handoff_cancelado")


def registrar_voto_conselho(raiz, *, por: str, rodada: str, versao: int, mocao: str,
                            irreversivel: bool, votos: dict[str, str], resultado: str) -> dict:
    """Bind (rodada, versao) to one motion and reversibility atomically under diario.lock."""
    if not all(isinstance(campo, str) and campo.strip() for campo in (por, rodada, mocao, resultado)):
        raise ValueError("Voto do Conselho exige autor, rodada, moção e resultado.")
    if type(versao) is not int or versao < 1 or type(irreversivel) is not bool:
        raise ValueError("Versão ou classificação do voto inválida.")
    with _lock_diario(raiz, por):
        quadro = _quadro(raiz)
        for evento in _diario_travado(quadro):
            if (evento.get("tipo") == "voto_conselho"
                    and evento.get("rodada") == rodada
                    and evento.get("versao") == versao
                    and (evento.get("mocao") != mocao
                         or not isinstance(evento.get("irreversivel"), bool)
                         or evento.get("irreversivel") != irreversivel)):
                raise ConflitoClaim(
                    f"Versão {versao} de {rodada} já vinculada a outra moção ou classificação."
                )
        return _anexar_travado(quadro, {
            "tipo": "voto_conselho", "por": por, "rodada": rodada, "versao": versao,
            "mocao": mocao, "irreversivel": irreversivel, "votos": votos,
            "resultado": resultado,
        })


