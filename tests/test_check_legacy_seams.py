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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_legacy_seams.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import hashlib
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
    / "legacy-characterization-and-seam-discovery"
    / "scripts"
    / "check_legacy_seams.py"
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_legacy_seams.py via python3 -B subprocess."""
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    parsed: dict[str, Any] | None = None
    if "--json" in args and proc.stdout.strip():
        parsed = json.loads(proc.stdout)
    return proc.returncode, parsed, proc.stdout, proc.stderr


def _write_text(path: Path, content: str) -> Path:
    """Writes dedented UTF-8 text to a file, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
    return path


def _write_json(path: Path, payload: object) -> Path:
    """Writes formatted JSON to a file, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def _sha256_file(path: Path) -> str:
    """Returns lowercase hex SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(repo: Path, *args: str) -> None:
    """Runs git inside a self-contained temporary repository."""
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
    """Initializes a temporary git repository with deterministic identity."""
    _git(repo, "init")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "Test Contributor")


class _LegacyAssertionMixin(unittest.TestCase):
    """Shared JSON contract assertions for check_legacy_seams.py."""

    def _assert_finding_schema(self, finding: dict[str, Any]) -> None:
        for key in ("severity", "code", "wall", "path", "message", "instruction"):
            self.assertIn(key, finding)
            self.assertIsInstance(finding[key], str)
            self.assertTrue(finding[key].strip(), f"Empty {key} in {finding}")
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
        self.assertEqual(report["tool"], "check_legacy_seams")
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

    def _assert_green(
        self,
        rc: int,
        report: dict[str, Any] | None,
    ) -> None:
        self.assertEqual(rc, 0)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_legacy_seams")
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["warning_count"], 0)


class TestLegacyRulesRedToGreen(_LegacyAssertionMixin):
    """Red->Green mutation proofs and exemptions for LEG01 through LEG06."""

    def test_leg01_manifest_paths_escaping_and_monolith_diff_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as outer_tmp:
            outer = Path(outer_tmp)
            _write_text(outer / "outside_mod.py", "def f():\n    return 1\n")
            _write_text(
                outer / "outside_test.py", "def test_ext():\n    assert 1 == 1\n"
            )
            repo = outer / "repo"
            _write_text(repo / "legacy" / "billing.py", "def calc(x):\n    return x + 1\n")
            _write_text(
                repo / "tests" / "test_billing_char.py",
                "def test_calc():\n    assert 2 + 1 == 3\n",
            )

            # Red 1: missing legacy_modules[].path and escaping legacy_modules[].path.
            manifest = _write_json(
                repo / "legacy_manifest.json",
                {
                    "monolith_line_threshold": 300,
                    "max_rewrite_ratio": 0.4,
                    "legacy_modules": [
                        {
                            "path": "legacy/does_not_exist.py",
                            "characterization_tests": ["tests/test_billing_char.py"],
                            "seams": [],
                            "documented_side_effects": [],
                        },
                        {
                            "path": "../outside_mod.py",
                            "characterization_tests": ["tests/test_billing_char.py"],
                            "seams": [],
                            "documented_side_effects": [],
                        },
                        {
                            "path": "legacy/billing.py",
                            "characterization_tests": [],
                            "seams": [],
                            "documented_side_effects": [],
                        },
                        {
                            "path": "legacy/billing.py",
                            "characterization_tests": [
                                "tests/missing_char.py",
                                "../outside_test.py",
                            ],
                            "seams": [],
                            "documented_side_effects": [],
                        },
                    ],
                },
            )
            rc, report, _, _ = _run_cli(
                ["--repo", str(repo), "--manifest", str(manifest), "--json"]
            )
            hits = self._assert_red(rc, report, "LEG01", "W5-AgentHarness")
            self.assertGreaterEqual(len(hits), 4)

            # Also verify symlink escaping --repo in legacy_modules[].path triggers LEG01 (no crash).
            os.symlink(outer / "outside_mod.py", repo / "legacy" / "sym_escape.py")
            sym_manifest = _write_json(
                repo / "sym_manifest.json",
                {
                    "legacy_modules": [
                        {
                            "path": "legacy/sym_escape.py",
                            "characterization_tests": ["tests/test_billing_char.py"],
                            "seams": [],
                            "documented_side_effects": [],
                        }
                    ]
                },
            )
            rc_se, rep_se, out_se, err_se = _run_cli(
                ["--repo", str(repo), "--manifest", str(sym_manifest), "--json"]
            )
            self.assertNotIn("Traceback", out_se + err_se)
            self._assert_red(rc_se, rep_se, "LEG01", "W5-AgentHarness")
            (repo / "legacy" / "sym_escape.py").unlink()
            sym_manifest.unlink()

            # Red 2: Under --diff-only, modifying an unmanifested >300 LOC monolith without
            # any characterization test triggers LEG01.
            _init_git_repo(repo)
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "monolith_line_threshold": 300,
                    "max_rewrite_ratio": 0.4,
                    "legacy_modules": [
                        {
                            "path": "legacy/billing.py",
                            "characterization_tests": ["tests/test_billing_char.py"],
                            "seams": [],
                            "documented_side_effects": [],
                        }
                    ],
                },
            )
            monolith_lines = "\n".join(
                f"def step_{i}(v):\n    return v + {i}" for i in range(160)
            )
            _write_text(repo / "legacy" / "big_engine.py", monolith_lines + "\n")
            _write_text(repo / "legacy" / "small_util.py", "def helper(x):\n    return x\n")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Modify both the >300 LOC monolith and a small <=300 LOC file.
            _write_text(
                repo / "legacy" / "big_engine.py",
                monolith_lines + "\ndef step_extra(v):\n    return v + 999\n",
            )
            _write_text(
                repo / "legacy" / "small_util.py",
                "def helper(x):\n    return x * 2\n",
            )
            rc_m, rep_m, _, _ = _run_cli(
                ["--repo", str(repo), "--diff-only", "--json"]
            )
            m_hits = self._assert_red(rc_m, rep_m, "LEG01", "W5-AgentHarness")
            self.assertTrue(any("big_engine.py" in h["path"] for h in m_hits))
            self.assertFalse(any("small_util.py" in h["path"] for h in m_hits))

            # Green: bind characterization test for big_engine.py in manifest.
            _write_text(
                repo / "tests" / "test_big_engine_char.py",
                "def test_big_engine_baseline():\n    assert 1 + 2 == 3\n",
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "monolith_line_threshold": 300,
                    "max_rewrite_ratio": 0.4,
                    "legacy_modules": [
                        {
                            "path": "legacy/billing.py",
                            "characterization_tests": ["tests/test_billing_char.py"],
                            "seams": [{"name": "calc", "enabling_point": "calc(x)"}],
                            "documented_side_effects": [],
                        },
                        {
                            "path": "legacy/big_engine.py",
                            "characterization_tests": ["tests/test_big_engine_char.py"],
                            "seams": [{"name": "step", "enabling_point": "step_0(v)"}],
                            "documented_side_effects": [],
                        },
                    ],
                },
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                ["--repo", str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_leg02_hardwired_deps_unrelated_param_fails_and_seam_param_passes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: hardwired external calls in public functions; unrelated timeout=None MUST NOT exempt!
            _write_text(
                repo / "legacy" / "orders.py",
                """
                import os
                import sqlite3
                import subprocess
                import urllib.request
                import requests

                def load_config(timeout=None):
                    return os.getenv("ORDER_API_URL")

                def fetch_remote(order_id, timeout=None, retries=3):
                    return requests.get(f"https://api.example.com/orders/{order_id}", timeout=timeout)

                def read_db(order_id, limit=10):
                    conn = sqlite3.connect("orders.db")
                    return conn.execute("SELECT id FROM orders").fetchall()

                def run_export(path, verbose=False):
                    return subprocess.run(["exporter", path], check=False)

                def fetch_url(url, timeout=5):
                    return urllib.request.urlopen(url, timeout=timeout)

                def read_secret_env(flag=False):
                    return os.environ["API_REGION"]
                """,
            )
            # Runs cleanly even without legacy_manifest.json (AST-only mode).
            rc, report, _, _ = _run_cli(["--repo", str(repo), "--json"])
            hits = self._assert_red(rc, report, "LEG02", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 6)

            # Green: seam-named enabling-point params, self.<attr> DI, private helper,
            # inline `# leg: seam-extracted -- <reason>`, and test file exemption.
            _write_text(
                repo / "legacy" / "orders.py",
                """
                import os
                import sqlite3
                import subprocess
                import requests

                def load_config(env=None):
                    source = env if env is not None else os.environ
                    return source.get("ORDER_API_URL")

                def fetch_remote(order_id, http_client=None):
                    if http_client is not None:
                        return http_client.get(f"https://api.example.com/orders/{order_id}")
                    return requests.get(f"https://api.example.com/orders/{order_id}")

                def read_db(order_id, db_conn=None):
                    conn = db_conn or sqlite3.connect("orders.db")
                    return conn.execute("SELECT id FROM orders").fetchall()

                def run_export(path, runner=None):
                    exec_fn = runner or subprocess.run
                    return exec_fn(["exporter", path], check=False)

                class OrderService:
                    def __init__(self, gateway):
                        self.gateway = gateway

                    def submit(self, payload):
                        return self.gateway.post(payload)

                def _internal_bootstrap():
                    return os.getenv("INTERNAL_MODE")

                def transitional_bridge():  # leg: seam-extracted -- wrapped via caller adapter
                    return os.getenv("LEGACY_FLAG")
                """,
            )
            _write_text(
                repo / "tests" / "test_orders.py",
                """
                import os

                def test_read_env_in_test():
                    val = os.getenv("PATH", "")
                    assert isinstance(val, str)
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_leg03_golden_master_hashes_sha256_prefix_and_drift_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as outer_tmp:
            outer = Path(outer_tmp)
            _write_json(
                outer / "outside_golden.json",
                {
                    "module": "legacy/calc.py",
                    "verified_at": "2026-12-20",
                    "cases": [
                        {
                            "id": "c1",
                            "input_hash": "a" * 64,
                            "output_hash": "b" * 64,
                        }
                    ],
                },
            )
            repo = outer / "repo"
            mod = _write_text(
                repo / "legacy" / "calc.py",
                "def calc(x):\n    return x * 2\n",
            )
            _write_text(
                repo / "tests" / "test_calc_char.py",
                "def test_calc():\n    assert 2 * 2 == 4\n",
            )
            live_hash = _sha256_file(mod)

            # Red 1: bad verified_at, invalid hash, drift_detected=True, mismatched baseline_file_sha256.
            _write_json(
                repo / "golden" / "bad.json",
                {
                    "module": "legacy/calc.py",
                    "verified_at": "2026/12/20",
                    "baseline_file_sha256": "0" * 64,
                    "drift_detected": True,
                    "cases": [
                        {
                            "id": "c1",
                            "input_hash": "not-a-sha256",
                            "output_hash": "1234",
                        }
                    ],
                },
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "legacy_modules": [
                        {
                            "path": "legacy/calc.py",
                            "characterization_tests": ["tests/test_calc_char.py"],
                            "golden_master": "golden/bad.json",
                            "seams": [],
                            "documented_side_effects": [],
                        }
                    ]
                },
            )
            rc1, rep1, _, _ = _run_cli(["--repo", str(repo), "--json"])
            hits1 = self._assert_red(rc1, rep1, "LEG03", "W1-Contract")
            self.assertGreaterEqual(len(hits1), 4)

            # Red 2: escaping golden_master path via '..', external symlink, and missing golden_master.
            os.symlink(outer / "outside_golden.json", repo / "golden" / "sym_escape.json")
            for bad_gm in (
                "../outside_golden.json",
                "golden/sym_escape.json",
                "golden/missing.json",
            ):
                _write_json(
                    repo / "legacy_manifest.json",
                    {
                        "legacy_modules": [
                            {
                                "path": "legacy/calc.py",
                                "characterization_tests": ["tests/test_calc_char.py"],
                                "golden_master": bad_gm,
                                "seams": [],
                                "documented_side_effects": [],
                            }
                        ]
                    },
                )
                rc_e, rep_e, _, _ = _run_cli(["--repo", str(repo), "--json"])
                self._assert_red(rc_e, rep_e, "LEG03", "W1-Contract")

            # Green 1: optional `sha256:` prefix normalized + uppercase hex accepted!
            _write_json(
                repo / "golden" / "good.json",
                {
                    "module": "legacy/calc.py",
                    "verified_at": "2026-12-26",
                    "baseline_file_sha256": f"sha256:{live_hash.upper()}",
                    "drift_detected": False,
                    "cases": [
                        {
                            "id": "c1",
                            "input_hash": "sha256:" + ("a" * 64),
                            "output_hash": "B" * 64,
                        }
                    ],
                },
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "legacy_modules": [
                        {
                            "path": "legacy/calc.py",
                            "characterization_tests": ["tests/test_calc_char.py"],
                            "golden_master": "golden/good.json",
                            "seams": [],
                            "documented_side_effects": [],
                        }
                    ]
                },
            )
            rc_ok, rep_ok, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

            # Green 2: reverified: true overrides stale baseline_file_sha256 cleanly.
            _write_json(
                repo / "golden" / "reverified.json",
                {
                    "module": "legacy/calc.py",
                    "verified_at": "2026-12-26",
                    "baseline_file_sha256": "f" * 64,
                    "reverified": True,
                    "cases": [
                        {
                            "id": "c1",
                            "input_hash": "a" * 64,
                            "output_hash": "b" * 64,
                        }
                    ],
                },
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "legacy_modules": [
                        {
                            "path": "legacy/calc.py",
                            "characterization_tests": ["tests/test_calc_char.py"],
                            "golden_master": "golden/reverified.json",
                            "seams": [],
                            "documented_side_effects": [],
                        }
                    ]
                },
            )
            rc_rv, rep_rv, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_rv, rep_rv)

    def test_leg04_tourist_trap_rewrite_ratio_skip_deletion_and_new_file_exemption(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)

            base_lines = "\n".join(
                f"def op_{i}(x):\n    return x + {i}" for i in range(10)
            )
            _write_text(repo / "legacy" / "core.py", base_lines + "\n")
            _write_text(
                repo / "tests" / "test_core_char.py",
                """
                import unittest

                class TestCoreChar(unittest.TestCase):
                    def test_op_0(self):
                        self.assertEqual(0 + 1, 1)

                    def test_op_1(self):
                        self.assertEqual(1 + 1, 2)
                """,
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "monolith_line_threshold": 300,
                    "max_rewrite_ratio": 0.4,
                    "legacy_modules": [
                        {
                            "path": "legacy/core.py",
                            "characterization_tests": ["tests/test_core_char.py"],
                            "seams": [],
                            "documented_side_effects": [],
                        }
                    ],
                },
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Red 1: rewrite > 40% of legacy/core.py while seams is empty [].
            rewritten = "\n".join(
                f"def new_op_{i}(x):\n    return x * {i + 2}" for i in range(10)
            )
            _write_text(repo / "legacy" / "core.py", rewritten + "\n")
            rc1, rep1, _, _ = _run_cli(["--repo", str(repo), "--diff-only", "--json"])
            self._assert_red(rc1, rep1, "LEG04", "W5-AgentHarness")

            # Red 2: seams declared, BUT same diff skips a characterization test!
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "monolith_line_threshold": 300,
                    "max_rewrite_ratio": 0.4,
                    "legacy_modules": [
                        {
                            "path": "legacy/core.py",
                            "characterization_tests": ["tests/test_core_char.py"],
                            "seams": [{"name": "core_seam", "enabling_point": "op_0"}],
                            "documented_side_effects": [],
                        }
                    ],
                },
            )
            _write_text(
                repo / "tests" / "test_core_char.py",
                """
                import unittest

                class TestCoreChar(unittest.TestCase):
                    @unittest.skip("temporarily skipped during rewrite")
                    def test_op_0(self):
                        self.assertEqual(0 + 1, 1)

                    def test_op_1(self):
                        self.assertEqual(1 + 1, 2)
                """,
            )
            rc2, rep2, _, _ = _run_cli(["--repo", str(repo), "--diff-only", "--json"])
            self._assert_red(rc2, rep2, "LEG04", "W5-AgentHarness")

            # Red 3: seams declared, BUT same diff deletes assertions from characterization test!
            _write_text(
                repo / "tests" / "test_core_char.py",
                """
                import unittest

                class TestCoreChar(unittest.TestCase):
                    def test_op_0(self):
                        _ = 0 + 1

                    def test_op_1(self):
                        self.assertEqual(1 + 1, 2)
                """,
            )
            rc3, rep3, _, _ = _run_cli(["--repo", str(repo), "--diff-only", "--json"])
            self._assert_red(rc3, rep3, "LEG04", "W5-AgentHarness")

            # Red 4: seams declared, BUT same diff deletes the characterization test file!
            (repo / "tests" / "test_core_char.py").unlink()
            rc4, rep4, _, _ = _run_cli(["--repo", str(repo), "--diff-only", "--json"])
            self._assert_red(rc4, rep4, "LEG04", "W5-AgentHarness")

            # Green 1: seams declared + characterization tests intact!
            _git(repo, "checkout", "--", "tests/test_core_char.py")
            rc_ok1, rep_ok1, _, _ = _run_cli(
                ["--repo", str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_ok1, rep_ok1)

            # Green 2: brand-new untracked >300 LOC file absent at HEAD MUST be exempt from LEG04!
            _git(repo, "checkout", "--", "legacy/core.py", "legacy_manifest.json")
            big_new = "\n".join(
                f"def fresh_fn_{i}(v):\n    return v + {i}" for i in range(170)
            )
            _write_text(repo / "legacy" / "brand_new_module.py", big_new + "\n")
            _write_text(
                repo / "tests" / "test_brand_new_module_char.py",
                "def test_fresh():\n    assert 1 + 1 == 2\n",
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "monolith_line_threshold": 300,
                    "max_rewrite_ratio": 0.4,
                    "legacy_modules": [
                        {
                            "path": "legacy/core.py",
                            "characterization_tests": ["tests/test_core_char.py"],
                            "seams": [],
                            "documented_side_effects": [],
                        },
                        {
                            "path": "legacy/brand_new_module.py",
                            "characterization_tests": [
                                "tests/test_brand_new_module_char.py"
                            ],
                            "seams": [],
                            "documented_side_effects": [],
                        },
                    ],
                },
            )
            rc_new, rep_new, out_new, err_new = _run_cli(
                ["--repo", str(repo), "--diff-only", "--strict", "--json"]
            )
            self.assertEqual(rc_new, 0, out_new + err_new)
            assert rep_new is not None
            self.assertNotIn("LEG04", [f["code"] for f in rep_new["findings"]])
            self._assert_green(rc_new, rep_new)

    def test_leg05_undocumented_side_effects_warning_vs_strict_and_readonly_exempt(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "tests" / "test_worker_char.py",
                "def test_worker():\n    assert 1 + 1 == 2\n",
            )
            _write_text(
                repo / "legacy" / "worker.py",
                """
                import os
                import subprocess
                from pathlib import Path
                import requests

                COUNTER = 0

                def process_job(path, db_conn, http_client=None, runner=None):
                    global COUNTER
                    COUNTER += 1
                    Path(path).write_text("done", encoding="utf-8")
                    if http_client is None:
                        requests.post("https://api.example.com/hook", json={"n": COUNTER})
                    if runner is None:
                        subprocess.run(["sync-tool"], check=False)
                    db_conn.execute("UPDATE jobs SET status = 'done' WHERE id = 1")
                    db_conn.commit()
                """,
            )
            manifest = _write_json(
                repo / "legacy_manifest.json",
                {
                    "legacy_modules": [
                        {
                            "path": "legacy/worker.py",
                            "characterization_tests": ["tests/test_worker_char.py"],
                            "seams": [{"name": "worker", "enabling_point": "process_job"}],
                            "documented_side_effects": [],
                        }
                    ]
                },
            )
            # Without --strict: LEG05 is WARNING -> exit 0.
            rc_w, rep_w, _, _ = _run_cli(
                ["--repo", str(repo), "--manifest", str(manifest), "--json"]
            )
            self.assertEqual(rc_w, 0)
            assert rep_w is not None
            self.assertTrue(rep_w["passed"])
            self.assertEqual(rep_w["error_count"], 0)
            self.assertGreaterEqual(rep_w["warning_count"], 5)
            leg05_msgs = " ".join(
                f["message"] for f in rep_w["findings"] if f["code"] == "LEG05"
            )
            for cat in (
                "file_write",
                "http_request",
                "subprocess",
                "db_write",
                "global_state",
            ):
                self.assertIn(cat, leg05_msgs)
            self.assertTrue(
                all(
                    f["severity"] == "WARNING" and f["wall"] == "W2-Parity"
                    for f in rep_w["findings"]
                    if f["code"] == "LEG05"
                )
            )

            # With --strict: promoted to ERROR -> exit 1.
            rc_s, rep_s, _, _ = _run_cli(
                ["--repo", str(repo), "--manifest", str(manifest), "--strict", "--json"]
            )
            self._assert_red(rc_s, rep_s, "LEG05", "W2-Parity")

            # Green: document all 5 side effects AND confirm read-only module stays clean with [].
            _write_text(
                repo / "legacy" / "reader.py",
                """
                def load_report(path, db_conn):
                    with open(path, "r", encoding="utf-8") as fh:
                        header = fh.readline()
                    rows = db_conn.execute("SELECT id, name FROM jobs").fetchall()
                    return header, rows
                """,
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "legacy_modules": [
                        {
                            "path": "legacy/worker.py",
                            "characterization_tests": ["tests/test_worker_char.py"],
                            "seams": [{"name": "worker", "enabling_point": "process_job"}],
                            "documented_side_effects": [
                                "file_write",
                                "http_request",
                                "subprocess",
                                "db_write",
                                "global_state",
                            ],
                        },
                        {
                            "path": "legacy/reader.py",
                            "characterization_tests": ["tests/test_worker_char.py"],
                            "seams": [{"name": "reader", "enabling_point": "load_report"}],
                            "documented_side_effects": [],
                        },
                    ]
                },
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                ["--repo", str(repo), "--manifest", str(manifest), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_leg06_env_global_and_per_target_fs_isolation_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: unguarded os.environ del/pop/putenv/set, module-level global & collection mutations,
            # AND per-target FS check where TemporaryDirectory exists in the test but a SECOND write escapes it!
            _write_text(
                repo / "tests" / "test_non_hermetic.py",
                """
                import os
                import tempfile
                from pathlib import Path

                SHARED_CACHE = {}
                SHARED_ITEMS = []
                SHARED_SET = set()
                GLOBAL_COUNTER = 0

                def test_env_mutations():
                    os.environ["MODE"] = "test"
                    del os.environ["OLD_MODE"]
                    os.environ.pop("TEMP_KEY", None)
                    os.environ.update({"A": "1"})
                    os.environ.clear()
                    os.putenv("EXTRA", "1")
                    os.unsetenv("EXTRA")
                    os.chdir(".")
                    assert True

                def test_global_mutations():
                    global GLOBAL_COUNTER
                    GLOBAL_COUNTER += 1
                    SHARED_CACHE["k"] = "v"
                    del SHARED_CACHE["k"]
                    SHARED_ITEMS.append(1)
                    SHARED_SET.add("x")
                    assert GLOBAL_COUNTER > 0

                def test_mixed_tempdir_and_escaped_write():
                    with tempfile.TemporaryDirectory() as tmp_dir:
                        Path(tmp_dir, "safe.txt").write_text("ok", encoding="utf-8")
                        Path("leaked_artifact.txt").write_text("bad", encoding="utf-8")
                    assert True

                def test_mixed_tmp_path_and_escaped_open(tmp_path):
                    (tmp_path / "safe.txt").write_text("ok", encoding="utf-8")
                    with open("shared_output.log", "w", encoding="utf-8") as fh:
                        fh.write("leak")
                    assert True
                """,
            )
            rc, report, _, _ = _run_cli(["--repo", str(repo), "--json"])
            hits = self._assert_red(rc, report, "LEG06", "W3-MonolithLifecycle")
            # Expect findings for all env/chdir mutations, global/shared mutations,
            # and BOTH escaped write targets (while safe tmp_dir/tmp_path writes are exempted!).
            self.assertGreaterEqual(len(hits), 14)
            msgs = " ".join(f["message"] for f in hits)
            self.assertIn("test_mixed_tempdir_and_escaped_write", msgs)
            self.assertIn("test_mixed_tmp_path_and_escaped_open", msgs)
            # Exactly one finding per mixed test (only the escaped write, NOT the tmp_dir/tmp_path write).
            self.assertEqual(
                sum("test_mixed_tempdir_and_escaped_write" in f["message"] for f in hits),
                1,
            )
            self.assertEqual(
                sum("test_mixed_tmp_path_and_escaped_open" in f["message"] for f in hits),
                1,
            )

            # Green: hermetic tests using patch.dict, monkeypatch, try...finally, addCleanup,
            # per-target TemporaryDirectory/tmp_path, local shadowing, and read-only open().
            _write_text(
                repo / "tests" / "test_non_hermetic.py",
                """
                import os
                import tempfile
                import unittest
                from pathlib import Path
                from unittest.mock import patch

                SHARED_CACHE = {}
                GLOBAL_COUNTER = 0

                def test_env_with_patch_dict():
                    with patch.dict(os.environ, {"MODE": "test"}, clear=False):
                        assert os.environ["MODE"] == "test"

                def test_env_with_monkeypatch(monkeypatch):
                    monkeypatch.setenv("MODE", "test")
                    assert os.environ["MODE"] == "test"

                def test_global_with_try_finally():
                    global GLOBAL_COUNTER
                    prev = GLOBAL_COUNTER
                    try:
                        GLOBAL_COUNTER = 99
                        assert GLOBAL_COUNTER == 99
                    finally:
                        GLOBAL_COUNTER = prev

                def test_local_shadow_and_readonly():
                    SHARED_CACHE = {}
                    SHARED_CACHE["local"] = 1
                    assert SHARED_CACHE["local"] == 1

                def test_hermetic_tmp_path(tmp_path):
                    target = tmp_path / "output.txt"
                    target.write_text("isolated", encoding="utf-8")
                    with open(target, "r", encoding="utf-8") as fh:
                        assert fh.read() == "isolated"

                class TestCleanupHermetic(unittest.TestCase):
                    def test_with_tempdir_and_mkdtemp_cleanup(self):
                        with tempfile.TemporaryDirectory() as tmp_dir:
                            out = Path(tmp_dir) / "data.bin"
                            out.write_bytes(b"abc")
                            self.assertEqual(out.read_bytes(), b"abc")
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_leg06_assigned_temporary_directory_with_add_cleanup_green(self) -> None:
        """LEG06 regression: tmp_dir = TemporaryDirectory() + addCleanup + Path(tmp_dir.name) is hermetic."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "tests" / "test_unittest_tempdir_cleanup.py",
                """
                import tempfile
                import unittest
                from pathlib import Path

                class TestCleanupHermetic(unittest.TestCase):
                    def test_tempdir_and_add_cleanup(self):
                        tmp_dir = tempfile.TemporaryDirectory()
                        self.addCleanup(tmp_dir.cleanup)
                        out = Path(tmp_dir.name) / "data.bin"
                        out.write_bytes(b"abc")
                        self.assertEqual(out.read_bytes(), b"abc")
                """,
            )
            rc, rep, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc, rep)


class TestDiffOnlyAndFailClosed(_LegacyAssertionMixin):
    """Tests --diff-only git edge cases, --changed-files, and exit-2 fail-closed hardening."""

    def test_diff_only_tracked_untracked_rename_spaced_nonascii_zero_commit_and_skip_dirs(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "git_repo"
            repo.mkdir()
            _init_git_repo(repo)

            # Baseline commit with pre-existing untouched LEG02 debt and a clean file.
            _write_text(
                repo / "legacy" / "untouched_debt.py",
                """
                import os

                def old_hardwired():
                    return os.getenv("OLD_VAR")
                """,
            )
            _write_text(
                repo / "legacy" / "spanned.py",
                """
                import os

                def untouched_fn():
                    return os.getenv("UNTOUCHED")

                def touched_fn():
                    return "clean"
                """,
            )
            _write_text(
                repo / "staging" / "mover.py",
                """
                import os

                def moved_hardwired():
                    return os.getenv("MOVED_VAR")
                """,
            )
            _write_text(
                repo / "legacy" / "my café.py",
                "def greet():\n    return 'hi'\n",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Edit only touched_fn, pure git mv mover.py, edit spaced/non-ASCII file,
            # add untracked file + file in SKIP_DIRS (node_modules).
            _write_text(
                repo / "legacy" / "spanned.py",
                """
                import os

                def untouched_fn():
                    return os.getenv("UNTOUCHED")

                def touched_fn():
                    return os.getenv("NEW_HARDWIRED")
                """,
            )
            _git(repo, "mv", "staging/mover.py", "legacy/moved.py")
            _write_text(
                repo / "legacy" / "my café.py",
                """
                import os

                def greet():
                    return os.getenv("CAFE_SECRET")
                """,
            )
            _write_text(
                repo / "legacy" / "untracked_bad.py",
                """
                import os

                def fresh_bad():
                    return os.getenv("UNTRACKED_VAR")
                """,
            )
            _write_text(
                repo / "node_modules" / "ignored_bad.py",
                """
                import os

                def ignored():
                    return os.getenv("IGNORED_VAR")
                """,
            )

            rc, rep, out, err = _run_cli(["--repo", str(repo), "--diff-only", "--json"])
            self.assertEqual(rc, 1, out + err)
            assert rep is not None
            self.assertTrue(rep["diff_only"])
            paths = " ".join(f["path"] for f in rep["findings"])
            self.assertNotIn("untouched_debt.py", paths)
            self.assertNotIn("node_modules", paths)
            span_hits = [f for f in rep["findings"] if "spanned.py" in f["path"]]
            self.assertEqual(len(span_hits), 1)
            self.assertIn("moved.py", paths)
            self.assertIn("my café.py", paths)
            self.assertIn("untracked_bad.py", paths)

            # 0-commit git repo fallback.
            zrepo = root / "zero_repo"
            zrepo.mkdir()
            _init_git_repo(zrepo)
            _write_text(
                zrepo / "legacy" / "staged.py",
                """
                import os

                def staged_bad():
                    return os.getenv("STAGED")
                """,
            )
            _git(zrepo, "add", "legacy/staged.py")
            rc_z, rep_z, _, _ = _run_cli(["--repo", str(zrepo), "--diff-only", "--json"])
            self._assert_red(rc_z, rep_z, "LEG02", "W3-MonolithLifecycle")

    def test_fail_closed_exit_2_cli_git_changed_files_corruption_and_recursion(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            _write_text(repo / "legacy" / "clean.py", "def ok():\n    return 1\n")
            outside = _write_text(root / "outside.py", "def out():\n    return 2\n")

            # 1) JSON-aware argparse error -> exit 2.
            rc_u, rep_u, _, _ = _run_cli(["--unknown-opt", "--json"])
            self.assertEqual(rc_u, 2)
            assert rep_u is not None
            self.assertFalse(rep_u["passed"])
            self.assertEqual(rep_u["error"], "CLI_USAGE_ERROR")

            # 2) Non-git --diff-only -> exit 2.
            rc_ng, rep_ng, _, _ = _run_cli(["--repo", str(repo), "--diff-only", "--json"])
            self.assertEqual(rc_ng, 2)
            assert rep_ng is not None
            self.assertFalse(rep_ng["passed"])

            # 3) Missing explicit --manifest and missing --repo -> exit 2.
            for args in (
                ["--repo", str(repo), "--manifest", str(root / "missing.json"), "--json"],
                ["--repo", str(root / "missing_repo"), "--json"],
            ):
                rc, rep, _, _ = _run_cli(args)
                self.assertEqual(rc, 2)
                assert rep is not None
                self.assertFalse(rep["passed"])

            # 4) Invalid non-HEAD --base-ref in git repo -> exit 2.
            grepo = root / "grepo"
            grepo.mkdir()
            _init_git_repo(grepo)
            _write_text(grepo / "app.py", "def ok():\n    return 1\n")
            _git(grepo, "add", "-A")
            _git(grepo, "commit", "-m", "init")
            rc_ref, rep_ref, _, _ = _run_cli(
                [
                    "--repo",
                    str(grepo),
                    "--diff-only",
                    "--base-ref",
                    "no-such-ref-123",
                    "--json",
                ]
            )
            self.assertEqual(rc_ref, 2)
            assert rep_ref is not None
            self.assertFalse(rep_ref["passed"])

            # 5) Invalid/empty/missing/directory/escaping --changed-files -> exit 2.
            _write_text(
                repo / "legacy" / "bad_ignored.py",
                "import os\ndef bad():\n    return os.getenv('SECRET')\n",
            )
            for bad_cf in (
                "",
                "   ",
                ",",
                " , ",
                "legacy/missing.py",
                str(repo / "legacy"),
                "../outside.py",
                str(outside),
            ):
                rc, rep, _, _ = _run_cli(
                    ["--repo", str(repo), "--changed-files", bad_cf, "--json"]
                )
                self.assertEqual(rc, 2, f"Expected exit 2 for --changed-files={bad_cf!r}")
                assert rep is not None
                self.assertFalse(rep["passed"])

            # Valid --changed-files scopes cleanly to legacy/clean.py (ignoring legacy/bad_ignored.py).
            rc_cf_ok, rep_cf_ok, _, _ = _run_cli(
                [
                    "--repo",
                    str(repo),
                    "--changed-files",
                    "legacy/clean.py",
                    "--json",
                ]
            )
            self._assert_green(rc_cf_ok, rep_cf_ok)
            (repo / "legacy" / "bad_ignored.py").unlink()

            # 6) Non-UTF-8 Python, syntax error, NUL bytes, non-finite JSON, structural corruption -> exit 2.
            r_bin = root / "r_bin"
            r_bin.mkdir()
            (r_bin / "bad.py").write_bytes(b"\xff\xfe\x00def x(): pass\n")
            rc_b, rep_b, out_b, err_b = _run_cli(["--repo", str(r_bin), "--json"])
            self.assertEqual(rc_b, 2, out_b + err_b)
            self.assertNotIn("Traceback", out_b + err_b)
            assert rep_b is not None
            self.assertFalse(rep_b["passed"])

            r_syn = root / "r_syn"
            _write_text(r_syn / "broken.py", "def broken(:\n    pass\n")
            rc_syn, rep_syn, out_syn, err_syn = _run_cli(["--repo", str(r_syn), "--json"])
            self.assertEqual(rc_syn, 2, out_syn + err_syn)
            self.assertNotIn("Traceback", out_syn + err_syn)
            assert rep_syn is not None
            self.assertFalse(rep_syn["passed"])

            for token in ("NaN", "Infinity"):
                bad_m = _write_text(
                    root / f"m_{token}.json",
                    f'{{"max_rewrite_ratio": {token}, "legacy_modules": []}}',
                )
                rc_nf, rep_nf, out_nf, err_nf = _run_cli(
                    ["--repo", str(repo), "--manifest", str(bad_m), "--json"]
                )
                self.assertEqual(rc_nf, 2, out_nf + err_nf)
                self.assertNotIn("Traceback", out_nf + err_nf)
                assert rep_nf is not None
                self.assertFalse(rep_nf["passed"])

            for idx, raw in enumerate(
                (
                    "[1, 2]",
                    '{"legacy_modules": "not-a-list"}',
                    '{"monolith_line_threshold": true, "legacy_modules": []}',
                )
            ):
                bad_m = _write_text(root / f"corrupt_{idx}.json", raw)
                rc_c, rep_c, out_c, err_c = _run_cli(
                    ["--repo", str(repo), "--manifest", str(bad_m), "--json"]
                )
                self.assertEqual(rc_c, 2, out_c + err_c)
                self.assertNotIn("Traceback", out_c + err_c)
                assert rep_c is not None
                self.assertFalse(rep_c["passed"])

            # 7) Symlink escaping --repo skipped safely during walks; deep AST does not crash.
            r_sym = root / "r_sym"
            _write_text(r_sym / "ok.py", "def ok():\n    return 1\n")
            ext_bad = _write_text(
                root / "ext_bad.py", "import os\ndef bad():\n    return os.getenv('X')\n"
            )
            os.symlink(ext_bad, r_sym / "link_ext.py")
            os.symlink(root / "nonexistent.py", r_sym / "broken_link.py")
            rc_sym, rep_sym, out_sym, err_sym = _run_cli(["--repo", str(r_sym), "--json"])
            self.assertEqual(rc_sym, 0, out_sym + err_sym)
            self.assertNotIn("Traceback", out_sym + err_sym)
            self._assert_green(rc_sym, rep_sym)

            r_deep = root / "r_deep"
            r_deep.mkdir()
            (r_deep / "deep.py").write_text(
                "def calc(x):\n    return " + " + ".join(["x"] * 1200) + "\n",
                encoding="utf-8",
            )
            rc_d, rep_d, out_d, err_d = _run_cli(["--repo", str(r_deep), "--json"])
            self.assertIn(rc_d, (0, 2), out_d + err_d)
            self.assertNotIn("Traceback", out_d + err_d)
            assert rep_d is not None

            # Text mode smoke check.
            rc_txt, _, stdout_txt, stderr_txt = _run_cli(["--repo", str(repo)])
            self.assertEqual(rc_txt, 0)
            self.assertTrue(stdout_txt.strip())
            self.assertEqual(stderr_txt, "")


class TestGate2HardeningRegressions(_LegacyAssertionMixin):
    """Gate 2 P1/P2 regression proofs for check_legacy_seams.py."""

    def test_leg04_imported_skip_and_xfail_decorators_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            base_lines = "\n".join(
                f"def op_{i}(x):\n    return x + {i}" for i in range(10)
            )
            _write_text(repo / "legacy" / "core.py", base_lines + "\n")
            _write_text(
                repo / "tests" / "test_core_char.py",
                """
                from unittest import TestCase, skipIf
                from pytest import mark

                class TestCoreChar(TestCase):
                    def test_op_0(self):
                        self.assertEqual(0 + 1, 1)

                    def test_op_1(self):
                        self.assertEqual(1 + 1, 2)
                """,
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "monolith_line_threshold": 300,
                    "max_rewrite_ratio": 0.4,
                    "legacy_modules": [
                        {
                            "path": "legacy/core.py",
                            "characterization_tests": ["tests/test_core_char.py"],
                            "seams": [{"name": "core_seam", "enabling_point": "op_0"}],
                            "documented_side_effects": [],
                        }
                    ],
                },
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # High-churn rewrite (>40%) of legacy/core.py.
            rewritten = "\n".join(
                f"def rewritten_op_{i}(x):\n    return x * {i + 2}" for i in range(10)
            )
            _write_text(repo / "legacy" / "core.py", rewritten + "\n")

            # Red: each imported skip/xfail form (@skipIf, @mark.skipif, @mark.xfail) triggers LEG04.
            for decorator in (
                '@skipIf(True, "temporarily disabled")',
                '@mark.skipif(True, reason="temporarily disabled")',
                '@mark.xfail(reason="temporarily failing")',
            ):
                _write_text(
                    repo / "tests" / "test_core_char.py",
                    f"""
                    from unittest import TestCase, skipIf
                    from pytest import mark

                    class TestCoreChar(TestCase):
                        {decorator}
                        def test_op_0(self):
                            self.assertEqual(0 + 1, 1)

                        def test_op_1(self):
                            self.assertEqual(1 + 1, 2)
                    """,
                )
                rc, rep, _, _ = _run_cli(["--repo", str(repo), "--diff-only", "--json"])
                self._assert_red(rc, rep, "LEG04", "W5-AgentHarness")

    def test_leg05_pure_replace_rename_exempt_while_path_env_ior_and_module_sql_caught(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "tests" / "test_pure_char.py",
                "def test_ok():\n    assert 1 + 1 == 2\n",
            )
            # Green: str.replace, datetime.replace, and df.rename must NOT trigger file_write.
            _write_text(
                repo / "legacy" / "normalizer.py",
                """
                import datetime

                def normalize(raw: str, dt: datetime.datetime, df):
                    cleaned = raw.replace(" ", "_")
                    midnight = dt.replace(hour=0)
                    renamed = df.rename(columns={"a": "b"})
                    return cleaned, midnight, renamed
                """,
            )
            manifest = _write_json(
                repo / "legacy_manifest.json",
                {
                    "legacy_modules": [
                        {
                            "path": "legacy/normalizer.py",
                            "characterization_tests": ["tests/test_pure_char.py"],
                            "seams": [{"name": "norm", "enabling_point": "normalize"}],
                            "documented_side_effects": [],
                        }
                    ]
                },
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                ["--repo", str(repo), "--manifest", str(manifest), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

            # Red: Path.replace(dst), os.environ |= {...}, and module-level INSERT_Q -> conn.execute(INSERT_Q).
            _write_text(
                repo / "legacy" / "mutator.py",
                """
                import os
                from pathlib import Path

                INSERT_Q = "INSERT INTO items (name) VALUES (?)"

                def write_all(src, dst, db_conn):
                    Path(src).replace(dst)
                    os.environ |= {"SYNC_STATE": "1"}
                    db_conn.execute(INSERT_Q, ("widget",))
                """,
            )
            _write_json(
                repo / "legacy_manifest.json",
                {
                    "legacy_modules": [
                        {
                            "path": "legacy/mutator.py",
                            "characterization_tests": ["tests/test_pure_char.py"],
                            "seams": [{"name": "mut", "enabling_point": "write_all"}],
                            "documented_side_effects": [],
                        }
                    ]
                },
            )
            rc_red, rep_red, _, _ = _run_cli(
                ["--repo", str(repo), "--manifest", str(manifest), "--strict", "--json"]
            )
            hits = self._assert_red(rc_red, rep_red, "LEG05", "W2-Parity")
            combined = " ".join(h["message"] for h in hits)
            for cat in ("file_write", "global_state", "db_write"):
                self.assertIn(cat, combined)

    def test_leg06_local_and_fixture_shadowing_and_multi_item_with_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Green: local variable/pytest fixture shadowing imported module + multi-item with.
            _write_text(
                repo / "tests" / "test_shadow_and_with.py",
                """
                import email
                import tempfile
                import types
                from pathlib import Path

                def test_local_var_shadows_module():
                    email = types.SimpleNamespace(subject="a", headers={})
                    email.subject = "b"
                    email.headers["x"] = "y"
                    assert email.subject == "b"

                def test_fixture_shadows_module(email):
                    email.subject = "c"
                    assert email.subject == "c"

                def test_multi_item_with_tempdir():
                    with tempfile.TemporaryDirectory() as d, open(
                        Path(d) / "out.txt", "w", encoding="utf-8"
                    ) as fh:
                        fh.write("ok")
                    assert True
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

            # Red: unshadowed imported module mutation still caught by LEG06.
            _write_text(
                repo / "tests" / "test_shadow_and_with.py",
                """
                import email

                def test_real_module_mutation():
                    email.default_policy = "mutated"
                    assert email.default_policy == "mutated"
                """,
            )
            rc_red, rep_red, _, _ = _run_cli(["--repo", str(repo), "--json"])
            self._assert_red(rc_red, rep_red, "LEG06", "W3-MonolithLifecycle")

    def test_leg06_path_escape_bypasses_caught_and_child_with_suffix_passes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: absolute slash/joinpath and root with_name escapes caught by LEG06.
            _write_text(
                repo / "tests" / "test_escapes.py",
                """
                from pathlib import Path

                def test_abs_slash_escape(tmp_path):
                    (tmp_path / "/tmp/escape.txt").write_text("boom", encoding="utf-8")

                def test_joinpath_abs_escape(tmp_path):
                    tmp_path.joinpath("/tmp/escape.txt").write_text("boom", encoding="utf-8")

                def test_root_with_name_escape(tmp_path):
                    Path(tmp_path).with_name("escape.txt").write_text("boom", encoding="utf-8")
                """,
            )
            rc_red, rep_red, _, _ = _run_cli(["--repo", str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "LEG06", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 3)

            # Green: strictly nested child path with_suffix/with_name stays inside tmp_path.
            _write_text(
                repo / "tests" / "test_escapes.py",
                """
                def test_child_with_suffix_and_name(tmp_path):
                    out = tmp_path / "data.json"
                    out.write_text("{}", encoding="utf-8")
                    out.with_suffix(".bak").write_text("{}", encoding="utf-8")
                    out.with_name("sibling.json").write_text("{}", encoding="utf-8")
                    assert out.exists()
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_leg06_augassign_and_fake_readonly_finally_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "tests" / "test_aug_and_fake_cleanup.py",
                """
                import os
                from os import environ
                import mymod

                def test_env_ior():
                    os.environ |= {"LEAK": "1"}

                def test_imported_env_ior():
                    environ |= {"LEAK2": "2"}

                def test_imported_mod_iadd():
                    mymod.ITEMS += [1]

                def test_fake_readonly_finally():
                    try:
                        os.environ["LEAKED"] = "1"
                    finally:
                        _ = os.environ.get("LEAKED")
                """,
            )
            rc, rep, _, _ = _run_cli(["--repo", str(repo), "--json"])
            hits = self._assert_red(rc, rep, "LEG06", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 4)

    def test_leg01_charge_substring_leg02_self_shadow_and_utf8_bom(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Red 1 (LEG01): test_big_engine_charge.py must NOT falsely exempt >300 LOC monolith.
            repo1 = root / "repo_charge"
            repo1.mkdir()
            _init_git_repo(repo1)
            monolith = "\n".join(
                f"def step_{i}(v):\n    return v + {i}" for i in range(160)
            )
            _write_text(repo1 / "legacy" / "big_engine.py", monolith + "\n")
            _write_text(
                repo1 / "tests" / "test_big_engine_charge.py",
                "def test_charge():\n    assert 1 + 1 == 2\n",
            )
            _git(repo1, "add", "-A")
            _git(repo1, "commit", "-m", "baseline")
            _write_text(
                repo1 / "legacy" / "big_engine.py",
                monolith + "\ndef step_new(v):\n    return v + 999\n",
            )
            rc1, rep1, _, _ = _run_cli(["--repo", str(repo1), "--diff-only", "--json"])
            self._assert_red(rc1, rep1, "LEG01", "W5-AgentHarness")

            # Red 2 (LEG02): requests = requests.get(...) caught despite target shadowing name.
            repo2 = root / "repo_shadow"
            _write_text(
                repo2 / "legacy" / "fetch.py",
                """
                import requests

                def fetch_data():
                    requests = requests.get("https://api.example.com/items")
                    return requests
                """,
            )
            rc2, rep2, _, _ = _run_cli(["--repo", str(repo2), "--json"])
            self._assert_red(rc2, rep2, "LEG02", "W3-MonolithLifecycle")

            # Green: valid PEP-263 UTF-8 BOM Python file passes cleanly.
            repo3 = root / "repo_bom"
            (repo3 / "legacy").mkdir(parents=True)
            (repo3 / "legacy" / "bom_mod.py").write_bytes(
                b"\xef\xbb\xbfdef pure_add(a, b):\n    return a + b\n"
            )
            rc3, rep3, out3, err3 = _run_cli(["--repo", str(repo3), "--strict", "--json"])
            self.assertEqual(rc3, 0, out3 + err3)
            self._assert_green(rc3, rep3)


if __name__ == "__main__":
    unittest.main()
