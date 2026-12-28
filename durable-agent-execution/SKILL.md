---
name: durable-agent-execution
description: >-
  Architects and verifies crash-recoverable, long-horizon agent workflows using
  Steps, append-only Write-Ahead Logs (WAL), deterministic replay, Idempotent
  Receivers, Optimistic Offline Locks, and Saga compensation. Use when designing
  multi-turn or multi-day agent loops, checkpointing tool/LLM side effects,
  hardening retries against duplicate mutations, or auditing workflow code and
  WAL logs for replay safety. Do not use for short-lived stateless prompts or
  cross-run episodic memory graphs.
---

# Durable Agent Execution: WAL, Replay & Idempotency

Design long-horizon agents so process crashes, deployments, and network timeouts are routine recoverable events—never lost state or duplicate external mutations. Pair deterministic workflow replay with append-only Write-Ahead Logs (WAL) and explicit correctness safeguards.

Read [references/wal-replay-and-idempotency.md](references/wal-replay-and-idempotency.md) for the canonical WAL JSONL contract, Before/After code patterns, and distributed-systems architecture references. Run [scripts/check_durable_workflow.py](scripts/check_durable_workflow.py) to audit workflow code and verify WAL files deterministically.

## 1. Core Triad: Steps + Append-Only WAL + Deterministic Replay

Every crash recovery restarts workflow orchestration from the top, re-executing deterministic local code to rebuild state while returning recorded WAL outputs for already-`COMPLETED` steps.

| Concern | Replayable Workflow Orchestrator | Isolated External Step (`@step` / `@activity`) |
|---|---|---|
| Local control flow & state folding | **Allowed** (must stay pure and deterministic) | Avoid mixing orchestration loops here |
| Wall clock, random numbers, UUIDv4 (`DUR01`) | **Forbidden** — causes replay divergence | **Allowed** — result persisted in WAL once |
| Outbound HTTP, subprocess, sockets, LLMs (`DUR02`) | **Forbidden** — causes duplicate side effects | **Allowed** — invoked via logged step runner |
| Step invocation identity (`DUR03`) | Must supply deterministic `step_id`/`idempotency_key` | Passes key to external Idempotent Receiver |

1. **Isolate Every Side Effect (`DUR02`):** Wrap every LLM call, HTTP request (`requests`, `httpx`, `urllib.request`, `http.client`), shell call (`subprocess`, `os.system`, `os.popen`), database write, or socket inside an explicit `@step` / `@activity` / `@durable_step` invoked via a logged runner (`execute_step`, `execute_activity`, `run_step`).
2. **Keep Orchestration & Direct Helpers Strictly Deterministic (`DUR01`, `DUR02`):** Ban `time.time`, `time.monotonic`, `datetime.now`/`utcnow`, `random.*`, `uuid.uuid4`, `os.urandom`, and direct outbound I/O inside replayable workflow functions **and** any same-module non-step helpers they call directly; capture timestamps/IDs inside logged steps or via deterministic runtime APIs.
3. **Log Before Advancing & Persist Atomically (`DUR04`, `DUR06`):** Append every transition with strictly monotonic `seq` before advancing (`STARTED -> COMPLETED`, or `FAILED -> STARTED -> COMPLETED` on retry; `"atomic": true` only for explicit single-entry commits). Call `flush()` + `os.fsync()` on append-only WAL writes (`open(..., "a")` / `"w"`), or write snapshots to a sibling temp file and commit via `os.replace()` to eliminate torn writes.

## 2. At-Least-Once Retries, Loop Keys & Fast Recovery Tests

- **Deterministic & Loop-Scoped Idempotency Keys (`DUR03`):** A caller that times out cannot distinguish a lost request from a lost response, so durable runtimes retry **at least once**. Derive `step_id`, `activity_id`, or `idempotency_key` deterministically from workflow identity plus logical turn/step (e.g., `f"{workflow_id}:place-order:{turn}"`). Inside `for`/`while` loops, always include the iteration index or item ID (e.g., `f"poll-{attempt}"`)—never a constant string literal that collides across iterations on WAL replay, and never empty strings, `uuid4()`, or timestamps.
- **Idempotent Receiver Semantics:** External mutating receivers must deduplicate by request key and return the original stored result on retry rather than applying the mutation twice.
- **Explicit Retry & Polling Bounds (`DUR05`):** Never write unbounded `while True:` retry or polling loops. Enforce finite attempt limits or deterministic deadlines that break, return, or raise cleanly.
- **Fast Hermetic Crash-Recovery Verification:** Prove WAL replay and idempotent deduplication against local loopback test servers with low shutdown `poll_interval` (e.g., `0.01s`) so simulated crash, restart, replay, and server teardown complete deterministically in `<500ms`.

## 3. Correctness Over Long Horizons ("Durable Is Not Correct")

Durability ensures forward progress after crashes; domain correctness across hours or weeks requires four additional safeguards:

| Long-Horizon Failure Mode | Architectural Safeguard |
|---|---|
| Downstream failure after prior external mutation | **Sagas (`DUR05`):** Mark reversible committed steps `requires_compensation: true` and record `COMPENSATION_SCHEDULED` -> `COMPENSATED` when a workflow fails. |
| Real-world state changes while waiting for approval | **Optimistic Offline Locks & Expiry:** Assign validity deadlines to quotes/approvals and re-read preconditions immediately before committing hard-to-undo effects. |
| Code or schema deploys mid-flight | **Workflow & Schema Versioning:** Never rename active step IDs or serialized WAL fields in place; pin running workflows or branch on version markers and evolve schemas additively. |
| Unbounded execution history vs. token budgets | **History vs. Working Context:** Store full audit history in the WAL/entity log, but project only compact, bounded state into each LLM turn. |

## 4. Scoped Specialist Boundary & Deterministic Gate

- **Specialist Sub-Agent Boundary (Conceptual):** A *WAL Replay & Incident Diagnostician* operates strictly **read-only** over WAL JSONL logs and workflow source to pinpoint replay divergence, torn writes, or uncompensated Saga steps; it holds no write tools and never dispatches external side effects.
- **Mechanical Verification (`scripts/check_durable_workflow.py`):**
  ```bash
  python3 -B scripts/check_durable_workflow.py audit-code <path> [--diff-only] [--strict] [--json]
  python3 -B scripts/check_durable_workflow.py verify-wal <wal.jsonl> [--strict] [--json]
  ```

## 5. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `DUR01` No nondeterminism in workflow or direct helpers (`@step` exempt) | `W3-MonolithLifecycle` | [scripts/check_durable_workflow.py](scripts/check_durable_workflow.py) | YES |
| `DUR02` No direct external/shell I/O in workflow or direct helpers (`@step` exempt) | `W3-MonolithLifecycle` | [scripts/check_durable_workflow.py](scripts/check_durable_workflow.py) | YES |
| `DUR03` Deterministic, non-empty, loop-scoped `step_id`/`activity_id`/`idempotency_key` | `W1-Contract` | [scripts/check_durable_workflow.py](scripts/check_durable_workflow.py) | YES |
| `DUR04` WAL JSONL integrity, monotonic `seq`, legal transitions (`FAILED->COMPLETED` banned) & hash parity | `W1-Contract` | [scripts/check_durable_workflow.py](scripts/check_durable_workflow.py) | YES |
| `DUR05` Bounded retry loops & Saga compensation on failed workflows | `W3-MonolithLifecycle` | [scripts/check_durable_workflow.py](scripts/check_durable_workflow.py) | YES |
| `DUR06` Atomic WAL writes (`flush`+`os.fsync` or temp+`os.replace`) | `W3-MonolithLifecycle` | [scripts/check_durable_workflow.py](scripts/check_durable_workflow.py) | YES |
| Optimistic Offline Locks, decision expiry, versioning & bounded LLM context | `W1-Contract` / `W3` | Prose (Section 3) | — |
