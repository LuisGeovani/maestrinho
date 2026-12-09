# OpenAI models available in Codex: research

Access date: 2026-12-09. Researcher: Cedro (Claude). `n/d` = no reliable source; `[estimativa]` = estimate.

## Sources
- Official API model pages (HTTP 200, 10 of 12): https://developers.openai.com/api/docs/models/<id>.md (404: gpt-reserve, codex-auto-review)
- Codex pricing/limits: https://learn.chatgpt.com/docs/pricing.md (redirected from developers.openai.com/codex/pricing.md, HTTP 200)
- Codex models: https://learn.chatgpt.com/docs/models.md (HTTP 200)
- Release/benchmarks (secondary): https://www.lindy.ai/blog/gpt-6-2-astra , https://www.requesty.ai/blog/gpt-6-2-sol-astra-pricing-benchmarks , https://azlabs.ai/models/top-10 , https://artificialanalysis.ai/models/gpt-6-sol , https://techcrunch.com/2026/09/22/openai-launches-gpt-6-sol-and-luna/
- Auto-review: https://alignment.openai.com/auto-review , https://community.openai.com/t/what-triggers-codex-auto-review-why-is-its-usage-so-high-and-can-it-be-disabled/1390124

## Common facts (all priced API pages)
Context 1,050,000 (922,000 max input); max output 128,000; in: text+image, out: text (audio/video unsupported); tools: web_search, file_search, image_generation, code_interpreter, hosted_shell, apply_patch, skills, computer_use, mcp, tool_search. Prompts >272K input: 2x input/cache, 1.5x output (full request).

## 1. Model tables (price USD per 1M tokens: input / cached input / output)

### gpt-6.2-sol
| Field | Value |
|---|---|
| Exact id | gpt-6.2-sol |
| Release date | 2026-11-17 (secondary: lindy.ai, requesty.ai; not on the official page) |
| API price in / cached / out | 2 / 0.1 / 10 (cache write 2.5; 5 for 12h) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | Jun 01 2026 |
| Effort levels | not listed; 'none' rejected (inferred low..max [estimativa]) |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Everyday work; Ultrafast 3x std until 2027-02-28, 6x after; batch 50%; fast 2x. Codex default context 500K (up to 1M). |
| Source | https://developers.openai.com/api/docs/models/gpt-6.2-sol.md |

### gpt-6.2-astra
| Field | Value |
|---|---|
| Exact id | gpt-6.2-astra |
| Release date | 2026-11-17 (secondary) |
| API price in / cached / out | 8 / 0.4 / 40 (cache write 10; 20 for 12h) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | May 18 2026 |
| Effort levels | not listed; 'none' rejected |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Most capable; Codex default context 272K (up to 1M). |
| Source | https://developers.openai.com/api/docs/models/gpt-6.2-astra.md |

### gpt-6.1-terra
| Field | Value |
|---|---|
| Exact id | gpt-6.1-terra |
| Release date | n/d |
| API price in / cached / out | 1 / 0.05 / 5 (cache write 1.25) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | Jun 01 2026 |
| Effort levels | none, low, medium(default), high, xhigh, max |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Fast, efficient; visual reasoning and precise computer use; needs Responses API; Codex CLI >= 0.159.0; not in the IDE extension list. |
| Source | https://developers.openai.com/api/docs/models/gpt-6.1-terra.md |

### gpt-reserve
| Field | Value |
|---|---|
| Exact id | gpt-reserve |
| Release date | n/d |
| API price in / cached / out | n/d |
| Context / max output | n/d |
| Knowledge cutoff | n/d |
| Effort levels | n/d |
| Modalities | n/d |
| Tool / computer use | n/d |
| Notes | No page found: API doc URL returns HTTP 404; not on learn.chatgpt.com models or pricing pages; web search found nothing. Possibly an internal or mistyped id. |
| Source | https://developers.openai.com/api/docs/models/gpt-reserve.md |

### gpt-6.1-sol
| Field | Value |
|---|---|
| Exact id | gpt-6.1-sol |
| Release date | n/d (OpenAI page note dated 2026-09-29 points to it as the latest Sol) |
| API price in / cached / out | 2 / 0.1 / 10 (cache write 2.5) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | Apr 30 2026 |
| Effort levels | low, medium(default), high, xhigh, max |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Near-Astra performance at lower cost; Codex/Work default context 500K, no long-context surcharge on subscription. |
| Source | https://developers.openai.com/api/docs/models/gpt-6.1-sol.md |

### gpt-6-astra
| Field | Value |
|---|---|
| Exact id | gpt-6-astra |
| Release date | n/d (launched before Sol/Luna, ~Sep 2026) |
| API price in / cached / out | 10 / 1 / 50 (cache write 12.5) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | Apr 30 2026 |
| Effort levels | low, medium, high, xhigh, max |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Reasoning model for complex coding; batch/flex 50%. |
| Source | https://developers.openai.com/api/docs/models/gpt-6-astra.md |

### gpt-6-sol
| Field | Value |
|---|---|
| Exact id | gpt-6-sol |
| Release date | ~2026-09-22 (TechCrunch URL date, not opened) |
| API price in / cached / out | 2 / 0.2 / 10 (cache write 2.5) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | Apr 20 2026 |
| Effort levels | none, low, medium(default), high, xhigh, max |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Complex coding and agentic flows; superseded by gpt-6.1-sol. |
| Source | https://developers.openai.com/api/docs/models/gpt-6-sol.md |

### gpt-6-luna
| Field | Value |
|---|---|
| Exact id | gpt-6-luna |
| Release date | ~2026-09-22 (same) |
| API price in / cached / out | 0.1 / 0.01 / 0.5 (cache write 0.125) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | May 18 2026 |
| Effort levels | none, low, medium(default), high, xhigh, max |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Most efficient; high volume, summarization, extraction; RPM Build/Launch/Grow 5k/10k/30k. |
| Source | https://developers.openai.com/api/docs/models/gpt-6-luna.md |

### gpt-5.6-sol
| Field | Value |
|---|---|
| Exact id | gpt-5.6-sol |
| Release date | n/d |
| API price in / cached / out | 5 / 0.5 / 30 (cache write 6.25) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | Feb 16 2026 |
| Effort levels | none, low, medium(default), high, xhigh, max |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Alias gpt-5.6. Removed from the picker 2026-12-02; auto-switches to GPT-6.2 Sol from 2026-12-23. |
| Source | https://developers.openai.com/api/docs/models/gpt-5.6-sol.md |

### gpt-5.6-terra
| Field | Value |
|---|---|
| Exact id | gpt-5.6-terra |
| Release date | n/d |
| API price in / cached / out | 2 / 0.2 / 12 (cache write 1.25x input) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | Feb 16 2026 |
| Effort levels | none, low, medium(default), high, xhigh, max |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Auto-switches to GPT-6.1 Terra from 2026-12-23. |
| Source | https://developers.openai.com/api/docs/models/gpt-5.6-terra.md |

### gpt-5.6-luna
| Field | Value |
|---|---|
| Exact id | gpt-5.6-luna |
| Release date | n/d |
| API price in / cached / out | 0.2 / 0.02 / 1.2 (cache write 1.25x input) |
| Context / max output | 1,050,000 / 128,000 |
| Knowledge cutoff | Feb 16 2026 |
| Effort levels | none, low, medium(default), high, xhigh, max |
| Modalities | text+image in, text out |
| Tool / computer use | yes: computer_use plus tools listed above (Codex matrix marks Computer Use 'limited' on Plus/Business) |
| Notes | Cost-sensitive workloads. |
| Source | https://developers.openai.com/api/docs/models/gpt-5.6-luna.md |

### codex-auto-review
| Field | Value |
|---|---|
| Exact id | codex-auto-review |
| Release date | n/d |
| API price in / cached / out | n/d (not a public API model; API doc HTTP 404) |
| Context / max output | n/d |
| Knowledge cutoff | n/d |
| Effort levels | n/d |
| Modalities | n/d |
| Tool / computer use | n/d |
| Notes | Internal model behind Codex Auto-review (approval review by a separate agent). OpenAI 2026-04-30 write-up says GPT-5.4 Thinking low reasoning (may have changed). Approves ~99% of reviewed requests; recall 90.3% on synthetic overeager cases. Community reports high usage (forum thread, unofficial). |
| Source | https://developers.openai.com/api/docs/models/codex-auto-review.md |

## 2. Benchmarks (official pages carry none)

| Metric | Model | Value | Date | Source |
|---|---|---|---|---|
| AA Intelligence Index | gpt-6.2-astra | 62 | 2026-11 | secondary, via search summary of lindy.ai/requesty.ai (not verified on artificialanalysis.ai) |
| AA Intelligence Index | gpt-6.2-sol | 57 (one source disagrees on the trend) | 2026-11 | same |
| AA Intelligence Index v4.3.2 | gpt-6-astra / 6.2-sol / 6.1-sol / 6.1-terra | 56.9 / 55.7 / 52.5 / 30.5 (different index version, not comparable with the rows above) | n/d | https://azlabs.ai/models/top-10 |
| AA Intelligence Index v5 | gpt-6-sol (Max) | 44 | page ~78 days old | https://artificialanalysis.ai/models/gpt-6-sol |
| LMArena text | gpt-6-astra | 1478 | 2026-09-25 | https://azlabs.ai/models/top-10 |
| Terminal-Bench (Vals ranking) | gpt-6.2-astra / sol | rank 5 / 7 | 2026-11 | secondary blogs |
| GDPval v2 | gpt-6.2-astra | +6.2 pts vs GPT-6 Astra, 22% fewer output tokens | 2026-11 | OpenAI figures via secondary blog |
| SWE-bench Verified/Pro, Aider/LiveCodeBench, GPQA, HLE, ARC-AGI 1/2, MMMU, OSWorld, tau-bench, long-context, LMArena webdev, speed/latency | all | n/d | n/d | no reliable source found |

## 3. Plan limits in Codex (Plus and Business/Team)

Plus ($20/mo) and Standard Business ($20/user/mo annual, $25 monthly) have identical estimated ranges of local messages per 5 h (shared with cloud chats); the page says these are estimates, not fixed quotas.

| Model | Messages / 5 h | Credits per 1M (in/cached/out) |
|---|---|---|
| gpt-6.2-astra | 6-50 | 200 / 10 / 1,000 |
| gpt-6.2-sol | 17-180 | 50 / 2.5 / 250 |
| gpt-6-astra | 5-45 | 250 / 25 / 1,250 |
| gpt-6.1-sol | 15-160 | 50 / 2.5 / 250 |
| gpt-6.1-terra | 35-285 | 25 / 1.25 / 125 |
| gpt-6-sol | 15-150 | 50 / 5 / 250 |
| gpt-6-luna | 350-3,000 | 2.5 / 0.25 / 12.5 |

- Weekly: footnote only says 'Weekly limits may also apply'; no numeric weekly figure published. Check https://chatgpt.com/codex/settings/usage or `/status`.
- 5 h window on Plus was restored 2026-08-25 after a weekly-only period (https://9to5mac.com/2026/08/25/openai-restores-5-hour-codex-and-work-limits-for-chatgpt-plus-users/). A forum post says Team got the 5 h limit too (unofficial).
- The official page uses 'Business', not 'Team'; it does not list Team separately. Equivalence Team = Business is assumed [estimativa].
- Pro has no 5 h limit; Ultrafast unavailable on Plus/Business. Fast mode: 2x usage on 6.2 models.

## 4. Strengths / weaknesses (3 lines each)

- gpt-6.2-astra: strongest of the family (AA 62, secondary); price $8/$40 and only 6-50 messages per 5 h on Plus; default Codex context 272K.
- gpt-6.2-sol: best price/capability for daily coding ($2/$10, 17-180 msgs); AA 57 (secondary); 500K default context in Codex.
- gpt-6.1-terra: cheap ($1/$5), 35-285 msgs, strong at visual/computer use; AA 30.5 on v4.3.2 (weak reasoning, secondary); not in the IDE extension list.
- gpt-6.1-sol: 'near-Astra' per OpenAI at Sol price; 15-160 msgs; superseded by 6.2 Sol.
- gpt-6-astra: previous flagship; 5x Sol price and fewer msgs than 6.2 Astra; superseded.
- gpt-6-sol: older Sol; AA 44 (v5, Max); superseded by 6.1/6.2 Sol.
- gpt-6-luna: extremely cheap ($0.1/$0.5) and 350-3,000 msgs; fit for summarization/extraction/focused edits; weak on hard tasks [estimativa].
- gpt-5.6-*: legacy, being replaced on 2026-12-23; higher price than 6.x equivalents for Sol ($5/$30).
- gpt-reserve: n/d. codex-auto-review: internal review model, not selectable; consumes usage quota in Auto-review mode.
