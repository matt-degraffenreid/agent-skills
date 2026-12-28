---
name: domain-oriented-observability
description: >-
  Portable architectural guidelines and deterministic verifier for
  domain-oriented observability, injectable Domain Probes, structured logging
  and PII hygiene, bounded metric cardinality, QA in Production, and isolated
  synthetic monitoring checks. Use when adding business-level instrumentation
  to domain logic, refactoring noisy telemetry SDK calls into testable Domain
  Probes, auditing log/metric payloads for PII or high-cardinality keys, or
  hardening production synthetic canaries. Do not use for infrastructure host
  monitoring setup, log-aggregator vendor administration, or alert-paging
  on-call rotation schedules.
---

# Domain-Oriented Observability

Instrument what pays the bills without drowning business logic in technical telemetry plumbing. Keep domain modules talking in domain language through injectable **Domain Probes**, test instrumentation cleanly across two focused layers, protect user privacy and time-series cardinality, and isolate production synthetic checks so failures surface fast without corrupting live data.

Read [references/domain-probes-and-qa-in-production.md](references/domain-probes-and-qa-in-production.md) for primary source grounding, `observability.json` schemas, and Before/After Python refactors. Run [scripts/check_domain_observability.py](scripts/check_domain_observability.py) to enforce rules `OBS01`–`OBS06` deterministically.

## 1. Domain Probes & Clean Instrumentation Boundaries (`OBS01`, `OBS05`)

- **Keep domain code free of telemetry plumbing (`OBS01`):** Domain classes should never call raw `print()` or import vendor telemetry SDKs (`datadog`, `ddtrace`, `opentelemetry`, `prometheus_client`, `statsd`, `sentry_sdk`, `newrelic`, `honeycomb`, `beeline`, `opencensus`). Report **Domain Observations** to an injected **Domain Probe** (or typed Announcement publisher) and push SDK wiring into dedicated adapter modules (*Domain-Oriented Observability*).
- **Hide request metadata via partial application:** Inject a scoped probe from an `ObservationContext` factory that pre-binds correlation IDs, principal context, feature-flag buckets, and software version so domain classes stay unaware of transport metadata.
- **Test instrumentation across two focused layers (`OBS05`):**
  1. In domain unit tests, pass a spy Domain Probe and assert that expected Domain Observations fire with the right domain context—never coupling domain tests to log string formats.
  2. In dedicated probe unit tests, exercise every concrete `*Probe`/`*Instrumentation` class directly against spy logger/metric/analytics adapters and register each probe's `module`, `events`, and `tests` in `observability.json`.
- **Retrofit opportunistically:** Introduce Domain Probes in actively changing business hot spots rather than rewriting dormant modules in one pass.

## 2. QA in Production: Structured Logs, Privacy & Cardinality (`OBS02`, `OBS03`, `OBS04`)

- **Track Critical Success Indicators (*QA in Production*):** Pair operational signals with business-outcome telemetry (conversion funnels, delivery counts, Dead Letter Queue metrics) backed by automated tests and Continuous Delivery so production issues become fast learning loops rather than Whack-A-Mole.
- **Emit searchable structured logs (`OBS02`):** Avoid eager f-strings, `.format()`, `%`, or `+` concatenation inside logging calls. Use lazy `%` arguments or structured `extra={...}` payloads with disciplined severity levels (`ERROR`, `WARN`, `INFO`).
- **Protect user privacy and credentials (`OBS03`):** Log only what you genuinely need. Never pass raw passwords, secrets, tokens, API keys, SSNs, card numbers, cookies, or `Authorization` headers into logs, metrics, or probe payloads; substitute redacted placeholders (`"[REDACTED]"`, `"***"`) or safe metadata suffixes (`*_hash`, `*_present`, `*_redacted`, `*_id`, `*_count`).
- **Bound metric label cardinality (`OBS04`):** Keep unique identifiers (`user_id`, `request_id`, `trace_id`, `order_id`, `email`, `ip_address`, `raw_url`, `timestamp`) in structured logs or traces—never as metric label/tag keys. Restrict metric dimensions to bounded enums (`status`, `method`, `region`, `tier`, `route_template`, `error_code`, `outcome`).

## 3. Isolated Synthetic Monitoring Checks (`OBS06`)

- **Extend testability into production safely (*Synthetic Monitoring*):** Run curated Broad Stack, CDC API, or batch synthetic checks regularly to optimize Mean-Time-To-Recovery (MTTR) alongside pre-production suites (never relying on production testing alone).
- **Enforce three canary safety invariants (`OBS06`):**
  1. **Finite positive timeouts:** Every outbound HTTP call and manifest entry must bound `timeout=` / `timeout_seconds > 0`.
  2. **Explicit traffic/state isolation:** Keep checks `read_only: true` or tag mutations with transitive suppression parameters (`excluderequests=true`), custom headers (`X-Synthetic-*`), dedicated test accounts, or deterministic `finally:` cleanup/rollback hooks.
  3. **Explicit outcome verdicts:** Assert concrete post-conditions (`assert`, conditional `raise`, `raise_for_status()`, or boolean status comparison) so silent no-op checks never report false green.

## 4. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_domain_observability.py . --manifest observability.json --tests tests/ --strict --json
python3 -B scripts/check_domain_observability.py . --diff-only --base-ref HEAD --strict --json
```

When `--manifest` is omitted, the CLI auto-discovers `<path>/observability.json` and runs AST checks (`OBS01`–`OBS06`) cleanly even when no manifest exists. Under `--diff-only`, manifest contracts (`OBS05`, `OBS06`) stay manifest-wide while AST rules scope to changed lines and untracked files (using the full discovered test suite for `OBS05` lookups).

## 5. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Domain Observability & Telemetry Auditor* in an autonomous multi-station agentic developer loop.
- **Scope:** Inspects Domain Probe interfaces, structured logging/metric hygiene, PII/cardinality boundaries, and synthetic canary contracts. Holds zero write permissions to silence telemetry, weaken canary assertions or timeouts, disable PII checks, or read production credentials.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `OBS01` Raw `print()` or vendor telemetry SDK import inside domain modules | `W3-MonolithLifecycle` | [scripts/check_domain_observability.py](scripts/check_domain_observability.py) | YES |
| `OBS02` Unstructured f-string/`.format`/`%`/`+` interpolation in logging calls | `W5-AgentHarness` | [scripts/check_domain_observability.py](scripts/check_domain_observability.py) | YES |
| `OBS03` Sensitive PII or credential fields emitted in log/metric/probe payloads | `W1-Contract` | [scripts/check_domain_observability.py](scripts/check_domain_observability.py) | YES |
| `OBS04` High-cardinality dynamic keys passed as metric labels/tags | `W3-MonolithLifecycle` | [scripts/check_domain_observability.py](scripts/check_domain_observability.py) | YES |
| `OBS05` Probe manifest mismatch or concrete probe untested in test suite | `W5-AgentHarness` | [scripts/check_domain_observability.py](scripts/check_domain_observability.py) | YES |
| `OBS06` Synthetic/canary check missing timeout, isolation marker, or verdict | `W2-Parity` | [scripts/check_domain_observability.py](scripts/check_domain_observability.py) | YES |
| Choosing Critical Success Indicators, alert thresholds & pre-prod vs. prod QA balance | `W2-Parity` / `W3` | Prose (Sections 1–3) | — |
