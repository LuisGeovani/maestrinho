"""Inventário do ambiente para montar a equipe: CLIs, modelos disponíveis e cotas.

Uso:
    python inventario.py [--rapido]

--rapido pula as consultas lentas (agy models, opencode models).
Saída curta (cerca de 20 linhas), pensada para o contexto do Maestro.
Só leitura: roda comandos de listagem e lê caches locais.
Também avisa, uma linha por preset, dos presets com --add-dir/--dir de caminho absoluto
(precisa do terminal Maestro: usa `maestri preset list` e `maestri preset show`).
"""
import argparse
import json
import os
import re
import site
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cotas import ler_cotas, modelos_codex_cache, resumo_linhas  # noqa: E402
from magi_estado import resolver_raiz
from montar_magi import maestri_exe, parsear_listagem

CLIS = {
    "claude": "Claude Code",
    "agy": "Antigravity",
    "codex": "Codex",
    "opencode": "OpenCode",
    "maestri": "Maestri",
}
ENV_MAESTRI_CODEX = {"MAESTRI_CLI", "MAESTRI_DATA_DIR", "MAESTRI_PIPE", "MAESTRI_TERMINAL_ID", "MAESTRI_WORKSPACE_ID"}
MEDIDORES_GEMINI_CONFIRMADOS = {
    "gemini-4-hydrogen": "gemini-models",
    "gemini-4-neon": "gemini-models",
    "gemini-pro-orchestrator-neon": "gemini-models",
    "gemini-pro-orchestrator-g1-pro": "gemini-4-argon",
}
MEDIDORES_GEMINI_CONHECIDOS = ("Gemini Models", "Gemini 4 Argon")
OPENCODE_EXCLUIDOS_POLITICA = (
    "opencode/big-pickle",
    "opencode/iceman-free",
    "opencode/flint-40b-free",
    "opencode/inkling-2-small-free",
)
CLAUDE_ALIASES = ("fable", "opus", "sonnet", "haiku")


def rodar(args, timeout=30, *, cwd=None):
    try:
        p = subprocess.run(args, capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    saida = p.stdout.decode("utf-8", "replace")
    erro = p.stderr.decode("utf-8", "replace")
    return (saida, erro) if p.returncode == 0 else (None, erro or saida)


def versao(exe, *, cwd=None):
    saida, _ = rodar([exe, "--version"], timeout=20, cwd=cwd)
    if not saida:
        return "?"
    m = re.search(r"\d+\.\d+[\w.\-]*", saida)
    return m.group(0) if m else saida.strip().splitlines()[0][:30]


def agrupar_por_effort(ids):
    """gemini-4-neon-high, gemini-4-neon-low -> gemini-4-neon[low,high]"""
    grupos = {}
    for i in ids:
        m = re.match(r"(.+?)-(low|medium|high|xhigh|max)$", i)
        base, nivel = (m.group(1), m.group(2)) if m else (i, None)
        grupos.setdefault(base, [])
        if nivel:
            grupos[base].append(nivel)
    ordem = ["low", "medium", "high", "xhigh", "max"]
    partes = []
    for base, niveis in grupos.items():
        niveis = sorted(set(niveis), key=ordem.index)
        partes.append(f"{base}[{','.join(niveis)}]" if niveis else base)
    return partes


def modelos_agy(exe, *, cwd=None):
    saida, erro = rodar([exe, "models"], timeout=60, cwd=cwd)
    if not saida:
        return f"falhou ({(erro or '').strip()[:80]})"
    ids = [l.split("\t")[0].strip() for l in saida.splitlines() if "\t" in l]
    return ", ".join(agrupar_por_effort(ids)) or "nenhum"


def modelos_codex(modelos=None):
    casa = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    cache = casa / "models_cache.json"
    if not cache.exists():
        return "sem cache (abra o codex uma vez)"
    if modelos is None:
        modelos = modelos_codex_cache()
    partes = []
    for m in modelos:
        niveis = [n.get("effort") for n in m.get("supported_reasoning_levels", []) if n.get("effort")]
        faixa = f"{niveis[0]}..{niveis[-1]}" if niveis else ""
        partes.append(f"{m.get('slug')}[{faixa}]")
    config = casa / "config.toml"
    padrao = ""
    if config.exists():
        texto = config.read_text(encoding="utf-8", errors="replace")
        mm = re.search(r'^model\s*=\s*"([^"]+)"', texto, re.M)
        me = re.search(r'^model_reasoning_effort\s*=\s*"([^"]+)"', texto, re.M)
        if mm:
            padrao = f" | padrão: {mm.group(1)} {me.group(1) if me else ''}".rstrip()
    return (", ".join(partes) or "cache vazio ou ilegível") + padrao


def modelos_opencode(exe, *, cwd=None):
    saida, erro = rodar([exe, "models"], timeout=90, cwd=cwd)
    if not saida:
        return f"falhou ({(erro or '').strip()[:80]})"
    ids = [l.strip() for l in saida.splitlines() if "/" in l and " " not in l.strip()]
    gratis = [i for i in ids if i.endswith("-free") or "big-pickle" in i]
    return f"{len(ids)} modelos; grátis: {', '.join(gratis) if gratis else 'nenhum'}"


def nomes_da_equipe(raiz):
    try:
        texto = (raiz / ".maestri" / "equipe.md").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return set()
    nomes, coluna = set(), None
    for linha in texto.splitlines():
        if not linha.lstrip().startswith("|"):
            coluna = None
            continue
        campos = [c.strip(" *`\t") for c in linha.strip().strip("|").split("|")]
        if coluna is None:
            coluna = next((i for i, c in enumerate(campos)
                           if c.casefold() in {"terminal", "agente", "nome", "produtor"}), None)
        elif coluna < len(campos):
            nome = campos[coluna]
            if nome and "@" not in nome and not re.fullmatch(r":?-+:?", nome):
                nomes.add(nome)
    return nomes


def diagnosticar_equipe(raiz):
    """Returns identity, direct agents, expected roster, diagnostics and next step."""
    esperados = nomes_da_equipe(raiz)
    try:
        exe = maestri_exe()
    except FileNotFoundError:
        return None, [], sorted(esperados), ["maestri indisponível."], "Verifique PATH e MAESTRI_CLI."
    saida, _ = rodar([exe, "list"], timeout=3, cwd=raiz)
    try:
        topo = parsear_listagem(saida or "")
    except ValueError:
        topo = None
    if topo is None or not topo.you_nome:
        return (None, [], sorted(esperados), ["maestri list falhou ou retornou uma listagem sem identidade."],
                "Execute maestri list em um terminal do Maestri.")
    diretos = sorted(topo.conexoes_diretas)
    esperados = (esperados | topo.produtores) - topo.maestros - {topo.you_nome}
    if not topo.you_eh_maestro:
        aviso = "Este terminal não está marcado como Maestro no Maestri. Se deveria ser Maestro, marque-o no canvas."
        return topo.you_nome, diretos, sorted(esperados), [aviso], ""
    if topo.zero_cordas_you and not topo.remotos_excluidos:
        return (topo.you_nome, diretos, sorted(esperados), ["Maestro com zero cordas."],
                "Ligue um terminal pelo botão Connect na tela do Maestri.")
    faltam = sorted(esperados - topo.conexoes_diretas)
    diagnosticos = [f"FALTA conexão direta: {nome}" for nome in faltam]
    acao = "Execute montar_magi.py --mostrar a partir de um Maestro conectado." if faltam else ""
    return topo.you_nome, diretos, sorted(esperados), diagnosticos, acao


FLAG_DIR = re.compile(r"(?<![\w-])--(add-dir|dir)(?:\s+|=)(\"[^\"]*\"|'[^']*'|\S+)")
CAMINHO_FIXO = re.compile(r"^(?:[A-Za-z]:[\\/]|[\\/]|~)")
COMANDO_PRESET = re.compile(r"^[ \t]*(?:command|comando)[ \t]*:[ \t]*(.*)$", re.I | re.M)
CLI_PRESET = re.compile(r"""(?<![\w.-])(codex|claude|agy|opencode)(?:\.(?:exe|cmd|bat|ps1))?(?=[\s"';&]|$)""", re.I)
MODELO_PRESET = re.compile(r"""(?:^|\s)(?:--model|-m)(?:\s+|=)["']?([^\s"';]+)""", re.I)
TITULO_PRESETS = re.compile(
    r"^(?:available|no)\s|^(?:(?:agent|recruit|saved|configured|quick[- ]start|maestri)\s+)*presets\b"
    r"|^(?:available\s+)?(?:cli\s+)?accounts?\b",
    re.I,
)


def nomes_de_presets(texto):
    """Nome de cada linha de `maestri preset list`: o 1º trecho entre aspas ou o texto antes de ':'/' - '."""
    nomes = []
    for linha in texto.splitlines():
        l = linha.strip().lstrip("-*•> ").strip()
        if not l or l.endswith(":") or TITULO_PRESETS.match(l):
            continue
        m = re.match(r'"([^"]+)"', l) or re.match(r"(.+?)(?:\s*[:—–]\s|\s+-\s|\s{2,}|$)", l)
        if m and m.group(1).strip():
            nomes.append(m.group(1).strip())
    return nomes


def caminhos_fixos(comando):
    """[(flag, valor)] dos --add-dir/--dir cujo valor é caminho absoluto ou do diretório pessoal."""
    achados = []
    for flag, valor in FLAG_DIR.findall(comando):
        valor = valor.strip("\"'")
        if CAMINHO_FIXO.match(valor):
            achados.append((f"--{flag}", valor))
    return achados


def medidor_gemini(modelo, medidores_agy):
    """Prioriza o medidor dedicado e usa vínculos confirmados quando disponíveis."""
    base = re.sub(r"-(?:low|medium|high|xhigh|max)$", "", modelo)
    por_nome = {"-".join(nome.casefold().split()): nome for nome in medidores_agy}
    if base != "gemini-models" and base in por_nome:
        return por_nome[base]
    return por_nome.get(MEDIDORES_GEMINI_CONFIRMADOS.get(base), "medidor desconhecido")


def ferramenta_e_pool(comando, plano_claude, medidores_agy=()):
    achado = CLI_PRESET.search(comando)
    if not achado:
        return "ferramenta não identificada", "pool não identificado"
    cli = achado.group(1).lower()
    modelo = MODELO_PRESET.search(comando, achado.end())
    modelo = modelo.group(1).lower() if modelo else ""
    if cli == "codex":
        pool = "Codex"
    elif cli == "claude":
        pool = f"Claude {plano_claude}" if plano_claude else "Claude Code (plano não identificado)"
    elif cli == "opencode":
        gratis = modelo.endswith("-free") or "big-pickle" in modelo or "opencode-gratis" in comando.casefold()
        pool = "grátis" if gratis else "pool não identificado"
    elif modelo.startswith("gemini-"):
        pool = medidor_gemini(modelo, medidores_agy)
    elif modelo.startswith(("claude-", "gpt-")):
        pool = "Claude and GPT models"
    else:
        pool = "pool não identificado"
    return CLIS[cli], pool


def comando_da_formacao(ferramenta, modelo, preset):
    """Representa os metadados da equipe quando o CLI não expõe o preset."""
    cli = next((cli for cli, nome in CLIS.items() if nome.casefold() == ferramenta.casefold()), "")
    if not cli:
        return ""
    modelo = re.sub(r"[^\w]+", "-", modelo.casefold()).strip("-")
    if cli == "opencode" and re.search(r"\bgr[aá]tis\b", preset, re.I):
        modelo = "opencode-gratis"
    return f"{cli} --model {modelo}" if modelo else cli


def comando_preset(detalhes):
    if not detalhes:
        return ""
    m = COMANDO_PRESET.search(detalhes)
    if m:
        return m.group(1)
    return detalhes.strip() if len(detalhes.strip().splitlines()) == 1 else ""


def presets_com_caminho_fixo(exe, plano_claude="", medidores_agy=(), *, cwd=None):
    """Relata caminhos fixos e os vínculos entre presets, CLIs e medidores."""
    opcoes = {"cwd": cwd} if cwd is not None else {}
    saida, erro = rodar([exe, "preset", "list"], timeout=20, **opcoes)
    texto = saida or ""
    if not texto.strip() or "not the Maestro" in texto or "not the Maestro" in (erro or ""):
        return ["Presets: não verificado (só o terminal Maestro lê os presets)"]
    suspeitos, vinculos = [], []
    nomes = list(dict.fromkeys(nomes_de_presets(texto)))
    for nome in nomes:
        detalhes, _ = rodar([exe, "preset", "show", nome], timeout=20, **opcoes)
        if detalhes is None:
            continue
        comando = comando_preset(detalhes)
        for flag, valor in caminhos_fixos(detalhes):
            suspeitos.append(f'  "{nome}": {flag} {valor}')
        ferramenta, pool = ferramenta_e_pool(comando, plano_claude, medidores_agy)
        linha = f'  "{nome}" → {ferramenta} → {pool}'
        if ferramenta == "Codex":
            citadas = set(re.findall(r"\bMAESTRI_[A-Z0-9_]+\b", comando.upper()))
            faltam = sorted(ENV_MAESTRI_CODEX - citadas)
            linha += f" | aviso: missing {', '.join(faltam)}" if faltam else " | MAESTRI_* presentes"
        vinculos.append(linha)
    linhas = (["Presets com caminho fixo (use o preset básico: references/setup.md §2):"] + suspeitos
              if suspeitos else ["Presets: nenhum com caminho fixo"])
    if vinculos:
        linhas += ["Preset → ferramenta → pool"] + vinculos
    linhas.append("Recrutamento por modelo/effort: scripts/recrutar.py <Nome> --ferramenta <claude|codex|agy|opencode> --modelo <id> [--effort <nível>]")
    return linhas


def graphify_status(casa=None, *, cwd=None):
    casa = Path(casa) if casa is not None else Path.home()
    exe = shutil.which("graphify")
    if not exe:
        user_base = Path(site.USER_BASE)
        scripts_dir = "Scripts" if os.name == "nt" else "bin"
        bases = (user_base / f"Python{sys.version_info.major}{sys.version_info.minor}", user_base)
        for nome in (("graphify.exe", "graphify.cmd", "graphify") if os.name == "nt" else ("graphify",)):
            for base in bases:
                candidato = base / scripts_dir / nome
                if candidato.is_file():
                    exe = str(candidato)
                    break
            if exe:
                break
    opcoes = {"cwd": cwd} if cwd is not None else {}
    versao_graphify = versao(exe, **opcoes) if exe else "não instalado"

    opencode = (casa / ".config" / "opencode" / "skills" / "graphify").is_dir() or (
        casa / ".config" / "opencode" / "plugins" / "graphify.js"
    ).is_file()
    gemini = any((casa / rel / "skills" / "graphify").is_dir() for rel in (
        Path(".gemini/config"), Path(".gemini/antigravity"), Path(".gemini"),
    ))
    estados = {
        "claude": (casa / ".claude" / "skills" / "graphify").is_dir(),
        "codex": (casa / ".codex" / "skills" / "graphify").is_dir(),
        "opencode": opencode,
        "antigravity": gemini,
    }
    linha = (
        f"Graphify: {versao_graphify} | skill em claude/codex/opencode/antigravity: "
        + "/".join("sim" if estados[nome] else "não" for nome in estados)
    )
    faltam = [nome for nome, presente in estados.items() if not presente]
    if versao_graphify in ("?", "não instalado"):
        faltam.insert(0, "graphify CLI")
    return linha, faltam


GRAPHIFY_IGNORAR_DIRS = {".git", "graphify-out", ".maestri", "node_modules", ".godot", "__pycache__"}


def _mais_novo_projeto(raiz: Path, eh_git: bool) -> float | None:
    mais_novo = None
    if eh_git:
        p = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True, cwd=raiz,
        )
        if p.returncode == 0:
            for item in p.stdout.decode("utf-8", "replace").split("\x00"):
                if not item or (set(Path(item).parts) & GRAPHIFY_IGNORAR_DIRS):
                    continue
                alvo = raiz / item
                if alvo.is_file():
                    mt = alvo.stat().st_mtime
                    if mais_novo is None or mt > mais_novo:
                        mais_novo = mt
            return mais_novo
    for dirpath, dirnames, filenames in os.walk(raiz):
        dirnames[:] = [d for d in dirnames if d not in GRAPHIFY_IGNORAR_DIRS]
        for nome in filenames:
            alvo = Path(dirpath) / nome
            if alvo.is_file():
                mt = alvo.stat().st_mtime
                if mais_novo is None or mt > mais_novo:
                    mais_novo = mt
    return mais_novo


def graphify_projeto(raiz=None, *, eh_git=None) -> list[str]:
    """Verifica graphify-out/graph.json na raiz do projeto, frescor e regra no git."""
    raiz = resolver_raiz() if raiz is None else Path(raiz)
    if eh_git is None:
        saida, _ = rodar(["git", "rev-parse", "--is-inside-work-tree"], timeout=5, cwd=raiz)
        eh_git = bool(saida and saida.strip() == "true")

    raiz_abs = raiz.resolve()
    grafo = raiz_abs / "graphify-out" / "graph.json"
    estado, nos = "FALTA", None
    if grafo.is_file():
        try:
            dados = json.loads(grafo.read_text(encoding="utf-8", errors="replace"))
            if isinstance(dados, dict) and isinstance(dados.get("nodes"), list):
                nos = len(dados["nodes"])
                mtime_grafo = grafo.stat().st_mtime
                mtime_fonte = _mais_novo_projeto(raiz_abs, bool(eh_git))
                estado = "desatualizado" if (mtime_fonte is not None and mtime_fonte > mtime_grafo) else "ok"
        except (OSError, json.JSONDecodeError):
            estado, nos = "FALTA", None

    linhas = ["== Graphify"]
    if estado == "FALTA":
        linhas.append(f"Grafo ({raiz_abs}): FALTA (sem graphify-out/graph.json)")
    else:
        linhas.append(f"Grafo ({raiz_abs}): {estado} ({nos} nós)")
    if eh_git:
        ign = subprocess.run(["git", "check-ignore", "-q", "graphify-out/"], capture_output=True, cwd=raiz_abs)
        linhas.append(f"graphify-out/ ignorado pelo git: {'sim' if ign.returncode == 0 else 'não'}")
    else:
        linhas.append("graphify-out/ ignorado pelo git: n/a (não é repositório git)")
    if estado in ("FALTA", "desatualizado"):
        linhas.append(f'Reparo (somente AST): graphify update "{raiz_abs}"')
    return linhas


def _normalizar_opencode(ident):
    ident = ident.strip().lower()
    return ident if "/" in ident else f"opencode/{ident}"


def catalogo_modelos(caminho=None):
    """Lê references/modelos.md e devolve conjuntos de IDs por ferramenta."""
    from maestri_batch import normalizar_texto

    arquivo = Path(caminho) if caminho else Path(__file__).resolve().parent.parent / "references" / "modelos.md"
    texto = arquivo.read_text(encoding="utf-8")
    catalogo = {
        "claude": set(),
        "agy": set(),
        "codex": set(),
        "codex_legados": set(),
        "opencode": set(),
        "opencode_excluidos": set(OPENCODE_EXCLUIDOS_POLITICA),
    }
    secao = None
    for linha in texto.splitlines():
        if linha.startswith("## "):
            cab = normalizar_texto(linha[3:].strip())
            if cab.startswith("claude"):
                secao = "claude"
            elif cab.startswith("gemini"):
                secao = "agy"
            elif cab.startswith("gpt"):
                secao = "codex"
            elif cab.startswith("modelos abertos"):
                secao = "opencode"
            else:
                secao = None
            continue
        if secao == "claude":
            m = re.search(r"--model\s+([a-z0-9|_-]+)", linha, re.I)
            if m:
                catalogo["claude"].update(p.strip().lower() for p in m.group(1).split("|") if p.strip())
            continue
        if secao == "codex" and "legados tolerados" in normalizar_texto(linha):
            catalogo["codex_legados"].update(c.strip().lower() for c in re.findall(r"`([^`]+)`", linha) if c.strip())
            continue
        if not secao or not linha.startswith("|") or linha.startswith("|---"):
            continue
        celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
        if not celulas or normalizar_texto(celulas[0]) == "modelo":
            continue
        primeira = celulas[0]
        if secao == "agy":
            crase = re.findall(r"`([^`]+)`", primeira)
            if crase:
                catalogo["agy"].update(c.lower() for c in crase)
                continue
            negrito = re.search(r"\*\*([^*]+)\*\*", primeira)
            titulo = negrito.group(1).strip() if negrito else primeira
            if "claude" in titulo.lower() and "/" in titulo:
                versao_m = re.search(r"(\d+\.\d+)", titulo)
                ver = versao_m.group(1).replace(".", "-") if versao_m else ""
                for nome in re.findall(r"\b(opus|sonnet|haiku|fable)\b", titulo, re.I):
                    catalogo["agy"].add(f"claude-{nome.lower()}-{ver}" if ver else f"claude-{nome.lower()}")
            else:
                catalogo["agy"].add(re.sub(r"\s+", "-", titulo.lower()))
        elif secao == "codex":
            limpo = re.sub(r"\*\*|\([^)]*\)", "", primeira).strip().lower()
            m_barra = re.match(r"^(gpt-[\d.]+)\s+([a-z/]+)$", limpo)
            if m_barra:
                prefixo, subs = m_barra.groups()
                catalogo["codex"].update(f"{prefixo}-{s}" for s in subs.split("/") if s)
            elif limpo:
                catalogo["codex"].add(limpo.split()[0])
        elif secao == "opencode":
            ids = [_normalizar_opencode(c) for c in re.findall(r"`([^`]+)`", primeira)]
            if not ids:
                continue
            norm_linha = normalizar_texto(linha)
            if "treino" in norm_linha:
                catalogo["opencode_excluidos"].update(ids)
            elif "gratis" in norm_linha:
                catalogo["opencode"].update(ids)
    if not catalogo["claude"]:
        catalogo["claude"].update(CLAUDE_ALIASES)
    return catalogo


def _extrair_agy(saida):
    if not saida or saida.startswith("falhou") or saida == "nenhum":
        return None
    itens = re.split(r",\s*(?![^\[]*\])", saida)
    return [re.sub(r"\[[^\]]*\]$", "", item.strip()).lower() for item in itens if item.strip()]


def _extrair_codex(saida):
    if not saida or saida.startswith(("sem cache", "cache vazio")):
        return None
    bruto = saida.split(" | ", 1)[0]
    itens = re.split(r",\s*(?![^\[]*\])", bruto)
    return [re.sub(r"\[[^\]]*\]$", "", item.strip()).lower() for item in itens if item.strip()]


def _extrair_opencode(saida):
    if not saida or saida.startswith("falhou"):
        return None, 0
    m = re.match(r"^(\d+)\s+modelos;\s+gr[aá]tis:\s*(.+)$", saida.strip(), re.I)
    if not m:
        return None, 0
    total = int(m.group(1))
    lista = m.group(2).strip()
    gratis = [] if lista == "nenhum" else [_normalizar_opencode(i) for i in lista.split(",") if i.strip()]
    return gratis, max(0, total - len(gratis))


def comparar_catalogo(vivos, indisponiveis=(), *, pagos_opencode=0, opencode_listado=False, catalogo=None):
    """Compara modelos ao vivo contra references/modelos.md e devolve a seção == Catálogo."""
    try:
        from maestri_batch import modelo_roteamento_conhecido

        cat = catalogo if catalogo is not None else catalogo_modelos()
    except (ImportError, OSError, UnicodeError) as exc:
        return ["== Catálogo", f"comparação indisponível: {type(exc).__name__}: {exc}"]
    fora, sumidos = [], []
    excluidos = sorted(set(vivos.get("opencode", ())) & cat["opencode_excluidos"])
    for cli in ("claude", "agy", "codex", "opencode"):
        if cli not in vivos:
            continue
        atuais = set(vivos[cli])
        if cli == "opencode":
            atuais -= cat["opencode_excluidos"]
        elif cli == "codex":
            atuais -= cat.get("codex_legados", set())
        esperados = cat[cli]
        novos = sorted(atuais - esperados)
        ausentes = sorted(esperados - atuais)
        if novos:
            itens = [f"{m}" if modelo_roteamento_conhecido(m) else f"{m} (batch bloqueia)" for m in novos]
            fora.append(f"{CLIS[cli]}: {', '.join(itens)}")
        if ausentes:
            sumidos.append(f"{CLIS[cli]}: {', '.join(ausentes)}")

    linhas = ["== Catálogo"]
    if not fora and not sumidos and not indisponiveis:
        linhas.append("ok")
    else:
        if fora:
            linhas.append("fora do catálogo: " + "; ".join(fora))
        if sumidos:
            linhas.append("sumidos: " + "; ".join(sumidos))
        if indisponiveis:
            linhas.append("listagem indisponível: " + ", ".join(indisponiveis))
    if opencode_listado:
        detalhe = f"OpenCode: {pagos_opencode} pagos ignorados"
        if excluidos:
            detalhe += f"; excluído por política: {', '.join(excluidos)}"
        linhas.append(detalhe)
    return linhas


def _mesmo_caminho(a, b):
    if not a or not b:
        return False
    try:
        pa = Path(a).resolve()
        pb = Path(b).resolve()
    except OSError:
        pa = Path(os.path.abspath(str(a)))
        pb = Path(os.path.abspath(str(b)))
    return os.path.normcase(str(pa)) == os.path.normcase(str(pb))


def _selecionar_workspace(raiz, casa=None, workspace_id=None):
    casa = Path(casa) if casa is not None else Path.home()
    ws_dir = casa / ".maestri" / "workspaces"
    if not ws_dir.is_dir():
        return None, None
    ws_id = (workspace_id if workspace_id is not None else os.environ.get("MAESTRI_WORKSPACE_ID", "")).strip()
    aviso = None
    if ws_id:
        alvo = ws_dir / ws_id / "workspace.json"
        if alvo.is_file():
            try:
                dados = json.loads(alvo.read_text(encoding="utf-8-sig"))
                payload = dados.get("payload", dados)
                if _mesmo_caminho(payload.get("workingDirectory", ""), raiz):
                    return payload, None
                ws_wd = payload.get("workingDirectory", "") or "?"
                aviso = f'aviso: MAESTRI_WORKSPACE_ID={ws_id} aponta para "{ws_wd}" (!= raiz "{raiz}"); usando workspace da raiz'
            except (OSError, UnicodeError, json.JSONDecodeError):
                pass
    melhor, melhor_ts = None, ""
    for arq in sorted(ws_dir.glob("*/workspace.json")):
        try:
            dados = json.loads(arq.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        payload = dados.get("payload", dados)
        if _mesmo_caminho(payload.get("workingDirectory", ""), raiz):
            ts = str(payload.get("lastOpenedAt") or "")
            if melhor is None or ts >= melhor_ts:
                melhor, melhor_ts = payload, ts
    return melhor, aviso


def _carregar_workspace_atual(raiz, casa=None, workspace_id=None):
    payload, _ = _selecionar_workspace(raiz, casa=casa, workspace_id=workspace_id)
    return payload


def _dados_recrutamento_terminal(term):
    """Extrai ferramenta, modelo, effort e conta conhecidos de um nó de terminal."""
    cmd = term.get("command") or ""
    agente = (term.get("agentType") or "").strip().lower()
    mapa_tool = {
        "antigravity_cli": "agy",
        "codex": "codex",
        "claude_code": "claude",
        "open_code": "opencode",
    }
    ferramenta = mapa_tool.get(agente)
    if not ferramenta:
        if "opencode" in cmd.lower():
            ferramenta = "opencode"
        elif re.match(r"^\s*agy\b", cmd):
            ferramenta = "agy"
        elif re.match(r"^\s*codex\b", cmd):
            ferramenta = "codex"
        elif re.match(r"^\s*claude\b", cmd):
            ferramenta = "claude"
    modelo, effort = None, None
    m_mod = re.search(r"(?:--model|-m)\s+([^\s\"']+)", cmd)
    if m_mod:
        modelo = m_mod.group(1)
        if ferramenta == "agy":
            m_suf = re.match(r"^(.+)-(none|low|medium|high|xhigh|max)$", modelo)
            if m_suf:
                modelo, effort = m_suf.group(1), m_suf.group(2)
    m_eff = re.search(r"(?:--effort|model_reasoning_effort=)\s*([^\s\"']+)", cmd)
    if m_eff:
        effort = m_eff.group(1)
    conta = (term.get("account") or term.get("accountName") or "").strip() or None
    return ferramenta, modelo, effort, conta


def _linha_reparo_produtor(nome, term):
    ferramenta, modelo, effort, conta = _dados_recrutamento_terminal(term)
    partes = [
        f'maestri check "{nome}" (ocioso)',
        f'criar_papel.py "{nome}" ... --aplicar',
        f'recrutar.py "{nome}" --replace --papel "{nome}"'
        f' --ferramenta {ferramenta or "<tool>"} --modelo {modelo or "<model>"}',
    ]
    if effort:
        partes[-1] += f" --effort {effort}"
    if conta:
        partes[-1] += f' --conta "{conta}"'
    return f"  {nome}: " + " -> ".join(partes)


def verificar_produtores_workspace(raiz, agentes=None, casa=None, workspace_id=None):
    """Detecta produtores conectados sem roleId ou cujo --add-dir não resolve para a raiz."""
    payload, aviso = _selecionar_workspace(raiz, casa=casa, workspace_id=workspace_id)
    saida = [aviso] if aviso else []
    if not payload:
        return saida
    ws_wd = (payload.get("workingDirectory") or "").strip()
    conectados = set(agentes) if agentes else None
    problemas, reparos = [], []
    for node in payload.get("nodes", []):
        term = node.get("content", {}).get("terminal", {})
        if isinstance(term, dict) and isinstance(term.get("_0"), dict):
            term = term["_0"]
        if not isinstance(term, dict) or not term or term.get("isManager"):
            continue
        nome = (term.get("name") or "").strip()
        if conectados is not None:
            if nome not in conectados:
                continue
        elif term.get("status") == "stopped":
            continue
        role_id = (term.get("assignedRoleId") or term.get("roleId") or "").strip()
        wd = (term.get("workingDirectory") or ws_wd).strip()
        cmd = term.get("command") or ""
        motivos = []
        if not role_id:
            motivos.append("sem roleId")
        launch_cwd = (Path(wd) / ".maestri" / "roles" / role_id) if role_id else Path(wd or raiz)
        for flag, valor in FLAG_DIR.findall(cmd):
            if flag.lower() != "add-dir":
                continue
            val = valor.strip("\"'")
            try:
                alvo = (launch_cwd / val).resolve()
            except OSError:
                alvo = Path(os.path.normpath(str(launch_cwd / val)))
            if not _mesmo_caminho(alvo, raiz):
                motivos.append(f"--add-dir {val} != raiz")
        if motivos:
            nome_exib = nome or "?"
            problemas.append(f"{nome_exib} ({', '.join(motivos)})")
            reparos.append(_linha_reparo_produtor(nome_exib, term))
    if not problemas:
        return saida
    saida.append(f"FALTA: produtores sem papel/raiz ({'; '.join(problemas)}; ver references/setup.md §2–4):")
    saida.extend(reparos)
    return saida


def verificar_formacao_equipe(equipe_path):
    """Alerta quando .maestri/equipe.md não tem nenhum terminal com perfil Volume."""
    try:
        texto = Path(equipe_path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return []
    col_perfis, tem_tabela, tem_volume = None, False, False
    for linha in texto.splitlines():
        if not linha.lstrip().startswith("|"):
            col_perfis = None
            continue
        campos = [c.strip(" *`\t") for c in linha.strip().strip("|").split("|")]
        chaves = [c.casefold() for c in campos]
        if any(c in chaves for c in ("terminal", "agente", "nome", "produtor")):
            tem_tabela = True
            col_perfis = next((i for i, c in enumerate(chaves) if c in ("perfis", "perfil")), None)
        elif col_perfis is not None and col_perfis < len(campos) and not all(
            re.fullmatch(r":?-+:?", c) for c in campos
        ):
            if re.search(r"\bvolume\b", campos[col_perfis], re.I):
                tem_volume = True
    if tem_tabela and not tem_volume:
        return [
            "Formação: ALERTA — nenhum terminal com perfil Volume em .maestri/equipe.md"
            " (regra de formação: references/setup.md §2)"
        ]
    return []


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rapido", action="store_true")
    parser.add_argument("--raiz", type=Path)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        raiz = resolver_raiz(args.raiz)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    rapido = args.rapido
    pools, avisos = ler_cotas()
    medidores_agy = {p["medidor"] for p in pools if p["provedor"].casefold() == "antigravity"}
    linhas = ["== CLIs"]
    achados = {}
    for cmd, rotulo in CLIS.items():
        exe = shutil.which(cmd) or (os.environ.get("MAESTRI_CLI") if cmd == "maestri" else None)
        achados[cmd] = exe
        linhas.append(f"{rotulo}: {versao(exe, cwd=raiz) if exe else 'NÃO instalado'}")
    graphify, faltam_graphify = graphify_status(cwd=raiz)
    linhas.append(graphify)
    if faltam_graphify:
        linhas.append("Graphify: FALTA em " + ", ".join(faltam_graphify))
    linhas.append("== Modelos")
    vivos, indisponiveis, pagos_opencode, opencode_listado = {}, [], 0, False
    if achados["claude"]:
        linhas.append("Claude Code: aliases fable, opus, sonnet, haiku (versões em references/modelos.md)")
        vivos["claude"] = list(CLAUDE_ALIASES)
    if achados["agy"]:
        saida_agy = "(pulado)" if rapido else modelos_agy(achados["agy"], cwd=raiz)
        linhas.append("Antigravity: " + saida_agy)
        extraidos = None if rapido else _extrair_agy(saida_agy)
        if extraidos is None:
            indisponiveis.append(CLIS["agy"])
        else:
            vivos["agy"] = extraidos
        flash = medidor_gemini("gemini-3.8-flash", medidores_agy)
        consulta = " · consulta de disponibilidade pulada (--rapido)" if rapido else ""
        linhas.append(f"Gemini 3.8 Flash (gemini-3.8-flash): {flash}{consulta}")
        from configurar_antigravity import resumo as config_agy
        linhas.append(config_agy())
    if achados["codex"]:
        cache = modelos_codex_cache()
        saida_codex = modelos_codex(cache)
        linhas.append("Codex: " + saida_codex)
        extraidos = _extrair_codex(saida_codex)
        if extraidos is None:
            indisponiveis.append(CLIS["codex"])
        else:
            vivos["codex"] = extraidos
    if achados["opencode"]:
        saida_opencode = "(pulado)" if rapido else modelos_opencode(achados["opencode"], cwd=raiz)
        linhas.append("OpenCode: " + saida_opencode)
        extraidos, pagos_opencode = (None, 0) if rapido else _extrair_opencode(saida_opencode)
        if extraidos is None:
            indisponiveis.append(CLIS["opencode"])
        else:
            vivos["opencode"] = extraidos
            opencode_listado = True
    linhas += comparar_catalogo(
        vivos, indisponiveis, pagos_opencode=pagos_opencode, opencode_listado=opencode_listado,
    )
    linhas += graphify_projeto(raiz)
    nome, agentes, _, diagnosticos, acao = diagnosticar_equipe(raiz)
    linhas.append("== Maestri")
    linhas.append(f"Você (nome para o ask back): {nome or '?'}")
    linhas.append("Conectados: " + (", ".join(agentes) if agentes else "nenhum"))
    linhas += diagnosticos
    if acao:
        linhas.append("PROXIMA ACAO: " + acao)
    if achados["maestri"]:
        plano_claude = next((p["plano"].title() for p in pools if p["provedor"] == "Claude Code" and p["plano"]), "")
        linhas += presets_com_caminho_fixo(achados["maestri"], plano_claude, medidores_agy, cwd=raiz)
        linhas += verificar_produtores_workspace(raiz, agentes=agentes)
    equipe = raiz / ".maestri" / "equipe.md"
    if equipe.exists():
        tabela = [l for l in equipe.read_text(encoding="utf-8-sig").splitlines() if l.startswith("|") and "---" not in l]
        linhas.append(f"Formação anotada ({equipe}):")
        linhas += ["  " + l for l in tabela[1:13]]
        linhas += verificar_formacao_equipe(equipe)
    else:
        linhas.append("Formação: sem .maestri/equipe.md (anote ao recrutar; o maestri list não mostra modelo)")
    linhas.append("== Cotas")
    linhas += resumo_linhas(pools, avisos)
    print("\n".join(linhas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
