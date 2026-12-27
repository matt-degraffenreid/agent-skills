# Distributed Coordination, Consensus, and Transactionless Reference

Detailed architectural reference, canonical `cluster_config.json` schema, Before/After code and configuration examples for rules `DCP01`–`DCP06`, CLI contract, and scoped read-only sub-agent specification for the `distributed-coordination-patterns` skill.

## 1. Primary Source Grounding

Every principle, invariant, and enforcement rule in this skill is grounded directly in live-verified primary articles:

- **Catalog of Patterns of Distributed Systems** — Unmesh Joshi (23 November 2023): `https://martinfowler.com/articles/patterns-of-distributed-systems/`
  - **Majority Quorum** (`https://martinfowler.com/articles/patterns-of-distributed-systems/majority-quorum.html`)
  - **Leader and Followers** (`https://martinfowler.com/articles/patterns-of-distributed-systems/leader-follower.html`)
  - **Generation Clock** (`https://martinfowler.com/articles/patterns-of-distributed-systems/generation-clock.html`)
  - **Lease** (`https://martinfowler.com/articles/patterns-of-distributed-systems/lease.html`)
  - **HeartBeat** (`https://martinfowler.com/articles/patterns-of-distributed-systems/heartbeat.html`)
  - **Lamport Clock** (`https://martinfowler.com/articles/patterns-of-distributed-systems/lamport-clock.html`)
  - **Hybrid Clock** (`https://martinfowler.com/articles/patterns-of-distributed-systems/hybrid-clock.html`)
  - **Version Vector** (`https://martinfowler.com/articles/patterns-of-distributed-systems/version-vector.html`)
  - **Clock-Bound Wait** (`https://martinfowler.com/articles/patterns-of-distributed-systems/clock-bound-wait.html`)
  - **Singular Update Queue** (`https://martinfowler.com/articles/patterns-of-distributed-systems/singular-update-queue.html`)
  - **Replicated Log** (`https://martinfowler.com/articles/patterns-of-distributed-systems/replicated-log.html`)
  - **High-Water Mark** (`https://martinfowler.com/articles/patterns-of-distributed-systems/high-watermark.html`)
  - **Follower Reads** (`https://martinfowler.com/articles/patterns-of-distributed-systems/follower-reads.html`)
- **Transactionless** — Martin Fowler (18 March 2007): `https://martinfowler.com/bliki/Transactionless.html`

## 2. Core Distributed Coordination Patterns

### 2.1 Majority Quorum & Split-Brain Prevention (`DCP01`)
In a replicated cluster, waiting for every server sacrifices **liveness** (progress slows or stalls when one node fails), while acknowledging writes too early sacrifices **safety** (acknowledged updates can be lost). Under **Majority Quorum**, a cluster of $N$ nodes agrees on an update when a strict majority of $\lfloor N / 2 \rfloor + 1$ nodes acknowledge it.

- **Fault tolerance math:** To tolerate $f$ node failures, size a consensus cluster to $2f + 1$ odd nodes (for example, $N = 3$ tolerates $1$ failure with quorum $2$; $N = 5$ tolerates $2$ failures with quorum $3$).
- **Split-brain guard:** Requiring strict write majority ($W > \lfloor N / 2 \rfloor$) guarantees that two disconnected partitions cannot simultaneously form independent write quorums. Requiring overlapping read and write quorums ($R + W > N$) guarantees every read intersects at least one node holding the latest committed write.
- **Even-node consensus hazard:** An even-sized consensus cluster (for example, $N = 4$) tolerates no more failures than $N - 1$ ($3$), while introducing 50/50 split-vote livelock unless an external tie-breaker or witness is explicitly configured.

### 2.2 Generation Clock / Fencing Tokens (`DCP02`)
In a **Leader and Followers** topology, a leader can experience a garbage-collection pause or transient network partition while still believing it holds leadership. Meanwhile, the remaining majority elects a new leader and accepts client writes. When the paused leader resumes, its stale replication or storage requests can corrupt newly committed state.

- **Generation Clock (aka Term, Epoch, Generation):** Maintain a monotonically increasing integer incremented on every new election and persisted with every entry in the **Write-Ahead Log**.
- **Fencing enforcement:** Downstream storage nodes and followers MUST validate the incoming token against the highest seen generation and reject any stale request carrying a lower generation, forcing the deposed leader to step down. Merely recording or logging a token parameter without checking or forwarding it provides zero fencing protection.

### 2.3 Time-Bound Leases & HeartBeats (`DCP03`)
Nodes holding exclusive access to shared resources can crash, disconnect, or pause indefinitely.

- **Lease:** Grant exclusive ownership for a bounded time-to-live (`lease_ttl_ms`) backed by a fault-tolerant Consistent Core. If the holder fails to renew before expiration, the resource is reclaimed automatically.
- **HeartBeat cadence:** Lease holders and leaders refresh liveness periodically via **HeartBeat** messages. Select the heartbeat interval to exceed network round-trip time, and set the expiration timeout to a multiple of the heartbeat interval. Enforcing `heartbeat_interval_ms < lease_ttl_ms / 2` (ideally `<= lease_ttl_ms / 3`) leaves margin for jitter and dropped packets without causing spurious lease expiry or dual-leader thrashing.

### 2.4 Logical Clocks, Hybrid Clocks & Version Vectors (`DCP04`)
System wall clocks rely on crystal oscillators that drift and are adjusted by NTP—meaning consecutive wall-clock readings on one server can move backward, and timestamps from two different servers cannot be reliably compared for causal ordering.

- **Lamport Clock:** Maintain a monotonic integer counter per node; advance via `tick(request_time) = max(latest_time, request_time) + 1` on writes and propagate the returned timestamp back to clients to preserve causal order.
- **Hybrid Clock (HLC):** Combine physical `wallClockTime` with a logical `ticks` counter (used in systems such as MongoDB and CockroachDB) so versions remain monotonically orderable while staying correlated with wall date-time.
- **Version Vector:** Maintain one counter per cluster node (e.g., `[blue: 43, green: 55, black: 12]`) and synchronize vectors on peer communication so multi-writer replicas detect concurrent updates instead of silently losing writes.
- **Clock-Bound Wait:** When external consistency requires wall-time ordering across nodes, bound clock uncertainty explicitly and wait out the uncertainty window before committing or serving reads rather than comparing unsynchronized `time.time()` values.

### 2.5 Singular Update Queue (`DCP05`)
When multiple concurrent clients or network handlers mutate shared coordinator or **Write-Ahead Log** state, coarse blocking locks around slow disk/network work degrade throughput, while unsynchronized concurrent mutations corrupt state.

- **Singular Update Queue:** Funnel all state-mutating requests onto a single work queue drained sequentially by one dedicated thread or event-loop task. Callers submit updates asynchronously without blocking on disk I/O while preserving strict one-at-a-time execution order.
- **Per-handler enforcement:** Where a coordinator uses explicit mutex guards instead of a work queue, every mutating handler method (`on_*`, `handle_*`, `receive_*`, `append_entries`, `request_vote`, `heartbeat`) must protect all `self.<attr>` mutations consistently.

### 2.6 High-Water Mark & Follower Reads (`DCP06`)
In a **Replicated Log**, a leader can crash after writing an entry locally or replicating it to only a minority of followers. Followers then diverge until the new leader reconciles logs.

- **High-Water Mark (aka Commit Index):** Track the highest log index confirmed replicated to a **Majority Quorum**, and propagate it to followers during replication. Both leaders and followers MUST only serve entries at or below the High-Water Mark so clients never observe uncommitted writes that could roll back after failover.
- **Follower Reads:** Offloading read-only traffic to nearby followers lowers latency and leader load, but follower logs lag the leader's High-Water Mark. Enable follower reads only alongside an explicit `max_staleness_ms` budget and documented `staleness_contract`.

### 2.7 Transactionless Coordination
As Martin Fowler notes in *Transactionless* (drawing on high-volume, heavily partitioned database architectures such as eBay's), distributed transactions across many physical partitions severely degrade throughput and availability—and multi-step business workflows frequently span external resources that lack transaction support altogether.

- **Order commits by criticality:** Execute the most important durable state commit first so partial failures leave recoverable state.
- **Check every commit explicitly:** Inspect the outcome of each step and trigger deterministic compensation, reconciliation, or idempotent retry rather than assuming all-or-nothing atomicity.
- **Combine with fencing & idempotency:** Pair transactionless workflows with Generation Clocks / compare-and-swap versions (`DCP02`, `DCP04`) and idempotent request keys so retries never duplicate side effects.

## 3. Canonical `cluster_config.json` Schema

The CLI auto-discovers `<path>/cluster_config.json` when `--config` / `--cluster-config` is omitted.

```json
{
  "cluster": {
    "nodes": 5,
    "read_quorum": 3,
    "write_quorum": 3,
    "consensus_mode": true,
    "tie_breaker": false
  },
  "leases": [
    {
      "name": "leader-election",
      "lease_ttl_ms": 10000,
      "heartbeat_interval_ms": 2500,
      "fencing_token_enabled": true
    }
  ],
  "replication": {
    "high_water_mark_enforced": true,
    "allow_uncommitted_reads": false,
    "follower_reads": {
      "enabled": true,
      "max_staleness_ms": 500,
      "staleness_contract": "bounded-read-only-500ms"
    }
  }
}
```

### Schema Validation Boundary (Exit `2` vs. Exit `1`)
- **Exit `2` (`INVALID_MANIFEST` / `INVALID_JSON`):** Non-UTF-8 file, malformed JSON, `NaN`/`Infinity`, non-object root, wrong container types for `cluster` (must be object), `leases` (must be array of objects), `replication` (must be object), or `replication.follower_reads` (must be object when non-null).
- **Exit `1` (Rule Findings `DCP01`–`DCP03`, `DCP06`):** Semantic field violations inside valid containers (e.g., `R + W <= N`, `W <= N // 2`, even-node consensus without `tie_breaker`, `fencing_token_enabled != true`, `heartbeat_interval_ms >= lease_ttl_ms / 2`, boolean passed where integer/number is required, or missing `staleness_contract` when follower reads are enabled).

## 4. Concrete Before/After Examples (`DCP01`–`DCP06`)

### 4.1 Quorum Safety (`DCP01`)
**Before (Fails `DCP01` — `R + W <= N` and Even-Node Consensus Without Tie-Breaker):**
```json
{
  "cluster": {
    "nodes": 4,
    "read_quorum": 2,
    "write_quorum": 2,
    "consensus_mode": true
  }
}
```
**After (Passes `DCP01` — Odd `2f + 1` Cluster with Majority Quorum):**
```json
{
  "cluster": {
    "nodes": 5,
    "read_quorum": 3,
    "write_quorum": 3,
    "consensus_mode": true
  }
}
```

### 4.2 Generation Clock / Fencing Token Validation (`DCP02`)
**Before (Fails `DCP02` — Unchecked Storage Write / Unvalidated Token):**
```python
# src/storage/fenced_store.py  <-- FAILS DCP02
class LeaderStore:
    def __init__(self) -> None:
        self._last_gen = 0
        self._data: dict[str, str] = {}

    def write_value(self, key: str, value: str, generation: int) -> None:
        self._last_gen = generation  # plain assignment without comparison!
        self._data[key] = value
```
**After (Passes `DCP02` — Rejects Stale Generations Before Persisting):**
```python
# src/storage/fenced_store.py  <-- PASSES DCP02
class LeaderStore:
    def __init__(self) -> None:
        self._last_gen = 0
        self._data: dict[str, str] = {}

    def write_value(self, key: str, value: str, generation: int) -> None:
        if generation < self._last_gen:
            raise ValueError(f"stale generation {generation} < {self._last_gen}")
        self._last_gen = generation
        self._data[key] = value
```

### 4.3 Bounded Lease TTL & HeartBeat Margin (`DCP03`)
**Before (Fails `DCP03` — Missing/Unbounded TTL):**
```python
lease_client.acquire_lease("partition-0")
lease_client.renew_lease("partition-0", ttl_ms=0)
```
**After (Passes `DCP03` — Finite Positive TTL Keyword):**
```python
lease_client.acquire_lease("partition-0", lease_ttl_ms=10000)
lease_client.renew_lease("partition-0", ttl_ms=10000)
```

### 4.4 Logical Clock Ordering Instead of Wall Clock (`DCP04`)
**Before (Fails `DCP04` — Bare `time.time()` Last-Write-Wins):**
```python
import time

def resolve_conflict(local_val: str, remote_val: str, remote_ts: float) -> str:
    return local_val if time.time() >= remote_ts else remote_val
```
**After (Passes `DCP04` — Lamport Clock / Version Vector Comparison):**
```python
def resolve_conflict(
    local_val: str,
    local_lamport: int,
    remote_val: str,
    remote_lamport: int,
) -> tuple[str, int]:
    if local_lamport >= remote_lamport:
        return local_val, local_lamport
    return remote_val, remote_lamport
```

### 4.5 Singular Update Queue or Per-Handler Lock (`DCP05`)
**Before (Fails `DCP05` — Unsynchronized Concurrent Handler):**
```python
class ClusterCoordinator:
    def __init__(self) -> None:
        self.state: dict[str, str] = {}

    def handle_write(self, key: str, value: str) -> None:
        self.state[key] = value  # concurrent race across handler threads
```
**After (Passes `DCP05` — Singular Update Queue Serialization):**
```python
import queue
import threading

class ClusterCoordinator:
    def __init__(self) -> None:
        self.state: dict[str, str] = {}
        self.update_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self._worker = threading.Thread(target=self._run_queue_loop, daemon=True)
        self._worker.start()

    def handle_write(self, key: str, value: str) -> None:
        self.update_queue.put((key, value))

    def _run_queue_loop(self) -> None:
        while True:
            key, value = self.update_queue.get()
            self.state[key] = value
```

### 4.6 High-Water Mark Bounded Log Reads (`DCP06`)
**Before (Fails `DCP06` — Exposes Uncommitted Tail Entries):**
```python
class ReplicatedLog:
    def __init__(self) -> None:
        self.entries: list[str] = []
        self.high_water_mark = -1

    def read_entries(self, start: int = 0) -> list[str]:
        return self.entries[start:]
```
**After (Passes `DCP06` — Clamps Reads at High-Water Mark):**
```python
class ReplicatedLog:
    def __init__(self) -> None:
        self.entries: list[str] = []
        self.high_water_mark = -1

    def read_entries(self, start: int = 0) -> list[str]:
        if self.high_water_mark < start:
            return []
        return self.entries[start : self.high_water_mark + 1]
```

## 5. Deterministic CLI Contract (`check_distributed_coordination.py`)

```bash
# Audit repository with auto-discovered cluster_config.json
python3 -B scripts/check_distributed_coordination.py . --strict --json

# Audit with an explicit cluster config path (--config or --cluster-config)
python3 -B scripts/check_distributed_coordination.py . --config cluster_config.json --strict --json

# Diff-scoped brownfield gate (keeps cluster_config.json checks active; scopes AST rules)
python3 -B scripts/check_distributed_coordination.py . --diff-only --base-ref HEAD --strict --json

# Explicit changed-files scoping (works outside git working trees)
python3 -B scripts/check_distributed_coordination.py . --changed-files src/coordinator.py --json
```

### Exit Codes
- `0`: Passed (`error_count == 0`, and `warning_count == 0` under `--strict`).
- `1`: One or more `ERROR` findings (or `DCP05` `WARNING` promoted under `--strict`).
- `2`: Fail-closed usage/path/parse/schema/git error (`CLI_USAGE_ERROR`, `PATH_NOT_FOUND`, `INVALID_PATH`, `SYMLINK_ESCAPE`, `READ_ERROR`, `INVALID_JSON`, `INVALID_MANIFEST`, `SYNTAX_ERROR`, `NOT_A_GIT_REPO`, `INVALID_BASE_REF`, `GIT_DIFF_ERROR`, `INVALID_CHANGED_FILES`). Emits valid JSON to `stdout` when `--json` is passed.

## 6. Scoped Read-Only Sub-Agent Boundary

For an autonomous multi-station agentic developer loop, isolate coordination audits inside a narrow read-only specialist:

- **Persona:** *Distributed Coordination & Consensus Auditor* — safety-first, skeptical of wall-clock assumptions and unguarded locks, restricted to verifying quorum math, fencing tokens, lease/heartbeat margins, logical clocks, update queues, and High-Water Mark read bounds.
- **Allowed Tools:** Read-only file/config reads, read-only AST/git inspection, and `scripts/check_distributed_coordination.py --json`.
- **Forbidden Tools:** File write/edit tools, cluster configuration mutations, lease/lock overrides, or bypassing fencing/High-Water Mark checks.
- **Structured Handoff Output:**
  ```json
  {
    "config_path": "cluster_config.json",
    "quorum_status": "SAFE_MAJORITY_2F_PLUS_1",
    "fencing_gaps": ["src/storage/wal_writer.py:42"],
    "clock_or_queue_risks": ["src/replica/merge.py:18"],
    "hwm_violations": []
  }
  ```
