# Team Setup in Maestri

Confirm each block with the user before running (presets, roles, recruitment, and any global configuration). `<SKILL>` is this skill's folder; `<RAIZ>`, the project's absolute path. Tested on 2026-11-18 (Windows 11, Maestri e80f02c7, Claude Code 2.1.328, agy 1.5.12, Codex 0.170.0, OpenCode 2.3.2): `docs/testes/` in the skill repository.

## 1. Inventory (always first)

```
python <SKILL>/scripts/inventario.py      # CLIs, available models, your name in Maestri, quotas
maestri list                              # who is already connected (do not re-recruit existing)
maestri preset list                       # presets (Maestro command)
maestri role list                         # workspace roles
```

Maestro commands (`preset`, `role`, `recruit`...) returning "This terminal is not the Maestro": Maestro mode is not enabled on **this** terminal. Ask the user to turn on the Maestro option on the right terminal in the canvas; the change may take a few seconds to take effect.

Plans and quotas come from `inventario.py` and `cotas.py`: do not ask. Ask only what cannot be discovered and changes the work, such as git rules of a shared repository (protected branch, who pushes). Free models that train on data (Big Pickle, Iceman, Flint, Inkling) stay out of the team; the other skill presets are approved.

### Graphify: installation and local graph

Back up existing configs and instructions before installing or registering integrations. Pin the version: `uv tool install graphifyy==0.9.123`; without uv, `python -m pip install --user graphifyy==0.9.123`. Register each client with `graphify install --platform claude`, `graphify install --platform codex`, and `graphify install --platform opencode`; in Antigravity use `graphify antigravity install`, which also creates files in `.agents/` in the project.

**PATH on Windows:** find the Scripts folder with `python -c "import sysconfig;print(sysconfig.get_path('scripts','nt_user'))"` and back up `[Environment]::GetEnvironmentVariable('Path','User')` in `.maestri/backup-path/path-usuario-<AAAAMMDD-HHMM>.txt`. If the folder is not in the user Path, append it with `[Environment]::SetEnvironmentVariable('Path', $atual + ';' + $scripts, 'User')`; never use `setx`, which truncates at 1024 characters. Reopen Maestri so terminals inherit the PATH; meanwhile, use `python -m graphify`.

At root, to build or update local code only, run `graphify extract . --code-only` (local AST, no API key; no semantic extraction) and then `graphify cluster-only . --no-label` to generate `graphify-out/graph.json` and `graphify-out/GRAPH_REPORT.md`. Do not use semantic extraction: it may send content to the model. Add `graphify-out/` to `.gitignore`. After each round with integrated code, dispatch the update via these commands to the Batedor; if the graph is missing or stale, log the limitation and update before relying on it.

## 2. Presets and formation

Presets are global: use one basic preset per tool, without a project path and without setting a model or reasoning level as default. With a role, `--add-dir ../../..` points to the project root; in Codex preserve the `MAESTRI_*` variables from section 6. Do not create model-and-level combinations as presets.

Terminal = model + tool + account. Record model, tool, account, family, and profiles in `.maestri/equipe.md` (`documentos.md`). Maestro chooses each task's effort in `Roteamento:`; the batch adjusts it before sending and checks the footer (`roteamento.md` §3). For an in-progress task, changing the value requires a `-C1` fix with the new effort.

Form the team with fit models from available plans and free OpenCode; keep another qualified family for review. Choose heavy models for N3 de risco, Conselho, escalada, or MCP Lazy per `roteamento.md`. In the Claude family, Sonnet and Opus run first in Antigravity if quota is available; Haiku and exclusive features go to Claude Code. If Antigravity is unavailable, keep at most one generalist Claude Code producer; return to Antigravity on reset. If a qualified review family is missing, warn and log an open item.

Review the formation each session, cut duplication without parallel work, and keep exclusive features recorded under Profiles. When changing model or account, update `equipe.md`; restarting a terminal requires resending its context. Check available IDs with `inventario.py` and do not use `--dangerously-skip-permissions` or `--yolo` on a producer.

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

- **Configure with the script without asking:** `python <SKILL>/scripts/configurar_antigravity.py` (idempotent, backs up, changes only what is missing; `--checar` only checks; `inventario.py` already shows status). It ensures the rule below and `allowNonWorkspaceAccess`, and removes the old fixed-name rule. It is a narrow rule (only the short notice), so it is part of standard setup; inform the user in one line.
- **Report notice rule** in `~/.gemini/antigravity-cli/settings.json`, `permissions.allow`, exactly:

  ```
  "command(regex:^maestri ask \"[^\"]+\" \"[^\"$`;&|<>]*\"$)"
  ```

  Works for any Maestro name and only accepts the short notice: blocks chaining (`;`, `&&`, `|`), substitution (`$(...)`, backticks), and redirection. Do not use `(?s)...(\s+.*)?$`: it accepted `maestri ask "X" "y"; other-command`. There is no `unsandboxed(...)` rule (agy warns that it ignores it).
- The rule only applies to terminals opened **after** the change: `recruit --replace`.
- `"allowNonWorkspaceAccess": true` in the same file avoids permission prompts to read outside the role folder.
- Antigravity roles include the "Antigravity" block from `papeis.md` (if access denied, re-run ONLY the maestri command outside the sandbox).
- agy opens in `auto` mode (edits and safe commands approved). When launching a new model, an "Introducing …" banner appears; it disappears on its own with the first prompt.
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
python <SKILL>/maestro/instalar.py
```

Generates `maestro/settings.gerado.json` and prints the Maestro command and the line to register the preset. When updating the generated config, it saves the previous version to `settings.gerado.json.bak`.
Use the preset pointing to that file and reopen Maestro in each workspace. Re-run the installer if you move the skill.
Keep `resumeSessionsOnRelaunch` disabled and Maestro's preset without `--continue`.
On startup, resume, clear, and compact, the hook re-presents the checklist and resets session state in `.maestri/sessoes-maestro/` (covered by `.maestri/` in `.gitignore`).
Run `python <SKILL>/scripts/inventario.py` in Bash or PowerShell. After success, the guard unlocks batch, ask, recruit, and writing to `.maestri/despachos/`.
With `graphify-out/` at root, use `graphify query "<termo>"` to locate files or concepts and include the graphify rule in dispatches.
Test: `python <SKILL>/maestro/guarda.py --teste`. Emergency: open the terminal with `MAESTRO_GUARDA=off`.
After a batch fix, prove it live with a tiny task on the affected terminal(s), including one case designed to fail.

## 9. Project Git

- `.gitignore` with `.maestri/` (roles, dispatches, reports, context), `node_modules`, builds, `.env*` (except `!.env.example`), and `.worktrees/`; a producer edits it.
- Small commits, only in the user's name. Commit and push belong to Maestro; push and opening a PR require explicit authorization for that push or PR. A producer may only open a PR with `gh pr create` if the dispatch states the user authorized that PR and the branch was already pushed by Maestro.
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
