# `tickets.toml` Schema & DAG Invariants Reference

Reference for Stage 2.5 `po-sm-sharding` schema and DAG validation invariants.

## Required `[[entry]]` Schema
```toml
[[entry]]
id = "1"
type = "story"
title = "Scaffold typed contracts, ports, and stateful fakes"
description = "Lock domain models, interfaces.py ports, and tests/fakes.py before parallel adapters."
covers = ["CAP-1"]
risk = "high"
after = []
allowed_paths = ["src/svc/domain/**", "tests/fakes.py", "tests/unit/test_contracts.py"]
protected_paths = [".factory/**", "Makefile", "uv.lock"]
test_cmd = "pytest -q tests/unit/test_contracts.py"
lint_cmd = "ruff check src/svc/domain tests/fakes.py"
api_contracts = []
```

## Required Sharding & DAG Invariants
- **`DAG-01` (`W2-Parity`):** Concurrent (`after`-independent) entries must have disjoint `allowed_paths` (prefix/glob overlap check).
- **`DAG-02` (`W2-Parity`):** Parallel code-producing sinks targeting the same deliverable unit must converge into a downstream fan-in entry.
- **`DAG-03` (`W3-MonolithLifecycle`):** When `>=2` parallel code-producing slices target the same deliverable unit, they must share an upstream prefactor/contract root entry (`after = []`) rather than fanning out with zero shared prerequisite.
- **`TOML-01` (`W1-Contract` / `W4-SpecPolyglot`):** Every `[[entry]]` requires valid `id` (integer string or `[a-z0-9-]`), `covers` (`CAP-n`), `risk` in `{low, medium, high}`, non-empty scoped `allowed_paths` (never `*`/`**`), and non-empty `test_cmd`.
- **`TOML-02` (`W5-AgentHarness`):** Every code-producing `[[entry]]` must populate `lint_cmd` and `protected_paths`.
- **`API-01` (`W1-Contract`):** Any `api_contracts` entry declaring non-ADC OAuth / client-credentials auth must also declare a `/token` or `/oauth/token` exchange endpoint in the slice or its DAG ancestors.
- **`RISK-01` (`W3-MonolithLifecycle`):** Slices with `api_contracts`, `>=3` `allowed_paths`, `>=2` `after` deps, or infra/Terraform paths must set `risk = "high"`.
- **`PY-01` (`W5-AgentHarness`):** Touched lines in test files must not introduce wall-clock `time.sleep(` or unowned `mock.patch` on external I/O/sleep libraries.
