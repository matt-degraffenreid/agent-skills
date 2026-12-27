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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_feature_toggles.py."""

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
    / "feature-toggle-lifecycle"
    / "scripts"
    / "check_feature_toggles.py"
)
FIXED_TODAY = "2026-07-01"
FINDING_KEYS = frozenset(
    {"severity", "code", "wall", "path", "message", "instruction"}
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_feature_toggles.py via python3 -B subprocess."""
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
    """Writes formatted JSON to path, creating parent directories."""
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
            "GIT_AUTHOR_NAME": "Toggle Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Toggle Tester",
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
    _git(repo, "config", "user.name", "Toggle Tester")
    _git(repo, "config", "commit.gpgsign", "false")


def _sample_manifest() -> dict[str, Any]:
    """Returns a valid toggles.json spanning all 4 Fowler categories."""
    return {
        "router_paths": ["src/toggles"],
        "domain_paths": ["src/domain"],
        "toggles": [
            {
                "key": "checkout_v2",
                "category": "release",
                "owner": "checkout-team@example.com",
                "status": "active",
                "created_on": "2026-05-01",
                "expires_on": FIXED_TODAY,
                "default_value": False,
                "dual_state_tests": [
                    "tests/test_checkout.py::test_checkout_v2_dual_state",
                    "tests/test_checkout.py::CheckoutToggleTests::test_class_dual",
                ],
            },
            {
                "key": "pricing_ab",
                "category": "experiment",
                "owner": "growth@example.com",
                "status": "active",
                "created_on": "2026-06-01",
                "expires_on": "2026-08-15",
                "default_value": False,
            },
            {
                "key": "kill_recommendations",
                "category": "ops",
                "owner": "sre@example.com",
                "status": "permanent",
                "default_value": False,
            },
            {
                "key": "beta_dashboard",
                "category": "permission",
                "owner": "product@example.com",
                "status": "permanent",
                "default_value": False,
            },
            {
                "key": "legacy_cart_v1",
                "category": "release",
                "owner": "checkout-team@example.com",
                "status": "retired",
                "created_on": "2025-01-01",
                "expires_on": "2025-06-01",
                "default_value": False,
            },
        ],
    }


def _populate_clean_repo(repo: Path) -> Path:
    """Creates a clean repository satisfying FTG01-FTG06 and false-positive guards."""
    _write_json(repo / "toggles.json", _sample_manifest())
    _write_text(
        repo / "src" / "toggles" / "router.py",
        (
            "import os\n\n"
            "TOGGLE_METADATA = {'checkout_v2': 'checkout-team@example.com'}\n\n"
            "class FeatureToggleRouter:\n"
            "    def __init__(self, overrides: dict[str, bool] | None = None) -> None:\n"
            "        self._overrides = overrides or {}\n"
            "        self._raw = os.environ.get('FEATURE_CHECKOUT_V2', 'false')\n\n"
            "    def is_enabled(self, key: str) -> bool:\n"
            "        return bool(self._overrides.get(key, False))\n\n"
            "    def owner_for(self, key: str) -> str:\n"
            "        _ = TOGGLE_METADATA.get('owner')\n"
            "        return TOGGLE_METADATA.get(key, 'unknown')\n\n"
            "    def choose_strategy(self):\n"
            "        if self.is_enabled('checkout_v2'):\n"
            "            return 'v2'\n"
            "        elif self.is_enabled('pricing_ab'):\n"
            "            return 'ab'\n"
            "        elif self.is_enabled('beta_dashboard'):\n"
            "            return 'beta'\n"
            "        return 'legacy'\n\n"
            "    def nested_def_scope_reset(self) -> int:\n"
            "        if self.is_enabled('checkout_v2'):\n"
            "            def inner_helper() -> int:\n"
            "                if self.is_enabled('kill_recommendations'):\n"
            "                    return 2\n"
            "                return 1\n"
            "            return inner_helper()\n"
            "        return 0\n"
        ),
    )
    _write_text(
        repo / "src" / "domain" / "pricing.py",
        (
            "from collections.abc import Callable\n"
            "import os\n\n"
            "SETTINGS = {'currency': 'USD'}\n\n"
            "def compute_total(\n"
            "    items: list[int],\n"
            "    discount_strategy: Callable[[int], int],\n"
            "    tier: str = 'standard',\n"
            ") -> int:\n"
            "    subtotal = sum(items)\n"
            "    _ = os.environ.get('DATABASE_URL', 'sqlite:///:memory:')\n"
            "    currency = SETTINGS.get('currency', 'USD')\n"
            "    if subtotal > 100:\n"
            "        if tier == 'vip' and currency == 'USD':\n"
            "            return discount_strategy(subtotal)\n"
            "    return subtotal\n"
        ),
    )
    _write_text(
        repo / "tests" / "test_checkout.py",
        (
            "import unittest\n\n"
            "def test_checkout_v2_dual_state() -> None:\n"
            "    for state in (True, False):\n"
            "        flags = {'checkout_v2': state}\n"
            "        assert isinstance(flags['checkout_v2'], bool)\n\n"
            "class CheckoutToggleTests(unittest.TestCase):\n"
            "    def test_class_dual(self) -> None:\n"
            "        self.assertNotEqual({'checkout_v2': True}, {'checkout_v2': False})\n"
        ),
    )
    _write_text(
        repo / "tests" / "test_pricing.py",
        (
            "def test_pricing_ab_both_states() -> None:\n"
            "    on_cfg = {'pricing_ab': True}\n"
            "    off_cfg = {'pricing_ab': False}\n"
            "    unregistered_test_only = {'test_only_flag': True}\n"
            "    assert on_cfg != off_cfg and unregistered_test_only\n"
        ),
    )
    return repo


class _FeatureToggleAssertionMixin(unittest.TestCase):
    """Shared black-box JSON contract assertions for check_feature_toggles.py."""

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
        self.assertEqual(report["tool"], "check_feature_toggles")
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
        self.assertEqual(report["tool"], "check_feature_toggles")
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
        self.assertEqual(report["tool"], "check_feature_toggles")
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
        error_code: str,
        out: str,
        err: str,
    ) -> None:
        self.assertEqual(rc, 2, f"Expected exit 2 ({error_code}), out={out!r} err={err!r}")
        self.assertNotIn("Traceback", out + err)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_feature_toggles")
        self.assertFalse(report["passed"])
        self.assertEqual(report["error"], error_code)
        self.assertTrue(str(report.get("message", "")).strip())
        self.assertTrue(str(report.get("instruction", "")).strip())


class CheckFeatureTogglesTests(_FeatureToggleAssertionMixin):
    """Acceptance, Red->Green mutation, diff-only, and fail-closed tests."""

    def test_clean_repo_all_categories_false_positive_guards_and_no_manifest(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            rc, rep, out, err = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc, rep, context=out + err)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("toggles.json", rep["checked_files"])
            self.assertIn("src/domain/pricing.py", rep["checked_files"])

            # Text mode passes cleanly without traceback.
            rc_txt, _, out_txt, err_txt = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict"]
            )
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertNotIn("Traceback", out_txt + err_txt)

            # Explicit --tests directory pointing to custom tests location passes.
            custom_tests = repo / "custom_suite"
            _write_text(
                custom_tests / "test_alt_pricing.py",
                (
                    "def test_pricing_custom() -> None:\n"
                    "    assert ({'pricing_ab': True}, {'pricing_ab': False})\n"
                ),
            )
            (repo / "tests" / "test_pricing.py").unlink()
            rc_ct, rep_ct, out_ct, err_ct = _run_cli(
                [
                    str(repo),
                    "--today",
                    FIXED_TODAY,
                    "--tests",
                    str(custom_tests),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_ct, rep_ct, context=out_ct + err_ct)

            # UTF-8 BOM Python file parses cleanly without SYNTAX_ERROR.
            (repo / "src" / "domain" / "bom_clean.py").write_bytes(
                "\ufeffdef pure_add(a: int, b: int) -> int:\n    return a + b\n".encode("utf-8")
            )
            rc_bom, rep_bom, _, _ = _run_cli(
                [
                    str(repo),
                    "--today",
                    FIXED_TODAY,
                    "--tests",
                    str(custom_tests),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_bom, rep_bom)

            # No-manifest mode skips manifest-only rules and runs AST checks cleanly.
            (repo / "toggles.json").unlink()
            rc_nm, rep_nm, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_nm, rep_nm)

            # Zero bytecode artifacts created inside target repo.
            self.assertEqual(list(repo.rglob("__pycache__")), [])
            self.assertEqual(list(repo.rglob("*.pyc")), [])

    def test_ftg01_expiry_owner_duplicate_and_status_red_to_green(self) -> None:
        base_toggle = {
            "key": "checkout_v2",
            "category": "release",
            "owner": "checkout-team@example.com",
            "status": "active",
            "created_on": "2026-05-01",
            "expires_on": "2026-07-01",
            "default_value": False,
            "dual_state_tests": ["tests/test_checkout.py::test_checkout_v2_dual_state"],
        }
        broken_cases: list[tuple[str, list[dict[str, Any]]]] = [
            ("expired_release", [{**base_toggle, "expires_on": "2026-06-30"}]),
            (
                "expired_ops_with_expires_on",
                [
                    {
                        "key": "ops_throttle",
                        "category": "ops",
                        "owner": "sre@example.com",
                        "status": "active",
                        "expires_on": "2026-06-30",
                        "default_value": False,
                    }
                ],
            ),
            (
                "missing_expires_on_release",
                [{k: v for k, v in base_toggle.items() if k != "expires_on"}],
            ),
            (
                "missing_expires_on_experiment",
                [
                    {
                        k: v
                        for k, v in {**base_toggle, "category": "experiment"}.items()
                        if k != "expires_on"
                    }
                ],
            ),
            (
                "malformed_expires_on_basic_iso",
                [{**base_toggle, "expires_on": "20260701"}],
            ),
            ("missing_owner", [{**base_toggle, "owner": "   "}]),
            ("empty_key", [{**base_toggle, "key": ""}]),
            ("duplicate_key", [base_toggle, copy.deepcopy(base_toggle)]),
            ("invalid_status", [{**base_toggle, "status": "enabled"}]),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            for label, toggles in broken_cases:
                with self.subTest(case=label):
                    _write_json(repo / "toggles.json", {"toggles": toggles})
                    rc, rep, _, _ = _run_cli(
                        [str(repo), "--today", FIXED_TODAY, "--json"]
                    )
                    self._assert_red(rc, rep, "FTG01", "W2-Parity")

            # Green: restore clean manifest (expires_on == today passes).
            _write_json(repo / "toggles.json", _sample_manifest())
            rc_ok, rep_ok, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_ftg02_unregistered_and_retired_flag_references_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            bad_router = repo / "src" / "toggles" / "bad_calls.py"
            _write_text(
                bad_router,
                (
                    "class ToggleClient:\n"
                    "    def __init__(self, flags: dict[str, bool]) -> None:\n"
                    "        self.flags = flags\n"
                    "        self._toggles = flags\n\n"
                    "    def probe(self, feature_flags: dict[str, bool], generic_cfg: dict[str, str]) -> bool:\n"
                    "        _ = generic_cfg.get('not_a_flag_key')\n"
                    "        a = is_enabled('ghost_positional')\n"
                    "        b = get_flag(flag_key='ghost_kwarg')\n"
                    "        c = self.flags.get('legacy_cart_v1', False)\n"
                    "        d = self._toggles['ghost_attr_sub']\n"
                    "        e = feature_flags['ghost_local_sub']\n"
                    "        return bool(a or b or c or d or e)\n"
                ),
            )
            rc, rep, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            hits = self._assert_red(rc, rep, "FTG02", "W1-Contract")
            messages = " ".join(h["message"] for h in hits)
            for expected_key in (
                "ghost_positional",
                "ghost_kwarg",
                "legacy_cart_v1",
                "ghost_attr_sub",
                "ghost_local_sub",
            ):
                self.assertIn(expected_key, messages)
            self.assertNotIn("not_a_flag_key", messages)
            self.assertNotIn("test_only_flag", messages)

            # Green: replace with registered active keys only.
            _write_text(
                bad_router,
                (
                    "class ToggleClient:\n"
                    "    def __init__(self, flags: dict[str, bool]) -> None:\n"
                    "        self.flags = flags\n\n"
                    "    def probe(self, generic_cfg: dict[str, str]) -> bool:\n"
                    "        _ = generic_cfg.get('not_a_flag_key')\n"
                    "        return bool(self.flags.get('checkout_v2', False))\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_ftg03_domain_flag_sprawl_strict_and_single_file_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            domain_file = repo / "src" / "domain" / "billing.py"
            _write_text(
                domain_file,
                (
                    "import os\n"
                    "import ldclient\n\n"
                    "FLAGS = {'checkout_v2': False}\n\n"
                    "def bill_customer(amount: int) -> int:\n"
                    "    if os.environ['FEATURE_BILLING_V2'] == '1':\n"
                    "        return amount\n"
                    "    if os.getenv('FLAG_TAX_V2') == '1':\n"
                    "        return amount + 1\n"
                    "    if FLAGS['checkout_v2']:\n"
                    "        return amount + 2\n"
                    "    return amount\n"
                ),
            )
            # Without --strict: FTG03 is WARNING (exit 0).
            rc_w, rep_w, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            hits_w = self._assert_warning(rc_w, rep_w, "FTG03", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits_w), 4)

            # With --strict: promoted to ERROR (exit 1).
            rc_s, rep_s, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_red(rc_s, rep_s, "FTG03", "W3-MonolithLifecycle")

            # Single-file target still classifies src/domain/billing.py as a domain module!
            rc_sf, rep_sf, _, _ = _run_cli(
                [str(domain_file), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_red(rc_sf, rep_sf, "FTG03", "W3-MonolithLifecycle")

            # Exempt non-domain wiring/cli module passes cleanly.
            _write_text(
                repo / "src" / "wiring" / "bootstrap.py",
                (
                    "import os\n"
                    "def read_boot_flag() -> bool:\n"
                    "    return os.getenv('FEATURE_BOOT_SAFE') == '1'\n"
                ),
            )
            # Refactor domain file to pure Strategy DI -> Green.
            _write_text(
                domain_file,
                (
                    "def bill_customer(amount: int, strategy) -> int:\n"
                    "    return strategy(amount)\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_ftg04_nested_flags_else_if_and_compound_condition_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            target = repo / "src" / "toggles" / "matrix.py"

            variants = {
                "nested_if_body": (
                    "def route(router) -> str:\n"
                    "    if router.is_enabled('checkout_v2'):\n"
                    "        if router.is_enabled('pricing_ab'):\n"
                    "            return 'both'\n"
                    "    return 'none'\n"
                ),
                "nested_explicit_else_if": (
                    "def route(router) -> str:\n"
                    "    if router.is_enabled('checkout_v2'):\n"
                    "        return 'v2'\n"
                    "    else:\n"
                    "        if router.is_enabled('pricing_ab'):\n"
                    "            return 'ab'\n"
                    "    return 'none'\n"
                ),
                "local_var_flag_nested": (
                    "def route(router, FLAG_SPECIAL: bool) -> str:\n"
                    "    use_v2 = router.is_enabled('checkout_v2')\n"
                    "    if use_v2:\n"
                    "        if FLAG_SPECIAL:\n"
                    "            return 'combo'\n"
                    "    return 'none'\n"
                ),
                "three_flags_in_one_if": (
                    "def route(router) -> str:\n"
                    "    if (\n"
                    "        router.is_enabled('checkout_v2')\n"
                    "        and router.is_enabled('pricing_ab')\n"
                    "        and router.is_enabled('beta_dashboard')\n"
                    "    ):\n"
                    "        return 'triple'\n"
                    "    return 'none'\n"
                ),
            }
            for label, code in variants.items():
                with self.subTest(variant=label):
                    _write_text(target, code)
                    rc, rep, _, _ = _run_cli(
                        [str(repo), "--today", FIXED_TODAY, "--json"]
                    )
                    self._assert_red(rc, rep, "FTG04", "W3-MonolithLifecycle")

            # Green: clean elif chain + 2-flag condition + nested def reset.
            _write_text(
                target,
                (
                    "def route(router) -> str:\n"
                    "    if router.is_enabled('checkout_v2') and router.is_enabled('pricing_ab'):\n"
                    "        return 'pair'\n"
                    "    elif router.is_enabled('beta_dashboard'):\n"
                    "        return 'beta'\n"
                    "    return 'legacy'\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_ftg05_dual_state_verification_manifest_and_fallback_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # Red 1: broken explicit dual_state_tests refs (missing file, missing fn, missing method, escape).
            bad_refs = [
                ["tests/nonexistent.py"],
                ["tests/test_checkout.py::missing_fn"],
                ["tests/test_checkout.py::CheckoutToggleTests::missing_method"],
                ["../outside_test.py"],
            ]
            for refs in bad_refs:
                with self.subTest(bad_refs=refs):
                    manifest = _sample_manifest()
                    manifest["toggles"][0]["dual_state_tests"] = refs
                    _write_json(repo / "toggles.json", manifest)
                    rc_w, rep_w, _, _ = _run_cli(
                        [str(repo), "--today", FIXED_TODAY, "--json"]
                    )
                    self._assert_warning(rc_w, rep_w, "FTG05", "W5-AgentHarness")
                    rc_s, rep_s, _, _ = _run_cli(
                        [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
                    )
                    self._assert_red(rc_s, rep_s, "FTG05", "W5-AgentHarness")

            # Red 2: fallback test file only verifies True (unrelated False elsewhere must NOT fool FTG05).
            _write_json(repo / "toggles.json", _sample_manifest())
            _write_text(
                repo / "tests" / "test_pricing.py",
                (
                    "def test_pricing_on_only() -> None:\n"
                    "    cfg = {'pricing_ab': True}\n"
                    "    unrelated_flag = False\n"
                    "    assert cfg['pricing_ab'] and not unrelated_flag\n"
                ),
            )
            rc_fb, rep_fb, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_red(rc_fb, rep_fb, "FTG05", "W5-AgentHarness")

            # Green: loop over (True, False) paired with key passes fallback!
            _write_text(
                repo / "tests" / "test_pricing.py",
                (
                    "def test_pricing_loop_both_states() -> None:\n"
                    "    for enabled in (True, False):\n"
                    "        cfg = {'pricing_ab': enabled}\n"
                    "        assert isinstance(cfg['pricing_ab'], bool)\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_ftg06_taxonomy_longevity_dates_and_safe_default_red_to_green(
        self,
    ) -> None:
        base_toggle = {
            "key": "checkout_v2",
            "category": "release",
            "owner": "checkout-team@example.com",
            "status": "active",
            "created_on": "2026-05-01",
            "expires_on": "2026-07-15",
            "default_value": False,
            "dual_state_tests": ["tests/test_checkout.py::test_checkout_v2_dual_state"],
        }
        broken_cases: list[tuple[str, dict[str, Any]]] = [
            ("invalid_category", {**base_toggle, "category": "temporary"}),
            ("missing_category", {k: v for k, v in base_toggle.items() if k != "category"}),
            ("inverted_dates", {**base_toggle, "created_on": "2026-07-20", "expires_on": "2026-07-10"}),
            ("permanent_status_release", {**base_toggle, "status": "permanent"}),
            ("permanent_flag_experiment", {**base_toggle, "category": "experiment", "permanent": True}),
            ("span_over_180_days", {**base_toggle, "created_on": "2026-01-01", "expires_on": "2026-09-01"}),
            (
                "horizon_over_180_days_no_created_on",
                {
                    **{k: v for k, v in base_toggle.items() if k != "created_on"},
                    "expires_on": "2027-02-01",
                },
            ),
            ("missing_default_value", {k: v for k, v in base_toggle.items() if k != "default_value"}),
            ("int_default_value_not_bool", {**base_toggle, "default_value": 0}),
            ("true_default_without_rollback_safe", {**base_toggle, "default_value": True}),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            for label, toggle in broken_cases:
                with self.subTest(case=label):
                    _write_json(repo / "toggles.json", {"toggles": [toggle]})
                    rc, rep, _, _ = _run_cli(
                        [str(repo), "--today", FIXED_TODAY, "--json"]
                    )
                    self._assert_red(rc, rep, "FTG06", "W2-Parity")

            # Green: default_value=True WITH explicit rollback_safe=True passes!
            clean_manifest = _sample_manifest()
            clean_manifest["toggles"][0] = {
                **base_toggle,
                "default_value": True,
                "rollback_safe": True,
            }
            _write_json(repo / "toggles.json", clean_manifest)
            rc_ok, rep_ok, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_diff_only_and_changed_files_git_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) Non-git dir under --diff-only -> exit 2 NOT_A_GIT_REPO (JSON + text).
            non_git = _populate_clean_repo(root / "non_git")
            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [str(non_git), "--today", FIXED_TODAY, "--diff-only", "--json"]
            )
            self._assert_fatal(rc_ng, rep_ng, "NOT_A_GIT_REPO", out_ng, err_ng)
            rc_ngt, _, out_ngt, err_ngt = _run_cli(
                [str(non_git), "--today", FIXED_TODAY, "--diff-only"]
            )
            self.assertEqual(rc_ngt, 2)
            self.assertNotIn("Traceback", out_ngt + err_ngt)

            # 2) Zero-commit git repo catches unstaged/untracked violations under --diff-only.
            repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(repo)
            legacy_dom = repo / "src" / "domain" / "legacy.py"
            _write_text(
                legacy_dom,
                (
                    "import os\n\n"
                    "def brownfield() -> bool:\n"
                    "    return os.getenv('FEATURE_OLD_SPRAWL') == '1'\n\n"
                    "def clean_helper(x: int) -> int:\n"
                    "    return x + 1\n"
                ),
            )
            rc_zc, rep_zc, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_zc, rep_zc, "FTG03", "W3-MonolithLifecycle")
            assert rep_zc is not None
            self.assertTrue(rep_zc["diff_only"])

            # 3) Commit brownfield baseline; edit only unrelated clean line -> PASS (hunk intersection).
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline")
            _write_text(
                legacy_dom,
                (
                    "import os\n\n"
                    "def brownfield() -> bool:\n"
                    "    return os.getenv('FEATURE_OLD_SPRAWL') == '1'\n\n"
                    "def clean_helper(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            rc_un, rep_un, out_un, err_un = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_un, rep_un, context=out_un + err_un)

            # 4) Touching the violating line in src/domain/legacy.py IS caught (and single-file target works!).
            _write_text(
                legacy_dom,
                (
                    "import os\n\n"
                    "def brownfield() -> bool:\n"
                    "    return os.getenv('FEATURE_TOUCHED_SPRAWL') == '1'\n\n"
                    "def clean_helper(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            rc_tr, rep_tr, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_tr, rep_tr, "FTG03", "W3-MonolithLifecycle")

            rc_sf, rep_sf, _, _ = _run_cli(
                [str(legacy_dom), "--today", FIXED_TODAY, "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_sf, rep_sf, "FTG03", "W3-MonolithLifecycle")

            # Restore legacy_dom; add untracked violating file -> caught by tracked+untracked union!
            _git(repo, "checkout", "--", "src/domain/legacy.py")
            untracked = repo / "src" / "domain" / "new_feature.py"
            _write_text(
                untracked,
                "import os\ndef f(): return os.environ['FLAG_UNTRACKED']\n",
            )
            rc_ut, rep_ut, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ut, rep_ut, "FTG03", "W3-MonolithLifecycle")
            untracked.unlink()

            # Pure git mv rename into domain/ is audited as full-file under --diff-only!
            _git(repo, "mv", "src/domain/legacy.py", "src/domain/legacy_renamed.py")
            rc_mv, rep_mv, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_mv, rep_mv, "FTG03", "W3-MonolithLifecycle")
            _git(repo, "mv", "src/domain/legacy_renamed.py", "src/domain/legacy.py")

            # Manifest-wide FTG01 still fires under --diff-only even when toggles.json is unchanged!
            rc_mw, rep_mw, _, _ = _run_cli(
                [str(repo), "--today", "2026-07-02", "--diff-only", "--json"]
            )
            self._assert_red(rc_mw, rep_mw, "FTG01", "W2-Parity")

            # 5) Invalid --base-ref -> exit 2 INVALID_BASE_REF.
            rc_br, rep_br, out_br, err_br = _run_cli(
                [
                    str(repo),
                    "--today",
                    FIXED_TODAY,
                    "--diff-only",
                    "--base-ref",
                    "no_such_ref_999",
                    "--json",
                ]
            )
            self._assert_fatal(rc_br, rep_br, "INVALID_BASE_REF", out_br, err_br)

            # 6) --changed-files valid vs escaping/missing/dir.
            rc_cf, rep_cf, _, _ = _run_cli(
                [
                    str(repo),
                    "--today",
                    FIXED_TODAY,
                    "--changed-files",
                    "src/domain/legacy.py",
                    "--strict",
                    "--json",
                ]
            )
            self._assert_red(rc_cf, rep_cf, "FTG03", "W3-MonolithLifecycle")

            outside_py = _write_text(root / "outside.py", "x = 1\n")
            for bad_cf in ("", "missing.py", "src/domain", str(outside_py)):
                with self.subTest(bad_changed_files=bad_cf):
                    rc_bcf, rep_bcf, out_bcf, err_bcf = _run_cli(
                        [
                            str(repo),
                            "--today",
                            FIXED_TODAY,
                            "--changed-files",
                            bad_cf,
                            "--json",
                        ]
                    )
                    self._assert_fatal(
                        rc_bcf, rep_bcf, "INVALID_CHANGED_FILES", out_bcf, err_bcf
                    )

    def test_fail_closed_exit_2_cli_dates_json_manifest_syntax_utf8_symlinks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) JSON-aware CLI usage error.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal(rc_u, rep_u, "CLI_USAGE_ERROR", out_u, err_u)

            # 2) Invalid --today formats (Python 3.11+ basic/week-date traps + bad calendar date).
            for bad_date in ("20260701", "2026-W27-1", "2026-02-30", "yesterday"):
                with self.subTest(bad_today=bad_date):
                    rc_d, rep_d, out_d, err_d = _run_cli(
                        [str(repo), "--today", bad_date, "--json"]
                    )
                    self._assert_fatal(rc_d, rep_d, "INVALID_DATE", out_d, err_d)

            # 3) Missing path / explicit --manifest / explicit --tests.
            rc_mp, rep_mp, out_mp, err_mp = _run_cli(
                [str(root / "does_not_exist"), "--today", FIXED_TODAY, "--json"]
            )
            self._assert_fatal(rc_mp, rep_mp, "PATH_NOT_FOUND", out_mp, err_mp)

            rc_mm, rep_mm, out_mm, err_mm = _run_cli(
                [
                    str(repo),
                    "--manifest",
                    str(repo / "missing_toggles.json"),
                    "--today",
                    FIXED_TODAY,
                    "--json",
                ]
            )
            self._assert_fatal(rc_mm, rep_mm, "PATH_NOT_FOUND", out_mm, err_mm)

            rc_mt, rep_mt, out_mt, err_mt = _run_cli(
                [
                    str(repo),
                    "--tests",
                    str(repo / "missing_tests"),
                    "--today",
                    FIXED_TODAY,
                    "--json",
                ]
            )
            self._assert_fatal(rc_mt, rep_mt, "PATH_NOT_FOUND", out_mt, err_mt)

            # 4) Strict RFC-8259 JSON (NaN, Infinity) -> INVALID_JSON.
            for bad_json in ('{"toggles": [], "x": NaN}', '{"toggles": [], "x": Infinity}'):
                _write_text(repo / "toggles.json", bad_json)
                rc_j, rep_j, out_j, err_j = _run_cli(
                    [str(repo), "--today", FIXED_TODAY, "--json"]
                )
                self._assert_fatal(rc_j, rep_j, "INVALID_JSON", out_j, err_j)

            # 5) Malformed manifest containers -> INVALID_MANIFEST.
            for bad_manifest in (
                [],
                {"toggles": {}},
                {"toggles": ["not-an-object"]},
                {"toggles": [], "router_paths": "src/toggles"},
                {"toggles": [], "domain_paths": [True]},
            ):
                _write_json(repo / "toggles.json", bad_manifest)
                rc_im, rep_im, out_im, err_im = _run_cli(
                    [str(repo), "--today", FIXED_TODAY, "--json"]
                )
                self._assert_fatal(rc_im, rep_im, "INVALID_MANIFEST", out_im, err_im)

            # 6) Non-UTF-8 manifest -> READ_ERROR.
            (repo / "toggles.json").write_bytes(b"\xff\xfe\x00")
            rc_ru, rep_ru, out_ru, err_ru = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            self._assert_fatal(rc_ru, rep_ru, "READ_ERROR", out_ru, err_ru)
            _write_json(repo / "toggles.json", _sample_manifest())

            # 7) SyntaxError and non-UTF-8 Python source -> SYNTAX_ERROR / READ_ERROR.
            broken_py = _write_text(repo / "src" / "broken.py", "def oops(:\n")
            rc_sy, rep_sy, out_sy, err_sy = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            self._assert_fatal(rc_sy, rep_sy, "SYNTAX_ERROR", out_sy, err_sy)
            broken_py.write_bytes(b"\x80\x81\x82")
            rc_pyu, rep_pyu, out_pyu, err_pyu = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            self._assert_fatal(rc_pyu, rep_pyu, "READ_ERROR", out_pyu, err_pyu)
            broken_py.unlink()

            # Deeply nested AST expression must not crash with unhandled RecursionError.
            deep_py = _write_text(
                repo / "src" / "deep_expr.py",
                "val = " + " + ".join(["x"] * 1200) + "\n",
            )
            rc_dp, rep_dp, out_dp, err_dp = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            self.assertIn(rc_dp, (0, 2), out_dp + err_dp)
            self.assertNotIn("Traceback", out_dp + err_dp)
            self.assertIsNotNone(rep_dp)
            deep_py.unlink()

            # 8) Auto-discovered & explicit manifest symlink escape -> SYMLINK_ESCAPE.
            ext_manifest = _write_json(root / "ext_toggles.json", _sample_manifest())
            (repo / "toggles.json").unlink()
            os.symlink(ext_manifest, repo / "toggles.json")
            rc_se1, rep_se1, out_se1, err_se1 = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            self._assert_fatal(rc_se1, rep_se1, "SYMLINK_ESCAPE", out_se1, err_se1)

            rc_se2, rep_se2, out_se2, err_se2 = _run_cli(
                [
                    str(repo),
                    "--manifest",
                    str(repo / "toggles.json"),
                    "--today",
                    FIXED_TODAY,
                    "--json",
                ]
            )
            self._assert_fatal(rc_se2, rep_se2, "SYMLINK_ESCAPE", out_se2, err_se2)

    def test_r2_m1_1_relative_manifest_and_tests_resolved_against_target_root(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")
            other_cwd = root / "unrelated_cwd"
            other_cwd.mkdir()

            # Green 1: relative --manifest and --tests resolve against repo root even when CWD differs
            # AND even when CWD has colliding ./toggles.json (expired) and ./tests/ (missing dual-state)!
            _write_json(
                other_cwd / "toggles.json",
                {
                    "toggles": [
                        {
                            "key": "decoy_expired",
                            "category": "release",
                            "owner": "decoy@example.com",
                            "status": "active",
                            "expires_on": "2020-01-01",
                            "default_value": False,
                        }
                    ]
                },
            )
            _write_text(
                other_cwd / "tests" / "test_decoy.py",
                "def test_decoy() -> None:\n    assert 1 == 1\n",
            )
            rc, rep, out, err = _run_cli(
                [
                    str(repo),
                    "--manifest",
                    "toggles.json",
                    "--tests",
                    "tests",
                    "--today",
                    FIXED_TODAY,
                    "--strict",
                    "--json",
                ],
                cwd=other_cwd,
            )
            self._assert_green(rc, rep, context=out + err)

            # Green 2: CWD sibling fallback when auditing <sibling_repo>/src with relative --manifest/--tests
            # (where <sibling_repo>/src has neither toggles.json nor tests/, so CWD sibling files resolve).
            sib_repo = root / "sibling_repo"
            _write_json(
                sib_repo / "toggles.json",
                {
                    "domain_paths": ["domain"],
                    "toggles": [
                        {
                            "key": "pricing_ab",
                            "category": "experiment",
                            "owner": "growth@example.com",
                            "status": "active",
                            "created_on": "2026-06-01",
                            "expires_on": "2026-08-15",
                            "default_value": False,
                        }
                    ],
                },
            )
            _write_text(
                sib_repo / "src" / "domain" / "app.py",
                "def compute(x: int) -> int:\n    return x + 1\n",
            )
            _write_text(
                sib_repo / "tests" / "test_pricing.py",
                (
                    "def test_pricing_both() -> None:\n"
                    "    assert ({'pricing_ab': True}, {'pricing_ab': False})\n"
                ),
            )
            # Without --tests, src/ has no tests -> FTG05 fires; with --tests tests from cwd=sib_repo -> Green!
            rc_fb_red, rep_fb_red, _, _ = _run_cli(
                [
                    str(sib_repo / "src"),
                    "--manifest",
                    "toggles.json",
                    "--today",
                    FIXED_TODAY,
                    "--strict",
                    "--json",
                ],
                cwd=sib_repo,
            )
            self._assert_red(rc_fb_red, rep_fb_red, "FTG05", "W5-AgentHarness")

            rc_fb, rep_fb, out_fb, err_fb = _run_cli(
                [
                    str(sib_repo / "src"),
                    "--manifest",
                    "toggles.json",
                    "--tests",
                    "tests",
                    "--today",
                    FIXED_TODAY,
                    "--strict",
                    "--json",
                ],
                cwd=sib_repo,
            )
            self._assert_green(rc_fb, rep_fb, context=out_fb + err_fb)

            # Red (exit 2): missing relative --manifest / --tests fail closed with PATH_NOT_FOUND.
            rc_mm, rep_mm, out_mm, err_mm = _run_cli(
                [
                    str(repo),
                    "--manifest",
                    "missing_toggles.json",
                    "--today",
                    FIXED_TODAY,
                    "--json",
                ],
                cwd=other_cwd,
            )
            self._assert_fatal(rc_mm, rep_mm, "PATH_NOT_FOUND", out_mm, err_mm)

            rc_mt, rep_mt, out_mt, err_mt = _run_cli(
                [
                    str(repo),
                    "--tests",
                    "missing_tests_dir",
                    "--today",
                    FIXED_TODAY,
                    "--json",
                ],
                cwd=other_cwd,
            )
            self._assert_fatal(rc_mt, rep_mt, "PATH_NOT_FOUND", out_mt, err_mt)

            # Red (exit 2): relative symlink escaping repo root fails closed with SYMLINK_ESCAPE.
            ext_manifest = _write_json(root / "ext_toggles.json", _sample_manifest())
            os.symlink(ext_manifest, repo / "escape_toggles.json")
            rc_se, rep_se, out_se, err_se = _run_cli(
                [
                    str(repo),
                    "--manifest",
                    "escape_toggles.json",
                    "--today",
                    FIXED_TODAY,
                    "--json",
                ],
                cwd=other_cwd,
            )
            self._assert_fatal(rc_se, rep_se, "SYMLINK_ESCAPE", out_se, err_se)

    def test_r2_m1_2_m1_3_m1_4_membership_tuple_unpack_and_table_driven_dual_state(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # M1.2a (FTG02): membership checks on flag containers catch unregistered/retired keys;
            # non-flag dicts stay ignored.
            member_router = repo / "src" / "toggles" / "member_router.py"
            _write_text(
                member_router,
                (
                    "class MemberRouter:\n"
                    "    def __init__(self, feature_flags: dict[str, bool]) -> None:\n"
                    "        self.feature_flags = feature_flags\n\n"
                    "    def check(self, flags: dict[str, bool], generic_cfg: dict[str, str]) -> bool:\n"
                    "        if 'non_flag_key' in generic_cfg or 'other' in generic_cfg.keys():\n"
                    "            return False\n"
                    "        a = 'ghost_member_flag' in self.feature_flags\n"
                    "        b = 'legacy_cart_v1' in flags.keys()\n"
                    "        return bool(a or b)\n"
                ),
            )
            rc_m2, rep_m2, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            hits_m2 = self._assert_red(rc_m2, rep_m2, "FTG02", "W1-Contract")
            msg_m2 = " ".join(h["message"] for h in hits_m2)
            self.assertIn("ghost_member_flag", msg_m2)
            self.assertIn("legacy_cart_v1", msg_m2)
            self.assertNotIn("non_flag_key", msg_m2)
            member_router.unlink()

            # M1.2b (FTG03): 'FEATURE_*' in os.environ inside domain module triggers FTG03,
            # while non-flag env membership stays ignored.
            domain_env = repo / "src" / "domain" / "env_member.py"
            _write_text(
                domain_env,
                (
                    "import os\n\n"
                    "def run_billing() -> bool:\n"
                    "    if 'DATABASE_URL' in os.environ:\n"
                    "        pass\n"
                    "    return 'FEATURE_BILLING_V2' in os.environ\n"
                ),
            )
            rc_m3, rep_m3, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            hits_m3 = self._assert_red(rc_m3, rep_m3, "FTG03", "W3-MonolithLifecycle")
            self.assertEqual(len(hits_m3), 1)
            domain_env.unlink()

            # M1.2c (FTG04): nested membership flag checks trigger FTG04.
            nested_mem = repo / "src" / "toggles" / "nested_member.py"
            _write_text(
                nested_mem,
                (
                    "def choose(self_obj, flags: dict[str, bool]) -> str:\n"
                    "    if 'checkout_v2' in self_obj.feature_flags:\n"
                    "        if 'pricing_ab' in flags.keys():\n"
                    "            return 'both'\n"
                    "    return 'none'\n"
                ),
            )
            rc_m4, rep_m4, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            self._assert_red(rc_m4, rep_m4, "FTG04", "W3-MonolithLifecycle")
            nested_mem.unlink()

            # M1.3 (FTG04): tuple-unpacked flag locals caught when nested; non-flag elements ignored.
            unpacked = repo / "src" / "toggles" / "unpacked_flags.py"
            _write_text(
                unpacked,
                (
                    "def choose_nested(router) -> str:\n"
                    "    a, b = router.is_enabled('checkout_v2'), router.is_enabled('pricing_ab')\n"
                    "    if a:\n"
                    "        if b:\n"
                    "            return 'both'\n"
                    "    return 'none'\n"
                ),
            )
            rc_u1, rep_u1, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--json"]
            )
            self._assert_red(rc_u1, rep_u1, "FTG04", "W3-MonolithLifecycle")

            # Green guard for M1.3: only first unpacked value is a flag; second is regular domain data.
            _write_text(
                unpacked,
                (
                    "def choose_mixed(router, get_tier) -> str:\n"
                    "    use_v2, tier = router.is_enabled('checkout_v2'), get_tier()\n"
                    "    if use_v2:\n"
                    "        if tier == 'vip':\n"
                    "            return 'vip_v2'\n"
                    "    return 'standard'\n"
                ),
            )
            rc_u2, rep_u2, out_u2, err_u2 = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_u2, rep_u2, context=out_u2 + err_u2)
            unpacked.unlink()

            # M1.4 (FTG05): table-driven `for enabled, expected in cases:` passes when covering True & False,
            # while single-state table + unrelated boolean green fake STILL fails FTG05!
            pricing_test = repo / "tests" / "test_pricing.py"
            _write_text(
                pricing_test,
                (
                    "def test_pricing_green_fake() -> None:\n"
                    "    unrelated_table = [(True, 'a'), (False, 'b')]\n"
                    "    cases = [(True, 'new')]\n"
                    "    for enabled, expected in cases:\n"
                    "        cfg = {'pricing_ab': enabled}\n"
                    "        assert cfg['pricing_ab'] and expected and unrelated_table\n"
                ),
            )
            rc_gf, rep_gf, _, _ = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_red(rc_gf, rep_gf, "FTG05", "W5-AgentHarness")

            _write_text(
                pricing_test,
                (
                    "def test_pricing_table_driven_dual_state() -> None:\n"
                    "    cases = [(True, 'new'), (False, 'legacy')]\n"
                    "    for enabled, expected in cases:\n"
                    "        cfg = {'pricing_ab': enabled}\n"
                    "        assert isinstance(cfg['pricing_ab'], bool) and expected\n"
                ),
            )
            rc_td, rep_td, out_td, err_td = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_td, rep_td, context=out_td + err_td)

    def test_gate2_p0_1_p0_2_p0_3_non_utf8_git_missing_deep_ast_and_glob_redos(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")
            _init_git_repo(repo)
            raw_sibling = repo / "assets" / "blob.bin"
            raw_sibling.parent.mkdir(parents=True, exist_ok=True)
            raw_sibling.write_bytes(b"\xff\xfe\x80\x81initial\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline with binary sibling")

            # P0-1a: non-UTF-8 tracked sibling file diff succeeds under --diff-only --json.
            raw_sibling.write_bytes(b"\xff\xfe\x80\x81changed\x99\n")
            rc_bin, rep_bin, out_bin, err_bin = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_bin, rep_bin, context=out_bin + err_bin)

            # P0-1b: missing git on PATH -> --changed-files passes (exit 0); --diff-only -> GIT_DIFF_ERROR (exit 2).
            empty_path = root / "empty_bin"
            empty_path.mkdir()
            no_git_env = {**os.environ, "PATH": str(empty_path)}
            rc_cf, rep_cf, out_cf, err_cf = _run_cli(
                [
                    str(repo),
                    "--today",
                    FIXED_TODAY,
                    "--changed-files",
                    "src/domain/pricing.py",
                    "--strict",
                    "--json",
                ],
                env=no_git_env,
            )
            self._assert_green(rc_cf, rep_cf, context=out_cf + err_cf)

            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--diff-only", "--json"],
                env=no_git_env,
            )
            self._assert_fatal(rc_ng, rep_ng, "GIT_DIFF_ERROR", out_ng, err_ng)

            # P0-2 + Shard1 P1-5: deep valid Python ASTs (1000-branch elif, 1000-term + in is_enabled, 1000-deep not).
            elif_lines = ["def deep_elif(x: int) -> int:\n", "    if x == 0:\n", "        return 0\n"]
            for idx in range(1, 1001):
                elif_lines.append(f"    elif x == {idx}:\n        return {idx}\n")
            elif_lines.append("    return -1\n")
            _write_text(repo / "src" / "toggles" / "deep_elif.py", "".join(elif_lines))
            _write_text(
                repo / "src" / "toggles" / "deep_exprs.py",
                (
                    "def deep_call(router, part: str, flag: bool) -> bool:\n"
                    f"    _ = router.is_enabled({' + '.join(['part'] * 1000)})\n"
                    f"    if router.is_enabled({' + '.join(['part'] * 1000)}):\n"
                    "        return True\n"
                    f"    return {'not ' * 1000}flag\n"
                ),
            )
            rc_ast, rep_ast, out_ast, err_ast = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"]
            )
            self._assert_green(rc_ast, rep_ast, context=out_ast + err_ast)

            # P0-3: exponential 12x **/ glob in domain_paths completes fast (< 2.0s) without ReDoS hang.
            _write_text(
                repo / "a" / "b" / "c" / "d" / "e" / "f" / "g" / "h" / "i" / "j" / "k" / "l" / "leaf.py",
                "def ok() -> int:\n    return 1\n",
            )
            manifest = _sample_manifest()
            manifest["domain_paths"] = ["src/domain", "**/" * 12 + "domain/**"]
            _write_json(repo / "toggles.json", manifest)
            rc_g, rep_g, out_g, err_g = _run_cli(
                [str(repo), "--today", FIXED_TODAY, "--strict", "--json"],
                timeout=2.0,
            )
            self._assert_green(rc_g, rep_g, context=out_g + err_g)

    def test_gate2_p1_4_subdir_and_single_file_target_with_root_manifest(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            manifest = _sample_manifest()
            manifest["domain_paths"] = ["src/domain", "src/custom_biz"]
            manifest["router_paths"] = ["src/toggles", "src/custom_gate"]
            _write_json(repo / "toggles.json", manifest)

            calc_py = _write_text(
                repo / "src" / "domain" / "calc.py",
                "def total(a: int, b: int) -> int:\n    return a + b\n",
            )
            custom_biz_py = _write_text(
                repo / "src" / "custom_biz" / "ledger.py",
                "def ledger_sum(vals: list[int]) -> int:\n    return sum(vals)\n",
            )
            _write_text(
                repo / "src" / "custom_gate" / "entry.py",
                "import os\ndef gate_on() -> bool:\n    return os.getenv('FEATURE_GATE') == '1'\n",
            )

            # 1) Subdirectory target src/ with root manifest resolves dual_state_tests, domain_paths,
            # router_paths (custom_gate exempt), and fallback test discovery cleanly!
            rc_sub, rep_sub, out_sub, err_sub = _run_cli(
                [
                    str(repo / "src"),
                    "--manifest",
                    "toggles.json",
                    "--tests",
                    "tests",
                    "--today",
                    FIXED_TODAY,
                    "--strict",
                    "--json",
                ],
                cwd=repo,
            )
            self._assert_green(rc_sub, rep_sub, context=out_sub + err_sub)

            # 2) Single-file target src/domain/calc.py with root manifest resolves dual_state_tests
            # and fallback test discovery cleanly even without explicit --tests!
            rc_sf, rep_sf, out_sf, err_sf = _run_cli(
                [
                    str(calc_py),
                    "--manifest",
                    str(repo / "toggles.json"),
                    "--today",
                    FIXED_TODAY,
                    "--strict",
                    "--json",
                ],
                cwd=repo,
            )
            self._assert_green(rc_sf, rep_sf, context=out_sf + err_sf)

            # 3) Mutate custom_biz/ledger.py (non-default domain_paths dir) -> FTG03 caught on BOTH
            # subdirectory target src/ AND single-file target!
            _write_text(
                custom_biz_py,
                "import os\ndef ledger_sum() -> bool:\n    return os.getenv('FEATURE_LEDGER_V2') == '1'\n",
            )
            rc_sub_r, rep_sub_r, _, _ = _run_cli(
                [
                    str(repo / "src"),
                    "--manifest",
                    "toggles.json",
                    "--tests",
                    "tests",
                    "--today",
                    FIXED_TODAY,
                    "--strict",
                    "--json",
                ],
                cwd=repo,
            )
            self._assert_red(rc_sub_r, rep_sub_r, "FTG03", "W3-MonolithLifecycle")

            rc_sf_r, rep_sf_r, _, _ = _run_cli(
                [
                    str(custom_biz_py),
                    "--manifest",
                    str(repo / "toggles.json"),
                    "--today",
                    FIXED_TODAY,
                    "--strict",
                    "--json",
                ],
                cwd=repo,
            )
            self._assert_red(rc_sf_r, rep_sf_r, "FTG03", "W3-MonolithLifecycle")


if __name__ == "__main__":
    unittest.main()
