---
name: automated-codemods-and-safe-refactoring
description: >-
  Portable architectural guidelines and deterministic gate for safe
  behavior-preserving refactoring and automated AST codemods. Enforces class
  cohesion budgets, Flag Argument elimination, Data Clump extraction into
  Parameter Objects, Command-Query Separation (CQS), Notification-based
  validation over routine exceptions, codemod idempotency (f(f(x)) == f(x)),
  and strict Refactoring Boundaries (Two Hats). Use when refactoring legacy
  code, decomposing large classes, migrating APIs with codemods, or auditing
  structural diffs. Do not use for greenfield feature design unrelated to
  refactoring, runtime profiling, or generic code formatting.
---

# Automated Codemods and Safe Refactoring

Safe refactoring changes internal structure to make code easier to understand and cheaper to modify **without altering observable behavior** (*Refactoring Boundary*). Separate structural cleanup from feature edits (**Two Hats**), treat code smells as surface heuristics for deeper cohesion issues, automate large-scale API migrations with composable idempotent AST codemods, and verify every transformation deterministically.

Read [references/codemods-and-refactoring-safety-guide.md](references/codemods-and-refactoring-safety-guide.md) for the nine grounded Martin Fowler architecture references, canonical `codemod_manifest.json` schema, and Before/After refactors. Run [scripts/check_refactoring_safety.py](scripts/check_refactoring_safety.py) to enforce rules `REF01`–`REF06` deterministically.

## 1. Cohesion, API Clarity & Validation Discipline (`REF01`–`REF05`)

- **Decompose overgrown classes incrementally (`REF01`):** Keep classes within cohesion budgets (`<= 200` lines, `<= 15` methods, `<= 10` fields). Group cohesive methods, write covering tests for the new collaborator, extract one class at a time, and commit moves/renames separately from logic edits (*This class is too large*).
- **Replace boolean Flag Arguments (`REF02`):** Avoid boolean parameters that branch function control flow (`book(customer, is_premium)`). Split into intention-revealing functions (`book_regular`, `book_premium`) or derive behavior from the domain object (*Flag Argument*). Reserve exemptions for pass-through forwarding, CLI argument parsers, or explicit UI checkbox setters.
- **Extract Data Clumps into Parameter Objects (`REF03`):** Whenever `>= 3` identical parameter names repeat across `>= 3` distinct signatures (excluding polymorphic method overrides and `@overload` stubs), extract them into a cohesive frozen `@dataclass` Value Object (*Data Clump*) and look for behavior to move onto it.
- **Preserve Command-Query Separation (`REF04`):** Keep query methods (`get_*`, `is_*`, `has_*`, `find_*`, `compute_*`, `calculate_*`, `lookup_*`, `read_*`, `fetch_*`, `list_*`, `count_*`) free of observable side effects (`self.*` writes, global/parameter mutations, file/HTTP/DB writes). Allow only local construction and non-observable lazy memoization (`self._cache`/`self._memo*`) (*Command Query Separation*).
- **Use Notification instead of exceptions for routine validation (`REF05`):** Expected input failures are not exceptional; accumulate all independent field validation errors in a `Notification` object instead of raising on the first failed check (*Replacing Throwing Exceptions with Notification*).

## 2. Codemod Idempotency & Refactoring Boundaries (`REF06`)

- **Engineer composable, test-driven AST codemods:** Survey real usage across the codebase first, compose small single-purpose AST transformers (e.g., toggle removal -> dead-helper cleanup -> import pruning), and emit explicit `TODO` comments at ambiguous call sites (*Refactoring with Codemods*).
- **Prove idempotency (`f(f(x)) == f(x)`):** Every declarative rule set, recorded pass artifact, or explicitly verified codemod script must produce byte-identical output on a second application (`pass2 == pass1`). Never auto-execute untrusted `codemod_script` paths from JSON manifests; require explicit `--verify-idempotent --codemod <script>` opt-in confined strictly inside the audited root.
- **Hold the Refactoring Boundary:** Never mix `behavior_changes` or modified test assertions into a structural refactoring commit (`phase: "refactoring"`). Land structural moves with existing assertions untouched, then change behavior in a separate commit (*Workflows of Refactoring*).

## 3. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_refactoring_safety.py . --strict --json
python3 -B scripts/check_refactoring_safety.py . --verify-idempotent --codemod codemods/rename_client.py --json
python3 -B scripts/check_refactoring_safety.py . --diff-only --base-ref HEAD --strict --json
```

When `--manifest` is omitted, the CLI auto-discovers `<path>/codemod_manifest.json` (running AST checks `REF01`–`REF05` cleanly when absent). Under `--diff-only`, AST rules (`REF01`–`REF05`) scope to changed files and changed spans (tracked plus untracked), while `REF06` manifest/idempotency/boundary checks stay active and verify git diffs in Python test files (`tests/`, `test/`, `test_*.py`, `*_test.py`) when `phase == "refactoring"`.

## 4. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Codemod & Refactoring Safety Auditor* inside an autonomous multi-station agentic developer loop.
- **Scope:** Audits class cohesion, Flag Arguments, Data Clumps, CQS, Notification validation, codemod idempotency, and Refactoring Boundaries to recommend minimal behavior-preserving refactors. Holds zero write permissions to apply destructive rewrites, auto-execute untrusted manifest scripts, or alter test assertions inside a refactoring boundary.

## 5. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `REF01` God Class exceeding line, method, or field cohesion thresholds | `W3-MonolithLifecycle` | [scripts/check_refactoring_safety.py](scripts/check_refactoring_safety.py) | YES |
| `REF02` Boolean Flag Argument branching control flow inside a function | `W3-MonolithLifecycle` | [scripts/check_refactoring_safety.py](scripts/check_refactoring_safety.py) | YES |
| `REF03` Maximal Data Clump (`>= 3` params across `>= 3` distinct signatures) | `W1-Contract` | [scripts/check_refactoring_safety.py](scripts/check_refactoring_safety.py) | YES |
| `REF04` Command-Query Separation (`CQS`) mutation inside a query function | `W3-MonolithLifecycle` | [scripts/check_refactoring_safety.py](scripts/check_refactoring_safety.py) | YES |
| `REF05` Validation function raising across `>= 2` `if` checks vs. Notification | `W1-Contract` | [scripts/check_refactoring_safety.py](scripts/check_refactoring_safety.py) | YES |
| `REF06` Non-idempotent codemod or Refactoring Boundary / test-assertion breach | `W5-AgentHarness` | [scripts/check_refactoring_safety.py](scripts/check_refactoring_safety.py) | YES |
| Choosing TDD, Litter-Pickup, Comprehension, or Preparatory refactoring workflow | `W3-MonolithLifecycle` | Prose (Section 2) | — |
| Composing small AST transformers & emitting `TODO`s on ambiguous call sites | `W5-AgentHarness` | Prose (Section 2) | — |
