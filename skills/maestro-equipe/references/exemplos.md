# Exemplos de despachos bem planejados

Leia antes do primeiro despacho em um workspace novo. Os dois exemplos abaixo são despachos reais encurtados apenas no corpo das seções.

## Exemplo 1 — Revisões cruzadas em paralelo (`REV-1.md`)

Por que está bem planejado:
- **Decomposição e paralelo:** três revisões independentes (`PLN-T1-R`, `PLN-T2-R`, `PND-T1-R`) vão na mesma rodada para três terminais distintos (`Sol`, `Cinza`, `Neblina`), sem esperar uma pela outra.
- **Família diferente do autor:** código Gemini (`PLN-T1`) é revisado por GPT (`Sol`); texto/hook GPT (`PLN-T2`, `PND-T1`) é revisado por Gemini (`Cinza`, `Neblina`).
- **Tamanho e effort:** revisão só-leitura marcada como `Tamanho: P` com `medium` (custo 30–40), sem desperdiçar modelo pesado.
- **Critério de pronto:** cada seção fecha com comando de validação literal e veredito esperado.

```markdown
## Plano
Pedido: revisão cruzada das entregas PLN-T1, PLN-T2 e PND-T1 antes do commit.
Tarefas: PLN-T1-R (revisão, Sol, GPT), PLN-T2-R (revisão, Cinza, Gemini), PND-T1-R (revisão, Neblina, Gemini)
Paralelo: PLN-T1-R, PLN-T2-R, PND-T1-R
Conjunto: cada revisor é de família diferente do autor (PLN-T1 Gemini → GPT; PLN-T2 e PND-T1 GPT → Gemini)

### Sol | PLN-T1-R
Tamanho: P (só leitura; único arquivo escrito: o relatório)
Roteamento: gpt-6.2-sol medium | custo 40 | mínimo apto
Motivo pool: Codex lm com ~78% livre; revisora GPT de código Gemini
Ação (só leitura; não edite): `git diff -- skills/maestro-equipe/scripts/maestri_batch.py skills/maestro-equipe/tests/` e rode `python -m unittest discover -s skills/maestro-equipe/tests`.
Pronto quando: `.maestri/relatorios/PLN-T1-R.md` existir com veredito e saída literal.

### Cinza | PLN-T2-R
Tamanho: P (só leitura; único arquivo escrito: o relatório)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Ação (só leitura; não edite): confira `SKILL.md`, `references/comunicacao.md` e `maestro/inicio.py` contra `maestri_batch.py` e cheque acentos.
Pronto quando: `.maestri/relatorios/PLN-T2-R.md` existir com veredito.

### Neblina | PND-T1-R
Tamanho: P (só leitura; único arquivo escrito: o relatório)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Ação (só leitura; não edite): confira corte de 40 linhas/3000 chars em `inicio.py`, rode o hook ao vivo e `test_inicio_maestro.py`.
Pronto quando: `.maestri/relatorios/PND-T1-R.md` existir com veredito.
```

## Exemplo 2 — Correções em paralelo + verificação na rodada seguinte (`COR-1.md`)

Por que está bem planejado:
- **Paralelo e sequência:** `PLN-T1-C1` (`Neblina`) e `PND-T1-C1` (`Seixo`) editam arquivos disjuntos em paralelo; `Sequência:` apenas documenta que `PLN-T1-V1` depende de `PLN-T1-C1` (não faz o batch esperar entre terminais), por isso `PLN-T1-V1` vai numa rodada seguinte, só depois que `PLN-T1-C1.md` chegar.
- **Menor degrau apto:** ajuste mecânico de 2–4 linhas de texto (`PND-T1-C1`) vai em `gpt-6.1-terra low` (custo 10); correção de código/teste (`PLN-T1-C1`) fica em `Hydrogen medium` (custo 30).
- **Indivisibilidade explícita:** `PLN-T1-C1` declara `Indivisível:` porque altera a mesma função e seus testes.

```markdown
## Plano
Pedido: correções aceitas das revisões PLN-T1-R e PND-T1-R antes do commit.
Tarefas: PLN-T1-C1 (correção, Neblina, Gemini), PND-T1-C1 (correção, Seixo, GPT), PLN-T1-V1 (verificação, Sol, GPT)
Paralelo: PLN-T1-C1, PND-T1-C1
Sequência: PLN-T1-V1 depois de PLN-T1-C1 porque verifica a correção (rodada seguinte, após entrega confirmada)
Conjunto: cada autor corrige o próprio trabalho; a revisora GPT original verifica a trava na rodada seguinte

### Neblina | PLN-T1-C1
Tamanho: P (skills/maestro-equipe/scripts/maestri_batch.py e tests/test_plano_batch.py, poucas linhas)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Indivisível: três ajustes na mesma função avaliar_plano/separar_plano e nos mesmos testes
Ação: aplicar apontamentos 1–3, mover contexto comum em `test_equilibrio.py` e rodar `unittest`.
Pronto quando: os ajustes e testes existirem e a suíte passar.

### Seixo | PND-T1-C1
Tamanho: P (skills/maestro-equipe/SKILL.md e references/comunicacao.md, 2–4 linhas)
Roteamento: gpt-6.1-terra low | custo 10 | mínimo apto
Ação: restaurar "Resumo curto" em `SKILL.md:53` e documentar exceção de sub-rodada em `comunicacao.md`.
Pronto quando: as duas linhas estiverem corrigidas e sem `?` no lugar de acentos.
```

## Exemplo 3 — Contrato primeiro + paralelo com `Ciclo direto:` (`API-1.md` → `API-2.md` → `API-3.md`)

Por que está bem planejado:
- **Contrato aprovado antes do paralelo:** a rodada 1 fecha endpoints/funções, **tipos**, formatos e erros em `.maestri/contexto/contrato-API.md`; o Maestro aprova o arquivo antes de despachar a rodada 2.
- **Paralelo sem negociação lateral:** back (`Sol`, GPT) e front (`Prisma`, Gemini) seguem o contrato aprovado; se acharem erro nele, devolvem `STATUS: bloqueado` com `CONTRATO:` em vez de negociar entre si.
- **Ciclo direto na revisão N2 de risco baixo:** a rodada 3 usa `Ciclo direto: <Autor>` com `Papel e limites: revisor, N2 de risco baixo`, resolvendo ajustes pequenos sem viagem extra pelo Maestro.

```markdown
## Plano
Pedido: fechar contrato de API antes de implementar back e front.
Tarefas: API-T1 (autoria, Sol, GPT)
Única: back e front dependem do contrato aprovado em .maestri/contexto/contrato-API.md
Conjunto: GPT redige o contrato para o Maestro aprovar antes do paralelo.

### Sol | API-T1
Tamanho: P (.maestri/contexto/contrato-API.md)
Roteamento: gpt-6.2-sol medium | custo 40 | mínimo apto
Ação: fechar endpoints/funções, tipos, formatos e erros em `.maestri/contexto/contrato-API.md`.
Pronto quando: contrato salvo e aprovado pelo Maestro.
```

```markdown
## Plano
Pedido: implementar back e front consumindo `.maestri/contexto/contrato-API.md` aprovado.
Tarefas: API-T2 (autoria, Sol, GPT), API-T3 (autoria, Prisma, Gemini), API-T2-R (revisão, Prisma, Gemini), API-T3-R (revisão, Sol, GPT)
Paralelo: API-T2, API-T3
Sequência: API-T2-R depois de API-T2 e API-T3-R depois de API-T3 (rodada 3)
Conjunto: GPT no back e Gemini no front em paralelo; revisão cruzada na rodada 3.

### Sol | API-T2
Tamanho: M (src/api/ e tests/api/)
Roteamento: gpt-6.2-sol medium | custo 120 | descartado: Hydrogen medium porque revisão pede outra família
Ação: implementar endpoints seguindo `.maestri/contexto/contrato-API.md`; se houver inconsistência no contrato, pare com `STATUS: bloqueado` e `CONTRATO:` (não negocie com o front).

### Prisma | API-T3
Tamanho: M (src/ui/ e tests/ui/)
Roteamento: gemini-4-hydrogen medium | custo 90 | mínimo apto
Ação: implementar tela seguindo `.maestri/contexto/contrato-API.md`; se houver inconsistência no contrato, pare com `STATUS: bloqueado` e `CONTRATO:` (não negocie com o back).
```

```markdown
### Prisma | API-T2-R
Tamanho: P (só leitura; único arquivo escrito: o relatório)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Papel e limites: revisor, N2 de risco baixo. SOMENTE LEITURA em `src/api/` e `.maestri/contexto/contrato-API.md`.
Ciclo direto: Sol
Ação: revisar `API-T2` contra `.maestri/contexto/contrato-API.md`; ajustes curtos seguem direto com `Sol` (`API-T2-C1`).
```

## Exemplo 4 — Coleta em 3 famílias, autoria, revisão cruzada e correção (`CV-1.md` → `CV-2.md` → `CV-4.md`)

Por que está bem planejado:
- **Livres antes do pedido:** a linha `Livres:` registra o mapa no planejamento; é prática nova, acrescentada ao exemplo.
- **Coletas disjuntas:** três fontes seguem no mesmo lote para três terminais e famílias, com Haiku no degrau básico (custo 2–5), Terra (20) e Hydrogen (30).
- **Autoria e revisão:** GPT redige após as coletas; Gemini revisa depois, com `Canais:` e `Ciclo direto:` para ajustes pequenos.

```markdown
## Plano
Livres: Terminal A (Gemini, Hydrogen), Terminal B (Claude, Haiku), Terminal C (GPT, Terra)
Pedido: coletar fontes para o currículo do usuário.
Tarefas: CV-T1 (leitura, Terminal A, Gemini), CV-T2 (leitura, Terminal B, Claude), CV-T3 (leitura, Terminal C, GPT)
Paralelo: CV-T1, CV-T2, CV-T3
Conjunto: fontes independentes; redação e revisão em rodadas seguintes.

### Terminal A | CV-T1
Tamanho: P (coleta e relatório)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Ação: extrair fatos e preferências de estilo da conversa do usuário, com origem.

### Terminal B | CV-T2
Tamanho: P (coleta e relatório)
Roteamento: haiku medium | custo 5 | mínimo apto
Ação: coletar fontes públicas autorizadas, com prova ou pendência.

### Terminal C | CV-T3
Tamanho: P (coleta e relatório)
Roteamento: gpt-6.1-terra medium | custo 20 | mínimo apto
Ação: inventariar projetos locais autorizados, sem presumir autoria.
```

```markdown
## Plano
Livres: Terminal C (GPT, Terra), Terminal A (Gemini, Hydrogen)
Pedido: redigir o currículo do usuário a partir das coletas concluídas.
Tarefas: CV-T4 (autoria, Terminal C, GPT), CV-T4-R (revisão, Terminal A, Gemini)
Sequência: CV-T4-R depois de CV-T4 porque revisa a entrega (rodada seguinte)

### Terminal C | CV-T4
Tamanho: P (entrega e relatório)
Roteamento: gpt-6.1-terra medium | custo 20 | mínimo apto
Ação: redigir texto sucinto com fatos das coletas e marcar lacunas.
Conjunto: GPT redige; Gemini revisa fonte e estilo na rodada seguinte.
```

```markdown
### Terminal A | CV-T4-R
Tamanho: P (somente leitura e relatório)
Roteamento: gemini-4-hydrogen medium | custo 30 | mínimo apto
Papel e limites: revisor, N1 de risco baixo. SOMENTE LEITURA.
Autor: Terminal C
Canais: Terminal C (ciclo direto de ajustes P) | max 2
Ciclo direto: Terminal C
Ação: conferir fontes e estilo; ajustes P seguem ao autor para correção.
Pronto quando: relatório com veredito e ajustes aplicados.
```

## Erros que o batch ou o usuário pegaram (evite)

- **"Botei os três passos num terminal só por conveniência"** (`REG-T1`): passos independentes devem ir a terminais livres na mesma rodada; o batch confere a estrutura do `## Plano` (campos, IDs, `Paralelo:` em terminais distintos, `Única:`, `-R` para autoria `M`/`G`), mas a boa decomposição continua dever do Maestro.
- **Tarefas independentes enfileiradas no mesmo terminal com outros livres:** em outro projeto, essa fila atrasou o trabalho; o batch agora retém fila sem `Sequência:` com motivo forte.
- **"Despachei antes de ler"** (`REG-T1`): ler `roteamento.md`, `prompts.md` e `exemplos.md` evita `RETIDO (custo)`, `RETIDO (equilíbrio)` e `RETIDO (quebra)`.
- **Usar modelo pesado/caro para tarefa simples**: usar `Sol`/`Hydrogen medium` em coleta mecânica quando `OpenCode grátis`, `Luna` ou `low` resolvem.
- **Tarefa `G` de implementação sem fatiar**: feature grande em um único agente gera retrabalho; quebre em fatias `P`/`M` ou use Líder de frente.
- **Omitir grafo e revisão cruzada**: quando existe `graphify-out/`, o rodapé pede `GRAPHIFY:` e avisa se faltar; em N2+ ou autoria `M`/`G`, prever `-R` de outra família é dever do Maestro.
