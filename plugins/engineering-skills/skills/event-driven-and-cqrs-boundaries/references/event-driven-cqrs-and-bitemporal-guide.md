# Event-Driven, CQRS & Bitemporal Architecture Guide

Primary architectural reference, canonical `event_catalog.json` schema, and Red-to-Green examples for `event-driven-and-cqrs-boundaries` (`EVT01`–`EVT06`). Every principle below is grounded strictly in Martin Fowler's five primary essays listed in Section 6.

---

## 1. Four Distinct "Event-Driven" Patterns (Do Not Conflate Them)

Teams routinely praise or condemn "event-driven architecture" while talking past one another about four distinct patterns (*What do you mean by "Event-Driven"?*, Martin Fowler, 07 February 2017):

| Pattern | Core Mechanism | State Ownership & Coupling | Asynchrony Required? | Primary Trap |
|---|---|---|---|---|
| **Event Notification** | Source broadcasts a minimal message announcing a domain change (often just an ID and a link back to query details). Source does not care about direct responses. | Very loose coupling; consumer calls back to source when it needs full details. | Commonly async, not mandatory. | Implicit, hard-to-debug multi-step flows visible only in live telemetry; **passive-aggressive commands** (styling a required action request as an event). |
| **Event-Carried State Transfer (ECST)** | Events include the changed state details so consumers maintain a local copy and perform work without calling the source system. | Trades storage/copy proliferation and receiver state maintenance for higher resilience (survives source outage), lower latency, and reduced source query load. | Commonly async. | Declaring ECST while shipping only IDs (forcing hidden callbacks) or failing to govern receiver state freshness. |
| **Event Sourcing** | Every state mutation is appended as an event to an event log (the principal source of truth); working application state is derived by replaying events, optionally accelerated with periodic snapshots (analogous to version-control commits and working copies). | Event store is authoritative; working copies can be rebuilt, discarded, or kept in memory (*Memory Image*). | **No** — commits can be completely synchronous (as in local Git commits). | Replaying events that trigger or depend on external non-event systems (duplicate downstream updates, missing past external state), unmanaged schema evolution, and mixing working-copy derivation with domain logic. |
| **CQRS** | Splits one conceptual model into separate models for updates (**Command**) and display (**Query**). Strictly independent of events, though often paired with them. | Separate object models (sharing a database or backed by a real-time *Reporting Database*). | **No** — independent of messaging transport. | Applying CQRS across an entire CRUD-aligned system instead of a targeted *Bounded Context*, doubling maintenance cost without domain or scaling payoff. |

---

## 2. Domain Events vs. Commands, Event Anatomy & Replay Purity

From *Focusing on Events* (Martin Fowler, 25 January 2006):

- **Events vs. Commands (`EVT02`):** A *command* encapsulates an imperative request directed at a specific receiver ("do X"). A *domain event* broadcasts an immutable past-tense fact announcing that something has already happened in the domain ("Y happened"). Naming shapes system boundaries—using imperative command verbs (`CreateOrderEvent`, `order.create`) hides passive-aggressive commands inside an event stream.
- **Immutable Source Data vs. Processing Data (`EVT01`, `EVT02`):** Separate an event's immutable *source data* (what happened) from *processing data* (what a handler did with it). Never mutate source events in place; wrap events in an immutable envelope carrying `event_id`, `event_type`, `schema_version`, `occurred_at`, and `correlation_id`, and freeze Python event dataclasses with `@dataclass(frozen=True)`.
- **Two Distinct Time Points (`EVT06`):** Every domain event naturally carries two time points—the time the event *occurred* in the world (**actual time**) and the time the system *noticed* it (**record time**).
- **Parallel Models, Retroactive Events & Pure Replay (`EVT04`):** Because Event Sourcing rebuilds application state entirely from the event log, teams can construct *Parallel Models* (historic states or alternative what-if branches) and correct erroneous immutable source events via *Retroactive Events*. Replay breaks immediately if projection/reducer functions (`apply*`, `reduce*`, `project*`, `replay*`, `on_*`, `when_*`) read live wall-clock time (`time.time()`, `datetime.now()`), generate random values (`random.*`, `uuid.uuid4()`), or invoke outbound network/filesystem I/O. Keep projections strictly pure and isolate external side effects in asynchronous reaction handlers outside replay.
- **Selective Scope & Dispatch:** Event Sourcing does not need to cover an entire system—it is most often applied selectively to high-audit subdomains such as accounting. Where event-to-performer matching depends on temporal business rules, an *Agreement Dispatcher* delegates through contract/policy relationships rather than embedding branching logic inside a monolithic router.

---

## 3. CQRS Boundaries & Eager Read Derivation

From *CQRS* (Martin Fowler, 14 July 2011) and *Eager Read Derivation* (Martin Fowler, 10 February 2009):

- **Command-Query Responsibility Segregation (`EVT03`):** Echoing *Command-Query Separation*, CQRS separates update-side Command models from display-side Query models. Query handlers (`*QueryHandler`, `*QueryService`, `*ReadModel`, `get_*`, `list_*`, `find_*`, `query_*`, `handle_*_query`) MUST remain strictly read-only—never executing SQL `INSERT`/`UPDATE`/`DELETE`/DDL, invoking repository/session writes, mutating external services over HTTP, or emitting domain events.
- **Validations, Consequences & Derivations:** Domain logic falls into three buckets:
  1. *Validations:* Checking that incoming updates satisfy invariants.
  2. *Consequences:* Initiating state changes triggered by an update.
  3. *Derivations:* Computing display values from recorded facts (for example, resolving a paternal grandfather from parent-child birth records).
- **Eager Read Derivation:** Instead of running derivation logic lazily on every read request, the write-side domain model runs validations, consequences, and read derivations during update processing and publishes update messages that populate shape-matched *Reporting Databases*. Read requests then serve directly from those reporting tables with zero domain logic. When driven by asynchronous messages, eager derivation is *eventually consistent*—accepting a brief read-after-write inconsistency window in exchange for scalability and availability.
- **When NOT to Use CQRS:** Fowler emphasizes that CQRS is appropriate for the minority of domains with genuine write/read model mismatch or extreme read/write load asymmetry, and MUST be scoped to individual *Bounded Contexts* rather than applied globally. For CRUD-aligned domains that only have a few demanding analytical queries, offload those queries to a *Reporting Database* without splitting the entire application into CQRS.

---

## 4. Bitemporal History & Append-Only Record Time

From *Bitemporal History* (Martin Fowler, 07 April 2021):

- **Two Orthogonal Time Dimensions (`EVT06`):** Linear history fails whenever retroactive updates arrive after past actions were taken (for example, running February 25 payroll at $6,000, learning on March 15 of a February 15 raise to $6,500, and receiving an April 5 correction to $6,400). Bitemporal modeling separates:
  - **Actual history** (also called *valid* or *effective* time in Richard Snodgrass's work and SQL:2011): what the fact was at a given point in the world.
  - **Record history** (also called *transaction* time): what the system believed actual history was at a given point in record time (`salaryAt(actualDate, recordDate)`).
- **Append-Only Record History (`EVT06`):** While retroactive corrections revise actual history, **record history is strictly append-only**—never overwrite what the system previously recorded. Layering an append-only record history over actual history preserves a complete audit trail of how knowledge changed over time.
- **Perspectives:** Generalizing `(agent/department, record date range)` into a *perspective* models different departments learning facts at different times (e.g., HR vs. Payroll) as well as alternative forecast or budget scenarios.
- **When to Avoid Bitemporality:** Bitemporal history adds significant conceptual and storage complexity. Avoid it when retroactive changes can be disallowed (forcing actual time to equal record time upon receipt) or when invariant past actions capture their own input snapshots (for example, storing the paid salary rate directly on each payroll statement).
- **Storage Options:** Either store explicit bitemporal date-range rows `(record_start, record_end, actual_start, actual_end, value)` or use **bitemporal Event Sourcing** where every immutable event carries both `actual` and `record` timestamps and projections materialize simpler current-actual views for consumers that do not need full bitemporality. Note that bitemporal history tracks changing facts, whereas downstream compensating actions (such as back-pay adjustments or tax recalculations) require additional mechanisms such as *Parallel Models*.

---

## 5. Canonical `event_catalog.json` Schema & Red -> Green Examples

### Complete Passing `event_catalog.json`

```json
{
  "envelope_fields": [
    "event_id",
    "event_type",
    "schema_version",
    "occurred_at",
    "correlation_id"
  ],
  "events": [
    {
      "event_type": "order.placed",
      "pattern": "notification",
      "schema_version": "1.0.0",
      "callback_endpoint": "https://orders.example.com/v1/orders/{order_id}"
    },
    {
      "event_type": "CustomerAddressChanged",
      "pattern": "ecst",
      "schema_version": 2,
      "payload_fields": ["customer_id", "postal_code", "street_address", "country_code"]
    },
    {
      "event_type": "LedgerEntryRecorded",
      "pattern": "event_sourcing",
      "schema_version": "1.2.0"
    },
    {
      "event_type": "OrderSummaryProjected",
      "pattern": "cqrs",
      "schema_version": "1.0.0"
    }
  ],
  "temporal_models": [
    {
      "name": "EmployeeSalaryHistory",
      "bitemporal": true,
      "actual_time_field": "effective_at",
      "record_time_field": "recorded_at",
      "append_only": true,
      "mutable_overwrite": false
    }
  ]
}
```

### Rule-by-Rule Red -> Green Patterns (`EVT01`–`EVT06`)

- **`EVT01` (Envelope Metadata & Schema Version):**
  - *Red:* `class OrderEventEnvelope:` omits `correlation_id`, or catalog event uses `"schema_version": "v1"` or `0`.
  - *Green:* Envelope declares all five immutable fields (`event_id`, `event_type`, `schema_version`, `occurred_at`, `correlation_id`) and strict SemVer (`"1.0.0"`) or positive integer (`1`).
- **`EVT02` (Past-Tense Naming & Frozen Immutability):**
  - *Red:* `"event_type": "order.create"`, `class ProcessPaymentEvent`, or `@dataclass class OrderPlacedEvent:` without `frozen=True`.
  - *Green:* `"event_type": "order.created"`, `@dataclass(frozen=True) class PaymentProcessedEvent:`. Whole-token checks preserve non-imperative nouns such as `DocumentSignedEvent`, `SettingsChangedEvent`, `PostalAddressChangedEvent`, and `RunbookExecutedEvent`.
- **`EVT03` (CQRS / CQS Read Purity):**
  - *Red:* `OrderQueryHandler.get_order` executes `UPDATE orders SET last_viewed = ?`, calls `self.repo.save(...)`, or emits `self.bus.publish(...)`.
  - *Green:* Query handler executes read-only `SELECT` queries and local collection transforms (`dict.update`, `set.add`), routing mutations and event publication to a dedicated Command handler.
- **`EVT04` (Pure Event Sourcing Projections/Reducers):**
  - *Red:* `def apply_order_placed(state, event):` calls `datetime.now()`, `uuid.uuid4()`, `random.choice(...)`, `requests.post(...)`, or `Path("out.json").write_text(...)`.
  - *Green:* `apply_order_placed` derives all timestamps and deterministic values solely from `event.occurred_at` and immutable payload fields.
- **`EVT05` (Notification vs. ECST Contract Parity — `WARNING`, promoted to `ERROR` under `--strict`):**
  - *Red:* `"pattern": "ecst"` with `"payload_fields": ["order_id", "customer_id"]` (IDs only, no state snapshot), or `"pattern": "notification"` with neither `callback_endpoint` nor `source_query_api`.
  - *Green:* ECST declares `>= 2` `payload_fields` including `>= 1` non-`*_id` state attribute; Notification declares an explicit `callback_endpoint` or `source_query_api`.
- **`EVT06` (Bitemporal Separation & Append-Only Records):**
  - *Red:* `temporal_models[]` sets `actual_time_field == record_time_field` or `append_only: false` or `mutable_overwrite: true`; or `@dataclass class SalaryHistoryRecord:` stores only `updated_at: str` without `frozen=True`.
  - *Green:* Catalog enforces distinct `actual_time_field` and `record_time_field` with `append_only: true` and `mutable_overwrite: false`; Python `@dataclass(frozen=True) class SalaryHistoryRecord:` declares both `effective_at` and `recorded_at`.

---

## 6. Primary Sources

1. Martin Fowler, *"What do you mean by 'Event-Driven'?"* (07 February 2017): https://martinfowler.com/articles/201701-event-driven.html
2. Martin Fowler, *"CQRS"* (14 July 2011): https://martinfowler.com/bliki/CQRS.html
3. Martin Fowler, *"Focusing on Events"* (25 January 2006): https://martinfowler.com/eaaDev/EventNarrative.html
4. Martin Fowler, *"Eager Read Derivation"* (10 February 2009): https://martinfowler.com/bliki/EagerReadDerivation.html
5. Martin Fowler, *"Bitemporal History"* (07 April 2021): https://martinfowler.com/articles/bitemporal-history.html
