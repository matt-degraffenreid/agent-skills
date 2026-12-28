# Domain Probes, QA in Production & Synthetic Monitoring Reference

Detailed architectural reference, canonical `observability.json` schema, concrete Before/After Python and JSON refactors for rules `OBS01`–`OBS06`, CLI contract, and read-only sub-agent specification for the `domain-oriented-observability` skill.

## 1. Primary Source Grounding

Every principle and enforcement rule in this skill is grounded in three verified primary references:

- **Domain-Oriented Observability** — Pete Hodgson (09 April 2019; serialized 02–09 April 2019): `https://martinfowler.com/articles/domain-oriented-observability.html`
- **QA in Production** — Rouan Wilsenach (04 April 2017): `https://martinfowler.com/articles/qa-in-production.html`
- **Synthetic Monitoring** — Flávia Falé, Serge Gebhardt (25 January 2017): `https://martinfowler.com/bliki/SyntheticMonitoring.html`

## 2. Domain-Oriented Observability & The Domain Probe Pattern

### 2.1 Separating Domain Logic from Technical Telemetry (*Domain-Oriented Observability*)
Observability spans a spectrum from low-level technical signals (CPU, memory, thread counts, garbage collection pauses, disk/network I/O) to high-level business indicators (cart abandonment rate, session duration, payment failure rate). Generic agents often supply technical telemetry automatically, whereas high-value business observability requires custom instrumentation right alongside core domain logic.

Calling logging, metrics, and analytics libraries directly inside domain classes obscures business intent—often leaving only a fraction of a domain method dedicated to business logic while scattering magic strings, SDK imports, and duplicated plumbing throughout the core domain.

A **Domain Probe** resolves this by exposing a high-level instrumentation API expressed in domain semantics. Instead of writing log lines or incrementing raw counters, domain objects report **Domain Observations** (for example, `applying_discount_code`, `discount_code_lookup_failed`, `discount_applied`) to an injected probe. As Hodgson summarizes, a practical rule is that domain classes should never hold direct references to low-level instrumentation systems—only to Domain-Oriented Observability abstractions (`OBS01`).

### 2.2 Testing Observability Without Polluting Domain Logic
Instrumentation is frequently left untested because verifying direct logger, metric, and analytics calls inside domain tests couples tests to fragile message strings and forces repetitive stubbing of unrelated indirect inputs.

Domain Probes split verification into two focused test layers (`OBS05`):
1. **Domain tests** inject a lightweight spy or fake Domain Probe and assert only that the right Domain Observation was reported with the expected domain context—capturing essential observability requirements without coupling to log string formatting or vendor SDKs.
2. **Domain Probe unit tests** exercise the concrete probe class directly by passing domain inputs and verifying that the underlying structured logger, metrics client, and analytics adapter receive the expected payloads, severity levels, and bounded tags.

### 2.3 Execution Context, Partial Application & Alternative Designs
Observability events require contextual metadata (request/correlation IDs, principal/actor identifiers, feature flag buckets, software version, host/process ID, and timestamps), yet core domain objects should stay unaware of request-scoped plumbing.

- **Observation Context & Partial Application:** Use Dependency Injection or a factory (`ObservationContext`) to bind fixed process parameters and dynamic request metadata (such as `request_id`) when constructing a scoped Domain Probe, leaving domain code to supply only domain-specific arguments.
- **Event-Based Observability (Announcements & Monitors):** When one probe would otherwise accumulate plumbing for many telemetry backends, domain objects can publish typed **Announcement** objects through an `observation_announcer`, while specialized **Monitors** (for example, `LoggingMonitor` and `MetricsMonitor`) subscribe independently.
- **Aspect-Oriented Programming (AOP) Caution:** AOP rarely aligns cleanly with Domain Observability granularity (teams often need observations inside specific conditional branches rather than around every method call) and introduces opaque meta-programming that is harder to test than explicit Domain Probes.
- **Opportunistic Retrofitting:** Do not rewrite an entire legacy codebase in one pass; introduce Domain Probes in active hot spots as you modify them for business work.

## 3. QA in Production, PII Privacy & Metric Cardinality

### 3.1 Critical Success Indicators & Production Learning (*QA in Production*)
Traditional pre-production tests verify scenarios you already anticipate, but real users, third-party services, networks, and browsers produce unforeseen failure modes. *QA in Production* pairs operational telemetry with business-outcome monitoring—tracking **Critical Success Indicators** ("the kind of things that pay the bills," such as submitted applications matched against delivered notifications or sudden dips in core conversion flows)—to learn how the live system actually behaves and evolve automated healing and tighter feedback loops.

- **Structured Logging & Severity Discipline (`OBS02`):** Replace unstructured interpolated log strings with structured key-value or JSON fields (`extra={...}` or lazy `%` formatting) and disciplined severity levels (`ERROR`, `WARN`, `INFO`) so forwarded logs remain indexable, searchable, and high signal-to-noise.
- **User Privacy & Credential Hygiene (`OBS03`):** Wilsenach emphasizes keeping user privacy in mind and logging only data genuinely needed. Never emit raw credentials, tokens, payment card details, SSNs, cookies, or `Authorization` headers into logs, metrics, or probe payloads; prefer redacted placeholders or non-sensitive metadata (`*_hash`, `*_present`, `*_id`, `*_count`).
- **Metrics Complementing Logs (`OBS04`):** Use metrics (counters, gauges, histograms) for aggregated trends and Dead Letter Queue alerts, and correlate them with searchable structured logs during investigation. Keep metric labels strictly low-cardinality (`status`, `method`, `region`, `tier`, `route_template`, `error_code`, `outcome`)—never attach unbounded identifiers (`user_id`, `request_id`, `trace_id`, `order_id`, `email`, `ip_address`, `raw_url`, `timestamp`) to time-series label keys.
- **Continuous Delivery Prerequisites & Balance:** Trading brittle broad-stack UI or load tests for production monitoring requires solid automated tests and automated Continuous Delivery deployments so teams can fix issues rapidly without playing Whack-A-Mole. Relying exclusively on production issues for quality is an anti-pattern; balance pre-production verification against the recovery cost of each failure mode.

## 4. Synthetic Monitoring & Production Isolation (*Synthetic Monitoring*)

Synthetic monitoring (also termed *semantic monitoring*, coined by Ryan Murray on the Thoughtworks Technology Radar in late 2012) runs a curated subset of automated tests—Broad Stack / User Journey tests, Consumer-Driven Contract (CDC) API checks, or synthetic batch transactions—against live production on a recurring schedule and feeds outcomes into dashboards and alerting. This shifts operational focus from Mean-Time-Between-Failures (MTBF) toward Mean-Time-To-Recovery (MTTR).

Safe synthetic checks obey three non-negotiable engineering boundaries (`OBS06`):
1. **Bounded Execution (`timeout_seconds` / `timeout=`):** Every outbound network call and manifest check must specify an explicit finite positive timeout so degraded dependencies surface as timely failures rather than stalled probes.
2. **Traffic & State Isolation:** Prefer read-only checks where possible. Whenever a synthetic transaction exercises write paths or visits tracked flows, isolate it cleanly using:
   - A transitive suppression parameter (such as `excluderequests=true`) propagated to downstream services to suppress analytics and third-party scripts;
   - A custom API isolation header (such as `X-Synthetic-Check: true`) or synthetic data tag;
   - Identifiable dedicated test accounts (recognizable prefix/postfix email) paired with deterministic state cleanup or `finally:` rollback hooks.
3. **Explicit Outcome Verdicts:** Every check must assert concrete post-conditions (HTTP status, response payload invariant, UI state, database record, or queue message) or raise on failure so broken business journeys trigger alerts rather than silently returning green.

## 5. Canonical `observability.json` Schema

The CLI auto-discovers `<path>/observability.json` when `--manifest` is omitted, or loads an explicit path via `--manifest`.

```json
{
  "domain_paths": ["src/domain", "src/services"],
  "probe_adapter_paths": ["src/observability"],
  "probes": [
    {
      "name": "ShoppingCartProbe",
      "module": "src/observability/cart_probe.py",
      "events": [
        "applying_discount_code",
        "discount_code_lookup_failed",
        "discount_applied"
      ],
      "tests": [
        "tests/test_cart_probe.py"
      ]
    }
  ],
  "synthetic_checks": [
    {
      "name": "checkout-health",
      "endpoint": "https://api.example.com/v1/health",
      "timeout_seconds": 5,
      "read_only": true,
      "assertions": [
        "status_code == 200",
        "payload.status == ok"
      ]
    },
    {
      "name": "favorites-journey",
      "endpoint": "https://api.example.com/v1/favorites?excluderequests=true",
      "timeout_seconds": 10,
      "read_only": false,
      "synthetic_header": "X-Synthetic-Check: true",
      "cleanup_hook": "DELETE /v1/favorites/{id}",
      "assertions": [
        "favorites_count == 2 after add",
        "favorites_count == 0 after cleanup"
      ]
    }
  ]
}
```

### Schema Validation Boundary (Exit 2 vs. Exit 1)
- **Exit 2 (`INVALID_MANIFEST` / `INVALID_JSON`):** Non-object JSON root, non-standard JSON constants (`NaN`, `Infinity`), non-list or wrong-typed container fields (`domain_paths`, `probe_adapter_paths`, `probes`, `synthetic_checks`), or non-object items inside `probes` / `synthetic_checks`.
- **Exit 1 (`OBS05` / `OBS06` Findings):** Missing/escaping probe `module` or `tests`, undefined probe class or declared `events` method, test file lacking a reference to the probe, missing/non-positive `timeout_seconds`, empty `assertions`, or mutating synthetic check lacking isolation metadata.

## 6. Concrete Before/After Examples (`OBS01`–`OBS06`)

### 6.1 Domain Probe Isolation (`OBS01`)

**Before (Fails `OBS01` — Raw `print` & Vendor SDK Inside Domain Module):**
```python
# src/domain/cart.py
import datadog

class ShoppingCart:
    def apply_discount(self, code: str) -> float:
        print("applying discount", code)
        datadog.statsd.increment("discount.attempt", tags=["env:prod"])
        return 10.0
```

**After (Passes `OBS01` — Injected Domain Probe Interface):**
```python
# src/domain/cart.py
from typing import Protocol

class DiscountProbe(Protocol):
    def applying_discount(self, code: str) -> None: ...
    def discount_applied(self, code: str, amount: float) -> None: ...

class ShoppingCart:
    def __init__(self, probe: DiscountProbe) -> None:
        self._probe = probe

    def apply_discount(self, code: str) -> float:
        self._probe.applying_discount(code)
        amount = 10.0
        self._probe.discount_applied(code, amount)
        return amount
```

### 6.2 Structured Logging Hygiene (`OBS02`)

**Before (Fails `OBS02` — Eager f-string / `.format()` Interpolation):**
```python
logger.info(f"discount applied code={code} amount={amount}")
```

**After (Passes `OBS02` — Lazy `%` Args or Structured `extra`):**
```python
logger.info(
    "discount_applied",
    extra={"discount_code": code, "amount": amount},
)
```

### 6.3 PII & Secret Redaction (`OBS03`)

**Before (Fails `OBS03` — Raw Credentials & Headers in Telemetry):**
```python
logger.warning("auth_failed", extra={"password": user.password, "auth": headers["authorization"]})
```

**After (Passes `OBS03` — Redacted Placeholders & Safe Metadata Suffixes):**
```python
logger.warning(
    "auth_failed",
    extra={
        "password_present": bool(user.password),
        "authorization_header_name": "Authorization",
        "token_hash": token_digest,
    },
)
```

### 6.4 Bounded Metric Label Cardinality (`OBS04`)

**Before (Fails `OBS04` — Unbounded Identifiers as Metric Labels):**
```python
metrics.increment("checkout.completed", tags={"user_id": user_id, "request_id": req_id})
http_counter.labels(order_id=order_id, status="200").inc()
```

**After (Passes `OBS04` — Low-Cardinality Dimensions on Metrics; IDs in Logs):**
```python
metrics.increment("checkout.completed", tags={"tier": tier, "region": region, "outcome": "ok"})
http_counter.labels(route_template="/v1/orders/{id}", status="200").inc()
```

### 6.5 Probe Registry & Concrete Probe Test Coverage (`OBS05`)

**Before (Fails `OBS05`):** Concrete `ShoppingCartProbe` defined in `src/observability/cart_probe.py` with no references in `tests/` or missing declared methods from `observability.json`.

**After (Passes `OBS05`):** Declare `ShoppingCartProbe` with its `module`, `events`, and `tests` in `observability.json`, and add unit tests in `tests/test_cart_probe.py` instantiating `ShoppingCartProbe` with spy logger/metrics adapters and asserting emitted observations.

### 6.6 Safe Synthetic Monitoring Checks (`OBS06`)

**Before (Fails `OBS06` — Missing Timeout, Unisolated `POST`, No Assertion):**
```python
# src/monitoring/synthetic_checkout.py
import requests

def synthetic_create_order() -> None:
    requests.post("https://api.example.com/v1/orders", json={"sku": "BOOK-1"})
```

**After (Passes `OBS06` — Finite Timeout, Isolation Header, Cleanup & Verdict):**
```python
# src/monitoring/synthetic_checkout.py
import requests

def synthetic_create_order() -> None:
    headers = {"X-Synthetic-Check": "true"}
    order_id = None
    try:
        resp = requests.post(
            "https://api.example.com/v1/orders?excluderequests=true",
            headers=headers,
            json={"sku": "BOOK-1"},
            timeout=5,
        )
        assert resp.status_code == 201
        order_id = resp.json()["id"]
    finally:
        if order_id:
            requests.delete(
                f"https://api.example.com/v1/orders/{order_id}",
                headers=headers,
                timeout=5,
            )
```

## 7. CLI Contract & Read-Only Sub-Agent Boundary

### CLI Flags & Exit Codes
- **Invocation:** `python3 -B scripts/check_domain_observability.py <path> [--manifest observability.json] [--tests tests/] [--diff-only] [--base-ref HEAD] [--changed-files a.py,b.py] [--strict] [--json]`
- **Exit `0`:** Zero `ERROR` findings (and zero `WARNING` findings when `--strict` is set).
- **Exit `1`:** One or more `ERROR` findings (or promoted `OBS02`/`OBS05` warnings under `--strict`).
- **Exit `2`:** Fail-closed operational, CLI usage, UTF-8/syntax parse, invalid JSON/manifest container, symlink-escape, or git `--diff-only` error (emits structured JSON on `stdout` when `--json` is passed).

### Conceptual Sub-Agent Specification
- **Persona:** Read-only **Domain Observability & Telemetry Auditor** inside an autonomous multi-station agentic developer loop.
- **Permitted Inputs:** Source ASTs, `observability.json`, test suites, and deterministic JSON output from `check_domain_observability.py`.
- **Hard Guardrails:** Never silence alerts or telemetry, never weaken synthetic assertions or timeouts, never bypass PII redaction or cardinality walls, and never access production secrets or live customer records.
