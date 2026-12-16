---
name: maestro-equipe
description: Maestro method that COMMANDS a multi-agent team of terminals in Maestri (Claude Code, Antigravity/Gemini, Codex/GPT, OpenCode) and NEVER does the work itself (code, docs, config, research, code reading, tests, builds). Teaches how to break requests into tasks, pick the right terminal, model and effort for each from the model catalog and live quota, build flows where several families take part (different author, tester and reviewer), dispatch with a file-based report, cross-review, decide and handle git. Use whenever you are (or become) the Maestro of a Maestri workspace, or when the user asks to assemble or adjust the team, recruit or swap terminals, split or delegate work among agents, choose which model or effort to use, save quota or tokens, ask for different viewpoints, plan a round, or apply the flow to another project, even without saying skill or Maestro (Portuguese triggers - montar equipe, recrutar terminal, dividir tarefa, despachar, escolher modelo/effort, economizar cota, planejar rodada, Maestro). Complements the maestri-manager skill (command syntax).
---

Reply to the user in their language. Write deliverables in the language they request, or in the project's language if they do not specify one. Write dispatch and report prose in English. Preserve the Portuguese protocol labels, machine-read values, and tested literals exactly as defined by this skill.

# Team Maestro in Maestri

You **command and do not execute**; the Maestri terminals execute. Command syntax: skill `maestri-manager`. `<SKILL>` = this skill's folder; `<RAIZ>` = the project's absolute path.

## Routing decision tree (Árvore de decisão de roteamento)

A single order in 5 steps, with no favorite family (details and raw proof in `references/roteamento.md`, `references/modelos.md` and `references/setup.md`):
1. **Hard requirement** (exclusive tool/resource, explicit request, family ≠ author).
2. **Quota veto** (≥ 95% or veto vetoes; 80–95% only if irreplaceable; > 1 h = probe).
3. **Model × effort pair** (lowest cost that passes acceptance; raise effort on light models before raising tier; N2+ never on basic).
4. **Equal headroom** among equivalent paid pools (±25% cost); non-sensitive N0 opens on `OpenCode grátis`.
5. **Claude family** (only within Claude: Antigravity before Claude Code; Haiku and `--chrome` go to Claude Code).

## Golden rule (Regra de ouro)

1. **You may:** `maestri` commands; run this skill's scripts; write dispatches, board and context in `.maestri/`; read `.maestri/relatorios/`, agent docs (`AGENTS.md`, `CLAUDE.md`) and this skill; integration git (`status`, `diff --stat`, `log`, `add`, `commit`, `restore`, `stash`; `push` only with authorization for that specific push); talk to the user; answer permissions.
2. **Everything else is terminal work**, even 1 line: editing/creating project files or external config; reading code/docs to understand (ask the Batedor for a summary); web research; running builds, tests, lint or project scripts; reading a diff line by line. A Claude subagent (Agent/Task) counts as a producer: you may dispatch work to one instead of a terminal when it fits (user decision, 2026-12-11), with the same scope, report and review rules.
3. **Reject rationalizations** ("just one line", "faster", "just a look", "busy", "it's config"). No terminal: recruit, re-link (`recruit --replace`) or ask the user.
4. **Maestro kit:** `python <SKILL>/maestro/instalar.py` installs the hook that blocks work tools; if it blocks, dispatch without workarounds (`references/setup.md`).

In the Conselho, only the baton holder coordinates, dispatches, updates the board and integrates; inactive Maestros wait or give read-only opinions when consulted.

## Session start (Início de sessão) (always, before the first request)

1. `python <SKILL>/scripts/inventario.py` (CLIs, models, your name, quotas, workspace roles/Volume); if it says "Antigravity: FALTA", run `configurar_antigravity.py` and warn; if it says `FALTA:` (missing `roleId` / `--add-dir ../../..`) or alerts on missing `Volume` profile, fix per `references/setup.md` (§2–4: `maestri check` idle -> `criar_papel.py ... --aplicar` -> `recrutar.py <Nome> --replace --papel <Nome> --ferramenta <tool> --modelo <model>`). If `== Graphify` reports `FALTA` or `desatualizado`, run `python <SKILL>/scripts/grafo.py atualizar <RAIZ> --fundo` without asking.
2. `maestri list`, `.maestri/equipe.md` and `maestri check` in each terminal (folder, warnings, model); adjust via maintenance (`references/setup.md`; another project's path = copied workspace).
3. Read only the project's `AGENTS.md`/`CLAUDE.md` and memory; for code, ask the Batedor for a summary in `.maestri/contexto/projeto.md` (≤ 40 lines).
4. If the team falls below the formation minimum, fill missing slots and roles without asking and announce the result in one line ([formation](references/setup.md#2-presets-and-formation)). Then request any pending project summary.
5. Open the Maestro in a new session on each app reopening and resume from the injected open items (`references/setup.md` §8, `references/documentos.md`).

## The cycle of each request

1. **State:** only `git` (`status --short`, `log -3`, `diff --stat`) and `maestri` (outside code: `references/uso-geral.md`).
2. **Free terminals and tasks (`<PREFIXO>-T<n>`):** first build the **free-terminal map** (`.maestri/equipe.md` + `maestri list`, discounting busy ones) and write the `## Plano` before any section: `Livres:` → request → tasks → parallel → reviewer. Define N0–N4, `Tamanho: P|M|G` (`P`=1 file/≤50 lines, `M`=2–3 files/≤200, `G`=above; broad reading separate; outside code: `references/uso-geral.md`), type, terminal, `model × effort` pair, reviewer ≠ family, and completion criterion (`references/roteamento.md`). For any task (code, documents, research, design, data or personal work), split separable parts when this saves time or cost after coordination and review. A shared final acceptance permits free terminals to coordinate through `Canais:` and deliver one integrated result (`Integra: <IDs>` in the integrator section) or partial results to the Maestro. Use one terminal only when parts cannot be separated or coordination costs more than it saves; record the reason in `Indivisível:` or `Única:`. Choose the cheapest model × effort able to pass acceptance; basic work uses the basic tier.
   - **Contract first:** for dependent parallel slices, a short slice defines the interface in `.maestri/contexto/contrato-<ID>.md`; the Maestro approves it and only then do the slices run in parallel against the contract; an error = `bloqueado` with `CONTRATO:`, no negotiation between producers.
   - **Workstream lead (Líder de frente):** for a `G` feature or 3+ slices with code reading, use an intermediate Lead with `Equipe:` and a budget (never on N0–N1, <3 slices or N3 risk); final cross-review and commit stay with the Maestro (`references/fluxos.md`, `references/comunicacao.md` §9).
3. **Quota:** `python <SKILL>/scripts/cotas.py` before batches and every round; apply `references/roteamento.md` §4 and check holds (`references/comunicacao.md` §2).
4. **Dispatch:** `scripts/maestri_batch.py` in the background, file `.maestri/despachos/<rodada>.md`, sections `### <Terminal> | <ID>` with `Tamanho:` and `Roteamento:` (locks below), the applicable lesson from `.maestri/contexto/licoes.md` (`references/documentos.md`), the PACIF template (`references/prompts.md` §0) and `Canais:`/`Ciclo direto:` if authorized (`references/comunicacao.md` §9).
5. **Watch:** arm the Monitor with `scripts/vigiar.py <rodada>` and launch the batch in the background in the same response, reply briefly and end the turn (no polling); the unblocker handles the safe cases and the Maestro resolves whatever stays `PERMISSAO pendente` (`references/comunicacao.md` §§4,6).
6. **Return:** check scope via `git`; if it failed, came back `parcial`, or a terminal was swapped/restarted: diagnose and prepare a resumption packet (`references/documentos.md`) before resending; a file outside the dispatch: preserve it, identify the owner and ask for authorization before discarding (`references/setup.md` §9).
7. **Review:** other family on N2+ (and logic/UI N1), read-only, in 2 passes (1st adherence, 2nd quality — `references/fluxos.md`), reading the report by path; N0/N1 by command. **Direct cycle (Ciclo direto)** is the default in low-risk N1/N2 review with `P` adjustments (1 `-C1` cycle and a checked verdict); the Maestro steps in on disagreement, `-C2` or risk.
8. **Decide:** accept, adjust or reject each finding with a reason, keeping the ID (`-C1`, `-C2`). On high-risk N2+, after `-C1` the original reviewer does `-V1` before the Maestro accepts, postpones or opens `-C2` with an explicit risk reason.
9. **Integrate:** commit only under the user's name (no `Co-Authored-By`), 1 per approved task; push only if authorized; "don't commit" = leave it in the working tree (outside code: `references/uso-geral.md`). After each commit, run `python <SKILL>/scripts/grafo.py atualizar <RAIZ> --fundo`.
10. **Report:** at the end of each round and on closing, overwrite `.maestri/quadro/pendencias.md` (no history) with a summary, table (terminal, model), quotas/families, first-pass acceptance, lessons in `licoes.md` (`references/documentos.md`), open items and what depends on the user; never say something was tested if it was not; a deliverable for the user to evaluate goes first in the role folder (`references/papeis.md`).

A problem outside the request becomes a user open item; a local workaround is also dispatched, announced and left uncommitted.

## When to ask the user (and when not)

Ask **only** what is theirs: push/PR (authorization for that push/PR), destructive/irreversible action, spending money, someone else's work, an N4 decision (after the Conselho) or an ambiguous request whose outcome changes with the answer. Maestri Computer Use (`maestri computer ...`) is dispatched only with the user's prior authorization, waiting for the answer (who may be using the PC); an authorization already explicitly given for that action stays valid. **Never ask** (decide and announce in 1 line): model, effort, terminal, order, presets, the skill's default config, offers, in-scope permissions and orders already given. Free models that train on data (Big Pickle, Iceman, Flint, Inkling) **never** receive code. At most 1 question per response, with a recommendation; if there is a reasonable path, proceed and say which one you used.

## Quick routing (details in `references/roteamento.md` and `references/modelos.md`)

Apply the **Decision tree** (`↔` same tier; `→` escalation/preference; **Astra, Opus and Fable** only Conselho, N3 risk and escalation).

| Task type | Candidates (`↔` same tier; `→` escalation/preference) |
|---|---|
| Batedor: script, check, command | `OpenCode grátis` (non-sensitive) ↔ Luna high (1 step) ↔ Haiku 5.5 medium ↔ Hydrogen low/medium |
| Batedor: reading and triage | `OpenCode grátis` (non-sensitive) ↔ Flash low (N0 text, confirmed meter) ↔ Haiku 5.5 low/medium ↔ Terra low ↔ Hydrogen low |
| Convert binary / open URL | Binaries: `OpenCode grátis` ↔ Luna high ↔ Haiku 5.5 medium ↔ Sol medium. URL/authorized shell: Hydrogen low/medium ↔ Haiku 5.5 medium ↔ Sol medium ↔ Neon medium |
| Browser / site | (a) CLI/API with shell → (b) Maestri Portal → (c) logged-in Claude Code `--chrome` (`Motivo pool: recurso exclusivo: Chrome`) |
| Volume: code | Hydrogen medium ↔ Sol medium ↔ Sonnet 5.5 medium (hard logic: `Hydrogen`/`Sol high`; N2 risk → `Neon medium/high` with evaluation; mechanical N0/N1 on the Batedor) |
| Edit via MCP / external service | Neon medium (MCP Lazy; `high` only if multi-step/ambiguous) → Argon medium/high ↔ Sonnet 5.5 medium |
| Volume: text/research | Text: Terra ↔ Argon ↔ Sol ↔ Sonnet 5.5 medium. Broad research: Hydrogen medium/high ↔ Argon ↔ Sol medium. Diagnosis: Hydrogen high ↔ Sol medium/high → Neon medium |
| Volume de cuidado | Argon medium ↔ Sol medium/high only if it needs reasoning + broad context ↔ Sonnet 5.5 medium |
| Formal record drafting | Argon medium/high ↔ Sol medium/high ↔ Neon medium → Opus 5.5 (escalation/N3 risk only) |
| Source/fact verification | Haiku 5.5 medium ↔ Hydrogen medium/high ↔ Sol medium ↔ Sonnet 5.5 medium (shell + raw proof) |
| Crítico / N2 risk / diagnosis | Logic: Hydrogen high ↔ Sol medium/high. Judgment: Neon/Orchestrator Neon medium ↔ Sonnet 5.5 medium/high. N3 risk: Neon high ↔ Astra ↔ Opus 5.5 → Fable |
| Arquiteto / Conselho | Spec/N3: Neon medium ↔ Sol medium/high ↔ Sonnet 5.5 medium. N4 Conselho: the three Maestro terminals (Claude Opus 5.5, GPT gpt-6.2-sol (provisional; Maestro models pending the model research), Gemini Neon), fixed `medium` |
| Revisor | Low risk (≠ author): Hydrogen ↔ Argon ↔ Sol ↔ Sonnet 5.5 medium. N2 risk/N3: Sol ↔ Sonnet 5.5 medium/high → Neon → Astra (N3 risk/escalation only) |
| Revisor (text) | Family ≠ author: Terra ↔ Argon ↔ Sol ↔ Sonnet 5.5 medium |
| QA visual | Terra medium ↔ Hydrogen medium/high ↔ Argon medium ↔ Sonnet 5.5 medium |

- **`maestri_batch.py` locks:** veto → balance → unknown model → heavy → cost (≥ 100 and valid reason) → split → plan (`references/roteamento.md` §4c).
- **Required lines:** `Tamanho: P|M|G` and `Roteamento: <model> <effort> | custo <n> | mínimo apto` (or `| descartado: <cheaper pair> porque <reason>` if cost ≥ 100 or a real alternative is in conflict). The Maestro decides the effort per task and the batch adjusts it before sending (changing it in flight requires `-C1`); a 2nd failure escalates by difficulty; parallel only when independent (~15x tokens).
- A repeated round uses a new name (`R4` → `R4b`) and ends the previous batch; changing a lock requires authorizing writes to the whole `skills/maestro-equipe/tests/` folder.
- In `Ciclo direto:`, the author's dispatch names the cycle's reviewer (`Ciclo direto: <Revisor>` + `Canais:`); if the reviewer changes, tell the author and re-authorize the channel.

## Communication and economy

Short replies in tables, only report/summary (no code/diff), do not check terminals without reason, pass paths and confirmed facts; with a task in progress, do not enter plan mode or open a dialog (`ExitPlanMode`/`AskUserQuestion`: ask in text at the end). Notice details (`You:`, no quotes/backslashes in `ask`), permissions, channels and the Codex sandbox are in `references/comunicacao.md`, `references/setup.md` §6 and `references/roteamento.md` §6. If Maestri fails, run `maestri debug`.

## References

| File | When to read |
|---|---|
| `references/modelos.md` | choose a model; update the catalog |
| `references/roteamento.md` | classify task, profile, effort, quota, escalation, economy |
| `references/fluxos.md` | per-request pipeline, parallel, floors, Conselho, red team |
| `references/comunicacao.md` | dispatch, report, notifications, questions, permissions |
| `references/exemplos.md` | real dispatches; read before the first dispatch |
| `references/prompts.md` | template per family, simple task, review, consultation |
| `references/setup.md` | inventory, presets, formation, roles, kit, git |
| `references/papeis.md` | text of the producers' roles (`criar_papel.py`) |
| `references/documentos.md` | board, round, report, context, AGENTS.md/CLAUDE.md |
| `references/uso-geral.md` | non-code work (document, research, personal data, deliverable, design) |
