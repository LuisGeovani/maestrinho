"""Hook PreToolUse que impede o Maestro de executar trabalho.

O Maestro coordena: comandos `maestri`, git de integração, scripts desta skill,
leitura de relatórios e escrita só em .maestri/ (despachos, quadro, contexto).
Todo o resto (editar o projeto, ler código, pesquisar, buildar, subagentes) é
trabalho e deve ser despachado a um terminal do Maestri.

Instalação: `python instalar.py` gera settings.gerado.json com o caminho deste
arquivo e imprime o comando do preset do Maestro.
Desligar numa emergência: abrir o terminal do Maestro com MAESTRO_GUARDA=off.
Teste: python guarda.py --teste

Protocolo do hook: lê o JSON da chamada no stdin e responde no formato do CLI.
"""
import json
import os
import re
import shlex
import subprocess
import sys
from collections import namedtuple
from pathlib import Path

from inicio import COMANDO, INVENTARIO, marcador, normalizar_sessao, parser_cli, raiz

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"
BATCH = (SCRIPTS / "maestri_batch.py").as_posix()

MSG = (
    "BLOQUEADO pelo kit do Maestro: {motivo}. Pare. Não procure outra rota. "
    f"Despache a tarefa a um terminal pelo {BATCH}."
)

MSG_INICIO = f"Inicie a sessão no Bash ou PowerShell rodando primeiro: {COMANDO}"
DICA_GRAFO = 'Para localizar um arquivo ou conceito, use graphify query "<termo>".'

FERRAMENTAS_TRABALHO = {
    "Grep": "busca no código",
    "Glob": "exploração de arquivos",
    "WebSearch": "pesquisa na web",
    "WebFetch": "leitura de página web",
    "Agent": "subagente interno (trabalho feito por você)",
    "Task": "subagente interno (trabalho feito por você)",
    "NotebookEdit": "edição de notebook",
}
ARQUIVOS_DE_AGENTE = {"agents.md", "claude.md", "gemini.md", "equipe.md", "maestro.md", "projeto.md", "status.md"}
LEITORES = {"cat", "head", "tail", "type", "get-content", "gc", "ls", "dir", "wc", "get-childitem", "less", "more", "sed-leitura"}
PALAVRAS_SHELL = {"do", "done", "then", "else", "elif", "fi", "if", "while", "until", "esac", "{", "}", "!", "in"}
FILTROS = {"grep", "cut", "sort", "uniq", "select-string", "select-object", "findstr", "tr", "column",
           "out-string", "format-table", "measure-object", "jq"}
NEUTROS = {"cd", "pwd", "echo", "printf", "true", "set-location", "write-output", "write-host", "date", "test", "["}
OPCOES_COM_VALOR = {"-n", "-c", "-m", "-A", "-B", "-C", "-e", "-f", "-d", "-k", "-t",
                    "-Pattern", "-TotalCount", "-Tail", "-First", "-Last", "-Head"}
GIT_INTEGRACAO = {
    "add", "branch", "checkout", "cherry-pick", "commit", "diff", "fetch", "log",
    "merge", "pull", "push", "rebase", "remote", "reset", "restore", "rev-parse",
    "show", "stash", "status", "switch", "tag", "worktree",
}
GIT_SO_COM_RESUMO = {"diff", "show"}
GIT_FLAGS_RESUMO = {"--stat", "--shortstat", "--numstat", "--name-only", "--name-status", "--check", "--summary"}
GIT_FLAGS_GLOBAIS = {"--no-pager", "--paginate", "--literal-pathspecs", "--no-optional-locks"}
GIT_FLAGS_COM_VALOR = {"-C", "-c", "--git-dir", "--work-tree"}
GIT_FLAGS_COM_IGUAL = ("--git-dir=", "--work-tree=")
AREAS_ESCRITA_SHELL = ("despachos", "quadro", "contexto")
SHELLS = ("Bash", "PowerShell")
FERRAMENTAS_AGY = {"read_file": "Read", "write_file": "Write", "edit_file": "Edit"}
PATCH_ARQUIVO = re.compile(r"\*\*\* (?:Add File|Delete File|Update File|Move to): (.+)")
PYTHON = ("python", "python3", "py")
TOKEN_SHELL = re.compile(r"""
    (?P<espaco>[^\S\n]+)
    | (?P<comentario>\#[^\n]*)
    | (?P<redir>(?:\d+|\*)?(?:>>?|<<?<?)&?|&>>?)
    | (?P<separador>&&|\|\||[;&|()\n])
    | (?P<palavra>(?:'[^']*'|"(?:\\.|[^"\\])*"|\\.|[^\s;&|<>()'"\\])+)
""", re.X)
Segmento = namedtuple("Segmento", "args redirecionamentos cwd")


def _norm(caminho, cwd):
    if not caminho:
        return None
    c = os.path.expandvars(os.path.expanduser(str(caminho).strip().strip('"').strip("'")))
    if re.match(r"^/[a-zA-Z]/", c):  # /c/Users -> C:/Users (Git Bash)
        c = c[1] + ":" + c[2:]
    p = Path(c)
    if not p.is_absolute():
        p = Path(cwd or os.getcwd()) / p
    try:
        return p.resolve()
    except OSError:
        return p


def _dentro(p, base):
    try:
        p.relative_to(base)
        return True
    except ValueError:
        return False


def _temporarios():
    bases = [os.environ.get(v) for v in ("TEMP", "TMP", "TMPDIR")] + ["/tmp"]
    return [Path(b).resolve() for b in bases if b and Path(b).exists()]


def _area_do_claude(p, partes):
    casa = Path.home() / ".claude"
    return _dentro(p, casa / "plans") or ("memory" in partes and _dentro(p, casa / "projects"))


def leitura_permitida(caminho, cwd):
    p = _norm(caminho, cwd)
    if p is None:
        return False
    partes = [x.lower() for x in p.parts]
    if "graphify-out" in partes:
        return len(partes) >= 2 and partes[-2:] == ["graphify-out", "graph_report.md"]
    if ".maestri" in partes or p.name.lower() in ARQUIVOS_DE_AGENTE:
        return True
    if _dentro(p, SKILL) or any(_dentro(p, t) for t in _temporarios()) or _area_do_claude(p, partes):
        return True
    return "docs" in partes and bool({"agentes", "rodadas", "adr"} & set(partes))


def escrita_permitida(caminho, cwd):
    p = _norm(caminho, cwd)
    if p is None:
        return False
    partes = [x.lower() for x in p.parts]
    if ".maestri" in partes or any(_dentro(p, t) for t in _temporarios()):
        return True
    return _area_do_claude(p, partes)


def escrita_shell_permitida(caminho, cwd):
    # Só autorize destinos literais. O shell pode expandir um padrão para vários arquivos.
    if re.search(r"[$`*?\[\]{},~%]", caminho):
        return False
    alvo = _norm(caminho, cwd)
    base = raiz(cwd) / ".maestri"
    return alvo is not None and any(_dentro(alvo, base / pasta) for pasta in AREAS_ESCRITA_SHELL)


def sem_heredoc(cmd, shell):
    """Remove corpos de heredoc e here-strings (o texto do despacho pode citar npm, sed etc.)."""
    if shell == "PowerShell":
        def remover(match):
            texto = match.group()
            inicio = cmd.rfind("\n", 0, match.start()) + 1
            prefixo = cmd[inicio:match.start()]
            lexemas = list(TOKEN_SHELL.finditer(prefixo))
            if "".join(t.group() for t in lexemas) != prefixo or any(t.lastgroup == "comentario" for t in lexemas):
                return texto
            return " " if texto.startswith("@'") or "$(" not in texto else texto

        return re.sub(r"@'\r?\n.*?^'@|@\"\r?\n.*?^\"@", remover, cmd, flags=re.S | re.M)
    saida, fim, literal = [], None, False
    for linha in cmd.split("\n"):
        if fim is not None:
            if linha.strip() == fim:
                fim = None
            elif not literal and re.search(r"[$`]", linha):
                return None
            continue
        herdados = [t for t in TOKEN_SHELL.finditer(linha)
                    if t.lastgroup == "redir" and t.group().lstrip("0123456789") == "<<"]
        if len(herdados) > 1:
            return None
        if herdados:
            operador = herdados[0]
            m = re.match(r"""-?\s*(['"]?)([A-Za-z_]\w*)\1(?=\s|[;&|<>()]|$)""", linha[operador.end():])
            if not m:
                return None
            literal, fim = bool(m.group(1)), m.group(2)
            linha = linha[:operador.start()] + " " + linha[operador.end() + m.end():]
        saida.append(linha)
    return "\n".join(saida) if fim is None else None


ATRIBUICAO = re.compile(r"""(?:^|[;&|\n])[ \t]*([A-Za-z_]\w*)=(?:"([^"$`]*)"|'([^']*)'|([^\s;&|$`"'()]+))""")


def expandir_variaveis(cmd):
    """Resolve $VAR e ${VAR} atribuídas com valor literal no próprio comando (S="/x/a.py"; python "$S").
    Sem isso, o guarda não saberia que script ou pasta o comando usa. Valor com $ ou crase não conta."""
    valores = {}
    for m in ATRIBUICAO.finditer(cmd):
        valores[m.group(1)] = next(g for g in m.groups()[1:] if g is not None)
    if not valores:
        return cmd
    return re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: valores.get(m.group(1) or m.group(2), m.group(0)), cmd)


def segmentos(cmd, cwd, shell):
    """Separa comandos literais e acompanha a pasta para os próximos segmentos."""
    # Preserva a distinção entre operadores e palavras entre aspas.
    if shell == "PowerShell":
        cmd = re.sub(r"\\(?=[\w .:\-])", "/", cmd)
    saida, args, redirecionamentos, pastas = [], [], [], []
    operador, pos = None, 0
    for token in TOKEN_SHELL.finditer(cmd + "\n"):
        if token.start() != pos:
            return None
        pos = token.end()
        tipo, texto = token.lastgroup, token.group()
        if tipo == "palavra":
            palavra = shlex.split(texto)[0]
            if operador is None:
                args.append(palavra)
            else:
                redirecionamentos.append((operador, palavra, texto))
                operador = None
        elif tipo == "redir":
            if operador is not None:
                return None
            operador = texto
        elif tipo == "separador":
            if operador is not None:
                return None
            args = sem_prefixos(args)
            saida.append(Segmento(args, redirecionamentos, cwd))
            if texto in {";", "\n", "&&"} and len(args) == 2 and programa(args[0]) in ("cd", "set-location"):
                cwd = _norm(args[1], cwd)
            if texto == "(":
                pastas.append(cwd)
            elif texto == ")" and pastas:
                cwd = pastas.pop()
            args, redirecionamentos = [], []
    return saida if pos == len(cmd) + 1 else None


def preparar_comando(cmd, shell):
    cmd = sem_heredoc(cmd, shell)
    return expandir_variaveis(cmd) if cmd is not None and shell == "Bash" else cmd


def programa(tok):
    t = tok.strip().strip("\"'")
    if t in ("$MAESTRI_CLI", "${MAESTRI_CLI}", "$env:MAESTRI_CLI"):
        return "maestri"
    nome = re.split(r"[\\/]", t)[-1].lower()
    return re.sub(r"\.(exe|cmd|bat|ps1)$", "", nome)


def _arquivos_lidos(prog, args):
    arquivos, pular = [], False
    falta_padrao = prog in ("grep", "select-string", "findstr")
    for a in args:
        if pular:
            pular = False
            continue
        if a in OPCOES_COM_VALOR:
            pular = True
            continue
        if a.startswith("-") or re.fullmatch(r"\d+", a):
            continue
        if falta_padrao:
            falta_padrao = False
            continue
        arquivos.append(a)
    return arquivos


def sem_prefixos(seg):
    while seg and (re.match(r"^[A-Za-z_]\w*=", seg[0]) or seg[0] in ("&", "") or seg[0] in PALAVRAS_SHELL):
        seg = seg[1:]
    return seg


def alvo_despacho(caminho, cwd):
    p = _norm(caminho, cwd)
    partes = [parte.lower() for parte in p.parts] if p else []
    return any(partes[i:i + 2] == [".maestri", "despachos"] for i in range(len(partes)))


def inventario_executado(cmd, cwd, shell="Bash"):
    cmd = preparar_comando(cmd, shell)
    if cmd is None:
        return False
    for args, _, pasta in segmentos(cmd, cwd, shell) or ():
        if not args or programa(args[0]) not in PYTHON:
            continue
        argumentos = iter(args[1:])
        for arg in argumentos:
            if arg.startswith(("-c", "-m")) or arg == "-":
                break
            if arg in {"-W", "-X", "--check-hash-based-pycs"}:
                next(argumentos, None)
            elif arg == "--" or not arg.startswith("-"):
                script = next(argumentos, None) if arg == "--" else arg
                if _norm(script, pasta) == INVENTARIO:
                    return True
                break
    return False


def git_subcomando(args):
    pos = 0
    while pos < len(args):
        arg = args[pos]
        if arg in GIT_FLAGS_GLOBAIS or arg.startswith(GIT_FLAGS_COM_IGUAL):
            pos += 1
        elif arg in GIT_FLAGS_COM_VALOR:
            pos += 2
        else:
            break
    return pos


def checkout_de_branch(globais, args, cwd):
    if len(args) != 1 or args[0].startswith("-") or re.search(r"[$`~%]", args[0]):
        return False
    # Um único argumento também pode ser um pathspec. Confirme a branch no repositório selecionado.
    try:
        resultado = subprocess.run(
            ["git", *globais, "show-ref", "--verify", "--quiet", f"refs/heads/{args[0]}"],
            cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return resultado.returncode == 0


def checar_segmento(seg, cwd, pendente=False, tem_grafo=False):
    """Devolve None se liberado, ou o motivo do bloqueio."""
    seg = sem_prefixos(seg)
    if not seg:
        return None
    if seg[0] in ("for", "select", "case", "foreach"):  # for n in A B C: só a lista de valores
        return None
    prog, args = programa(seg[0]), seg[1:]
    if prog == "sed":
        # Um programa sed geral pode gravar com w/s///w ou executar comandos com e.
        script = args[1:] if args[:1] == ["-n"] else args
        if not script or not re.fullmatch(r"(?:\d+|\$)?(?:,(?:\d+|\$))?p", script[0]):
            return "sed fora do modo de leitura (impressão de linhas)"
        if any(a.startswith("-") for a in script[1:]):
            return "opções não permitidas no sed de leitura"
        prog, args = "sed-leitura", script[1:]
    if prog == "maestri":
        sub = next((a.lower() for a in args if not a.startswith("-")), "")
        return MSG_INICIO if pendente and sub in {"ask", "recruit"} else None
    if prog == "graphify" and args and args[0] in {"query", "path", "explain"}:
        return None
    if prog == "git":
        pos = git_subcomando(args)
        sub = args[pos] if pos < len(args) else ""
        subargs = args[pos + 1:]
        if sub not in GIT_INTEGRACAO or any(a.startswith("--output") for a in subargs):
            return "git fora dos comandos de integração ou com saída em arquivo"
        if sub == "checkout" and not checkout_de_branch(args[:pos], subargs, cwd):
            return "git checkout fora da troca para uma branch local confirmada"
        if sub in GIT_SO_COM_RESUMO and not (set(subargs) & GIT_FLAGS_RESUMO):
            return f"git {sub} sem --stat/--name-only (ler o diff é revisão, trabalho de outra família)"
        if sub == "log" and {"-p", "--patch"} & set(subargs):
            return "git log -p (ler diff)"
        return None
    if prog in PYTHON:
        if {"-c", "-m"} & set(args):
            return "python -c/-m (código solto)"
        script = next((a for a in args if not a.startswith("-")), None)
        sp = _norm(script, cwd) if script else None
        if pendente and sp == SCRIPTS / "maestri_batch.py":
            return MSG_INICIO
        ok = sp is not None and sp.suffix == ".py" and _dentro(sp, SKILL)
        return None if ok else "python fora dos scripts da skill"
    if prog in NEUTROS:
        return None
    if prog == "mkdir":
        alvos = [a for a in args if not a.startswith("-")]
        if pendente and any(alvo_despacho(a, cwd) for a in alvos):
            return MSG_INICIO
        return None if alvos and all(escrita_shell_permitida(a, cwd) for a in alvos) else "mkdir fora das áreas de coordenação"
    if prog in LEITORES or prog in FILTROS:
        alvos = _arquivos_lidos(prog, args)
        if tem_grafo and not alvos and prog in {"ls", "dir", "get-childitem"}:
            alvos = ["."]
        ruins = [a for a in alvos if not leitura_permitida(a, cwd)]
        if not ruins:
            return None
        motivo = f"{prog} em arquivo do projeto ({ruins[0]})"
        return f"{motivo}. {DICA_GRAFO}" if tem_grafo and prog in {"ls", "grep", "dir", "get-childitem"} else motivo
    if prog == "find" and tem_grafo:
        return f"comando de trabalho 'find'. {DICA_GRAFO}"
    return f"comando de trabalho '{prog}'"


def checar_comando(cmd, cwd, shell="Bash", pendente=False, tem_grafo=False):
    cmd = preparar_comando(cmd, shell)
    if cmd is None:
        return "heredoc que não consegui analisar com segurança"
    internos = re.findall(r"\$\(([^()]*)\)", cmd)
    if shell == "Bash":
        internos += re.findall(r"`([^`]*)`", cmd)
    for interno in internos:
        if interno.strip():
            motivo = checar_comando(interno, cwd, shell, pendente, tem_grafo)
            if motivo:
                return motivo
    partes = segmentos(cmd, cwd, shell)
    if partes is None:
        return "comando que não consegui analisar (aspas ou redirecionamento)"
    for args, redirecionamentos, pasta in partes:
        for operador, alvo, original in redirecionamentos:
            if ">" not in operador:
                continue
            livre = (
                (operador.endswith("&") and alvo.isascii() and alvo.isdecimal())
                or (shell == "Bash" and alvo == "/dev/null")
                or (shell == "PowerShell" and original.lower() == "$null")
            )
            if pendente and not livre and alvo_despacho(alvo, pasta):
                return MSG_INICIO
            if not livre and not escrita_shell_permitida(alvo, pasta):
                return f"redirecionamento para arquivo do projeto ({alvo})"
        motivo = checar_segmento(args, pasta, pendente, tem_grafo)
        if motivo:
            return motivo
    return None


def alvo_busca(nome, entrada, cwd):
    base = entrada.get("path")
    if nome != "Glob" or not entrada.get("pattern"):
        return base
    padrao = entrada["pattern"].replace("\\", "/")
    literal = re.split(r"[*?\[{]", padrao, maxsplit=1)[0]
    pasta = base or cwd
    if literal == padrao:
        return _norm(literal, pasta)
    if ".." in padrao[len(literal):].split("/"):
        return None
    prefixo, separador, _ = literal.rpartition("/")
    return _norm(prefixo + separador or ".", pasta)


def decidir(chamada, pendente=False):
    nome = chamada.get("tool_name", "")
    entrada = chamada.get("tool_input") or {}
    cwd = chamada.get("cwd") or os.getcwd()
    tem_grafo = (raiz(cwd) / "graphify-out").is_dir()
    if nome in {"Grep", "Glob"}:
        if leitura_permitida(alvo_busca(nome, entrada, cwd), cwd):
            return None
        if tem_grafo:
            return f"{FERRAMENTAS_TRABALHO[nome]}. {DICA_GRAFO}"
    if nome in FERRAMENTAS_TRABALHO:
        return FERRAMENTAS_TRABALHO[nome]
    if nome.startswith("mcp__"):
        return "ferramenta MCP (trabalho externo)"
    if nome == "Read":
        alvo = entrada.get("file_path")
        return None if leitura_permitida(alvo, cwd) else f"leitura de arquivo do projeto ({alvo}); peça um resumo ao Batedor"
    if nome in ("Write", "Edit", "MultiEdit"):
        alvo = entrada.get("file_path")
        if pendente and alvo_despacho(alvo, cwd):
            return MSG_INICIO
        return None if escrita_permitida(alvo, cwd) else f"edição de arquivo do projeto ({alvo})"
    if nome in SHELLS:
        return checar_comando(entrada.get("command", ""), cwd, nome, pendente, tem_grafo)
    return None


CASOS = [
    ("Bash", "maestri list", True),
    ("Bash", 'maestri check "Prisma" 2>&1 | tail -20', True),
    ("Bash", 'maestri ask "Prisma" --raw "\\r"', True),
    ("Bash", 'maestri ask "Prisma" "texto com \\"aspas\\" e C:\\Users\\x"', True),
    ("Bash", "git status --short && git diff --stat", True),
    ("Bash", "git diff src/app.ts", False),
    ("Bash", 'git commit -qm "feat: x"', True),
    ("Bash", "git log --oneline -5", True),
    ("Bash", "git log -p -3", False),
    ("Bash", f'python "{SCRIPTS / "maestri_batch.py"}" - <<\'EOF\'\n### Prisma | T1\nrode npm run build; sed -i x\nEOF', True),
    ("Bash", f'python "{SCRIPTS / "cotas.py"}"', True),
    ("Bash", f'python "{SCRIPTS / "criar_papel.py"}" "Faísca" --projeto P --raiz "C:/proj" --modelo M --familia Gemini --perfis Volume --aplicar', True),
    ("Bash", f'S="{SCRIPTS / "criar_papel.py"}"; python "$S" "Faísca" --projeto P', True),
    ("Bash", f'S="{SCRIPTS / "inventario.py"}"\npython "${{S}}"', True),
    ("Bash", 'S="src/x.py"; python "$S"', False),
    ("Bash", 'R=src; mkdir -p "$R/x"', False),
    ("Bash", 'S="$(pwd)/x.py"; python "$S"', False),
    ("Write", ".maestri/papeis/Faísca.md", True),
    ("Bash", "python -c \"open('x','w')\"", False),
    ("Bash", "npm run build", False),
    ("Bash", "cd app && npx vite build", False),
    ("Bash", "cat src/main.ts", False),
    ("Bash", "head -40 .maestri/relatorios/PJ-T1.md 2>&1", True),
    ("Bash", "echo oi > src/x.ts", False),
    ("Bash", "echo oi > .maestri/quadro/pendencias.md", True),
    ("Bash", "sed -i 's/a/b/' src/x.ts", False),
    ("Bash", 'maestri role write "Papel" "$(cat .maestri/papeis/x.md)"', True),
    ("Bash", 'maestri role write "Papel" "$(cat src/x.md)"', False),
    ("Bash", "grep -rn TODO src", False),
    ("Bash", 'for n in Brasa Neblina; do maestri check "$n" 2>&1 | head -15; done', True),
    ("Bash", "for f in src/*.ts; do cat $f; done", False),
    ("Bash", "sed -n 1,60p \"" + str(SKILL / "references" / "comunicacao.md") + "\"", True),
    ("Bash", "sed -n 1,60p src/app.ts", False),
    ("Bash", "if true; then npm test; fi", False),
    ("Bash", 'maestri check "Lente" | grep -i permission', True),
    ("PowerShell", "maestri list; git status --short", True),
    ("PowerShell", "Get-Content src\\app.ts", False),
    ("PowerShell", "Get-Content .maestri\\relatorios\\PJ-T1.md -TotalCount 30", True),
    ("PowerShell", '& "$env:MAESTRI_CLI" list', True),
    ("PowerShell", f"@'\n### Prisma | T1\nnpm run build\n'@ | python \"{SCRIPTS / 'maestri_batch.py'}\" -", True),
    ("Read", "src/app.ts", False),
    ("Read", ".maestri/relatorios/PJ-T1.md", True),
    ("Read", "AGENTS.md", True),
    ("Read", str(SKILL / "SKILL.md"), True),
    ("Write", ".maestri/despachos/R1.md", True),
    ("Write", "src/app.ts", False),
    ("Edit", "README.md", False),
    ("Grep", "", False),
    ("WebSearch", "", False),
    ("Agent", "", False),
    ("mcp__claude_ai_Figma__get_screenshot", "", False),
    ("Skill", "", True),
    ("AskUserQuestion", "", True),
]


def teste():
    sys.stdout.reconfigure(encoding="utf-8")
    cwd = str(SKILL.parent.parent)  # finge ser a raiz de um projeto
    erros = 0
    for nome, alvo, liberar in CASOS:
        chave = "command" if nome in ("Bash", "PowerShell") else "file_path"
        motivo = decidir({"tool_name": nome, "tool_input": {chave: alvo} if alvo else {}, "cwd": cwd})
        ok = (motivo is None) == liberar
        erros += not ok
        primeira = alvo.splitlines()[0][:70] if alvo else ""
        extra = "" if ok else f"  <- esperado {'libera' if liberar else 'bloqueia'} ({motivo})"
        print(f"{'ok ' if ok else 'ERR'} {'libera' if motivo is None else 'bloqueia':8} {nome}: {primeira}{extra}")
    print(f"{len(CASOS) - erros}/{len(CASOS)} casos ok")
    return 1 if erros else 0


def normalizar_ferramenta(chamada, cli, cwd):
    if cli == "claude":
        return chamada
    if cli == "agy":
        ferramenta = chamada.get("toolCall")
        if not isinstance(ferramenta, dict):
            return None
        nome, entrada = ferramenta.get("name"), ferramenta.get("args")
    else:
        nome, entrada = chamada.get("tool_name"), chamada.get("tool_input")
    if not isinstance(nome, str) or not nome:
        return None
    if not isinstance(entrada, dict):
        return None
    if cli == "codex" and entrada.get("workdir"):
        if not isinstance(entrada["workdir"], str):
            return None
        cwd = _norm(entrada["workdir"], cwd)
    if (cli == "agy" and nome == "run_command") or (cli == "codex" and nome == "Bash"):
        if cli == "agy":
            entrada = {
                "command": entrada.get("CommandLine"),
                "run_in_background": entrada.get("IsDaemon"),
            }
        if not isinstance(entrada.get("command"), str) or not entrada["command"].strip():
            return None
        nome = "PowerShell" if os.name == "nt" else "Bash"
    elif cli == "agy" and nome in FERRAMENTAS_AGY:
        if not isinstance(entrada.get("Path"), str) or not entrada["Path"].strip():
            return None
        nome, entrada = FERRAMENTAS_AGY[nome], {"file_path": entrada["Path"]}
    return {**chamada, "tool_name": nome, "tool_input": entrada, "cwd": cwd}


def decidir_patch(chamada, pendente):
    comando = chamada["tool_input"].get("command")
    linhas = comando.strip().splitlines() if isinstance(comando, str) else []
    invalido = "formato de apply_patch não reconhecido"
    if not linhas or linhas[0] != "*** Begin Patch" or linhas[-1] != "*** End Patch":
        return invalido
    alvos = []
    for linha in linhas[1:-1]:
        if achado := PATCH_ARQUIVO.fullmatch(linha):
            alvos.append(achado[1])
        elif linha.startswith("*** ") and linha != "*** End of File":
            return invalido
    if not alvos:
        return invalido
    for alvo in alvos:
        escrita = {**chamada, "tool_name": "Write", "tool_input": {"file_path": alvo}}
        if motivo := decidir(escrita, pendente):
            return motivo
    return None


def responder(cli, motivo=None, *, pos=False):
    if cli == "agy":
        saida = {} if pos else {"decision": "deny" if motivo else "allow"}
        if motivo:
            saida["reason"] = motivo
        print(json.dumps(saida))
    elif motivo:
        sys.stderr.buffer.write(motivo.encode("utf-8"))
        return 2
    return 0


def inventario_concluido(chamada, cli):
    if cli == "agy":
        return not chamada.get("error")
    if cli == "codex":
        # Codex também emite PostToolUse após falha e pode enviar só o stdout.
        resposta = chamada.get("tool_response")
        return isinstance(resposta, str) and {"== CLIs", "== Cotas"} <= set(resposta.splitlines())
    return True


def main():
    parser = parser_cli()
    parser.add_argument("--teste", action="store_true")
    parser.add_argument("--portao", action="store_true")
    args = parser.parse_args()
    if args.teste:
        return teste()
    if os.environ.get("MAESTRO_GUARDA", "").lower() in ("off", "desligado", "0"):
        return responder(args.cli)
    try:
        chamada = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
    except json.JSONDecodeError:
        chamada = None
    if not isinstance(chamada, dict):
        return 0 if args.cli == "claude" else responder(args.cli, "Payload de hook inválido.")
    chamada = normalizar_sessao(chamada, args.cli)
    evento = chamada.get("hook_event_name")
    pos = evento == "PostToolUse"
    if args.cli != "claude" and evento not in ("PreToolUse", "PostToolUse"):
        return responder(args.cli, "Evento de hook inválido.")
    cwd = chamada.get("cwd") or os.getcwd()
    ferramenta = normalizar_ferramenta(chamada, args.cli, cwd)
    if ferramenta is None:
        return responder(args.cli, None if pos else "Payload de ferramenta inválido.", pos=pos)
    estado = marcador(chamada, raiz(cwd))
    entrada = ferramenta.get("tool_input") or {}
    nome = ferramenta.get("tool_name", "")
    if pos:
        if (estado is not None and nome in SHELLS
                and not entrada.get("run_in_background") and inventario_concluido(chamada, args.cli)
                and inventario_executado(entrada.get("command", ""), ferramenta.get("cwd") or cwd, nome)):
            estado.parent.mkdir(parents=True, exist_ok=True)
            estado.touch()
        return responder(args.cli, pos=True)
    # Presets antigos chamam este script sem instalar o PostToolUse.
    pendente = args.portao and estado is not None and not estado.is_file()
    if args.cli == "codex" and nome == "apply_patch":
        motivo = decidir_patch(ferramenta, pendente)
    elif args.cli == "agy" and nome == "manage_task" and entrada.get("Action") in ("list", "status"):
        motivo = None
    elif (args.cli != "claude" and nome not in (*SHELLS, "Read", "Write", "Edit",
                                               "ask_question", "request_user_input", "update_plan")):
        motivo = f"ferramenta fora do trabalho de coordenação ({nome})"
    else:
        motivo = decidir(ferramenta, pendente=pendente)
    if motivo:
        motivo = motivo if motivo == MSG_INICIO else MSG.format(motivo=motivo)
    return responder(args.cli, motivo)


if __name__ == "__main__":
    sys.exit(main())
