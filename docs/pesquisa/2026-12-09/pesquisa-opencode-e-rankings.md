# Modelos grátis do OpenCode e leaderboards cross-provider

Acesso: **2026-12-09**. Pesquisa só com fontes públicas (nenhum código do projeto foi lido).
Escopo: (a) os 13 modelos gratuitos do catálogo OpenCode pedidos no despacho; (b) os leaderboards
cross-provider correntes. Onde não há fonte confiável: `n/d`. Toda conta feita por mim está marcada
`[estimativa]`.

## 0. Método e avisos

- Metadados dos modelos (id, modelo-base, contexto, pesos abertos, data): endpoint público
  `https://opencode.ai/zen/v1/models` (HTTP 200 em 2026-12-09) e páginas de docs do Console
  (`/docs/console/models`, `/docs/zen`). O catálogo grátis **roda**: a própria OpenCode diz que cada
  oferta é "free for a limited time" e não publica data de fim.
- Política de dados: seção **Privacy** da página do Console (exceções explícitas) + bullets
  "Free models". O padrão da OpenCode é zero-retention e sem treino; as exceções estão listadas
  modelo a modelo.
- Benchmarks: valores lidos em 2026-12-09 no agregador LLMBenchmark.ai (que cita a fonte primária e a
  data de leitura) e, quando possível, na fonte primária (Artificial Analysis, Terminal-Bench, ARC Prize).
  O LLMBenchmark guarda **o melhor run publicado por modelo**, então runs de esforço diferente podem
  conviver na mesma coluna; por isso todo valor traz a fonte.
- LMArena: o acesso direto a `lmarena.ai` responde 301 para `arena.ai` e o `arena.ai` devolveu
  **403** ao nosso fetcher. Os valores de LMArena abaixo são os que o LLMBenchmark leu do board
  original (dataset Hugging Face da LMArena) em 2026-12-09. Board publicado em 2026-11-22 (texto) e
  2026-12-04 (WebDev).

---

## 1. Os 13 modelos gratuitos do OpenCode

### 1.1 Ficha técnica, contexto e política de dados

| Modelo (id OpenCode) | Modelo-base / fornecedor | Contexto (entrada → saída) | Pesos | Política de dados (treino/retenção) |
|---|---|---|---|---|
| `opencode/deepseek-v4.1-flash-free` | `deepseek/deepseek-v4.1-flash-1017` — DeepSeek | 200.000 → 32.000 (free); o pago tem 1.000.000 → 384.000 | abertos | Zero-retention; **não** usa dados para treino |
| `opencode/hy4-flash-free` | `tencent/hy4-flash` — Tencent | 1.048.576 (entrada 983.040) → 65.536 | abertos | Zero-retention; **não** treina com seus dados |
| `opencode/mimo-v2.6-flash-free` | `xiaomi/mimo-v2.6-flash` — Xiaomi | 200.000 → 32.000 | abertos | Padrão zero-retention/sem treino; docs dizem que a equipe "coleta feedback" no período grátis |
| `opencode/muse-ember-1.1-free` | `meta/muse-ember-1.1` — Meta | 1.048.576 → 270.000 | fechados | **Não** treina com os dados; retenção de 30 dias; só em certas regiões, com limite diário próprio |
| `opencode/nemotron-3.5-lightning-free` | `nvidia/nemotron-3.5-lightning` (30B-A3B) — NVIDIA | 262.144 → 262.144 | abertos | Endpoint trial da NVIDIA: uso logado para segurança e para melhorar produtos NVIDIA; não vinculado à identidade. "Não envie dados pessoais ou confidenciais" |
| `opencode/nemotron-3.5-super-vl-free` | `nvidia/nemotron-3.5-super-vl-120b-a12b` — NVIDIA | 1.048.576 → 131.072 | abertos | Idem acima (trial NVIDIA, logs para melhoria, sem dados pessoais/confidenciais) |
| `opencode/subq-savant-1.4-free` | `subquadratic/subq-savant-1.4` — Subquadratic | 4.194.304 → 4.194.304 | fechados | **Não** treina; requisições retidas e podem ser revisadas para detectar abuso; limite diário próprio |
| `opencode/flint-40b-free` | `recursive/flint` (Flint 40B, MoE ~2,5B ativos) — Recursive SI | 262.144 → 65.536 | abertos | Dados coletados **podem** ser usados para melhorar o modelo; retenção de 30 dias |
| `opencode/big-pickle` | stealth — base não divulgada | 200.000 (entrada 160.000) → 32.000 | fechados | Durante o período grátis, dados coletados **podem** ser usados para melhorar o modelo |
| `opencode/iceman-free` | stealth — base não divulgada | 262.144 → 131.072 | fechados | Dados retidos e **usados para melhorar** o modelo |
| `opencode/tidepool-alpha-free` | stealth — base não divulgada | `n/d` (não aparece no endpoint de modelos nem no dataset público) | fechados | Dados retidos e **usados para melhorar** o modelo |
| `opencode/tinsel-alpha-free` | stealth — base não divulgada | 1.048.576 (leitura secundária; não está no endpoint de modelos) | fechados | Não consta na lista de exceções → padrão zero-retention/sem treino; só em certas regiões |
| `opencode/seaglass-alpha-free` | stealth — base não divulgada | 1.048.576 → 131.072 | fechados | Dados retidos e **usados para melhorar** o modelo |

Fontes: `https://opencode.ai/zen/v1/models`; `https://opencode.ai/docs/console/models`;
`https://opencode.ai/docs/zen/`; `https://llmbenchmark.ai/data/dataset.json` (contexto do Tinsel;
acesso 2026-12-09).

Observações:
- O free tier só funciona **dentro do OpenCode**; outros clientes recebem
  `403 FreeTierError` (relato do agregador awesome-free-ai-coding, verificado em 2026-12-07).
- Preço de lista do equivalente pago (para comparar, US$/1M entrada/saída): DeepSeek V4.1 Flash
  0,12/0,48 (com 60% off); Hy4 flash 0,07/0,281; MiMo-V2.6-Flash 0,14/0,28; Muse Ember 1.0
  0,10/0,50; Nemotron 3.5 Lightning 0,05/0,16; Nemotron 3.5 Super VL 0,15/0,50
  (`/docs/console/models`, acesso 2026-12-09).
- Flint e SubQ Savant **não** aparecem no dataset do LLMBenchmark nem no board da Artificial Analysis;
  ficam sem nota independente.

### 1.2 Benchmarks dos modelos gratuitos

`II` = Artificial Analysis Intelligence Index v5.0.2 (0–100). `FC` = FrontierCode-AA 2.0 (%).
`TB-AA` = Terminal-Bench 4.1 na execução da Artificial Analysis (%). `TB-of` = Terminal-Bench oficial
4.0/4.1 (%). `Arena` = LMArena Text (Elo). `WebDev` = LMArena WebDev (Elo). `ARC2` = ARC-AGI-2 (%).
Todos lidos em 2026-12-09; `proxy` = nota do modelo-base imediatamente anterior, não da variante exata.

| Modelo grátis | II | FC | TB-AA | TB-of | Arena | WebDev | ARC2 | Fonte |
|---|---|---|---|---|---|---|---|---|
| deepseek-v4.1-flash-free | 32 | 28,2 | 33,8 | 40,0 | `n/d` | 1659 | 78,1 | AA/LLMB (2026-12-09); TB oficial 4.0 |
| hy4-flash-free | 24 | 20,0 | 17,2 | 15,2 (Vals TB4) | `n/d` | `n/d` | `n/d` | AA/LLMB (2026-12-09) |
| mimo-v2.6-flash-free | 27 | 21,6 | 22,7 | 16,1 | 1450 | 1636 | `n/d` | AA/LLMB (2026-12-09) |
| muse-ember-1.1-free | 36 (proxy 1.0) | 27,0 (proxy 1.0) | 40,9 (proxy 1.0) | 39,4 (Vals, proxy) | `n/d` | 1583 (proxy 1.0) | `n/d` | AA/LLMB (2026-12-09) |
| nemotron-3.5-lightning-free | 6 | 0,0 | 0,5 | `n/d` | `n/d` | `n/d` | `n/d` | AA (2026-12-09) |
| nemotron-3.5-super-vl-free | 14 | 6,1 | 0,0 | 0,0 (Vals TB4) | `n/d` | `n/d` | `n/d` | AA/LLMB (2026-12-09) |
| subq-savant-1.4-free | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | sem nota pública |
| flint-40b-free | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | sem nota pública |
| big-pickle | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | stealth, sem nota pública |
| iceman-free | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | stealth, sem nota pública |
| tidepool-alpha-free | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | stealth, sem nota pública |
| tinsel-alpha-free | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | stealth, sem nota pública |
| seaglass-alpha-free | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | `n/d` | stealth, sem nota pública |

Notas de leitura:
- `deepseek-v4.1-flash-free`: ARC2 78,1% é o melhor dos quatro runs registrados no dataset (78,1 /
  73,6 / 68,6 / 2,1); o valor baixo é um run isolado, não a nota de referência. LiveBench coding 80,4;
  Vals Vibe Code 74,6.
- `muse-ember-1.1-free`: a 1.1 saiu em 2026-12-08 e ainda não tem nota própria; as células marcadas
  `proxy` são do Muse Ember 1.0.
- `nemotron-3.5-lightning-free`: II 6 e TB 0,5% mostram que o modelo é de latência, não de raciocínio —
  não é um bom default para agente.
- `nemotron-3.5-super-vl-free`: II 14; LiveBench coding 54,1, mas Terminal-Bench 0% — visão/longo
  contexto não se traduz em uso de terminal.
- Nenhum dos stealth (Big Pickle, Iceman, Tidepool, Tinsel, Seaglass) tem página de modelo na
  Artificial Analysis; não há como dar nota independente hoje.

---

## 2. Artificial Analysis — Intelligence, Coding, Agentic e preço por ponto

### 2.1 AA Intelligence Index v5.0.2 (top 20)

Fonte: `https://artificialanalysis.ai/evaluations/artificial-analysis-intelligence-index`
(leitura via `https://llmbenchmark.ai/data/dataset.json`, 2026-12-09; AA publica 172 configurações,
30 no gráfico principal). Preço = US$ por 1M tokens de **saída** no padrão do provedor.
`$/ponto` = preço de saída ÷ índice — **cálculo meu, `[estimativa]`**.

| # | Modelo | II | Saída US$/1M | $/ponto `[estimativa]` |
|---|---|---|---|---|
| 1 | Claude Fable 5.2 (Anthropic) | 65 | 40,00 | 0,62 |
| 2 | Gemini 4 Neon (Google) | 62 | 15,00 | 0,24 |
| 3 | GPT-6.2 Astra (OpenAI) | 62 | 40,00 | 0,65 |
| 4 | Gemini 4 Carbon (Google) | 60 | 20,00 | 0,33 |
| 5 | Claude Opus 5.5 (Anthropic) | 59 | 20,00 | 0,34 |
| 6 | GPT-6.2 Sol (OpenAI) | 57 | 10,00 | 0,18 |
| 7 | GPT-6 Astra (OpenAI) | 57 | 50,00 | 0,88 |
| 8 | GPT-6.1 Sol (OpenAI) | 55 | 10,00 | 0,18 |
| 9 | Claude Sonnet 5.5 (Anthropic) | 55 | 10,00 | 0,18 |
| 10 | Gemini 4 Hydrogen (Google) | 54 | 7,50 | 0,14 |
| 11 | GPT-6.1 Terra (OpenAI) | 51 | 5,00 | 0,10 |
| 12 | Gemini 4 Argon (Google) | 51 | 20,00 | 0,39 |
| 13 | Claude Fable 5.1 (Anthropic) | 50 | 50,00 | 1,00 |
| 14 | MiniMax M4 (MiniMax) | 47 | `n/d` | `n/d` |
| 15 | Kimi K3.1 Pro (Moonshot) | 47 | 10,00 | 0,21 |
| 16 | Muse Wonder (Meta) | 44 | 20,00 | 0,45 |
| 17 | GPT-6 Sol (OpenAI) | 44 | 10,00 | 0,23 |
| 18 | Claude Opus 5 (Anthropic) | 44 | 25,00 | 0,57 |
| 19 | Qwen4 Max (Qwen) | 43 | 4,275 | 0,10 |
| 20 | GLM 5.4 (Z.ai) | 42 | 4,40 | 0,10 |

Melhor economia do topo: **Gemini 4 Hydrogen** (0,14 $/ponto), **GPT-6.1 Terra** (0,10) e
**Qwen4 Max** (0,10). O topo absoluto (Fable 5.2) custa ~6x mais por ponto que o 10º colocado.

### 2.2 AA Coding — não existe mais como índice próprio; reconstrução

A partir da v5 a Artificial Analysis **não publica um "Coding Index" de modelo separado**; o bloco de
coding do Intelligence Index é a média de FrontierCode-AA 2.0 + Terminal-Bench 4.1, com peso 60:40
(15:10 dos 25 pontos da categoria). O LLMs Ranked reconstrói esse número com os mesmos pesos
(`https://llmsranked.com/benchmarks/coding-score/`, checado 2026-12-05). Tabela abaixo = essa
reconstrução `[secundária]`, a partir dos valores de FC e TB-AA lidos no dataset em 2026-12-09.

| # | Modelo | FC 2.0 % | TB 4.1 (AA) % | Coding 60:40 | Saída US$/1M | $/ponto `[estimativa]` |
|---|---|---|---|---|---|---|
| 1 | Claude Fable 5.2 | 48,8 | 59,6 | 53,1 | 40,00 | 0,75 |
| 2 | GPT-6.2 Astra | 45,4 | 64,1 | 52,9 | 40,00 | 0,76 |
| 3 | Gemini 4 Neon | 44,4 | 63,6 | 52,1 | 15,00 | 0,29 |
| 4 | Claude Opus 5.5 | 46,9 | 59,6 | 52,0 | 20,00 | 0,38 |
| 5 | GPT-6.2 Sol | 44,4 | 60,1 | 50,7 | 10,00 | 0,20 |
| 6 | Claude Sonnet 5.5 | 41,9 | 63,6 | 50,6 | 10,00 | 0,20 |
| 7 | Gemini 4 Carbon | 40,6 | 65,2 | 50,4 | 20,00 | 0,40 |
| 8 | GPT-6 Astra | 42,4 | 59,6 | 49,3 | 50,00 | 1,01 |
| 9 | GPT-6.1 Terra | 42,1 | 55,6 | 47,5 | 5,00 | 0,11 |
| 10 | GPT-6.1 Sol | 40,6 | 56,1 | 46,8 | 10,00 | 0,21 |
| 11 | Gemini 4 Hydrogen | 39,0 | 53,5 | 44,8 | 7,50 | 0,17 |
| 12 | Claude Fable 5.1 | 35,5 | 55,1 | 43,3 | 50,00 | 1,15 |
| 13 | Kimi K3.1 Pro | — | 67,2 | 42,1* | 10,00 | 0,24 |
| 14 | GPT-6 Sol | 35,6 | 43,9 | 38,9 | 10,00 | 0,26 |
| 15 | Claude Opus 5 | 31,2 | 49,0 | 38,3 | 25,00 | 0,65 |

\* Kimi K3.1 Pro não tinha FC no dataset no momento da leitura; a linha usa só TB (por isso não é
comparável às demais). Melhor custo-benefício de coding no topo: **GPT-6.1 Terra (0,11 $/ponto)**.

### 2.3 AA Coding Agent Index v2.1 (top 10, modelo + harness)

Índice de **agente+modelo** (não de modelo puro): média igual de FrontierCode-AA 2.0,
Terminal-Bench 4.1 e SWE-Atlas-QnA-AA, 0–100. Fonte:
`https://zoda.zone/benchmarks/aa-coding-agent-index/` (snapshot 2026-12-02) e
`https://artificialanalysis.ai/agents/coding-agents`; custo por tarefa em
`https://onlysota.ai/leaderboards/artificial-analysis-coding-agents` (leitura 2026-12-08).

| # | Configuração (modelo · harness · esforço) | Índice | Custo/tarefa US$ |
|---|---|---|---|
| 1 | Gemini 4 Neon · Antigravity CLI · xhigh | 58,6 | 6,86 |
| 2 | Claude Fable 5.2 · Claude Code · xhigh | 58,5 | 15,47 |
| 3 | Claude Fable 5.2 · Claude Code · high | 58,2 | 7,51 |
| 4 | Claude Opus 5.5 · Claude Code · max | 58,2 | 12,61 |
| 5 | Claude Sonnet 5.5 · Claude Code · max | 56,3 | 11,40 |
| 6 | Claude Fable 5.2 · Claude Code · max | 55,7 | 44,22 |
| 7 | Gemini 4 Carbon · Antigravity CLI · high | 55,5 | 9,75 |
| 8 | Muse Wonder Full · Muse Code · max | 54,5 | `n/d` |
| 9 | GPT-6.2 Astra · Codex · max | 53,5 | 3,20 |
| 10 | GPT-6.2 Astra · Codex · xhigh | 53,1 | `n/d` |

Leitura: **Gemini 4 Neon** lidera por pouco e custa metade de Fable 5.2/high; **GPT-6.2 Astra/Codex**
é o mais barato do top 10 (US$ 3,20/tarefa), ~1,8x mais barato que Neon e ~4x que Fable 5.2/high.

### 2.4 AA Agentic Index — descontinuado

A Artificial Analysis **parou de publicar o Agentic Index** nos dados correntes (relato explícito do
AgentBreaking: "AA stopped publishing that number in its data", `https://agentbreaking.com/benchmarks/agentic_index`).
O último espelho público conhecido (`https://benchlm.ai/benchmarks/aaagenticindex`, atualizado
2026-12-08, 69 modelos, "carried from an upstream page") traz:

| # | Modelo | AA Agentic (última publicação espelhada) |
|---|---|---|
| 1 | Claude Fable 5.1 | 58,0% |
| 2 | Claude Opus 5 | 56,2% |
| 3 | Muse Spark 1.3 | 55,7% |
| 4 | GLM-5.3 | 53,4% |
| 5 | Grok 4.6 | 53,4% |
| 6 | GPT-6 Astra | 51,5% |
| 7 | Claude Fable 5 | 51,0% |
| 8 | Kimi K3 | 50,6% |
| 9 | GPT-5.6 Sol | 50,5% |
| 10 | Qwen3.8 Max Preview | 49,6% |

`[secundária]` — valores carregados de página anterior, sem run documentado. **Para decisão atual, o
proxy mais honesto de trabalho agêntico é o Coding Agent Index (2.3) + AA-Briefcase; o Agentic Index
isolado deve ser tratado como `n/d`.**

---

## 3. LMArena — texto e WebDev (top 25)

Fonte primária: `https://lmarena.ai/leaderboard/text` e `https://lmarena.ai/leaderboard/webdev`
(board de 2026-11-22 e 2026-12-04). Acesso direto bloqueado (301→arena.ai, 403); valores lidos via
`https://llmbenchmark.ai/benchmarks/lmarena-text` e `.../lmarena-webdev` em 2026-12-09.
"±" é o intervalo de confiança publicado.

### 3.1 LMArena Text (geral)

| # | Modelo | Elo | ± |
|---|---|---|---|
| 1 | Gemini 4 Carbon (Google) | 1539 | 9,6 |
| 2 | Gemini 4 Argon (Google) | 1528 | 5,0 |
| 3 | Gemini 4 Neon (Google) | 1523 | 8,4 |
| 4 | Claude Opus 5.5 (Anthropic) | 1514 | 5,6 |
| 5 | Claude Fable 5.1 (Anthropic) | 1512 | 5,3 |
| 6 | Claude Opus 5 (Anthropic) | 1506 | 4,7 |
| 7 | Muse Wonder (Meta) | 1504 | 5,7 |
| 8 | Gemini 4 Hydrogen (Google) | 1502 | 8,9 |
| 9 | Claude Opus 4.6 (Anthropic) | 1502 | 3,2 |
| 10 | Gemini 3.8 Flash (Google) | 1501 | 4,0 |
| 11 | Muse Spark 1.3 (Meta) | 1493 | 4,8 |
| 12 | MiMo-V2.6-Pro (Xiaomi) | 1493 | 9,4 |
| 13 | Claude Fable 5 (Anthropic) | 1492 | 4,2 |
| 14 | Claude Opus 4.7 (Anthropic) | 1490 | 3,8 |
| 15 | Gemini 3.7 Flash (Google) | 1489 | 4,7 |
| 16 | Qwen3.8 Max 0902 (Qwen) | 1485 | 4,4 |
| 17 | Muse Spark 1.2 (Meta) | 1484 | 5,4 |
| 18 | Gemini 3.5 Flash (Google) | 1483 | 3,9 |
| 19 | Gemini 3.1 Pro Preview (Google) | 1480 | 2,9 |
| 20 | Gemini 3.6 Flash (Google) | 1479 | 4,4 |
| 21 | Muse Spark 1.1 (Meta) | 1479 | 4,2 |
| 22 | Claude Fable 5.2 (Anthropic) | 1477 | 8,4 |
| 23 | Kimi K3 (Moonshot) | 1475 | 4,1 |
| 24 | GLM 5.3 (Z.ai) | 1475 | 4,5 |
| 25 | GLM 5.3 Flash (Z.ai) | 1472 | 4,3 |

Curiosidade útil: **Claude Fable 5.2 é #22 em texto (1477)**, muito abaixo do seu #1 no AA
Intelligence — arena de chat mede preferência, não capacidade de tarefa.

### 3.2 LMArena WebDev

| # | Modelo | Elo | ± |
|---|---|---|---|
| 1 | Claude Fable 5.2 (Anthropic) | 1817 | 13,4 |
| 2 | Claude Opus 5.5 (Anthropic) | 1817 | 10,0 |
| 3 | Claude Sonnet 5.5 (Anthropic) | 1772 | 8,6 |
| 4 | GPT-6.2 Astra (OpenAI) | 1769 | 11,8 |
| 5 | GPT-6 Astra (OpenAI) | 1764 | 7,7 |
| 6 | Gemini 4 Neon (Google) | 1759 | 10,8 |
| 7 | Gemini 4 Carbon (Google) | 1758 | 10,8 |
| 8 | GPT-6.2 Sol (OpenAI) | 1753 | 11,7 |
| 9 | GPT-6.1 Sol (OpenAI) | 1747 | 8,6 |
| 10 | Qwen4 Max (Qwen) | 1744 | 14,1 |
| 11 | Claude Fable 5.1 (Anthropic) | 1741 | 7,3 |
| 12 | Gemini 4 Hydrogen (Google) | 1700 | 10,9 |
| 13 | Claude Opus 5 (Anthropic) | 1692 | 6,1 |
| 14 | GPT-6.1 Terra (OpenAI) | 1690 | 8,7 |
| 15 | GLM 5.4 (Z.ai) | 1688 | 11,7 |
| 16 | Gemini 4 Argon (Google) | 1682 | 8,2 |
| 17 | Kimi K3.1 Pro (Moonshot) | 1680 | 8,3 |
| 18 | GPT-6 Sol (OpenAI) | 1674 | 7,4 |
| 19 | Qwen3.8 Max 0902 (Qwen) | 1671 | 12,1 |
| 20 | Kimi K3 (Moonshot) | 1660 | 5,5 |
| 21 | DeepSeek V4.1 Flash 1017 (DeepSeek) | 1659 | 5,9 |
| 22 | Hy4 (Tencent) | 1655 | 9,2 |
| 23 | Muse Spark 1.3 (Meta) | 1651 | 6,4 |
| 24 | Muse Wonder (Meta) | 1644 | 7,9 |
| 25 | Grok 4.7 (xAI) | 1640 | 7,2 |

Aqui a ordem é quase o inverso da arena de texto: Anthropic domina webdev (1º, 2º e 3º), e o
DeepSeek V4.1 Flash aparece em 21º — bom para um modelo aberto e barato.

---

## 4. SWE-bench — Verified e Pro (top 20)

Fonte: `https://www.swebench.com/` (board oficial) lido via
`https://llmbenchmark.ai/benchmarks/swe-bench-verified` e `.../swe-bench-pro`, 2026-12-09.
"Verified" é o split de 500 tarefas; "Pro V2" é o conjunto mais difícil e recente.

### 4.1 SWE-bench Verified

| # | Modelo | % resolvido |
|---|---|---|
| 1 | Claude Opus 4.5 | 79,2 |
| 2 | Claude Sonnet 4 | 76,8 |
| 3 | Gemini 3 Flash Preview | 75,8 |
| 4 | MiniMax M2.5 | 75,8 |
| 5 | Claude Opus 4.6 | 75,6 |
| 6 | Claude Sonnet 4.5 | 74,8 |
| 7 | GPT-5 | 74,4 |
| 8 | GPT-5.2 | 72,8 |
| 9 | GPT-5.2-Codex | 72,8 |
| 10 | GLM 5 | 72,8 |
| 11 | Kimi K2 0711 | 71,2 |
| 12 | Kimi K2.5 | 70,8 |
| 13 | DeepSeek V3.2 | 70,0 |
| 14 | Qwen3 Coder 480B A35B | 69,6 |
| 15 | GLM 4.6 | 68,2 |
| 16 | Claude Haiku 4.5 | 66,6 |
| 17 | Claude 3.7 Sonnet | 66,4 |
| 18 | GPT-5.1 | 66,0 |
| 19 | GPT-5.1-Codex | 66,0 |
| 20 | o4 Mini | 64,6 |

Aviso: o board está claramente defasado frente ao resto (o topo é Opus 4.5, não 5.5; nenhum Gemini 4
ou GPT-6). Para decisão de 2026-12, SWE-bench Verified serve como piso histórico, não como ranking atual.

### 4.2 SWE-bench Pro V2

| # | Modelo | % resolvido |
|---|---|---|
| 1 | Claude Opus 5 | 99,4 |
| 2 | Gemini 4 Argon | 99,2 |
| 3 | Claude Fable 5.1 | 99,1 |
| 4 | Kimi K3 | 97,7 |
| 5 | Inkling 2 Small | 97,7 |
| 6 | GPT-6 Astra | 96,9 |
| 7 | MiniMax M3.1 Flash | 96,6 |
| 8 | GPT-6.1 Sol | 96,1 |
| 9 | Claude Sonnet 5.5 | 95,8 |
| 10 | GLM 5.3 | 95,6 |
| 11 | GPT-5.6 Sol | 95,5 |
| 12 | Muse Spark Open | 95,0 |
| 13 | Gemini 3.8 Flash | 94,9 |
| 14 | Claude Sonnet 5 | 93,2 |
| 15 | GPT-5.6 Terra | 92,4 |
| 16 | Inkling | 89,9 |
| 17 | Claude Haiku 5.5 | 87,2 |
| 18 | DaisyRose 27B | 94,7* |

\* O board lista DaisyRose 27B em 18º com 94,7%, mas sem maker identificado — provável linha fora de
ordem ou run não verificado; manter com desconfiança. O board tem só 18 linhas; "top 20" = todos os
disponíveis. Scores de 99% indicam que o Pro V2 pode estar saturando para o frontier.

---

## 5. Terminal-Bench 4.1 (top 20, board oficial)

Fonte: `https://www.tbench.ai/leaderboard` (página "TERMINAL-BENCH 4.1", HTTP 200 após redirect 308),
lida em 2026-12-09. A coluna "data" é a data de submissão do run. "Agente" importa: o mesmo modelo
muda de nota conforme o harness.

| # | Modelo | Agente | % | Data |
|---|---|---|---|---|
| 1 | Copilot Fusion | GitHub Copilot | 71,2 | 2026-11-17 |
| 2 | Opus 5.5 | Claude Code | 65,8 | 2026-09-22 |
| 3 | Fable 5.2 | Claude Code | 65,8 | 2026-11-09 |
| 4 | Gemini 4 Carbon | Antigravity CLI | 64,5 | 2026-10-28 |
| 5 | Sonnet 5.5 | Claude Code | 63,9 | 2026-09-28 |
| 6 | GPT-6.2 Astra | Codex | 62,1 | 2026-11-17 |
| 7 | GPT-6.2 Sol | Codex | 61,5 | 2026-11-17 |
| 8 | Gemini 4 Neon | Antigravity CLI | 61,2 | 2026-11-18 |
| 9 | GPT-6.1 Sol | Codex | 60,9 | 2026-09-29 |
| 10 | GPT-6 Astra | Codex | 60,3 | 2026-09-03 |
| 11 | Kimi K3.1 Pro | Claude Code | 59,7 | 2026-10-24 |
| 12 | Fable 5.1 | Claude Code | 57,6 | 2026-09-01 |
| 13 | Gemini 4 Hydrogen | Antigravity CLI | 56,4 | 2026-11-12 |
| 14 | Gemini 4 Argon | Antigravity CLI | 55,5 | 2026-09-30 |
| 15 | Opus 5 | Claude Code | 53,3 | 2026-07-24 |
| 16 | GPT-6.1 Terra | Codex | 53,3 | 2026-10-26 |
| 17 | GPT-6 Sol | Codex | 50,3 | 2026-09-22 |
| 18 | Muse Wonder | Muse Code | 47,0 | 2026-10-12 |
| 19 | Qwen4 Max | mini-swe-agent | 45,2 | 2026-11-16 |
| 20 | Fable 5 | Claude Code | 44,8 | 2026-06-09 |

Dois avisos: (1) "Copilot Fusion" é um roteador multi-modelo do GitHub, não um modelo — não deve
entrar em comparação modelo-a-modelo; (2) a Artificial Analysis roda os mesmos modelos em harness
próprio e chega a valores diferentes (ex.: Kimi K3.1 Pro 68% no Kimi Code CLI vs 59,7% oficial;
Grok 4.7 24,2% na AA vs 38,8% oficial — ver `https://frontierlog.ai/stories/terminal-bench-4-1-two-boards`).

---

## 6. ARC-AGI-2 (top 10)

Fonte: ARC Prize Foundation, board oficial `https://arcprize.org/leaderboard`, atualizado em
2026-12-01, lido via `https://llmlearner.com/rankings/arc-agi-2` em 2026-12-09. Split semi-privado;
melhor score por modelo entre orçamentos de computação. O board do Epoch AI
(`https://llmbenchmark.ai/benchmarks/epoch-arc-agi-2`) traz os mesmos valores, com #3/#4 empatados
em ordem trocada.

| # | Modelo | % |
|---|---|---|
| 1 | GPT-6.2 Astra | 95,8 |
| 2 | GPT-6 Astra | 95,0 |
| 3 | GPT-6.1 Sol | 94,2 |
| 4 | Gemini 4 Carbon | 94,2 |
| 5 | Claude Fable 5.2 | 93,8 |
| 6 | Gemini 4 Neon | 93,8 |
| 7 | Claude Opus 5.5 | 93,3 |
| 8 | Gemini 4 Hydrogen | 92,5 |
| 9 | GPT-5.6 Sol | 92,5 |
| 10 | Gemini 4 Argon | 91,3 |

Contexto separado, para não confundir: no **ARC Prize 2026** (competição Kaggle, offline), o melhor
score privado foi 91,25% (Yi-Chia Chen @ Fields Model, com um Qwen3.8-Flash-Next comprimido), seguido
de Tufa Labs 90,00% — resultados de 2026-12-04, `https://arcprize.org/blog/arc-prize-2026-results-analysis`.
São runs de competição, não comparáveis 1:1 com o board de modelos hospedados.

---

## 7. Lacunas (gaps) e o que não deu para confirmar

1. **Tidepool Alpha Free**: contexto e modelo-base `n/d` — não está no endpoint `/zen/v1/models`
   (só na tabela de preços), não está no dataset público, e `/zen/v1/models/tidepool-alpha-free`
   devolve 404. Sem benchmark.
2. **Tinsel Alpha Free**: também ausente do endpoint; contexto 1.048.576 vem de leitura secundária
   (dataset LLMBenchmark, `stealth/tinsel-alpha`), não da OpenCode. Sem benchmark.
3. **Big Pickle, Iceman, Seaglass**: stealth; base, parâmetros e benchmarks `n/d`. Big Pickle tem
   metadados no endpoint (200k ctx, knowledge 2025-01, release 2025-10-17), mas nenhuma nota pública.
4. **Flint 40B Free** e **SubQ Savant 1.4 Free**: sem nota em AA, LLMBenchmark, LMArena, SWE-bench ou
   Terminal-Bench na data de acesso. O Flint tem pesos abertos e README no Hugging Face; o SubQ é
   fechado. Não há benchmark independente para citar.
5. **AA Coding Index**: não existe mais como índice de modelo na v5; a tabela 2.2 é reconstrução
   `[secundária]` com pesos 60:40. A AA não publica "Coding Index" para modelos em 2026-12-09.
6. **AA Agentic Index**: descontinuado; só espelhos de terceiros, sem run documentado. Tratar como
   `n/d` e usar Coding Agent Index + AA-Briefcase como proxy.
7. **LMArena**: acesso direto 403/301; todos os valores vêm da leitura do LLMBenchmark sobre o board
   original. Board de texto publicado em 2026-11-22 — pode estar até ~2 semanas atrasado.
8. **SWE-bench Verified**: board visivelmente defasado (líder Opus 4.5, sem GPT-6/Gemini 4).
   SWE-bench Pro V2 tem só 18 linhas e um caso suspeito (DaisyRose 27B).
9. **Muse Ember 1.1**: notas são proxy da 1.0 (lançada em 2026-11-09); a 1.1 saiu em 2026-12-08,
   um dia antes da leitura.
10. **Preço por ponto**: só há preço de saída padrão para a maioria; modelos sem preço de lista
    (MiniMax M4) ficaram `n/d`. Cálculo é meu, não da AA.

## 8. Fontes (URLs)

- OpenCode: https://opencode.ai/zen/v1/models · https://opencode.ai/docs/console/models ·
  https://opencode.ai/docs/zen/ · https://opencode.ai/legal/terms-of-service
- Free tier verificado por terceiros (2026-12-07):
  https://mvalentsev.github.io/awesome-free-ai-coding/providers/opencode/ ·
  https://llmpriceindex.smelterlabs.ai/free-access/opencode-zen-free/ (2026-12-06)
- Artificial Analysis Intelligence Index:
  https://artificialanalysis.ai/evaluations/artificial-analysis-intelligence-index
- Artificial Analysis Coding Agent Index: https://artificialanalysis.ai/agents/coding-agents ·
  https://zoda.zone/benchmarks/aa-coding-agent-index/ ·
  https://onlysota.ai/leaderboards/artificial-analysis-coding-agents
- Reconstrução do coding de modelo: https://llmsranked.com/benchmarks/coding-score/
- AA Agentic (espelho): https://benchlm.ai/benchmarks/aaagenticindex ·
  https://agentbreaking.com/benchmarks/agentic_index
- LMArena: https://lmarena.ai/leaderboard/text · https://lmarena.ai/leaderboard/webdev ·
  leitura: https://llmbenchmark.ai/benchmarks/lmarena-text · .../lmarena-webdev
- SWE-bench: https://www.swebench.com/ · leitura:
  https://llmbenchmark.ai/benchmarks/swe-bench-verified · .../swe-bench-pro
- Terminal-Bench: https://www.tbench.ai/leaderboard ·
  https://frontierlog.ai/stories/terminal-bench-4-1-two-boards
- ARC-AGI-2: https://arcprize.org/leaderboard ·
  https://llmlearner.com/rankings/arc-agi-2 ·
  https://llmbenchmark.ai/benchmarks/epoch-arc-agi-2 ·
  https://arcprize.org/blog/arc-prize-2026-results-analysis
- Dataset agregado (leitura 2026-12-09): https://llmbenchmark.ai/data/dataset.json
