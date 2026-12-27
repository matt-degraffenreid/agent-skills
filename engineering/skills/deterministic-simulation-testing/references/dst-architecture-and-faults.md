# Deterministic Simulation Testing: Architecture, Fault Schedules & Oracles

Reference guide for `deterministic-simulation-testing`. Grounded in:

- Unmesh Joshi, [Deterministic Simulation Testing](https://martinfowler.com/articles/deterministic-simulation-testing.html) (17 Nov 2026)
- Martin Fowler, [Eradicating Non-Determinism in Tests](https://martinfowler.com/articles/nonDeterminism.html) (14 Apr 2011)
- Martin Fowler, [Clock Wrapper](https://martinfowler.com/bliki/ClockWrapper.html) (26 Mar 2005)

## 1. The Architectural Seam: Core vs. Adapters

Deterministic simulation testing cannot be bolted onto a thread-heavy, socket-coupled codebase after the fact. Establish a clean seam between **deterministic core logic** (state machines, consensus/quorum logic, retry schedulers, workflow orchestration) and **imperative OS adapters**:

```text
+-------------------------------------------------------------------+
| Deterministic Side (Single-Threaded, Zero OS Calls)               |
|  Protocol / Retry State Machine -> TickClock, Random(seed),       |
|                                    Network, Storage               |
+---------------------------+---------------------------------------+
                            | Architectural Seam (Async Events Only)
       +--------------------+--------------------+
       v                                         v
+------------------------+            +-----------------------------+
| Simulation Adapters    |            | Production Adapters         |
| - VirtualTickClock     |            | - SystemClock               |
| - Seeded Random(seed)  |            | - Non-blocking socket I/O   |
| - SimulatedNetwork     |            | - Background disk thread    |
| - SimulatedStorage     |            |   queuing completions back  |
|   (faultable WAL/FS)   |            |   into tick()               |
+------------------------+            +-----------------------------+
```

**Thread-Confinement Rule Across the Seam:** Background I/O threads on the production side must NEVER invoke core callbacks directly. Queue completed I/O results into an inbound queue drained exclusively on the owner `tick()` thread. Enforce this at runtime by asserting `threading.get_ident() == self._owner_tid` on future completion in production adapters.

## 2. Injectable Python Boundaries (Before vs. After)

### 2.1 Virtual Tick Clock (`DST01` — Clock Wrapper)

**Before (flaky, slow, wall-clock coupled):**

```python
import time


def test_retry_backoff():
    client = RetryingClient()
    t0 = time.monotonic()
    client.send("req-1")
    time.sleep(0.5)  # Slow AND races under CI CPU load
    assert time.monotonic() - t0 >= 0.5
```

**After (deterministic virtual ticks, fast-forwards hours in milliseconds):**

```python
from dataclasses import dataclass


@dataclass
class TickClock:
    now_tick: int = 0

    def advance(self, ticks: int = 1) -> int:
        self.now_tick += ticks
        return self.now_tick


def test_retry_backoff_deterministic():
    clock = TickClock()
    scheduler = RetryScheduler(clock=clock, timeout_ticks=5)
    scheduler.schedule("req-1")
    clock.advance(4)
    assert scheduler.due_retries() == []
    clock.advance(1)
    assert scheduler.due_retries() == ["req-1"]
```

### 2.2 Seeded PRNG & Central Decision Maker (`DST02`, `DST05`)

**Before (unrepeatable global RNG state):**

```python
import random
import uuid


def inject_fault(nodes):
    if random.random() < 0.1:
        return uuid.uuid4().hex, random.choice(nodes)
    return None
```

**After (isolated seeded PRNG + deterministic IDs + replayable failure message):**

```python
import random


class SimulationDecisions:
    def __init__(self, seed: int, fault_prob: float = 0.08, heal_every: int = 40) -> None:
        self.seed = seed
        self.rng = random.Random(seed)
        self.fault_prob = fault_prob
        self.heal_every = heal_every
        self._next_id = 0

    def next_correlation_id(self) -> str:
        self._next_id += 1
        return f"corr-{self.seed}-{self._next_id}"

    def should_heal(self, tick: int) -> bool:
        return tick > 0 and tick % self.heal_every == 0

    def should_inject_fault(self) -> bool:
        return self.rng.random() <= self.fault_prob

    def pick_node(self, nodes: list[str]) -> str:
        return self.rng.choice(nodes)


def test_fault_injection_reproducible():
    seed = 42
    decisions = SimulationDecisions(seed=seed)
    rng = random.Random(seed)
    picked = decisions.pick_node(["athens", "byzantium", "cyrene"])
    assert picked in {"athens", "byzantium", "cyrene"}, f"unexpected node for seed={seed}"
    assert rng.randint(1, 10) >= 1, f"invalid draw for seed={seed}"
```

### 2.3 Simulated Network vs. Hermetic Loopback (`DST03`, `DST04`)

Choose the abstraction level matching what you need to prove:

| Boundary Level | What It Catches | Trade-Off |
|---|---|---|
| **Message-level `SimulatedNetwork`** | Drops, asymmetric partitions, delays, duplicates, reordering, timeouts, quorum/retry bugs. | Fast and simple; does not exercise raw byte framing. |
| **Byte-stream simulator** | Partial TCP reads/writes, mid-frame disconnects, framing/buffer bugs. | Higher simulator complexity; exercises transport parser too. |
| **Hermetic `127.0.0.1:0` loopback test** | Real HTTP/TCP serialization and OS socket wiring without external internet flakiness. | Standard integration test only (never inside `--simulation-mode`); requires `Event`/`Barrier` + `thread.join()`. |

**Single-Threaded Message-Level `SimulatedNetwork`:**

```python
from dataclasses import dataclass, field
import heapq
import random


@dataclass(order=True)
class ScheduledDelivery:
    deliver_tick: int
    seq: int
    src: str = field(compare=False)
    dst: str = field(compare=False)
    payload: dict[str, object] = field(compare=False)


class SimulatedNetwork:
    def __init__(self, rng: random.Random) -> None:
        self._rng = rng
        self._tick = 0
        self._seq = 0
        self._queue: list[ScheduledDelivery] = []
        self._partitioned_links: set[tuple[str, str]] = set()
        self._link_delay: dict[tuple[str, str], tuple[int, int]] = {}
        self._drop_rate: dict[tuple[str, str], float] = {}
        self._handlers: dict[str, object] = {}

    def partition(self, src: str, dst: str) -> None:
        self._partitioned_links.add((src, dst))

    def heal_all(self) -> None:
        self._partitioned_links.clear()
        self._link_delay.clear()
        self._drop_rate.clear()

    def send(self, src: str, dst: str, payload: dict[str, object]) -> None:
        link = (src, dst)
        if link in self._partitioned_links:
            return
        if self._rng.random() < self._drop_rate.get(link, 0.0):
            return
        lo, hi = self._link_delay.get(link, (1, 2))
        deliver_at = self._tick + self._rng.randint(lo, hi)
        self._seq += 1
        heapq.heappush(self._queue, ScheduledDelivery(deliver_at, self._seq, src, dst, payload))

    def tick(self) -> list[ScheduledDelivery]:
        self._tick += 1
        delivered: list[ScheduledDelivery] = []
        while self._queue and self._queue[0].deliver_tick <= self._tick:
            delivered.append(heapq.heappop(self._queue))
        return delivered
```

**Permitted Synchronized Loopback Server Pattern (Standard Integration Tests Only):**

```python
import http.server
import threading
import urllib.request


def test_hermetic_loopback_endpoint():
    ready = threading.Event()
    server = http.server.HTTPServer(("127.0.0.1", 0), HealthHandler)
    port = server.server_address[1]

    def run_server() -> None:
        ready.set()
        server.serve_forever()

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()
    ready.wait(timeout=5)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as resp:
            assert resp.status == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
```

### 2.4 Faultable In-Memory Storage / WAL

Model storage writes as two explicit phases so crashes and slow `fsync` latency spikes can be injected between `append()` and durable completion:

1. **Buffered write:** Appends bytes into an uncommitted buffer scheduled to flush at `current_tick + fsync_delay_ticks`.
2. **Fault hooks:** Support `delay_fsync(node, ticks)`, `drop_unflushed_on_crash(node)` (simulating power loss before `fsync`), and `corrupt_tail_bytes(node)` (testing torn-write detection on replay).

## 3. Gray-Failure Fault Catalog & Tick-Stamped Tracing

Standard integration tests exercise clean process exits; production incidents stem from degraded gray failures overlapping live requests:

| Gray Failure Class | Fault Schedule Primitive | Failure Mode Surfaced |
|---|---|---|
| **Asymmetric partition** | `partition(a -> b)` while `b -> a` stays open | Split-brain leases, zombie leaders, half-open retries |
| **Selective packet drop** | `drop_rate[(a, b)] = 0.25` | Missing idempotency keys, duplicate side effects on retry |
| **Localized latency spike** | `delay[(a, b)] = (15, 30)` ticks | Caller timeout fires before late reply arrives |
| **Duplicate / reordered delivery** | Enqueue same message twice at `t+2` and `t+9` | Non-idempotent state transitions, out-of-order overwrites |
| **Process GC / CPU pause** | Skip `node.tick()` for `K` ticks while peers advance | Missed heartbeats, stale node waking with expired lease |
| **Slow / torn WAL `fsync`** | Delay disk completion by 20 ticks or truncate tail on crash | Uncommitted data acknowledged early or corrupt recovery |

Emit a compact tick-stamped fault schedule alongside every run:

```text
seed=4242
tick=12 isolate athens
tick=19 client-put key=order-7 val=v2 invoke
tick=23 delay athens->byzantium by=15
tick=40 heal-all
tick=44 client-put key=order-7 val=v2 ok
```

This trace enables instant bit-for-bit replay AND gives reviewers or diagnostic tools the exact interleaving without a debugger.

## 4. Client-Visible History Correctness Oracles

Never judge a simulation solely by "did nodes stay alive?" Record every client operation's `(invoke_tick, complete_tick, op, key, value, result)` history and assert semantic invariants:

1. **Linearizability / Stale-Read Detection:** Once a write `W(k, v2)` completes at tick `t_done`, no subsequent read starting at `t_read > t_done` may return an older value `v1`.
2. **Idempotency Conservation:** Submitting the same logical `(idempotency_key, op)` across retries and duplicate deliveries commits at most once.
3. **Acknowledged-Write Durability:** Any write acknowledged before a simulated crash/partition must survive healing and recovery.
4. **Bounded Liveness After Healing:** After `heal_all()` runs for `N` quiet ticks, pending recoverable operations converge without deadlock or livelock.

## 5. Python-Specific Determinism Pitfalls

- **`set` Iteration Order (`PYTHONHASHSEED`):** Python randomizes string/object hashes per process. Iterating over a `set` to send messages, pick victims, or expire timers produces different interleavings across runs even with the same `Random(seed)`. Use `sorted(items)` or insertion-ordered `dict`.
- **Shared Module & `TestCase` Class Globals (`DST06`):** Mutating top-level `list`/`dict`/`set` fixtures or `TestCase` class-level mutable containers (e.g., `SHARED_LOG = []` mutated via `self.SHARED_LOG.append(...)` or `cls.SHARED_LOG[...]`) couples test outcomes to execution order. Construct fresh state inside `setUp()` or a shared factory helper; shadowed locals or per-instance `setUp()` rebindings remain isolated.
- **`asyncio.sleep(0)` vs. Timed Sleeps (`DST01`):** `asyncio.sleep(0)` yields one event-loop turn without wall-clock coupling and is permitted; any non-zero or variable `asyncio.sleep(delay)` introduces real-time flakiness.
- **Bounded Quarantine Policy:** When a legacy test flakes, isolate it into a non-blocking quarantine suite capped by max count (e.g., `<= 8` tests) or max age (e.g., `<= 7` days). Fix root causes instead of adding retries or larger sleeps.

## 6. Mechanical Gate Reference (`check_test_determinism.py`)

### CLI Interface

```bash
python3 -B scripts/check_test_determinism.py <path> \
  [--simulation-mode] [--diff-only] [--base-ref HEAD] \
  [--changed-files a.py,b.py] [--strict] [--json]
```

- **Exit `0`:** Zero errors (and zero warnings under `--strict`).
- **Exit `1`:** One or more `ERROR` findings (or `WARNING` promoted under `--strict`).
- **Exit `2`:** Invalid CLI arguments, missing/unreadable path, Python syntax error, or `--diff-only` invoked outside a git repo without `--changed-files` (emits structured JSON error when `--json` is passed).

### Rule Summary

| Code | Severity | Wall | Deterministic Check |
|---|---|---|---|
| `DST01` | `ERROR` | `W3-MonolithLifecycle` | Wall-clock calls (`time.time`, `monotonic`, `perf_counter`, `time_ns`, `datetime.now/utcnow`, `date.today`), `time.sleep`, and non-zero/dynamic `asyncio.sleep` (resolves `import`/`from`/`as` aliases). |
| `DST02` | `ERROR` | `W3-MonolithLifecycle` | Module-level global RNG (`random.random/randint/choice/shuffle/uniform/...`), `uuid.uuid4()`, `os.urandom()`, `secrets.*` (resolves aliases; allows local `Random(seed)` instances). |
| `DST03` | `ERROR` | `W5-AgentHarness` | Direct `requests.*`, `httpx.*`, `urllib.request.urlopen`, `socket.create_connection`, `http.client.HTTP(S)Connection` targeting non-loopback hosts (inspects literals and f-string `ast.JoinedStr` prefixes for `127.0.0.1`, `localhost`, `::1`). |
| `DST04` | `ERROR` | `W3-MonolithLifecycle` | Unconditional ban on `threading.Thread`, `ThreadPoolExecutor`, `multiprocessing.Process` in `--simulation-mode` or `*sim*`/`*dst*` modules; permits `Event`/`Barrier` + `join()` loopback server threads in standard tests. |
| `DST05` | `ERROR` | `W5-AgentHarness` | Unseeded `random.Random()`, `Random(None)`, `random.seed()`, `random.seed(None)`, nondeterministic seeds, or any seeded `test_*` / simulation function omitting `seed` from assertion failure messages, `subTest(seed=...)`, or assertion helpers. |
| `DST06` | `WARNING` (`ERROR` with `--strict`) | `W3-MonolithLifecycle` | Module-level or `TestCase` class-level mutable containers mutated via mutating methods, subscript writes, or in-place updates in `test_*` (excludes shadowed locals and fresh per-instance `setUp()` assignments). |
