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
"""Black-box acceptance, Red->Green mutation, and regression tests for audit_test_architecture.py."""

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
    / "tests-as-data-and-verification-shapes"
    / "scripts"
    / "audit_test_architecture.py"
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs audit_test_architecture.py via python3 -B subprocess."""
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


def _git(repo: Path, *args: str) -> None:
    """Executes a git command inside an isolated temporary repository."""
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
    """Initializes a self-contained git repository."""
    _git(repo, "init")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "Test Contributor")


class _AuditAssertionMixin(unittest.TestCase):
    """Shared contract assertions for audit_test_architecture.py JSON output."""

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
        self.assertEqual(report["tool"], "audit_test_architecture")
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
        self.assertEqual(report["tool"], "audit_test_architecture")
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["warning_count"], 0)


class TestTadRulesRedToGreen(_AuditAssertionMixin):
    """Red->Green mutation proofs and exemptions for TAD01 through TAD06."""

    def test_tad01_assertion_free_tests_and_exemptions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Red: assertion-free pytest and unittest tests.
            bad = _write_text(
                root / "test_assertion_free.py",
                """
                import unittest

                def compute_total(items):
                    return sum(items)

                def test_smoke_only():
                    result = compute_total([1, 2, 3])
                    _ = result

                class TestBilling(unittest.TestCase):
                    def test_runs_without_assert(self):
                        compute_total([10, 20])

                def verify_hollow(val):
                    return val

                def test_calls_hollow_helper():
                    verify_hollow(99)
                """,
            )
            rc, report, _, _ = _run_cli([str(bad), "--json"])
            hits = self._assert_red(rc, report, "TAD01", "W5-AgentHarness")
            self.assertEqual(len(hits), 3)

            # Green: behavioral assertions, raises/warns/logs, assertion-bearing helper,
            # non-test helpers, and ticketed skip.
            good = _write_text(
                root / "test_assertive.py",
                """
                import logging
                import unittest
                import warnings
                import pytest

                def _assert_positive(value):
                    assert value > 0

                def verify_pair(left, right):
                    assert left == right

                def build_fixture():
                    return [1, 2, 3]

                def test_direct_assert():
                    assert sum(build_fixture()) == 6

                def test_helper_assert():
                    _assert_positive(5)

                def test_verify_helper():
                    verify_pair("ok", "ok")

                def test_pytest_raises():
                    with pytest.raises(ValueError):
                        int("nope")

                @unittest.skip("ISSUE-412: waiting for upstream fixture migration")
                def test_ticketed_skip():
                    pass

                class TestUnittestVariants(unittest.TestCase):
                    def setUp(self):
                        self.items = [2, 4]

                    def tearDown(self):
                        self.items = []

                    def _check_sum(self, expected):
                        self.assertEqual(sum(self.items), expected)

                    def test_method_helper(self):
                        self._check_sum(6)

                    def test_raises_warns_logs(self):
                        with self.assertRaises(ZeroDivisionError):
                            _ = 1 / 0
                        with self.assertWarns(UserWarning):
                            warnings.warn("heads up", UserWarning)
                        with self.assertLogs("demo", level="INFO"):
                            logging.getLogger("demo").info("hello")
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(good), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_tad01_disabled_body_caught_by_tad03_without_double_firing_tad01(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            disabled = _write_text(
                root / "test_disabled_bodies.py",
                """
                def test_early_return_dead_assert():
                    return
                    assert 1 == 2

                def test_early_return_empty():
                    return

                def test_if_false_gated_assert():
                    if False:
                        assert 1 == 2

                def test_if_zero_gated_assert():
                    if 0:
                        assert 2 == 3
                """,
            )
            rc, report, _, _ = _run_cli([str(disabled), "--json"])
            hits = self._assert_red(rc, report, "TAD03", "W5-AgentHarness")
            self.assertEqual(len(hits), 4)
            assert report is not None
            codes = [f["code"] for f in report["findings"]]
            self.assertNotIn(
                "TAD01",
                codes,
                f"Disabled bodies should emit TAD03 without double-firing TAD01: {report['findings']}",
            )

    def test_tad02_tautologies_swallowed_exceptions_and_exemptions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Red: constant-true assertions, pure self-equality, and broad exception swallow.
            bad = _write_text(
                root / "test_green_fakes.py",
                """
                import unittest

                def test_constant_true():
                    assert True

                def test_constant_one():
                    assert 1

                def test_constant_eq():
                    assert 1 == 1

                def test_not_false():
                    assert not False

                def test_self_equal_var():
                    x = 42
                    assert x == x

                def test_self_is_var():
                    obj = {"a": 1}
                    assert obj is obj

                def test_self_equal_attr():
                    box = type("Box", (), {"val": 1})()
                    assert box.val == box.val

                def test_broad_except_pass():
                    try:
                        assert 1 == 2
                    except Exception:
                        pass

                def test_bare_except_pass():
                    try:
                        assert 1 == 2
                    except:
                        pass

                class TestUnittestFakes(unittest.TestCase):
                    def test_assert_true_literal(self):
                        self.assertTrue(True)

                    def test_assert_false_literal(self):
                        self.assertFalse(False)

                    def test_assert_is_not_none_literal(self):
                        self.assertIsNotNone("always-present")

                    def test_self_equal_method(self):
                        val = "abc"
                        self.assertEqual(val, val)

                    def test_self_is_method(self):
                        val = "abc"
                        self.assertIs(val, val)
                """,
            )
            rc, report, _, _ = _run_cli([str(bad), "--json"])
            hits = self._assert_red(rc, report, "TAD02", "W5-AgentHarness")
            self.assertEqual(len(hits), 14)

            # Green: call-containing determinism check, intentional fail guards,
            # and specific expected-exception try/fail/except pass idiom.
            good = _write_text(
                root / "test_valid_patterns.py",
                """
                import unittest

                def run_sim(seed=42):
                    return {"seed": seed, "events": [1, 2, 3]}

                def test_determinism_call_equality():
                    assert run_sim(seed=42) == run_sim(seed=42)

                class TestDeterminismUnittest(unittest.TestCase):
                    def test_assert_equal_call(self):
                        self.assertEqual(run_sim(seed=42), run_sim(seed=42))

                def test_intentional_fail_guard():
                    result = run_sim(seed=7)
                    if result["seed"] != 7:
                        assert False, "unexpected seed mismatch"
                    assert result["events"] == [1, 2, 3]

                class TestExpectedExceptionIdiom(unittest.TestCase):
                    def test_specific_exception_pass(self):
                        try:
                            int("not-an-int")
                            self.fail("expected ValueError")
                        except ValueError:
                            pass
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(good), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_tad03_unowned_skips_and_ticketed_exemptions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Red: missing reason, short reason, or missing portable ticket ID.
            bad = _write_text(
                root / "test_bad_skips.py",
                """
                import unittest
                import pytest

                @unittest.skip("flaky")
                def test_no_ticket_unittest():
                    assert 1 == 1

                @unittest.skipIf(True, "temporarily disabled on ci runner")
                def test_skipif_no_ticket():
                    assert 2 == 2

                @unittest.skipUnless(False, "ISSUE-1")
                def test_skipunless_too_short():
                    assert 3 == 3

                @pytest.mark.skip
                def test_pytest_bare_skip():
                    assert 4 == 4

                @pytest.mark.skipif(True, reason="broken right now")
                def test_pytest_skipif_no_ticket():
                    assert 5 == 5

                @pytest.mark.xfail(reason="needs cleanup later")
                def test_pytest_xfail_no_ticket():
                    assert 6 == 6

                def test_runtime_pytest_skip():
                    pytest.skip("no ticket attached here")
                    assert 7 == 7

                class TestSkipMethod(unittest.TestCase):
                    def test_self_skip_test(self):
                        self.skipTest("missing issue reference")
                        self.assertEqual(1, 2)
                """,
            )
            rc, report, _, _ = _run_cli([str(bad), "--json"])
            hits = self._assert_red(rc, report, "TAD03", "W5-AgentHarness")
            self.assertGreaterEqual(len(hits), 8)

            # Green: portable ticket refs (ISSUE-123, TICKET-42, #412) + >= 10 char description
            # and non-constant conditional early return with reachable assertions.
            good = _write_text(
                root / "test_good_skips.py",
                """
                import os
                import unittest
                import pytest

                def add(a, b):
                    return a + b

                @unittest.skip("ISSUE-123: blocked on external schema release")
                def test_ticket_issue():
                    assert add(2, 2) == 4

                @unittest.skipIf(os.name == "nt", "TICKET-42: posix symlink semantics only")
                def test_ticket_skipif():
                    assert add(2, 2) == 4

                @pytest.mark.xfail(reason="#412 awaiting decimal rounding fix in parser")
                def test_ticket_hash():
                    assert add(2, 2) == 4

                def test_conditional_early_return():
                    mode = os.environ.get("TEST_MODE", "full")
                    if mode == "quick":
                        return
                    assert len(mode) > 0
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(good), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_tad04_test_data_tables_falsy_values_and_parametrize(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Red 1: empty cases list.
            _write_json(root / "empty.cases.json", {"cases": []})
            # Red 2: duplicate id, missing id, missing input key, missing expected key.
            _write_json(
                root / "broken.cases.json",
                [
                    {"id": "dup-1", "input": {"x": 1}, "expected": 2},
                    {"id": "dup-1", "input": {"x": 2}, "expected": 4},
                    {"input": {"x": 3}, "expected": 6},
                    {"id": "no-input", "expected": 0},
                    {"id": "no-expected", "input": {"x": 4}},
                ],
            )
            # Red 3: empty & duplicate @pytest.mark.parametrize.
            _write_text(
                root / "test_param_bad.py",
                """
                import pytest

                @pytest.mark.parametrize("x,expected", [])
                def test_empty_param(x, expected):
                    assert x == expected

                @pytest.mark.parametrize("x,expected", [(1, 2), (1, 2)])
                def test_dup_param(x, expected):
                    assert x + 1 == expected
                """,
            )
            rc, report, _, _ = _run_cli([str(root), "--json"])
            hits = self._assert_red(rc, report, "TAD04", "W1-Contract")
            self.assertGreaterEqual(len(hits), 7)

            # Green: valid falsy expected values (0, False, "", None, [], {}) and
            # alternate key aliases (name, given, then, expected_error) + ignored non-cases JSON.
            clean_dir = root / "clean"
            _write_json(
                clean_dir / "falsy_valid.cases.json",
                {
                    "cases": [
                        {"id": "zero", "input": 0, "expected": 0},
                        {"id": "bool-false", "input": "no", "expected": False},
                        {"id": "empty-str", "input": "", "expected": ""},
                        {"id": "null-val", "input": "missing", "expected": None},
                        {"id": "empty-list", "inputs": [], "expect": []},
                        {"name": "empty-dict", "given": {}, "then": {}},
                        {
                            "id": "err-case",
                            "input": "bad",
                            "expected_error": "ValueError",
                        },
                    ]
                },
            )
            # Non-*.cases.json must be ignored by TAD04.
            _write_json(clean_dir / "package.json", {"name": "demo", "cases": []})
            _write_text(
                clean_dir / "test_param_good.py",
                """
                import pytest

                @pytest.mark.parametrize("x,expected", [(0, 0), (1, 2), (2, 4)])
                def test_double(x, expected):
                    assert x * 2 == expected
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(clean_dir), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_tad05_inverted_pyramid_warning_vs_strict_and_manifest_shapes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_text(
                root / "test_unit.py",
                "def add(a, b):\n    return a + b\n\ndef test_add():\n    assert add(1, 2) == 3\n",
            )
            # Red (WARNING by default, ERROR under --strict): inverted pyramid manifest.
            manifest = _write_json(
                root / "test_shape.json",
                {
                    "unit": 5,
                    "subcutaneous": 2,
                    "integration": 1,
                    "e2e": 12,
                    "max_e2e_ratio": 0.25,
                },
            )
            rc_w, rep_w, _, _ = _run_cli(
                [str(root), "--manifest", str(manifest), "--json"]
            )
            self.assertEqual(rc_w, 0)
            assert rep_w is not None
            self.assertTrue(rep_w["passed"])
            self.assertEqual(rep_w["error_count"], 0)
            self.assertGreaterEqual(rep_w["warning_count"], 1)
            self.assertEqual(rep_w["findings"][0]["code"], "TAD05")
            self.assertEqual(rep_w["findings"][0]["severity"], "WARNING")
            self.assertEqual(rep_w["findings"][0]["wall"], "W3-MonolithLifecycle")

            rc_s, rep_s, _, _ = _run_cli(
                [str(root), "--manifest", str(manifest), "--strict", "--json"]
            )
            self._assert_red(rc_s, rep_s, "TAD05", "W3-MonolithLifecycle")

            # Also total == 0 in manifest must trigger TAD05.
            zero_manifest = _write_json(
                root / "zero_shape.json",
                {"unit": 0, "subcutaneous": 0, "integration": 0, "e2e": 0},
            )
            rc_z, rep_z, _, _ = _run_cli(
                [str(root), "--manifest", str(zero_manifest), "--strict", "--json"]
            )
            self._assert_red(rc_z, rep_z, "TAD05", "W3-MonolithLifecycle")

            # Green: balanced Pyramid, Honeycomb, and Trophy shapes all pass --strict.
            for idx, shape in enumerate(
                (
                    {"unit": 40, "subcutaneous": 10, "integration": 8, "e2e": 4},
                    {"unit": 10, "subcutaneous": 20, "integration": 30, "e2e": 5},
                    {"unit": 15, "subcutaneous": 25, "integration": 20, "e2e": 6},
                )
            ):
                m = _write_json(root / f"good_shape_{idx}.json", shape)
                rc_ok, rep_ok, _, _ = _run_cli(
                    [str(root), "--manifest", str(m), "--strict", "--json"]
                )
                self._assert_green(rc_ok, rep_ok)

            # Tree-scan TAD05 without manifest: >= 4 tests with e2e ratio > 0.25 fails --strict.
            tree = root / "tree_suite"
            _write_text(
                tree / "unit" / "test_math.py",
                "def add(a, b):\n    return a + b\n\ndef test_u1():\n    assert add(1, 1) == 2\n",
            )
            _write_text(
                tree / "e2e" / "test_flow_e2e.py",
                """
                def label(val):
                    return f"item-{val}"

                def test_e1():
                    assert label("a") == "item-a"

                def test_e2():
                    assert label("c") == "item-c"

                def test_e3():
                    assert label("e") == "item-e"
                """,
            )
            rc_t, rep_t, _, _ = _run_cli([str(tree), "--strict", "--json"])
            self._assert_red(rc_t, rep_t, "TAD05", "W3-MonolithLifecycle")

    def test_tad06_non_humble_shell_warning_vs_strict_and_pure_core_exemption(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests_dir = root / "tests"
            src_dir = root / "src"
            _write_text(
                tests_dir / "test_core.py",
                "def add(a, b):\n    return a + b\n\ndef test_ok():\n    assert add(2, 3) == 5\n",
            )
            # Red 1 (WARNING by default, ERROR under --strict): cli.py mixes direct I/O + complexity > 6.
            _write_text(
                src_dir / "cli.py",
                """
                def run_checkout(items, coupon, vip, region, express, gift):
                    total = 0
                    for item in items:
                        if item > 0:
                            total += item
                    if coupon:
                        total -= 5
                    if vip:
                        total -= 10
                    if region == "EU":
                        total += 4
                    if express:
                        total += 8
                    if gift:
                        total += 2
                    print(f"Total: {total}")
                    return total
                """,
            )
            # Red 2: non-shell module filename decorated with @app.route mixing I/O + complexity > 6.
            _write_text(
                src_dir / "billing_web.py",
                """
                @app.route("/orders")
                def create_order(a, b, c, d, e, f, g):
                    if a:
                        out = 1
                    elif b:
                        out = 2
                    elif c:
                        out = 3
                    elif d:
                        out = 4
                    elif e:
                        out = 5
                    elif f:
                        out = 6
                    elif g:
                        out = 7
                    else:
                        out = 0
                    print(out)
                    return out
                """,
            )
            # Green exemption 1: pure domain module with high complexity but zero I/O.
            _write_text(
                src_dir / "pricing_core.py",
                """
                def calculate_total(items, coupon, vip, region, express, gift):
                    total = 0
                    for item in items:
                        if item > 0:
                            total += item
                    if coupon:
                        total -= 5
                    if vip:
                        total -= 10
                    if region == "EU":
                        total += 4
                    if express:
                        total += 8
                    if gift:
                        total += 2
                    return total
                """,
            )
            rc_w, rep_w, _, _ = _run_cli(
                [str(tests_dir), "--src", str(src_dir), "--json"]
            )
            self.assertEqual(rc_w, 0)
            assert rep_w is not None
            self.assertTrue(rep_w["passed"])
            self.assertEqual(rep_w["warning_count"], 2)
            self.assertTrue(
                all(
                    f["code"] == "TAD06"
                    and f["severity"] == "WARNING"
                    and f["wall"] == "W3-MonolithLifecycle"
                    for f in rep_w["findings"]
                )
            )
            w_paths = " ".join(f["path"] for f in rep_w["findings"])
            self.assertIn("cli.py", w_paths)
            self.assertIn("billing_web.py", w_paths)

            rc_s, rep_s, _, _ = _run_cli(
                [str(tests_dir), "--src", str(src_dir), "--strict", "--json"]
            )
            hits = self._assert_red(rc_s, rep_s, "TAD06", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 2)

            # Green: Humble shells delegate branching to pricing_core + inline allow exemption.
            _write_text(
                src_dir / "billing_web.py",
                """
                from pricing_core import calculate_total

                @app.route("/orders")
                def create_order(items, coupon, vip, region, express, gift):
                    total = calculate_total(items, coupon, vip, region, express, gift)
                    print(total)
                    return total

                def boundary_complexity_six(a, b, c, d, e):
                    x = 0
                    if a:
                        x += 1
                    if b:
                        x += 2
                    if c:
                        x += 3
                    if d:
                        x += 4
                    if e:
                        x += 5
                    print(x)
                    return x
                """,
            )
            _write_text(
                src_dir / "cli.py",
                """
                from pricing_core import calculate_total

                def run_checkout(items, coupon, vip, region, express, gift):
                    total = calculate_total(items, coupon, vip, region, express, gift)
                    print(f"Total: {total}")
                    return total

                def legacy_endpoint(a, b, c, d, e, f):  # tad: allow-humble -- transitional wrapper
                    if a and b and c and d and e and f:
                        print("all set")
                    return a
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [str(tests_dir), "--src", str(src_dir), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)


class TestDiffOnlyAndSrcScoping(_AuditAssertionMixin):
    """Tests --diff-only, --base-ref, --changed-files, TAD05 full-tree invariance, and git edge cases."""

    def test_tad05_stays_full_tree_under_diff_only_and_src_union_scoping(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            tests_dir = repo / "tests"
            src_dir = repo / "src"

            # Large unit base (20 fast tests) + 4 E2E tests => E2E ratio 4/24 = 16.7% (healthy!).
            unit_funcs = "def inc(v):\n    return v + 1\n\n" + "\n".join(
                f"def test_unit_{i}():\n    assert inc({i}) == {i + 1}\n"
                for i in range(20)
            )
            _write_text(tests_dir / "unit" / "test_fast.py", unit_funcs)
            e2e_funcs = "def tag(v):\n    return f'tag-{v}'\n\n" + "\n".join(
                f"def test_e2e_{i}():\n    assert tag({i}) == 'tag-{i}'\n"
                for i in range(4)
            )
            _write_text(tests_dir / "e2e" / "test_flows_e2e.py", e2e_funcs)
            # Pre-existing untouched TAD01 debt in another file.
            _write_text(
                tests_dir / "unit" / "test_old_debt.py",
                "def test_old_empty():\n    x = 1\n",
            )
            # Clean src shell initially.
            _write_text(
                src_dir / "handlers.py",
                "def handle(x):\n    print(x)\n    return x\n",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Touch all 4 E2E tests -> under --diff-only, TAD05 MUST stay full-tree (4/25 < 0.25),
            # so this must NOT falsely fire TAD05! And untouched test_old_debt.py must be ignored.
            _write_text(
                tests_dir / "e2e" / "test_flows_e2e.py",
                e2e_funcs + "\ndef test_e2e_extra():\n    assert tag(99) == 'tag-99'\n",
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [
                    str(tests_dir),
                    "--src",
                    str(src_dir),
                    "--diff-only",
                    "--strict",
                    "--json",
                ]
            )
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)
            assert rep_ok is not None
            self.assertTrue(rep_ok["diff_only"])

            # Now mutate src/handlers.py to violate TAD06; --diff-only and --changed-files
            # must scope across the union of <path> and --src!
            _write_text(
                src_dir / "handlers.py",
                """
                def handle(a, b, c, d, e, f, g):
                    if a:
                        x = 1
                    if b:
                        x = 2
                    if c:
                        x = 3
                    if d:
                        x = 4
                    if e:
                        x = 5
                    if f:
                        x = 6
                    if g:
                        x = 7
                    print(x)
                    return x
                """,
            )
            rc_src, rep_src, _, _ = _run_cli(
                [
                    str(tests_dir),
                    "--src",
                    str(src_dir),
                    "--diff-only",
                    "--strict",
                    "--json",
                ]
            )
            self._assert_red(rc_src, rep_src, "TAD06", "W3-MonolithLifecycle")

            # --changed-files pointing inside --src must be accepted under union scoping!
            rc_cf, rep_cf, _, _ = _run_cli(
                [
                    str(tests_dir),
                    "--src",
                    str(src_dir),
                    "--diff-only",
                    "--changed-files",
                    str(src_dir / "handlers.py"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_red(rc_cf, rep_cf, "TAD06", "W3-MonolithLifecycle")

    def test_diff_only_span_intersection_untracked_rename_spaced_nonascii_zero_commit_and_skip_dirs(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1) Tracked AST span overlap + untracked file + pure git mv + spaced/non-ASCII + SKIP_DIRS.
            repo = root / "main_repo"
            repo.mkdir()
            _init_git_repo(repo)
            _write_text(
                repo / "tests" / "test_spans.py",
                """
                def test_untouched_bad():
                    x = 1

                def test_touched_bad():
                    y = 2
                    assert y == 2
                """,
            )
            _write_text(
                repo / "staging" / "helper_bad.py",
                "def test_moved_bad():\n    assert True\n",
            )
            _write_text(
                repo / "tests" / "test_my café.py",
                "def add(a, b):\n    return a + b\n\ndef test_ok():\n    assert add(2, 2) == 4\n",
            )
            _write_json(
                repo / "tests" / "pricing.cases.json",
                {"cases": [{"id": "c1", "input": 1, "expected": 2}]},
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Modify ONLY test_touched_bad (removing its assertion), leaving test_untouched_bad untouched.
            _write_text(
                repo / "tests" / "test_spans.py",
                """
                def test_untouched_bad():
                    x = 1

                def test_touched_bad():
                    y = 3
                """,
            )
            # Pure 100% git mv into tests/.
            _git(repo, "mv", "staging/helper_bad.py", "tests/test_moved_bad.py")
            # Edit spaced + non-ASCII test file to add TAD02 violation.
            _write_text(
                repo / "tests" / "test_my café.py",
                "def test_ok():\n    assert True\n",
            )
            # Edit pricing.cases.json to introduce a TAD04 duplicate ID violation under --diff-only.
            _write_json(
                repo / "tests" / "pricing.cases.json",
                {
                    "cases": [
                        {"id": "c1", "input": 1, "expected": 2},
                        {"id": "c1", "input": 2, "expected": 4},
                    ]
                },
            )
            # Add untracked violating file AND violating file inside SKIP_DIRS (node_modules).
            _write_text(
                repo / "tests" / "test_untracked.py",
                "def test_new_empty():\n    z = 9\n",
            )
            _write_text(
                repo / "tests" / "node_modules" / "test_ignored.py",
                "def test_ignored():\n    assert True\n",
            )

            rc, report, out, err = _run_cli(
                [str(repo / "tests"), "--diff-only", "--json"]
            )
            self.assertEqual(rc, 1, out + err)
            assert report is not None
            paths = [f["path"] for f in report["findings"]]
            joined = " ".join(paths)
            # Span intersection catches test_touched_bad (not test_untouched_bad).
            span_hits = [f for f in report["findings"] if "test_spans.py" in f["path"]]
            self.assertEqual(len(span_hits), 1)
            self.assertEqual(span_hits[0]["code"], "TAD01")
            self.assertIn("test_moved_bad.py", joined)
            self.assertIn("test_my café.py", joined)
            self.assertIn("pricing.cases.json", joined)
            self.assertIn("test_untracked.py", joined)
            self.assertNotIn("node_modules", joined)

            # 2) 0-commit git repo fallback (staged + unstaged + untracked).
            zrepo = root / "zero_repo"
            zrepo.mkdir()
            _init_git_repo(zrepo)
            _write_text(
                zrepo / "test_zero.py",
                "def test_zero():\n    assert True\n",
            )
            _git(zrepo, "add", "test_zero.py")
            rc_z, rep_z, _, _ = _run_cli([str(zrepo), "--diff-only", "--json"])
            self._assert_red(rc_z, rep_z, "TAD02", "W5-AgentHarness")

    def test_diff_only_invalid_base_ref_and_non_git_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            non_git = root / "no_git"
            _write_text(
                non_git / "test_ok.py",
                "def test_ok():\n    assert 1 + 1 == 2\n",
            )
            rc_ng, rep_ng, _, _ = _run_cli([str(non_git), "--diff-only", "--json"])
            self.assertEqual(rc_ng, 2)
            assert rep_ng is not None
            self.assertFalse(rep_ng["passed"])
            self.assertTrue(bool(rep_ng.get("error")))

            # Git repo with invalid non-HEAD --base-ref exits 2.
            grepo = root / "git_repo"
            grepo.mkdir()
            _init_git_repo(grepo)
            _write_text(
                grepo / "test_ok.py",
                "def test_ok():\n    assert 1 + 1 == 2\n",
            )
            _git(grepo, "add", "-A")
            _git(grepo, "commit", "-m", "init")
            rc_ref, rep_ref, _, _ = _run_cli(
                [
                    str(grepo),
                    "--diff-only",
                    "--base-ref",
                    "nonexistent-ref-xyz",
                    "--json",
                ]
            )
            self.assertEqual(rc_ref, 2)
            assert rep_ref is not None
            self.assertFalse(rep_ref["passed"])

            # --src outside git under --diff-only must also exit 2.
            rc_src_ng, rep_src_ng, _, _ = _run_cli(
                [
                    str(grepo),
                    "--src",
                    str(non_git),
                    "--diff-only",
                    "--json",
                ]
            )
            self.assertEqual(rc_src_ng, 2)
            assert rep_src_ng is not None
            self.assertFalse(rep_src_ng["passed"])


class TestFailClosedAndRobustness(_AuditAssertionMixin):
    """Fail-closed exit-2 contracts, structural corruption, symlink safety, and deep AST/JSON."""

    def test_json_argparse_missing_paths_and_changed_files_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests_dir = root / "tests"
            _write_text(
                tests_dir / "test_ok.py",
                "def add(a, b):\n    return a + b\n\ndef test_ok():\n    assert add(1, 1) == 2\n",
            )
            _write_text(
                tests_dir / "test_bad.py",
                "def test_bad():\n    assert True\n",
            )
            outside = _write_text(
                root / "outside.py",
                "def add(a, b):\n    return a + b\n\ndef test_out():\n    assert add(1, 1) == 2\n",
            )

            # Unknown CLI flag with --json -> exit 2 valid JSON.
            rc_u, rep_u, _, _ = _run_cli(["--bogus-flag", "--json"])
            self.assertEqual(rc_u, 2)
            assert rep_u is not None
            self.assertFalse(rep_u["passed"])
            self.assertEqual(rep_u["error"], "CLI_USAGE_ERROR")

            # Missing target, missing --manifest, missing --src -> exit 2.
            for args in (
                [str(root / "missing_dir"), "--json"],
                [str(tests_dir), "--manifest", str(root / "nope.json"), "--json"],
                [str(tests_dir), "--src", str(root / "nope_src"), "--json"],
            ):
                rc, rep, _, _ = _run_cli(args)
                self.assertEqual(rc, 2)
                assert rep is not None
                self.assertFalse(rep["passed"])

            # Empty/whitespace-only, missing, directory, and escaping --changed-files -> exit 2.
            for bad_cf in (
                "",
                "   ",
                ",",
                " , ",
                "does_not_exist.py",
                str(tests_dir),
                "../outside.py",
                str(outside),
            ):
                rc, rep, _, _ = _run_cli(
                    [str(tests_dir), "--changed-files", bad_cf, "--json"]
                )
                self.assertEqual(rc, 2, f"Expected exit 2 for --changed-files={bad_cf!r}")
                assert rep is not None
                self.assertFalse(rep["passed"])

            # Valid --changed-files scopes cleanly to test_ok.py (ignoring test_bad.py).
            rc_cf_ok, rep_cf_ok, _, _ = _run_cli(
                [str(tests_dir), "--changed-files", "test_ok.py", "--json"]
            )
            self._assert_green(rc_cf_ok, rep_cf_ok)

            # Text mode smoke check (no --json) on clean single file.
            rc_txt, _, stdout_txt, stderr_txt = _run_cli([str(tests_dir / "test_ok.py")])
            self.assertEqual(rc_txt, 0)
            self.assertTrue(stdout_txt.strip())
            self.assertEqual(stderr_txt, "")

    def test_non_utf8_syntax_error_nonfinite_and_structural_corruption_exit_2(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) Non-UTF-8 Python file -> exit 2, no traceback.
            bad_py = root / "test_bin.py"
            bad_py.write_bytes(b"\xff\xfe\x00def test_x(): pass\n")
            rc1, rep1, out1, err1 = _run_cli([str(bad_py), "--json"])
            self.assertEqual(rc1, 2, out1 + err1)
            self.assertNotIn("Traceback", out1 + err1)
            assert rep1 is not None
            self.assertFalse(rep1["passed"])

            # 2) SyntaxError and NUL byte in Python file -> exit 2.
            syn_py = _write_text(root / "test_syn.py", "def broken(:\n    pass\n")
            nul_py = root / "test_nul.py"
            nul_py.write_bytes(b"def test_ok():\x00\n    assert 1 == 2\n")
            for p in (syn_py, nul_py):
                rc, rep, out, err = _run_cli([str(p), "--json"])
                self.assertEqual(rc, 2, out + err)
                self.assertNotIn("Traceback", out + err)
                assert rep is not None
                self.assertFalse(rep["passed"])

            # 3) Non-finite JSON (NaN/Infinity) and structural corruption in manifest & cases.
            clean_test = _write_text(
                root / "clean" / "test_ok.py",
                "def add(a, b):\n    return a + b\n\ndef test_ok():\n    assert add(1, 1) == 2\n",
            )
            for token in ("NaN", "Infinity", "-Infinity"):
                bad_m = _write_text(
                    root / f"shape_{token}.json",
                    f'{{"unit": 10, "e2e": 1, "max_e2e_ratio": {token}}}',
                )
                rc, rep, out, err = _run_cli(
                    [str(clean_test), "--manifest", str(bad_m), "--json"]
                )
                self.assertEqual(rc, 2, out + err)
                self.assertNotIn("Traceback", out + err)
                assert rep is not None
                self.assertFalse(rep["passed"])

            # Structural corruption: wrong root type / wrong field type / bool for int.
            for idx, raw in enumerate(
                (
                    "[1, 2, 3]",
                    '{"unit": true, "e2e": 0}',
                    '{"unit": "ten", "e2e": 0}',
                )
            ):
                bad_m = _write_text(root / f"corrupt_{idx}.json", raw)
                rc, rep, out, err = _run_cli(
                    [str(clean_test), "--manifest", str(bad_m), "--json"]
                )
                self.assertEqual(rc, 2, out + err)
                self.assertNotIn("Traceback", out + err)
                assert rep is not None
                self.assertFalse(rep["passed"])

            # Structural corruption in *.cases.json (wrong root type / non-list cases).
            bad_cases_dir = root / "bad_cases"
            _write_text(bad_cases_dir / "bad.cases.json", '{"cases": 123}')
            rc_c, rep_c, out_c, err_c = _run_cli([str(bad_cases_dir), "--json"])
            self.assertEqual(rc_c, 2, out_c + err_c)
            self.assertNotIn("Traceback", out_c + err_c)
            assert rep_c is not None
            self.assertFalse(rep_c["passed"])

    def test_symlink_escape_and_deep_ast_json_recursion_safety(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = _write_text(
                root / "outside_bad.py",
                "def test_external():\n    assert True\n",
            )
            suite = root / "suite"
            _write_text(
                suite / "test_good.py",
                "def add(a, b):\n    return a + b\n\ndef test_ok():\n    assert add(2, 2) == 4\n",
            )
            os.symlink(outside, suite / "test_link.py")
            os.symlink(root / "does_not_exist.py", suite / "test_broken_link.py")
            rc, rep, out, err = _run_cli([str(suite), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self.assertNotIn("Traceback", out + err)
            self._assert_green(rc, rep)

            # Deeply nested AST expression must not raise RecursionError.
            deep_py = root / "test_deep.py"
            deep_py.write_text(
                "def test_deep():\n    val = "
                + " + ".join(["1"] * 1200)
                + "\n    assert val == 1200\n",
                encoding="utf-8",
            )
            rc_d, rep_d, out_d, err_d = _run_cli([str(deep_py), "--json"])
            self.assertIn(rc_d, (0, 2), out_d + err_d)
            self.assertNotIn("Traceback", out_d + err_d)
            assert rep_d is not None

            # Deeply nested JSON in *.cases.json must not raise unhandled RecursionError.
            deep_dir = root / "deep_cases"
            deep_dir.mkdir()
            (deep_dir / "deep.cases.json").write_text(
                '{"cases": [{"id": "c1", "input": '
                + '{"a":' * 1200
                + "1"
                + "}" * 1200
                + ', "expected": 1}]}',
                encoding="utf-8",
            )
            rc_dj, rep_dj, out_dj, err_dj = _run_cli([str(deep_dir), "--json"])
            self.assertIn(rc_dj, (0, 2), out_dj + err_dj)
            self.assertNotIn("Traceback", out_dj + err_dj)
            assert rep_dj is not None


class TestGate2HardeningRegressions(_AuditAssertionMixin):
    """Gate 2 P0/P1/P2 regression proofs for audit_test_architecture.py."""

    def test_p0_deep_expression_inside_assert_and_assert_equal_no_recursion_error(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            chain = "x" + " + 1" * 1200
            deep_py = root / "test_deep_tautology.py"
            deep_py.write_text(
                "import unittest\n\n"
                f"def test_deep_assert(x):\n    assert ({chain}) == ({chain})\n\n"
                "class TestDeepEq(unittest.TestCase):\n"
                f"    def test_deep_equal(self, x=1):\n        self.assertEqual({chain}, {chain})\n",
                encoding="utf-8",
            )
            rc, rep, out, err = _run_cli([str(deep_py), "--json"])
            self.assertNotIn("Traceback", out + err)
            self.assertNotIn("RecursionError", out + err)
            hits = self._assert_red(rc, rep, "TAD02", "W5-AgentHarness")
            self.assertEqual(len(hits), 2)

    def test_tad01_inherited_mixin_helper_passes_and_tautology_helper_caught(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Green: same-module inherited assertion helper mixin passes cleanly.
            mixin_py = _write_text(
                root / "test_mixin_green.py",
                """
                import unittest

                class _BaseAssertionMixin(unittest.TestCase):
                    def _assert_green(self, rc, payload):
                        self.assertEqual(rc, 0)
                        self.assertTrue(payload["ok"])

                class TestChild(_BaseAssertionMixin):
                    def test_uses_inherited_helper(self):
                        self._assert_green(0, {"ok": True})
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(mixin_py), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

            # Red: tautology-only helper caught by TAD02 AND caller caught by TAD01.
            fake_helper_py = _write_text(
                root / "test_tautology_helper.py",
                """
                def _assert_ok(x):
                    assert True

                def verify_same(x):
                    assert x == x

                def test_calls_fake_helper():
                    _assert_ok(1 + 2)

                def test_calls_reflexive_helper():
                    verify_same(3)
                """,
            )
            rc, rep, _, _ = _run_cli([str(fake_helper_py), "--json"])
            self.assertEqual(rc, 1)
            assert rep is not None
            tad01_hits = [f for f in rep["findings"] if f["code"] == "TAD01"]
            tad02_hits = [f for f in rep["findings"] if f["code"] == "TAD02"]
            self.assertEqual(len(tad01_hits), 2, f"Expected 2 TAD01 hits: {rep['findings']}")
            self.assertEqual(len(tad02_hits), 2, f"Expected 2 TAD02 hits: {rep['findings']}")

    def test_tad01_conditional_skips_and_xfail_do_not_exempt_assertion_free(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Red: conditional skips and xfail must NOT exempt assertion-free tests.
            bad = _write_text(
                root / "test_cond_skip_no_assert.py",
                """
                import os
                import unittest
                import pytest

                @unittest.skipIf(os.name == "nt", "ISSUE-123: only runs on posix systems")
                def test_skipif_no_assert():
                    val = len("abc")
                    _ = val

                @pytest.mark.skipif(os.name == "nt", reason="ISSUE-124: only runs on posix systems")
                def test_pytest_skipif_no_assert():
                    val = len("abc")
                    _ = val

                @pytest.mark.xfail(reason="ISSUE-125: awaiting upstream fix for parser")
                def test_xfail_no_assert():
                    val = len("abc")
                    _ = val

                def test_inline_cond_skip_no_assert():
                    if os.name == "nt":
                        pytest.skip("ISSUE-126: only runs on posix systems")
                    val = len("abc")
                    _ = val
                """,
            )
            rc, rep, _, _ = _run_cli([str(bad), "--json"])
            hits = self._assert_red(rc, rep, "TAD01", "W5-AgentHarness")
            self.assertEqual(len(hits), 4)

            # Green: unconditional ticketed skips still exempt cleanly.
            good = _write_text(
                root / "test_uncond_skip_ok.py",
                """
                import unittest
                import pytest

                @unittest.skip("ISSUE-127: unconditionally disabled pending refactor")
                def test_uncond_unittest_skip():
                    pass

                @pytest.mark.skip(reason="ISSUE-128: unconditionally disabled pending refactor")
                def test_uncond_pytest_skip():
                    pass
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(good), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_tad02_tad03_const_compare_and_starred_containers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Red 1: constant ast.Compare disabled bodies -> TAD03.
            bad_disabled = _write_text(
                root / "test_const_cmp_disabled.py",
                """
                def test_if_one_eq_zero(a, b):
                    if 1 == 0:
                        assert a == b

                def test_while_one_eq_zero(a, b):
                    while 1 == 0:
                        assert a == b

                def test_if_one_eq_one_return(a, b):
                    if 1 == 1:
                        return
                    assert a == b
                """,
            )
            rc1, rep1, _, _ = _run_cli([str(bad_disabled), "--json"])
            hits1 = self._assert_red(rc1, rep1, "TAD03", "W5-AgentHarness")
            self.assertEqual(len(hits1), 3)

            # Red 2: constant ast.Compare tautologies & non-empty starred list -> TAD02.
            bad_taut = _write_text(
                root / "test_const_cmp_taut.py",
                """
                import unittest

                def test_not_one_eq_zero():
                    assert not (1 == 0)

                def test_one_eq_one_or_x(x):
                    assert (1 == 1) or x

                def test_starred_with_non_starred(items):
                    assert [1, *items]

                class TestConstCmpUnittest(unittest.TestCase):
                    def test_assert_false_const_cmp(self):
                        self.assertFalse(1 == 0)

                    def test_assert_true_not_const_cmp(self):
                        self.assertTrue(not (1 == 0))
                """,
            )
            rc2, rep2, _, _ = _run_cli([str(bad_taut), "--json"])
            hits2 = self._assert_red(rc2, rep2, "TAD02", "W5-AgentHarness")
            self.assertEqual(len(hits2), 5)

            # Green: pure starred containers can be empty at runtime -> NOT tautological!
            starred_ok = _write_text(
                root / "test_starred_green.py",
                """
                def test_starred_containers(items):
                    assert [*items]
                    assert (*items,)
                    assert {*items}
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(starred_ok), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_tad06_src_my_app_and_app_domain_exempt_while_shell_caught(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            complex_io_body = textwrap.dedent(
                """
                def run_query(conn, a, b, c, d, e, f, g):
                    if a:
                        q = "SELECT 1"
                    elif b:
                        q = "SELECT 2"
                    elif c:
                        q = "SELECT 3"
                    elif d:
                        q = "SELECT 4"
                    elif e:
                        q = "SELECT 5"
                    elif f:
                        q = "SELECT 6"
                    elif g:
                        q = "SELECT 7"
                    else:
                        q = "SELECT 0"
                    return conn.execute(q)
                """
            ).lstrip("\n")

            tests_dir = root / "tests"
            _write_text(
                tests_dir / "test_ok.py",
                "def add(a, b):\n    return a + b\n\ndef test_ok():\n    assert add(1, 2) == 3\n",
            )

            # Green 1: --src my_app/ containing storage/repository.py MUST NOT false-positive.
            my_app = root / "my_app"
            _write_text(my_app / "storage" / "repository.py", complex_io_body)
            rc1, rep1, _, _ = _run_cli(
                [str(tests_dir), "--src", str(my_app), "--strict", "--json"]
            )
            self._assert_green(rc1, rep1)

            # Green 2: repo root containing app/domain/pricing.py MUST NOT false-positive.
            repo_app = root / "repo_app"
            _write_text(
                repo_app / "tests" / "test_ok.py",
                "def add(a, b):\n    return a + b\n\ndef test_ok():\n    assert add(1, 2) == 3\n",
            )
            _write_text(repo_app / "app" / "domain" / "pricing.py", complex_io_body)
            rc2, rep2, _, _ = _run_cli([str(repo_app), "--strict", "--json"])
            self._assert_green(rc2, rep2)

            # Red: app.py (stem == app) and views/orders.py (dir == views) ARE caught by TAD06.
            _write_text(my_app / "app.py", complex_io_body)
            _write_text(my_app / "views" / "orders.py", complex_io_body)
            rc3, rep3, _, _ = _run_cli(
                [str(tests_dir), "--src", str(my_app), "--strict", "--json"]
            )
            hits3 = self._assert_red(rc3, rep3, "TAD06", "W3-MonolithLifecycle")
            self.assertEqual(len(hits3), 2)
            paths3 = " ".join(h["path"] for h in hits3)
            self.assertIn("app.py", paths3)
            self.assertIn("views/orders.py", paths3)
            self.assertNotIn("storage/repository.py", paths3)

    def test_tad02_unittest_kwargs_tad03_lowercase_ticket_and_utf8_bom(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Red 1: unittest kwargs expr=, expr1=/expr2= caught by TAD02.
            kw_py = _write_text(
                root / "test_unittest_kwargs.py",
                """
                import unittest

                class TestKwargs(unittest.TestCase):
                    def test_is_not_none_kw(self):
                        self.assertIsNotNone(expr="always")

                    def test_is_none_kw(self):
                        self.assertIsNone(expr=None)

                    def test_is_self_kw(self):
                        x = object()
                        self.assertIs(expr1=x, expr2=x)
                """,
            )
            rc1, rep1, _, _ = _run_cli([str(kw_py), "--json"])
            hits1 = self._assert_red(rc1, rep1, "TAD02", "W5-AgentHarness")
            self.assertEqual(len(hits1), 3)

            # Red 2: lowercase "utf-8" and "python-3" rejected as ticket refs by TAD03.
            bad_tickets = _write_text(
                root / "test_bad_ticket_words.py",
                """
                import unittest

                def inc(n):
                    return n + 1

                @unittest.skip("broken on utf-8 encoding right now")
                def test_utf8_word():
                    assert inc(1) == 2

                @unittest.skip("fails on python-3 runtime in local sandbox")
                def test_python3_word():
                    assert inc(1) == 2
                """,
            )
            rc2, rep2, _, _ = _run_cli([str(bad_tickets), "--json"])
            hits2 = self._assert_red(rc2, rep2, "TAD03", "W5-AgentHarness")
            self.assertEqual(len(hits2), 2)

            # Green: valid PEP-263 UTF-8 BOM Python file parses and passes cleanly.
            bom_py = root / "test_bom_ok.py"
            bom_py.write_bytes(
                b"\xef\xbb\xbfdef inc(n):\n    return n + 1\n\n"
                b"def test_bom():\n    assert inc(2) == 3\n"
            )
            rc3, rep3, out3, err3 = _run_cli([str(bom_py), "--strict", "--json"])
            self.assertEqual(rc3, 0, out3 + err3)
            self._assert_green(rc3, rep3)


if __name__ == "__main__":
    unittest.main()
