# Examples of well-planned dispatches

Read this before the first dispatch in a new workspace. The examples below are real dispatches shortened only in their section bodies.

## Example 1 — Cross-family reviews in parallel (`REV-1.md`)

Why it is well planned:
- **Decomposition and parallelism:** three independent reviews (`PLN-T1-R`, `PLN-T2-R`, `PND-T1-R`) go in the same round to three distinct terminals (`Sol`, `Cinza`, `Neblina`), without one waiting for another.
- **Family different from the author:** Gemini code (`PLN-T1`) is reviewed by GPT (`Sol`); GPT text/hook (`PLN-T2`, `PND-T1`) is reviewed by Gemini (`Cinza`, `Neblina`).
- **Size and effort:** read-only review marked `Tamanho: P` with `medium` (cost 30–40), without wasting a heavy model.
- **Completion criterion:** each section closes with a literal validation command and the expected verdict.

```markdown
## Plano
Pedido: revisão cruzada das entregas PLN-T1, PLN-T2 e PND-T1 antes do commit.
Tarefas: PLN-T1-R (revisão, Sol, GPT), PLN-T2-R (revisão, Cinza, Gemini), PND-T1-R (revisão, Neblina, Gemini)
Paralelo: PLN-T1-R, PLN-T2-R, PND-T1-R
Conjunto: cada revisor é de família diferente do autor (PLN-T1 Gemini → GPT; PLN-T2 e PND-T1 GPT → Gemini)

### Sol | PLN-T1-R
Tamanho: P (só leitura; only file written: the report)
Roteamento: gpt-6.2-sol medium | custo 40 | mínimo apto
Motivo pool: Codex lm with ~78% free; GPT reviewer of Gemini code
Ação (read-only; do not edit): `git diff -- skills/maestro-equipe/scripts/maestri_batch.py skills/maestro-equipe/tests/` and run `python -m unittest discover -s skills/maestro-equipe/tests`.
Pronto quando: `.maestri/relatorios/PLN-T1-R.md` exists with a verdict and literal output.

### Cinza | PLN-T2-R
Tamanho: P (só leitura; only file written: the report)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Ação (read-only; do not edit): check `SKILL.md`, `references/comunicacao.md` and `maestro/inicio.py` against `maestri_batch.py` and check the accents.
Pronto quando: `.maestri/relatorios/PLN-T2-R.md` exists with a verdict.

### Neblina | PND-T1-R
Tamanho: P (só leitura; only file written: the report)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Ação (read-only; do not edit): check the 40-line/3000-char cut in `inicio.py`, run the hook live and `test_inicio_maestro.py`.
Pronto quando: `.maestri/relatorios/PND-T1-R.md` exists with a verdict.
```

## Example 2 — Parallel fixes + verification in the next round (`COR-1.md`)

Why it is well planned:
- **Parallelism and sequencing:** `PLN-T1-C1` (`Neblina`) and `PND-T1-C1` (`Seixo`) edit disjoint files in parallel; `Sequência:` only documents that `PLN-T1-V1` depends on `PLN-T1-C1` (it does not make the batch wait between terminals), which is why `PLN-T1-V1` goes in a following round, only after `PLN-T1-C1.md` arrives.
- **Smallest suitable tier:** a mechanical 2–4 line text adjustment (`PND-T1-C1`) goes in `gpt-6.1-terra low` (cost 10); a code/test fix (`PLN-T1-C1`) stays in `Hydrogen medium` (cost 30).
- **Explicit indivisibility:** `PLN-T1-C1` declares `Indivisível:` because it changes the same function and its tests.

```markdown
## Plano
Pedido: correções aceitas das revisões PLN-T1-R e PND-T1-R antes do commit.
Tarefas: PLN-T1-C1 (correção, Neblina, Gemini), PND-T1-C1 (correção, Seixo, GPT), PLN-T1-V1 (verificação, Sol, GPT)
Paralelo: PLN-T1-C1, PND-T1-C1
Sequência: PLN-T1-V1 depois de PLN-T1-C1 porque verifica a correção (rodada seguinte, após entrega confirmada)
Conjunto: cada autor corrige o próprio trabalho; a revisora GPT original verifica a trava na rodada seguinte

### Neblina | PLN-T1-C1
Tamanho: P (skills/maestro-equipe/scripts/maestri_batch.py and tests/test_plano_batch.py, a few lines)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Indivisível: three adjustments in the same avaliar_plano/separar_plano function and in the same tests
Ação: apply findings 1–3, move the common context in `test_equilibrio.py` and run `unittest`.
Pronto quando: the adjustments and tests exist and the suite passes.

### Seixo | PND-T1-C1
Tamanho: P (skills/maestro-equipe/SKILL.md and references/comunicacao.md, 2–4 lines)
Roteamento: gpt-6.1-terra low | custo 10 | mínimo apto
Ação: restore "Resumo curto" in `SKILL.md:53` and document the sub-round exception in `comunicacao.md`.
Pronto quando: both lines are fixed and there is no `?` in place of accents.
```

## Example 3 — Contract first + parallelism with `Ciclo direto:` (`API-1.md` → `API-2.md` → `API-3.md`)

Why it is well planned:
- **Contract approved before parallelism:** round 1 closes endpoints/functions, **types**, formats and errors in `.maestri/contexto/contrato-API.md`; the Maestro approves the file before dispatching round 2.
- **Parallelism without side negotiation:** back (`Sol`, GPT) and front (`Prisma`, Gemini) follow the approved contract; if they find an error in it, they return `STATUS: bloqueado` with `CONTRATO:` instead of negotiating with each other.
- **Ciclo direto in the low-risk N2 review:** round 3 uses `Ciclo direto: <Autor>` with `Papel e limites: revisor, N2 de risco baixo`, settling small adjustments without an extra trip through the Maestro.

```markdown
## Plano
Pedido: fechar contrato de API antes de implementar back e front.
Tarefas: API-T1 (autoria, Sol, GPT)
Única: back e front dependem do contrato aprovado em .maestri/contexto/contrato-API.md
Conjunto: GPT redige o contrato para o Maestro aprovar antes do paralelo.

### Sol | API-T1
Tamanho: P (.maestri/contexto/contrato-API.md)
Roteamento: gpt-6.2-sol medium | custo 40 | mínimo apto
Ação: close endpoints/functions, types, formats and errors in `.maestri/contexto/contrato-API.md`.
Pronto quando: the contract is saved and approved by the Maestro.
```

```markdown
## Plano
Pedido: implementar back e front consumindo `.maestri/contexto/contrato-API.md` aprovado.
Tarefas: API-T2 (autoria, Sol, GPT), API-T3 (autoria, Prisma, Gemini), API-T2-R (revisão, Prisma, Gemini), API-T3-R (revisão, Sol, GPT)
Paralelo: API-T2, API-T3
Sequência: API-T2-R depois de API-T2 e API-T3-R depois de API-T3 (rodada 3)
Conjunto: GPT no back e Gemini no front em paralelo; revisão cruzada na rodada 3.

### Sol | API-T2
Tamanho: M (src/api/ and tests/api/)
Roteamento: gpt-6.2-sol medium | custo 120 | descartado: Hydrogen medium porque revisão pede outra família
Ação: implement the endpoints following `.maestri/contexto/contrato-API.md`; if there is any inconsistency in the contract, stop with `STATUS: bloqueado` and `CONTRATO:` (do not negotiate with the front).

### Prisma | API-T3
Tamanho: M (src/ui/ and tests/ui/)
Roteamento: gemini-4-hydrogen medium | custo 90 | mínimo apto
Ação: implement the screen following `.maestri/contexto/contrato-API.md`; if there is any inconsistency in the contract, stop with `STATUS: bloqueado` and `CONTRATO:` (do not negotiate with the back).
```

```markdown
### Prisma | API-T2-R
Tamanho: P (só leitura; only file written: the report)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Papel e limites: revisor, N2 de risco baixo. SOMENTE LEITURA em `src/api/` e `.maestri/contexto/contrato-API.md`.
Ciclo direto: Sol
Ação: review `API-T2` against `.maestri/contexto/contrato-API.md`; short adjustments go straight to `Sol` (`API-T2-C1`).
```

## Example 4 — Collection in 3 families, authorship, cross-family review and correction (`CV-1.md` → `CV-2.md` → `CV-4.md`)

Why it is well planned:
- **Free terminals before the request:** the `Livres:` line records the map at planning time; it is a new practice, added to the example.
- **Disjoint collections:** three sources go in the same batch to three terminals and families, with Haiku on the basic tier (cost 2–5), Terra (20) and Hydrogen (30).
- **Authorship and review:** GPT drafts after the collections; Gemini reviews afterwards, with `Canais:` and `Ciclo direto:` for small adjustments.

```markdown
## Plano
Livres: Terminal A (Gemini, Hydrogen), Terminal B (Claude, Haiku), Terminal C (GPT, Terra)
Pedido: coletar fontes para o currículo do usuário.
Tarefas: CV-T1 (leitura, Terminal A, Gemini), CV-T2 (leitura, Terminal B, Claude), CV-T3 (leitura, Terminal C, GPT)
Paralelo: CV-T1, CV-T2, CV-T3
Conjunto: fontes independentes; redação e revisão em rodadas seguintes.

### Terminal A | CV-T1
Tamanho: P (collection and report)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Ação: extract facts and style preferences from the user's conversation, with their source.

### Terminal B | CV-T2
Tamanho: P (collection and report)
Roteamento: haiku medium | custo 5 | mínimo apto
Ação: collect authorized public sources, with proof or a pending item.

### Terminal C | CV-T3
Tamanho: P (collection and report)
Roteamento: gpt-6.1-terra medium | custo 20 | mínimo apto
Ação: inventory authorized local projects without assuming authorship.
```

```markdown
## Plano
Livres: Terminal C (GPT, Terra), Terminal A (Gemini, Hydrogen)
Pedido: redigir o currículo do usuário a partir das coletas concluídas.
Tarefas: CV-T4 (autoria, Terminal C, GPT), CV-T4-R (revisão, Terminal A, Gemini)
Sequência: CV-T4-R depois de CV-T4 porque revisa a entrega (rodada seguinte)

### Terminal C | CV-T4
Tamanho: P (deliverable and report)
Roteamento: gpt-6.1-terra medium | custo 20 | mínimo apto
Ação: write concise text with facts from the collections and mark the gaps.
Conjunto: GPT redige; Gemini revisa fonte e estilo na rodada seguinte.
```

```markdown
### Terminal A | CV-T4-R
Tamanho: P (read-only and report)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Papel e limites: revisor, N1 de risco baixo. SOMENTE LEITURA.
Autor: Terminal C
Canais: Terminal C (direct correction cycle for P adjustments) | max 2
Ciclo direto: Terminal C
Ação: check sources and style; P adjustments go to the author for correction.
Pronto quando: report with a verdict and the adjustments applied.
```

## Errors the batch or the user caught (avoid)

- **"I put the three steps in a single terminal for convenience"** (`REG-T1`): independent steps must go to free terminals in the same round; the batch checks the `## Plano` structure (fields, IDs, `Paralelo:` on distinct terminals, `Única:`, `-R` for `M`/`G` authorship), but good decomposition is still the Maestro's job.
- **Independent tasks queued in the same terminal while others were free:** in another project, that queue delayed the work; the batch now holds a queue without `Sequência:` and a strong reason.
- **"I dispatched before reading"** (`REG-T1`): reading `roteamento.md`, `prompts.md` and `exemplos.md` avoids `RETIDO (custo)`, `RETIDO (equilíbrio)` and `RETIDO (quebra)`.
- **Using a heavy/expensive model for a simple task**: using `Sol`/`Hydrogen medium` for mechanical collection when `OpenCode grátis`, `Luna` or `low` are enough.
- **A `G` implementation task without slicing**: a large feature in a single agent causes rework; break it into `P`/`M` slices or use a Líder de frente.
- **Omitting the graph and the cross-family review**: when `graphify-out/` exists, the footer asks for `GRAPHIFY:` and warns if it is missing; in N2+ or `M`/`G` authorship, providing an `-R` from another family is the Maestro's job.
