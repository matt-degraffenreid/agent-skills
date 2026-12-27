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
"""Red->Green mutation proofs and CLI tests for `check_llm_boundaries.py` (DSL01-DSL06)."""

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
    / "llm-dsl-and-structured-boundaries"
    / "scripts"
    / "check_llm_boundaries.py"
)


def _run_cli(
    *args: str, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Invokes `check_llm_boundaries.py` with `-B` to avoid bytecode creation."""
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
        "GIT_AUTHOR_NAME": "Boundary Tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "Boundary Tester",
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
    _run_git(repo, "config", "user.name", "Boundary Tester")
    _run_git(repo, "config", "user.email", "tester@example.com")
    _run_git(repo, "config", "commit.gpgsign", "false")


def _write(path: Path, content: str) -> None:
    """Writes UTF-8 text creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_json(path: Path, payload: Any) -> None:
    """Writes formatted JSON to `path`."""
    _write(path, json.dumps(payload, indent=2) + "\n")


def _setup_valid_repo(repo: Path) -> dict[str, Any]:
    """Populates minimal valid validator/eval/template files and returns a clean manifest."""
    _write(
        repo / "validators/order_dsl.py",
        "def validate_order(payload: dict) -> dict:\n    return payload\n",
    )
    _write_json(
        repo / "evals/order_cases.json",
        [{"id": "case-1", "input": "create order", "expected": {"action": "create"}}],
    )
    _write(
        repo / "prompts/order_v1.md",
        (
            "# Order Intent Parser\n\n"
            "Emit a valid JSON object matching the OrderAction schema.\n"
            "Example: {\"action\": \"create\", \"item_id\": \"sku-1\"}\n"
        ),
    )
    manifest: dict[str, Any] = {
        "exempt_paths": ["legacy_prompts/**"],
        "prompts": [
            {
                "id": "order-intent",
                "version": "1.0.0",
                "template_path": "prompts/order_v1.md",
                "eval_fixture": "evals/order_cases.json",
                "output_validator": "validators/order_dsl.py",
                "output_mode": "json_schema",
            }
        ],
        "tools": [
            {
                "name": "dispatch_order",
                "description": "Validate and dispatch a typed order command into the domain service.",
                "parameters": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["action", "query"],
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["create", "cancel"],
                            "description": "Bounded order operation discriminator.",
                        },
                        "query": {
                            "type": ["string", "null"],
                            "description": "Optional free-text search summary for operators.",
                        },
                        "tags": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of normalized order tags.",
                        },
                        "metadata": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["source"],
                            "description": "Nested caller attribution object.",
                            "properties": {
                                "source": {
                                    "type": "string",
                                    "description": "Originating channel identifier.",
                                }
                            },
                        },
                    },
                },
            }
        ],
    }
    _write_json(repo / "llm_boundaries.json", manifest)
    return manifest


def _bloated_business_prompt() -> str:
    """Returns prompt text leaking >= 4 business-rule conditional/formula lines."""
    return (
        "# Pricing Rules\n"
        "If order_total > 100 then apply a 10% loyalty rebate.\n"
        "Else if tier == 'gold' then apply 15% discount.\n"
        "Otherwise charge standard shipping.\n"
        "When region is international apply customs surcharge.\n"
        "Tax rate = 8 percent on taxable line items.\n"
    )


class CheckLlmBoundariesTests(unittest.TestCase):
    """Black-box Red->Green mutation proofs and hardening regressions for DSL01-DSL06."""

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
        self.assertEqual(data.get("tool"), "check_llm_boundaries")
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
        self.assertEqual(data.get("tool"), "check_llm_boundaries")
        self.assertTrue(data.get("passed"))
        self.assertEqual(data.get("error_count"), 0)
        self.assertEqual(data.get("warning_count"), 0)
        return data

    def _assert_exit_2_json(self, proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
        self.assertEqual(
            proc.returncode, 2, f"Expected exit 2:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        data = self._parse_json(proc)
        self.assertEqual(data.get("tool"), "check_llm_boundaries")
        self.assertFalse(data.get("passed"))
        self.assertTrue(isinstance(data.get("error"), str) and data["error"].strip())
        self.assertTrue(isinstance(data.get("message"), str) and data["message"].strip())
        self.assertTrue(isinstance(data.get("instruction"), str) and data["instruction"].strip())
        return data

    def test_dsl01_strict_nested_tool_schemas_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: Missing nested additionalProperties:false, required referencing unknown key,
            # property missing type, array missing items, object missing properties.
            manifest = _setup_valid_repo(repo)
            params = manifest["tools"][0]["parameters"]
            params["required"].append("ghost_field")
            params["properties"]["metadata"]["additionalProperties"] = True
            params["properties"]["tags"].pop("items")
            params["properties"]["untyped"] = {"description": "Missing type field."}
            params["properties"]["open_obj"] = {
                "type": "object",
                "additionalProperties": False,
                "required": [],
                "description": "Object missing properties dict.",
            }
            _write_json(repo / "llm_boundaries.json", manifest)

            red = _run_cli("--repo", str(repo), "--json")
            matches = self._assert_red(red, "DSL01", "W1-Contract")
            self.assertGreaterEqual(len(matches), 5)

            # Green: Restore strict schema including union type ["string", "null"].
            _setup_valid_repo(repo)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_dsl02_unvalidated_llm_output_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _setup_valid_repo(repo)

            # Red: Bare llm_output, call-assigned response, attr/subscript chains into
            # eval, regex scraping, and unvalidated json.loads.
            _write(
                repo / "app/llm_consumer.py",
                (
                    "import json\n"
                    "import os\n"
                    "import re\n"
                    "import subprocess\n\n"
                    "PAT = re.compile(r'action=(\\w+)')\n\n"
                    "def bad_eval(llm_output: str) -> object:\n"
                    "    return eval(llm_output)\n\n"
                    "def bad_shell(llm_text: str) -> None:\n"
                    "    os.system(llm_text)\n"
                    "    subprocess.run(llm_text, shell=True)\n\n"
                    "def bad_regex(client, prompt: str) -> object:\n"
                    "    resp = client.responses.create(input=prompt)\n"
                    "    return re.search(r'id:(\\d+)', resp.text)\n\n"
                    "def bad_compiled_regex(llm_response) -> object:\n"
                    "    return PAT.findall(llm_response.content)\n\n"
                    "def bad_unvalidated_json(completion) -> dict:\n"
                    "    raw = completion.choices[0].message.content\n"
                    "    return json.loads(raw)\n\n"
                    "def bad_subscript_json(prompt: str) -> dict:\n"
                    "    result = ask_llm(prompt)\n"
                    "    return json.loads(result['output'])\n"
                ),
            )
            red = _run_cli("--repo", str(repo), "--json")
            matches = self._assert_red(red, "DSL02", "W5-AgentHarness")
            self.assertEqual(len(matches), 7)

            # Green + Exemptions: json.loads followed by validator call, DSL parser call,
            # and non-LLM json.loads / regex on local config.
            _write(
                repo / "app/llm_consumer.py",
                (
                    "import json\n"
                    "import re\n\n"
                    "def safe_json_validate(client, prompt: str) -> dict:\n"
                    "    resp = client.responses.create(input=prompt)\n"
                    "    data = json.loads(resp.text)\n"
                    "    return validate_action(data)\n\n"
                    "def safe_model_validate(completion) -> object:\n"
                    "    data = json.loads(completion.choices[0].message.content)\n"
                    "    return ActionSchema.model_validate(data)\n\n"
                    "def safe_non_llm_config(raw_cfg: str) -> tuple[dict, object]:\n"
                    "    cfg = json.loads(raw_cfg)\n"
                    "    match = re.search(r'v(\\d+)', cfg.get('ver', ''))\n"
                    "    return cfg, match\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_dsl03_output_validator_boundary_and_symlink_escape_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside_val = root / "outside_validator.py"
            _write(outside_val, "def validate(x): return x\n")
            repo = root / "repo"
            repo.mkdir()

            # Red 1: Missing output_validator + free_text mode without validator.
            manifest = _setup_valid_repo(repo)
            manifest["prompts"][0]["output_validator"] = ""
            manifest["prompts"][0]["output_mode"] = "free_text"
            _write_json(repo / "llm_boundaries.json", manifest)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "DSL03", "W1-Contract")

            # Red 2: Escaping via .. traversal.
            manifest["prompts"][0]["output_validator"] = "../outside_validator.py"
            _write_json(repo / "llm_boundaries.json", manifest)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "DSL03", "W1-Contract")

            # Red 3: External symlink inside repo escaping --repo.
            (repo / "validators/escape_link.py").symlink_to(outside_val)
            manifest["prompts"][0]["output_validator"] = "validators/escape_link.py"
            _write_json(repo / "llm_boundaries.json", manifest)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "DSL03", "W1-Contract")

            # Green: Concrete in-repo validator file.
            manifest["prompts"][0]["output_validator"] = "validators/order_dsl.py"
            manifest["prompts"][0]["output_mode"] = "json_schema"
            _write_json(repo / "llm_boundaries.json", manifest)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_dsl04_prompt_version_eval_fixture_and_template_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root / "external_eval.json", "[]\n")
            repo = root / "repo"
            repo.mkdir()

            # Red 1: Unpinned version ("latest") + empty eval_fixture + missing template_path.
            manifest = _setup_valid_repo(repo)
            manifest["prompts"][0]["version"] = "latest"
            _write(repo / "evals/empty.json", "   \n")
            manifest["prompts"][0]["eval_fixture"] = "evals/empty.json"
            manifest["prompts"][0]["template_path"] = "prompts/missing.md"
            _write_json(repo / "llm_boundaries.json", manifest)
            red = _run_cli("--repo", str(repo), "--json")
            matches = self._assert_red(red, "DSL04", "W5-AgentHarness")
            self.assertGreaterEqual(len(matches), 3)

            # Red 2: Escaping eval_fixture via .. and external symlink.
            manifest["prompts"][0]["version"] = "v2.1.0"
            manifest["prompts"][0]["eval_fixture"] = "../external_eval.json"
            manifest["prompts"][0].pop("template_path")
            _write_json(repo / "llm_boundaries.json", manifest)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "DSL04", "W5-AgentHarness")

            (repo / "evals/link_escape.json").symlink_to(root / "external_eval.json")
            manifest["prompts"][0]["eval_fixture"] = "evals/link_escape.json"
            _write_json(repo / "llm_boundaries.json", manifest)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "DSL04", "W5-AgentHarness")

            # Green: v-prefixed semver, non-empty in-repo eval_fixture, optional template_path omitted.
            manifest["prompts"][0]["eval_fixture"] = "evals/order_cases.json"
            _write_json(repo / "llm_boundaries.json", manifest)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_dsl05_ambiguous_tool_schemas_and_strict_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            manifest = _setup_valid_repo(repo)
            tool = manifest["tools"][0]
            tool["description"] = "Runs tool"
            tool["parameters"]["properties"]["action"].pop("enum")
            tool["parameters"]["properties"]["query"].pop("description")
            _write_json(repo / "llm_boundaries.json", manifest)

            # Default mode: WARNING -> exit 0.
            warn_res = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(warn_res.returncode, 0, warn_res.stdout + warn_res.stderr)
            wdata = self._parse_json(warn_res)
            self.assertTrue(wdata["passed"])
            self.assertEqual(wdata["error_count"], 0)
            self.assertGreaterEqual(wdata["warning_count"], 3)
            for item in wdata["findings"]:
                self.assertEqual(item["code"], "DSL05")
                self.assertEqual(item["wall"], "W1-Contract")
                self.assertEqual(item["severity"], "WARNING")

            # --strict promotes DSL05 to ERROR -> exit 1.
            strict_res = _run_cli("--repo", str(repo), "--strict", "--json")
            strict_matches = self._assert_red(strict_res, "DSL05", "W1-Contract")
            self.assertEqual(len(strict_matches), wdata["warning_count"])

            # Green: Rich descriptions + enum on discriminator + free-text query without enum.
            _setup_valid_repo(repo)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_dsl06_domain_logic_in_prompts_exemptions_and_strict_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _setup_valid_repo(repo)

            # Red: Template file with >= 4 conditional/formula lines + Python prompt with SQL.
            _write(repo / "prompts/order_v1.md", _bloated_business_prompt())
            _write(
                repo / "app/prompts.py",
                (
                    'SYSTEM_PROMPT = """\n'
                    "Run this query directly:\n"
                    "SELECT * FROM orders WHERE customer_id = 42\n"
                    '"""\n'
                ),
            )
            # Exempt path should NOT fire DSL06.
            _write(
                repo / "legacy_prompts/old.py",
                f'BILLING_PROMPT = """\n{_bloated_business_prompt()}"""\n',
            )

            # Default mode: WARNING -> exit 0.
            warn_res = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(warn_res.returncode, 0, warn_res.stdout + warn_res.stderr)
            wdata = self._parse_json(warn_res)
            self.assertTrue(wdata["passed"])
            self.assertEqual(wdata["error_count"], 0)
            self.assertEqual(wdata["warning_count"], 2)
            for item in wdata["findings"]:
                self.assertEqual(item["code"], "DSL06")
                self.assertEqual(item["wall"], "W4-SpecPolyglot")
                self.assertNotIn("legacy_prompts/", item["path"])

            # --strict -> ERROR, exit 1.
            strict_res = _run_cli("--repo", str(repo), "--strict", "--json")
            self._assert_red(strict_res, "DSL06", "W4-SpecPolyglot")

            # Green + inline exemption: Clean template + documented inline allow on Python prompt.
            _setup_valid_repo(repo)
            _write(
                repo / "app/prompts.py",
                (
                    'SYSTEM_PROMPT = "SELECT * FROM orders WHERE id = 1"  '
                    "# dsl: allow-prompt-rules -- golden SQL dialect example\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_manifest_absent_runs_ast_rules_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write(repo / "app/clean.py", "def f(x: int) -> int:\n    return x + 1\n")
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            _write(repo / "app/bad.py", "def bad(llm_output):\n    return eval(llm_output)\n")
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "DSL02", "W5-AgentHarness")

    def test_diff_only_template_scoping_ast_spans_and_git_edges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            _init_git_repo(repo)
            _setup_valid_repo(repo)
            # Commit a pre-existing bloated template (DSL06) and an untouched DSL02 function.
            _write(repo / "prompts/order_v1.md", _bloated_business_prompt())
            _write(
                repo / "app/mixed.py",
                (
                    "def untouched_bad(llm_output: str) -> object:\n"
                    "    return eval(llm_output)\n\n"
                    "def edited_fn(x: int) -> int:\n"
                    "    return x + 1\n"
                ),
            )
            _run_git(repo, "add", "-A")
            _run_git(repo, "commit", "-m", "chore: baseline")

            # 1. Editing an unrelated Python function MUST NOT fail on untouched template_path DSL06
            #    or untouched DSL02 function under --diff-only --strict!
            mixed = repo / "app/mixed.py"
            orig = mixed.read_text(encoding="utf-8")
            _write(mixed, orig.replace("return x + 1", "return x + 2"))
            clean_diff = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            cdata = self._assert_green(clean_diff)
            self.assertTrue(cdata["diff_only"])

            # 2. Touching the bloated template_path itself MUST catch DSL06 under --diff-only --strict.
            _write(
                repo / "prompts/order_v1.md",
                _bloated_business_prompt() + "Extra note.\n",
            )
            tpl_diff = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self._assert_red(tpl_diff, "DSL06", "W4-SpecPolyglot")
            _run_git(repo, "checkout", "--", "prompts/order_v1.md")

            # 3. Touching the manifest file itself MUST check its referenced template_path for DSL06.
            manifest_data = json.loads((repo / "llm_boundaries.json").read_text(encoding="utf-8"))
            manifest_data["prompts"][0]["version"] = "1.0.1"
            _write_json(repo / "llm_boundaries.json", manifest_data)
            mf_diff = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self._assert_red(mf_diff, "DSL06", "W4-SpecPolyglot")
            _run_git(repo, "checkout", "--", "llm_boundaries.json")

            # Clean template for remaining git edge checks.
            _write(repo / "prompts/order_v1.md", "# Clean Prompt\nReturn JSON.\n")
            _write(mixed, orig)
            _run_git(repo, "add", "-A")
            _run_git(repo, "commit", "-m", "chore: clean template")

            # 4. AST span overlap catches newly added DSL02 in edited_fn only.
            _write(
                mixed,
                orig.replace(
                    "def edited_fn(x: int) -> int:\n    return x + 1",
                    "def edited_fn(llm_output: str) -> object:\n    return eval(llm_output)",
                ),
            )
            span_res = _run_cli("--repo", str(repo), "--diff-only", "--json")
            span_matches = self._assert_red(span_res, "DSL02", "W5-AgentHarness")
            self.assertEqual(len(span_matches), 1)
            self.assertTrue(span_matches[0]["path"].endswith(":5"))
            _write(mixed, orig)

            # 5. Untracked file caught under --diff-only.
            _write(repo / "app/untracked.py", "def f(llm_output):\n    return eval(llm_output)\n")
            self._assert_red(
                _run_cli("--repo", str(repo), "--diff-only", "--json"),
                "DSL02",
                "W5-AgentHarness",
            )
            (repo / "app/untracked.py").unlink()

            # 6. Pure git mv rename audited under --diff-only.
            _write(repo / "legacy_prompts/renamed.py", "def bad(llm_output):\n    return eval(llm_output)\n")
            _run_git(repo, "add", "legacy_prompts/renamed.py")
            _run_git(repo, "commit", "-m", "chore: add legacy file")
            _run_git(repo, "mv", "legacy_prompts/renamed.py", "app/renamed.py")
            self._assert_red(
                _run_cli("--repo", str(repo), "--diff-only", "--json"),
                "DSL02",
                "W5-AgentHarness",
            )
            _run_git(repo, "reset", "--hard", "HEAD")

            # 7. Spaced & non-ASCII filename caught under --diff-only (core.quotepath=false).
            _write(repo / "app/résumé parser.py", "X = 1\n")
            _run_git(repo, "add", "app/résumé parser.py")
            _run_git(repo, "commit", "-m", "chore: unicode file")
            _write(repo / "app/résumé parser.py", "def bad(llm_output):\n    return eval(llm_output)\n")
            uni_res = _run_cli("--repo", str(repo), "--diff-only", "--json")
            uni_matches = self._assert_red(uni_res, "DSL02", "W5-AgentHarness")
            self.assertIn("résumé parser.py", uni_matches[0]["path"])
            _run_git(repo, "checkout", "--", "app/résumé parser.py")

            # 8. SKIP_DIRS (`.venv/`) filtered in both full scan and --diff-only.
            _write(repo / ".venv/vendor_bad.py", "def f(llm_output):\n    return eval(llm_output)\n")
            diff_venv = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self._assert_green(diff_venv)
            self.assertNotIn(".venv/vendor_bad.py", self._parse_json(diff_venv)["checked_files"])
            full_venv = _run_cli("--repo", str(repo), "--json")
            self.assertNotIn(".venv/vendor_bad.py", self._parse_json(full_venv)["checked_files"])

            # 9. Invalid non-HEAD --base-ref fails closed exit 2.
            self._assert_exit_2_json(
                _run_cli("--repo", str(repo), "--diff-only", "--base-ref", "bad_ref_xyz", "--json")
            )

    def test_diff_only_zero_commit_and_changed_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 0-commit git repo fallback.
            zero = root / "zero"
            zero.mkdir()
            _init_git_repo(zero)
            _setup_valid_repo(zero)
            _write(zero / "app/staged.py", "def a(llm_output):\n    return eval(llm_output)\n")
            _run_git(zero, "add", "-A")
            _write(zero / "app/untracked.py", "def b(llm_output):\n    return exec(llm_output)\n")
            res = _run_cli("--repo", str(zero), "--diff-only", "--json")
            matches = self._assert_red(res, "DSL02", "W5-AgentHarness")
            self.assertEqual(len(matches), 2)

            # --changed-files valid CSV scoping + fail-closed cases outside git.
            _write(root / "outside.py", "X = 1\n")
            non_git = root / "non_git"
            non_git.mkdir()
            _setup_valid_repo(non_git)
            _write(non_git / "prompts/order_v1.md", _bloated_business_prompt())
            _write(non_git / "app/bad.py", "def f(llm_output):\n    return eval(llm_output)\n")
            _write(non_git / "app/clean.py", "X = 1\n")
            (non_git / "app/adir").mkdir(parents=True)

            # Scoping to clean.py ignores untouched bad.py and untouched bloated template.
            self._assert_green(
                _run_cli(
                    "--repo", str(non_git), "--diff-only", "--changed-files", "app/clean.py", "--strict", "--json"
                )
            )
            # Scoping to bloated template flags DSL06 under --strict.
            self._assert_red(
                _run_cli(
                    "--repo", str(non_git), "--changed-files", "prompts/order_v1.md", "--strict", "--json"
                ),
                "DSL06",
                "W4-SpecPolyglot",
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
            self._assert_exit_2_json(_run_cli("--bogus-flag", "--json"))
            text_err = _run_cli("--bogus-flag")
            self.assertEqual(text_err.returncode, 2)
            self.assertIn("ERROR", text_err.stderr)

            # 3. Explicit missing --manifest -> exit 2 JSON.
            self._assert_exit_2_json(
                _run_cli("--repo", str(repo), "--manifest", "nope.json", "--json")
            )

            # 4. Non-UTF-8 Python source and non-UTF-8 manifest -> exit 2 JSON, no traceback.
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
                '{"tools": [], "prompts": [], "extra": NaN}',
                '{"tools": [], "prompts": [], "extra": Infinity}',
                '["not-an-object"]',
                '{"tools": 123}',
                '{"prompts": "bad"}',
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

            # 7. Symlink escaping --repo during directory walk -> exact exit 0, absent from checked_files.
            outside_py = root / "outside_bad.py"
            _write(outside_py, "def f(llm_output):\n    return eval(llm_output)\n")
            sym_repo = root / "sym_repo"
            sym_repo.mkdir()
            _setup_valid_repo(sym_repo)
            (sym_repo / "escape_link.py").symlink_to(outside_py)
            sym_res = _run_cli("--repo", str(sym_repo), "--strict", "--json")
            sym_data = self._assert_green(sym_res)
            self.assertNotIn("escape_link.py", sym_data.get("checked_files", []))

            # 8. Deeply nested AST expression (1500+ ops) & deeply nested JSON schema -> no RecursionError.
            deep_repo = root / "deep"
            deep_repo.mkdir()
            expr = " + ".join(["x"] * 1500)
            _write(deep_repo / "deep.py", f"def calc(x):\n    return {expr}\n")
            deep_res = _run_cli("--repo", str(deep_repo), "--json")
            self.assertNotIn("Traceback", deep_res.stdout + deep_res.stderr)
            self.assertEqual(deep_res.returncode, 0, deep_res.stdout + deep_res.stderr)
            self._parse_json(deep_res)

            # Deeply nested JSON schema object (120 levels) -> iterative walk, no RecursionError.
            nested_schema: dict[str, Any] = {
                "type": "string",
                "description": "Leaf string value.",
            }
            for idx in range(120):
                nested_schema = {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["child"],
                    "description": f"Nested object level {idx}.",
                    "properties": {"child": nested_schema},
                }
            deep_mf = root / "deep_schema.json"
            _write_json(
                deep_mf,
                {
                    "prompts": [],
                    "tools": [
                        {
                            "name": "deep_tool",
                            "description": "Validate deeply nested object payloads safely.",
                            "parameters": nested_schema,
                        }
                    ],
                },
            )
            deep_schema_res = _run_cli(
                "--repo", str(repo), "--manifest", str(deep_mf), "--strict", "--json"
            )
            self.assertNotIn("Traceback", deep_schema_res.stdout + deep_schema_res.stderr)
            self._assert_green(deep_schema_res)

            # 9. Non-UTF-8 template_path file -> fail closed exit 2, no traceback.
            bad_tpl_repo = root / "bad_tpl"
            bad_tpl_repo.mkdir()
            _setup_valid_repo(bad_tpl_repo)
            (bad_tpl_repo / "prompts/order_v1.md").write_bytes(b"\xff\xfe\x00prompt")
            self._assert_exit_2_json(_run_cli("--repo", str(bad_tpl_repo), "--json"))

            # 10. Non-JSON text output works cleanly for PASS and FAIL.
            text_repo = root / "text_out"
            text_repo.mkdir()
            _setup_valid_repo(text_repo)
            pass_txt = _run_cli("--repo", str(text_repo), "--strict")
            self.assertEqual(pass_txt.returncode, 0, pass_txt.stdout + pass_txt.stderr)
            _write(text_repo / "app/bad.py", "def f(llm_output):\n    return eval(llm_output)\n")
            fail_txt = _run_cli("--repo", str(text_repo))
            self.assertEqual(fail_txt.returncode, 1)
            self.assertIn("DSL02", fail_txt.stdout)

    def test_gate2_auto_manifest_symlink_and_relative_precedence(self) -> None:
        """Gate 2: Auto-discovered escaping/broken manifest fails exit 2; --manifest prefers --repo."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # Red 1: Auto-discovered llm_boundaries.json external symlink fails closed exit 2.
            ext_mf = root / "external.json"
            _write_json(ext_mf, {"prompts": [], "tools": []})
            sym_repo = root / "sym_manifest_repo"
            sym_repo.mkdir()
            (sym_repo / "llm_boundaries.json").symlink_to(ext_mf)
            self._assert_exit_2_json(_run_cli("--repo", str(sym_repo), "--strict", "--json"))

            # Red 2: Auto-discovered broken symlink fails closed exit 2.
            broken_repo = root / "broken_manifest_repo"
            broken_repo.mkdir()
            (broken_repo / "llm_boundaries.json").symlink_to(root / "nonexistent_target.json")
            self._assert_exit_2_json(_run_cli("--repo", str(broken_repo), "--strict", "--json"))

            # Red 3: Relative --manifest resolves --repo before CWD.
            cwd_dir = root / "cwd_dir"
            repo_dir = root / "repo_dir"
            cwd_dir.mkdir()
            repo_dir.mkdir()
            _setup_valid_repo(cwd_dir)
            bad_mf = _setup_valid_repo(repo_dir)
            bad_mf["tools"][0]["parameters"]["additionalProperties"] = True
            _write_json(repo_dir / "llm_boundaries.json", bad_mf)
            res = _run_cli(
                "--repo", str(repo_dir), "--manifest", "llm_boundaries.json", "--strict", "--json",
                cwd=cwd_dir,
            )
            self._assert_red(res, "DSL01", "W1-Contract")

    def test_gate2_dsl01_root_type_and_defs_subschemas_red_to_green(self) -> None:
        """Gate 2: Root parameters omitting type:object and loose $defs/definitions fail DSL01."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Red 1: Root parameters omits "type": "object".
            m1 = _setup_valid_repo(repo)
            m1["tools"][0]["parameters"].pop("type")
            _write_json(repo / "llm_boundaries.json", m1)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "DSL01", "W1-Contract")

            # Red 2: Loose object inside $defs and definitions.
            for defs_key in ("$defs", "definitions"):
                m2 = _setup_valid_repo(repo)
                m2["tools"][0]["parameters"][defs_key] = {
                    "Address": {
                        "type": "object",
                        "required": ["city"],
                        "properties": {
                            "city": {"type": "string", "description": "Destination city name."}
                        },
                    }
                }
                _write_json(repo / "llm_boundaries.json", m2)
                self._assert_red(_run_cli("--repo", str(repo), "--json"), "DSL01", "W1-Contract")

            # Green: Root type:object + strict $defs sub-schema.
            m_ok = _setup_valid_repo(repo)
            m_ok["tools"][0]["parameters"]["$defs"] = {
                "Address": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["city"],
                    "properties": {
                        "city": {"type": "string", "description": "Destination city name."}
                    },
                }
            }
            _write_json(repo / "llm_boundaries.json", m_ok)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_gate2_dsl02_evasions_and_validator_hardening_red_to_green(self) -> None:
        """Gate 2: Blocks parse_args false validation, re.sub taint loss, JSONDecoder, shell=1, etc."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _setup_valid_repo(repo)

            _write(
                repo / "app/evasions.py",
                (
                    "from builtins import eval as ev\n"
                    "import json\n"
                    "import re\n"
                    "import subprocess\n\n"
                    "DEC = json.JSONDecoder()\n\n"
                    "def bad_parse_args(parser, client, prompt: str) -> dict:\n"
                    "    _ = parser.parse_args()\n"
                    "    resp = client.responses.create(input=prompt)\n"
                    "    return json.loads(resp.text)\n\n"
                    "def bad_re_sub_fence(client, prompt: str) -> dict:\n"
                    "    resp = client.responses.create(input=prompt)\n"
                    "    cleaned = re.sub(r'```json|```', '', resp.text).strip()\n"
                    "    return json.loads(cleaned)\n\n"
                    "def bad_decoder_call(client, prompt: str) -> dict:\n"
                    "    resp = client.responses.create(input=prompt)\n"
                    "    return json.JSONDecoder().decode(resp.text)\n\n"
                    "def bad_decoder_instance(client, prompt: str) -> dict:\n"
                    "    resp = client.responses.create(input=prompt)\n"
                    "    return DEC.decode(resp.text)\n\n"
                    "def bad_shell_variants(llm_output: str) -> None:\n"
                    "    subprocess.run(llm_output, shell=1)\n"
                    "    subprocess.run(llm_output, **{'shell': True})\n\n"
                    "def bad_builtin_alias(llm_output: str) -> object:\n"
                    "    return ev(llm_output)\n\n"
                    "class ScrapeHelper:\n"
                    "    def setup(self) -> None:\n"
                    "        self.pat = re.compile(r'ans=(\\w+)')\n\n"
                    "    def run(self, client, prompt: str) -> object:\n"
                    "        resp = client.messages.create(input=prompt)\n"
                    "        return self.pat.search(resp.content)\n"
                ),
            )
            red = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(len(self._assert_red(red, "DSL02", "W5-AgentHarness")), 8)

            # Green: Explicit deterministic validation after decode + shell=False.
            _write(
                repo / "app/evasions.py",
                (
                    "import json\n"
                    "import re\n"
                    "import subprocess\n\n"
                    "def safe_parse(parser, client, prompt: str) -> dict:\n"
                    "    _ = parser.parse_args()\n"
                    "    resp = client.responses.create(input=prompt)\n"
                    "    cleaned = re.sub(r'```json|```', '', resp.text).strip()\n"
                    "    data = json.JSONDecoder().decode(cleaned)\n"
                    "    return validate_action(data)\n\n"
                    "def safe_subproc(args: list[str]) -> None:\n"
                    "    subprocess.run(args, **{'shell': False})\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_gate2_dsl06_english_prose_exemption_chained_strip_and_utf8_bom(self) -> None:
        """Gate 2: Ordinary English prose passes DSL06; genuine SQL & chained .strip/.format/% fail."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _setup_valid_repo(repo)

            # Green: Ordinary English SPDD instructions + UTF-8 BOM .py pass cleanly under --strict.
            _write(
                repo / "prompts/order_v1.md",
                (
                    "# SPDD Prompt\n"
                    "Select fields from payload where type is string and return valid JSON.\n"
                    "Select items from inventory where status is active and summarize them.\n"
                ),
            )
            (repo / "app").mkdir(parents=True, exist_ok=True)
            (repo / "app/clean_bom.py").write_bytes(
                b"\xef\xbb\xbfSYSTEM_PROMPT = "
                b"'Select fields from payload where type is string and return valid JSON.'\n"
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # Red: Genuine SQL + chained textwrap.dedent(...).strip() + .format(...) + % (...).
            _write(
                repo / "app/clean_bom.py",
                (
                    "import textwrap\n\n"
                    "SQL_PROMPT = 'select * from users where id = 1'\n"
                    "DEDENT_PROMPT = textwrap.dedent('''\n"
                    "    If tier is gold then apply 15% discount.\n"
                    "    Else if tier is silver then apply 10% discount.\n"
                    "    Otherwise charge standard rate = 100.\n"
                    "    When subtotal > 500 deduct handling fee = 25.\n"
                    "''').strip()\n"
                    "FMT_PROMPT = '''\n"
                    "Org: {org}\n"
                    "If tier is gold then apply 15% discount.\n"
                    "Else if tier is silver then apply 10% discount.\n"
                    "Otherwise charge standard rate = 100.\n"
                    "When subtotal > 500 deduct handling fee = 25.\n"
                    "'''.format(org='example')\n"
                    "MOD_PROMPT = '''\n"
                    "Org: %s\n"
                    "If tier is gold then apply 15% discount.\n"
                    "Else if tier is silver then apply 10% discount.\n"
                    "Otherwise charge standard rate = 100.\n"
                    "When subtotal > 500 deduct handling fee = 25.\n"
                    "''' % ('example',)\n"
                ),
            )
            red = _run_cli("--repo", str(repo), "--strict", "--json")
            self.assertEqual(len(self._assert_red(red, "DSL06", "W4-SpecPolyglot")), 4)


if __name__ == "__main__":
    unittest.main()
