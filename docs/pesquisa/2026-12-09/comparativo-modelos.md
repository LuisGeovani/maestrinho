# Model Comparison & Maestro Selection (2026-12-09)

Consolidated from `.maestri/contexto/pesquisa-anthropic.md`, `pesquisa-openai.md`, `pesquisa-google.md`, and `pesquisa-opencode-e-rankings.md`, and compared against `skills/maestro-equipe/references/modelos.md`. All missing metrics are kept as `n/d` and derived calculations as `[estimativa]`.

**Source tags:**
- `[Anth]`: `pesquisa-anthropic.md` (Anthropic docs / system cards / OpenRouter / Epoch / ARC / AA / Arena)
- `[OAI]`: `pesquisa-openai.md` (OpenAI API docs / Codex pricing / secondary blogs)
- `[Goog]`: `pesquisa-google.md` (Google AI Studio / DeepMind cards / Antigravity docs / Epoch / Scale / ARC / AA / Arena / Wokey)
- `[Rank]`: `pesquisa-opencode-e-rankings.md` (OpenCode Zen API & docs / LLMBenchmark / AA / Terminal-Bench 4.1 / SWE-bench Pro V2 / ARC-AGI-2 / Arena)

---

## 1. Master Table (Usable Models)

*Notes:* Prices are Standard API USD per 1M tokens (`in / out`). Context is `shared context window / separate maximum output` (with Antigravity/Codex CLI defaults noted where lower). Terminal-Bench values distinguish `TB 4.1` (official CLI harness), `TB-AA` (AA 4.1 harness), and `TB 4.0` (Anthropic/Google cards). SWE-bench Pro and Pro V2 are distinct datasets; values tagged V2 are not Pro v1. HLE with tools and HLE Diamond are distinct settings. Effort is `n/d` unless stated; API context includes input and output. GPT AA II comes from secondary snapshots, not verified on the primary AA site.

| Family / Model | Price in/out ($/1M) | Context (in / out) | SWE-bench Pro | SWE-bench Pro V2 | Terminal-Bench | GPQA Diamond | HLE | ARC-AGI-2 | AA II v5 | LMArena Text / WebDev | Speed (tok/s · lat) | Plan & Limit Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Claude Fable 5.2** (`fable`) | 8.00 / 40.00 `[Anth]` | 1M / 128K `[Anth]` | 93.0% `[Anth]` | n/d | 65.8% TB4.1 `[Rank]` · 67.6% TB4.0 `[Anth]` · 59.6% AA `[Rank]` | 93.88% max (96.02% fb) `[Anth]` | 74.2% w/ tools `[Anth]` | 93.8% `[Anth][Rank]` | 65 max `[Anth][Rank]` | 1,477 max / 1,817 xhigh `[Anth][Rank]` | 111 tok/s · 228.7s `[Anth]` | Claude Code only; Pro = credits; Max/Ultra ≤50% cap `[Anth]` |
| **Claude Opus 5.5** (`opus`) | 4.00 / 20.00 `[Anth]` | 1M / 128K `[Anth]` | 89.9% `[Anth]` | n/d | 65.8% TB4.1 `[Rank]` · 66.4% TB4.0 (`xhigh`) `[Anth]` · 59.6% AA `[Rank]` | 90.4% `[Anth]` | 67.7% w/ tools `[Anth]` | 93.3% `[Anth][Rank]` | 59 max `[Anth][Rank]` | 1,514 high / 1,817 max `[Anth][Rank]` | 118 tok/s · 319.4s `[Anth]` | Claude Pro/Max 5h+weekly; verified Ultra no 5h cap. Partner observations: ~2 full windows/week; Ultra 5x one-account Opus high ~$11.90-12.80/5h at 95.7% cache hits [estimativa] |
| **Claude Sonnet 5.5** (`sonnet`) | 2.00 / 10.00 `[Anth]` | 1M / 128K `[Anth]` | 81.3% `[Anth]` | 95.8% V2 `[Rank]` | 63.9% TB4.1 `[Rank]` · 70.6% TB4.0 `[Anth]` · 63.6% AA `[Rank]` | 92.4% `[Anth]` | 64.5% w/ tools `[Anth]` | 83.9% `[Anth]` | 55 max `[Anth][Rank]` | 1,469 xhigh / 1,772 xhigh `[Anth][Rank]` | 141 tok/s · 251.5s `[Anth]` | Same shared Claude Pro/Max/Ultra & Agy partner pool as Opus `[Anth][Goog]` |
| **Claude Haiku 5.5** (`haiku`) | 0.10 / 0.50 ≤100K (0.50/2.50 >100K) `[Anth]` | 1M / 128K `[Anth]` | 64.8% `[Anth]` | 87.2% V2 `[Rank]` | 39.2% TB4.0 `[Anth]` | 86.6% `[Anth]` | 57.4% w/ tools `[Anth]` | 61.3% `[Anth]` | 37 max `[Anth]` | 1,398 high / 1,593 high `[Anth]` | 257 tok/s · 177.1s `[Anth]` | Claude Code only (not on Agy); Pro/Max 5h+weekly; verified Ultra no 5h cap `[Anth]` |
| **GPT-6.2 Astra** (`gpt-6.2-astra`) | 8.00 / 40.00 `[OAI]` | 1.05M (272K Codex def) / 128K `[OAI]` | n/d `[OAI][Rank]` | n/d | 62.1% TB4.1 `[Rank]` · 64.1% AA `[Rank]` | n/d `[OAI]` | n/d `[OAI]` | 95.8% `[Rank]` | 62 `[OAI][Rank]` | n/d / 1,769 `[Rank]` | n/d `[OAI]` | Codex Plus/standard Business estimated range: 6–50 msgs/5h (200/10/1000 cr/1M); Pro: no 5h cap `[OAI]` |
| **GPT-6.2 Sol** (`gpt-6.2-sol`) | 2.00 / 10.00 `[OAI]` | 1.05M (500K Codex def) / 128K `[OAI]` | n/d `[OAI][Rank]` | n/d | 61.5% TB4.1 `[Rank]` · 60.1% AA `[Rank]` | n/d `[OAI]` | n/d `[OAI]` | n/d `[OAI][Rank]` | 57 `[OAI][Rank]` | n/d / 1,753 `[Rank]` | n/d `[OAI]` | Codex Plus/standard Business estimated range: 17–180 msgs/5h (50/2.5/250 cr/1M) `[OAI]` |
| **GPT-6.1 Sol** (`gpt-6.1-sol`) | 2.00 / 10.00 `[OAI]` | 1.05M (500K Codex def) / 128K `[OAI]` | n/d | 96.1% V2 `[Rank]` | 60.9% TB4.1 `[Rank]` · 56.1% AA `[Rank]` | n/d `[OAI]` | n/d `[OAI]` | 94.2% `[Rank]` | 55 `[Rank]` | n/d / 1,747 `[Rank]` | n/d `[OAI]` | Codex Plus/standard Business estimated range: 15–160 msgs/5h estimate; superseded by 6.2 Sol `[OAI]` |
| **GPT-6.1 Terra** (`gpt-6.1-terra`) | 1.00 / 5.00 `[OAI]` | 1.05M / 128K `[OAI]` | n/d `[OAI][Rank]` | n/d | 53.3% TB4.1 `[Rank]` · 55.6% AA `[Rank]` | n/d `[OAI]` | n/d `[OAI]` | n/d `[OAI][Rank]` | 51 `[Rank]` | n/d / 1,690 `[Rank]` | n/d `[OAI]` | Codex Plus/standard Business estimated range: 35–285 msgs/5h (25/1.25/125 cr/1M); CLI ≥0.159, not IDE `[OAI]` |
| **GPT-6 Luna** (`gpt-6-luna`) | 0.10 / 0.50 `[OAI]` | 1.05M / 128K `[OAI]` | n/d `[OAI][Rank]` | n/d | n/d `[OAI][Rank]` | n/d `[OAI]` | n/d `[OAI]` | n/d `[OAI]` | n/d `[OAI][Rank]` | n/d / n/d `[OAI][Rank]` | n/d `[OAI]` | Codex Plus/standard Business estimated range: 350–3,000 msgs/5h; also Free/Go `[OAI]` |
| **Gemini 4 Neon** (`gemini-4-neon`) | 3.00 / 15.00 `[Goog]` | 1M API (512K Agy) / 65K sync `[Goog]` | n/d `[Goog]` | n/d | 61.2% TB4.1 `[Rank]` · 65.2% adj `[Goog]` · 63.6% AA `[Rank]` | 96.28% xhigh `[Goog]` | 65.3% Diam `[Goog]` | 93.8% med `[Goog][Rank]` | 62 xhigh · 60 high · 55 med · 44 low `[Goog]` | 1,512 xhigh `[Goog]`; 1,523 `[Rank]` (#3; effort and board 2026-11-22; accessed 2026-12-09) / 1,759 xhigh `[Rank]` | 93–102 tok/s · 29–57s `[Goog]` | Agy Pro/Ultra/Ent; Pro ~$30/5h, ~$121/wk `[Goog][estimativa]` |
| **Gemini 4 Carbon** (`gemini-4-carbon`) | 4.00 / 20.00 `[Goog]` | 1M API (Agy n/d) / 65K sync `[Goog]` | n/d `[Goog]` | n/d | 64.5% TB4.1 `[Rank]` · 65.2% TB4.0 `[Goog]` / 65.2% AA TB4.1 `[Rank]` | 96.53% high `[Goog]` | 63.2% Diam `[Goog]` | 94.2% med `[Goog][Rank]` | 60 high · 58 med · 54 low `[Goog]` | 1,527–1,539 / 1,758 high `[Goog][Rank]` | 66 tok/s · 70.8s `[Goog]` | Agy Pro/Ultra/Ent; Pro ~$10/5h, ~$40/wk `[Goog][estimativa]` |
| **Gemini 4 Hydrogen** (`gemini-4-hydrogen`) | 1.50 / 7.50 (+free API) `[Goog]` | 1M API (Agy n/d) / 65K sync `[Goog]` | n/d `[Goog]` | n/d | 56.4% TB4.1 `[Rank]` · 57.0% adj `[Goog]` · 53.5% AA `[Rank]` | 96.78% xhigh `[Goog]` | 53.2% Diam `[Goog]` | 92.5% xhigh `[Goog][Rank]` | 54 xhigh · 51 high · 41 med · 27 low `[Goog]` | 1,490–1,502 / 1,700 xhigh `[Goog][Rank]` | 171–180 tok/s · 18–43s `[Goog]` | All plans (Free..Ent); Pro ~$26–29/5h, ~$109/wk `[Goog][estimativa]` |
| **Gemini 4 Argon** (`gemini-4-argon`, Ent) | 4.00 / 20.00 `[Goog]` | 1M API / 65K sync `[Goog]` | n/d | 99.22% V2 Full / 92.16% Hard (`high`, mini-swe-agent) `[Goog][Rank]` | 55.5% TB4.1 `[Rank]` · 57.4% TB4.0 `[Goog]` | 96.40% high `[Goog]` | 53.2% Diam `[Goog]` | 91.3% high `[Goog][Rank]` | 51 high · 48 med `[Goog]` | 1,520–1,528 / 1,679–1,682 `[Goog][Rank]` | 60 tok/s · 45.9s `[Goog]` | Agy Enterprise only (Dec 2026); API → Carbon 2026-12-15 `[Goog]` |
| **Gemini 3.8 Flash** (`gemini-3.8-flash`, Ent) | 0.75 / 3.75 (1.50/7.50 Jan 2027) `[Goog]` | 1M API / 65K `[Goog]` | n/d | 94.9% V2 `[Rank]` | 18.2% TB4.1 · 19.1% TB4.0 · 89.4% TB2.1 `[Goog]` | 95.39% high `[Goog]` | 34.3% Diam `[Goog]` | 89.2% high `[Goog]` | 31 high · 30 med · 22 low `[Goog]` | 1,498–1,501 / 1,609 `[Goog]` | 114 tok/s · 17.3s `[Goog]` | Agy Enterprise only (Dec 2026) `[Goog]` |
| **DeepSeek V4.1 Flash Free** (`opencode/deepseek-v4.1-flash-free`) | 0 (paid 0.12/0.48 (60% promotional discount)) `[Rank]` | 200K / 32K `[Rank]` | n/d `[Rank]` | n/d | 40.0% TB4.0 · 33.8% AA `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | 78.1% `[Rank]` | 32 `[Rank]` | n/d / 1,659 `[Rank]` | n/d `[Rank]` | Zero-retention, no training; Zen free (limited time) `[Rank]` |
| **Muse Ember 1.1 Free** (`opencode/muse-ember-1.1-free`) | 0 (1.0 paid 0.10/0.50) `[Rank]` | 1.05M / 270K `[Rank]` | n/d `[Rank]` | n/d | 39.4% TB4* · 40.9% AA* (proxy 1.0) `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | 36 (proxy 1.0) `[Rank]` | n/d / 1,583* (proxy 1.0) `[Rank]` | n/d `[Rank]` | No training; 30d retention; regional/daily cap `[Rank]` |
| **MiMo V2.6 Flash Free** (`opencode/mimo-v2.6-flash-free`) | 0 (paid 0.14/0.28) `[Rank]` | 200K / 32K `[Rank]` | n/d `[Rank]` | n/d | 16.1% TB4 · 22.7% AA `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | 27 `[Rank]` | 1,450 / 1,636 `[Rank]` | n/d `[Rank]` | No-train default, "collects feedback" in free `[Rank]` |
| **Hy4 Flash Free** (`opencode/hy4-flash-free`) | 0 (paid 0.07/0.281) `[Rank]` | 1.05M / 65K `[Rank]` | n/d `[Rank]` | n/d | 15.2% TB4 · 17.2% AA `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | 24 `[Rank]` | n/d / n/d `[Rank]` | n/d `[Rank]` | Zero-retention, no training `[Rank]` |
| **Nemotron 3.5 Super VL Free** (`opencode/nemotron-3.5-super-vl-free`) | 0 (paid 0.15/0.50) `[Rank]` | 1.05M / 131K `[Rank]` | n/d `[Rank]` | n/d | 0.0% TB4 · 0.0% AA `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | 14 `[Rank]` | n/d / n/d `[Rank]` | n/d `[Rank]` | NVIDIA trial logs; no personal/confidential data `[Rank]` |
| **Nemotron 3.5 Lightning Free** (`opencode/nemotron-3.5-lightning-free`) | 0 (paid 0.05/0.16) `[Rank]` | 262K / 262K `[Rank]` | n/d `[Rank]` | n/d | 0.5% AA `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | 6 `[Rank]` | n/d / n/d `[Rank]` | n/d `[Rank]` | NVIDIA trial logs; no personal/confidential data `[Rank]` |
| **Other Zen Free** (`subq-savant-1.4`, `tinsel-alpha`, `flint-40b`, `big-pickle`, `iceman`, `tidepool-alpha`, `seaglass-alpha`) | 0 `[Rank]` | 200K–4.19M (`tidepool` n/d) `[Rank]` | n/d `[Rank]` | n/d | n/d `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | n/d `[Rank]` | n/d / n/d `[Rank]` | n/d `[Rank]` | `subq`/`tinsel` no-train; `flint`/`big-pickle`/`iceman`/`tidepool`/`seaglass` may train/improve `[Rank]` |

*Orchestrator routes (`gemini-pro-orchestrator-neon`, `gemini-pro-orchestrator`, `gemini-pro-orchestrator-argon`):* route-level pricing and standalone benchmarks are all `n/d` `[Goog]`.

---

## 2. Cost-Effectiveness `[estimativa]`

Using `AA Intelligence Index v5.0.2 ÷ Output $/1M` (`II/$`, higher is better) and estimated plan message ranges; quota efficiency is not calculable without measured consumption:

| Model | AA II | Output $/1M | II per $ `[estimativa]` | Coding 60:40 `[Rank]` | Coding pts per $ `[estimativa]` | Plan Quota Efficiency `[estimativa]` |
|---|---|---|---|---|---|---|
| **Claude Haiku 5.5** | 37 | 0.50 (≤100K) | **74.0** | n/d | n/d | Quota consumption unmeasured; low API token price |
| **GPT-6.1 Terra** | 51 | 5.00 | **10.2** | 47.5 | **9.50** | 35–285 msgs/5h (Plus/standard Business estimate) |
| **Gemini 4 Hydrogen** (`xhigh`/`high`) | 54 / 51 | 7.50 | **7.20 / 6.80** | 44.8 | **5.97** | Agy Pro ~$26–29/5h (`[Wokey]`); best Gemini throughput |
| **GPT-6.2 Sol** | 57 | 10.00 | **5.70** | 50.7 | **5.07** | **17–180 msgs/5h** (Plus/Bus) · endpoint ratios 2.83x to 3.6x, not a fixed ratio |
| **Claude Sonnet 5.5** | 55 | 10.00 | **5.50** | 50.6 | **5.06** | 1.86x Opus on II/output-dollar; half the API price; shares Claude Pro/Agy partner pool |
| **GPT-6.1 Sol** | 55 | 10.00 | **5.50** | 46.8 | **4.68** | 15–160 msgs/5h (superseded by 6.2 Sol) |
| **Gemini 4 Neon** (`xhigh`/`high`/`med`) | 62 / 60 / 55 | 15.00 | **4.13 / 4.00 / 3.67** | 52.1 | **3.47** | Agy Pro **~$30/5h, ~$121/wk** (`[Wokey]`); #1 Coding Agent ($6.86/task) |
| **Gemini 4 Carbon** (`high`/`med`) | 60 / 58 | 20.00 | **3.00 / 2.90** | 50.4 | **2.52** | Agy Pro **~$10/5h, ~$40/wk** (`[Wokey]`) — 1/3 of Neon's quota |
| **Claude Opus 5.5** | 59 | 20.00 | **2.95** | 52.0 | **2.60** | Best Claude long-context (`91.2%`); half the API price of Fable 5.2 |
| **Claude Fable 5.2** | 65 | 40.00 | **1.63** | 53.1 | **1.33** | Excluded from Pro (credits only); Max/Ultra ≤50%; $7.51–$44.22/task |
| **GPT-6.2 Astra** | 62 | 40.00 | **1.55** | 52.9 | **1.32** | Only **6–50 msgs/5h** (Plus/Bus); $3.20/task on AA Coding Agent (`max`) |
| **DeepSeek V4.1 Flash Free** | 32 | 0 (paid 0.48) | free tier (66.7 at promotional price) | 30.4 (`[estimativa]`) | free tier | Zero-retention, no training; limited-time OpenCode Zen free |

---

## 3. Per-Role Ranking (Top 2 per Family)

1. **Maestro** *(long agentic coordination, instruction following, tool use, low cost/quota burn per turn)*:
   - **Claude:** (1) `Claude Opus 5.5` (`medium`) — best ProgramBench 91.2%, Text #4 (1,514), TB 4.1 65.8%; (2) `Claude Sonnet 5.5` (`medium`) — 50% cheaper, τ-bench 78.7%, TB 4.0 70.6%, AA II 55.
   - **GPT:** (1) `GPT-6.2 Sol` (`medium`) — 500K default ctx, 17–180 msgs/5h, TB 4.1 61.5%, AA II 57; (2) `GPT-6.2 Astra` (`medium`) — estimated Plus/standard Business range 6-50 msgs/5h; actual capacity unmeasured.
   - **Gemini:** (1) `Gemini 4 Neon` (`medium`) — 512K Agy ctx, AA II 55 (`medium`)/60 (`high`), Coding Agent #1, ~$30/5h & ~$121/wk Agy Pro; (2) `Gemini 4 Hydrogen` (`high`/`medium`) — ~$26–29/5h & ~$109/wk, 171–180 tok/s (`high` gives AA II 51 vs 41 at `medium`).
2. **Volume Code** *(well-specified implementation, multi-step edits, test execution)*:
   - **Claude:** (1) `Claude Sonnet 5.5` (`medium`) — TB 4.0 70.6%, TB 4.1 63.9%, WebDev 1,772, $2/$10; (2) `Claude Opus 5.5` (`medium`) — for harder multi-file/N2+ slices (SWE Pro 89.9%).
   - **GPT:** (1) `GPT-6.2 Sol` (`medium`) — Coding 60:40 50.7%, TB 4.1 61.5%, 17–180 msgs/5h; (2) `GPT-6.1 Terra` (`medium`/`high`) — 35–285 msgs/5h, $1/$5, TB 4.1 53.3% for lighter slices.
   - **Gemini:** (1) `Gemini 4 Hydrogen` (`medium`/`high`) — 171–180 tok/s, $1.50/$7.50, TB 4.1 56.4%; (2) `Gemini 4 Neon` (`medium`) — or `gemini-pro-orchestrator-neon` for multi-file N2+ code.
3. **Reviewer** *(cross-family diff/text review, honesty, bug detection)*:
   - **Claude:** (1) `Claude Sonnet 5.5` (`medium`) — GPQA 92.4%, TB 4.0 70.6%, $2/$10; (2) `Claude Opus 5.5` (`medium`/`high`) — N2+ risk/N3 review.
   - **GPT:** (1) `GPT-6.2 Sol` (`medium`/`high`) — AA II 57, TB 4.1 61.5%, $2/$10; (2) `GPT-6.1 Terra` (`medium`) — text/doc review & visual checks at $1/$5.
   - **Gemini:** (1) `Gemini 4 Hydrogen` (`medium`/`high`) — GPQA 96.78%, fast 171 tok/s, low risk/text review; (2) `Gemini 4 Neon` (`medium`) — N2+ risk/MCP review, AA II 55–60. *(Note: Carbon also strong at AA II 60/Text #1, but 3× lower Agy Pro quota).*
4. **Batedor** *(exploration, file mapping, simple checks, summaries, CLI extraction)*:
   - **Open:** (1) `opencode/deepseek-v4.1-flash-free` (zero-retention, no training, AA II 32, TB 4.0 40.0%, ARC2 78.1%); (2) `opencode/muse-ember-1.1-free` (no training, proxy AA II 36, 1M ctx; watch 30d retention & daily cap).
   - **Claude:** (1) `Claude Haiku 5.5` (`medium`/`high`) — $0.10/$0.50 ≤100K, 257 tok/s, ProgramBench 82.0%; (2) `Claude Sonnet 5.5` (`low`/`medium`) — only if Haiku unavailable.
   - **GPT:** (1) `GPT-6 Luna` (`medium`/`high`) — $0.10/$0.50, 350–3,000 msgs/5h (for 1 closed step/reading); (2) `GPT-6.1 Terra` (`low`/`medium`) — 35–285 msgs/5h, shell checks (TB 4.1 53.3%).
   - **Gemini:** (1) `Gemini 4 Hydrogen` (`low`) — 1.4 min AA task time, ~$26–29/5h; (2) `Gemini 3.8 Flash` (`low`/`medium`, Enterprise only since Dec 2026).
5. **Research** *(web search, synthesis, long-context source extraction)*:
   - **Claude:** (1) `Claude Haiku 5.5` (`medium`, ≤100K prompt) — fast/cheap source collection; (2) `Claude Sonnet 5.5` (`medium`) — deep synthesis & GPQA 92.4%.
   - **GPT:** (1) `GPT-6.1 Terra` (`medium`) — fast summaries & vision at $1/$5; (2) `GPT-6.2 Sol` (`medium`) — 500K Codex context for large syntheses.
   - **Gemini:** (1) `Gemini 4 Hydrogen` (`medium`/`high`) — 1M API context, GPQA 96.78%, 171 tok/s; (2) `Gemini 4 Neon` (`medium`) — dense/multimodal/long documents (GraphWalks 95.2%, LVBench 89.0%).
6. **Conselho Voice (N4)** *(deep architectural judgment, fixed `medium` in permanent Maestro terminals)*:
   - **Claude:** (1) `Claude Opus 5.5` (`medium`) — ProgramBench 91.2%, Text 1,514, ARC2 93.3%, SWE Pro 89.9%; (2) `Claude Fable 5.2` (`medium` via Claude Code only if funded/Max+) — AA II 65, HLE 74.2%.
   - **GPT:** (1) `GPT-6.2 Sol` (`medium`, if using the permanent Maestro GPT terminal at fixed `medium`) or `GPT-6.2 Astra` (`medium`, if on Codex Pro or dispatched explicitly for N4 only) — Astra leads AA II (62 vs 57) and ARC2 (95.8%), but actual account consumption is unmeasured.
   - **Gemini:** (1) `Gemini 4 Neon` (`medium`) — Coding Agent #1, 512K Agy ctx, AA II 55 (`med`)/62 (`xhigh`), HLE 65.3%; (2) `Gemini 4 Carbon` (`medium`) — Text #1 (1,539), ARC2 94.2%, AA II 58 (`med`), limited by 1/3 Pro quota.

---

## 4. Maestro Recommendation per Family & Flagship Comparison

### Recommended Maestros (Permanent Terminals)

1. **Claude: Opus 5.5 (`opus`) `medium`** - user decision 2026-12-09. Sonnet 5.5 `medium` is the fallback when the Claude Pro pool is tight. Opus scores 89.9% SWE-bench Pro and 91.2% ProgramBench (long-context coding reconstruction); AA Coding Agent 58.2 is Claude Code `max`, not `medium`. Sonnet costs half per API token and records 70.6% Terminal-Bench 4.0; API pricing does not establish subscription quota burn. Pro quota is shared with workers.
2. **GPT: `gpt-6.2-sol` `medium`** - 500K default Codex context; 61.5% official Terminal-Bench 4.1 (Codex harness), AA II 57 (secondary snapshot). Estimated Plus/standard Business ranges are 17–180 messages/5h for Sol and 6–50 for Astra; lm Team matching standard Business is unconfirmed. Padrão uses Plus. Actual per-round consumption and all-day capacity are not measured; Astra remains an escalation option and Terra a fallback.
3. **Gemini: `gemini-4-neon` `medium`** - subject to entitlement; Hydrogen is fallback. Neon scores AA II 55 at `medium` versus Hydrogen 41 at `medium`; 58.6 Coding Agent v2.1 uses Antigravity CLI `xhigh`. Official TB 4.1 is 61.2%, provider-adjusted 65.2%, different harnesses. LMArena Text snapshots: 1,512 `xhigh` [Goog] and 1,523 (#3, effort n/d) [Rank], Goog accessed 2026-12-09; Rank board 2026-11-22, accessed 2026-12-09. Pro telemetry ~$30/5h and ~$121/week is an external API-equivalent estimate, not guaranteed capacity or evidence of all-day headroom; current plan tier and meter need confirmation.

### Explicit Comparison of Flagships as Maestro: Astra vs Neon vs Fable vs Opus

| Dimension | **GPT-6.2 Astra** | **Gemini 4 Neon** | **Claude Fable 5.2** | **Claude Opus 5.5** |
|---|---|---|---|---|
| **AA II / TB 4.1** | 62 / 62.1% | 62 (`xhigh`) · 55 (`med`) / 61.2% | **65** / **65.8%** | 59 / **65.8%** |
| **Long Context / Text** | 272K Codex def / Text n/d | 512K Agy / **1,523 (#3)** | 1M / 85.6% ProgramBench / 1,477 (#22) | 1M / **91.2% ProgramBench** / 1,514 (#4) |
| **Price in/out ($/1M)** | $8 / $40 | **$3 / $15** | $8 / $40 | $4 / $20 |
| **All-day Maestro viability** | estimated 6-50 msgs/5h; actual capacity unmeasured | Pro telemetry estimates ~$30/5h, ~$121/wk; runtime unmeasured | **Poor** (Pro = credits only; Max/Ultra ≤50% cap; 229s lat; worse long-ctx than Opus) | Pro shares quota with workers; runtime unmeasured; ProgramBench is long-context code reconstruction |
| **Verdict as Maestro** | Use **GPT-6.2 Sol** by default; actual quota burn unmeasured | **Recommended Gemini Maestro** (`medium`) | **Do not use as Maestro** (costs 2× Opus with lower ProgramBench & Text Elo) | **Claude Maestro** (`medium`) by user decision; Sonnet fallback when Pro pool is tight |

---

## 5. Reconciliation with `skills/maestro-equipe/references/modelos.md`

- **Reconciled in RES-T6 (2026-12-09):** `modelos.md` now reflects the 2026-12-09 research for Opus 5.5 (`OSWorld 2.1 81.8% partial`, `SWE-bench Pro 89.9%`, `TB 4.0 66.4% xhigh`, `AA II 59 max`), Sonnet 5.5 (`WebDev 1772 xhigh`, `SWE-bench Pro 81.3%` / `V2 95.8%`, `TB 4.0 70.6%` / `TB 4.1 63.9%`, `AA II 55 max`), Neon (`Coding Agent v2.1 58.6 xhigh` vs Opus `58.2 max`, `TB 4.1 61.2%` / `65.2%` adj, `AA II 55 medium`), Hydrogen (`TB 4.1 56.4%` / `57.0%` adj / `53.5%` AA, `171-180 tok/s`), Argon & Flash (Enterprise-only in Dec 2026 consumer picker), Carbon (paid Pro/eligible trial, Ultra, Enterprise; `AA II 60 high`, `TB 4.1 64.5%`), GPT-OSS 120B (removed), `gpt-6.2-sol` (`AA II 57` secondary vs `62`, `TB 4.1 61.5%` vs `62.1%`, 1/4 API price, estimated 5h ranges), `gpt-6.1-terra` (`TB 4.1 53.3%` / `55.6%` AA, `AA II 51`), `gpt-6-luna` (verified benchmarks `n/d`), and OpenCode Zen (`muse-ember-1.1-free`, `subq-savant-1.4-free`, `tinsel-alpha-free`, `GLM 5.4 AA II 42`, MiMo/Nemotron caveats, `deepseek-v4.1-flash-free` `TB 4.0 40.0%` / `AA TB 4.1 33.8%` / `AA II 32`).
- **Remaining gaps in `modelos.md`:** Line 3 still references `docs/pesquisa/2026-11-18b/` alongside `## Sources (2026-12-09)`; the Gemini heading (`:54`) still states `Argon has its own weekly cap on the Pro`; Argon (`:65`) still lists `AA 50` instead of `AA II v5.0.2 51 high / 48 medium`; Flash (`:66`) rounds `TB 4.1` to `18%` instead of `18.2%`; live account entitlements and measured quota burn remain unconfirmed.

---

## 6. Gaps Still Needing a Primary Source

1. **OpenAI benchmarks:** Official OpenAI model pages carry no benchmarks. `SWE-bench Pro`, `GPQA Diamond`, `HLE`, `MMMU`, `OSWorld`, `τ-bench`, `LMArena Text` (for 6.2 Sol/Astra, 6.1 Sol/Terra, 6 Luna), and `tokens/s` / latency remain `n/d` in verified primary sources; GPT-6.2 AA II (62 / 57) rests on secondary blogs.
2. **GPT-6 Luna:** Zero verified benchmark scores across AA, Terminal-Bench, SWE-bench, LMArena, or ARC-AGI-2.
3. **Antigravity official numeric quotas:** Google publishes only qualitative tiers; numeric 5h/weekly USD-equivalent limits are external estimates; partner telemetry includes one Ultra 5x Opus high account at 95.7% cache hits (~$11.90-12.80/5h), while official entitlements remain n/d; limits are missing for Ultra 5× Gemini and most Pro/Ultra partner cases.
4. **Claude Pro/Max/Ultra exact message/token caps:** Anthropic does not publish fixed message counts or token caps per 5h/week; exact Antigravity effort/rate behavior for `claude-opus-5-5` and `claude-sonnet-5-5` is `n/d`.
5. **Orchestrator routes (`gemini-pro-orchestrator-*`):** No standalone benchmark scores, latency, or quota-weight measurements exist for the combined planner+executor routes.
6. **OpenCode Zen stealth & new free models:** `big-pickle`, `iceman-free`, `tidepool-alpha-free`, `tinsel-alpha-free`, `seaglass-alpha-free`, `flint-40b-free`, and `subq-savant-1.4-free` lack public benchmark entries; `muse-ember-1.1-free` only has 1.0 proxy scores.
7. **LMArena & SWE-bench Pro currency:** Direct `arena.ai` returned HTTP 403 (values rely on LLMBenchmark's HF dataset read from 2026-11-22 / 2026-12-04); SWE-bench Pro V2 has only 18 entries and omits GPT-6.2, Fable 5.2, Opus 5.5, and Gemini 4 Neon/Carbon/Hydrogen.
