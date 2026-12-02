# Model catalog: who is good at what

Updated on **2026-11-18**. Sources and full numbers: `docs/pesquisa/2026-11-18b/` in the skill's repository. `[incerto]` = not confirmed by an official source. API price (US$/MTok input/output) is for comparing a model's "weight" within the same subscription pool; day to day, quota decides (`scripts/cotas.py`).

Names and IDs change fast. Before creating presets, check with `python <skill>/scripts/inventario.py` (it lists what the environment really has). Last section: how to update this catalog.

## Ladders by family

| Family | Tier | Strong at | Avoid |
|---|---|---|---|
| Claude | **Haiku 5.5** | Batedor, binary conversion, opening URLs and verification with shell and raw proof | N2+ logic and tasks another eligible pool covers |
| | **Sonnet 5.5** | careful production, review of another family's work, verification with shell in Claude Code | volume that fits in Hydrogen or Sol |
| | **Opus 5.5** | Conselho (Claude voice), N3 risk and escalation with evaluation | routine, ordinary drafting and use of Claude Pro outside the conditions of `roteamento.md` §4 |
| Gemini | **Gemini 3.8 Flash** | triage and N0 classification of already-converted text | terminal agent, code and source/fact verification |
| | **Hydrogen** | well-specified code and UI in batches, hard logic at `high`, correct and cheap visual QA, broad research, commands with approval | vague scope and a large MCP server in Eager mode (cut by schema size) |
| | **Argon** | long tasks, careful drafting or engineering at `medium`, short diffs | high-risk N3 |
| | **Neon** | heavy tier (weight 30): N3 risk, Conselho, escalation or MCP Lazy; requires `Pesado:` | trivial work, `high` without reason and `xhigh` without real gain |
| GPT | **Luna** | 1 closed step or N0–N1 reading | code with a multi-step test (goes to Sol or Hydrogen), open-ended engineering, drafting and source/fact verification |
| | **Terra** | fast writing, summaries, format conversion and vision | hard code |
| | **Sol** | GPT middle tier: code from a specification, diff review and verification with shell and raw proof | tasks without acceptance criteria and N0–N1 that fit in Luna or Terra |
| | **Astra** | Conselho (GPT voice), N3 risk and escalation with evaluation | routine, large batches and use without a cost evaluation |
| Open | **OpenCode grátis** (e.g. `deepseek-v4.1-flash-free`) | zero-cost Batedor: reading, summaries, tests with verifiable output | long agents and code on a model that trains on the data |
| | **Paid OpenCode** (when contracted) | medium implementation with an available model suited to the profile | assuming equivalence or quota from the provider alone |

The open models are the fourth family for routing. The OpenCode catalog below details the options. The Antigravity "Claude and GPT" pool serves Agy Sonnet and Agy Opus. Hydrogen and Neon use "Gemini Models", Argon has its own weekly cap, and the four GPT models share the Codex meter. Gemini 3.8 Flash has an unknown meter until its link to the provider is confirmed. Use the "Gemini Models" headroom for it only if that link is confirmed.

The relative quality of Argon × Neon and Argon × Sonnet remains unmeasured `[incerto]`. **Cost, quality and quota on the Gemini models:** always evaluate the `model × effort` pair by cost per deliverable (`roteamento.md`). **Hydrogen** (weight 15) delivers well-specified volume (code/UI in batches, Batedor, visual QA, research) and hard logic/debugging at `high` at the lowest cost; **Argon** (weight 15, own weekly cap) is kept for long, careful tasks at `medium` to preserve its separate quota; **Neon** (weight 30, top quality of the Gemini line) is a heavy tier and requires `Pesado:` in the categories of `roteamento.md` §4c (`medium` as base, `high` with a written reason). See the matrix and quota rules in `roteamento.md`.

## Weight of the model × effort pair `[incerto]`

Estimated cost per dispatch: **`model weight × effort × size`** (values `[incerto]` until real measurement in `.maestri/distribuicao.log`). `high` on a light model (e.g. `Luna high` P = 4; `Hydrogen high` M = 180) usually costs less than raising the tier. For the minimum fit with no conflict, `mínimo apto` in `Roteamento:` is enough; `custo ≥ 100` or a real alternative in conflict requires `descartado: <par> porque <motivo>`; `contexto` or `mesmo terminal` without a real root cause (`logica`, `julgamento`, `risco`, `seguranca`, `familia`, `depura`, `integra`, `algoritmo`, `concorr`, `ambig`) is a weak reason (`roteamento.md` §4c).

| Dimension | Weights `[incerto]` |
|---|---|
| **Model** | `OpenCode grátis` `0` · Luna / Haiku / Flash `1` · Terra `10` · Hydrogen `15` · Argon `15` · Sol / Sonnet `20` · Neon `30` · Opus `40` · Astra / Fable `80` |
| **Effort** | `low` `1` · `medium` `2` · `high` `4` · `xhigh` `8` · `max` / `ultra` `16` |
| **Size** (change; reading separate) | `P` `1` (1 file and up to ~50 lines) · `M` `3` (2–3 files or up to ~200 lines) · `G` `9` (implementation: split; indivisible consultation: only with a reason) |

## Claude (Opus and Sonnet: FIRST on Antigravity, "Claude and GPT" pool; ONLY THEN on Claude Code)

Family choice is impartial (decision tree in `SKILL.md`). The **only partial rule** orders only within the Claude family after Claude has been chosen (it does not break ties in step 4): the requested model runs on Antigravity (`Agy Sonnet` / `Agy Opus`, "Claude and GPT" pool, with shell under approval) if it exists there and quota is available. **Haiku** (does not exist on Antigravity) and exclusive resources (`--chrome`) go straight to Claude Code (usable Claude Pro, < 95% and no veto); Sonnet/Opus go to Claude Code only if "Claude and GPT" is vetoed/unavailable and the Pro is usable, subject to the same balance lock in `roteamento.md` §4 (return to Antigravity at the reset).

| Modelo | Good at | Avoid | Effort |
|---|---|---|---|
| **Fable 5.2** ($8/$40) | the most capable: very hard reasoning, long-horizon agents | routine; overly prescriptive prompts (they hurt); on the Pro plan only with credits | medium/high only in extreme escalation or N3 risk with evaluation; xhigh only with measured gain |
| **Opus 5.5** ($4/$20) | the Maestro; Conselho, N3 risk and escalation, long agents; OSWorld 87% | volume, trivial work, use without a cost evaluation | medium (starting point); high only in Conselho, N3 risk or escalation with evaluation |
| **Sonnet 5.5** ($2/$10) | everyday code, agents with several tools, well-bounded tasks, an eye for design (WebDev 1773 at xhigh), review of another family's code | — | medium for agentic code; low in chat; high only for hard logic or escalation |
| **Haiku 5.5** ($0,10/$0,50 up to 100K of prompt) | exploration, search, extraction, code summaries for the Maestro, repetitive config, batches, checks with verifiable output | N2+ logic, prompts above 100K (5x price), long instructions at low (it skips checks) | low on trivial batches; medium (starting point); high on rigid, long instructions (weight 1) |

- Claude Code: `--model haiku|sonnet|opus|fable` and `--effort low|medium|high|xhigh|max`. Claude Code's default is medium for all four; always declare it.
- Anthropic measured: Opus orchestrating Sonnet ≈ 1/3 cheaper with the same score; Fable orchestrating, 19% more expensive with no gain; Haiku workers −32% cost and −4 pts. That is why the Maestro runs Opus, and Haiku joins as a Batedor on compatible tasks in Claude Code with a usable Pro.
- Plan: Pro and Max share 5 h + weekly between chat and Claude Code (and with the Maestro). Max = 5x Pro; Ultra (formerly Max 20x) = 10x Pro per week.

## Gemini (Antigravity `agy`; "Gemini Models" pool 5 h + weekly; Argon has its own weekly cap on the Pro)

IDs = `<model>-<effort>` (e.g. `gemini-4-neon-high`). Higher effort spends more quota.

| Modelo | Good at | Avoid | Effort |
|---|---|---|---|
| **Gemini 4 Neon** (18/11/2026; $3/$15; 512K on agy) | the strongest on the Pro plan: hard implementation and refactoring, **diagnosis** and **editing via MCP** on the first try (loads tools in Lazy mode; proven with 44 Canva tools + `curl`/Python), multimodal and long documents, **review** (lowest measured fabrication, honesty 99,2%) and visual QA only when eligible with `Pesado:`; Coding Agent Index 59 (Opus 5.5 max: 58); Terminal-Bench 4.1 65,2% | `high` without reason; simple tasks at xhigh (it overthinks) | medium (starting point); high only when it needs hard reasoning + judgment/broad context; xhigh only for very hard multi-step problems |
| **Gemini 4 Hydrogen** ($1,50/$7,50) | the "workhorse": well-specified code volume, UI in page/flow batches, **correct and cheap visual QA**, hard logic/debugging at `high`, surgical edits (up to 81% less overreach), web research; TB 4.1 57%; ~2,5x faster than 3.8 Flash | vague tasks without closed scope; a large MCP server in Eager mode (cuts tools above ~10,5 KB) | low on Batedor/trivial work; medium (default for code/UI); high on hard logic/debugging (cheaper than raising the tier) |
| **Orchestrator (Neon)** `gemini-pro-orchestrator-neon` | **multi-file** features, bugs, refactoring and debugging: Neon plans read-only and reviews, Hydrogen executes; requires `Pesado:` (on the Carbon version: −24% quota) | systems design, concurrency, migrations (use the plain model) | fixed |
| **Orchestrator (Carbon)** `gemini-pro-orchestrator` | Gemini: Carbon plans and Hydrogen executes; relative weight and pool [não confirmado] | do not use: weight and pool not confirmed | fixed |
| **Orchestrator (Argon)** `gemini-pro-orchestrator-argon` | the same, with Argon planning | — | fixed |
| **Gemini 4 Argon** (30/09/2026) | **main middle-tier model** of the Gemini ladder: long, drafting/engineering tasks that need more care than Hydrogen, broad refactoring, a second Gemini voice when Neon is busy; AA 50, DeepSWE 77,9%, dense multimodal (LVBench 91,7%); **own weekly cap** (does not spend the main Gemini pool) | high-risk N3 (Neon beats Argon on quality `[incerto]`); trivial volume (spends the cap for nothing) | medium (starting point); high only if it adds hard reasoning + broad context; low on trivial work |
| **Gemini 3.8 Flash** | triage and N0 classification of already-converted text; available on all plans | terminal agent (TB 4.1 18%), code and source/fact verification | low/medium |
| **Gemini 4 Carbon** | the strongest for long tasks | Ultra/Enterprise only (shows "Unavailable" on the Pro); slow | medium |
| **Claude Opus 5.5 / Sonnet 5.5 on agy** | the same Anthropic models **without spending the Claude Pro** ("Claude and GPT" pool); **1st choice within the Claude family**, before Claude Code | — | medium (starting point); high only with evaluation |
| **GPT-OSS 120B** | — | being removed ("Notice", 18/11/2026) | do not route |

- Prompt: XML or Markdown, context first, constraints and format at the end; do not ask for "think step by step" (thinking is native); closed scope (see `prompts.md`).

## GPT (Codex CLI; and via OpenCode with ChatGPT login or API key)

Current version: **GPT-6.2** (17/11/2026). Efforts in Codex: `low`, `medium`, `high`, `xhigh`, `max`, `ultra` (ultra uses subagents; almost never worth it).

| Modelo | Good at | Avoid | Effort |
|---|---|---|---|
| **gpt-6.2-astra** ($8/$40) | Conselho (GPT voice), N3 risk and escalation with evaluation | routine (Plus: only 6–50 msgs per 5 h) and use without a cost evaluation | medium/high only in Conselho, N3 risk or escalation with evaluation; xhigh only with real gain |
| **gpt-6.2-sol** ($2/$10) | GPT middle tier: code from a specification, verification with shell and **diff review** (0,5 pt behind Astra for ~1/5 of the cost) | simple N0–N1 that fit in Luna or Terra | medium (default; `low` only on demand for simple code); high for difficult logic or difficult reviews |
| **gpt-6.1-terra** ($1/$5) | fast writing, summaries, format conversion and vision | hard code (TB 53%) | low on text triage; medium on text/vision |
| **gpt-6-luna** ($0,10/$0,50) | N0–N1 in 1 closed step or reading | code with a multi-step test (goes to Sol or Hydrogen), open-ended engineering, drafting and source/fact verification (hallucination 77%, TB 15%) | medium on trivial N0; high on 1 closed step (weight 1) |
| gpt-5.6 sol/terra/luna | previous generation (they appear on the Free plan) | — | — |
| gpt-reserve | "Luna Reserve": extra use with 5.6 Luna when the quota runs out | not a work model | — |
| codex-auto-review | automatic reviewer of sandbox requests | do not dispatch tasks | — |

- Plans: Free/Go = Luna (small monthly quota); Plus/Business = all (per 5 h: Astra 6–50, Sol 17–180, Terra 35–285, Luna 350–3000); Pro has no 5 h window.
- Codex: `-m <slug>`, `-c model_reasoning_effort=<level>`, `-s workspace-write`, `-a on-request`, `--add-dir`. Forbid computer use in the role (the CLI has no key to turn it off).
- Legados tolerados (não usar): `gpt-6-astra`, `gpt-6-sol`, `gpt-6.1-sol`.

## Modelos abertos (OpenCode)

OpenCode v2 (`opencode`): model in the format `provider/model#variant`; in the interactive interface the model comes from `"model"` in `opencode.json`. Agents `build` (default), `plan` (does not edit), subagents `general` and `explore`.

| Modelo | Good at | Caution |
|---|---|---|
| **Grátis do Zen** (free, for a limited time): `opencode/deepseek-v4.1-flash-free` (TB 4.1 38,5% on the paid version), `mimo-v2.6-flash-free`, `nemotron-3.5-lightning-free`, `nemotron-3.5-super-vl-free` (vision), `hy4-flash-free`, `beam-free`, `tidepool-alpha-free` | zero-cost Batedor: exploration, summaries, triage, simple tests and docs, checks; a "third pair of eyes" from another family | weak on long agents; the skill's preset (`deepseek-v4.1-flash-free`) is approved for the project: use it without asking |
| `opencode/big-pickle`, `iceman-free`, `flint-40b-free`, `inkling-2-small-free`, `seaglass-alpha-free` | the same | **may use the data for training (treino)**: never with code or sensitive data |
| Paid (Zen or OpenCode Go, if the person subscribes): Kimi K3.1 Pro (TB 59,7%), GLM-5.3 (41%), DeepSeek V4 Pro, Qwen | medium implementation as a fourth family | cost per token |

- LongCat 2.5 free: ended in the local listing on 2026-11-30; status on the service [não confirmado].

- If OpenCode sees `OPENAI_API_KEY` or a ChatGPT login, the `openai/*` models appear and **spend the paid account**: pin an `opencode/*-free` model in the terminal's `opencode.json`, unless the person wants to use the API.
- On v2 the default permissions allow everything: see `setup.md` (OpenCode permissions).

When registering a new model, also add it to the list in `maestri_batch.py` (tier and whether it is heavy).

## How to update this catalog

1. Dispatch to the Batedor: `python <skill>/scripts/inventario.py` and "compare the model list with `references/modelos.md`; report only what is new or gone".
2. New relevant model: dispatch a short research task to 2 families (official sources + one independent benchmark), in parallel, read-only; the Batedor consolidates it in `docs/pesquisa/<date>/`.
3. A writing producer updates this table and the matrix in `roteamento.md`; another family reviews; the Maestro commits.
