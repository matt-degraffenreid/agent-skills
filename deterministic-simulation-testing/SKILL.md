---
name: deterministic-simulation-testing
description: >-
  Portable architectural guide and AST determinism gate for Deterministic
  Simulation Testing (DST) and eliminating flaky tests. Isolates clocks, PRNGs,
  networks, and storage behind injectable boundaries driven by a single-threaded
  tick loop with seeded gray-failure injection and client-visible history
  correctness checks. Use when designing fault-tolerant retries, distributed
  protocols, or hermetic test suites, or when eradicating flaky tests. Do not
  use for UI styling, performance load benchmarking, or API schema parity.
---

# Deterministic Simulation Testing & Flake Eradication

Replace flaky wall-clock sleeps, thread races, and happy-path-only tests with **Deterministic Simulation Testing (DST)**: isolate every source of nondeterminism behind injectable seams driven by a single-threaded `tick()` loop so gray failures, timeouts, and retry storms execute in milliseconds and replay bit-for-bit from one integer seed.

Load [references/dst-architecture-and-faults.md](references/dst-architecture-and-faults.md) for Python boundary templates, gray-failure schedules, and client-history oracles. Enforce static determinism invariants with [scripts/check_test_determinism.py](scripts/check_test_determinism.py).

## 1. Isolate the 4 Sources of Nondeterminism

Place core protocol, retry, and state-machine logic behind an explicit architectural seam. Production adapters behind the seam may use real sockets, system clocks, or background disk threads, provided completions queue back onto the single-threaded event loop without cross-thread callbacks.

| Source | Forbidden in Core / Tests | Injectable Deterministic Boundary |
|---|---|---|
| **Clock & Time (`DST01`)** | `time.sleep`, non-zero `asyncio.sleep`, `time.time`, `time.monotonic`, `datetime.now`, `date.today` | Virtual `Clock` wrapper advancing in discrete logical ticks (`tick()` / `advance(n)`). |
| **Randomness (`DST02`, `DST05`)** | Global `random.*`, `uuid.uuid4()`, `os.urandom()`, `Random()` / `Random(None)` | Injected local `random.Random(seed)` + deterministic ID generator; log `seed={seed}` on failure. |
| **Network (`DST03`)** | Direct non-loopback `requests`, `httpx`, `urllib`, or external `socket` calls | Simulated in-memory message queue (`SimulatedNetwork`) with per-link faults, or hermetic `127.0.0.1:0` loopback for transport integration tests. |
| **Storage & Scheduling (`DST04`)** | `threading.Thread`, `ThreadPoolExecutor`, `multiprocessing.Process`, raw disk I/O in sim core | Single-threaded `tick()` loop (Singular Update Queue) + in-memory faultable `SimulatedStorage` / WAL. |

- **Deterministic Iteration Order:** Never iterate over hash-randomized unordered structures (e.g., Python `set` when emitting messages or expiring timeouts); sort keys or use insertion-ordered `dict` so iteration order never drifts across runs.

## 2. Single-Threaded Tick Loop & Fast-Forward Execution

1. **Make Progress Explicit:** Every simulated component (`Node`, `Network`, `Storage`, `Clock`) implements `tick()`. Nothing mutates between ticks, and the loop advances components in a fixed deterministic order.
2. **Non-Blocking Core:** Network and storage operations return immediately and deliver completions as queued events on later ticks. Never block the simulation thread.
3. **Fast-Forward Virtual Time:** Because timeouts count logical ticks rather than wall-clock milliseconds, simulate hours of backoff, lease expiration, and partition healing in milliseconds.

## 3. Seeded Gray-Failure Injection & History Correctness

**Availability is not correctness.** Chaos checks prove a service stays up; DST proves clients never observe stale, duplicated, or corrupted state under overlapping partial failures.

- **Inject Gray Failures, Not Just Clean Crashes:** Drive a central `SimulationDecisions(rng)` from one integer `seed` to schedule asymmetric partitions, selective packet drops, directed link delays, message duplication/reordering, slow WAL `fsync` spikes, partial writes, and simulated GC/CPU pauses — interleaved with live client traffic and periodic healing.
- **Record Tick-Stamped Fault Schedules:** Emit `(tick, fault_or_event, target)` traces alongside `seed={seed}`. Re-running the seed reproduces the exact bug interleaving bit-for-bit.
- **Check Client-Visible History Invariants:** Record `(invoke_tick, complete_tick, op, args, result)` for every client request and verify end-to-end properties after each run: **linearizability** (consistent total order), **idempotency** (retries never duplicate side effects), and **state conservation** (no lost acknowledged writes).

## 4. Eradicating Flaky Tests & Quarantine Discipline

Flaky tests erode trust across an entire regression suite until genuine failures are ignored:

1. **Quarantine with Strict Caps:** Move any nondeterministic test out of the blocking regression gate into a bounded quarantine (fixed max count or age limit) and treat removal of the nondeterminism as urgent work.
2. **Fresh Isolated State (`DST06`):** Rebuild clean state per test via `setUp()` or shared factory helpers rather than mutating module globals, `TestCase` class-level mutable containers, or fragile teardown state; factories keep fixtures concise without boilerplate bloat and guarantee order independence.
3. **Synchronize Without Sleeps (`DST01`, `DST04`):** Replace bare `sleep()` waits with callbacks, events, or barriers. Outside simulation mode, hermetic loopback server tests must synchronize explicitly via `Event`/`Barrier` plus `thread.join()`.

## 5. Scoped Sub-Agent Boundary (Conceptual)

When scaling fault exploration, isolate a narrow **Seed Sweep & Fault-Shrinking Specialist**:
- **Permitted Scope:** Run deterministic seed sweeps, record failing `(seed, fault_schedule)` traces, and shrink failing schedules into minimal deterministic regression tests.
- **Hard Boundary:** Read-only on production logic; never relaxes invariants, silences flaky assertions, or patches production code directly.

## 6. Deterministic Verification Gate

Run [scripts/check_test_determinism.py](scripts/check_test_determinism.py) on test suites and simulation modules before handoff:

```bash
python3 -B scripts/check_test_determinism.py tests/ --strict --json
python3 -B scripts/check_test_determinism.py sim/ --simulation-mode --strict --json
python3 -B scripts/check_test_determinism.py tests/ --diff-only --strict --json
```

## 7. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `DST01` Ban wall-clock calls & blocking sleeps (allows `asyncio.sleep(0)`) | `W3-MonolithLifecycle` | [scripts/check_test_determinism.py](scripts/check_test_determinism.py) | YES |
| `DST02` Ban unseeded global randomness (`random.*`, `uuid4`, `os.urandom`) | `W3-MonolithLifecycle` | [scripts/check_test_determinism.py](scripts/check_test_determinism.py) | YES |
| `DST03` Ban direct non-loopback network calls (allows `127.0.0.1`/`localhost`/`::1`) | `W5-AgentHarness` | [scripts/check_test_determinism.py](scripts/check_test_determinism.py) | YES |
| `DST04` Ban OS threads/processes in sim mode & unsynced threads in tests | `W3-MonolithLifecycle` | [scripts/check_test_determinism.py](scripts/check_test_determinism.py) | YES |
| `DST05` Require explicit seed on `Random`/`seed` & failure `seed=` / `subTest` logging in seeded tests | `W5-AgentHarness` | [scripts/check_test_determinism.py](scripts/check_test_determinism.py) | YES |
| `DST06` Ban mutating module globals or `TestCase` class-level containers across `test_*` | `W3-MonolithLifecycle` | [scripts/check_test_determinism.py](scripts/check_test_determinism.py) | YES |
| Gray-failure schedules, history oracles, & quarantine caps | `W1-Contract` / `W3` | Prose (Sections 1–4) | — |
