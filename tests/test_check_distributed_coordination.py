#!/usr/bin/env python3
# Copyright 2026 agent-skills contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Black-box acceptance, Red->Green mutation, and regression tests for check_distributed_coordination.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
from typing import Any
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = (
    REPO_ROOT
    / "engineering"
    / "skills"
    / "distributed-coordination-patterns"
    / "scripts"
    / "check_distributed_coordination.py"
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_distributed_coordination.py via python3 -B subprocess."""
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    parsed: dict[str, Any] | None = None
    if "--json" in args and proc.stdout.strip():
        parsed = json.loads(proc.stdout)
    return proc.returncode, parsed, proc.stdout, proc.stderr


def _write_json(path: Path, payload: object) -> Path:
    """Writes formatted JSON to path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def _write_text(path: Path, content: str) -> Path:
    """Writes dedented UTF-8 text to path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
    return path


def _git(repo: Path, *args: str) -> None:
    """Executes git inside an isolated temporary repository."""
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Test Contributor",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Test Contributor",
            "GIT_COMMITTER_EMAIL": "tester@example.com",
        }
    )
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr}"
        )


def _init_git_repo(repo: Path) -> None:
    """Initializes a self-contained temporary git repository."""
    _git(repo, "init")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "Test Contributor")


def _sample_cluster_config() -> dict[str, Any]:
    """Returns a clean canonical cluster_config.json."""
    return {
        "cluster": {
            "nodes": 5,
            "read_quorum": 3,
            "write_quorum": 3,
            "consensus_mode": True,
            "tie_breaker": False,
        },
        "leases": [
            {
                "name": "primary-leader-lease",
                "lease_ttl_ms": 10000,
                "heartbeat_interval_ms": 2500,
                "fencing_token_enabled": True,
            }
        ],
        "replication": {
            "high_water_mark_enforced": True,
            "allow_uncommitted_reads": False,
            "follower_reads": {
                "enabled": True,
                "max_staleness_ms": 500,
                "staleness_contract": "bounded-read-index-staleness",
            },
        },
    }


class _DistributedCoordinationAssertionMixin(unittest.TestCase):
    """Shared JSON contract assertions for check_distributed_coordination.py."""

    def _assert_finding_schema(self, finding: dict[str, Any]) -> None:
        expected_keys = {"severity", "code", "wall", "path", "message", "instruction"}
        self.assertEqual(set(finding.keys()), expected_keys)
        for key in expected_keys:
            self.assertIsInstance(finding[key], str)
            self.assertTrue(finding[key].strip(), f"Empty {key} in {finding}")
        self.assertFalse(
            finding["path"].startswith("/"),
            f"Finding path must be relative POSIX, got {finding['path']!r}",
        )
        instr = finding["instruction"].strip()
        self.assertGreaterEqual(len(instr), 12)
        self.assertGreaterEqual(len(instr.split()), 3)

    def _assert_red(
        self,
        rc: int,
        report: dict[str, Any] | None,
        code: str,
        wall: str,
        *,
        severity: str = "ERROR",
    ) -> list[dict[str, Any]]:
        self.assertEqual(rc, 1)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_distributed_coordination")
        self.assertFalse(report["passed"])
        self.assertGreaterEqual(report["error_count"], 1)
        findings = report["findings"]
        assert isinstance(findings, list)
        matches = [f for f in findings if f["code"] == code]
        self.assertTrue(matches, f"Expected {code}, got findings={findings}")
        for item in matches:
            self._assert_finding_schema(item)
            self.assertEqual(item["wall"], wall)
            self.assertEqual(item["severity"], severity)
        return matches

    def _assert_warning_pass(
        self,
        rc: int,
        report: dict[str, Any] | None,
        code: str,
        wall: str,
    ) -> list[dict[str, Any]]:
        self.assertEqual(rc, 0)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_distributed_coordination")
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertGreaterEqual(report["warning_count"], 1)
        findings = report["findings"]
        assert isinstance(findings, list)
        matches = [f for f in findings if f["code"] == code]
        self.assertTrue(matches, f"Expected {code} warning, got findings={findings}")
        for item in matches:
            self._assert_finding_schema(item)
            self.assertEqual(item["wall"], wall)
            self.assertEqual(item["severity"], "WARNING")
        return matches

    def _assert_green(
        self,
        rc: int,
        report: dict[str, Any] | None,
    ) -> None:
        self.assertEqual(rc, 0)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_distributed_coordination")
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["warning_count"], 0)
        self.assertEqual(report["findings"], [])
        self.assertIsInstance(report["checked_files"], list)
        self.assertEqual(report["checked_files"], sorted(report["checked_files"]))

    def _assert_fatal_error(
        self,
        rc: int,
        report: dict[str, Any] | None,
        stdout: str,
        stderr: str,
        *,
        expected_error: str | None = None,
    ) -> None:
        self.assertEqual(rc, 2, f"Expected exit 2, got {rc}: {stdout} {stderr}")
        self.assertNotIn("Traceback", stdout + stderr)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_distributed_coordination")
        self.assertFalse(report["passed"])
        self.assertIsInstance(report["error"], str)
        self.assertTrue(report["error"].strip())
        self.assertIsInstance(report["message"], str)
        self.assertTrue(report["message"].strip())
        self.assertIsInstance(report["instruction"], str)
        self.assertTrue(report["instruction"].strip())
        if expected_error is not None:
            self.assertEqual(report["error"], expected_error)


class TestDistributedCoordinationCleanAndGuards(
    _DistributedCoordinationAssertionMixin
):
    """Clean baseline acceptance and explicit false-positive guards."""

    def test_clean_repo_with_all_false_positive_guards_passes_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "cluster_config.json", _sample_cluster_config())
            _write_text(
                repo / "src" / "coordinator.py",
                """
                from datetime import datetime
                import queue
                import threading
                import time

                class HybridClock:
                    def __init__(self):
                        self.logical = 0

                    def tick(self) -> tuple[int, int]:
                        self.logical += 1
                        return (int(time.time() * 1000), self.logical)

                class ReplicatedCoordinator:
                    def __init__(self, store, lease_client):
                        self._store = store
                        self._lease_client = lease_client
                        self._lock = threading.Lock()
                        self._last_generation = 0
                        self.update_queue: queue.Queue = queue.Queue()
                        self.log: list[dict] = []
                        self.high_water_mark = 0
                        self.state: dict[str, str] = {}

                    def log_status(self) -> str:
                        now = datetime.now().isoformat()
                        return f"healthy@{now}"

                    def write_entry(self, key: str, value: str, generation: int) -> None:
                        if generation <= self._last_generation:
                            raise ValueError("stale generation token")
                        self._store.persist(key, value, generation=generation)

                    def renew_leadership(self) -> None:
                        self._lease_client.acquire_lease("primary", ttl_ms=10000)

                    def resolve_conflict(self, left: dict, right: dict, hybrid_clock: HybridClock) -> dict:
                        stamped = hybrid_clock.tick()
                        if left["version"] >= right["version"]:
                            return {"winner": left, "hlc": stamped}
                        return {"winner": right, "hlc": stamped}

                    def handle_command(self, cmd: dict) -> None:
                        self.update_queue.put(cmd)

                    def _drain_update_queue(self) -> None:
                        while True:
                            item = self.update_queue.get()
                            if item is None:
                                break
                            self.state[item["key"]] = item["value"]

                    def on_heartbeat(self, peer_id: str) -> None:
                        with self._lock:
                            self.state["last_peer"] = peer_id

                    def read_log(self, start: int) -> list[dict]:
                        return self.log[start : self.high_water_mark]
                """,
            )
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self._assert_green(rc, rep)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("cluster_config.json", rep["checked_files"])
            self.assertIn("src/coordinator.py", rep["checked_files"])

            # Text output smoke check (no --json).
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertTrue(out_txt.strip())
            self.assertEqual(err_txt, "")

    def test_ast_only_mode_and_utf8_bom_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            target = repo / "src" / "clean_replica.py"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(
                b"\xef\xbb\xbfclass CleanReplica:\n"
                b"    def __init__(self):\n"
                b"        self.entries = []\n"
                b"        self.commit_index = 0\n\n"
                b"    def read_entries(self):\n"
                b"        return self.entries[: self.commit_index]\n"
            )
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self._assert_green(rc, rep)


class TestDistributedCoordinationRulesRedToGreen(
    _DistributedCoordinationAssertionMixin
):
    """Red->Green mutation proofs for DCP01 through DCP06."""

    def test_dcp01_quorum_math_even_cluster_and_bool_trap_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red cases: R+W<=N, W<=N/2 (including R+W>N but W<=N//2), even consensus
            # without tie_breaker (explicit and default consensus_mode), out-of-range, and bool traps.
            bad_clusters = [
                {"nodes": 5, "read_quorum": 2, "write_quorum": 3},
                {"nodes": 5, "read_quorum": 4, "write_quorum": 2},
                {"nodes": 4, "read_quorum": 3, "write_quorum": 2, "tie_breaker": True},
                {
                    "nodes": 4,
                    "read_quorum": 2,
                    "write_quorum": 3,
                    "consensus_mode": True,
                    "tie_breaker": False,
                },
                {"nodes": 4, "read_quorum": 2, "write_quorum": 3},
                {"nodes": 3, "read_quorum": 0, "write_quorum": 2},
                {"nodes": 3, "read_quorum": 4, "write_quorum": 2},
                {"nodes": True, "read_quorum": 1, "write_quorum": 1},
                {"nodes": 3, "read_quorum": True, "write_quorum": 2},
                {"nodes": 3, "read_quorum": 2, "write_quorum": False},
            ]
            for cluster_cfg in bad_clusters:
                cfg = _sample_cluster_config()
                cfg["cluster"] = cluster_cfg
                _write_json(repo / "cluster_config.json", cfg)
                rc, rep, _, _ = _run_cli([str(repo), "--json"])
                self._assert_red(rc, rep, "DCP01", "W1-Contract")

            # Green cases: R+W>N & W>N/2 odd cluster, even cluster with tie_breaker,
            # even cluster with consensus_mode=False, and single-node cluster.
            good_clusters = [
                {"nodes": 5, "read_quorum": 3, "write_quorum": 3, "consensus_mode": True},
                {
                    "nodes": 4,
                    "read_quorum": 2,
                    "write_quorum": 3,
                    "consensus_mode": True,
                    "tie_breaker": True,
                },
                {
                    "nodes": 4,
                    "read_quorum": 2,
                    "write_quorum": 3,
                    "consensus_mode": False,
                },
                {"nodes": 1, "read_quorum": 1, "write_quorum": 1, "consensus_mode": True},
            ]
            for cluster_cfg in good_clusters:
                cfg = _sample_cluster_config()
                cfg["cluster"] = cluster_cfg
                _write_json(repo / "cluster_config.json", cfg)
                rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
                self._assert_green(rc_ok, rep_ok)

    def test_dcp02_fencing_token_validation_and_single_file_parent_dir_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Config fencing_token_enabled=False.
            bad_cfg = _sample_cluster_config()
            bad_cfg["leases"][0]["fencing_token_enabled"] = False
            _write_json(repo / "cluster_config.json", bad_cfg)

            # Red 2: Storage write missing fencing token AND write accepting `generation`
            # but only assigning it without Compare/if/assert or downstream forwarding.
            writer_file = _write_text(
                repo / "src" / "storage" / "writer.py",
                """
                class EntryWriter:
                    def __init__(self):
                        self._data = {}
                        self._gen = 0

                    def write_record(self, key: str, value: str) -> None:
                        self._data[key] = value

                    def persist_entry(self, key: str, value: str, generation: int) -> None:
                        self._gen = generation
                        self._data[key] = value
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "DCP02", "W1-Contract")
            self.assertGreaterEqual(len(hits), 3)

            # Single-file parent-dir classification: targeting src/storage/writer.py directly
            # MUST still recognize parent dir "storage" and catch DCP02!
            rc_sf, rep_sf, _, _ = _run_cli([str(writer_file), "--json"])
            sf_hits = self._assert_red(rc_sf, rep_sf, "DCP02", "W1-Contract")
            self.assertGreaterEqual(len(sf_hits), 2)

            # Green: config fencing_token_enabled=True + validated/forwarded fencing token
            # (both explicit param and DTO attribute).
            _write_json(repo / "cluster_config.json", _sample_cluster_config())
            _write_text(
                repo / "src" / "storage" / "writer.py",
                """
                class EntryWriter:
                    def __init__(self, backend):
                        self._backend = backend
                        self._data = {}
                        self._gen = 0

                    def write_record(self, key: str, value: str, generation: int) -> None:
                        if generation <= self._gen:
                            raise ValueError("stale fencing token")
                        self._gen = generation
                        self._data[key] = value

                    def persist_entry(self, req) -> None:
                        assert req.fencing_token > self._gen
                        self._backend.commit(req.key, req.value, epoch=req.fencing_token)
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_dcp03_lease_ttl_and_heartbeat_margin_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Config heartbeat_interval_ms >= lease_ttl_ms / 2 (including exact == boundary),
            # plus non-positive and bool values.
            bad_leases = [
                {
                    "name": "boundary-lease",
                    "lease_ttl_ms": 10000,
                    "heartbeat_interval_ms": 5000,
                    "fencing_token_enabled": True,
                },
                {
                    "name": "zero-ttl",
                    "lease_ttl_ms": 0,
                    "heartbeat_interval_ms": 100,
                    "fencing_token_enabled": True,
                },
                {
                    "name": "bool-ttl",
                    "lease_ttl_ms": True,
                    "heartbeat_interval_ms": 100,
                    "fencing_token_enabled": True,
                },
            ]
            cfg = _sample_cluster_config()
            cfg["leases"] = bad_leases
            _write_json(repo / "cluster_config.json", cfg)

            # Red 2: AST lease calls omitting TTL or passing None / 0 / negative / bool / inf.
            _write_text(
                repo / "src" / "leases.py",
                """
                def bootstrap_leases(client):
                    client.acquire_lease("leader")
                    client.acquire_lock("shard-1", ttl_ms=None)
                    client.grant_lease("worker-a", ttl_ms=0)
                    client.renew_lease("worker-a", ttl_ms=-500)
                    client.elect_leader("cluster-1", ttl_ms=True)
                    client.acquire_lease("worker-b", timeout=float("inf"))
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "DCP03", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 9)

            # Green: heartbeat strictly < ttl/2 (4999 < 5000) + positive finite TTL kwargs.
            good_cfg = _sample_cluster_config()
            good_cfg["leases"] = [
                {
                    "name": "safe-lease",
                    "lease_ttl_ms": 10000,
                    "heartbeat_interval_ms": 4999,
                    "fencing_token_enabled": True,
                }
            ]
            _write_json(repo / "cluster_config.json", good_cfg)
            _write_text(
                repo / "src" / "leases.py",
                """
                def bootstrap_leases(client):
                    client.acquire_lease("leader", ttl_ms=10000)
                    client.acquire_lock("shard-1", ttl_seconds=15)
                    client.grant_lease("worker-a", lease_ttl_ms=8000)
                    client.renew_lease("worker-a", expires_in=30)
                    client.elect_leader("cluster-1", timeout=5.0)
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_dcp04_wall_clock_conflict_ordering_and_ticket_vs_hybrid_clock_guards(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: bare wall-clock ordering in conflict resolution, plus `ticket` param
            # which MUST NOT falsely match logical-clock token `tick`.
            _write_text(
                repo / "src" / "conflicts.py",
                """
                from datetime import datetime
                import time

                def resolve_conflict(ticket: dict, incoming: dict) -> dict:
                    ticket["updated_at"] = time.time()
                    return ticket if ticket["updated_at"] >= incoming["ts"] else incoming

                def last_write_wins(left: dict, right: dict) -> dict:
                    stamp = datetime.utcnow()
                    return left if stamp else right

                class ReplicaNode:
                    def handle_write(self, record: dict) -> dict:
                        record["written_ns"] = time.time_ns()
                        return record
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "DCP04", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 3)

            # Green: HybridClock / version_vector / lamport clock AND benign log_status().
            _write_text(
                repo / "src" / "conflicts.py",
                """
                from datetime import datetime
                import time

                class HybridClock:
                    def __init__(self):
                        self.logical = 0

                    def now(self) -> tuple[int, int]:
                        self.logical += 1
                        return (int(time.time() * 1000), self.logical)

                def resolve_conflict(left: dict, right: dict, hybrid_clock: HybridClock) -> dict:
                    hlc_ts = hybrid_clock.now()
                    return {"winner": left, "hlc": hlc_ts}

                def merge_records(left: dict, right: dict, version_vector: dict) -> dict:
                    return {"left": left, "right": right, "vv": version_vector}

                class ReplicaNode:
                    def log_status(self) -> str:
                        return f"replica-ok:{datetime.now().isoformat()}:{time.time()}"

                    def handle_write(self, record: dict, lamport: int) -> dict:
                        record["lamport"] = lamport + 1
                        return record
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_dcp05_unsynchronized_coordinator_mutation_warning_strict_and_suq_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red/Warning: per-method enforcement across Assign, AugAssign, Subscript,
            # and mutating collection calls (one locked handler MUST NOT exempt unlocked ones).
            _write_text(
                repo / "src" / "cluster_coordinator.py",
                """
                import threading

                class ClusterCoordinator:
                    def __init__(self):
                        self._lock = threading.Lock()
                        self.term = 0
                        self.leader_id = ""
                        self.peers = []
                        self.offsets = {}

                    def start_worker(self):
                        worker = threading.Thread(target=self.on_heartbeat, args=("n1",))
                        return worker

                    def on_locked_event(self, peer_id: str) -> None:
                        with self._lock:
                            self.leader_id = peer_id

                    def on_heartbeat(self, peer_id: str) -> None:
                        self.leader_id = peer_id

                    def handle_vote(self, candidate_id: str) -> None:
                        self.term += 1

                    def receive_offset(self, peer_id: str, offset: int) -> None:
                        self.offsets[peer_id] = offset

                    def append_entries(self, peer_id: str) -> None:
                        self.peers.append(peer_id)
                """,
            )
            # Non-strict: WARNING -> exit 0.
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            w_hits = self._assert_warning_pass(
                rc_w, rep_w, "DCP05", "W3-MonolithLifecycle"
            )
            self.assertEqual(len(w_hits), 4)

            # Strict: promoted to ERROR -> exit 1.
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            s_hits = self._assert_red(rc_s, rep_s, "DCP05", "W3-MonolithLifecycle")
            self.assertEqual(len(s_hits), 4)

            # Green: Singular Update Queue (queue.Queue + consumer loop) AND explicit lock guard.
            _write_text(
                repo / "src" / "cluster_coordinator.py",
                """
                import queue
                import threading

                class ClusterCoordinator:
                    def __init__(self):
                        self._lock = threading.Lock()
                        self.update_queue: queue.Queue = queue.Queue()
                        self.term = 0
                        self.leader_id = ""
                        self.peers = []
                        self.offsets = {}

                    def start_worker(self):
                        worker = threading.Thread(target=self._run_update_loop)
                        return worker

                    def _run_update_loop(self) -> None:
                        while True:
                            event = self.update_queue.get()
                            if event is None:
                                break
                            self.term += 1
                            self.offsets[event["peer"]] = event["offset"]

                    def on_heartbeat(self, peer_id: str) -> None:
                        self.update_queue.put({"peer": peer_id, "offset": 1})

                    def handle_vote(self, candidate_id: str) -> None:
                        with self._lock:
                            self.term += 1
                            self.leader_id = candidate_id

                    def append_entries(self, peer_id: str) -> None:
                        with self._lock:
                            self.peers.append(peer_id)
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_dcp06_high_water_mark_uncommitted_reads_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Config HWM disabled, uncommitted reads allowed, follower_reads missing contract.
            bad_cfg = _sample_cluster_config()
            bad_cfg["replication"] = {
                "high_water_mark_enforced": False,
                "allow_uncommitted_reads": True,
                "follower_reads": {
                    "enabled": True,
                    "max_staleness_ms": 0,
                    "staleness_contract": "",
                },
            }
            _write_json(repo / "cluster_config.json", bad_cfg)

            # Red 2: Replicated-log reader slicing, indexing, iterating, and returning log
            # without referencing high_water_mark / commit_index.
            _write_text(
                repo / "src" / "wal_reader.py",
                """
                class ReplicatedLogReader:
                    def __init__(self):
                        self.log = []
                        self.entries = []
                        self._log = []
                        self._entries = []

                    def read_log(self, start: int):
                        return self.log[start:]

                    def get_entry(self, idx: int):
                        return self.entries[idx]

                    def read_entries(self):
                        return list(self._log)

                    def serve_read(self):
                        return self._entries
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "DCP06", "W2-Parity")
            self.assertGreaterEqual(len(hits), 7)

            # Green: config enforces HWM + bounded follower reads, and every reader bounds by HWM/commit_index.
            _write_json(repo / "cluster_config.json", _sample_cluster_config())
            _write_text(
                repo / "src" / "wal_reader.py",
                """
                class ReplicatedLogReader:
                    def __init__(self):
                        self.log = []
                        self.entries = []
                        self._log = []
                        self._entries = []
                        self.high_water_mark = 0
                        self.commit_index = 0

                    def read_log(self, start: int):
                        return self.log[start : self.high_water_mark]

                    def get_entry(self, idx: int):
                        if idx >= self.commit_index:
                            raise IndexError("entry not yet committed")
                        return self.entries[idx]

                    def read_entries(self):
                        return list(self._log[: self.high_water_mark])

                    def serve_read(self):
                        return self._entries[: self.commit_index]
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_adversarial_edge_cases_bool_traps_threadpool_and_non_coord_exempt(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: omitted fencing_token_enabled, bool heartbeat_interval_ms, bool max_staleness_ms,
            # ThreadPoolExecutor unsynchronized state machine, for-loop & len() log readers without HWM.
            bad_cfg = {
                "cluster": {"nodes": 3, "read_quorum": 2, "write_quorum": 2},
                "leases": [
                    {
                        "name": "missing-fence-and-bool-hb",
                        "lease_ttl_ms": 10000,
                        "heartbeat_interval_ms": True,
                    }
                ],
                "replication": {
                    "high_water_mark_enforced": True,
                    "follower_reads": {
                        "enabled": True,
                        "max_staleness_ms": True,
                        "staleness_contract": "bounded",
                    },
                },
            }
            _write_json(repo / "cluster_config.json", bad_cfg)
            _write_text(
                repo / "src" / "edge_cases.py",
                """
                from concurrent.futures import ThreadPoolExecutor
                import math
                import time

                def renew_unbounded(client):
                    client.acquire_lease("primary", ttl_ms=math.inf)

                class ConflictResolver:
                    def pick_winner(self, left: dict, right: dict) -> dict:
                        return left if time.time() > right["ts"] else right

                class ConsensusStateMachine:
                    def __init__(self):
                        self._pool = ThreadPoolExecutor(max_workers=2)
                        self.log = []
                        self._log = []
                        self.state = {}

                    def request_vote(self, node_id: str) -> None:
                        self.state[node_id] = "voted"

                    def fetch_committed(self) -> list:
                        return [entry for entry in self.log]

                    def read_entry(self) -> list:
                        return self._log[: len(self._log)]
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 1)
            assert rep is not None
            codes = {f["code"] for f in rep["findings"]}
            for expected_code in ("DCP02", "DCP03", "DCP04", "DCP05", "DCP06"):
                self.assertIn(
                    expected_code, codes, f"Missing {expected_code} in {rep['findings']}"
                )

            # Green: non-coordination UI module save_text exempt from DCP02,
            # downstream forwarding for DCP02, SimpleQueue + put_nowait + acquire/release
            # + read-only handler for DCP05, follower_reads disabled for DCP06, and direct
            # single-file cluster_config.json target + --cluster-config alias.
            green_repo = Path(tmp) / "green_edge"
            good_cfg = _sample_cluster_config()
            good_cfg["replication"]["follower_reads"] = {"enabled": False}
            cfg_path = _write_json(green_repo / "cluster_config.json", good_cfg)
            _write_text(
                green_repo / "src" / "ui" / "formatter.py",
                """
                class TextFormatter:
                    def save_text(self, text: str) -> str:
                        return text.strip()
                """,
            )
            _write_text(
                green_repo / "src" / "raft_broker.py",
                """
                import queue
                import threading

                class RaftBroker:
                    def __init__(self, wal):
                        self._wal = wal
                        self._lock = threading.Lock()
                        self.mailbox: queue.SimpleQueue = queue.SimpleQueue()
                        self.log = []
                        self.hwm = 0
                        self.committed_offset = 0
                        self.term = 0

                    def put_value(self, key: str, value: str, term: int) -> None:
                        with self._lock:
                            self._wal.append(key, value, term=term)

                    def on_ping(self) -> int:
                        return self.term

                    def on_command(self, cmd: dict) -> None:
                        self.mailbox.put_nowait(cmd)

                    def handle_term_bump(self, new_term: int) -> None:
                        self._lock.acquire()
                        try:
                            self.term = new_term
                        finally:
                            self._lock.release()

                    def read_log_slice(self) -> list:
                        return self.log[: self.hwm]

                    def fetch_committed_entries(self) -> list:
                        return self.log[: self.committed_offset]
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(green_repo), "--strict", "--json"]
            )
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

            rc_cfg, rep_cfg, out_cfg, err_cfg = _run_cli(
                [str(cfg_path), "--strict", "--json"]
            )
            self.assertEqual(rc_cfg, 0, out_cfg + err_cfg)
            self._assert_green(rc_cfg, rep_cfg)

            rc_alias, rep_alias, out_alias, err_alias = _run_cli(
                [
                    str(green_repo),
                    "--cluster-config",
                    str(cfg_path),
                    "--strict",
                    "--json",
                ]
            )
            self.assertEqual(rc_alias, 0, out_alias + err_alias)
            self._assert_green(rc_alias, rep_alias)


class TestDistributedCoordinationDiffOnlyAndFailClosed(
    _DistributedCoordinationAssertionMixin
):
    """Tests --diff-only, --changed-files, single-file mode, and exit-2 fail-closed behavior."""

    def test_diff_only_hunk_intersection_untracked_single_file_and_zero_commit(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "git_repo"
            repo.mkdir()
            _init_git_repo(repo)

            # Baseline commit with pre-existing brownfield DCP03/DCP06 debt.
            _write_json(repo / "cluster_config.json", _sample_cluster_config())
            _write_text(
                repo / "src" / "untouched_debt.py",
                """
                def old_lease(client):
                    client.acquire_lease("legacy")
                """,
            )
            _write_text(
                repo / "src" / "spanned.py",
                """
                def untouched_lease(client):
                    client.acquire_lease("old-lock")

                def touched_lease(client):
                    client.acquire_lease("new-lock", ttl_ms=5000)
                """,
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Introduce DCP03 only on touched_lease + add untracked DCP06 file + SKIP_DIRS file.
            _write_text(
                repo / "src" / "spanned.py",
                """
                def untouched_lease(client):
                    client.acquire_lease("old-lock")

                def touched_lease(client):
                    client.acquire_lease("new-lock")
                """,
            )
            _write_text(
                repo / "src" / "untracked_reader.py",
                """
                class FreshReader:
                    def __init__(self):
                        self.log = []

                    def read_log(self, start: int):
                        return self.log[start:]
                """,
            )
            _write_text(
                repo / "node_modules" / "ignored.py",
                """
                def ignored_lease(client):
                    client.acquire_lease("ignored")
                """,
            )

            rc, rep, out, err = _run_cli([str(repo), "--diff-only", "--json"])
            self.assertEqual(rc, 1, out + err)
            assert rep is not None
            self.assertTrue(rep["diff_only"])
            paths = " ".join(f["path"] for f in rep["findings"])
            self.assertNotIn("untouched_debt.py", paths)
            self.assertNotIn("node_modules", paths)
            spanned_hits = [f for f in rep["findings"] if "spanned.py" in f["path"]]
            self.assertEqual(len(spanned_hits), 1)
            self.assertEqual(spanned_hits[0]["code"], "DCP03")
            self.assertIn("untracked_reader.py", paths)

            # Single-file target under --diff-only inside git repo.
            rc_sf, rep_sf, out_sf, err_sf = _run_cli(
                [str(repo / "src" / "spanned.py"), "--diff-only", "--json"]
            )
            self.assertEqual(rc_sf, 1, out_sf + err_sf)
            sf_hits = self._assert_red(rc_sf, rep_sf, "DCP03", "W3-MonolithLifecycle")
            self.assertEqual(len(sf_hits), 1)

            # Zero-commit git repo fallback.
            zrepo = root / "zero_repo"
            zrepo.mkdir()
            _init_git_repo(zrepo)
            _write_text(
                zrepo / "src" / "staged_bad.py",
                """
                def acquire_bad(client):
                    client.acquire_lease("zero-commit")
                """,
            )
            _git(zrepo, "add", "src/staged_bad.py")
            rc_z, rep_z, _, _ = _run_cli([str(zrepo), "--diff-only", "--json"])
            self._assert_red(rc_z, rep_z, "DCP03", "W3-MonolithLifecycle")

            # Config checks stay active under --diff-only even when cluster_config.json is untouched,
            # AND git mv renamed file + explicit valid --base-ref HEAD~1 work cleanly.
            crepo = root / "cfg_diff_repo"
            crepo.mkdir()
            _init_git_repo(crepo)
            bad_cfg = _sample_cluster_config()
            bad_cfg["cluster"] = {"nodes": 5, "read_quorum": 2, "write_quorum": 3}
            _write_json(crepo / "cluster_config.json", bad_cfg)
            _write_text(
                crepo / "src" / "mover.py",
                """
                def move_lease(client):
                    client.acquire_lease("moved")
                """,
            )
            _git(crepo, "add", "-A")
            _git(crepo, "commit", "-m", "commit1")
            _git(crepo, "mv", "src/mover.py", "src/moved_lease.py")
            _git(crepo, "commit", "-m", "commit2")

            rc_mv, rep_mv, out_mv, err_mv = _run_cli(
                [str(crepo), "--diff-only", "--base-ref", "HEAD~1", "--json"]
            )
            self.assertEqual(rc_mv, 1, out_mv + err_mv)
            assert rep_mv is not None
            mv_codes = {f["code"] for f in rep_mv["findings"]}
            self.assertIn("DCP01", mv_codes)
            self.assertIn("DCP03", mv_codes)
            self.assertTrue(
                any("moved_lease.py" in f["path"] for f in rep_mv["findings"])
            )

    def test_changed_files_and_fail_closed_exit_2_matrix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            _write_text(repo / "src" / "clean.py", "def ok():\n    return 1\n")
            _write_text(
                repo / "src" / "bad_ignored.py",
                """
                def acquire_bad(client):
                    client.acquire_lease("ignored-by-changed-files")
                """,
            )
            outside = _write_text(root / "outside.py", "def out():\n    return 2\n")

            # Valid --changed-files scopes cleanly to src/clean.py.
            rc_cf, rep_cf, _, _ = _run_cli(
                [str(repo), "--changed-files", "src/clean.py", "--strict", "--json"]
            )
            self._assert_green(rc_cf, rep_cf)
            assert rep_cf is not None
            self.assertTrue(rep_cf["diff_only"])

            # Invalid/escaping --changed-files -> exit 2.
            for bad_cf in (
                "",
                "   ",
                "src/missing.py",
                str(repo / "src"),
                "../outside.py",
                str(outside),
            ):
                rc, rep, out, err = _run_cli(
                    [str(repo), "--changed-files", bad_cf, "--json"]
                )
                self._assert_fatal_error(rc, rep, out, err)

            (repo / "src" / "bad_ignored.py").unlink()

            # 1) JSON-aware CLI usage error -> exit 2.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal_error(
                rc_u, rep_u, out_u, err_u, expected_error="CLI_USAGE_ERROR"
            )

            # 2) Non-git temp dir with --diff-only -> exit 2 (NOT_A_GIT_REPO) in JSON & text mode.
            rc_ng, rep_ng, out_ng, err_ng = _run_cli([str(repo), "--diff-only", "--json"])
            self._assert_fatal_error(
                rc_ng, rep_ng, out_ng, err_ng, expected_error="NOT_A_GIT_REPO"
            )
            rc_ng_txt, _, out_ng_txt, err_ng_txt = _run_cli([str(repo), "--diff-only"])
            self.assertEqual(rc_ng_txt, 2)
            self.assertNotIn("Traceback", out_ng_txt + err_ng_txt)
            self.assertTrue((out_ng_txt + err_ng_txt).strip())

            # 3) Invalid --base-ref in git repo -> exit 2.
            grepo = root / "grepo"
            grepo.mkdir()
            _init_git_repo(grepo)
            _write_text(grepo / "app.py", "def ok():\n    return 1\n")
            _git(grepo, "add", "-A")
            _git(grepo, "commit", "-m", "init")
            rc_ref, rep_ref, out_ref, err_ref = _run_cli(
                [
                    str(grepo),
                    "--diff-only",
                    "--base-ref",
                    "no-such-ref-999",
                    "--json",
                ]
            )
            self._assert_fatal_error(
                rc_ref, rep_ref, out_ref, err_ref, expected_error="INVALID_BASE_REF"
            )

            # 4) Missing positional path, missing explicit --config, and directory --config -> exit 2.
            for args in (
                [str(root / "missing_dir"), "--json"],
                [str(repo), "--config", str(root / "missing_config.json"), "--json"],
                [str(repo), "--config", str(repo / "src"), "--json"],
            ):
                rc_m, rep_m, out_m, err_m = _run_cli(args)
                self._assert_fatal_error(rc_m, rep_m, out_m, err_m)

            # Non-UTF-8 config -> READ_ERROR exit 2.
            bad_utf8_cfg = root / "bad_utf8_cluster.json"
            bad_utf8_cfg.write_bytes(b"\xff\xfe{}")
            rc_uc, rep_uc, out_uc, err_uc = _run_cli(
                [str(repo), "--config", str(bad_utf8_cfg), "--json"]
            )
            self._assert_fatal_error(
                rc_uc, rep_uc, out_uc, err_uc, expected_error="READ_ERROR"
            )

            # 5) Strict RFC-8259 NaN / Infinity / malformed JSON -> exit 2 (INVALID_JSON).
            for idx, raw_json in enumerate(
                (
                    '{"cluster": {"nodes": NaN}}',
                    '{"leases": [{"lease_ttl_ms": Infinity}]}',
                    '{"leases": [{"lease_ttl_ms": -Infinity}]}',
                    '{"cluster": {broken',
                )
            ):
                bad_cfg = _write_text(root / f"bad_json_{idx}.json", raw_json)
                rc_j, rep_j, out_j, err_j = _run_cli(
                    [str(repo), "--config", str(bad_cfg), "--json"]
                )
                self._assert_fatal_error(
                    rc_j, rep_j, out_j, err_j, expected_error="INVALID_JSON"
                )

            # 6) Malformed manifest containers -> exit 2 (INVALID_MANIFEST).
            for idx, raw_manifest in enumerate(
                (
                    "[1, 2]",
                    '{"cluster": "not-an-object"}',
                    '{"leases": "not-a-list"}',
                    '{"leases": ["not-an-object"]}',
                    '{"replication": []}',
                    '{"replication": {"high_water_mark_enforced": true, "follower_reads": "bad"}}',
                )
            ):
                bad_m = _write_text(root / f"bad_manifest_{idx}.json", raw_manifest)
                rc_im, rep_im, out_im, err_im = _run_cli(
                    [str(repo), "--config", str(bad_m), "--json"]
                )
                self._assert_fatal_error(
                    rc_im, rep_im, out_im, err_im, expected_error="INVALID_MANIFEST"
                )

            # 7) Python SYNTAX_ERROR and non-UTF-8 READ_ERROR -> exit 2.
            r_syn = root / "r_syn"
            _write_text(r_syn / "broken.py", "def broken(:\n    pass\n")
            rc_syn, rep_syn, out_syn, err_syn = _run_cli([str(r_syn), "--json"])
            self._assert_fatal_error(
                rc_syn, rep_syn, out_syn, err_syn, expected_error="SYNTAX_ERROR"
            )

            r_bin = root / "r_bin"
            r_bin.mkdir()
            (r_bin / "binary.py").write_bytes(b"\xff\xfe\x00def x(): pass\n")
            rc_bin, rep_bin, out_bin, err_bin = _run_cli([str(r_bin), "--json"])
            self._assert_fatal_error(
                rc_bin, rep_bin, out_bin, err_bin, expected_error="READ_ERROR"
            )

            # 8) Symlink escapes: auto-discovered & explicit --config symlink -> SYMLINK_ESCAPE,
            # while escaping .py symlink inside tree walk is skipped safely.
            ext_cfg = _write_json(root / "ext_cluster.json", _sample_cluster_config())

            r_auto_sym = root / "r_auto_sym"
            _write_text(r_auto_sym / "ok.py", "def ok():\n    return 1\n")
            os.symlink(ext_cfg, r_auto_sym / "cluster_config.json")
            rc_as, rep_as, out_as, err_as = _run_cli([str(r_auto_sym), "--json"])
            self._assert_fatal_error(
                rc_as, rep_as, out_as, err_as, expected_error="SYMLINK_ESCAPE"
            )

            r_exp_sym = root / "r_exp_sym"
            _write_text(r_exp_sym / "ok.py", "def ok():\n    return 1\n")
            sym_cfg = r_exp_sym / "custom_cluster.json"
            os.symlink(ext_cfg, sym_cfg)
            rc_es, rep_es, out_es, err_es = _run_cli(
                [str(r_exp_sym), "--config", str(sym_cfg), "--json"]
            )
            self._assert_fatal_error(
                rc_es, rep_es, out_es, err_es, expected_error="SYMLINK_ESCAPE"
            )

            r_walk_sym = root / "r_walk_sym"
            _write_text(r_walk_sym / "ok.py", "def ok():\n    return 1\n")
            ext_bad_py = _write_text(
                root / "ext_bad.py",
                "def bad(c):\n    c.acquire_lease('escaped')\n",
            )
            os.symlink(ext_bad_py, r_walk_sym / "linked_outside.py")
            rc_ws, rep_ws, out_ws, err_ws = _run_cli(
                [str(r_walk_sym), "--strict", "--json"]
            )
            self.assertEqual(rc_ws, 0, out_ws + err_ws)
            self._assert_green(rc_ws, rep_ws)


class TestDistributedCoordinationR2Regressions(
    _DistributedCoordinationAssertionMixin
):
    """Permanent R1->R2 class-level Red->Green regressions (M4.1-M4.4)."""

    def test_m4_1_dcp04_wall_clock_tainted_vars_and_payment_term_vs_genuine_logical_clocks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: wall-clock tainted variables (now_epoch/epoch = time.time()) and unrelated
            # business identifier (payment_term) MUST NOT bypass DCP04.
            _write_text(
                repo / "src" / "conflicts.py",
                """
                import time

                def resolve_conflict(left: dict, right: dict) -> dict:
                    now_epoch = time.time()
                    return left if now_epoch > right["ts"] else right

                def merge_replicas(left: dict, right: dict) -> dict:
                    epoch = time.time()
                    return {**left, "merged_at": epoch}

                def reconcile_invoice(left: dict, right: dict, payment_term: int) -> dict:
                    ts = time.time()
                    return {"winner": left if ts > right["ts"] else right, "days": payment_term}
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DCP04", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 3)

            # Green: genuine logical clocks (raft_term, lamport, hlc, version_vector) pass cleanly.
            _write_text(
                repo / "src" / "conflicts.py",
                """
                def resolve_conflict(left: dict, right: dict, raft_term: int) -> dict:
                    return {"winner": left, "raft_term": raft_term}

                def merge_replicas(left: dict, right: dict, lamport: int) -> dict:
                    return {"winner": left, "lamport": lamport + 1}

                def reconcile_invoice(left: dict, right: dict, hlc, version_vector: dict) -> dict:
                    return {"winner": left, "hlc": hlc.now(), "vv": version_vector}
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m4_2_dcp05_nested_thread_and_executor_closures_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red/Warning: nested Thread(target=_worker) and executor.submit(_worker) closures
            # mutating self.<attr> without a lock or Singular Update Queue MUST be caught by DCP05.
            _write_text(
                repo / "src" / "closure_coordinator.py",
                """
                from concurrent.futures import ThreadPoolExecutor
                import threading

                class ClosureCoordinator:
                    def __init__(self):
                        self._pool = ThreadPoolExecutor(max_workers=2)
                        self.term = 0
                        self.peers = []

                    def spawn_thread_mutation(self, peer_id: str) -> None:
                        def _worker():
                            self.peers.append(peer_id)

                        t = threading.Thread(target=_worker)
                        t.start()

                    def spawn_executor_mutation(self) -> None:
                        def _bump():
                            self.term += 1

                        self._pool.submit(_bump)
                """,
            )
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            w_hits = self._assert_warning_pass(
                rc_w, rep_w, "DCP05", "W3-MonolithLifecycle"
            )
            self.assertGreaterEqual(len(w_hits), 2)

            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            s_hits = self._assert_red(rc_s, rep_s, "DCP05", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(s_hits), 2)

            # Green: locked closure and queue-enqueuing closure pass cleanly.
            _write_text(
                repo / "src" / "closure_coordinator.py",
                """
                from concurrent.futures import ThreadPoolExecutor
                import queue
                import threading

                class ClosureCoordinator:
                    def __init__(self):
                        self._lock = threading.Lock()
                        self._pool = ThreadPoolExecutor(max_workers=2)
                        self.update_queue: queue.Queue = queue.Queue()
                        self.term = 0
                        self.peers = []

                    def spawn_thread_mutation(self, peer_id: str) -> None:
                        def _worker():
                            self.update_queue.put({"peer": peer_id})

                        t = threading.Thread(target=_worker)
                        t.start()

                    def spawn_executor_mutation(self) -> None:
                        def _bump():
                            with self._lock:
                                self.term += 1

                        self._pool.submit(_bump)
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m4_3_dcp06_log_or_print_only_hwm_caught_vs_behavioral_clamping_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: merely logging or printing self.high_water_mark without clamping the read
            # MUST still be caught by DCP06.
            _write_text(
                repo / "src" / "wal_reader.py",
                """
                import logging

                logger = logging.getLogger(__name__)

                class ReplicatedLogReader:
                    def __init__(self):
                        self.log = []
                        self.entries = []
                        self.high_water_mark = 0

                    def read_log(self, start: int):
                        logger.info("hwm=%s", self.high_water_mark)
                        return self.log[start:]

                    def read_entries(self, idx: int):
                        print(self.high_water_mark)
                        return self.entries[idx]
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DCP06", "W2-Parity")
            self.assertEqual(len(hits), 2)

            # Green: behavioral clamping via slice bound and min(idx, self.high_water_mark) passes.
            _write_text(
                repo / "src" / "wal_reader.py",
                """
                class ReplicatedLogReader:
                    def __init__(self):
                        self.log = []
                        self.entries = []
                        self.high_water_mark = 0

                    def read_log(self, start: int):
                        return self.log[start : self.high_water_mark]

                    def read_entries(self, idx: int):
                        bound = min(idx, self.high_water_mark)
                        return self.entries[:bound]
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m4_4_dcp02_dict_dto_fencing_tokens_validated_or_forwarded_vs_assigned(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: dict-DTO fencing token merely assigned without validation or forwarding
            # MUST fail DCP02.
            _write_text(
                repo / "src" / "storage" / "dict_writer.py",
                """
                class DictEntryWriter:
                    def __init__(self):
                        self._data = {}
                        self._gen = 0

                    def write_record(self, req: dict) -> None:
                        self._gen = req["fencing_token"]
                        self._data[req["key"]] = req["value"]

                    def persist_entry(self, req: dict) -> None:
                        token = req.get("fencing_token")
                        self._gen = token
                        self._data[req["key"]] = req["value"]
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DCP02", "W1-Contract")
            self.assertEqual(len(hits), 2)

            # Green: dict-DTO req["fencing_token"] / req.get("fencing_token") validated or forwarded.
            _write_text(
                repo / "src" / "storage" / "dict_writer.py",
                """
                class DictEntryWriter:
                    def __init__(self, backend):
                        self._backend = backend
                        self._data = {}
                        self._gen = 0

                    def write_record(self, req: dict) -> None:
                        if req["fencing_token"] <= self._gen:
                            raise ValueError("stale fencing token")
                        self._gen = req["fencing_token"]
                        self._data[req["key"]] = req["value"]

                    def persist_entry(self, req: dict) -> None:
                        token = req.get("fencing_token")
                        if token is None or token <= self._gen:
                            raise ValueError("missing or stale fencing token")
                        self._backend.commit(req["key"], req["value"], fencing_token=token)

                    def commit_forwarded(self, req: dict) -> None:
                        self._backend.commit(
                            req["key"],
                            req["value"],
                            fencing_token=req["fencing_token"],
                        )
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


class TestDistributedCoordinationGate2Regressions(
    _DistributedCoordinationAssertionMixin
):
    """Permanent Gate 2 P0/P1 regression tests (P0-1, P0-2, Shard2 P1-1..P1-4)."""

    def test_p0_1_non_utf8_git_diff_sibling_and_missing_git_on_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "git_repo"
            repo.mkdir()
            _init_git_repo(repo)

            sibling = repo / "notes" / "legacy.txt"
            sibling.parent.mkdir(parents=True, exist_ok=True)
            sibling.write_bytes(b"header\nlatin1-before\n")
            _write_text(repo / "src" / "clean.py", "def ok(x):\n    return x\n")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            sibling.write_bytes(b"header\n\xff\xfe\x80\x81\n")
            _write_text(repo / "src" / "clean.py", "def ok(x):\n    return x + 1\n")

            rc_diff, rep_diff, out_diff, err_diff = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self.assertEqual(rc_diff, 0, out_diff + err_diff)
            self.assertNotIn("Traceback", out_diff + err_diff)
            self.assertNotIn("UnicodeDecodeError", out_diff + err_diff)
            self._assert_green(rc_diff, rep_diff)

            empty_bin = root / "empty_bin"
            empty_bin.mkdir()
            no_git_env = {
                k: v for k, v in os.environ.items() if k != "PATH"
            } | {"PATH": str(empty_bin)}

            rc_cf, rep_cf, out_cf, err_cf = _run_cli(
                [str(repo), "--changed-files", "src/clean.py", "--strict", "--json"],
                env=no_git_env,
            )
            self.assertEqual(rc_cf, 0, out_cf + err_cf)
            self._assert_green(rc_cf, rep_cf)

            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [str(repo), "--diff-only", "--json"],
                env=no_git_env,
            )
            self._assert_fatal_error(
                rc_ng, rep_ng, out_ng, err_ng, expected_error="GIT_DIFF_ERROR"
            )

    def test_p0_2_deep_valid_python_asts_no_recursion_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            elif_lines = ["def route_code(code: int) -> int:", "    if code == 0:", "        return 0"]
            for i in range(1, 1000):
                elif_lines.append(f"    elif code == {i}:")
                elif_lines.append(f"        return {i}")
            elif_lines.append("    return -1\n")
            _write_text(repo / "src" / "deep_elif.py", "\n".join(elif_lines))

            plus_expr = " + ".join(["x"] * 1000)
            _write_text(
                repo / "src" / "deep_add.py",
                f"def sum_many(x: int) -> int:\n    return {plus_expr}\n",
            )

            unary_expr = ("not " * 1000) + "flag"
            _write_text(
                repo / "src" / "deep_unary.py",
                f"def invert_many(flag: bool) -> bool:\n    return {unary_expr}\n",
            )

            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self.assertNotIn("Traceback", out + err)
            self.assertNotIn("RecursionError", out + err)
            self._assert_green(rc, rep)

    def test_p1_1_dcp02_ordinary_modules_and_craft_parent_dir_no_false_positive(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "app"
            for mod_name in ("release.py", "wallet.py", "drafts.py", "clock.py", "block.py"):
                _write_text(
                    repo / "src" / mod_name,
                    """
                    class LocalService:
                        def __init__(self):
                            self._items = {}

                        def write_summary(self, key: str, value: str) -> None:
                            self._items[key] = value

                        def save_draft(self, key: str, value: str) -> None:
                            self._items[key] = value
                    """,
                )
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self._assert_green(rc, rep)

            craft_file = _write_text(
                root / "product-and-craft" / "ui" / "formatter.py",
                """
                class UiFormatter:
                    def save_layout(self, name: str, data: dict) -> dict:
                        return {name: data}

                    def write_theme(self, theme: str) -> str:
                        return theme.lower()
                """,
            )
            rc_sf, rep_sf, out_sf, err_sf = _run_cli(
                [str(craft_file), "--strict", "--json"]
            )
            self.assertEqual(rc_sf, 0, out_sf + err_sf)
            self._assert_green(rc_sf, rep_sf)

    def test_p1_2_dcp05_event_worker_second_state_caught_vs_sync_primitives_exempt(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: unguarded mutations on self.events, self.last_event, self.event_index,
            # self.workers, and self.last_second MUST be caught by DCP05.
            _write_text(
                repo / "src" / "broker_state.py",
                """
                import threading

                class EventCoordinator:
                    def __init__(self):
                        self.events = []
                        self.last_event = ""
                        self.event_index = 0
                        self.workers = []
                        self.last_second = 0

                    def start(self):
                        return threading.Thread(target=self.on_event, args=("e1",))

                    def on_event(self, ev: str) -> None:
                        self.events.append(ev)

                    def handle_event(self, ev: str) -> None:
                        self.last_event = ev

                    def receive_tick(self) -> None:
                        self.event_index += 1

                    def on_worker_join(self, worker_id: str) -> None:
                        self.workers.append(worker_id)

                    def heartbeat(self, sec: int) -> None:
                        self.last_second = sec
                """,
            )
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            w_hits = self._assert_warning_pass(
                rc_w, rep_w, "DCP05", "W3-MonolithLifecycle"
            )
            self.assertEqual(len(w_hits), 5)

            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            s_hits = self._assert_red(rc_s, rep_s, "DCP05", "W3-MonolithLifecycle")
            self.assertEqual(len(s_hits), 5)

            # Green: genuine threading.Event, Lock, and Queue attributes remain exempted.
            _write_text(
                repo / "src" / "broker_state.py",
                """
                import queue
                import threading

                class EventCoordinator:
                    def __init__(self):
                        self._lock = threading.Lock()
                        self._stop_event = threading.Event()
                        self.update_queue: queue.Queue = queue.Queue()
                        self.events = []
                        self.last_event = ""

                    def start(self):
                        return threading.Thread(target=self.on_event, args=("e1",))

                    def on_shutdown(self) -> None:
                        self._stop_event.set()

                    def on_reset(self) -> None:
                        self._stop_event.clear()

                    def on_event(self, ev: str) -> None:
                        self.update_queue.put(ev)

                    def handle_event(self, ev: str) -> None:
                        with self._lock:
                            self.events.append(ev)
                            self.last_event = ev
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_p1_3_dcp06_standard_logger_calls_on_self_log_not_false_positive(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "src" / "logger_reader.py",
                """
                import logging

                class CatalogService:
                    def __init__(self, store):
                        self._log = logging.getLogger(__name__)
                        self.log = logging.getLogger("catalog")
                        self._store = store

                    def get_entry_metadata(self, key: str) -> dict:
                        self._log.info("fetching key=%s", key)
                        return self._store.lookup(key)

                    def read_entry_summary(self, key: str) -> dict:
                        self.log.debug("reading summary for %s", key)
                        self._log.warning("cache miss for %s", key)
                        return {"key": key}
                """,
            )
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self._assert_green(rc, rep)

    def test_p1_4_explicit_single_file_under_test_or_tests_ancestor_is_audited(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Explicit single-file target under ancestor dir named "test/" with DCP02 defect.
            writer_under_test = _write_text(
                root / "test" / "src" / "storage" / "writer.py",
                """
                class StorageWriter:
                    def __init__(self):
                        self._store = {}

                    def write_record(self, key: str, value: str) -> None:
                        self._store[key] = value
                """,
            )
            rc1, rep1, out1, err1 = _run_cli([str(writer_under_test), "--json"])
            self.assertEqual(rc1, 1, out1 + err1)
            assert rep1 is not None
            self.assertTrue(rep1["checked_files"], "Single file must not be silently skipped")
            self._assert_red(rc1, rep1, "DCP02", "W1-Contract")

            # Explicit single-file target under ancestor dir named "tests/" with DCP03 defect.
            lease_under_tests = _write_text(
                root / "tests" / "src" / "leases.py",
                """
                def take_lock(client):
                    client.acquire_lease("primary")
                """,
            )
            rc2, rep2, out2, err2 = _run_cli([str(lease_under_tests), "--json"])
            self.assertEqual(rc2, 1, out2 + err2)
            assert rep2 is not None
            self.assertTrue(rep2["checked_files"], "Single file must not be silently skipped")
            self._assert_red(rc2, rep2, "DCP03", "W3-MonolithLifecycle")


if __name__ == "__main__":
    unittest.main()
