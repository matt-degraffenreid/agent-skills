# Data Contracts, Fitness Functions & Notebook Productization Reference

Detailed schemas, evolution patterns, notebook productization refactors, CLI execution modes, and primary source grounding for `data-contracts-and-agent-ready-data` (`DAT01`–`DAT06`).

---

## 1. Architectural Foundations

### Why Agents Cannot Smell Bad Data
For decades, analytical pipelines assumed a human analyst sits at the end of a dashboard—supplying implicit context (what "net revenue" includes, when the fiscal year starts), skepticism (noticing suspiciously round totals or holiday anomalies), and role-bounded discretion. Autonomous AI agents possess none of that tribal knowledge: when data is wrong or ambiguous, an agent acts on it confidently rather than pausing to double-check.

Making data ready for agentic AI pushes five formerly human responsibilities directly into the data platform:
1. **Trusted:** Accurate, fresh, schema-validated, and quarantined when bad records arrive so a single corrupted fact cannot poison downstream agent decisions.
2. **Contextual:** Business meaning, metric formulas, units, and domain semantics are encoded explicitly alongside the schema in a machine-readable context layer.
3. **Traceable:** Every autonomous agent decision captures lineage back to the exact dataset version, contract, and query that informed it.
4. **Governed:** Field-level sensitivity, PII classification, delegated access, and just-in-time credentials bound agent actions by design.
5. **Operational:** Data is exposed through actionable, addressable interfaces rather than passive human-only dashboards.

### Data Mesh, Data Products & ODCS Contracts
Under Data Mesh's four principles—**Domain Ownership**, **Data as a Product**, **Self-Serve Data Platform**, and **Federated Computational Governance**—the *data product* is the smallest deployable architectural quantum serving analytical data. Designing data products works backward from concrete consumer use cases, then overlays additional use cases to generalize boundaries without overfitting, ensuring each product is discoverable, addressable, understandable, trustworthy, natively accessible, interoperable, valuable on its own, and secure.

**Data contracts** (modeled on the Linux Foundation Bitol **Open Data Contract Standard (ODCS)**) bring API design discipline to datasets and act as the product details page in a data marketplace. Storing contracts in Git alongside automated **architectural fitness functions** shifts governance left—prioritizing *governance by rule over governance by inspection* and *empowering domain teams to discover problems over independent audits*.

---

## 2. Canonical Data Contract JSON Schema (`data_contract.json`)

This complete contract satisfies `DAT01`, `DAT02`, `DAT04` (pipelines), `DAT05` (with `--strict`), and `DAT06`:

```json
{
  "id": "orders.net_revenue.daily",
  "name": "Daily Net Order Revenue",
  "version": "1.2.0",
  "status": "active",
  "owner": {
    "team": "commerce-analytics",
    "contact": "commerce-data@example.com"
  },
  "output_ports": [
    {
      "name": "daily_revenue_table",
      "type": "parquet",
      "location": "s3://analytics-example/commerce/net_revenue/v1/"
    },
    {
      "name": "revenue_query_api",
      "type": "rest",
      "location": "https://data.example.com/v1/commerce/net-revenue"
    }
  ],
  "sla": {
    "freshness_max_minutes": 60,
    "completeness_min_pct": 99.5,
    "availability_min_pct": 99.9
  },
  "schema": {
    "fields": [
      {
        "name": "id",
        "type": "uuid",
        "required": true,
        "description": "Unique identifier for one settled order ledger row.",
        "sensitivity": "internal",
        "pii": false
      },
      {
        "name": "customer_email",
        "type": "string",
        "required": false,
        "description": "Normalized billing email address for the purchasing customer.",
        "sensitivity": "confidential",
        "pii": true
      },
      {
        "name": "order_status",
        "type": "string",
        "required": true,
        "enum": ["settled", "refunded", "partially_refunded"],
        "description": "Lifecycle settlement state used to filter recognized sales.",
        "sensitivity": "internal",
        "pii": false
      },
      {
        "name": "net_revenue",
        "type": "decimal",
        "required": true,
        "unit": "USD",
        "description": "Settled gross order total minus returns and promotional discounts.",
        "sensitivity": "internal",
        "pii": false
      },
      {
        "name": "processing_latency",
        "type": "integer",
        "required": true,
        "unit": "ms",
        "description": "Elapsed milliseconds between checkout capture and ledger posting.",
        "sensitivity": "public",
        "pii": false
      },
      {
        "name": "tax_breakdown",
        "type": "object",
        "required": false,
        "description": "Structured regional tax components applied to the settled order.",
        "sensitivity": "internal",
        "pii": false,
        "properties": {
          "jurisdiction_code": {"type": "string"},
          "tax_amount_usd": {"type": "decimal"}
        }
      }
    ]
  },
  "fitness_checks": [
    {
      "id": "freshness_and_null_gate",
      "script": "checks/verify_revenue_sla.py",
      "command": "python3 -B checks/verify_revenue_sla.py"
    }
  ],
  "pipelines": [
    {
      "name": "daily_net_revenue_rollup",
      "entrypoint": "src/commerce/net_revenue_job.py",
      "command": "python3 -B -m commerce.net_revenue_job --date 2026-08-27"
    }
  ]
}
```

### Recognized Type Vocabulary (`DAT01` vs. `DAT05`)
- **Concrete types:** `string`, `integer`, `number`, `float`, `decimal`, `boolean`, `date`, `timestamp`, `datetime`, `uuid`, `array`.
- **Recognized opaque/structured types:** `any`, `object`, `variant`, `json`, `blob`, `unknown`. These are accepted by `DAT01` as recognized type names and evaluated by `DAT05(a)`, which warns whenever an opaque field lacks non-empty nested `properties`.

---

## 3. Rule-by-Rule Before / After Patterns (`DAT01`–`DAT06`)

### `DAT01` — Complete Data Contract Manifest
- **Before (Red):** Omits `owner`, uses non-SemVer `"version": "v1"` or `"latest"`, leaves `output_ports: []`, or defines a field with unknown `"type": "varchar255"` or empty `"description": ""`.
- **After (Green):** Declares `owner` (non-empty string or `{team, contact}`), strict `X.Y.Z` `version`, non-empty `output_ports` (`name`, `type`, `location`), and `schema.fields` with unique names, recognized types, and non-empty descriptions.

### `DAT02` — Quality / Freshness SLA & PII / Sensitivity Classification
- **Before (Red):** Omits `sla`, sets `freshness_max_minutes: 0` or `completeness_min_pct: 105`, omits `sensitivity`, or passes `"pii": "yes"` instead of boolean `true`/`false`.
- **After (Green):** Sets finite numeric `freshness_max_minutes > 0`, `0 < completeness_min_pct <= 100`, valid `sensitivity` (`public`, `internal`, `confidential`, `restricted`), and strict boolean `pii` on every field.

### `DAT03` — Backward-Incompatible Schema Evolution

**Red (Breaking change on minor bump `1.2.0 -> 1.3.0`):**
```json
{
  "version": "1.3.0",
  "schema": {
    "fields": [
      {
        "name": "order_status",
        "type": "string",
        "required": false,
        "enum": ["settled"]
      },
      {
        "name": "net_revenue",
        "type": "decimal",
        "required": true,
        "unit": "EUR"
      },
      {
        "name": "region_code",
        "type": "string",
        "required": true
      }
    ]
  }
}
```
Fails `DAT03` for five reasons without a major version bump: removed baseline fields, narrowed `enum` (dropped `"refunded"`), flipped `required` (`true -> false` on `order_status`), changed semantic `unit` (`USD -> EUR`), and added `region_code` as `required: true` with no non-null `default`. Flipping an existing field `required: false -> true` also fails `DAT03` because it breaks existing producers and backfills.

**Green Option A — Additive Minor Evolution (`1.2.0 -> 1.3.0`):**
Keep all existing fields, widen `integer -> number` (e.g., `processing_latency`), append new `enum` values (`"disputed"`), or add optional fields (`"required": false`) or required fields carrying a non-null `"default"` (including falsy values such as `0`, `false`, or `""`).

**Green Option B — Coordinated Breaking Release (`1.2.0 -> 2.0.0`):**
Bump the major version (`cand_major > base_major`), publish the new major port alongside v1 during migration, and retire v1 only after consumers switch.

### `DAT04` — Notebook Productization Refactor

Putting computational notebooks directly into production merges exploration, presentation, domain logic, and shell state into a fragile artifact that breaks modularity, testing, reproducibility, and auditability.

**Before (Red — notebook in production path + pipeline executing `.ipynb` + hardcoded credential + out-of-order cells):**
- File placed at `pipelines/score_customers.ipynb` with code cell execution counts `[1, 5, 3]` (or `[1, null, 2]`) and hardcoded `API_KEY = "prod-secret-value"`.
- Contract `pipelines[]` runs:
  ```json
  {
    "name": "customer_scoring",
    "entrypoint": "pipelines/score_customers.ipynb",
    "command": "jupyter nbconvert --to notebook --execute pipelines/score_customers.ipynb"
  }
  ```

**After (Green — extracted pure Python module + clean exploratory notebook):**
1. Extract reusable domain logic into a tested module `src/scoring/customer_scoring.py`:
   ```python
   """Modular, deterministic customer propensity scoring."""

   from __future__ import annotations

   import dataclasses
   import os


   @dataclasses.dataclass(frozen=True)
   class ScoreRecord:
       customer_id: str
       net_revenue_usd: float
       propensity_score: float


   def compute_propensity(net_revenue_usd: float, order_count: int) -> float:
       """Computes bounded propensity score without global notebook state."""
       raw = (net_revenue_usd / 1000.0) * 0.4 + min(order_count, 20) * 0.03
       return round(min(max(raw, 0.0), 1.0), 4)


   def load_api_key() -> str:
       """Loads credentials from runtime environment rather than source code."""
       return os.environ["SCORING_API_KEY"]
   ```
2. Point `pipelines[]` at `"entrypoint": "src/scoring/customer_scoring.py"` and `"command": "python3 -B -m scoring.customer_scoring"`.
3. Keep exploratory notebooks strictly under `notebooks/`, `experiments/`, or `research/` with zero hardcoded credentials (reading via `os.environ[...]` or `os.getenv(...)` without fallback literals) and either strictly increasing `execution_count` (`1, 2, 3...`) or cleared all-`null` outputs.

### `DAT05` — Agent-Ready Semantic Metadata (`WARNING`; `ERROR` under `--strict`)
- **Before (Warning/Red):**
  - `{"name": "payload", "type": "json", "description": "Raw event payload bytes"}` -> opaque `json` without nested `properties`.
  - `{"name": "status", "type": "string", "description": "Status"}` -> terse `< 12` chars / `< 3` words.
  - `{"name": "col1", "type": "decimal", "description": "Order total value"}` -> cryptic name lacking rich description (`>= 24` chars and `>= 5` words).
  - `{"name": "net_revenue", "type": "decimal", "description": "Settled net revenue after customer returns."}` -> quantitative field missing `unit`.
- **After (Green):** Concrete types (or `object` with non-empty `properties`), self-describing names (`id` stays exempt from the `<= 2`-char check), multi-word business definitions, and explicit `unit` on all quantitative/monetary/duration fields.

### `DAT06` — Automated Data-Product Fitness Checks
- **Before (Red):** Empty `fitness_checks: []`, check missing both `command` and `script`, or `script: "../outside/check.py"` escaping the repository root (even when `command` is also present).
- **After (Green):** Non-empty `fitness_checks[]` pointing to real in-repo scripts (resolved against `--repo` when passed, else `--contract`'s parent directory) or runnable commands verifying catalog metadata, SLA freshness, null rates, and quarantine thresholds.

---

## 4. CLI Reference (`scripts/check_data_product.py`)

| Mode | Invocation | Checks Executed |
|---|---|---|
| **Mode 1: Standalone Evolution** | `--baseline v1.json --candidate v2.json` (no `--contract`, no `--scan-notebooks`) | `DAT03` **only** (disables `<repo>/data_contract.json` auto-discovery and notebook scans). |
| **Mode 2: Contract Mode** | `--contract data_contract.json` (or auto-discovered `<repo>/data_contract.json`) + optional `--baseline v1.json` | `DAT01`, `DAT02`, `DAT04` (pipelines), `DAT05`, `DAT06`, plus `DAT03` when `--baseline` is provided. |
| **Mode 3: Notebook Scan** | `--scan-notebooks <dir>` or `--repo <dir>` (outside Mode 1) | `DAT04` across `*.ipynb` files (skipping `SKIP_DIRS` and external symlinks; scoped when `--diff-only` or `--changed-files` is set). |

### Exit Codes & Fail-Closed Guardrails
- `0` — Passed (`error_count == 0`, and `warning_count == 0` under `--strict`).
- `1` — One or more `ERROR` rule findings (`DAT01`–`DAT06`, or `DAT05` promoted by `--strict`).
- `2` — Fail-closed CLI, file, or schema corruption error (emits structured JSON to `stdout` when `--json` is passed):
  - `CONFLICTING_CONTRACT_FLAGS`: `--contract` passed together with `--candidate`.
  - `INCOMPLETE_EVOLUTION_PAIR`: `--baseline` passed without `--candidate`/`--contract`, or `--candidate` passed without `--baseline`.
  - `INVALID_SEMVER`: invalid or missing `X.Y.Z` version on `--baseline` (or on `--candidate` in Mode 1).
  - `INVALID_JSON` / `INVALID_CONTRACT_SCHEMA` / `INVALID_NOTEBOOK`: non-UTF-8 file, invalid JSON, non-finite constants (`NaN`/`Infinity`), corrupted container types, or malformed nbformat cells.
  - `NOT_A_GIT_REPO` / `INVALID_BASE_REF` / `INVALID_CHANGED_FILES`: `--diff-only` outside a git working tree, invalid non-`HEAD` `--base-ref`, or empty/missing/escaping `--changed-files`.

---

## 5. Scoped Sub-Agent Boundary Specification

```yaml
name: data-contract-auditor
posture: read-only
purpose: >-
  Review data product contracts, SemVer evolution diffs, semantic agent
  readiness, fitness-check coverage, and notebook hygiene without mutating
  contracts or datasets.
allowed_tools:
  - read_file
  - check_data_product
prohibited_actions:
  - Weakening freshness_max_minutes or completeness_min_pct SLA bounds
  - Downgrading field sensitivity or flipping pii flags to bypass governance
  - Deleting fitness_checks entries or bypassing major version bumps
  - Mutating production datasets or deploying notebooks to production paths
```

---

## 6. Primary Sources (Verified)

1. Pramod Sadalage, Prem Chandrasekaran — *"Making Your Data Ready for Agentic AI"*, 27 August 2026: https://martinfowler.com/articles/making-data-ready-for-agentic-ai.html
2. Simon Harrer, Arif Wider — *"Data Contracts"*, 18 November 2026: https://martinfowler.com/articles/data-contracts.html
3. Zhamak Dehghani — *"Data Mesh Principles and Logical Architecture"*, 03 December 2020: https://martinfowler.com/articles/data-mesh-principles.html
4. Kiran Prakash — *"Designing data products"*, 10 December 2024: https://martinfowler.com/articles/designing-data-products.html
5. Kiran Prakash — *"Governing data products using fitness functions"*, 05 September 2024: https://martinfowler.com/articles/fitness-functions-data-products.html
6. David Johnston — *"Don't put data science notebooks into production"*, 18 November 2020: https://martinfowler.com/articles/productize-data-sci-notebooks.html
