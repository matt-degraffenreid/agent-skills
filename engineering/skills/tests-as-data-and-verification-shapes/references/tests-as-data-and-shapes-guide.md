# Tests as Data & Verification Shapes — Schemas, Patterns & CLI Reference

Concrete declarative test-table schemas (`*.cases.json`), test-shape telemetry manifests (`test_shape.json`), Before/After refactors for rules `TAD01`–`TAD06`, CLI usage and exit-code contracts, and scoped sub-agent boundaries grounded strictly in seven primary articles from Martin Fowler's site.

---

## 1. Architectural Foundations

### Tests as Data in AI-Authored Codebases
In *Tests as data* (Matteo Vaccari, 11 November 2026), interviews with developers using coding agents revealed a recurring trust breakdown: as features evolve, agents refactor both production code and test code simultaneously, often generating heavily mocked unit tests tightly coupled to internal implementation details. Vaccari frames three foundational claims:
1. When AI writes the code, human developers become its **customers**.
2. **Customer tests**—not implementation-coupled developer tests—become the primary functional contract between humans and coding agents.
3. Moving that contract into **test data** (declarative test tables, specification-by-example inputs/expectations, or approved scenarios/logs) rather than sprawling imperative test code makes the contract far easier for humans to review and harder for agents to silently weaken during refactors.

### Coverage Discipline & Eradicating Assertion-Free Tests
- In *Assertion Free Testing* (Martin Fowler, 03 August 2004), Fowler warns that suites with zero assertions can display a proud green bar and even hit 100% code coverage while catching almost nothing beyond accidental runtime crashes (such as null-dereference exceptions).
- In *Test Coverage* (Martin Fowler, 17 April 2012), Fowler emphasizes that coverage is a technical diagnostic for finding **untested code**, never a numeric badge of test quality or a management target—quoting Brian Marick's observation that mandating coverage percentages invites low-value tests written merely to satisfy dashboards. True sufficiency is judged by low escaped production defects and low fear of refactoring.

### Verification Shapes: Pyramid, Honeycomb & Testing Trophy
- In *The Practical Test Pyramid* (Ham Vocke, 26 February 2018), Vocke revisits Mike Cohn's Test Pyramid to advocate automated fast feedback loops: write lots of fast, isolated lower-level tests and keep slow, brittle high-level UI/E2E tests small and selective.
- In *On the Diverse And Fantastical Shapes of Testing* (Martin Fowler, 02 June 2021), Fowler demonstrates that debates between the Test Pyramid and the Honeycomb / Testing Trophy stem largely from overloaded definitions of "unit test". Distinguishing **solitary** (mockist, isolated with test doubles) from **sociable** (classic XP, exercising real collaborators) unit tests dissolves the apparent contradiction: Honeycomb advocates mostly argue against brittle solitary mocks in favor of sociable tests. Regardless of shape label, healthy suites maintain a broad base of fast tests (`unit + subcutaneous + integration`) and keep broad-stack E2E tests bounded.

### Subcutaneous Tests & Humble Objects
- In *Subcutaneous Test* (Martin Fowler, 14 February 2011), Fowler describes functional tests operating directly underneath the presentation layer—faster and far more reliable than UI-driven E2E tests, with one critical risk: any logic left inside the presentation/IO shell escapes subcutaneous coverage.
- In *Humble Object* (Martin Fowler, 29 April 2020; drawing on Michael Feathers and Gerard Meszaros), Fowler resolves that risk by making hard-to-test elements (UI controls, CLI entrypoints, HTTP handlers, I/O wrappers) **humble**: strip branching logic out into pure, friendly collaborators so the thin shell contains only minimal wiring.

---

## 2. Canonical JSON Schemas

### Declarative Test-Data Table (`*.cases.json`)

`audit_test_architecture.py` validates every `*.cases.json` file under `<path>` (`TAD04`). Both a top-level JSON array `[...]` and a wrapped object `{"cases": [...]}` are supported.

Each case object must contain:
- **Identifier:** non-empty unique string under `id` (or `name`).
- **Input key (presence-checked):** `input`, `inputs`, or `given`.
- **Expectation key (presence-checked):** `expected`, `expected_error`, `expect`, or `then`.

Because key presence (`key in case`) is verified rather than Python truthiness, valid falsy boundary values (`0`, `false`, `""`, `null`, `[]`, `{}`) pass cleanly:

```json
{
  "suite": "order-discount-rules",
  "cases": [
    {
      "id": "zero-subtotal-no-discount",
      "input": {"subtotal_cents": 0, "tier": "standard"},
      "expected": 0
    },
    {
      "id": "empty-coupon-returns-false",
      "given": {"subtotal_cents": 2500, "coupon": ""},
      "then": false
    },
    {
      "id": "negative-subtotal-rejected",
      "inputs": {"subtotal_cents": -100, "tier": "vip"},
      "expected_error": "ValueError"
    },
    {
      "id": "no-applied-rules-empty-list",
      "input": {"subtotal_cents": 500, "rules": []},
      "expect": []
    }
  ]
}
```

Bare-array form is equally valid:

```json
[
  {"name": "default-null-fallback", "input": null, "expected": ""},
  {"name": "empty-object-ok", "input": {}, "expected": {}}
]
```

### Verification-Shape Telemetry Manifest (`test_shape.json`)

Auto-discovered at `<path>/test_shape.json` or passed explicitly via `--manifest <path>`. All count fields are non-negative integers; `max_e2e_ratio` defaults to `0.25` and `max_shell_complexity` defaults to `6`:

```json
{
  "unit": 64,
  "subcutaneous": 22,
  "integration": 14,
  "e2e": 6,
  "max_e2e_ratio": 0.25,
  "max_shell_complexity": 6,
  "exempt_paths": [
    "legacy/generated/**"
  ]
}
```

- **Pyramid shape:** `unit: 80, subcutaneous: 10, integration: 10, e2e: 5` -> `fast=100, e2e=5 (4.8%)` -> PASS.
- **Honeycomb / Trophy shape:** `unit: 15, subcutaneous: 30, integration: 55, e2e: 8` -> `fast=100, e2e=8 (7.4%)` -> PASS.
- **Inverted Ice-Cream Cone:** `unit: 5, subcutaneous: 2, integration: 3, e2e: 15` -> `e2e=15 > fast=10 (60.0% > 25%)` -> `TAD05`.

---

## 3. Before / After Patterns (`TAD01`–`TAD06`)

### `TAD01` — Assertion-Free Test Function

**Before (Red — executes code for coverage with zero reachable behavioral assertions):**
```python
def test_calculate_invoice_runs():
    invoice = calculate_invoice(items=[{"sku": "A1", "price": 1200}])
    _ = invoice.total_cents
```

**After (Green — asserts observable outcome or invokes an assertion-bearing helper):**
```python
def _assert_invoice_total(invoice, expected_cents: int) -> None:
    assert invoice.total_cents == expected_cents

def test_calculate_invoice_totals_items():
    invoice = calculate_invoice(items=[{"sku": "A1", "price": 1200}])
    _assert_invoice_total(invoice, 1200)
```

### `TAD02` — Tautological Assertions & Swallowed Failures

**Before (Red — constant-true assertion, self-comparison without calls, or broad `except: pass`):**
```python
def test_discount_green_fake():
    total = apply_discount(1000, pct=10)
    assert True
    assert total == total
    try:
        apply_discount(-5, pct=10)
    except Exception:
        pass
```

**After (Green — verifies real computed expectations, deterministic calls, or narrow expected exceptions):**
```python
class TestDiscountAndDeterminism(unittest.TestCase):
    def test_discount_and_determinism(self):
        self.assertEqual(apply_discount(1000, pct=10), 900)
        # Call-containing determinism check is exempt from TAD02:
        self.assertEqual(run_sim(seed=42), run_sim(seed=42))
        try:
            apply_discount(-5, pct=10)
            self.fail("Expected ValueError for negative subtotal")
        except ValueError:
            pass
```

### `TAD03` — Unowned Skip / XFail & Disabled Test Bodies

**Before (Red — unticketed skip or disabled test body via unconditional `return` / `if False:`):**
```python
@unittest.skip("temporarily broken")
def test_export_csv():
    assert export_csv([]) == ""

def test_disabled_by_return():
    return
    assert parse_price("12.50") == 1250

def test_disabled_by_if_false():
    if False:
        assert parse_price("12.50") == 1250
```

**After (Green — active test, or owned skip carrying a portable ticket ID + >= 10 char explanation):**
```python
@unittest.skip("ISSUE-412: awaiting upstream CSV dialect fix")
def test_export_csv():
    assert export_csv([]) == ""

def test_parse_price():
    assert parse_price("12.50") == 1250
```

### `TAD04` — Declarative Test-Data Table Integrity

**Before (Red — duplicate case IDs, missing expected key, or empty `@pytest.mark.parametrize`):**
```json
{
  "cases": [
    {"id": "dup", "input": 1, "expected": 2},
    {"id": "dup", "input": 2}
  ]
}
```
```python
@pytest.mark.parametrize("raw,expected", [])
def test_normalize(raw, expected):
    assert normalize(raw) == expected
```

**After (Green — unique case IDs, present input/expected keys including falsy values, distinct cases):**
```json
{
  "cases": [
    {"id": "zero-in", "input": 0, "expected": 0},
    {"id": "blank-in", "input": "", "expected": false}
  ]
}
```
```python
@pytest.mark.parametrize("raw,expected", [("A ", "a"), ("", "")])
def test_normalize(raw, expected):
    assert normalize(raw) == expected
```

### `TAD05` — Inverted Test Pyramid / Excessive E2E Ratio

**Before (Warning / Error under `--strict` — broad-stack E2E tests outnumber fast tests):**
```json
{"unit": 2, "subcutaneous": 0, "integration": 1, "e2e": 8}
```

**After (Green — push behavioral permutations down into fast unit/subcutaneous tables; keep E2E thin):**
```json
{"unit": 30, "subcutaneous": 12, "integration": 6, "e2e": 3}
```

### `TAD06` — Non-Humble Shell vs. Humble Object + Pure Core

**Before (Warning / Error under `--strict` — `src/cli.py` mixes `print`/`requests.post` with complexity > 6):**
```python
# src/cli.py
def run_checkout(order: dict[str, object]) -> int:
    if not order:
        print("empty order")
        return 1
    total = 0
    for item in order.get("items", []):
        if item.get("price", 0) < 0:
            print("invalid price")
            return 1
        if item.get("taxable") and not order.get("tax_exempt"):
            total += int(item["price"] * 1.08)
        elif item.get("discount"):
            total += int(item["price"] * 0.9)
        else:
            total += int(item["price"])
    requests.post("https://billing.example.com/charge", json={"total": total})
    print(f"charged {total}")
    return 0
```

**After (Green — branching lives in pure `src/pricing.py`; `src/cli.py` stays a Humble Object with complexity <= 6):**
```python
# src/pricing.py (pure domain core — zero I/O, testable via *.cases.json)
def compute_checkout_total(order: dict[str, object]) -> int:
    ...

# src/cli.py (Humble Object shell — McCabe complexity 2 <= 6)
def run_checkout(order: dict[str, object]) -> int:
    if not order:
        print("empty order")
        return 1
    total = compute_checkout_total(order)
    requests.post("https://billing.example.com/charge", json={"total": total})
    print(f"charged {total}")
    return 0
```

---

## 4. CLI Usage, Scoping & Exit Codes (`scripts/audit_test_architecture.py`)

```bash
python3 -B scripts/audit_test_architecture.py <path> \
  [--manifest <test_shape.json>] \
  [--src <src_dir>] \
  [--diff-only] [--base-ref HEAD] [--changed-files <csv>] \
  [--strict] [--json]
```

### Scoping Semantics
- **`<path>`:** Test file, test directory, or repository root (`TAD01`–`TAD04` on `test_*.py`, `*_test.py`, `*.cases.json`; `TAD05` via `test_shape.json` or full test tree; `TAD06` on non-test shell modules when `--src` is omitted).
- **`--src <src_dir>`:** Explicit production source root audited for `TAD06` Humble Object violations.
- **`--diff-only` & `--changed-files` Union Mapping:**
  - `TAD01`–`TAD04` and `TAD06` are diff-scoped (AST span intersection for `.py`; full-file validation for touched `*.cases.json`).
  - `TAD05` always evaluates the **full test tree or manifest** so a small diff adding E2E tests inside a large fast suite never triggers a false inverted-pyramid alert.
  - Under `--diff-only`, every audited root (`<path>`, plus `--src` if passed) must reside inside a git working tree (else fail closed with exit `2`).
  - Under `--changed-files <csv>`, every entry must exist and resolve inside `<path>` OR `--src` (else fail closed with exit `2`).

### Exit Codes
- **`0`:** Passed (`error_count == 0`, and `warning_count == 0` under `--strict`).
- **`1`:** Rule violation(s) found (`TAD01`–`TAD04` default `ERROR`; `TAD05`–`TAD06` default `WARNING`, promoted to `ERROR` by `--strict`).
- **`2`:** Fail-closed runtime or structural error (CLI usage error, missing `<path>`/`--manifest`/`--src`, non-UTF-8 file, Python `SyntaxError`, invalid JSON or `NaN`/`Infinity`, structural schema corruption in `test_shape.json` or `*.cases.json`, symlink escape, `--diff-only` outside git, invalid `--base-ref`, or invalid/escaping `--changed-files`). When `--json` is passed, exit-2 payloads emit structured JSON to `stdout`.

---

## 5. Scoped Sub-Agent Persona Specification

```text
Role: Verification Shape & Test-Data Auditor (Read-Only Specialist)
Inputs: audit_test_architecture.py JSON report, *.cases.json tables, test_shape.json, shell modules
Allowed Tools: Read-only file inspection and running audit_test_architecture.py
Forbidden Actions: Editing tests to weaken assertions, adding unticketed skips,
  deleting failing rows from *.cases.json, raising max_shell_complexity/max_e2e_ratio
  without architectural justification, or mutating production source files
Output Contract: Compact list of (rule, path, root_cause, recommended_refactor) items
```

---

## 6. Primary Sources (Verified)

| Title | Author(s) | Published | URL |
|---|---|---|---|
| Tests as data | Matteo Vaccari | 11 November 2026 | https://martinfowler.com/articles/tests-as-data.html |
| The Practical Test Pyramid | Ham Vocke | 26 February 2018 | https://martinfowler.com/articles/practical-test-pyramid.html |
| On the Diverse And Fantastical Shapes of Testing | Martin Fowler | 02 June 2021 | https://martinfowler.com/articles/2021-test-shapes.html |
| Assertion Free Testing | Martin Fowler | 03 August 2004 | https://martinfowler.com/bliki/AssertionFreeTesting.html |
| Subcutaneous Test | Martin Fowler | 14 February 2011 | https://martinfowler.com/bliki/SubcutaneousTest.html |
| Humble Object | Martin Fowler | 29 April 2020 | https://martinfowler.com/bliki/HumbleObject.html |
| Test Coverage | Martin Fowler | 17 April 2012 | https://martinfowler.com/bliki/TestCoverage.html |
