# Modelos Anthropic no Claude Code e no Antigravity

Acesso às fontes em **2026-12-09**. Os aliases e os IDs do Antigravity são os do despacho. O catálogo público confirma os modelos oferecidos, e o acesso efetivo depende da conta. Os preços e limites de tokens são da Claude API padrão em USD por milhão de tokens. Para Opus e Sonnet, os resultados descrevem o modelo e a configuração indicados por cada fonte. Tarifa por token, teto efetivo e resultados específicos do Antigravity são **n/d**. [Catálogo Anthropic](https://platform.claude.com/docs/en/models/overview) · [Modelos no Antigravity](https://antigravity.google/docs/overview/)

## Claude Fable 5.2

| Especificação | Valor |
| --- | --- |
| IDs | Claude Code `fable` · Claude API `claude-fable-5-2` |
| Lançamento | 2026-11-09 · [Anthropic](https://www.anthropic.com/claude-fable-and-mythos-5-2) |
| Entrada / saída, USD por 1M | 8 / 40 · [Preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Cache: leitura / gravação 5 min / gravação 1 h, USD por 1M | 0,20 / 10 / 16 · [Preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Contexto / saída máxima | 1M / 128 mil tokens · [Catálogo](https://platform.claude.com/docs/en/models/overview) |
| Reasoning | `low`, `medium`, `high`, `xhigh`, `max` na API. Padrão high · thinking adaptativo sempre ligado. [Effort](https://platform.claude.com/docs/en/build-with-claude/effort) |
| Modalidades | Entrada de texto e imagem, saída de texto · [Catálogo](https://platform.claude.com/docs/en/models/overview) |
| Ferramentas / computer use | Tool use e ferramenta de computer use na Messages API. A execução depende do aplicativo hospedeiro. [Computer use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) |

| Benchmark | Valor | Data do resultado, publicação ou consulta | Fonte |
| --- | --- | --- | --- |
| SWE-bench Pro | 93,0% | 2026-11-09 | [Anthropic, system card](https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf#page=208) |
| Terminal-Bench 4.0 | 67,6% | 2026-11-09 | [Anthropic](https://malob.github.io/ai-system-cards/anthropic/claude-fable-5-2/#85-terminal-bench-40) |
| Aider Polyglot / LiveCodeBench | n/d | n/d | — |
| GPQA Diamond | 93,88% (max); 96,02% (max com fallback) | 2026-11-06 | [Epoch AI](https://epoch.ai/benchmarks/gpqa-diamond?tab=leaderboard&view=graph) · [Registro da execução](https://darc.dev/models/anthropic--claude-fable-5.2) |
| Humanity’s Last Exam, com ferramentas | 74,2% | 2026-11-09 | [Anthropic](https://www.anthropic.com/claude-fable-and-mythos-5-2) |
| ARC-AGI-1 / ARC-AGI-2 | 98,5% / 93,8% | 2026-11-09 | [ARC Prize](https://arcprize.org/results/anthropic-claude-fable-5-2) |
| MMMU / MMMU-Pro | n/d | n/d | — |
| OSWorld 2.1 | 89,3% (offline parcial) | 2026-11-09 | [Anthropic](https://www.anthropic.com/claude-fable-and-mythos-5-2) |
| τ-bench airline | n/d | n/d | — |
| Contexto longo, ProgramBench (166 tarefas) | 85,6% | 2026-11-09 | [Anthropic, system card](https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf#page=216) |
| Artificial Analysis Intelligence Index v5.0.2 | 65 (max) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-fable-5-2) |
| LMArena Text Elo | 1.477,22 (max) | 2026-11-22 | [Dataset Arena, overall](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/text/latest) |
| LMArena WebDev Elo | 1.817 (xhigh) | 2026-12-08 | [Dataset Arena, overall](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/webdev/latest?p=0) |
| Velocidade de saída | 111 tokens/s (max) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-fable-5-2) |
| Latência até o primeiro token de resposta | 228,65 s (max, inclui thinking) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-fable-5-2) |

- Bom para tarefas técnicas abertas e longas. Obteve 93,0% no SWE-bench Pro. [Fonte](https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf#page=208)
- A US$ 8/40, tem o maior preço base por token entre os quatro. [Fonte](https://platform.claude.com/docs/en/about-claude/pricing)
- No ProgramBench, obteve 85,6%, abaixo dos 91,2% de Opus 5.5. [Fonte](https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf#page=216)

## Claude Opus 5.5

| Especificação | Valor |
| --- | --- |
| IDs | Claude Code `opus` · Claude API `claude-opus-5-5` · Antigravity `claude-opus-5-5` |
| Lançamento | 2026-09-22 · [Anthropic](https://www.anthropic.com/claude-opus-5-5) |
| Entrada / saída, USD por 1M | 4 / 20 · [Preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Cache: leitura / gravação 5 min / gravação 1 h, USD por 1M | 0,20 / 5 / 8 · [Preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Contexto / saída máxima | 1M / 128 mil tokens · [Catálogo](https://platform.claude.com/docs/en/models/overview) |
| Reasoning | `low`, `medium`, `high`, `xhigh`, `max` na API. Padrão medium · thinking adaptativo sempre ligado. Antigravity: Thinking; níveis e padrão exatos do CLI n/d. [Effort](https://platform.claude.com/docs/en/build-with-claude/effort) |
| Modalidades | Entrada de texto e imagem, saída de texto · [Catálogo](https://platform.claude.com/docs/en/models/overview) |
| Ferramentas / computer use | Tool use e ferramenta de computer use na Messages API. A execução depende do aplicativo hospedeiro. [Computer use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) |

| Benchmark | Valor | Data do resultado, publicação ou consulta | Fonte |
| --- | --- | --- | --- |
| SWE-bench Pro | 89,9% | 2026-09-22 | [Anthropic, system card](https://assets.claude.com/fc1b44717c85dc068bc6ba5024219938094694bd.pdf#page=174) |
| Terminal-Bench 4.0 | 66,4% (xhigh) | 2026-09-22 | [Anthropic](https://www.anthropic.com/claude-opus-5-5) |
| Aider Polyglot / LiveCodeBench | n/d | n/d | — |
| GPQA Diamond | 90,4% | 2026-10-17 | [OpenRouter](https://openrouter.ai/blog/insights/claude-opus-vs-sonnet-vs-haiku/) |
| Humanity’s Last Exam, com ferramentas | 67,7% | 2026-09-22 | [Anthropic](https://www.anthropic.com/claude-opus-5-5) |
| ARC-AGI-1 / ARC-AGI-2 | 98,5% / 93,3% | 2026-09-22 | [ARC Prize](https://arcprize.org/results/anthropic-claude-opus-5-5) |
| MMMU / MMMU-Pro | n/d | n/d | — |
| OSWorld 2.1 | 81,8% (parcial) | 2026-09-22 | [Anthropic](https://www.anthropic.com/claude-opus-5-5) |
| τ-bench airline | 75,5% | 2026-10-17 | [OpenRouter](https://openrouter.ai/blog/insights/claude-opus-vs-sonnet-vs-haiku/) |
| Contexto longo, ProgramBench (166 tarefas) | 91,2% | 2026-09-22 | [Anthropic, system card](https://assets.claude.com/fc1b44717c85dc068bc6ba5024219938094694bd.pdf#page=183) |
| Artificial Analysis Intelligence Index v5.0.2 | 59 (max) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-opus-5-5) |
| LMArena Text Elo | 1.514,12 (high) | 2026-11-22 | [Dataset Arena, overall](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/text/latest) |
| LMArena WebDev Elo | 1.817 (max) | 2026-12-08 | [Dataset Arena, overall](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/webdev/latest?p=0) |
| Velocidade de saída | 118 tokens/s (max) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-opus-5-5) |
| Latência até o primeiro token de resposta | 319,39 s (max, inclui thinking) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-opus-5-5) |

- Melhor resultado do grupo em ProgramBench, com 91,2%. [Fonte](https://assets.claude.com/fc1b44717c85dc068bc6ba5024219938094694bd.pdf#page=183)
- No teste do OpenRouter, obteve 90,4% no GPQA Diamond e 75,5% no τ-bench airline. [Fonte](https://openrouter.ai/blog/insights/claude-opus-vs-sonnet-vs-haiku/)
- A configuração max apresentou 319,39 s até o primeiro token de resposta na Artificial Analysis. [Fonte](https://artificialanalysis.ai/models/claude-opus-5-5)

## Claude Sonnet 5.5

| Especificação | Valor |
| --- | --- |
| IDs | Claude Code `sonnet` · Claude API `claude-sonnet-5-5` · Antigravity `claude-sonnet-5-5` |
| Lançamento | 2026-09-28 · [Anthropic](https://www.anthropic.com/claude-sonnet-5-5) |
| Entrada / saída, USD por 1M | 2 / 10 · [Preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Cache: leitura / gravação 5 min / gravação 1 h, USD por 1M | 0,10 / 2,50 / 4 · [Preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Contexto / saída máxima | 1M / 128 mil tokens · [Catálogo](https://platform.claude.com/docs/en/models/overview) |
| Reasoning | `low`, `medium`, `high`, `xhigh`, `max` na API. Padrão high na API · medium nos apps Claude e Claude Code no lançamento · thinking adaptativo. Antigravity: Thinking; níveis e padrão exatos do CLI n/d. [Effort](https://platform.claude.com/docs/en/build-with-claude/effort) |
| Modalidades | Entrada de texto e imagem, saída de texto · [Catálogo](https://platform.claude.com/docs/en/models/overview) |
| Ferramentas / computer use | Tool use e ferramenta de computer use na Messages API. A execução depende do aplicativo hospedeiro. [Computer use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) |

| Benchmark | Valor | Data do resultado, publicação ou consulta | Fonte |
| --- | --- | --- | --- |
| SWE-bench Pro | 81,3% | 2026-09-28 | [Anthropic, system card](https://assets.claude.com/870c8f525702625d2c62fc6dd04c857e3250bec1.pdf) |
| Terminal-Bench 4.0 | 70,6% | 2026-09-28 | [Anthropic](https://www.anthropic.com/claude-sonnet-5-5) |
| Aider Polyglot / LiveCodeBench | n/d | n/d | — |
| GPQA Diamond | 92,4% | 2026-10-17 | [OpenRouter](https://openrouter.ai/blog/insights/claude-opus-vs-sonnet-vs-haiku/) |
| Humanity’s Last Exam, com ferramentas | 64,5% | 2026-09-28 | [Anthropic](https://www.anthropic.com/claude-sonnet-5-5) |
| ARC-AGI-1 / ARC-AGI-2 | 96,5% / 83,9% | 2026-09-28 | [ARC Prize](https://arcprize.org/results/anthropic-claude-sonnet-5-5) |
| MMMU / MMMU-Pro | n/d | n/d | — |
| OSWorld 2.1 | 83,9% (offline) | 2026-10-07 | [Anthropic](https://www.anthropic.com/claude-haiku-5-5) |
| τ-bench airline | 78,7% | 2026-10-17 | [OpenRouter](https://openrouter.ai/blog/insights/claude-opus-vs-sonnet-vs-haiku/) |
| Contexto longo, ProgramBench (166 tarefas) | 79,7% | 2026-10-07 | [Anthropic, system card](https://assets.claude.com/e1080d6bf5ae2018ea3c2f414064be03232f5be5.pdf#page=117) |
| Artificial Analysis Intelligence Index v5.0.2 | 55 (max) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-sonnet-5-5) |
| LMArena Text Elo | 1.469,36 (xhigh) | 2026-11-22 | [Dataset Arena, overall](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/text/latest) |
| LMArena WebDev Elo | 1.772 (xhigh) | 2026-12-08 | [Dataset Arena, overall](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/webdev/latest?p=0) |
| Velocidade de saída | 141 tokens/s (max) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-sonnet-5-5) |
| Latência até o primeiro token de resposta | 251,53 s (max, inclui thinking) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-sonnet-5-5) |

- US$ 2/10 por milhão de tokens e 70,6% no Terminal-Bench 4.0 publicado pela Anthropic. [Fonte](https://www.anthropic.com/claude-sonnet-5-5)
- Liderou os três Claude 5.5 no GPQA Diamond e no τ-bench airline do OpenRouter. [Fonte](https://openrouter.ai/blog/insights/claude-opus-vs-sonnet-vs-haiku/)
- Nos testes da Anthropic, ficou abaixo de Opus em SWE-bench Pro e ProgramBench. [Fonte](https://assets.claude.com/e1080d6bf5ae2018ea3c2f414064be03232f5be5.pdf#page=117)

## Claude Haiku 5.5

| Especificação | Valor |
| --- | --- |
| IDs | Claude Code `haiku` · Claude API `claude-haiku-5-5` |
| Lançamento | 2026-10-07 · [Anthropic](https://www.anthropic.com/claude-haiku-5-5) |
| Entrada / saída, USD por 1M | 0,10 / 0,50 até 100 mil tokens no prompt. Acima disso, 0,50 / 2,50 · [Preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Cache: leitura / gravação 5 min / gravação 1 h, USD por 1M | 0,01 / 0,125 / 0,20 até 100 mil. Acima disso, 0,05 / 0,625 / 1 · [Preços](https://platform.claude.com/docs/en/about-claude/pricing) |
| Contexto / saída máxima | 1M / 128 mil tokens · [Catálogo](https://platform.claude.com/docs/en/models/overview) |
| Reasoning | `low`, `medium`, `high`, `xhigh`, `max` na API. Padrão medium · thinking adaptativo. [Effort](https://platform.claude.com/docs/en/build-with-claude/effort) |
| Modalidades | Entrada de texto e imagem, saída de texto · [Catálogo](https://platform.claude.com/docs/en/models/overview) |
| Ferramentas / computer use | Tool use e ferramenta de computer use na Messages API. A execução depende do aplicativo hospedeiro. [Computer use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool) |

| Benchmark | Valor | Data do resultado, publicação ou consulta | Fonte |
| --- | --- | --- | --- |
| SWE-bench Pro | 64,8% | 2026-10-07 | [Anthropic, system card](https://assets.claude.com/e1080d6bf5ae2018ea3c2f414064be03232f5be5.pdf#page=111) |
| Terminal-Bench 4.0 | 39,2% | 2026-10-07 | [Anthropic](https://www.anthropic.com/claude-haiku-5-5) |
| Aider Polyglot / LiveCodeBench | n/d | n/d | — |
| GPQA Diamond | 86,6% | 2026-10-17 | [OpenRouter](https://openrouter.ai/blog/insights/claude-opus-vs-sonnet-vs-haiku/) |
| Humanity’s Last Exam, com ferramentas | 57,4% | 2026-10-07 | [Anthropic](https://www.anthropic.com/claude-haiku-5-5) |
| ARC-AGI-1 / ARC-AGI-2 | 89,0% / 61,3% | 2026-10-07 | [ARC Prize](https://arcprize.org/results/anthropic-claude-haiku-5-5) |
| MMMU / MMMU-Pro | n/d | n/d | — |
| OSWorld 2.1 | 72,4% (offline) | 2026-10-07 | [Anthropic](https://www.anthropic.com/claude-haiku-5-5) |
| τ-bench airline | 76,0% | 2026-10-17 | [OpenRouter](https://openrouter.ai/blog/insights/claude-opus-vs-sonnet-vs-haiku/) |
| Contexto longo, ProgramBench (166 tarefas) | 82,0% | 2026-10-07 | [Anthropic, system card](https://assets.claude.com/e1080d6bf5ae2018ea3c2f414064be03232f5be5.pdf#page=117) |
| Artificial Analysis Intelligence Index v5.0.2 | 37 (max) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-haiku-5-5) |
| LMArena Text Elo | 1.397,83 (high) | 2026-11-22 | [Dataset Arena, overall](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/text/latest) |
| LMArena WebDev Elo | 1.593,19 (high) | 2026-12-08 | [Dataset Arena, overall](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/viewer/webdev/latest?p=0) |
| Velocidade de saída | 257 tokens/s (max) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-haiku-5-5) |
| Latência até o primeiro token de resposta | 177,08 s (max, inclui thinking) | 2026-12-09 (consulta) | [Artificial Analysis](https://artificialanalysis.ai/models/claude-haiku-5-5) |

- Maior vazão de saída dos quatro na Artificial Analysis, com 257 tokens/s em max. [Fonte](https://artificialanalysis.ai/models/claude-haiku-5-5)
- Faixa de entrada de US$ 0,10 por milhão favorece extração, classificação e triagem com prompts até 100 mil tokens. [Fonte](https://platform.claude.com/docs/en/models/haiku-5-5/overview)
- Obteve 39,2% no Terminal-Bench 4.0, o menor resultado publicado entre os quatro. [Fonte](https://www.anthropic.com/claude-haiku-5-5)

## Limites das assinaturas

O despacho não identifica o plano ativo de cada conta. Quantidades fixas em mensagens ou horas de trabalho por sessão/semana são **n/d** para os planos abaixo. O que a documentação confirma é a janela de renovação, a capacidade relativa onde publicada e as regras para Fable. Claude e Claude Code compartilham a franquia da conta. [Uso no Claude Code](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan)

| Plano | A cada 5 h | Por semana | Fonte |
| --- | --- | --- | --- |
| Claude Pro | Franquia variável; quantidade n/d | Franquia compartilhada; quantidade n/d. Fable via créditos de uso. | [Pro](https://support.claude.com/en/articles/8325606-what-is-the-pro-plan) · [Fable](https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan) |
| Claude Max (5×) | 5× a franquia Pro | 5× a franquia Pro; Fable pode consumir até 50% do total incluído. | [Max](https://support.claude.com/en/articles/11049741-what-is-the-max-plan) · [Fable](https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan) |
| Claude Ultra (antigo Max 20×) | Conta verificada sem teto de 5 h; teto temporário para conta ainda não verificada, quantidade n/d | 10× a franquia Pro; Fable pode consumir até 50% do total incluído. | [Ultra](https://support.claude.com/en/articles/17728952-what-is-the-ultra-plan) · [Fable](https://support.claude.com/en/articles/15424964-claude-fable-models-on-your-plan) |
| Google AI Pro pago (Antigravity) | Renovação em 5 h até atingir o teto semanal; quantidade n/d | Teto superior ao básico; quantidade n/d. Opus e Sonnet no grupo Claude. | [Planos](https://antigravity.google/docs/plans/) · [Medidores](https://antigravity.google/docs/overview/) |
| Google AI Ultra (Antigravity) | Renovação em 5 h; quantidade n/d | Maior franquia semanal publicada em termos relativos; quantidade n/d. Opus e Sonnet no grupo Claude. | [Planos](https://antigravity.google/docs/plans/) · [Medidores](https://antigravity.google/docs/overview/) |

### Leitura dos resultados

- OSWorld usa subconjuntos diferentes nos anúncios. As porcentagens registram as respectivas configurações de avaliação.
- A latência da Artificial Analysis inclui raciocínio antes da resposta visível. A vazão de saída mede outra etapa. As três métricas dessa fonte usam a variante max (fallback padrão para Fable, Opus e Sonnet) e representam a leitura da página na data de consulta.
- `n/d` indica ausência de medição confiável localizada para a configuração pedida. Os Elo registrados correspondem à configuração nominal do leaderboard, e os scores de benchmarks diferentes conservam suas versões originais.
