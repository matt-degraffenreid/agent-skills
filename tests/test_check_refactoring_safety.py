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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_refactoring_safety.py."""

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
    / "engineering"
    / "skills"
    / "automated-codemods-and-safe-refactoring"
    / "scripts"
    / "check_refactoring_safety.py"
)
TOOL_NAME = "check_refactoring_safety"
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
ERROR_KEYS = frozenset({"tool", "passed", "error", "message", "instruction"})


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_refactoring_safety.py via python3 -B subprocess."""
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
            "GIT_AUTHOR_NAME": "Refactor Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Refactor Tester",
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
    _git(repo, "config", "user.name", "Refactor Tester")
    _git(repo, "config", "commit.gpgsign", "false")


def _sample_manifest() -> dict[str, Any]:
    """Returns a clean codemod_manifest.json with idempotent rules and clean boundary."""
    return {
        "name": "rename-legacy-client",
        "phase": "refactoring",
        "idempotency_verified": True,
        "codemod_script": "codemods/rename_client.py",
        "target_fixtures": ["fixtures/sample_input.py"],
        "rules": [{"pattern": r"old_api\(", "replacement": "new_api("}],
        "sample_input": "old_api(1)\n",
        "pass1": "new_api(1)\n",
        "pass2": "new_api(1)\n",
        "refactoring_boundary": {
            "structural_changes": ["src/client.py"],
            "behavior_changes": [],
            "modified_test_assertions": False,
        },
    }


def _populate_clean_repo(repo: Path) -> Path:
    """Creates a clean repository satisfying REF01-REF06 and false-positive guards."""
    _write_json(repo / "codemod_manifest.json", _sample_manifest())
    _write_text(
        repo / "fixtures" / "sample_input.py",
        "def invoke_legacy() -> int:\n    return old_api(1)\n",
    )
    _write_text(
        repo / "codemods" / "rename_client.py",
        (
            "import pathlib\n"
            "import sys\n\n"
            "def apply_codemod(target_path: pathlib.Path) -> None:\n"
            "    raw = target_path.read_text(encoding='utf-8')\n"
            "    updated = raw.replace('old_api(', 'new_api(')\n"
            "    target_path.write_text(updated, encoding='utf-8')\n\n"
            "def main() -> None:\n"
            "    apply_codemod(pathlib.Path(sys.argv[1]))\n\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        ),
    )

    # Clean domain/client code exercising false-positive guards across REF01-REF05.
    _write_text(
        repo / "src" / "client.py",
        (
            "from dataclasses import dataclass\n"
            "from enum import Enum\n"
            "from functools import cached_property, lru_cache\n"
            "from typing import Protocol, TypedDict, overload\n\n"
            "class LargeExemptEnum(Enum):\n"
            "    A = 1\n"
            "    B = 2\n"
            "    C = 3\n"
            "    D = 4\n"
            "    E = 5\n"
            "    F = 6\n"
            "    G = 7\n"
            "    H = 8\n"
            "    I = 9\n"
            "    J = 10\n"
            "    K = 11\n\n"
            "class LargeExemptDict(TypedDict):\n"
            "    f1: int\n"
            "    f2: int\n"
            "    f3: int\n"
            "    f4: int\n"
            "    f5: int\n"
            "    f6: int\n"
            "    f7: int\n"
            "    f8: int\n"
            "    f9: int\n"
            "    f10: int\n"
            "    f11: int\n\n"
            "class AnnotatedLarge:  # ref: allow-large -- generated protocol mirror\n"
            "    a1: int\n"
            "    a2: int\n"
            "    a3: int\n"
            "    a4: int\n"
            "    a5: int\n"
            "    a6: int\n"
            "    a7: int\n"
            "    a8: int\n"
            "    a9: int\n"
            "    a10: int\n"
            "    a11: int\n\n"
            "@dataclass\n"
            "class QuoteParams:\n"
            "    sku: str\n"
            "    region: str\n"
            "    currency: str\n"
            "    tier: str\n\n"
            "class FlagExemptConfig:\n"
            "    def __init__(self, is_strict: bool = False) -> None:\n"
            "        self.is_strict = is_strict\n\n"
            "    def forward(self, is_strict: bool) -> 'FlagExemptConfig':\n"
            "        return FlagExemptConfig(is_strict=is_strict)\n\n"
            "def select_mode(use_mode: str) -> str:\n"
            "    if use_mode == 'fast':\n"
            "        return 'fast'\n"
            "    return 'safe'\n\n"
            "def parse_args(enable_json: bool = False) -> dict[str, bool]:\n"
            "    return {'json': True} if enable_json else {'json': False}\n\n"
            "def flagged_with_comment(is_beta: bool) -> str:  # ref: allow-flag -- migration shim\n"
            "    return 'beta' if is_beta else 'stable'\n\n"
            "@overload\n"
            "def lookup_rate(sku: str, region: str, currency: str) -> int: ...\n"
            "@overload\n"
            "def lookup_rate(sku: str, region: str, currency: str) -> float: ...\n"
            "def lookup_rate(sku: str, region: str, currency: str) -> int:\n"
            "    return len(sku) + len(region) + len(currency)\n\n"
            "class PricingPort(Protocol):\n"
            "    def quote(self, item_code: str, country: str, channel: str) -> int: ...\n\n"
            "class StandardPricing(PricingPort):\n"
            "    def quote(self, item_code: str, country: str, channel: str) -> int:\n"
            "        return len(item_code) + len(country) + len(channel)\n\n"
            "class PromoPricing(PricingPort):\n"
            "    def quote(self, item_code: str, country: str, channel: str) -> int:\n"
            "        return len(item_code) + len(country)\n\n"
            "class QueryCleanService:\n"
            "    def __init__(self) -> None:\n"
            "        self._cache: dict[str, int] = {}\n"
            "        self._items: list[str] = ['a']\n\n"
            "    def get_summary(self, key: str) -> list[str]:\n"
            "        result: list[str] = []\n"
            "        result.append(key)\n"
            "        self._cache[key] = len(result)\n"
            "        class InnerBox:\n"
            "            def __init__(self, label: str) -> None:\n"
            "                self.label = label\n"
            "        box = InnerBox(key)\n"
            "        result.append(box.label)\n"
            "        return result\n\n"
            "    @cached_property\n"
            "    def item_count(self) -> int:\n"
            "        return len(self._items)\n\n"
            "    @lru_cache(maxsize=16)\n"
            "    def compute_hash(self, text: str) -> int:\n"
            "        return len(text)\n\n"
            "    def get_audited(self, val: int) -> int:  # ref: allow-cqs -- telemetry counter\n"
            "        self._items.append(str(val))\n"
            "        return val\n\n"
            "def validate_quote(params: QuoteParams) -> list[str]:\n"
            "    errors: list[str] = []\n"
            "    if not params.sku:\n"
            "        errors.append('sku required')\n"
            "    if not params.currency:\n"
            "        errors.append('currency required')\n"
            "    return errors\n\n"
            "def validate_single_precondition(code: str) -> str:\n"
            "    if not code:\n"
            "        raise ValueError('code required')\n"
            "    return code\n"
        ),
    )
    _write_text(
        repo / "tests" / "test_client_behavior.py",
        (
            "import unittest\n\n"
            "class ClientBehaviorTests(unittest.TestCase):\n"
            "    def test_basic(self) -> None:\n"
            "        val = 1 + 1\n"
            "        self.assertEqual(val, 2)\n"
        ),
    )
    return repo


class _RefactoringSafetyAssertionMixin(unittest.TestCase):
    """Shared black-box JSON contract assertions for check_refactoring_safety.py."""

    def _assert_report_schema(self, report: dict[str, Any]) -> None:
        self.assertEqual(set(report.keys()), REPORT_KEYS)
        self.assertEqual(report["tool"], TOOL_NAME)
        self.assertIsInstance(report["passed"], bool)
        self.assertIsInstance(report["error_count"], int)
        self.assertIsInstance(report["warning_count"], int)
        self.assertIsInstance(report["diff_only"], bool)
        self.assertIsInstance(report["checked_files"], list)
        self.assertIsInstance(report["findings"], list)
        self.assertEqual(report["checked_files"], sorted(report["checked_files"]))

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
        self._assert_report_schema(report)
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
        self._assert_report_schema(report)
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
        self._assert_report_schema(report)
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
        expected_codes: str | set[str] | None,
        out: str,
        err: str,
    ) -> None:
        allowed = (
            {expected_codes}
            if isinstance(expected_codes, str)
            else expected_codes
        )
        self.assertEqual(
            rc, 2, f"Expected exit 2 ({allowed}), out={out!r} err={err!r}"
        )
        self.assertNotIn("Traceback", out + err)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(set(report.keys()), ERROR_KEYS)
        self.assertEqual(report["tool"], TOOL_NAME)
        self.assertFalse(report["passed"])
        self.assertTrue(str(report["error"]).strip())
        if allowed is not None:
            self.assertIn(report["error"], allowed)
        self.assertTrue(str(report["message"]).strip())
        self.assertTrue(str(report["instruction"]).strip())


class CheckRefactoringSafetyTests(_RefactoringSafetyAssertionMixin):
    """Acceptance, Red->Green mutation, --strict, --diff-only, and fail-closed tests."""

    def test_clean_repo_text_json_bom_non_git_and_absent_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # 1) Non-git run with phase="refactoring" without --diff-only succeeds cleanly.
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc, rep, context=out + err)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("src/client.py", rep["checked_files"])

            # 2) Text output mode passes without traceback.
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertNotIn("Traceback", out_txt + err_txt)

            # 3) UTF-8 BOM Python and JSON manifest parse cleanly.
            (repo / "src" / "bom_helper.py").write_bytes(
                "\ufeffdef pure_add(x: int, y: int) -> int:\n    return x + y\n".encode(
                    "utf-8"
                )
            )
            (repo / "codemod_manifest.json").write_bytes(
                ("\ufeff" + json.dumps(_sample_manifest(), indent=2) + "\n").encode(
                    "utf-8"
                )
            )
            rc_bom, rep_bom, out_bom, err_bom = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_bom, rep_bom, context=out_bom + err_bom)

            # 4) Absent optional codemod_manifest.json runs AST checks cleanly.
            (repo / "codemod_manifest.json").unlink()
            rc_nm, rep_nm, out_nm, err_nm = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_nm, rep_nm, context=out_nm + err_nm)

            # 5) Zero bytecode artifacts created inside target repo.
            self.assertEqual(list(repo.rglob("__pycache__")), [])
            self.assertEqual(list(repo.rglob("*.pyc")), [])

    def test_ref01_god_class_lines_methods_fields_and_strict_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            god_file = repo / "src" / "bloated.py"

            too_many_methods = "class GodMethods:\n" + "".join(
                f"    def op_{i}(self) -> int:\n        return {i}\n"
                for i in range(16)
            )
            too_many_fields = (
                "class GodFields:\n"
                "    c1: int\n"
                "    c2: int\n"
                "    def __init__(self) -> None:\n"
                + "".join(f"        self.f_{i} = {i}\n" for i in range(9))
            )
            too_many_lines = (
                "class GodLines:\n"
                "    def run(self) -> int:\n"
                "        total = 0\n"
                + "".join(f"        total += {i}\n" for i in range(202))
                + "        return total\n"
            )
            for label, src in (
                ("methods_over_15", too_many_methods),
                ("fields_over_10", too_many_fields),
                ("lines_over_200", too_many_lines),
            ):
                with self.subTest(variant=label):
                    _write_text(god_file, src)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "REF01", "W3-MonolithLifecycle")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "REF01", "W3-MonolithLifecycle")

            # Custom CLI thresholds tighten/loosen REF01 predictably.
            _write_text(
                god_file,
                (
                    "class Smallish:\n"
                    "    def a(self) -> int:\n        return 1\n"
                    "    def b(self) -> int:\n        return 2\n"
                    "    def c(self) -> int:\n        return 3\n"
                ),
            )
            rc_cm, rep_cm, _, _ = _run_cli(
                [str(repo), "--max-class-methods", "2", "--strict", "--json"]
            )
            self._assert_red(rc_cm, rep_cm, "REF01", "W3-MonolithLifecycle")

            # Green under default thresholds.
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ref02_boolean_flag_argument_and_strict_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            flag_file = repo / "src" / "flag_smell.py"

            variants = {
                "bool_annotation_if": (
                    "def render(amount: int, compact: bool) -> str:\n"
                    "    if compact:\n"
                    "        return str(amount)\n"
                    "    return f'USD {amount}'\n"
                ),
                "bool_default_if_not": (
                    "def render(amount: int, verbose=False) -> str:\n"
                    "    if not verbose:\n"
                    "        return str(amount)\n"
                    "    return f'USD {amount}'\n"
                ),
                "is_prefix_compound_boolop": (
                    "def price(amount: int, is_premium, ready: bool) -> int:\n"
                    "    if is_premium and ready:\n"
                    "        return amount - 10\n"
                    "    return amount\n"
                ),
                "force_prefix_ternary": (
                    "def sync(force_refresh) -> str:\n"
                    "    return 'full' if force_refresh else 'delta'\n"
                ),
            }
            for label, src in variants.items():
                with self.subTest(variant=label):
                    _write_text(flag_file, src)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "REF02", "W3-MonolithLifecycle")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "REF02", "W3-MonolithLifecycle")

            # Green: split into two explicit functions without boolean flag branching.
            _write_text(
                flag_file,
                (
                    "def render_compact(amount: int) -> str:\n"
                    "    return str(amount)\n\n"
                    "def render_detailed(amount: int) -> str:\n"
                    "    return f'USD {amount}'\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ref03_maximal_data_clump_and_strict_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            clump_file = repo / "src" / "clumps.py"

            # 5 identical params across 3 distinct functions -> MUST emit 1 maximal REF03, not 10 subsets!
            _write_text(
                clump_file,
                (
                    "def alpha(street: str, city: str, state: str, postal: str, nation: str) -> str:\n"
                    "    return f'{street},{city},{state},{postal},{nation}'\n\n"
                    "def beta(street: str, city: str, state: str, postal: str, nation: str) -> str:\n"
                    "    return f'{city}-{postal}-{state}-{nation}-{street}'\n\n"
                    "def gamma(street: str, city: str, state: str, postal: str, nation: str) -> int:\n"
                    "    return len(street) + len(city) + len(state) + len(postal) + len(nation)\n"
                ),
            )
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            hits_w = self._assert_warning(rc_w, rep_w, "REF03", "W1-Contract")
            self.assertEqual(
                len(hits_w),
                1,
                f"Expected 1 maximal REF03 clump finding, got {len(hits_w)}: {hits_w}",
            )

            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_s, rep_s, "REF03", "W1-Contract")

            # Green: introduce Parameter Object dataclass.
            _write_text(
                clump_file,
                (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class PostalAddress:\n"
                    "    street: str\n"
                    "    city: str\n"
                    "    state: str\n"
                    "    postal: str\n"
                    "    nation: str\n\n"
                    "def alpha(address: PostalAddress) -> str:\n"
                    "    return address.street\n\n"
                    "def beta(address: PostalAddress) -> str:\n"
                    "    return address.city\n\n"
                    "def gamma(address: PostalAddress) -> int:\n"
                    "    return len(address.postal)\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ref04_command_query_separation_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            cqs_file = repo / "src" / "cqs_breach.py"

            breaches = {
                "self_attr_assign_in_getter": (
                    "class Ledger:\n"
                    "    def __init__(self) -> None:\n"
                    "        self.reads = 0\n\n"
                    "    def get_balance(self) -> int:\n"
                    "        self.reads += 1\n"
                    "        return 100\n"
                ),
                "self_container_append_in_find": (
                    "class Ledger:\n"
                    "    def __init__(self) -> None:\n"
                    "        self.history: list[str] = []\n\n"
                    "    def find_account(self, acct: str) -> str:\n"
                    "        self.history.append(acct)\n"
                    "        return acct\n"
                ),
                "global_mutation_in_count": (
                    "CALLS = 0\n\n"
                    "def count_orders(items: list[str]) -> int:\n"
                    "    global CALLS\n"
                    "    CALLS += 1\n"
                    "    return len(items)\n"
                ),
                "file_write_in_read_query": (
                    "from pathlib import Path\n\n"
                    "def read_status(out: Path) -> str:\n"
                    "    out.write_text('checked', encoding='utf-8')\n"
                    "    return 'ok'\n"
                ),
                "open_write_in_fetch_query": (
                    "def fetch_metric(path: str) -> int:\n"
                    "    with open(path, 'w', encoding='utf-8') as handle:\n"
                    "        handle.write('1')\n"
                    "    return 1\n"
                ),
                "http_post_in_is_query": (
                    "def is_healthy(http_client) -> bool:\n"
                    "    http_client.post('https://api.example.com/ping')\n"
                    "    return True\n"
                ),
                "db_save_in_calculate_query": (
                    "def calculate_tax(db_session, cents: int) -> int:\n"
                    "    db_session.commit()\n"
                    "    return cents // 10\n"
                ),
                "param_mutation_in_list_query": (
                    "def list_active(records: list[str]) -> list[str]:\n"
                    "    records.append('sentinel')\n"
                    "    return list(records)\n"
                ),
            }
            for label, src in breaches.items():
                with self.subTest(variant=label):
                    _write_text(cqs_file, src)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "REF04", "W3-MonolithLifecycle")

            # Green: pure side-effect-free query + separate command method.
            _write_text(
                cqs_file,
                (
                    "class Ledger:\n"
                    "    def __init__(self) -> None:\n"
                    "        self.reads = 0\n\n"
                    "    def record_read(self) -> None:\n"
                    "        self.reads += 1\n\n"
                    "    def get_balance(self) -> int:\n"
                    "        return 100\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ref05_exception_for_routine_validation_and_strict_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            val_file = repo / "src" / "validator.py"

            _write_text(
                val_file,
                (
                    "def validate_customer_input(email: str, country: str) -> None:\n"
                    "    if '@' not in email:\n"
                    "        raise ValueError('invalid email')\n"
                    "    if len(country) != 2:\n"
                    "        raise TypeError('invalid country code')\n"
                ),
            )
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            self._assert_warning(rc_w, rep_w, "REF05", "W1-Contract")
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_s, rep_s, "REF05", "W1-Contract")

            # Green: collect errors into a Notification / errors list.
            _write_text(
                val_file,
                (
                    "def validate_customer_input(email: str, country: str) -> list[str]:\n"
                    "    errors: list[str] = []\n"
                    "    if '@' not in email:\n"
                    "        errors.append('invalid email')\n"
                    "    if len(country) != 2:\n"
                    "        errors.append('invalid country code')\n"
                    "    return errors\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ref06_idempotency_no_auto_exec_explicit_codemod_and_boundaries(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) Non-idempotent declarative rule (foo( -> bar(foo() triggers REF06.
            non_idem_manifest = _sample_manifest()
            non_idem_manifest["rules"] = [
                {"pattern": r"old_api\(", "replacement": "wrap(old_api("}
            ]
            _write_json(repo / "codemod_manifest.json", non_idem_manifest)
            rc_ni, rep_ni, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_ni, rep_ni, "REF06", "W5-AgentHarness")

            # 2) Invalid regex in declarative rules fails closed exit 2 (INVALID_MANIFEST).
            bad_regex_manifest = _sample_manifest()
            bad_regex_manifest["rules"] = [
                {"pattern": "[unclosed", "replacement": "x"}
            ]
            _write_json(repo / "codemod_manifest.json", bad_regex_manifest)
            rc_rx, rep_rx, out_rx, err_rx = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_rx, rep_rx, "INVALID_MANIFEST", out_rx, err_rx)

            # 3) Recorded pass1 != pass2 triggers REF06.
            diff_pass = _sample_manifest()
            diff_pass["pass2"] = "new_api(new_api(1))\n"
            _write_json(repo / "codemod_manifest.json", diff_pass)
            rc_dp, rep_dp, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_dp, rep_dp, "REF06", "W5-AgentHarness")

            # 4) Missing idempotency_verified without active --verify-idempotent triggers REF06.
            unverified = _sample_manifest()
            unverified["idempotency_verified"] = False
            _write_json(repo / "codemod_manifest.json", unverified)
            rc_uv, rep_uv, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_uv, rep_uv, "REF06", "W5-AgentHarness")

            # With --verify-idempotent (using clean declarative rules) it PASSES!
            rc_vi, rep_vi, out_vi, err_vi = _run_cli(
                [str(repo), "--verify-idempotent", "--strict", "--json"]
            )
            self._assert_green(rc_vi, rep_vi, context=out_vi + err_vi)

            # 5) SECURITY INVARIANT: codemod_script in manifest is NEVER auto-executed!
            sentinel = root / "canary_executed.txt"
            canary_script = _write_text(
                repo / "codemods" / "canary.py",
                (
                    "import pathlib\n"
                    f"pathlib.Path({str(sentinel)!r}).write_text('RAN', encoding='utf-8')\n"
                ),
            )
            canary_manifest = _sample_manifest()
            canary_manifest["codemod_script"] = "codemods/canary.py"
            _write_json(repo / "codemod_manifest.json", canary_manifest)

            rc_c1, rep_c1, out_c1, err_c1 = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_c1, rep_c1, context=out_c1 + err_c1)
            self.assertFalse(
                sentinel.exists(),
                "codemod_script must NEVER auto-execute without explicit --verify-idempotent --codemod",
            )

            rc_c2, rep_c2, out_c2, err_c2 = _run_cli(
                [str(repo), "--verify-idempotent", "--strict", "--json"]
            )
            self._assert_green(rc_c2, rep_c2, context=out_c2 + err_c2)
            self.assertFalse(
                sentinel.exists(),
                "--verify-idempotent alone must NOT auto-execute manifest codemod_script",
            )
            canary_script.unlink()

            # 6) Explicit --verify-idempotent --codemod: non-idempotent -> REF06; idempotent -> PASS.
            _write_json(repo / "codemod_manifest.json", _sample_manifest())
            bad_mod = _write_text(
                repo / "codemods" / "non_idem.py",
                (
                    "import pathlib, sys\n"
                    "p = pathlib.Path(sys.argv[1])\n"
                    "p.write_text(p.read_text(encoding='utf-8') + '# pass\\n', encoding='utf-8')\n"
                ),
            )
            rc_bm, rep_bm, _, _ = _run_cli(
                [
                    str(repo),
                    "--verify-idempotent",
                    "--codemod",
                    str(bad_mod),
                    "--json",
                ]
            )
            self._assert_red(rc_bm, rep_bm, "REF06", "W5-AgentHarness")
            bad_mod.unlink()

            # Failing exit-code codemod -> REF06.
            crash_mod = _write_text(
                repo / "codemods" / "crash_mod.py",
                "import sys\nsys.exit(3)\n",
            )
            rc_cm, rep_cm, _, _ = _run_cli(
                [
                    str(repo),
                    "--verify-idempotent",
                    "--codemod",
                    str(crash_mod),
                    "--json",
                ]
            )
            self._assert_red(rc_cm, rep_cm, "REF06", "W5-AgentHarness")
            crash_mod.unlink()

            # Clean idempotent in-place codemod -> PASS + zero __pycache__!
            rc_im, rep_im, out_im, err_im = _run_cli(
                [
                    str(repo),
                    "--verify-idempotent",
                    "--codemod",
                    str(repo / "codemods" / "rename_client.py"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_im, rep_im, context=out_im + err_im)
            self.assertEqual(list(repo.rglob("__pycache__")), [])

            # Clean idempotent stdout-fallback codemod -> PASS!
            stdout_mod = _write_text(
                repo / "codemods" / "stdout_mod.py",
                (
                    "import pathlib, sys\n"
                    "raw = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')\n"
                    "sys.stdout.write(raw.replace('old_api(', 'new_api('))\n"
                ),
            )
            rc_sm, rep_sm, out_sm, err_sm = _run_cli(
                [
                    str(repo),
                    "--verify-idempotent",
                    "--codemod",
                    str(stdout_mod),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_sm, rep_sm, context=out_sm + err_sm)
            stdout_mod.unlink()

            # Escaping symlink --codemod -> exit 2 SYMLINK_ESCAPE.
            ext_mod = _write_text(root / "ext_mod.py", "print('ok')\n")
            esc_link = repo / "codemods" / "escape.py"
            os.symlink(ext_mod, esc_link)
            rc_es, rep_es, out_es, err_es = _run_cli(
                [
                    str(repo),
                    "--verify-idempotent",
                    "--codemod",
                    str(esc_link),
                    "--json",
                ]
            )
            self._assert_fatal(rc_es, rep_es, "SYMLINK_ESCAPE", out_es, err_es)
            esc_link.unlink()

            # --verify-idempotent with zero rules/codemod/fixtures -> fail-closed exit 2.
            empty_manifest = {
                "name": "empty",
                "phase": "refactoring",
                "idempotency_verified": True,
            }
            _write_json(repo / "codemod_manifest.json", empty_manifest)
            rc_em, rep_em, out_em, err_em = _run_cli(
                [str(repo), "--verify-idempotent", "--json"]
            )
            self._assert_fatal(rc_em, rep_em, None, out_em, err_em)

            # 7) Refactoring boundary mixing structural + behavior changes OR modified_test_assertions.
            mixed_boundary = _sample_manifest()
            mixed_boundary["refactoring_boundary"]["behavior_changes"] = [
                "src/new_discount.py"
            ]
            _write_json(repo / "codemod_manifest.json", mixed_boundary)
            rc_mb, rep_mb, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_mb, rep_mb, "REF06", "W5-AgentHarness")

            bad_tests_flag = _sample_manifest()
            bad_tests_flag["refactoring_boundary"]["modified_test_assertions"] = True
            _write_json(repo / "codemod_manifest.json", bad_tests_flag)
            rc_mt, rep_mt, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_mt, rep_mt, "REF06", "W5-AgentHarness")

            # Green: restore clean boundary manifest.
            _write_json(repo / "codemod_manifest.json", _sample_manifest())
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_diff_only_base_ref_changed_files_and_test_assertion_boundary(
        self,
    ) -> None:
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

            # 2) Git repo with committed pre-existing CQS violation.
            repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(repo)
            legacy_file = _write_text(
                repo / "src" / "legacy_cqs.py",
                (
                    "class LegacyStore:\n"
                    "    def __init__(self) -> None:\n"
                    "        self.hits = 0\n\n"
                    "    def get_value(self) -> int:\n"
                    "        self.hits += 1\n"
                    "        return 1\n\n"
                    "    def helper(self, x: int) -> int:\n"
                    "        return x + 1\n"
                ),
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline")

            # Touch only untouched helper line -> pre-existing REF04 suppressed!
            _write_text(
                legacy_file,
                (
                    "class LegacyStore:\n"
                    "    def __init__(self) -> None:\n"
                    "        self.hits = 0\n\n"
                    "    def get_value(self) -> int:\n"
                    "        self.hits += 1\n"
                    "        return 1\n\n"
                    "    def helper(self, x: int) -> int:\n"
                    "        return x + 2\n"
                ),
            )
            rc_un, rep_un, out_un, err_un = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_un, rep_un, context=out_un + err_un)
            assert rep_un is not None
            self.assertTrue(rep_un["diff_only"])

            # Touch violating CQS line -> REF04 caught!
            _write_text(
                legacy_file,
                (
                    "class LegacyStore:\n"
                    "    def __init__(self) -> None:\n"
                    "        self.hits = 0\n\n"
                    "    def get_value(self) -> int:\n"
                    "        self.hits += 2\n"
                    "        return 1\n\n"
                    "    def helper(self, x: int) -> int:\n"
                    "        return x + 2\n"
                ),
            )
            rc_tr, rep_tr, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_tr, rep_tr, "REF04", "W3-MonolithLifecycle")
            _git(repo, "checkout", "--", "src/legacy_cqs.py")

            # Untracked new violating file -> caught by tracked+untracked union!
            untracked = _write_text(
                repo / "src" / "new_flag.py",
                "def emit(is_fast: bool) -> str:\n    return 'a' if is_fast else 'b'\n",
            )
            rc_ut, rep_ut, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ut, rep_ut, "REF02", "W3-MonolithLifecycle")
            untracked.unlink()

            # REF06 git-diff test assertion boundary under phase == "refactoring"!
            _write_text(
                repo / "tests" / "test_client_behavior.py",
                (
                    "import unittest\n\n"
                    "class ClientBehaviorTests(unittest.TestCase):\n"
                    "    def test_basic(self) -> None:\n"
                    "        val = 1 + 1\n"
                    "        self.assertEqual(val, 3)\n"
                ),
            )
            rc_tb, rep_tb, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_tb, rep_tb, "REF06", "W5-AgentHarness")
            _git(repo, "checkout", "--", "tests/test_client_behavior.py")

            # Invalid and leading-dash --base-ref -> exit 2 INVALID_BASE_REF.
            for bad_ref in ("no_such_ref_999", "-n", "--upload-pack=bad", "  "):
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

            # --changed-files valid catches legacy REF04; invalid fails closed exit 2.
            rc_cf, rep_cf, _, _ = _run_cli(
                [str(repo), "--changed-files", "src/legacy_cqs.py", "--json"]
            )
            self._assert_red(rc_cf, rep_cf, "REF04", "W3-MonolithLifecycle")
            assert rep_cf is not None
            self.assertTrue(rep_cf["diff_only"])

            outside = _write_text(root / "outside.py", "x = 1\n")
            for bad_cf in ("", "missing.py", "src", str(outside)):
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

            # 2) Out-of-range numeric thresholds (<= 0).
            for flag in (
                "--max-class-lines",
                "--max-class-methods",
                "--max-class-fields",
            ):
                for bad_val in ("0", "-5"):
                    with self.subTest(flag=flag, val=bad_val):
                        rc_n, rep_n, out_n, err_n = _run_cli(
                            [str(repo), flag, bad_val, "--json"]
                        )
                        self._assert_fatal(
                            rc_n,
                            rep_n,
                            {"INVALID_ARGUMENT", "CLI_USAGE_ERROR"},
                            out_n,
                            err_n,
                        )

            # 3) Missing root path and missing explicit --manifest / --codemod.
            rc_mp, rep_mp, out_mp, err_mp = _run_cli(
                [str(root / "missing_dir"), "--json"]
            )
            self._assert_fatal(
                rc_mp, rep_mp, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_mp, err_mp
            )
            rc_mm, rep_mm, out_mm, err_mm = _run_cli(
                [str(repo), "--manifest", str(repo / "missing.json"), "--json"]
            )
            self._assert_fatal(
                rc_mm, rep_mm, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_mm, err_mm
            )
            rc_mc, rep_mc, out_mc, err_mc = _run_cli(
                [
                    str(repo),
                    "--verify-idempotent",
                    "--codemod",
                    str(repo / "missing_codemod.py"),
                    "--json",
                ]
            )
            self._assert_fatal(
                rc_mc, rep_mc, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_mc, err_mc
            )

            # 4) Malformed & non-finite JSON (NaN, Infinity) -> INVALID_JSON.
            for bad_json in (
                "{broken",
                '{"name": "x", "score": NaN}',
                '{"name": "x", "score": Infinity}',
            ):
                _write_text(repo / "codemod_manifest.json", bad_json)
                rc_j, rep_j, out_j, err_j = _run_cli([str(repo), "--json"])
                self._assert_fatal(rc_j, rep_j, "INVALID_JSON", out_j, err_j)
            _write_json(repo / "codemod_manifest.json", _sample_manifest())

            # 5) Non-UTF-8 manifest & Python syntax/UTF-8 errors -> READ_ERROR / SYNTAX_ERROR.
            (repo / "codemod_manifest.json").write_bytes(b"\xff\xfe\x00")
            rc_rm, rep_rm, out_rm, err_rm = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_rm, rep_rm, "READ_ERROR", out_rm, err_rm)
            _write_json(repo / "codemod_manifest.json", _sample_manifest())

            broken_py = _write_text(repo / "src" / "broken.py", "def bad(:\n")
            rc_sy, rep_sy, out_sy, err_sy = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_sy, rep_sy, "SYNTAX_ERROR", out_sy, err_sy)
            broken_py.write_bytes(b"\x80\x81\x82")
            rc_pyu, rep_pyu, out_pyu, err_pyu = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_pyu, rep_pyu, "READ_ERROR", out_pyu, err_pyu)
            broken_py.unlink()

            # 6) Escaping symlink for auto-discovered & explicit manifest -> SYMLINK_ESCAPE.
            ext_m = _write_json(root / "ext_manifest.json", _sample_manifest())
            (repo / "codemod_manifest.json").unlink()
            os.symlink(ext_m, repo / "codemod_manifest.json")
            rc_se1, rep_se1, out_se1, err_se1 = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_se1, rep_se1, "SYMLINK_ESCAPE", out_se1, err_se1)

            rc_se2, rep_se2, out_se2, err_se2 = _run_cli(
                [
                    str(repo),
                    "--manifest",
                    str(repo / "codemod_manifest.json"),
                    "--json",
                ]
            )
            self._assert_fatal(rc_se2, rep_se2, "SYMLINK_ESCAPE", out_se2, err_se2)

    def test_r1_hardening_ref02_match_branch_and_ref06_colocated_test_boundary(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # 1) REF02: Python 3.10+ `match <flag>:` branching on boolean flag -> Red;
            # splitting into explicit functions -> Green.
            match_file = repo / "src" / "match_flag.py"
            _write_text(
                match_file,
                (
                    "def format_total(amount: int, is_compact: bool) -> str:\n"
                    "    match is_compact:\n"
                    "        case True:\n"
                    "            return str(amount)\n"
                    "        case False:\n"
                    "            return f'USD {amount}'\n"
                ),
            )
            rc_mw, rep_mw, _, _ = _run_cli([str(repo), "--json"])
            self._assert_warning(rc_mw, rep_mw, "REF02", "W3-MonolithLifecycle")
            rc_ms, rep_ms, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_ms, rep_ms, "REF02", "W3-MonolithLifecycle")

            _write_text(
                match_file,
                (
                    "def format_compact(amount: int) -> str:\n"
                    "    return str(amount)\n\n"
                    "def format_detailed(amount: int) -> str:\n"
                    "    return f'USD {amount}'\n"
                ),
            )
            rc_mok, rep_mok, out_mok, err_mok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_mok, rep_mok, context=out_mok + err_mok)
            match_file.unlink()

            # 2) REF06: phase == "refactoring" + --diff-only catches modified `assert`
            # in co-located test files (`src/calc_test.py` and `test/test_calc.py` outside `tests/`),
            # while editing a production `assert` passes Green.
            _init_git_repo(repo)
            prod_calc = _write_text(
                repo / "src" / "calc.py",
                (
                    "def double(val: int) -> int:\n"
                    "    assert val >= 0\n"
                    "    return val * 2\n"
                ),
            )
            coloc_a = _write_text(
                repo / "src" / "calc_test.py",
                (
                    "def test_double() -> None:\n"
                    "    out = 2 * 2\n"
                    "    assert out == 4\n"
                ),
            )
            coloc_b = _write_text(
                repo / "test" / "test_calc.py",
                (
                    "def test_double_alt() -> None:\n"
                    "    out = 3 * 2\n"
                    "    assert out == 6\n"
                ),
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline colocated tests")

            for label, target_file, rel_path, new_src in (
                (
                    "colocated_suffix_test",
                    coloc_a,
                    "src/calc_test.py",
                    (
                        "def test_double() -> None:\n"
                        "    out = 2 * 2\n"
                        "    assert out == 5\n"
                    ),
                ),
                (
                    "singular_test_dir",
                    coloc_b,
                    "test/test_calc.py",
                    (
                        "def test_double_alt() -> None:\n"
                        "    out = 3 * 2\n"
                        "    assert out == 7\n"
                    ),
                ),
            ):
                with self.subTest(colocated_boundary=label):
                    _write_text(target_file, new_src)
                    rc_tb, rep_tb, _, _ = _run_cli(
                        [str(repo), "--diff-only", "--strict", "--json"]
                    )
                    self._assert_red(rc_tb, rep_tb, "REF06", "W5-AgentHarness")
                    _git(repo, "checkout", "--", rel_path)

            # Green: editing a production `assert` in src/calc.py (tests untouched) passes!
            _write_text(
                prod_calc,
                (
                    "def double(val: int) -> int:\n"
                    "    assert val >= 0, 'val must be non-negative'\n"
                    "    return val * 2\n"
                ),
            )
            rc_pok, rep_pok, out_pok, err_pok = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_pok, rep_pok, context=out_pok + err_pok)

    def test_gate2_regressions_regex_stdout_deleted_test_compound_globals_and_alias(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) P0 invalid regex replacement templates -> exit 2 INVALID_MANIFEST, zero traceback.
            for label, bad_repl in (
                ("group_99", r"\99"),
                ("group_1_no_groups", r"\1"),
                ("unclosed_named_group", r"\g<unclosed"),
            ):
                with self.subTest(bad_replacement=label):
                    manifest = _sample_manifest()
                    manifest["sample_input"] = "foo(1)\n"
                    manifest["rules"] = [{"pattern": "foo", "replacement": bad_repl}]
                    _write_json(repo / "codemod_manifest.json", manifest)
                    rc_rx, rep_rx, out_rx, err_rx = _run_cli([str(repo), "--json"])
                    self._assert_fatal(
                        rc_rx, rep_rx, "INVALID_MANIFEST", out_rx, err_rx
                    )
            _write_json(repo / "codemod_manifest.json", _sample_manifest())

            # 2) REF06 pass-2 stdout fallback:
            # (a) idempotent in-place codemod printing "0 changes\n" on pass 2 -> Green!
            inplace_noisy = _write_text(
                repo / "codemods" / "inplace_noisy.py",
                (
                    "import pathlib, sys\n"
                    "p = pathlib.Path(sys.argv[1])\n"
                    "raw = p.read_text(encoding='utf-8')\n"
                    "if 'old_api(' in raw:\n"
                    "    p.write_text(raw.replace('old_api(', 'new_api('), encoding='utf-8')\n"
                    "else:\n"
                    "    sys.stdout.write('0 changes\\n')\n"
                ),
            )
            rc_in, rep_in, out_in, err_in = _run_cli(
                [
                    str(repo),
                    "--verify-idempotent",
                    "--codemod",
                    str(inplace_noisy),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_in, rep_in, context=out_in + err_in)
            inplace_noisy.unlink()

            # (b) broken stdout-mode codemod emitting code on pass 1 and "" on pass 2 -> Red REF06!
            broken_stdout = _write_text(
                repo / "codemods" / "broken_stdout.py",
                (
                    "import pathlib, sys\n"
                    "raw = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')\n"
                    "if 'old_api(' in raw:\n"
                    "    sys.stdout.write(raw.replace('old_api(', 'new_api('))\n"
                ),
            )
            rc_bs, rep_bs, _, _ = _run_cli(
                [
                    str(repo),
                    "--verify-idempotent",
                    "--codemod",
                    str(broken_stdout),
                    "--json",
                ]
            )
            self._assert_red(rc_bs, rep_bs, "REF06", "W5-AgentHarness")
            broken_stdout.unlink()

            # 3) REF01-REF05 compound-statement descent (`if True:` and `match kind: case "x":`).
            comp_file = repo / "src" / "compound_smells.py"
            god_inside_if = (
                "if True:\n"
                "    class NestedGod:\n"
                + "".join(
                    f"        def op_{i}(self) -> int:\n            return {i}\n"
                    for i in range(16)
                )
            )
            flag_inside_if = (
                "if True:\n"
                "    def choose(is_fast: bool) -> int:\n"
                "        return 1 if is_fast else 0\n"
            )
            cqs_inside_if = (
                "if True:\n"
                "    class Stateful:\n"
                "        def __init__(self) -> None:\n"
                "            self.hits = 0\n\n"
                "        def get_hits(self) -> int:\n"
                "            self.hits += 1\n"
                "            return self.hits\n"
            )
            val_inside_if = (
                "if True:\n"
                "    def validate_payload(a: str, b: str) -> None:\n"
                "        if not a:\n"
                "            raise ValueError('a')\n"
                "        if not b:\n"
                "            raise TypeError('b')\n"
            )
            val_inside_match = (
                "def validate_kind(kind: str, a: str, b: str) -> None:\n"
                "    match kind:\n"
                "        case 'x':\n"
                "            if not a:\n"
                "                raise ValueError('missing a')\n"
                "            if not b:\n"
                "                raise ValueError('missing b')\n"
            )
            for label, code, expected_code, expected_wall in (
                ("ref01_if_true", god_inside_if, "REF01", "W3-MonolithLifecycle"),
                ("ref02_if_true", flag_inside_if, "REF02", "W3-MonolithLifecycle"),
                ("ref04_if_true", cqs_inside_if, "REF04", "W3-MonolithLifecycle"),
                ("ref05_if_true", val_inside_if, "REF05", "W1-Contract"),
                ("ref05_match_case", val_inside_match, "REF05", "W1-Contract"),
            ):
                with self.subTest(compound_descent=label):
                    _write_text(comp_file, code)
                    rc_cd, rep_cd, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_cd, rep_cd, expected_code, expected_wall)
            comp_file.unlink()

            # 4) REF04: imported global mutation (`import state; state.hits += 1`)
            # and walrus global mutation (`global COUNTER; return (COUNTER := COUNTER + 1)`).
            glob_file = repo / "src" / "global_cqs.py"
            for label, code in (
                (
                    "imported_module_attr_mutation",
                    (
                        "import state\n\n"
                        "def get_metric() -> int:\n"
                        "    state.hits += 1\n"
                        "    return 1\n"
                    ),
                ),
                (
                    "walrus_global_mutation",
                    (
                        "COUNTER = 0\n\n"
                        "def get_next_id() -> int:\n"
                        "    global COUNTER\n"
                        "    return (COUNTER := COUNTER + 1)\n"
                    ),
                ),
            ):
                with self.subTest(ref04_global=label):
                    _write_text(glob_file, code)
                    rc_gl, rep_gl, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_gl, rep_gl, "REF04", "W3-MonolithLifecycle")
            glob_file.unlink()

            # 5) REF06: deleted test file (`git rm tests/test_core.py`) under phase="refactoring" + --diff-only.
            git_repo = _populate_clean_repo(root / "git_del_repo")
            _init_git_repo(git_repo)
            _write_text(
                git_repo / "tests" / "test_core.py",
                "def test_core() -> None:\n    assert 1 == 1\n",
            )
            _git(git_repo, "add", ".")
            _git(git_repo, "commit", "-m", "baseline with test_core")
            _git(git_repo, "rm", "tests/test_core.py")
            rc_rm, rep_rm, _, _ = _run_cli(
                [str(git_repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_rm, rep_rm, "REF06", "W5-AgentHarness")

            # 6) Symlinked-root-alias escape: alias_repo -> real_repo, real_repo/evil_dir -> outside_dir.
            real_repo = _populate_clean_repo(root / "real_repo")
            alias_repo = root / "alias_repo"
            os.symlink(real_repo, alias_repo)
            outside_dir = root / "outside_dir"
            _write_json(outside_dir / "codemod_manifest.json", _sample_manifest())
            os.symlink(outside_dir, real_repo / "evil_dir")

            rc_al_ok, rep_al_ok, out_al_ok, err_al_ok = _run_cli(
                [
                    str(alias_repo),
                    "--manifest",
                    str(alias_repo / "codemod_manifest.json"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_al_ok, rep_al_ok, context=out_al_ok + err_al_ok)

            rc_al_esc, rep_al_esc, out_al_esc, err_al_esc = _run_cli(
                [
                    str(alias_repo),
                    "--manifest",
                    str(alias_repo / "evil_dir" / "codemod_manifest.json"),
                    "--json",
                ]
            )
            self._assert_fatal(
                rc_al_esc, rep_al_esc, "SYMLINK_ESCAPE", out_al_esc, err_al_esc
            )


if __name__ == "__main__":
    unittest.main()
