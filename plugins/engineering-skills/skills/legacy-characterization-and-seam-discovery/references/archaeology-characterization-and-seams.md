# Legacy Archaeology, Characterization & Seam Discovery Reference

Detailed workflow playbook, canonical `legacy_manifest.json` (`legacy_seams.json`) and golden-master JSON schemas, concrete Before/After Python refactors for rules `LEG01`–`LEG06`, CLI contract, and read-only sub-agent specification for the `legacy-characterization-and-seam-discovery` skill.

## 1. Primary Source Grounding

Every principle and enforcement rule in this skill is grounded in seven verified architecture references:

- **The Archaeologist’s Copilot** — Nik Malykhin (16 July 2026): `https://martinfowler.com/articles/archaeologist-copilot.html`
- **From Black Box to Blueprint** — Thiyagu Palanisamy, Chandirasekar Thiagarajan (28 August 2025): `https://martinfowler.com/articles/black-box-to-blueprint.html`
- **Research, Review, Rebuild** — Rahul Ramesh (27 August 2025): `https://martinfowler.com/articles/research-review-rebuild.html`
- **Legacy Modernization meets GenAI** — Alessio Ferri, Tom Coggrave, Shodhan Sheth (24 September 2024): `https://martinfowler.com/articles/legacy-modernization-gen-ai.html`
- **Uncovering the Seams in Mainframes for Incremental Modernisation** — Alessio Ferri, Tom Coggrave (10 April 2024): `https://martinfowler.com/articles/uncovering-mainframe-seams.html`
- **How to break a Monolith into Microservices** — Zhamak Dehghani (24 April 2018): `https://martinfowler.com/articles/break-monolith-into-microservices.html`
- **Legacy Seam** — Martin Fowler (4 January 2024): `https://martinfowler.com/bliki/LegacySeam.html`

## 2. Brownfield Archaeology Playbook

### 2.1 Avoiding the "Tourist Trap" (*The Archaeologist’s Copilot*)
When confronted with an aging brownfield repository, asking an AI assistant "How do I run this?" triggers optimistic fabrication—hallucinated dependency versions, invented directory layouts, and "clean starter kits" that mask thread-safety defects, swallowed exceptions, and "lying tests" that silently require live databases.

Switch from a Tourist posture to an Archaeologist / construction-inspector posture across four phases:

1. **Phase I — Analysis (Containment over Repair):** Carbon-date build files, runtime assumptions, dependency versions, and "lying tests" without editing business logic.
2. **Phase II — The Wrap ("Time Capsule"):** Stabilize an executable baseline environment and wrap legacy entrypoints in characterization tests and golden masters so current behavior is observable and reproducible.
3. **Phase III — The Lift (Baseline Hardening):** Map the legacy structure, replace fragile/lying tests with hermetic characterization coverage, and let deterministic compiler/gate feedback constrain every AI edit.
4. **Phase IV — The Refactor:** Refactor in small increments strictly under characterization test protection.

### 2.2 Multi-Lens Reverse Engineering & Research-Review-Rebuild
- **Multi-Lens Triangulation (*From Black Box to Blueprint*):** Never rely on a single artifact when documentation is stale or source code is opaque. Combine visible UI/API surfaces, Change Data Capture (CDC) data lineage, and AST/binary call-graph archaeology to reconstruct **functional intent**, then validate blueprints with domain SMEs.
- **Knowledge Graphs over Raw Prompts (*Legacy Modernization meets GenAI*):** Pair LLMs with deterministic AST-derived graphs to extract low-level requirements, capability maps, business rules, and dead/duplicate code while keeping humans and automated test safety nets in control.
- **Research -> Review -> Rebuild (*Research, Review, Rebuild*):** Select one modular slice at a time, generate a contextual research blueprint, require expert review against project conventions, **defer** slices that lack clean isolation, and only then rebuild.

### 2.3 Seam Taxonomy & Monolith Decomposition Heuristics
- **Seam + Enabling Point (*Legacy Seam*):** Following Michael Feathers (*Working Effectively with Legacy Code*), a **seam** is a place where behavior can be altered without editing in that place; an **enabling point** is where the decision to select one behavior over another is made (e.g., passing a dependency function/client as a parameter, injecting a collaborator on `self`, or using a module/service lookup). Seams serve three roles: breaking dependencies for testing, inserting observability probes, and redirecting execution to modern replacements.
- **External & Internal Seams (*Uncovering the Seams in Mainframes for Incremental Modernisation*):** Look for external interfaces (batch inputs, API gateways) and internal seams—coarse seams at data interactions (database readers/writers) and batch pipeline step handoffs, and granular seams along data characteristics or downstream handoffs—to dual-run and incrementally displace legacy capabilities.
- **Decomposition Order (*How to break a Monolith into Microservices*):** Warm up with a simple, loosely coupled capability to validate delivery pipelines; minimize dependencies back to the monolith (expose a clean domain API behind an anti-corruption layer when temporary callbacks are unavoidable); split sticky capabilities early; decouple vertical business capabilities rather than technical layers; go macro first, then micro; migrate in atomic evolutionary steps.

## 3. Canonical JSON Schemas

### 3.1 Modernization Seam Inventory (`legacy_manifest.json` / `legacy_seams.json`)

The CLI auto-discovers `<repo>/legacy_manifest.json` when `--manifest` is omitted, and accepts any filename via `--manifest` (for example, `--manifest legacy_seams.json`).

```json
{
  "monolith_line_threshold": 300,
  "max_rewrite_ratio": 0.4,
  "exempt_paths": ["scripts/generated/**"],
  "legacy_modules": [
    {
      "path": "src/legacy_billing.py",
      "characterization_tests": [
        "tests/test_legacy_billing_characterization.py"
      ],
      "golden_master": "fixtures/legacy_billing_golden.json",
      "seams": [
        {
          "name": "shipping_gateway",
          "enabling_point": "calculate_order_total(shipping_client=...)"
        }
      ],
      "documented_side_effects": [
        "http_request",
        "db_write"
      ]
    }
  ]
}
```

#### Field Constraints
- `monolith_line_threshold` (optional `int > 0`, default `300`): Non-test `.py` files modified under `--diff-only` exceeding this line count require characterization coverage (`LEG01`, `LEG04`).
- `max_rewrite_ratio` (optional `float` in `(0, 1]`, default `0.40`): Maximum allowed `max(added_lines, deleted_lines) / max(1, base_lines)` on existing legacy modules before seams are declared or if characterization baselines are weakened (`LEG04`).
- `legacy_modules[].path`: Repo-relative POSIX file path; must exist strictly inside `--repo` (rejects `..` traversal, absolute paths, and external symlinks) (`LEG01`).
- `legacy_modules[].characterization_tests`: Non-empty list of repo-relative existing test paths inside `--repo` (`LEG01`).
- `legacy_modules[].golden_master` (optional `str`): Repo-relative JSON path inside `--repo` validated by `LEG03`.
- `legacy_modules[].seams`: List of `{"name": str, "enabling_point": str}` objects documenting extracted seams (`LEG04`).
- `legacy_modules[].documented_side_effects`: Subset of canonical categories `file_write`, `http_request`, `subprocess`, `db_write`, `global_state` (`LEG05`).

### 3.2 Golden-Master Baseline Record (`fixtures/<module>_golden.json`)

```json
{
  "module": "src/legacy_billing.py",
  "verified_at": "2026-07-16",
  "baseline_file_sha256": "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "drift_detected": false,
  "reverified": false,
  "cases": [
    {
      "id": "standard-domestic-order",
      "input_hash": "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
      "output_hash": "sha256:fcde2b2edba56bf408601fb721fe9b5c338d10ee429ea04fae5511b68fbf8fb9"
    }
  ]
}
```

#### Field Constraints (`LEG03`)
- `verified_at`: Strict calendar-valid ISO `YYYY-MM-DD` date.
- `cases`: Non-empty array where every case supplies valid 64-hex SHA-256 `input_hash` and `output_hash` (optional `sha256:` prefix normalized, case-insensitive hex).
- `drift_detected`: Optional boolean; `true` fails `LEG03` until drift is reconciled.
- `baseline_file_sha256`: Optional 64-hex SHA-256 (optional `sha256:` prefix) compared against the live SHA-256 of `legacy_modules[].path`; mismatch fails `LEG03` unless `reverified: true`.

## 4. Concrete Before/After Examples (`LEG01`–`LEG06`)

### 4.1 Uncharacterized Legacy Module (`LEG01`)

**Before (Fails `LEG01` — Empty Characterization Tests / Missing Path):**
```json
{
  "legacy_modules": [
    {
      "path": "src/legacy_billing.py",
      "characterization_tests": []
    }
  ]
}
```

**After (Passes `LEG01` — Bound to Existing In-Repo Characterization Suite):**
```json
{
  "legacy_modules": [
    {
      "path": "src/legacy_billing.py",
      "characterization_tests": ["tests/test_legacy_billing_char.py"],
      "seams": [
        {"name": "shipping_client", "enabling_point": "calculate_price(shipping_client=...)"}
      ],
      "documented_side_effects": ["http_request"]
    }
  ]
}
```

### 4.2 Enabling-Point Seam Extraction (`LEG02`)

**Before (Fails `LEG02` — Hardwired Network & Env Calls, Non-Seam Param `timeout`):**
```python
# src/legacy_billing.py  <-- FAILS LEG02
import os
import requests

def calculate_price(order_id: str, timeout: int = 5) -> float:
    base_url = os.environ["SHIPPING_API_URL"]
    resp = requests.get(f"{base_url}/rate/{order_id}", timeout=timeout)
    return float(resp.json()["rate"])
```

**After (Passes `LEG02` — Seam-Named Enabling-Point Parameters):**
```python
# src/legacy_billing.py  <-- PASSES LEG02
import os
from collections.abc import Mapping
from typing import Any
import requests

def calculate_price(
    order_id: str,
    shipping_client: Any = None,
    env: Mapping[str, str] | None = None,
) -> float:
    active_env = env if env is not None else os.environ
    active_client = shipping_client if shipping_client is not None else requests
    base_url = active_env["SHIPPING_API_URL"]
    resp = active_client.get(f"{base_url}/rate/{order_id}", timeout=5)
    return float(resp.json()["rate"])
```

Recognized seam-named parameter tokens include `gateway`, `client`, `env`, `environ`, `db`, `conn`, `connection`, `transport`, `session`, `provider`, `fetcher`, `opener`, `runner`, `http`, `store`, `repo`, `clock`, `seam`, `fn`, `func`, `hook`, `adapter`, `service`, `loader`, `executor`, and `driver`. Methods invoking `self.<collaborator>` or annotated `# leg: seam-extracted -- <reason>` also pass cleanly.

### 4.3 Golden-Master Verification (`LEG03`)

**Before (Fails `LEG03` — Stale Hash & Unresolved Drift):**
```json
{
  "module": "src/legacy_billing.py",
  "verified_at": "2026-07-01",
  "baseline_file_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "drift_detected": true,
  "cases": []
}
```

**After (Passes `LEG03` — Verified SHA-256 Cases & Live Baseline Match):**
Update `verified_at` to ISO `YYYY-MM-DD`, record non-empty 64-hex SHA-256 `input_hash`/`output_hash` pairs, resolve drift (`"drift_detected": false`), and match `baseline_file_sha256` to the live file hash (or set `"reverified": true` after re-capturing outputs).

### 4.4 Tourist-Trap Rewrite Prevention (`LEG04`)

**Before (Fails `LEG04`):** A single commit rewrites 75% of `src/legacy_billing.py` (`rewrite_ratio = 0.75 > 0.40`) while `seams` is `[]`, or simultaneously adds `@unittest.skip` / deletes assertions in `tests/test_legacy_billing_char.py`.

**After (Passes `LEG04`):** Commit 1 adds characterization tests and extracts one enabling-point seam (`rewrite_ratio <= 0.40`) recorded in `seams[]`. Commit 2 refactors behind the seam while keeping every characterization assertion intact.

### 4.5 Undocumented Side Effects (`LEG05`)

**Before (Fails `LEG05` — Hidden `db_write` and `file_write`):**
```python
# src/legacy_billing.py calls conn.execute("INSERT INTO ledger ...") and
# Path("audit.log").write_text(...), while manifest lists documented_side_effects: [].
```

**After (Passes `LEG05`):** Declare `"documented_side_effects": ["db_write", "file_write"]` (read-only `open(p, "r")` and `SELECT` queries are exempt).

### 4.6 Hermetic Characterization Tests (`LEG06`)

**Before (Fails `LEG06` — Leaks Env, Module Global, and Unisolated Write Target):**
```python
# tests/test_legacy_billing_char.py  <-- FAILS LEG06
import os
from pathlib import Path

CACHE: dict[str, int] = {}

def test_billing_baseline(tmp_path: Path) -> None:
    os.environ["BILLING_MODE"] = "legacy"         # leaked env mutation
    CACHE["last"] = 100                           # leaked module global
    (tmp_path / "safe.json").write_text("{}")     # ok
    Path("leaked_report.json").write_text("{}")   # per-target leak!
```

**After (Passes `LEG06` — Scoped Restoration & Per-Target Temp Isolation):**
```python
# tests/test_legacy_billing_char.py  <-- PASSES LEG06
import os
from pathlib import Path
from unittest import mock

CACHE: dict[str, int] = {}

def test_billing_baseline(tmp_path: Path) -> None:
    with mock.patch.dict(os.environ, {"BILLING_MODE": "legacy"}):
        try:
            CACHE["last"] = 100
            (tmp_path / "safe.json").write_text("{}", encoding="utf-8")
            (tmp_path / "report.json").write_text("{}", encoding="utf-8")
        finally:
            CACHE.clear()
```

## 5. Deterministic CLI Contract (`check_legacy_seams.py`)

### Common Invocations
```bash
# Full audit with auto-discovered legacy_manifest.json
python3 -B scripts/check_legacy_seams.py --repo . --strict --json

# Explicit custom manifest filename (e.g., legacy_seams.json)
python3 -B scripts/check_legacy_seams.py \
  --repo . --manifest legacy_seams.json --strict --json

# Diff-scoped brownfield gate (keeps LEG01-manifest, LEG03, LEG04 active)
python3 -B scripts/check_legacy_seams.py \
  --repo . --diff-only --base-ref HEAD --strict --json

# Explicit changed-files scoping (works outside git repos)
python3 -B scripts/check_legacy_seams.py \
  --repo . --changed-files src/legacy_billing.py,tests/test_legacy_billing_char.py --json
```

### Exit Codes
- `0`: Passed (`error_count == 0`, and `warning_count == 0` under `--strict`).
- `1`: One or more `ERROR` findings (or `LEG05` `WARNING` promoted under `--strict`).
- `2`: Fail-closed CLI usage error, missing `--repo` or explicit `--manifest`, invalid UTF-8/JSON/non-finite numbers/schema corruption, Python `SyntaxError`, `--diff-only` outside a git working tree (without `--changed-files`), invalid non-`HEAD` `--base-ref`, or empty/missing/escaping `--changed-files`. When `--json` is passed, exit-2 errors emit valid JSON to `stdout`.

## 6. Scoped Read-Only Sub-Agent Boundary

For an autonomous multi-station agentic developer loop, isolate legacy discovery inside a narrow read-only specialist:

- **Persona:** *Legacy Archaeologist & Seam Mapper* — evidence-first, skeptical of assumptions, focused solely on identifying dependencies, side effects, characterization gaps, and minimal enabling points.
- **Allowed Tools:** Read-only file inspection, AST/symbol queries, read-only `git diff`/`git log`, and running `scripts/check_legacy_seams.py --json`.
- **Forbidden Tools:** File write/edit tools, test skipping/deletion, database mutation, or network egress.
- **Structured Handoff Output:**
  ```json
  {
    "module": "src/legacy_billing.py",
    "verified_side_effects": ["http_request", "db_write"],
    "proposed_seams": [
      {"name": "shipping_client", "enabling_point": "calculate_price(shipping_client=...)"}
    ],
    "characterization_plan": ["Pin domestic/international totals via stubbed shipping_client"],
    "defer_reason": null
  }
  ```
