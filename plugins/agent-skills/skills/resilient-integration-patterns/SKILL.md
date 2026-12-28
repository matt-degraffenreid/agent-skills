---
name: resilient-integration-patterns
description: >-
  Portable architectural guidelines and deterministic gate for resilient
  remote integrations, circuit breakers, explicit timeouts, bounded retries,
  Gateway/Connection encapsulation, bounded resource pools, and Application
  Database isolation. Grounded in Martin Fowler's patterns for distributed
  objects, external service refactoring, circuit breakers, resource pools, and
  database boundaries. Use when auditing outbound HTTP/RPC/subprocess calls,
  designing external service adapters, configuring connection pools or circuit
  breakers, or preventing cross-service database coupling. Do not use for SQL
  DDL migration safety, event-sourcing replay purity, or pure in-process code.
---

# Resilient Integration Patterns

Remote calls across process or network boundaries are orders of magnitude slower than in-process calls and can always hang or fail (*First Law of Distributed Objects*). Treat every external dependency as an explicit resilience boundary: bound timeouts and retries, trip circuit breakers before resources saturate, encapsulate wire schemas behind Gateways, and enforce single-service Application Databases.

Read [references/resilience-gateways-and-db-isolation-guide.md](references/resilience-gateways-and-db-isolation-guide.md) for primary source grounding, canonical `resilience.json` schemas, and Before/After refactors. Run [scripts/check_resilience_boundaries.py](scripts/check_resilience_boundaries.py) to enforce rules `RES01`–`RES06` deterministically.

## 1. Remote Timeouts, Failure Visibility & Anti-Storm Retries (`RES01`, `RES02`, `RES03`)

- **Never treat remote calls as transparent local calls:** Design coarse-grained remote interactions and always attach explicit positive finite `timeout=` bounds (scalar, `(connect, read)` tuple, or finite `httpx.Timeout`) to every outbound HTTP, socket, or subprocess call (`RES01`).
- **Fail visibly, never silently:** Never swallow remote transport exceptions via bare `except:` or broad `except`/`except*` handlers executing `pass`/`continue`/`break`, discarding the error, or assigning/returning `None`/`False`/empty containers (`RES02`). Log structured context, trip or record failures on the circuit breaker, and re-raise or return an explicit degraded fallback.
- **Prevent retry storms:** Reject unbounded `while True` remote retry loops and tight retry loops lacking both exponential backoff/jitter and a circuit-breaker guard (`RES03`). Separate retry loops from fail-fast cursor pagination (`except: log(); raise`) and batch iteration over distinct records.

## 2. External Service Encapsulation: Connection & Gateway (`RES04`)

- **Isolate external Bounded Contexts:** Decompose congealed remote access into four roles (*Refactoring code that accesses external services*): a Humble Object **Connection** for raw transport, a **Gateway** (Anti-Corruption Layer) translating external wire schemas into local domain vocabulary, pure **Domain Objects**, and a **Coordinator**.
- **Keep domain modules wire-free:** Never import `requests`, `httpx`, `urllib.request`, `http.client`, or `aiohttp`, or parse raw `.json()[...]`, `json.loads(resp.text)`, or `.status_code` directly inside domain modules (`RES04`).

## 3. Application Database Isolation & Bounded Resource Pools (`RES05`, `RES06`)

- **Prefer Application Databases over Integration Databases:** Give each autonomous service exclusive write ownership of its tables. Reject cross-service SQL/ORM queries against `foreign_tables` and multi-writer `shared_database_services` (`RES05`). Share data via versioned APIs or read-only reporting replicas (`read_only`, `read_replica`, `migration_exempt`).
- **Cap pools and complete breaker state machines:** Configure every resource pool (`resource_pools[]` and Python pool/executor constructors) with finite `max_connections`/`pool_size` (`max_overflow >= 0`) and acquire timeouts, and declare `failure_threshold`, `reset_timeout_seconds`, and `half_open_max_probes` on every circuit breaker (`RES06`). Set test pool limits to `1` with fail-fast exhaustion to expose resource leaks.

## 4. Deterministic Gate (`W5-AgentHarness`)

```bash
python3 -B scripts/check_resilience_boundaries.py . --manifest resilience.json --strict --json
python3 -B scripts/check_resilience_boundaries.py . --diff-only --base-ref HEAD --strict --json
```

When `--manifest` is omitted, `<path>/resilience.json` is auto-discovered (skipping manifest-only checks cleanly when absent). Under `--diff-only`, manifest checks (`RES05` shared writers, `RES06` pools/breakers) stay active while AST/SQL rules scope to changed hunks and untracked files.

## 5. Scoped Sub-Agent Boundary (Conceptual)

- **Role:** Read-only *Resilience & Integration Boundary Auditor* in an autonomous multi-station agentic developer loop.
- **Scope:** Audits outbound call timeouts, error propagation, retry/breaker guards, Gateway boundaries, resource pool limits, and service database ownership. Holds zero write permissions to weaken timeouts, remove breakers, or grant cross-service table access.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `RES01` Outbound HTTP/socket/subprocess call missing finite `timeout=` | `W3-MonolithLifecycle` | [scripts/check_resilience_boundaries.py](scripts/check_resilience_boundaries.py) | YES |
| `RES02` Bare/broad `except` silently swallowing remote call failures | `W3-MonolithLifecycle` | [scripts/check_resilience_boundaries.py](scripts/check_resilience_boundaries.py) | YES |
| `RES03` Unbounded retry loop or retry loop lacking backoff/jitter & breaker | `W3-MonolithLifecycle` | [scripts/check_resilience_boundaries.py](scripts/check_resilience_boundaries.py) | YES |
| `RES04` External transport import or raw wire JSON/status leaking into domain | `W1-Contract` | [scripts/check_resilience_boundaries.py](scripts/check_resilience_boundaries.py) | YES |
| `RES05` Foreign-table SQL/ORM access or multi-writer Integration Database | `W2-Parity` | [scripts/check_resilience_boundaries.py](scripts/check_resilience_boundaries.py) | YES |
| `RES06` Unbounded resource pool or incomplete circuit breaker config | `W2-Parity` | [scripts/check_resilience_boundaries.py](scripts/check_resilience_boundaries.py) | YES |
| Coarse-grained remote API design, stale-data fallbacks & ops trip/reset controls | `W1-Contract` / `W3` | Prose (Sections 1–3) | — |
