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
"""Red->Green mutation proofs and CLI tests for `audit_harness.py` (HRN01-HRN06)."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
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
    / "coding-agent-harness-engineering"
    / "scripts"
    / "audit_harness.py"
)


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    """Invokes `audit_harness.py` with `-B` to prevent bytecode creation."""
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def _run_git(repo: Path, *args: str) -> None:
    """Runs git inside an isolated temporary repository."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"git {' '.join(args)} failed ({proc.returncode}): "
            f"{proc.stderr or proc.stdout}"
        )


def _init_git_repo(repo: Path) -> None:
    """Initializes a fresh temporary git repository with example identity."""
    _run_git(repo, "init")
    _run_git(repo, "config", "user.name", "Harness Tester")
    _run_git(repo, "config", "user.email", "tester@example.com")
    _run_git(repo, "config", "commit.gpgsign", "false")


def _write(path: Path, content: str) -> None:
    """Writes UTF-8 text creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_json(path: Path, payload: Any) -> None:
    """Writes formatted JSON to `path`."""
    _write(path, json.dumps(payload, indent=2) + "\n")


def _base_valid_manifest() -> dict[str, Any]:
    """Returns a minimal valid `harness.json` satisfying HRN01-HRN06."""
    return {
        "guides": [
            {
                "id": "domain-imports",
                "enforcement_type": "computational",
                "category": "imports",
                "sensor_id": "layer-check",
            }
        ],
        "sensors": [
            {
                "id": "layer-check",
                "kind": "computational",
                "category": "imports",
                "stage": "inner_loop",
                "command": "python3 -B scripts/check_layers.py",
                "timeout_seconds": 3,
                "instruction": (
                    "Invert disallowed imports via a typed port in `domain/ports.py`."
                ),
            }
        ],
        "layer_rules": [
            {
                "from_glob": "domain/**",
                "forbid_imports": ["adapters", "vendor_sdk"],
            }
        ],
        "max_file_lines": 500,
        "max_complexity": 12,
        "exempt_paths": ["legacy/**"],
    }


def _complex_function_source(name: str, *, allow_comment: bool = False) -> str:
    """Generates a Python function with McCabe complexity > 12 (14)."""
    suffix = "  # harness: allow-complexity -- tabular dispatch" if allow_comment else ""
    return (
        f"def {name}(x: int, items: list[int]) -> int:{suffix}\n"
        "    total = 0\n"
        "    if x == 1:\n"
        "        total += 1\n"
        "    elif x == 2:\n"
        "        total += 2\n"
        "    elif x == 3:\n"
        "        total += 3\n"
        "    elif x == 4:\n"
        "        total += 4\n"
        "    elif x == 5:\n"
        "        total += 5\n"
        "    elif x == 6:\n"
        "        total += 6\n"
        "    elif x == 7:\n"
        "        total += 7\n"
        "    if x > 0 and x < 100 and x != 50:\n"
        "        total += 10\n"
        "    for item in items:\n"
        "        if item > 0:\n"
        "            total += item\n"
        "    filtered = [v for v in items if v > 1 if v < 9]\n"
        "    assert total >= 0\n"
        "    return total + (1 if filtered else 0)\n"
    )


class AuditHarnessMutationTests(unittest.TestCase):
    """Red->Green mutation proofs for HRN01-HRN06, --diff-only, and exit-2 handling."""

    def test_hrn01_feedforward_only_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: computational guide without sensor_id
            manifest = _base_valid_manifest()
            manifest["guides"].append({
                "id": "no-secrets",
                "enforcement_type": "computational",
                "category": "secrets",
            })
            _write_json(repo / "harness.json", manifest)

            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red.returncode, 1, red.stdout + red.stderr)
            data = json.loads(red.stdout)
            self.assertFalse(data["passed"])
            hrn01 = [f for f in data["findings"] if f["code"] == "HRN01"]
            self.assertEqual(len(hrn01), 1)
            self.assertEqual(hrn01[0]["wall"], "W5-AgentHarness")
            self.assertTrue(hrn01[0]["instruction"].strip())

            # Red 2: sensor script does not exist / escapes repo
            manifest["guides"][-1]["sensor_id"] = "secret-scan"
            manifest["sensors"].append({
                "id": "secret-scan",
                "kind": "computational",
                "category": "secrets",
                "stage": "pre_commit",
                "script": "../outside.py",
                "timeout_seconds": 4,
                "instruction": "Remove hardcoded secrets.",
            })
            _write_json(repo / "harness.json", manifest)
            red_escape = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red_escape.returncode, 1)
            self.assertIn(
                "HRN01",
                [f["code"] for f in json.loads(red_escape.stdout)["findings"]],
            )

            # Green: valid repo-local script file exists + semantic inferential guide ok
            _write(repo / "scripts/scan_secrets.py", "print('ok')\n")
            manifest["sensors"][-1]["script"] = "scripts/scan_secrets.py"
            manifest["guides"].append({
                "id": "clarity-guide",
                "enforcement_type": "inferential",
                "category": "semantics",
            })
            _write_json(repo / "harness.json", manifest)

            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            gdata = json.loads(green.stdout)
            self.assertTrue(gdata["passed"])
            self.assertEqual(gdata["error_count"], 0)

    def test_hrn02_non_actionable_sensor_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            manifest = _base_valid_manifest()
            manifest["sensors"][0]["instruction"] = "   "
            _write_json(repo / "harness.json", manifest)

            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red.returncode, 1)
            data = json.loads(red.stdout)
            hrn02 = [f for f in data["findings"] if f["code"] == "HRN02"]
            self.assertEqual(len(hrn02), 1)
            self.assertEqual(hrn02[0]["wall"], "W5-AgentHarness")
            self.assertTrue(hrn02[0]["instruction"].strip())

            # Green: remediation fallback also accepted
            del manifest["sensors"][0]["instruction"]
            manifest["sensors"][0]["remediation"] = (
                "Move adapter imports behind a Protocol in `domain/ports.py`."
            )
            _write_json(repo / "harness.json", manifest)

            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertTrue(json.loads(green.stdout)["passed"])

    def test_hrn03_layer_fitness_glob_and_dot_boundaries_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "harness.json", _base_valid_manifest())
            # Direct child & nested child violations under domain/**
            _write(repo / "domain/direct.py", "import adapters.http\n")
            _write(repo / "domain/sub/nested.py", "from vendor_sdk import Client\n")
            _write(repo / "domain/rel_escape.py", "from ..adapters import gateway\n")
            # Must NOT false-positive: dot-boundary prefix + sibling directory name
            _write(
                repo / "domain/safe_names.py",
                "import adapters_helper\nfrom vendor_sdk_fake import MockClient\n",
            )
            _write(repo / "domain_v2/outside.py", "import adapters\n")

            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red.returncode, 1)
            data = json.loads(red.stdout)
            hrn03 = [f for f in data["findings"] if f["code"] == "HRN03"]
            flagged_paths = sorted(f["path"] for f in hrn03)
            self.assertEqual(
                flagged_paths,
                [
                    "domain/direct.py:1",
                    "domain/rel_escape.py:1",
                    "domain/sub/nested.py:1",
                ],
            )
            for finding in hrn03:
                self.assertEqual(finding["wall"], "W2-Parity")
                self.assertTrue(finding["instruction"].strip())

            # Green: replace forbidden imports with domain port imports
            _write(repo / "domain/direct.py", "from domain import ports\n")
            _write(repo / "domain/sub/nested.py", "from domain import ports\n")
            _write(repo / "domain/rel_escape.py", "from . import ports\n")

            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertTrue(json.loads(green.stdout)["passed"])

    def test_hrn04_missing_left_shift_fast_sensor_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            manifest = _base_valid_manifest()
            # Slow inner_loop (>10s) + fast post_merge (wrong stage) + fast inferential
            manifest["sensors"] = [
                {
                    "id": "layer-check",
                    "kind": "computational",
                    "category": "imports",
                    "stage": "post_merge",
                    "command": "python3 -B scripts/check.py",
                    "timeout_seconds": 3,
                    "instruction": "Invert disallowed imports through a typed domain port.",
                },
                {
                    "id": "slow-inner",
                    "kind": "computational",
                    "category": "tests",
                    "stage": "inner_loop",
                    "command": "python3 -B -m unittest",
                    "timeout_seconds": 25,
                    "instruction": "Fix failing regression tests before committing changes.",
                },
                {
                    "id": "fast-llm",
                    "kind": "inferential",
                    "category": "semantics",
                    "stage": "inner_loop",
                    "command": "python3 -B scripts/llm_review.py",
                    "timeout_seconds": 4,
                    "instruction": "Simplify over-engineered abstractions into cohesive helpers.",
                },
            ]
            _write_json(repo / "harness.json", manifest)

            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red.returncode, 1)
            data = json.loads(red.stdout)
            hrn04 = [f for f in data["findings"] if f["code"] == "HRN04"]
            self.assertEqual(len(hrn04), 1)
            self.assertEqual(hrn04[0]["wall"], "W5-AgentHarness")
            self.assertTrue(hrn04[0]["instruction"].strip())

            # Green: left-shift layer-check to pre_commit with timeout_seconds <= 10
            manifest["sensors"][0]["stage"] = "pre_commit"
            manifest["sensors"][0]["timeout_seconds"] = 10
            _write_json(repo / "harness.json", manifest)

            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertTrue(json.loads(green.stdout)["passed"])

    def test_hrn05_inferential_for_deterministic_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            manifest = _base_valid_manifest()
            manifest["sensors"].append({
                "id": "llm-secret-checker",
                "kind": "inferential",
                "category": "secrets",
                "stage": "scheduled",
                "command": "python3 -B scripts/review.py",
                "timeout_seconds": 30,
                "instruction": "Remove leaked tokens.",
            })
            _write_json(repo / "harness.json", manifest)

            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red.returncode, 1)
            data = json.loads(red.stdout)
            hrn05 = [f for f in data["findings"] if f["code"] == "HRN05"]
            self.assertEqual(len(hrn05), 1)
            self.assertEqual(hrn05[0]["wall"], "W5-AgentHarness")
            self.assertTrue(hrn05[0]["instruction"].strip())

            # Green: switch deterministic category sensor to computational
            manifest["sensors"][-1]["kind"] = "computational"
            _write_json(repo / "harness.json", manifest)

            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertTrue(json.loads(green.stdout)["passed"])

    def test_hrn06_complexity_file_length_and_exemptions_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            manifest = _base_valid_manifest()
            manifest["max_file_lines"] = 40
            manifest["max_complexity"] = 12
            _write_json(repo / "harness.json", manifest)

            # Red: complex function + oversized file
            _write(repo / "app/heavy.py", _complex_function_source("route_heavy"))
            _write(repo / "app/long_file.py", "x = 1\n" * 45)
            # Exempt path should NOT trigger HRN06
            _write(repo / "legacy/generated.py", _complex_function_source("gen_fn"))
            # Nested functions scored independently (each has complexity 4 <= 12)
            _write(
                repo / "app/nested_ok.py",
                (
                    "def outer(a: int) -> int:\n"
                    "    def inner(b: int) -> int:\n"
                    "        if b == 1:\n"
                    "            return 1\n"
                    "        if b == 2:\n"
                    "            return 2\n"
                    "        return 0\n"
                    "    return inner(a) if a > 0 else 0\n"
                ),
            )

            # Without --strict -> WARNING, exit 0
            warn_res = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(warn_res.returncode, 0, warn_res.stdout + warn_res.stderr)
            wdata = json.loads(warn_res.stdout)
            self.assertTrue(wdata["passed"])
            self.assertEqual(wdata["error_count"], 0)
            self.assertEqual(wdata["warning_count"], 2)
            self.assertTrue(all(f["code"] == "HRN06" for f in wdata["findings"]))
            self.assertTrue(
                all(f["wall"] == "W3-MonolithLifecycle" for f in wdata["findings"])
            )

            # With --strict -> ERROR, exit 1
            strict_res = _run_cli("--repo", str(repo), "--strict", "--json")
            self.assertEqual(strict_res.returncode, 1)
            sdata = json.loads(strict_res.stdout)
            self.assertFalse(sdata["passed"])
            self.assertEqual(sdata["error_count"], 2)
            self.assertEqual(sdata["warning_count"], 0)

            # Exemption via `# harness: allow-complexity` + trimmed long file -> Green
            _write(
                repo / "app/heavy.py",
                _complex_function_source("route_heavy", allow_comment=True),
            )
            _write(repo / "app/long_file.py", "x = 1\n" * 10)

            green = _run_cli("--repo", str(repo), "--strict", "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            gdata = json.loads(green.stdout)
            self.assertTrue(gdata["passed"])
            self.assertEqual(gdata["error_count"], 0)
            self.assertEqual(gdata["warning_count"], 0)

    def test_diff_only_git_tracked_untracked_and_span_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            _write_json(repo / "harness.json", _base_valid_manifest())
            # Pre-existing untouched violations committed in HEAD
            _write(repo / "domain/old_violation.py", "import adapters\n")
            _write(
                repo / "app/mixed.py",
                (
                    _complex_function_source("untouched_complex")
                    + "\n"
                    + _complex_function_source("edited_complex")
                    + "\n"
                    + "def clean_helper(v: int) -> int:\n"
                    + "    return v + 1\n"
                ),
            )
            _run_git(repo, "add", ".")
            _run_git(repo, "commit", "-m", "chore: baseline")

            # 1. Clean edit to clean_helper -> untouched violations ignored -> exit 0
            mixed_path = repo / "app/mixed.py"
            orig_mixed = mixed_path.read_text(encoding="utf-8")
            _write(mixed_path, orig_mixed.replace("return v + 1", "return v + 2"))

            clean_diff = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self.assertEqual(clean_diff.returncode, 0, clean_diff.stdout + clean_diff.stderr)
            cdata = json.loads(clean_diff.stdout)
            self.assertTrue(cdata["passed"])
            self.assertTrue(cdata["diff_only"])
            self.assertEqual(cdata["findings"], [])

            # 2. Edit a line inside edited_complex body -> span overlap flags ONLY edited_complex
            _write(
                mixed_path,
                orig_mixed.replace(
                    "def edited_complex(x: int, items: list[int]) -> int:\n    total = 0",
                    "def edited_complex(x: int, items: list[int]) -> int:\n    total = 1",
                ),
            )
            span_diff = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self.assertEqual(span_diff.returncode, 1)
            sdata = json.loads(span_diff.stdout)
            self.assertEqual(len(sdata["findings"]), 1)
            self.assertEqual(sdata["findings"][0]["code"], "HRN06")
            self.assertIn("edited_complex", sdata["findings"][0]["message"])

            # Restore mixed.py so next check isolates untracked file detection
            _write(mixed_path, orig_mixed)

            # 3. Untracked brand-new file with HRN03 violation MUST fail under --diff-only
            _write(repo / "domain/brand_new.py", "import vendor_sdk\n")
            untracked_res = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self.assertEqual(untracked_res.returncode, 1)
            udata = json.loads(untracked_res.stdout)
            self.assertEqual([f["code"] for f in udata["findings"]], ["HRN03"])
            self.assertEqual(udata["findings"][0]["path"], "domain/brand_new.py:1")

            # 4. Multi-line import span overlap + invalid --base-ref exit 2
            (repo / "domain/brand_new.py").unlink()
            _write(
                repo / "domain/multiline.py",
                "from adapters import (\n    client,\n)\n",
            )
            _run_git(repo, "add", "domain/multiline.py")
            _run_git(repo, "commit", "-m", "chore: multiline baseline")
            _write(
                repo / "domain/multiline.py",
                "from adapters import (\n    client,\n    extra,\n)\n",
            )
            ml_res = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self.assertEqual(ml_res.returncode, 1)
            self.assertEqual([f["code"] for f in json.loads(ml_res.stdout)["findings"]], ["HRN03"])

            bad_ref = _run_cli(
                "--repo", str(repo), "--diff-only", "--base-ref", "nonexistent_ref", "--json"
            )
            self.assertEqual(bad_ref.returncode, 2)
            self.assertEqual(json.loads(bad_ref.stdout)["error"], "INVALID_BASE_REF")

    def test_diff_only_zero_commit_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            _write_json(repo / "harness.json", _base_valid_manifest())
            _write(repo / "domain/staged_bad.py", "import adapters\n")
            _run_git(repo, "add", "harness.json", "domain/staged_bad.py")
            _write(repo / "domain/untracked_bad.py", "import vendor_sdk\n")

            res = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
            data = json.loads(res.stdout)
            paths = sorted(f["path"] for f in data["findings"])
            self.assertEqual(
                paths,
                ["domain/staged_bad.py:1", "domain/untracked_bad.py:1"],
            )

    def test_changed_files_without_git(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "harness.json", _base_valid_manifest())
            _write(repo / "domain/untouched_bad.py", "import adapters\n")
            _write(repo / "domain/clean.py", "x = 1\n")

            res = _run_cli(
                "--repo",
                str(repo),
                "--diff-only",
                "--changed-files",
                "domain/clean.py",
                "--strict",
                "--json",
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(json.loads(res.stdout)["passed"])

    def test_manifest_absent_runs_hrn06_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write(repo / "app/ok.py", "def add(a: int, b: int) -> int:\n    return a + b\n")
            clean = _run_cli("--repo", str(repo), "--strict", "--json")
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)

            _write(repo / "app/heavy.py", _complex_function_source("too_branchy"))
            red = _run_cli("--repo", str(repo), "--strict", "--json")
            self.assertEqual(red.returncode, 1)
            self.assertEqual([f["code"] for f in json.loads(red.stdout)["findings"]], ["HRN06"])

    def test_exit_2_fail_closed_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write(repo / "app/clean.py", "x = 1\n")

            # 1. Non-git directory with --diff-only -> exit 2 JSON
            non_git = _run_cli("--repo", str(repo), "--diff-only", "--json")
            self.assertEqual(non_git.returncode, 2)
            ng_data = json.loads(non_git.stdout)
            self.assertFalse(ng_data["passed"])
            self.assertEqual(ng_data["error"], "NOT_A_GIT_REPO")
            self.assertEqual(ng_data["tool"], "audit_harness")

            # 2. Explicit missing --manifest -> exit 2 JSON
            missing = _run_cli(
                "--repo", str(repo), "--manifest", "missing.json", "--json"
            )
            self.assertEqual(missing.returncode, 2)
            self.assertEqual(json.loads(missing.stdout)["error"], "MANIFEST_NOT_FOUND")

            # 3. Malformed JSON in harness.json -> exit 2 JSON
            _write(repo / "harness.json", "{not valid json")
            malformed = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(malformed.returncode, 2)
            self.assertEqual(json.loads(malformed.stdout)["error"], "MANIFEST_INVALID_JSON")

            # 4. Invalid schema type (bool for max_complexity) -> exit 2 JSON
            bad_schema = _base_valid_manifest()
            bad_schema["max_complexity"] = True
            _write_json(repo / "harness.json", bad_schema)
            schema_res = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(schema_res.returncode, 2)
            self.assertEqual(
                json.loads(schema_res.stdout)["error"],
                "MANIFEST_INVALID_SCHEMA",
            )

            # 5. Python syntax error -> exit 2 JSON
            _write_json(repo / "harness.json", _base_valid_manifest())
            _write(repo / "app/broken_syntax.py", "def broken(:\n    pass\n")
            syn = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(syn.returncode, 2)
            self.assertEqual(json.loads(syn.stdout)["error"], "SYNTAX_ERROR")

            # 6. Argparse usage error with --json -> exit 2 valid JSON on stdout
            bad_cli = _run_cli("--unknown-flag", "--json")
            self.assertEqual(bad_cli.returncode, 2)
            cli_data = json.loads(bad_cli.stdout)
            self.assertEqual(cli_data["tool"], "audit_harness")
            self.assertEqual(cli_data["error"], "CLI_USAGE_ERROR")
            self.assertFalse(cli_data["passed"])

            # 7. Missing --repo directory + plain text mode exit 2
            no_repo = _run_cli("--repo", str(repo / "does_not_exist"), "--json")
            self.assertEqual(no_repo.returncode, 2)
            self.assertEqual(json.loads(no_repo.stdout)["error"], "REPO_NOT_FOUND")

            no_repo_text = _run_cli("--repo", str(repo / "does_not_exist"))
            self.assertEqual(no_repo_text.returncode, 2)
            self.assertIn("REPO_NOT_FOUND", no_repo_text.stderr)

    def test_hrn04_empty_sensors_and_text_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "harness.json", {"sensors": []})
            red = _run_cli("--repo", str(repo))
            self.assertEqual(red.returncode, 1)
            self.assertIn("HRN04", red.stdout)
            self.assertIn("FAILED", red.stdout)

            _write_json(repo / "harness.json", _base_valid_manifest())
            green = _run_cli("--repo", str(repo))
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertIn("PASSED", green.stdout)

    def test_mut03_hrn01_missing_script_not_masked_by_command_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            manifest = _base_valid_manifest()
            # Red: non-empty command paired with missing repo script MUST still emit HRN01
            # and MUST NOT satisfy HRN04 when it is the sole fast sensor.
            manifest["sensors"][0]["script"] = "scripts/missing_layer_check.py"
            _write_json(repo / "harness.json", manifest)

            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red.returncode, 1, red.stdout + red.stderr)
            codes = {f["code"] for f in json.loads(red.stdout)["findings"]}
            self.assertIn("HRN01", codes)
            self.assertIn("HRN04", codes)

            # Green: create the declared repo-local script file
            _write(repo / "scripts/missing_layer_check.py", "print('ok')\n")
            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertTrue(json.loads(green.stdout)["passed"])

    def test_mut03_hrn04_hollow_unlinked_fast_sensor_rejected_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: unlinked fast inner_loop sensor with empty command & no script
            manifest = {
                "guides": [],
                "sensors": [
                    {
                        "id": "hollow-fast",
                        "kind": "computational",
                        "category": "imports",
                        "stage": "inner_loop",
                        "command": "   ",
                        "timeout_seconds": 2,
                        "instruction": (
                            "Invert disallowed adapter imports behind a domain Protocol."
                        ),
                    }
                ],
            }
            _write_json(repo / "harness.json", manifest)

            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red.returncode, 1, red.stdout + red.stderr)
            codes = {f["code"] for f in json.loads(red.stdout)["findings"]}
            self.assertIn("HRN01", codes)
            self.assertIn("HRN04", codes)

            # Green: provide runnable command on the fast sensor
            manifest["sensors"][0]["command"] = "python3 -B scripts/check_layers.py"
            _write_json(repo / "harness.json", manifest)

            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertTrue(json.loads(green.stdout)["passed"])

    def test_mut03_hrn02_placeholder_instructions_rejected_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for bad_instr in ("x", "fix it", "Fix imports.", "12345678901"):
                manifest = _base_valid_manifest()
                manifest["sensors"][0]["instruction"] = bad_instr
                _write_json(repo / "harness.json", manifest)

                red = _run_cli("--repo", str(repo), "--json")
                self.assertEqual(
                    red.returncode,
                    1,
                    f"Expected HRN02 failure for placeholder {bad_instr!r}",
                )
                hrn02 = [
                    f for f in json.loads(red.stdout)["findings"] if f["code"] == "HRN02"
                ]
                self.assertEqual(len(hrn02), 1)
                self.assertEqual(hrn02[0]["wall"], "W5-AgentHarness")

            # Green: concrete multi-word instruction (>= 12 chars, >= 3 words)
            manifest = _base_valid_manifest()
            manifest["sensors"][0]["instruction"] = (
                "Invert disallowed imports via a typed port in `domain/ports.py`."
            )
            _write_json(repo / "harness.json", manifest)
            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertTrue(json.loads(green.stdout)["passed"])

    def test_mut03_hrn03_dynamic_importlib_imports_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "harness.json", _base_valid_manifest())
            # Red: dynamic imports via importlib.import_module, aliased import_module,
            # relative package= resolution, and __import__
            _write(
                repo / "domain/dyn_direct.py",
                (
                    "import importlib\n"
                    "mod = importlib.import_module('adapters.stripe')\n"
                ),
            )
            _write(
                repo / "domain/sub/dyn_alias.py",
                (
                    "from importlib import import_module as load_mod\n"
                    "import importlib as imp\n"
                    "a = load_mod('.stripe', package='adapters')\n"
                    "b = imp.import_module(name='vendor_sdk.client')\n"
                    "c = __import__('adapters.billing')\n"
                ),
            )
            # Safe dynamic import: dot-boundary prefix must NOT false-positive
            _write(
                repo / "domain/dyn_safe.py",
                (
                    "import importlib\n"
                    "ok = importlib.import_module('adapters_helper')\n"
                ),
            )

            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(red.returncode, 1, red.stdout + red.stderr)
            hrn03 = [
                f for f in json.loads(red.stdout)["findings"] if f["code"] == "HRN03"
            ]
            flagged = sorted(f["path"] for f in hrn03)
            self.assertEqual(
                flagged,
                [
                    "domain/dyn_direct.py:2",
                    "domain/sub/dyn_alias.py:3",
                    "domain/sub/dyn_alias.py:4",
                    "domain/sub/dyn_alias.py:5",
                ],
            )
            for item in hrn03:
                self.assertEqual(item["wall"], "W2-Parity")
                self.assertTrue(item["instruction"].strip())

            # Green: remove dynamic imports of forbidden layers
            _write(repo / "domain/dyn_direct.py", "from domain import ports\n")
            _write(repo / "domain/sub/dyn_alias.py", "from domain import ports\n")
            green = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(green.returncode, 0, green.stdout + green.stderr)
            self.assertTrue(json.loads(green.stdout)["passed"])

    def test_regression_non_utf8_and_nonfinite_json_fail_closed(self) -> None:
        """Non-UTF-8 source/manifest bytes and JSON NaN/Infinity fail closed with exit 2."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Non-UTF-8 Python source file must exit 2 with valid JSON, no traceback.
            bin_py_repo = root / "bin_py_repo"
            bin_py_repo.mkdir()
            (bin_py_repo / "bad_utf8.py").write_bytes(b"\xff\xfe\x00def x(): pass\n")
            res_py = _run_cli("--repo", str(bin_py_repo), "--json")
            self.assertEqual(res_py.returncode, 2, res_py.stdout + res_py.stderr)
            self.assertNotIn("Traceback", res_py.stdout + res_py.stderr)
            data_py = json.loads(res_py.stdout)
            self.assertFalse(data_py["passed"])
            self.assertTrue(data_py.get("error"))

            # 2. Non-UTF-8 harness.json must exit 2 with valid JSON, no traceback.
            clean_repo = root / "clean_repo"
            clean_repo.mkdir()
            _write(clean_repo / "clean.py", "VALUE = 1\n")
            bin_manifest = root / "bad_manifest.json"
            bin_manifest.write_bytes(b"\xff\xfe\x00")
            res_m = _run_cli(
                "--repo", str(clean_repo), "--manifest", str(bin_manifest), "--json"
            )
            self.assertEqual(res_m.returncode, 2, res_m.stdout + res_m.stderr)
            self.assertNotIn("Traceback", res_m.stdout + res_m.stderr)
            data_m = json.loads(res_m.stdout)
            self.assertFalse(data_m["passed"])
            self.assertTrue(data_m.get("error"))

            # 3. Non-standard JSON NaN / Infinity in timeout_seconds must exit 2.
            for token in ("NaN", "Infinity"):
                mf = root / f"manifest_{token}.json"
                mf.write_text(
                    '{"sensors": [{"id": "s1", "kind": "computational", '
                    '"category": "syntax", "stage": "inner_loop", '
                    f'"command": "echo ok", "timeout_seconds": {token}, '
                    '"instruction": "Fix syntax errors before committing."}]}',
                    encoding="utf-8",
                )
                res_nf = _run_cli(
                    "--repo", str(clean_repo), "--manifest", str(mf), "--json"
                )
                self.assertEqual(res_nf.returncode, 2, res_nf.stdout + res_nf.stderr)
                self.assertNotIn("Traceback", res_nf.stdout + res_nf.stderr)
                data_nf = json.loads(res_nf.stdout)
                self.assertFalse(data_nf["passed"])

    def test_regression_deeply_nested_ast_no_recursion_error(self) -> None:
        """Valid deeply nested AST expressions must not crash with RecursionError."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            expr = " + ".join(["x"] * 1500)
            _write(repo / "deep.py", f"def calc(x):\n    return {expr}\n")
            res = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertNotIn("Traceback", res.stdout + res.stderr)
            self.assertTrue(json.loads(res.stdout)["passed"])

    def test_regression_diff_only_spaces_subdir_and_pure_rename(self) -> None:
        """--diff-only catches space filenames, subdirectory untracked files, and pure git mv."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Tracked file with spaces in filename (git appends trailing tab on +++ b/...).
            sp_repo = root / "spaces"
            sp_repo.mkdir()
            _write_json(
                sp_repo / "harness.json",
                {"layer_rules": [{"from_glob": "domain/**", "forbid_imports": ["vendor_sdk"]}]},
            )
            _write(sp_repo / "domain/my file.py", "X = 1\n")
            _init_git_repo(sp_repo)
            _run_git(sp_repo, "add", "-A")
            _run_git(sp_repo, "commit", "-m", "baseline")
            _write(sp_repo / "domain/my file.py", "import vendor_sdk\n")
            res_sp = _run_cli("--repo", str(sp_repo), "--diff-only", "--json")
            self.assertEqual(res_sp.returncode, 1, res_sp.stdout + res_sp.stderr)
            sp_data = json.loads(res_sp.stdout)
            self.assertIn("domain/my file.py", sp_data["checked_files"])
            self.assertIn("HRN03", [f["code"] for f in sp_data["findings"]])

            # 2. Pure git mv moving a file with forbidden import into a restricted layer.
            mv_repo = root / "rename"
            mv_repo.mkdir()
            _write_json(
                mv_repo / "harness.json",
                {"layer_rules": [{"from_glob": "domain/**", "forbid_imports": ["vendor_sdk"]}]},
            )
            _write(mv_repo / "adapters/sdk_user.py", "import vendor_sdk\n")
            _write(mv_repo / "domain/__init__.py", "")
            _init_git_repo(mv_repo)
            _run_git(mv_repo, "add", "-A")
            _run_git(mv_repo, "commit", "-m", "baseline")
            _run_git(mv_repo, "mv", "adapters/sdk_user.py", "domain/sdk_user.py")
            res_mv = _run_cli("--repo", str(mv_repo), "--diff-only", "--json")
            self.assertEqual(res_mv.returncode, 1, res_mv.stdout + res_mv.stderr)
            self.assertIn(
                "HRN03", [f["code"] for f in json.loads(res_mv.stdout)["findings"]]
            )

            # 3. Subdirectory --repo inside outer git repo must still scan untracked files.
            outer = root / "outer_git"
            sub = outer / "subpkg"
            sub.mkdir(parents=True)
            _write_json(
                sub / "harness.json",
                {"layer_rules": [{"from_glob": "domain/**", "forbid_imports": ["vendor_sdk"]}]},
            )
            _write(sub / "domain/clean.py", "X = 1\n")
            _init_git_repo(outer)
            _run_git(outer, "add", "-A")
            _run_git(outer, "commit", "-m", "baseline")
            _write(sub / "domain/new_untracked.py", "import vendor_sdk\n")
            res_sub = _run_cli("--repo", str(sub), "--diff-only", "--json")
            self.assertEqual(res_sub.returncode, 1, res_sub.stdout + res_sub.stderr)
            sub_data = json.loads(res_sub.stdout)
            self.assertIn("domain/new_untracked.py", sub_data["checked_files"])
            self.assertIn("HRN03", [f["code"] for f in sub_data["findings"]])

    def test_regression_changed_files_fail_closed_empty_missing_and_outside(self) -> None:
        """Empty, whitespace, missing, or escaping `--changed-files` fail closed exit 2."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.py"
            _write(outside, "X = 1\n")
            repo = root / "repo"
            repo.mkdir()
            _write_json(repo / "harness.json", _base_valid_manifest())
            _write(repo / "domain/clean.py", "X = 1\n")

            for empty_val in ("", "   ", ",,,"):
                res = _run_cli(
                    "--repo",
                    str(repo),
                    "--diff-only",
                    "--changed-files",
                    empty_val,
                    "--json",
                )
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
                data = json.loads(res.stdout)
                self.assertFalse(data["passed"])
                self.assertEqual(data["error"], "INVALID_CHANGED_FILES")

            missing_res = _run_cli(
                "--repo",
                str(repo),
                "--changed-files",
                "domain/does_not_exist.py",
                "--json",
            )
            self.assertEqual(missing_res.returncode, 2, missing_res.stdout + missing_res.stderr)
            self.assertEqual(json.loads(missing_res.stdout)["error"], "CHANGED_FILE_NOT_FOUND")

            outside_res = _run_cli(
                "--repo",
                str(repo),
                "--changed-files",
                "../outside.py",
                "--json",
            )
            self.assertEqual(outside_res.returncode, 2, outside_res.stdout + outside_res.stderr)
            self.assertEqual(json.loads(outside_res.stdout)["error"], "CHANGED_FILE_OUTSIDE_REPO")

    def test_regression_diff_only_skips_skip_dirs(self) -> None:
        """`--diff-only` filters SKIP_DIRS (e.g. `.venv/`) consistently with full scans."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            manifest = _base_valid_manifest()
            manifest["layer_rules"] = [
                {"from_glob": "**", "forbid_imports": ["vendor_sdk"]}
            ]
            _write_json(repo / "harness.json", manifest)
            _write(repo / "app/clean.py", "X = 1\n")
            _run_git(repo, "add", "-A")
            _run_git(repo, "commit", "-m", "baseline")

            # Un-gitignored `.venv/pkg.py` must be skipped in both full and --diff-only runs.
            _write(repo / ".venv/pkg.py", "import vendor_sdk\n")
            full_res = _run_cli("--repo", str(repo), "--strict", "--json")
            self.assertEqual(full_res.returncode, 0, full_res.stdout + full_res.stderr)

            diff_res = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self.assertEqual(diff_res.returncode, 0, diff_res.stdout + diff_res.stderr)
            diff_data = json.loads(diff_res.stdout)
            self.assertTrue(diff_data["passed"])
            self.assertNotIn(".venv/pkg.py", diff_data["checked_files"])

            # A real source file outside SKIP_DIRS still triggers HRN03 under --diff-only.
            _write(repo / "app/new_bad.py", "import vendor_sdk\n")
            bad_res = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self.assertEqual(bad_res.returncode, 1, bad_res.stdout + bad_res.stderr)
            self.assertIn("HRN03", [f["code"] for f in json.loads(bad_res.stdout)["findings"]])


if __name__ == "__main__":
    unittest.main()
