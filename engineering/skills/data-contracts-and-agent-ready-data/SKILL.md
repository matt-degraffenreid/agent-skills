---
name: data-contracts-and-agent-ready-data
description: >-
  Portable architectural guidelines and deterministic verifier for data
  contracts, agent-ready semantic metadata, backward-compatible schema
  evolution, data-product fitness functions, and notebook productization. Use
  when designing or evolving data product manifests, preparing datasets for
  autonomous AI agents, enforcing quality/PII SLAs, or refactoring exploratory
  notebooks out of production pipelines. Do not use for relational SQL query
  tuning, database engine administration, or general-purpose Python linting.
---

# Data Contracts and Agent-Ready Data

Human analysts hesitate when data looks wrong and supply tribal knowledge about what terms like "revenue" mean; autonomous agents treat every value as truth and fail confidently. Move implicit human judgment into explicit, versioned data contracts, semantic context, automated fitness functions, and modular production code.

Read [references/data-contracts-fitness-and-notebooks.md](references/data-contracts-fitness-and-notebooks.md) for ODCS-aligned JSON schemas, evolution examples, notebook productization refactors, and source grounding. Run [scripts/check_data_product.py](scripts/check_data_product.py) to enforce rules `DAT01`–`DAT06` deterministically.

## 1. Agent-Ready Data Products & Explicit Contracts (`DAT01`, `DAT02`, `DAT05`)

Push the five attributes of agent-ready data (*Trusted, Contextual, Traceable, Governed, Operational*) directly into every domain-owned data product (*Data Mesh* architectural quantum):

- **Treat schemas as code (`DAT01`):** Declare accountable domain `owner` (`team` and `contact` or non-empty identifier), strict SemVer `version` (`X.Y.Z`), addressable `output_ports` (`name`, `type`, `location`), and `schema.fields` with recognized types and non-empty descriptions.
- **Make trust and governance verifiable (`DAT02`):** Commit explicit `sla` bounds (`freshness_max_minutes > 0`, `completeness_min_pct` in `(0, 100]`) and classify every field with explicit `sensitivity` (`public`, `internal`, `confidential`, `restricted`) and boolean `pii`. Quarantine non-conforming records before agents consume them.
- **Supply an explicit context layer (`DAT05`):** Eliminate ambiguity that forces agents to guess. Replace opaque blobs (`any`, `object`, `variant`, `json`, `blob`, `unknown`) with concrete types or nested `properties`, write multi-word semantic descriptions (`>= 12` chars, `>= 3` words), avoid cryptic names (`col1`, `x1`) unless richly documented (`>= 24` chars, `>= 5` words), and declare explicit `unit` (`USD`, `cents`, `ms`, `seconds`, `kg`, `percent`) on quantitative, monetary, and duration fields.

## 2. Backward-Compatible Schema Evolution & Fitness Functions (`DAT03`, `DAT06`)

- **Evolve contracts additively (`DAT03`):** On minor or patch bumps, permit only backward-compatible changes (optional fields, new required fields with non-null defaults, additive enum values, `integer -> number` widening, and description improvements). Removing or renaming fields, incompatible type shifts, narrowing enums, flipping `required` (`true -> false` or `false -> true`), adding `required: true` without a default, or changing a field's `unit` require a major SemVer bump (`1.x.y -> 2.0.0`) with coordinated consumer migration.
- **Shift governance left with fitness functions (`DAT06`):** Favor *governance by rule* over manual inspection. Bind every contract to one or more executable `fitness_checks` referencing an in-repo script (no parent traversal or external symlinks) or runnable command so teams catch contract drift automatically in CI and catalog pipelines.

## 3. Keep Notebooks Out of Production (`DAT04`)

Computational notebooks excel at early interactive exploration and demos, not production execution:

- **Separate exploration from production delivery:** Never place `.ipynb` files under production paths (`prod`, `production`, `src`, `pipelines`, `jobs`, `services`, `dags`, `app`) or wire production `pipelines[]` entrypoints/commands to `.ipynb` execution (`papermill`, `jupyter nbconvert --execute`, `jupyter execute`).
- **Productize into modular code:** Once an approach settles, extract domain logic into versioned, unit-tested Python modules and keep experimentation configurable via parameters or registries.
- **Enforce exploratory notebook hygiene:** Keep exploratory notebooks under `notebooks/`, `experiments/`, or `research/` free of hardcoded credentials and with strictly monotonic `execution_count` sequences (or cleared all-`null` outputs, never leading or interleaved `null` cells).

## 4. Deterministic Verification Workflow

```bash
# Audit repo contract + notebooks (Mode 2 + Mode 3)
python3 -B scripts/check_data_product.py --repo . --strict --json

# Compare baseline vs. candidate schema evolution only (Mode 1)
python3 -B scripts/check_data_product.py --baseline contracts/v1.json --candidate contracts/v2.json --json

# Audit a contract together with baseline evolution and diff-scoped notebook scan
python3 -B scripts/check_data_product.py --repo . --contract data_contract.json --baseline contracts/v1.json --diff-only --strict --json
```

## 5. Scoped Sub-Agent Boundary (Conceptual)

When delegating data governance reviews inside an autonomous multi-station agentic developer loop, restrict the specialist to a read-only **Data Contract & Agent-Readiness Auditor**:
- **Scope & tools:** Inspect ODCS contract manifests, schema evolution diffs, semantic metadata, fitness-check outputs, and notebook scan reports only.
- **Hard boundary:** Hold zero write permissions to mutate schemas, loosen freshness/completeness SLAs, suppress PII tags, or modify production datasets.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `DAT01` Incomplete contract (`owner`, SemVer, `output_ports`, `schema.fields`) | `W1-Contract` | [scripts/check_data_product.py](scripts/check_data_product.py) | YES |
| `DAT02` Missing/invalid `sla` bounds or field `sensitivity`/`pii` classification | `W1-Contract` | [scripts/check_data_product.py](scripts/check_data_product.py) | YES |
| `DAT03` Breaking schema evolution without major SemVer bump | `W1-Contract` | [scripts/check_data_product.py](scripts/check_data_product.py) | YES |
| `DAT04` Production notebook path/pipeline ref, hardcoded secret, or bad execution order | `W3-MonolithLifecycle` | [scripts/check_data_product.py](scripts/check_data_product.py) | YES |
| `DAT05` Agent-unready schema (opaque blob, terse desc, cryptic name, missing `unit`) | `W5-AgentHarness` | [scripts/check_data_product.py](scripts/check_data_product.py) | YES |
| `DAT06` Missing or invalid/escaping executable `fitness_checks` reference | `W5-AgentHarness` | [scripts/check_data_product.py](scripts/check_data_product.py) | YES |
| Working backward from use cases to bound domain data products & SLOs | `W1-Contract` | Prose (Sections 1–2) | — |
| Staged autonomy, quarantine routing, and cross-functional notebook handoff | `W3-MonolithLifecycle` | Prose (Sections 1, 3) | — |
