# State-Transition & External Contract Checklist

On-demand reference for `medium` and `high` risk slices in `adversarial-spec-to-tdd`. Load during Phase 1 before writing Red tests.

## 1. Stateful Reducer & Orchestrator Matrix
When modifying reducers, state machines, or async orchestrators, write explicit table rows covering:
- **Multi-leg overlap & fallback ordering:** Distinguish active vs. terminal overlapping legs; when no overlap exists, fall back to the last *connected/answered* leg rather than a cancelled consult leg.
- **Concurrent mutation during in-flight I/O:** Re-read latest state before retrying or retiring a failed patch; re-enqueue concurrent updates without losing retry budget or duplicating already-completed writes.
- **Post-retirement / post-permanent-failure late events:** Ensure late wrap-up or metadata events arriving after retry exhaustion or permanent failure update state cleanly instead of being silently dropped.
- **Authoritative snapshot reconciliation:** Never let an older snapshot timestamp suppress active legs or active-agent broadcasts when reconciling state.

## 2. Auth, Redaction & Wire Contract Invariants
- **Forced-refresh cache invalidation:** Clear cached token and expiry metadata *before* issuing a forced token refresh so a transient `503`/timeout never falls back to a stale token.
- **Structured log redaction:** Redact secret and PII keys in both double-quoted JSON (`"client_secret": "..."`) and single-quoted Python `dict` representations (`{'client_secret': '...'}`).
- **Dynamic synthetic PII fixtures:** Build synthetic PII strings dynamically (e.g., `"-".join(("000", "00", "0000"))`) in unit tests so outbound PII scanners never false-positive on literal patterns.
- **External schema/`.proto` cardinality:** Inspect the compiled schema or installed SDK types before typing pass-through metadata fields; preserve `repeated` list fields rather than narrowing to scalar-only maps.
- **Brownfield shared variable compatibility:** Never widen or alter the accepted format of a shared config/IaC variable without verifying every sibling consumer handles the expanded format.

## 3. Port Conformance & Loopback Checklist
- Every adapter class must explicitly subclass or satisfy the declared port `Protocol`/`ABC` (method names, parameter signatures, and async/sync polarity).
- Network/HTTP/WebSocket adapters must include a hermetic `127.0.0.1:0` loopback test proving happy path, transient retry (`429`/`5xx`), idle survival, and `<500ms` graceful shutdown teardown.

## 4. Default-Value & Option-Registry Parity Sweep
- Whenever a default mode, flag, or budget changes, enumerate and update **all** declaration sites in lockstep before running tests:
  1. Static config files (`config.toml` / YAML / defaults),
  2. Typed config schema dataclasses and config loader fallbacks,
  3. Runtime option registries and normalizer fallback values (`normalize_*(None)`),
  4. Domain/prompt template function default arguments.
- Verify no residual legacy default remains via a scoped search across the module tree before handoff.
