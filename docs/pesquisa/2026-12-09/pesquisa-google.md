# Modelos Google no Antigravity

Consulta em **2026-12-09**. Os preços são da Gemini Developer API paga, tarifa Standard em USD. A saída faturada inclui o raciocínio quando a tabela do Google assim especifica. O contexto da API e a cota de assinatura do Antigravity medem coisas diferentes. **n/d** indica que a pesquisa pública não confirmou o campo. A disponibilidade abaixo descreve as regras públicas por plano. A conta do Maestri não foi consultada. [Tarifas][pricing] · [Planos][plans]

Na virada de novembro para dezembro, Argon e 3.8 Flash saíram do seletor de consumo. A documentação atual lista Neon, Carbon e Hydrogen, além do Orchestrator, e mantém Argon e 3.8 Flash na coluna Enterprise. Neon ocupa o padrão dos novos chats elegíveis. Na **Developer API**, o Google indica Carbon como substituto direto do Argon a partir de **2026-12-15**, com Neon como alternativa para menor latência. A documentação do CLI usa uma listagem de exemplo que pode incluir modelos de outros planos. [Modelos][agy] · [CLI][headless] · [Mudança em dezembro][dec] · [Migração da API][api-argon]

## Especificações e avaliação por modelo

### Gemini 4 Neon

| Campo | Valor |
| --- | --- |
| ID | `gemini-4-neon` (Developer API e família de IDs agy) [API][api-neon] · [CLI][headless] |
| Lançamento | 2026-11-18 [Ciclo de vida][lifecycle] |
| API padrão, USD/1M entrada / saída / entrada em cache | US$ 3,00 / 15,00 / 0,15 (cache implícito) [Tarifas][pricing] |
| Contexto e saída máxima | 512K no Antigravity. API 1.048.576 compartilhados, com 65.536 de saída síncrona ou até 1.048.576 com long decode, dentro do orçamento total. [API][api-neon] · [Antigravity][agy] |
| Esforços | `low`, `medium`, `high`, `xhigh`. Antigravity usa `medium` por padrão. [API][api-neon] · [CLI][headless] |
| Modalidades | Texto, imagem, vídeo, áudio e documentos → texto. [API][api-neon] |
| Ferramentas e uso de computador | Function calling e Computer Use na API. No Antigravity, pode atuar como planejador ou executor. [API][api-neon] · [Antigravity][agy] |
| Disponibilidade | Pro pago ou teste elegível, Ultra e Enterprise. [Antigravity][agy] · [API][api-neon] |

- Maior índice AA entre os modelos Google avaliados neste recorte, com 62 em `xhigh`. [AA][aa]
- No esforço alto, entrega a mesma pontuação AA de Carbon alto com maior taxa de geração no painel consultado. [AA][aa-speed]
- As rotinas longas em `xhigh` têm latência maior, e a taxa de sucesso em SWE-sweep varia entre os ambientes de execução. [AA][aa] · [DeepMind][neon-card]

### Gemini 4 Carbon

| Campo | Valor |
| --- | --- |
| ID | `gemini-4-carbon` (Developer API e família de IDs agy) [API][api-carbon] · [CLI][headless] |
| Lançamento | 2026-11-10 (disponibilidade pública) [Ciclo de vida][lifecycle] |
| API padrão, USD/1M entrada / saída / entrada em cache | US$ 4,00 / 20,00 / 0,20 (cache implícito) [Tarifas][pricing] |
| Contexto e saída máxima | Antigravity n/d. API 1.048.576 compartilhados, com 65.536 de saída síncrona ou até 1.048.576 com long decode, dentro do orçamento total. [API][api-carbon] · [Antigravity][agy] |
| Esforços | `low`, `medium`, `high`. Antigravity usa `medium` por padrão no modelo avulso. [API][api-carbon] · [CLI][headless] |
| Modalidades | Texto, imagem, vídeo, áudio e documentos → texto. [API][api-carbon] |
| Ferramentas e uso de computador | Function calling e Computer Use na API. Planejador no Orchestrator. [API][api-carbon] · [Antigravity][agy] |
| Disponibilidade | Pro pago ou teste elegível, Ultra e Enterprise. [Antigravity][agy] · [API][api-carbon] |

- Obteve 96,2% no GraphWalks entre 256K e 1M e 81,5% no subconjunto offline do OSWorld 2.1. [DeepMind][carbon-card]
- A API mantém o esquema do Argon e é o destino da migração anunciada. [Migração Argon][api-argon]
- Em `high`, combina o maior tempo por tarefa entre os modelos Gemini 4 atuais deste recorte da AA com maior preço unitário que Neon. [AA][aa] · [Tarifas][pricing]

### Gemini 4 Hydrogen

| Campo | Valor |
| --- | --- |
| ID | `gemini-4-hydrogen` (Developer API e família de IDs agy) [API][api-hydrogen] · [CLI][headless] |
| Lançamento | 2026-11-12 [Ciclo de vida][lifecycle] |
| API padrão, USD/1M entrada / saída / entrada em cache | US$ 1,50 / 7,50 / 0,075 (cache implícito). A API também documenta acesso gratuito com limites próprios. [Tarifas][pricing] |
| Contexto e saída máxima | Antigravity n/d. API 1.048.576 compartilhados, com 65.536 de saída síncrona ou até 1.048.576 com long decode, dentro do orçamento total. [API][api-hydrogen] · [Antigravity][agy] |
| Esforços | `low`, `medium`, `high`, `xhigh`. Antigravity usa `medium` por padrão. [API][api-hydrogen] · [CLI][headless] |
| Modalidades | Texto, imagem, vídeo, áudio e documentos → texto. [API][api-hydrogen] |
| Ferramentas e uso de computador | Function calling e Computer Use na API. Executor padrão no Orchestrator. [API][api-hydrogen] · [Antigravity][agy] |
| Disponibilidade | Free, Plus, teste Pro, Pro pago, Ultra e Enterprise. [Antigravity][agy] · [API][api-hydrogen] |

- Em `low`, completou a tarefa média do índice AA em 1,4 min. [AA][aa]
- É o executor padrão do Orchestrator e está em todos os planos de consumo. [Modelos][agy]
- Em `xhigh`, alcança 54 no índice AA, abaixo de Neon `xhigh` (62). [AA][aa]

### Gemini 4 Argon

| Campo | Valor |
| --- | --- |
| ID | `gemini-4-argon` (Developer API e família de IDs agy) [API][api-argon] · [CLI][headless] |
| Lançamento | 2026-10-13 (disponibilidade pública) [Ciclo de vida][lifecycle] |
| API padrão, USD/1M entrada / saída / entrada em cache | US$ 4,00 / 20,00 / 0,20 (cache implícito) [Tarifas][pricing] |
| Contexto e saída máxima | Antigravity n/d. API 1.048.576 compartilhados, com 65.536 de saída síncrona ou até 1.048.576 com long decode, dentro do orçamento total. [API][api-argon] · [Antigravity][agy] |
| Esforços | API `low`, `medium`, `high`. Exemplo atual do agy lista `medium` e `high`. [API][api-argon] · [CLI][headless] |
| Modalidades | Texto, imagem, vídeo, áudio e documentos → texto. [API][api-argon] |
| Ferramentas e uso de computador | Function calling e Computer Use na API. [API][api-argon] · [Antigravity][agy] |
| Disponibilidade | Enterprise no Antigravity. A Developer API ainda documenta o modelo em 2026-12-09 e anuncia o redirecionamento para Carbon em 2026-12-15. [Antigravity][agy] · [API][api-argon] |

- Obteve 99,22 no SWE-bench Pro V2 (Full) com mini-swe-agent e esforço alto. [Scale][scale-pro]
- Obteve 87,0% no MMMU-Pro Vision da OpenRouter em esforço alto. [OpenRouter][openrouter]
- Saiu do seletor de consumo na virada de dezembro e tem migração da Developer API anunciada para Carbon. [Antigravity][agy] · [API][api-argon]

### Gemini 3.8 Flash

| Campo | Valor |
| --- | --- |
| ID | `gemini-3.8-flash` (Developer API e família de IDs agy) [API][api-3.8-flash] · [CLI][headless] |
| Lançamento | 2026-09-02 [Ciclo de vida][lifecycle] |
| API padrão, USD/1M entrada / saída / entrada em cache | US$ 0,75 / 3,75 / 0,075 até 2026-12-31. Armazenamento de cache US$ 0,50 por 1M tokens/h. A partir de 2027-01-01: US$ 1,50 / 7,50 / 0,15 e armazenamento de US$ 1,00 por 1M tokens/h. [Tarifas][pricing] |
| Contexto e saída máxima | Antigravity n/d. A API informa 1.048.576 de entrada e 65.536 de saída. [API][api-3.8-flash] · [Antigravity][agy] |
| Esforços | `low`, `medium`, `high`. [API][api-3.8-flash] · [CLI][headless] |
| Modalidades | Texto, imagem, vídeo, áudio e PDF → texto. [API][api-3.8-flash] |
| Ferramentas e uso de computador | Function calling e Computer Use na API. [API][api-3.8-flash] · [Antigravity][agy] |
| Disponibilidade | Enterprise no Antigravity. API pública ainda documentada. [Antigravity][agy] · [API][api-3.8-flash] |

- Obteve 89,4% no Terminal-Bench 2.1 e 87,8% no LVBench com ferramentas. [DeepMind][flash-card]
- Tem o menor preço padrão por token deste recorte até 2026-12-31. [Tarifas][pricing]
- Obteve 19,1% no Terminal-Bench 4.0 e saiu do seletor de consumo. [DeepMind][flash-card] · [Antigravity][agy]

### Orchestrator (Neon)

| Campo | Valor |
| --- | --- |
| ID | `gemini-pro-orchestrator-neon` [CLI][headless] · [Referência histórica][legacy] |
| Lançamento | 2026-11-18 [Changelog][changelog] |
| API padrão, USD/1M entrada / saída / cache | n/d. Rota do Antigravity sem tarifa pública de API própria. [Antigravity][agy] · [Tarifas][pricing] |
| Contexto e saída máxima | n/d para a rota completa. [Antigravity][agy] |
| Esforços | Neon planeja e revisa. Hydrogen é o executor padrão. Pro pago/Ultra permitem ajustes por etapa. `/effort` não é um controle global da rota. [Antigravity][agy] |
| Modalidades | n/d para a rota completa. [Antigravity][agy] |
| Ferramentas e uso de computador | Busca, edição, build e testes são operações do executor. Computer Use específico da rota n/d. [Antigravity][agy] |
| Disponibilidade | Pro pago ou teste elegível e Ultra. O seletor Enterprise fixa Carbon + Hydrogen. [Antigravity][agy] · [CLI][headless] |

- Divide planejamento e execução sem exigir duas conversas. [Antigravity][agy]
- Permite reservar o raciocínio do Neon ao planejamento e usar Hydrogen para buscas, edições, builds e testes. [Antigravity][agy]
- A escolha do par e dos esforços altera a execução. Faltam métricas públicas do ID como rota completa. [Antigravity][agy]

### Orchestrator (Carbon)

| Campo | Valor |
| --- | --- |
| ID | `gemini-pro-orchestrator` [CLI][headless] · [Referência histórica][legacy] |
| Lançamento | 2026-11-12 (lançamento do Orchestrator com Carbon + Hydrogen) [Lançamento][hydro-blog] · [Changelog][changelog] |
| API padrão, USD/1M entrada / saída / cache | n/d. Rota do Antigravity sem tarifa pública de API própria. [Antigravity][agy] · [Tarifas][pricing] |
| Contexto e saída máxima | n/d para a rota completa. [Antigravity][agy] |
| Esforços | Carbon planeja e Hydrogen executa por padrão nessa rota. Enterprise/ADC fixa `high` nos dois. Pro pago/Ultra permitem ajustes de etapa no seletor. `/effort` não é um controle global da rota. [Antigravity][agy] |
| Modalidades | n/d para a rota completa. [Antigravity][agy] |
| Ferramentas e uso de computador | Busca, edição, build e testes são operações do executor. Computer Use específico da rota n/d. [Antigravity][agy] |
| Disponibilidade | Pro pago ou teste elegível, Ultra e Enterprise/ADC se ambos os modelos estiverem habilitados. [Antigravity][agy] · [CLI][headless] |

- Carbon assume o planejamento e a revisão em trabalhos que exigem raciocínio prolongado. [Antigravity][agy]
- Hydrogen executa as operações rotineiras, como busca, edição e testes. [Lançamento][hydro-blog]
- No Enterprise a dupla e os esforços são fixos. O desempenho da rota completa permanece n/d. [Antigravity][agy]

### Orchestrator (Argon)

| Campo | Valor |
| --- | --- |
| ID | `gemini-pro-orchestrator-argon` [CLI][headless] · [Referência histórica][legacy] |
| Lançamento | n/d. O changelog confirma que a opção Argon existiu. [Changelog][changelog] |
| API padrão, USD/1M entrada / saída / cache | n/d. Rota do Antigravity sem tarifa pública de API própria. [Antigravity][agy] · [Tarifas][pricing] |
| Contexto e saída máxima | n/d para a rota completa. [Antigravity][agy] |
| Esforços | Argon como planejador. Executor e esforços específicos do ID legado n/d nas fontes atuais. `/effort` não é um controle global da rota. [Antigravity][agy] |
| Modalidades | n/d para a rota completa. [Antigravity][agy] |
| Ferramentas e uso de computador | Busca, edição, build e testes são operações do executor. Computer Use específico da rota n/d. [Antigravity][agy] |
| Disponibilidade | Legado. O seletor atual de consumo e o Orchestrator Enterprise não oferecem Argon como planejador. Execução atual do alias exato n/d. [Antigravity][agy] · [CLI][headless] |

- A documentação histórica confirma a opção de planejamento Argon. [Changelog][changelog]
- A evidência do ID literal legado vem de uma referência de terceiros. [Referência histórica][legacy]
- A rota atual com suporte e Carbon como planejador usa `gemini-pro-orchestrator`. As fontes não documentam um redirecionamento automático do alias legado. [Antigravity][agy] · [CLI][headless]

## Benchmarks

Os três IDs Orchestrator têm **n/d em todos os benchmarks desta tabela**, incluindo velocidade e Elo. Os resultados avulsos dos componentes não medem a rota completa. Datas de consulta identificam placares que não expõem a data da execução. As diferenças de versão, ferramentas e ambiente impedem comparações diretas entre todas as linhas. [Antigravity][agy]

| Benchmark | Neon | Carbon | Hydrogen | Argon | 3.8 Flash | Data e fonte |
| --- | --- | --- | --- | --- | --- | --- |
| SWE-bench Verified | n/d | n/d | n/d | n/d | n/d | [SWE-bench][swe] |
| SWE-bench Pro | n/d | n/d | n/d | V2: 99,22 ± 0,45 Full e 92,16 Hard, `high`, mini-swe-agent | n/d | 2026-12-09 (consulta) · [Scale][scale-pro] |
| Terminal-Bench | 65,2% v4.1 ajustado | 65,2% v4.0 | 57,0% v4.1 ajustado | 57,4% v4.0 | 89,4% v2.1 · 19,1% v4.0 · 18,2% v4.1 | 2026-11 Neon/Hydrogen · 2026-10 Carbon/Argon · 2026-09 Flash v2.1/v4.0 · 2026-11 Flash v4.1. [Neon][neon-card] · [Carbon][carbon-card] · [Hydrogen][hydrogen-card] · [Argon][argon-card] · [Flash][flash-card] · [v4.1 Flash][hydro-blog] |
| Aider Polyglot ou LiveCodeBench | n/d | n/d | n/d | n/d | n/d | [Aider][aider] · [LiveCodeBench][lcb] |
| GPQA Diamond | 96,28% `xhigh` (2026-11-19) | 96,53% `high` (2026-11-02) | 96,78% `xhigh` (2026-11-13) | 96,40% `high` (2026-10-13) | 95,39% `high` (2026-09-02) | Início da execução, média do CSV. [Epoch AI][gpqa] · [Arquivo oficial][epoch-data] |
| Humanity’s Last Exam | 65,3% Diamond, `high` | 63,2% Diamond, `high` | 53,2% Diamond, `high` | 53,2% Diamond, `high` | 34,3% Diamond · 54,9% Verified (2026-09) | Diamond consultado em 2026-12-09. [Scale][scale-hle] · [Flash Verified][flash-card]. A DeepMind também reportou Diamond de 71,3% para Neon e 58,8% para Hydrogen em 2026-11. [Neon][neon-card] · [Hydrogen][hydrogen-card] |
| ARC-AGI-1 / ARC-AGI-2 | 98,5% / 93,8% `medium` | 98,5% / 94,2% `medium` | 98,5% / 92,5% `xhigh` | 98,5% / 91,3% `high` | 98,5% / 89,2% `high` | Semi-privado, consultado em 2026-12-09. [Neon][arc-neon] · [Carbon][arc-carbon] · [Hydrogen][arc-hydrogen] · [Argon][arc-argon] · [Flash][arc-flash]. ARC Prize registra tarefas incompletas no Neon. |
| MMMU / MMMU-Pro Vision | n/d / n/d | n/d / n/d | n/d / n/d | n/d / 87,0% `high` | n/d / 81,5% `high` | 2026-12-09 (consulta) · [OpenRouter][openrouter] |
| OSWorld | n/d | 81,5% v2.1, subconjunto offline | 77,6% v2.1, subconjunto offline | 74,7% v2.1, subconjunto offline · 69,2% v2.0, offline e parcial | 59,0% v2.0, parcial com batch tool | 2026-10 Carbon/Argon, 2026-11 Hydrogen, 2026-09 Flash. [Carbon e Argon v2.1][carbon-card] · [Hydrogen][hydrogen-card] · [Argon v2.0][argon-card] · [Flash][flash-card] |
| τ-bench / τ³-bench Banking | n/d / 50,5% `high` | n/d / n/d | n/d / n/d | n/d / 46,4% `high` | n/d / 39,2% `high` | 2026-12-09 (consulta) · [OpenRouter][openrouter] |
| Contexto longo | GraphWalks 95,2% · LVBench 89,0% | GraphWalks 96,2% | n/d | GraphWalks 84,2% · LVBench 91,7% | LVBench 87,8% com ferramentas · 87,1% estático | GraphWalks BFS F1 entre 256K e 1M. 2026-11 Neon, 2026-10 Carbon/Argon, 2026-09 Flash. [Neon][neon-card] · [Carbon][carbon-card] · [Argon][argon-card] · [Flash][flash-card] |
| Artificial Analysis Intelligence Index v5.0.2 | 62 `xhigh` · 60 `high` · 55 `medium` · 44 `low` | 60 `high` · 58 `medium` · 54 `low` | 54 `xhigh` · 51 `high` · 41 `medium` · 27 `low` | 51 `high` · 48 `medium` | 31 `high` · 30 `medium` · 22 `low` | 2026-12-09 (consulta) · [AA][aa-speed] |
| LMArena Text Elo | 1.512 `xhigh` | 1.527 `high` | 1.490 `xhigh` | 1.520 `high` | 1.498 `high` | 2026-12-09 (consulta) · [Text][arena-text] · [Neon][arena-neon] · [Hydrogen][arena-hydrogen-text]. Placares dinâmicos. |
| LMArena WebDev Elo | 1.759 `xhigh` | 1.758 `high` | 1.700 `xhigh` | 1.679 `high` (HTML) | 1.609 `high` (HTML) | 2026-12-09 (consulta) · [WebDev][arena-web] · [Carbon][arena-carbon-web] · [HTML, espelho consultado][arena-html]. O recorte HTML de Argon/Flash tem captura da semana anterior e escala da respectiva tabela. |
| Velocidade / latência / tempo por tarefa | 93 tok/s · 56,58 s · 24,3 min `xhigh`. Em `high`, 102 tok/s · 29,32 s · 14,5 min | 66 tok/s · 70,80 s · 30,0 min `high` | 180 tok/s · 43,29 s · 14,0 min `xhigh`. Em `high`, 171 tok/s · 17,85 s · 8,1 min | 60 tok/s · 45,94 s · 32,2 min `high` AI Studio | 114 tok/s · 17,34 s · 14,2 min `high` AI Studio | 2026-12-09 (consulta) · [AA velocidade][aa-speed] · [AA latência e tempo][aa]. Latência até o primeiro token da resposta. Tempo por tarefa do índice AA, medido em outro painel que a taxa de geração. |
| Outros testes de código publicados | SWE-sweep 39,0% Antigravity CLI / 12,8% mini-SWE | FrontierSWE 2: 61,2% | SWE-sweep 13,5% | DeepSWE v1.1: 77,9% | DeepSWE v1.1: 73,7% | Datas dos cartões e respectivos ambientes acima. [Neon][neon-card] · [Carbon][carbon-card] · [Hydrogen][hydrogen-card] · [Argon][argon-card] · [Flash][flash-card] |

## Limites de assinatura

A documentação do Antigravity apresenta o volume por faixa qualitativa. O consumo depende do trabalho executado pelo agente e os tetos podem variar. O CLI ainda usa a denominação **Claude e GPT** em `/usage`. O seletor atual de consumo oferece Claude Opus 5.5 e Sonnet 5.5 no pool de parceiros, e a remoção de GPT-OSS foi registrada em dezembro. [Planos][plans] · [Comando /usage][usage] · [Modelos][agy] · [Mudança em dezembro][dec]

| Plano | Pool Gemini Models em 5 h | Pool Gemini Models por semana | Pool de parceiros em 5 h | Pool de parceiros por semana |
| --- | --- | --- | --- | --- |
| Free / AI Plus | Sem janela pública de 5 h. | Renovação semanal. Volume n/d. | Indisponível no seletor atual. | Indisponível no seletor atual. |
| Pro em teste padrão ou promocional | n/d. Entitlement menor, condicionado à capacidade. | Volume e cadência n/d para teste padrão. | Indisponível no seletor do teste padrão. | Indisponível no seletor do teste padrão. |
| Pro pago e teste com dispositivo elegível | Janela de 5 h enquanto houver saldo semanal. Volume n/d. | Teto semanal superior ao Free/Plus. Volume n/d. | Volume n/d. A elegibilidade do teste depende do modelo parceiro. | Volume n/d. |
| Ultra | Janela de 5 h. Volume n/d. | Maior teto semanal publicado qualitativamente. Volume n/d. | Volume oficial n/d. | Volume oficial n/d. |
| Gemini Enterprise | n/d. Conferir modalidade de faturamento, credenciais e regras da organização. | n/d. | n/d. Depende da habilitação do administrador. | n/d. |

O Google One divulga multiplicadores de 5× e 20× para uso Gemini em ofertas Ultra. A documentação do Antigravity não publica um teto absoluto por pool nem garante que um multiplicador de marketing se aplique aos modelos parceiros. [Google One][google-one] · [Planos][plans]

Medição externa de 2026-12-01 a 2026-12-05. Valores em dólares **equivalentes a consumo de API na mistura observada**, sem conversão garantida para prompts, tokens fixos ou saldo da conta. [Wokey][wokey]

| Plano e pool | Equivalente em 5 h | Equivalente por semana |
| --- | --- | --- |
| Pro pago · Gemini | [estimativa] Neon US$ 30, Hydrogen US$ 26–29, Carbon US$ 10 | [estimativa] Neon US$ 121, Hydrogen US$ 109, Carbon US$ 40 |
| Ultra 5× · Gemini | n/d | n/d |
| Ultra 20× · Gemini | [estimativa] Neon US$ 600, Carbon US$ 200, Hydrogen n/d no recorte por modelo | [estimativa] Neon US$ 2.190, Carbon US$ 730, Hydrogen n/d no recorte por modelo |
| Ultra 5× · parceiros, Claude Opus 5.5 High | [estimativa] US$ 11,90–12,80 em uma conta, com 95,7% de acerto de cache | [estimativa] US$ 24–26, extrapolado da janela que consumiu 50% da semana |
| Pro e Ultra 20× · parceiros | n/d em USD. A telemetria externa observou duas janelas completas de 5 h por semana no pool de parceiros em Pro/Ultra. | n/d em USD e por modelo. |

## Fontes

[agy]: https://antigravity.google/docs/models/
[plans]: https://antigravity.google/docs/plans/
[usage]: https://antigravity.google/docs/cli/commands/usage/
[headless]: https://antigravity.google/docs/cli/headless/
[changelog]: https://antigravity.google/docs/changelog/
[hydro-blog]: https://antigravity.google/blog/gemini-4-hydrogen-in-google-antigravity/
[pricing]: https://aistudio.google.com/docs/pricing
[legacy]: https://github.com/rimio-ai/rimz/blob/main/docs/externals/agent-adapter/antigravity-reference.md
[lifecycle]: https://docs.cloud.google.com/gemini/platform/models/model-versions
[google-one]: https://one.google.com/intl/en/about/google-ai-plans/?gl=US&hl=en
[dec]: https://9to5google.com/2026/12/01/google-antigravity-argon-flash/
[wokey]: https://wokey.ai/antigravity-limits
[aa]: https://artificialanalysis.ai/providers/google
[aa-speed]: https://artificialanalysis.ai/models/creators/google
[gpqa]: https://epoch.ai/benchmarks/gpqa-diamond
[epoch-data]: https://epoch.ai/data/benchmark_data.zip
[arena-text]: https://arena.ai/leaderboard/chat/text
[arena-neon]: https://arena.ai/leaderboard/chat/text/models/gemini-4-neon-xhigh-m0ck
[arena-hydrogen-text]: https://arena.ai/leaderboard/chat/text/models/gemini-4-hydrogen-xhigh-wwg2
[arena-web]: https://arena.ai/leaderboard/code/webdev
[arena-carbon-web]: https://arena.ai/leaderboard/code/webdev/models/gemini-4-carbon-high-pzpi
[arena-html]: https://arena.coghut.com/leaderboard/code/webdev/html/
[scale-pro]: https://labs.scale.com/leaderboard
[scale-hle]: https://labs.scale.com/leaderboard/hle-diamond
[swe]: https://www.swebench.com/
[aider]: https://aider.chat/docs/leaderboards/
[lcb]: https://livecodebench.github.io/leaderboard.html
[openrouter]: https://openrouter.ai/benchmarks/routers/
[neon-card]: https://deepmind.google/models/model-cards/gemini-4-neon/
[arc-neon]: https://arcprize.org/results/google-gemini-4-neon
[api-neon]: https://aistudio.google.com/docs/models/gemini-4-neon
[carbon-card]: https://deepmind.google/models/model-cards/gemini-4-carbon/
[arc-carbon]: https://arcprize.org/results/google-gemini-4-carbon
[api-carbon]: https://aistudio.google.com/docs/models/gemini-4-carbon
[hydrogen-card]: https://deepmind.google/models/model-cards/gemini-4-hydrogen/
[arc-hydrogen]: https://arcprize.org/results/google-gemini-4-hydrogen
[api-hydrogen]: https://aistudio.google.com/docs/models/gemini-4-hydrogen
[argon-card]: https://deepmind.google/models/model-cards/gemini-4-argon/
[arc-argon]: https://arcprize.org/results/google-gemini-4-argon
[api-argon]: https://aistudio.google.com/docs/models/gemini-4-argon
[flash-card]: https://deepmind.google/models/model-cards/gemini-3-8-flash/
[arc-flash]: https://arcprize.org/results/google-gemini-3-8-flash
[api-3.8-flash]: https://aistudio.google.com/docs/models/gemini-3.8-flash
