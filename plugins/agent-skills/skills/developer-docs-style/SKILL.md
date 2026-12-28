---
name: developer-docs-style
description: >-
  Portable developer technical writing guidelines, editorial workflow, and
  read-only mechanical style gate grounded in public developer documentation
  standards (Google Developer Documentation Style Guide and Technical Writing
  One & Two). Covers tone, active voice, inclusive and global-ready language,
  document and large-doc architecture, headings, procedures, lists, tables,
  code samples, placeholders, CLI syntax, API reference comments, illustrations,
  and AI-assisted editing. Use when writing, reviewing, editing, or auditing
  READMEs, guides, tutorials, runbooks, CLI docs, Markdown or HTML docs, or API
  reference docstrings. Do not use for pre-code SDD design specs, UI/UX layout
  audits, or git commit message formatting.
---

# Developer documentation style and technical writing

Write clear, scannable, task-oriented developer documentation that serves a
global audience, stays accurate over time, and separates mechanical style checks
from editorial judgment.

## Task-to-reference routing

Load **only** the reference guide(s) matching your current task to keep context
focused:

| Task or document surface | Reference to load |
|---|---|
| Document structure, scope, active voice, paragraphs, diagrams, self-editing, AI revision | [Writing craft, structure, diagrams, and self-editing](references/writing-craft-and-structure.md) |
| Tone, inclusive terminology, global connectors, timelessness, claims, UI verbs | [Word list, inclusive terms, tone, and UI language](references/word-list-and-inclusive-terms.md) |
| Headings, lists, procedures, tables, notices, code samples, CLI, placeholders, API comments | [Formatting, headings, code samples, CLI, and API comments](references/formatting-code-and-api-docs.md) |
| Full rewrite patterns across doc types and human editorial checklist | [Before-and-after rewrites and editorial checklist](references/before-and-after-examples.md) |
| Deterministic read-only linting (`DOC01`–`DOC20`) | [scripts/check_doc_style.py](scripts/check_doc_style.py) |

## Core principles and exceptions

Rules serve the reader. Break any guideline when following it creates ambiguity,
breaks an executable snippet, or mismatches an established API or product
identifier.

1. **Audience first:** State who the document is for, what it covers, what it
   excludes, and prerequisites at the top. Define unfamiliar terms once and
   reuse exact terminology consistently.
2. **Active voice, second person, present tense:** Address the reader as `you`
   (avoid `we` and `let's` in instructions). Name the actor performing each
   action. Use present tense for steady-state behavior; reserve `will` strictly
   for genuinely future events.
3. **Global, inclusive, timeless, objective:** Write standard US English without
   idioms, slang, Latin abbreviations, non-inclusive prose terms, condescending
   qualifiers (`simply`, `easily`), temporal anchors (`currently`, `soon`), or
   unverified superlatives (`100% secure`, `guaranteed`).
4. **Preserve verified facts and literal code tokens:** When editing existing
   docs, never invent unverified technical specifics (protocols, flags, kwargs,
   or unrequested code sections) to replace marketing claims. Preserve literal
   backticked identifiers (`master`, CLI invocations, status codes) and keep
   targeted edits surgical within the requested scope.
5. **Condition before instruction and scannable layout:** Put conditions first
   (`To delete a cluster, run the delete command`). Open every paragraph with
   its central point (3–5 sentences), use sentence-case headings, introduce
   every list or table, and keep list items parallel.

## Editorial and review workflow

Apply this sequence when drafting or reviewing documentation:

1. **Confirm scope and load targeted references:** Identify document type,
   audience, prerequisites, and allowed edit scope before rewriting.
2. **Draft or edit surgically:** Keep commands click-to-copy runnable, use
   descriptive `UPPER_SNAKE_CASE` placeholders without `YOUR_` or `MY_`
   prefixes, and use RFC 2606 example domains (`example.com`, `example.org`,
   `example.net`).
3. **Run the read-only mechanical gate:** Use `--diff-only` in brownfield repos
   to avoid legacy-line churn, and add `--public-repo` on external open-source
   repositories:

   ```bash
   python3 -B scripts/check_doc_style.py --diff-only --strict
   python3 -B scripts/check_doc_style.py --diff-only --strict --public-repo
   python3 -B scripts/check_doc_style.py docs/ --format json --strict
   ```

4. **Perform an editorial pass:** Verify active voice clarity, pronoun
   antecedents, list parallelism, diagram captions, sample-code pedagogy, and
   API reference semantics. When prompting an AI assistant to revise docs, state
   role, audience, doc type, and goal; fix structure before copy-editing.

## Rule-to-enforcement ledger

Mechanical checks run deterministically in [scripts/check_doc_style.py](scripts/check_doc_style.py)
and skip YAML frontmatter, code blocks (except code/placeholder/leak rules),
inline code spans, and URLs. Use `<!-- doc-style: disable-next-line DOC01 -->`
or `<!-- doc-style: disable-line DOC01 -->` only for intentional literal
counter-examples.

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `DOC01` Latin and informal abbreviations (`e.g.`, `i.e.`, `vs.`, `aka`) | `W1-Contract` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC02` Non-inclusive, ableist, violent, and gendered prose | `W1-Contract` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC03` Subjective and condescending qualifiers (`simply`, `easily`) | `W1-Contract` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC04` Bloated phrases, `There is/are`, and dangling `This/That` | `W1-Contract` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC05` Timelessness, `let's` drift, and excessive security claims | `W1-Contract` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC06` Vague link text (`click here`, `this page`) and raw URL labels | `W2-Parity` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC07` Missing or generic image `alt` text | `W2-Parity` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC08` Bad placeholders (`YOUR_`, `MY_`, `foo`/`bar`, lowercase `var`) | `W2-Parity` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES <!-- doc-style: disable-line DOC08 --> |
| `DOC09` UI verb anti-patterns and quoted UI labels | `W2-Parity` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC10` Non-RFC-2606 example email domains | `W2-Parity` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC11` Public-repo internal host, tracker, macro, and secret guard | `W2-Parity` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC12` Curly/smart quotes and typographic apostrophes | `W3-MonolithLifecycle` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC13` Heading hierarchy, Title Case, `-ing`, `(optional)`, stacked headings | `W3-MonolithLifecycle` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC14` Exclamation marks, `and/or`, ellipses, numeric dates, color cues | `W3-MonolithLifecycle` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC15` Long sentences (>45 words), text walls (>7 sentences), dense cells | `W3-MonolithLifecycle` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC16` Semantic HTML misuse (`<u>`, `__bold__`, UI `<strong>`, `<br><br>`) | `W3-MonolithLifecycle` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC17` Missing code-fence tags, `...` omissions, BNF brackets, `$` prompts | `W4-SpecPolyglot` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC18` Inflected code tokens, fragment lead-ins, single-item lists/tables | `W4-SpecPolyglot` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC19` Steady-state `will`, imperative `Please`, quoted booleans, `Default:` | `W1-Contract` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| `DOC20` Diff-scoped literal backticked code-token parity guard | `W2-Parity` | [scripts/check_doc_style.py](scripts/check_doc_style.py) | YES |
| Active voice, audience fit, parallelism, API semantics, and diagrams | `W1` / `W3` / `W4` | Editorial review (`references/*.md`) | — |
