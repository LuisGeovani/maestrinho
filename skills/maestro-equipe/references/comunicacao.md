# Terminal Communication

Protocol so the dispatch arrives, the producer knows what to do, and the return comes back whole, without spending Maestro's context. Test results backing this: `docs/testes/` in the skill repository.

## 1. Names

- **Your name** for the ask back is whatever appears under `You:` in `maestri list` (e.g., "Claude Code", "Maestro"). Never assume "Maestro". `maestri_batch.py` discovers it automatically.
- **Producer names:** exactly as `maestri list` prints them; from another workspace, `Name @ Workspace`.

## 2. Dispatching

### Plan block

Before the first `### ` section, write this block in every round with authoring:

```
## Plano
Livres: <Terminal> (<family>, <model>), ...             (optional)
Pedido: <1 line>
Tarefas: <ID> (<type>, <terminal>, <family>), ...
Paralelo: <IDs from this round that run together>      (optional)
Sequência: <ID> depois de <ID> porque <reason>         (optional, repeatable)
Única: <reason>                                        (required if the round has 1 authoring section and Tarefas lists only 1 task)
Conjunto: <how the families cooperate: author, reviewer, tester>
```

The batch holds rounds with authoring (IDs without `-R`, `-C<n>`, or `-V<n>`) if they lack a plan. Include every section ID in `Tarefas:`; IDs in `Paralelo:` must be sections of this file on different terminals. `M` or `G` authoring needs `<ID>-R` in `Tarefas:`. Independent steps go to different terminals in the same round; convenience does not justify merging them into one.

The sub-round of a Líder de frente (`<ID>-sub.md`, with authorized budget and team) waives the block: the Lead's dispatch plan applies; Maestro remains responsible for the final cross-family review.

Example, with reviews in a later round:

```
## Plano
Pedido: implement and document the rule.
Tarefas: EX-T1 (autoria, Prisma, Gemini), EX-T2 (autoria, Sol, GPT), EX-T1-R (revisão, Sol, GPT), EX-T2-R (revisão, Prisma, Gemini)
Paralelo: EX-T1, EX-T2
Sequência: EX-T1-R depois de EX-T1 porque revisa a entrega
Sequência: EX-T2-R depois de EX-T2 porque revisa a entrega
Conjunto: Gemini and GPT produce in parallel and review the other family's delivery.
```

Write the dispatch to `.maestri/despachos/<rodada>.md` (Write) or pass it via stdin, and run **in background** using the tool's feature (`run_in_background`), never with `&` in the shell:

```
python <skill>/scripts/maestri_batch.py .maestri/despachos/R03.md
```

Format (plain text; quotes, accents, and `C:\paths` go as-is):

```
## Plano
Pedido: execute the two tasks.
Tarefas: R03-T1 (autoria, Prisma, Gemini), R03-T2 (autoria, Faísca, GPT), R03-T2-R (revisão, Prisma, Gemini)
Paralelo: R03-T1, R03-T2
Sequência: R03-T2-R depois de R03-T2 porque revisa a entrega
Conjunto: Gemini and GPT produce; Gemini reviews GPT's authoring.
### Prisma | R03-T1
Tamanho: P
Roteamento: Hydrogen medium | custo 30 | descartado: Hydrogen low porque exige código N2
<task prompt>
### Faísca | R03-T2
Tamanho: M
Roteamento: Sol medium | custo 120 | descartado: Hydrogen medium porque revisão pede outra família
<task prompt>
```

The script checks that destinations are connected, **waits for each terminal to be ready** (stable screen with prompt box; up to 90 s), creates `.maestri/relatorios/`, appends to each prompt the **report footer** with your real name, builds the JSON with proper escaping, sends with `maestri ask --batch` (splitting large batches due to Windows command-line length limits), and summarizes each return by reading `STATUS` from the report file.

Sections for the same terminal form a queue in file order, with distinct IDs. Other terminals run in parallel.
A `pronto` or `parcial` report releases the next section. Blocked or timeout without a report stops only that queue.
`--espera` applies per queue step. With `--sem-rodape`, use a single section per terminal.

Before sending, the script applies **gates** per section:
- **Balance gate (`RETIDO (equilíbrio)`):** identifies the destination's pool from the formation in `.maestri/equipe.md` (or from the screen footer in Antigravity) and compares it against the loosest eligible paid pool. The gate applies equally to all paid pools (Gemini, GPT, and Claude): a difference of 15 percentage points or more holds the section. To release, start a line in the section itself with `Motivo pool:` followed by the justification on the same line. `OpenCode grátis` always passes; unknown pool or stale reading produces a warning.
- **Cost gate (`RETIDO (custo)`):** reads the required lines `Tamanho: P|M|G` and `Roteamento: <modelo> <effort> | custo <n> | descartado: <par mais barato> porque <motivo>` (`roteamento.md` §4) and holds as `RETIDO (custo)` when **`custo ≥ 100` and a valid justification is missing in the discard field**. At that same threshold, it also holds reasons citing `contexto` or `mesmo terminal` (weak roots: `convenien`, `contexto`, `mesmo terminal`, `cache`) without a real root cause (strong roots: `logica`, `julgamento`, `risco`, `seguranca`, `familia`, `depura`, `integra`, `algoritmo`, `concorr`, `ambig`). The script validates **non-empty text after `descartado:` and after `porque`, inside the same field between `|`** (even on a light model, such as `Hydrogen high` M = 180). To release: split `G` task into `P`/`M` slices, choose a cheaper pair, or fill that field in the `Roteamento:` line explaining which cheaper pair was discarded and why.

Order: veto → balance → unknown model → heavy → cost → split → pronto → plan. `RETIDO (modelo desconhecido)` requires registering weight and tier in the catalog and in the batch list; `RETIDO (pesado)` requires `Pesado: <N3 de risco|Conselho|escalada|MCP Lazy> — <motivo>` for Neon, Opus, Astra, and Fable (escalation after 2 failures at the tier below); A `G` task needs a valid `Indivisível:` reason unless split; numbered items alone do not trigger a split hold; `RETIDO (pronto)` requires non-empty `Pronto quando:`, `Aceite:`, or `Valide com:` per section, except with `--sem-rodape` and already-validated sub-rounds. `Autor:` is only valid in review (`revisor`/`revisora` role or ID `-R`/`-R<n>`); outside it, it produces a warning.

The summary includes `Custo por degrau: básico · intermediário · pesado`: basic = Luna, Haiku, Terra, Flash, free, and Hydrogen low; heavy = Neon, Opus, Astra, and Fable; intermediate = the rest. The log records `degrau`. The summary shows dispatches by family and each confirmed delivery goes into `.maestri/distribuicao.log` (with estimated cost, size, and pool usage). With `--mostrar`, the summary and prompts reflect what would pass the gates, without sending or logging.

Why wait: in tests, dispatching to a terminal that was still opening (right after `recruit` or `--replace`) **lost the Enter** (text stayed stuck in the input box) or **cut off the beginning** of the prompt. If text still stays stuck anyway, the script sends an Enter and waits for the report file. Folder trust prompt on screen: the script does not send and warns.

Never:
- build JSON by hand or pass the prompt as a `maestri ask` argument with a Windows path: the CLI decodes `\n` and `\t` in arguments (`C:\novo` becomes a newline);
- run `maestri ask --raw "/comando"` in Git Bash: Git Bash rewrites `/comando` into a Windows path — always run it in PowerShell;
- treat a single terminal failure as an isolated glitch when `EFFORT pendente ... desconhecido` appears on every terminal of one tool: that means the tool changed its screen/footer format;
- resend a prompt because `ask` took long: run `maestri check "Name"` once and wait.

For N4, the coordinating Maestro checks peer availability and writes one independent briefing per peer at `.maestri/contexto/<ID>-<melchior|balthasar|casper>.md` (`prompts.md` §5). Send `maestri ask "<Par>" "<ID> consulta N4: .maestri/contexto/<ID>-<par>.md"`, with up to 300 s per peer. A peer checks the requester in `diario.jsonl` (`retomar.py`), answers in its own turn read-only, without ask back, response file, dispatch, git or state changes. Record timeouts as `ausente`, not `aprovar`/`rejeitar`, and log the vote via `magi_pedido.py voto`. Late producer notices are logged as `retorno` and reconciled by the current round owner by report path.

## 3. Return: report in file + short notice

Each producer, upon finishing (or blocking):
1. writes the full report to `.maestri/relatorios/<ID>.md` (`TAREFA`, `STATUS`, `ARQUIVOS`, `VALIDACAO`, `PENDENCIAS`, optional `VISAO`);
2. notifies with `maestri ask "<your name>" "<ID> <pronto|parcial|bloqueado>: .maestri/relatorios/<ID>.md"`.

The report footer reinforces that other files may only be written if the dispatch authorizes them. If the footer seems to conflict with the dispatch on what to write, the dispatch governs.

Why like this: the short notice has no inner quotes (PowerShell 5.1 eats quotes from arguments), no backslashes (`\n`/`\t`), and no length to get truncated; the full report stays on disk for the reviewer to read directly and for auditing. The notice resolves the pending `ask` of the batch, so the background notification arrives with the status.

IDs: use a new ID for each fix round (`R03-T1-C1`); continuation after `parcial` uses `<ID>-P1` (then `-P2` etc.), so it is not confused with the previous report.

## 4. Waiting without spending

- Distribution cost summary: `python skills/maestro-equipe/scripts/resumo_custos.py [--desde AAAA-MM-DD] [--rodada PREFIXO]`.
- After dispatching: reply to the user in a few lines and **end the turn**. No polling, no `sleep`, no `maestri check` in a loop.
- **Real-time alerts (watcher):** the batch writes each alert immediately to `.maestri/alertas.log` (`<HH:MM:SS> <rodada> <TIPO> <terminal> <ID>: <detalhe>`, `<rodada>` = dispatch filename without extension; stdin: `stdin-<hora>`). Before launching the batch in background, in Claude Code arm the **Monitor** tool with `python <SKILL>/scripts/vigiar.py <rodada> [--timeout <min>]` (Monitor timeout 30 min; if it expires without `FIM`, re-arm). The watcher displays alerts starting from the last `INICIO` of the round and exits on the first `FIM` after it, even if the batch has already finished. In logs without `INICIO`, it replays alerts after the last historical `FIM` and waits for a new `FIM`. If the expected `FIM` does not arrive, it emits `VIGIA_TIMEOUT` and exits with code 2 after its own timeout (default 60 min). Each displayed line becomes a notification. With no alerts, wait for the batch notification, as before. Events logged before the watcher opens are ignored; an immediate rejection by the batch arrives via the batch's own notification. In a tool without Monitor, read `.maestri/alertas.log` when you receive any notice. Batch thresholds: `--ocioso-min` (default 2) and `--parado-min` (default 10).

| Alert (`alertas.log`) | Meaning | Action |
|---|---|---|
| `INICIO` | start of batch execution, with section count | bounds the execution the watcher tracks |
| `PERMISSAO_PENDENTE` | permission menu the unlocker did not resolve; repeats every 5 min with "ainda pendente há N min" | `maestri check "<terminal>"` and decide per §6 |
| `OCIOSO_SEM_RELATORIO` | prompt ready and screen stable for ≥ `--ocioso-min` after sending, without ID report | `maestri check` once; if still without a report, stop the background batch with `TaskStop` and resend remaining work to working terminals |
| `PARADO` | identical screen for ≥ `--parado-min`, without report or menu (possible hang) | `maestri check`; if hung without a report, stop the background batch with `TaskStop` and resend remaining work to working terminals. If the terminal is truly hung, after stopping the batch replace it with `maestri recruit "<terminal>" --preset P --replace "<terminal>"`. |
| `REINICIADO` / `ERRO` | batch cases, now in real time | handle as in the table below |
| `FIM` | last line of the round, with count `pronto/parcial/bloqueado/sem relatório` | `vigiar.py` exits; read the batch summary |

- When the background notification arrives, read only the script summary. Cases:

| The summary says | Action |
|---|---|
| `pronto` / `parcial` (+ `veredito` in review) | read the report (only what is needed to decide) |
| `bloqueado` | read the reason in the report; producer who received a truncated or vague dispatch reports `bloqueado`: resend complete |
| `RETIDO (equilíbrio)` | reroute to a looser pool or justify the destination in `Motivo pool:`. In review, `Autor: <Terminal>` or `Ciclo direto: <Terminal>` excludes the author's family pools from comparison |
| `RETIDO (custo)` | split the task (if `Tamanho: G`), pick a cheaper model × effort pair, or fill in the `Roteamento:` line a field between `|` with non-empty text after `descartado:` and after `porque` (`custo ≥ 100` requires justification) |
| `RETIDO (modelo desconhecido)` | register weight and tier in `references/modelos.md` and in the `maestri_batch.py` list. |
| `RETIDO (pesado)` | use intermediate tier or declare `Pesado: <categoria> — <motivo>`; escalation after 2 failures at the tier below. |
| warning: approved role folder trust | normal on the 1st time for each Antigravity/Codex terminal; nothing to do |
| `NÃO ENVIADO`, folder trust outside `.maestri/roles` | check with `maestri check`; approve only if the folder belongs to the project and run the dispatch again just for it |
| report OLDER than this dispatch | producer did not write the new one: `maestri check "Name"` once; use a new ID per round |
| `PERMISSAO aprovado/negado: <terminal>: <comando>` | the batch sent the single-use or deny option. Check `.maestri/permissoes.log` to see the decision |
| `PERMISSAO pendente: <terminal>: <comando>` or `PENDENTE, pedido de permissão` | check the screen with `maestri check "Name"` and decide per §6. If key delivery was indeterminate, confirm state before trying again |
| `REINICIADO: <terminal>` | without a new report, the batch resends the original dispatch with a warning once. If another startup banner appears after the terminal resumes work or changes version, check the screen and progress before rerouting |
| finished without report (screen shows something else, e.g., user command) | the dispatch was lost: check with `git status` that nothing changed and resend |
| `CANAL estourou teto` / `CANAL sem resposta` / `ciclo direto sem acordo` (report `bloqueado`, §9) | the producer escalated: read the reason and conversation in `.maestri/conversas/<ID>.md`; reply yourself, adjust the dispatch (new `Canais:` line), or decide between views. Do not reopen the channel without a new dispatch |
| ERRO / no response in N min | `maestri check "Name"`; if hung, `maestri recruit "Name" --preset P --replace "Name"` and resend |

- Notices arriving while you are busy are queued and enter as new messages.
- On resumption, the previous batch automatically ends waiting for the section when a new report `<ID>-C<n>.md` arrives or another batch takes over the same terminal.
- If you need to wait for something outside the batch, wait for the **file** (`.maestri/relatorios/<ID>.md`), never for text on the terminal screen: the screen scrolls and the text disappears.

## 5. Asking the user

- **With a task in progress, do not open a question dialog (AskUserQuestion):** a terminal's notice is typed into your terminal and may answer or close the dialog. Ask the question in text, at the end of your reply, and continue only what does not depend on it.
- With nothing in progress, the dialog is the best way (recommended option first).

## 6. Producer permissions

- **Approve (once):** reading; editing and commands inside the task's folders; build, test, lint; the producer's own `maestri ask` notice; dependency the task requested that exists in the official registry.
- **Deny:** writing outside scope; Git write operations by a producer (including commit and push); unrequested package or `npx`; real `.env`, keys, credentials; network to unknown destination; destructive command; global config change; computer control.
- Read-only `gh` (checks, view, status) is allowed when the dispatch authorizes it; `gh pr create` only if the dispatch says the user authorized that PR and the branch was already pushed by Maestro.
- When in doubt, ask the user. "Always allow" only for safe, repeated patterns.

### Batch unlocker

While waiting for reports, the batch polls screens every 30 s. It recognizes shell menus per tool, requires the full command on one line, and applies the allowlist and deny from `configurar_antigravity.py`. Deny takes precedence. For Git, the `-C ../../..` case (root from the role folder) is evaluated as the equivalent command at root. Ambiguous commands, shell grouping, or commands outside the lists stay pending. The batch sends at most one key per visible prompt and logs UTC time, terminal, command, and decision to `.maestri/permissoes.log` (JSON per line).

| Tool | Shell prompt the batch looks for | Single-use / deny key |
|---|---|---|
| Antigravity | numbered shell menu outside sandbox, such as “Run this command outside the sandbox?” [unconfirmed] | option number for “Allow once” (normally `1`) / number for “Deny”, when visible [text unconfirmed] |
| Codex | “Would you like to run the following command?”, “Allow this command”, or “Approve this command” [unconfirmed] | shortcut shown on “Yes, proceed” or “Allow once” / shortcut shown on “No” or “Deny” (`esc` becomes `\e`) [unconfirmed] |
| Claude Code | “Do you want to proceed?” followed by numbered menu [unconfirmed] | number for “Yes” or “Allow once” / number for “No” or “Deny” [unconfirmed] |
| Other or unknown | signal of permission request, tool/MCP, or file access | manual handling after `PERMISSAO pendente` |

### Permissions in Antigravity (`agy`)

- `PERMISSAO_PENDENTE` arrives in real time via `vigiar.py` (§4); do not wait for the final summary to unlock.
- `agy` asks permission for almost everything: MCP tool, reading/accessing files outside the role folder, and commands outside the sandbox.
- There is no "approve all" mode: `shift+tab` only cycles `auto → plan → default → accept-edits`.
- When receiving `PERMISSAO pendente`, Maestro can check the menu with `maestri check "<name>"` and decide what to approve in scope:
  - **Tool / MCP (read):** `maestri ask "<name>" --raw "2"` (always in this conversation) or `"3"` (persist in settings).
  - **Tool that writes to external service** (e.g., edit design in Canva, publish): prefer `"2"` (only in this conversation).
  - **File access outside folder:** `maestri ask "<name>" --raw "1"`.
  - **Shell command outside sandbox** (`curl`, `python`, PowerShell authorized in scope): `maestri ask "<name>" --raw "1"` (once) or `"2"` (always in this conversation, if the menu offers it; confirm the option number on screen).
- Antigravity terminals are authorized to run outside the sandbox for commands in the dispatch scope; do not treat as a violation.

## 7. Maestri notes as a board

- Round board: `maestri note create --name "Quadro RNN" --stack "Rodadas"`; **only Maestro writes** (`maestri note edit`), from the reports. Template in `documentos.md`.
- Large and stable brief (contract, decisions): dedicated note, locked by the user, and the dispatch cites the note name (the producer must be connected to it: `maestri connect "Brief" "Name"`).

## 8. When Maestri fails

- Any connection or pipe error: `maestri debug` first.
- An agent in an unloaded floor or workspace is woken by `ask`; if it says it is still starting, the script resends once.
- Terminal that dropped back to shell after a tool update: `maestri recruit "Name" --preset P --replace "Name"` (keeps role, connections, and position; history is lost, so resend context).
- Claude Code's auto-mode classifier may block `recruit --replace`, `git commit`, or `push` from Maestro: explain to the user and ask them to approve or run it.

## 9. Channels between producers (Default direct cycle on small fix; limited consultation)

### Workstream lead (L1–L3)

**L1 — Maestro's dispatch:** the optional line `Equipe: <T1>, <T2>[, ...] | orçamento <n>` makes the destination a Lead. The batch checks each member in `maestri list` and the Lead at the intermediate tier (Hydrogen medium/high, Argon, Sol, Sonnet); basic or heavy produces `NÃO ENVIADO` with reason. Connects Lead↔each member via the channels function and logs to `.maestri/canais.log`; writes or updates `.maestri/lideres.json` by Lead name: `{"id": "<ID>", "equipe": ["<T1>", "<T2>"], "orcamento": <n>, "criado": "<UTC ISO>"}`.

The `LÍDER DE FRENTE` footer instructs to read the necessary code; write `.maestri/despachos/<ID>-sub.md` in the PACIF template with `Tamanho:`, `Roteamento:`, and `Pronto quando:` per slice, sliced by workstream and deliverable (one section per producer and per workstream; never merge distinct workstreams such as "front and doc" into the same block), only for the team and at the lowest fit tier; run `python <caminho absoluto do maestri_batch.py> .maestri/despachos/<ID>-sub.md` in background and wait for notices; validate each slice by command or test without re-reading the diff line by line and resend fixes as `<fatia>-C1` sections in a new version of the same `.maestri/despachos/<ID>-sub.md`, to the same team and within budget; the Lead does not use `Ciclo direto:`. Never git, recruit, connect, or heavy model; sum of costs ≤ budget. At the end write ONE report to Maestro with table slice → terminal → cost → status; exceeded budget or impasse requires `STATUS: bloqueado`. Maestro dispatches the final cross-family review (family ≠ Lead and ≠ workers when applicable) and commits.

**L2 — sub-round:** if `You:` in `maestri list` does not have `maestro: true`, the batch requires an entry in `lideres.json` for that name and a file `<ID>-sub.md` with the entry's ID. Each section may only have a team member as destination; anything else produces `NÃO ENVIADO`. `Equipe:` inside the sub-round is forbidden (`NÃO ENVIADO`). Each section stays at most at the intermediate tier: heavy produces `RETIDO (pesado)` even with `Pesado:`. Sum accumulated costs in section order; the first one exceeding budget and all following become `RETIDO (orçamento): <soma>/<orçamento>`. The other gates apply equally, except the plan block which is waived in this sub-round.

**L3 — Maestro's batch unlocker:** shell request from the Lead for `python ...maestri_batch.py .maestri/despachos/<ID>-sub.md`, with script path ending in `scripts/maestri_batch.py`, is only approved if `lideres.json` has that Lead with that ID. Another file, another terminal, or missing entry is denied and logged; `maestri connect`, `recruit`, and write git coming from the Lead remain denied.

`Equipe:` is not `Ciclo direto:`. Batch delegation to the team is the specific exception for `Equipe:`; it does not broaden the consultation channels below nor authorize the Lead to connect terminals.

For any task, slices with mutually authorized `Canais:` may coordinate directly and deliver one integrated result (`Integra: <IDs>`) or partial results to the Maestro, as the dispatch specifies.

**Direct correction cycle as default on small fix:** low-risk N1/N2 review with size P findings goes out with `Ciclo direto:` enabled; reviewer and author do 1 `-C1` cycle and the verdict arrives verified. Maestro steps in if there is disagreement, `-C2`, or risk. `Canais:` for the author to ask a fact from the Batedor allows at most 2 messages, logged in the report. No free chat: it costs both contexts, interrupts the other terminal, and can create an unarbitrated, unlogged agreement. Maestro decides, integrates, and commits; consultation replies are read-only and do not change scope or contract.

**How it turns on:** the dispatch has the line `Canais: <Par> (<motivo>)[, <Par2> (<motivo>)] | max <n>` (`max` up to 2 questions per task; `prompts.md` §0). Without these lines, default channels apply; `Equipe:` authorizes only the specific Lead delegation above.

**Confirmed facts (tests CAN-T1, T2, T2b):**
- Without `maestri connect "A" "B"`, `maestri ask` from producer to producer fails immediately (`No connection to 'X'. Connect terminals first in the canvas.`, exit 1): **the connection is the access control**.
- With a connection, `maestri ask "Par" "text"` **blocks** until the peer replies (idle peer: ~9 s; busy peer: ~123 s).
- Busy peer: the message **is queued** and delivered after the current command or turn; it neither interrupts nor gets lost.
- If the peer replies with another `maestri ask` instead of replying in the turn, the reply arrives at the requester as a new prompt: **behavior to avoid**.

**Protocol (consultation):**
1. The requester writes the question to `.maestri/conversas/<ID>.md` (template in `documentos.md`) and runs, with a **300 s** limit: `maestri ask "<Par>" "<ID> pergunta: .maestri/conversas/<ID>.md"` (no inner quotes or backslashes).
2. The peer reads the file, writes the answer to the **same file**, and **replies in its own turn** with a short line (`<ID> respondido`). **Never** replies with another `maestri ask`.
3. The requester reads the answer in the file and continues the task.

**Single direction:** the consumer asks the owner (contract, mapped fact); the owner never asks back.

**Forbidden on the channel:** requesting new work, changing scope or contract, git, recruiting, `connect`, secrets, and talking to anyone not on the `Canais:`/`Ciclo direto:` line.

**Direct correction cycle (review only):** with `Ciclo direto: <Autor>` in the reviewer's dispatch, **1 cycle** applies — the author's original dispatch (or the fix) must also authorize the cycle with `Ciclo direto: <Revisor>` and `Canais:`; without this, the author only replies in read-only mode. The reviewer sends findings to the author over the channel; the author fixes as `<ID da tarefa do autor>-C1` (the batch strips the `-R` or `-R<n>` review suffix) and replies in the turn; the reviewer checks and **only then** writes the verdict to Maestro. Use `Papel e limites: revisor, N1 de risco baixo` or `Papel e limites: revisor, N2 de risco baixo`. The batch also accepts `Risco: baixo` on its own line with `revisor` and N1/N2 in `Papel e limites:`. N2 de risco alto and N3 follow `-V1` mediated by Maestro (`fluxos.md`).

**Escalate to Maestro** (report `STATUS: bloqueado`, as today, with the reason on the first line of `PENDENCIAS`): `CANAL estourou teto` (exceeded `max`), `CANAL sem resposta` (300 s with no return), `ciclo direto sem acordo` (disagreement after 1 cycle), or need to change scope. The producer does not insist or try another path.

**Connection by the batch:** before sending, `maestri_batch.py` runs `maestri connect` only for the declared pairs and logs in `.maestri/canais.log` whether each link was created or already existed. Maestro delegates connection to the batch. The current CLI does not offer disconnection. The summary lists new links, which remain on the canvas and can be removed manually. The producer's report logs usage in the `CONVERSAS` section (`documentos.md`).
