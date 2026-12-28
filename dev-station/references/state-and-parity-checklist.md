# State-Transition, Boundary & Sibling-Parity Checklist

On-demand reference for `H2`/`H3` Dev shards (stateful reducers, orchestrators, auth/quota caches, config/sentinel parity).

## 1. Stateful Core & External Payload Matrix
Before writing code for any stateful reducer, cache, router, or orchestrator, verify unit tests cover:
- **Explicit `null` vs. Absent Key:** When an external JSON payload sets a health/metadata sub-object explicitly to `None` (e.g., `"backend_health": null`), treat it as unhealthy/unserving rather than silently coercing `None -> {}` and falling through to healthy.
- **Overlap & Fallback Ordering:** Terminal vs. active legs, cancelled transitions preceding subsequent valid events.
- **Cache Invalidation on Forced Refresh:** Clear or invalidate stale cached tokens/entries before calling refresh so transient `5xx`/timeout errors never serve stale credentials.
- **Concurrent Updates During In-Flight RPCs:** Check whether state mutated while an outbound `GET`/`PATCH` was in flight before retiring or overwriting.
- **Post-Retirement Late Events:** Late updates arriving after budget exhaustion or permanent failure must re-arm or log explicitly rather than silently dropping.
- **Non-Scalar Repeated Fields:** Preserve `list`/`repeated` fields when merging external protobuf/JSON payloads; never coerce them through scalar-only filters.

## 2. Sibling Caller & Backward Compatibility Sweep
- **Shared Helper Parameter Sweep:** When adding an optional parameter (e.g., `output_folder`) to a domain helper, grep every caller across `domain/`, `application/`, and `adapters/` and thread the parameter through all of them in the same commit.
- **Canonical Classifier Reuse:** Reuse shared classifiers (e.g., `is_test_file()`) rather than duplicating ad-hoc path substring checks.
- **Candidate Chain & Config Parity:** When retiring or adding runtime endpoints/models or flipping feature defaults, update candidate chains, schemas, loaders, and default tests together.
- **Brownfield Shared Variables & Monoliths (`>500` LOC):** Never widen/narrow shared IaC/config variables incompatibly; scope monolith edits strictly to touched hunks.
