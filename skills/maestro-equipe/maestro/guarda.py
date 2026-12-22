"""Hook PreToolUse que impede o Maestro de executar trabalho.

O Maestro coordena: comandos `maestri`, git de integração, scripts desta skill,
leitura de relatórios e escrita só em .maestri/ (despachos, quadro, contexto).
Todo o resto (editar o projeto, ler código, pesquisar, buildar) é trabalho e
deve ser despachado a um terminal do Maestri ou a um subagente Claude (Agent/Task),
que conta como produtor (decisão do usuário em 2026-12-11).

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

from inicio import COMANDO, INVENTARIO, marcador, normalizar_sessao, parser_cli

SKILL = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL / "scripts"
BATCH = (SCRIPTS / "maestri_batch.py").as_posix()
MAGI_LOCK = SCRIPTS / "magi_lock.py"
MAGI_PEDIDO = SCRIPTS / "magi_pedido.py"
MAGI_CONTEXTO = {
    SCRIPTS / "retomar.py": ({"--raiz", "--como", "--sessao"}, {"--delta", "--marcar"}),
    SCRIPTS / "montar_magi.py": ({"--raiz"}, {"--mostrar", "--aplicar"}),
}
sys.path.insert(0, str(SCRIPTS))
from magi_estado import resolver_raiz
from magi_lock import _alvo_e_escopo, _subcomando_sintatico, _validar_git, mensagem_commit_utf8

MSG = (
    "BLOQUEADO pelo kit do Maestro: {motivo}. Pare. Não procure outra rota. "
    f"Despache a tarefa a um terminal pelo {BATCH}."
)

MSG_INICIO = f"Inicie a sessão no Bash ou PowerShell rodando primeiro: {COMANDO}"
MSG_LOCK_GIT = "git de escrita exige o lock do MAGI. Execute os comandos na ordem, após o sucesso de cada um:"
DIAGNOSTICO_INICIO = (
    " O portão ainda não registrou o PostToolUse do inventário nesta sessão e neste projeto. "
    "Se o inventário terminou com sucesso, confira o matcher, o formato da resposta e o ID da sessão."
)
DICA_GRAFO = 'Para localizar um arquivo ou conceito, use graphify query "<termo>".'

FERRAMENTAS_TRABALHO = {
    "Grep": "busca no código",
    "Glob": "exploração de arquivos",
    "WebSearch": "pesquisa na web",
    "WebFetch": "leitura de página web",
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
GIT_ESCRITA = {"add", "commit", "push", "restore", "stash"}
GIT_INTEGRACAO = GIT_ESCRITA | {
    "branch", "checkout", "diff", "log", "remote", "rev-parse", "show", "status", "switch",
    "tag", "worktree",
}
GIT_SO_COM_RESUMO = {"diff", "show"}
GIT_FLAGS_RESUMO = {"--stat", "--shortstat", "--numstat", "--name-only", "--name-status", "--check", "--summary"}
GIT_FLAGS_GLOBAIS = {"--no-pager", "--paginate", "--literal-pathspecs", "--no-optional-locks"}
GIT_FLAGS_COM_VALOR = {"-C", "-c", "--git-dir", "--work-tree"}
GIT_FLAGS_COM_IGUAL = ("--git-dir=", "--work-tree=")
GIT_CONFIG_SEGURA = {"core.quotepath=true", "core.quotepath=false"}
AMBIENTE_SEGURO = {"LANG", "LC_ALL", "PYTHONUTF8"}
AMBIENTE_SESSAO_SENSIVEL = re.compile(
    r"^(?:GIT_|PYTHON|MAESTR[IO]_|LD_|DYLD_|PATH$|PATHEXT$|HOME$|USERPROFILE$|BASH_ENV$|ENV$|IFS$)",
    re.I,
)
AREAS_ESCRITA_SHELL = ("despachos", "quadro", "contexto")
SHELLS = ("Bash", "PowerShell")
FERRAMENTAS_AGY = {"read_file": "Read", "write_file": "Write", "edit_file": "Edit"}
PATCH_ARQUIVO = re.compile(r"\*\*\* (?:Add File|Delete File|Update File|Move to): (.+)")
PYTHON = ("python", "python3", "py")
ESTRUTURA_SHELL = r"""
    (?P<espaco>[^\S\n]+)
    | (?P<comentario>\#[^\n]*)
    | (?P<redir>(?:\d+|\*)?(?:>>?|<<?<?)&?|&>>?)
    | (?P<separador>&&|\|\||[;&|()\n])
    | (?P<palavra>PALAVRA)
"""
TOKEN_SHELL = re.compile(ESTRUTURA_SHELL.replace(
    "PALAVRA", r"""(?:'[^']*'|"(?:\\.|[^"\\])*"|\\.|[^\s;&|<>()'"\\])+""",
), re.X)
PS_SIMPLES = r"""'(?:[^']|'')*'"""
PS_DUPLAS = r'''"(?:`.|[^"`])*"'''
TOKEN_POWERSHELL = re.compile(ESTRUTURA_SHELL.replace(
    "PALAVRA", rf"""(?:{PS_SIMPLES}|{PS_DUPLAS}|[^\s;&|<>()'"`])+""",
), re.X)
SUBSTITUICAO_SIMPLES = re.compile(r'''"\$\(cat ((?!-)[\w./-]+)\)"''')
Segmento = namedtuple("Segmento", "args redirecionamentos cwd originais separador")
LEITORES_PS = {
    "get-content": "get-content", "gc": "get-content", "cat": "get-content", "type": "get-content",
    "get-item": "get-item", "gi": "get-item", "select-string": "select-string", "sls": "select-string",
}
OPCOES_PS = {
    "get-content": ({"-encoding", "-totalcount", "-tail", "-head", "-first", "-last", "-readcount"},
                    {"-raw", "-force", "-asbytestream"}),
    "get-item": (set(), {"-force"}),
    "select-string": ({"-context", "-encoding", "-pattern", "-culture"},
                      {"-simplematch", "-casesensitive", "-allmatches", "-notmatch", "-list", "-quiet", "-raw"}),
}
CODIFICACOES_PS = {
    "utf8", "utf8nobom", "utf8bom", "ascii", "unicode", "default", "oem",
    "bigendianunicode", "utf32", "utf7", "latin1",
}
ATOMO_PS = r"""(?:'[^']*'|"[^"]*"|[^,\s'"]+)"""
LISTA_PS = re.compile(rf"{ATOMO_PS}(?:,{ATOMO_PS})*,?")
ATRIBUICAO_PS = re.compile(r"""\$([A-Za-z_]\w*)\s*=\s*'([^']+)'""")
CAMINHO_PS = re.compile(r"""(?:[A-Za-z]:)?[^:$%`*?\[\]{}<>|\x00]+""")
ENCODING_PS = re.compile(
    r"\[Console\]::OutputEncoding\s*=\s*\[Text\.Encoding\]::UTF8", re.I,
)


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


def entrada_de_skill_instalada(p):
    if p.name.lower() != "skill.md":
        return False
    for cliente in (".agents", ".codex", ".claude"):
        pasta = Path.home() / cliente / "skills"
        if pasta.is_dir() and any(_norm(skill, None) == p.parent for skill in pasta.iterdir() if skill.is_dir()):
            return True
    return False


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
    if entrada_de_skill_instalada(p):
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


def escrita_shell_permitida(caminho, cwd, raiz):
    # Só autorize destinos literais. O shell pode expandir um padrão para vários arquivos.
    if re.search(r"[$`*?\[\]{},~%]", caminho):
        return False
    alvo = _norm(caminho, cwd)
    base = raiz / ".maestri"
    return alvo is not None and any(_dentro(alvo, base / pasta) for pasta in AREAS_ESCRITA_SHELL)


def sem_heredoc(cmd, shell):
    """Remove corpos de heredoc e here-strings (o texto do despacho pode citar npm, sed etc.)."""
    if shell == "PowerShell":
        def remover(match):
            texto = match.group()
            inicio = cmd.rfind("\n", 0, match.start()) + 1
            prefixo = cmd[inicio:match.start()]
            lexemas = list(TOKEN_POWERSHELL.finditer(prefixo))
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


def _palavra_powershell(texto):
    if texto.startswith("--message=") and texto[10:11] in {"'", '"'}:
        return "--message=" + _palavra_powershell(texto[10:])
    if re.fullmatch(PS_SIMPLES, texto):
        return texto[1:-1].replace("''", "'")
    if re.fullmatch(PS_DUPLAS, texto):
        return texto[1:-1].replace('`"', '"')
    return texto


def segmentos(cmd, cwd, shell):
    """Separa comandos literais e acompanha a pasta para os próximos segmentos."""
    # Preserva a distinção entre operadores e palavras entre aspas.
    lexer = TOKEN_POWERSHELL if shell == "PowerShell" else TOKEN_SHELL
    saida, args, originais, redirecionamentos, pastas = [], [], [], [], []
    operador, pos = None, 0
    for token in lexer.finditer(cmd + "\n"):
        if token.start() != pos:
            return None
        pos = token.end()
        tipo, texto = token.lastgroup, token.group()
        if tipo == "palavra":
            palavra = _palavra_powershell(texto) if shell == "PowerShell" else shlex.split(texto)[0]
            if operador is None:
                args.append(palavra)
                originais.append(texto)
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
            saida.append(Segmento(args, redirecionamentos, cwd, originais, texto))
            if texto in {";", "\n", "&&"} and len(args) == 2 and programa(args[0]) in ("cd", "set-location"):
                cwd = _norm(args[1], cwd)
            if texto == "(":
                pastas.append(cwd)
            elif texto == ")" and pastas:
                cwd = pastas.pop()
            args, originais, redirecionamentos = [], [], []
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
    tem_padrao = False
    for a in args:
        if pular:
            pular = False
            continue
        if prog in {"grep", "select-string", "findstr"} and (a == "-e" or a.lower() == "-pattern"):
            pular, tem_padrao = True, True
            continue
        if prog == "grep" and a.startswith(("-e", "--regexp=")):
            tem_padrao = True
            continue
        if a in OPCOES_COM_VALOR:
            pular = True
            continue
        if a.startswith("-"):
            continue
        arquivos.append(a)
    if prog in {"grep", "select-string", "findstr"} and not tem_padrao:
        arquivos = arquivos[1:]
    return None if any("," in a for a in arquivos) else arquivos


def _valores_ps(tokens):
    """Mantém vírgulas entre aspas e une listas separadas por espaços."""
    grupo = []
    for token in tokens:
        if not LISTA_PS.fullmatch(token):
            raise ValueError
        valores = re.findall(ATOMO_PS, token)
        if any(v.startswith("@") or ("`" in v and not v.startswith("'")) for v in valores):
            raise ValueError
        grupo.extend(valores)
        if not token.endswith(","):
            yield grupo
            grupo = []
    if grupo:
        raise ValueError


def _caminho_ps(token, variaveis):
    if token.startswith("'"):
        caminho = token[1:-1]
    else:
        caminho = token[1:-1] if token.startswith('"') else token
        prefixo = re.match(r"^\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))(?=/|$)", caminho)
        if prefixo:
            valor = variaveis.get((prefixo[1] or prefixo[2]).lower())
            if valor is None:
                raise ValueError
            caminho = valor + caminho[prefixo.end():]
    if not CAMINHO_PS.fullmatch(caminho) or caminho.startswith("//") or re.match(r"^[A-Za-z]:(?!/)", caminho):
        raise ValueError
    return caminho


def _arquivos_lidos_ps(prog, tokens, variaveis):
    opcoes, chaves = OPCOES_PS[prog]
    alvos, posicionais = [], []
    tem_padrao = False
    grupos = iter(_valores_ps(tokens))
    for grupo in grupos:
        opcao = grupo[0].lower()
        if not opcao.startswith("-"):
            posicionais.append(grupo)
            continue
        if len(grupo) != 1:
            raise ValueError
        if opcao in chaves:
            continue
        if opcao not in opcoes | {"-path", "-literalpath"}:
            raise ValueError
        valores = next(grupos, [])
        if not valores or valores[0].startswith("-"):
            raise ValueError
        if opcao in {"-path", "-literalpath"}:
            alvos.extend(valores)
        elif opcao == "-pattern":
            tem_padrao = True
        elif opcao == "-encoding":
            if len(valores) != 1 or valores[0].strip("\"'").lower() not in CODIFICACOES_PS:
                raise ValueError
        elif opcao == "-context":
            if len(valores) > 2 or not all(re.fullmatch(r"[0-9]+", v) for v in valores):
                raise ValueError
        elif len(valores) != 1:
            raise ValueError
    if prog == "select-string" and not tem_padrao:
        posicionais = posicionais[1:]
    alvos.extend(a for grupo in posicionais for a in grupo)
    if prog != "select-string" and not alvos:
        raise ValueError
    return [_caminho_ps(a, variaveis) for a in alvos]


def sem_prefixos(seg):
    while seg and (re.match(r"^[A-Za-z_]\w*=", seg[0]) or seg[0] in ("&", "") or seg[0] in PALAVRAS_SHELL):
        seg = seg[1:]
    return seg


def alvo_despacho(caminho, cwd):
    p = _norm(caminho, cwd)
    partes = [parte.lower() for parte in p.parts] if p else []
    return any(partes[i:i + 2] == [".maestri", "despachos"] for i in range(len(partes)))


def script_python(args):
    # Teste primeiro os prefixos completos com as duas opções.
    for prefixo in (["-u", "-X", "utf8"], ["-X", "utf8", "-u"], ["-X", "utf8"], ["-u"]):
        if args[:len(prefixo)] == prefixo:
            args = args[len(prefixo):]
            break
    return args[0] if args and not args[0].startswith("-") else None


def inventario_executado(cmd, cwd, shell="Bash"):
    cmd = preparar_comando(cmd, shell)
    if cmd is None:
        return False
    for args, _, pasta, _, _ in segmentos(cmd, cwd, shell) or ():
        if not args or programa(args[0]) not in PYTHON:
            continue
        if _norm(script_python(args[1:]), pasta) == INVENTARIO:
            return True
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


def git_literais(originais, argc, shell):
    # A transação precisa executar o mesmo argv que foi conferido pelo hook.
    simples = PS_SIMPLES if shell == "PowerShell" else r"""'[^']*'"""
    duplas = r'''"(?:`"|[^"$`\r\n])*"''' if shell == "PowerShell" else r'''"(?:[^"\\$`\r\n]|\\[^\\$`\r\n])*"'''
    nu = r'''[^'"$`~*?\[\]{}%@#\s]+''' if shell == "PowerShell" else r'''[^'"\\$`~*?\[\]{}%@#\s]+'''
    if shell == "Bash":
        literal = rf"(?:{simples}|{duplas}|{nu}|\\['\" ])+"
    else:
        literal = rf"(?:(?:--message=)?(?:{simples}|{duplas})|{nu})"
    return len(originais) == argc and all(re.fullmatch(literal, token) for token in originais)


def git_integracao(args, cwd):
    pos = git_subcomando(args)
    globais = iter(args[:pos])
    for opcao in globais:
        if opcao in GIT_FLAGS_COM_VALOR:
            valor = next(globais, "")
            if opcao == "-c" and valor.casefold() not in GIT_CONFIG_SEGURA:
                return "git -c fora da lista de configurações de leitura permitidas"
    sub = args[pos] if pos < len(args) else ""
    subargs = args[pos + 1:]
    if sub not in GIT_INTEGRACAO or any(a.startswith("--output") for a in subargs):
        return "git fora dos comandos de integração ou com saída em arquivo"
    if sub == "checkout" and not checkout_de_branch(args[:pos], subargs, cwd):
        return "git checkout fora da troca para uma branch local confirmada"
    if sub == "switch" and (len(subargs) != 1 or subargs[0].startswith("-")):
        return "git switch exige somente o nome da branch"
    if sub in GIT_SO_COM_RESUMO and not (set(subargs) & GIT_FLAGS_RESUMO):
        return f"git {sub} sem --stat/--name-only (ler o diff é revisão, trabalho de outra família)"
    if sub == "log" and {"-p", "--patch"} & set(subargs):
        return "git log -p (ler diff)"
    if sub in {"branch", "tag"}:
        listagem = subargs[:1] in (["--list"], ["-l"]) and all(not a.startswith("-") for a in subargs[1:])
        flags_branch = {"-a", "-r", "-v", "-vv", "--show-current"} if sub == "branch" else set()
        if not listagem and not set(subargs) <= flags_branch:
            return f"git {sub} fora do modo de consulta"
    if sub == "remote" and subargs not in ([], ["-v"], ["--verbose"]):
        if subargs[:1] not in (["show"], ["get-url"]):
            return "git remote fora do modo de consulta"
    if sub == "worktree" and (subargs[:1] != ["list"] or not set(subargs[1:]) <= {"--porcelain", "-v", "--verbose", "-z"}):
        return "git worktree fora do modo de consulta"
    return None


def git_validar_escrita(raiz, comando, caminhos, mensagem_utf8=None):
    alvo, _ = _alvo_e_escopo(raiz, [comando], caminhos)
    motivo = git_integracao(comando[1:], raiz)
    if motivo:
        raise ValueError(motivo)
    if mensagem_commit_utf8([comando], mensagem_utf8) is not None:
        return
    subcomando, subargs = _subcomando_sintatico(comando)
    if subcomando == "commit":
        mensagem = False
        args = iter(subargs)
        for arg in args:
            if arg in ("-m", "--message", "-F", "--file"):
                valor = next(args)
            elif arg.startswith(("--message=", "--file=")):
                arg, valor = arg.split("=", 1)
            else:
                continue
            mensagem = True
            if arg in ("-F", "--file") and (valor == "-" or not leitura_permitida(valor, alvo)):
                raise ValueError("arquivo de mensagem de commit fora das áreas de leitura")
        if not mensagem:
            raise ValueError("git commit exige uma mensagem explícita")


def validar_magi_lock(args, cwd, raiz):
    if args in (["--help"], ["-h"], ["run", "--help"], ["run", "-h"]):
        return
    if args[:1] == ["--raiz"]:
        if len(args) < 2 or Path(cwd, args[1]).resolve() != raiz:
            raise ValueError("magi_lock.py exige a raiz deste projeto")
        args = args[2:]
    elif resolver_raiz(cwd=cwd) != raiz:
        raise ValueError("magi_lock.py exige a raiz deste projeto")
    if args[:1] != ["run"] or "--" not in args:
        raise ValueError("use magi_lock.py run --recurso git --dono NOME -- git ...")
    separador = args.index("--")
    opcoes, comando = args[1:separador], args[separador + 1:]
    if len(opcoes) % 2:
        raise ValueError("opções incompletas de magi_lock.py")
    valores, caminhos = {}, []
    for opcao, valor in zip(opcoes[::2], opcoes[1::2]):
        if not valor or valor.startswith("-"):
            raise ValueError(f"valor inválido para {opcao}")
        if opcao == "--caminho":
            caminhos.append(valor)
        elif opcao in ("--recurso", "--dono", "--head", "--index", "--mensagem-utf8") and opcao not in valores:
            valores[opcao] = valor
        else:
            raise ValueError(f"opção inválida ou repetida de magi_lock.py: {opcao}")
    if valores.get("--recurso") != "git" or not valores.get("--dono", "").strip():
        raise ValueError("magi_lock.py exige --recurso git e --dono NOME")
    git_validar_escrita(raiz, comando, caminhos, valores.get("--mensagem-utf8"))


def mensagem_para_transporte(opcoes):
    mensagens, restantes = [], []
    args = iter(opcoes)
    for arg in args:
        if arg in ("-qm", "-m", "--message"):
            if arg == "-qm":
                restantes.append("-q")
            mensagens.append(next(args))
        elif arg.startswith("--message="):
            mensagens.append(arg.split("=", 1)[1])
        else:
            restantes.append(arg)
    return restantes, "\n\n".join(m.rstrip("\n") for m in mensagens).encode("utf-8").hex() if mensagens else None


def sugerir_git(args, cwd, raiz, caminhos_anteriores):
    sub, *opcoes = args
    caminhos = []
    mensagem_utf8 = None
    pasta = Path(cwd).resolve()
    if not _dentro(pasta, raiz):
        pasta = raiz
    if sub in ("add", "restore", "stash"):
        if "--" in opcoes:
            separador = opcoes.index("--")
        elif sub == "add" and all(not a.startswith("-") for a in opcoes):
            separador = 0
            opcoes = ["--", *opcoes]
        else:
            raise ValueError(f"git {sub} exige caminhos explícitos após --")
        for nome in opcoes[separador + 1:]:
            # Preserve the final component for a tracked symlink, but never a parent alias.
            alvo = pasta / nome
            if re.search(r"[*?\[\]]", nome) or ".." in alvo.parts or alvo.parent.resolve() != alvo.parent:
                raise ValueError(f"caminho Git precisa ser literal e sem alias: {nome}")
            caminhos.append(alvo.relative_to(raiz).as_posix())
        opcoes = opcoes[:separador] + ["--", *caminhos]
    elif sub == "commit":
        if opcoes[:1] == ["-qm"]:
            opcoes = ["-q", "-m", *opcoes[1:]]
        saida = subprocess.run(
            ["git", "diff", "--cached", "--no-renames", "--name-only", "-z"], cwd=raiz,
            capture_output=True, timeout=5, check=True,
        ).stdout
        caminhos = list(dict.fromkeys([*(os.fsdecode(p) for p in saida.split(b"\0") if p),
                                       *caminhos_anteriores]))
        git_validar_escrita(raiz, ["git", sub, *opcoes], caminhos)
        opcoes, mensagem_utf8 = mensagem_para_transporte(opcoes)
    comando = ["git", sub, *opcoes]
    git_validar_escrita(raiz, comando, caminhos, mensagem_utf8)
    if sub == "add":
        caminhos_anteriores.extend(caminhos)
    dono = os.environ.get("MAESTRO_NOME") or os.environ.get("MAESTRI_TERMINAL_ID") or "Maestro"
    argv = ["python", MAGI_LOCK.as_posix(), "--raiz", raiz.as_posix(), "run", "--recurso", "git", "--dono", dono]
    for caminho in caminhos:
        argv.extend(["--caminho", caminho])
    if mensagem_utf8 is not None:
        argv.extend(["--mensagem-utf8", mensagem_utf8])
    argv.extend(["--", *comando])
    if any(re.search(r"['$`\r\n]", item) for item in argv):
        raise ValueError("a sugestão exige argumentos literais sem apóstrofo, cifrão ou crase")
    # Single quotes preserve literal arguments in both Bash and PowerShell.
    return " ".join(item if re.fullmatch(r"[\w./:=+-]+", item) else f"'{item}'" for item in argv)


def validar_magi_contexto(script, args, cwd, raiz):
    com_valor, flags = MAGI_CONTEXTO[script]
    argumentos = iter(args)
    for arg in argumentos:
        if arg in flags or arg in ("-h", "--help"):
            continue
        opcao, igual, valor = arg.partition("=")
        if opcao not in com_valor:
            raise ValueError(f"opção fora do contrato de {script.name}: {arg}")
        valor = valor if igual else next(argumentos, "")
        if not valor or valor.startswith("-"):
            raise ValueError(f"valor inválido para {opcao}")
        if opcao == "--raiz" and Path(cwd, valor).resolve() != raiz:
            raise ValueError(f"{script.name} exige a raiz deste projeto")


def validar_magi_pedido(args, cwd, raiz):
    if args[:1] == ["--raiz"]:
        if len(args) < 2 or Path(cwd, args[1]).resolve() != raiz:
            raise ValueError("magi_pedido.py exige a raiz deste projeto")
        args = args[2:]
    elif resolver_raiz(cwd=cwd) != raiz:
        raise ValueError("magi_pedido.py exige a raiz deste projeto")
    if not _dentro((raiz / ".maestri" / "quadro").resolve(), raiz):
        raise ValueError("o diário do MAGI precisa ficar dentro deste projeto")
    if args in (["--help"], ["-h"]):
        return
    parametros = {
        "assumir": (), "estado": (), "oferecer": ("--para",), "aceitar": ("--geracao",),
        "cancelar": ("--geracao",), "voto": ("--versao", "--mocao", "--voto"),
    }
    if len(args) < 2 or args[0] not in parametros or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args[1]):
        raise ValueError("magi_pedido.py exige um subcomando e um ID válidos")
    sub, _, *opcoes = args
    vistos = {}
    argumentos = iter(opcoes)
    for opcao in argumentos:
        if sub == "voto" and opcao == "--irreversivel" and opcao not in vistos:
            vistos[opcao] = [True]
            continue
        if opcao not in parametros[sub] or (opcao in vistos and opcao != "--voto"):
            raise ValueError(f"opção inválida ou repetida de magi_pedido.py: {opcao}")
        valor = next(argumentos, "")
        if not valor.strip() or valor.startswith("-"):
            raise ValueError(f"valor inválido para {opcao}")
        if opcao in ("--geracao", "--versao") and not re.fullmatch(r"[1-9][0-9]*", valor):
            raise ValueError(f"{opcao} exige um inteiro positivo")
        if opcao == "--voto":
            nome, igual, escolha = valor.partition("=")
            if not igual or not nome.strip() or escolha not in ("aprovar", "rejeitar", "ausente"):
                raise ValueError("--voto exige NAME=aprovar|rejeitar|ausente")
        vistos.setdefault(opcao, []).append(valor)
    if not set(parametros[sub]) <= vistos.keys() or len(vistos.get("--voto", [])) > 3:
        raise ValueError("opções obrigatórias ausentes ou mais de três votos")


def checar_segmento(seg, cwd, raiz, pendente=False, tem_grafo=False, *,
                    leitura_ps=None, originais=(), sugestoes=None, caminhos_anteriores=None, shell="Bash"):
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
        if motivo := git_integracao(args, cwd):
            return motivo
        pos = git_subcomando(args)
        sub = args[pos]
        if sub in GIT_ESCRITA and not (sub == "stash" and args[pos + 1:pos + 2] in (["list"], ["show"])):
            if pos or not git_literais(originais, len(seg), shell) or resolver_raiz(cwd=cwd) != raiz:
                if args[:1] == ["-C"] and len(args) >= 4:
                    return (
                        "git -C de escrita exige magi_lock.py "
                        "(ex.: magi_lock.py run --recurso git --dono NOME -- git -C <worktree> ...)"
                    )
                return "git de escrita exige argumentos literais e a raiz deste projeto, sem opções globais"
            try:
                comando = sugerir_git(args, cwd, raiz, caminhos_anteriores)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                return f"git de escrita fora do contrato do lock: {exc}"
            sugestoes.append(comando)
        return None
    if prog in PYTHON:
        arquivo = script_python(args)
        sp = _norm(arquivo, cwd)
        if sp in (MAGI_LOCK, MAGI_PEDIDO) or sp in MAGI_CONTEXTO:
            literal = re.sub(r"^/([a-zA-Z])/", r"\1:/", arquivo) if os.name == "nt" else arquivo
            if not git_literais(originais, len(seg), shell) or Path(cwd, literal).resolve() != sp:
                return "scripts MAGI exigem argumentos literais"
            argumentos = args[args.index(arquivo) + 1:]
            try:
                if sp == MAGI_LOCK:
                    validar_magi_lock(argumentos, cwd, raiz)
                elif sp == MAGI_PEDIDO:
                    validar_magi_pedido(argumentos, cwd, raiz)
                else:
                    validar_magi_contexto(sp, argumentos, cwd, raiz)
            except (ValueError, OSError) as exc:
                return str(exc)
            return None
        if sp is not None and sp.name.casefold() in {p.name for p in (*MAGI_CONTEXTO, MAGI_LOCK, MAGI_PEDIDO)}:
            return "script MAGI fora do caminho autorizado da skill"
        if {"-c", "-m"} & set(args):
            return "python -c/-m (código solto)"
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
        return None if alvos and all(escrita_shell_permitida(a, cwd, raiz) for a in alvos) else "mkdir fora das áreas de coordenação"
    if leitura_ps is not None or prog in LEITORES or prog in FILTROS:
        alvos = leitura_ps if leitura_ps is not None else _arquivos_lidos(prog, args)
        if alvos is None:
            return f"lista de caminhos de leitura não reconhecida ({prog})"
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


def substituicoes_reconhecidas(cmd, shell):
    if shell == "Bash" and re.search(r"\\\r?\n", cmd):
        return False
    lexer = TOKEN_POWERSHELL if shell == "PowerShell" else TOKEN_SHELL
    for token in lexer.finditer(cmd):
        texto = token.group()
        if token.lastgroup == "separador" and texto == "(" and token.start() and cmd[token.start() - 1] == "$":
            return False
        if token.lastgroup != "palavra" or ("$(" not in texto and "`" not in texto):
            continue
        if re.fullmatch(PS_SIMPLES if shell == "PowerShell" else r"'[^']*'", texto):
            continue
        if shell == "Bash" and SUBSTITUICAO_SIMPLES.fullmatch(texto):
            continue
        if shell == "PowerShell" and re.fullmatch(r'''"(?:`"|[^"$`])*"''', texto):
            continue
        return False
    return True


def ambiente_permitido(originais, args, shell):
    prefixos = originais[:len(originais) - len(args)]
    protegido = bool(args) and programa(args[0]) in ("git", "maestri", *PYTHON)
    for prefixo in prefixos:
        nome, igual, valor = prefixo.partition("=")
        if not igual or not re.fullmatch(r"[A-Za-z_]\w*", nome):
            continue
        if not protegido and not AMBIENTE_SESSAO_SENSIVEL.match(nome):
            continue
        if shell != "Bash" or nome not in AMBIENTE_SEGURO:
            return False
        valores = {"0", "1"} if nome == "PYTHONUTF8" else {"C", "C.UTF-8", "en_US.UTF-8", "pt_BR.UTF-8"}
        if valor not in valores:
            return False
    return True


def checar_comando(cmd, cwd, raiz, shell="Bash", pendente=False, tem_grafo=False):
    cmd = sem_heredoc(cmd, shell)
    if cmd is None:
        return "heredoc que não consegui analisar com segurança"
    expandido = expandir_variaveis(cmd) if shell == "Bash" else cmd
    houve_expansao = expandido != cmd
    if not all(substituicoes_reconhecidas(texto, shell) for texto in (cmd, expandido)):
        return "substituição de comando fora do formato de leitura literal"
    partes = segmentos(expandido, cwd, shell)
    if partes is None:
        return "comando que não consegui analisar (aspas ou redirecionamento)"
    variaveis = {"home": Path.home().as_posix()}
    sequencia_simples = all(s.separador in {";", "\n", "|"} for s in partes)
    anterior = None
    sugestoes, caminhos_anteriores = [], []
    for args, redirecionamentos, pasta, originais, separador in partes:
        if not ambiente_permitido(originais, args, shell):
            return "prefixo de ambiente fora da lista permitida"
        for original in [*originais, *(redir[2] for redir in redirecionamentos)]:
            if leitura := SUBSTITUICAO_SIMPLES.fullmatch(original):
                if not leitura_permitida(leitura[1], pasta):
                    return "substituição de leitura fora dos arquivos de coordenação"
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
            if not livre and not escrita_shell_permitida(alvo, pasta, raiz):
                return f"redirecionamento para arquivo do projeto ({alvo})"
        leitura_ps = None
        if shell == "PowerShell" and originais:
            texto = " ".join(originais)
            if sequencia_simples and not redirecionamentos and anterior != "|" and separador != "|":
                if ENCODING_PS.fullmatch(texto):
                    anterior = separador
                    continue
                if atribuicao := ATRIBUICAO_PS.fullmatch(texto):
                    nome, valor = atribuicao.groups()
                    if nome.lower() != "home" and CAMINHO_PS.fullmatch(valor) and Path(valor).is_absolute():
                        variaveis[nome.lower()] = valor
                        anterior = separador
                        continue
            leitor = LEITORES_PS.get(programa(args[0])) if args else None
            if leitor:
                indice = len(originais) - len(args)
                try:
                    leitura_ps = _arquivos_lidos_ps(leitor, originais[indice + 1:], variaveis)
                except ValueError:
                    return f"parâmetros de leitura não reconhecidos ({originais[indice]})"
            elif anterior == "|" and texto.lower() == "select-object fullname":
                anterior = separador
                continue
            else:
                referencias = {a.lower() for a in re.findall(r"\$\{?([A-Za-z_]\w*)", texto)}
                if referencias & (variaveis.keys() - {"home"}):
                    return "variável local fora de um caminho de leitura"
                variaveis = {"home": Path.home().as_posix()}
        motivo = checar_segmento(args, pasta, raiz, pendente, tem_grafo, leitura_ps=leitura_ps,
                                 originais=() if houve_expansao else originais, sugestoes=sugestoes,
                                 caminhos_anteriores=caminhos_anteriores, shell=shell)
        if motivo:
            return motivo
        anterior = separador
    if sugestoes:
        return MSG_LOCK_GIT + "\n" + "\n".join(sugestoes) + "\n"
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


def decidir(chamada, pendente=False, *, raiz=None):
    nome = chamada.get("tool_name", "")
    entrada = chamada.get("tool_input") or {}
    cwd = chamada.get("cwd") or os.getcwd()
    if raiz is None:
        try:
            raiz = resolver_raiz(cwd=cwd)
        except (ValueError, OSError) as exc:
            return str(exc)
    tem_grafo = (raiz / "graphify-out").is_dir()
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
        return checar_comando(entrada.get("command", ""), cwd, raiz, nome, pendente, tem_grafo)
    return None


CASOS = [
    ("Bash", "maestri list", True),
    ("Bash", 'maestri check "Prisma" 2>&1 | tail -20', True),
    ("Bash", 'maestri ask "Prisma" --raw "\\r"', True),
    ("Bash", 'maestri ask "Prisma" "texto com \\"aspas\\" e C:\\Users\\x"', True),
    ("Bash", "git status --short && git diff --stat", True),
    ("Bash", "git diff src/app.ts", False),
    ("Bash", 'git commit -qm "feat: x"', False),
    ("Bash", 'git -C .maestri/wt-rpr commit -m "feat: x"', False),
    ("Bash", "git -C .maestri/wt-rpr push origin main", False),
    ("Bash", f'python "{SCRIPTS / "magi_lock.py"}" run --recurso git --dono Maestro -- git -C . commit -m "feat: x"', True),
    ("Bash", f'python "{SCRIPTS / "magi_lock.py"}" run --recurso git --dono Maestro -- git -C . push origin main', True),
    ("Bash", f'python "{SCRIPTS / "magi_lock.py"}" run --recurso git --dono Maestro -- git -C .. commit -m "feat: x"', False),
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
    ("Agent", "", True),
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
    if (cli == "agy" and nome == "run_command") or (cli == "codex" and nome in SHELLS):
        if cli == "agy":
            entrada = {
                "command": entrada.get("CommandLine"),
                "run_in_background": entrada.get("IsDaemon"),
            }
        if not isinstance(entrada.get("command"), str) or not entrada["command"].strip():
            return None
        nome = "PowerShell" if nome == "PowerShell" or os.name == "nt" else "Bash"
    elif cli == "agy" and nome in FERRAMENTAS_AGY:
        if not isinstance(entrada.get("Path"), str) or not entrada["Path"].strip():
            return None
        nome, entrada = FERRAMENTAS_AGY[nome], {"file_path": entrada["Path"]}
    return {**chamada, "tool_name": nome, "tool_input": entrada, "cwd": cwd}


def decidir_patch(chamada, pendente, raiz):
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
        if motivo := decidir(escrita, pendente, raiz=raiz):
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
    if chamada.get("error"):
        return False
    if cli == "agy":
        return True
    if cli == "codex":
        # O shell pode devolver stdout puro ou uma resposta com código de saída.
        resposta = chamada.get("tool_response")
        if isinstance(resposta, str) and resposta.lstrip().startswith("{"):
            try:
                resposta = json.loads(resposta)
            except json.JSONDecodeError:
                return False
        if isinstance(resposta, dict):
            codigo = resposta.get("exit_code")
            saida = resposta.get("output")
            return type(codigo) is int and codigo == 0 and isinstance(saida, str) and "== CLIs" in saida.splitlines()
        if isinstance(resposta, str):
            linhas = set(resposta.splitlines())
            return {"== CLIs", "== Cotas"} <= linhas and not any(
                re.match(r"^(?:Process exited with code|Exit code:)\s*[1-9]", linha, re.I) for linha in linhas
            )
        return False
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
    cwd_ferramenta = ferramenta.get("cwd") or cwd
    try:
        raiz = resolver_raiz(cwd=cwd_ferramenta)
    except (ValueError, OSError) as exc:
        return responder(args.cli, None if pos else MSG.format(motivo=str(exc)), pos=pos)
    estado = marcador(chamada, raiz)
    entrada = ferramenta.get("tool_input") or {}
    nome = ferramenta.get("tool_name", "")
    if pos:
        if nome in SHELLS and inventario_executado(entrada.get("command", ""), cwd_ferramenta, nome):
            if estado is not None and not entrada.get("run_in_background") and inventario_concluido(chamada, args.cli):
                estado.parent.mkdir(parents=True, exist_ok=True)
                estado.touch()
            elif estado is not None and args.cli != "claude":
                aviso = (
                    "AVISO do kit do Maestro: PostToolUse do inventário recebido, "
                    "mas sem confirmação de término bem-sucedido em primeiro plano.\n"
                )
                sys.stderr.buffer.write(aviso.encode("utf-8"))
        return responder(args.cli, pos=True)
    # Presets antigos chamam este script sem instalar o PostToolUse.
    pendente = args.portao and estado is not None and not estado.is_file()
    if args.cli == "codex" and nome == "apply_patch":
        motivo = decidir_patch(ferramenta, pendente, raiz)
    elif args.cli == "agy" and nome == "manage_task" and entrada.get("Action") in ("list", "status"):
        motivo = None
    elif (args.cli != "claude" and nome not in (*SHELLS, "Read", "Write", "Edit",
                                               "ask_question", "request_user_input", "update_plan")):
        motivo = f"ferramenta fora do trabalho de coordenação ({nome})"
    else:
        try:
            motivo = decidir(ferramenta, pendente=pendente, raiz=raiz)
        except (ValueError, OSError) as exc:
            motivo = str(exc)
    if motivo:
        if motivo == MSG_INICIO:
            motivo += DIAGNOSTICO_INICIO
        elif motivo.startswith(MSG_LOCK_GIT):
            motivo = "BLOQUEADO pelo kit do Maestro: " + motivo
        else:
            motivo = MSG.format(motivo=motivo)
    return responder(args.cli, motivo)


if __name__ == "__main__":
    sys.exit(main())
