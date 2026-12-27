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
"""Broken-variant mutation proofs and CLI tests for check_test_determinism.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
import pathlib
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = (
    REPO_ROOT
    / "engineering"
    / "skills"
    / "deterministic-simulation-testing"
    / "scripts"
    / "check_test_determinism.py"
)


def _run_cli(
    *args: str,
    cwd: pathlib.Path | None = None,
) -> tuple[int, dict[str, object] | None, str, str]:
    """Runs check_test_determinism.py via python3 -B and parses JSON if present."""
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *args],
        cwd=str(cwd) if cwd else str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    parsed: dict[str, object] | None = None
    if "--json" in args and proc.stdout.strip():
        parsed = json.loads(proc.stdout)
    return proc.returncode, parsed, proc.stdout, proc.stderr


def _init_git_repo(repo: pathlib.Path) -> None:
    """Initializes an isolated git repo with deterministic local identity."""
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test Bot",
        "GIT_AUTHOR_EMAIL": "bot@example.com",
        "GIT_COMMITTER_NAME": "Test Bot",
        "GIT_COMMITTER_EMAIL": "bot@example.com",
    }
    for cmd in (
        ["git", "-C", str(repo), "init", "-q"],
        ["git", "-C", str(repo), "config", "user.name", "Test Bot"],
        ["git", "-C", str(repo), "config", "user.email", "bot@example.com"],
    ):
        subprocess.run(cmd, check=True, env=env, capture_output=True)


def _git_commit_all(repo: pathlib.Path, message: str) -> None:
    """Stages and commits all files inside an isolated temp git repo."""
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test Bot",
        "GIT_AUTHOR_EMAIL": "bot@example.com",
        "GIT_COMMITTER_NAME": "Test Bot",
        "GIT_COMMITTER_EMAIL": "bot@example.com",
    }
    subprocess.run(
        ["git", "-C", str(repo), "add", "-A"],
        check=True,
        env=env,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-q", "-m", message],
        check=True,
        env=env,
        capture_output=True,
    )


class TestCheckTestDeterminism(unittest.TestCase):
    """Red->Green mutation proofs for DST01-DST06, --diff-only, and exit-2."""

    def _assert_red(
        self,
        code: int,
        payload: dict[str, object] | None,
        expected_rule: str,
        expected_wall: str,
    ) -> list[dict[str, str]]:
        self.assertEqual(code, 1)
        self.assertIsNotNone(payload)
        assert payload is not None
        self.assertFalse(payload["passed"])
        findings = payload["findings"]
        assert isinstance(findings, list)
        matched = [f for f in findings if f["code"] == expected_rule]
        self.assertTrue(matched, f"Expected {expected_rule}, got {findings}")
        for item in matched:
            self.assertEqual(item["wall"], expected_wall)
            self.assertTrue(item["instruction"].strip())
        return matched

    def _assert_green(
        self,
        code: int,
        payload: dict[str, object] | None,
        *,
        expect_zero_warnings: bool = True,
    ) -> None:
        self.assertEqual(code, 0)
        self.assertIsNotNone(payload)
        assert payload is not None
        self.assertTrue(payload["passed"])
        self.assertEqual(payload["error_count"], 0)
        if expect_zero_warnings:
            self.assertEqual(payload["warning_count"], 0)

    def test_dst01_wall_clock_alias_and_asyncio_sleep_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            broken = root / "test_clock.py"
            broken.write_text(
                "import asyncio\n"
                "import time\n"
                "from time import sleep as pause\n"
                "from datetime import datetime as dt, date as day\n"
                "\n"
                "async def test_flaky_waits(delay: float) -> None:\n"
                "    pause(0.2)\n"
                "    _ = time.monotonic()\n"
                "    _ = dt.now()\n"
                "    _ = day.today()\n"
                "    await asyncio.sleep(delay)\n"
                "    await asyncio.sleep(False)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(broken), "--json")
            matched = self._assert_red(rc, data, "DST01", "W3-MonolithLifecycle")
            self.assertEqual(len(matched), 6)

            # Green variant: virtual clock + literal asyncio.sleep(0) / (0.0)
            broken.write_text(
                "import asyncio\n"
                "\n"
                "class TickClock:\n"
                "    def __init__(self) -> None:\n"
                "        self.tick = 0\n"
                "    def advance(self, n: int = 1) -> int:\n"
                "        self.tick += n\n"
                "        return self.tick\n"
                "\n"
                "async def test_deterministic_waits() -> None:\n"
                "    clock = TickClock()\n"
                "    clock.advance(5)\n"
                "    await asyncio.sleep(0)\n"
                "    await asyncio.sleep(0.0)\n"
                "    assert clock.tick == 5\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(broken), "--json")
            self._assert_green(rc, data)

    def test_dst02_global_random_aliases_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            broken = root / "test_rng.py"
            broken.write_text(
                "import os\n"
                "import random as rng\n"
                "from uuid import uuid4 as gen_id\n"
                "\n"
                "def test_unseeded_randomness() -> None:\n"
                "    _ = rng.randint(1, 10)\n"
                "    _ = gen_id()\n"
                "    _ = os.urandom(8)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(broken), "--json")
            matched = self._assert_red(rc, data, "DST02", "W3-MonolithLifecycle")
            self.assertEqual(len(matched), 3)

            # Green variant: local seeded random.Random(seed) instance
            broken.write_text(
                "import random\n"
                "\n"
                "def test_seeded_randomness() -> None:\n"
                "    seed = 42\n"
                "    rng = random.Random(seed)\n"
                "    val = rng.randint(1, 10)\n"
                "    assert 1 <= val <= 10, f'out of range for seed={seed}'\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(broken), "--json")
            self._assert_green(rc, data)

    def test_dst03_network_fstring_loopback_vs_remote_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            broken = root / "test_net.py"
            broken.write_text(
                "import httpx\n"
                "import socket\n"
                "import requests\n"
                "from urllib.request import urlopen as fetch\n"
                "\n"
                "def test_remote_calls(port: int, endpoint: str) -> None:\n"
                "    requests.get(f'https://api.example.com/{endpoint}')\n"
                "    requests.Session().post('https://api.example.com/submit')\n"
                "    with httpx.Client() as client:\n"
                "        client.get('https://service.example.org/items')\n"
                "    fetch(f'http://localhost.evil.example:{port}/status')\n"
                "    socket.create_connection(('remote.example.org', 443))\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(broken), "--json")
            matched = self._assert_red(rc, data, "DST03", "W5-AgentHarness")
            self.assertEqual(len(matched), 5)

            # Green variant: loopback f-strings + ws loopback + loopback socket
            broken.write_text(
                "import requests\n"
                "import socket\n"
                "import urllib.request\n"
                "\n"
                "def test_loopback_calls(port: int) -> None:\n"
                "    url = f'http://127.0.0.1:{port}/health'\n"
                "    urllib.request.urlopen(url)\n"
                "    urllib.request.urlopen(f'http://localhost:{port}/ready')\n"
                "    urllib.request.urlopen(f'http://[::1]:{port}/metrics')\n"
                "    requests.get(f'ws://127.0.0.1:{port}/stream')\n"
                "    socket.create_connection(('127.0.0.1', port))\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(broken), "--json")
            self._assert_green(rc, data)

    def test_dst04_simulation_mode_vs_sync_loopback_server(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            loopback_test = root / "test_http_server.py"
            loopback_test.write_text(
                "import http.server\n"
                "import threading\n"
                "import urllib.request\n"
                "\n"
                "class Handler(http.server.BaseHTTPRequestHandler):\n"
                "    pass\n"
                "\n"
                "def test_sync_loopback_server() -> None:\n"
                "    ready = threading.Event()\n"
                "    server = http.server.HTTPServer(('127.0.0.1', 0), Handler)\n"
                "    port = server.server_address[1]\n"
                "    def serve() -> None:\n"
                "        ready.set()\n"
                "        server.serve_forever()\n"
                "    thread = threading.Thread(target=serve, daemon=True)\n"
                "    thread.start()\n"
                "    ready.wait(timeout=5)\n"
                "    try:\n"
                "        urllib.request.urlopen(f'http://127.0.0.1:{port}/health')\n"
                "    finally:\n"
                "        server.shutdown()\n"
                "        thread.join(timeout=5)\n",
                encoding="utf-8",
            )
            # Standard mode allows synchronized loopback server thread.
            rc, data, _, _ = _run_cli(str(loopback_test), "--json")
            self._assert_green(rc, data)

            # --simulation-mode unconditionally flags threading.Thread.
            rc, data, _, _ = _run_cli(
                str(loopback_test), "--simulation-mode", "--json"
            )
            self._assert_red(rc, data, "DST04", "W3-MonolithLifecycle")

            # Unsynchronized thread in standard test is flagged (even inside
            # a TestCase class that has another synchronized loopback test).
            unsync = root / "test_unsync_threads.py"
            unsync.write_text(
                "import http.server\n"
                "import threading\n"
                "import unittest\n"
                "\n"
                "class TestThreads(unittest.TestCase):\n"
                "    def test_good_loopback(self) -> None:\n"
                "        ready = threading.Event()\n"
                "        srv = http.server.HTTPServer(('127.0.0.1', 0), None)\n"
                "        t = threading.Thread(target=srv.serve_forever)\n"
                "        ready.set()\n"
                "        t.join()\n"
                "\n"
                "    def test_bad_worker(self) -> None:\n"
                "        t = threading.Thread(target=lambda: None)\n"
                "        t.start()\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(unsync), "--json")
            matched = self._assert_red(rc, data, "DST04", "W3-MonolithLifecycle")
            self.assertEqual(len(matched), 1)
            self.assertIn("test_unsync_threads.py:14", matched[0]["path"])

            # Simulation module (*sim*) flags threads even without --simulation-mode.
            sim_mod = root / "sim_cluster.py"
            sim_mod.write_text(
                "from concurrent.futures import ThreadPoolExecutor\n"
                "def run_sim() -> None:\n"
                "    with ThreadPoolExecutor(max_workers=2) as pool:\n"
                "        pool.submit(lambda: 1)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(sim_mod), "--json")
            self._assert_red(rc, data, "DST04", "W3-MonolithLifecycle")

            # Green single-threaded tick loop passes --simulation-mode.
            sim_mod.write_text(
                "def run_sim(steps: int) -> int:\n"
                "    tick = 0\n"
                "    for _ in range(steps):\n"
                "        tick += 1\n"
                "    return tick\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(
                str(sim_mod), "--simulation-mode", "--json"
            )
            self._assert_green(rc, data)

    def test_dst05_unseeded_random_and_seed_repro_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            broken = root / "test_seeds.py"
            broken.write_text(
                "import random\n"
                "from random import Random as Rng\n"
                "\n"
                "def test_missing_seeds() -> None:\n"
                "    _ = random.Random()\n"
                "    _ = Rng(None)\n"
                "    random.seed()\n"
                "    random.seed(None)\n"
                "\n"
                "def test_fault_injection_no_seed_msg() -> None:\n"
                "    rng = random.Random(42)\n"
                "    assert rng.randint(1, 5) >= 1\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(broken), "--json")
            matched = self._assert_red(rc, data, "DST05", "W5-AgentHarness")
            self.assertEqual(len(matched), 5)

            # Green variant: explicit integer seed + seed in assertion message
            # or unittest subTest(seed=seed).
            broken.write_text(
                "import random\n"
                "import unittest\n"
                "\n"
                "def test_fault_injection_with_seed_msg() -> None:\n"
                "    seed = 42\n"
                "    rng = random.Random(seed)\n"
                "    val = rng.randint(1, 5)\n"
                "    assert 1 <= val <= 5, f'invariant failed for seed={seed}'\n"
                "\n"
                "class TestSeedSweep(unittest.TestCase):\n"
                "    def test_fault_sweep(self) -> None:\n"
                "        for seed in (1, 2, 3):\n"
                "            with self.subTest(seed=seed):\n"
                "                rng = random.Random(seed)\n"
                "                self.assertGreaterEqual(rng.randint(1, 5), 1)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(
                str(broken), "--simulation-mode", "--json"
            )
            self._assert_green(rc, data)

    def test_dst05_any_seeded_test_requires_seed_visibility(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            # Name intentionally omits sim/dst/fault/schedule keywords.
            mod = root / "test_retry.py"
            mod.write_text(
                "import random\n"
                "\n"
                "def test_retry_backoff() -> None:\n"
                "    rng = random.Random(42)\n"
                "    delay = rng.randint(1, 5)\n"
                "    assert delay >= 1\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(mod), "--json")
            matched = self._assert_red(rc, data, "DST05", "W5-AgentHarness")
            self.assertEqual(len(matched), 1)
            self.assertIn("test_retry_backoff", matched[0]["message"])

            # Green variant: explicit seed= message + unittest subTest(seed=...)
            # + simple non-seeded test without Random stays unaffected.
            mod.write_text(
                "import random\n"
                "import unittest\n"
                "\n"
                "def test_plain_unit() -> None:\n"
                "    assert 2 + 2 == 4\n"
                "\n"
                "def test_retry_backoff() -> None:\n"
                "    seed = 42\n"
                "    rng = random.Random(seed)\n"
                "    delay = rng.randint(1, 5)\n"
                "    assert delay >= 1, f'backoff violated for seed={seed}'\n"
                "\n"
                "class TestRetry(unittest.TestCase):\n"
                "    def test_retry_backoff_subtest(self) -> None:\n"
                "        for seed in (7, 13):\n"
                "            with self.subTest(seed=seed):\n"
                "                rng = random.Random(seed)\n"
                "                self.assertGreaterEqual(rng.randint(1, 5), 1)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(mod), "--strict", "--json")
            self._assert_green(rc, data)

    def test_dst06_shared_global_mutation_vs_shadowed_local(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            mod = root / "test_globals.py"
            mod.write_text(
                "SHARED_LIST = []\n"
                "SHARED_CACHE = {}\n"
                "\n"
                "def test_mutates_globals() -> None:\n"
                "    SHARED_LIST.append(1)\n"
                "    SHARED_CACHE['k'] = 'v'\n"
                "\n"
                "def test_explicit_global_rebind() -> None:\n"
                "    global SHARED_LIST\n"
                "    SHARED_LIST = []\n"
                "    SHARED_LIST.append(2)\n"
                "\n"
                "def test_shadowed_local_is_safe() -> None:\n"
                "    SHARED_LIST = []\n"
                "    SHARED_LIST.append(99)\n"
                "    assert SHARED_LIST == [99]\n",
                encoding="utf-8",
            )
            # Without --strict: WARNING only (exit 0).
            rc, data, _, _ = _run_cli(str(mod), "--json")
            self._assert_green(rc, data, expect_zero_warnings=False)
            assert data is not None
            self.assertEqual(data["warning_count"], 3)
            findings = data["findings"]
            assert isinstance(findings, list)
            self.assertTrue(all(f["code"] == "DST06" for f in findings))
            self.assertTrue(
                all("test_shadowed_local_is_safe" not in f["message"] for f in findings)
            )

            # With --strict: promoted to ERROR (exit 1).
            rc, data, _, _ = _run_cli(str(mod), "--strict", "--json")
            matched = self._assert_red(rc, data, "DST06", "W3-MonolithLifecycle")
            self.assertEqual(len(matched), 3)

            # Green variant: only shadowed/fresh per-test containers.
            mod.write_text(
                "SHARED_LIST = []\n"
                "\n"
                "def test_isolated_shadowed() -> None:\n"
                "    SHARED_LIST = []\n"
                "    SHARED_LIST.append(1)\n"
                "    local_cache = {}\n"
                "    local_cache['k'] = 'v'\n"
                "    assert SHARED_LIST == [1] and local_cache['k'] == 'v'\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(mod), "--strict", "--json")
            self._assert_green(rc, data)

    def test_dst06_testcase_class_level_mutable_vs_setup_shadow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            mod = root / "test_case_shared.py"
            mod.write_text(
                "import unittest\n"
                "\n"
                "class TestOrderLog(unittest.TestCase):\n"
                "    SHARED_LOG = []\n"
                "    CACHE = {}\n"
                "\n"
                "    def test_mutates_self_class_attr(self) -> None:\n"
                "        self.SHARED_LOG.append('order-1')\n"
                "        self.CACHE['k'] = 'v'\n"
                "        TestOrderLog.SHARED_LOG.extend(['order-2'])\n"
                "        self.SHARED_LOG += ['order-3']\n",
                encoding="utf-8",
            )
            # Without --strict: WARNING (exit 0).
            rc, data, _, _ = _run_cli(str(mod), "--json")
            self._assert_green(rc, data, expect_zero_warnings=False)
            assert data is not None
            self.assertEqual(data["warning_count"], 4)

            # With --strict: promoted to ERROR (exit 1).
            rc, data, _, _ = _run_cli(str(mod), "--strict", "--json")
            matched = self._assert_red(rc, data, "DST06", "W3-MonolithLifecycle")
            self.assertEqual(len(matched), 4)

            # Green variant: fresh per-instance state in setUp() or per-test
            # rebind keeps TestCase isolated and passes --strict.
            mod.write_text(
                "import unittest\n"
                "\n"
                "class TestOrderLogIsolated(unittest.TestCase):\n"
                "    SHARED_LOG = []\n"
                "\n"
                "    def setUp(self) -> None:\n"
                "        self.log = []\n"
                "        self.SHARED_LOG = []\n"
                "\n"
                "    def test_uses_setup_state(self) -> None:\n"
                "        self.log.append('order-1')\n"
                "        self.SHARED_LOG.append('order-2')\n"
                "        self.assertEqual(len(self.log), 1)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(mod), "--strict", "--json")
            self._assert_green(rc, data)

    def test_diff_only_git_tracked_untracked_and_span_intersection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _init_git_repo(repo)
            tests_dir = repo / "tests"
            tests_dir.mkdir()

            # Pre-existing legacy violation committed at HEAD.
            legacy = tests_dir / "test_legacy.py"
            legacy.write_text(
                "import time\n"
                "\n"
                "def test_old_flaky() -> None:\n"
                "    time.sleep(0.5)\n",
                encoding="utf-8",
            )
            # Clean multi-line server test committed at HEAD.
            server_file = tests_dir / "test_server.py"
            server_file.write_text(
                "import http.server\n"
                "import threading\n"
                "\n"
                "def test_loopback() -> None:\n"
                "    ready = threading.Event()\n"
                "    srv = http.server.HTTPServer(('127.0.0.1', 0), None)\n"
                "    t = threading.Thread(target=srv.serve_forever)\n"
                "    ready.set()\n"
                "    t.join()\n",
                encoding="utf-8",
            )
            _git_commit_all(repo, "chore: baseline tests")

            # 1. Clean new untracked file: untouched legacy violation ignored.
            clean_new = tests_dir / "test_clean.py"
            clean_new.write_text(
                "def test_pure() -> None:\n"
                "    assert 1 + 1 == 2\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(tests_dir), "--diff-only", "--json")
            self._assert_green(rc, data)
            assert data is not None
            self.assertTrue(data["diff_only"])
            self.assertEqual(data["checked_files"], ["test_clean.py"])

            # 2. Untracked buggy file MUST be caught under --diff-only.
            untracked_bad = tests_dir / "test_untracked_bad.py"
            untracked_bad.write_text(
                "import time\n"
                "def test_new_sleep() -> None:\n"
                "    time.sleep(1)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(tests_dir), "--diff-only", "--json")
            self._assert_red(rc, data, "DST01", "W3-MonolithLifecycle")
            untracked_bad.unlink()

            # 3. Deleting t.join() inside test_loopback() triggers DST04 via
            # enclosing function span intersection even though Thread() line
            # itself was untouched.
            server_file.write_text(
                "import http.server\n"
                "import threading\n"
                "\n"
                "def test_loopback() -> None:\n"
                "    ready = threading.Event()\n"
                "    srv = http.server.HTTPServer(('127.0.0.1', 0), None)\n"
                "    t = threading.Thread(target=srv.serve_forever)\n"
                "    ready.set()\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(tests_dir), "--diff-only", "--json")
            self._assert_red(rc, data, "DST04", "W3-MonolithLifecycle")

            # 4. Multi-line call edit on inner line triggers DST03 span match.
            multiline = tests_dir / "test_multi.py"
            multiline.write_text(
                "import requests\n"
                "def test_call() -> None:\n"
                "    requests.get(\n"
                "        'http://127.0.0.1:8080/ok'\n"
                "    )\n",
                encoding="utf-8",
            )
            _git_commit_all(repo, "test: add clean multiline")
            # Restore server_file cleanly and break line 4 of test_multi.py.
            server_file.write_text(
                "import http.server\n"
                "import threading\n"
                "\n"
                "def test_loopback() -> None:\n"
                "    ready = threading.Event()\n"
                "    srv = http.server.HTTPServer(('127.0.0.1', 0), None)\n"
                "    t = threading.Thread(target=srv.serve_forever)\n"
                "    ready.set()\n"
                "    t.join()\n",
                encoding="utf-8",
            )
            _git_commit_all(repo, "test: restore loopback")
            multiline.write_text(
                "import requests\n"
                "def test_call() -> None:\n"
                "    requests.get(\n"
                "        'https://remote.example.com/ok'\n"
                "    )\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(tests_dir), "--diff-only", "--json")
            self._assert_red(rc, data, "DST03", "W5-AgentHarness")

    def test_diff_only_zero_commit_repo_and_changed_files_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # 0-commit git repo: staged violation caught under --diff-only.
            git_dir = pathlib.Path(tmp) / "zero_commit"
            git_dir.mkdir()
            _init_git_repo(git_dir)
            bad = git_dir / "test_first.py"
            bad.write_text(
                "import time\n"
                "def test_a() -> None:\n"
                "    time.sleep(0.1)\n",
                encoding="utf-8",
            )
            subprocess.run(
                ["git", "-C", str(git_dir), "add", "test_first.py"],
                check=True,
                capture_output=True,
            )
            rc, data, _, _ = _run_cli(str(git_dir), "--diff-only", "--json")
            self._assert_red(rc, data, "DST01", "W3-MonolithLifecycle")

            # Non-git dir with explicit --changed-files works cleanly.
            plain_dir = pathlib.Path(tmp) / "plain"
            plain_dir.mkdir()
            (plain_dir / "test_old.py").write_text(
                "import time\ndef test_old() -> None:\n    time.sleep(1)\n",
                encoding="utf-8",
            )
            (plain_dir / "test_good.py").write_text(
                "def test_ok() -> None:\n    assert True\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(
                str(plain_dir),
                "--diff-only",
                "--changed-files",
                "test_good.py",
                "--json",
            )
            self._assert_green(rc, data)
            assert data is not None
            self.assertEqual(data["checked_files"], ["test_good.py"])

    def test_exit_2_fail_closed_and_json_argparse_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            clean = root / "test_clean.py"
            clean.write_text("def test_ok() -> None:\n    assert True\n", encoding="utf-8")

            # 1. Non-git --diff-only without --changed-files -> exit 2 JSON.
            rc, data, _, _ = _run_cli(str(root), "--diff-only", "--json")
            self.assertEqual(rc, 2)
            self.assertIsNotNone(data)
            assert data is not None
            self.assertFalse(data["passed"])
            self.assertEqual(data["error"], "NOT_A_GIT_REPO")
            self.assertTrue(str(data["instruction"]).strip())

            # 2. Missing path -> exit 2 JSON.
            rc, data, _, _ = _run_cli(str(root / "does_not_exist.py"), "--json")
            self.assertEqual(rc, 2)
            self.assertIsNotNone(data)
            assert data is not None
            self.assertEqual(data["error"], "PATH_NOT_FOUND")

            # 3. Unknown CLI flag with --json -> exit 2 JSON (custom ArgumentParser).
            rc, data, _, _ = _run_cli(str(clean), "--no-such-flag", "--json")
            self.assertEqual(rc, 2)
            self.assertIsNotNone(data)
            assert data is not None
            self.assertEqual(data["error"], "CLI_USAGE_ERROR")

            # 4. Missing required positional arg with --json -> exit 2 JSON.
            rc, data, _, _ = _run_cli("--json")
            self.assertEqual(rc, 2)
            self.assertIsNotNone(data)
            assert data is not None
            self.assertEqual(data["error"], "CLI_USAGE_ERROR")

            # 5. Python syntax error -> exit 2 JSON.
            broken_syntax = root / "test_broken_syntax.py"
            broken_syntax.write_text("def test_bad(:\n    pass\n", encoding="utf-8")
            rc, data, _, _ = _run_cli(str(broken_syntax), "--json")
            self.assertEqual(rc, 2)
            self.assertIsNotNone(data)
            assert data is not None
            self.assertEqual(data["error"], "SYNTAX_ERROR")

    def test_regression_non_utf8_py_fails_closed(self) -> None:
        """Non-UTF-8 Python files fail closed with exit 2 and valid JSON (no traceback)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for fname, raw in (
                ("test_bin_nul.py", b"\xff\xfe\x00def test_x(): pass\n"),
                ("test_bad_utf8.py", b"# \x80\x81\x82 invalid utf8\ndef test_x(): pass\n"),
            ):
                bad = root / fname
                bad.write_bytes(raw)
                rc, data, stdout, stderr = _run_cli(str(bad), "--json")
                self.assertEqual(rc, 2, stdout + stderr)
                self.assertNotIn("Traceback", stdout + stderr)
                self.assertIsNotNone(data)
                assert data is not None
                self.assertFalse(data["passed"])
                self.assertTrue(str(data.get("error", "")).strip())

    def test_regression_deeply_nested_ast_no_recursion_error(self) -> None:
        """Valid deeply nested AST expressions must not crash with RecursionError."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            deep = root / "test_deep.py"
            expr = " + ".join(["x"] * 1500)
            deep.write_text(
                f"def test_deep():\n    x = 1\n    assert ({expr}) == 1500\n",
                encoding="utf-8",
            )
            rc, data, stdout, stderr = _run_cli(str(deep), "--json")
            self.assertEqual(rc, 0, stdout + stderr)
            self.assertNotIn("Traceback", stdout + stderr)
            assert data is not None
            self.assertTrue(data["passed"])

    def test_regression_diff_only_pure_git_mv_into_simulation_file(self) -> None:
        """Pure git mv into a *sim* file must be audited under --diff-only (DST04)."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            (repo / "test_srv.py").write_text(
                "import threading\n"
                "from http.server import HTTPServer, BaseHTTPRequestHandler\n"
                "def test_srv():\n"
                "    ev = threading.Event()\n"
                "    srv = HTTPServer(('127.0.0.1', 0), BaseHTTPRequestHandler)\n"
                "    t = threading.Thread(target=srv.serve_forever)\n"
                "    t.start()\n"
                "    ev.set()\n"
                "    srv.shutdown()\n"
                "    t.join()\n",
                encoding="utf-8",
            )
            _init_git_repo(repo)
            _git_commit_all(repo, "baseline")
            subprocess.run(
                ["git", "-C", str(repo), "mv", "test_srv.py", "test_sim_srv.py"],
                check=True,
                capture_output=True,
            )
            rc, data, stdout, stderr = _run_cli(
                str(repo), "--diff-only", "--json"
            )
            self.assertEqual(rc, 1, stdout + stderr)
            assert data is not None
            findings = data["findings"]
            assert isinstance(findings, list)
            self.assertIn("DST04", [f["code"] for f in findings])

    def test_sim_name_precision_simple_vs_sim_modules(self) -> None:
        """SIM_NAME_RE must not false-positive on test_simple_http.py."""
        loopback_code = (
            "import http.server\n"
            "import threading\n"
            "import urllib.request\n"
            "\n"
            "class Handler(http.server.BaseHTTPRequestHandler):\n"
            "    pass\n"
            "\n"
            "def test_http_health() -> None:\n"
            "    ready = threading.Event()\n"
            "    srv = http.server.HTTPServer(('127.0.0.1', 0), Handler)\n"
            "    port = srv.server_address[1]\n"
            "    t = threading.Thread(target=srv.serve_forever, daemon=True)\n"
            "    t.start()\n"
            "    ready.set()\n"
            "    try:\n"
            "        urllib.request.urlopen(f'http://127.0.0.1:{port}/ok')\n"
            "    finally:\n"
            "        srv.shutdown()\n"
            "        t.join(timeout=5)\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            # Non-simulation filename containing substring "sim" stays Green.
            simple_file = root / "test_simple_http.py"
            simple_file.write_text(loopback_code, encoding="utf-8")
            rc, data, _, _ = _run_cli(str(simple_file), "--strict", "--json")
            self._assert_green(rc, data)

            # Explicit simulation filenames / dirs MUST trigger DST04.
            for rel in (
                "test_sim_srv.py",
                "sim_harness.py",
                "dst_runner.py",
                "sim/test_a.py",
            ):
                fp = root / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(loopback_code, encoding="utf-8")
                target = root / "sim" if "/" in rel else fp
                rc, data, _, _ = _run_cli(str(target), "--json")
                self._assert_red(rc, data, "DST04", "W3-MonolithLifecycle")

    def test_diff_only_spaces_subdir_zero_commit_unstaged_and_changed_files_errors(
        self,
    ) -> None:
        """Handles space filenames, git subdirs, 0-commit unstaged, and bad --changed-files."""
        with tempfile.TemporaryDirectory() as tmp:
            base = pathlib.Path(tmp)
            outside = base / "outside.py"
            outside.write_text("def test_ext() -> None:\n    assert True\n", encoding="utf-8")

            repo = base / "repo"
            sub = repo / "pkg" / "tests"
            sub.mkdir(parents=True)
            spaced = sub / "test my spaced.py"
            spaced.write_text("def test_ok() -> None:\n    assert True\n", encoding="utf-8")
            _init_git_repo(repo)
            _git_commit_all(repo, "baseline")

            # Tracked edit to space-named file inside nested git subdir.
            spaced.write_text(
                "import time\ndef test_ok() -> None:\n    time.sleep(0.2)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(sub), "--diff-only", "--json")
            self._assert_red(rc, data, "DST01", "W3-MonolithLifecycle")

            # Restore spaced file and verify untracked file inside nested subdir.
            spaced.write_text("def test_ok() -> None:\n    assert True\n", encoding="utf-8")
            untracked = sub / "test_sub_new.py"
            untracked.write_text(
                "import time\ndef test_u() -> None:\n    time.sleep(0.1)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(sub), "--diff-only", "--json")
            self._assert_red(rc, data, "DST01", "W3-MonolithLifecycle")
            untracked.unlink()

            # 0-commit repo with unstaged edit on top of a staged clean file.
            zero = base / "zero"
            zero.mkdir()
            _init_git_repo(zero)
            zfile = zero / "test_zero.py"
            zfile.write_text("def test_a() -> None:\n    assert True\n", encoding="utf-8")
            subprocess.run(
                ["git", "-C", str(zero), "add", "test_zero.py"],
                check=True,
                capture_output=True,
            )
            zfile.write_text(
                "import time\ndef test_a() -> None:\n    time.sleep(0.1)\n",
                encoding="utf-8",
            )
            rc, data, _, _ = _run_cli(str(zero), "--diff-only", "--json")
            self._assert_red(rc, data, "DST01", "W3-MonolithLifecycle")

            # Fail-closed --changed-files: empty, whitespace, missing, outside target.
            for bad_csv, expected_code in (
                ("", "INVALID_CHANGED_FILES"),
                ("  ,  ", "INVALID_CHANGED_FILES"),
                ("missing_file.py", "CHANGED_FILE_NOT_FOUND"),
                (str(outside), "CHANGED_FILE_OUTSIDE_TARGET"),
            ):
                rc, data, _, _ = _run_cli(
                    str(sub), "--diff-only", "--changed-files", bad_csv, "--json"
                )
                self.assertEqual(rc, 2)
                self.assertIsNotNone(data)
                assert data is not None
                self.assertFalse(data["passed"])
                self.assertEqual(data["error"], expected_code)


if __name__ == "__main__":
    unittest.main()
