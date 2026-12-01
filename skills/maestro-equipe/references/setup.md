# Setup da equipe no Maestri

Confirme cada bloco com o usuário antes de executar (presets, papéis, recrutamento e qualquer configuração global). `<SKILL>` é a pasta desta skill; `<RAIZ>`, o caminho absoluto do projeto. Testado em 2026-11-18 (Windows 11, Maestri e80f02c7, Claude Code 2.1.328, agy 1.5.12, Codex 0.170.0, OpenCode 2.3.2): `docs/testes/` do repositório da skill.

## 1. Inventário (sempre primeiro)

```
python <SKILL>/scripts/inventario.py      # CLIs, modelos disponíveis, seu nome no Maestri, cotas
maestri list                              # quem já está conectado (não recrute de novo quem existe)
maestri preset list                       # presets (comando de Maestro)
maestri role list                         # papéis do workspace
```

Comandos de Maestro (`preset`, `role`, `recruit`...) respondendo "This terminal is not the Maestro": o modo Maestro não está ligado **neste** terminal. Peça ao usuário para ligar a opção Maestro no terminal certo do canvas; a mudança pode levar alguns segundos para valer.

Planos e cotas vêm do `inventario.py` e do `cotas.py`: não pergunte. Pergunte só o que não dá para descobrir e muda o trabalho, como regras de git de um repositório compartilhado (branch protegida, quem faz push). Modelos grátis que treinam com os dados (Big Pickle, Iceman, Flint, Inkling) ficam fora da equipe; os demais presets da skill estão aprovados.

### Graphify: instalação e grafo local

Faça backup das configurações e instruções existentes antes de instalar ou registrar integrações. Fixe a versão: `uv tool install graphifyy==0.9.123`; sem uv, `python -m pip install --user graphifyy==0.9.123`. Registre cada cliente com `graphify install --platform claude`, `graphify install --platform codex` e `graphify install --platform opencode`; no Antigravity use `graphify antigravity install`, que também cria arquivos em `.agents/` no projeto.

**PATH no Windows:** descubra a pasta Scripts com `python -c "import sysconfig;print(sysconfig.get_path('scripts','nt_user'))"` e faça backup de `[Environment]::GetEnvironmentVariable('Path','User')` em `.maestri/backup-path/path-usuario-<AAAAMMDD-HHMM>.txt`. Se a pasta não estiver no Path do usuário, acrescente-a com `[Environment]::SetEnvironmentVariable('Path', $atual + ';' + $scripts, 'User')`; nunca use `setx`, que trunca em 1024 caracteres. Reabra o Maestri para os terminais herdarem o PATH; enquanto isso, use `python -m graphify`.

Na raiz, para gerar ou atualizar somente código local, rode `graphify extract . --code-only` (AST local, sem chave de API; sem extração semântica) e depois `graphify cluster-only . --no-label` para gerar `graphify-out/graph.json` e `graphify-out/GRAPH_REPORT.md`. Não use extração semântica: ela pode enviar conteúdo ao modelo. Inclua `graphify-out/` no `.gitignore`. Após cada rodada com código integrado, despache ao Batedor a atualização por esses comandos; se o grafo faltar ou estiver desatualizado, registre a limitação e atualize antes de confiar nele.

## 2. Presets e formação

Presets são globais: use um preset básico por ferramenta, sem caminho de projeto e sem definir modelo ou nível de raciocínio como padrão. Com papel, `--add-dir ../../..` aponta para a raiz do projeto; no Codex preserve as variáveis `MAESTRI_*` da seção 6. Não crie combinações de modelo e nível como presets.

Terminal = modelo + ferramenta + conta. Anote em `.maestri/equipe.md` modelo, ferramenta, conta, família e perfis (`documentos.md`). O Maestro escolhe o effort de cada tarefa em `Roteamento:`; o batch o ajusta antes do envio e confere o rodapé (`roteamento.md` §3). Em tarefa em andamento, mudar o valor exige correção `-C1` com o novo effort.

Forme a equipe com os modelos aptos dos planos disponíveis e OpenCode grátis; mantenha outra família qualificada para revisão. Escolha modelos pesados para N3 de risco, Conselho, escalada ou MCP Lazy conforme `roteamento.md`. Na família Claude, Sonnet e Opus rodam primeiro no Antigravity se houver cota; Haiku e recursos exclusivos vão ao Claude Code. Se Antigravity estiver indisponível, mantenha no máximo um produtor Claude Code generalista; volte ao Antigravity no reset. Se faltar família qualificada para revisão, avise e registre pendência.

Revise a formação a cada sessão, corte duplicação sem trabalho paralelo e mantenha recursos exclusivos registrados em Perfis. Quando mudar o modelo ou a conta, atualize `equipe.md`; reiniciar um terminal exige reenviar seu contexto. Confira IDs disponíveis com `inventario.py` e não use `--dangerously-skip-permissions` nem `--yolo` em produtor.

## 3. Papéis

Papéis são do workspace atual. Modelos em `papeis.md`. Dois terminais com o **mesmo papel compartilham a mesma pasta de papel**; isso funciona, mas um papel por terminal deixa cada um com sua identidade.

Monte o papel com o script (monta o texto a partir dos blocos de `papeis.md`, sem copiar o texto para o script):

```
python <SKILL>/scripts/criar_papel.py "<Nome>" --projeto "<Projeto>" --raiz "<RAIZ>" --modelo "<Modelo>" --familia <Claude|Gemini|GPT|aberto> --perfis "<Batedor,Volume,...>" [--pastas "..."] [--entrega "<pasta>"] [--ferramenta agy|codex|opencode] [--aplicar]
```

- Grava `<RAIZ>/.maestri/papeis/<Nome>.md` (UTF-8 sem BOM). Sem `--aplicar`, só grava e mostra o resumo; revise e rode de novo com `--aplicar`.
- `--aplicar` roda `maestri role create`, ou `maestri role write` se o `role show` achar o papel (só no terminal Maestro). Use em `--perfis` os rótulos dos [perfis de papel](papeis.md). Sem `--pastas`: "as do despacho"; sem `--entrega`: "nenhuma". `--ferramenta` junta o bloco do Antigravity, Codex ou OpenCode.
- Os campos de caminho (`<RAIZ>`, `--pastas`, `--entrega`) vão com barras normais (o CLI decodifica `\n` e `\t` nos argumentos). Depois do `--aplicar` o script confere com `role show` e avisa (saída 3) se o texto ficou truncado.

À mão (ajustes e papéis fora do padrão):

```
maestri role create "Nome do papel" "<texto>"
maestri role write "Nome do papel" "$(cat .maestri/papeis/<arquivo>.md)"   # texto longo, gravado por um produtor
maestri role show "Nome do papel"
```

Nos papéis Claude Code, `scripts/criar_papel.py` importa o `AGENTS.md` da raiz somente quando ele existe e não há `CLAUDE.md` na raiz; se houver `CLAUDE.md`, ele precisa importar o `AGENTS.md` por conta própria.
Para papéis existentes, rode `criar_papel.py ... --aplicar` com os mesmos argumentos originais, nome exato do papel e workspace certo; abra uma sessão no papel, aprove o diálogo de importação externa se aparecer e confirme o `AGENTS.md` no contexto (`/context`) antes de contar com a regra.

## 4. Recrutar

```
python <SKILL>/scripts/recrutar.py <Nome> --ferramenta <ferramenta> --modelo <modelo> --effort <effort>
```

O script usa o preset básico; o valor informado na abertura não define as tarefas posteriores. Depois de recrutar, para cada terminal:
1. Espere ~15 s e rode `maestri check "<Codinome>"`. Confira: **modelo, effort, conta/plano e pasta** (`.maestri/roles/<id>` deste projeto). Anote a linha do terminal em `.maestri/equipe.md` (`documentos.md`): no Claude Code o modelo só aparece no banner do topo, que some depois do primeiro trabalho, e o `maestri list` não mostra modelo.
2. **Confiança de pasta** (Antigravity e Codex perguntam na primeira vez em cada pasta de papel; o Claude Code não perguntou): o `maestri_batch.py` aprova sozinho quando a pasta é de papel do Maestri (`.maestri/roles/<id>`) e o "sim" já está destacado; não pergunte ao usuário. Na mão: `maestri ask "<Codinome>" --raw "\r"` e confira com `check` (o retorno do `--raw` pode mostrar a tela antiga). Pasta fora de `.maestri/roles`: não aprove sem olhar.
3. Avisos no banner (regra inválida, MCP sem autenticação, cota baixa): anote; os de cota viram decisão de roteamento.
4. Só então o primeiro despacho. Despachar para quem ainda está abrindo perde o Enter ou corta o texto (testado); o `maestri_batch.py` já espera a tela ficar pronta, mas um `maestri ask` direto não espera.

Para trocar o agente ou modelo, use `scripts/recrutar.py` com a ferramenta, modelo e effort necessários e atualize a formação. O processo reinicia sem o histórico da ferramenta: reenvie o contexto. Dispense quem ficou ocioso por muito tempo: `maestri dismiss "<Codinome>"` (apaga o nó; para trocar, use `--replace`).

Não crie band sem o usuário pedir, e não conecte produtores entre si: tudo passa pelo Maestro (exceto conexões feitas pelo batch para `Canais:`/`Ciclo direto:`, `comunicacao.md` §9; o revisor lê o relatório do autor pelo caminho do arquivo).

## 5. Antigravity (`agy`)

- **Configure com o script, sem perguntar:** `python <SKILL>/scripts/configurar_antigravity.py` (idempotente, faz backup, só muda o que falta; `--checar` só confere; o `inventario.py` já mostra o estado). Ele garante a regra abaixo e o `allowNonWorkspaceAccess`, e remove a regra antiga do nome fixo. É uma regra estreita (só o aviso curto), por isso faz parte do setup padrão; avise o usuário em uma linha.
- **Regra para o aviso de relatório** em `~/.gemini/antigravity-cli/settings.json`, `permissions.allow`, exatamente:

  ```
  "command(regex:^maestri ask \"[^\"]+\" \"[^\"$`;&|<>]*\"$)"
  ```

  Serve para qualquer nome de Maestro e só aceita o aviso curto: bloqueia encadeamento (`;`, `&&`, `|`), substituição (`$(...)`, crase) e redirecionamento. Não use `(?s)...(\s+.*)?$`: aceitava `maestri ask "X" "y"; outro-comando`. Regra `unsandboxed(...)` não existe (o agy avisa que ignora).
- A regra só vale para terminais abertos **depois** da mudança: `recruit --replace`.
- `"allowNonWorkspaceAccess": true` no mesmo arquivo evita pedido de permissão para ler fora da pasta de papel.
- O papel do Antigravity leva o bloco "Antigravity" de `papeis.md` (se der access denied, rode SOMENTE o comando maestri fora do sandbox).
- O agy abre em modo `auto` (edições e comandos seguros aprovados). Ao lançar modelo novo, aparece um banner "Introducing …"; ele some sozinho com o primeiro prompt.
- Skills globais do agy: `~/.gemini/config/skills/` (também lê `~/.gemini/skills/`).
- **Shell, MCP e limites reais:** o agy **roda shell** (`curl`, `python`, PowerShell) no sandbox ou fora dele com aprovação do Maestro, e **usa servidores MCP** (ex.: Canva). Atenção ao carregamento MCP: o mesmo servidor pode carregar em modo **Lazy** num terminal (ex.: Neon, todas as ferramentas) e em modo **Eager** em outro (ex.: Hydrogen, cortando ferramentas maiores por limite de tamanho). O `read_file` do agy continua **recusando binários** (PDF, Office, zip...): converta binários para texto/imagem antes; texto e imagem o agy lê normalmente. Permissões do agy: `comunicacao.md` §6.

## 6. Codex

O comando Codex preserva o bloco `MAESTRI_*` abaixo, pois o Codex não herda essas variáveis sozinho. O recrutamento fornece modelo e valor inicial; cada despacho define seu próprio effort.

```
codex -m <modelo> -c model_reasoning_effort=<effort> --add-dir ../../.. -c "shell_environment_policy.set.MAESTRI_PIPE='$env:MAESTRI_PIPE'" -c "shell_environment_policy.set.MAESTRI_TERMINAL_ID='$env:MAESTRI_TERMINAL_ID'" -c "shell_environment_policy.set.MAESTRI_WORKSPACE_ID='$env:MAESTRI_WORKSPACE_ID'" -c "shell_environment_policy.set.MAESTRI_DATA_DIR='$env:MAESTRI_DATA_DIR'" -c "shell_environment_policy.set.MAESTRI_CLI='$env:MAESTRI_CLI'"
```

- Com `--role`, o Codex abre em `<RAIZ>/.maestri/roles/<id>/`. Use `--add-dir ../../..` para incluir a raiz do projeto, como nos outros presets com papel. Sem `--role`, omita essa opção.
- O comando de recrutamento roda no PowerShell no Windows (por isso `$env:`); em macOS/Linux use `$MAESTRI_PIPE` etc.
- **Configuração do usuário:** produtores Codex ficam no modo de aprovação que o usuário escolheu (YOLO em `~/.codex/config.toml`); não proponha sandbox restritivo de novo e preserve o preset básico e as regras de escopo do papel e do despacho. Deixe alterações nas regras globais de permissão para pedidos explícitos.
- Sandbox no Windows: o sandbox elevado roda como outro usuário e não alcança a pasta do Maestri (doc de troubleshooting do Maestri). Opções: o modo sem sandbox que o usuário já usa, ou o sandbox não elevado em `[windows]` do `~/.codex/config.toml` `[incerto: nome exato do valor; confira em codex doctor]`. Libere comandos que começam com `maestri`.
- Primeira vez numa pasta de papel: "Trust this folder?" (aprove com `--raw "\r"`).
- O banner mostra a cota restante ("monthly limit: 8% left"): aplique as faixas da cota de `roteamento.md` §4.
- Proíba computer use e `/model` no papel.

## 7. OpenCode

- Instalação: `npm i -g @opencode/cli` (v2). Se a pessoa usa o app desktop do OpenCode, **não use a v1** (`opencode-ai`): ela falha com "Database is not empty and has no session table" no banco que o app cria.
- Na v2 a interface interativa **não tem `--model`**: o modelo vem da config. E ela usa um serviço em segundo plano que **ignora** variáveis do terminal; com `--standalone` a config por terminal vale (testado: sem `--standalone` abriu em "Tidepool Alpha Free"; com ele, no modelo configurado).
- Config do terminal: `<SKILL>/maestro/opencode-gratis.json` (modelo grátis fixo + permissões que negam git e pacotes). Preset: `$env:OPENCODE_CONFIG="<SKILL>/maestro/opencode-gratis.json"; opencode --standalone` (macOS/Linux: `OPENCODE_CONFIG=<...> opencode --standalone`).
- Se houver `OPENAI_API_KEY` no ambiente, o OpenCode lista os modelos `openai/*` e eles **gastam a conta paga**: mantenha o modelo grátis fixo na config.
- Não interativo (para scripts): `opencode run -m opencode/<modelo> --archived "<mensagem>"`.

## 8. Kit do Maestro (blindagem)

```
python <SKILL>/maestro/instalar.py
```

Gera `maestro/settings.gerado.json` e imprime o comando do Maestro e a linha para cadastrar o preset. Ao atualizar a configuração gerada, salva a versão anterior em `settings.gerado.json.bak`.
Use o preset que aponta para esse arquivo e reabra o Maestro em cada workspace. Rode o instalador novamente se mover a skill.
Mantenha `resumeSessionsOnRelaunch` desligado e o preset do Maestro sem `--continue`.
Em startup, resume, clear e compact, o hook reapresenta o checklist e reinicia o estado da sessão em `.maestri/sessoes-maestro/` (coberto por `.maestri/` no `.gitignore`).
Rode `python <SKILL>/scripts/inventario.py` no Bash ou PowerShell. Após sucesso, o guarda libera batch, ask, recruit e escrita em `.maestri/despachos/`.
Com `graphify-out/` na raiz, use `graphify query "<termo>"` para localizar arquivos ou conceitos e inclua a regra do graphify nos despachos.
Teste: `python <SKILL>/maestro/guarda.py --teste`. Emergência: abra o terminal com `MAESTRO_GUARDA=off`.

## 9. Git do projeto

- `.gitignore` com `.maestri/` (papéis, despachos, relatórios, contexto), `node_modules`, builds, `.env*` (menos `!.env.example`) e `.worktrees/`; quem edita é um produtor.
- Commits pequenos, só no nome do usuário. Commit e push são do Maestro; push e abertura de PR exigem autorização explícita para aquele push ou PR. Produtor só pode abrir PR com `gh pr create` se o despacho disser que o usuário autorizou aquele PR e a branch já foi enviada pelo Maestro.
- Em repositório compartilhado, preserve alterações fora do escopo do despacho. Confira os caminhos contra todos os despachos ativos e identifique o responsável. Peça autorização explícita do usuário antes de descartar. Após a autorização, confira com `git diff --stat` e faça backup da alteração afetada antes do descarte.
- Em repositório compartilhado, não commite em `develop`/`main` e use `git pull --ff-only`. Para trazer arquivos de outra branch sem commit, use `git restore --source=<ref> --worktree -- <pasta>`. Reescrita de histórico exige confirmação e `--force-with-lease`.

## Workspace copiado de outro projeto

Sintoma: papéis citando outro projeto, presets com `--add-dir` de outra pasta, rodapé com caminho antigo. Correção (com ok do usuário): o Maestro refaz cada papel com `scripts/criar_papel.py ... --aplicar` (ele usa `role write` nos que já existem); use os presets básicos (seção 2) e reabra cada terminal com `recruit --replace`.

## Problemas conhecidos

| Sintoma | Causa | Correção |
|---|---|---|
| "This terminal is not the Maestro" | modo Maestro desligado neste terminal | o usuário liga a opção Maestro no terminal certo; espere alguns segundos |
| Produtor pede permissão para ler cada arquivo do projeto | abre na pasta de papel, fora do projeto | `--add-dir ../../..` no preset (com papel); no Antigravity também `allowNonWorkspaceAccess` |
| Aviso do produtor não chega ou chega a outro | nome "Maestro" fixo no papel/regra | nome real do `maestri list` (`You:`); o `maestri_batch.py` já usa |
| Relatório cortado, sem aspas ou com quebras estranhas | aspas no PowerShell 5.1, `\n`/`\t` decodificados pelo CLI | relatório em arquivo + aviso curto (`comunicacao.md`) |
| Antigravity demora minutos ou pede confirmação a cada aviso | `maestri ask` no sandbox sem regra | regra da seção 5 e `--replace` |
| Codex: `MAESTRI_PIPE not set` | Codex não herda as variáveis | preset da seção 6 |
| OpenCode abre em outro modelo | serviço em segundo plano ignora a config do terminal | `--standalone` + `OPENCODE_CONFIG` |
| OpenCode v1: "Database is not empty and has no session table" | banco criado pelo app desktop (v2) | instalar a v2 (`@opencode/cli`) |
| `maestri: command not found` | CLI fora do PATH | adicionar `%LOCALAPPDATA%\Programs\Maestri\resources\cli` ao PATH, ou usar `$MAESTRI_CLI` |
| Arquivo com caractere estranho no início | PowerShell 5.1 grava UTF-8 com BOM | o produtor remove o BOM e grava com `-Encoding utf8` (ou via Python) |
| Terminal voltou ao shell após atualização | a ferramenta fechou ao atualizar | `recruit --replace` |
| Terminal reiniciou sozinho e voltou ao banner da ferramenta | atualização interrompeu o despacho antes do relatório | o batch reenvia uma vez ao reconhecer o banner com o campo de entrada vazio. Se avisar de novo, confira a tela e o progresso antes de reencaminhar |
| Pedido de permissão parou o terminal | o comando precisa de confirmação ou o menu não foi reconhecido | o batch trata pedidos de shell conforme a política da §6 de `comunicacao.md`. Se avisar `PERMISSAO pendente`, confira o comando na tela e consulte `.maestri/permissoes.log` |
| Classificador do Claude Code bloqueia `recruit --replace`, `git commit` ou push do Maestro | ação sensível no modo automático | explicar ao usuário e pedir que aprove ou rode |
| Pergunta ao usuário some ou é respondida sozinha | aviso de produtor digitado em cima do diálogo | sem AskUserQuestion com tarefa em andamento |
| Terminal Antigravity bloqueado ao ler PDF/Office/zip ou fora da pasta no sandbox | `read_file` recusa binário; rede ou escrita fora da pasta de papel pede aprovação fora do sandbox | converta binários para texto em terminal com shell antes; para `curl`/Python/PowerShell no escopo, aprove a execução fora do sandbox (`comunicacao.md` §6) |
| Antigravity MCP: `tool X is not enabled for server Y` | o servidor carregou em modo Eager naquele terminal e cortou ferramentas maiores por limite de tamanho (~10,5 KB no Canva: só as 11 menores passam) | troque para um terminal em que o servidor carregue em modo Lazy (ex.: Neon) em vez de editar a configuração; o Antigravity bloqueia ler `settings.json` e `config.json` por regra fixa |
| Banner "Introducing …" no Antigravity | novidade de modelo | some com o primeiro prompt; não precisa de ação |
| Produtor reporta despacho "truncado" ou o texto fica na caixa de entrada | despacho enviado enquanto o terminal abria | usar `maestri_batch.py` (espera o terminal ficar pronto e recupera o texto parado); com `maestri ask` direto, espere o prompt aparecer no `check` |
| Relatório ou pesquisa vira instrução de projeto de repente | no Windows (e no macOS padrão) `claude.md` = `CLAUDE.md`, `agents.md` = `AGENTS.md`, `gemini.md` = `GEMINI.md`: as ferramentas carregam o arquivo como regra | nunca dê esses nomes a relatórios, pesquisas ou notas (use `anthropic.md`, `pesquisa-claude.md`...) |
| Terminais Gemini ignoram o fim do `AGENTS.md` | o Antigravity corta cada arquivo de regras em 24.000 **bytes** (acentos contam 2) e as regras globais dividem 20.000 tokens | mantenha o `AGENTS.md` abaixo de ~20 KB (`wc -c AGENTS.md`); detalhes vão para arquivos que o despacho cita. Não use "Sincronizar" do Maestri às cegas: `CLAUDE.md` e `AGENTS.md` podem ter papéis diferentes |
| PowerShell: `python -c "..."` ou `maestri ask "..."` perde aspas internas | PowerShell 5.1 remove aspas de argumentos de programas nativos | script em arquivo ou heredoc no Bash; relatório em arquivo |
| Kit do Maestro bloqueia um laço `for … do maestri check …` | versão antiga do `guarda.py` | atualize a skill (`git pull`); laços e `sed -n` em arquivos permitidos são liberados |
