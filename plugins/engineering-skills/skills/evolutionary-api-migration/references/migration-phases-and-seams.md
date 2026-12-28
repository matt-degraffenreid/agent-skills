# Migration Phases, Seams & Deterministic Gate Reference

Detailed playbook, concrete Python before/after refactors, `migration_manifest.json` schema, and CLI contract for the `evolutionary-api-migration` skill.

## 1. Primary Source Grounding

The architecture principles in this skill synthesize five established evolutionary-design references:

- **Strangler Fig** — Martin Fowler (22 August 2024): `https://martinfowler.com/bliki/StranglerFigApplication.html`
- **Patterns of Legacy Displacement** — Ian Cartwright, Rob Horn, James Lewis (05 March 2024): `https://martinfowler.com/articles/patterns-legacy-displacement/`
- **Parallel Change** — Danilo Sato (13 May 2014): `https://martinfowler.com/bliki/ParallelChange.html`
- **Branch By Abstraction** — Martin Fowler (7 January 2014): `https://martinfowler.com/bliki/BranchByAbstraction.html`
- **Refactoring Module Dependencies** — Martin Fowler (13 October 2015): `https://martinfowler.com/articles/refactoring-dependencies.html`

## 2. Phase-by-Phase Migration Playbook

### Phase 1: `expand`
- **Goal:** Introduce the replacement seam, gateway adapter, or parallel interface without breaking any existing consumer.
- **Allowed Edits:** Add new public functions/classes, add optional parameters with default values, add `*args`/`**kwargs`, or introduce `ports/<seam>.py` delegating to the legacy implementation.
- **Exit Gate:** `EVO01`, `EVO02`, `EVO04`, and `EVO05` pass; legacy callers remain completely untouched and passing.

### Phase 2: `migrate`
- **Goal:** Move callers incrementally onto the abstraction seam or expanded signature across small, independently shippable commits.
- **Allowed Edits:** Convert one caller slice at a time to depend only on the seam or new signature; retain rollback capability via `rollback_switch`.
- **Exit Gate:** `EVO01`, `EVO02`, `EVO04`, and `EVO05` pass; zero callers import `replacement_module` directly while `abstraction_seam` is active.

### Phase 3: `divert`
- **Goal:** Execute shadow / parallel runs comparing legacy and replacement outputs, then divert live traffic behind `rollback_switch`.
- **Required Evidence:** An existing parity test file inside `--repo` (`parity_test`) exercising equivalent inputs through both implementations, plus `parity_verified: true` set only after the parity suite passes (`EVO06`).
- **Exit Gate:** `EVO01`, `EVO02`, `EVO04`, `EVO05`, and `EVO06` pass; rollback toggle cleanly reverts traffic on regression.

### Phase 4: `contract`
- **Goal:** Delete legacy modules, deprecated signatures, and transitional toggles once zero active callers remain.
- **Required Evidence:** Repo-wide AST scan confirms zero live references to `legacy_module` or `legacy_symbol` outside `allowed_adapter_paths` (`EVO03`), and parity verification remains recorded (`EVO06`).
- **Exit Gate:** `EVO01`, `EVO03`, `EVO04`, and `EVO06` pass; legacy implementation is removed cleanly.

## 3. Concrete Before/After Seam Refactors

### 3.1 Hexagonal SDK Isolation (`EVO01`)

**Before (Boundary Leak — Domain Imports Vendor SDK Directly):**
```python
# domain/summarizer.py  <-- FAILS EVO01
import vendor_sdk

def summarize_ticket(body: str) -> str:
    client = vendor_sdk.Client()
    return client.complete(prompt=body)
```

**After (Inverted Dependency via Port + Adapter):**
```python
# ports/completion_port.py
from typing import Protocol

class CompletionPort(Protocol):
    def complete(self, prompt: str) -> str: ...

# adapters/vendor_gateway.py  <-- matches allowed_adapter_paths: ["adapters/**"]
import vendor_sdk

class VendorGateway:
    def __init__(self) -> None:
        self._client = vendor_sdk.Client()

    def complete(self, prompt: str) -> str:
        return self._client.complete(prompt=prompt)

# domain/summarizer.py  <-- PASSES EVO01
from ports.completion_port import CompletionPort

def summarize_ticket(body: str, gateway: CompletionPort) -> str:
    return gateway.complete(prompt=body)
```

### 3.2 Branch by Abstraction Seam (`EVO04`)

**Before (Seam Bypass — Caller Mixes Legacy and Replacement Directly):**
```python
# app/checkout.py  <-- FAILS EVO04
import legacy_client
import new_client

def fetch_quote(order_id: str, use_new: bool) -> dict[str, object]:
    if use_new:
        return new_client.fetch_v2(order_id)
    return legacy_client.fetch_v1(order_id)
```

**After (Single Seam Owning Both Suppliers):**
```python
# ports/client_seam.py  <-- auto-exempted as abstraction_seam
import os
import legacy_client
import new_client

def fetch_quote(order_id: str) -> dict[str, object]:
    if os.environ.get("USE_NEW_CLIENT") == "1":
        return new_client.fetch_v2(order_id)
    return legacy_client.fetch_v1(order_id)

# app/checkout.py  <-- PASSES EVO04
from ports.client_seam import fetch_quote
```

### 3.3 Parallel Change Signature Evolution (`EVO02`)

**Breaking (Fails `EVO02` During `expand`/`migrate`):**
```python
# interfaces/v1.py
class BillingClient:
    def __init__(self, endpoint: str) -> None: ...
    def charge(self, account_id: str, *, idempotency_key: str = "") -> bool: ...

# interfaces/v2.py  <-- FAILS EVO02: required param on __init__ + required kwonly
class BillingClient:
    def __init__(self, endpoint: str, region: str) -> None: ...
    def charge(
        self, account_id: str, *, idempotency_key: str = "", currency: str
    ) -> bool: ...
```

**Backward-Compatible Expansion (Passes `EVO02`):**
```python
# interfaces/v2.py  <-- PASSES EVO02: defaults preserve every v1 caller
class BillingClient:
    def __init__(self, endpoint: str, region: str = "us-east") -> None: ...
    def charge(
        self,
        account_id: str,
        *,
        idempotency_key: str = "",
        currency: str = "USD",
    ) -> bool: ...
```

### 3.4 Strangler Fig Parity Proof (`EVO06`)

```python
# tests/test_parity.py  <-- referenced by parity_test inside --repo
import unittest
import legacy_client
import new_client

class ClientParityTest(unittest.TestCase):
    def test_outputs_match_on_golden_inputs(self) -> None:
        for order_id in ("ord-100", "ord-200"):
            self.assertEqual(
                legacy_client.fetch_v1(order_id),
                new_client.fetch_v2(order_id),
            )
```

## 4. `migration_manifest.json` Schema

```json
{
  "isolated_dependencies": [
    {
      "name": "vendor-llm",
      "forbid_imports": ["vendor_sdk"],
      "allowed_adapter_paths": ["adapters/**"]
    }
  ],
  "migrations": [
    {
      "id": "mig-01",
      "phase": "divert",
      "legacy_module": "legacy_client",
      "legacy_symbol": "fetch_v1",
      "replacement_module": "new_client",
      "abstraction_seam": "ports/client_seam.py",
      "allowed_adapter_paths": ["adapters/**"],
      "old_interface": "interfaces/v1.py",
      "new_interface": "interfaces/v2.py",
      "sunset_date": "2027-03-01",
      "rollback_switch": "USE_NEW_CLIENT",
      "parity_test": "tests/test_parity.py",
      "parity_verified": true
    }
  ]
}
```

### Field Rules
- `phase`: Required enum: `expand`, `migrate`, `divert`, or `contract` (any other value exits `2`).
- `forbid_imports`: Matched on dot-prefix boundaries (`vendor_sdk` matches `vendor_sdk` and `vendor_sdk.client`, but not `vendor_sdk_compat`).
- `allowed_adapter_paths`: Portable POSIX globs supporting recursive `**` across Python 3.11+ (`adapters/**` matches both `adapters/a.py` and `adapters/sub/b.py`).
- `abstraction_seam`: File path (`ports/client_seam.py`) or dotted module (`ports.client_seam`); automatically exempted from `EVO04`.
- `sunset_date`: Strict ISO `YYYY-MM-DD` (malformed dates exit `2`); required and must be `>= --today` in `expand`, `migrate`, and `divert`.
- `rollback_switch`: Non-empty feature flag or env toggle name; required in `expand`, `migrate`, and `divert`, and verified to be referenced in non-test production Python code (comments/docstrings alone do not satisfy wiring).
- `parity_test` & `parity_verified`: In `divert` and `contract`, **both** must be satisfied — `parity_test` must resolve strictly inside `--repo` (rejecting `..` traversal or external symlinks) to an existing file **and** `parity_verified` must be boolean `true`.

## 5. Deterministic CLI Contract (`check_migration_boundary.py`)

### Common Invocations
```bash
# Full manifest + repo boundary audit
python3 -B scripts/check_migration_boundary.py \
  --repo . --config migration_manifest.json --strict --json

# Standalone Parallel Change signature check (no manifest required)
python3 -B scripts/check_migration_boundary.py \
  --old-interface interfaces/v1.py --new-interface interfaces/v2.py --json

# Brownfield diff-scoped audit (EVO03, EVO05, EVO06 stay repo/manifest-wide)
python3 -B scripts/check_migration_boundary.py \
  --repo . --config migration_manifest.json --diff-only --base-ref HEAD --strict --json

# Explicit date override for deterministic CI sunset verification
python3 -B scripts/check_migration_boundary.py \
  --repo . --config migration_manifest.json --today 2027-03-01 --strict --json
```

### Exit Codes
- `0`: Passed (`error_count == 0`, and `warning_count == 0` under `--strict`).
- `1`: One or more `ERROR` findings (or `WARNING` findings promoted under `--strict`).
- `2`: Fail-closed CLI usage error, missing `--config` (without both `--old-interface` and `--new-interface`), non-git `--diff-only` without `--changed-files`, invalid JSON/schema/phase/ISO date, missing files, or Python syntax error. When `--json` is passed, exit-2 errors still emit valid JSON to `stdout`.

### Anti-Patterns Rejected by the Gate
1. **Big-Bang Flag Day:** Removing a public parameter, demoting a positional parameter to keyword-only via `*` or `*args`, or adding a required keyword-only / `__init__` parameter before `contract` (`EVO02`).
2. **Premature Deletion:** Flipping to `contract` while untouched callers still import or invoke `legacy_symbol` (`EVO03` stays repo-wide under `--diff-only`).
3. **Seam Bypass:** Importing `replacement_module` directly in callers while `abstraction_seam` is active, or mixing both implementations in a caller (`EVO04`).
4. **Zombie Transitional Architecture:** Leaving `expand`/`migrate`/`divert` active past `sunset_date`, omitting `rollback_switch`, or declaring a dead/unwired `rollback_switch` absent from production code (`EVO05`).
5. **Self-Attested Parity:** Setting `parity_verified: true` without an existing in-repo `parity_test` file, or supplying a `..` path escaping `--repo` (`EVO06`).
