# General Use: Non-Code Work

For documents, research, personal data, user-facing deliverables, and design. The cycle (plan, dispatch, validate, cross-family review, integrate) matches `fluxos.md`; only the evidence changes. For non-code work, the state, `Tamanho:`, and integration rules in this file replace the code-specific ones in `SKILL.md`.

## 1. How the cycle translates

| In code | Non-code |
|---|---|
| State via `git status`/`diff` | Delivery folder file listing (`ls` with date and size) and `maestri list` |
| `Tamanho:` P/M/G by files and lines | **P** = 1 short deliverable (up to 1 page, 1 slide, 1 section). **M** = up to ~5 pages/slides or 2–3 pieces. **G** = above that: split into P/M deliverables |
| Validation = test | Check **source** (every fact traceable), **style** (user guide), and **format** (length, export, opens cleanly) |
| Integrate = commit | Deliver = file in the delivery folder + delivery note; the user decides how to use it |
| Diff review | Review of the text/piece against the brief and sources, by another model family |

Raw evidence remains mandatory: check command and output, or URL + HTTP code + literal excerpt.

## 2. Flow by work type

For any task, split separable parts when coordination and review save time or cost; a shared acceptance allows `Canais:` and an integrated result (`Integra: <IDs>`) or partial results to the Maestro. Use one terminal when parts cannot be separated or coordination costs more than it saves.

| Type | Brief and flow | Acceptance |
|---|---|---|
| **Document for third parties** | Brief with audience, tone, length, format, and required facts. User style guide: extract from their complaints and edits (forbidden words, pacing, what sounded artificial) and paste into the brief. Author → cross-family source and style review. Never invent facts: mark each gap `[confirmar]` and ask the user only for facts nobody else has. Deliver the paste-ready text in the chat plus the file path | Facts match sources; style free of banned phrasing; format and length checked; no `[confirmar]` left unresolved without a note |
| **Research with sources** | Collect across different families (distinct perspectives); consolidate in a `URL / HTTP / literal excerpt / date` table | Nothing enters the consolidation without proof; primary source preferred; source conflicts go to the user |
| **Personal data** | Minimize: only what the piece uses. Never send to any free model; never paste into reports or dispatches (pass file paths instead). Deliverables and drafts stay in `.maestri/entregas/` | Report contains no personal data; sensitive files listed for the user to delete |
| **Deliverable for user review** | Delivery note alongside the file: what to open, how to evaluate, what is pending | User opens and evaluates without reading the technical report |
| **Design/visual** | Brief with format, dimensions, palette, typography, references, and export | QA via rendered image or PDF (check dimensions, contrast, clipped text), not by reading source code |

### Research and decisions

Questions of the form "is it worth it?" are measured, not guessed. Measure first (e.g., token counts with tiktoken in an isolated venv inside `.maestri/`, only if the dispatch authorizes the install), then decide. Put the measurement in the report with its command and output.

## 3. Mini-example: resume bio text for a portal

1. Maestro reads the request and dispatches producers to extract facts and the style guide from the user's file (passed by path into `.maestri/contexto/`).
2. Producers extract facts and the style guide from the user's complaints (e.g., no generic filler, concrete verbs, numbers where available).
3. Drafting across up to 3 families: each author (e.g., Gemini, GPT, or Claude) delivers its version tagged by author/source in `.maestri/entregas/` (`Tamanho: P`, 1 section each).
4. Each draft receives a source and style review from a family different from its author (cross-family review across available families, without assuming a fourth family).
5. Maestro only decides what to pick or merge and dispatches a producer to consolidate, write the final version, and prepare the delivery note (where to open, how to evaluate).
6. Reports cite paths only; no personal data goes into any dispatch or report.
