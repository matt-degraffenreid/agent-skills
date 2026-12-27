---
name: event-driven-and-cqrs-boundaries
description: >-
  Portable architectural guidelines and deterministic gate for event-driven
  pattern boundaries, CQRS command/query separation, pure Event Sourcing
  projections, Eager Read Derivation, and append-only Bitemporal History.
  Prevents conflating Event Notification, Event-Carried State Transfer (ECST),
  Event Sourcing, and CQRS, and blocks passive-aggressive commands, impure
  replay reducers, mutating query handlers, and overwritten temporal history.
  Use when designing event catalogs, domain event schemas, CQRS read/write
  handlers, Event Sourcing projections, or bitemporal audit models. Do not use
  for broker operations, Kafka/PubSub infrastructure sizing, or SQL DDL tuning.
---

# Event-Driven and CQRS Boundaries

"Event-driven" conflates four distinct patterns—**Event Notification**, **Event-Carried State Transfer (ECST)**, **Event Sourcing**, and **CQRS**—each with different coupling, consistency, and complexity trade-offs. Separate those contracts explicitly, keep domain events as immutable past-tense facts, keep read handlers and replay projections pure, and preserve append-only record history whenever retroactive corrections occur.

Read [references/event-driven-cqrs-and-bitemporal-guide.md](references/event-driven-cqrs-and-bitemporal-guide.md) for the five primary Martin Fowler architecture essays, the canonical `event_catalog.json` schema, and Red-to-Green patterns. Run [scripts/check_event_architecture.py](scripts/check_event_architecture.py) to enforce rules `EVT01`–`EVT06` deterministically.

## 1. Event Taxonomy, Immutable Envelopes & Past-Tense Facts (`EVT01`, `EVT02`, `EVT05`)

- **Standardize immutable event envelopes (`EVT01`):** Require all five immutable metadata fields (`event_id`, `event_type`, `schema_version`, `occurred_at`, `correlation_id`) in `event_catalog.json` and every Python `*EventEnvelope` class, paired with a strict SemVer (`X.Y.Z`) or positive integer (`>= 1`) `schema_version`.
- **Ban passive-aggressive commands (`EVT02`):** Commands direct a specific receiver to act; domain events broadcast an immutable past-tense fact. Never name events with imperative command verbs (`CreateOrderEvent`, `OrderCreateEvent`, `order.create`, `ProcessPaymentEvent`) and annotate every Python domain `*Event` dataclass with `@dataclass(frozen=True)`.
- **Keep Event Notification and ECST contracts explicit (`EVT05`):** Classify every catalog event as `notification`, `ecst`, `event_sourcing`, or `cqrs`. Require `ecst` events to carry real state snapshots (`>= 2` `payload_fields` with `>= 1` non-`*_id` state attribute) so consumers avoid source callbacks, and require `notification` events to declare an explicit `callback_endpoint` or `source_query_api`.

## 2. CQRS Boundaries & Eager Read Derivation (`EVT03`)

- **Enforce strict read purity on query paths (`EVT03`):** Never execute SQL writes (`INSERT`/`UPDATE`/`DELETE`/DDL), repository/session mutations (`.save`, `.insert`, `.delete`, `.commit`, `.upsert`, or DB `.update`/`.add`), event emissions (`.publish`, `.emit`, `.dispatch`, `.append_event`, `.send_event`), or mutating HTTP calls inside `*QueryHandler`, `*QueryService`, `*ReadModel`, or `get_*`/`list_*`/`find_*`/`query_*`/`handle_*_query` callables.
- **Apply CQRS selectively with Eager Read Derivation:** Scope CQRS only to specific *Bounded Contexts* with real write/read model divergence or asymmetric scale. Where updates run validations, consequences, and read derivations to feed shape-matched *Reporting Databases*, make the eventual-consistency window explicit; for CRUD-aligned domains with a few heavy queries, prefer a standalone *Reporting Database* over full CQRS.

## 3. Pure Event Sourcing Replay & Bitemporal History (`EVT04`, `EVT06`)

- **Keep Event Sourcing projections deterministic (`EVT04`):** Event Sourcing does not require asynchrony, and replay fails whenever reducers depend on live state outside the event log. Forbid wall-clock calls (`time.time`, `datetime.now`, `date.today`), randomness (`random.*`, `uuid.uuid4`, `secrets.*`, `os.urandom`), environment reads (`os.getenv`, `os.environ`), and outbound network/HTTP/process/filesystem I/O inside `apply*`/`reduce*`/`project*`/`replay*`/`fold_events`/`rebuild_state` and `*Projection`/`*Reducer`/`*Aggregate` `on_*`/`when_*` handlers.
- **Separate actual time from append-only record time (`EVT06`):** When past actions depend on retroactively corrected facts, model both **actual/valid time** (`effective_at`, `valid_from`) and **record/transaction time** (`recorded_at`, `system_time`) as distinct fields with `append_only: true`, `mutable_overwrite: false`, and `@dataclass(frozen=True)` on `*Bitemporal*`/`*HistoryRecord*`/`*TemporalRecord*` classes. Avoid bitemporality where retroactive edits are disallowed or captured in action snapshots.

## 4. Deterministic Verification Workflow

```bash
# Audit Python source + auto-discovered event_catalog.json
python3 -B scripts/check_event_architecture.py . --strict --json

# Audit with an explicit catalog path
python3 -B scripts/check_event_architecture.py src/ --catalog event_catalog.json --strict --json

# Diff-scoped AST check (catalog checks stay active; fails closed outside git)
python3 -B scripts/check_event_architecture.py . --diff-only --base-ref HEAD --strict --json
```

## 5. Scoped Sub-Agent Boundary (Conceptual)

When delegating architecture reviews inside an autonomous multi-station agentic developer loop, restrict the specialist to a read-only **Event & CQRS Boundary Auditor**:
- **Scope & tools:** Inspect `event_catalog.json`, domain event envelopes, CQRS read/write separation, projection replay purity, and bitemporal schema contracts.
- **Hard boundary:** Hold zero write permissions to weaken event schemas, add side-effecting callbacks to projections or query handlers, or overwrite historical bitemporal records.

## 6. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `EVT01` Missing immutable envelope metadata or invalid `schema_version` | `W1-Contract` | [scripts/check_event_architecture.py](scripts/check_event_architecture.py) | YES |
| `EVT02` Imperative command-verb event name or mutable `@dataclass` `*Event` | `W1-Contract` | [scripts/check_event_architecture.py](scripts/check_event_architecture.py) | YES |
| `EVT03` CQRS query handler executing SQL/repo/HTTP writes or event emissions | `W3-MonolithLifecycle` | [scripts/check_event_architecture.py](scripts/check_event_architecture.py) | YES |
| `EVT04` Impure Event Sourcing projection/reducer (clock, randomness, or I/O) | `W3-MonolithLifecycle` | [scripts/check_event_architecture.py](scripts/check_event_architecture.py) | YES |
| `EVT05` Conflated Event Notification vs. ECST contract in `event_catalog.json` | `W2-Parity` | [scripts/check_event_architecture.py](scripts/check_event_architecture.py) | YES |
| `EVT06` Conflated actual/record time or mutable overwrite on bitemporal model | `W1-Contract` | [scripts/check_event_architecture.py](scripts/check_event_architecture.py) | YES |
| Bounded-Context CQRS scoping vs. Reporting Database & async read-after-write UX | `W3-MonolithLifecycle` | Prose (Section 2) | — |
| Retroactive compensating actions, Parallel Models & when to skip bitemporality | `W2-Parity` | Prose (Section 3) | — |
