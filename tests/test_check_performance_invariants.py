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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_performance_invariants.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = (
    REPO_ROOT
    / "engineering"
    / "skills"
    / "mechanical-sympathy-and-performance-invariants"
    / "scripts"
    / "check_performance_invariants.py"
)
TOOL_NAME = "check_performance_invariants"
REPORT_KEYS = frozenset(
    {
        "tool",
        "passed",
        "error_count",
        "warning_count",
        "diff_only",
        "checked_files",
        "findings",
    }
)
FINDING_KEYS = frozenset(
    {"severity", "code", "wall", "path", "message", "instruction"}
)
FATAL_KEYS = frozenset({"tool", "passed", "error", "message", "instruction"})


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_performance_invariants.py via python3 -B subprocess."""
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    parsed: dict[str, Any] | None = None
    if "--json" in args and proc.stdout.strip():
        parsed = json.loads(proc.stdout)
    return proc.returncode, parsed, proc.stdout, proc.stderr


def _write_json(path: Path, payload: object) -> Path:
    """Writes formatted UTF-8 JSON to path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def _write_text(path: Path, content: str) -> Path:
    """Writes UTF-8 text to path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _git(repo: Path, *args: str) -> None:
    """Runs git inside an isolated temporary repository."""
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Perf Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Perf Tester",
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
    """Initializes a self-contained git repository."""
    _git(repo, "init")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "Perf Tester")
    _git(repo, "config", "commit.gpgsign", "false")


def _sample_benchmark() -> dict[str, Any]:
    """Returns a valid benchmark.json satisfying PRF03 and PRF04."""
    return {
        "benchmarks": [
            {
                "name": "order_match",
                "sample_count": 100,
                "p50_ms": 1.2,
                "p95_ms": 4.0,
                "p99_ms": 8.0,
                "throughput_rps": 5000.0,
                "mean_ms": 1.8,
            }
        ]
    }


def _sample_baseline() -> dict[str, Any]:
    """Returns a valid baseline.json satisfying PRF04."""
    return {
        "min_sample_count": 30,
        "max_regression_pct": 10.0,
        "budgets": {
            "order_match": {
                "baseline_p95_ms": 4.0,
                "baseline_p99_ms": 8.0,
                "max_p95_ms": 5.0,
                "max_p99_ms": 10.0,
                "baseline_throughput_rps": 5000.0,
                "min_throughput_rps": 4000.0,
            }
        },
    }


def _populate_clean_repo(repo: Path) -> Path:
    """Creates a clean repo satisfying PRF01-PRF06 and all false-positive guards."""
    _write_json(repo / "benchmark.json", _sample_benchmark())
    _write_json(repo / "baseline.json", _sample_baseline())

    # Clean I/O batching, open-outside-loop, and inline allow-loop-io exemption.
    _write_text(
        repo / "src" / "io_batch.py",
        (
            "def ingest(cursor, rows, path, repo, cache) -> list[str]:\n"
            "    cursor.executemany('INSERT INTO t VALUES (?)', rows)\n"
            "    repo.bulk_insert(rows)\n"
            "    _ = cache.mget([r[0] for r in rows])\n"
            "    lines: list[str] = []\n"
            "    with open(path, encoding='utf-8') as handle:\n"
            "        for line in handle:\n"
            "            lines.append(line.strip())\n"
            "    return lines\n\n"
            "def retry_probe(http_client, urls: list[str]) -> list[int]:\n"
            "    codes: list[int] = []\n"
            "    for url in urls:\n"
            "        codes.append(http_client.get(url))  # prf: allow-loop-io -- fixed 2-endpoint health probe\n"
            "    return codes\n"
        ),
    )

    # Clean bounded queues + named constant + local BFS deque guard in non-queue module.
    _write_text(
        repo / "src" / "queues.py",
        (
            "import asyncio\n"
            "from collections import deque\n"
            "import queue\n\n"
            "QUEUE_CAPACITY = 256\n\n"
            "def build_buffers(seed: list[int]) -> tuple[object, ...]:\n"
            "    q1: queue.Queue[int] = queue.Queue(1024)\n"
            "    q2: queue.Queue[int] = queue.Queue(maxsize=QUEUE_CAPACITY)\n"
            "    q3: asyncio.Queue[int] = asyncio.Queue(maxsize=64)\n"
            "    ring_buffer: deque[int] = deque(maxlen=512)\n"
            "    work_queue: deque[int] = deque(seed, 512)\n"
            "    return (q1, q2, q3, ring_buffer, work_queue)\n"
        ),
    )
    _write_text(
        repo / "src" / "graph.py",
        (
            "from collections import deque\n\n"
            "def bfs_shortest(adj: dict[int, list[int]], start: int) -> list[int]:\n"
            "    visited: list[int] = []\n"
            "    frontier: deque[int] = deque([start])\n"
            "    while frontier:\n"
            "        node = frontier.popleft()\n"
            "        visited.append(node)\n"
            "        for nxt in adj.get(node, []):\n"
            "            if nxt not in visited:\n"
            "                frontier.append(nxt)\n"
            "    return visited\n"
        ),
    )

    # Clean hot-loop patterns (hoisted regex, numeric +=, list.append + join, inline exemption).
    _write_text(
        repo / "src" / "hot_loop.py",
        (
            "import re\n\n"
            "DIGIT_RE = re.compile(r'^\\d+$')\n\n"
            "def summarize(tokens: list[str], values: list[int]) -> tuple[str, int]:\n"
            "    parts: list[str] = []\n"
            "    for tok in tokens:\n"
            "        if DIGIT_RE.match(tok):\n"
            "            parts.append(tok)\n"
            "    total = 0\n"
            "    for v in values:\n"
            "        total += v\n"
            "    prefix = ''\n"
            "    for tag in ('a', 'b'):\n"
            "        prefix += tag  # prf: allow-hot-alloc -- fixed 2-tag prefix\n"
            "    return prefix + ','.join(parts), total\n"
        ),
    )

    # Clean tail-percentile Python benchmark check (mean supplemental + quantiles p95/p99).
    _write_text(
        repo / "src" / "perf_checks.py",
        (
            "import statistics\n\n"
            "def bench_order_match(samples: list[float]) -> None:\n"
            "    avg = statistics.mean(samples)\n"
            "    qs = statistics.quantiles(samples, n=100)\n"
            "    p95 = qs[94]\n"
            "    p99 = qs[98]\n"
            "    if p95 > 5.0 or p99 > 10.0 or avg < 0:\n"
            "        raise AssertionError('latency budget exceeded')\n"
        ),
    )

    # Clean single-threaded module mutating module-level dict & self._items (must PASS PRF06!).
    _write_text(
        repo / "src" / "single_thread.py",
        (
            "LOCAL_CACHE: dict[str, int] = {}\n\n"
            "def record_local(key: str, val: int) -> None:\n"
            "    LOCAL_CACHE[key] = val\n\n"
            "class SequentialAccumulator:\n"
            "    def __init__(self) -> None:\n"
            "        self._items: list[int] = []\n\n"
            "    def add(self, item: int) -> None:\n"
            "        self._items.append(item)\n"
        ),
    )

    # Clean concurrency module: lock-guarded mutation, Single-Writer queue, exemption, plain helper.
    _write_text(
        repo / "src" / "concurrent_safe.py",
        (
            "import queue\n"
            "import threading\n\n"
            "class PlainFormatter:\n"
            "    def __init__(self) -> None:\n"
            "        self._lines: list[str] = []\n\n"
            "    def push(self, line: str) -> None:\n"
            "        self._lines.append(line)\n\n"
            "class SafeLedger:\n"
            "    def __init__(self) -> None:\n"
            "        self._lock = threading.Lock()\n"
            "        self._events: list[int] = []\n"
            "        self._ring: queue.Queue[int] = queue.Queue(maxsize=128)\n\n"
            "    def locked_write(self, item: int) -> None:\n"
            "        with self._lock:\n"
            "            self._events.append(item)\n\n"
            "    def enqueue_event(self, item: int) -> None:\n"
            "        self._ring.put_nowait(item)\n\n"
            "    def single_writer_step(self, item: int) -> None:\n"
            "        self._events.append(item)  # prf: single-writer -- pinned disruptor loop\n\n"
            "    def start(self) -> threading.Thread:\n"
            "        t = threading.Thread(target=self.locked_write, args=(1,))\n"
            "        return t\n"
        ),
    )
    return repo


class _PerformanceAssertionMixin(unittest.TestCase):
    """Shared black-box JSON contract assertions for check_performance_invariants.py."""

    def _assert_finding_schema(self, finding: dict[str, Any]) -> None:
        self.assertEqual(set(finding.keys()), FINDING_KEYS)
        for key in FINDING_KEYS:
            self.assertIsInstance(finding[key], str)
            self.assertTrue(finding[key].strip(), f"Empty {key} in {finding}")
        self.assertFalse(
            finding["path"].startswith("/"),
            f"Finding path must be relative POSIX, got {finding['path']!r}",
        )
        instr = finding["instruction"].strip()
        self.assertGreaterEqual(len(instr), 12)
        self.assertGreaterEqual(len(instr.split()), 3)

    def _assert_report_envelope(self, report: dict[str, Any]) -> None:
        self.assertEqual(set(report.keys()), REPORT_KEYS)
        self.assertEqual(report["tool"], TOOL_NAME)
        self.assertIsInstance(report["passed"], bool)
        self.assertIsInstance(report["error_count"], int)
        self.assertIsInstance(report["warning_count"], int)
        self.assertIsInstance(report["diff_only"], bool)
        self.assertIsInstance(report["checked_files"], list)
        self.assertEqual(report["checked_files"], sorted(report["checked_files"]))
        self.assertIsInstance(report["findings"], list)

    def _assert_green(
        self,
        rc: int,
        report: dict[str, Any] | None,
        *,
        context: str = "",
    ) -> None:
        self.assertEqual(rc, 0, f"{context} report={report}")
        self.assertIsNotNone(report)
        assert report is not None
        self._assert_report_envelope(report)
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["warning_count"], 0)
        self.assertEqual(report["findings"], [])

    def _assert_red(
        self,
        rc: int,
        report: dict[str, Any] | None,
        code: str,
        wall: str,
        *,
        severity: str = "ERROR",
    ) -> list[dict[str, Any]]:
        self.assertEqual(rc, 1, f"Expected exit 1 for {code}, report={report}")
        self.assertIsNotNone(report)
        assert report is not None
        self._assert_report_envelope(report)
        self.assertFalse(report["passed"])
        self.assertGreaterEqual(report["error_count"], 1)
        matches = [f for f in report["findings"] if f["code"] == code]
        self.assertTrue(matches, f"Expected {code}, got {report['findings']}")
        for item in matches:
            self._assert_finding_schema(item)
            self.assertEqual(item["wall"], wall)
            self.assertEqual(item["severity"], severity)
        return matches

    def _assert_warning(
        self,
        rc: int,
        report: dict[str, Any] | None,
        code: str,
        wall: str,
    ) -> list[dict[str, Any]]:
        self.assertEqual(rc, 0, f"Expected warning exit 0 for {code}, report={report}")
        self.assertIsNotNone(report)
        assert report is not None
        self._assert_report_envelope(report)
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertGreaterEqual(report["warning_count"], 1)
        matches = [f for f in report["findings"] if f["code"] == code]
        self.assertTrue(matches, f"Expected warning {code}, got {report['findings']}")
        for item in matches:
            self._assert_finding_schema(item)
            self.assertEqual(item["wall"], wall)
            self.assertEqual(item["severity"], "WARNING")
        return matches

    def _assert_fatal(
        self,
        rc: int,
        report: dict[str, Any] | None,
        expected_codes: str | set[str],
        out: str,
        err: str,
    ) -> None:
        self.assertEqual(
            rc, 2, f"Expected exit 2 ({expected_codes}), out={out!r} err={err!r}"
        )
        self.assertNotIn("Traceback", out + err)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(set(report.keys()), FATAL_KEYS)
        self.assertEqual(report["tool"], TOOL_NAME)
        self.assertFalse(report["passed"])
        allowed = (
            {expected_codes} if isinstance(expected_codes, str) else expected_codes
        )
        self.assertIn(report["error"], allowed)
        self.assertTrue(str(report["message"]).strip())
        self.assertTrue(str(report["instruction"]).strip())


class CheckPerformanceInvariantsTests(_PerformanceAssertionMixin):
    """Acceptance, Red->Green mutation, diff-only, and fail-closed tests for PRF01-PRF06."""

    def test_clean_repo_single_json_bom_absent_manifests_and_hygiene(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc, rep, context=out + err)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("benchmark.json", rep["checked_files"])
            self.assertIn("src/queues.py", rep["checked_files"])

            # Text output mode passes with zero traceback.
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertNotIn("Traceback", out_txt + err_txt)

            # Single JSON benchmark file passed directly as <path> passes cleanly.
            rc_sf, rep_sf, out_sf, err_sf = _run_cli(
                [str(repo / "benchmark.json"), "--strict", "--json"]
            )
            self._assert_green(rc_sf, rep_sf, context=out_sf + err_sf)

            # perf_budget.json fallback when baseline.json is absent works cleanly.
            (repo / "baseline.json").unlink()
            _write_json(repo / "perf_budget.json", _sample_baseline())
            rc_pb, rep_pb, out_pb, err_pb = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_pb, rep_pb, context=out_pb + err_pb)

            # UTF-8 BOM-prefixed JSON and Python files parse cleanly.
            (repo / "benchmark.json").write_bytes(
                ("\ufeff" + json.dumps(_sample_benchmark(), indent=2) + "\n").encode(
                    "utf-8"
                )
            )
            (repo / "src" / "bom_clean.py").write_bytes(
                "\ufeffdef pure_sum(vals: list[int]) -> int:\n    return sum(vals)\n".encode(
                    "utf-8"
                )
            )
            rc_bom, rep_bom, out_bom, err_bom = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_bom, rep_bom, context=out_bom + err_bom)

            # Absent optional manifests run cleanly without error.
            (repo / "benchmark.json").unlink()
            (repo / "perf_budget.json").unlink()
            rc_nm, rep_nm, out_nm, err_nm = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_nm, rep_nm, context=out_nm + err_nm)

            # Zero bytecode artifacts written into target repo.
            self.assertEqual(list(repo.rglob("__pycache__")), [])
            self.assertEqual(list(repo.rglob("*.pyc")), [])

    def test_prf01_n_plus_1_loop_and_comprehension_io_red_to_green(self) -> None:
        io_cases = [
            (
                "for_requests_get",
                "import requests\ndef f(urls):\n    for u in urls:\n        requests.get(u)\n",
            ),
            (
                "async_for_httpx",
                "import httpx\nasync def f(stream):\n    async for u in stream:\n        await httpx.get(u)\n",
            ),
            (
                "while_cursor_execute",
                "def f(cursor, rows):\n    while rows:\n        cursor.execute('SELECT 1', rows.pop())\n",
            ),
            (
                "for_open_file",
                "def f(paths):\n    for p in paths:\n        open(p).read()\n",
            ),
            (
                "for_path_read_text",
                "from pathlib import Path\ndef f(paths):\n    for p in paths:\n        Path(p).read_text()\n",
            ),
            (
                "listcomp_requests_get",
                "import requests\ndef f(urls):\n    return [requests.get(u) for u in urls]\n",
            ),
            (
                "dictcomp_read_text",
                "def f(paths):\n    return {p.name: p.read_text() for p in paths}\n",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            target = repo / "src" / "bad_io.py"
            for label, code in io_cases:
                with self.subTest(prf01_case=label):
                    _write_text(target, code)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "PRF01", "W3-MonolithLifecycle")

            # Green: batch DB call outside/inside loop passes cleanly.
            _write_text(
                target,
                "def f(cursor, rows):\n    cursor.executemany('INSERT INTO t VALUES (?)', rows)\n",
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_prf02_unbounded_queues_simplequeue_and_bfs_deque_guard(
        self,
    ) -> None:
        unbounded_cases = [
            ("queue_default", "src/q.py", "import queue\nQ = queue.Queue()\n"),
            ("queue_zero_pos", "src/q.py", "import queue\nQ = queue.Queue(0)\n"),
            ("queue_neg_pos", "src/q.py", "import queue\nQ = queue.Queue(-5)\n"),
            ("queue_kw_none", "src/q.py", "import queue\nQ = queue.Queue(maxsize=None)\n"),
            ("queue_kw_false", "src/q.py", "import queue\nQ = queue.Queue(maxsize=False)\n"),
            ("lifo_queue", "src/q.py", "import queue\nQ = queue.LifoQueue()\n"),
            ("priority_queue", "src/q.py", "import queue\nQ = queue.PriorityQueue()\n"),
            ("asyncio_queue", "src/q.py", "import asyncio\nQ = asyncio.Queue()\n"),
            ("mp_queue", "src/q.py", "import multiprocessing\nQ = multiprocessing.Queue()\n"),
            ("simple_queue_unconditional", "src/q.py", "import queue\nQ = queue.SimpleQueue()\n"),
            ("deque_work_queue_name", "src/app.py", "from collections import deque\nwork_queue = deque()\n"),
            ("deque_ring_buffer_zero", "src/app.py", "from collections import deque\nring_buffer = deque([], 0)\n"),
            ("deque_in_worker_module", "src/worker.py", "from collections import deque\nitems = deque()\n"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            for label, rel, code in unbounded_cases:
                with self.subTest(prf02_case=label):
                    fp = _write_text(repo / rel, code)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    hits = self._assert_red(rc, rep, "PRF02", "W3-MonolithLifecycle")
                    if label == "simple_queue_unconditional":
                        joined = " ".join(h["instruction"] for h in hits).lower()
                        self.assertIn("maxsize", joined)
                    fp.unlink()

            # Green: bounded Queue/deque + local BFS deque in src/graph.py pass!
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_prf03_average_only_samples_inverted_percentiles_and_python_ast(
        self,
    ) -> None:
        base_entry = _sample_benchmark()["benchmarks"][0]
        bad_json_cases: list[tuple[str, dict[str, Any]]] = [
            (
                "mean_only_no_percentiles",
                {"name": "order_match", "sample_count": 50, "mean_ms": 2.0},
            ),
            (
                "missing_p99",
                {"name": "order_match", "sample_count": 50, "p95_ms": 4.0},
            ),
            (
                "missing_sample_count",
                {k: v for k, v in base_entry.items() if k != "sample_count"},
            ),
            (
                "insufficient_samples",
                {**base_entry, "sample_count": 10},
            ),
            (
                "negative_p95",
                {**base_entry, "p95_ms": -1.0},
            ),
            (
                "bool_sample_count",
                {**base_entry, "sample_count": True},
            ),
            (
                "inverted_p95_gt_p99",
                {**base_entry, "p95_ms": 12.0, "p99_ms": 8.0},
            ),
            (
                "inverted_p50_gt_p95",
                {**base_entry, "p50_ms": 6.0, "p95_ms": 4.0, "p99_ms": 8.0},
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            for label, entry in bad_json_cases:
                with self.subTest(prf03_json=label):
                    _write_json(repo / "benchmark.json", {"benchmarks": [entry]})
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "PRF03", "W5-AgentHarness")

            # CLI --min-samples 120 rejects sample_count=100!
            _write_json(repo / "benchmark.json", _sample_benchmark())
            rc_ms, rep_ms, _, _ = _run_cli(
                [str(repo), "--min-samples", "120", "--json"]
            )
            self._assert_red(rc_ms, rep_ms, "PRF03", "W5-AgentHarness")

            # Python AST average-only perf checkers trigger PRF03.
            py_cases = [
                (
                    "statistics_mean_only",
                    (
                        "import statistics\n"
                        "def bench_latency(samples: list[float]) -> None:\n"
                        "    assert statistics.mean(samples) < 10.0\n"
                    ),
                ),
                (
                    "sum_div_len_only",
                    (
                        "def check_order_latency(samples: list[float]) -> None:\n"
                        "    assert (sum(samples) / len(samples)) < 5.0\n"
                    ),
                ),
            ]
            bad_py = repo / "src" / "bad_perf.py"
            for label, code in py_cases:
                with self.subTest(prf03_py=label):
                    _write_text(bad_py, code)
                    rc_py, rep_py, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_py, rep_py, "PRF03", "W5-AgentHarness")
            bad_py.unlink()

            # Green: monotonic percentiles + >= 30 samples + quantile Python check pass!
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_prf04_threshold_regressions_baseline_precedence_and_tolerance(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # Red 1: hard ceiling, relative regression, throughput drop, and missing benchmark.
            base_entry = _sample_benchmark()["benchmarks"][0]
            bad_candidates: list[tuple[str, list[dict[str, Any]]]] = [
                ("p95_exceeds_max_ceiling", [{**base_entry, "p95_ms": 5.5, "p99_ms": 8.0}]),
                ("p99_exceeds_max_ceiling", [{**base_entry, "p99_ms": 10.5}]),
                ("p95_exceeds_relative_pct", [{**base_entry, "p95_ms": 4.5, "p99_ms": 8.0}]),
                ("p99_exceeds_relative_pct", [{**base_entry, "p99_ms": 9.0}]),
                ("throughput_below_min", [{**base_entry, "throughput_rps": 3900.0}]),
                ("throughput_below_relative_pct", [{**base_entry, "throughput_rps": 4400.0}]),
                ("missing_budgeted_benchmark", []),
            ]
            for label, benches in bad_candidates:
                with self.subTest(prf04_case=label):
                    _write_json(repo / "benchmark.json", {"benchmarks": benches})
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "PRF04", "W5-AgentHarness")

            # Red 2 & Green: --baseline override precedence over inline benchmark.json "budgets"!
            inline_relaxed = {
                "benchmarks": [{**base_entry, "p95_ms": 4.8, "p99_ms": 8.0}],
                "budgets": {
                    "order_match": {
                        "max_p95_ms": 100.0,
                        "max_p99_ms": 100.0,
                    }
                },
            }
            strict_baseline = _write_json(
                repo / "strict_baseline.json",
                {
                    "budgets": {
                        "order_match": {
                            "max_p95_ms": 4.5,
                            "max_p99_ms": 10.0,
                        }
                    }
                },
            )
            _write_json(repo / "benchmark.json", inline_relaxed)
            rc_ov_red, rep_ov_red, _, _ = _run_cli(
                [str(repo), "--baseline", str(strict_baseline), "--json"]
            )
            self._assert_red(rc_ov_red, rep_ov_red, "PRF04", "W5-AgentHarness")

            # Reverse precedence: strict inline budget overridden by relaxed --baseline -> Green!
            inline_strict = {
                "benchmarks": [{**base_entry, "p95_ms": 4.8, "p99_ms": 8.0}],
                "budgets": {"order_match": {"max_p95_ms": 2.0, "max_p99_ms": 3.0}},
            }
            relaxed_baseline = _write_json(
                repo / "relaxed_baseline.json",
                {"budgets": {"order_match": {"max_p95_ms": 6.0, "max_p99_ms": 12.0}}},
            )
            _write_json(repo / "benchmark.json", inline_strict)
            rc_ov_ok, rep_ov_ok, out_ov, err_ov = _run_cli(
                [str(repo), "--baseline", str(relaxed_baseline), "--strict", "--json"]
            )
            self._assert_green(rc_ov_ok, rep_ov_ok, context=out_ov + err_ov)

            # 1e-9 boundary tolerance: within 1e-9 passes; beyond 1e-9 fails!
            boundary_baseline = _write_json(
                repo / "boundary_baseline.json",
                {
                    "max_regression_pct": 10.0,
                    "budgets": {
                        "order_match": {
                            "baseline_p95_ms": 10.0,
                            "max_p95_ms": 11.0,
                            "baseline_p99_ms": 20.0,
                            "max_p99_ms": 22.0,
                            "baseline_throughput_rps": 1000.0,
                            "min_throughput_rps": 900.0,
                            "max_regression_pct": 10.0,
                        }
                    },
                },
            )
            _write_json(
                repo / "benchmark.json",
                {
                    "benchmarks": [
                        {
                            "name": "order_match",
                            "sample_count": 50,
                            "p50_ms": 5.0,
                            "p95_ms": 11.0 + 5e-10,
                            "p99_ms": 22.0 + 5e-10,
                            "throughput_rps": 900.0 - 5e-10,
                        }
                    ]
                },
            )
            rc_tol_ok, rep_tol_ok, out_tol, err_tol = _run_cli(
                [str(repo), "--baseline", str(boundary_baseline), "--strict", "--json"]
            )
            self._assert_green(rc_tol_ok, rep_tol_ok, context=out_tol + err_tol)

            _write_json(
                repo / "benchmark.json",
                {
                    "benchmarks": [
                        {
                            "name": "order_match",
                            "sample_count": 50,
                            "p50_ms": 5.0,
                            "p95_ms": 11.0 + 1e-5,
                            "p99_ms": 22.0,
                            "throughput_rps": 900.0,
                        }
                    ]
                },
            )
            rc_tol_red, rep_tol_red, _, _ = _run_cli(
                [str(repo), "--baseline", str(boundary_baseline), "--json"]
            )
            self._assert_red(rc_tol_red, rep_tol_red, "PRF04", "W5-AgentHarness")

            # CLI --max-regression-pct 5.0 tightens top-level default (10.0 -> 5.0).
            _write_json(
                repo / "benchmark.json",
                {"benchmarks": [{**base_entry, "p95_ms": 4.3, "p99_ms": 8.0}]},
            )
            rc_pct_ok, rep_pct_ok, _, _ = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_pct_ok, rep_pct_ok)
            rc_pct_red, rep_pct_red, _, _ = _run_cli(
                [str(repo), "--max-regression-pct", "5.0", "--json"]
            )
            self._assert_red(rc_pct_red, rep_pct_red, "PRF04", "W5-AgentHarness")

            # Per-benchmark max_regression_pct tightens top-level default (10.0 -> 5.0) without CLI flag.
            per_bench_baseline = copy.deepcopy(_sample_baseline())
            per_bench_baseline["budgets"]["order_match"]["max_regression_pct"] = 5.0
            pb_file = _write_json(repo / "per_bench_baseline.json", per_bench_baseline)
            rc_pb_red, rep_pb_red, _, _ = _run_cli(
                [str(repo), "--baseline", str(pb_file), "--json"]
            )
            self._assert_red(rc_pb_red, rep_pb_red, "PRF04", "W5-AgentHarness")

    def test_prf05_hot_loop_allocations_and_strict_promotion_red_to_green(
        self,
    ) -> None:
        hot_cases = [
            (
                "str_aug_assign",
                "def f(xs):\n    buf = ''\n    for x in xs:\n        buf += x\n    return buf\n",
            ),
            (
                "bytes_aug_assign",
                "def f(xs):\n    raw = b''\n    for x in xs:\n        raw += x\n    return raw\n",
            ),
            (
                "annotated_str_aug_assign",
                "def f(xs, init):\n    out: str = init()\n    for x in xs:\n        out += x\n    return out\n",
            ),
            (
                "fstring_aug_assign",
                "def f(xs, msg):\n    for x in xs:\n        msg += f'{x},'\n    return msg\n",
            ),
            (
                "str_binop_reassign",
                "def f(xs):\n    buf = ''\n    for x in xs:\n        buf = buf + 'x'\n    return buf\n",
            ),
            (
                "list_insert_zero",
                "def f(xs):\n    out = []\n    for x in xs:\n        out.insert(0, x)\n    return out\n",
            ),
            (
                "regex_compile_in_loop",
                "import re\ndef f(xs):\n    for x in xs:\n        re.compile(r'^\\d+$').match(x)\n",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            target = repo / "src" / "bad_hot.py"
            for label, code in hot_cases:
                with self.subTest(prf05_case=label):
                    _write_text(target, code)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "PRF05", "W3-MonolithLifecycle")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "PRF05", "W3-MonolithLifecycle")

            # Green: list.append + join and hoisted regex pass cleanly.
            _write_text(
                target,
                (
                    "import re\n"
                    "PAT = re.compile(r'^\\d+$')\n"
                    "def f(xs: list[str]) -> str:\n"
                    "    parts: list[str] = []\n"
                    "    for x in xs:\n"
                    "        if PAT.match(x):\n"
                    "            parts.append(x)\n"
                    "    return ','.join(parts)\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_prf06_unsynchronized_concurrent_writers_vs_single_threaded_guard(
        self,
    ) -> None:
        concurrent_cases = [
            (
                "module_global_dict_in_threaded_mod",
                (
                    "import threading\n"
                    "SHARED_CACHE: dict[str, int] = {}\n"
                    "def worker(k: str, v: int) -> None:\n"
                    "    SHARED_CACHE[k] = v\n"
                    "def spawn() -> threading.Thread:\n"
                    "    return threading.Thread(target=worker, args=('a', 1))\n"
                ),
            ),
            (
                "thread_target_unsync_self_mutation",
                (
                    "import threading\n"
                    "class UnsafeWorker:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._results: list[int] = []\n"
                    "    def run_item(self, x: int) -> None:\n"
                    "        self._results.append(x)\n"
                    "    def start(self) -> threading.Thread:\n"
                    "        return threading.Thread(target=self.run_item, args=(1,))\n"
                ),
            ),
            (
                "executor_submit_unsync_self_counter",
                (
                    "from concurrent.futures import ThreadPoolExecutor\n"
                    "class UnsafePool:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._count = 0\n"
                    "    def record(self) -> None:\n"
                    "        self._count += 1\n"
                    "    def dispatch(self, pool: ThreadPoolExecutor) -> None:\n"
                    "        pool.submit(self.record)\n"
                ),
            ),
            (
                "asyncio_create_task_unsync_self_dict",
                (
                    "import asyncio\n"
                    "class UnsafeAsync:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._state: dict[str, int] = {}\n"
                    "    async def handle(self, k: str, v: int) -> None:\n"
                    "        self._state[k] = v\n"
                    "    async def launch(self) -> None:\n"
                    "        asyncio.create_task(self.handle('k', 1))\n"
                ),
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            target = repo / "src" / "bad_concurrency.py"
            for label, code in concurrent_cases:
                with self.subTest(prf06_case=label):
                    _write_text(target, code)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "PRF06", "W3-MonolithLifecycle")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "PRF06", "W3-MonolithLifecycle")

            # Green: guard with asyncio.Lock / threading.Lock passes cleanly (single_thread.py also passes!).
            _write_text(
                target,
                (
                    "import asyncio\n"
                    "class SafeAsync:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._lock = asyncio.Lock()\n"
                    "        self._state: dict[str, int] = {}\n"
                    "    async def handle(self, k: str, v: int) -> None:\n"
                    "        async with self._lock:\n"
                    "            self._state[k] = v\n"
                    "    async def launch(self) -> None:\n"
                    "        asyncio.create_task(self.handle('k', 1))\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_diff_only_base_ref_and_changed_files_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1) Non-git dir under --diff-only -> exit 2 NOT_A_GIT_REPO (JSON + text).
            non_git = _populate_clean_repo(root / "non_git")
            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [str(non_git), "--diff-only", "--json"]
            )
            self._assert_fatal(rc_ng, rep_ng, "NOT_A_GIT_REPO", out_ng, err_ng)
            rc_ngt, _, out_ngt, err_ngt = _run_cli([str(non_git), "--diff-only"])
            self.assertEqual(rc_ngt, 2)
            self.assertNotIn("Traceback", out_ngt + err_ngt)

            # 2) Git repo with pre-existing brownfield violation on untouched line.
            repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(repo)
            legacy_py = _write_text(
                repo / "src" / "legacy.py",
                (
                    "import queue\n\n"
                    "def old_queue():\n"
                    "    return queue.Queue()\n\n"
                    "def clean_fn(x: int) -> int:\n"
                    "    return x + 1\n"
                ),
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline brownfield")

            # Editing only clean_fn suppresses untouched old_queue() under --diff-only!
            _write_text(
                legacy_py,
                (
                    "import queue\n\n"
                    "def old_queue():\n"
                    "    return queue.Queue()\n\n"
                    "def clean_fn(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            rc_sup, rep_sup, out_sup, err_sup = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_sup, rep_sup, context=out_sup + err_sup)
            assert rep_sup is not None
            self.assertTrue(rep_sup["diff_only"])

            # Editing old_queue() line IS caught under --diff-only!
            _write_text(
                legacy_py,
                (
                    "import queue\n\n"
                    "def old_queue():\n"
                    "    return queue.SimpleQueue()\n\n"
                    "def clean_fn(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            rc_hit, rep_hit, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_hit, rep_hit, "PRF02", "W3-MonolithLifecycle")

            # Restore legacy.py; add untracked violating file -> caught by tracked+untracked union!
            _git(repo, "checkout", "--", "src/legacy.py")
            untracked = _write_text(
                repo / "src" / "untracked_io.py",
                "import requests\ndef pull(us):\n    for u in us:\n        requests.get(u)\n",
            )
            rc_ut, rep_ut, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ut, rep_ut, "PRF01", "W3-MonolithLifecycle")
            untracked.unlink()

            # Manifest-wide PRF04 stays active under --diff-only even when benchmark.json is untouched!
            regressed = copy.deepcopy(_sample_benchmark())
            regressed["benchmarks"][0]["p95_ms"] = 9.0
            _write_json(repo / "benchmark.json", regressed)
            _git(repo, "add", "benchmark.json")
            _git(repo, "commit", "-m", "commit regressed benchmark")
            rc_mw, rep_mw, _, _ = _run_cli([str(repo), "--diff-only", "--json"])
            self._assert_red(rc_mw, rep_mw, "PRF04", "W5-AgentHarness")
            _write_json(repo / "benchmark.json", _sample_benchmark())
            _git(repo, "add", "benchmark.json")
            _git(repo, "commit", "-m", "restore clean benchmark")

            # 3) Invalid / leading-dash --base-ref -> exit 2 INVALID_BASE_REF.
            for bad_ref in ("no_such_ref_999", "--exec=evil", "-HEAD", "   "):
                with self.subTest(bad_base_ref=bad_ref):
                    rc_br, rep_br, out_br, err_br = _run_cli(
                        [
                            str(repo),
                            "--diff-only",
                            f"--base-ref={bad_ref}",
                            "--json",
                        ]
                    )
                    self._assert_fatal(
                        rc_br, rep_br, "INVALID_BASE_REF", out_br, err_br
                    )

            # 4) --changed-files valid vs invalid (empty, missing, dir, out-of-root).
            rc_cf, rep_cf, _, _ = _run_cli(
                [
                    str(repo),
                    "--changed-files",
                    "src/legacy.py",
                    "--strict",
                    "--json",
                ]
            )
            self._assert_red(rc_cf, rep_cf, "PRF02", "W3-MonolithLifecycle")
            assert rep_cf is not None
            self.assertTrue(rep_cf["diff_only"])

            outside = _write_text(root / "outside.py", "x = 1\n")
            for bad_cf in ("", "src/missing.py", "src", str(outside)):
                with self.subTest(bad_changed_files=bad_cf):
                    rc_bcf, rep_bcf, out_bcf, err_bcf = _run_cli(
                        [str(repo), "--changed-files", bad_cf, "--json"]
                    )
                    self._assert_fatal(
                        rc_bcf, rep_bcf, "INVALID_CHANGED_FILES", out_bcf, err_bcf
                    )

    def test_fail_closed_exit_2_cli_thresholds_json_syntax_utf8_and_symlinks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) JSON-aware CLI usage error.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal(rc_u, rep_u, "CLI_USAGE_ERROR", out_u, err_u)

            # 2) Out-of-range / non-finite numeric CLI flags -> exit 2 INVALID_ARGUMENT / CLI_USAGE_ERROR.
            for flag_arg in (
                "--min-samples=0",
                "--min-samples=-5",
                "--max-regression-pct=-0.5",
                "--max-regression-pct=nan",
                "--max-regression-pct=inf",
            ):
                with self.subTest(bad_threshold=flag_arg):
                    rc_t, rep_t, out_t, err_t = _run_cli(
                        [str(repo), flag_arg, "--json"]
                    )
                    self._assert_fatal(
                        rc_t,
                        rep_t,
                        {"INVALID_ARGUMENT", "CLI_USAGE_ERROR"},
                        out_t,
                        err_t,
                    )

            # 3) Missing target path and explicit --benchmark / --baseline paths.
            rc_mp, rep_mp, out_mp, err_mp = _run_cli(
                [str(root / "does_not_exist"), "--json"]
            )
            self._assert_fatal(
                rc_mp, rep_mp, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_mp, err_mp
            )

            rc_bm, rep_bm, out_bm, err_bm = _run_cli(
                [str(repo), "--benchmark", str(repo / "missing_bench.json"), "--json"]
            )
            self._assert_fatal(
                rc_bm, rep_bm, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_bm, err_bm
            )

            rc_bl, rep_bl, out_bl, err_bl = _run_cli(
                [str(repo), "--baseline", str(repo / "missing_base.json"), "--json"]
            )
            self._assert_fatal(
                rc_bl, rep_bl, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_bl, err_bl
            )

            # 4) Malformed & non-RFC-8259 (NaN / Infinity) JSON -> INVALID_JSON.
            for bad_json in (
                '{"benchmarks": [',
                '{"benchmarks": [], "x": NaN}',
                '{"benchmarks": [], "x": Infinity}',
            ):
                with self.subTest(bad_json=bad_json):
                    _write_text(repo / "benchmark.json", bad_json)
                    rc_j, rep_j, out_j, err_j = _run_cli([str(repo), "--json"])
                    self._assert_fatal(rc_j, rep_j, "INVALID_JSON", out_j, err_j)
            _write_json(repo / "benchmark.json", _sample_benchmark())

            # 5) Non-UTF-8 bytes in JSON and Python source -> READ_ERROR.
            (repo / "benchmark.json").write_bytes(b"\xff\xfe\x00")
            rc_ru, rep_ru, out_ru, err_ru = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_ru, rep_ru, "READ_ERROR", out_ru, err_ru)
            _write_json(repo / "benchmark.json", _sample_benchmark())

            broken_py = repo / "src" / "broken.py"
            broken_py.write_bytes(b"\x80\x81\x82")
            rc_pu, rep_pu, out_pu, err_pu = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_pu, rep_pu, "READ_ERROR", out_pu, err_pu)

            # 6) Python SyntaxError -> SYNTAX_ERROR.
            _write_text(broken_py, "def oops(:\n")
            rc_sy, rep_sy, out_sy, err_sy = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_sy, rep_sy, "SYNTAX_ERROR", out_sy, err_sy)
            broken_py.unlink()

            # 7) Escaping symlinks on auto-discovered and explicit manifests -> SYMLINK_ESCAPE.
            ext_bench = _write_json(root / "ext_bench.json", _sample_benchmark())
            (repo / "benchmark.json").unlink()
            os.symlink(ext_bench, repo / "benchmark.json")
            rc_se1, rep_se1, out_se1, err_se1 = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_se1, rep_se1, "SYMLINK_ESCAPE", out_se1, err_se1)

            rc_se2, rep_se2, out_se2, err_se2 = _run_cli(
                [
                    str(repo),
                    "--benchmark",
                    str(repo / "benchmark.json"),
                    "--json",
                ]
            )
            self._assert_fatal(rc_se2, rep_se2, "SYMLINK_ESCAPE", out_se2, err_se2)

    def test_r2_prf01_sqlalchemy_orm_loop_io_and_prf04_cli_pct_precedence(
        self,
    ) -> None:
        orm_cases = [
            (
                "for_session_scalars",
                "def load(session, stmts):\n    for stmt in stmts:\n        session.scalars(stmt)\n",
            ),
            (
                "for_session_scalar",
                "def load(session, stmts):\n    for stmt in stmts:\n        session.scalar(stmt)\n",
            ),
            (
                "for_session_get",
                "def load(session, Order, ids):\n    for oid in ids:\n        session.get(Order, oid)\n",
            ),
            (
                "for_db_query",
                "def load(db, Order, ids):\n    for oid in ids:\n        db.query(Order).filter_by(id=oid).first()\n",
            ),
            (
                "comp_session_get",
                "def load(session, Order, ids):\n    return [session.get(Order, oid) for oid in ids]\n",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            orm_py = repo / "src" / "r2_orm.py"

            # PRF01 Red: SQLAlchemy 2.0 / ORM query methods inside loops & comprehensions.
            for label, code in orm_cases:
                with self.subTest(r2_prf01=label):
                    _write_text(orm_py, code)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "PRF01", "W3-MonolithLifecycle")

            # PRF01 Green false-positive guard: plain cache.get / mapping.get in loops pass!
            _write_text(
                orm_py,
                (
                    "def resolve(cache: dict[str, int], mapping: dict[str, int], keys: list[str]) -> list[int | None]:\n"
                    "    out: list[int | None] = []\n"
                    "    for k in keys:\n"
                    "        out.append(cache.get(k))\n"
                    "    return out + [mapping.get(k) for k in keys]\n"
                ),
            )
            rc_orm_ok, rep_orm_ok, out_orm, err_orm = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_orm_ok, rep_orm_ok, context=out_orm + err_orm)

            # PRF04 Red->Green: explicit CLI --max-regression-pct 2.0 overrides per-benchmark 5.0!
            _write_json(
                repo / "baseline.json",
                {
                    "min_sample_count": 30,
                    "max_regression_pct": 10.0,
                    "budgets": {
                        "order_match": {
                            "baseline_p95_ms": 10.0,
                            "baseline_p99_ms": 20.0,
                            "max_p95_ms": 20.0,
                            "max_p99_ms": 30.0,
                            "max_regression_pct": 5.0,
                        }
                    },
                },
            )
            _write_json(
                repo / "benchmark.json",
                {
                    "benchmarks": [
                        {
                            "name": "order_match",
                            "sample_count": 50,
                            "p50_ms": 4.0,
                            "p95_ms": 10.35,
                            "p99_ms": 20.0,
                        }
                    ]
                },
            )
            # Without CLI flag: 3.5% regression <= per-benchmark 5.0% -> PASS.
            rc_omitted, rep_omitted, out_om, err_om = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_omitted, rep_omitted, context=out_om + err_om)

            # With explicit CLI --max-regression-pct 2.0: 3.5% > 2.0% -> FAIL PRF04!
            rc_cli, rep_cli, _, _ = _run_cli(
                [str(repo), "--max-regression-pct", "2.0", "--json"]
            )
            self._assert_red(rc_cli, rep_cli, "PRF04", "W5-AgentHarness")

    def test_gate2_self_waiver_blocked_ast_spoof_baseline_keys_nested_prf06_and_alias(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) P0 benchmark.json self-waiver blocked (both with external --baseline AND single-file).
            ext_baseline = _write_json(
                repo / "strict_ext_baseline.json", _sample_baseline()
            )
            waiver_bench = _write_json(
                repo / "benchmark.json",
                {
                    "min_sample_count": 1,
                    "max_regression_pct": 10000.0,
                    "benchmarks": [
                        {
                            "name": "order_match",
                            "sample_count": 1,
                            "p50_ms": 100.0,
                            "p95_ms": 400.0,
                            "p99_ms": 800.0,
                            "throughput_rps": 5000.0,
                        }
                    ],
                },
            )
            rc_sw, rep_sw, _, _ = _run_cli(
                [str(repo), "--baseline", str(ext_baseline), "--json"]
            )
            self._assert_red(rc_sw, rep_sw, "PRF03", "W5-AgentHarness")
            self._assert_red(rc_sw, rep_sw, "PRF04", "W5-AgentHarness")

            # Single-file benchmark.json with min_sample_count=1 and sample_count=1 still fails PRF03!
            single_waiver = _write_json(
                root / "single_waiver.json",
                {
                    "min_sample_count": 1,
                    "benchmarks": [
                        {
                            "name": "solo_op",
                            "sample_count": 1,
                            "p50_ms": 1.0,
                            "p95_ms": 2.0,
                            "p99_ms": 3.0,
                        }
                    ],
                },
            )
            rc_sf, rep_sf, _, _ = _run_cli([str(single_waiver), "--json"])
            self._assert_red(rc_sf, rep_sf, "PRF03", "W5-AgentHarness")
            _write_json(waiver_bench, _sample_benchmark())
            ext_baseline.unlink()

            # 2) PRF03 Python AST docstring & assert-message spoofing triggers PRF03.
            spoof_py = _write_text(
                repo / "src" / "spoof_perf.py",
                (
                    "import statistics\n"
                    "def bench_checkout(samples: list[float]) -> None:\n"
                    '    """TODO: add p95 later."""\n'
                    '    assert statistics.mean(samples) < 10.0, "check p99"\n'
                ),
            )
            rc_sp, rep_sp, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_sp, rep_sp, "PRF03", "W5-AgentHarness")
            spoof_py.unlink()

            # 3) baseline.json unprefixed tail-key bypasses trigger PRF03.
            _write_json(
                repo / "benchmark.json",
                {
                    "benchmarks": [
                        {
                            "name": "op",
                            "sample_count": 50,
                            "p50_ms": 2.0,
                            "p95_ms": 4.0,
                            "p99_ms": 8.0,
                        }
                    ]
                },
            )
            for label, bad_base in (
                (
                    "bool_unprefixed_p95_with_mean",
                    {"budgets": {"op": {"mean_ms": 5.0, "p95_ms": True}}},
                ),
                (
                    "unprefixed_p95_p99_in_budgets",
                    {"budgets": {"op": {"p95_ms": 10.0, "p99_ms": 20.0}}},
                ),
            ):
                with self.subTest(bad_baseline_keys=label):
                    _write_json(repo / "baseline.json", bad_base)
                    rc_bk, rep_bk, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_bk, rep_bk, "PRF03", "W5-AgentHarness")
            _write_json(repo / "benchmark.json", _sample_benchmark())
            _write_json(repo / "baseline.json", _sample_baseline())

            # 4) PRF06 nested subscript & subscript-container mutations Red -> Green.
            nested_cases = [
                (
                    "module_nested_subscript_assign",
                    (
                        "import threading\n"
                        "STATE: dict[str, dict[str, int]] = {'a': {}}\n"
                        "def writer(k: str) -> None:\n"
                        "    STATE[k]['x'] = 1\n"
                        "def spawn() -> threading.Thread:\n"
                        "    return threading.Thread(target=writer, args=('a',))\n"
                    ),
                ),
                (
                    "self_nested_subscript_assign",
                    (
                        "import threading\n"
                        "class NestedWorker:\n"
                        "    def __init__(self) -> None:\n"
                        "        self.data: dict[str, dict[str, int]] = {'a': {}}\n"
                        "    def write(self, k: str, v: int) -> None:\n"
                        "        self.data[k]['v'] = v\n"
                        "    def start(self) -> threading.Thread:\n"
                        "        return threading.Thread(target=self.write, args=('a', 1))\n"
                    ),
                ),
                (
                    "module_subscript_container_append",
                    (
                        "import threading\n"
                        "BUCKETS: dict[str, list[int]] = {'a': []}\n"
                        "def push(k: str, v: int) -> None:\n"
                        "    BUCKETS[k].append(v)\n"
                        "def spawn() -> threading.Thread:\n"
                        "    return threading.Thread(target=push, args=('a', 1))\n"
                    ),
                ),
            ]
            nested_py = repo / "src" / "nested_conc.py"
            for label, code in nested_cases:
                with self.subTest(prf06_nested=label):
                    _write_text(nested_py, code)
                    rc_nw, rep_nw, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_nw, rep_nw, "PRF06", "W3-MonolithLifecycle")
                    rc_ns, rep_ns, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_ns, rep_ns, "PRF06", "W3-MonolithLifecycle")

            # Green: wrapped in with lock / async with lock passes cleanly!
            _write_text(
                nested_py,
                (
                    "import asyncio\n"
                    "import threading\n"
                    "LOCK = threading.Lock()\n"
                    "STATE: dict[str, dict[str, int]] = {'a': {}}\n"
                    "BUCKETS: dict[str, list[int]] = {'a': []}\n"
                    "def safe_sync(k: str, v: int) -> None:\n"
                    "    with LOCK:\n"
                    "        STATE[k]['x'] = v\n"
                    "        BUCKETS[k].append(v)\n"
                    "class SafeNestedAsync:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._lock = asyncio.Lock()\n"
                    "        self.data: dict[str, dict[str, int]] = {'a': {}}\n"
                    "    async def write(self, k: str, v: int) -> None:\n"
                    "        async with self._lock:\n"
                    "            self.data[k]['v'] = v\n"
                    "    async def launch(self) -> None:\n"
                    "        asyncio.create_task(self.write('a', 1))\n"
                ),
            )
            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ng, rep_ng, context=out_ng + err_ng)

            # 5) Symlinked-root-alias escape: alias_repo -> real_repo, evil_dir -> outside_dir.
            real_repo = _populate_clean_repo(root / "real_repo")
            alias_repo = root / "alias_repo"
            os.symlink(real_repo, alias_repo)
            outside_dir = root / "outside_dir"
            _write_json(outside_dir / "benchmark.json", _sample_benchmark())
            os.symlink(outside_dir, real_repo / "evil_dir")

            rc_al_ok, rep_al_ok, out_al_ok, err_al_ok = _run_cli(
                [
                    str(alias_repo),
                    "--benchmark",
                    str(alias_repo / "benchmark.json"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_al_ok, rep_al_ok, context=out_al_ok + err_al_ok)

            rc_al_esc, rep_al_esc, out_al_esc, err_al_esc = _run_cli(
                [
                    str(alias_repo),
                    "--benchmark",
                    str(alias_repo / "evil_dir" / "benchmark.json"),
                    "--json",
                ]
            )
            self._assert_fatal(
                rc_al_esc, rep_al_esc, "SYMLINK_ESCAPE", out_al_esc, err_al_esc
            )


if __name__ == "__main__":
    unittest.main()
