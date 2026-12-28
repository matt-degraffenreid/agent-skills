# LLM DSLs, Structured Boundaries, and SPDD Reference Guide

Concrete `llm_boundaries.json` schemas, before/after refactors for rules
`DSL01`-`DSL06`, Structured-Prompt-Driven Development (SPDD) guidance, CLI
contracts, and a read-only sub-agent template grounded in Martin Fowler's
architecture literature.

## 1. Canonical `llm_boundaries.json` Schema & Passing Example

Place `llm_boundaries.json` at the repository root (auto-discovered by
`check_llm_boundaries.py`) or pass it explicitly via `--manifest`.

```json
{
  "prompts": [
    {
      "id": "shopping-action-router",
      "version": "1.2.0",
      "template_path": "prompts/shopping_action_router.md",
      "eval_fixture": "evals/shopping_action_router.cases.json",
      "output_validator": "src/validators/action_validator.py",
      "output_mode": "structured_json"
    },
    {
      "id": "scenario-dsl-author",
      "version": "v2.0.1",
      "template_path": "prompts/scenario_dsl_author.md",
      "eval_fixture": "evals/scenario_dsl.cases.json",
      "output_validator": "src/dsl/scenario_parser.py",
      "output_mode": "dsl"
    }
  ],
  "tools": [
    {
      "name": "search_catalog",
      "description": "Search the product catalog by keyword and optional category filter.",
      "parameters": {
        "type": "object",
        "additionalProperties": false,
        "required": ["query", "sort_mode"],
        "properties": {
          "query": {
            "type": "string",
            "description": "Normalized user search phrase."
          },
          "sort_mode": {
            "type": "string",
            "enum": ["relevance", "price_asc", "price_desc"],
            "description": "Catalog sort ordering applied by the backend."
          },
          "filters": {
            "type": "object",
            "additionalProperties": false,
            "required": ["categories"],
            "description": "Optional structured facet constraints.",
            "properties": {
              "categories": {
                "type": "array",
                "description": "Allowed category slugs.",
                "items": {
                  "type": "string"
                }
              },
              "max_price_cents": {
                "type": ["integer", "null"],
                "description": "Optional inclusive price ceiling in minor currency units."
              }
            }
          }
        }
      }
    }
  ],
  "exempt_paths": [
    "legacy/prototype_experiments/**"
  ]
}
```

### Key Schema & CLI Invariants

- **Iterative Schema Validation (`DSL01`):** Every tool's `parameters` object
  must explicitly declare `type: "object"`, and every nested `object` schema
  (including objects inside `properties`, array `items`, `$defs`/`definitions`,
  and `anyOf`/`oneOf`/`allOf` branches) is validated iteratively with an
  explicit stack (`RecursionError`-safe). Union types such as
  `["string", "null"]` or `["integer", "null"]` are valid when every entry is a
  standard JSON Schema type (`string`, `integer`, `number`, `boolean`, `array`,
  `object`, `null`).
- **In-Repo Path Containment (`DSL03`, `DSL04`):** All `output_validator`,
  `eval_fixture`, and optional `template_path` fields must resolve to existing
  files strictly inside `--repo`. Relative `..` traversals and symlinks pointing
  outside `--repo` are rejected.
- **Brownfield `--diff-only` Scoping:** Under `--diff-only` or
  `--changed-files`, manifest-level contract rules (`DSL01`, `DSL03`, `DSL04`,
  `DSL05`) always evaluate the full manifest; Python AST rules (`DSL02`,
  `DSL06`) evaluate only changed/untracked `.py` files and overlapping AST
  spans; manifest-referenced `template_path` files are evaluated for `DSL06`
  **only** when the `template_path` file itself or the manifest file itself is
  included in the diff/changed-files set.
- **Exit-Code Contract:**
  - `0`: Passed (`error_count == 0`, including warnings promoted under `--strict`).
  - `1`: One or more rule findings (`DSL01`-`DSL06`).
  - `2`: Fail-closed usage, missing explicit `--manifest`, invalid/non-finite
    JSON (`NaN`/`Infinity`), structural container corruption (e.g., `"tools": 123`
    or `"parameters": []`), Python `SyntaxError`, non-UTF-8 source, or
    `--diff-only` outside a git working tree. Emits structured JSON when `--json`
    is passed.

---

## 2. Before / After Refactors (`DSL01`-`DSL06`)

### `DSL01`: Loose Tool Schema -> Strict Closed Object Schema

**Before (accepts undeclared keys, missing `required`, untyped `items`):**
```json
{
  "name": "create_ticket",
  "description": "Create an engineering issue ticket in the tracker.",
  "parameters": {
    "type": "object",
    "properties": {
      "title": {"type": "string", "description": "Short issue summary."},
      "labels": {"type": "array", "description": "Issue labels."},
      "metadata": {"type": "object", "description": "Free-form extras."}
    }
  }
}
```

**After (closed objects, explicit `required`, typed `items` and nested properties):**
```json
{
  "name": "create_ticket",
  "description": "Create an engineering issue ticket with validated labels.",
  "parameters": {
    "type": "object",
    "additionalProperties": false,
    "required": ["title", "labels"],
    "properties": {
      "title": {"type": "string", "description": "Short issue summary."},
      "labels": {
        "type": "array",
        "description": "Typed taxonomy labels.",
        "items": {"type": "string"}
      },
      "metadata": {
        "type": "object",
        "additionalProperties": false,
        "required": ["component"],
        "description": "Structured ownership metadata.",
        "properties": {
          "component": {"type": "string", "description": "Target owning component."}
        }
      }
    }
  }
}
```

### `DSL02`: Fragile Regex / Unvalidated JSON / `eval` -> Deterministic Parser Boundary

**Before (scrapes SDK response text with regex or parses JSON with zero validation):**
```python
import json
import re


def route_from_llm(client, user_message: str) -> dict[str, object]:
    resp = client.responses.create(model="example-model", input=user_message)
    match = re.search(r"action=(\w+)", resp.text)
    payload = json.loads(resp.text)
    return {"matched": match.group(1) if match else None, "payload": payload}
```

**After (parses JSON and enforces a deterministic validator/parser in the same function):**
```python
import json
from validators.action_validator import validate_action


def route_from_llm(client, user_message: str) -> dict[str, object]:
    resp = client.responses.create(model="example-model", input=user_message)
    raw_payload = json.loads(resp.text)
    return validate_action(raw_payload)
```

### `DSL03` & `DSL04`: Unpinned Free-Text Prompt -> Versioned Prompt + Validator + Eval Fixture

**Before (`latest` version, no eval fixture, no deterministic output validator):**
```json
{
  "id": "invoice-classifier",
  "version": "latest",
  "output_mode": "free_text"
}
```

**After (pinned SemVer, non-empty in-repo eval suite, and deterministic validator):**
```json
{
  "id": "invoice-classifier",
  "version": "1.0.0",
  "template_path": "prompts/invoice_classifier.md",
  "eval_fixture": "evals/invoice_classifier.cases.json",
  "output_validator": "src/validators/invoice_intent_validator.py",
  "output_mode": "structured_json"
}
```

### `DSL05`: Ambiguous Overloaded Tool -> Clear Descriptions & Enumerated Mode Flag

**Before (terse description, undocumented parameter, unconstrained `action` string):**
```json
{
  "name": "manage_order",
  "description": "Orders",
  "parameters": {
    "type": "object",
    "additionalProperties": false,
    "required": ["action", "order_id"],
    "properties": {
      "action": {"type": "string"},
      "order_id": {"type": "string", "description": "Unique order identifier."}
    }
  }
}
```

**After (explicit `enum` or split single-purpose tools with clear descriptions):**
```json
{
  "name": "manage_order",
  "description": "Execute a bounded lifecycle transition on an existing customer order.",
  "parameters": {
    "type": "object",
    "additionalProperties": false,
    "required": ["action", "order_id"],
    "properties": {
      "action": {
        "type": "string",
        "enum": ["inspect", "cancel", "refund"],
        "description": "Allowed lifecycle action to perform on the order."
      },
      "order_id": {
        "type": "string",
        "description": "Unique order identifier."
      }
    }
  }
}
```

### `DSL06`: Business Logic Leaking into Prompt -> SPDD Intent + Semantic Model DSL

**Before (pricing conditionals and SQL queries stuffed into `BILLING_PROMPT`):**
```python
BILLING_PROMPT = """
If tier is gold then apply 15% discount.
Else if tier is silver then apply 10% discount.
Otherwise charge standard rate = 100.
When subtotal > 500 deduct handling fee = 25.
Run SELECT id, total FROM invoices WHERE status = 'pending' before replying.
"""
```

**After (prompt captures intent and narrow DSL schema; deterministic code owns pricing):**
```python
BILLING_PROMPT = """
# Requirements
Classify the customer billing request into a structured BillingIntent JSON payload.

# Entities
- customer_tier: "gold" | "silver" | "standard"
- action: "quote" | "refund" | "status"

Return only JSON matching `schemas/billing_intent.json`. Pricing calculation is
performed downstream by `pricing_engine.calculate_total`.
"""
```

Rare justified prompt exemptions (such as a reference rule-extraction benchmark)
may be annotated explicitly on the prompt assignment or template header using:
`# dsl: allow-prompt-rules -- <concrete justification>`.

---

## 3. Architectural Patterns: DSL Boundary, Function Calling, & SPDD

### Why Constrained DSLs Outperform Unconstrained Generation

- **Two-phase LLM collaboration (Unmesh Joshi):** First use the LLM as a
  brainstorming partner while discovering the domain's Ubiquitous Language and
  building the **semantic model** in code. Once the vocabulary stabilizes, use
  the LLM as a natural-language interface targeting a small DSL over that model.
- **Domain-level self-correction:** A deterministic validator (parser, JSON
  Schema, type checker) turns generation into an autonomous generate-and-check
  loop returning domain-level diagnostics (e.g., *"cannot select an action
  before choosing a client"*) rather than deep runtime tracebacks.
- **Respect the DSL Boundary (Martin Fowler):** A good DSL stays small and
  deliberately non-Turing-complete ("little language") focused on one domain.
  When a prompt or mini-language begins accumulating arbitrary conditionals,
  arithmetic, or general-purpose abstractions (`DSL06`), push that logic back
  into the semantic model in host code.

### Separating Intent from Execution & Prose

- **Function calling as structured data handoff (Kiran Prakash):** The LLM
  never executes external systems directly; it emits a structured JSON call
  specification that host code validates and deserializes into narrow action
  classes.
- **Testing closed vs. open outputs (David Tan & Jessie Wang; Bharani
  Subramaniam & Martin Fowler):** Split structured responses into a
  deterministic key (`intent`) verified by open-closed example-based test
  tables (`eval_fixture`) and natural-language prose (`message`) verified by
  property-based / auto-evaluator checks and adversarial regression inputs.

### Structured-Prompt-Driven Development (SPDD) & REASONS Canvas

Wei Zhang and Jessie Jie Xia treat prompts as first-class version-controlled
delivery artifacts so AI-generated changes stay governable, reviewable, and
reusable across teams. Structure prompt templates around the seven-part **REASONS Canvas** covering
requirements, domain entities, solution approach, system structure, task
decomposition, reusable norms, and safeguards, pin each prompt with a SemVer
tag, and pair every revision with executable evaluation cases (`DSL04`).

---

## 4. Scoped Sub-Agent Template: DSL & Boundary Schema Critic

Follow strict Tool/Skill/Sub-Agent separation when delegating schema and
boundary reviews to a specialist sub-agent:

- **Persona Prompt (identity & posture only, zero workflow scripts):**
  > You are a read-only DSL & Boundary Schema Critic. Audit LLM tool JSON
  > schemas, prompt-to-eval manifest linkages, and Python boundary parsers to
  > surface loose schemas, unvalidated output consumption, and domain logic
  > leaking into prompt text. Recommend concrete schema tightenings, narrow DSL
  > boundaries, and deterministic validators. Never modify production code,
  > relax schemas, or delete evaluation fixtures.
- **Scoped Read-Only Toolset:**
  - `check_llm_boundaries.py` (deterministic manifest + AST boundary auditor)
  - Read-only repository file viewer (`llm_boundaries.json`, prompt templates,
    validator modules, eval fixtures)
- **Structured Output:** Prioritized table of `(rule_code, artifact_path,
  boundary_defect, recommended_schema_or_parser_change)`.

---

## 5. Primary Sources

- Unmesh Joshi, *DSLs Enable Reliable Use of LLMs* (14 July 2026) — https://martinfowler.com/articles/llm-and-dsls.html
- Kiran Prakash, *Function calling using LLMs* (06 May 2025) — https://martinfowler.com/articles/function-call-LLM.html
- Bharani Subramaniam, Martin Fowler, *Emerging Patterns in Building GenAI Products* (25 February 2025) — https://martinfowler.com/articles/gen-ai-patterns/
- David Tan, Jessie Wang, *Engineering Practices for LLM Application Development* (13 February 2024) — https://martinfowler.com/articles/engineering-practices-llm.html
- Wei Zhang, Jessie Jie Xia, *Structured-Prompt-Driven Development (SPDD)* (28 April 2026) — https://martinfowler.com/articles/structured-prompt-driven/
- Martin Fowler, *Dsl Boundary* (01 August 2006) — https://martinfowler.com/bliki/DslBoundary.html
