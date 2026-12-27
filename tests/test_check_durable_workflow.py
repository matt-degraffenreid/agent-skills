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
"""Red->Green broken-variant mutation proofs for check_durable_workflow.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (
    REPO_ROOT
    / "agent-architecture"
    / "skills"
    / "durable-agent-execution"
    / "scripts"
    / "check_durable_workflow.py"
)


def _run_cli(*args: str, cwd: Path | None = None) -> tuple[int, dict[str, object], str]:
    """Runs check_durable_workflow.py in a clean python -B subprocess."""
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=False,
    )
    payload: dict[str, object] = {}
    if proc.stdout.strip().startswith("{"):
        payload = json.loads(proc.stdout)
    return proc.returncode, payload, proc.stderr


def _git(repo: Path, *args: str) -> None:
    """Runs git inside a temporary test repository."""
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test Runner",
        "GIT_AUTHOR_EMAIL": "runner@example.com",
        "GIT_COMMITTER_NAME": "Test Runner",
        "GIT_COMMITTER_EMAIL": "runner@example.com",
    }
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed: {proc.stderr or proc.stdout}"
        )


def _write_jsonl(path: Path, lines: list[str | dict[str, object]]) -> Path:
    """Writes a sequence of JSON dicts or raw strings as JSONL."""
    rendered = [
        item if isinstance(item, str) else json.dumps(item) for item in lines
    ]
    path.write_text("\n".join(rendered) + "\n", encoding="utf-8")
    return path


class TestDurableWorkflowGate(unittest.TestCase):
    """Isolated Red->Green mutation proofs for DUR01-DUR06 and CLI safety."""

    def _assert_red(
        self,
        rc: int,
        payload: dict[str, object],
        expected_code: str,
        expected_wall: str,
    ) -> list[dict[str, str]]:
        self.assertEqual(rc, 1, f"Expected exit 1, got {rc}: {payload}")
        self.assertFalse(payload.get("passed"))
        self.assertGreaterEqual(int(payload.get("error_count", 0)), 1)
        findings = payload.get("findings", [])
        self.assertIsInstance(findings, list)
        matches = [f for f in findings if f.get("code") == expected_code]
        self.assertTrue(
            matches,
            f"Expected code {expected_code} in findings: {findings}",
        )
        for item in matches:
            self.assertEqual(item.get("wall"), expected_wall)
            self.assertTrue(
                isinstance(item.get("instruction"), str)
                and item["instruction"].strip(),
                f"Expected actionable instruction on finding: {item}",
            )
        return matches

    def _assert_green(self, rc: int, payload: dict[str, object]) -> None:
        self.assertEqual(rc, 0, f"Expected exit 0, got {rc}: {payload}")
        self.assertTrue(payload.get("passed"), f"Expected passed=True: {payload}")
        self.assertEqual(payload.get("error_count"), 0)

    def test_dur01_nondeterminism_alias_and_step_exemption(self) -> None:
        """DUR01: Catches aliased nondeterminism; exempts @step/@activity/@durable_step."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            broken = base / "order_workflow.py"
            broken.write_text(
                "from time import time as now_ts\n"
                "from uuid import uuid4 as make_id\n"
                "import random as rng\n"
                "from os import urandom as rand_bytes\n\n"
                "@workflow\n"
                "def run_order_workflow(ctx):\n"
                "    ts = now_ts()\n"
                "    oid = make_id()\n"
                "    jitter = rng.randint(1, 5)\n"
                "    nonce = rand_bytes(8)\n"
                "    return (ts, oid, jitter, nonce)\n",
                encoding="utf-8",
            )
            rc, payload, _ = _run_cli("audit-code", str(broken), "--json")
            matches = self._assert_red(rc, payload, "DUR01", "W3-MonolithLifecycle")
            self.assertEqual(len(matches), 4)

            fixed = base / "order_workflow_fixed.py"
            fixed.write_text(
                "from time import time as now_ts\n"
                "from uuid import uuid4 as make_id\n"
                "import random as rng\n"
                "from datetime import datetime\n\n"
                "@step\n"
                "def generate_timestamp():\n"
                "    return now_ts()\n\n"
                "@activity\n"
                "def generate_order_id():\n"
                "    return str(make_id())\n\n"
                "@durable_step\n"
                "def sample_jitter():\n"
                "    return (rng.randint(1, 5), datetime.now().isoformat())\n\n"
                "@workflow\n"
                "def run_order_workflow(ctx, turn: int):\n"
                "    ts = ctx.run_step(generate_timestamp, step_id=f'ts-{turn}')\n"
                "    oid = ctx.run_step(generate_order_id, step_id=f'oid-{turn}')\n"
                "    jit = ctx.run_step(sample_jitter, step_id=f'jit-{turn}')\n"
                "    return (ts, oid, jit)\n",
                encoding="utf-8",
            )
            rc_ok, payload_ok, _ = _run_cli("audit-code", str(fixed), "--json")
            self._assert_green(rc_ok, payload_ok)

    def test_dur02_external_io_alias_and_step_exemption(self) -> None:
        """DUR02: Flags direct outbound I/O in workflows; exempts @activity/@step."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            broken = base / "sync_workflow.py"
            broken.write_text(
                "from requests import post as http_post\n"
                "import httpx as hx\n"
                "from urllib import request as ureq\n"
                "from subprocess import run as sh_run\n\n"
                "@durable_workflow\n"
                "def dispatch_workflow(url: str):\n"
                "    http_post(url, json={'ok': True})\n"
                "    hx.get(url)\n"
                "    ureq.urlopen(url)\n"
                "    sh_run(['echo', 'done'], check=False)\n",
                encoding="utf-8",
            )
            rc, payload, _ = _run_cli("audit-code", str(broken), "--json")
            matches = self._assert_red(rc, payload, "DUR02", "W3-MonolithLifecycle")
            self.assertEqual(len(matches), 4)

            fixed = base / "sync_workflow_fixed.py"
            fixed.write_text(
                "from requests import post as http_post\n"
                "from subprocess import run as sh_run\n\n"
                "@activity.defn\n"
                "def send_webhook(url: str):\n"
                "    return http_post(url, json={'ok': True})\n\n"
                "@step(name='notify')\n"
                "def run_hook():\n"
                "    return sh_run(['echo', 'done'], check=False)\n\n"
                "@durable_workflow\n"
                "def dispatch_workflow(ctx, url: str, turn: int):\n"
                "    ctx.execute_activity(send_webhook, args=[url], activity_id=f'hook-{turn}')\n"
                "    ctx.execute_step(run_hook, step_id=f'sh-{turn}')\n",
                encoding="utf-8",
            )
            rc_ok, payload_ok, _ = _run_cli("audit-code", str(fixed), "--json")
            self._assert_green(rc_ok, payload_ok)

    def test_dur03_idempotency_key_missing_empty_and_nondeterministic(self) -> None:
        """DUR03: Rejects missing, empty, or nondeterministic keys on bare/method calls."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            broken = base / "keys_workflow.py"
            broken.write_text(
                "from time import time as now_ts\n"
                "from uuid import uuid4\n"
                "import random\n\n"
                "@workflow\n"
                "def checkout_workflow(ctx, wf_id: str):\n"
                "    execute_step(charge_card, args=[wf_id])\n"
                "    ctx.run_step(ship_item, activity_id='')\n"
                "    ctx.execute_activity(notify, idempotency_key=str(uuid4()))\n"
                "    ctx.run_step(audit, step_id=f'audit-{now_ts()}')\n"
                "    bad_key = f'k-{random.randint(1, 99)}'\n"
                "    execute_activity(finalize, step_id=bad_key)\n",
                encoding="utf-8",
            )
            rc, payload, _ = _run_cli("audit-code", str(broken), "--json")
            matches = self._assert_red(rc, payload, "DUR03", "W1-Contract")
            self.assertEqual(len(matches), 5)

            fixed = base / "keys_workflow_fixed.py"
            fixed.write_text(
                "@workflow\n"
                "def checkout_workflow(ctx, wf_id: str, turn: int):\n"
                "    execute_step(charge_card, args=[wf_id], step_id=f'{wf_id}-charge-{turn}')\n"
                "    ctx.run_step(ship_item, activity_id=f'{wf_id}-ship-{turn}')\n"
                "    ctx.execute_activity(notify, idempotency_key=f'{wf_id}-notify-{turn}')\n",
                encoding="utf-8",
            )
            rc_ok, payload_ok, _ = _run_cli("audit-code", str(fixed), "--json")
            self._assert_green(rc_ok, payload_ok)

    def test_dur04_wal_torn_jsonl_conflicts_and_atomic_commit(self) -> None:
        """DUR04: Torn JSONL -> exit 1; transitions/conflicts -> DUR04; atomic:true -> Green."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # Red A: Torn/malformed JSONL tail line must exit 1 (NOT exit 2).
            torn_wal = _write_jsonl(
                base / "torn.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-1",
                        "step_id": "s1",
                        "status": "STARTED",
                        "input_hash": "in-1",
                    },
                    '{"seq": 2, "workflow_id": "wf-1", "step_id": "s1", "stat',
                ],
            )
            rc, payload, _ = _run_cli("verify-wal", str(torn_wal), "--json")
            self._assert_red(rc, payload, "DUR04", "W1-Contract")

            # Red B: Non-monotonic seq, COMPLETED->STARTED, missing atomic, output_hash mismatch.
            conflict_wal = _write_jsonl(
                base / "conflict.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-2",
                        "step_id": "s1",
                        "status": "COMPLETED",
                        "input_hash": "in-1",
                        "output_hash": "out-1",
                    },
                    {
                        "seq": 1,
                        "workflow_id": "wf-2",
                        "step_id": "s1",
                        "status": "STARTED",
                        "input_hash": "in-1",
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-2",
                        "step_id": "s1",
                        "status": "COMPLETED",
                        "input_hash": "in-1",
                        "output_hash": "out-DIFFERENT",
                    },
                ],
            )
            rc_c, payload_c, _ = _run_cli("verify-wal", str(conflict_wal), "--json")
            matches_c = self._assert_red(rc_c, payload_c, "DUR04", "W1-Contract")
            self.assertGreaterEqual(len(matches_c), 4)

            # Red C: Bool seq rejected (Python bool is subclass of int).
            bool_seq_wal = _write_jsonl(
                base / "bool_seq.wal.jsonl",
                [
                    {
                        "seq": True,
                        "workflow_id": "wf-3",
                        "step_id": "s1",
                        "status": "STARTED",
                        "input_hash": "in-1",
                    }
                ],
            )
            rc_b, payload_b, _ = _run_cli("verify-wal", str(bool_seq_wal), "--json")
            self._assert_red(rc_b, payload_b, "DUR04", "W1-Contract")

            # Green: Valid two-phase, transient retry, and explicit atomic:true commit.
            good_wal = _write_jsonl(
                base / "valid.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-ok",
                        "step_id": "fetch-0",
                        "status": "STARTED",
                        "input_hash": "in-0",
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-ok",
                        "step_id": "fetch-0",
                        "status": "FAILED",
                        "input_hash": "in-0",
                    },
                    {
                        "seq": 3,
                        "workflow_id": "wf-ok",
                        "step_id": "fetch-0",
                        "status": "STARTED",
                        "input_hash": "in-0",
                    },
                    {
                        "seq": 4,
                        "workflow_id": "wf-ok",
                        "step_id": "fetch-0",
                        "status": "COMPLETED",
                        "input_hash": "in-0",
                        "output_hash": "out-0",
                    },
                    {
                        "seq": 5,
                        "workflow_id": "wf-ok",
                        "step_id": "audit-1",
                        "status": "COMPLETED",
                        "atomic": True,
                        "input_hash": "in-1",
                        "output_hash": "out-1",
                    },
                ],
            )
            rc_ok, payload_ok, _ = _run_cli("verify-wal", str(good_wal), "--json")
            self._assert_green(rc_ok, payload_ok)

    def test_dur05_unbounded_retry_loop_and_saga_compensation(self) -> None:
        """DUR05: Flags unbounded while True and uncompensated FAILED Saga workflows."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # Code Red: Unbounded while True retry loop
            bad_code = base / "retry_workflow.py"
            bad_code.write_text(
                "@workflow\n"
                "def poll_workflow(ctx, req_id: str):\n"
                "    while True:\n"
                "        res = ctx.run_step(poll, args=[req_id], step_id=f'poll-{req_id}')\n"
                "        if res['ready']:\n"
                "            return res\n",
                encoding="utf-8",
            )
            rc, payload, _ = _run_cli("audit-code", str(bad_code), "--json")
            self._assert_red(rc, payload, "DUR05", "W3-MonolithLifecycle")

            # Code Green: Bounded retry loop with explicit attempt cap
            good_code = base / "retry_workflow_fixed.py"
            good_code.write_text(
                "@workflow\n"
                "def poll_workflow(ctx, req_id: str, max_attempts: int = 5):\n"
                "    attempts = 0\n"
                "    while True:\n"
                "        attempts += 1\n"
                "        res = ctx.run_step(poll, args=[req_id], step_id=f'poll-{req_id}-{attempts}')\n"
                "        if res['ready']:\n"
                "            return res\n"
                "        if attempts >= max_attempts:\n"
                "            raise TimeoutError('exceeded max attempts')\n",
                encoding="utf-8",
            )
            rc_ok, payload_ok, _ = _run_cli("audit-code", str(good_code), "--json")
            self._assert_green(rc_ok, payload_ok)

            # WAL Red: FAILED workflow with prior requires_compensation COMPLETED step
            uncomp_wal = _write_jsonl(
                base / "saga_uncomp.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-saga",
                        "step_id": "reserve-inv",
                        "status": "STARTED",
                        "input_hash": "h1",
                        "requires_compensation": True,
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-saga",
                        "step_id": "reserve-inv",
                        "status": "COMPLETED",
                        "input_hash": "h1",
                        "output_hash": "o1",
                        "requires_compensation": True,
                    },
                    {
                        "seq": 3,
                        "workflow_id": "wf-saga",
                        "step_id": "charge-card",
                        "status": "STARTED",
                        "input_hash": "h2",
                    },
                    {
                        "seq": 4,
                        "workflow_id": "wf-saga",
                        "step_id": "charge-card",
                        "status": "FAILED",
                        "input_hash": "h2",
                    },
                ],
            )
            rc_w, payload_w, _ = _run_cli("verify-wal", str(uncomp_wal), "--json")
            self._assert_red(rc_w, payload_w, "DUR05", "W3-MonolithLifecycle")

            # WAL Green: Compensated Saga step resolves DUR05
            comp_wal = _write_jsonl(
                base / "saga_comp.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-saga",
                        "step_id": "reserve-inv",
                        "status": "STARTED",
                        "input_hash": "h1",
                        "requires_compensation": True,
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-saga",
                        "step_id": "reserve-inv",
                        "status": "COMPLETED",
                        "input_hash": "h1",
                        "output_hash": "o1",
                        "requires_compensation": True,
                    },
                    {
                        "seq": 3,
                        "workflow_id": "wf-saga",
                        "step_id": "charge-card",
                        "status": "STARTED",
                        "input_hash": "h2",
                    },
                    {
                        "seq": 4,
                        "workflow_id": "wf-saga",
                        "step_id": "charge-card",
                        "status": "FAILED",
                        "input_hash": "h2",
                    },
                    {
                        "seq": 5,
                        "workflow_id": "wf-saga",
                        "step_id": "reserve-inv",
                        "status": "COMPENSATED",
                        "input_hash": "h1",
                    },
                ],
            )
            rc_w_ok, payload_w_ok, _ = _run_cli("verify-wal", str(comp_wal), "--json")
            self._assert_green(rc_w_ok, payload_w_ok)

            # WAL Green B: COMPENSATION_SCHEDULED also resolves DUR05
            sched_wal = _write_jsonl(
                base / "saga_sched.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-saga-2",
                        "step_id": "reserve-inv",
                        "status": "COMPLETED",
                        "atomic": True,
                        "input_hash": "h1",
                        "output_hash": "o1",
                        "requires_compensation": True,
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-saga-2",
                        "step_id": "charge-card",
                        "status": "FAILED",
                        "input_hash": "h2",
                    },
                    {
                        "seq": 3,
                        "workflow_id": "wf-saga-2",
                        "step_id": "reserve-inv",
                        "status": "COMPENSATION_SCHEDULED",
                        "input_hash": "h1",
                    },
                ],
            )
            rc_s_ok, payload_s_ok, _ = _run_cli("verify-wal", str(sched_wal), "--json")
            self._assert_green(rc_s_ok, payload_s_ok)

            # Code Red B: break inside nested `for` does NOT bound outer `while True`
            nested_bad = base / "nested_loop_workflow.py"
            nested_bad.write_text(
                "@workflow\n"
                "def nested_poll_workflow(ctx, items):\n"
                "    attempts = 0\n"
                "    while True:\n"
                "        attempts += 1\n"
                "        for item in items:\n"
                "            if attempts >= 3:\n"
                "                break\n",
                encoding="utf-8",
            )
            rc_nb, payload_nb, _ = _run_cli("audit-code", str(nested_bad), "--json")
            self._assert_red(rc_nb, payload_nb, "DUR05", "W3-MonolithLifecycle")

    def test_dur06_non_atomic_wal_open_and_write_text(self) -> None:
        """DUR06: Flags open(..., 'a') without flush+fsync and write_text/bytes without os.replace."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            broken = base / "wal_store.py"
            broken.write_text(
                "from pathlib import Path\n\n"
                "def append_wal(wal_path: Path, line: str) -> None:\n"
                "    with open(wal_path, 'a', encoding='utf-8') as fh:\n"
                "        fh.write(line + '\\n')\n\n"
                "def save_checkpoint(ckpt_path: Path, data: str) -> None:\n"
                "    ckpt_path.write_text(data, encoding='utf-8')\n\n"
                "def save_snapshot_bytes(snap_path: Path, blob: bytes) -> None:\n"
                "    snap_path.write_bytes(blob)\n",
                encoding="utf-8",
            )
            # Non-strict mode emits WARNINGs and exits 0.
            rc_warn, payload_warn, _ = _run_cli("audit-code", str(broken), "--json")
            self.assertEqual(rc_warn, 0)
            self.assertTrue(payload_warn.get("passed"))
            self.assertEqual(payload_warn.get("warning_count"), 3)

            # Strict mode promotes DUR06 warnings to ERROR (exit 1).
            rc_red, payload_red, _ = _run_cli(
                "audit-code", str(broken), "--strict", "--json"
            )
            matches = self._assert_red(
                rc_red, payload_red, "DUR06", "W3-MonolithLifecycle"
            )
            self.assertEqual(len(matches), 3)

            fixed = base / "wal_store_fixed.py"
            fixed.write_text(
                "import os\n"
                "from pathlib import Path\n\n"
                "def append_wal(wal_path: Path, line: str) -> None:\n"
                "    with open(wal_path, 'a', encoding='utf-8') as fh:\n"
                "        fh.write(line + '\\n')\n"
                "        fh.flush()\n"
                "        os.fsync(fh.fileno())\n\n"
                "def save_checkpoint(ckpt_path: Path, data: str) -> None:\n"
                "    tmp_path = ckpt_path.with_suffix('.tmp')\n"
                "    tmp_path.write_text(data, encoding='utf-8')\n"
                "    os.replace(tmp_path, ckpt_path)\n\n"
                "def save_snapshot_bytes(snap_path: Path, blob: bytes) -> None:\n"
                "    tmp_bin = snap_path.with_suffix('.tmp')\n"
                "    tmp_bin.write_bytes(blob)\n"
                "    os.replace(tmp_bin, snap_path)\n",
                encoding="utf-8",
            )
            rc_ok, payload_ok, _ = _run_cli(
                "audit-code", str(fixed), "--strict", "--json"
            )
            self._assert_green(rc_ok, payload_ok)

    def test_diff_only_git_tracked_untracked_and_dur05_span_overlap(self) -> None:
        """--diff-only skips untouched legacy debt, catches untracked files & DUR05 body edits."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init")

            # Commit 1: pre-existing legacy bug + clean bounded retry loop.
            legacy = repo / "legacy_workflow.py"
            legacy.write_text(
                "import time\n\n"
                "@workflow\n"
                "def legacy_run():\n"
                "    return time.time()\n",
                encoding="utf-8",
            )
            active = repo / "active_workflow.py"
            active.write_text(
                "@workflow\n"
                "def poll_until_done(ctx, max_attempts: int = 3):\n"
                "    attempts = 0\n"
                "    while True:\n"
                "        attempts += 1\n"
                "        res = ctx.run_step(check, step_id=f'check-{attempts}')\n"
                "        if res['ok']:\n"
                "            return res\n"
                "        if attempts >= max_attempts:\n"
                "            raise TimeoutError('cap reached')\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "chore: initial baseline")

            # Clean working tree: --diff-only passes even though legacy_workflow.py has DUR01.
            rc0, p0, _ = _run_cli("audit-code", str(repo), "--diff-only", "--json")
            self._assert_green(rc0, p0)
            self.assertTrue(p0.get("diff_only"))

            # Span overlap test for DUR05: delete the finite bound check inside the
            # while True body WITHOUT touching the `while True:` line itself.
            active.write_text(
                "@workflow\n"
                "def poll_until_done(ctx, max_attempts: int = 3):\n"
                "    attempts = 0\n"
                "    while True:\n"
                "        attempts += 1\n"
                "        res = ctx.run_step(check, step_id=f'check-{attempts}')\n"
                "        if res['ok']:\n"
                "            return res\n",
                encoding="utf-8",
            )
            rc1, p1, _ = _run_cli("audit-code", str(repo), "--diff-only", "--json")
            self._assert_red(rc1, p1, "DUR05", "W3-MonolithLifecycle")
            # Untouched legacy_workflow.py must NOT appear in diff-only findings.
            codes = [f["code"] for f in p1["findings"]]  # type: ignore[index]
            self.assertNotIn("DUR01", codes)

            # Restore active_workflow.py and add a brand-new UNTRACKED buggy file.
            _git(repo, "checkout", "--", "active_workflow.py")
            untracked = repo / "brand_new_workflow.py"
            untracked.write_text(
                "import requests\n\n"
                "@workflow\n"
                "def new_flow():\n"
                "    return requests.get('https://api.example.com/status')\n",
                encoding="utf-8",
            )
            rc2, p2, _ = _run_cli("audit-code", str(repo), "--diff-only", "--json")
            self._assert_red(rc2, p2, "DUR02", "W3-MonolithLifecycle")
            self.assertIn("brand_new_workflow.py", p2["checked_files"])  # type: ignore[operator]

    def test_diff_only_zero_commit_git_repo_and_changed_files(self) -> None:
        """0-commit git repos fall back cleanly; --changed-files works outside git."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init")
            wf = repo / "first_workflow.py"
            wf.write_text(
                "import uuid\n\n"
                "@workflow\n"
                "def init_wf():\n"
                "    return uuid.uuid4()\n",
                encoding="utf-8",
            )
            _git(repo, "add", "first_workflow.py")
            rc, payload, _ = _run_cli("audit-code", str(repo), "--diff-only", "--json")
            self._assert_red(rc, payload, "DUR01", "W3-MonolithLifecycle")

        with tempfile.TemporaryDirectory() as non_git_tmp:
            base = Path(non_git_tmp)
            bad = base / "bad_workflow.py"
            bad.write_text("import time\n@workflow\ndef f(): return time.time()\n", encoding="utf-8")
            good = base / "good_workflow.py"
            good.write_text("@workflow\ndef g(ctx): return ctx.run_step(fn, step_id='s1')\n", encoding="utf-8")
            rc_cf, payload_cf, _ = _run_cli(
                "audit-code",
                str(base),
                "--changed-files",
                "good_workflow.py",
                "--json",
            )
            self._assert_green(rc_cf, payload_cf)

    def test_fail_closed_exit_2_errors_with_json(self) -> None:
        """Missing WAL, non-git --diff-only, syntax errors, and bad args emit exit-2 JSON."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # 1. Missing WAL file path -> exit 2 (distinct from torn WAL -> exit 1).
            rc_wal, p_wal, _ = _run_cli(
                "verify-wal", str(base / "does_not_exist.wal.jsonl"), "--json"
            )
            self.assertEqual(rc_wal, 2)
            self.assertFalse(p_wal.get("passed"))
            self.assertEqual(p_wal.get("error"), "WAL_UNREADABLE")
            self.assertTrue(p_wal.get("instruction"))

            # 2. Non-git --diff-only without --changed-files -> exit 2 NOT_A_GIT_REPO.
            (base / "w.py").write_text("def x(): pass\n", encoding="utf-8")
            rc_ng, p_ng, _ = _run_cli(
                "audit-code", str(base), "--diff-only", "--json"
            )
            self.assertEqual(rc_ng, 2)
            self.assertEqual(p_ng.get("error"), "NOT_A_GIT_REPO")
            self.assertFalse(p_ng.get("passed"))

            # 3. Invalid CLI arguments with --json (e.g. --diff-only on verify-wal) -> exit 2 JSON.
            rc_arg, p_arg, _ = _run_cli(
                "verify-wal", str(base / "x.jsonl"), "--diff-only", "--json"
            )
            self.assertEqual(rc_arg, 2)
            self.assertEqual(p_arg.get("error"), "INVALID_ARGUMENTS")
            self.assertFalse(p_arg.get("passed"))

            # 4. Missing subcommand with --json -> exit 2 JSON.
            rc_sub, p_sub, _ = _run_cli("--json")
            self.assertEqual(rc_sub, 2)
            self.assertEqual(p_sub.get("error"), "INVALID_ARGUMENTS")

            # 5. Python syntax error -> exit 2 SYNTAX_ERROR JSON.
            syn = base / "broken_syntax_workflow.py"
            syn.write_text("def broken(:\n    pass\n", encoding="utf-8")
            rc_syn, p_syn, _ = _run_cli("audit-code", str(syn), "--json")
            self.assertEqual(rc_syn, 2)
            self.assertEqual(p_syn.get("error"), "SYNTAX_ERROR")

    def test_mut04_same_module_helper_call_graph_in_non_workflow_file(self) -> None:
        """MUT-04 DUR01/DUR02: Direct & transitive helpers from @durable_workflow in non-workflow file."""
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "pkg"
            pkg.mkdir()

            # Red: Filename has NO `workflow` token; directory scan must still trace
            # direct + transitive non-step helpers called from @durable_workflow.
            broken = pkg / "agent_runner.py"
            broken.write_text(
                "import time\n"
                "import requests\n\n"
                "def _leaf_timestamp():\n"
                "    return time.time()\n\n"
                "def _build_payload():\n"
                "    return {'ts': _leaf_timestamp()}\n\n"
                "def _post_direct(url, body):\n"
                "    return requests.post(url, json=body)\n\n"
                "@step\n"
                "def exempt_step(url):\n"
                "    return requests.get(url)\n\n"
                "@durable_workflow\n"
                "def run_agent(ctx, url, turn):\n"
                "    body = _build_payload()\n"
                "    _post_direct(url, body)\n"
                "    return ctx.run_step(exempt_step, args=[url], step_id=f's-{turn}')\n",
                encoding="utf-8",
            )
            rc, payload, _ = _run_cli("audit-code", str(pkg), "--json")
            self.assertEqual(rc, 1, f"Expected exit 1: {payload}")
            findings = payload.get("findings", [])
            codes = [f["code"] for f in findings]  # type: ignore[index]
            self.assertIn("DUR01", codes)
            self.assertIn("DUR02", codes)
            # Only the 2 unwrapped helper violations (exempt_step must NOT fire).
            self.assertEqual(len(findings), 2)

            # Green: Side effects live in @step or undecorated callback invoked only via run_step.
            broken.write_text(
                "import time\n"
                "import requests\n\n"
                "def _callback_post(url, body):\n"
                "    return requests.post(url, json=body)\n\n"
                "@step\n"
                "def capture_payload():\n"
                "    return {'ts': time.time()}\n\n"
                "@durable_workflow\n"
                "def run_agent(ctx, url, turn):\n"
                "    body = ctx.run_step(capture_payload, step_id=f'cap-{turn}')\n"
                "    return ctx.run_step(_callback_post, args=[url, body], step_id=f'post-{turn}')\n",
                encoding="utf-8",
            )
            rc_ok, payload_ok, _ = _run_cli("audit-code", str(pkg), "--json")
            self._assert_green(rc_ok, payload_ok)

    def test_mut04_dur02_stdlib_http_client_and_os_shell_io(self) -> None:
        """MUT-04 DUR02: Flags http.client.*, os.system, and os.popen with alias resolution."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            broken = base / "stdlib_io_workflow.py"
            broken.write_text(
                "import http.client as hc\n"
                "from http.client import HTTPSConnection as SecureConn\n"
                "import os\n"
                "from os import popen as open_shell\n\n"
                "@workflow\n"
                "def dispatch_stdlib(host: str):\n"
                "    hc.HTTPConnection(host)\n"
                "    SecureConn(host)\n"
                "    os.system('true')\n"
                "    open_shell('true')\n",
                encoding="utf-8",
            )
            rc, payload, _ = _run_cli("audit-code", str(broken), "--json")
            matches = self._assert_red(rc, payload, "DUR02", "W3-MonolithLifecycle")
            self.assertEqual(len(matches), 4)

            fixed = base / "stdlib_io_workflow_fixed.py"
            fixed.write_text(
                "import http.client as hc\n"
                "import os\n\n"
                "@step\n"
                "def probe_host(host: str):\n"
                "    conn = hc.HTTPSConnection(host)\n"
                "    return conn\n\n"
                "@activity\n"
                "def run_check():\n"
                "    return os.system('true')\n\n"
                "@workflow\n"
                "def dispatch_stdlib(ctx, host: str, turn: int):\n"
                "    ctx.run_step(probe_host, args=[host], step_id=f'probe-{turn}')\n"
                "    ctx.execute_activity(run_check, activity_id=f'chk-{turn}')\n",
                encoding="utf-8",
            )
            rc_ok, payload_ok, _ = _run_cli("audit-code", str(fixed), "--json")
            self._assert_green(rc_ok, payload_ok)

    def test_mut04_dur03_constant_step_id_inside_loops(self) -> None:
        """MUT-04 DUR03: Rejects constant literal keys in for/while loops; allows dynamic keys."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            broken = base / "loop_keys_workflow.py"
            broken.write_text(
                "@workflow\n"
                "async def loop_workflow(ctx, items, stream, max_attempts: int = 3):\n"
                "    for item in items:\n"
                "        ctx.run_step(process, args=[item], step_id='process-item')\n"
                "    attempts = 0\n"
                "    while True:\n"
                "        attempts += 1\n"
                "        static_key = 'poll-status'\n"
                "        res = execute_step(poll, idempotency_key=static_key)\n"
                "        if res or attempts >= max_attempts:\n"
                "            break\n"
                "    async for chunk in stream:\n"
                "        await ctx.execute_activity(handle, args=[chunk], activity_id=f'const-key')\n",
                encoding="utf-8",
            )
            rc, payload, _ = _run_cli("audit-code", str(broken), "--json")
            matches = self._assert_red(rc, payload, "DUR03", "W1-Contract")
            self.assertEqual(len(matches), 3)

            fixed = base / "loop_keys_workflow_fixed.py"
            fixed.write_text(
                "@workflow\n"
                "async def loop_workflow(ctx, items, stream, max_attempts: int = 3):\n"
                "    for idx, item in enumerate(items):\n"
                "        ctx.run_step(process, args=[item], step_id=f'process-item-{idx}')\n"
                "    attempts = 0\n"
                "    while True:\n"
                "        attempts += 1\n"
                "        res = execute_step(poll, idempotency_key='poll-' + str(attempts))\n"
                "        if res or attempts >= max_attempts:\n"
                "            break\n"
                "    idx = 0\n"
                "    async for chunk in stream:\n"
                "        idx += 1\n"
                "        await ctx.execute_activity(handle, args=[chunk], activity_id=f'chunk-{idx}')\n",
                encoding="utf-8",
            )
            rc_ok, payload_ok, _ = _run_cli("audit-code", str(fixed), "--json")
            self._assert_green(rc_ok, payload_ok)

    def test_mut04_dur04_failed_to_completed_transition(self) -> None:
        """MUT-04 DUR04: Rejects FAILED -> COMPLETED without retry STARTED or atomic:true."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # Red: STARTED -> FAILED -> COMPLETED without intervening retry STARTED.
            bad_wal = _write_jsonl(
                base / "failed_to_completed.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-retry",
                        "step_id": "charge-0",
                        "status": "STARTED",
                        "input_hash": "in-1",
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-retry",
                        "step_id": "charge-0",
                        "status": "FAILED",
                        "input_hash": "in-1",
                    },
                    {
                        "seq": 3,
                        "workflow_id": "wf-retry",
                        "step_id": "charge-0",
                        "status": "COMPLETED",
                        "input_hash": "in-1",
                        "output_hash": "out-1",
                    },
                ],
            )
            rc, payload, _ = _run_cli("verify-wal", str(bad_wal), "--json")
            self._assert_red(rc, payload, "DUR04", "W1-Contract")

            # Green A: Explicit retry STARTED between FAILED and COMPLETED.
            good_retry_wal = _write_jsonl(
                base / "failed_started_completed.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-retry",
                        "step_id": "charge-0",
                        "status": "STARTED",
                        "input_hash": "in-1",
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-retry",
                        "step_id": "charge-0",
                        "status": "FAILED",
                        "input_hash": "in-1",
                    },
                    {
                        "seq": 3,
                        "workflow_id": "wf-retry",
                        "step_id": "charge-0",
                        "status": "STARTED",
                        "input_hash": "in-1",
                    },
                    {
                        "seq": 4,
                        "workflow_id": "wf-retry",
                        "step_id": "charge-0",
                        "status": "COMPLETED",
                        "input_hash": "in-1",
                        "output_hash": "out-1",
                    },
                ],
            )
            rc_ok, payload_ok, _ = _run_cli(
                "verify-wal", str(good_retry_wal), "--json"
            )
            self._assert_green(rc_ok, payload_ok)

            # Green B: Explicit atomic:true retry commit after FAILED.
            atomic_retry_wal = _write_jsonl(
                base / "failed_atomic_completed.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-retry-atomic",
                        "step_id": "charge-0",
                        "status": "STARTED",
                        "input_hash": "in-1",
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-retry-atomic",
                        "step_id": "charge-0",
                        "status": "FAILED",
                        "input_hash": "in-1",
                    },
                    {
                        "seq": 3,
                        "workflow_id": "wf-retry-atomic",
                        "step_id": "charge-0",
                        "status": "COMPLETED",
                        "atomic": True,
                        "input_hash": "in-1",
                        "output_hash": "out-1",
                    },
                ],
            )
            rc_at, payload_at, _ = _run_cli(
                "verify-wal", str(atomic_retry_wal), "--json"
            )
            self._assert_green(rc_at, payload_at)

    def test_regression_non_utf8_source_and_deep_ast_fail_closed(self) -> None:
        """Non-UTF-8 source files fail closed (exit 2) and deep concat AST avoids RecursionError."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # 1. Non-UTF-8 source file must fail closed with exit 2 (never silently pass).
            bad_utf8 = base / "bad_utf8.py"
            bad_utf8.write_bytes(b"# \x80\x81\x82 invalid utf8\nx = 1\n")
            rc_u, payload_u, stderr_u = _run_cli(
                "audit-code", str(bad_utf8), "--json"
            )
            self.assertEqual(rc_u, 2, f"Expected exit 2, got {rc_u}: {payload_u} {stderr_u}")
            self.assertNotIn("Traceback", stderr_u)
            self.assertFalse(payload_u.get("passed"))
            self.assertTrue(payload_u.get("error"))

            # 2. Valid deeply nested string concatenation must not crash with RecursionError.
            deep_py = base / "deep_workflow.py"
            expr = " + ".join(['"a"'] * 1500)
            deep_py.write_text(
                f"def run_workflow(ctx):\n    s = {expr}\n    return s\n",
                encoding="utf-8",
            )
            rc_d, payload_d, stderr_d = _run_cli(
                "audit-code", str(deep_py), "--json"
            )
            self.assertEqual(rc_d, 0, f"Expected exit 0, got {rc_d}: {payload_d} {stderr_d}")
            self.assertNotIn("Traceback", stderr_d)
            self._assert_green(rc_d, payload_d)

    def test_regression_wal_nan_and_completed_to_failed_transition(self) -> None:
        """verify-wal rejects JSON NaN constants and illegal COMPLETED -> FAILED transitions."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # 1. Non-standard JSON NaN constant in WAL line must be flagged as DUR04 (exit 1).
            nan_wal = base / "nan.wal.jsonl"
            nan_wal.write_text(
                '{"seq": 1, "workflow_id": "w1", "step_id": "s1", '
                '"status": "STARTED", "input_hash": "h1", "latency": NaN}\n',
                encoding="utf-8",
            )
            rc_n, payload_n, stderr_n = _run_cli("verify-wal", str(nan_wal), "--json")
            self.assertNotIn("Traceback", stderr_n)
            self._assert_red(rc_n, payload_n, "DUR04", "W1-Contract")

            # 2. COMPLETED -> FAILED on same (workflow_id, step_id) must be flagged as DUR04.
            cf_wal = _write_jsonl(
                base / "completed_to_failed.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "w1",
                        "step_id": "s1",
                        "status": "STARTED",
                        "input_hash": "i1",
                    },
                    {
                        "seq": 2,
                        "workflow_id": "w1",
                        "step_id": "s1",
                        "status": "COMPLETED",
                        "input_hash": "i1",
                        "output_hash": "o1",
                    },
                    {
                        "seq": 3,
                        "workflow_id": "w1",
                        "step_id": "s1",
                        "status": "FAILED",
                        "input_hash": "i1",
                    },
                ],
            )
            rc_cf, payload_cf, _ = _run_cli("verify-wal", str(cf_wal), "--json")
            self._assert_red(rc_cf, payload_cf, "DUR04", "W1-Contract")

    def test_regression_trystar_conditional_import_and_diff_only_edge_cases(
        self,
    ) -> None:
        """Catches TryStar DUR02, conditional-import DUR01, @step deletion, and pure git mv."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            # 1. Python 3.11+ try / except* (ast.TryStar) must not hide DUR02.
            trystar_py = base / "trystar_workflow.py"
            trystar_py.write_text(
                "import requests\n"
                "def run_workflow():\n"
                "    try:\n"
                "        requests.get('https://example.com')\n"
                "    except* ValueError:\n"
                "        pass\n",
                encoding="utf-8",
            )
            rc_ts, payload_ts, _ = _run_cli("audit-code", str(trystar_py), "--json")
            self._assert_red(rc_ts, payload_ts, "DUR02", "W3-MonolithLifecycle")

            # 2. Conditional import inside if block must resolve alias for DUR01.
            cond_py = base / "cond_workflow.py"
            cond_py.write_text(
                "def run_workflow(flag):\n"
                "    if flag:\n"
                "        from time import time as now_fn\n"
                "        return now_fn()\n"
                "    return 0\n",
                encoding="utf-8",
            )
            rc_c, payload_c, _ = _run_cli("audit-code", str(cond_py), "--json")
            self._assert_red(rc_c, payload_c, "DUR01", "W3-MonolithLifecycle")

            # 3. Deleting @step decorator right above a workflow-called helper under --diff-only.
            del_repo = base / "del_step_repo"
            del_repo.mkdir()
            wf_path = del_repo / "workflow.py"
            wf_path.write_text(
                "import requests\n\n"
                "@step\n"
                "def call_api():\n"
                "    return requests.get('https://example.com')\n\n"
                "def run_workflow():\n"
                "    return call_api()\n",
                encoding="utf-8",
            )
            _git(del_repo, "init")
            _git(del_repo, "add", "-A")
            _git(del_repo, "commit", "-m", "baseline")
            wf_path.write_text(
                "import requests\n\n"
                "def call_api():\n"
                "    return requests.get('https://example.com')\n\n"
                "def run_workflow():\n"
                "    return call_api()\n",
                encoding="utf-8",
            )
            rc_ds, payload_ds, _ = _run_cli(
                "audit-code", str(del_repo), "--diff-only", "--json"
            )
            self._assert_red(rc_ds, payload_ds, "DUR02", "W3-MonolithLifecycle")

            # 4. Pure git mv util.py -> workflow.py must be audited under --diff-only.
            mv_repo = base / "mv_repo"
            mv_repo.mkdir()
            (mv_repo / "util.py").write_text(
                "import time\ndef run():\n    return time.time()\n",
                encoding="utf-8",
            )
            _git(mv_repo, "init")
            _git(mv_repo, "add", "-A")
            _git(mv_repo, "commit", "-m", "baseline")
            _git(mv_repo, "mv", "util.py", "workflow.py")
            rc_mv, payload_mv, _ = _run_cli(
                "audit-code", str(mv_repo), "--diff-only", "--json"
            )
            self._assert_red(rc_mv, payload_mv, "DUR01", "W3-MonolithLifecycle")

    def test_gate2_p1_1_changed_files_fail_closed(self) -> None:
        """Shard 1 P1-1: Rejects empty/whitespace, nonexistent, and out-of-scope --changed-files."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.py"
            outside.write_text("x = 1\n", encoding="utf-8")
            target = root / "app"
            target.mkdir()
            (target / "wf.py").write_text(
                "import time\n@workflow\ndef run(): return time.time()\n",
                encoding="utf-8",
            )

            # 1. Empty --changed-files "" fails closed (exit 2).
            rc1, p1, _ = _run_cli(
                "audit-code", str(target), "--changed-files", "", "--json"
            )
            self.assertEqual(rc1, 2)
            self.assertEqual(p1.get("error"), "INVALID_CHANGED_FILES")

            # 2. Whitespace --changed-files "   " with --diff-only in non-git fails closed (exit 2).
            rc2, p2, _ = _run_cli(
                "audit-code",
                str(target),
                "--diff-only",
                "--changed-files",
                "   ",
                "--json",
            )
            self.assertEqual(rc2, 2)
            self.assertEqual(p2.get("error"), "INVALID_CHANGED_FILES")

            # 3. Missing file token fails closed (exit 2).
            rc3, p3, _ = _run_cli(
                "audit-code",
                str(target),
                "--changed-files",
                "typo_does_not_exist.py",
                "--json",
            )
            self.assertEqual(rc3, 2)
            self.assertEqual(p3.get("error"), "CHANGED_FILE_NOT_FOUND")

            # 4. Out-of-scope path ../outside.py fails closed (exit 2).
            rc4, p4, _ = _run_cli(
                "audit-code",
                str(target),
                "--changed-files",
                "../outside.py",
                "--json",
            )
            self.assertEqual(rc4, 2)
            self.assertEqual(p4.get("error"), "CHANGED_FILE_OUT_OF_SCOPE")

    def test_gate2_p1_3_dur05_scoped_excludes_unrelated_cli_repl(self) -> None:
        """Shard 1 P1-3: Unrelated cli_repl.py while True ignored; workflow while True flagged."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Non-workflow REPL loop must NOT false-positive in directory audit.
            (repo / "cli_repl.py").write_text(
                "def run_repl():\n"
                "    while True:\n"
                "        cmd = input('> ')\n"
                "        if cmd == 'q':\n"
                "            break\n",
                encoding="utf-8",
            )
            rc_clean, p_clean, _ = _run_cli("audit-code", str(repo), "--json")
            self._assert_green(rc_clean, p_clean)

            # Workflow unbounded while True in the same repo MUST fail Red with DUR05.
            (repo / "order_workflow.py").write_text(
                "@workflow\n"
                "def poll_order(ctx):\n"
                "    while True:\n"
                "        res = ctx.run_step(check, step_id='chk')\n"
                "        if res:\n"
                "            return res\n",
                encoding="utf-8",
            )
            rc_red, p_red, _ = _run_cli("audit-code", str(repo), "--json")
            matches = self._assert_red(rc_red, p_red, "DUR05", "W3-MonolithLifecycle")
            for item in matches:
                self.assertNotIn("cli_repl.py", item["path"])

    def test_gate2_p1_4_completed_to_failed_does_not_corrupt_saga(self) -> None:
        """Shard 1 P1-4: COMPLETED -> FAILED emits DUR04 without corrupting Saga status."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            wal = _write_jsonl(
                base / "immutable_commit.wal.jsonl",
                [
                    {
                        "seq": 1,
                        "workflow_id": "wf-imm",
                        "step_id": "reserve",
                        "status": "STARTED",
                        "input_hash": "i1",
                        "requires_compensation": True,
                    },
                    {
                        "seq": 2,
                        "workflow_id": "wf-imm",
                        "step_id": "reserve",
                        "status": "COMPLETED",
                        "input_hash": "i1",
                        "output_hash": "o1",
                        "requires_compensation": True,
                    },
                    {
                        "seq": 3,
                        "workflow_id": "wf-imm",
                        "step_id": "reserve",
                        "status": "FAILED",
                        "input_hash": "i1",
                    },
                ],
            )
            rc, payload, _ = _run_cli("verify-wal", str(wal), "--json")
            self._assert_red(rc, payload, "DUR04", "W1-Contract")
            codes = [f["code"] for f in payload["findings"]]  # type: ignore[index]
            self.assertNotIn("DUR05", codes)

            # Infinity constant also rejected as DUR04 (exit 1).
            inf_wal = base / "inf.wal.jsonl"
            inf_wal.write_text(
                '{"seq": 1, "workflow_id": "w1", "step_id": "s1", '
                '"status": "STARTED", "input_hash": "h1", "score": Infinity}\n',
                encoding="utf-8",
            )
            rc_inf, p_inf, _ = _run_cli("verify-wal", str(inf_wal), "--json")
            self._assert_red(rc_inf, p_inf, "DUR04", "W1-Contract")

    def test_gate2_p2_6_dur06_per_with_block_and_subdir_diff_only(self) -> None:
        """Shard 1 P2-6: First fsynced `with open` does not mask second un-fsynced `with open`."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            wal_mod = base / "wal_multi.py"
            wal_mod.write_text(
                "import os\n"
                "from pathlib import Path\n\n"
                "def append_two_wals(w1: Path, w2: Path, line: str) -> None:\n"
                "    with open(w1, 'a', encoding='utf-8') as f1:\n"
                "        f1.write(line + '\\n')\n"
                "        f1.flush()\n"
                "        os.fsync(f1.fileno())\n"
                "    with open(w2, 'a', encoding='utf-8') as f2:\n"
                "        f2.write(line + '\\n')\n",
                encoding="utf-8",
            )
            rc_red, p_red, _ = _run_cli(
                "audit-code", str(wal_mod), "--strict", "--json"
            )
            matches = self._assert_red(rc_red, p_red, "DUR06", "W3-MonolithLifecycle")
            self.assertEqual(len(matches), 1)
            self.assertTrue(matches[0]["path"].endswith(":9"))

            # Fixing the second `with open` turns it Green.
            wal_mod.write_text(
                "import os\n"
                "from pathlib import Path\n\n"
                "def append_two_wals(w1: Path, w2: Path, line: str) -> None:\n"
                "    with open(w1, 'a', encoding='utf-8') as f1:\n"
                "        f1.write(line + '\\n')\n"
                "        f1.flush()\n"
                "        os.fsync(f1.fileno())\n"
                "    with open(w2, 'a', encoding='utf-8') as f2:\n"
                "        f2.write(line + '\\n')\n"
                "        f2.flush()\n"
                "        os.fsync(f2.fileno())\n",
                encoding="utf-8",
            )
            rc_ok, p_ok, _ = _run_cli(
                "audit-code", str(wal_mod), "--strict", "--json"
            )
            self._assert_green(rc_ok, p_ok)

            # Subdirectory --diff-only with spaces in filename detects untracked & tracked edits.
            git_repo = base / "subrepo"
            subpkg = git_repo / "subpkg"
            subpkg.mkdir(parents=True)
            spaced = subpkg / "my workflow.py"
            spaced.write_text("def ok():\n    return 1\n", encoding="utf-8")
            _git(git_repo, "init")
            _git(git_repo, "add", "-A")
            _git(git_repo, "commit", "-m", "init")
            spaced.write_text(
                "import time\n@workflow\ndef bad():\n    return time.time()\n",
                encoding="utf-8",
            )
            rc_sub, p_sub, _ = _run_cli(
                "audit-code", str(subpkg), "--diff-only", "--json"
            )
            self._assert_red(rc_sub, p_sub, "DUR01", "W3-MonolithLifecycle")


if __name__ == "__main__":
    unittest.main()
