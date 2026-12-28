---
name: llm-dsl-and-structured-boundaries
description: >-
  Constrains probabilistic LLM inputs and outputs behind narrow domain-specific
  languages (DSLs), strict function-calling JSON schemas, deterministic
  output validators, and versioned structured prompts paired with eval fixtures.
  Use when designing LLM tool schemas, replacing fragile regex or unvalidated
  JSON scraping with schema/AST parsers, applying Structured-Prompt-Driven
  Development (SPDD), or gating model-to-domain boundaries. Do not use for
  agent security threat modeling, multi-worker context budgets, or API
  deprecation migrations.
---

# LLM DSLs and Structured Boundaries

Place a narrow, deterministic boundary between probabilistic models and your
domain runtime. LLMs excel as natural-language interfaces over a small,
well-factored vocabulary; they fail silently when asked to emit unconstrained
prose, execute host actions directly, or absorb complex business logic inside
prompts.

Read [references/dsl-boundaries-and-structured-prompts.md](references/dsl-boundaries-and-structured-prompts.md)
for canonical `llm_boundaries.json` schemas, SPDD REASONS guidance,
before/after refactors, and the specialist sub-agent template. Run
[scripts/check_llm_boundaries.py](scripts/check_llm_boundaries.py) to audit
tool schemas, prompt-to-eval linkages, and Python LLM boundary code
deterministically.

## 1. Constrain the Model with a Narrow DSL & Semantic Model

- **Keep the DSL small and non-general-purpose:** Build a clear semantic model
  in code first, then expose a constrained "little language" (DSL, typed JSON
  schema, or fluent vocabulary) on top of it so a few in-context examples steer
  generation reliably.
- **Pair every DSL with a deterministic validator (`DSL03`):** Every prompt
  boundary in `llm_boundaries.json` must bind an existing in-repo
  `output_validator` (parser, JSON Schema validator, or AST compiler) so an
  autonomous multi-station agentic developer loop can repair candidates from
  domain-level errors instead of raw runtime stack traces.
- **Keep domain logic in code, not prompt prose (`DSL06`):** Express intent,
  entities, and grammar constraints in prompts—never embed multi-branch pricing
  or routing formulas (`>= 4` rule lines) or executable `def` / SQL queries
  inside prompt templates or `*_PROMPT` constants.

## 2. Enforce Strict Function-Calling & Output Boundaries

- **LLM proposes data; host runtime executes:** In function calling, the model
  emits a typed call specification while deterministic host code validates and
  dispatches narrow action classes.
- **Lock down tool JSON schemas (`DSL01`, `DSL05`):** Every tool `parameters`
  object and nested `object` node must declare `additionalProperties: false`,
  an explicit `required` list matching `properties`, concrete parameter `type` /
  `enum` / `const` definitions (with `items` on arrays), clear multi-word
  descriptions, and explicit `enum` sets on mode/action discriminator flags.
- **Ban unsafe or unvalidated output handling (`DSL02`):** Never pass LLM
  output variables, SDK call results, or derived attributes/subscripts into
  `eval`, `exec`, `os.system`, `subprocess(..., shell=True)`, regex scraping
  (`re.search`/`match`/`findall`), or `json.loads(...)` without a deterministic
  validator call (`validate*`, `parse_*`, `model_validate`, `from_dict`,
  `check_schema`, `TypeAdapter`, or `compile_dsl`) in the same function.

## 3. Treat Prompts as Versioned, Evaluated Delivery Artifacts

- **Pin versions and eval fixtures (`DSL04`):** Follow Structured-Prompt-Driven
  Development (SPDD) by storing prompts in version control with pinned SemVer
  tags (`X.Y.Z` or `vX.Y.Z`) and non-empty in-repo `eval_fixture` suites.
- **Separate deterministic intent from creative prose:** For closed tasks, emit
  structured JSON separating a deterministic field (e.g., `intent`) asserted by
  open-closed example-based tests from free-form text verified by property-based
  or adversarial evaluations.

## 4. Scoped Sub-Agent Boundary (DSL & Boundary Schema Critic)

When delegating schema and prompt-boundary audits to a specialist sub-agent,
restrict its system prompt strictly to a read-only **DSL & Boundary Schema
Critic** persona equipped only with manifest/AST inspection tools. It reviews
tool schemas, semantic model alignment, and eval coverage, and holds zero write
access to loosen schemas, edit prompts, or delete eval cases.

## 5. Verification & Rule-to-Enforcement Ledger

Run the read-only deterministic gate on full repositories or brownfield diffs:

```bash
python3 -B scripts/check_llm_boundaries.py --repo . --strict --json
python3 -B scripts/check_llm_boundaries.py --repo . --diff-only --strict
```

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `DSL01` Strict tool JSON schema (`additionalProperties: false`, `required`, typed props/items) | `W1-Contract` | [scripts/check_llm_boundaries.py](scripts/check_llm_boundaries.py) | YES |
| `DSL02` Ban `eval`/`exec`/`shell=True`, regex scraping, or unvalidated `json.loads` on LLM output | `W5-AgentHarness` | [scripts/check_llm_boundaries.py](scripts/check_llm_boundaries.py) | YES |
| `DSL03` Every prompt boundary binds an existing in-repo deterministic `output_validator` | `W1-Contract` | [scripts/check_llm_boundaries.py](scripts/check_llm_boundaries.py) | YES |
| `DSL04` Prompts pin SemVer `version`, non-empty in-repo `eval_fixture`, and valid `template_path` | `W5-AgentHarness` | [scripts/check_llm_boundaries.py](scripts/check_llm_boundaries.py) | YES |
| `DSL05` Clear tool/parameter descriptions and explicit `enum` on mode/action discriminator flags | `W1-Contract` | [scripts/check_llm_boundaries.py](scripts/check_llm_boundaries.py) | YES |
| `DSL06` Keep branching business rules and executable code/SQL out of prompt templates/constants | `W4-SpecPolyglot` | [scripts/check_llm_boundaries.py](scripts/check_llm_boundaries.py) | YES |
| DSL-vs-GPL scope trade-offs and semantic model abstraction design | `W4-SpecPolyglot` | Prose (Section 1) | — |
| Property-based / auto-evaluator rubric design and adversarial eval coverage | `W5-AgentHarness` | Prose (Section 3) | — |
