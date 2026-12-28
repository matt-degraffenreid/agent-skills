# Automated Codemods & Safe Refactoring Reference

Detailed refactoring workflow discipline, AST codemod composition and idempotency verification, code-smell triage heuristics, canonical `codemod_manifest.json` schema, Before/After fixes for `REF01`–`REF06`, CLI contract, and read-only sub-agent specification for the `automated-codemods-and-safe-refactoring` skill.

## 1. Primary Source Grounding

Every principle and enforcement rule in this skill is grounded in nine verified primary references:

- **Refactoring with Codemods to Automate API Changes** — Juntao Qiu (22 January 2025): `https://martinfowler.com/articles/codemods-api-refactoring.html`
- **Workflows of Refactoring** — Martin Fowler (8 January 2014): `https://martinfowler.com/articles/workflowsOfRefactoring`
- **Refactoring: This class is too large** — Clare Sudbery (14 April 2020): `https://martinfowler.com/articles/class-too-large.html`
- **Replacing Throwing Exceptions with Notification in Validations** — Martin Fowler (09 December 2014): `https://martinfowler.com/articles/replaceThrowWithNotification.html`
- **Refactoring Boundary** — Martin Fowler (1 September 2004): `https://martinfowler.com/bliki/RefactoringBoundary.html`
- **Code Smell** — Martin Fowler (9 February 2006): `https://martinfowler.com/bliki/CodeSmell.html`
- **Data Clump** — Martin Fowler (5 January 2006): `https://martinfowler.com/bliki/DataClump.html`
- **Flag Argument** — Martin Fowler (23 June 2011): `https://martinfowler.com/bliki/FlagArgument.html`
- **Command Query Separation** — Martin Fowler (5 December 2005): `https://martinfowler.com/bliki/CommandQuerySeparation.html`

## 2. Refactoring Workflows & The Refactoring Boundary

Martin Fowler defines refactoring as a sequence of small, behavior-preserving transformations that make code easier to understand and cheaper to modify **without changing its observable behavior** (*Refactoring Boundary*). Calling a sweeping rewrite or mixed bug fix a "refactoring" is *Refactoring Malapropism*.

### Wearing Two Hats (*Workflows of Refactoring*)
Follow Kent Beck's **Two Hats** discipline: wear either the *adding function* hat or the *refactoring* hat, never both in the same commit or change boundary:
- **TDD Refactoring:** Clean up structure during the third step of red-green-refactor while tests remain green.
- **Litter-Pickup Refactoring:** Leave touched code slightly cleaner without derailing the task.
- **Comprehension Refactoring:** Rename and extract while reading unfamiliar code so insights live in the code rather than your head.
- **Preparatory Refactoring:** Make the upcoming change easy, then make the easy change.
- **Planned & Long-Term Refactoring:** Schedule incremental structural convergence over days or weeks via Branch by Abstraction and automated codemods rather than big-bang rewrites.

### Incremental Decomposition (*Refactoring: This class is too large*)
Clare Sudbery codifies two operational principles when shrinking an overgrown class ("Fits In My Head"):
1. **Always commit moves and renames separately from edits** so version control and reviewers can verify structural invariance cleanly.
2. **Do one thing at a time — Focus:** Rearrange cohesive methods together, analyze dependencies among a cohesive subset, write covering tests for the new collaborator, move methods incrementally, and avoid changing existing assertions during structural moves (`REF06`).

## 3. Codemods: AST Pipelines, Composition & Idempotency

Manual find-and-replace or fragile `sed`/`awk` scripts break down when migrating large or distributed codebases across API changes (*Refactoring with Codemods to Automate API Changes*). A **codemod** automates large-scale transformations in three AST stages: **Parse** source into an AST, **Modify** targeted tree nodes, and **Rewrite** the transformed tree back to source (using tools such as `jscodeshift`, `JavaParser`, `OpenRewrite`, `Hypermod`, or Python `ast`/`libcst` transformers).

### Engineering Codemods Like Production Code
- **Survey usage first & write test-driven codemods:** Inspect repository usage via source search before authoring transforms, write fixture tests covering edge cases upfront, and insert explicit `TODO` comments at ambiguous call sites rather than blindly mangling uncertain code.
- **Leverage standardization tools:** Linters and formatters narrow syntactic variation before a codemod runs, shrinking edge-case surface.
- **Compose small transformers:** Break multi-step migrations (e.g., removing a stale feature toggle, pruning dead helpers, cleaning unused imports) into independent, composable single-purpose transforms that can be unit-tested in isolation.
- **Verify idempotency (`f(f(x)) == f(x)`) (`REF06`):** Applying a codemod twice to any target fixture must produce byte-identical output and exit cleanly. Non-idempotent rules duplicate wrappers, double-rename identifiers, or corrupt partially migrated branches.
- **Explicit trusted-script execution boundary (`REF06`):** Never auto-execute untrusted script paths declared inside `codemod_manifest.json`. Run subprocess idempotency verification strictly when an operator or CI pipeline explicitly passes both `--verify-idempotent` and `--codemod <script>` confined inside the audited repository root.

## 4. Code Smells as Heuristics (`REF01`–`REF05`)

Kent Beck and Martin Fowler emphasize that a **Code Smell** is a quick-to-spot ("sniffable") surface indicator that *usually* signals a deeper structural problem — not an unconditional prohibition (*Code Smell*). Every smell rule in this skill therefore distinguishes genuine structural defects from idiomatic exemptions:

| Smell / Principle | Rule | Core Signal | Legitimate Exemption |
|---|---|---|---|
| **Class Too Large** | `REF01` | Exceeds line (`200`), method (`15`), or field (`10`) cohesion budgets | `Enum`, `TypedDict`, `unittest.TestCase`, or justified `# ref: allow-large -- <reason>` |
| **Flag Argument** | `REF02` | Boolean flag parameter (`: bool`, `= True/False`, or `is_*`/`use_*`/`enable_*`/`with_*`/`skip_*`/`force_*` without non-bool annotation) branching inside the body (`if`, ternary `if/else`, or `match` subject/guard) | `__init__` field storage without branching, pass-through forwarding, CLI entrypoints (`main`, `_parse_args`, `parse_args`), UI checkbox setters (`# ref: allow-flag -- <reason>`) |
| **Data Clump** | `REF03` | Maximal group of `>= 3` identical parameter names repeated across `>= 3` distinct non-test signatures | `@overload` typing stubs, polymorphic method overrides across subclasses/`Protocol`, Parameter Object `__init__` (`@dataclass`, `*Params`, `*Config`, `*Spec`, `*Context`) |
| **Command-Query Separation** | `REF04` | Query (`get_*`, `is_*`, `has_*`, `find_*`, `compute_*`, `calculate_*`, `lookup_*`, `read_*`, `fetch_*`, `list_*`, `count_*`) mutating `self.*`, globals, parameters, files, HTTP, or DB state | Local variable construction (`result.append(...)`), nested helper class `__init__`, non-observable lazy memoization (`self._cache`, `self._memo*`, `@lru_cache`, `@cached_property`), or `# ref: allow-cqs -- <reason>` (e.g., `pop`) |
| **Throw-in-Validation** | `REF05` | Validation function (`validate*`, `check_*_input`, `verify_*_input`) raising `ValueError`/`ValidationError`/`TypeError` across `>= 2` separate `if` checks | Single precondition guard, or collecting all errors in a `Notification` object before returning |

## 5. Canonical `codemod_manifest.json` Schema

The CLI auto-discovers `<path>/codemod_manifest.json` when `--manifest` is omitted and accepts any explicit path via `--manifest`.

```json
{
  "name": "rename-legacy-client",
  "phase": "refactoring",
  "idempotency_verified": true,
  "codemod_script": "codemods/rename_client.py",
  "target_fixtures": ["fixtures/sample_input.py"],
  "rules": [
    {
      "pattern": "\\bold_api\\(",
      "replacement": "new_api("
    }
  ],
  "sample_input": "old_api(1)\n",
  "pass1": "new_api(1)\n",
  "pass2": "new_api(1)\n",
  "refactoring_boundary": {
    "structural_changes": ["src/client.py"],
    "behavior_changes": [],
    "modified_test_assertions": false
  }
}
```

### Field Constraints
- `name` (optional `str`): Human-readable identifier for the codemod or refactoring batch.
- `phase` (optional `str`): Workflow phase (e.g., `"refactoring"`). Under `--diff-only` (git mode), `"refactoring"` additionally checks git diffs in Python test files (`tests/`, `test/`, `test_*.py`, `*_test.py`) for modified test assertion lines (`REF06`).
- `idempotency_verified` (optional `bool`): Must be `true` unless an active `--verify-idempotent` run verifies the codemod cleanly (`REF06`).
- `codemod_script` (optional `str`): Metadata pointer for documentation only — **never auto-executed** by the CLI.
- `target_fixtures` (optional `list[str]`): Repo-relative paths (confined strictly inside the audited root) used to verify declarative `rules` or an explicitly passed `--codemod` script.
- `rules` (optional `list[dict]`): Ordered declarative regex rules (`{"pattern": str, "replacement": str}`); invalid regex syntax fails closed with exit `2` (`INVALID_MANIFEST`).
- `sample_input`, `pass1`, `pass2` (optional `str`) / `pass1_path`, `pass2_path` (optional repo-relative `str`): Inline or file-based pass snapshots; `pass1 != pass2` fails `REF06`.
- `refactoring_boundary` (optional `dict`): Tracks `structural_changes` (`list[str]`), `behavior_changes` (`list[str]`), and `modified_test_assertions` (`bool`). Mixing behavior changes or test-assertion edits into structural refactoring fails `REF06`.

## 6. Concrete Before/After Refactors (`REF01`–`REF06`)

### 6.1 Shrinking a God Class (`REF01`)
**Before (Fails `REF01` — Exceeds Method/Field/Line Budgets):**
```python
class OrderWorkflow:
    """Mixes pricing, file loading, notifications, and ledger persistence."""
    def __init__(self, f1, f2, f3, f4, f5, f6, f7, f8, f9, f10, f11):
        self.f1 = f1
        # ... 11 fields and 18 methods across >200 lines ...
```
**After (Passes `REF01` — Focused Cohesive Collaborators):**
```python
class OrderFileLoader:
    def load_manifest(self, path: str) -> dict[str, str]:
        return {"source": path}

class OrderPricingService:
    def __init__(self, loader: OrderFileLoader, tax_rate: float) -> None:
        self._loader = loader
        self._tax_rate = tax_rate
```

### 6.2 Replacing a Boolean Flag Argument (`REF02`)
**Before (Fails `REF02` — Caller Must Remember Boolean Flag Meaning):**
```python
def book_concert(customer: str, is_premium: bool) -> str:
    if is_premium:
        return f"premium:{customer}"
    return f"regular:{customer}"
```
**After (Passes `REF02` — Separate Intention-Revealing Functions):**
```python
def book_regular_concert(customer: str) -> str:
    return f"regular:{customer}"

def book_premium_concert(customer: str) -> str:
    return f"premium:{customer}"
```

### 6.3 Extracting a Data Clump into a Parameter Object (`REF03`)
**Before (Fails `REF03` — Same 3+ Parameters Across 3+ Signatures):**
```python
def quote_shipping(street: str, city: str, postal_code: str) -> int:
    return len(street) + len(city) + len(postal_code)

def dispatch_parcel(street: str, city: str, postal_code: str) -> str:
    return f"{street}, {city} {postal_code}"

def format_label(street: str, city: str, postal_code: str) -> str:
    return f"{city}-{postal_code}:{street}"
```
**After (Passes `REF03` — Cohesive Frozen `@dataclass` Value Object):**
```python
from dataclasses import dataclass

@dataclass(frozen=True)
class ShippingAddress:
    street: str
    city: str
    postal_code: str

def quote_shipping(address: ShippingAddress) -> int:
    return len(address.street) + len(address.city) + len(address.postal_code)

def dispatch_parcel(address: ShippingAddress) -> str:
    return f"{address.street}, {address.city} {address.postal_code}"

def format_label(address: ShippingAddress) -> str:
    return f"{address.city}-{address.postal_code}:{address.street}"
```

### 6.4 Enforcing Command-Query Separation (`REF04`)
**Before (Fails `REF04` — Query Mutates `self.access_count`):**
```python
class AccountLedger:
    def __init__(self, balance: int) -> None:
        self._balance = balance
        self.access_count = 0

    def get_balance(self) -> int:
        self.access_count += 1
        return self._balance
```
**After (Passes `REF04` — Pure Query + Separate Modifier Command):**
```python
class AccountLedger:
    def __init__(self, balance: int) -> None:
        self._balance = balance
        self.access_count = 0

    def get_balance(self) -> int:
        return self._balance

    def record_balance_view(self) -> None:
        self.access_count += 1
```

### 6.5 Replacing Validation Exceptions with Notification (`REF05`)
**Before (Fails `REF05` — Fails on First Invalid Field):**
```python
def validate_booking(date_str: str | None, seats: int) -> None:
    if not date_str:
        raise ValueError("date is missing")
    if seats < 1:
        raise ValueError("seats must be positive")
```
**After (Passes `REF05` — Accumulates All Independent Failures in a Notification):**
```python
from dataclasses import dataclass, field

@dataclass
class Notification:
    errors: list[str] = field(default_factory=list)

    def add_error(self, message: str) -> None:
        self.errors.append(message)

    def has_errors(self) -> bool:
        return bool(self.errors)

def validate_booking(date_str: str | None, seats: int) -> Notification:
    note = Notification()
    if not date_str:
        note.add_error("date is missing")
    if seats < 1:
        note.add_error("seats must be positive")
    return note
```

### 6.6 Idempotent Codemod & Clean Refactoring Boundary (`REF06`)
**Before (Fails `REF06` — Non-Idempotent Rule Wraps Output on Every Pass):**
```json
{
  "name": "wrap-foo",
  "phase": "refactoring",
  "idempotency_verified": true,
  "rules": [{"pattern": "foo\\(", "replacement": "bar(foo("}],
  "sample_input": "foo(1)\n",
  "refactoring_boundary": {
    "structural_changes": ["src/service.py"],
    "behavior_changes": ["change discount formula"],
    "modified_test_assertions": true
  }
}
```
**After (Passes `REF06` — Idempotent Transform + Pure Structural Boundary):**
```json
{
  "name": "wrap-foo-once",
  "phase": "refactoring",
  "idempotency_verified": true,
  "rules": [{"pattern": "(?<!bar\\()\\bfoo\\(([^)]*)\\)", "replacement": "bar(foo(\\1))"}],
  "sample_input": "foo(1)\n",
  "pass1": "bar(foo(1))\n",
  "pass2": "bar(foo(1))\n",
  "refactoring_boundary": {
    "structural_changes": ["src/service.py"],
    "behavior_changes": [],
    "modified_test_assertions": false
  }
}
```

## 7. Deterministic CLI Contract (`check_refactoring_safety.py`)

```bash
# Full repository audit with strict promotion of warnings to errors
python3 -B scripts/check_refactoring_safety.py . --strict --json

# Custom cohesion thresholds
python3 -B scripts/check_refactoring_safety.py src/ --max-class-lines 150 --max-class-methods 12 --max-class-fields 8 --json

# Explicit trusted-script idempotency verification (confined strictly inside audited root)
python3 -B scripts/check_refactoring_safety.py . --verify-idempotent --codemod codemods/rename_client.py --json

# Diff-scoped AST checks (REF01-REF05) + REF06 manifest & git test-assertion boundary check
python3 -B scripts/check_refactoring_safety.py . --diff-only --base-ref HEAD --strict --json
```

- **Exit `0`:** Zero errors (and zero warnings under `--strict`).
- **Exit `1`:** One or more rule violations (`REF01`–`REF06`), emitted as 6-key findings (`severity`, `code`, `wall`, `path`, `message`, `instruction`).
- **Exit `2`:** Fail-closed operational, threshold, regex/schema, syntax, symlink-escape, codemod-timeout, missing-fixture, or non-git `--diff-only` error (valid JSON on `stdout` whenever `--json` is passed).

## 8. Read-Only Sub-Agent Specification

- **Persona:** *Codemod & Refactoring Safety Auditor* inside an autonomous multi-station agentic developer loop.
- **Permitted Scope:** Inspect source ASTs, `codemod_manifest.json`, diffs, and test fixtures; run `check_refactoring_safety.py` read-only (including isolated temp-directory idempotency verification when explicitly invoked with a trusted `--codemod` script) and propose minimal behavior-preserving refactorings.
- **Hard Boundary:** Zero write permissions to apply destructive in-place rewrites, auto-execute untrusted manifest scripts, weaken cohesion thresholds, or modify test assertions inside a refactoring boundary.
