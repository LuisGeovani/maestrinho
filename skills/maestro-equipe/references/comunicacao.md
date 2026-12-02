# Comunicação com os terminais

Protocolo para o despacho chegar, o produtor saber o que fazer e o retorno voltar inteiro, sem gastar o contexto do Maestro. Resultados dos testes que embasam isto: `docs/testes/` do repositório da skill.

## 1. Nomes

- **Seu nome** para o ask back é o que aparece em `You:` no `maestri list` (ex.: "Claude Code", "Maestro"). Nunca assuma "Maestro". O `maestri_batch.py` descobre sozinho.
- **Nomes dos produtores:** exatamente como o `maestri list` imprime; de outro workspace, `Nome @ Workspace`.

## 2. Despachar

### Bloco de plano

Antes da primeira seção `### `, escreva este bloco em toda rodada com autoria:

```
## Plano
Pedido: <1 linha>
Tarefas: <ID> (<tipo>, <terminal>, <família>), ...
Paralelo: <IDs desta rodada que rodam juntos>        (opcional)
Sequência: <ID> depois de <ID> porque <motivo>       (opcional, repetível)
Única: <motivo>                                       (obrigatório se a rodada tem 1 seção de autoria e Tarefas lista só 1 tarefa)
Conjunto: <como as famílias cooperam: autor, revisor, testador>
```

O batch retém sem plano rodadas com autoria (IDs sem `-R`, `-C<n>` ou `-V<n>`). Inclua todo ID de seção em `Tarefas:`; IDs em `Paralelo:` devem ser seções deste arquivo em terminais diferentes. Autoria `M` ou `G` precisa de `<ID>-R` em `Tarefas:`. Passos independentes vão para terminais diferentes na mesma rodada; conveniência não justifica reuni-los num só.

A sub-rodada de um Líder de frente (`<ID>-sub.md`, com orçamento e equipe autorizados) dispensa o bloco: vale o plano do despacho do Líder; o Maestro continua responsável pela revisão cruzada final.

Exemplo, com revisões em rodada posterior:

```
## Plano
Pedido: implementar e documentar a regra.
Tarefas: EX-T1 (autoria, Prisma, Gemini), EX-T2 (autoria, Sol, GPT), EX-T1-R (revisão, Sol, GPT), EX-T2-R (revisão, Prisma, Gemini)
Paralelo: EX-T1, EX-T2
Sequência: EX-T1-R depois de EX-T1 porque revisa a entrega
Sequência: EX-T2-R depois de EX-T2 porque revisa a entrega
Conjunto: Gemini e GPT produzem em paralelo e revisam a entrega da outra família.
```

Escreva o despacho em `.maestri/despachos/<rodada>.md` (Write) ou passe pelo stdin, e rode **em background** com o recurso da ferramenta (`run_in_background`), nunca com `&` no shell:

```
python <skill>/scripts/maestri_batch.py .maestri/despachos/R03.md
```

Formato (texto puro; aspas, acentos e `C:\caminhos` vão como estão):

```
## Plano
Pedido: executar as duas tarefas.
Tarefas: R03-T1 (autoria, Prisma, Gemini), R03-T2 (autoria, Faísca, GPT), R03-T2-R (revisão, Prisma, Gemini)
Paralelo: R03-T1, R03-T2
Sequência: R03-T2-R depois de R03-T2 porque revisa a entrega
Conjunto: Gemini e GPT produzem; Gemini revisa a autoria GPT.
### Prisma | R03-T1
Tamanho: P
Roteamento: Hydrogen medium | custo 30 | descartado: Hydrogen low porque exige código N2
<prompt da tarefa>
### Faísca | R03-T2
Tamanho: M
Roteamento: Sol medium | custo 120 | descartado: Hydrogen medium porque revisão pede outra família
<prompt da tarefa>
```

O script confere se os destinos estão conectados, **espera cada terminal ficar pronto** (tela estável com o campo de prompt; até 90 s), cria `.maestri/relatorios/`, acrescenta a cada prompt o **rodapé de relatório** com o seu nome real, monta o JSON com o escape certo, envia com `maestri ask --batch` (dividindo lotes grandes por causa do limite de linha de comando do Windows) e resume cada retorno lendo o STATUS do arquivo de relatório.

Seções do mesmo terminal formam uma fila na ordem do arquivo, com IDs distintos. Outros terminais seguem em paralelo.
Um relatório pronto ou parcial libera a próxima seção. Bloqueio ou fim da espera sem relatório interrompe só aquela fila.
`--espera` vale por etapa da fila. Com `--sem-rodape`, use uma única seção por terminal.

Antes do envio, o script aplica **travas** por seção:
- **Trava de equilíbrio (`RETIDO (equilíbrio)`):** identifica o pool do destino pela formação em `.maestri/equipe.md` (ou pelo rodapé da tela no Antigravity) e compara contra o pool pago elegível mais folgado. A trava vale igual para todos os pools pagos (Gemini, GPT e Claude): uma diferença de 15 pontos percentuais ou mais retém a seção. Para liberar, comece uma linha da própria seção com `Motivo pool:` seguido da justificativa na mesma linha. OpenCode grátis sempre passa; pool desconhecido ou leitura desatualizada gera aviso.
- **Trava de custo (`RETIDO (custo)`):** lê as linhas obrigatórias `Tamanho: P|M|G` e `Roteamento: <modelo> <effort> | custo <n> | descartado: <par mais barato> porque <motivo>` (`roteamento.md` §4) e retém como `RETIDO (custo)` quando **`custo ≥ 100` e falta justificativa válida no campo de descarte**. Nesse mesmo limiar, também retém motivo que cita contexto ou mesmo terminal sem raiz real (lógica, julgamento, risco, segurança, família, depura, integra, algoritmo, concorr, ambíg). O script valida **texto não vazio depois de `descartado:` e depois de `porque`, dentro do mesmo campo entre `|`** (inclusive em modelo leve, como `Hydrogen high` M = 180). Para liberar: quebre tarefa `G` em fatias `P`/`M`, escolha um par mais barato, ou preencha esse campo na linha `Roteamento:` explicando qual par mais barato foi descartado e por quê.

Ordem: veto → equilíbrio → modelo desconhecido → pesado → custo → quebra → pronto → plano. `RETIDO (modelo desconhecido)` exige cadastrar peso e degrau no catálogo e na lista do batch; `RETIDO (pesado)` exige `Pesado: <N3 de risco|Conselho|escalada|MCP Lazy> — <motivo>` para Neon, Opus, Astra e Fable (escalada após 2 falhas no degrau abaixo); `RETIDO (quebra)` exige `Indivisível: <motivo>` em M/G com 2+ itens numerados entre Ação e aceite; `RETIDO (pronto)` exige `Pronto quando:`, `Aceite:` ou `Valide com:` não vazio por seção, exceto em `--sem-rodape` e sub-rodada já validada. `Autor:` só vale em revisão (papel revisor/revisora ou ID -R/-R<n>); fora dela gera aviso.

O resumo inclui `Custo por degrau: básico · intermediário · pesado`: básico = Luna, Haiku, Terra, Flash, grátis e Hydrogen low; pesado = Neon, Opus, Astra e Fable; intermediário = resto. O log registra `degrau`. O resumo mostra os envios por família e cada entrega confirmada entra em `.maestri/distribuicao.log` (com custo estimado, tamanho e uso do pool). Com `--mostrar`, o resumo e os prompts refletem o que passaria pelas travas, sem envio nem registro.

Por que esperar: nos testes, despachar para um terminal que ainda abria (logo após `recruit` ou `--replace`) **perdeu o Enter** (o texto ficou parado na caixa de entrada) ou **cortou o começo** do prompt. Se mesmo assim o texto ficar parado, o script manda um Enter e espera o arquivo de relatório. Pedido de confiança de pasta na tela: o script não envia e avisa.

Nunca:
- monte JSON na mão nem passe o prompt como argumento de `maestri ask` com caminho do Windows: o CLI decodifica `\n` e `\t` nos argumentos (`C:\novo` vira quebra de linha);
- reenvie um prompt porque o `ask` demorou: rode `maestri check "Nome"` uma vez e espere.

## 3. Retorno: relatório em arquivo + aviso curto

Cada produtor, ao terminar (ou ao bloquear):
1. grava o relatório completo em `.maestri/relatorios/<ID>.md` (TAREFA, STATUS, ARQUIVOS, VALIDAÇÃO, PENDÊNCIAS, VISÃO opcional);
2. avisa com `maestri ask "<seu nome>" "<ID> <pronto|parcial|bloqueado>: .maestri/relatorios/<ID>.md"`.

O rodapé do relatório reforça que outros arquivos só podem ser gravados se o despacho autorizar.

Por que assim: o aviso curto não tem aspas internas (o PowerShell 5.1 come aspas de argumentos), nem barras invertidas (`\n`/`\t`), nem tamanho para cortar; o relatório completo fica em disco para o revisor ler direto e para auditoria. O aviso resolve o `ask` pendente do lote, então a notificação do background chega com o status.

IDs: use um ID novo para cada rodada de correção (`R03-T1-C1`); continuação após `parcial` usa `<ID>-P1` (depois `-P2` etc.), para não confundir com o relatório anterior.

## 4. Esperar sem gastar

- Resumo de custos da distribuição: `python skills/maestro-equipe/scripts/resumo_custos.py [--desde AAAA-MM-DD] [--rodada PREFIXO]`.
- Depois de despachar: responda ao usuário em poucas linhas e **encerre o turno**. Sem polling, sem `sleep`, sem `maestri check` em loop.
- **Alertas em tempo real (vigia):** o batch grava cada alerta na hora em `.maestri/alertas.log` (`<HH:MM:SS> <rodada> <TIPO> <terminal> <ID>: <detalhe>`, `<rodada>` = nome do arquivo de despacho sem extensão; stdin: `stdin-<hora>`). Antes de lançar o batch em background, no Claude Code arme a ferramenta **Monitor** com `python <SKILL>/scripts/vigiar.py <rodada> [--timeout <min>]` (timeout do Monitor 30 min; se expirar sem `FIM`, rearme). O vigia exibe os alertas a partir do último `INICIO` da rodada e encerra no primeiro `FIM` depois dele, mesmo que o batch já tenha terminado. Em logs sem `INICIO`, reexibe os alertas após o último `FIM` histórico e espera um novo `FIM`. Se o `FIM` esperado não chegar, emite `VIGIA_TIMEOUT` e sai com código 2 após o timeout próprio (padrão 60 min). Cada linha exibida vira uma notificação. Sem alertas, espere a notificação do batch, como antes. Eventos gravados antes de o vigia abrir são ignorados; uma recusa imediata do batch chega pela notificação do próprio batch. Em ferramenta sem Monitor, leia `.maestri/alertas.log` quando receber qualquer aviso. Limiares do batch: `--ocioso-min` (padrão 2) e `--parado-min` (padrão 10).

| Alerta (`alertas.log`) | Significa | Faça |
|---|---|---|
| `INICIO` | início da execução do batch, com a contagem de seções | delimita a execução que o vigia acompanha |
| `PERMISSAO_PENDENTE` | menu de permissão que o destravador não resolveu; repete a cada 5 min com "ainda pendente há N min" | `maestri check "<terminal>"` e decida pelo §6 |
| `OCIOSO_SEM_RELATORIO` | prompt pronto e tela estável há ≥ `--ocioso-min` após o envio, sem relatório do ID | `maestri check` uma vez; reenvie o despacho ou peça o relatório |
| `PARADO` | tela idêntica há ≥ `--parado-min`, sem relatório nem menu (possível travamento) | `maestri check`; se travado, `maestri recruit "<terminal>" --preset P --replace "<terminal>"` e reenvie |
| `REINICIADO` / `ERRO` | os casos do batch, agora em tempo real | trate como na tabela abaixo |
| `FIM` | última linha da rodada, com contagem `pronto/parcial/bloqueado/sem relatório` | o `vigiar.py` encerra; leia o resumo do batch |

- Quando a notificação do background chegar, leia só o resumo do script. Casos:

| O resumo diz | Faça |
|---|---|
| `pronto` / `parcial` (+ `veredito` em revisão) | leia o relatório (só o necessário para decidir) |
| `bloqueado` | leia o motivo no relatório; produtor que recebeu despacho cortado ou vago reporta bloqueado: reenvie completo |
| `RETIDO (equilíbrio)` | reencaminhe para um pool mais folgado ou justifique o destino em `Motivo pool:`. Em revisão, `Autor: <Terminal>` ou `Ciclo direto: <Terminal>` exclui os pools da família do autor da comparação |
| `RETIDO (custo)` | quebre a tarefa (se `Tamanho: G`), escolha um par modelo × effort mais barato, ou preencha na linha `Roteamento:` um campo entre `|` com texto não vazio depois de `descartado:` e depois de `porque` (`custo ≥ 100` exige justificativa) |
| `RETIDO (modelo desconhecido)` | cadastre peso e degrau em `references/modelos.md` e na lista do `maestri_batch.py`. |
| `RETIDO (pesado)` | use o intermediário ou declare `Pesado: <categoria> — <motivo>`; escalada após 2 falhas no degrau abaixo. |
| `RETIDO (quebra)` | quebre M/G por item ou declare `Indivisível: <motivo>` para 2+ itens numerados na Ação. |
| aviso: aprovei a confiança da pasta de papel | normal na 1ª vez de cada terminal Antigravity/Codex; nada a fazer |
| NÃO ENVIADO, confiança de pasta fora de `.maestri/roles` | olhe com `maestri check`; aprove só se a pasta for do projeto e rode o despacho de novo só para ele |
| relatório ANTERIOR a este despacho | o produtor não gravou o novo: `maestri check "Nome"` uma vez; use ID novo por rodada |
| `PERMISSAO aprovado/negado: <terminal>: <comando>` | o batch enviou a opção de uso único ou de recusa. Consulte `.maestri/permissoes.log` para ver a decisão |
| `PERMISSAO pendente: <terminal>: <comando>` ou `PENDENTE, pedido de permissão` | confira a tela com `maestri check "Nome"` e decida conforme o §6. Se o envio da tecla ficou indeterminado, confirme o estado antes de tentar de novo |
| `REINICIADO: <terminal>` | sem relatório novo, o batch reenvia o despacho original com aviso uma vez. Se outro banner de abertura aparecer após o terminal voltar a trabalhar ou mudar de versão, confira a tela e o progresso antes de reencaminhar |
| terminou sem relatório (tela mostra outra coisa, ex.: comando do usuário) | o despacho se perdeu: confira com `git status` que nada mudou e reenvie |
| `CANAL estourou teto` / `CANAL sem resposta` / `ciclo direto sem acordo` (relatório `bloqueado`, §9) | o produtor escalou: leia o motivo e a conversa em `.maestri/conversas/<ID>.md`; responda você mesmo, ajuste o despacho (nova linha `Canais:`) ou decida entre as visões. Não reabra o canal sem novo despacho |
| ERRO / sem resposta em N min | `maestri check "Nome"`; se travou, `maestri recruit "Nome" --preset P --replace "Nome"` e reenvie |

- Avisos que chegam enquanto você está ocupado ficam na fila e entram como mensagens novas.
- Na retomada, o batch anterior encerra sozinho a espera da seção quando chega um relatório novo `<ID>-C<n>.md` ou outro batch assume o mesmo terminal.
- Se precisar esperar algo fora do lote, espere pelo **arquivo** (`.maestri/relatorios/<ID>.md`), nunca por um texto na tela do terminal: a tela rola e o texto some.

## 5. Perguntar ao usuário

- **Com tarefa em andamento, não abra diálogo de pergunta (AskUserQuestion):** o aviso de um terminal é digitado no seu terminal e pode responder ou fechar o diálogo. Faça a pergunta em texto, no fim da resposta, e continue só o que não depende dela.
- Sem nada em andamento, o diálogo é o melhor jeito (opção recomendada primeiro).

## 6. Permissões dos produtores

- **Aprovar (uma vez):** leitura; edição e comandos dentro das pastas da tarefa; build, teste, lint; o próprio `maestri ask` de aviso; dependência que a tarefa pediu e existe no registro oficial.
- **Negar:** escrita fora do escopo; operações de escrita do Git por produtor (inclusive commit e push); pacote ou `npx` não pedido; `.env` reais, chaves, credenciais; rede para destino desconhecido; comando destrutivo; mudança de configuração global; controle do computador.
- `gh` só leitura (checks, view, status) é permitido quando o despacho autoriza; `gh pr create` só se o despacho disser que o usuário autorizou aquele PR e a branch já foi enviada pelo Maestro.
- Na dúvida, pergunte ao usuário. "Sempre permitir" só para padrões seguros e repetidos.

### Destravador do batch

Enquanto aguarda os relatórios, o batch sonda as telas a cada 30 s. Reconhece menus de shell por ferramenta, exige o comando completo em uma linha e aplica a allowlist e o deny de `configurar_antigravity.py`. O deny tem precedência. Para Git, o caso `-C ../../..` (raiz a partir da pasta de papel) é avaliado como o comando equivalente na raiz. Comandos ambíguos, com agrupamento do shell ou fora das listas ficam pendentes. O batch envia no máximo uma tecla por pedido visível e grava hora UTC, terminal, comando e decisão em `.maestri/permissoes.log` (JSON por linha).

| Ferramenta | Pedido de shell que o batch procura | Tecla de uso único / recusa |
|---|---|---|
| Antigravity | menu numerado de shell fora do sandbox, como “Run this command outside the sandbox?” [não confirmado] | número da opção “Allow once” (normalmente `1`) / número de “Deny”, quando visível [texto não confirmado] |
| Codex | “Would you like to run the following command?”, “Allow this command” ou “Approve this command” [não confirmado] | atalho mostrado na opção “Yes, proceed” ou “Allow once” / atalho mostrado em “No” ou “Deny” (`esc` vira `\e`) [não confirmado] |
| Claude Code | “Do you want to proceed?” seguido de menu numerado [não confirmado] | número de “Yes” ou “Allow once” / número de “No” ou “Deny” [não confirmado] |
| Outros ou desconhecido | sinal de pedido de permissão, ferramenta/MCP ou acesso a arquivo | tratamento manual após `PERMISSAO pendente` |

### Permissões no Antigravity (`agy`)

- `PERMISSAO_PENDENTE` chega em tempo real pelo `vigiar.py` (§4); não espere o resumo final para destravar.
- O `agy` pede permissão para quase tudo: ferramenta MCP, leitura/acesso a arquivo fora da pasta de papel e comandos fora do sandbox.
- Não existe modo "aprovar tudo": `shift+tab` cicla apenas `auto → plan → default → accept-edits`.
- Quando receber `PERMISSAO pendente`, o Maestro pode conferir o menu com `maestri check "<nome>"` e decidir o que aprovar no escopo:
  - **Ferramenta / MCP (leitura):** `maestri ask "<nome>" --raw "2"` (sempre nesta conversa) ou `"3"` (persistir nas configurações).
  - **Ferramenta que escreve em serviço externo** (ex.: editar design no Canva, publicar): preferir `"2"` (só nesta conversa).
  - **Acesso a arquivo fora da pasta:** `maestri ask "<nome>" --raw "1"`.
  - **Comando de shell fora do sandbox** (`curl`, `python`, PowerShell autorizado no escopo): `maestri ask "<nome>" --raw "1"` (uma vez) ou `"2"` (sempre nesta conversa, se o menu oferecer; confirme o número da opção na tela).
- Terminais Antigravity têm autorização para rodar fora do sandbox nos comandos do escopo do despacho; não tratar como violação.

## 7. Notas do Maestri como quadro

- Quadro da rodada: `maestri note create --name "Quadro RNN" --stack "Rodadas"`; **só o Maestro escreve** (`maestri note edit`), a partir dos relatórios. Modelo em `documentos.md`.
- Brief grande e estável (contrato, decisões): nota própria, travada pelo usuário, e o despacho cita o nome da nota (o produtor precisa estar conectado a ela: `maestri connect "Brief" "Nome"`).

## 8. Quando o Maestri falha

- Qualquer erro de conexão ou pipe: `maestri debug` primeiro.
- Agente em floor ou workspace descarregado é acordado pelo `ask`; se disser que ainda está iniciando, o script reenvia uma vez.
- Terminal que voltou ao shell depois de uma atualização da ferramenta: `maestri recruit "Nome" --preset P --replace "Nome"` (mantém papel, conexões e posição; o histórico se perde, então reenvie o contexto).
- O classificador do modo automático do Claude Code pode bloquear `recruit --replace`, `git commit` ou `push` do Maestro: explique ao usuário e peça que ele aprove ou rode.

## 9. Canais entre produtores (Ciclo direto padrão em correção pequena; consulta limitada)

### Líder de frente (L1–L3)

**L1 — despacho do Maestro:** a linha opcional `Equipe: <T1>, <T2>[, ...] | orçamento <n>` torna o destino Líder. O batch confere cada membro no `maestri list` e o Líder no degrau intermediário (Hydrogen medium/high, Argon, Sol, Sonnet); básico ou pesado gera seção NÃO ENVIADA com motivo. Conecta Líder↔cada membro pela função dos canais e registra em `.maestri/canais.log`; grava ou atualiza `.maestri/lideres.json` por nome do Líder: `{"id": "<ID>", "equipe": ["<T1>", "<T2>"], "orcamento": <n>, "criado": "<UTC ISO>"}`.

O rodapé `LÍDER DE FRENTE` manda ler o código necessário; escrever `.maestri/despachos/<ID>-sub.md` no molde PACIF com `Tamanho:`, `Roteamento:` e `Pronto quando:` por fatia, fatiada por frente e entregável (uma seção por produtor e por frente; nunca junte frentes distintas como "front e doc" no mesmo bloco), só para a equipe e no menor degrau apto; executar `python <caminho absoluto do maestri_batch.py> .maestri/despachos/<ID>-sub.md` em background e esperar os avisos; validar cada fatia por comando ou teste sem reler diff linha a linha e reenviar correções como seções `<fatia>-C1` em nova versão do mesmo `.maestri/despachos/<ID>-sub.md`, à mesma equipe e dentro do orçamento; o Líder não usa Ciclo direto. Nunca git, recruit, connect ou modelo pesado; soma dos custos ≤ orçamento. Ao fim grave UM relatório ao Maestro com tabela fatia → terminal → custo → status; orçamento estourado ou impasse exige `STATUS: bloqueado`. O Maestro despacha a revisão cruzada final (família ≠ Líder e ≠ trabalhadores quando houver) e faz o commit.

**L2 — sub-rodada:** se `You:` no `maestri list` não tem `maestro: true`, o batch exige entrada em `lideres.json` para esse nome e arquivo `<ID>-sub.md` com o ID da entrada. Cada seção só pode ter membro da equipe como destino; outro gera NÃO ENVIADO. `Equipe:` dentro da sub-rodada é proibida (NÃO ENVIADO). Cada seção fica no máximo no degrau intermediário: pesado gera `RETIDO (pesado)` mesmo com `Pesado:`. Some os custos acumulados na ordem das seções; a primeira que excede o orçamento e todas as seguintes ficam `RETIDO (orçamento): <soma>/<orçamento>`. As demais travas valem igualmente, com exceção do bloco de plano dispensado nesta sub-rodada.

**L3 — destravador do batch do Maestro:** pedido de shell do Líder para `python ...maestri_batch.py .maestri/despachos/<ID>-sub.md`, com caminho do script terminando em `scripts/maestri_batch.py`, só é aprovado se `lideres.json` tiver esse Líder com esse ID. Outro arquivo, outro terminal ou ausência da entrada é negado e logado; `maestri connect`, `recruit` e git de escrita vindos do Líder continuam negados.

`Equipe:` não é Ciclo direto. A delegação por batch à equipe é a exceção específica de `Equipe:`; não amplia os canais de consulta abaixo nem autoriza o Líder a conectar terminais.

**Ciclo direto como padrão em correção pequena:** revisão N1/N2 de risco baixo com apontamentos de tamanho P sai com `Ciclo direto:` ligado; revisor e autor fazem 1 ciclo `-C1` e o veredito chega conferido. O Maestro entra se houver discordância, `-C2` ou risco. `Canais:` para o autor perguntar fato ao Batedor permite no máximo 2 mensagens, registradas no relatório. Sem conversa livre: ela custa nos dois contextos, interrompe o outro terminal e pode gerar acordo sem árbitro e sem registro. O Maestro decide, integra e commita; respostas de consulta são só leitura e não mudam escopo nem contrato.

**Como liga:** o despacho traz a linha `Canais: <Par> (<motivo>)[, <Par2> (<motivo>)] | max <n>` (`max` até 2 perguntas por tarefa; `prompts.md` §0). Sem essas linhas, aplicam-se os canais padrão; `Equipe:` autoriza somente a delegação específica de Líder acima.

**Fatos confirmados (testes CAN-T1, T2, T2b):**
- Sem `maestri connect "A" "B"`, `maestri ask` de produtor para produtor falha na hora (`No connection to 'X'. Connect terminals first in the canvas.`, exit 1): **a conexão é o controle de acesso**.
- Com conexão, `maestri ask "Par" "texto"` **bloqueia** até o par responder (par ocioso: ~9 s; par ocupado: ~123 s).
- Par ocupado: a mensagem **fica na fila** e é entregue depois do comando ou turno atual; não interrompe nem se perde.
- Se o par responde com outro `maestri ask` em vez de responder no turno, a resposta chega ao solicitante como prompt novo: **comportamento a evitar**.

**Protocolo (consulta):**
1. O solicitante grava a pergunta em `.maestri/conversas/<ID>.md` (modelo em `documentos.md`) e roda, com limite de **300 s**: `maestri ask "<Par>" "<ID> pergunta: .maestri/conversas/<ID>.md"` (sem aspas internas nem barras invertidas).
2. O par lê o arquivo, grava a resposta no **mesmo arquivo** e **responde no próprio turno** com uma linha curta (`<ID> respondido`). **Nunca** responde com outro `maestri ask`.
3. O solicitante lê a resposta no arquivo e segue a tarefa.

**Direção única:** quem consome pergunta ao dono (contrato, fato mapeado); o dono nunca pergunta de volta.

**Proibido pelo canal:** pedir trabalho novo, mudar escopo ou contrato, git, recrutar, `connect`, segredos, e falar com quem não está na linha `Canais:`/`Ciclo direto:`.

**Ciclo direto (só revisão):** com `Ciclo direto: <Autor>` no despacho do revisor, vale **1 ciclo** — o despacho original do autor (ou a correção) também precisa autorizar o ciclo com `Ciclo direto: <Revisor>` e `Canais:`; sem isso, o autor só responde em leitura. O revisor manda os apontamentos ao autor pelo canal; o autor corrige como `<ID da tarefa do autor>-C1` (o batch retira o sufixo de revisão `-R` ou `-R<n>`) e responde no turno; o revisor confere e **só então** grava o veredito ao Maestro. Use `Papel e limites: revisor, N1 de risco baixo` ou `Papel e limites: revisor, N2 de risco baixo`. O batch também aceita `Risco: baixo` em linha própria com revisor e N1/N2 em `Papel e limites:`. N2 de risco alto e N3 seguem com `-V1` mediado pelo Maestro (`fluxos.md`).

**Escala ao Maestro** (relatório `STATUS: bloqueado`, como hoje, com o motivo na primeira linha de PENDÊNCIAS): `CANAL estourou teto` (passou do `max`), `CANAL sem resposta` (300 s sem retorno), `ciclo direto sem acordo` (discordância após 1 ciclo) ou necessidade de mudar escopo. O produtor não insiste nem tenta outro caminho.

**Conexão pelo batch:** antes do envio, o `maestri_batch.py` roda `maestri connect` só para os pares declarados e registra em `.maestri/canais.log` se cada ligação foi criada ou já existia. O Maestro delega a conexão ao batch. O CLI atual não oferece desconexão. O resumo lista as ligações novas, que permanecem no canvas e podem ser removidas manualmente. O relatório do produtor registra o uso na seção `CONVERSAS` (`documentos.md`).
