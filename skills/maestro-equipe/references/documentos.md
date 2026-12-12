# Document and Note Templates

## Team roster (`.maestri/equipe.md`; written by the Maestro on recruitment and reread every session)

`maestri list` does not show the model, and in Claude Code the model only appears in the top banner, which disappears once the terminal starts working. Keep the roster recorded here:

```
| Terminal | Ferramenta | Modelo | Conta | Família | Perfis |
|---|---|---|---|---|---|
| Brasa | Claude Code | Haiku 5.5 | Claude Pro | Claude | Batedor |
| Neblina | Antigravity | Gemini 4 Hydrogen | Gemini | Gemini | Volume / Fatias / UI |
| Musgo | OpenCode | deepseek-v4.1-flash-free | grátis | aberto | Batedor (não sensível) |
```

Update the row whenever model, tool, account, or profiles change. An `effort atual` column is optional and informational; the Maestro sets effort in `Roteamento:` on each dispatch. Pair cost is calculated per task (`modelos.md`), not as a roster attribute.

## Round board (Maestri note, `"Rodadas"` stack; Maestro-only)

```
QUADRO Rodada NN (Maestro-only)
Legenda: N0-N4 | status: a fazer > fazendo > revisão > aprovado | reviewer always from another family
Cota no início: <short cotas.py output>

[RNN-T1] N? · <title>
  Autor: <terminal> (<model, effort>) · Tamanho: <P|M> (G = split) · Custo: <n> · Revisor: <terminal> (<family>) · Testes: <terminal or —>
  Pastas: <folders> · Migração reservada: <V? or —> · Risco: <security/money/personal data or —>
  Status: a fazer · Relatório: .maestri/relatorios/RNN-T1.md
  Pronto quando: <verifiable criterion>
```

- **Overnight autonomy ("pode fazer tudo"):** write a plan with guard-rails (Claude Pro 5h > 80% or weekly > 75% → pause; pool ≥ 80% only irreplaceable; no push or global config without authorization), run round after round, commit each approved task, and close with `.maestri/entregas/relatorio-noite.md` plus updated `pendencias.md`.

The baton `.maestri/quadro/maestro-ativo.md` is UTF-8 without BOM, five lines with final LF: `Versão: 1`, `Ativo: <Nome>`, `Anterior: <Nome|->`, `Geração: <N>`, `Atualizado em: <UTC>`. Only `passar_bastao.py` writes it; absence keeps legacy behavior. Initial generation is 1 with `Anterior: -`. The handoff appends `- Bastão g<N> | <UTC> | <Anterior> → <Ativo> | <motivo>` to `pendencias.md`; forced recovery includes `(forçado)`. The next board summary may overwrite it.

## Open items for resuming work (`.maestri/quadro/pendencias.md`; Maestro-only)

Complements the round board: keep to 30 lines or fewer, overwriting at the end of each round and on closeout, without accumulating history. The SessionStart hook injects this content to resume work; it truncates at 40 lines or 3000 characters and warns when truncated. Use these four sections with short items:

```markdown
## Em andamento
- <round> · <ID> · <terminal> · <what is pending>
## Revisar/integrar
- <ID> · <next step>
## Decisão do usuário
- <short question>
## Próximo
- <1–3 items>
```

## Dispatch (`.maestri/despachos/<round>.md`, PACIF template — `prompts.md` §0)

```markdown
### <Terminal> | <ID>
Tamanho: <P|M|G> (G only with `Indivisível: <reason>` on indivisible query/audit; G implementation: split)
Leitura ampla: <optional — when reading broadly but editing little>
Roteamento: <model> <effort> | custo <n> | <mínimo apto | descartado: <cheaper pair> porque <reason>>

Papel e limites: <profile>, N<0-4>, <EDIT | READ-ONLY>. Root: <RAIZ> (branch <b>). Read: <files/folders>. Write: <files/folders | report only>. Permissions: <per operation, e.g. git diff only; run suite>.
Ação: <verb + concrete deliverable>.
Contexto: <accessible inputs, confirmed facts, prior decisions>.
Intenção: <who uses the deliverable and what decision it unblocks>.
Formato: <schema, line limit; in review: VEREDITO and findings budget>.
Aceite e prova: <criterion → expected result → raw proof>. If <input> is missing, <fallback plan>.
```

## Round log (`docs/rodadas/RNN.md`, written by a scout on the Maestro's behalf)

```markdown
# Rodada NN — <one-line goal>

**Cota no início:** <summarized cotas.py>
**Shared file owners:** `package.json` → <terminal> · routes → <terminal> · theme → <terminal> · `docs/contratos/` → <terminal>
**Migrações reservadas:** V<n> → RNN-T<x>

## Tarefas

### RNN-T1 · N<0-4> · <title>
- **Autor:** <terminal> · **Tamanho:** <P|M|G> (G only with `Indivisível: <reason>` on indivisible query/audit; G implementation: split; broad reading separate) · **Roteamento:** `<model> <effort> | custo <n> | <mínimo apto | descartado: <cheaper pair> porque <reason>>` · **Revisor:** <other family> · **Testes:** <terminal or —>
- **Leitura:** <files/folders> · **Escrita:** <files/folders> · **Permissões:** <per operation> · **Floor:** <name or —> · **Risco:** <—>
- **Ação e intenção:** <concrete deliverable and decision unblocked>
- **Aceite e prova:** <verifiable criterion + evidence; UI includes portal at 390x844 and 1280>

## Conselho (N4 only)
Question, per-family views, Maestro synthesis, user decision (becomes ADR).

## Resultado
Status of each task, adjustments, recorded VISÃO, commits.
- **First-pass acceptance (by level N0–N4):** `Aceite de primeira: X/Y tarefas aprovadas na 1ª revisão; estimated total cost (including fixes) per accepted task` (broken down by level; list pending items separately).
```

## Producer report (`.maestri/relatorios/<ID>.md`)

```
TAREFA: <ID>
STATUS: pronto | parcial | bloqueado
VEREDITO: aprovado | aprovado com ajustes | reprovado (review only)
ARQUIVOS: <created or modified>
VALIDACAO: <commands run and output>
PENDENCIAS: <what remains or needs a decision>
VISAO: <optional: disagreement or real risk>
CONVERSAS: <n perguntas> em .maestri/conversas/<ID>.md | nenhuma    (optional; only when dispatch authorized `Canais:`/`Ciclo direto:`)
```

## Producer-to-producer conversation (`.maestri/conversas/<ID>.md`)

Only exists with an authorized channel (`comunicacao.md` §9). Short text, read-only: replies never change scope or contracts. One numbered block per message; the peer replies in the same file.

```
## PERGUNTA 1 | <from> -> <to> | <time>
<focused question with the path or snippet in doubt>

## RESPOSTA 1 | <to> | <time>
<short answer; cite file:line or contract>
```

## Scout context (`.maestri/contexto/<ID>.md`, up to ~40 lines)

```
CONTEXTO <ID>
Arquivos envolvidos: <path: 1-line role>
Contratos e tipos: <where they live>
Comandos: build <...> · test <...> · lint <...>
Fatos confirmados: <...>
Riscos e dúvidas: <...>
```

## Handoff packet (`.maestri/contexto/<ID>-retomada.md`, ≤ 15 lines)

Rule: the Maestro writes the package when switching/restarting a terminal or continuing a `parcial` task; the new producer reads only the package and the cited files.

```
RETOMADA <ID>
Despacho de origem: .maestri/despachos/<round>.md (<ID>)
Última etapa confirmada: <step> · Evidência: <command/output or report>
Arquivos tocados: <path: 1-line change>
Pendência: <what remains>
Próximo passo autorizado: <allowed action/command and scope>
```

## Lessons from recurrence (`.maestri/contexto/licoes.md`)

When the same mistake occurs in 2 tasks, record it in 1 line (trigger, fix, and IDs); the dispatch cites **only the applicable lesson**. Turn a complaint about another Maestro into a measured comparison of both projects' logs, then a skill change (not just memory).

```markdown
- [Trigger: role requires mandatory read of AGENTS.md] → Fix: mark AGENTS.md/CLAUDE.md/GEMINI.md optional in the role so producers are not blocked (IDs: current session).
- [Trigger: dispatch footer contradicts body on write/delivery] → Fix: check body-vs-footer consistency before sending (IDs: MKT-T3).
- [Trigger: dispatch asks reviewer for proof only the Maestro can collect] → Fix: Maestro collects and provides the input in the dispatch before review (IDs: current session).
```

## `docs/contratos/README.md`

- **Mass text changes with machine-read literals:** follow `fluxos.md` ("Contract first") to freeze the literals in a contract first, then review with a script that counts each one in the current file against `git show HEAD:`.

```markdown
# Contracts
Frozen before parallel work; no one edits without going through the round owner.
- API: routes, methods, DTOs, error codes (`<resource>.md` or `openapi.yaml`).
- Front-end types (`*.ts`) and mocks (`*.mock.json`).
- Test-case table (N3): input → expected output, basis for third-party tests.
```

## Lines for project agent docs

`AGENTS.md` (read by all producers):
```
- Never run git commit, push, or branch switches; git belongs to the Maestro.
- Every task comes with an ID, level (N0–N4), and scope; review is done by a different model family.
- On completion, write the report to .maestri/relatorios/<ID>.md and notify the Maestro with the short command from the dispatch.
- Shared files have one owner per round: do not edit files that are not yours.
```

`CLAUDE.md` (read by the Maestro and Claude producers):
```
- The Maestro only coordinates (skill maestro-equipe): never edits project files, reads code, searches, or runs builds/tests; all work goes to Maestri terminals or to Claude subagents, which count as producers.
- Commits in the user's name only: no Co-Authored-By and no PR footer.
```

`.gitignore`: include `.maestri/` (generated roles, dispatches, reports, context).
