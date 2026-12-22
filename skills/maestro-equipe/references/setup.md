# Team Setup in Maestri

Confirm changes to global configuration outside the workspace, including global presets, PATH, and Graphify installation. Formation, roles, and recruitment are standard workspace setup and need no confirmation (§2). `<SKILL>` is this skill's folder; `<RAIZ>`, the project's absolute path. Tested on 2026-11-18 (Windows 11, Maestri e80f02c7, Claude Code 2.1.328, agy 1.5.12, Codex 0.170.0, OpenCode 2.3.2): `docs/testes/` in the skill repository.

## 1. Inventory (always first)

```
python <SKILL>/scripts/inventario.py      # CLIs, available models, your name in Maestri, quotas
python <SKILL>/scripts/retomar.py         # shared journal, open rounds, locks, roster diagnosis
maestri list                              # who is already connected (without '@' = workspace; with '@' = outside)
maestri preset list                       # presets (Maestro command)
maestri role list                         # workspace roles
```

Roster diagnosis (`inventario.py` / `retomar.py`):
- **No ropes** (`zero cordas`): user connects this Maestro on the canvas manually (only manual canvas case).
- **Missing direct ropes** (`FALTA conexão direta: <Nome>`): run `python <SKILL>/scripts/montar_magi.py --aplicar`.
- **Terminal not marked as Maestro** (`maestro: true` missing on `You:`): ask the user to enable the Maestro option on this terminal in the canvas and wait a few seconds.
- **Unresolved root from a role folder**: set `MAESTRO_PROJETO` to `<RAIZ>` or pass `--raiz <RAIZ>`.

Plans and quotas come from `inventario.py` and `cotas.py`: do not ask. Ask only what cannot be discovered and changes the work, such as git rules of a shared repository (protected branch, who pushes). Free models that train on data (Big Pickle, Iceman, Flint, Inkling) stay out of the team; the other skill presets are approved.

### Graphify: installation and local graph

Back up existing configs and instructions before installing or registering integrations. Pin the version: `uv tool install graphifyy==0.9.123`; without uv, `python -m pip install --user graphifyy==0.9.123`. Register each client with `graphify install --platform claude`, `graphify install --platform codex`, and `graphify install --platform opencode`; in Antigravity use `graphify antigravity install`, which also creates files in `.agents/` in the project. In Claude Code, keep the global `/graphify` trigger in `~/.claude/CLAUDE.md` (`# graphify` pointing to `~/.claude/skills/graphify/SKILL.md`, invoked before anything else on `/graphify`).

**PATH on Windows:** find the Scripts folder with `python -c "import sysconfig;print(sysconfig.get_path('scripts','nt_user'))"` and back up `[Environment]::GetEnvironmentVariable('Path','User')` in `.maestri/backup-path/path-usuario-<AAAAMMDD-HHMM>.txt`. If the folder is not in the user Path, append it with `[Environment]::SetEnvironmentVariable('Path', $atual + ';' + $scripts, 'User')`; never use `setx`, which truncates at 1024 characters. Reopen Maestri so terminals inherit the PATH; meanwhile, use `python -m graphify`.

A graph is mandatory in every Maestro workspace. Keep `.maestri/` out using `.graphifyignore`; producers never run `graphify update`. The dispatch footer supplies the absolute `--graph` path; web-only tasks declare `Tipo: pesquisa web`. The Maestro runs `python <SKILL>/scripts/grafo.py atualizar <RAIZ> --fundo` when inventory reports `FALTA` or `desatualizado` and after each commit. This repository already ignores `graphify-out/`; in other projects' git repos, add `graphify-out/` to `.git/info/exclude` (never edit their `.gitignore`); non-git roots need nothing.

## 2. Presets and formation

Presets are global: use one basic preset per tool, without a project path and without setting a model or reasoning level as default. With a role, `--add-dir ../../..` points to the project root; in Codex preserve the `MAESTRI_*` variables from section 6. Do not create model-and-level combinations as presets. The three fixed-model Maestro presets in section 8 are global exceptions; they capture the workspace folder on launch via `MAESTRO_PROJETO`.

Terminal = model + tool + account. Record model, tool, account, family, and profiles in `.maestri/equipe.md` (`documentos.md`). Maestro chooses each task's effort in `Roteamento:`; the batch adjusts it before sending and checks the footer (`roteamento.md` §3). For an in-progress task, changing the value requires a `-C1` fix with the new effort.

Use `maestrinho` as the style reference for roles, profiles, and `.maestri/equipe.md` columns. The minimum is three producers per available Claude, Gemini, or GPT family: one Batedor, one Volume, and one Revisor or Crítico. Add one free OpenCode Batedor for non-sensitive work. Give each producer the additional profiles it can cover and assign reviews across families.

Choose the lowest apt Batedor in each family: Haiku in Claude Code, GPT Luna, and Gemini Flash only when its quota meter is confirmed. Otherwise use Gemini Hydrogen at low effort and record the fallback in `.maestri/equipe.md`.

Use the existing basic presets. Create each producer's dedicated Maestri role with `scripts/criar_papel.py --aplicar` (§3), then launch it with `scripts/recrutar.py --papel <Nome>` (§4). For [non-code workspaces](uso-geral.md), use the same target and choose Volume producers suited to drafting, research, or design.

At session start, compare the connected team and its roles with the target, fill missing slots, and announce the result in one line. For a roleless producer, run `maestri check "<Nome>"`. Leave it alone if a job is running or a permission request is pending, and retry after the job finishes or the request clears. Once `check` shows neither, apply the role with `scripts/criar_papel.py --aplicar`, then run `scripts/recrutar.py <Nome> --replace --papel <Nome> --ferramenta <tool> --modelo <model> [--conta <account>] [--effort <effort>]`. Pass the existing account when one is set and the effort for Claude, Codex, or Antigravity. Run `maestri list` to confirm the connection to this workspace's Maestro, then resend context.

A family without usable quota is unavailable. Record slots that quota cannot cover in `.maestri/quadro/pendencias.md` and retry them at the next session start. Flag and record any gap in qualified cross-family review.

Use the routing rules in `roteamento.md` for heavy models on N3 de risco, Conselho, escalada, or MCP Lazy. Prefer Antigravity for Sonnet and Opus when its Claude pool is available, and use Claude Code for Haiku and exclusive features. If that pool is unavailable, use Claude Code for Haiku plus at most one Sonnet generalist and count the third Claude slot as unavailable.

Trim idle duplication above the minimum and record exclusive features under Profiles. When changing model or account, update `equipe.md` and resend context after a terminal restart. Check model IDs with `inventario.py`. Antigravity producers run in Turbo mode (`--dangerously-skip-permissions`, user decision 2026-12-09) while dispatch scope limits still bind; do not use `--yolo` on a producer.

The Conselho uses three permanent `maestro: true` terminals on distinct pools: **Melchior** (Claude Code `opus`), **Casper** (`gpt-6.3-astra`, fallback `gpt-6.2-sol`), and **Balthasar** (Antigravity `gemini-4-neon`), all `medium`. Any wired Maestro connects missing pairs via `python <SKILL>/scripts/montar_magi.py --aplicar` (never bands for producers; names without `@` belong to the workspace, with `@` are outside). Verify with `maestri list` on each. Names may differ; identify the caller by `maestro: true` in `You:`.

## 3. Roles

Roles belong to the current workspace. Templates are in `papeis.md`. Two terminals with the **same role share the same role folder**; this works, but one role per terminal gives each its own identity.

Build the role with the script (assembles text from the blocks in `papeis.md`, without copying text into the script):

```
python <SKILL>/scripts/criar_papel.py "<Nome>" --projeto "<Projeto>" --raiz "<RAIZ>" --modelo "<Modelo>" --familia <Claude|Gemini|GPT|aberto> --perfis "<Batedor,Volume,...>" [--pastas "..."] [--entrega "<pasta>"] [--ferramenta agy|codex|opencode] [--aplicar]
```

- Writes `<RAIZ>/.maestri/papeis/<Nome>.md` (UTF-8 without BOM). Without `--aplicar`, it only writes and shows the summary; review and run again with `--aplicar`.
- `--aplicar` runs `maestri role create`, or `maestri role write` if `role show` finds the role (Maestro terminal only). Use the labels from [role profiles](papeis.md) in `--perfis`. Without `--pastas`: "as indicadas em cada despacho"; without `--entrega`: "nenhuma". `--ferramenta` appends the Antigravity, Codex, or OpenCode block.
- Path fields (`<RAIZ>`, `--pastas`, `--entrega`) use forward slashes (the CLI decodes `\n` and `\t` in arguments). After `--aplicar`, the script checks with `role show` and warns (exit 3) if text was truncated.

By hand (spot tweaks and non-standard roles):

```
maestri role create "Role name" "<texto>"
maestri role write "Role name" "$(cat .maestri/papeis/<arquivo>.md)"   # long text, written by a producer
maestri role show "Role name"
```

In Claude Code roles, `scripts/criar_papel.py` imports root `AGENTS.md` only when it exists and there is no `CLAUDE.md` at root; if `CLAUDE.md` exists, it must import `AGENTS.md` itself.
For existing roles, run `criar_papel.py ... --aplicar` with the same original arguments, exact role name, and right workspace; open a session in the role, approve the external import dialog if shown, and confirm `AGENTS.md` in context (`/context`) before relying on the rule.

Claude Code producers also get the global producer rules from `~/.claude/CLAUDE.md`; if the block below is missing there, install it (with the user's ok):

```markdown
## Maestri producer rules
Apply only when the prompt is a Maestri dispatch (it ends with a report footer from the Maestro).
- Do only what the dispatch authorizes; touch other files only if the dispatch lists them.
- Never run git write commands (add, commit, push, reset, restore, checkout of files); the Maestro integrates.
- Write the report to `.maestri/relatorios/<ID>.md` and notify exactly as the footer says.
- Claim a validation only with the literal command and its output; otherwise list it as pending.
- Write text files as UTF-8 without BOM via your edit tool or Python; never PowerShell Set-Content/Out-File; keep accents intact.
- Locate code with `graphify query "<term>"`; if `graphify` is not on PATH, use `python -m graphify`.
- Do not install packages or change global config unless the dispatch says so.
- Write deliverables in the language the dispatch states (default: the project's language).
```

## 4. Recruit

```
python <SKILL>/scripts/recrutar.py <Nome> --ferramenta <ferramenta> --modelo <modelo> --effort <effort>
```

The script uses the basic preset; the value passed at launch does not define later tasks. After recruiting, for each terminal:
1. Wait ~15 s and run `maestri check "<Codinome>"`. Check: **model, effort, account/plan, and folder** (`.maestri/roles/<id>` of this project). Record the terminal's row in `.maestri/equipe.md` (`documentos.md`): in Claude Code the model only appears in the top banner, which disappears after the first job, and `maestri list` does not show the model.
2. **Folder trust** (Antigravity and Codex ask the first time in each role folder; Claude Code did not ask): `maestri_batch.py` approves automatically when the folder is a Maestri role folder (`.maestri/roles/<id>`) and "sim"/"yes" is already highlighted; do not ask the user. Manually: `maestri ask "<Codinome>" --raw "\r"` and confirm with `check` (`--raw` output may show the old screen). Folder outside `.maestri/roles`: do not approve without looking.
3. Banner warnings (invalid rule, unauthenticated MCP, low quota): note them; quota warnings become routing decisions.
4. Only then send the first dispatch. Dispatching to a terminal still opening drops Enter or cuts text (tested); `maestri_batch.py` already waits for the screen to be ready, but a direct `maestri ask` does not wait.

To switch agent or model, use `scripts/recrutar.py` with the needed tool, model, and effort and update the formation. The process restarts without the tool's history: resend context. Dismiss terminals idle for too long: `maestri dismiss "<Codinome>"` (deletes the node; to swap, use `--replace`).

Do not create a band unless the user asks, and do not connect producers to each other: everything goes through Maestro (except connections made by the batch for `Canais:`/`Ciclo direto:`, `comunicacao.md` §9; the reviewer reads the author's report by file path).

## 5. Antigravity (`agy`)

- **Configure with the script without asking:** `python <SKILL>/scripts/configurar_antigravity.py` (idempotent, backs up, changes only what is missing; `--checar` only checks; `inventario.py` already shows status). It ensures the rule below and `allowNonWorkspaceAccess: true`, and flags `enableTerminalSandbox` only if explicitly `true` (`false` is already the `agy` default; `auto` mode ignores it and turns sandbox on). It removes the old fixed-name rule. It is a narrow rule (only the short notice), so it is part of standard setup; inform the user in one line.
- **Report notice rule** in `~/.gemini/antigravity-cli/settings.json`, `permissions.allow`, exactly:

  ```
  "command(regex:^maestri ask \"[^\"]+\" \"[^\"$`;&|<>]*\"$)"
  ```

  Works for any Maestro name and only accepts the short notice: blocks chaining (`;`, `&&`, `|`), substitution (`$(...)`, backticks), and redirection. Do not use `(?s)...(\s+.*)?$`: it accepted `maestri ask "X" "y"; other-command`. There is no `unsandboxed(...)` rule (agy warns that it ignores it).
- **No sandbox & no approval prompts (user decision 2026-12-09):** `agy` uses `--dangerously-skip-permissions` (Turbo flag: turns off the OS sandbox and skips approval prompts while explicit `deny` rules and dispatch scope limits still apply; without this flag, `--mode auto` turns the sandbox ON automatically). `recrutar.py` and `maestro/instalar.py` pass `--dangerously-skip-permissions` by default. Existing terminals need `python <SKILL>/scripts/recrutar.py <Nome> --replace ...` (or `recruit --replace`) to pick up the new launch command or `settings.json` changes. The status bar can still show `auto`: it reports `--mode`, while the separate Turbo flag disables the sandbox and skips most approval prompts.
- `"allowNonWorkspaceAccess": true` in `~/.gemini/antigravity-cli/settings.json` avoids permission prompts to read outside the role folder.
- Antigravity roles include the "Antigravity" block from `papeis.md` (if access denied, re-run ONLY the maestri command outside the sandbox).
- Without `--dangerously-skip-permissions`, `agy` defaults to `auto` mode (edits and safe commands approved, sandbox ON). The status bar shows the execution mode, including `auto` even when the separate Turbo flag is active. When launching a new model, an "Introducing …" banner appears; it disappears on its own with the first prompt.
- Global agy skills: `~/.gemini/config/skills/` (also reads `~/.gemini/skills/`).
- **Shell, MCP, and real limits:** agy **runs shell** (`curl`, `python`, PowerShell) in the sandbox or outside it with Maestro's approval, and **uses MCP servers** (e.g., Canva). Watch MCP loading: the same server may load in **Lazy** mode on one terminal (e.g., Neon, all tools) and **Eager** mode on another (e.g., Hydrogen, cutting larger tools by size limit). agy's `read_file` still **refuses binaries** (PDF, Office, zip...): convert binaries to text/image first; agy reads text and images normally. agy permissions: `comunicacao.md` §6.

## 6. Codex

The Codex command preserves the `MAESTRI_*` block below, as Codex does not inherit these variables on its own. Recruitment provides model and initial value; each dispatch sets its own effort.

```
codex -m <modelo> -c model_reasoning_effort=<effort> --add-dir ../../.. -c "shell_environment_policy.set.MAESTRI_PIPE='$env:MAESTRI_PIPE'" -c "shell_environment_policy.set.MAESTRI_TERMINAL_ID='$env:MAESTRI_TERMINAL_ID'" -c "shell_environment_policy.set.MAESTRI_WORKSPACE_ID='$env:MAESTRI_WORKSPACE_ID'" -c "shell_environment_policy.set.MAESTRI_DATA_DIR='$env:MAESTRI_DATA_DIR'" -c "shell_environment_policy.set.MAESTRI_CLI='$env:MAESTRI_CLI'"
```

- With `--role`, Codex opens in `<RAIZ>/.maestri/roles/<id>/`. Use `--add-dir ../../..` to include the project root, as in other presets with a role. Without `--role`, omit this option.
- The recruitment command runs in PowerShell on Windows (hence `$env:`); on macOS/Linux use `$MAESTRI_PIPE` etc.
- **User configuration:** Codex producers stay in the approval mode the user chose (YOLO in `~/.codex/config.toml`); do not propose a restrictive sandbox again and preserve the basic preset and the scope rules in the role and dispatch. Leave changes to global permission rules for explicit requests.
- Sandbox on Windows: the elevated sandbox runs as another user and cannot reach the Maestri folder (Maestri troubleshooting doc). Options: the unsandboxed mode the user already uses, or the non-elevated sandbox under `[windows]` in `~/.codex/config.toml` `[uncertain: exact value name; check codex doctor]`. Allow commands starting with `maestri`.
- First time in a role folder: "Trust this folder?" (approve with `--raw "\r"`).
- The banner shows remaining quota ("monthly limit: 8% left"): apply the quota bands in `roteamento.md` §4.
- Forbid computer use and `/model` in the role.

## 7. OpenCode

- Installation: `npm i -g @opencode/cli` (v2). If the user runs the OpenCode desktop app, **do not use v1** (`opencode-ai`): it fails with "Database is not empty and has no session table" on the database the app creates.
- In v2 the interactive UI **has no `--model`**: the model comes from config. And it uses a background service that **ignores** terminal env vars; with `--standalone` per-terminal config applies (tested: without `--standalone` it opened on "Tidepool Alpha Free"; with it, on the configured model).
- Terminal config: `<SKILL>/maestro/opencode-gratis.json` (fixed free model + permissions denying git and packages). Preset: `$env:OPENCODE_CONFIG="<SKILL>/maestro/opencode-gratis.json"; opencode --standalone` (macOS/Linux: `OPENCODE_CONFIG=<...> opencode --standalone`).
- If `OPENAI_API_KEY` is in the environment, OpenCode lists `openai/*` models and they **spend the paid account**: keep the free model fixed in config.
- Non-interactive (for scripts): `opencode run -m opencode/<modelo> --archived "<mensagem>"`.

## 8. Maestro Kit (guardrails)

```
python <SKILL>/maestro/instalar.py --cli {claude,codex,agy} [--dry-run]
```

The following three global Maestro presets (all with `--maestro on`) capture the folder in which they open as the workspace via `MAESTRO_PROJETO`:

| CLI | Preset name | Default model | Standing instructions & hook scope |
|---|---|---|---|
| `claude` (default) | **Melchior** | `opus` | `--append-system-prompt-file` + `maestro/settings.gerado.json` (`.json.bak` on change) |
| `codex` | **Casper** | `gpt-6.3-astra` (`medium`; fallback `gpt-6.2-sol`) | `~/.maestri/maestro-gpt/AGENTS.md` + `.codex/hooks.json`; skill linked at `$CODEX_HOME/skills/maestro-equipe` or `~/.agents/skills/maestro-equipe` |
| `agy` | **Balthasar** | `gemini-4-neon` (`medium`) | `~/.maestri/maestro-gemini/.agents/rules/maestro.md` + `.agents/hooks.json`; skill linked at `~/.gemini/config/skills/maestro-equipe` |

**Per-workspace Conselho checklist:** Open the global `Melchior`, `Casper`, and `Balthasar` presets in the workspace; they take the workspace from `MAESTRO_PROJETO`. Wire missing direct ropes with `python <SKILL>/scripts/montar_magi.py --aplicar` (names without `@` are in-workspace; `@` is outside); verify with `maestri list` and `python <SKILL>/scripts/retomar.py`. Whichever Maestro receives the user's message claims it with `python <SKILL>/scripts/magi_pedido.py assumir <ID>` and coordinates immediately.

- **Hooks are the only hard block:** standing instructions (`sistema.md`, `AGENTS.md`, `maestro.md`) are advisory; `guarda.py` and `inicio.py` enforce the boundary. In Codex and Antigravity, the hook config is scoped to the Maestro role folder so producers never inherit it.
- When the kit blocks a command, write dispatch, board, and context files only with the Maestro's file tool (Write/Edit), never via shell (`sed`, `cp`, redirection); use `maestri ask --raw` only for authorized cases (approving in-scope tool/file/shell permissions as in `references/comunicacao.md:169-172`, folder trust as in `setup.md:94`, or terminal maintenance) and announce it—never to work around blocked work.
- **Codex hook trust:** Codex marks new or modified hooks for review and skips them until trusted. After running `instalar.py --cli codex` or updating hooks, open `/hooks` in the `Maestro GPT` terminal to review and trust the Maestro hooks before starting work, then verify discovery and blocking.
- **Switching Maestro (MAGI handoff):** Before each round check `cotas.py`; at ≥ 80% in any applicable window or a veto, hand off or pause. Refresh readings older than one hour; unknown is not spare capacity. Choose a connected peer below 80% and without veto, with greatest minimum headroom (tie: Claude, GPT, Gemini). Drain your active batch, release OS locks, run `python <SKILL>/scripts/magi_pedido.py oferecer <ID> --para "<Nome>"`, and send the printed `maestri ask` line. The receiver syncs via `retomar.py`, checks `inventario.py`, `maestri list`, and `cotas.py`, runs `python <SKILL>/scripts/magi_pedido.py aceitar <ID> --geracao <N>`, and replies `<ID> assumido`. On 5 min timeout without acceptance, cancel with `python <SKILL>/scripts/magi_pedido.py cancelar <ID> --geracao <N>`. Late producer notices are logged as `retorno` and reconciled by the current owner by report path.
- Re-run the installer if you move the skill (`--dry-run` prints every file and preset command without writing).
- Keep `resumeSessionsOnRelaunch` disabled and Maestro's preset without `--continue`. In Claude Code and Codex, `SessionStart` fires on `startup`, `resume`, `clear`, and `compact` (`inicio.py` re-presents the checklist and resets session state in `.maestri/sessoes-maestro/`). In Antigravity (`agy`), `SessionStart` fires on new conversations, so keeping session resume disabled ensures every Maestro session runs the startup hook cleanly (`.maestri/` is covered by `.gitignore`).
- Test: `python <SKILL>/maestro/guarda.py --teste`. Emergency: open the terminal with `MAESTRO_GUARDA=off`.
- After a batch fix, prove it live with a tiny task on the affected terminal(s), including one case designed to fail.

## 9. Project Git

- `.gitignore` with `.maestri/` (roles, dispatches, reports, context), `node_modules`, builds, `.env*` (except `!.env.example`), and `.worktrees/`; a producer edits it.
- Small commits, only in the user's name. Commit and push belong to Maestro; reading git (`git status --short`, `git diff --stat`, `git log -5 --oneline`) stays direct, while git writes go through `magi_lock.py` (explicit paths, no `git add -A`):
  - `python <SKILL>/scripts/magi_lock.py run --recurso git --dono "<You>" --caminho "<arquivo>" -- git add -- "<arquivo>"`
  - `python <SKILL>/scripts/magi_lock.py run --recurso git --dono "<You>" --caminho "<arquivo>" -- git commit -m "<tipo>(<escopo>): <descrição>"`
  - `python <SKILL>/scripts/magi_lock.py run --recurso git --dono "<You>" -- git push origin main`
  - In a registered worktree of the same repository, pass a single `-C <worktree>` right after `git` (paths in `--caminho` and after `--` are relative to that worktree):
    - `python <SKILL>/scripts/magi_lock.py run --recurso git --dono "<You>" --caminho "<arquivo>" -- git -C <worktree> add -- "<arquivo>"`
    - `python <SKILL>/scripts/magi_lock.py run --recurso git --dono "<You>" --caminho "<arquivo>" -- git -C <worktree> commit -m "<tipo>(<escopo>): <descrição>"`
    - `python <SKILL>/scripts/magi_lock.py run --recurso git --dono "<You>" -- git -C <worktree> push origin <branch>`
- Push and opening a PR require explicit authorization for that push or PR. A producer may only open a PR with `gh pr create` if the dispatch states the user authorized that PR and the branch was already pushed by Maestro.
- In a shared repository, preserve changes outside the dispatch scope. Check paths against all active dispatches and identify the owner. Ask explicit user authorization before discarding. After authorization, check with `git diff --stat` and back up the affected change before discarding.
- The Maestro kit blocks the Maestro from deleting files or running ad-hoc shell commands.
- Dispatch cleanup of stray producer files to the Batedor, after explicit user authorization to delete.
- In a shared repository, do not commit to `develop`/`main` and use `git pull --ff-only`. To bring files from another branch without committing, use `git restore --source=<ref> --worktree -- <pasta>`. Rewriting history requires confirmation and `--force-with-lease`.

## Workspace copied from another project

Symptom: roles citing another project, presets with `--add-dir` from another folder, footer with an old path. Fix (with user's ok): Maestro rebuilds each role with `scripts/criar_papel.py ... --aplicar` (it uses `role write` on existing ones); use the basic presets (section 2) and reopen each terminal with `recruit --replace`.

## Known issues

| Symptom | Cause | Fix |
|---|---|---|
| "This terminal is not the Maestro" | Maestro mode off on this terminal | user turns on the Maestro option on the right terminal; wait a few seconds |
| Producer asks permission to read every project file | opens in the role folder, outside the project | `--add-dir ../../..` in preset (with role); in Antigravity also `allowNonWorkspaceAccess` |
| Producer notice does not arrive or goes to another | fixed name "Maestro" in role/rule | real name from `maestri list` (`You:`); `maestri_batch.py` already uses it |
| Report truncated, missing quotes, or odd line breaks | quotes in PowerShell 5.1, `\n`/`\t` decoded by CLI | report in file + short notice (`comunicacao.md`) |
| Antigravity takes minutes or asks confirmation on every notice | `maestri ask` in sandbox without rule | section 5 rule and `--replace` |
| Codex: `MAESTRI_PIPE not set` | Codex does not inherit the variables | section 6 preset |
| OpenCode opens on another model | background service ignores terminal config | `--standalone` + `OPENCODE_CONFIG` |
| OpenCode v1: "Database is not empty and has no session table" | database created by desktop app (v2) | install v2 (`@opencode/cli`) |
| `maestri: command not found` | CLI outside PATH | add `%LOCALAPPDATA%\Programs\Maestri\resources\cli` to PATH, or use `$MAESTRI_CLI` |
| File with strange character at the start | PowerShell 5.1 writes UTF-8 with BOM | producer removes BOM and writes with `-Encoding utf8` (or via Python) |
| Terminal dropped to shell after update | tool closed while updating | `recruit --replace` |
| Terminal restarted on its own and returned to tool banner | update interrupted the dispatch before report | batch resends once on recognizing the banner with empty input box. If it warns again, check screen and progress before rerouting |
| Permission request stopped the terminal | command needs confirmation or menu was not recognized | batch handles shell prompts per `comunicacao.md` §6 policy. If it warns `PERMISSAO pendente`, check command on screen and inspect `.maestri/permissoes.log` |
| Claude Code classifier blocks Maestro's `recruit --replace`, `git commit`, or push | sensitive action in auto mode | explain to the user and ask them to approve or run |
| User question disappears or answers itself | producer notice typed over the dialog | no AskUserQuestion with a task in progress |
| Antigravity terminal blocked reading PDF/Office/zip or outside folder in sandbox | `read_file` refuses binary; network or write outside role folder asks approval outside sandbox | convert binaries to text on a shell terminal first; for `curl`/Python/PowerShell in scope, approve execution outside sandbox (`comunicacao.md` §6) |
| Antigravity MCP: `tool X is not enabled for server Y` | server loaded in Eager mode on that terminal and cut larger tools by size limit (~10.5 KB in Canva: only the 11 smallest pass) | switch to a terminal where the server loads in Lazy mode (e.g., Neon) instead of editing config; Antigravity blocks reading `settings.json` and `config.json` by fixed rule |
| "Introducing …" banner in Antigravity | model announcement | disappears with the first prompt; no action needed |
| Producer reports "truncated" dispatch or text stays in input box | dispatch sent while terminal was opening | use `maestri_batch.py` (waits for terminal ready and recovers stuck text); with direct `maestri ask`, wait for prompt to appear in `check` |
| Report or research suddenly becomes project instruction | on Windows (and default macOS) `claude.md` = `CLAUDE.md`, `agents.md` = `AGENTS.md`, `gemini.md` = `GEMINI.md`: tools load the file as a rule | never give those names to reports, research, or notes (use `anthropic.md`, `pesquisa-claude.md`...) |
| Gemini terminals ignore the end of `AGENTS.md` | Antigravity cuts each rules file at 24,000 **bytes** (accents count 2) and global rules share 20,000 tokens | keep `AGENTS.md` under ~20 KB (`wc -c AGENTS.md`); details go to files cited by the dispatch. Do not blindly use Maestri's "Sync": `CLAUDE.md` and `AGENTS.md` may have different roles |
| PowerShell: `python -c "..."` or `maestri ask "..."` loses inner quotes | PowerShell 5.1 strips quotes from native program arguments | script in file or heredoc in Bash; report in file |
| Maestro Kit blocks a `for … do maestri check …` loop | old version of `guarda.py` | update the skill (`git pull`); loops and `sed -n` on allowed files are permitted |
| Producer tool bug or silent failure | cause unclear from screen alone | Diagnose tool bugs from the producer's own session logs (Codex rollouts under `CODEX_HOME/sessions/`) instead of guessing. |
