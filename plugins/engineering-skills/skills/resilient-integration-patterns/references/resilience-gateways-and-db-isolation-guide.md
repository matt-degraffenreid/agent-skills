# Resilience, Gateways, Resource Pools, and Database Isolation Guide

Detailed architectural reference, canonical `resilience.json` schema, Before/After Python and SQL refactors, CLI reference, and primary source grounding for `resilient-integration-patterns` (`RES01`–`RES06`).

---

## 1. Architectural Foundations

### First Law of Distributed Objects: Distribution Is Not Transparent
In *Patterns of Enterprise Application Architecture* (Chapter 7, "Distribution Strategies") and *Microservices and the First Law of Distributed Objects*, Martin Fowler states the First Law of Distributed Object Design: **"don't distribute your objects."**

- **In-process vs. remote calls are fundamentally different:** An in-process function call is fast and fails only due to application logic. A remote call across process or network boundaries is orders of magnitude slower and can always fail or hang because of the network or remote process (*The Fallacies of Distributed Computing*; Waldo et al.'s *A Note on Distributed Computing*).
- **Design coarse-grained remote boundaries:** Fine-grained interfaces work in-process (e.g., 100 separate calls for prices and 100 for availabilities), whereas remote interactions require coarse-grained document exchanges or batched HTTP/messaging calls.
- **Account for distribution as a complexity booster:** Cross-service boundaries push complexity into interconnections, make cross-boundary refactoring harder, and force explicit choices about failure handling, consistency, and availability.

### Circuit Breakers, Timeouts, and Bounded Retries
Popularized by Michael Nygard in *Release It!* and analyzed in Fowler's *Circuit Breaker*, remote calls can hang indefinitely until a timeout triggers. When many concurrent callers wait on an unresponsive supplier, threads, sockets, and connections saturate and trigger cascading failures across upstream systems.

- **Three-state Circuit Breaker lifecycle:**
  1. **Closed:** Calls pass through normally under a finite invocation timeout. Transport/timeout failures increment the failure counter (or error-rate window); normal business errors remain part of regular domain logic rather than tripping the breaker.
  2. **Open:** Once failures reach `failure_threshold`, the breaker trips and immediately rejects subsequent calls without contacting the struggling supplier, preserving local resources and giving the dependency time to recover.
  3. **Half-Open:** After `reset_timeout_seconds` elapses, the breaker admits a strictly bounded number of trial calls (`half_open_max_probes`). If trial probes succeed, the breaker resets to **Closed**; if they fail, it returns to **Open** and restarts the reset timer.
- **Monitoring and explicit client degradation:** Log every breaker state transition, expose live breaker state for operations monitoring, support manual operator trip/reset, and design explicit fallback behavior (failing fast, queueing work such as deferred payment authorization, or returning explicitly labeled stale data) rather than silently swallowing errors.
- **Avoid retry storms:** Unbounded `while True` loops or tight retry loops without exponential backoff, jitter, and a circuit-breaker guard multiply load on a degraded supplier and accelerate cascades.

### Refactoring External Service Access: Connection, Gateway, Domain Object, Coordinator
In *Refactoring code that accesses external services*, Fowler demonstrates separating congealed external-service code through small, behavior-preserving refactorings into four distinct object roles:

1. **Connection (Humble Object):** Encapsulates raw transport, authentication, and network invocation. Returns raw wire payloads (e.g., JSON text) and intentionally holds minimal logic so it stays trivial to stub at the process edge.
2. **Gateway (Anti-Corruption Layer):** Translates the external service's Bounded Context schema into vocabulary meaningful inside the local Bounded Context (coined in *Patterns of Enterprise Application Architecture*). Domain logic never delves into nested wire keys or HTTP status codes. (A **Mapper** variation reverses the dependency so the domain object remains unaware of the gateway.)
3. **Domain Object:** Holds pure business calculations and invariants free of transport imports and external payload shapes.
4. **Coordinator:** Orchestrates local persistence, connection/gateway calls, and domain objects, typically wired via Dependency Injection or a Service Locator.

### Bounded Resource Pools
Expensive resources such as database connections and worker threads are managed through a **Resource Pool** (*Resource Pool*; Pooling pattern in *POSA 3*):

- Clients borrow a resource from the pool and return it upon completion.
- When all pooled resources are busy, the pool either raises an exception, waits with a finite acquire timeout, or grows dynamically **up to a strict maximum size limit** (shrinking idle entries when retention is costly).
- Combining a circuit breaker with a bounded thread pool (such as Netflix's Dependency Command / Hystrix pattern) allows the circuit to trip immediately when the pool saturates.
- **Leak-detection test tactic:** Set the pool limit to `1` in tests and configure exhaustion to fail immediately so any client that forgets to return a connection fails loudly.

### Application Database vs. Integration Database
Fowler draws a sharp architectural boundary between an **Application Database** and an **Integration Database**:

- **Integration Database (Anti-Pattern):** A single database shared as the direct read/write store for multiple applications. Its schema must reconcile competing **Bounded Contexts**, grows complex and overly general, and creates deep cross-team coupling that slows independent evolution.
- **Application Database (Preferred):** A database controlled and accessed exclusively by one autonomous application/service. Its schema stays concise, tailored to its owning team, and safe to evolve via evolutionary database design.
- **Safe cross-service data sharing:** Expose data to peer services through versioned service APIs or events, or publish a dedicated read-only **Reporting Database** / read replica rather than granting direct multi-writer table access.

---

## 2. Canonical `resilience.json` Schema

This minimal manifest satisfies `RES04` (path classification), `RES05` (service ownership), and `RES06` (bounded resource pools and circuit breakers):

```json
{
  "domain_paths": ["src/domain", "src/services"],
  "gateway_paths": ["src/gateways", "src/adapters"],
  "service_ownership": {
    "current_service": "orders-service",
    "owned_tables": ["orders", "order_items"],
    "foreign_tables": {
      "invoices": "billing-service",
      "customers": "crm-service"
    },
    "shared_database_services": [
      {"service": "orders-service", "access": "read_write"},
      {"service": "analytics-reporter", "access": "read_replica"}
    ]
  },
  "resource_pools": [
    {
      "name": "orders_db_pool",
      "max_connections": 20,
      "acquire_timeout_ms": 2000
    },
    {
      "name": "upstream_http_pool",
      "pool_size": 32,
      "timeout_seconds": 3.0
    }
  ],
  "circuit_breakers": [
    {
      "name": "inventory_gateway_breaker",
      "failure_threshold": 5,
      "reset_timeout_seconds": 30.0,
      "half_open_max_probes": 2
    }
  ]
}
```

### Schema Validation Boundary (Exit `2` vs. Exit `1`)
- **Exit `2` (`INVALID_MANIFEST` / `INVALID_JSON`):** Non-UTF-8 bytes, invalid JSON syntax, non-standard JSON constants (`NaN`, `Infinity`), non-object root, wrong container types (`domain_paths`, `gateway_paths`, `service_ownership`, `resource_pools`, `circuit_breakers`), or non-object entries in `resource_pools`/`circuit_breakers`.
- **Exit `1` (`RES05` / `RES06` findings):** Semantic violations inside valid objects (e.g., `> 1` `read_write` service in `shared_database_services`, missing or `<= 0` `max_connections`/`pool_size`, boolean values in numeric fields, missing `half_open_max_probes`).

---

## 3. Rule-by-Rule Before / After Patterns (`RES01`–`RES06`)

### `RES01` — Explicit Finite Timeouts on Outbound Calls (`ERROR`)

**Before (Red):**
```python
import httpx
import requests


def fetch_stock(sku: str) -> dict:
    resp = requests.get(f"https://inventory.example.com/items/{sku}")
    return resp.json()


def fetch_with_client(sku: str) -> dict:
    with httpx.Client(timeout=None) as client:
        return client.get(f"https://inventory.example.com/items/{sku}").json()
```

**After (Green):**
```python
import httpx
import requests


def fetch_stock(sku: str) -> dict:
    resp = requests.get(
        f"https://inventory.example.com/items/{sku}",
        timeout=(2.0, 5.0),
    )
    resp.raise_for_status()
    return resp.json()


def fetch_with_client(sku: str) -> dict:
    timeout = httpx.Timeout(5.0, connect=2.0)
    with httpx.Client(timeout=timeout) as client:
        resp = client.get(f"https://inventory.example.com/items/{sku}")
        resp.raise_for_status()
        return resp.json()
```

### `RES02` — No Silent Failure Swallowing on Remote Calls (`ERROR`)

**Before (Red):**
```python
import requests


def check_credit(account_id: str) -> dict | None:
    try:
        return requests.get(
            f"https://credit.example.com/accounts/{account_id}",
            timeout=3.0,
        ).json()
    except requests.RequestException:
        return None
```

**After (Green):**
```python
import logging
import requests

LOGGER = logging.getLogger(__name__)


def check_credit(account_id: str, breaker) -> dict:
    try:
        resp = requests.get(
            f"https://credit.example.com/accounts/{account_id}",
            timeout=3.0,
        )
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        LOGGER.warning("Credit check failed for account=%s: %s", account_id, exc)
        breaker.record_failure()
        raise
```

### `RES03` — Bounded Retries with Backoff/Jitter or Circuit Breaker (`ERROR`)

**Before (Red — unbounded loop and tight retry loop without backoff/breaker):**
```python
import requests


def poll_forever(url: str):
    while True:
        try:
            return requests.get(url, timeout=2.0)
        except requests.RequestException as exc:
            LOGGER.warning("Retrying: %s", exc)


def tight_retry(url: str):
    for attempt in range(5):
        try:
            return requests.get(url, timeout=2.0)
        except requests.RequestException as exc:
            LOGGER.warning("Attempt %d failed: %s", attempt, exc)
    raise RuntimeError("Upstream unavailable")
```

**After (Green — finite attempts + exponential backoff with jitter + breaker):**
```python
import random
import time
import requests


def resilient_fetch(url: str, breaker, max_attempts: int = 3):
    for attempt in range(max_attempts):
        if not breaker.allow_request():
            raise RuntimeError("Circuit breaker is open")
        try:
            resp = requests.get(url, timeout=2.0)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            breaker.record_failure()
            LOGGER.warning("Attempt %d failed: %s", attempt + 1, exc)
            if attempt + 1 == max_attempts:
                raise
            backoff = (0.25 * (2 ** attempt)) + random.uniform(0.0, 0.1)
            time.sleep(backoff)
```

Note: Batch iteration over distinct records (`for item in items: requests.post(..., timeout=5.0)`) is intentionally exempt from `RES03`.

### `RES04` — Gateway / Adapter Encapsulation (`WARNING`; `ERROR` under `--strict`)

**Before (Red — `src/domain/pricing.py` imports `requests` and reads raw wire JSON):**
```python
import requests


def compute_total(sku: str, quantity: int) -> int:
    resp = requests.get(f"https://catalog.example.com/skus/{sku}", timeout=3.0)
    if resp.status_code != 200:
        raise ValueError("Catalog error")
    unit_cents = resp.json()["pricing"]["unitPriceCents"]
    return unit_cents * quantity
```

**After (Green — `src/gateways/catalog_gateway.py` translates wire payloads; `src/domain/pricing.py` stays pure):**
```python
# src/gateways/catalog_gateway.py
from dataclasses import dataclass
import requests


@dataclass(frozen=True)
class CatalogItem:
    sku: str
    unit_price_cents: int


class CatalogGateway:
    def fetch_item(self, sku: str) -> CatalogItem:
        resp = requests.get(
            f"https://catalog.example.com/skus/{sku}",
            timeout=(2.0, 5.0),
        )
        resp.raise_for_status()
        payload = resp.json()
        return CatalogItem(
            sku=sku,
            unit_price_cents=int(payload["pricing"]["unitPriceCents"]),
        )
```

```python
# src/domain/pricing.py
from gateways.catalog_gateway import CatalogItem


def compute_total(item: CatalogItem, quantity: int) -> int:
    return item.unit_price_cents * quantity
```

### `RES05` — Application Database Isolation (`ERROR`)

**Before (Red — `orders-service` queries `billing-service`'s `invoices` table directly):**
```sql
SELECT o.id, i.amount_cents
FROM orders o
JOIN billing.invoices i ON i.order_id = o.id;
```
Or `shared_database_services: ["orders-service", "billing-service"]` (two `read_write` services).

**After (Green):**
- Keep `orders-service` SQL/ORM queries scoped strictly to `owned_tables` (`orders`, `order_items`).
- Fetch invoice summaries from `billing-service` via a `BillingGateway` HTTP/event API, or mark analytical consumers explicitly as `{"service": "analytics-reporter", "access": "read_replica"}` (exempt modes: `read_only`, `read_replica`, `migration_exempt`).

### `RES06` — Bounded Resource Pools & Complete Circuit Breaker Config (`ERROR`)

**Before (Red):**
```python
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import create_engine

executor = ThreadPoolExecutor(max_workers=None)
engine = create_engine("sqlite:///orders.db", pool_size=0, max_overflow=-1)
```

**After (Green — finite pool limits; `max_overflow=0` is strictly bounded):**
```python
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import create_engine

executor = ThreadPoolExecutor(max_workers=8)
engine = create_engine("sqlite:///orders.db", pool_size=10, max_overflow=0)
```

---

## 4. CLI Reference (`scripts/check_resilience_boundaries.py`)

```bash
# Full repository audit (auto-discovers <path>/resilience.json if present)
python3 -B scripts/check_resilience_boundaries.py . --strict --json

# Explicit manifest (or --config alias) and optional standalone ownership file
python3 -B scripts/check_resilience_boundaries.py src/ --manifest resilience.json --json
python3 -B scripts/check_resilience_boundaries.py src/ --ownership ownership.json --json

# Incremental diff-scoped audit (tracked hunks UNION untracked files)
python3 -B scripts/check_resilience_boundaries.py . --diff-only --base-ref HEAD --strict --json

# Explicit changed-files scoping
python3 -B scripts/check_resilience_boundaries.py . --changed-files src/domain/pricing.py --strict --json
```

| Flag | Purpose |
|---|---|
| `path` | Target file, source directory, or repository root to audit. |
| `--manifest`, `--config` | Path to `resilience.json` (auto-discovered at `<path>/resilience.json` when omitted). |
| `--ownership` | Optional standalone `service_ownership` JSON override for `RES05`. |
| `--diff-only` | Scope AST/SQL rules (`RES01`–`RES06`) to changed hunks and untracked files; manifest-wide `RES05`/`RES06` checks stay active. Fails closed with exit `2` (`NOT_A_GIT_REPO`) outside Git. |
| `--base-ref` | Git base commit/ref for `--diff-only` (default `HEAD`). |
| `--changed-files` | Comma-separated changed files strictly contained inside `path` (overrides git diff discovery). |
| `--strict` | Promotes `WARNING` findings (`RES04`) to `ERROR` (exit `1`). |
| `--json` | Emits structured JSON report (including on exit `2` usage/operational errors) to `stdout`. |

**Exit codes:** `0` passed, `1` one or more `ERROR` findings, `2` fail-closed usage, parse, schema, symlink-escape, or git error.

---

## 5. Primary Martin Fowler Sources (Live-Verified)

1. Martin Fowler, **"Circuit Breaker"** (6 March 2014): https://martinfowler.com/bliki/CircuitBreaker.html — Closed/Open/Half-Open state machine, timeout protection, thread-pool/queue tripping, monitoring alerts, and explicit client failure mitigation.
2. Martin Fowler, **"Refactoring code that accesses external services"** (17 February 2015): https://martinfowler.com/articles/refactoring-external-service.html — Behavior-preserving decomposition into Connection (Humble Object), Gateway (Anti-Corruption Layer), Domain Object, and Coordinator (plus Mapper alternative).
3. Martin Fowler, **"Microservices and the First Law of Distributed Objects"** (13 August 2014): https://martinfowler.com/articles/distributed-objects-microservices.html — Why remote calls cannot be treated transparently like in-process calls, coarse-grained remote boundaries, and distribution as a complexity booster.
4. Martin Fowler, **"Resource Pool"** (29 March 2011): https://martinfowler.com/bliki/ResourcePool.html — Managing expensive connections and threads, hard maximum pool size limits even under dynamic growth, exhaustion strategies, and limit-1 leak detection in tests.
5. Martin Fowler, **"Integration Database"** (25 May 2004; updated 1 July 2015): https://martinfowler.com/bliki/IntegrationDatabase.html — Why multi-application shared databases merge separate Bounded Contexts, create deep schema coupling, and impede evolution.
6. Martin Fowler, **"Application Database"** (3 August 2004): https://martinfowler.com/bliki/ApplicationDatabase.html — Single-application database ownership enabling evolutionary schema changes, with cross-service sharing via published APIs or read-only Reporting Databases.
