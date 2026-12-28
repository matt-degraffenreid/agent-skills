# Slicing & Architecture Reference

Use this checklist when choosing an implementation archetype, defining parallel execution slices, and auditing UI or service deliverables.

## 1. Scale-Adaptive Archetypes

| Archetype | When to Use | Expected Structure |
| :--- | :--- | :--- |
| **`surgical-patch`** | Localized bug fix or small single-module enhancement (`<= 2` files) | Direct domain/adapter edit + focused regression tests |
| **`library-or-pipeline`** | Pure domain computation, parser, CLI, or stateless package | Functional Core (`domain/`) + typed ports + thin CLI/IO shell |
| **`multi-adapter-service`** | HTTP/WS/PubSub worker, microservice, or Terraform + container deploy | Separate domain, typed port interfaces, concrete adapters, config, IaC/packaging |
| **`ui-or-fullstack-slice`** | Frontend views/components paired with backend endpoints | Shared typed contracts + Atomic Design UI + backend/E2E checks |

## 2. Parallel Fan-Out & Fan-In Topology

When splitting an implementation into `>= 2` concurrent slices:
1. **Slice 1 (Foundation Contract & Shared Scaffolding):** Locks shared domain models, typed `Protocol`/`ABC` port interfaces, package manifests (`pyproject.toml`, `package.json`, `requirements.txt`), shared cross-adapter helpers (e.g., auth/ADC providers, retry-after parsers), and shared test fakes (`tests/fakes.py` / `conftest.py` such as fake clocks and fake transports) so parallel shards never duplicate helpers or fakes. Downstream slices list Slice 1 in `after`.
2. **Middle Slices (Parallel Workers):** Each owns strictly disjoint module/adapter paths (`allowed_paths`) with zero file overlap against sibling middle slices, explicitly implements/subclasses its declared port interface, and includes unit/loopback tests covering its `CAP-n` IDs and state-transition matrix rows.
3. **Final Slice (Fan-In Wiring & Integration):** Depends on all parallel middle slices via `after = [...]`, wires runtime dependency injection/entrypoints, enforces SIGTERM/cancellation drain and sync-off-event-loop boundaries, updates deployment/IaC/env examples, and runs an end-to-end integration test over constructor-injected stateful fakes.

## 3. State-Transition & Boundary Matrix (Stateful / `high`-Risk Slices)

Before slicing reducers, orchestrators, auth caches, or streaming workers, tabulate:
- **Temporal & Reordering:** Out-of-order timestamps, snapshot reconciliation vs live events, completed vs active overlapping legs.
- **Concurrent & Late Events:** Updates arriving during in-flight remote calls, retries after exhaustion, or late metadata after terminal state.
- **Transport & Teardown:** Forced token refresh on transient errors (clear stale cache safely), stream EOF/drain, bounded retry budgets, and `<500ms` graceful shutdown.
- **Redaction & Sanitizers:** Secret/PII scrubbing across both double-quoted JSON and single-quoted Python `dict` log formats; synthetic test fixtures that avoid literal real-world PII regex shapes.

## 4. UI & Design Token Checklist (`ui-or-fullstack-slice`)

- Organize UI components using Atomic Design (`atoms` -> `molecules` -> `organisms` -> `templates` -> `pages`).
- Keep tokens (color, typography, spacing, elevation) aligned with the project design spec; verify both light and dark modes where applicable.
- Keep templates accessible (semantic landmarks, contrast, keyboard navigation, ARIA labels) and responsive across desktop and narrow viewports.
- Require component unit specs and XSS/origin/error-state assertions in frontend test coverage.

## 5. Wire, Proto Cardinality & Environment Parity Matrix

Before finalizing the slice graph, cross-check:
- **1:1 Env Parity:** Every env var referenced in code exists identically in `.env.example`, container definitions, IaC variables, and runbook docs; never override reserved runtime env vars (such as `PORT`) or leak test-only extras into runtime requirements.
- **Proto & API Fidelity:** Every external endpoint uses real SDK/proto field names, exact field cardinalities (`repeated` lists and nested messages preserved without scalar-only truncation), typed SDK enum constants, `raise_for_status()`, and explicit finite request timeouts.
- **Brownfield Compatibility:** Shared IaC variables, config schemas, and sibling module contracts remain backward-compatible with existing consumers.
- **Deliverable Hygiene:** Container/deploy artifacts use non-root runtime users, exact build `COPY` targets matching repo paths, and real health/smoke endpoints (never `TODO` or `exit 0` stubs).
