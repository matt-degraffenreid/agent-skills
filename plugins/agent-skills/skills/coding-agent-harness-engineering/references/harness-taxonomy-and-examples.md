# Harness Taxonomy, Schemas, and Examples

Concrete `harness.json` configuration patterns, before/after refactors for rules `HRN01`-`HRN06`, lifecycle timing guidance, and a read-only sub-agent template grounded in evolutionary harness engineering.

## 1. Canonical `harness.json` Schema & Passing Example

Place `harness.json` at the repository root (auto-discovered by `audit_harness.py`) or pass it explicitly via `--manifest`.

```json
{
  "guides": [
    {
      "id": "domain-import-isolation",
      "enforcement_type": "computational",
      "category": "imports",
      "sensor_id": "layer-fitness"
    },
    {
      "id": "semantic-modularity-guide",
      "enforcement_type": "inferential",
      "category": "semantics",
      "sensor_id": "weekly-modularity-audit"
    }
  ],
  "sensors": [
    {
      "id": "layer-fitness",
      "kind": "computational",
      "category": "imports",
      "stage": "inner_loop",
      "command": "python3 -B scripts/audit_harness.py --repo . --diff-only --strict",
      "timeout_seconds": 3,
      "instruction": "Invert disallowed imports through a typed Protocol in `domain/ports.py`. Layers: routes -> services -> domain; adapters depend inward on domain ports only."
    },
    {
      "id": "secret-scan",
      "kind": "computational",
      "category": "secrets",
      "stage": "pre_commit",
      "script": "scripts/check_secrets.py",
      "timeout_seconds": 5,
      "instruction": "Remove credential literals from tracked source and load secrets from the runtime environment adapter."
    },
    {
      "id": "weekly-modularity-audit",
      "kind": "inferential",
      "category": "semantics",
      "stage": "scheduled",
      "command": "python3 -B scripts/run_modularity_brief.py --read-only",
      "timeout_seconds": 180,
      "instruction": "Review flagged semantic duplication or abstraction leaks and open a targeted refactor plan rather than bulk rewrites."
    }
  ],
  "layer_rules": [
    {
      "from_glob": "domain/**",
      "forbid_imports": ["adapters", "vendor_sdk"],
      "instruction": "Domain modules must stay pure. Define a port interface in `domain/ports.py` and implement SDK calls inside `adapters/`."
    },
    {
      "from_glob": "adapters/**",
      "forbid_imports": ["routes"]
    }
  ],
  "max_file_lines": 500,
  "max_complexity": 12,
  "exempt_paths": [
    "generated/**",
    "legacy/schema_snapshot.py"
  ]
}
```

### Key Schema Invariants

- **Deterministic categories** (`syntax`, `types`, `imports`, `schema`, `formatting`, `secrets`) always require `kind: "computational"` sensors (`HRN05`) and cannot remain feedforward-only guides (`HRN01`).
- **Sensor runner & left-shift validation (`HRN01`, `HRN04`):** Every sensor must specify a non-empty `command` OR an existing repo-local `script`; any declared `script` path MUST exist inside `--repo` even when `command` is also set. Hollow sensors and broken `script` paths trigger `HRN01` and are excluded from satisfying `HRN04`.
- **Actionable diagnostics (`HRN02`):** Every sensor's `instruction` (or `remediation`) must be concrete multi-word remediation guidance (`>= 12` trimmed characters and `>= 3` alphanumeric words), rejecting placeholders like `"x"` or `"fix it"`.
- **Glob & static/dynamic import matching (`HRN03`):** `from_glob` supports recursive `**` patterns portably (`domain/**` matches `domain/a.py` and `domain/sub/b.py` without matching `domain_v2/a.py`). `forbid_imports` checks both static imports (`import`/`from ... import`) and dynamic string-literal imports (`importlib.import_module(...)`, aliased `import_module(...)`, `__import__(...)`) on dot-prefix boundaries (`adapters` blocks `adapters` and `adapters.http`, not `adapters_helper`).
- **Custom sensor Red->Green verification:** Every newly authored repo-local computational sensor script should ship with isolated Red->Green broken-variant tests proving it rejects real violations and accepts remediated code, and its `command` must invoke that specific invariant rather than an unrelated suite.
- **McCabe complexity (`HRN06`):** Computed per function/method (excluding nested function/class definitions) as `1 + count(If, For, AsyncFor, While, ExceptHandler, With, AsyncWith, IfExp, Assert, comprehension.ifs) + sum(len(b.values) - 1 for b in BoolOp)`.

---

## 2. Before / After Refactors (`HRN01`-`HRN06`)

### `HRN01`: Feedforward-Only Structural Rule -> Paired Computational Sensor

**Before (breaks silently — prose guide without sensor):**
```json
{
  "guides": [
    {"id": "no-secrets-in-code", "enforcement_type": "computational", "category": "secrets"}
  ],
  "sensors": []
}
```

**After (guide coupled to fast executable sensor):**
```json
{
  "guides": [
    {"id": "no-secrets-in-code", "enforcement_type": "computational", "category": "secrets", "sensor_id": "secret-gate"}
  ],
  "sensors": [
    {
      "id": "secret-gate",
      "kind": "computational",
      "category": "secrets",
      "stage": "pre_commit",
      "command": "python3 -B scripts/check_secrets.py --diff-only",
      "timeout_seconds": 4,
      "instruction": "Remove hardcoded tokens and inject credentials through the configuration port."
    }
  ]
}
```

### `HRN02`: Opaque Diagnostic -> LLM-Actionable Self-Correction ("Positive Prompt Injection")

**Before (forces agent guesswork and retry churn):**
```text
ERROR layer-fitness: forbidden import at domain/billing.py:4
```

**After (states failure + layer topology + exact next action):**
```text
[ERROR] HRN03 (W2-Parity) domain/billing.py:4: Layer boundary violation: `domain/billing.py` matches `domain/**` and imports forbidden module `adapters.http_client`.
  Action: Domain modules must stay pure. Define a PaymentGateway Protocol in `domain/ports.py`, accept it via constructor injection, and keep HTTP calls inside `adapters/http_client.py`.
```

### `HRN03`: Layer Boundary Leak -> Inverted Port Interface

**Before (`domain/pricing.py` couples directly to outbound SDK adapter):**
```python
from adapters.vendor_client import fetch_tax_rate


def compute_total(subtotal: int, region: str) -> int:
    rate = fetch_tax_rate(region)
    return int(subtotal * (1 + rate))
```

**After (`domain/pricing.py` depends only on a typed domain port):**
```python
from typing import Protocol


class TaxRatePort(Protocol):
    def rate_for(self, region: str) -> float: ...


def compute_total(subtotal: int, region: str, tax_port: TaxRatePort) -> int:
    rate = tax_port.rate_for(region)
    return int(subtotal * (1 + rate))
```

### `HRN04` & `HRN05`: Slow / Inferential Check -> Left-Shifted Computational Sensor

| Defect | Before (Broken Harness) | After (Left-Shifted Deterministic Harness) |
|---|---|---|
| `HRN04` Late feedback | Type/import checks only run in `post_merge` CI (`timeout_seconds: 90`) | Fast diff-scoped AST + type sensor (`timeout_seconds: 5`) runs in `inner_loop` / `pre_commit`; full suite repeats in `post_merge` |
| `HRN05` Inferential substitution | LLM judge prompt checks `"Verify no module in domain/ imports adapters/"` (`category: "imports"`, `kind: "inferential"`) | Computational AST import rule (`kind: "computational"`) enforces imports deterministically in milliseconds; LLM judge reviews only semantic modularity on a `scheduled` cadence |

### `HRN06`: Monolith Complexity Drift -> Pure Helpers or Documented Exemption

**Before (single branch-heavy dispatcher exceeding `max_complexity=12`):**
```python
def route_event(event: dict[str, object]) -> str:
    if not event:
        return "drop"
    # ... 13 nested if/elif/and branches mixing validation, auth, and routing ...
```

**After (extract cohesive helpers; reserve inline exemption for rare tabular dispatch):**
```python
def _is_authorized(event: dict[str, object]) -> bool:
    return bool(event.get("actor")) and not bool(event.get("revoked"))


def route_event(event: dict[str, object]) -> str:
    if not event or not _is_authorized(event):
        return "drop"
    return _dispatch_action(str(event.get("kind", "")))


def parse_opcode_table(code: int) -> str:  # harness: allow-complexity -- flat protocol switch
    ...
```

---

## 3. Lifecycle Timing & Regulation Category Matrix

| Stage | Target Latency | Maintainability Harness | Architecture Fitness Harness | Behaviour Harness |
|---|---|---|---|---|
| `inner_loop` | `<= 10s` | Diff-scoped lint, complexity (`HRN06`), type check | AST import/layer rules (`HRN03`), schema validation | Targeted unit + contract parity tests |
| `pre_commit` | `<= 10s` | Formatting, file-length guard | Secret scan, boundary leak scan | Fast local regression suite |
| `post_merge` | `1-10m` | Full-repo static analysis, incremental mutation tests | Performance/latency regression benchmarks | Integration + end-to-end approved fixtures |
| `scheduled` | `10m+` | Coupling metrics + inferential modularity report, dead-code sweep | Dependency freshness, observability/log-quality review | Runtime SLO/anomaly sampling, shadow replay |

### Managing Warnings & Avoiding Feedback Overload

- **Prefer explicit, reviewable exceptions over disabling rules globally:** Treat `# harness: allow-complexity -- <reason>` comments and small bounded threshold raises as the first items a human inspects in code review.
- **Guard against counterproductive rule trade-offs:** Enforcing `max_file_lines` or `max_complexity` mechanically can push an agent to split UI components or orchestration functions into shallow wrappers that pass many parameters through long chains. Pair computational ceilings with periodic semantic reviews so abstractions stay meaningful.
- **Brownfield adoption via `--diff-only`:** Enable strict gates immediately on modified and newly created files (`--diff-only --strict`) while scheduling incremental pre-factoring of legacy hotspots listed in `exempt_paths`.

---

## 4. Scoped Sub-Agent Template: Harness Steering Auditor

Follow strict Tool/Skill/Sub-Agent separation when delegating periodic steering-loop maintenance:

- **Persona Prompt (identity & posture only, zero workflow scripts):**
  > You are a read-only Harness Steering Auditor. Evaluate harness manifests, coupling metrics, and recurring defect histories to identify unguarded structural invariants, slow or noisy sensors, and missing left-shift checks. Propose minimal, deterministic computational sensors with actionable self-correction instructions. Never modify production application code.
- **Scoped Read-Only Toolset:**
  - `audit_harness.py` (manifest + AST structural audit)
  - Read-only coupling/complexity metric CLI
  - Read-only defect/CI failure history reader
- **Structured Output:** Prioritized list of recurring failure classes mapped to `(guide_update, new_computational_sensor, stage, instruction)`.

---

## 5. Primary Sources

- Birgitta Böckeler, *Harness engineering for coding agent users* (02 April 2026) — https://martinfowler.com/articles/harness-engineering.html
- Birgitta Böckeler, *Maintainability sensors for coding agents* (27 May 2026) — https://martinfowler.com/articles/sensors-for-coding-agents.html
- Unmesh Joshi, *DSLs Enable Reliable Use of LLMs* (14 July 2026) — https://martinfowler.com/articles/llm-and-dsls.html
