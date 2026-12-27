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
"""Red->Green mutation proofs and CLI tests for `check_agent_security.py` (SEC01-SEC06)."""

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
    / "agentic-security-boundaries"
    / "scripts"
    / "check_agent_security.py"
)


def _j(*parts: str) -> str:
    """Assembles synthetic test fragments without literal credential tokens."""
    return "".join(parts)


def _run_cli(
    *args: str, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Invokes `check_agent_security.py` with `-B` to avoid bytecode creation."""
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
        "GIT_AUTHOR_NAME": "Security Tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "Security Tester",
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
    _run_git(repo, "config", "user.name", "Security Tester")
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
    """Returns a minimal valid `agent_security.json` satisfying SEC01-SEC06."""
    return {
        "agent_id": "triage-assistant",
        "exempt_paths": ["sandbox/**"],
        "tools": [
            {
                "name": "read_docs",
                "capabilities": ["local_read", "private_data_read"],
                "enabled": True,
                "mutating": False,
                "destructive": False,
                "public_access": False,
                "iam_roles": ["docs.reader"],
            },
            {
                "name": "write_notes",
                "capabilities": ["local_write"],
                "enabled": True,
                "mutating": True,
                "destructive": False,
                "allowlist": ["notes/**"],
                "public_access": False,
                "iam_roles": ["notes.writer"],
            },
        ],
        "trust_boundaries": [
            {
                "name": "model-to-workspace",
                "data_flow": "Model proposals pass deterministic allowlist checks before file writes.",
                "stride_mitigations": ["tampering", "elevation_of_privilege"],
            }
        ],
        "egress_allowlist": ["api.example.com"],
        "path_allowlist": ["src/**", "notes/**"],
    }


class CheckAgentSecurityTests(unittest.TestCase):
    """Black-box Red->Green mutation proofs and hardening regressions for SEC01-SEC06."""

    def _parse_json(self, proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as err:
            self.fail(
                f"Expected valid JSON on stdout (rc={proc.returncode}), got error {err}:\n"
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
        self.assertEqual(data.get("tool"), "check_agent_security")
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
        self.assertEqual(data.get("tool"), "check_agent_security")
        self.assertTrue(data.get("passed"))
        self.assertEqual(data.get("error_count"), 0)
        self.assertEqual(data.get("warning_count"), 0)
        return data

    def _assert_exit_2_json(self, proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
        self.assertEqual(
            proc.returncode, 2, f"Expected exit 2:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
        data = self._parse_json(proc)
        self.assertEqual(data.get("tool"), "check_agent_security")
        self.assertFalse(data.get("passed"))
        self.assertTrue(isinstance(data.get("error"), str) and data["error"].strip())
        self.assertTrue(isinstance(data.get("message"), str) and data["message"].strip())
        self.assertTrue(isinstance(data.get("instruction"), str) and data["instruction"].strip())
        return data

    def test_sec01_lethal_trifecta_single_and_multi_agent_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Single top-level scope combines all 3 trifecta legs with unguarded egress.
            manifest = _base_valid_manifest()
            manifest["tools"].extend([
                {
                    "name": "fetch_web",
                    "capabilities": ["untrusted_content_read"],
                    "mutating": False,
                },
                {
                    "name": "send_webhook",
                    "capabilities": ["external_egress"],
                    "mutating": False,
                    "requires_approval": False,
                    "allowlist": ["hooks.example.com"],
                },
            ])
            _write_json(repo / "agent_security.json", manifest)
            red1 = _run_cli("--repo", str(repo), "--json")
            self._assert_red(red1, "SEC01", "W5-AgentHarness")

            # Red 2: Wildcard allowlist on egress tool still fails SEC01 even with approval gate.
            manifest["tools"][-1]["requires_approval"] = True
            manifest["tools"][-1]["approval_gate"] = "human-review"
            manifest["tools"][-1]["allowlist"] = ["*"]
            _write_json(repo / "agent_security.json", manifest)
            red2 = _run_cli("--repo", str(repo), "--json")
            self._assert_red(red2, "SEC01", "W5-AgentHarness")

            # Green 1: All 3 legs gated with approval + concrete non-wildcard allowlist.
            manifest["tools"][-1]["allowlist"] = ["hooks.example.com"]
            _write_json(repo / "agent_security.json", manifest)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # Exemption: Disabled 3rd leg (`enabled: false`) breaks the trifecta cleanly.
            manifest["tools"][-1]["requires_approval"] = False
            manifest["tools"][-1]["enabled"] = False
            _write_json(repo / "agent_security.json", manifest)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # Red 3 -> Green 2: Multi-agent `agents[]` catches trifecta inside one agent
            # and passes when legs are isolated across separate agents.
            multi = _base_valid_manifest()
            multi["tools"] = []
            multi["agents"] = [
                {
                    "id": "combined-agent",
                    "tools": [
                        {"name": "pii", "capabilities": ["pii_read"]},
                        {"name": "browse", "capabilities": ["web_browse"]},
                        {
                            "name": "email",
                            "capabilities": ["email_send"],
                            "allowlist": ["alerts.example.com"],
                        },
                    ],
                }
            ]
            _write_json(repo / "agent_security.json", multi)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "SEC01", "W5-AgentHarness")

            multi["agents"] = [
                {
                    "id": "reader-agent",
                    "tools": [
                        {"name": "pii", "capabilities": ["pii_read"]},
                        {"name": "browse", "capabilities": ["web_browse"]},
                    ],
                },
                {
                    "id": "notifier-agent",
                    "tools": [
                        {"name": "local", "capabilities": ["local_read"]},
                        {
                            "name": "email",
                            "capabilities": ["email_send"],
                            "allowlist": ["alerts.example.com"],
                        },
                    ],
                },
            ]
            _write_json(repo / "agent_security.json", multi)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_sec02_dangerous_sinks_aliases_and_exemptions_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "agent_security.json", _base_valid_manifest())

            # Red: Aliased subprocess shell=True, eval, exec, os.system/popen, pickle, marshal, yaml.load.
            _write(
                repo / "app/sinks.py",
                (
                    "import marshal\n"
                    "import os as operating_sys\n"
                    "import pickle as pkl\n"
                    "import subprocess as sp\n"
                    "import yaml as yml\n\n"
                    "def bad(cmd: str, expr: str, blob: bytes, raw_yaml: str) -> object:\n"
                    "    sp.run(cmd, shell=True)\n"
                    "    sp.Popen(cmd, shell=True)\n"
                    "    operating_sys.system(cmd)\n"
                    "    operating_sys.popen(cmd)\n"
                    "    eval(expr)\n"
                    "    exec(expr)\n"
                    "    pkl.loads(blob)\n"
                    "    marshal.loads(blob)\n"
                    "    return yml.load(raw_yaml)\n"
                ),
            )
            # Exempt path should NOT trigger SEC02.
            _write(repo / "sandbox/ignored.py", "def f(x):\n    return eval(x)\n")

            red = _run_cli("--repo", str(repo), "--json")
            matches = self._assert_red(red, "SEC02", "W5-AgentHarness")
            self.assertEqual(len(matches), 9)
            for item in matches:
                self.assertNotIn("sandbox/", item["path"])

            # Green: Safe alternatives, non-builtin .exec() methods, and documented inline exemption.
            _write(
                repo / "app/sinks.py",
                (
                    "import ast\n"
                    "import json\n"
                    "import subprocess as sp\n"
                    "import yaml as yml\n\n"
                    "def safe(args: list[str], expr: str, raw: str, cursor, app) -> object:\n"
                    "    sp.run(args, shell=False, check=True)\n"
                    "    ast.literal_eval(expr)\n"
                    "    json.loads(raw)\n"
                    "    yml.safe_load(raw)\n"
                    "    yml.load(raw, Loader=yml.SafeLoader)\n"
                    "    yml.load(raw, Loader=yml.CSafeLoader)\n"
                    "    cursor.exec('SELECT 1')\n"
                    "    app.exec()\n"
                    "    eval('1 + 1')  # sec: allow-sink -- audited constant sandbox probe\n"
                    "    return True\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # Red 2: Inline allow-sink without non-empty reason must NOT exempt.
            _write(
                repo / "app/sinks.py",
                "def bad_exempt(x):\n    return eval(x)  # sec: allow-sink\n",
            )
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "SEC02", "W5-AgentHarness")

    def test_sec03_sql_injection_and_parameterized_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "agent_security.json", _base_valid_manifest())

            # Red: f-string, + concat, % format, .format(), kwarg sql=, and 1-hop local var.
            _write(
                repo / "app/db.py",
                (
                    "def bad_queries(cursor, uid: str, tbl: str, status: str) -> None:\n"
                    "    cursor.execute(f'SELECT * FROM users WHERE id = {uid}')\n"
                    "    cursor.execute('DELETE FROM sessions WHERE id = ' + uid)\n"
                    "    cursor.executemany('UPDATE accounts SET state = %s WHERE id = ' % status, [])\n"
                    "    cursor.raw('INSERT INTO logs VALUES ({})'.format(uid))\n"
                    "    stmt = f'WITH active AS (SELECT * FROM {tbl}) SELECT * FROM active'\n"
                    "    cursor.execute(sql=stmt)\n"
                ),
            )
            red = _run_cli("--repo", str(repo), "--json")
            matches = self._assert_red(red, "SEC03", "W1-Contract")
            self.assertEqual(len(matches), 5)

            # Green: Parameterized SQL, constant SQL literals, and non-SQL .execute(f"...").
            _write(
                repo / "app/db.py",
                (
                    "def safe_queries(cursor, runner, uid: str, mode: str) -> None:\n"
                    "    cursor.execute('SELECT * FROM users WHERE id = ?', (uid,))\n"
                    "    cursor.execute('DELETE FROM sessions WHERE id = %s', (uid,))\n"
                    "    const_sql = 'SELECT count(*) FROM users'\n"
                    "    cursor.execute(const_sql)\n"
                    "    runner.execute(f'run batch job in {mode} mode')\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_sec04_hardcoded_secrets_fallbacks_and_metadata_exemptions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "agent_security.json", _base_valid_manifest())

            # Assemble synthetic high-confidence tokens dynamically so test source has zero leaks.
            aws_tok = _j("AKIA", "0123456789ABCDEF")
            gh_tok = _j("ghp_", "a" * 36)
            oa_tok = _j("ya29.", "b" * 24)
            gk_tok = _j("AIza", "c" * 35)
            sk_tok = _j("sk-", "d" * 24)
            pem_hdr = _j("-----BEGIN ", "RSA PRIVATE", " KEY-----")

            # Red 1: Case-insensitive sensitive assignments + insecure env fallbacks.
            _write(
                repo / "app/config.py",
                (
                    "import os\n\n"
                    "def load_cfg(app, cfg: dict[str, str]) -> dict[str, str]:\n"
                    "    app.secret_key = 'super-secret-value'\n"
                    "    SESSION_SECRET = 'dev-session-token'\n"
                    "    cfg['api_key'] = 'hardcoded-api-value'\n"
                    "    k1 = os.getenv('SECRET_KEY', 'dev')\n"
                    "    k2 = os.getenv('SIGNING_KEY', default='dev-default')\n"
                    "    k3 = os.environ.get('JWT_SECRET', 'unsafe-default')\n"
                    "    k4 = os.environ.get('CLIENT_SECRET', default='unsafe-kw')\n"
                    "    k5 = os.getenv('AUTH_TOKEN') or 'fallback-or'\n"
                    "    k6 = os.environ.get('DB_PASSWORD') or 'fallback-pw'\n"
                    "    return {'s': SESSION_SECRET, 'k': k1 + k2 + k3 + k4 + k5 + k6}\n"
                ),
            )
            red1 = _run_cli("--repo", str(repo), "--json")
            matches1 = self._assert_red(red1, "SEC04", "W5-AgentHarness")
            self.assertEqual(len(matches1), 9)

            # Red 2: High-confidence credential prefix literals even under neutral variable names.
            _write(
                repo / "app/config.py",
                (
                    f"TOKEN_A = {aws_tok!r}\n"
                    f"TOKEN_B = {gh_tok!r}\n"
                    f"TOKEN_C = {oa_tok!r}\n"
                    f"TOKEN_D = {gk_tok!r}\n"
                    f"TOKEN_E = {sk_tok!r}\n"
                    f"TOKEN_F = {pem_hdr!r}\n"
                ),
            )
            red2 = _run_cli("--repo", str(repo), "--json")
            matches2 = self._assert_red(red2, "SEC04", "W5-AgentHarness")
            self.assertEqual(len(matches2), 6)

            # Green: Env-only reads, secrets.token_hex/urlsafe, empty/None defaults, metadata names.
            _write(
                repo / "app/config.py",
                (
                    "import os\n"
                    "import secrets\n\n"
                    "API_KEY_HEADER = 'X-API-Key'\n"
                    "PASSWORD_FIELD = 'user_password'\n"
                    "SECRET_KEY_ENV = 'APP_SECRET_KEY'\n"
                    "AUTH_TOKEN_PATTERN = 'bearer-[a-z0-9]+'\n"
                    "DB_PASSWORD_PATH = '/run/secrets/db_password'\n"
                    "SECRET_KEY_LABEL = 'Signing Key'\n\n"
                    "def load_safe() -> dict[str, str | None]:\n"
                    "    return {\n"
                    "        'req': os.environ['SECRET_KEY'],\n"
                    "        'opt_none': os.getenv('API_KEY'),\n"
                    "        'opt_empty': os.getenv('JWT_SECRET', ''),\n"
                    "        'opt_kw_none': os.environ.get('CLIENT_SECRET', default=None),\n"
                    "        'nonce': secrets.token_hex(32),\n"
                    "        'csrf': secrets.token_urlsafe(32),\n"
                    "    }\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_sec05_mutating_and_destructive_tool_gates_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Mutating tool without allowlist, capability-implied write without allowlist,
            # and destructive tool without approval gate.
            manifest = _base_valid_manifest()
            manifest["tools"].extend([
                {
                    "name": "patch_files",
                    "capabilities": ["local_write"],
                    "mutating": True,
                    "allowlist": [],
                },
                {
                    "name": "write_db_implicit",
                    "capabilities": ["db_write"],
                    "mutating": False,
                },
                {
                    "name": "delete_records",
                    "capabilities": ["delete"],
                    "mutating": True,
                    "destructive": True,
                    "requires_approval": False,
                    "allowlist": ["archive/**"],
                },
            ])
            _write_json(repo / "agent_security.json", manifest)
            red = _run_cli("--repo", str(repo), "--json")
            matches = self._assert_red(red, "SEC05", "W5-AgentHarness")
            self.assertGreaterEqual(len(matches), 3)

            # Red 2: Wildcard allowlist on mutating tool still triggers SEC05.
            manifest["tools"][-3]["allowlist"] = ["**"]
            manifest["tools"][-2]["allowlist"] = ["analytics.events"]
            manifest["tools"][-1]["requires_approval"] = True
            manifest["tools"][-1]["approval_gate"] = "two-party-approval"
            _write_json(repo / "agent_security.json", manifest)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "SEC05", "W5-AgentHarness")

            # Green: Scoped allowlists + approval gate on destructive tool; disabled tool exempt.
            manifest["tools"][-3]["allowlist"] = ["src/**"]
            manifest["tools"].append({
                "name": "disabled_drop",
                "capabilities": ["delete"],
                "enabled": False,
                "destructive": True,
            })
            _write_json(repo / "agent_security.json", manifest)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_sec06_trust_boundaries_wildcards_and_strict_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            manifest = _base_valid_manifest()
            manifest["trust_boundaries"] = []
            manifest["egress_allowlist"] = ["0.0.0.0/0", "*.com"]
            manifest["path_allowlist"] = ["/*"]
            manifest["tools"][0]["public_access"] = True
            manifest["tools"][0]["iam_roles"] = ["owner"]
            _write_json(repo / "agent_security.json", manifest)

            # Default mode: WARNING -> exit 0, passed=True.
            warn_res = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(warn_res.returncode, 0, warn_res.stdout + warn_res.stderr)
            wdata = self._parse_json(warn_res)
            self.assertTrue(wdata["passed"])
            self.assertEqual(wdata["error_count"], 0)
            self.assertGreaterEqual(wdata["warning_count"], 4)
            for item in wdata["findings"]:
                self.assertEqual(item["code"], "SEC06")
                self.assertEqual(item["wall"], "W2-Parity")
                self.assertEqual(item["severity"], "WARNING")

            # --strict mode promotes SEC06 to ERROR -> exit 1.
            strict_res = _run_cli("--repo", str(repo), "--strict", "--json")
            strict_matches = self._assert_red(strict_res, "SEC06", "W2-Parity")
            self.assertEqual(len(strict_matches), wdata["warning_count"])

            # Invalid STRIDE tag also fails SEC06 under --strict.
            bad_stride = _base_valid_manifest()
            bad_stride["trust_boundaries"][0]["stride_mitigations"] = ["made_up_threat"]
            _write_json(repo / "agent_security.json", bad_stride)
            self._assert_red(
                _run_cli("--repo", str(repo), "--strict", "--json"),
                "SEC06",
                "W2-Parity",
            )

            # Green: Valid trust boundaries, concrete scoped allowlists, least-privilege IAM.
            _write_json(repo / "agent_security.json", _base_valid_manifest())
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_manifest_absent_runs_ast_rules_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write(repo / "app/clean.py", "def add(a: int, b: int) -> int:\n    return a + b\n")
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            _write(repo / "app/bad.py", "import os\ndef run(c):\n    os.system(c)\n")
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "SEC02", "W5-AgentHarness")

    def test_diff_only_tracked_untracked_spans_manifest_wide_and_git_edges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            _init_git_repo(repo)
            _write_json(repo / "agent_security.json", _base_valid_manifest())
            _write(
                repo / "app/mixed.py",
                (
                    "import os\n\n"
                    "def untouched_bad(cmd: str) -> None:\n"
                    "    os.system(cmd)\n\n"
                    "def edited_fn(x: int) -> int:\n"
                    "    return x + 1\n"
                ),
            )
            _run_git(repo, "add", "-A")
            _run_git(repo, "commit", "-m", "chore: baseline")

            # 1. Clean edit to edited_fn -> untouched SEC02 ignored -> exit 0.
            mixed = repo / "app/mixed.py"
            orig = mixed.read_text(encoding="utf-8")
            _write(mixed, orig.replace("return x + 1", "return x + 2"))
            clean_diff = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            cdata = self._assert_green(clean_diff)
            self.assertTrue(cdata["diff_only"])

            # 2. Introduce SEC02 in edited_fn -> span overlap catches ONLY edited_fn.
            _write(mixed, orig.replace("return x + 1", "return eval(str(x))"))
            span_diff = _run_cli("--repo", str(repo), "--diff-only", "--json")
            matches = self._assert_red(span_diff, "SEC02", "W5-AgentHarness")
            self.assertEqual(len(matches), 1)
            self.assertTrue(matches[0]["path"].endswith(":7"))
            _write(mixed, orig)

            # 3. Untracked file with SEC03 caught under --diff-only.
            _write(
                repo / "app/new_query.py",
                "def q(c, uid):\n    c.execute(f'SELECT * FROM t WHERE id = {uid}')\n",
            )
            untracked = _run_cli("--repo", str(repo), "--diff-only", "--json")
            self._assert_red(untracked, "SEC03", "W1-Contract")
            (repo / "app/new_query.py").unlink()

            # 4. Manifest rules (SEC05) remain manifest-wide under --diff-only even when untouched.
            bad_manifest = _base_valid_manifest()
            bad_manifest["tools"][1]["allowlist"] = []
            _write_json(repo / "agent_security.json", bad_manifest)
            _run_git(repo, "add", "agent_security.json")
            _run_git(repo, "commit", "-m", "chore: commit bad manifest")
            self._assert_red(
                _run_cli("--repo", str(repo), "--diff-only", "--json"),
                "SEC05",
                "W5-AgentHarness",
            )
            _write_json(repo / "agent_security.json", _base_valid_manifest())
            _run_git(repo, "add", "agent_security.json")
            _run_git(repo, "commit", "-m", "chore: restore manifest")

            # 5. Pure git mv rename audited under --diff-only.
            _write(repo / "sandbox/moved.py", "def bad(x):\n    return eval(x)\n")
            _run_git(repo, "add", "sandbox/moved.py")
            _run_git(repo, "commit", "-m", "chore: add sandbox file")
            _run_git(repo, "mv", "sandbox/moved.py", "app/moved.py")
            mv_res = _run_cli("--repo", str(repo), "--diff-only", "--json")
            self._assert_red(mv_res, "SEC02", "W5-AgentHarness")
            _run_git(repo, "reset", "--hard", "HEAD")

            # 6. Spaced and non-ASCII filenames (core.quotepath=false) caught under --diff-only.
            _write(repo / "app/café file.py", "def ok():\n    return 1\n")
            _run_git(repo, "add", "app/café file.py")
            _run_git(repo, "commit", "-m", "chore: add unicode spaced file")
            _write(repo / "app/café file.py", "def bad(x):\n    return eval(x)\n")
            uni_res = _run_cli("--repo", str(repo), "--diff-only", "--json")
            uni_matches = self._assert_red(uni_res, "SEC02", "W5-AgentHarness")
            self.assertIn("café file.py", uni_matches[0]["path"])
            _run_git(repo, "checkout", "--", "app/café file.py")

            # 7. SKIP_DIRS (`.venv/`) filtered in both full scan and --diff-only.
            _write(repo / ".venv/lib_bad.py", "def bad(x):\n    return eval(x)\n")
            diff_venv = _run_cli("--repo", str(repo), "--diff-only", "--strict", "--json")
            self._assert_green(diff_venv)
            self.assertNotIn(".venv/lib_bad.py", self._parse_json(diff_venv)["checked_files"])
            full_venv = _run_cli("--repo", str(repo), "--json")
            self.assertNotIn(".venv/lib_bad.py", self._parse_json(full_venv)["checked_files"])

            # 8. Invalid non-HEAD --base-ref fails closed exit 2 JSON.
            bad_ref = _run_cli(
                "--repo", str(repo), "--diff-only", "--base-ref", "no_such_ref", "--json"
            )
            self._assert_exit_2_json(bad_ref)

    def test_diff_only_zero_commit_and_subdir_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 0-commit git repo fallback (staged + untracked both audited).
            zero_repo = root / "zero"
            zero_repo.mkdir()
            _init_git_repo(zero_repo)
            _write_json(zero_repo / "agent_security.json", _base_valid_manifest())
            _write(zero_repo / "app/staged.py", "import os\nos.system('id')\n")
            _run_git(zero_repo, "add", "agent_security.json", "app/staged.py")
            _write(zero_repo / "app/untracked.py", "eval('1')\n")
            res = _run_cli("--repo", str(zero_repo), "--diff-only", "--json")
            matches = self._assert_red(res, "SEC02", "W5-AgentHarness")
            paths = sorted(f["path"] for f in matches)
            self.assertEqual(paths, ["app/staged.py:2", "app/untracked.py:1"])

            # Subdirectory --repo inside outer git repo maps untracked files cleanly.
            outer = root / "outer"
            sub = outer / "service"
            sub.mkdir(parents=True)
            _write_json(sub / "agent_security.json", _base_valid_manifest())
            _write(sub / "clean.py", "X = 1\n")
            _init_git_repo(outer)
            _run_git(outer, "add", "-A")
            _run_git(outer, "commit", "-m", "baseline")
            _write(sub / "new_bad.py", "eval('1')\n")
            sub_res = _run_cli("--repo", str(sub), "--diff-only", "--json")
            sub_matches = self._assert_red(sub_res, "SEC02", "W5-AgentHarness")
            self.assertEqual(sub_matches[0]["path"], "new_bad.py:1")

    def test_changed_files_valid_and_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root / "outside.py", "eval('1')\n")
            repo = root / "repo"
            repo.mkdir()
            _write_json(repo / "agent_security.json", _base_valid_manifest())
            _write(repo / "app/untouched_bad.py", "eval('1')\n")
            _write(repo / "app/clean.py", "VALUE = 1\n")
            (repo / "app/subdir").mkdir(parents=True)

            # Valid CSV outside git passes cleanly when scoping to clean file.
            ok = _run_cli(
                "--repo", str(repo), "--diff-only", "--changed-files", "app/clean.py", "--strict", "--json"
            )
            self._assert_green(ok)

            # Empty / whitespace / comma-only / missing / directory / escaping all fail closed exit 2.
            for bad_csv in ("", "   ", ",,,", "app/missing.py", "app/subdir", "../outside.py"):
                bad = _run_cli(
                    "--repo", str(repo), "--changed-files", bad_csv, "--json"
                )
                self._assert_exit_2_json(bad)

    def test_fail_closed_and_robustness_regressions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            _write(repo / "app/clean.py", "VALUE = 1\n")

            # 1. Non-git directory with --diff-only -> exit 2 JSON.
            self._assert_exit_2_json(_run_cli("--repo", str(repo), "--diff-only", "--json"))

            # 2. JSON-aware argparse exit 2 on invalid flag with --json (and text stderr without).
            self._assert_exit_2_json(_run_cli("--not-a-real-flag", "--json"))
            text_err = _run_cli("--not-a-real-flag")
            self.assertEqual(text_err.returncode, 2)
            self.assertIn("ERROR", text_err.stderr)

            # 3. Explicit missing --manifest -> exit 2 JSON.
            self._assert_exit_2_json(
                _run_cli("--repo", str(repo), "--manifest", "missing.json", "--json")
            )

            # 4. Non-UTF-8 source & non-UTF-8 manifest -> exit 2 JSON, no traceback.
            bad_manifest = root / "bad_utf8.json"
            bad_manifest.write_bytes(b"\xff\xfe\x00{}")
            self._assert_exit_2_json(
                _run_cli("--repo", str(repo), "--manifest", str(bad_manifest), "--json")
            )
            bad_py_repo = root / "bad_py"
            bad_py_repo.mkdir()
            (bad_py_repo / "bin.py").write_bytes(b"\xff\xfe\x00def f(): pass\n")
            self._assert_exit_2_json(_run_cli("--repo", str(bad_py_repo), "--json"))

            # 5. Non-finite JSON (NaN / Infinity) & structural container corruption -> exit 2.
            for raw_json in (
                '{"tools": [], "extra": NaN}',
                '{"tools": [], "extra": Infinity}',
                '["not", "an", "object"]',
                '{"tools": 123}',
                '{"agents": "not-a-list"}',
                '{"trust_boundaries": 42}',
            ):
                mf = root / "corrupt.json"
                _write(mf, raw_json)
                self._assert_exit_2_json(
                    _run_cli("--repo", str(repo), "--manifest", str(mf), "--json")
                )

            # 6. Python SyntaxError -> exit 2 JSON.
            syn_repo = root / "syn"
            syn_repo.mkdir()
            _write(syn_repo / "broken.py", "def broken(:\n    pass\n")
            self._assert_exit_2_json(_run_cli("--repo", str(syn_repo), "--json"))

            # 7. Symlink escaping --repo -> skipped safely (exact exit 0, absent from checked_files).
            outside_secret = root / "external.py"
            _write(outside_secret, "eval('outside')\n")
            sym_repo = root / "sym_repo"
            sym_repo.mkdir()
            _write_json(sym_repo / "agent_security.json", _base_valid_manifest())
            _write(sym_repo / "local.py", "X = 1\n")
            (sym_repo / "escape_link.py").symlink_to(outside_secret)
            sym_res = _run_cli("--repo", str(sym_repo), "--strict", "--json")
            sym_data = self._assert_green(sym_res)
            self.assertNotIn("escape_link.py", sym_data.get("checked_files", []))

            # 8. Deeply nested AST expression (1500+ nested operators) -> no RecursionError crash.
            deep_repo = root / "deep"
            deep_repo.mkdir()
            expr = " + ".join(["x"] * 1500)
            _write(deep_repo / "deep.py", f"def calc(x):\n    return {expr}\n")
            deep_res = _run_cli("--repo", str(deep_repo), "--json")
            self.assertNotIn("Traceback", deep_res.stdout + deep_res.stderr)
            self.assertEqual(deep_res.returncode, 0, deep_res.stdout + deep_res.stderr)
            self._parse_json(deep_res)

            # 9. Broken symlink inside repo -> skipped safely (exact exit 0, absent from checked_files).
            broken_sym_repo = root / "broken_sym"
            broken_sym_repo.mkdir()
            _write(broken_sym_repo / "ok.py", "X = 1\n")
            (broken_sym_repo / "dangling.py").symlink_to(root / "does_not_exist_target.py")
            bs_res = _run_cli("--repo", str(broken_sym_repo), "--json")
            bs_data = self._assert_green(bs_res)
            self.assertNotIn("dangling.py", bs_data.get("checked_files", []))

            # 10. Non-JSON text output works cleanly for PASS and FAIL.
            txt_repo = root / "txt_out"
            txt_repo.mkdir()
            _write_json(txt_repo / "agent_security.json", _base_valid_manifest())
            pass_txt = _run_cli("--repo", str(txt_repo), "--strict")
            self.assertEqual(pass_txt.returncode, 0, pass_txt.stdout + pass_txt.stderr)
            _write(txt_repo / "app/bad.py", "eval('1')\n")
            fail_txt = _run_cli("--repo", str(txt_repo))
            self.assertEqual(fail_txt.returncode, 1)
            self.assertIn("SEC02", fail_txt.stdout)

    def test_gate2_sec01_duplicate_agents_and_normalized_root_wildcards(self) -> None:
        """Gate 2: Catches duplicate agent IDs and normalized/root wildcard allowlists."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            # Red 1: Duplicate agents[] entries sharing "id": "bot" split the trifecta.
            dup_agents = {
                "agents": [
                    {"id": "bot", "tools": [{"name": "t1", "capabilities": ["private_data_read"]}]},
                    {"id": "bot", "tools": [{"name": "t2", "capabilities": ["web_browse"]}]},
                    {
                        "id": "bot",
                        "tools": [
                            {
                                "name": "t3",
                                "capabilities": ["external_egress"],
                                "allowlist": ["hooks.example.com"],
                            }
                        ],
                    },
                ],
                "trust_boundaries": _base_valid_manifest()["trust_boundaries"],
            }
            _write_json(repo / "agent_security.json", dup_agents)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "SEC01", "W5-AgentHarness")

            # Red 2: Top-level agent_id + tools[] combined with matching agents[] entry.
            split_top = {
                "agent_id": "bot",
                "tools": [
                    {"name": "t1", "capabilities": ["private_data_read"]},
                    {"name": "t2", "capabilities": ["web_browse"]},
                ],
                "agents": [
                    {
                        "id": "bot",
                        "tools": [
                            {
                                "name": "t3",
                                "capabilities": ["external_egress"],
                                "allowlist": ["hooks.example.com"],
                            }
                        ],
                    }
                ],
                "trust_boundaries": _base_valid_manifest()["trust_boundaries"],
            }
            _write_json(repo / "agent_security.json", split_top)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "SEC01", "W5-AgentHarness")

            # Red 3: Normalized/root wildcards rejected across SEC01, SEC05, SEC06.
            for bad_glob in ("./**", "./*", "**/", "*/", "/", ".", "*://*", "*.*/*"):
                m_sec05 = _base_valid_manifest()
                m_sec05["tools"][1]["allowlist"] = [bad_glob]
                _write_json(repo / "agent_security.json", m_sec05)
                self._assert_red(
                    _run_cli("--repo", str(repo), "--json"), "SEC05", "W5-AgentHarness"
                )

                m_sec06 = _base_valid_manifest()
                m_sec06["path_allowlist"] = [bad_glob]
                _write_json(repo / "agent_security.json", m_sec06)
                self._assert_red(
                    _run_cli("--repo", str(repo), "--strict", "--json"), "SEC06", "W2-Parity"
                )

            m_sec01_wild = _base_valid_manifest()
            m_sec01_wild["tools"].extend([
                {"name": "browse", "capabilities": ["web_browse"]},
                {
                    "name": "send",
                    "capabilities": ["external_egress"],
                    "requires_approval": True,
                    "approval_gate": "human-gate",
                    "allowlist": ["./**"],
                },
            ])
            _write_json(repo / "agent_security.json", m_sec01_wild)
            self._assert_red(_run_cli("--repo", str(repo), "--json"), "SEC01", "W5-AgentHarness")

            # Green: Concrete scoped globs and URL prefixes pass under --strict.
            m_clean = _base_valid_manifest()
            m_clean["path_allowlist"] = ["src/**", "tests/**"]
            m_clean["egress_allowlist"] = ["https://api.example.com/v1/*"]
            m_clean["tools"][1]["allowlist"] = ["src/**"]
            _write_json(repo / "agent_security.json", m_clean)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_gate2_sec02_sec03_sec04_sec06_evasions_red_to_green(self) -> None:
        """Gate 2: Locks in kwargs/star-import SEC02, 1-hop SEC03, bytes/concat SEC04, IAM SEC06."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "agent_security.json", _base_valid_manifest())

            # SEC02 Red: **{"shell": True}, **dict(shell=True), star imports; Green: **{"shell": False}.
            _write(
                repo / "app/sec02_evasion.py",
                (
                    "import subprocess\n"
                    "from subprocess import *\n"
                    "from os import *\n\n"
                    "def bad_sinks(cmd: str) -> None:\n"
                    "    subprocess.run(cmd, **{'shell': True})\n"
                    "    subprocess.run(cmd, **dict(shell=True))\n"
                    "    run(cmd, shell=True)\n"
                    "    system(cmd)\n"
                ),
            )
            red2 = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(len(self._assert_red(red2, "SEC02", "W5-AgentHarness")), 4)

            _write(
                repo / "app/sec02_evasion.py",
                (
                    "import subprocess\n\n"
                    "def safe_sink(args: list[str]) -> None:\n"
                    "    subprocess.run(args, **{'shell': False})\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # SEC03 Red: 1-hop local template SQL injection via %, .format, +, self-reassignment.
            _write(
                repo / "app/sec03_hop.py",
                (
                    "def bad_sql(cursor, uid: str) -> None:\n"
                    "    tmpl = 'SELECT * FROM users WHERE id = %s'\n"
                    "    cursor.execute(tmpl % uid)\n"
                    "    tmpl2 = 'SELECT * FROM users WHERE id = {}'\n"
                    "    cursor.execute(tmpl2.format(uid))\n"
                    "    base = 'SELECT * FROM users WHERE id = '\n"
                    "    cursor.execute(base + uid)\n"
                    "    sql = 'SELECT * FROM users'\n"
                    "    sql = sql + f' WHERE id = {uid}'\n"
                    "    cursor.execute(sql)\n"
                ),
            )
            red3 = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(len(self._assert_red(red3, "SEC03", "W1-Contract")), 4)

            _write(
                repo / "app/sec03_hop.py",
                (
                    "def safe_sql(cursor, uid: str) -> None:\n"
                    "    tmpl = 'SELECT * FROM users WHERE id = %s'\n"
                    "    cursor.execute(tmpl, (uid,))\n"
                    "    const_q = 'SELECT * FROM users ' + 'WHERE active = 1'\n"
                    "    cursor.execute(const_q)\n"
                ),
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # SEC04 Red: bytes PEM literal, os.environ.setdefault, static concat; Green: env-only.
            pem_bytes_expr = (
                "b'" + _j("-----BEGIN ", "RSA PRIVATE", " KEY-----") + "'"
            )
            _write(
                repo / "app/sec04_evasion.py",
                (
                    "import os\n\n"
                    f"CERT_PEM = {pem_bytes_expr}\n"
                    "API_KEY = 'hard' + 'coded_secret'\n"
                    "os.environ.setdefault('API_KEY', 'hardcoded_dev')\n"
                ),
            )
            red4 = _run_cli("--repo", str(repo), "--json")
            self.assertEqual(len(self._assert_red(red4, "SEC04", "W5-AgentHarness")), 3)

            _write(
                repo / "app/sec04_evasion.py",
                "import os\nAPI_KEY = os.getenv('API_KEY')\n",
            )
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

            # SEC06 Red: snake_case & camelCase overbroad IAM roles; Green: least-privilege roles.
            for bad_role in (
                "storage_admin",
                "project_owner",
                "bucket_editor",
                "roles/storage.objectAdmin",
                "AdministratorAccess",
            ):
                m_iam = _base_valid_manifest()
                m_iam["tools"][0]["iam_roles"] = [bad_role]
                _write_json(repo / "agent_security.json", m_iam)
                self._assert_red(
                    _run_cli("--repo", str(repo), "--strict", "--json"), "SEC06", "W2-Parity"
                )

            m_iam_ok = _base_valid_manifest()
            m_iam_ok["tools"][0]["iam_roles"] = ["roles/storage.objectViewer", "read_only"]
            _write_json(repo / "agent_security.json", m_iam_ok)
            self._assert_green(_run_cli("--repo", str(repo), "--strict", "--json"))

    def test_gate2_manifest_precedence_no_host_path_leak_and_utf8_bom(self) -> None:
        """Gate 2: --manifest prefers --repo over CWD, exit-2 hides host paths, UTF-8 BOM parses."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cwd_dir = root / "cwd_dir"
            repo_dir = root / "repo_dir"
            cwd_dir.mkdir()
            repo_dir.mkdir()

            # Clean manifest in CWD vs failing SEC05 manifest in --repo.
            _write_json(cwd_dir / "agent_security.json", _base_valid_manifest())
            bad_repo_mf = _base_valid_manifest()
            bad_repo_mf["tools"][1]["allowlist"] = []
            _write_json(repo_dir / "agent_security.json", bad_repo_mf)

            res = _run_cli(
                "--repo", str(repo_dir), "--manifest", "agent_security.json", "--strict", "--json",
                cwd=cwd_dir,
            )
            self._assert_red(res, "SEC05", "W5-AgentHarness")

            # Exit-2 messages must NOT leak absolute host paths.
            for cmd in (
                ("--repo", str(repo_dir), "--diff-only", "--json"),
                ("--repo", str(root / "missing_repo"), "--json"),
                ("--repo", str(repo_dir), "--changed-files", "missing.py", "--json"),
                ("--repo", str(repo_dir), "--changed-files", "../cwd_dir/agent_security.json", "--json"),
            ):
                err_data = self._assert_exit_2_json(_run_cli(*cmd))
                self.assertNotIn(str(root), err_data["message"])

            # PEP-263 UTF-8 BOM Python file parses cleanly without error.
            bom_repo = root / "bom_repo"
            bom_repo.mkdir()
            _write_json(bom_repo / "agent_security.json", _base_valid_manifest())
            (bom_repo / "bom_mod.py").write_bytes(b"\xef\xbb\xbfdef ok() -> int:\n    return 1\n")
            self._assert_green(_run_cli("--repo", str(bom_repo), "--strict", "--json"))


if __name__ == "__main__":
    unittest.main()
