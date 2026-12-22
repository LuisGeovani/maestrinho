"""Despacha tarefas aos produtores do Maestri e resume o retorno de cada um.

Uso:
    python maestri_batch.py despacho.md [--raiz PASTA] [--maestro NOME] [--mostrar] [--espera MIN]
    python maestri_batch.py - < despacho.md          (lê do stdin)

Formato do despacho (texto puro, sem JSON e sem escapar nada):

    Texto opcional antes do primeiro ###: vai no início de TODOS os prompts.
    ### Prisma | PJ-T3
    prompt da tarefa, com qualquer caractere (aspas, C:\\caminhos, acentos)
    ### Lente | PJ-T3-REV
    outro prompt

Cada seção é "### <nome exato do agente> | <ID da tarefa>". Use um ID por relatório. O script:
- descobre o nome real do Maestro em `maestri list` (seção You:) e confere os destinos;
- avisa quando um despacho Codex não contém critério de pronto nem comando de validação;
- cria <raiz>/.maestri/relatorios/ e acrescenta a cada prompt o rodapé do relatório:
  o produtor grava o relatório completo em .maestri/relatorios/<ID>.md e avisa com
  um ping curto `maestri ask "<Maestro>" "<ID> <status>: .maestri/relatorios/<ID>.md"`;
- monta o JSON com o escape certo e envia com `maestri ask --batch` (em lotes de até
  ~24 mil caracteres por chamada, por causa do limite de linha de comando do Windows);
- confere terminal e relatório quando perde a confirmação e só repete um envio rejeitado;
- resume cada retorno: relatório recebido, pedido de permissão pendente, ou últimas linhas.

Rode em background (run_in_background) e encerre o turno: o retorno chega sozinho.
Saída 0 = todos responderam; 1 = algum falhou ou ficou pendente; 2 = erro no despacho.
"""
import argparse
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack, suppress
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from magi_estado import (
    LockOcupado, adquirir_lock, append_diario, escrever_atomico, listar_locks, recurso_rodada, recurso_terminal, resolver_raiz,
)
from cotas import LIMIAR_VETO, LOG_DISTRIBUICAO, formatar_distribuicao, ler_cotas, reset_veto
from destravar import (
    RE_ASK, RE_ATIVIDADE_CAUDA, RE_PROMPT_VAZIO, assinatura_banner, banner_abertura, classificar_comando,
    pedido_permissao, prompt_ocioso,
)
from inventario import (
    CLI_PRESET, MEDIDORES_GEMINI_CONHECIDOS, MODELO_PRESET,
    comando_da_formacao, comando_preset, ferramenta_e_pool, rodar,
)

ERRO_IDENTIDADE_MAESTRO = "ERRO: identidade do Maestro não confirmada pelo maestri list."
LIMITE_JSON = 24000
ESPERA_LOCK_TERMINAL = 15
LIMIAR_EQUILIBRIO = 15
LIMIAR_CUSTO = 100
PESOS_MODELO = {
    "luna": 1,
    "haiku": 1,
    "flash": 1,
    "opencode grátis": 0,
    "terra": 10,
    "hydrogen": 15,
    "argon": 15,
    "sol": 20,
    "sonnet": 20,
    "neon": 30,
    "orchestrator": 30,
    "opus": 40,
    "astra": 80,
    "fable": 80,
}
PESOS_EFFORT = {
    "low": 1,
    "medium": 2,
    "high": 4,
    "xhigh": 8,
    "max": 16,
    "ultra": 16,
}
PESOS_TAMANHO = {
    "P": 1,
    "M": 3,
    "G": 9,
}
COLUNAS_CLI = ("ferramenta", "cli", "preset", "preset/modelo", "modelo", "modelo · effort", "modelo/effort", "pool")
RE_PRESET_FORMACAO = re.compile(r"^(.+?)\s*\(preset\s+([^)+]+)(?:\s*\+\s*`--command\s+(.+?)`)?", re.I)
RE_CONTA_FORMACAO = re.compile(r'\bconta\s*[:=]?\s*(?:"([^"]+)"|([^\s),;|]+))', re.I)
RE_CONTA_LIST = re.compile(r'\baccount\s*:\s*(?:"([^"]+)"|([^,|\s]+))', re.I)
RE_MOTIVO_POOL = re.compile(r"^Motivo pool:\s*(\S.*)", re.I)
RE_MOTIVO_TAREFA = re.compile(r"^\s*(Motivo):\s*(\S.*)", re.I)
RE_PRONTO_LITERAL = re.compile(r"^\s*(Pronto quando|Aceite|Valide com):\s*(\S.*)", re.I)
RE_TAMANHO = re.compile(r"^[ \t]*Tamanho:\s*([PMG])(?:\s|$)", re.I)
RE_INDIVISIVEL = re.compile(r"^[ \t]*(Indivisível):[ \t]*(\S.*)$", re.I)
RE_ROTEAMENTO = re.compile(r"^Roteamento:\s*(\S.*)", re.I)
RE_PESADO = re.compile(
    r"^Pesado:\s*(?P<categoria>N3 de risco|Conselho|escalada|MCP Lazy)\s+—\s*(?P<motivo>\S.*)$",
    re.I,
)
RE_MOTIVO_DESCARTADO = re.compile(
    r"\bdescartado:\s*(?!porque\b)(?P<par>[^\s|][^|]*?)\bporque(?:\s*:\s*|\s+)(?P<motivo>[^\s|][^|]*)",
    re.I,
)
RE_MODELO_PESO = re.compile(
    r"\b(orchestrator|luna|haiku|flash|terra|hydrogen|argon|sol|sonnet|neon|opus|astra|fable)\b",
    re.I,
)
EFFORT_RODAPE = "|".join(PESOS_EFFORT)
RE_EFFORT_ROTEAMENTO = re.compile(rf"\s+({EFFORT_RODAPE})$", re.I)
MODELO_AGY = (
    r"gemini[-\s]+(?:\d+(?:\.\d+)?[-\s]+)?(?:neon|hydrogen|argon|flash|carbon)"
    r"|gemini-pro-orchestrator-(?:neon|g1-pro)"
)
MODELO_CODEX_RODAPE = r"gpt[-\s]+\d+(?:\.\d+)?[-\s]+(?:luna|terra|sol|astra)"
MODELO_CLAUDE = r"claude[-\s]+(?:opus|sonnet|haiku|fable)(?:[-\s]+\d+(?:\.\d+)?)?"
MODELO_RODAPE = rf"{MODELO_AGY}|{MODELO_CODEX_RODAPE}|{MODELO_CLAUDE}|[\w./-]+-free"
CONTEXTO_CODEX_RODAPE = r"\d+%\s+(?:context\s+)?left"
CAMINHO_CODEX_RODAPE = r"(?:[a-z]:[\\/]|~[\\/]|\.{1,2}[\\/]|/|\\\\)[^·]*"
PREFIXO_RODAPE_AGY = r"(?:\? for shortcuts\s+|esc to cancel\s+)?auto\s*·\s*"
TAREFAS_RODAPE_AGY = r"\s*·\s*(\d+ task\(s\))\s*·\s*/tasks"
RE_RODAPE_AGY_GEMINI = re.compile(
    rf"{PREFIXO_RODAPE_AGY}({MODELO_AGY})\s*·\s*({EFFORT_RODAPE})(?:{TAREFAS_RODAPE_AGY})?", re.I,
)
RE_RODAPE_AGY_LEGADO = re.compile(
    rf"({MODELO_AGY})\s+\(({EFFORT_RODAPE})\)\s+auto(?:\s+mode)?(?:\s+shift\+tab)?", re.I,
)
RE_RODAPES = (
    re.compile(rf"({MODELO_RODAPE})\s*·\s*({EFFORT_RODAPE})", re.I),
    RE_RODAPE_AGY_GEMINI,
    RE_RODAPE_AGY_LEGADO,
    re.compile(
        rf"({MODELO_CODEX_RODAPE})\s+({EFFORT_RODAPE})\s*·\s*"
        rf"(?:{CONTEXTO_CODEX_RODAPE}|(?:{CONTEXTO_CODEX_RODAPE}\s*·\s*)?"
        rf"{CAMINHO_CODEX_RODAPE}(?:\s*·\s*[^·]*)*)",
        re.I,
    ),
)
RE_INICIO_RODAPE_AGY = re.compile(PREFIXO_RODAPE_AGY, re.I)
RE_BANNER_AGY = re.compile(rf"\s*({MODELO_AGY})\s+\(({EFFORT_RODAPE})\)\s*", re.I)
RE_RODAPE_OPENCODE_GRATIS = re.compile(r"┃\s+Build\s*·\s*[\w. -]+\s+Free\s+OpenCode", re.I)
RE_EFFORT_CODEX = re.compile(
    rf"({MODELO_CODEX_RODAPE})\s+({EFFORT_RODAPE})(?:\s*·[^\n]*)?", re.I,
)
RE_ATALHOS_CODEX = re.compile(r"(?:← for agents\s*·\s*)?\? for shortcuts", re.I)
RE_ATUALIZACAO_CODEX = re.compile(
    r"(?im)^[ \t]*Update available[ \t]*·[^\n]+\n"
    r"(?:[ \t]*Release notes:[^\n]*\n)?[ \t\n]*"
    r"[ \t]*(?:[›❯>]\s*)?1\. Update now[^\n]*\n"
    r"[ \t]*(?:[›❯>]\s*)?2\. Skip[ \t]*\n"
    r"[ \t]*(?:[›❯>]\s*)?3\. Skip until next version[ \t]*\n"
    r"[ \t\n]*enter continue[ \t]*·[ \t]*esc skip[ \t\n]*\Z",
)
RE_EFFORT_AGY_CLAUDE = re.compile(
    rf"{PREFIXO_RODAPE_AGY}({MODELO_CLAUDE})\s*·\s*({EFFORT_RODAPE})(?:{TAREFAS_RODAPE_AGY})?", re.I,
)
RE_TAREFAS_AGY = re.compile(TAREFAS_RODAPE_AGY + r"\s*$", re.I | re.M)
RE_EFFORT_CLAUDE_RODAPE = re.compile(rf"[○◯◐●◉◌◑◒◔◕◍]\s*({EFFORT_RODAPE})\s*·\s*/effort\b", re.I)
RE_EFFORT_CLAUDE_SESSAO = re.compile(
    rf"(?:⎿\s*)?Set effort level to ({EFFORT_RODAPE}) \(this session only\)(?::.*)?", re.I,
)
RE_EFFORT_CLAUDE_BANNER = re.compile(
    rf"^[\s│┃║╎|\u2580-\u259f]*(?:Claude )?(?:Haiku|Sonnet|Opus|Fable)\s+\d+(?:\.\d+)?\s+"
    rf"with\s+({EFFORT_RODAPE})\s+effort\b", re.I,
)
RE_MENU_MODELO_CODEX = re.compile(r"^\s*Select Model and Effort\s*$", re.I | re.M)
RE_MENU_NIVEL_CODEX = re.compile(r"^\s*(?:Select Reasoning Level\b[^\n]*|Advanced Reasoning)\s*$", re.I | re.M)
RE_MENU_RAPIDO_CODEX = re.compile(r"^\s*Select Model\s*$", re.I | re.M)
RE_MENU_AGY = re.compile(r"^[ \t]*(?:(Switch Model)[ \t]*\r?\n\s*Search:|Select Model[ \t]*\r?$)", re.M)
RE_GUIA_PROMPT_AGY = re.compile(
    r"^([ \t]*>)[ \t]+Auto mode: edits & safe commands auto-approved \(shift\+tab to cycle\)[ \t]*\r?$",
    re.M,
)
RE_MENU_CLAUDE = re.compile(
    r"^[ \t]*(?:←/→ to adjust[ \t]*·[ \t]*)?s (?:to )?use this session only\b"
    r"[^\n]*\besc (?:to )?cancel[ \t]*$", re.I | re.M,
)
RE_TRILHO_CLAUDE = re.compile(r"\s*[─━]*([▲▴])[─━]*(?:[ \t]+Ultracode[ \t]+(?:on|off))?\s*", re.I)
RE_TOGGLE_CLAUDE = re.compile(r"[ \t]+tab to toggle\s*$", re.I)
RE_TRILHO_AGY = re.compile(r"\s*Effort\s+◂\s+[○◯●─━]*(◉)[○◯●─━]*\s+▸\s*")
RE_CURSOR_MENU = re.compile(r"^\s*[›❯>▸▶]\s*")
RE_NIVEL_CODEX = re.compile(
    rf"^(?:(\d+)\.\s*)?(extra high|{EFFORT_RODAPE}|more reasoning(?:…|\.{{3}}))(?=\s|$)", re.I,
)
RE_ROTULO_EFFORT = re.compile(rf"\b({EFFORT_RODAPE})\b", re.I)
RE_EFFORT_SELECIONADO = re.compile(rf"(?:[←‹◀]\s*)?({EFFORT_RODAPE})(?:\s*[→›▶])?", re.I)
RE_MODELO_MENU_AGY = re.compile(rf"\b(?:{MODELO_AGY}|{MODELO_CLAUDE})\b", re.I)
RE_MODELO_ATUAL_AGY = re.compile(rf"{RE_MODELO_MENU_AGY.pattern}(.*?)\(current\)", re.I)
RE_URL = re.compile(r"\b(?:https?|file)://\S+", re.I)
RE_CAMINHO_BARRA = re.compile(r"(?<![:\w])(?:[A-Za-z]:[\\/]|\.{1,2}[\\/]|[\w.-]+[\\/])[\w.@-]+(?:[\\/][\w.@-]+)*[\\/]?")
RE_NOME_ARQUIVO = re.compile(
    r"(?<![\w.])(?:[\w.-]+\.[\w-]+|\.(?:gitignore|gitattributes|env|editorconfig|dockerignore)"
    r"|(?:Dockerfile|Makefile|README|LICENSE))\b",
    re.I,
)
RE_CAMINHO_CITADO = re.compile(r"\x60([^\x60]+)\x60")
RE_SECAO = re.compile(r"^###\s+(.+?)\s*(?:\|\s*([A-Za-z0-9][\w.\-]*))?\s*$")
RE_ALTERACAO = re.compile(r"^[ \t]*(Alteração):[ \t]*(.*)$", re.I)
RE_CAMPO_DESPACHO = re.compile(r"^[ \t]*(Canais|Ciclo direto|Autor|Equipe):[ \t]*(.*)$", re.I)
RE_PAR_CANAL = re.compile(r"\s*([^(),|]+?)\s*\(([^()]+)\)\s*(,|$)")
RE_PERGUNTA_CANAL = re.compile(r"^## PERGUNTA [1-9][0-9]* \| .+ -> .+ \| .+$", re.M)
RE_PERMISSAO = re.compile(
    r"(do you want to"
    r"|run this command"
    r"|allow (this|once|always|calling|access|running|reading|writing|editing|the (command|tool|action|file))"
    r"|needs? (your )?permission"
    r"|permission (required|to (run|use|execute|access|edit|write))"
    r"|waiting for (your )?(approval|confirmation)"
    r"|approve (this|the|command|tool)"
    r"|bypass sandbox"
    r"|run (this )?outside"
    r"|requires approval"
    r"|permitir"
    r"|\(y/n\)"
    r"|trust (this|the) (folder|files|contents)"
    r"|❯\s*1\.\s*yes)",
    re.I,
)
CONFIRMACAO_PERDIDA = "confirmação de entrega perdida"
RE_LOTE_REJEITADO = re.compile(
    r"(?:maestri:\s*)?Invalid --batch JSON\. Expected a non-empty agent-to-prompt object\.", re.I,
)
RE_DESTINO_REJEITADO = re.compile(
    r"(?:maestri:\s*)?(?:prompt (?:was )?not (?:sent|delivered)|"
    r"(?:agent|terminal)(?: \"(?P<agente>[^\"]+)\")? (?:is not connected|not found|is still starting(?: up)?)|"
    r"not connected)[.!]?",
    re.I,
)
RE_FERRAMENTA = re.compile(r"\b(codex|claude(?: code)?|antigravity|agy|opencode)\b", re.I)
RE_MODELO_CODEX = re.compile(r"\bgpt[-\s]+\d+(?:\.\d+)?[-\s]+(?:luna|terra|sol|astra)\b", re.I)
RE_MODELO_AGY_TELA = re.compile(MODELO_AGY, re.I)
RE_METADADOS = re.compile(r'\b(?:tool|cli|agent[_ ]?type|ferramenta|preset|model)\s*:\s*("[^"]+"|[^,|]+)', re.I)
RE_TELA_CODEX = re.compile(r"^(?:[^\w\n]|_)*(?:OpenAI Codex\b|Ask Codex\b)", re.I | re.M)
RE_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
RE_CRITERIO = re.compile(
    r"\bpront[oa][ \t]+quando[ \t]*\**[ \t]*:|"
    r"^[ \t]*(?:[-*]\s+)?(?:#{1,6}[ \t]+)?\**(?:"
    r"(?:(?:está|fica|considere)\s+)?pront[oa]\s+quando\b|"
    r"crit[eé]rios?(?:\s+(?:de\s+)?(?:aceite|aceitação|pronto|conclusão))?\**\s*[:(]|"
    r"aceite\**\s*:|acceptance criteria\b|definition of done\b)",
    re.I | re.M,
)
RE_COMANDO_VALIDACAO = re.compile(
    r"\b(?:valide|verifique|teste)[ \t]+com[ \t]*:?[ \t]*(?:"
    r"`[^\s`][^`]*`|\.[/\\]\S+|[\w./\\-]+[ \t]+--?\w|"
    r"(?:bash|sh|pwsh|powershell|python(?:3)?|node)[ \t]+\S+)|"
    r"\bcomandos?\s+(?:de\s+)?(?:valida[cç][aã]o|teste)\**[ \t]*:\s*\S|"
    r"\b(?:"
    r"pytest|(?:python(?:3)?|py)\s+-m\s+(?:py_compile|compileall|unittest|pytest)|"
    r"(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:test|lint|check|typecheck|build)(?![\w-])|"
    r"(?:go|cargo|dotnet)\s+test\b|"
    r"(?:ruff\s+check|eslint|tsc\s+--noEmit|mvn\s+test|"
    r"(?:make|gradle|gradlew)\s+(?:test|check)|"
    r"git\s+diff\s+--check)\b)",
    re.I,
)

RODAPE = """
---
RELATORIO (always required, including on failure):
1. If something failed, try once with a different technique, then continue.
2. Save the report with STATUS: pronto, parcial or bloqueado. Include the verbatim error output if any. You must file the report even if evidence is missing.
   File: {arquivo} (UTF-8), one field per line:
   TAREFA: {id}
   STATUS: pronto, parcial ou bloqueado
   VEREDITO: aprovado, aprovado com ajustes or reprovado (reviews only)
   ARQUIVOS: files created or changed
   VALIDACAO: commands run and their results
   PENDENCIAS: open items or decisions needed
   VISAO: optional, for disagreement or actual risk only
   Write the report prose in English; keep the labels above exactly as written.
   Write other files only as authorized by the dispatch.
3. Send the exact notice before your final response. If STATUS: is parcial or bloqueado, replace pronto with that value in the command below:
   maestri ask "{maestro}" "{id} pronto: .maestri/relatorios/{id}.md"
   O aviso e curto de proposito: keep the notice short and omit extra quotes, backslashes and additional text.
"""
RE_STATUS = re.compile(r"STATUS\s*[:=]\s*\**\s*(pronto|parcial|bloqueado|aprovado|reprovado)", re.I)
RE_VEREDITO = re.compile(r"^(?:\*\*)?VEREDITO(?:\*\*)?[ \t]*[:=][ \t]*([^\r\n]*)", re.I | re.M)
RE_GRAPHIFY = re.compile(r"^(?:\*\*)?GRAPHIFY(?:\*\*)?[ \t]*[:=][ \t]*\S", re.I | re.M)
RE_TIPO_WEB = re.compile(r"^\s*Tipo:\s*pesquisa\s+web\s*$", re.I)
LINHA_GRAPHIFY = (
    'GRAPHIFY (required): before reading code or docs, run `graphify query "<termo>" --graph "{grafo}"` '
    '(or `python -m graphify query "<termo>" --graph "{grafo}"` if missing from PATH, or read `graphify-out/GRAPH_REPORT.md`). '
    "Tasks with `Tipo: pesquisa web` may answer `GRAPHIFY: n/a (sem código do projeto)`. "
    "After editing code, do NOT run `graphify update` (the Maestro refreshes after commit). "
    "Under `GRAPHIFY:` in the report, give the command you ran or explain why it failed."
)
LINHA_GRAPHIFY_AUSENTE = (
    "GRAPHIFY: graph is missing; report `GRAPHIFY: grafo ausente` in the report "
    "(or `GRAPHIFY: n/a (sem código do projeto)` for `Tipo: pesquisa web`). "
    "After editing code, do NOT run `graphify update` (the Maestro refreshes after commit)."
)
LINHA_GRAPHIFY_WEB = (
    "GRAPHIFY (web-only): you may answer `GRAPHIFY: n/a (sem código do projeto)`. "
    "After editing code, do NOT run `graphify update` (the Maestro refreshes after commit)."
)
FIM_RODAPE = "O aviso e curto de proposito"
RE_MOLDURA = re.compile(r"^[\s─━═╌┄\-_>❯›?⏵]*$|auto mode|shift\+tab|for shortcuts|bypass permissions|accept edits")


def resumo_veredito(conteudo):
    campo = RE_VEREDITO.search(conteudo)
    if campo is None:
        return ""
    valor = campo.group(1).strip(" \t*")
    chave = " ".join(valor.casefold().split())
    if chave == "aprovado com ajustes":
        return " | veredito aprovado com ajustes (decisão pendente)"
    if chave in ("aprovado", "reprovado"):
        return f" | veredito {chave}"
    return f" | veredito desconhecido: {valor or '(vazio)'}"


def aviso_graphify(conteudo, graphify_injetado):
    """Avisa (sem reprovar) se o rodapé pediu GRAPHIFY: e o relatório omitiu o campo."""
    if not graphify_injetado or RE_GRAPHIFY.search(conteudo):
        return ""
    return " | aviso: report is missing GRAPHIFY:"


def secao_eh_pesquisa_web(secao):
    """Retorna True somente se a seção declara explicitamente Tipo: pesquisa web."""
    return any(RE_TIPO_WEB.match(linha) for linha in secao.get("linhas", ()))


def texto_nao_enviado(saida):
    """O prompt ficou parado na caixa de entrada (despacho durante a abertura do agente)."""
    linhas = [l for l in (saida or "").splitlines() if l.strip() and not RE_MOLDURA.search(l.strip())]
    return any(FIM_RODAPE in l for l in linhas[-3:])


PRONTO = ("for shortcuts", "shift+tab", "Ask anything", "Ask Codex", "Try \"", "Build ·", "Plan ·", "esc to interrupt")
RE_CONFIANCA = re.compile(r"^(?:trust (?:this|the) (?:folder|contents|files)|do you trust)\b[^?]*\?", re.I)
RE_PASTA_PAPEL = re.compile(r"\.maestri[\\/]+roles[\\/]+[0-9a-f\-]{8,}", re.I)
RE_SIM_CONFIANCA = re.compile(r"^(?P<cursor>[>›❯])?\s*(?:\d+\.\s*)?(?:yes|trust|sim|confiar)\b", re.I)
RE_CONFIANCA_GLOBAL = re.compile(
    r"\b(?:(?:any|all)\s+(?:folders?|workspaces?)|always|permanently|"
    r"(?:don['’]t|do not|never)\s+ask\s+again|todas\s+as\s+pastas|sempre|"
    r"não\s+perguntar\s+de\s+novo|nunca\s+perguntar)\b",
    re.I,
)
RE_NAO_CONFIANCA = re.compile(
    r"^[>›❯]?\s*(?:\d+\.\s*)?(?:no|não|quit|cancel|exit|deny|don['’]t trust|back to|keep current)\b", re.I,
)
RE_OPCAO_NUMERADA_CONFIANCA = re.compile(r"^[>›❯]?\s*\d+\.\s+\S")
RE_DICA_CONFIANCA = re.compile(
    r"^(?:press\s+enter\b|enter\s+(?:to\s+)?(?:continue|confirm|select)\b"
    r"|esc\s+(?:to\s+)?(?:quit|cancel|back)\b|use\s+(?:the\s+)?arrow\b|[↑↓])", re.I,
)


def dialogo_confianca(texto):
    """Localiza o diálogo que termina nas opções de confirmar e sair."""
    linhas = [linha.strip(" \t│┃║╎╭╮╰╯─━") for linha in RE_ANSI.sub("", texto).splitlines()]
    cauda = [linha for linha in linhas if linha][-24:]
    while cauda and RE_DICA_CONFIANCA.match(cauda[-1]):
        cauda.pop()
    inicio_opcoes = len(cauda)
    for linha in reversed(cauda):
        if RE_CONFIANCA.match(linha) or not (
            RE_OPCAO_NUMERADA_CONFIANCA.match(linha) or RE_SIM_CONFIANCA.match(linha)
            or RE_NAO_CONFIANCA.match(linha)
        ):
            break
        inicio_opcoes -= 1
    opcoes = cauda[inicio_opcoes:]
    if not (2 <= len(opcoes) <= 5 and any(RE_SIM_CONFIANCA.match(linha) for linha in opcoes)
            and any(RE_NAO_CONFIANCA.match(linha) for linha in opcoes)):
        return None
    destacadas = [linha for linha in opcoes if linha.startswith((">", "›", "❯"))]
    sim_destacado = (
        len(destacadas) == 1
        and bool(RE_SIM_CONFIANCA.match(destacadas[0]))
        and not RE_CONFIANCA_GLOBAL.search(destacadas[0])
    )
    for i in range(inicio_opcoes - 1, -1, -1):
        if RE_CONFIANCA.match(cauda[i]):
            inicio = i
            cabecalho = next((j for j in range(i - 1, max(-1, i - 5), -1)
                             if cauda[j].casefold() == "folder access"), None)
            if cabecalho is not None:
                cauda[cabecalho:i] = ["".join(cauda[cabecalho + 1:i])]
                inicio = cabecalho
            elif i and re.match(r"^(?:>\s*)?you are in\b", cauda[i - 1], re.I):
                inicio -= 1
            return "\n".join(cauda[inicio:]), sim_destacado
        if cauda[i].startswith((">", "›", "❯")):
            break
    return None


def tela(exe, agente, timeout=None):
    p = subprocess.run([exe, "check", agente], capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout)
    return p.stdout.decode("utf-8", "replace")


def esperar_pronto(exe, agente, maximo=90):
    """Despachar para um agente que ainda está abrindo corta ou perde o texto (testado).
    Espera a tela estabilizar com o campo de prompt visível. Devolve None ou o motivo."""
    limite, anterior, aprovados = time.time() + maximo, None, 0
    pulou_atualizacao = False
    while time.time() < limite:
        atual = tela(exe, agente)
        if RE_ATUALIZACAO_CODEX.search(RE_ANSI.sub("", atual)):
            if not pulou_atualizacao:
                # O próprio menu anuncia Esc como Skip, independentemente do cursor.
                retorno, _ = rodar([exe, "ask", agente, "--raw", r"\e"], timeout=5)
                if retorno is None:
                    return "menu de atualização do Codex: falha ao enviar Skip"
                print(f"aviso: Codex update skipped for {agente} (Esc)")
                pulou_atualizacao = True
            anterior = None
            time.sleep(4)
            continue
        if dialogo := dialogo_confianca(atual):
            # Pasta de papel criada pelo próprio Maestri dentro do projeto, com "sim/confiar"
            # já destacado: aprova sozinho (Antigravity e Codex perguntam na 1ª vez em cada pasta).
            bloco, sim_destacado = dialogo
            pasta_papel = RE_PASTA_PAPEL.search(bloco)
            if aprovados < 2 and sim_destacado and pasta_papel:
                subprocess.run([exe, "ask", agente, "--raw", "\\r"], capture_output=True, stdin=subprocess.DEVNULL)
                aprovados += 1
                print(f"aviso: approved trust in the Maestri role directory for {agente}")
                anterior = None
                time.sleep(6)
                continue
            motivo = ("pedido de confiança requer conferência manual" if pasta_papel
                      else "pedido de confiança de pasta fora de .maestri/roles")
            return f'{motivo}: confira com maestri check "{agente}"'
        if anterior is not None and atual == anterior and any(m in atual for m in PRONTO):
            return None
        anterior = atual
        time.sleep(4)
    if pulou_atualizacao:
        return "Codex sem prompt estável após Skip no menu de atualização"
    return None  # segue mesmo assim; o resumo final aponta se o texto ficou parado


def data_relatorio(arq):
    try:
        return arq.stat().st_mtime_ns
    except OSError:
        return None


def relatorio_novo(relatorio, desde):
    if relatorio is None:
        return False
    arq, anterior = relatorio
    atual = data_relatorio(arq)
    return atual is not None and atual != anterior and atual / 1e9 >= desde - 2


def relatorio_recebido(relatorio, desde):
    if relatorio is None:
        return None
    arquivo = relatorio[0]
    if relatorio_novo(relatorio, desde):
        return arquivo
    nome_retomada = re.compile(re.escape(arquivo.stem) + r"-C[1-9][0-9]*\.md")
    recentes = []
    for candidato in arquivo.parent.glob(f"{arquivo.stem}-C*.md"):
        if nome_retomada.fullmatch(candidato.name) and (data := data_relatorio(candidato)) is not None:
            if data / 1e9 >= desde:
                recentes.append((data, candidato))
    return max(recentes)[1] if recentes else None


def janela_pedido(texto, linhas=25):
    """Acha o último pedido de permissão na tela e devolve (janela, linha casada), ou None.

    As linhas de moldura (barra de status, spinner, atalhos) são descartadas antes da busca,
    senão o trecho mostrado seria só enfeite e o pedido de verdade ficaria de fora.
    A janela tem até 3 linhas: a casada, uma antes e uma depois."""
    limpas = [l for l in (texto or "").splitlines() if l.strip() and not RE_MOLDURA.search(l.strip())][-linhas:]
    for i in range(len(limpas) - 1, -1, -1):
        if RE_PERMISSAO.search(limpas[i]):
            return limpas[max(0, i - 1):i + 2], limpas[i]
    return None


def sondar_tela(exe, agente):
    try:
        return RE_ANSI.sub("", tela(exe, agente, timeout=5))
    except (OSError, subprocess.TimeoutExpired):
        return None


class Alertas:
    def __init__(self, caminho, rodada, ocioso_min, parado_min):
        self.caminho, self.rodada = caminho, rodada
        self.ocioso_min, self.parado_min = ocioso_min, parado_min
        self.permissoes, self.telas = {}, {}
        self.contagens = dict.fromkeys(("pronto", "parcial", "bloqueado", "sem relatório"), 0)
        self.marca_envio = uuid4().hex
        self.inicio_envios = None
        self.inicio_gravado = False
        self.trava = threading.RLock()  # marcar_envios grava já com a trava
        self.negado = False

    def marcar_envios(self, agentes, ids):
        with self.trava:
            if self.inicio_envios is None:
                try:
                    self.inicio_envios = self.caminho.stat().st_size
                except OSError:
                    self.inicio_envios = 0
            for agente in agentes:
                self.permissoes.pop(agente, None)
                self.telas.pop(agente, None)
                self.gravar("ENVIO", agente, ids[agente] or "-", self.marca_envio)

    def envios_posteriores(self):
        if self.inicio_envios is None:
            return {}
        try:
            with self.caminho.open("rb") as log:
                log.seek(self.inicio_envios)
                linhas = log.read().decode("utf-8", "replace").splitlines()
        except OSError:
            return {}
        nossos, posteriores = set(), {}
        for linha in linhas:
            campos = linha.split(maxsplit=3)
            if len(campos) != 4 or campos[2] != "ENVIO":
                continue
            destino, sep, marca = campos[3].rpartition(": ")
            if not sep or " " not in destino:
                continue
            terminal, _ = destino.rsplit(maxsplit=1)
            if marca == self.marca_envio:
                nossos.add(terminal)
                posteriores.pop(terminal, None)
            elif terminal in nossos:
                posteriores[terminal] = campos[1]
        return posteriores

    def gravar(self, tipo, terminal, ident, detalhe):
        if tipo == "INICIO":
            self.inicio_gravado = True
        detalhe = " ".join(str(detalhe).splitlines())
        linha = f"{datetime.now():%H:%M:%S} {self.rodada} {tipo} {terminal} {ident}: {detalhe}\n"
        with self.trava:
            # Depois de desistir uma vez, só tenta de novo sem esperar: arquivo preso não segura a rodada.
            limite = time.monotonic() + (0 if self.negado else 1)
            while True:
                try:
                    self._anexar(linha.encode("utf-8"))
                    self.negado = False
                    return
                except OSError as exc:
                    if not isinstance(exc, PermissionError) or time.monotonic() >= limite:
                        self.negado = True
                        print(f"aviso: could not write {self.caminho}: {exc}; lost: {linha.rstrip()}",
                              file=sys.stderr, flush=True)
                        return
                time.sleep(0.02)

    def _anexar(self, dados):
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with self.caminho.open("ab", buffering=0) as log:
            if os.name != "nt":
                log.write(dados)
                return
            # No Windows o append é seek + write: sem trava, um processo grava por cima do outro.
            # O byte travado fica em 1 GiB, longe do fim, para não barrar quem lê o log.
            import msvcrt
            log.seek(1 << 30)
            try:
                msvcrt.locking(log.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise PermissionError(f"log locked by another process: {exc}") from exc
            try:
                log.write(dados)
            finally:
                log.seek(1 << 30)
                msvcrt.locking(log.fileno(), msvcrt.LK_UNLCK, 1)

    def observar(self, terminal, ident, texto, pedido=None, pendente=False):
        agora = time.monotonic()
        if not texto or not texto.strip():
            self.telas.pop(terminal, None)
            return
        if pedido:
            self.telas.pop(terminal, None)
            if pendente:
                chave = pedido.menu or pedido.chave
                anterior = self.permissoes.get(terminal)
                detalhe = pedido.comando
                if detalhe == "[comando não identificado]":
                    detalhe = "menu sem comando legível"
                if not anterior or anterior[0] != chave:
                    self.permissoes[terminal] = chave, agora, agora
                    self.gravar("PERMISSAO_PENDENTE", terminal, ident, detalhe)
                elif agora - anterior[2] >= 300:
                    self.permissoes[terminal] = chave, anterior[1], agora
                    minutos = int((agora - anterior[1]) // 60)
                    self.gravar("PERMISSAO_PENDENTE", terminal, ident,
                                f"{detalhe} (ainda pendente há {minutos} min)")
                return
        self.permissoes.pop(terminal, None)
        if pedido:
            return
        texto = texto.rstrip()
        anterior = self.telas.get(terminal)
        if not anterior or anterior[0] != texto:
            self.telas[terminal] = texto, agora, set()
        _, desde, emitidos = self.telas[terminal]
        minutos = (agora - desde) / 60
        if (minutos >= self.ocioso_min and "OCIOSO_SEM_RELATORIO" not in emitidos
                and prompt_ocioso(texto) and not _tarefas_ativas_agy(texto)):
            emitidos.add("OCIOSO_SEM_RELATORIO")
            self.gravar("OCIOSO_SEM_RELATORIO", terminal, ident, f"prompt pronto há {int(minutos)} min")
        if minutos >= self.parado_min and "PARADO" not in emitidos:
            emitidos.add("PARADO")
            self.gravar("PARADO", terminal, ident, f"tela idêntica há {int(minutos)} min")

    def contar(self, status):
        if status in ("aprovado", "reprovado"):
            status = "pronto"
        with self.trava:
            if status == "substituído":
                self.contagens.setdefault(status, 0)
            if status in self.contagens and status != "sem relatório":
                self.contagens[status] += 1
                self.contagens["sem relatório"] -= 1

    def fim(self):
        if not self.inicio_gravado:
            return
        detalhe = " | ".join(f"{status} {n}" for status, n in self.contagens.items())
        self.gravar("FIM", "-", "-", f"{detalhe} | tentativa {self.marca_envio}")


def tratar_permissao(exe, agente, pedido, log, *, maestro=None, pares=(), tarefa=None, autorizar_sub=None):
    decisao = classificar_comando(pedido.comando, maestro=maestro, pares=pares, tarefa=tarefa, terminal=agente,
                                 autorizar_sub=autorizar_sub)
    tecla = {"aprovado": pedido.aprovar, "negado": pedido.negar}.get(decisao)
    if not tecla:
        decisao = "pendente"
    registro = {"hora": datetime.now(timezone.utc).isoformat(), "terminal": agente,
                "comando": pedido.comando, "decisao": decisao}
    try:
        with log.open("ab", buffering=0) as saida:
            if tecla:
                try:
                    retorno = subprocess.run([exe, "ask", agente, "--raw", tecla],
                                             capture_output=True, stdin=subprocess.DEVNULL, timeout=5)
                    if retorno.returncode != 0:
                        decisao = "pendente"
                except (OSError, subprocess.TimeoutExpired):
                    decisao = "pendente"
                if decisao == "pendente":
                    registro.update(decisao=decisao, motivo="envio da tecla não confirmado")
            saida.write((json.dumps(registro, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError as exc:
        print(f"aviso: could not log permissions in {log}: {exc}", flush=True)
        decisao = "pendente"
    comando = json.dumps(pedido.comando, ensure_ascii=False)[1:-1]
    print(f"PERMISSAO {decisao}: {agente}: {comando}", flush=True)
    return decisao


def registrar_erro_destravador(log, agente, etapa, exc, comando="[comando não identificado]"):
    motivo = f"{type(exc).__name__}: {exc}"
    print(f"ERRO destravador: {agente}: {etapa}: {motivo!r}", flush=True)
    if etapa == "permissão":
        print(f"PERMISSAO pendente: {agente}: {json.dumps(comando, ensure_ascii=False)[1:-1]}", flush=True)
    registro = {"hora": datetime.now(timezone.utc).isoformat(), "terminal": agente, "comando": comando,
                "decisao": "pendente", "etapa": etapa, "motivo": motivo}
    try:
        with log.open("ab", buffering=0) as saida:
            saida.write((json.dumps(registro, ensure_ascii=False) + "\n").encode("utf-8"))
    except Exception as erro_log:
        print(f"aviso: could not log permissions in {log}: {erro_log}", flush=True)


def esperar_terminar(exe, pendentes, desde, minutos, *, prompts, ferramentas, log, banners_anteriores=None,
                     maestro=None, canais=None, alertas=None, autorizar_sub=None, substituidos=None):
    """Sonda o disco a cada 10 s e as telas a cada 30 s, com prazo comum."""
    limite = time.time() + minutos * 60
    faltam, pedidos, decisoes = dict(pendentes), {}, {}
    banners, reenviados, falhas = dict(banners_anteriores or {}), set(), set()
    canais = canais or {}
    if substituidos is None:
        substituidos = {}
    proxima_tela = time.time()
    while faltam:
        posteriores = alertas.envios_posteriores() if alertas else {}
        for agente, relatorio in list(faltam.items()):
            if relatorio_recebido(relatorio, desde):
                del faltam[agente]
            elif agente in posteriores:
                substituidos[agente] = posteriores[agente]
                del faltam[agente]
        if not faltam:
            break
        agora = time.time()
        if agora >= limite:
            break
        if agora >= proxima_tela:
            proxima_tela = agora + 30
            for agente, relatorio in faltam.items():
                if agente in falhas:
                    continue
                ident = relatorio[0].stem
                etapa, pedido = "permissão", None
                try:
                    texto = sondar_tela(exe, agente)
                    if (relatorio_recebido(relatorio, desde)
                            or (alertas and agente in alertas.envios_posteriores())):
                        continue
                    if not texto or not texto.strip():
                        if alertas:
                            alertas.observar(agente, ident, None)
                        continue
                    cli = ferramentas.get(agente)
                    pedido = pedido_permissao(texto, cli)
                    chave = pedido.chave if pedido else None
                    etapa = "reinício"
                    banner = assinatura_banner(texto, cli)
                    mudou = agente in banners and banner != banners[agente]
                    banners[agente] = banner
                    etapa = "permissão"
                    chave_anterior = pedidos.get(agente)
                    pedidos[agente] = chave
                    if pedido:
                        if chave != chave_anterior:
                            decisoes[agente] = tratar_permissao(exe, agente, pedido, log, maestro=maestro,
                                                                pares=canais.get(agente, ()), tarefa=ident,
                                                                autorizar_sub=autorizar_sub)
                        if alertas:
                            alertas.observar(agente, ident, texto, pedido, decisoes[agente] == "pendente")
                        continue
                    if alertas:
                        alertas.observar(agente, ident, texto)
                    etapa = "reinício"
                    if (not mudou or not banner or menciona_id(texto, ident)
                            or not banner_abertura(texto, cli) or relatorio_recebido(relatorio, desde)
                            or (alertas and agente in alertas.envios_posteriores())):
                        continue
                    if agente in reenviados:
                        print(f"REINICIADO: {agente}: novo banner; sem reenvio automático adicional", flush=True)
                        if alertas:
                            alertas.gravar("REINICIADO", agente, ident, "novo banner; sem reenvio automático adicional")
                        continue
                    etapa = "reenvio"
                    aviso = ("Aviso do Maestro: seu terminal reiniciou. Retome este despacho e confira "
                             "o que já foi feito antes de editar.")
                    prompt = prompts[agente]
                    reenviados.add(agente)
                    print(f"REINICIADO: {agente}: reenviando o despacho uma vez", flush=True)
                    if alertas:
                        alertas.gravar("REINICIADO", agente, ident, "reenviando o despacho uma vez")
                    _, erro = enviar_um(exe, agente, aviso + "\n\n" + prompt, timeout=5)
                    if erro:
                        print(f"aviso: retrying delivery to {agente}: {erro}", flush=True)
                        if alertas:
                            alertas.gravar("ERRO", agente, ident, f"reenvio: {erro}")
                except Exception as exc:
                    falhas.add(agente)
                    comando = pedido.comando if pedido else "[comando não identificado]"
                    registrar_erro_destravador(log, agente, etapa, exc, comando)
                    if alertas:
                        alertas.gravar("ERRO", agente, ident, f"{etapa}: {type(exc).__name__}: {exc}")
        time.sleep(10)
    return set(faltam)


def maestri_exe():
    exe = shutil.which("maestri") or os.environ.get("MAESTRI_CLI")
    if not exe:
        print("ERRO: maestri não encontrado no PATH nem em MAESTRI_CLI.")
        sys.exit(2)
    return exe


def ler_list(exe, *, obrigatoria=True):
    p = subprocess.run([exe, "list"], capture_output=True, stdin=subprocess.DEVNULL)
    saida = p.stdout.decode("utf-8", "replace")
    if p.returncode != 0:
        if not obrigatoria:
            print("aviso: maestri list is unavailable in preview mode. Using accounts from the roster")
            return None, set(), ""
        print(f"ERRO em maestri list (código {p.returncode}): {p.stderr.decode('utf-8', 'replace').strip()}")
        print("Dica: rode `maestri debug`.")
        sys.exit(2)
    maestro, nomes, secao = None, set(), None
    for linha in saida.splitlines():
        if re.match(r"^\S.*:\s*$", linha):
            secao = linha.strip().rstrip(":").lower()
            continue
        m = re.search(r'name:\s*"([^"]+)"', linha)
        if not m:
            continue
        if secao == "you" and maestro is None:
            maestro = m.group(1)
        else:
            nomes.add(m.group(1))
    return maestro, nomes, saida


def agentes_list(texto):
    """Extrai terminais da lista, que também inclui notas e portais."""
    agentes, secao = set(), ""
    for linha in texto.splitlines():
        if re.match(r"^\S.*:\s*$", linha):
            secao = linha.strip().rstrip(":").casefold()
        elif secao == "connected agents":
            if nome := re.search(r'name:\s*"([^"]+)"', linha):
                agentes.add(nome[1])
    return agentes


def maestro_na_listagem(texto):
    secao = ""
    for linha in texto.splitlines():
        if re.match(r"^\S.*:\s*$", linha):
            secao = linha.strip().rstrip(":").casefold()
        elif secao == "you" and re.match(r'^\s*-\s+name:\s*"', linha):
            campos = re.sub(r'"(?:\\.|[^"\\])*"', '""', linha)
            eh_maestro = bool(re.search(r",\s*maestro:\s*true\s*(?:,|$)", campos))
            if not eh_maestro and any(arg == "--maestro" or arg.startswith("--maestro=") for arg in sys.argv[1:]):
                print("ERRO: não reconheci este terminal como Maestro no maestri list (falta maestro: true); confira com maestri list")
                raise SystemExit(2)
            return eh_maestro
    if any(arg == "--maestro" or arg.startswith("--maestro=") for arg in sys.argv[1:]):
        print("ERRO: não reconheci este terminal como Maestro no maestri list (falta maestro: true); confira com maestri list")
        raise SystemExit(2)
    return False


def separar_plano(comum):
    """Remove todos os blocos '## Plano' do texto comum para que nenhum seja enviado aos terminais."""
    if not comum:
        return "", ""
    linhas = comum.splitlines()
    restante, planos = [], []
    i = 0
    while i < len(linhas):
        if re.match(r"^\s*##\s+Plano\b", linhas[i], re.I):
            fim = next(
                (j for j in range(i + 1, len(linhas)) if re.match(r"^\s*##\s+\S", linhas[j])),
                len(linhas),
            )
            planos.append("\n".join(linhas[i:fim]).strip())
            i = fim
            continue
        restante.append(linhas[i])
        i += 1
    return "\n".join(restante).strip(), (planos[0] if planos else "")


def secao_eh_autoria(ident):
    return bool(ident) and not re.search(r"-(?:R\d*|C\d+|V\d+)$", ident.strip(), re.I)


def motivo_eh_fraco(motivo):
    texto = normalizar_texto(motivo)
    fracos = ("convenien", "contexto", "mesmo terminal", "cache")
    fortes = ("logica", "julgamento", "risco", "seguranca", "familia", "depura",
              "integra", "algoritmo", "concorr", "ambig")
    return any(raiz in texto for raiz in fracos) and not any(raiz in texto for raiz in fortes)


def campos_do_plano(plano):
    campos = {}
    for linha in plano.splitlines()[1:]:
        m = re.match(r"^\s*([A-Za-zÀ-ÿ]+)\s*:\s*(.*)$", linha)
        if m:
            chave = normalizar_texto(m.group(1))
            valor = m.group(2).strip()
            if chave in campos and isinstance(campos[chave], list):
                campos[chave].append(valor)
            elif chave == "sequencia":
                campos[chave] = [valor]
            else:
                campos[chave] = valor

    return campos


def tarefas_do_plano(tarefas_bruto):
    tarefas_ids, tarefas_tipos, tarefas_familias = [], {}, {}
    for item in re.split(r",\s*(?![^(]*\))", tarefas_bruto):
        item = item.strip()
        if not item:
            continue
        m_id = re.match(r"^([^\s(]+)(?:\s*\(([^)]*)\))?", item)
        if m_id:
            ident_item = m_id.group(1)
            tarefas_ids.append(ident_item)
            detalhes = [normalizar_texto(c.strip()) for c in (m_id.group(2) or "").split(",")]
            chave = ident_item.casefold()
            tarefas_tipos[chave] = detalhes[0]
            if len(detalhes) >= 3:
                tarefas_familias[chave] = detalhes[2]
    return tarefas_ids, tarefas_tipos, tarefas_familias


def avaliar_plano(plano, secoes, *, agentes=None, maestro=None):
    """Valida o plano das autorias, dos grupos paralelos e das filas por terminal."""
    if agentes is None:
        agentes = {s["agente"] for s in secoes}
    autorias = [s for s in secoes if secao_eh_autoria(s.get("id", ""))]
    terminais = {s["agente"].casefold() for s in secoes}
    tem_fila = len(terminais) < len(secoes)
    if not autorias and not plano and not tem_fila:
        return []
    if not plano or not re.match(r"^\s*##\s+Plano\b", plano, re.I):
        if tem_fila:
            return ["RETIDO (plano): repeated terminal. Use a free terminal or declare the dependency in "
                    "'Sequência:' in the '## Plano' block"]
        return ["RETIDO (plano): the '## Plano' block is missing before the first '### ' section"]
    campos = campos_do_plano(plano)
    faltando = [nome for nome, chave in (("Pedido:", "pedido"), ("Tarefas:", "tarefas"), ("Conjunto:", "conjunto"))
                if not str(campos.get(chave, "")).strip()]
    if faltando:
        return [f"RETIDO (plano): missing {', '.join(faltando)} in '## Plano'"]

    tarefas_ids, tarefas_tipos, tarefas_familias = tarefas_do_plano(campos["tarefas"])
    tarefas_cf = {t.casefold() for t in tarefas_ids}

    for s in secoes:
        ident = (s.get("id") or "").strip()
        if ident and ident.casefold() not in tarefas_cf:
            return [f"RETIDO (plano): section {ident} is missing from Tarefas:"]

    por_id = {(s.get("id") or "").strip().casefold(): s for s in secoes if s.get("id")}
    paralelo_bruto = str(campos.get("paralelo", "")).strip()
    if paralelo_bruto:
        ids_par = [p.strip() for p in re.split(r"[,;\s]+", paralelo_bruto) if p.strip()]
        terminais_par = {}
        for pid in ids_par:
            key = pid.casefold()
            if key not in por_id:
                return [f"RETIDO (plano): ID {pid} in Paralelo: does not identify a section in this file"]
            term = por_id[key]["agente"].casefold()
            if term in terminais_par and terminais_par[term] != key:
                return [f"RETIDO (plano): {terminais_par[term].upper()} and {pid} in Paralelo: share the same terminal ({por_id[key]['agente']})"]
            terminais_par[term] = key

        for pid in ids_par:
            key = pid.casefold()
            texto = "\n".join(trechos_da_secao(por_id[key]["linhas"], {"acao", "pronto quando"}))
            mencoes = {termo.rstrip(".").casefold() for termo in re.findall(r"[\w][\w.-]*", texto)}
            for outro in ids_par:
                outro_key = outro.casefold()
                if outro_key != key and outro_key in mencoes:
                    secao, par = por_id[key], por_id[outro_key]
                    if canais_reciprocos(secao, par, agentes, maestro):
                        continue
                    return [
                        f"RETIDO (paralelo dependente): {secao['id']} depende de {par['id']}. "
                        "Autorize Canais: entre eles (entrega integrada ou parcial), use Sequência: "
                        "ou junte numa seção com Indivisível:."
                    ]

    dependencias = {}
    for declaracao in campos.get("sequencia", []):
        m = re.fullmatch(r"(\S+)\s+depois\s+de\s+(\S+)\s+porque\s+(.+)", declaracao, re.I)
        if m and not motivo_eh_fraco(m[3]):
            dependencias.setdefault(m[1].casefold(), set()).add(m[2].casefold())

    anteriores = {}
    for secao in secoes:
        fila = anteriores.setdefault(secao["agente"].casefold(), set())
        ident = (secao.get("id") or "").strip()
        if fila and not fila.intersection(dependencias.get(ident.casefold(), ())):
            return [
                f"RETIDO (plano): {ident} reuses terminal {secao['agente']}. Use a free terminal "
                f"or declare 'Sequência: {ident} depois de <previous ID on this terminal> porque <reason for dependency>'"
            ]
        fila.add(ident.casefold())

    unica = campos.get("unica", "")
    if len(autorias) == 1 and len(tarefas_cf) == 1 and not unica:
        return ["RETIDO (plano): a round with one autoria section and one task requires 'Única: <motivo>'"]
    if unica and motivo_eh_fraco(unica):
        return ["RETIDO (plano): weak reason in Única:. Use a free terminal or state the actual constraint"]

    for s in autorias:
        tamanho, _, _, _, _ = custo_e_degrau(s, None)
        if tamanho in ("M", "G"):
            ident = s["id"].strip()
            tem_rev = any(
                re.fullmatch(rf"{re.escape(ident)}-R\d*", t, re.I)
                and tarefas_tipos.get(t.casefold(), "").startswith("revisao")
                for t in tarefas_ids
            )
            if not tem_rev:
                return [f"RETIDO (plano): {ident} (Tamanho: {tamanho}) requires '{ident}-R' (revisão) in Tarefas:"]

    for ident in tarefas_ids:
        revisao = re.fullmatch(r"(.+)-R\d*", ident, re.I)
        if not revisao:
            continue
        autor = revisao[1]
        familia_revisor = tarefas_familias.get(ident.casefold())
        familia_autor = tarefas_familias.get(autor.casefold())
        if not familia_revisor or not familia_autor:
            print(f"aviso: declare the family for {autor} or {ident} in Tarefas:")
        elif familia_revisor == familia_autor:
            return [f"RETIDO (plano): {ident} and its author {autor} have the same family in Tarefas:. Use a different family"]

    return []


def ler_despacho(texto):
    comum, secoes, atual = [], [], None
    for linha in texto.splitlines():
        m = RE_SECAO.match(linha)
        if m:
            atual = {"agente": m.group(1).strip(), "id": m.group(2), "linhas": []}
            secoes.append(atual)
        elif atual is None:
            comum.append(linha)
        else:
            atual["linhas"].append(linha)
    return "\n".join(comum).strip(), secoes


def campos_do_despacho(secao, padrao=RE_CAMPO_DESPACHO):
    cerca = None
    for linha in secao["linhas"]:
        marca = re.match(r"^\s*(`{3,}|~{3,})", linha)
        if marca and (not cerca or marca[1].startswith(cerca)):
            cerca = None if cerca else marca[1]
            continue
        campo = None if cerca else padrao.fullmatch(linha)
        if campo:
            yield campo[1], campo[2].strip()


def ler_canais(secao, agentes, maestro, *, sem_rodape=False):
    campos = {}
    for nome, valor in campos_do_despacho(secao):
        chave = nome.casefold()
        if chave in ("autor", "equipe"):
            continue
        if chave in campos:
            raise ValueError(f"{nome} repetido")
        campos[chave] = valor
    if not campos:
        return None
    if "canais" not in campos:
        raise ValueError("Ciclo direto exige Canais com o par declarado")
    if sem_rodape or not secao["id"]:
        raise ValueError("Canais exige ID e rodapé de relatório")
    lista, separador, limite = campos["canais"].partition("|")
    if separador:
        teto = re.fullmatch(r"\s*max\s+([1-9][0-9]*)\s*", limite, re.I)
        if not teto:
            raise ValueError("teto inválido em Canais (use | max <inteiro positivo>)")
        maximo = int(teto[1])
    else:
        maximo = 2
    lista = lista.strip()
    pares = {}
    while True:
        item = RE_PAR_CANAL.match(lista)
        if not item or not item[2].strip():
            raise ValueError("Canais inválido (use Par (motivo)[, Par2 (motivo)] | max <n>)")
        par, motivo = item[1].strip(), item[2].strip()
        if par not in agentes or par in {secao["agente"], maestro}:
            raise ValueError(f"par inválido em Canais: {par!r} (use outro produtor de maestri list)")
        if par.startswith("-") or not RE_ASK.fullmatch(f'maestri ask "{par}" "pergunta"'):
            raise ValueError(f"nome de par incompatível com o comando do canal: {par!r}")
        if par in pares:
            raise ValueError(f"par repetido em Canais: {par}")
        pares[par] = motivo
        if not item[3]:
            break
        lista = lista[item.end():]
    canal = {"pares": pares, "max": maximo, "ciclo_direto": None}
    par_ciclo = campos.get("ciclo direto")
    if par_ciclo is not None:
        if par_ciclo not in pares:
            raise ValueError("o par de Ciclo direto deve estar em Canais")
        ident = secao["id"]
        if not secao_e_revisao(secao) and (secao_eh_autoria(ident) or re.search(r"-C[0-9]+$", ident, re.I)):
            canal["ciclo_direto_autor"] = par_ciclo
            return canal
        papel = next((linha for linha in secao["linhas"]
                      if re.match(r"^\s*Papel e limites:", linha, re.I)), "")
        risco_baixo = re.search(r"\brisco\s*:?\s+baixo\b", papel, re.I) or any(
            re.fullmatch(r"\s*Risco:\s*baixo\.?\s*", linha, re.I) for linha in secao["linhas"]
        )
        if (not re.search(r"\brevisor(?:a)?\b", papel, re.I)
                or not re.search(r"\bN[12]\b", papel, re.I)
                or re.search(r"\bN3\b|\brisco\s*:?\s+alto\b", papel, re.I)
                or not risco_baixo):
            raise ValueError(
                "Ciclo direto exige 'Papel e limites: revisor, N1 de risco baixo' ou "
                "'Papel e limites: revisor, N2 de risco baixo'. Também aceita 'Risco: baixo' "
                "em linha própria com revisor e N1/N2 em Papel e limites. "
                "Nos demais casos, use -V1 mediado pelo Maestro"
            )
        canal["ciclo_direto"] = par_ciclo
    return canal


def canais_reciprocos(secao, par, agentes, maestro):
    try:
        ida = ler_canais(secao, agentes, maestro)
        volta = ler_canais(par, agentes, maestro)
    except ValueError:
        return False
    return bool(ida and volta and par["agente"] in ida["pares"] and secao["agente"] in volta["pares"])


def ler_equipe(secao, agentes, maestro, *, sem_rodape=False):
    valores = [valor for nome, valor in campos_do_despacho(secao) if nome.casefold() == "equipe"]
    if not valores:
        return None
    if len(valores) > 1:
        raise ValueError("Equipe repetido")
    if sem_rodape or not secao["id"]:
        raise ValueError("Equipe exige ID e rodapé de relatório")
    lista, separador, declaracao_orcamento = valores[0].partition("|")
    if not separador:
        raise ValueError("Equipe inválida (use Equipe: <T1>, <T2> | orçamento <n>)")
    orcamento = re.fullmatch(r"\s*orçamento\s+([0-9]+)\s*", declaracao_orcamento, re.I)
    if not orcamento:
        raise ValueError("orçamento inválido em Equipe (use | orçamento <inteiro não negativo>)")
    membros = [nome.strip() for nome in lista.split(",")]
    if len(membros) < 2 or any(not nome for nome in membros):
        raise ValueError("Equipe exige pelo menos dois membros separados por vírgula")
    if len(set(membros)) != len(membros):
        raise ValueError("membro repetido em Equipe")
    for membro in membros:
        if membro not in agentes or membro in {secao["agente"], maestro}:
            raise ValueError(f"membro inválido em Equipe: {membro!r} (use outro produtor de maestri list)")
        if membro.startswith("-") or not RE_ASK.fullmatch(f'maestri ask "{membro}" "pergunta"'):
            raise ValueError(f"nome de membro incompatível com o comando do canal: {membro!r}")
    return {"membros": membros, "orcamento": int(orcamento[1])}


def rodape_lider(ident, equipe, raiz):
    script = Path(__file__).resolve()
    membros = ", ".join(equipe["membros"])
    arquivo = (Path(".maestri") / "despachos" / f"{ident}-sub.md").as_posix()
    linhas = [
        "",
        "LÍDER DE FRENTE",
        "Read the relevant code and split the work by workstream and deliverable (one section per producer per workstream).",
        f"Save {arquivo} using the PACIF template, with Tamanho:, Roteamento: and Pronto quando: for each slice. "
        "Dispatch only to: " + membros + ".",
        "Choose the lowest suitable tier for each slice.",
        f'Run python "{script}" {arquivo} in the background and wait for the notices.',
        "Validate each slice with a command or test. Do not reread the diff line by line. "
        "Resend corrections as <slice>-C1 sections in the sub-round, to the same team and within budget.",
        "Never use git, recruit, connect or a heavy-tier model. Keep the total cost at "
        f"or below {equipe['orcamento']}.",
        "If you exceed the budget or reach an impasse, close with STATUS: bloqueado.",
        "When finished, file one report for the Maestro with a table of slice → terminal → cost → status.",
        "",
    ]
    return "\n".join(linhas)


def _ler_registros_lideres(caminho):
    # On Windows, a concurrent atomic replacement can briefly deny a read.
    limite = time.monotonic() + 1
    while True:
        try:
            return json.loads(caminho.read_text(encoding="utf-8-sig"))
        except PermissionError as exc:
            # Python's Windows CRT file open can expose only errno, without winerror.
            temporario = os.name == "nt" and (
                getattr(exc, "winerror", None) in (5, 32, 33) or exc.errno == errno.EACCES
            )
            if not temporario or time.monotonic() >= limite:
                raise
            time.sleep(0.025)


def registrar_lideres(raiz, registros, *, dono, rodada):
    if not registros:
        return None
    caminho = raiz / ".maestri" / "lideres.json"
    try:
        with adquirir_lock(raiz, "lideres", dono=dono, rodada=rodada, timeout=15):
            try:
                conteudo = _ler_registros_lideres(caminho)
            except FileNotFoundError:
                conteudo = {}
            if not isinstance(conteudo, dict):
                return f"{caminho} deve conter um objeto JSON"
            conteudo.update(registros)
            escrever_atomico(caminho, json.dumps(conteudo, ensure_ascii=False, indent=2) + "\n")
    except (OSError, UnicodeError, json.JSONDecodeError, LockOcupado) as exc:
        return f"falha ao gravar {caminho}: {exc}"
    return None


def ler_lider_sub(raiz, terminal, arquivo):
    try:
        dados = _ler_registros_lideres(raiz / ".maestri" / "lideres.json")
    except (OSError, UnicodeError, json.JSONDecodeError):
        dados = {}
    entrada = dados.get(terminal) if isinstance(dados, dict) else None
    if not isinstance(entrada, dict):
        raise ValueError(f"{terminal!r} não está registrado em lideres.json")
    ident, equipe, orcamento = (entrada.get(campo) for campo in ("id", "equipe", "orcamento"))
    if (not isinstance(ident, str) or not re.fullmatch(r"[A-Za-z0-9][\w.-]*", ident)
            or not isinstance(equipe, list) or not equipe or not all(isinstance(m, str) and m for m in equipe)
            or type(orcamento) is not int or orcamento < 0):
        raise ValueError(f"registro inválido para {terminal!r} em lideres.json")
    esperado = f"{ident}-sub.md"
    if Path(arquivo).name != esperado:
        raise ValueError(f"sub-rodada de {terminal!r} exige o arquivo {esperado}")
    return set(equipe), orcamento


def rodape_canais(ident, agente, canal, raiz):
    arquivo = f".maestri/conversas/{ident}.md"
    pares = ", ".join(f"{par} ({motivo})" for par, motivo in canal["pares"].items())
    linhas = [
        "",
        f"CANAIS AUTORIZADOS: {pares} | max {canal['max']} perguntas nesta tarefa.",
        f"Na raiz {raiz}, crie .maestri/conversas se necessário e grave uma pergunta curta em {arquivo}. Use os blocos:",
        f"## PERGUNTA <n> | {agente} -> <Par> | <hora>",
        "## RESPOSTA <n> | <Par> | <hora>",
        f'Execute maestri ask "<Par>" "{ident} pergunta: {arquivo}" com limite de 300 s.',
        f'O par lê o arquivo, acrescenta a resposta no mesmo arquivo e responde no próprio turno com "{ident} respondido".',
        "O par nunca usa outro maestri ask para responder nem faz perguntas de volta.",
        "O canal é para consultas de leitura. É proibido pedir trabalho novo, mudar escopo ou contrato, "
        "usar git, recrutar, conectar, compartilhar segredos ou falar com quem não está em Canais.",
        "Se ultrapassar o teto, ficar sem resposta em 300 s, houver discordância após um ciclo "
        "ou precisar mudar o escopo, escale ao Maestro com STATUS: bloqueado.",
    ]
    if autor := canal["ciclo_direto"]:
        id_autor = re.sub(r"-R[0-9]*$", "", ident, flags=re.I)
        linhas.append(
            f"Ciclo direto único com {autor}: envie os apontamentos no arquivo, dentro do teto do canal. "
            f"Com autorização de ciclo no próprio despacho, o autor corrige a tarefa original como {id_autor}-C1 "
            "e responde no próprio turno. Sem essa autorização, o autor só responde em leitura. "
            "Confira a correção antes de gravar o veredito ao Maestro."
        )
    if revisor := canal.get("ciclo_direto_autor"):
        id_autor = re.sub(r"-C[0-9]+$", "", ident, flags=re.I)
        linhas.append(
            f"Ciclo direto único com {revisor}: se o despacho de revisão também autorizar o ciclo, "
            f"aplique a correção {id_autor}-C1 solicitada por {revisor}, dentro do escopo da tarefa. "
            "Registre a resposta no arquivo da conversa do revisor e responda no próprio turno."
        )
    linhas.append("")
    return "\n".join(linhas)


def contar_perguntas(raiz, ident):
    try:
        texto = (raiz / ".maestri" / "conversas" / f"{ident}.md").read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return 0
    return len(RE_PERGUNTA_CANAL.findall(texto))


def conectar_canais(exe, pasta, ident, agente, pares, criadas):
    """Prepara os canais de uma seção e devolve o motivo se o envio precisar ser bloqueado."""
    log = pasta / "canais.log"
    try:
        with log.open("ab", buffering=0) as saida:
            for par in pares:
                try:
                    p = subprocess.run([exe, "connect", agente, par], capture_output=True,
                                       stdin=subprocess.DEVNULL, timeout=10)
                except (OSError, subprocess.TimeoutExpired) as exc:
                    return f"connect {agente} ↔ {par}: {exc}"
                retorno = p.stdout.decode("utf-8", "replace").strip()
                if p.returncode != 0:
                    motivo = p.stderr.decode("utf-8", "replace").strip() or retorno
                    return f"connect {agente} ↔ {par}: exit {p.returncode}, {motivo!r}"
                if retorno == f'Connected "{agente}" ↔ "{par}".':
                    status = "criada"
                    criadas.append((agente, par))
                elif retorno == f'"{agente}" and "{par}" are already connected.':
                    status = "existente"
                else:
                    return f"connect {agente} ↔ {par}: saída inesperada {retorno!r}"
                registro = {"hora": datetime.now(timezone.utc).isoformat(), "id": ident,
                            "de": agente, "para": par, "status": status}
                saida.write((json.dumps(registro, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError as exc:
        return f"falha no registro em {log}: {exc}"
    return None


def resumir_conexoes_criadas(criadas):
    if criadas:
        pares = ", ".join(f"{de} ↔ {para}" for de, para in criadas)
        print(f"conexões criadas (permanecem no canvas; remova manualmente se quiser): {pares}")


def ferramenta(texto):
    achado = RE_FERRAMENTA.search(texto)
    if achado:
        return achado.group(1).lower()
    return "codex" if RE_MODELO_CODEX.search(texto) else None


def ferramentas_list(texto):
    ferramentas = {}
    for linha in texto.splitlines():
        nome = re.search(r'name:\s*"([^"]+)"', linha)
        if nome:
            for campo in RE_METADADOS.findall(linha[nome.end():]):
                cli = ferramenta(campo)
                if cli:
                    ferramentas[nome.group(1)] = cli
                    break
    return ferramentas


def contas_list(texto):
    contas = {}
    for linha in texto.splitlines():
        nome = re.search(r'name:\s*"([^"]+)"', linha)
        if nome:
            m = RE_CONTA_LIST.search(linha[nome.end():])
            if m:
                valor = (m.group(1) or m.group(2) or "").strip()
                if valor and valor != "-":
                    contas[nome.group(1)] = valor
    return contas


def ler_formacao(raiz):
    """Lê as linhas das tabelas que identificam terminais da formação."""
    try:
        texto = (raiz / ".maestri" / "equipe.md").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return {}
    formacao = {}
    coluna_nome, titulos = None, []
    nomes = ("terminal", "agente", "nome", "produtor")
    for linha in texto.splitlines():
        if not linha.lstrip().startswith("|"):
            coluna_nome = None
            continue
        campos = [c.strip(" *`\t") for c in linha.strip().strip("|").split("|")]
        chaves = [c.casefold() for c in campos]
        if any(c in chaves for c in nomes) and any(c in chaves for c in COLUNAS_CLI):
            titulos = chaves
            coluna_nome = next(titulos.index(c) for c in nomes if c in titulos)
        elif coluna_nome is not None and coluna_nome < len(campos) and not all(
            re.fullmatch(r":?-+:?", c) for c in campos
        ):
            formacao[campos[coluna_nome]] = dict(zip(titulos, campos))
    return formacao


def ferramentas_formacao(raiz, formacao=None):
    ferramentas = {}
    if formacao is None:
        formacao = ler_formacao(raiz)
    for agente, linha in formacao.items():
        for coluna in COLUNAS_CLI:
            if cli := ferramenta(linha.get(coluna, "")):
                ferramentas[agente] = cli
                break
    return ferramentas


def _conta_padrao(conta):
    return not conta or conta.strip().casefold() in ("padrão", "padrao", "default", "built-in")


def nome_pool(cota):
    if cota["via_claude"] == "Claude Code":
        return ferramenta_e_pool("claude", cota["plano"].title())[1]
    if cota["via_claude"] == "Antigravity":
        return "Claude and GPT models"
    if cota.get("eh_codex") or (
        cota.get("medidor", "").casefold() == "codex"
        and cota.get("provedor", "").casefold() not in ("codex", "")
    ):
        conta = cota.get("conta") or (
            "Padrão" if cota.get("provedor", "").casefold() in ("codex", "") else cota["provedor"]
        )
        return "Codex" if _conta_padrao(conta) else f"Codex (conta {conta})"
    return cota["medidor"]


def _classificar_comando(comando, plano_claude, medidores):
    cli, pool = ferramenta_e_pool(comando, plano_claude, medidores)
    if cli == "OpenCode":
        return "aberto", pool if pool == "grátis" else "desconhecido"
    if cli == "Codex":
        return "GPT", pool
    if cli == "Claude Code":
        return "Claude", pool
    if pool == "Claude and GPT models":
        modelo = MODELO_PRESET.search(comando)
        modelo = modelo.group(1).casefold() if modelo else ""
        return ("Claude" if modelo.startswith("claude-") else "GPT"), pool
    if cli == "Antigravity" and pool in medidores:
        return "Gemini", pool
    return "desconhecido", "desconhecido"


def _ler_tela_limpa(exe, agente, telas):
    """Lê a saída de `maestri check` sem ANSI, cacheando por agente na avaliação."""
    if not exe or not agente:
        return ""
    if agente not in telas:
        saida, _ = rodar([exe, "check", agente], timeout=3)
        telas[agente] = RE_ANSI.sub("", saida) if saida else ""
    return telas[agente]


def _linha_rodape_agy(linhas):
    return next((linha for linha in reversed(linhas[-6:]) if RE_INICIO_RODAPE_AGY.match(linha)), "")


def _tarefas_ativas_agy(texto):
    linhas = [linha.strip() for linha in RE_ANSI.sub("", texto).splitlines() if linha.strip()]
    tarefas = RE_TAREFAS_AGY.search(_linha_rodape_agy(linhas))
    return tarefas if tarefas and not tarefas[1].startswith("0 ") else None


def _banner_agy(linhas):
    return next((m for linha in linhas[:12] if (m := RE_BANNER_AGY.fullmatch(linha))), None)


def _modelos_rodape(limpa):
    """Lê modelos em linhas de status completas, da última para a primeira."""
    linhas = [linha.strip() for linha in limpa.splitlines() if linha.strip()]
    for linha in reversed(linhas[-6:]):
        if RE_RODAPE_OPENCODE_GRATIS.fullmatch(linha):
            yield "opencode grátis"
            continue
        for formato in RE_RODAPES:
            if modelo := formato.fullmatch(linha):
                yield modelo.group(1)
                break
    if not _linha_rodape_agy(linhas) and (banner := _banner_agy(linhas)):
        yield banner[1]


def _rodapes_codex(linhas):
    inicio = max((i + 1 for i, linha in enumerate(linhas) if RE_PROMPT_VAZIO.fullmatch(linha)), default=0)
    cauda = linhas[inicio or -8:]
    for i in range(len(cauda) - 1, -1, -1):
        linha = cauda[i]
        if achado := RE_EFFORT_CODEX.fullmatch(linha):
            yield achado
        elif i + 1 < len(cauda) and (achado := RE_EFFORT_CODEX.fullmatch(f"{linha} {cauda[i + 1]}")):
            # Só junte linhas quando a segunda contém o separador do rodapé.
            if "·" not in linha and "·" in cauda[i + 1]:
                yield achado


def effort_atual(texto, cli, *, aceitar_banner=False):
    texto = RE_ANSI.sub("", texto)
    linhas = [linha.strip() for linha in texto.splitlines() if linha.strip()]
    inicio = 0
    if cli == "codex":
        if any(menu.search(texto) for menu in (RE_MENU_MODELO_CODEX, RE_MENU_NIVEL_CODEX,
                                              RE_MENU_RAPIDO_CODEX, RE_ATUALIZACAO_CODEX)):
            return None
        inicio = max((i + 1 for i, linha in enumerate(linhas) if RE_PROMPT_VAZIO.fullmatch(linha)), default=0)
        if rodape := next(_rodapes_codex(linhas), None):
            return rodape[2].lower()
    formatos = RE_RODAPES
    if cli == "agy":
        formatos = (RE_RODAPE_AGY_GEMINI, RE_RODAPE_AGY_LEGADO, RE_EFFORT_AGY_CLAUDE)
        inicio = max((i + 1 for i, linha in enumerate(linhas)
                      if RE_PROMPT_VAZIO.fullmatch(RE_GUIA_PROMPT_AGY.sub(r"\1", linha))), default=0)
    cauda = linhas[inicio or -6:]
    modelos = {"codex": MODELO_CODEX_RODAPE, "agy": rf"{MODELO_AGY}|{MODELO_CLAUDE}", "claude": MODELO_CLAUDE}
    for linha in reversed(cauda):
        if cli == "claude" and (achado := RE_EFFORT_CLAUDE_RODAPE.search(linha)):
            return achado[1].lower()
        for formato in formatos:
            if achado := formato.fullmatch(linha):
                if cli in modelos and re.fullmatch(modelos[cli], achado[1], re.I):
                    return achado[2].lower()
    if cli == "agy" and aceitar_banner and not _linha_rodape_agy(linhas):
        if banner := _banner_agy(linhas):
            return banner[2].lower()
    if cli == "claude" and aceitar_banner:
        return next((m[1].lower() for linha in texto.splitlines()[:12]
                     if (m := RE_EFFORT_CLAUDE_BANNER.match(linha))), None)
    return None


def _esperar_tela_effort(ler, aceitar):
    tela_atual = ""
    for tentativa in range(6):
        if tentativa:
            time.sleep(0.25)
        tela_atual = ler()
        if aceitar(tela_atual):
            break
    return tela_atual


def _mover_menu_codex(texto, ler, tecla, titulo, localizar):
    for _ in range(24):
        if titulo is RE_MENU_MODELO_CODEX and RE_MENU_NIVEL_CODEX.search(texto):
            return None
        menu = titulo.search(texto)
        if not menu:
            return None
        linhas = texto[menu.end():].splitlines()
        cursores = [i for i, linha in enumerate(linhas) if RE_CURSOR_MENU.match(linha)]
        alvo = localizar(linhas)
        if len(cursores) != 1 or alvo is None:
            return None
        atual = cursores[0]
        if atual == alvo:
            return RE_CURSOR_MENU.sub("", linhas[atual])
        if not tecla("\x1b[A" if alvo < atual else "\x1b[B"):
            return None
        seguinte = _esperar_tela_effort(ler, lambda t: titulo.search(t) and t != texto)
        if seguinte == texto:
            return None
        texto = seguinte
    return None


def _linha_modelo_atual(linhas):
    alvos = [i for i, linha in enumerate(linhas) if re.search(r"\(current\)", linha, re.I)]
    return alvos[0] if len(alvos) == 1 else None


def _linha_nivel_codex(linhas, pedido):
    for i, linha in enumerate(linhas):
        if achado := RE_NIVEL_CODEX.match(RE_CURSOR_MENU.sub("", linha).strip()):
            nivel = achado[2].lower().replace("extra high", "xhigh")
            if nivel == pedido or (nivel.startswith("more reasoning") and pedido == "more"):
                return i
    return None


def _trocar_effort_codex(ler, tecla, pedido):
    if not tecla(r"/model\r"):
        return False
    texto = _esperar_tela_effort(ler, RE_MENU_MODELO_CODEX.search)
    if not RE_MENU_MODELO_CODEX.search(texto):
        # Complete o comando pendente ou abra "All models" pelo menu rápido.
        comando_pendente = re.search(r"^[\s│┃]*[›❯>]\s*/model\s*$", texto, re.M)
        todos_modelos = RE_MENU_RAPIDO_CODEX.search(texto) and any(
            RE_CURSOR_MENU.match(linha) and re.match(r"(?:\d+\.\s*)?All models\b",
                                                   RE_CURSOR_MENU.sub("", linha), re.I)
            for linha in texto.splitlines()
        )
        if RE_MENU_NIVEL_CODEX.search(texto) or not (comando_pendente or todos_modelos) or not tecla(r"\r"):
            return False
        texto = _esperar_tela_effort(ler, RE_MENU_MODELO_CODEX.search)
    modelo = _mover_menu_codex(texto, ler, tecla, RE_MENU_MODELO_CODEX, _linha_modelo_atual)
    if not modelo or not tecla(r"\r"):
        return False
    texto = _esperar_tela_effort(ler, RE_MENU_NIVEL_CODEX.search)
    if pedido in ("max", "ultra") and "More reasoning" in texto:
        linha = _mover_menu_codex(texto, ler, tecla, RE_MENU_NIVEL_CODEX,
                                 lambda linhas: _linha_nivel_codex(linhas, "more"))
        atalho = RE_NIVEL_CODEX.match(linha or "")
        # O número abre o submenu; Enter fica reservado à confirmação do modelo.
        if not atalho or atalho[1] is None or len(atalho[1]) != 1 or not tecla(atalho[1]):
            return False
        texto = _esperar_tela_effort(ler, lambda t: "Advanced Reasoning" in t)
        if "Advanced Reasoning" not in texto:
            return False
    nivel = _mover_menu_codex(texto, ler, tecla, RE_MENU_NIVEL_CODEX,
                             lambda linhas: _linha_nivel_codex(linhas, pedido))
    return bool(nivel and tecla("s"))


def _nivel_na_coluna(linha, coluna):
    if re.fullmatch(rf"\s*(?:{EFFORT_RODAPE})(?:\s+(?:{EFFORT_RODAPE}))*\s*", linha, re.I):
        rotulos = RE_ROTULO_EFFORT.finditer(linha)
        return min(rotulos, key=lambda m: abs((m.start() + m.end() - 1) / 2 - coluna))[1].lower()
    return None


def _nivel_slider(texto, cli):
    linhas = texto.splitlines()
    if cli == "agy":
        menu = RE_MENU_AGY.search(texto)
        if menu:
            linhas = texto[menu.start():].splitlines()
        linhas_atuais = [linha for linha in linhas if RE_MODELO_ATUAL_AGY.search(linha)]
        if len(linhas_atuais) != 1:
            return None
        linha_atual = linhas_atuais[0]
        if any(linha != linha_atual and RE_CURSOR_MENU.match(linha) and RE_MODELO_MENU_AGY.search(linha)
               for linha in linhas):
            return None
        if menu and menu[1]:
            if RE_CURSOR_MENU.match(linha_atual):
                for linha, rotulos in zip(linhas, linhas[1:]):
                    if trilho := RE_TRILHO_AGY.fullmatch(linha):
                        return _nivel_na_coluna(rotulos, trilho.start(1))
            return None
    elif not RE_MENU_CLAUDE.search(texto):
        return None
    for i, linha in enumerate(linhas):
        # O triângulo fica sobre o rótulo selecionado, mesmo sem as cores do terminal.
        if i + 1 < len(linhas) and (trilho := RE_TRILHO_CLAUDE.fullmatch(linha)):
            rotulos = linhas[i + 1]
            if cli == "claude":
                rotulos = RE_TOGGLE_CLAUDE.sub("", rotulos)
            if nivel := _nivel_na_coluna(rotulos, trilho.start(1)):
                return nivel
        if cli == "claude" and (nivel := RE_EFFORT_SELECIONADO.fullmatch(linha.strip())):
            return nivel[1].lower()
        if cli == "agy" and (nivel := re.fullmatch(rf"\s*(?:Effort|Reasoning effort):\s*({EFFORT_RODAPE})\s*", linha, re.I)):
            return nivel[1].lower()
    if cli == "agy":
        modelo = RE_MODELO_ATUAL_AGY.search(linha_atual)
        if nivel := RE_ROTULO_EFFORT.search(modelo[1]):
            return nivel[1].lower()
    return None


def _trocar_effort_slider(ler, tecla, cli, pedido):
    if not tecla(r"/effort\r" if cli == "claude" else r"/model\r"):
        return None
    texto = _esperar_tela_effort(ler, lambda t: _nivel_slider(t, cli))
    niveis = tuple(PESOS_EFFORT)
    vistos = set()
    while (nivel := _nivel_slider(texto, cli)) and nivel not in vistos:
        if nivel == pedido:
            sair = ("\x1b" if not vistos else "s") if cli == "claude" else r"\r"
            return sair if tecla(sair) else None
        vistos.add(nivel)
        if not tecla("\x1b[C" if niveis.index(nivel) < niveis.index(pedido) else "\x1b[D"):
            return None
        texto = _esperar_tela_effort(ler, lambda t: (novo := _nivel_slider(t, cli)) and novo != nivel)
    return None


class CaixaClaudeComTexto(Exception):
    """A caixa do Claude Code precisa estar vazia antes do envio."""


def caixa_claude_com_texto(texto):
    cauda = [linha.strip() for linha in texto.splitlines() if linha.strip()][-8:]
    if any(RE_ATIVIDADE_CAUDA.search(linha) for linha in cauda):
        return False
    for linha in reversed(cauda):
        if re.match(r"^[\s│┃║╎]*❯", linha):
            return not RE_PROMPT_VAZIO.fullmatch(linha.rstrip(" \t│┃║╎"))
    return False


def garantir_effort(exe, agente, cli, pedido, *, inferir_codex=False):
    """Retorna a tela confirmada ou None, e o último nível lido no terminal."""
    cli = {"claude code": "claude", "antigravity": "agy"}.get(cli, cli)
    confirmacoes_antes_de_salvar = None
    confirmacao_codex = None
    sem_troca = False

    def ler():
        saida, _ = rodar([exe, "check", agente], timeout=5)
        return RE_ANSI.sub("", saida or "")

    def confirmacoes_da_sessao(linhas):
        return [
            confirmacao[1].lower()
            for linha in linhas
            if (confirmacao := RE_EFFORT_CLAUDE_SESSAO.fullmatch(linha.strip()))
        ]

    def tecla(valor):
        nonlocal confirmacoes_antes_de_salvar, confirmacao_codex
        if cli == "claude" and valor == "s":
            # O menu pode ocultar uma confirmação antiga que reaparece ao fechar.
            confirmacoes_antes_de_salvar = max(
                confirmacoes_da_sessao(tela.splitlines()).count(pedido)
                for tela in (tela_inicial, ler())
            )
        if cli == "codex" and valor == "s" and atual is None:
            confirmacao_codex = re.compile(
                rf"^\s*• Model changed to {MODELO_CODEX_RODAPE} {re.escape(pedido)} for this session only\s*$",
                re.I | re.M,
            )
            confirmacoes_antes_de_salvar = max(
                len(confirmacao_codex.findall(tela)) for tela in (tela_inicial, ler())
            )
        saida, _ = rodar([exe, "ask", agente, "--raw", valor], timeout=5)
        return saida is not None

    def menu_aberto(texto):
        if cli == "codex":
            return any(menu.search(texto) for menu in (RE_MENU_MODELO_CODEX, RE_MENU_NIVEL_CODEX,
                                                      RE_MENU_RAPIDO_CODEX, RE_ATUALIZACAO_CODEX))
        if cli == "claude":
            return bool(RE_MENU_CLAUDE.search(texto))
        return (cli == "agy" and RE_MENU_AGY.search(texto)) or _nivel_slider(texto, cli) is not None

    def fechar_menu_slider(texto):
        # An empty probe after our /effort leaves the menu state unknown.
        if (cli in ("agy", "claude") and menu_aberto(texto)) or (cli == "claude" and not texto.strip()):
            tecla("\x1b")

    def nivel_apos_troca(texto):
        nivel = effort_atual(texto, cli)
        if nivel is not None or confirmacoes_antes_de_salvar is None or menu_aberto(texto):
            return nivel
        linhas = [linha for linha in texto.splitlines() if linha.strip()]
        if confirmacao_codex is not None:
            if (ocioso(texto) and confirmacao_codex.search("\n".join(linhas[-8:])) and
                    len(confirmacao_codex.findall(texto)) > confirmacoes_antes_de_salvar):
                return pedido
            return None
        # A descrição pode ocupar outra linha acima do prompt e do rodapé.
        recentes = confirmacoes_da_sessao(linhas[-12:])
        if recentes and recentes[-1] == pedido:
            if confirmacoes_da_sessao(linhas).count(pedido) > confirmacoes_antes_de_salvar:
                return pedido
        return None

    def nivel_confirmado(texto):
        if menu_aberto(texto):
            return False
        if sem_troca:
            return ocioso(texto) and effort_atual(texto, cli) in (None, pedido)
        return nivel_apos_troca(texto) == pedido

    def ocioso(texto):
        if cli == "agy":
            if RE_MENU_AGY.search(texto):
                return False
            texto = RE_GUIA_PROMPT_AGY.sub(r"\1", texto)
        if cli == "codex" and RE_ATALHOS_CODEX.fullmatch(texto.strip()):
            return True
        return prompt_ocioso(texto)

    texto = tela_inicial = ler()
    if cli is None and inferir_codex:
        linhas = [linha.strip() for linha in texto.splitlines() if linha.strip()]
        if (RE_ATALHOS_CODEX.fullmatch(texto.strip()) or
                any("·" in rodape[0] for rodape in _rodapes_codex(linhas))):
            cli = "codex"
    if cli == "opencode":
        return texto, None
    atual = effort_atual(texto, cli, aceitar_banner=True)
    if cli not in ("codex", "claude", "agy") or pedido not in PESOS_EFFORT:
        return None, atual
    if menu_aberto(texto):
        fechar_menu_slider(texto)
        if cli == "agy" and atual == pedido:
            texto = _esperar_tela_effort(ler, nivel_confirmado)
            if nivel_confirmado(texto):
                return texto, atual
        return None, atual
    if cli == "claude" and caixa_claude_com_texto(texto):
        raise CaixaClaudeComTexto(
            "caixa de entrada com texto (pode ser sugestão do Claude Code); desative sugestões no papel ou limpe a caixa"
        )
    if atual == pedido:
        if cli == "agy" and effort_atual(texto, cli) != pedido:
            return None, None
        return texto, atual
    if not ocioso(texto):
        return None, atual
    acao = (_trocar_effort_codex(ler, tecla, pedido) if cli == "codex"
            else _trocar_effort_slider(ler, tecla, cli, pedido))
    if not acao:
        if cli in ("agy", "claude"):
            fechar_menu_slider(ler())
        return None, atual
    sem_troca = cli == "claude" and acao == "\x1b"
    texto = _esperar_tela_effort(ler, nivel_confirmado)
    if menu_aberto(texto) or (cli == "claude" and not texto.strip()):
        fechar_menu_slider(texto)
        if cli == "agy" and effort_atual(texto, cli) == pedido:
            texto = _esperar_tela_effort(ler, nivel_confirmado)
    if nivel_confirmado(texto):
        return texto, pedido
    return None, nivel_apos_troca(texto) or atual


def _modelo_rodape_agy(exe, agente, telas=None):
    """Lê o modelo Gemini no rodapé da tela do Antigravity (via `maestri check`)."""
    limpa = _ler_tela_limpa(exe, agente, telas if telas is not None else {})
    for modelo in _modelos_rodape(limpa):
        if RE_MODELO_AGY_TELA.fullmatch(modelo):
            ident = re.sub(r"[^\w.]+", "-", modelo.casefold()).strip("-")
            if re.fullmatch(r"gemini-[a-z]+", ident):
                _, nome = ident.split("-")
                versao = "3.8" if nome == "flash" else "4"
                return f"gemini-{versao}-{nome}"
            return ident
    return ""


def _extrair_modelo_peso(texto, *, opencode=False, pool=""):
    if not texto:
        return "opencode grátis" if pool == "grátis" else None
    if pool == "grátis" or (opencode and re.search(r"(?:-free\b|\bgr[aá]tis\b|\bbig-pickle\b)", texto, re.I)):
        return "opencode grátis"
    if re.search(r"\b(?:free|gr[aá]tis|big-pickle)\b", texto, re.I):
        return "opencode grátis"
    m = RE_MODELO_PESO.search(texto)
    return m.group(1).lower() if m else None


def trechos_da_secao(linhas, campos):
    """Lê campos e suas continuações até o próximo cabeçalho ou separador."""
    incluir = False
    cerca = None
    for linha in linhas:
        marca = re.match(r"^\s*(`{3,}|~{3,})", linha)
        if marca and (not cerca or marca[1].startswith(cerca)):
            cerca = None if cerca else marca[1]
            continue
        if cerca:
            if incluir:
                yield linha
            continue
        if re.fullmatch(r"\s*---\s*", linha):
            incluir = False
        campo = re.match(r"^[ \t]*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ ]*):[ \t]*(.*)$", linha)
        if campo:
            incluir = normalizar_texto(campo[1].strip()) in campos
            if incluir:
                yield campo[2]
        elif incluir:
            yield linha


def _caminhos_distintos(linhas):
    """Devolve arquivos indicados no Tamanho e em Alteração."""
    tamanho = next((linha for linha in linhas if RE_TAMANHO.match(linha)), "")
    if re.search(r"\bso\s+leitura\b", normalizar_texto(tamanho)):
        return set()
    trechos = re.findall(r"\(([^()]*)\)", tamanho)
    trechos.extend(valor for _, valor in campos_do_despacho({"linhas": linhas}, RE_ALTERACAO))

    caminhos = set()
    for trecho in trechos:
        sem_urls = RE_URL.sub(" ", trecho)
        sem_leituras = re.sub(
            r"\b(?:leia|veja|consulte)\b.*?(?=\.\s|"
            r"\b(?:corrija|ajuste|edite|crie|altere|remova|atualize|modifique|adicione|implemente)\b|$)",
            " ", sem_urls, flags=re.I,
        )
        citados = [m[1] for m in RE_CAMINHO_CITADO.finditer(sem_leituras)]
        restante = RE_CAMINHO_CITADO.sub(" ", sem_leituras)
        com_barras = []
        spans = []
        for m in RE_CAMINHO_BARRA.finditer(restante):
            caminho = m[0].rstrip(".")
            spans.append((m.start(), m.end()))
            if RE_NOME_ARQUIVO.fullmatch(re.split(r"[\\/]", caminho)[-1]) or re.match(
                r"^(?:[A-Za-z]:|\.{1,2}[\\/])", caminho
            ):
                com_barras.append(caminho)
        avulsos = [
            m[0] for m in RE_NOME_ARQUIVO.finditer(restante)
            if not any(ini <= m.start() and m.end() <= fim for ini, fim in spans)
        ]
        for caminho in [*citados, *com_barras, *avulsos]:
            caminho = caminho.strip().replace("\\", "/")
            if not caminho or caminho.endswith("/"):
                continue
            if "/" not in caminho and not RE_NOME_ARQUIVO.fullmatch(caminho):
                continue
            caminho = re.sub(r"^(?:\./)+", "", caminho).casefold()
            caminhos.add(caminho.removeprefix("skills/maestro-equipe/"))
    return caminhos


def normalizar_texto(texto):
    decomposicao = unicodedata.normalize("NFD", texto.casefold())
    return "".join(caractere for caractere in decomposicao
                   if unicodedata.category(caractere) != "Mn")


def secao_e_revisao(secao):
    papel = next((linha for linha in secao["linhas"]
                  if re.match(r"^\s*Papel e limites:", linha, re.I)), "")
    return bool(re.search(r"\brevisor(?:a)?\b", papel, re.I)
                or re.search(r"-R(?:[0-9]+)?$", secao.get("id") or "", re.I))


def classificar_degrau(roteamento, modelo_nome=None):
    par = (roteamento or modelo_nome or "").split("|", 1)[0].strip()
    texto = normalizar_texto(par)
    if re.search(r"\b(neon|orchestrator|opus|astra|fable)\b", texto):
        return "pesado"
    if re.search(r"\b(free|gratis|opencode|deepseek)\b", texto):
        return "básico"
    modelo = re.search(r"\b(luna|haiku|terra|flash|hydrogen)\b", texto)
    if modelo:
        effort = RE_EFFORT_ROTEAMENTO.search(texto)
        if modelo[1] != "hydrogen" or (effort and effort[1] == "low"):
            return "básico"
    return "intermediário"


def custo_do_par(modelo, effort, tamanho):
    if modelo is None or effort is None or tamanho is None:
        return None
    return PESOS_MODELO[modelo] * PESOS_EFFORT[effort] * PESOS_TAMANHO[tamanho]


def custo_e_degrau(secao, modelo, *, avisar_escopo=False):
    linhas = secao["linhas"]
    tamanho = next((m[1].upper() for linha in linhas if (m := RE_TAMANHO.match(linha))), None)
    if tamanho == "P":
        caminhos = _caminhos_distintos(linhas)
        if len(caminhos) >= 4:
            if avisar_escopo:
                print(
                    f"aviso: {secao['agente']} | {secao['id'] or '-'}: Tamanho: P has {len(caminhos)} distinct paths "
                    "in the section (consider M or splitting the task)"
                )
            tamanho = "M"
    roteamento = next((m[1].strip() for linha in linhas if (m := RE_ROTEAMENTO.match(linha))), None)
    par = (roteamento or "").split("|", 1)[0].strip()
    achado = RE_EFFORT_ROTEAMENTO.search(par)
    effort = achado[1].lower() if achado else None
    par_resolvido = f"{modelo} {effort or ''}" if modelo else roteamento
    degrau = classificar_degrau(par_resolvido)
    return tamanho, roteamento, effort, degrau, custo_do_par(modelo, effort, tamanho)


def contem_equipe(secao):
    return any(nome.casefold() == "equipe" for nome, _ in campos_do_despacho(secao))


def validar_conteudo_sub(texto, registro, destino):
    comum, secoes = ler_despacho(texto)
    comum, _ = separar_plano(comum)
    if not secoes or contem_equipe({"linhas": comum.splitlines()}):
        return False
    soma = 0
    for secao in secoes:
        agente = secao["agente"]
        if agente not in registro["equipe"] or contem_equipe(secao):
            return False
        _, _, modelo = destino(agente)
        _, rota, _, degrau, custo = custo_e_degrau(secao, modelo)
        if custo is None or degrau == "pesado" or _extrair_modelo_peso(modelo_roteamento(rota)) != modelo:
            return False
        soma += custo
        if soma > registro["orcamento"]:
            return False
    return True


def autorizador_sub(raiz, registros, destino, alertas):
    alertados = set()

    def autorizar(agente, ident, script):
        registro = registros.get(agente)
        if not registro or registro["id"] != ident:
            return False
        caminho = raiz / ".maestri" / "lideres.json"
        try:
            disco = _ler_registros_lideres(caminho)
            entrada = disco.get(agente) if isinstance(disco, dict) else None
        except (OSError, UnicodeError, json.JSONDecodeError):
            entrada = None
        if not isinstance(entrada, dict) or entrada != registro or type(entrada["orcamento"]) is not int:
            if alertas and agente not in alertados:
                alertas.gravar("PERMISSAO_PENDENTE", agente, ident, "lideres.json alterado")
                alertados.add(agente)
            return False

        arquivo = raiz / ".maestri" / "despachos" / f"{ident}-sub.md"
        try:
            if ((raiz / script).resolve() != Path(__file__).resolve()
                    or arquivo.is_symlink()
                    or arquivo.resolve(strict=True).parent != arquivo.parent.resolve()):
                return False
            texto = arquivo.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError, ValueError, RuntimeError):
            return False
        return validar_conteudo_sub(texto, registro, destino)

    return autorizar


def modelo_roteamento(roteamento):
    if not roteamento:
        return ""
    modelo = roteamento.split("|", 1)[0].strip()
    return RE_EFFORT_ROTEAMENTO.sub("", modelo)


def modelo_roteamento_conhecido(roteamento):
    if not roteamento:
        return True
    texto = normalizar_texto(modelo_roteamento(roteamento))
    if re.search(r"\b(deepseek|free|gratis)\b", texto):
        return True
    return bool(re.search(r"\b(luna|terra|sol|astra|haiku|sonnet|opus|fable|hydrogen|argon|neon|flash)\b", texto))


def tem_justificativa_pesado(linhas):
    return any(
        (match := RE_PESADO.fullmatch(linha.strip())) is not None and bool(match.group("motivo").strip())
        for linha in linhas
    )


def _conta_da_formacao(linha, ferr_bruta):
    conta_col = linha.get("conta", "").strip()
    if conta_col:
        m = RE_CONTA_FORMACAO.search(conta_col)
        return (m.group(1) or m.group(2)).strip() if m else conta_col
    for texto in (ferr_bruta, linha.get("pool", "")):
        if m := RE_CONTA_FORMACAO.search(texto or ""):
            return (m.group(1) or m.group(2)).strip()
    return ""


def _resolver_pool_codex(conta_efetiva, pools_por_nome):
    if _conta_padrao(conta_efetiva):
        return "Codex"
    alvo = f"Codex (conta {conta_efetiva})"
    return next((nome for nome in pools_por_nome if nome.casefold() == alvo.casefold()), alvo)


def destino_do_agente(exe, linha, plano_claude, medidores, comandos, telas, agente="", conta="", pools_por_nome=()):
    """Descobre (família, pool, modelo_peso) usando equipe.md e fallback na tela."""
    ferr_bruta = linha.get("ferramenta", "").strip()
    conta_formacao = _conta_da_formacao(linha, ferr_bruta)
    ferr_sem_conta = re.sub(r"\(\s*conta\s+[^)]+\)", "", ferr_bruta, flags=re.I).strip()
    modelo_col = linha.get("modelo") or next((v for k, v in linha.items() if k.startswith("modelo")), "")
    modelo_bruto = re.split(r"[·,]", re.sub(r"\s*\([^)]*\)", "", modelo_col))[0].strip()
    if modelo_bruto in ("-", "–", "—"):
        modelo_bruto = ""
    pool_declarado = re.sub(r"\s*\([^)]*\)", "", linha.get("pool", "")).strip()
    comando, ferramenta_declarada, preset = "", "", ""
    achado = RE_PRESET_FORMACAO.match(ferr_sem_conta)
    if achado:
        ferramenta_declarada, preset, comando_extra = achado.groups()
        preset = re.sub(r"[,;]\s*conta\s+.*$", "", preset, flags=re.I).strip()
        if comando_extra:
            comando = comando_extra.strip().strip("'\"")
        else:
            if preset not in comandos:
                detalhes, _ = rodar([exe, "preset", "show", preset], timeout=5) if exe else (None, None)
                comandos[preset] = comando_preset(detalhes)
            comando = comandos[preset]
    elif ferr_sem_conta:
        ferramenta_declarada = re.sub(r"\s*\([^)]*\)", "", ferr_sem_conta).strip()
        if ferramenta_declarada.casefold() == "agy":
            ferramenta_declarada = "Antigravity"
    if not CLI_PRESET.search(comando) and ferramenta_declarada:
        comando = comando_da_formacao(ferramenta_declarada, modelo_bruto, preset or pool_declarado or modelo_bruto)

    familia, pool = "desconhecido", "desconhecido"
    if comando:
        familia, pool = _classificar_comando(comando, plano_claude, medidores)
    if pool == "desconhecido" and pool_declarado.casefold() == "codex":
        familia, pool = "GPT", "Codex"
    if pool == "desconhecido" and pool_declarado and ferramenta_declarada.casefold() in ("antigravity", "agy", ""):
        por_nome = {m.casefold(): m for m in medidores}
        if pool_declarado.casefold() in por_nome:
            pool = por_nome[pool_declarado.casefold()]
            familia = "Gemini" if pool != "Claude and GPT models" else (
                "Claude" if "claude" in modelo_bruto.casefold() else "GPT"
            )
    if pool == "desconhecido":
        modelo_tela = _modelo_rodape_agy(exe, agente, telas)
        if modelo_tela:
            familia, pool = _classificar_comando(f"agy --model {modelo_tela}", plano_claude, medidores)

    eh_opencode = ferramenta_declarada.casefold() == "opencode" or pool == "grátis" or familia == "aberto"
    modelo_preset = MODELO_PRESET.search(comando)
    texto_modelo_formacao = modelo_bruto or (modelo_preset.group(1) if modelo_preset else "")
    modelo_nome = _extrair_modelo_peso(texto_modelo_formacao, opencode=eh_opencode, pool=pool)
    if not texto_modelo_formacao and modelo_nome is None:
        limpa = _ler_tela_limpa(exe, agente, telas)
        modelo_tela = next(_modelos_rodape(limpa), "")
        modelo_nome = _extrair_modelo_peso(modelo_tela) or ("opencode grátis" if eh_opencode else None)
    if pool == "desconhecido" and modelo_nome in ("luna", "terra", "sol", "astra"):
        familia, pool = "GPT", "Codex"

    if pool == "Codex":
        pool = _resolver_pool_codex((conta or conta_formacao or "").strip(), pools_por_nome)
    return familia, pool, modelo_nome


def pool_do_destino(exe, linha, plano_claude, medidores, comandos, agente=""):
    familia, pool, _ = destino_do_agente(exe, linha, plano_claude, medidores, comandos, {}, agente)
    return familia, pool


def _pool_pago(nome, cota):
    return (nome.casefold() not in ("grátis", "opencode")
            and cota["provedor"].casefold() != "opencode"
            and cota["plano"].casefold() not in ("free", "grátis", "gratis"))


def familias_do_pool(nome, cota):
    if nome == "Claude and GPT models":
        return ("Claude", "GPT")
    if cota["via_claude"] == "Claude Code":
        return ("Claude",)
    if nome == "Codex" or nome.startswith("Codex (conta "):
        return ("GPT",)
    if nome in MEDIDORES_GEMINI_CONHECIDOS:
        return ("Gemini",)
    if cota["provedor"].casefold() == "antigravity":
        return ("Gemini",)
    return ()


def avaliar_equilibrio(exe, formacao, secoes, pools, resumo_custos=None, contas=None, agentes_maestri=None,
                      *, orcamento_sub=None, familias_formacao=None, exigir_pronto=False, tipos_tarefa=None):
    plano_claude = next((p["plano"].title() for p in pools
                         if p["via_claude"] == "Claude Code" and p["plano"]), "")
    medidores = dict.fromkeys(p["medidor"] for p in pools if p["provedor"].casefold() == "antigravity")
    for medidor in MEDIDORES_GEMINI_CONHECIDOS:
        if medidor.casefold() not in {m.casefold() for m in medidores}:
            medidores[medidor] = None
    por_pool = {nome_pool(p): p for p in pools}
    contas = contas or {}
    elegiveis = sorted(
        (p for nome, p in por_pool.items() if p["estado"] == "ready" and p["uso_max"] is not None
         and p["uso_max"] < LIMIAR_VETO and not p["veto_despacho"] and _pool_pago(nome, p)),
        key=lambda p: p["uso_max"],
    )
    destinos = {}
    comandos, telas, aceitas, retencoes = {}, {}, {}, []
    soma = 0

    def destino(agente):
        if agente not in destinos:
            destinos[agente] = destino_do_agente(
                exe, formacao.get(agente, {}), plano_claude, medidores, comandos, telas,
                agente, conta=contas.get(agente, ""), pools_por_nome=por_pool,
            )
        return destinos[agente]

    if secoes and elegiveis:
        terminais = formacao if agentes_maestri is None else agentes_maestri
        pools_da_formacao = {destino(agente)[1] for agente in sorted(terminais)}
        sem_terminal = "no terminal in the roster" if agentes_maestri is None else "no connected terminal"
        for cota in elegiveis:
            nome = nome_pool(cota)
            if nome not in pools_da_formacao:
                print(f"aviso: {nome} has quota headroom but {sem_terminal}. Consider recruiting")
        elegiveis = [cota for cota in elegiveis if nome_pool(cota) in pools_da_formacao]

    def veto_e_uso(cota):
        if not cota:
            return None, None
        uso = cota["uso_max"] if cota.get("leitura_fresca", cota["estado"] == "ready") else None
        veto = cota["veto_despacho"]
        if not veto and uso is not None and uso >= LIMIAR_VETO:
            veto = f"window usage ≥{LIMIAR_VETO}%"
        return veto, uso

    for secao in secoes:
        agente, ident = secao["agente"], secao["id"] or "-"
        chave = secao.get("chave", agente)
        familia, pool, modelo_nome = destino(agente)
        motivo = next((m.group(1).strip() for linha in secao["linhas"] if (m := RE_MOTIVO_POOL.match(linha))), None)
        tamanho, roteamento, effort_nome, degrau, custo = custo_e_degrau(secao, modelo_nome, avisar_escopo=True)
        if tamanho is None:
            retencoes.append("RETIDO (tamanho): falta 'Tamanho: P|M|G'")
            continue
        if modelo_nome is None:
            print(f"aviso: {agente} | {ident}: model not identified (cost check skipped)")

        if resumo_custos is not None:
            resumo_custos[chave] = (ident, custo, tamanho, degrau)

        if effort_nome is None:
            print(f"aviso: {agente} | {ident}: section has no effort in Roteamento: and will not be sent", flush=True)
            retencoes.append(f"RETIDO (effort): {agente} | {ident}: declare the effort in Roteamento:")
            continue

        campos = {nome.casefold(): valor for nome, valor in campos_do_despacho(secao)}
        autor = campos.get("ciclo direto") if secao_e_revisao(secao) else None
        autor_campo = campos.get("autor")
        if autor is None and "autor" in campos:
            if secao_e_revisao(secao):
                autor = re.split(r"[\s(]", autor_campo, maxsplit=1)[0]
            else:
                print(f"aviso: Autor: ignored for {ident} (review sections only)")
        if autor and agentes_maestri is not None:
            if autor not in agentes_maestri:
                print(f"aviso: {agente} | {ident}: Autor: {autor!r} is missing from maestri list and was ignored")
                autor = None
            elif autor == agente:
                print(f"aviso: {agente} | {ident}: Autor: {autor!r} is the destination and was ignored")
                autor = None
        cota = por_pool.get(pool)
        veto, uso_pool = veto_e_uso(cota)
        if veto:
            reset = reset_veto(cota)
            quando = reset.astimezone().isoformat(timespec="minutes") if reset else "unknown"
            retencoes.append(f"RETIDO (veto): {agente} | {ident}: {pool} ({veto}) | reset {quando}")
            continue
        retida = False
        if pool == "desconhecido":
            print(f"aviso: {agente} | {ident}: unknown pool")
        elif pool != "grátis" and (not cota or _pool_pago(pool, cota)):
            familia_autor = destino(autor)[0] if autor else None
            menor = next((p for p in elegiveis
                          if familia_autor not in familias_do_pool(nome_pool(p), p)), None)
            if uso_pool is None:
                print(f"aviso: {agente} | {ident}: {pool} lacks a fresh or verifiable reading")
            elif menor is None:
                print(f"aviso: {agente} | {ident}: no eligible paid pool for comparison")
            elif uso_pool - menor["uso_max"] >= LIMIAR_EQUILIBRIO and motivo is None:
                retencoes.append(
                    f"RETIDO (equilíbrio): {agente} | {ident}: {pool} {round(uso_pool)}% vs "
                    f"{nome_pool(menor)} {round(menor['uso_max'])}%. Reroute or justify the choice with 'Motivo pool:'"
                )
                retida = True
        if roteamento and not modelo_roteamento_conhecido(roteamento):
            retencoes.append(
                f"RETIDO (modelo desconhecido): {modelo_roteamento(roteamento)}; "
                "add the weight and tier to references/modelos.md and the maestri_batch.py list"
            )
            continue
        modelo_declarado = modelo_roteamento(roteamento)
        modelo_declarado_peso = _extrair_modelo_peso(modelo_declarado)
        if modelo_nome and modelo_declarado_peso != modelo_nome:
            retencoes.append(
                f"RETIDO (modelo divergente): {agente} roda {modelo_nome}, não {modelo_declarado}."
            )
            continue
        if orcamento_sub is not None:
            soma += custo if custo is not None else 0
            pesado = degrau == "pesado"
            excedeu = soma > orcamento_sub
            if pesado:
                retencoes.append(f"RETIDO (pesado): {agente} | {ident}: sub-rounds are limited to the intermediate tier or below")
            if excedeu:
                retencoes.append(f"RETIDO (orçamento): {soma}/{orcamento_sub} | {agente} | {ident}")
            elif custo is None and not pesado:
                retencoes.append(f"RETIDO (orçamento): unknown cost | {agente} | {ident}")
            if excedeu or custo is None or pesado:
                continue

        if degrau == "pesado" and not tem_justificativa_pesado(secao["linhas"]):
            retencoes.append(
                f"RETIDO (pesado): {modelo_declarado} needs a reason. Use the intermediate tier "
                "or declare 'Pesado: <N3 de risco|Conselho|escalada|MCP Lazy> — <motivo>'"
            )
            continue
        descartado = RE_MOTIVO_DESCARTADO.search(roteamento or "")
        custo_descartado = None
        motivo_fraco = False
        if descartado:
            par_descartado = descartado["par"].strip()
            effort_descartado = RE_EFFORT_ROTEAMENTO.search(par_descartado)
            modelo_descartado = _extrair_modelo_peso(modelo_roteamento(par_descartado))
            custo_descartado = custo_do_par(
                modelo_descartado, effort_descartado[1].lower() if effort_descartado else None, tamanho
            )
            motivo_fraco = motivo_eh_fraco(descartado["motivo"])
        custo_escolhido = custo
        if custo_escolhido is None:
            custo_escolhido = custo_do_par(modelo_declarado_peso, effort_nome, tamanho)
        if custo_descartado is not None and custo_escolhido is not None and custo_descartado >= custo_escolhido:
            retencoes.append("RETIDO (custo): o par descartado não é mais barato que o escolhido")
            continue

        justificativa_valida = custo_descartado is not None and custo_escolhido is not None and not motivo_fraco
        tipo = (tipos_tarefa or {}).get(ident.casefold())
        if tipo in ("leitura", "coleta", "script", "verificacao") and tamanho == "P" and degrau != "básico":
            if not justificativa_valida:
                retencoes.append(
                    f"RETIDO (rota): tarefa básica em {modelo_nome or modelo_declarado} {effort_nome}. "
                    "Use o degrau básico ou declare 'descartado: <par mais barato> "
                    "porque <critério de aceite que ele não cumpre>'"
                )
                continue
        elif tipo in ("leitura", "coleta", "script", "pesquisa") and degrau != "básico" and not (
            motivo or descartado or any(campos_do_despacho(secao, RE_MOTIVO_TAREFA))
        ):
            print(f"aviso: {agente} | {ident}: {tipo} in the {degrau} tier has no justification. Consider using a Batedor")

        if custo is not None and custo >= LIMIAR_CUSTO and motivo_fraco:
            retencoes.append(
                'RETIDO (custo): "contexto carregado" does not justify a higher tier. '
                "Split the task or use the cheaper pair"
            )
            retida = True
        if custo is not None and custo >= LIMIAR_CUSTO and not justificativa_valida and not motivo_fraco:
            par = f"{modelo_nome} {effort_nome}".strip()
            retencoes.append(
                f"RETIDO (custo): {agente} | {ident}: {par} {tamanho} (custo {custo} ≥ {LIMIAR_CUSTO}); "
                "Split the task, pick a lower tier, or justify it with 'Roteamento: ... descartado: <par> porque <motivo>'"
            )
            retida = True
        if tamanho == "G" and not any(
            not motivo_eh_fraco(valor) for _, valor in campos_do_despacho(secao, RE_INDIVISIVEL)
        ):
            retencoes.append(
                f"RETIDO (tamanho): {agente} | {ident}: Tamanho: G. Split the task "
                "or declare 'Indivisível: <motivo>'."
            )
            continue
        if retida:
            continue
        if exigir_pronto and orcamento_sub is None and not any(campos_do_despacho(secao, RE_PRONTO_LITERAL)):
            retencoes.append(f"RETIDO (pronto): {agente} | {ident} is missing a literal completion criterion")
            continue
        aceitas[chave] = (ident, familia, pool, motivo or "", custo, tamanho, uso_pool, degrau)
    autorias = [dados[1] for dados in aceitas.values() if secao_eh_autoria(dados[0])]
    if familias_formacao is not None and len(autorias) >= 2 and len(set(autorias)) == 1:
        for agente in formacao:
            if agentes_maestri is not None and agente not in agentes_maestri:
                continue
            familia, pool, _ = destino(agente)
            veto, _ = veto_e_uso(por_pool.get(pool))
            if familia not in (autorias[0], "desconhecido") and not veto:
                familias_formacao.add(familia)
    return aceitas, retencoes


def _texto_custo(custo, tamanho):
    return f"custo {custo} ({tamanho})" if custo is not None else f"custo ? ({tamanho})"


def imprimir_equilibrio(retencoes, distribuicao, custos=None, *, formacao=None, familias_formacao=()):
    distribuicao = list(distribuicao)
    for retencao in retencoes:
        print(retencao)
    if custos:
        partes = []
        for chave, dados in custos.items():
            agente = chave[0] if isinstance(chave, tuple) else chave
            custo, tamanho = (dados[1], dados[2]) if len(dados) in (3, 4) else (dados[4], dados[5])
            partes.append(f"{agente} ({dados[0]}) {_texto_custo(custo, tamanho)}")
        if partes:
            print("Custo por seção: " + " · ".join(partes))
        contagem = {"básico": 0, "intermediário": 0, "pesado": 0}
        for dados in custos.values():
            degrau = dados[3] if len(dados) == 4 else "intermediário"
            if degrau in contagem:
                contagem[degrau] += 1
        print("Custo por degrau: " + " · ".join(f"{nome} {n}" for nome, n in contagem.items()))
    print("Distribuição do lote: " + formatar_distribuicao(dados[1] for dados in distribuicao))
    autorias = [dados[1] for dados in distribuicao if secao_eh_autoria(dados[0])]
    familias = set(autorias)
    if len(autorias) >= 2 and len(familias) == 1 and familias != {"desconhecido"}:
        alternativas = set(familias_formacao) - familias
        if alternativas:
            print(f"aviso: all authorship sections use {autorias[0]}. Other eligible families in the roster: "
                  + ", ".join(sorted(alternativas)))
    if custos and len(custos) >= 2 and not contagem["básico"] and any(
        re.search(r"\bbatedor\b", normalizar_texto(linha.get(coluna, "")))
        for linha in (formacao or {}).values() for coluna in ("perfis", "perfil", "papel")
    ):
        print("aviso: the batch has no basic-tier section and the roster includes a Batedor")


def registrar_envios(pasta, inicio, envios, *, canais=None):
    if not envios:
        return
    data = datetime.fromtimestamp(inicio, timezone.utc).isoformat()
    try:
        with (pasta / LOG_DISTRIBUICAO).open("ab", buffering=0) as log:
            for agente, dados in envios.items():
                ident, familia, pool, motivo = dados[:4]
                custo, tamanho, uso_pool = dados[4:7] if len(dados) >= 7 else (None, "", None)
                degrau = dados[7] if len(dados) >= 8 else ""
                custo_str = "" if custo is None else str(custo)
                uso_str = "" if uso_pool is None else f"{uso_pool:g}"
                campos = (data, ident, agente, familia, pool, motivo, custo_str, tamanho, uso_str)
                if canais and agente in canais:
                    campos += (json.dumps(canais[agente], ensure_ascii=False),)
                campos += (degrau,)
                linha = "\t".join(c.replace("\t", " ").replace("\r", " ").replace("\n", " ") for c in campos)
                log.write((linha + "\n").encode("utf-8"))
    except OSError as exc:
        print(f"aviso: could not log deliveries in {LOG_DISTRIBUICAO}: {exc}")


def avisar_criterios(exe, agente, ident, corpo, cli, conectado):
    if RE_CRITERIO.search(corpo) or RE_COMANDO_VALIDACAO.search(corpo):
        return
    if cli is None and conectado:
        try:
            atual = RE_ANSI.sub("", tela(exe, agente, timeout=3))
            if RE_TELA_CODEX.search(atual):
                cli = "codex"
        except (OSError, subprocess.TimeoutExpired):
            pass
    if cli is None:
        # Sem metadados, um nome de preset explícito ou menção ao Codex/modelo no
        # despacho é só um indício. O aviso é informativo e o envio segue normal.
        cli = ferramenta(agente)
        if cli is None and (re.search(r"\bcodex\b", corpo, re.I) or RE_MODELO_CODEX.search(corpo)):
            cli = "codex"
    if cli == "codex":
        print(f"aviso: Codex dispatch for {agente} ({ident or '-'}) lacks a completion criterion "
              "or a validation command. Include 'Pronto quando:' and 'Valide com:'.", flush=True)


def destino_rejeitado(agente, erro):
    achado = RE_DESTINO_REJEITADO.fullmatch(erro.strip())
    return achado is not None and achado["agente"] in (None, agente)


def enviar_um(exe, agente, prompt, timeout):
    """Envio individual (sem --batch), usado quando o lote falha; devolve (saida|None, erro|None).

    O maestri ask decodifica \\n e \\t no argumento, então as barras invertidas do prompt (os
    caminhos do rodapé) vão duplicadas para chegarem literais."""
    try:
        p = subprocess.run(
            [exe, "ask", agente, prompt.replace("\\", "\\\\")],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return None, CONFIRMACAO_PERDIDA
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.EACCES, errno.E2BIG) or getattr(exc, "winerror", None) == 206:
            return None, f"envio individual não iniciou: {exc}"
        return None, CONFIRMACAO_PERDIDA
    saida = p.stdout.decode("utf-8", "replace")
    erro = p.stderr.decode("utf-8", "replace").strip()
    if p.returncode != 0:
        motivo = (erro or saida).strip()
        if destino_rejeitado(agente, motivo):
            return None, f"envio individual rejeitado: {motivo}"
        return None, CONFIRMACAO_PERDIDA
    return saida, None


def menciona_id(texto, ident):
    return ident and re.search(rf"(?<![\w.-]){re.escape(ident)}(?:\.md)?(?![\w-]|\.[\w.-])", texto or "")


def conferir_entrega(exe, agente, ident, relatorio, desde):
    if relatorio_recebido(relatorio, desde):
        return None, None
    try:
        atual = RE_ANSI.sub("", tela(exe, agente, timeout=5))
    except (OSError, subprocess.TimeoutExpired):
        atual = ""
    if relatorio_recebido(relatorio, desde):
        return None, None
    if menciona_id(atual, ident):
        return atual, CONFIRMACAO_PERDIDA
    return None, CONFIRMACAO_PERDIDA


def enviar(exe, lote, timeout, *, ids=None, relatorios=None, desde=0):
    """Entrega um lote e confere destinos sem confirmação antes de decidir por reenvio."""
    ids = ids or {}
    relatorios = relatorios or {}
    payload = json.dumps(lote, ensure_ascii=False)
    rejeitado = False
    respostas = []
    try:
        # stdin=DEVNULL evita que o maestri.exe herde o pipe já consumido do despacho.
        p = subprocess.run(
            [exe, "ask", "--batch", payload], capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        pass
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.EACCES):
            return {a: (None, f"envio em lote não iniciou: {exc}") for a in lote}
        rejeitado = exc.errno == errno.E2BIG or getattr(exc, "winerror", None) == 206
    else:
        try:
            dados = json.loads(p.stdout)
        except (ValueError, UnicodeError):
            dados = None
        if isinstance(dados, list):
            respostas = dados
        elif p.returncode != 0:
            motivo = (p.stderr or p.stdout).decode("utf-8", "replace").strip()
            rejeitado = RE_LOTE_REJEITADO.fullmatch(motivo) is not None

    por_destino = {}
    for item in respostas:
        if isinstance(item, dict) and isinstance(agente := item.get("name"), str) and agente in lote:
            por_destino[agente] = None if agente in por_destino else item

    resultados, repetir = {}, {}
    for agente in lote:
        item = por_destino.get(agente) or {}
        saida, erro = item.get("output"), item.get("error")
        if isinstance(saida, str) and "error" not in item:
            resultados[agente] = saida, None
            continue
        if rejeitado:
            repetir[agente] = ""
            continue
        resultados[agente] = conferir_entrega(exe, agente, ids.get(agente), relatorios.get(agente), desde)
        if (resultados[agente] == (None, CONFIRMACAO_PERDIDA) and isinstance(erro, str)
                and "output" not in item and destino_rejeitado(agente, erro)):
            repetir[agente] = erro

    if any("still starting" in motivo.casefold() for motivo in repetir.values()):
        time.sleep(20)
    for agente, motivo in repetir.items():
        ident, relatorio = ids.get(agente), relatorios.get(agente)
        if motivo and "still starting" in motivo.casefold():
            conferido = conferir_entrega(exe, agente, ident, relatorio, desde)
            if conferido != (None, CONFIRMACAO_PERDIDA):
                resultados[agente] = conferido
                continue
        print(f"aviso: previous send was rejected before delivery to {agente}. Retrying this destination only", flush=True)
        resultado = enviar_um(exe, agente, lote[agente], timeout)
        resultados[agente] = (conferir_entrega(exe, agente, ident, relatorio, desde)
                              if resultado[1] == CONFIRMACAO_PERDIDA else resultado)
    return resultados


def dividir(prompts):
    lotes, atual, tam = [], {}, 2
    for agente, prompt in prompts.items():
        t = len(json.dumps({agente: prompt}, ensure_ascii=False))
        if atual and tam + t > LIMITE_JSON:
            lotes.append(atual)
            atual, tam = {}, 2
        atual[agente] = prompt
        tam += t
    if atual:
        lotes.append(atual)
    return lotes


def enviar_tudo(exe, prompts, timeout, *, ids=None, relatorios=None, desde=0):
    resultados = {}

    def trabalho(lote):
        resultados.update(enviar(exe, lote, timeout, ids=ids, relatorios=relatorios, desde=desde))

    threads = [threading.Thread(target=trabalho, args=(l,)) for l in dividir(prompts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return resultados


def vigiar_envio(exe, relatorios, desde, ferramentas, maestro, canais, alertas, terminou, *, autorizar_sub=None):
    # O CLI pode esperar pelo fim do turno dentro de ask --batch. Nesta fase só
    # observamos: o destravador continua a agir depois de conferir a entrega.
    faltam = dict(relatorios)
    while faltam and not terminou.wait(30):
        posteriores = alertas.envios_posteriores()
        for agente, relatorio in list(faltam.items()):
            if terminou.is_set():
                return
            ident = relatorio[0].stem
            try:
                if agente in posteriores or relatorio_recebido(relatorio, desde):
                    del faltam[agente]
                    continue
                texto = sondar_tela(exe, agente)
                if (terminou.is_set() or relatorio_recebido(relatorio, desde)
                        or agente in alertas.envios_posteriores()):
                    continue
                pedido = pedido_permissao(texto, ferramentas.get(agente)) if texto else None
                pendente = False
                if pedido:
                    decisao = classificar_comando(pedido.comando, maestro=maestro,
                                                 pares=canais.get(agente, ()), tarefa=ident, terminal=agente,
                                                 autorizar_sub=autorizar_sub)
                    pendente = not {"aprovado": pedido.aprovar, "negado": pedido.negar}.get(decisao)
                alertas.observar(agente, ident, texto, pedido, pendente)
            except Exception as exc:
                del faltam[agente]
                alertas.gravar("ERRO", agente, ident, f"sondagem durante envio: {type(exc).__name__}: {exc}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("arquivo", help="arquivo do despacho, ou - para ler do stdin")
    ap.add_argument("--raiz", help="raiz do projeto (padrão: topo do git ou pasta atual)")
    ap.add_argument("--maestro", help="nome do Maestro para o ask back (padrão: You: do maestri list)")
    ap.add_argument("--sem-rodape", action="store_true", help="não acrescenta o rodapé de relatório")
    ap.add_argument("--mostrar", action="store_true", help="mostra os prompts que passariam pela trava, sem enviar")
    ap.add_argument("--linhas", type=int, default=8, help="linhas finais da tela quando não houve ask back")
    ap.add_argument("--timeout", type=int, default=45, help="minutos de espera por lote")
    ap.add_argument("--espera", type=int, default=30, help="minutos de espera pelo relatório por etapa da fila")
    ap.add_argument("--ocioso-min", type=int, default=2, help="minutos de prompt ocioso para alertar")
    ap.add_argument("--parado-min", type=int, default=10, help="minutos de tela idêntica para alertar")
    args = ap.parse_args()

    try:
        raiz = resolver_raiz(args.raiz)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2

    # Imported CLI helpers also inherit the resolved project directory.
    anterior = Path.cwd()
    os.chdir(raiz)
    try:
        rodada = f"stdin-{uuid4().hex}" if args.arquivo == "-" else Path(args.arquivo).stem
        alertas = None if args.mostrar else Alertas(
            raiz / ".maestri" / "alertas.log", rodada, args.ocioso_min, args.parado_min,
        )
        return despachar(args, raiz, alertas)
    finally:
        os.chdir(anterior)


def despachar(args, raiz, alertas):
    with ExitStack() as rodada:
        return _despachar(args, raiz, alertas, rodada)


def _despachar(args, raiz, alertas, rodada):
    if args.arquivo == "-":
        # binário: o texto utf-8 do pipe não passa pelo cp1252 do console no Windows
        texto = sys.stdin.buffer.read().decode("utf-8-sig", "replace")
    else:
        texto = (raiz / args.arquivo).read_text(encoding="utf-8-sig")
    comum, secoes = ler_despacho(texto)
    comum, plano = separar_plano(comum)
    if not secoes:
        print("ERRO: nenhuma seção '### Agente | ID' no despacho.")
        return 2
    ids_vistos, filas = set(), {}
    for indice, s in enumerate(secoes):
        agente = s["agente"]
        s["chave"] = chave = agente, indice
        if args.sem_rodape and agente in filas:
            print(f"ERRO: --sem-rodape exige uma seção por terminal. {agente} aparece mais de uma vez.")
            return 2
        filas.setdefault(agente, []).append(chave)
        if not args.sem_rodape:
            if not s["id"]:
                print(f"ERRO: a seção de {s['agente']} não tem ID ('### {s['agente']} | PJ-T1').")
                return 2
            ident = s["id"].casefold()
            if ident in ids_vistos:
                print(f"ERRO: ID de relatório repetido: {s['id']}. Use um ID por relatório.")
                return 2
            ids_vistos.add(ident)
        if not "\n".join(s["linhas"]).strip():
            print(f"ERRO: a seção de {s['agente']} está vazia.")
            return 2

    pasta = raiz / ".maestri" / "relatorios"
    grafo_arq = raiz / "graphify-out" / "graph.json"
    tem_graphify = grafo_arq.is_file()
    if not tem_graphify:
        print(f'aviso: grafo ausente em {raiz}; rode graphify update "{raiz}"')

    exe = maestri_exe()
    achado, conectados, listagem = ler_list(exe, obrigatoria=not (args.mostrar and args.maestro))
    previa_sem_lista = args.mostrar and args.maestro and achado is None and not listagem
    maestro = achado or (args.maestro if previa_sem_lista else None)

    if args.maestro and achado and args.maestro != achado:
        print(ERRO_IDENTIDADE_MAESTRO, file=sys.stderr)
        return 2

    if not maestro:
        print("ERRO: não achei o seu nome em `maestri list` (seção You:). Passe --maestro \"Nome\".")
        return 2

    orcamento_sub = None
    if not previa_sem_lista and not maestro_na_listagem(listagem):
        try:
            membros_sub, orcamento_sub = ler_lider_sub(raiz, achado, args.arquivo)
        except ValueError as exc:
            print(f"== {Path(args.arquivo).name}: NÃO ENVIADO, {exc}")
            return 1

    if alertas:
        try:
            rodada.enter_context(adquirir_lock(
                raiz, recurso_rodada(alertas.rodada), dono=maestro, rodada=alertas.rodada,
            ))
        except LockOcupado as exc:
            print(exc, file=sys.stderr)
            return 2
        rodada.callback(alertas.fim)
        rodada.callback(sys.stdout.flush)
        alertas.contagens["sem relatório"] = len(secoes)
        alertas.gravar("INICIO", "-", "-", f"{len(secoes)} seções")

    formacao = ler_formacao(raiz)
    try:
        pools, avisos_cotas = ler_cotas()
    except Exception as exc:
        pools, avisos_cotas = [], [f"could not read quota data: {exc}"]
    for aviso in avisos_cotas:
        print(f"aviso: {aviso}")
    custos_todas = {}
    familias_formacao = set()
    contas = contas_list(listagem)
    agentes = agentes_list(listagem)
    equipes, bloqueios, ids = {}, {}, {s["chave"]: s["id"] for s in secoes}
    plano_claude = next((p["plano"].title() for p in pools
                         if p["via_claude"] == "Claude Code" and p["plano"]), "")
    medidores = dict.fromkeys(p["medidor"] for p in pools if p["provedor"].casefold() == "antigravity")
    comandos_lider = {}
    por_pool = {nome_pool(p): p for p in pools}
    equipe_no_contexto = orcamento_sub is not None and contem_equipe({"linhas": comum.splitlines()})

    def destino_lider(nome):
        return destino_do_agente(
            exe, formacao.get(nome, {}), plano_claude, medidores, comandos_lider, {},
            nome, conta=contas.get(nome, ""), pools_por_nome=por_pool,
        )

    for s in secoes:
        nome, chave = s["agente"], s["chave"]
        if orcamento_sub is not None:
            if nome not in membros_sub:
                bloqueios[chave] = "destino fora da equipe do Líder"
            elif equipe_no_contexto or contem_equipe(s):
                bloqueios[chave] = "Equipe: não é permitida em sub-rodada"
            continue
        try:
            equipe = ler_equipe(s, agentes, maestro, sem_rodape=args.sem_rodape)
        except ValueError as exc:
            bloqueios[chave] = str(exc)
            continue
        if equipe is None:
            continue
        _, _, effort, degrau, _ = custo_e_degrau(s, None)
        if effort and degrau != "intermediário":
            bloqueios[chave] = f"Líder deve ser intermediário; encontrado {degrau}"
            continue
        equipes[chave] = equipe
    validas = [s for s in secoes if s["chave"] not in bloqueios]
    _, tipos_tarefa, _ = tarefas_do_plano(campos_do_plano(plano).get("tarefas", ""))
    aceitas, retencoes = avaliar_equilibrio(
        exe, formacao, validas, pools, resumo_custos=custos_todas, contas=contas,
        agentes_maestri=None if previa_sem_lista else agentes,
        orcamento_sub=orcamento_sub, familias_formacao=familias_formacao,
        exigir_pronto=not args.sem_rodape, tipos_tarefa=tipos_tarefa,
    )
    if not args.sem_rodape and orcamento_sub is None:
        retencoes_plano = avaliar_plano(plano, secoes, agentes=agentes, maestro=maestro)
        if retencoes_plano:
            retencoes.extend(retencoes_plano)
            aceitas.clear()
    secoes = [s for s in secoes if s["chave"] in aceitas]
    if not args.mostrar:
        faltam = [s["agente"] for s in secoes if s["agente"] not in conectados]
        if faltam:
            print(f"ERRO: não conectados: {', '.join(faltam)}. Conectados: {', '.join(sorted(conectados)) or 'nenhum'}")
            imprimir_equilibrio(retencoes, (), custos=custos_todas)
            return 2

    ferramentas = {**ferramentas_formacao(raiz, formacao), **ferramentas_list(listagem)}
    prompts, canais, efforts, exigiu_graphify = {}, {}, {}, {}
    for s in secoes:
        corpo = "\n".join(s["linhas"]).strip()
        if comum:
            corpo = comum + "\n\n" + corpo
        agente = s["agente"]
        chave = s["chave"]
        try:
            canal = ler_canais(s, agentes, maestro, sem_rodape=args.sem_rodape)
        except ValueError as exc:
            bloqueios[chave] = str(exc)
            continue
        if args.sem_rodape or orcamento_sub is not None:
            avisar_criterios(exe, agente, s["id"], corpo, ferramentas.get(agente), agente in conectados)
        rodape = RODAPE
        if secao_eh_pesquisa_web(s):
            linha_graf = LINHA_GRAPHIFY_WEB
        elif tem_graphify:
            linha_graf = LINHA_GRAPHIFY.format(grafo=grafo_arq)
        else:
            linha_graf = LINHA_GRAPHIFY_AUSENTE
        if canal:
            canais[chave] = canal
            corpo += "\n" + rodape_canais(s["id"], agente, canal, raiz)
            rodape = rodape.replace(
                "   PENDENCIAS:",
                "   CONVERSAS: <n questions> in .maestri/conversas/{id}.md or nenhuma (optional).\n"
                "   PENDENCIAS:",
            )
        equipe = equipes.get(chave)
        if equipe:
            corpo += "\n" + rodape_lider(s["id"], equipe, raiz)
        if not args.sem_rodape:
            arquivo = pasta / f"{s['id']}.md"
            rodape_pronto = rodape.format(arquivo=arquivo, id=s["id"], maestro=maestro)
            rodape_pronto = rodape_pronto.replace(
                "---\nRELATORIO",
                f"---\n{linha_graf}\nRELATORIO",
                1,
            )
            corpo += "\n" + rodape_pronto
            exigiu_graphify[chave] = tem_graphify and not secao_eh_pesquisa_web(s)
        else:
            exigiu_graphify[chave] = False
        prompts[chave] = corpo
        _, _, efforts[chave], _, _ = custo_e_degrau(s, None)

    for chave, motivo in bloqueios.items():
        print(f"== {chave[0]} ({ids[chave] or '-'}): NÃO ENVIADO, {motivo}")

    if args.mostrar:
        for chave, prompt in prompts.items():
            custo_txt = _texto_custo(aceitas[chave][4], aceitas[chave][5])
            print(f"===== {chave[0]} ({len(prompt)} caracteres | {custo_txt})\n{prompt}\n")
        imprimir_equilibrio(retencoes, (aceitas[c] for c in prompts), custos=custos_todas,
                            formacao=formacao, familias_formacao=familias_formacao)
        return int(bool(bloqueios))

    trava_conexoes = threading.Lock()
    trava_saida = threading.Lock()

    def imprimir(*valores, **opcoes):
        with trava_saida:
            print(*valores, **opcoes)

    def executar(chaves):
        def por_agente(dados):
            return {chave[0]: dados[chave] for chave in chaves if chave in dados}

        return executar_lote(
            args, raiz, alertas, exe, maestro, ferramentas, destino_lider, por_agente(exigiu_graphify),
            trava_conexoes, imprimir, *(por_agente(dados) for dados in (ids, prompts, efforts, canais, equipes, aceitas)),
        )

    def executar_fila(fila):
        anterior_falhou = None
        envios, conexoes = [], []
        for chave in fila:
            agente, ident = chave[0], ids[chave] or "-"
            if anterior_falhou is not None:
                imprimir(f"== {agente} ({ident}): NÃO ENVIADO (anterior {anterior_falhou} falhou)")
                continue
            if chave not in prompts:
                anterior_falhou = ident
                continue
            falhou, enviados, criadas, concluidos = executar([chave])
            envios.extend(enviados)
            conexoes.extend(criadas)
            if falhou or (len(fila) > 1 and agente not in concluidos):
                anterior_falhou = ident
        return anterior_falhou is not None, envios, conexoes, set()

    filas_ativas = sorted(
        (fila for fila in filas.values() if any(chave in prompts for chave in fila)),
        key=lambda fila: recurso_terminal(fila[0][0]),
    )
    if any(len(fila) > 1 for fila in filas_ativas):
        print(f"Filas por terminal: --espera de até {args.espera} min por etapa.", flush=True)

    iniciar = threading.Event()
    cancelar = threading.Event()
    prazo = time.monotonic() + ESPERA_LOCK_TERMINAL

    def executar_protegido(fila, adquirido):
        terminal = fila[0][0]
        recurso = recurso_terminal(terminal)
        try:
            try:
                lock = adquirir_lock(
                    raiz, recurso, dono=maestro, rodada=alertas.rodada,
                    timeout=max(0, prazo - time.monotonic()),
                )
            except LockOcupado as exc:
                atual = {}
                with suppress(OSError):
                    atual = next((l for l in listar_locks(raiz) if l["recurso"] == recurso), {})
                motivo = f"{exc} Rodada: {atual.get('rodada') or 'desconhecida'}."
                for chave in fila:
                    imprimir(f"== {terminal} ({ids[chave] or '-'}): NÃO ENVIADO, {motivo}")
                adquirido.set_result(None)
                return True, [], [], set()
        except BaseException as exc:
            adquirido.set_exception(exc)
            raise
        with lock:
            adquirido.set_result(None)
            iniciar.wait()
            if not cancelar.is_set():
                return executar_fila(fila)

    # Each worker owns one lock and releases it when its own queue ends.
    # Complete sorted acquisition before the first terminal mutation.
    futuros = []
    with ThreadPoolExecutor(max_workers=max(1, len(filas_ativas))) as executor:
        try:
            for fila in filas_ativas:
                adquirido = Future()
                futuros.append(executor.submit(executar_protegido, fila, adquirido))
                adquirido.result()
        except BaseException:
            cancelar.set()
            raise
        finally:
            iniciar.set()
        resultados = [futuro.result() for futuro in futuros]
    resumir_conexoes_criadas([conexao for _, _, grupo, _ in resultados for conexao in grupo])
    imprimir_equilibrio(retencoes, (envio for _, grupo, _, _ in resultados for envio in grupo),
                        custos=custos_todas, formacao=formacao, familias_formacao=familias_formacao)
    return int(bool(bloqueios or retencoes or any(falhou for falhou, _, _, _ in resultados)))


def executar_lote(args, raiz, alertas, exe, maestro, ferramentas, destino_lider, tem_graphify,
                  trava_conexoes, imprimir, ids, prompts, efforts, canais, equipes, aceitas):
    def evento(tipo, agente, resumo, ref):
        try:
            append_diario(raiz, {
                "tipo": tipo, "por": maestro, "rodada": alertas.rodada,
                "tentativa": alertas.marca_envio, "tarefa": ids[agente], "terminal": agente,
                "resumo": resumo, "ref": ref,
            })
        except (OSError, ValueError, LockOcupado) as exc:
            imprimir(f"aviso: diário MAGI ({tipo}, {ids[agente] or agente}): {exc}", file=sys.stderr)

    pasta = raiz / ".maestri" / "relatorios"
    bloqueios, concluidos = {}, set()
    pasta.mkdir(parents=True, exist_ok=True)
    bloqueios_abertura, banners_anteriores = {}, {}
    log_permissoes = pasta.parent / "permissoes.log"

    def conferir(agente):
        motivo = esperar_pronto(exe, agente)
        if motivo:
            bloqueios_abertura[agente] = motivo
            return
        cli = ferramentas.get(agente)
        pool = aceitas[agente][2] if agente in aceitas else ""
        inferir_codex = cli is None and (pool == "Codex" or pool.casefold().startswith("codex "))
        try:
            texto, atual = (
                garantir_effort(exe, agente, cli, efforts[agente], inferir_codex=True)
                if inferir_codex else garantir_effort(exe, agente, cli, efforts[agente])
            )
        except CaixaClaudeComTexto as exc:
            detalhe = str(exc)
            bloqueios_abertura[agente] = detalhe
            alertas.gravar("ERRO", agente, ids[agente], detalhe)
            return
        if texto is None:
            tela_agy = (sondar_tela(exe, agente) or "") if cli in ("agy", "antigravity") else None
            tarefas = RE_TAREFAS_AGY.search(tela_agy) if tela_agy else None
            if tarefas and not tarefas[1].startswith("0 "):
                detalhe = f"terminal ocupado com {tarefas[1]} em background"
            elif atual == efforts[agente]:
                detalhe = "terminal sem prompt confirmado após fechar o menu de effort"
            else:
                detalhe = f"EFFORT pendente {agente}: atual {atual or 'desconhecido'}, pedido {efforts[agente]}"
                if tela_agy is not None:
                    rodape = _linha_rodape_agy([linha.strip() for linha in tela_agy.splitlines() if linha.strip()])
                    detalhe += f" | rodapé: {rodape or 'não encontrado'}"
            bloqueios_abertura[agente] = detalhe
            alertas.gravar("EFFORT" if detalhe.startswith("EFFORT") else "ERRO", agente, ids[agente], detalhe)
        elif not args.sem_rodape:
            try:
                banners_anteriores[agente] = assinatura_banner(texto, cli)
            except Exception as exc:
                registrar_erro_destravador(log_permissoes, agente, "tela anterior ao envio", exc)
                alertas.gravar("ERRO", agente, ids[agente], f"tela anterior ao envio: {type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=conferir, args=(a,)) for a in prompts]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    bloqueios.update(bloqueios_abertura)
    for agente, motivo in bloqueios_abertura.items():
        imprimir(f"== {agente} ({ids[agente] or '-'}): NÃO ENVIADO, {motivo}")
        prompts.pop(agente)
    with trava_conexoes:
        criadas = []
        for agente, canal in canais.items():
            if agente not in prompts:
                continue
            motivo = conectar_canais(exe, pasta.parent, ids[agente], agente, canal["pares"], criadas)
            if motivo:
                bloqueios[agente] = motivo
                imprimir(f"== {agente} ({ids[agente]}): NÃO ENVIADO, {motivo}")
                alertas.gravar("ERRO", agente, ids[agente], motivo)
                prompts.pop(agente)
        registros_lideres = {}
        criado = datetime.now(timezone.utc).isoformat()
        for agente, equipe in equipes.items():
            if agente not in prompts:
                continue
            motivo = conectar_canais(exe, pasta.parent, ids[agente], agente, equipe["membros"], criadas)
            if motivo:
                bloqueios[agente] = motivo
                imprimir(f"== {agente} ({ids[agente]}): NÃO ENVIADO, {motivo}")
                alertas.gravar("ERRO", agente, ids[agente], motivo)
                prompts.pop(agente)
                continue
            registros_lideres[agente] = {"id": ids[agente], "equipe": equipe["membros"],
                                        "orcamento": equipe["orcamento"], "criado": criado}
        erro_lideres = registrar_lideres(raiz, registros_lideres, dono=maestro, rodada=alertas.rodada)
        if erro_lideres:
            for agente in registros_lideres:
                bloqueios[agente] = erro_lideres
                imprimir(f"== {agente} ({ids[agente]}): NÃO ENVIADO, {erro_lideres}")
                alertas.gravar("ERRO", agente, ids[agente], erro_lideres)
                prompts.pop(agente, None)
            registros_lideres.clear()
    if not prompts:
        return True, [], criadas, concluidos
    relatorios = {}
    if not args.sem_rodape:
        for agente in prompts:
            arquivo = pasta / f"{ids[agente]}.md"
            anterior = data_relatorio(arquivo)
            relatorios[agente] = arquivo, anterior
            if anterior is not None:
                imprimir(f"aviso: {arquivo.name} already exists and the producer will overwrite it. Use a new ID for each round")
    arquivo_despacho = raiz / args.arquivo
    ref_despacho = (arquivo_despacho.relative_to(raiz).as_posix()
                    if arquivo_despacho.is_relative_to(raiz) else arquivo_despacho.as_posix())
    if args.arquivo == "-":
        ref_despacho = "-"
    for agente in prompts:
        evento("despacho", agente, f"{ids[agente] or '-'}->{agente}", ref_despacho)
    inicio = time.time()
    alertas.marcar_envios(prompts, ids)
    canais_por_agente = {a: canal["pares"] for a, canal in canais.items()}
    autorizar_sub = autorizador_sub(raiz, registros_lideres, destino_lider, alertas)
    terminou = threading.Event()
    vigia = None
    if relatorios:
        vigia = threading.Thread(target=vigiar_envio, args=(exe, relatorios, inicio, ferramentas, maestro,
                                                           canais_por_agente, alertas, terminou),
                                 kwargs={"autorizar_sub": autorizar_sub})
        vigia.start()
    try:
        resultados = enviar_tudo(exe, prompts, args.timeout * 60, ids=ids, relatorios=relatorios, desde=inicio)
    finally:
        terminou.set()
        if vigia:
            vigia.join()

    # Despacho que caiu durante a abertura do agente fica parado na caixa de entrada:
    # um Enter envia o texto que já está lá; depois espera o arquivo de relatório.
    posteriores = alertas.envios_posteriores()
    parados = [a for a, (out, err) in resultados.items()
               if err is None and a not in posteriores and not relatorio_recebido(relatorios.get(a), inicio)
               and menciona_id(out, ids[a]) and texto_nao_enviado(out)]
    enter_falhou = set()
    for a in parados:
        imprimir(f"aviso: the dispatch for {a} stayed unsent in the input box. Sent Enter and awaiting the report")
        p = subprocess.run([exe, "ask", a, "--raw", "\\r"], capture_output=True, stdin=subprocess.DEVNULL)
        if p.returncode != 0:
            enter_falhou.add(a)
            alertas.gravar("ERRO", a, ids[a] or "-", f"envio de Enter: exit {p.returncode}")

    envios = {a: aceitas[a] for a, (_, erro) in resultados.items()
              if erro is None and a not in enter_falhou}
    registrar_envios(pasta.parent, inicio, envios, canais=canais)

    # Quem ainda não gravou relatório pode estar trabalhando em silêncio ou parado num pedido
    # de permissão: uma espera só, com prazo global de --espera, cobre todos os pendentes.
    # Com --sem-rodape nenhum relatório foi pedido, então não há o que esperar nem cobrar.
    sem_relatorio = set()
    substituidos = {}
    pendentes = {}
    for agente, relatorio in relatorios.items():
        _, err = resultados.get(agente, (None, "sem retorno"))
        if err in (None, CONFIRMACAO_PERDIDA) and not relatorio_recebido(relatorio, inicio):
            pendentes[agente] = relatorio
    if pendentes:
        imprimir(f"aguardando {', '.join(sorted(pendentes))}: até {args.espera} min nesta etapa,"
              " relatório a cada 10 s, tela a cada 30 s", flush=True)
        sem_relatorio = esperar_terminar(exe, pendentes, inicio, args.espera, prompts=prompts,
                                         ferramentas=ferramentas, log=log_permissoes,
                                         banners_anteriores=banners_anteriores, maestro=maestro,
                                         canais=canais_por_agente, alertas=alertas, autorizar_sub=autorizar_sub,
                                         substituidos=substituidos)
        if sem_relatorio:
            imprimir(f"aviso: no report after {args.espera} min: {', '.join(sorted(sem_relatorio))}", flush=True)

    confirmados_por_relatorio = {a: aceitas[a] for a, relatorio in relatorios.items()
                                 if a not in envios and a not in substituidos and relatorio_recebido(relatorio, inicio)}
    registrar_envios(pasta.parent, inicio, confirmados_por_relatorio, canais=canais)
    envios.update(confirmados_por_relatorio)
    falhou = bool(bloqueios)
    imprimir(f"Maestro: {maestro} | relatórios em {pasta} | {round(time.time() - inicio)} s")
    for agente in prompts:
        out, err = resultados.get(agente, (None, "sem retorno"))
        ident = ids[agente] or "-"
        arq = pasta / f"{ident}.md"
        if canal := canais.get(agente):
            try:
                total = contar_perguntas(raiz, ident)
            except (OSError, UnicodeError) as exc:
                imprimir(f"== {agente} ({ident}): CANAL contagem indisponível ({exc})")
                falhou = True
            else:
                estourou = total > canal["max"]
                aviso = " | CANAL estourou teto" if estourou else ""
                imprimir(f"== {agente} ({ident}): CANAL {total}/{canal['max']} perguntas{aviso}")
                falhou = falhou or estourou
        recebido = relatorio_recebido(relatorios.get(agente), inicio)
        ref = recebido.relative_to(raiz).as_posix() if recebido else ref_despacho
        if err and err != CONFIRMACAO_PERDIDA:
            evento("retorno", agente, "erro de envio", ref)
            imprimir(f"== {agente} ({ident}): ERRO {err}")
            alertas.gravar("ERRO", agente, ident, err)
            falhou = True
            continue
        if agente in substituidos:
            evento("retorno", agente, "substituído", ref)
            imprimir(f"== {agente} ({ident}): substituído por {substituidos[agente]}")
            alertas.contar("substituído")
            continue
        if recebido:
            conteudo = recebido.read_text(encoding="utf-8-sig", errors="replace")
            achado = RE_STATUS.search(conteudo[:3000])
            status = achado.group(1).lower() if achado else "sem STATUS no arquivo"
            evento("retorno", agente, status, ref)
            alertas.contar(status)
            injetado = tem_graphify.get(agente, False) if isinstance(tem_graphify, dict) else tem_graphify
            extra = resumo_veredito(conteudo) + aviso_graphify(conteudo, injetado)
            nome = str(arq) if recebido == arq else f"{recebido.name} (retomada)"
            imprimir(f"== {agente} ({ident}): {status}{extra} | relatório: {nome}")
            if achado is not None and status != "bloqueado":
                concluidos.add(agente)
            else:
                falhou = True
            continue
        if err == CONFIRMACAO_PERDIDA:
            evento("retorno", agente, "entrega indeterminada", ref)
            detalhe = "atividade do ID observada" if out else "entrega ainda indeterminada"
            imprimir(f"== {agente} ({ident}): PENDENTE, {err} ({detalhe}). Confira com maestri check \"{agente}\".")
            falhou = True
            continue
        if not args.sem_rodape and ids[agente] and arq.exists():
            imprimir(f"== {agente} ({ident}): o relatório existente é ANTERIOR a este despacho (use um ID novo por rodada)")
        evento("retorno", agente, "sem relatório" if not args.sem_rodape else "terminou sem rodapé", ref)
        # O retorno do --batch pode ser de minutos atrás: para quem passou pela espera, a tela atual.
        try:
            texto_out = (sondar_tela(exe, agente) or "") if agente in sem_relatorio else (out or "")
            achado = janela_pedido(texto_out)
            pendente = bool(achado or pedido_permissao(texto_out, ferramentas.get(agente)))
        except Exception as exc:
            registrar_erro_destravador(log_permissoes, agente, "permissão", exc)
            alertas.gravar("ERRO", agente, ident, f"permissão: {type(exc).__name__}: {exc}")
            imprimir(f"== {agente} ({ident}): PENDENTE, confira com maestri check \"{agente}\"")
            falhou = falhou or not args.sem_rodape
            continue
        if pendente:
            mensagem = f"== {agente} ({ident}): PENDENTE, pedido de permissão na tela (maestri check \"{agente}\")"
            if achado:
                mensagem += "\n" + "\n".join("   " + l[:200] for l in achado[0])
            imprimir(mensagem)
        else:
            cauda = [l for l in texto_out.splitlines() if l.strip() and not RE_MOLDURA.search(l.strip())][-args.linhas:]
            imprimir(f"== {agente} ({ident}): terminou sem relatório; últimas linhas:",
                     "\n".join("   " + l[:200] for l in cauda), sep="\n")
        falhou = falhou or not args.sem_rodape
    return falhou, list(envios.values()), criadas, concluidos


if __name__ == "__main__":
    sys.exit(main())
