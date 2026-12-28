# Write-Ahead Log, Deterministic Replay, and Idempotency Reference

Deep architectural guide and concrete Before/After examples for long-horizon durable agent workflows, grounded in Martin Fowler's published patterns on durable execution, Write-Ahead Logs, and Idempotent Receivers.

---

## 1. The Durable Execution Triad

Long-horizon agents coordinate work across minutes, hours, or weeks while interacting with LLMs, external APIs, and human approvals. Process crashes, deployments, and transient network failures are normal operating conditions rather than edge cases.

Durable execution rests on three cooperating primitives:

1. **Steps (Activities):** Every boundary interaction with the outside world—LLM calls, tool invocations, HTTP mutations, database writes, subprocess calls, or nondeterministic generators—runs inside an isolated, named step.
2. **Write-Ahead Log (WAL):** Before advancing past a step, the runtime appends the step's identity, deterministic input hash, status, and result hash to a durable append-only log on disk.
3. **Deterministic Replay:** After a crash or suspend/resume cycle, the workflow restarts from the top. Code between steps re-executes deterministically to rebuild in-memory state; any step already recorded as `COMPLETED` in the WAL immediately returns its saved output without re-running the external side effect.

```text
Crash / Restart
      │
      ▼
Replay workflow from top (deterministic local logic only)
      │
      ├── Step 1 in WAL as COMPLETED? ── yes ──▶ return cached output (skip external call)
      ├── Step 2 in WAL as COMPLETED? ── yes ──▶ return cached output (skip external call)
      └── Step 3 not yet COMPLETED   ── no  ──▶ append STARTED (fsync)
                                                execute external step (with idempotency key)
                                                append COMPLETED + output_hash (fsync)
                                                advance workflow
```

Because local workflow code re-runs on every crash recovery, **any unlogged nondeterminism (`DUR01`) or unwrapped external I/O (`DUR02`) in the replayable orchestrator causes replay divergence or duplicate mutations**.

---

## 2. Canonical Append-Only WAL JSONL Schema (`DUR04`, `DUR05`)

Each non-empty line in a WAL `.jsonl` file is a single flat JSON object committed append-only:

| Field | Type | Required | Semantics |
|---|---|---|---|
| `seq` | `int` (non-negative, non-bool) | Always | Globally strictly monotonic log sequence (`seq > prev_seq`). |
| `workflow_id` | non-empty `str` | Always | Stable unique identifier for one workflow execution instance. |
| `step_id` | non-empty `str` | Always | Deterministic logical step identity (e.g., `place-order-3`). |
| `status` | enum `str` | Always | One of `STARTED`, `COMPLETED`, `FAILED`, `COMPENSATION_SCHEDULED`, `COMPENSATED`. |
| `input_hash` | non-empty `str` | Always | Deterministic digest of normalized step inputs. |
| `output_hash` | non-empty `str` | When `status == "COMPLETED"` | Deterministic digest of recorded step output returned during replay. |
| `atomic` | `bool` | Optional (default `false`) | Explicit single-entry commit marker allowing `COMPLETED` without a prior `STARTED` entry. |
| `requires_compensation` | `bool` | Optional (default `false`) | Marks a committed external side effect that MUST be compensated via Saga if the workflow fails later. |

### Valid State Transitions

- **Two-phase commit (default):** `STARTED` -> `COMPLETED` (or `STARTED` -> `FAILED` -> `STARTED` -> `COMPLETED` on bounded retry).
- **Single-entry atomic commit:** `COMPLETED` with `"atomic": true` (explicitly acknowledges a single atomic WAL record).
- **Saga rollback on workflow failure:** If a workflow records a terminal `FAILED` step, every prior `COMPLETED` step in that `workflow_id` with `"requires_compensation": true` MUST have a matching `COMPENSATION_SCHEDULED` or `COMPENSATED` record (`DUR05`).
- **Forbidden transitions (`DUR04`):**
  - `COMPLETED -> STARTED` (replay attempted to re-execute an already-committed step).
  - `FAILED -> COMPLETED` without an intervening retry `STARTED` record (unless marked `"atomic": true`).
  - `COMPLETED` without prior `STARTED` when `"atomic": true` is omitted.
  - Duplicate `COMPLETED` entries for the same `(workflow_id, step_id)` carrying a different `output_hash` or `input_hash` (replay divergence).
  - Torn or malformed JSONL lines, non-monotonic `seq`, or missing required fields.

### Valid vs. Broken WAL Excerpts

**Valid WAL (two-phase + atomic single-entry + compensated Saga failure):**

```json
{"seq": 1, "workflow_id": "wf-101", "step_id": "reserve-stock-0", "status": "STARTED", "input_hash": "sha256:aaa", "requires_compensation": true}
{"seq": 2, "workflow_id": "wf-101", "step_id": "reserve-stock-0", "status": "COMPLETED", "input_hash": "sha256:aaa", "output_hash": "sha256:bbb", "requires_compensation": true}
{"seq": 3, "workflow_id": "wf-101", "step_id": "audit-note-1", "status": "COMPLETED", "atomic": true, "input_hash": "sha256:ccc", "output_hash": "sha256:ddd"}
{"seq": 4, "workflow_id": "wf-101", "step_id": "charge-vendor-2", "status": "STARTED", "input_hash": "sha256:eee"}
{"seq": 5, "workflow_id": "wf-101", "step_id": "charge-vendor-2", "status": "FAILED", "input_hash": "sha256:eee"}
{"seq": 6, "workflow_id": "wf-101", "step_id": "reserve-stock-0", "status": "COMPENSATED", "input_hash": "sha256:aaa"}
```

**Broken WAL (torn tail write -> `DUR04`; uncompensated Saga failure -> `DUR05`):**

```json
{"seq": 1, "workflow_id": "wf-202", "step_id": "reserve-stock-0", "status": "STARTED", "input_hash": "sha256:aaa", "requires_compensation": true}
{"seq": 2, "workflow_id": "wf-202", "step_id": "reserve-stock-0", "status": "COMPLETED", "input_hash": "sha256:aaa", "output_hash": "sha256:bbb", "requires_compensation": true}
{"seq": 3, "workflow_id": "wf-202", "step_id": "charge-vendor-1", "status": "FAILED", "input_hash": "sha256:eee"}
{"seq": 4, "workflow_id": "wf-202", "step_id": "notify-2", "statu
```

---

## 3. Code Patterns: Before vs. After (`DUR01`, `DUR02`, `DUR03`, `DUR05`, `DUR06`)

### 3.1 Separating Replayable Orchestration from External Steps (`DUR01`, `DUR02`, `DUR03`)

Same-module helper functions directly called from a replayable workflow inherit `DUR01` and `DUR02` restrictions—hiding `time.time()`, `http.client.HTTPSConnection`, or `os.system` in an undecorated helper still breaks deterministic replay. Only functions isolated via `@step`/`@activity`/`@durable_step` or invoked exclusively as callbacks to a step runner are outside replay scope.

**Don't (breaks replay, repeats HTTP mutations, generates new key every retry):**

```python
import time
import uuid
import requests


@workflow
def replenish_workflow(ctx, sku: str) -> dict:
    created_at = time.time()                         # DUR01: changes on replay
    order_id = str(uuid.uuid4())                     # DUR01: changes on replay
    quote = requests.get(f"https://api.example.com/quotes/{sku}").json()  # DUR02
    return ctx.run_step(
        submit_order,
        args=[sku, quote, created_at],
        idempotency_key=str(uuid.uuid4()),           # DUR03: nondeterministic key
    )
```

**Do (nondeterminism and I/O isolated inside `@step`; deterministic keys across replays):**

```python
import time
import requests


@step
def fetch_quote(sku: str) -> dict:
    resp = requests.get(f"https://api.example.com/quotes/{sku}", timeout=10)
    resp.raise_for_status()
    return {"quote": resp.json(), "observed_at": time.time()}


@step
def submit_order(sku: str, quote: dict, key: str) -> dict:
    resp = requests.post(
        "https://api.example.com/orders",
        json={"sku": sku, "quote": quote},
        headers={"Idempotency-Key": key},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


@workflow
def replenish_workflow(ctx, workflow_id: str, sku: str, turn: int) -> dict:
    quote = ctx.run_step(
        fetch_quote,
        args=[sku],
        step_id=f"{workflow_id}:fetch-quote:{turn}",
    )
    order_key = f"{workflow_id}:submit-order:{turn}"
    return ctx.run_step(
        submit_order,
        args=[sku, quote, order_key],
        idempotency_key=order_key,
    )
```

### 3.2 Bounded Retries & Loop-Scoped Step Keys (`DUR03`, `DUR05`)

Inside `for`/`while` loops, every step invocation MUST incorporate the loop iteration index or item identity (e.g., `step_id=f"poll-{attempt}"`); a constant string literal like `step_id="poll"` collides with iteration 1's WAL record on replay (`DUR03`). When verifying crash recovery against a local loopback HTTP test server, pass a low `poll_interval` (e.g., `server.shutdown()` with `serve_forever(poll_interval=0.01)`) so crash/replay teardown finishes deterministically in `<500ms`.

**Don't (unbounded retry burns budget and constant `step_id="poll"` collides across iterations):**

```python
@workflow
def poll_approval_workflow(ctx, req_id: str) -> dict:
    while True:                                      # DUR05: no attempt cap or deadline
        status = ctx.run_step(check_status, args=[req_id], step_id="poll")
        if status["approved"]:
            return status
```

**Do (explicit attempt budget with unique deterministic step IDs per attempt):**

```python
@workflow
def poll_approval_workflow(ctx, req_id: str, max_attempts: int = 10) -> dict:
    attempts = 0
    while True:
        attempts += 1
        status = ctx.run_step(
            check_status,
            args=[req_id],
            step_id=f"poll-{req_id}-{attempts}",
        )
        if status["approved"]:
            return status
        if attempts >= max_attempts:
            raise TimeoutError(f"Approval {req_id} exceeded {max_attempts} attempts")
```

### 3.3 Atomic WAL Persistence (`DUR06`)

**Don't (buffered append or direct `write_text` risks torn writes on power/process crash):**

```python
from pathlib import Path


def append_wal_entry(wal_path: Path, line: str) -> None:
    with open(wal_path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")                        # DUR06: missing flush + fsync


def save_checkpoint_snapshot(snapshot_path: Path, payload: str) -> None:
    snapshot_path.write_text(payload, encoding="utf-8")  # DUR06: non-atomic overwrite
```

**Do (flush + `os.fsync` for append-only WAL; sibling temp file + `os.replace` for snapshots):**

```python
import os
from pathlib import Path


def append_wal_entry(wal_path: Path, line: str) -> None:
    with open(wal_path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def save_checkpoint_snapshot(snapshot_path: Path, payload: str) -> None:
    tmp_path = snapshot_path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp_path, snapshot_path)
```

---

## 4. Correctness Beyond Durability ("Durable Is Not Correct")

Durability ensures an agent resumes after crashes; **domain correctness** requires four additional architectural safeguards:

1. **Idempotent Receivers (At-Least-Once Safety):** When a timeout occurs after sending a write, the workflow cannot distinguish a lost request from a lost response. Pass a deterministic `idempotency_key` derived from `(workflow_id, action, turn)` so the receiver deduplicates retries and returns the original saved outcome instead of executing twice.
2. **Sagas & Compensating Transactions:** Committed external mutations cannot be rolled back like local database transactions. Mark reversible external effects with `requires_compensation: true`, pair each forward step with an explicit compensating step (e.g., `cancel_reservation`, `void_draft_pr`), and record `COMPENSATION_SCHEDULED` -> `COMPENSATED` in the WAL when a downstream step fails permanently.
3. **Optimistic Offline Locks & Decision Expiry:** While a long-horizon workflow waits hours or days for human or external responses, underlying facts (prices, inventory, branch HEADs, approvals) drift. Assign explicit validity deadlines to approvals/quotes, and re-read and assert version/etag/price preconditions immediately before committing hard-to-undo effects.
4. **In-Flight Versioning & Bounded LLM Context:**
   - **Code & Schema Evolution:** Never rename serialized workflow state fields or step IDs in-place while runs are suspended. Version workflow paths (or pin active instances to their starting version) and evolve WAL record schemas additively (Expand -> Migrate -> Contract).
   - **History vs. Context:** Persist full execution history in the WAL/entity store, but project only a compact, curated working state into each LLM turn so prompt size stays bounded as workflow age grows.

---

## 5. Primary Sources

- [Long-horizon agents and durable execution](https://martinfowler.com/articles/durable-execution-agents.html) (Prakash, 10 November 2026)
- [Write-Ahead Log](https://martinfowler.com/articles/patterns-of-distributed-systems/write-ahead-log.html) (Joshi, 23 November 2023)
- [Idempotent Receiver](https://martinfowler.com/articles/patterns-of-distributed-systems/idempotent-receiver.html) (Joshi, 23 November 2023)
