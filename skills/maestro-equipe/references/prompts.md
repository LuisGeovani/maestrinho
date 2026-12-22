# Dispatch prompts by family

The format is chosen by the **recipient**, not by the author of the task. The permanent role (`papeis.md`) provides identity and stable rules; the dispatch defines the scope of this task; the report footer (file + short notice) is appended by `maestri_batch.py` — do not write it by hand or duplicate fixed rules.

## 0. Mandatory standard — PACIF with verifiable acceptance

Every dispatch follows the **PACIF template** (**P**apel, **A**ção, **C**ontexto, **I**ntenção, **F**ormato: role, action, context, intent, format) with **Aceite e prova** (acceptance and proof) and a **plan B**. In §§1–4, adjust only what differs by family.

```text
### <Terminal> | <ID>
Tamanho: <P|M|G> (G only with an `Indivisível: <motivo>` line in an indivisible consultation/audit; G for implementation: split it)
Leitura ampla: <optional — when it reads a lot but changes little>
Roteamento: <modelo> <effort> | custo <n> | <mínimo apto | descartado: <par mais barato> porque <motivo>>
Indivisível: <motivo> (M/G with 2+ inseparable numbered items)
Pesado: <N3 de risco|Conselho|escalada|MCP Lazy> — <motivo> (Neon, Opus, Astra, Fable)

Papel e limites: <profile for this task>, N<0-4>, <EDIÇÃO | SOMENTE LEITURA>. Raiz: <RAIZ> (branch <b>; do not switch). Leitura: <exact files/folders>. Escrita: <allowed files/folders | só o relatório do rodapé>. Permissões: <per operation, e.g.: git só diff; run the suite; no package installs>. Do not explore beyond the listed folders; same error twice: stop and report `bloqueado`.
Ação: <verb + concrete deliverable>.
Contexto: <accessible inputs, confirmed facts from reports — never guesses — and prior decisions; literal sample when needed>.
Intenção: <who will use the deliverable and which decision it must support>.
Formato: <artifact, schema, line limit (e.g., up to 25 lines); in review: VEREDITO and finding budget>.
Aceite e prova: <per criterion: input or command → expected result → raw proof>. If <essential input> is missing, <authorized alternative or STATUS parcial/bloqueado and pending decision>.
Equipe: <T1>, <T2>[, ...] | orçamento <n>                  (optional; Líder de frente section, `comunicacao.md` §9)
Canais: <Par> (<motivo>)[, <Par2> (<motivo>)] | max <n>      (optional; default max 2; without the line there is no channel)
Ciclo direto: <Autor>                                        (optional; use "Papel e limites: revisor, N1 de risco baixo" or "Papel e limites: revisor, N2 de risco baixo"; "Risco: baixo" on its own line with revisor and N1/N2 in Papel e limites is also accepted)
Autor: <Terminal>                                            (optional in review; the balance lock excludes the pools of the author's family; Ciclo direto also identifies the author)
```

Template rules:
1. **Header:** `Tamanho: <P|M|G>` measures the change (G only with an `Indivisível: <motivo>` line in an indivisible consultation/audit; G for implementation: split it; wide reading goes on its own line). `Roteamento:` uses `mínimo apto` when there is no conflict, or `descartado: <par mais barato> porque <motivo>` (required when `custo ≥ 100` or when there is a real alternative in conflict).
2. **Reading and Writing always separated** in every template. Never use a single scope list that prevents the producer from reading reference files outside the write list. In consultation/review, `Escrita: só o relatório do rodapé` and mark **SOMENTE LEITURA** at the start (and at the end if the text is long).
3. **Permissions per operation:** authorize what the acceptance requires instead of forbidding everything and contradicting it in a criterion (e.g., `git: só diff` instead of "do not run git" + "paste `git diff`").
4. **Checklist before sending:**
   - **Can the producer obtain each proof with the listed access and data?** If the answer is no or uncertain, attach the literal input in `Contexto:` or change who collects it. When a producer cannot access a terminal's screen, the Maestro captures it and pastes the relevant literal text into `Contexto:`.
   - **Colleague-without-context test (Anthropic):** would a competent colleague, with only the role and this dispatch, deliver it right the first time?
5. **Channels (direct correction cycle as the default for small fixes; `comunicacao.md` §9):** `Canais:` and `Ciclo direto:` go on their own lines in the section and only enter when the Maestro authorizes them. Each cited pair needs a concrete reason (the question only they can answer). Without the lines, the dispatch and footer are the usual ones. `Ciclo direto:` is never used in N2 de risco alto or N3.
6. **Input→output examples (conditional):** omit them for clear tasks. Include them **only when the acceptance is ambiguous** — and in those cases give **one case that must pass and one that must be refused** (the boundary), kept apart from the main material.

### Fixed producer rules (from lessons learned)

- **UTF-8 writing without PowerShell:** when editing Portuguese or Unicode text, use `apply_patch` or Python with `encoding="utf-8"` (never use PowerShell `Set-Content` or `Out-File`; avoid writing through the PowerShell pipeline, including `-replace`; reading with `Get-Content` is allowed) and check `re.findall(r'\w\?\w', texto) == []`.
- **Validation proof:** declare a suite or command OK only after running it and pasting the literal output into `VALIDACAO`. The reviewer reruns the author's suite and records the output.

**Short real example** (based on `.maestri/despachos/AUD-R10.md`):

```text
### Neblina | AUD-F1-R
Tamanho: P
Leitura ampla: diff of the scripts and tests
Roteamento: Hydrogen medium | custo 30 | mínimo apto (review by another family, author GPT)

Papel e limites: revisora, N2, SOMENTE LEITURA. Leitura: git diff -- skills/maestro-equipe/scripts skills/maestro-equipe/tests, .maestri/relatorios/AUD-F1.md and AUD-F1-P1.md, section "Sol | AUD-F1" of .maestri/despachos/AUD-R4.md, .maestri/despachos/AUD-R9.md. Permissões: git só diff; run the suite; run the preview `python skills/maestro-equipe/scripts/maestri_batch.py --mostrar .maestri/despachos/AUD-R9.md`. Escrita: só o seu relatório.
Ação: review whether the 5 items of AUD-F1 were implemented as requested and without regression.
Contexto: the batch is what the Maestro reads to decide; an error here hides a pending item or lets through a costly or vetoed dispatch.
Intenção: the Maestro commits F1 if you approve.
Formato: up to 15 lines; VEREDITO aprovado | aprovado com ajustes | reprovado; up to 5 findings with arquivo:linha.
Aceite e prova: (a) for each item 1–5, the test that covers it and the code line; (b) `python -m unittest discover -s skills/maestro-equipe/tests` → OK (paste the summary); (c) `python skills/maestro-equipe/scripts/maestri_batch.py --mostrar .maestri/despachos/AUD-R9.md` → no hold (paste the lock/cost lines). If the suite fails due to the environment, conclude (a) and (c) with STATUS parcial.
```

### Simple task template (N0/N1)

For collection, reading, checking, or mechanical `P` edits on the basic tier, use the concise PACIF form (up to ~12 lines, keeping the required elements in compact form): a single deliverable, exact paths, and facts already confirmed (no "find out"), `Ação:` in 1–3 items, and a literal, verifiable `Pronto quando:`.

**Short real example** (9 lines, based on `.maestri/despachos/CV-7.md`):

```text
### Seixo | CV-T5-C1
Tamanho: P (.maestri/entregas/senai-experiencia-cv.md, 2 linhas)
Roteamento: gpt-6.1-terra low | custo 10 | mínimo apto
Motivo pool: correção pelo mesmo autor GPT
Ação: in `.maestri/entregas/senai-experiencia-cv.md`, only these changes:
1. Projetos e Prêmios: replace the two bullets with the approved texts (remove "Participei").
2. Operador de Computador: replace the redundant bullet with `- Ministrei as aulas da turma do curso.`
3. Update the character count (with correct accents in "espaços").
Pronto quando: the 3 changes are in the file and nothing else changes.
```

## 1. Gemini (Antigravity: Neon, Hydrogen, Orchestrator, Argon, Gemini 3.8 Flash)

**What differs in PACIF:** put **limits and format at the start** (`Papel e limites` + `Formato`) and the **specific action/question + acceptance and proof after the long context**, with an anchoring sentence. Use XML or Markdown (only one), short lists, small batches, and absolute paths. **Do not** ask for "think step by step" (thinking is native; evaluate the `modelo × effort` pair before raising it). Since Gemini tends to be concise, name exactly which proofs to paste into the report. Failure modes to prevent: losing scope on a vague task, editing neighboring files, inventing paths or packages, and getting stuck in an error loop.

```text
Tamanho: <P|M>
Roteamento: Hydrogen medium | custo <30|90> | <mínimo apto | descartado: Hydrogen low porque exige edição com contrato N2>

<papel_e_limites>
Profile: <profile>, N<n>, EDIÇÃO. Raiz: <RAIZ> (branch <b>; do not switch).
Leitura (only these files):
- <RAIZ>\<reference file>
- <RAIZ>\.maestri\contexto\<ID>.md
Escrita (only these files):
- <RAIZ>\<target file>
Permissões: git forbidden (or: git só diff); run <exact command>; do not install packages; do not create extra files; do not explore beyond the listed folders. Same error twice: stop and report bloqueado.
</papel_e_limites>

<formato>
Short report (up to 25 lines) with literal validation commands and outputs.
</formato>

<contexto>
Confirmed facts: <...>.
Intenção: <who will use the deliverable and which decision they will make>.
</contexto>

Based only on the reading files above, <specific action in 1–2 sentences>.

<aceite_e_prova>
- <criterion 1>: <command/input> → <expected result> → <proof in the report>.
- <criterion 2>: <command/input> → <expected result> → <proof in the report>.
- Plano B: if <input> is missing, <alternative or STATUS parcial/bloqueado>.
</aceite_e_prova>
```

For multi-file work in Antigravity, prefer the Orchestrator (it plans and executes) or ask for `/plan` before editing.

Gemini dispatches only take **readable paths** via `read_file`: text or images. Use Gemini 3.8 Flash only for triage and N0 classification of already converted text. For PDF, Office, or zip files, route the conversion per the matrix in `roteamento.md` and cite the converted file in the Gemini dispatch. Shell commands (`curl`, `python`, PowerShell), URL opening, and MCP tools work in Antigravity with the Maestro's approval (`comunicacao.md` §6). For source or fact verification, require raw proof (command, HTTP code, literal excerpt) per the matrix.

## 2. Claude (Claude Code and Claude in Antigravity: Haiku, Sonnet, Opus, Fable)

Follow the single decision tree (`SKILL.md` step 5 and `roteamento.md`), with no favored family. If the balance lock triggers, include `Motivo pool:` in the section.

**What differs in PACIF:** highlight **context and reason** (`Contexto` + `Intenção` clear — "a brilliant but new employee"). In a long document, put the specific question at the end. Ask for **a check against the criteria before finishing**. For ambiguous classification, give one valid example and one refused or borderline case, separate from the material. Haiku: numbered steps and a closed scope (at `low`, skip the checks). Sonnet/Opus: objective and criteria, free path within scope. Fable: less prescription.

```text
Tamanho: <P|M>
Roteamento: Sonnet 5.5 medium | custo <40|120> | <mínimo apto | descartado: <par> porque <motivo>>

Papel e limites: <profile>, N<n>, EDIÇÃO. Raiz: <RAIZ> (branch <b>; do not switch). Leitura: <exact files>. Escrita: <authorized files>. Permissões: <per operation, e.g.: run tests; git forbidden; no package installs>. Do not explore beyond the listed folders; same error twice: stop and report bloqueado.
Ação: <what to deliver, in 1–2 sentences>.
Contexto: confirmed facts: <...>. <current error or behavior, if any>.
Intenção: <why this change exists and which decision it unlocks>.
Formato: short report (up to 25 lines) with validation proof.
Aceite e prova: <verifiable criteria + exact command>; check each criterion before finishing. If <input> is missing, <alternative or STATUS parcial/bloqueado>.
```

## 3. GPT (Codex: Luna, Terra, Sol, Astra)

On Windows, apply the UTF-8 editing and reviewer suite rules in section 0.

**What differs in PACIF:** a **short objective and numbered criteria** (`criterion → yes/no → evidence`). Ask for the conclusion and an observable proof, dispensing with narration of internal reasoning. Start without examples on clear tasks; add input→output (1 case that passes, 1 that must be refused) when the acceptance is ambiguous. Record the decisions taken, the excerpts to preserve, and the conservative default when in doubt (asking it to record the assumption). Forbid exploring the whole repository, to preserve the 5 h window.

| Tier | Model in Codex | What changes in the dispatch |
|---|---|---|
| Luna | `gpt-6-luna` | Numbered steps, a rigid output schema, and a mandatory automatic test command. Closed N0–N1 task |
| Terra | `gpt-6.1-terra` | Target text, length, register, and a short example. Give the output format if the task is a conversion |
| Sol | `gpt-6.2-sol` | Specification, numbered acceptance criteria, and an exact validation command. For source or fact checks, require raw proof |
| Astra | `gpt-6.2-astra` | Conselho, N3 de risco, or escalada with assessment. Objective, constraints, and tests; execution within scope |

```text
Tamanho: <P|M>
Roteamento: <modelo> <effort> | custo <n> | <mínimo apto | descartado: <par mais barato> porque <motivo>>

Papel e limites: <profile>, N<n>, <EDIÇÃO | SOMENTE LEITURA>. Raiz: <RAIZ> (branch <b>; do not switch). Leitura: <exact files>. Escrita: <authorized files and excerpts to preserve | só o relatório>. Permissões: <per operation; no git writes, no package installs, no computer control, no /model>. Do not explore beyond the listed folders; same error twice: stop and report bloqueado.
Ação: <objective in one sentence>.
Contexto: confirmed facts and decisions taken: <...>. When in doubt, use <conservative default> and record the assumption.
Intenção: <who uses the deliverable and the expected decision>.
Formato: <file/schema>; short report (up to 25 lines) in the format criterion → yes/no → evidence.
Aceite e prova:
1. <verifiable criterion> → <evidence>
2. <verifiable criterion> → <evidence>
Valide com: <exact command>. If <input> is missing, <alternative or STATUS parcial/bloqueado>.
```

The report includes the relevant command and output and, for sources, the HTTP code and a literal excerpt. Without raw proof, mark the criterion as pending. Before dispatching a large batch, trial one representative item and check the result against the criteria before releasing the rest.

## 4. Open models (OpenCode grátis, or paid)

**What differs in PACIF:** **closed steps** (numbered, with exact commands), a small task, a short output, and no architecture decision. Good for reading and summarizing, running tests and reporting, generating docs from code that was read, or checking a list. Never send sensitive code to free models that train on the data.

```text
Tamanho: <P|M>
Roteamento: OpenCode grátis | custo 0 | mínimo apto (non-sensitive N0 task)

Papel e limites: Batedor, N<0|1>, SOMENTE LEITURA. Raiz: <RAIZ>. Leitura: <file 1>, <file 2>. Escrita: só o relatório do rodapé. Permissões: run <exact command>; git forbidden; do not edit any file; do not explore beyond the listed folders. Same error twice: stop and report bloqueado.
Ação: execute the closed steps below:
1. Read <file 1> and <file 2>.
2. Run <exact command> and note the output.
3. Write the requested summary in the report.
Contexto: <1 sentence on what is being checked>.
Intenção: <decision or input for the next task>.
Formato: short report (up to <N> lines) with the command and literal output.
Aceite e prova: each step 1–3 with evidence in the report. If an essential input is missing or the command fails twice, stop and report STATUS bloqueado, identifying what was missing. SOMENTE LEITURA.
```

## 5. Consultation (Conselho, critique, research)

For the three-Maestro N4 Conselho at fixed `medium`, write independent briefings at `.maestri/contexto/<ID>-<melchior|balthasar|casper>.md`, with fields `ID`, `Solicitante`, `Pergunta`, `Ângulo`, `Fatos e limites`, `Leituras permitidas`, `Formato e prazo`. Give the same question and distinct angles; omit peers' opinions. Collect missing evidence through a producer first. The coordinating Maestro fixes its own vote before reading returns. Each voice answers in at most 12 lines, using `ID:`, `RECOMENDAÇÃO:`, `ALTERNATIVAS:` (up to two with trade-offs), `RISCO:`, `EVIDÊNCIA:` (file:line or verified source), `MUDARIA SE:`, `PENDÊNCIAS:`; mark unsupported claims `[incerto]`. Record the vote with `python <SKILL>/scripts/magi_pedido.py voto <ID> --versao <N> --mocao "<text>" --voto <Maestro>=<aprovar|rejeitar|ausente> [--irreversivel]` (reversible: 2/3 majority; irreversible: 3/3 unanimity AND explicit user approval).


```text
Tamanho: <P|M|G> (G only with an `Indivisível: <motivo>` line in an indivisible consultation/audit; G for implementation: split it)
Roteamento: <modelo> <effort> | custo <n> | <mínimo apto | descartado: <par mais barato> porque <motivo>>

Papel e limites: Arquiteto/Crítico, N4, SOMENTE LEITURA. Raiz: <RAIZ>. Leitura: <exact files>. Escrita: só o relatório do rodapé. Permissões: <per operation, e.g.: git só log/diff; web if authorized>. Do not explore beyond the listed folders; same error twice: stop and report bloqueado.
Ação: answer the question <...> from the angle <architecture | technical risks | simple alternative and its cost | security and domain rules>.
Contexto: <confirmed facts and project constraints>.
Intenção: <product/architecture decision that the Maestro/user will make>.
Formato: short report (up to <N> lines) with a recommendation, 2–3 alternatives with trade-offs, risks, and what would change your opinion.
Aceite e prova: each claim tied to arquivo:linha or a verified source. If an essential datum is missing, mark [incerto] and record it in PENDÊNCIAS. SOMENTE LEITURA.
```

Research: name the expected sources (official first, plus one independent benchmark), ask for a URL beside each fact, and `[incerto]` on anything not confirmed. To declare a source verified, route it to a terminal on the "Verificação de fonte/fato" line of the matrix and ask for raw proof.

## 6. Review

Use a checklist of verifiable items (a), (b), (c) — never "review everything". Pass the **path of the author's report** and what the Maestro has already seen in `git diff --stat`. The **finding budget** (e.g., up to 5 findings) goes **only in the dispatch** — never in the permanent role.

- **Finding severity:** classify each finding as `CRÍTICO` (blocks the commit), `AJUSTE` (fix before the commit; `Ciclo direto:` only in N1/N2 de risco baixo reviews of size P, per `SKILL.md`), or `NOTA` (does not block; becomes a pending item). The `VEREDITO` follows the worst severity: `reprovado` (there is a `CRÍTICO`), `aprovado com ajustes` (only `AJUSTE`), or `aprovado` (no findings, or only `NOTA`).
- **Low-risk batch:** when several low-risk `P` tasks form a cohesive set, a single final review may cover all of them.

```text
Tamanho: <P|M>
Roteamento: <modelo> <effort> | custo <n> | <mínimo apto | descartado: <par mais barato> porque <motivo>>

Papel e limites: Revisor (family ≠ author <name>), N<n>, SOMENTE LEITURA. Raiz: <RAIZ>. Leitura: .maestri/despachos/<rodada>.md (section <ID>), .maestri/relatorios/<ID>.md and the diff of <files>. Escrita: só o relatório do rodapé. Permissões: git só diff of the listed files; run <exact test/build>; do not edit or create files. Do not explore beyond the listed folders; same error twice: stop and report bloqueado.
Ação: review the diff of <files> against the original dispatch and look for regressions.
Contexto: facts already confirmed (do not rediscover): git diff --stat shows only <files>; <...>.
Intenção: the Maestro integrates if `aprovado`, opens a correction (-C1) if `aprovado com ajustes`, or returns it if `reprovado`.
Formato: up to 20 lines; VEREDITO aprovado | aprovado com ajustes | reprovado; up to 5 findings (arquivo:linha, problem, suggested fix).
Aceite e prova:
(a) <verifiable item, e.g.: the form validates the e-mail and shows an error> → evidence arquivo:linha;
(b) <item, e.g.: no invented data or secrets in the diff> → check in the diff;
(c) <build/test command> → passes (paste the output summary).
If an input or environment is missing, complete what is possible, record STATUS parcial and the pending criterion. SOMENTE LEITURA.
```

**Correction round** (back to the author, keeping the defect ID: `<ID>-C1`; `-C2` only with an explicit decision after verification): the accepted findings, numbered; `Leitura`/`Escrita` and permissions repeated; the same `Aceite e prova`.

**Short verification** (N2+ de risco alto, to the original reviewer, ID `<ID>-V1`, SOMENTE LEITURA): `Leitura:` the report of `-C1` and the `git diff` of the touched files; `Escrita:` only the report; `Permissões:` git diff only of the touched files; `Ação:` check each accepted finding ("was it resolved? did anything remain or appear?"); `Formato:` up to 10 lines, `VEREDITO: aprovado | aprovado com ajustes | reprovado`, and only what remains (`arquivo:linha`, problem).
