# Uso geral: trabalho que não é código

Para documento, pesquisa, dados pessoais, entrega ao usuário e design. O ciclo (planejar, despachar, validar, revisar por outra família, integrar) é o mesmo de `fluxos.md`; muda a evidência. Em trabalho que não é código, as regras de estado, `Tamanho:` e integração deste arquivo substituem as do ciclo do `SKILL.md`.

## 1. Como o ciclo se traduz

| Em código | Fora de código |
|---|---|
| Estado por `git status`/`diff` | Lista de arquivos da pasta de entrega (`ls` com data e tamanho) e `maestri list` |
| `Tamanho:` P/M/G por arquivos e linhas | **P** = 1 entregável curto (até 1 página, 1 slide, 1 seção). **M** = até ~5 páginas/slides ou 2–3 peças. **G** = acima disso: quebre em entregas P/M |
| Validação = teste | Checagem de **fonte** (cada fato rastreável), **estilo** (guia do usuário) e **formato** (tamanho, export, abre sem erro) |
| Integrar = commit | Entregar = arquivo na pasta de entrega + nota de entrega; o usuário decide o uso |
| Revisão de diff | Revisão do texto/peça contra o brief e as fontes, por outra família |

Evidência bruta continua obrigatória: comando de checagem e saída, ou URL + HTTP + trecho.

## 2. Fluxo por tipo

| Tipo | Brief e fluxo | Aceite |
|---|---|---|
| **Documento para terceiros** | Brief com público, tom, tamanho, formato e fatos obrigatórios. Guia de estilo do usuário: extraia das reclamações e correções dele (palavras proibidas, ritmo, o que soou artificial) e cole no brief. Autor → revisão de fonte e estilo por outra família | Fatos batem com a fonte; estilo sem as marcas vetadas; formato e tamanho conferidos |
| **Pesquisa com fontes** | Coleta em famílias diferentes (visões distintas); consolidado em tabela `URL / HTTP / trecho literal / data` | Sem prova não entra no consolidado; fonte primária preferida; conflito entre fontes vai ao usuário |
| **Dados pessoais** | Minimizar: só o que a peça usa. Nunca em modelo grátis; não colar no relatório nem no despacho (passe o caminho do arquivo). Entrega e rascunhos em `.maestri/entregas/` | Relatório sem dado pessoal; arquivos sensíveis listados para o usuário apagar |
| **Entrega para o usuário avaliar** | Nota de entrega junto ao arquivo: o que abrir, como avaliar, o que está pendente | Usuário abre e avalia sem ler o relatório técnico |
| **Design/visual** | Brief com formato, dimensões, paleta, tipografia, referências e export | QA por imagem ou PDF renderizado (confere medidas, contraste, texto cortado), não por leitura do código |

## 3. Mini-exemplo: texto de currículo para um portal

1. Maestro lê o pedido e despacha a produtores a extração de fatos e do guia de estilo a partir do arquivo do usuário (passado por caminho para `.maestri/contexto/`).
2. Produtores extraem os fatos e o guia de estilo das reclamações do usuário (ex.: sem frases genéricas, verbos concretos, números onde houver).
3. Produção em até 3 famílias: cada autor (ex.: Gemini, GPT ou Claude) entrega sua versão identificada por autor/fonte em `.maestri/entregas/` (`Tamanho: P`, 1 seção cada).
4. Cada versão recebe revisão de fonte e estilo por família diferente da do seu autor (revisão cruzada entre as famílias disponíveis, sem supor uma quarta família).
5. Maestro apenas decide o que escolher ou fundir e despacha a um produtor a consolidação, a gravação da versão final e a nota de entrega (onde abrir, como avaliar).
6. Relatórios citam só caminhos; nenhum dado pessoal vai ao despacho ou ao relatório.
