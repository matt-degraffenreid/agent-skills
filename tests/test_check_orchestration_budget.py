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
"""Red->Green mutation proofs and CLI tests for `check_orchestration_budget.py` (ORC01-ORC06)."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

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
    / "agent-architecture"
    / "skills"
    / "orchestrator-working-memory-budget"
    / "scripts"
    / "check_orchestration_budget.py"
)


def _run_cli(
    *args: str, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Invokes `check_orchestration_budget.py` with `-B` to avoid bytecode creation."""
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def _run_git(repo: Path, *args: str) -> None:
    """Runs git inside an isolated temporary repository."""
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Orchestration Tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "Orchestration Tester",
        "GIT_COMMITTER_EMAIL": "tester@example.com",
    }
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
            f"git {' '.join(args)} failed ({proc.returncode}): "
            f"{proc.stderr or proc.stdout}"
        )


def _init_git_repo(repo: Path) -> None:
    """Initializes a fresh temporary git repository."""
    _run_git(repo, "init")
    _run_git(repo, "config", "user.name", "Orchestration Tester")
    _run_git(repo, "config", "user.email", "tester@example.com")
    _run_git(repo, "config", "commit.gpgsign", "false")


def _write(path: Path, content: str) -> None:
    """Writes UTF-8 text creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_json(path: Path, payload: Any) -> None:
    """Writes formatted JSON to `path`."""
    _write(path, json.dumps(payload, indent=2) + "\n")


def _make_worker(
    worker_id: str,
    *,
    wave: int = 0,
    write_scopes: list[str] | None = None,
    read_only: bool = False,
    depends_on: list[str] | None = None,
    parallel_group: str | None = None,
) -> dict[str, Any]:
    """Builds a valid worker definition satisfying ORC01-ORC05."""
    entry: dict[str, Any] = {
        "id": worker_id,
        "wave": wave,
        "read_only": read_only,
        "repo_wide_git_ops": False,
        "write_scopes": [] if write_scopes is None else write_scopes,
        "max_turns": 12,
        "max_tokens": 16000,
        "timeout_seconds": 120,
        "return_mode": "structured_summary",
        "poll_full_transcript": False,
        "handoff_schema": {
            "required": ["status", "changed_files", "summary"],
            "max_summary_chars": 2000,
        },
    }
    if depends_on is not None:
        entry["depends_on"] = depends_on
    if parallel_group is not None:
        entry["parallel_group"] = parallel_group
    return entry


def _base_valid_manifest() -> dict[str, Any]:
    """Returns a minimal valid `orchestration.json` satisfying ORC01-ORC05."""
    return {
        "max_parallel_workers": 3,
        "max_delegation_depth": 2,
        "max_orchestrator_context_tokens": 32000,
        "exempt_paths": ["legacy_orch/**"],
        "workers": [
            _make_worker("auth-v1", wave=0, write_scopes=["src/auth/**"]),
            _make_worker("auth-v2", wave=0, write_scopes=["src/auth_v2/**"]),
            _make_worker("reviewer", wave=0, read_only=True, write_scopes=[]),
        ],
    }


class CheckOrchestrationBudgetTests(unittest.TestCase):
    """Black-box Red->Green mutation proofs and hardening regressions for ORC01-ORC06."""

    def _parse_json(self, proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as err:
            self.fail(
                f"Expected valid JSON on stdout (rc={proc.returncode}), got {err}:\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        self.assertIsInstance(data, dict)
        return data

    def _assert_red(
        self,
        proc: subprocess.CompletedProcess[str],
        code: str,
        wall: str,
        *,
        expected_severity: str = "ERROR",
    ) -> list[dict[str, Any]]:
        self.assertEqual(
            proc.returncode, 1, f"Expected exit 1:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        data = self._parse_json(proc)
        self.assertEqual(data.get("tool"), "check_orchestration_budget")
        self.assertFalse(data.get("passed"))
        self.assertGreaterEqual(int(data.get("error_count", 0)), 1)
        findings = data.get("findings", [])
        matches = [f for f in findings if f.get("code") == code]
        self.assertTrue(matches, f"Expected {code} in findings: {findings}")
        for item in matches:
            self.assertEqual(item.get("wall"), wall)
            self.assertEqual(item.get("severity"), expected_severity)
            self.assertTrue(isinstance(item.get("path"), str) and item["path"].strip())
            self.assertTrue(isinstance(item.get("message"), str) and item["message"].strip())
            instr = item.get("instruction", "")
            self.assertTrue(
                isinstance(instr, str) and len(instr.strip()) >= 12 and len(instr.split()) >= 3,
                f"Non-actionable instruction: {item}",
            )
        return matches

    def _assert_green(self, proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
        self.assertEqual(
            proc.returncode, 0, f"Expected exit 0:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        data = self._parse_json(proc)
        self.assertEqual(data.get("tool"), "check_orchestration_budget")
        self.assertTrue(data.get("passed"))
        self.assertEqual(data.get("error_count"), 0)
        self.assertEqual(data.get("warning_count"), 0)
        return data

    def _assert_exit_2_json(self, proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
        self.assertEqual(
            proc.returncode, 2, f"Expected exit 2:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        data = self._parse_json(proc)
        self.assertEqual(data.get("tool"), "check_orchestration_budget")
        self.assertFalse(data.get("passed"))
        self.assertTrue(isinstance(data.get("error"), str) and data["error"].strip())
        self.assertTrue(isinstance(data.get("message"), str) and data["message"].strip())
        self.assertTrue(isinstance(data.get("instruction"), str) and data["instruction"].strip())
        return data

    def test_orc01_write_scope_overlaps_globs_and_serialization_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Red 1: Concurrent overlap (`src/**` vs `src/auth/login.py`), even with distinct parallel_group.
            m1 = _base_valid_manifest()
            m1["workers"] = [
                _make_worker("w1", wave=0, write_scopes=["src/**"], parallel_group="group-a"),
                _make_worker("w2", wave=0, write_scopes=["src/auth/login.py"], parallel_group="group-b"),
            ]
            _write_json(repo / "orchestration.json", m1)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC01", "W2-Parity")

            # Red 2: Recursive glob overlap (`**/*.py` vs `tests/test_a.py`).
            m2 = _base_valid_manifest()
            m2["workers"] = [
                _make_worker("w1", wave=0, write_scopes=["**/*.py"]),
                _make_worker("w2", wave=0, write_scopes=["tests/test_a.py"]),
            ]
            _write_json(repo / "orchestration.json", m2)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC01", "W2-Parity")

            # Red 3: Concurrent worker sets repo_wide_git_ops: true alongside another worker.
            m3 = _base_valid_manifest()
            m3["workers"][0]["repo_wide_git_ops"] = True
            _write_json(repo / "orchestration.json", m3)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC01", "W2-Parity")

            # Green 1 (False-positive exemptions): Sibling prefixes (`src/auth/**` vs `src/auth_v2/**`),
            # mismatched depth (`src/*.py` vs `src/sub/a.py`), disjoint extensions (`**/*.py` vs `tests/*.md`),
            # disjoint single-segment prefixes (`src/a*.py` vs `src/b*.py`), and read-only worker.
            m_ok = _base_valid_manifest()
            m_ok["max_parallel_workers"] = 7
            m_ok["workers"] = [
                _make_worker("w-auth", wave=0, write_scopes=["src/auth/**"]),
                _make_worker("w-auth2", wave=0, write_scopes=["src/auth_v2/**"]),
                _make_worker("w-top-a", wave=0, write_scopes=["src/a*.py"]),
                _make_worker("w-top-b", wave=0, write_scopes=["src/b*.py"]),
                _make_worker("w-sub-py", wave=0, write_scopes=["src/sub/a.py"]),
                _make_worker("w-docs", wave=0, write_scopes=["tests/*.md"]),
                _make_worker("w-ro", wave=0, read_only=True, write_scopes=["src/**"]),
            ]
            _write_json(repo / "orchestration.json", m_ok)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # Red 4: Single-segment wildcard `?` overlap (`src/a?.py` vs `src/ab.py`).
            m4 = _base_valid_manifest()
            m4["workers"] = [
                _make_worker("w1", wave=0, write_scopes=["src/a?.py"]),
                _make_worker("w2", wave=0, write_scopes=["src/ab.py"]),
            ]
            _write_json(repo / "orchestration.json", m4)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC01", "W2-Parity")

            # Green 2: Overlapping writers serialized across distinct waves OR transitive depends_on.
            m_ser = _base_valid_manifest()
            m_ser["workers"] = [
                _make_worker("w1", wave=0, write_scopes=["src/**"]),
                _make_worker("w2", wave=0, write_scopes=["docs/**"], depends_on=["w1"]),
                _make_worker("w3", wave=0, write_scopes=["src/auth/login.py"], depends_on=["w2"]),
                _make_worker("w4", wave=1, write_scopes=["src/**"]),
            ]
            m_ser["workers"][3]["repo_wide_git_ops"] = True
            _write_json(repo / "orchestration.json", m_ser)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_orc02_budget_caps_manifest_and_ast_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Red 1 (Manifest): Non-positive, bool, or missing max_turns / max_tokens / timeout_seconds.
            manifest = _base_valid_manifest()
            manifest["workers"][0]["max_turns"] = True
            manifest["workers"][1]["timeout_seconds"] = -5
            manifest["workers"][2].pop("max_tokens")
            _write_json(repo / "orchestration.json", manifest)
            red_m = _run_cli("--repo", str(repo), "--json")
            matches_m = self._assert_red(red_m, "ORC02", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(matches_m), 3)

            # Float positive timeout_seconds is valid.
            good_float = _base_valid_manifest()
            good_float["workers"][0]["timeout_seconds"] = 0.5
            _write_json(repo / "orchestration.json", good_float)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # Red 2 (AST): Subagent dispatch missing timeout/cap or passing None/0/bool.
            _write_json(repo / "orchestration.json", _base_valid_manifest())
            _write(
                repo / "app/dispatch.py",
                (
                    "def run_bad(prompt: str) -> None:\n"
                    "    invoke_subagent('worker', prompt)\n"
                    "    spawn_worker('worker', prompt, max_turns=5)\n"
                    "    delegate_task('worker', prompt, timeout_seconds=30)\n"
                    "    dispatch_agent('worker', prompt, max_turns=0, timeout_seconds=30)\n"
                    "    launch_worker('worker', prompt, budget=None)\n"
                    "    run_subagent('worker', prompt, max_turns=True, timeout_seconds=10)\n"
                ),
            )
            red_ast = _run_cli("--repo", str(repo), "--json")
            matches_ast = self._assert_red(red_ast, "ORC02", "W3-MonolithLifecycle")
            self.assertEqual(len(matches_ast), 6)

            # Green: Explicit positive timeout + turn/token cap, non-None budget/config, wrapper forwarding.
            _write(
                repo / "app/dispatch.py",
                (
                    "def _forward_dispatch(role: str, prompt: str, **kwargs):\n"
                    "    return invoke_subagent(role, prompt, **kwargs)\n\n"
                    "def run_safe(prompt: str, cfg: dict) -> None:\n"
                    "    invoke_subagent('worker', prompt, max_turns=8, timeout_seconds=60)\n"
                    "    spawn_worker('worker', prompt, max_tokens=4000, timeout=45)\n"
                    "    delegate_task('worker', prompt, budget=cfg)\n"
                    "    dispatch_agent('worker', prompt, config=cfg)\n"
                    "    _forward_dispatch('worker', prompt, max_turns=4, timeout_seconds=30)\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_orc03_fanout_dag_cycles_peak_concurrency_and_recursion_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Red 1: Peak concurrency exceeds max_parallel_workers (3 concurrent in wave 0, cap 2).
            m_peak = _base_valid_manifest()
            m_peak["max_parallel_workers"] = 2
            _write_json(repo / "orchestration.json", m_peak)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC03", "W3-MonolithLifecycle")

            # Red 2: Cyclic depends_on.
            m_cyc = _base_valid_manifest()
            m_cyc["workers"] = [
                _make_worker("a", wave=0, write_scopes=["a/**"], depends_on=["b"]),
                _make_worker("b", wave=0, write_scopes=["b/**"], depends_on=["a"]),
            ]
            _write_json(repo / "orchestration.json", m_cyc)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC03", "W3-MonolithLifecycle")

            # Red 3: Dangling depends_on and depends_on pointing to strictly higher wave.
            m_bad_dep = _base_valid_manifest()
            m_bad_dep["workers"] = [
                _make_worker("a", wave=0, write_scopes=["a/**"], depends_on=["missing-id"]),
                _make_worker("b", wave=0, write_scopes=["b/**"], depends_on=["c"]),
                _make_worker("c", wave=1, write_scopes=["c/**"]),
            ]
            _write_json(repo / "orchestration.json", m_bad_dep)
            red_dep = _run_cli("--repo", str(repo), "--json")
            matches_dep = self._assert_red(red_dep, "ORC03", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(matches_dep), 2)

            # Red 4: Non-positive max_delegation_depth and bool max_parallel_workers (strict int check).
            m_depth = _base_valid_manifest()
            m_depth["max_delegation_depth"] = 0
            m_depth["max_parallel_workers"] = True
            _write_json(repo / "orchestration.json", m_depth)
            red_bool = _run_cli("--repo", str(repo), "--json")
            self.assertGreaterEqual(
                len(self._assert_red(red_bool, "ORC03", "W3-MonolithLifecycle")), 2
            )

            # Red 4b / Green 4b: dep_level concurrency grouping in same wave.
            m_lvl = _base_valid_manifest()
            m_lvl["max_parallel_workers"] = 2
            m_lvl["workers"] = [
                _make_worker("r1", wave=0, write_scopes=["r1/**"]),
                _make_worker("r2", wave=0, write_scopes=["r2/**"]),
                _make_worker("c1", wave=0, write_scopes=["c1/**"], depends_on=["r1"]),
                _make_worker("c2", wave=0, write_scopes=["c2/**"], depends_on=["r2"]),
            ]
            _write_json(repo / "orchestration.json", m_lvl)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))
            m_lvl["workers"].append(
                _make_worker("c3", wave=0, write_scopes=["c3/**"], depends_on=["r1"])
            )
            _write_json(repo / "orchestration.json", m_lvl)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC03", "W3-MonolithLifecycle")

            # Red 5 (AST): Unbounded fan-out loop + unguarded recursive subagent dispatch.
            _write_json(repo / "orchestration.json", _base_valid_manifest())
            _write(
                repo / "app/fanout.py",
                (
                    "def unbounded_fanout(tasks: list[str]) -> None:\n"
                    "    for task in tasks:\n"
                    "        invoke_subagent('worker', task, max_turns=4, timeout_seconds=30)\n\n"
                    "def unguarded_recurse(task: str) -> None:\n"
                    "    invoke_subagent('worker', task, max_turns=4, timeout_seconds=30)\n"
                    "    unguarded_recurse(task)\n"
                ),
            )
            red_ast = _run_cli("--repo", str(repo), "--json")
            matches_ast = self._assert_red(red_ast, "ORC03", "W3-MonolithLifecycle")
            self.assertEqual(len(matches_ast), 2)

            # Green: Bounded fan-out (slice / Semaphore) + depth-guarded recursion + sequential dispatch.
            _write(
                repo / "app/fanout.py",
                (
                    "import asyncio\n\n"
                    "def bounded_slice(tasks: list[str]) -> None:\n"
                    "    for task in tasks[:3]:\n"
                    "        invoke_subagent('worker', task, max_turns=4, timeout_seconds=30)\n\n"
                    "async def bounded_sem(tasks: list[str]) -> None:\n"
                    "    sem = asyncio.Semaphore(2)\n"
                    "    for task in tasks:\n"
                    "        async with sem:\n"
                    "            invoke_subagent('worker', task, max_turns=4, timeout_seconds=30)\n\n"
                    "def guarded_recurse(task: str, depth: int = 0, max_depth: int = 2) -> None:\n"
                    "    if depth >= max_depth:\n"
                    "        return\n"
                    "    invoke_subagent('worker', task, max_turns=4, timeout_seconds=30)\n"
                    "    guarded_recurse(task, depth + 1, max_depth)\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_orc04_raw_transcript_ingestion_manifest_and_ast_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Red 1 (Manifest): raw_transcript return_mode and poll_full_transcript: true.
            manifest = _base_valid_manifest()
            manifest["workers"][0]["return_mode"] = "raw_transcript"
            manifest["workers"][1]["poll_full_transcript"] = True
            _write_json(repo / "orchestration.json", manifest)
            red_m = _run_cli("--repo", str(repo), "--json")
            matches_m = self._assert_red(red_m, "ORC04", "W5-AgentHarness")
            self.assertGreaterEqual(len(matches_m), 2)

            # Red 2 (AST): Orchestrator appends raw stdout/transcript directly to messages/prompt.
            _write_json(repo / "orchestration.json", _base_valid_manifest())
            _write(
                repo / "app/orchestrator.py",
                (
                    "def run_orchestrator(messages: list[str], raw_output: str, stdout: str) -> str:\n"
                    "    messages.append(raw_output)\n"
                    "    prompt = 'context:'\n"
                    "    prompt += stdout\n"
                    "    return prompt\n"
                ),
            )
            red_ast = _run_cli("--repo", str(repo), "--json")
            matches_ast = self._assert_red(red_ast, "ORC04", "W5-AgentHarness")
            self.assertEqual(len(matches_ast), 2)

            # Green + Exemption: Compacted summary / truncated slice into messages; raw stdout to logger.
            _write(
                repo / "app/orchestrator.py",
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n\n"
                    "def run_orchestrator(messages: list[str], raw_output: str, stdout: str) -> str:\n"
                    "    logger.info('worker stdout=%s', stdout)\n"
                    "    messages.append(summarize_handoff(raw_output))\n"
                    "    prompt = 'context:'\n"
                    "    prompt += stdout[:256]\n"
                    "    return prompt\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_orc05_handoff_contract_and_summary_cap_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Red: Missing both handoff_schema and handoff_artifact; empty required; bool/zero summary cap.
            manifest = _base_valid_manifest()
            manifest["workers"][0].pop("handoff_schema")
            manifest["workers"][1]["handoff_schema"] = {"required": [], "max_summary_chars": 1000}
            manifest["workers"][2]["handoff_schema"] = {"required": ["ok"], "max_summary_chars": True}
            _write_json(repo / "orchestration.json", manifest)
            red = _run_cli("--repo", str(repo), "--json")
            matches = self._assert_red(red, "ORC05", "W1-Contract")
            self.assertGreaterEqual(len(matches), 3)

            # Green: Either handoff_schema (with required + max_summary_chars) OR
            # handoff_artifact + max_summary_tokens satisfies ORC05.
            manifest["workers"][0]["handoff_artifact"] = "reports/auth_v1.json"
            manifest["workers"][0]["max_summary_tokens"] = 400
            manifest["workers"][1]["handoff_schema"] = {"required": ["summary"], "max_summary_chars": 1500}
            manifest["workers"][2]["handoff_schema"] = {"required": ["ok"], "max_summary_chars": 800}
            _write_json(repo / "orchestration.json", manifest)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_orc06_inline_bulk_ingestion_strict_and_worker_exemption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "orchestration.json", _base_valid_manifest())

            # Red: Orchestrator module AND @orchestrator-decorated function in neutral filename
            # walk repo and read files directly into prompt/context.
            _write(
                repo / "app/orchestrator.py",
                (
                    "from pathlib import Path\n\n"
                    "def plan_wave(repo_root: Path) -> str:\n"
                    "    context = ''\n"
                    "    for file_path in repo_root.rglob('*.py'):\n"
                    "        context += file_path.read_text(encoding='utf-8')\n"
                    "    return context\n"
                ),
            )
            _write(
                repo / "app/runner.py",
                (
                    "import glob\n\n"
                    "@orchestrator\n"
                    "def build_prompt() -> str:\n"
                    "    prompt = ''\n"
                    "    for fname in glob.glob('src/*.py'):\n"
                    "        with open(fname, encoding='utf-8') as fh:\n"
                    "            prompt += fh.read()\n"
                    "    return prompt\n"
                ),
            )
            # Exemption: Non-orchestrator worker/scanner module doing bulk file reads must NOT fire.
            _write(
                repo / "app/scanner.py",
                (
                    "import os\n"
                    "from pathlib import Path\n\n"
                    "def index_files(root: Path) -> list[str]:\n"
                    "    corpus: list[str] = []\n"
                    "    for dirpath, _, filenames in os.walk(root):\n"
                    "        for name in filenames:\n"
                    "            corpus.append((Path(dirpath) / name).read_text(encoding='utf-8'))\n"
                    "    return corpus\n"
                ),
            )

            # Default mode: WARNING -> exit 0.
            warn_res = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(warn_res.returncode, 0, warn_res.stdout + warn_res.stderr)
            wdata = self._parse_json(warn_res)
            self.assertTrue(wdata["passed"])
            self.assertEqual(wdata["error_count"], 0)
            self.assertEqual(wdata["warning_count"], 2)
            for item in wdata["findings"]:
                self.assertEqual(item["code"], "ORC06")
                self.assertEqual(item["wall"], "W5-AgentHarness")
                self.assertEqual(item["severity"], "WARNING")
                self.assertNotIn("scanner.py", item["path"])

            # --strict promotes ORC06 to ERROR -> exit 1.
            self._assert_red(
                _run_cli("--repo", str(repo), "--strict", "--json"),
                "ORC06",
                "W5-AgentHarness",
            )

            # Green: Orchestrator delegates scanning to a bounded worker instead of inline bulk read.
            _write(
                repo / "app/orchestrator.py",
                (
                    "def plan_wave(target: str) -> object:\n"
                    "    return invoke_subagent('scanner', target, max_turns=4, timeout_seconds=30)\n"
                ),
            )
            (repo / "app/runner.py").unlink()
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_manifest_absent_runs_ast_rules_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write(repo / "app/clean.py", "def f() -> int:\n    return 1\n")
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            _write(repo / "app/bad.py", "def bad():\n    invoke_subagent('w', 'p')\n")
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC02", "W3-MonolithLifecycle")

    def test_diff_only_tracked_untracked_spans_manifest_wide_and_git_edges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            _init_git_repo(repo)
            _write_json(repo / "orchestration.json", _base_valid_manifest())
            _write(
                repo / "app/mixed.py",
                (
                    "def untouched_bad() -> None:\n"
                    "    invoke_subagent('worker', 'unbounded')\n\n"
                    "def edited_fn(x: int) -> int:\n"
                    "    return x + 1\n"
                ),
            )
            _run_git(repo, "add", "-A")
            _run_git(repo, "commit", "-m", "chore: baseline")

            # 1. Clean edit to edited_fn -> untouched ORC02 ignored -> exit 0.
            mixed = repo / "app/mixed.py"
            orig = mixed.read_text(encoding="utf-8")
            _write(mixed, orig.replace("return x + 1", "return x + 2"))
            clean_diff = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            cdata = self._assert_green(clean_diff)
            self.assertTrue(cdata["diff_only"])

            # 2. Introduce ORC02 in edited_fn -> span overlap catches ONLY edited_fn.
            _write(mixed, orig.replace("return x + 1", "return invoke_subagent('w', 'p')"))
            span_diff = _run_cli("--repo", str(repo), "--diff-only", "--json")
            matches = self._assert_red(span_diff, "ORC02", "W3-MonolithLifecycle")
            self.assertEqual(len(matches), 1)
            self.assertTrue(matches[0]["path"].endswith(":5"))
            _write(mixed, orig)

            # 3. Untracked file caught under --diff-only.
            _write(repo / "app/new_bad.py", "def f():\n    spawn_worker('w', 'p')\n")
            self._assert_red(
                _run_cli("--repo", str(repo), "--diff-only", "--json"),
                "ORC02",
                "W3-MonolithLifecycle",
            )
            (repo / "app/new_bad.py").unlink()

            # 4. Manifest rules (ORC01) stay manifest-wide under --diff-only even when untouched.
            bad_m = _base_valid_manifest()
            bad_m["workers"][1]["write_scopes"] = ["src/auth/login.py"]
            _write_json(repo / "orchestration.json", bad_m)
            _run_git(repo, "add", "orchestration.json")
            _run_git(repo, "commit", "-m", "chore: commit overlapping manifest")
            self._assert_red(
                _run_cli("--repo", str(repo), "--diff-only", "--json"),
                "ORC01",
                "W2-Parity",
            )
            _write_json(repo / "orchestration.json", _base_valid_manifest())
            _run_git(repo, "add", "orchestration.json")
            _run_git(repo, "commit", "-m", "chore: restore manifest")

            # 5. Pure git mv rename audited under --diff-only.
            _write(repo / "legacy_orch/moved.py", "def f():\n    invoke_subagent('w', 'p')\n")
            _run_git(repo, "add", "legacy_orch/moved.py")
            _run_git(repo, "commit", "-m", "chore: add legacy file")
            _run_git(repo, "mv", "legacy_orch/moved.py", "app/moved.py")
            self._assert_red(
                _run_cli("--repo", str(repo), "--diff-only", "--json"),
                "ORC02",
                "W3-MonolithLifecycle",
            )
            _run_git(repo, "reset", "--hard", "HEAD")

            # 6. Spaced and non-ASCII filenames caught under --diff-only (core.quotepath=false).
            _write(repo / "app/über planner.py", "X = 1\n")
            _run_git(repo, "add", "app/über planner.py")
            _run_git(repo, "commit", "-m", "chore: unicode file")
            _write(repo / "app/über planner.py", "def f():\n    invoke_subagent('w', 'p')\n")
            uni_res = _run_cli("--repo", str(repo), "--diff-only", "--json")
            uni_matches = self._assert_red(uni_res, "ORC02", "W3-MonolithLifecycle")
            self.assertIn("über planner.py", uni_matches[0]["path"])
            _run_git(repo, "checkout", "--", "app/über planner.py")

            # 7. SKIP_DIRS (`.venv/`) filtered in both full scan and --diff-only.
            _write(repo / ".venv/lib_bad.py", "def f():\n    invoke_subagent('w', 'p')\n")
            diff_venv = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self._assert_green(diff_venv)
            self.assertNotIn(".venv/lib_bad.py", self._parse_json(diff_venv)["checked_files"])
            full_venv = _run_cli("--repo", str(repo), "--json")
            self.assertNotIn(".venv/lib_bad.py", self._parse_json(full_venv)["checked_files"])

            # 8. Invalid non-HEAD --base-ref fails closed exit 2.
            self._assert_exit_2_json(
                _run_cli("--repo", str(repo), "--diff-only", "--base-ref", "missing_ref", "--json")
            )

    def test_diff_only_zero_commit_and_changed_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 0-commit git repo fallback.
            zero = root / "zero"
            zero.mkdir()
            _init_git_repo(zero)
            _write_json(zero / "orchestration.json", _base_valid_manifest())
            _write(zero / "app/staged.py", "def a():\n    invoke_subagent('w', 'p')\n")
            _run_git(zero, "add", "-A")
            _write(zero / "app/untracked.py", "def b():\n    spawn_worker('w', 'p')\n")
            res = _run_cli("--repo", str(zero), "--diff-only", "--json")
            matches = self._assert_red(res, "ORC02", "W3-MonolithLifecycle")
            self.assertEqual(len(matches), 2)

            # --changed-files valid CSV + fail-closed cases outside git.
            _write(root / "outside.py", "X = 1\n")
            non_git = root / "non_git"
            non_git.mkdir()
            _write_json(non_git / "orchestration.json", _base_valid_manifest())
            _write(non_git / "app/bad.py", "def f():\n    invoke_subagent('w', 'p')\n")
            _write(non_git / "app/clean.py", "X = 1\n")
            (non_git / "app/adir").mkdir(parents=True)

            self._assert_green(
                _run_cli(
                    "--repo", str(non_git), "--diff-only", "--changed-files", "app/clean.py", "--strict", "--json"
                )
            )
            for bad_csv in ("", "   ", ",,,", "app/missing.py", "app/adir", "../outside.py"):
                self._assert_exit_2_json(
                    _run_cli("--repo", str(non_git), "--changed-files", bad_csv, "--json")
                )

    def test_fail_closed_and_robustness_regressions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            _write(repo / "app/clean.py", "VALUE = 1\n")

            # 1. Non-git directory with --diff-only -> exit 2 JSON.
            self._assert_exit_2_json(_run_cli("--repo", str(repo), "--diff-only", "--json"))

            # 2. JSON-aware argparse exit 2 on invalid flags.
            self._assert_exit_2_json(_run_cli("--invalid-flag", "--json"))
            text_err = _run_cli("--invalid-flag")
            self.assertEqual(text_err.returncode, 2)
            self.assertIn("ERROR", text_err.stderr)

            # 3. Explicit missing --manifest -> exit 2 JSON.
            self._assert_exit_2_json(
                _run_cli("--repo", str(repo), "--manifest", "nope.json", "--json")
            )

            # 4. Non-UTF-8 source & non-UTF-8 manifest -> exit 2 JSON, no traceback.
            bad_mf = root / "bad_utf8.json"
            bad_mf.write_bytes(b"\xff\xfe\x00{}")
            self._assert_exit_2_json(
                _run_cli("--repo", str(repo), "--manifest", str(bad_mf), "--json")
            )
            bad_py_repo = root / "bad_py"
            bad_py_repo.mkdir()
            (bad_py_repo / "bad.py").write_bytes(b"\xff\xfe\x00x = 1\n")
            self._assert_exit_2_json(_run_cli("--repo", str(bad_py_repo), "--json"))

            # 5. Non-finite JSON (NaN/Infinity) & structural container corruption -> exit 2.
            for raw_json in (
                '{"max_parallel_workers": 2, "max_delegation_depth": 2, "workers": [], "x": NaN}',
                '{"max_parallel_workers": 2, "max_delegation_depth": 2, "workers": [], "x": Infinity}',
                '["not-an-object"]',
                '{"max_parallel_workers": 2, "max_delegation_depth": 2, "workers": "bad"}',
                '{"max_parallel_workers": 2, "max_delegation_depth": 2, "workers": ["not-a-dict"]}',
                '{"max_parallel_workers": 2, "max_delegation_depth": 2, "workers": [], "exempt_paths": 123}',
            ):
                mf = root / "corrupt.json"
                _write(mf, raw_json)
                self._assert_exit_2_json(
                    _run_cli("--repo", str(repo), "--manifest", str(mf), "--json")
                )

            # 6. Python SyntaxError -> exit 2.
            syn_repo = root / "syn"
            syn_repo.mkdir()
            _write(syn_repo / "broken.py", "def broken(:\n    pass\n")
            self._assert_exit_2_json(_run_cli("--repo", str(syn_repo), "--json"))

            # 7. Symlink escaping --repo -> exact exit 0, absent from checked_files.
            outside_py = root / "outside_bad.py"
            _write(outside_py, "def f():\n    invoke_subagent('w', 'p')\n")
            sym_repo = root / "sym_repo"
            sym_repo.mkdir()
            _write_json(sym_repo / "orchestration.json", _base_valid_manifest())
            _write(sym_repo / "local.py", "X = 1\n")
            (sym_repo / "escape_link.py").symlink_to(outside_py)
            sym_res = _run_cli("--repo", str(sym_repo), "--strict", "--json")
            sym_data = self._assert_green(sym_res)
            self.assertNotIn("escape_link.py", sym_data.get("checked_files", []))

            # 8. Deeply nested AST expression (1500+ ops) -> no RecursionError crash.
            deep_repo = root / "deep"
            deep_repo.mkdir()
            expr = " + ".join(["x"] * 1500)
            _write(deep_repo / "deep.py", f"def calc(x):\n    return {expr}\n")
            deep_res = _run_cli("--repo", str(deep_repo), "--json")
            self.assertNotIn("Traceback", deep_res.stdout + deep_res.stderr)
            self.assertEqual(deep_res.returncode, 0, deep_res.stdout + deep_res.stderr)
            self._parse_json(deep_res)

            # 9. Non-JSON text output works cleanly for PASS and FAIL.
            txt_repo = root / "txt_out"
            txt_repo.mkdir()
            _write_json(txt_repo / "orchestration.json", _base_valid_manifest())
            pass_txt = _run_cli("--repo", str(txt_repo), "--strict")
            self.assertEqual(pass_txt.returncode, 0, pass_txt.stdout + pass_txt.stderr)
            _write(txt_repo / "app/bad.py", "def f():\n    invoke_subagent('w', 'p')\n")
            fail_txt = _run_cli("--repo", str(txt_repo))
            self.assertEqual(fail_txt.returncode, 1)
            self.assertIn("ORC02", fail_txt.stdout)

    def test_gate2_p0_deep_unary_minus_recursion_and_inf_orc02(self) -> None:
        """Gate 2 P0: 1005-deep unary minus avoids RecursionError and emits ORC02; math.inf rejected."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "orchestration.json", _base_valid_manifest())

            # Red 1 (P0): 1005 unary minuses evaluate to -1 -> ORC02 exit 1 JSON, zero traceback.
            deep_neg = "-" * 1005 + "1"
            _write(
                repo / "app/deep_unary.py",
                (
                    "import math\n\n"
                    "def bad_budgets() -> None:\n"
                    f"    spawn_worker(task='a', timeout_seconds={deep_neg}, max_turns=5)\n"
                    "    spawn_worker(task='b', timeout_seconds=math.inf, max_turns=5)\n"
                    "    spawn_worker(task='c', timeout_seconds=float('inf'), max_turns=5)\n"
                ),
            )
            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(len(self._assert_red(red, "ORC02", "W3-MonolithLifecycle")), 3)

            # Green: Positive finite budgets pass.
            _write(
                repo / "app/deep_unary.py",
                "def ok() -> None:\n    spawn_worker(task='a', timeout_seconds=30, max_turns=5)\n",
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_gate2_orc01_char_classes_dotdot_and_inline_globstar(self) -> None:
        """Gate 2: ORC01 handles POSIX char classes, .. normalization, and inline **."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Red overlaps.
            for scope_a, scope_b in (
                ("src/[ab].py", "src/a.py"),
                ("src/[a-z]*.py", "src/auth.py"),
                ("src/a/../b/c.py", "src/b/c.py"),
                ("src/**.py", "src/sub/a.py"),
            ):
                m = _base_valid_manifest()
                m["workers"] = [
                    _make_worker("w1", wave=0, write_scopes=[scope_a]),
                    _make_worker("w2", wave=0, write_scopes=[scope_b]),
                ]
                _write_json(repo / "orchestration.json", m)
                self._assert_red(_run_cli("--repo", str(repo), "--json"), "ORC01", "W2-Parity")

            # Green disjoint character classes.
            m_ok = _base_valid_manifest()
            m_ok["workers"] = [
                _make_worker("w1", wave=0, write_scopes=["src/[ab].py"]),
                _make_worker("w2", wave=0, write_scopes=["src/[cd].py"]),
            ]
            _write_json(repo / "orchestration.json", m_ok)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_gate2_orc02_orc03_wrapper_collision_pool_submit_slices_and_kwonly(self) -> None:
        """Gate 2: Fixes wrapper leaf collision; catches pool.submit, max_workers=None, [:None], etc."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "orchestration.json", _base_valid_manifest())

            # Green 1: Method named `run` forwarding to spawn_worker must NOT flag `subprocess.run`.
            _write(
                repo / "app/runner.py",
                (
                    "import subprocess\n\n"
                    "class AgentRunner:\n"
                    "    def run(self, task: str, **kwargs):\n"
                    "        return spawn_worker(task, **kwargs)\n\n"
                    "def check_files(files: list[str]) -> None:\n"
                    "    for fname in files:\n"
                    "        subprocess.run(['git', 'status', fname], check=True)\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # Red 1: Bare ThreadPoolExecutor() + pool.submit(spawn_worker, task=t) -> ORC02 + ORC03.
            _write(
                repo / "app/runner.py",
                (
                    "from concurrent.futures import ThreadPoolExecutor\n\n"
                    "def bad_pool(tasks: list[str]) -> None:\n"
                    "    with ThreadPoolExecutor() as pool:\n"
                    "        for task in tasks:\n"
                    "            pool.submit(spawn_worker, task=task)\n"
                ),
            )
            res_pool = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(res_pool.returncode, 1)
            pool_codes = {f["code"] for f in self._parse_json(res_pool)["findings"]}
            self.assertIn("ORC02", pool_codes)
            self.assertIn("ORC03", pool_codes)

            # Red 2: max_workers=None, tasks[:None], unlimited_tasks -> ORC03; kw-only None default -> ORC02.
            _write(
                repo / "app/runner.py",
                (
                    "from concurrent.futures import ThreadPoolExecutor\n\n"
                    "def bad_fanout(tasks: list[str], unlimited_tasks: list[str], budget: dict) -> None:\n"
                    "    with ThreadPoolExecutor(max_workers=None) as pool:\n"
                    "        for t in tasks:\n"
                    "            pool.submit(spawn_worker, task=t, budget=budget)\n"
                    "    for t in tasks[:None]:\n"
                    "        spawn_worker(task=t, budget=budget)\n"
                    "    for t in unlimited_tasks:\n"
                    "        spawn_worker(task=t, budget=budget)\n\n"
                    "def run_child(*, task: str, timeout_seconds=None, max_turns=None):\n"
                    "    return spawn_worker(task=task, timeout_seconds=timeout_seconds, max_turns=max_turns)\n\n"
                    "def call_unbounded() -> None:\n"
                    "    run_child(task='x')\n"
                ),
            )
            res_ev = _run_cli("--repo", str(repo), "--json")
            ev_findings = self._parse_json(res_ev)["findings"]
            self.assertEqual(res_ev.returncode, 1)
            self.assertGreaterEqual(
                len([f for f in ev_findings if f["code"] == "ORC03"]), 3
            )
            self.assertGreaterEqual(
                len([f for f in ev_findings if f["code"] == "ORC02"]), 1
            )

            # Green 2: Bounded ThreadPoolExecutor(max_workers=2) + bounded pool.submit + bounded kw-only call.
            _write(
                repo / "app/runner.py",
                (
                    "from concurrent.futures import ThreadPoolExecutor\n\n"
                    "def run_child(*, task: str, timeout_seconds=None, max_turns=None):\n"
                    "    return spawn_worker(task=task, timeout_seconds=timeout_seconds, max_turns=max_turns)\n\n"
                    "def safe_fanout(tasks: list[str]) -> None:\n"
                    "    with ThreadPoolExecutor(max_workers=2) as pool:\n"
                    "        for t in tasks:\n"
                    "            pool.submit(spawn_worker, task=t, max_turns=4, timeout_seconds=30)\n"
                    "    run_child(task='x', timeout_seconds=30, max_turns=4)\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_gate2_orc04_compact_pointers_exemption_tuple_unpack_and_slice_none(self) -> None:
        """Gate 2: Compact pointers/len(stdout) pass ORC04; tuple unpack & [:None] fail ORC04."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "orchestration.json", _base_valid_manifest())

            # Green: Compact pointers, summaries, and scalar length metadata must NOT false-positive.
            _write(
                repo / "app/orchestrator.py",
                (
                    "def record_handoff(messages: list, handoff: dict, result) -> None:\n"
                    "    messages.append({'artifact': handoff['transcript_path']})\n"
                    "    messages.append(f'See trace: {result.transcript_path}')\n"
                    "    messages.append(result.stdout_summary)\n"
                    "    messages.append({'stdout_bytes': len(result.stdout)})\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # Red: Tuple unpacking and transcript[:None] slice bypasses caught as ORC04.
            _write(
                repo / "app/orchestrator.py",
                (
                    "def leaky_handoff(messages: list, result, transcript: str) -> None:\n"
                    "    out, err = result.stdout, result.stderr\n"
                    "    messages.append(out)\n"
                    "    messages.append(transcript[:None])\n"
                ),
            )
            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(len(self._assert_red(red, "ORC04", "W5-AgentHarness")), 2)

    def test_gate2_orc05_parent_symlink_orc06_two_step_manifest_precedence_and_bom(self) -> None:
        """Gate 2: Parent-symlink ORC05, two-step ORC06, --manifest precedence, UTF-8 BOM."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. ORC05 Red: Non-existent handoff_artifact through escaping parent directory symlink.
            outside_art = root / "outside_artifacts"
            outside_art.mkdir()
            sym_repo = root / "orc05_sym"
            sym_repo.mkdir()
            (sym_repo / "artifacts").symlink_to(outside_art)
            m_art = _base_valid_manifest()
            m_art["workers"][0].pop("handoff_schema")
            m_art["workers"][0]["handoff_artifact"] = "artifacts/future_out.json"
            m_art["workers"][0]["max_summary_chars"] = 500
            _write_json(sym_repo / "orchestration.json", m_art)
            self._assert_red(_run_cli("--repo", str(sym_repo), "--json"), "ORC05", "W1-Contract")

            # 2. Relative --manifest checks --repo before CWD (and ignores CWD dir of same name).
            cwd_dir = root / "cwd_dir"
            repo_dir = root / "repo_dir"
            cwd_dir.mkdir()
            repo_dir.mkdir()
            _write_json(cwd_dir / "orchestration.json", _base_valid_manifest())
            bad_repo_mf = _base_valid_manifest()
            bad_repo_mf["workers"][1]["write_scopes"] = ["src/auth/login.py"]
            _write_json(repo_dir / "orchestration.json", bad_repo_mf)
            res_prec = _run_cli(
                "--repo", str(repo_dir), "--manifest", "orchestration.json", "--strict", "--json",
                cwd=cwd_dir,
            )
            self._assert_red(res_prec, "ORC01", "W2-Parity")

            cwd_with_dir = root / "cwd_with_dir"
            (cwd_with_dir / "orchestration.json").mkdir(parents=True)
            good_repo = root / "good_repo"
            good_repo.mkdir()
            _write_json(good_repo / "orchestration.json", _base_valid_manifest())
            self._assert_green(
                _run_cli(
                    "--repo", str(good_repo), "--manifest", "orchestration.json", "--strict", "--json",
                    cwd=cwd_with_dir,
                )
            )

            # 3. ORC06 Red: Two-step chunks.append(p.read_text()) -> prompt = "\n".join(chunks).
            orc6_repo = root / "orc06_two_step"
            orc6_repo.mkdir()
            _write_json(orc6_repo / "orchestration.json", _base_valid_manifest())
            _write(
                orc6_repo / "app/orchestrator.py",
                (
                    "from pathlib import Path\n\n"
                    "def gather_prompt() -> str:\n"
                    "    chunks: list[str] = []\n"
                    "    for p in Path('.').glob('**/*.py'):\n"
                    "        chunks.append(p.read_text(encoding='utf-8'))\n"
                    "    prompt = '\\n'.join(chunks)\n"
                    "    return prompt\n"
                ),
            )
            self._assert_red(
                _run_cli("--repo", str(orc6_repo), "--strict", "--json"),
                "ORC06",
                "W5-AgentHarness",
            )

            # 4. PEP-263 UTF-8 BOM Python file parses cleanly.
            bom_repo = root / "bom_repo"
            bom_repo.mkdir()
            _write_json(bom_repo / "orchestration.json", _base_valid_manifest())
            (bom_repo / "bom_mod.py").write_bytes(b"\xef\xbb\xbfdef ok() -> int:\n    return 1\n")
            self._assert_green(_run_cli("--repo", str(bom_repo), "--strict", "--json"))


if __name__ == "__main__":
    unittest.main()
