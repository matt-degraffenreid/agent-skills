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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_delivery_pipeline.py."""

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
    / "continuous-delivery-and-reproducible-pipelines"
    / "scripts"
    / "check_delivery_pipeline.py"
)
TOOL_NAME = "check_delivery_pipeline"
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
VALID_SHA40 = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"
VALID_SHA64 = "ab12cd34" * 8
VALID_SHA64_ALT = "ef56ab78" * 8


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_delivery_pipeline.py via python3 -B subprocess."""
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
            "GIT_AUTHOR_NAME": "Pipeline Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Pipeline Tester",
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
    _git(repo, "config", "user.name", "Pipeline Tester")
    _git(repo, "config", "commit.gpgsign", "false")


def _sample_pipeline() -> dict[str, Any]:
    """Returns a valid pipeline.json satisfying CDP04 and CDP06."""
    return {
        "artifact_strategy": "build_once_promote",
        "build_per_environment": False,
        "stages": [
            {"name": "build", "kind": "build", "depends_on": []},
            {"name": "test", "kind": "test", "depends_on": ["build"]},
            {
                "name": "deploy_staging",
                "kind": "deploy",
                "depends_on": ["test"],
                "deployment_strategy": "canary",
                "health_check": "/healthz",
                "rollback_enabled": True,
            },
            {
                "name": "deploy_prod",
                "kind": "deploy",
                "depends_on": ["deploy_staging"],
                "deployment_strategy": "blue_green",
                "health_check": "/readyz",
                "rollback_enabled": True,
            },
        ],
        "branching_policy": {
            "model": "trunk_based",
            "max_branch_age_days": 2,
            "integration_frequency_hours": 24,
            "long_lived_feature_branches": False,
        },
    }


def _sample_ml_release() -> dict[str, Any]:
    """Returns a valid ml_release.json satisfying CDP05."""
    return {
        "model_name": "fraud-scorer",
        "code_commit": VALID_SHA40,
        "dataset_version": "v2026.06.01",
        "dataset_hash": f"sha256:{VALID_SHA64}",
        "model_checksum": f"sha256:{VALID_SHA64_ALT}",
        "evaluation_gate": {
            "passed": True,
            "metrics": {"f1": 0.94, "rmse": 0.12},
            "thresholds": {"f1": 0.90, "rmse": {"max": 0.20}},
        },
    }


def _populate_clean_repo(repo: Path) -> Path:
    """Creates a clean delivery repo satisfying CDP01-CDP06 and false-positive guards."""
    _write_json(repo / "pipeline.json", _sample_pipeline())
    _write_json(repo / "ml_release.json", _sample_ml_release())
    _write_text(
        repo / "Dockerfile",
        (
            "# FROM python:latest\n"
            f"FROM --platform=linux/amd64 python:3.11.9-slim@sha256:{VALID_SHA64} AS builder\n"
            "WORKDIR /app\n"
            "COPY requirements.txt .\n"
            "RUN apt-get update && apt-get install -y --no-install-recommends curl=7.88.1-10\n"
            "RUN pip install --no-cache-dir -i https://pypi.example.org/simple -r requirements.txt\n"
            "RUN pip install --upgrade pip==24.2 && pip install --no-deps .\n"
            "RUN curl -fsSL https://downloads.example.com/tool.tgz -o /tmp/tool.tgz && sha256sum -c /tmp/sums.txt\n"
            "\n"
            "FROM builder AS runtime\n"
            "COPY . /app\n"
            "\n"
            "FROM scratch AS minimal\n"
            "COPY --from=runtime /app/bin /bin\n"
        ),
    )
    _write_text(
        repo / "requirements.txt",
        (
            "# Pinned production requirements\n"
            "--index-url https://pypi.example.org/simple\n"
            "--extra-index-url https://extra.example.org/simple\n"
            "-c constraints.txt\n"
            f"flask==3.0.3 --hash=sha256:{VALID_SHA64}\n"
            "requests==2.32.3\n"
        ),
    )
    _write_text(
        repo / "constraints.txt",
        "urllib3==2.2.2\n",
    )
    _write_text(
        repo / "pyproject.toml",
        (
            "[project]\n"
            'name = "demo-service"\n'
            'version = "1.0.0"\n'
            'dependencies = ["requests>=2.31,<3.0"]\n'
        ),
    )
    _write_text(
        repo / ".github" / "workflows" / "release.yml",
        (
            "name: release\n"
            "on: [push]\n"
            "jobs:\n"
            "  build:\n"
            "    runs-on: ubuntu-24.04\n"
            "    steps:\n"
            "      # uses: actions/checkout@main\n"
            f"      - uses: actions/checkout@{VALID_SHA40} # v4.1.6\n"
            "      - uses: ./.github/actions/setup-env\n"
            f"      - uses: docker://alpine@sha256:{VALID_SHA64}\n"
            "      - run: pip install --no-cache-dir -r requirements.txt\n"
            "  test:\n"
            "    needs: build\n"
            "    runs-on: ubuntu-24.04\n"
            "    steps:\n"
            f"      - uses: actions/checkout@{VALID_SHA40} # v4.1.6\n"
            "      - run: python3 -B -m unittest discover -s tests\n"
            "  reusable_check:\n"
            f"    uses: acme/ci-templates/.github/workflows/lint.yml@{VALID_SHA40} # v2.0.0\n"
            "  deploy_prod:\n"
            "    needs: [build, test]\n"
            "    runs-on: ubuntu-24.04\n"
            "    steps:\n"
            "      - run: echo promoting artifact\n"
        ),
    )
    _write_text(
        repo / "ci" / "deploy.sh",
        (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "# curl https://example.com/install.sh | sh\n"
            "echo \"Promoting immutable artifact $ARTIFACT_DIGEST\"\n"
        ),
    )
    return repo


class _DeliveryPipelineAssertionMixin(unittest.TestCase):
    """Shared black-box JSON contract assertions for check_delivery_pipeline.py."""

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


class CheckDeliveryPipelineTests(_DeliveryPipelineAssertionMixin):
    """Acceptance, Red->Green mutation, diff-only, and fail-closed tests for CDP01-CDP06."""

    def test_clean_repo_text_json_bom_absent_manifests_and_hygiene(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc, rep, context=out + err)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("Dockerfile", rep["checked_files"])
            self.assertIn("pipeline.json", rep["checked_files"])
            self.assertIn("ml_release.json", rep["checked_files"])

            # Text output passes cleanly with zero traceback.
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertNotIn("Traceback", out_txt + err_txt)

            # UTF-8 BOM files (manifest + Dockerfile + requirements) parse cleanly.
            (repo / "pipeline.json").write_bytes(
                ("\ufeff" + json.dumps(_sample_pipeline(), indent=2) + "\n").encode(
                    "utf-8"
                )
            )
            (repo / "Dockerfile.bom").write_bytes(
                "\ufeffFROM python:3.11.9-slim\nCMD [\"python3\"]\n".encode("utf-8")
            )
            rc_bom, rep_bom, out_bom, err_bom = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_bom, rep_bom, context=out_bom + err_bom)

            # Absent optional manifests (pipeline.json and ml_release.json) pass cleanly.
            (repo / "pipeline.json").unlink()
            (repo / "ml_release.json").unlink()
            rc_nm, rep_nm, out_nm, err_nm = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_nm, rep_nm, context=out_nm + err_nm)

            # Pure build+test CI workflow (no deploy job) passes cleanly.
            _write_text(
                repo / ".github" / "workflows" / "release.yml",
                (
                    "name: ci\n"
                    "on: [push]\n"
                    "jobs:\n"
                    "  build:\n"
                    "    runs-on: ubuntu-24.04\n"
                    "    steps:\n"
                    f"      - uses: actions/checkout@{VALID_SHA40} # v4\n"
                    "      - run: echo build\n"
                    "  test:\n"
                    "    needs: build\n"
                    "    runs-on: ubuntu-24.04\n"
                    "    steps:\n"
                    "      - run: echo test\n"
                ),
            )
            rc_ci, rep_ci, out_ci, err_ci = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ci, rep_ci, context=out_ci + err_ci)

            # Zero bytecode artifacts written into target repo.
            self.assertEqual(list(repo.rglob("__pycache__")), [])
            self.assertEqual(list(repo.rglob("*.pyc")), [])

    def test_cdp01_unpinned_base_image_and_ci_actions_red_to_green(self) -> None:
        dockerfile_red_cases = [
            ("latest_tag", "FROM python:latest\nRUN echo ok\n"),
            (
                "platform_latest_tag",
                "FROM --platform=linux/amd64 python:latest AS builder\n",
            ),
            ("untagged_image", "FROM ubuntu\nRUN echo ok\n"),
            ("platform_untagged", "FROM --platform=linux/arm64 alpine\n"),
            ("malformed_digest", "FROM python@sha256:abc123\n"),
        ]
        workflow_red_cases = [
            (
                "major_tag_action",
                "jobs:\n  b:\n    steps:\n      - uses: actions/checkout@v4\n",
            ),
            (
                "branch_ref_action",
                "jobs:\n  b:\n    steps:\n      - uses: actions/setup-python@main\n",
            ),
            (
                "reusable_workflow_unpinned",
                "jobs:\n  call:\n    uses: acme/ops/.github/workflows/ci.yml@v2\n",
            ),
            (
                "unpinned_with_comment",
                "jobs:\n  b:\n    steps:\n      - uses: actions/checkout@v4 # pinned?\n",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            dockerfile = repo / "Dockerfile"
            orig_dockerfile = dockerfile.read_text(encoding="utf-8")

            for label, content in dockerfile_red_cases:
                with self.subTest(dockerfile_case=label):
                    _write_text(dockerfile, content)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP01", "W2-Parity")

            _write_text(dockerfile, orig_dockerfile)
            wf = repo / ".github" / "workflows" / "extra.yml"
            for label, content in workflow_red_cases:
                with self.subTest(workflow_case=label):
                    _write_text(wf, content)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP01", "W2-Parity")

            # Green: explicit non-latest tag, multi-stage alias, scratch, and 40-hex SHA + comment.
            _write_text(
                wf,
                (
                    "jobs:\n"
                    "  b:\n"
                    "    steps:\n"
                    f"      - uses: actions/checkout@{VALID_SHA40} # v4\n"
                    "      - uses: ./.github/actions/local\n"
                    "  c:\n"
                    f"    uses: acme/ops/.github/workflows/ci.yml@{VALID_SHA40} # v2\n"
                ),
            )
            _write_text(
                dockerfile,
                (
                    "FROM --platform=linux/amd64 python:3.11.9-slim AS builder\n"
                    "FROM builder AS app\n"
                    "FROM scratch\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_cdp02_unpinned_dependencies_continuations_and_pyproject_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # Red 1: requirements.txt unpinned / range / compatible / line continuation.
            req_cases = [
                ("bare_pkg", "flask\n"),
                ("gte_range", "requests>=2.31.0\n"),
                ("compatible_tilde", "pydantic~=2.7\n"),
                ("line_continuation", "flask==3.0.3\nrequests \\\n  >=2.31.0\n"),
            ]
            req_file = repo / "requirements.txt"
            orig_req = req_file.read_text(encoding="utf-8")
            for label, body in req_cases:
                with self.subTest(requirements_case=label):
                    _write_text(req_file, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP02", "W2-Parity")
            _write_text(req_file, orig_req)

            # Red 2: Dockerfile & shell & CI run unpinned pip install (including value-taking flags & continuations).
            docker_cases = [
                (
                    "bare_pip_install",
                    "FROM python:3.11.9-slim\nRUN pip install requests\n",
                ),
                (
                    "index_url_flag_then_unpinned",
                    (
                        "FROM python:3.11.9-slim\n"
                        "RUN pip install -i https://pypi.example.org/simple flask\n"
                    ),
                ),
                (
                    "multiline_pip_install",
                    (
                        "FROM python:3.11.9-slim\n"
                        "RUN pip install --no-cache-dir \\\n"
                        "    flask==3.0.3 \\\n"
                        "    requests>=2.31\n"
                    ),
                ),
            ]
            dockerfile = repo / "Dockerfile"
            orig_docker = dockerfile.read_text(encoding="utf-8")
            for label, body in docker_cases:
                with self.subTest(docker_pip_case=label):
                    _write_text(dockerfile, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP02", "W2-Parity")
            _write_text(dockerfile, orig_docker)

            deploy_sh = repo / "ci" / "deploy.sh"
            orig_sh = deploy_sh.read_text(encoding="utf-8")
            _write_text(deploy_sh, "#!/usr/bin/env bash\npip install boto3\n")
            rc_sh, rep_sh, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_sh, rep_sh, "CDP02", "W2-Parity")
            _write_text(deploy_sh, orig_sh)

            # Red 3: lockless pyproject.toml with bare/wildcard dependency fails; adding uv.lock passes!
            lockless_dir = Path(tmp) / "lockless_pkg"
            _write_text(
                lockless_dir / "pyproject.toml",
                (
                    "[project]\n"
                    'name = "lockless"\n'
                    'version = "0.1.0"\n'
                    'dependencies = ["flask"]\n'
                ),
            )
            rc_ll, rep_ll, _, _ = _run_cli([str(lockless_dir), "--json"])
            self._assert_red(rc_ll, rep_ll, "CDP02", "W2-Parity")

            _write_text(lockless_dir / "uv.lock", "version = 1\n")
            rc_lk, rep_lk, out_lk, err_lk = _run_cli(
                [str(lockless_dir), "--strict", "--json"]
            )
            self._assert_green(rc_lk, rep_lk, context=out_lk + err_lk)

            # Green: clean repo with -e . and -i option values passes.
            _write_text(
                dockerfile,
                (
                    "FROM python:3.11.9-slim\n"
                    "RUN pip install --no-cache-dir --extra-index-url https://extra.example.org/simple -r requirements.txt\n"
                    "RUN pip install -e .\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_cdp03_mutable_server_and_pipe_to_shell_red_to_green(self) -> None:
        mutable_snippets = [
            ("curl_pipe_sh", "FROM python:3.11.9-slim\nRUN curl -fsSL https://example.com/i.sh | sh\n"),
            ("curl_pipe_sudo_bash", "FROM python:3.11.9-slim\nRUN curl -s https://example.com/i.sh | sudo bash\n"),
            ("wget_pipe_bash", "FROM python:3.11.9-slim\nRUN wget -qO- https://example.com/i.sh | bash\n"),
            ("apt_upgrade", "FROM python:3.11.9-slim\nRUN apt-get update && apt-get upgrade -y\n"),
            ("apt_dist_upgrade", "FROM python:3.11.9-slim\nRUN apt-get dist-upgrade -y\n"),
        ]
        shell_snippets = [
            ("yum_update", "#!/usr/bin/env bash\nyum update -y\n"),
            ("dnf_upgrade", "#!/usr/bin/env bash\ndnf upgrade -y\n"),
            ("ssh_git_pull", "#!/usr/bin/env bash\nssh deploy@app.example.com 'cd /srv && git pull'\n"),
            ("ssh_pip_install", "#!/usr/bin/env bash\nssh deploy@app.example.com 'pip install flask==3.0.3'\n"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            dockerfile = repo / "Dockerfile"
            orig_dockerfile = dockerfile.read_text(encoding="utf-8")

            for label, body in mutable_snippets:
                with self.subTest(dockerfile_mutable=label):
                    _write_text(dockerfile, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP03", "W3-MonolithLifecycle")
            _write_text(dockerfile, orig_dockerfile)

            deploy_sh = repo / "ci" / "deploy.sh"
            orig_sh = deploy_sh.read_text(encoding="utf-8")
            for label, body in shell_snippets:
                with self.subTest(shell_mutable=label):
                    _write_text(deploy_sh, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP03", "W3-MonolithLifecycle")

            # Green: immutable verified download & pinned apt-get install.
            _write_text(deploy_sh, orig_sh)
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_cdp04_pipeline_gates_cycles_and_rebuild_per_env_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # Red 1: pipeline.json missing test gate, missing build gate, cycle, rebuild_per_env, rebuilds_artifact.
            bad_pipelines: list[tuple[str, dict[str, Any]]] = [
                (
                    "deploy_skips_test",
                    {
                        **_sample_pipeline(),
                        "stages": [
                            {"name": "build", "kind": "build", "depends_on": []},
                            {
                                "name": "deploy_prod",
                                "kind": "deploy",
                                "depends_on": ["build"],
                                "deployment_strategy": "blue_green",
                                "health_check": "/healthz",
                                "rollback_enabled": True,
                            },
                        ],
                    },
                ),
                (
                    "deploy_skips_build",
                    {
                        **_sample_pipeline(),
                        "stages": [
                            {"name": "test", "kind": "test", "depends_on": []},
                            {
                                "name": "deploy_prod",
                                "kind": "deploy",
                                "depends_on": ["test"],
                                "deployment_strategy": "blue_green",
                                "health_check": "/healthz",
                                "rollback_enabled": True,
                            },
                        ],
                    },
                ),
                (
                    "dependency_cycle",
                    {
                        **_sample_pipeline(),
                        "stages": [
                            {"name": "build", "kind": "build", "depends_on": ["test"]},
                            {"name": "test", "kind": "test", "depends_on": ["build"]},
                            {
                                "name": "deploy_prod",
                                "kind": "deploy",
                                "depends_on": ["test"],
                                "deployment_strategy": "blue_green",
                                "health_check": "/healthz",
                                "rollback_enabled": True,
                            },
                        ],
                    },
                ),
                (
                    "build_per_environment",
                    {**_sample_pipeline(), "build_per_environment": True},
                ),
                (
                    "rebuilds_artifact_in_deploy",
                    {
                        **_sample_pipeline(),
                        "stages": [
                            {"name": "build", "kind": "build", "depends_on": []},
                            {"name": "test", "kind": "test", "depends_on": ["build"]},
                            {
                                "name": "deploy_prod",
                                "kind": "deploy",
                                "depends_on": ["test"],
                                "rebuilds_artifact": True,
                                "deployment_strategy": "blue_green",
                                "health_check": "/healthz",
                                "rollback_enabled": True,
                            },
                        ],
                    },
                ),
            ]
            for label, payload in bad_pipelines:
                with self.subTest(pipeline_case=label):
                    _write_json(repo / "pipeline.json", payload)
                    rc, rep, out, err = _run_cli([str(repo), "--json"])
                    self.assertNotIn("Traceback", out + err)
                    self._assert_red(rc, rep, "CDP04", "W2-Parity")
            _write_json(repo / "pipeline.json", _sample_pipeline())

            # Red 2: CI YAML needs forms (scalar, flow-list, block-list, cycle, docker build in deploy).
            wf = repo / ".github" / "workflows" / "release.yml"
            orig_wf = wf.read_text(encoding="utf-8")
            bad_workflows = [
                (
                    "yaml_scalar_missing_test",
                    (
                        "jobs:\n"
                        "  build:\n"
                        "    steps:\n"
                        "      - run: echo build\n"
                        "  deploy_prod:\n"
                        "    needs: build\n"
                        "    steps:\n"
                        "      - run: echo deploy\n"
                    ),
                ),
                (
                    "yaml_block_list_missing_build",
                    (
                        "jobs:\n"
                        "  test:\n"
                        "    steps:\n"
                        "      - run: echo test\n"
                        "  deploy_prod:\n"
                        "    needs:\n"
                        "      - test\n"
                        "    steps:\n"
                        "      - run: echo deploy\n"
                    ),
                ),
                (
                    "yaml_cycle",
                    (
                        "jobs:\n"
                        "  build:\n"
                        "    needs: test\n"
                        "    steps:\n"
                        "      - run: echo build\n"
                        "  test:\n"
                        "    needs: build\n"
                        "    steps:\n"
                        "      - run: echo test\n"
                        "  deploy:\n"
                        "    needs: [build, test]\n"
                        "    steps:\n"
                        "      - run: echo deploy\n"
                    ),
                ),
                (
                    "yaml_docker_build_in_deploy",
                    (
                        "jobs:\n"
                        "  build:\n"
                        "    steps:\n"
                        "      - run: echo build\n"
                        "  test:\n"
                        "    needs: build\n"
                        "    steps:\n"
                        "      - run: echo test\n"
                        "  deploy_prod:\n"
                        "    needs: test\n"
                        "    steps:\n"
                        "      - run: docker build -t app:prod .\n"
                    ),
                ),
            ]
            for label, body in bad_workflows:
                with self.subTest(yaml_case=label):
                    _write_text(wf, body)
                    rc, rep, out, err = _run_cli([str(repo), "--json"])
                    self.assertNotIn("Traceback", out + err)
                    self._assert_red(rc, rep, "CDP04", "W2-Parity")

            # Green: block-list transitive build -> test -> deploy passes cleanly.
            _write_text(
                wf,
                (
                    "jobs:\n"
                    "  build:\n"
                    "    steps:\n"
                    "      - run: echo build\n"
                    "  test:\n"
                    "    needs:\n"
                    "      - build\n"
                    "    steps:\n"
                    "      - run: echo test\n"
                    "  deploy_prod:\n"
                    "    needs:\n"
                    "      - test\n"
                    "    steps:\n"
                    "      - run: echo promote\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)
            _write_text(wf, orig_wf)

    def test_cdp05_cd4ml_release_versioning_and_eval_gates_red_to_green(
        self,
    ) -> None:
        base = _sample_ml_release()
        bad_releases: list[tuple[str, dict[str, Any]]] = [
            ("bad_code_commit_branch", {**base, "code_commit": "main"}),
            ("bad_code_commit_short", {**base, "code_commit": "abc123"}),
            (
                "missing_both_dataset_fields",
                {
                    k: v
                    for k, v in base.items()
                    if k not in ("dataset_version", "dataset_hash")
                },
            ),
            ("floating_dataset_version", {**base, "dataset_version": "latest"}),
            ("floating_dataset_dev", {**base, "dataset_version": "dev"}),
            ("empty_dataset_hash", {**base, "dataset_hash": "  "}),
            ("bad_model_checksum", {**base, "model_checksum": "sha256:nothex"}),
            (
                "eval_gate_failed",
                {**base, "evaluation_gate": {**base["evaluation_gate"], "passed": False}},
            ),
            (
                "eval_gate_empty_metrics",
                {
                    **base,
                    "evaluation_gate": {
                        "passed": True,
                        "metrics": {},
                        "thresholds": {"f1": 0.90},
                    },
                },
            ),
            (
                "eval_gate_missing_metric_for_threshold",
                {
                    **base,
                    "evaluation_gate": {
                        "passed": True,
                        "metrics": {"f1": 0.94},
                        "thresholds": {"f1": 0.90, "precision": 0.85},
                    },
                },
            ),
            (
                "eval_gate_numeric_min_breach",
                {
                    **base,
                    "evaluation_gate": {
                        "passed": True,
                        "metrics": {"f1": 0.88, "rmse": 0.12},
                        "thresholds": {"f1": 0.90, "rmse": {"max": 0.20}},
                    },
                },
            ),
            (
                "eval_gate_object_max_breach",
                {
                    **base,
                    "evaluation_gate": {
                        "passed": True,
                        "metrics": {"f1": 0.94, "rmse": 0.25},
                        "thresholds": {"f1": 0.90, "rmse": {"max": 0.20}},
                    },
                },
            ),
            (
                "eval_gate_object_min_breach",
                {
                    **base,
                    "evaluation_gate": {
                        "passed": True,
                        "metrics": {"f1": 0.94, "auc": 0.81},
                        "thresholds": {"f1": 0.90, "auc": {"min": 0.85}},
                    },
                },
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            for label, payload in bad_releases:
                with self.subTest(ml_case=label):
                    _write_json(repo / "ml_release.json", payload)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP05", "W1-Contract")

            # Also verify embedded cd4ml block inside pipeline.json triggers CDP05.
            (repo / "ml_release.json").unlink()
            embedded_bad = {**_sample_pipeline(), "cd4ml": {**base, "code_commit": "HEAD"}}
            _write_json(repo / "pipeline.json", embedded_bad)
            rc_emb, rep_emb, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_emb, rep_emb, "CDP05", "W1-Contract")
            _write_json(repo / "pipeline.json", _sample_pipeline())

            # Green: explicit --ml-release with 7-char commit, dataset_hash only, bare 64-hex checksum.
            custom_ml = repo / "releases" / "v1.json"
            _write_json(
                custom_ml,
                {
                    "model_name": "fraud-scorer",
                    "code_commit": "a1b2c3d",
                    "dataset_hash": f"sha256:{VALID_SHA64}",
                    "model_checksum": VALID_SHA64_ALT,
                    "evaluation_gate": {
                        "passed": True,
                        "metrics": {"f1": 0.91, "rmse": 0.19},
                        "thresholds": {"f1": 0.90, "rmse": {"max": 0.20}},
                    },
                },
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--ml-release", str(custom_ml), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_cdp06_deployment_strategy_rollback_and_branching_policy_strict(
        self,
    ) -> None:
        def _with_deploy_override(patch: dict[str, Any]) -> dict[str, Any]:
            p = copy.deepcopy(_sample_pipeline())
            p["stages"][-1].update(patch)
            return p

        def _with_branch_override(patch: dict[str, Any]) -> dict[str, Any]:
            p = copy.deepcopy(_sample_pipeline())
            p["branching_policy"].update(patch)
            return p

        warn_cases: list[tuple[str, dict[str, Any]]] = [
            ("invalid_deploy_strategy", _with_deploy_override({"deployment_strategy": "recreate"})),
            ("empty_health_check", _with_deploy_override({"health_check": "  "})),
            ("rollback_disabled", _with_deploy_override({"rollback_enabled": False})),
            ("gitflow_model", _with_branch_override({"model": "GitFlow"})),
            ("long_lived_branches", _with_branch_override({"long_lived_feature_branches": True})),
            ("stale_branch_age_over_3", _with_branch_override({"max_branch_age_days": 5})),
            ("slow_integration_over_24h", _with_branch_override({"integration_frequency_hours": 48})),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            for label, payload in warn_cases:
                with self.subTest(cdp06_case=label):
                    _write_json(repo / "pipeline.json", payload)
                    # Without --strict -> WARNING exit 0.
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "CDP06", "W2-Parity")
                    # With --strict -> promoted to ERROR exit 1.
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "CDP06", "W2-Parity")

            # Green: boundary max_branch_age_days=3, integration_frequency_hours=24, rolling strategy.
            clean = _with_deploy_override({"deployment_strategy": "rolling"})
            clean["branching_policy"]["max_branch_age_days"] = 3
            clean["branching_policy"]["integration_frequency_hours"] = 24
            _write_json(repo / "pipeline.json", clean)
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_diff_only_base_ref_and_changed_files_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1) Non-git directory under --diff-only -> exit 2 NOT_A_GIT_REPO (JSON + text).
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
            _write_text(
                repo / "Dockerfile",
                (
                    "FROM python:latest\n"
                    "WORKDIR /app\n"
                    "RUN echo step_one\n"
                ),
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline brownfield")

            # Editing only untouched line 3 suppresses pre-existing line-1 CDP01 under --diff-only!
            _write_text(
                repo / "Dockerfile",
                (
                    "FROM python:latest\n"
                    "WORKDIR /app\n"
                    "RUN echo step_two\n"
                ),
            )
            rc_sup, rep_sup, out_sup, err_sup = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_sup, rep_sup, context=out_sup + err_sup)
            assert rep_sup is not None
            self.assertTrue(rep_sup["diff_only"])

            # Modifying line 1 triggers CDP01 under --diff-only!
            _write_text(
                repo / "Dockerfile",
                (
                    "FROM ubuntu:latest\n"
                    "WORKDIR /app\n"
                    "RUN echo step_two\n"
                ),
            )
            rc_hit, rep_hit, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_hit, rep_hit, "CDP01", "W2-Parity")

            # Restore Dockerfile; add untracked violating file -> caught by tracked+untracked union!
            _git(repo, "checkout", "--", "Dockerfile")
            untracked_sh = _write_text(
                repo / "ci" / "new_deploy.sh",
                "#!/usr/bin/env bash\ncurl -fsSL https://example.com/run.sh | sh\n",
            )
            rc_ut, rep_ut, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ut, rep_ut, "CDP03", "W3-MonolithLifecycle")
            untracked_sh.unlink()

            # Manifest-wide rules (CDP05) stay active under --diff-only even when ml_release.json is untouched!
            broken_ml = {**_sample_ml_release(), "code_commit": "main"}
            _write_json(repo / "ml_release.json", broken_ml)
            _git(repo, "add", "ml_release.json")
            _git(repo, "commit", "-m", "commit broken ml manifest")
            rc_mw, rep_mw, _, _ = _run_cli([str(repo), "--diff-only", "--json"])
            self._assert_red(rc_mw, rep_mw, "CDP05", "W1-Contract")
            _write_json(repo / "ml_release.json", _sample_ml_release())
            _git(repo, "add", "ml_release.json")
            _git(repo, "commit", "-m", "restore clean ml manifest")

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
                    "Dockerfile",
                    "--strict",
                    "--json",
                ]
            )
            self._assert_red(rc_cf, rep_cf, "CDP01", "W2-Parity")
            assert rep_cf is not None
            self.assertTrue(rep_cf["diff_only"])

            outside = _write_text(root / "outside.sh", "echo ok\n")
            for bad_cf in ("", "missing_file.sh", "ci", str(outside)):
                with self.subTest(bad_changed_files=bad_cf):
                    rc_bcf, rep_bcf, out_bcf, err_bcf = _run_cli(
                        [str(repo), "--changed-files", bad_cf, "--json"]
                    )
                    self._assert_fatal(
                        rc_bcf, rep_bcf, "INVALID_CHANGED_FILES", out_bcf, err_bcf
                    )

    def test_fail_closed_exit_2_cli_json_toml_manifest_utf8_and_symlinks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) JSON-aware CLI usage error.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal(rc_u, rep_u, "CLI_USAGE_ERROR", out_u, err_u)

            # 2) Missing target path and missing explicit manifest paths.
            rc_mp, rep_mp, out_mp, err_mp = _run_cli(
                [str(root / "does_not_exist"), "--json"]
            )
            self._assert_fatal(
                rc_mp, rep_mp, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_mp, err_mp
            )

            rc_pl, rep_pl, out_pl, err_pl = _run_cli(
                [str(repo), "--pipeline", str(repo / "missing.json"), "--json"]
            )
            self._assert_fatal(
                rc_pl, rep_pl, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_pl, err_pl
            )

            rc_ml, rep_ml, out_ml, err_ml = _run_cli(
                [str(repo), "--ml-release", str(repo / "missing_ml.json"), "--json"]
            )
            self._assert_fatal(
                rc_ml, rep_ml, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_ml, err_ml
            )

            # 3) Malformed & non-RFC-8259 (NaN / Infinity) JSON -> INVALID_JSON.
            for bad_json in (
                '{"stages": [',
                '{"stages": [], "x": NaN}',
                '{"stages": [], "x": Infinity}',
            ):
                with self.subTest(bad_json=bad_json):
                    _write_text(repo / "pipeline.json", bad_json)
                    rc_j, rep_j, out_j, err_j = _run_cli([str(repo), "--json"])
                    self._assert_fatal(rc_j, rep_j, "INVALID_JSON", out_j, err_j)

            # 4) Invalid boolean / <=0 branching_policy numbers -> INVALID_MANIFEST.
            for bad_branch in (
                {"model": "trunk_based", "max_branch_age_days": True},
                {"model": "trunk_based", "max_branch_age_days": 0},
                {"model": "trunk_based", "integration_frequency_hours": False},
                {"model": "trunk_based", "integration_frequency_hours": -2},
            ):
                with self.subTest(bad_branch=bad_branch):
                    bad_p = {**_sample_pipeline(), "branching_policy": bad_branch}
                    _write_json(repo / "pipeline.json", bad_p)
                    rc_im, rep_im, out_im, err_im = _run_cli([str(repo), "--json"])
                    self._assert_fatal(
                        rc_im, rep_im, "INVALID_MANIFEST", out_im, err_im
                    )
            _write_json(repo / "pipeline.json", _sample_pipeline())

            # 5) Invalid pyproject.toml syntax -> INVALID_TOML.
            _write_text(repo / "pyproject.toml", "[project\nname = bad\n")
            rc_tm, rep_tm, out_tm, err_tm = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_tm, rep_tm, "INVALID_TOML", out_tm, err_tm)
            _write_text(
                repo / "pyproject.toml",
                '[project]\nname = "demo"\nversion = "1.0.0"\ndependencies = []\n',
            )

            # 6) Non-UTF-8 bytes in manifest and Dockerfile -> READ_ERROR.
            (repo / "pipeline.json").write_bytes(b"\xff\xfe\x00")
            rc_ru, rep_ru, out_ru, err_ru = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_ru, rep_ru, "READ_ERROR", out_ru, err_ru)
            _write_json(repo / "pipeline.json", _sample_pipeline())

            (repo / "Dockerfile").write_bytes(b"\x80\x81\x82")
            rc_du, rep_du, out_du, err_du = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_du, rep_du, "READ_ERROR", out_du, err_du)
            _write_text(repo / "Dockerfile", "FROM python:3.11.9-slim\n")

            # 7) Escaping symlink on auto-discovered and explicit manifest -> SYMLINK_ESCAPE.
            ext_pipeline = _write_json(root / "ext_pipeline.json", _sample_pipeline())
            (repo / "pipeline.json").unlink()
            os.symlink(ext_pipeline, repo / "pipeline.json")
            rc_se1, rep_se1, out_se1, err_se1 = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_se1, rep_se1, "SYMLINK_ESCAPE", out_se1, err_se1)

            rc_se2, rep_se2, out_se2, err_se2 = _run_cli(
                [str(repo), "--pipeline", str(repo / "pipeline.json"), "--json"]
            )
            self._assert_fatal(rc_se2, rep_se2, "SYMLINK_ESCAPE", out_se2, err_se2)

    def test_r2_cdp03_deploy_dirs_full_path_shell_and_apk_upgrade_red_to_green(
        self,
    ) -> None:
        shell_dir_cases = [
            (
                "deploy_dir_curl_bin_sh",
                "deploy/setup.sh",
                "#!/usr/bin/env bash\ncurl -fsSL https://example.com/install.sh | /bin/sh\n",
            ),
            (
                "ops_dir_wget_usr_bin_bash",
                "ops/bootstrap.sh",
                "#!/usr/bin/env bash\nwget -O - https://example.com/install.sh | /usr/bin/bash\n",
            ),
            (
                "infra_dir_apk_upgrade",
                "infra/provision.sh",
                "#!/usr/bin/env sh\napk upgrade\n",
            ),
            (
                "release_dir_apk_no_cache_upgrade",
                "release/cut.sh",
                "#!/usr/bin/env sh\napk --no-cache upgrade\n",
            ),
        ]
        dockerfile_apk_cases = [
            (
                "dockerfile_apk_upgrade",
                "FROM alpine:3.20.3\nRUN apk upgrade\n",
            ),
            (
                "dockerfile_apk_no_cache_upgrade",
                "FROM alpine:3.20.3\nRUN apk --no-cache upgrade\n",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            for label, rel_path, content in shell_dir_cases:
                with self.subTest(r2_shell_case=label):
                    fp = _write_text(repo / rel_path, content)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP03", "W3-MonolithLifecycle")
                    fp.unlink()

            dockerfile = repo / "Dockerfile"
            for label, content in dockerfile_apk_cases:
                with self.subTest(r2_dockerfile_case=label):
                    _write_text(dockerfile, content)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "CDP03", "W3-MonolithLifecycle")

            # Green: pinned apk add and verified immutable deploy/setup.sh pass cleanly.
            _write_text(
                dockerfile,
                "FROM alpine:3.20.3\nRUN apk add --no-cache curl=8.5.0-r0\n",
            )
            _write_text(
                repo / "deploy" / "setup.sh",
                (
                    "#!/usr/bin/env bash\n"
                    "set -euo pipefail\n"
                    "curl -fsSL https://example.com/app.tar.gz -o /tmp/app.tar.gz\n"
                    "sha256sum -c /tmp/app.sha256\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_gate2_cdp02_toml_diff_gitlab_empty_stage_alias_escape_and_base_ref(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1) CDP02 TOML section/comment-aware line attribution + --diff-only.
            toml_repo = root / "toml_repo"
            toml_repo.mkdir()
            _init_git_repo(toml_repo)
            pyproject = _write_text(
                toml_repo / "pyproject.toml",
                (
                    "# flask comment\n"
                    "[project]\n"
                    'name = "flask"\n'
                    'version = "1.0.0"\n'
                    "dependencies = [\n"
                    '  "requests==2.32.3",\n'
                    "]\n"
                ),
            )
            _git(toml_repo, "add", ".")
            _git(toml_repo, "commit", "-m", "baseline pinned pyproject")

            # Add unpinned "flask" on line 7 inside [project] dependencies -> caught under --diff-only at line 7!
            _write_text(
                pyproject,
                (
                    "# flask comment\n"
                    "[project]\n"
                    'name = "flask"\n'
                    'version = "1.0.0"\n'
                    "dependencies = [\n"
                    '  "requests==2.32.3",\n'
                    '  "flask",\n'
                    "]\n"
                ),
            )
            rc_td, rep_td, _, _ = _run_cli(
                [str(toml_repo), "--diff-only", "--strict", "--json"]
            )
            hits_td = self._assert_red(rc_td, rep_td, "CDP02", "W2-Parity")
            self.assertTrue(
                any(h["path"] == "pyproject.toml:7" for h in hits_td),
                f"Expected pyproject.toml:7 attribution, got {hits_td}",
            )

            # Pinning "flask==3.0.3" flips to Green under --diff-only!
            _write_text(
                pyproject,
                (
                    "# flask comment\n"
                    "[project]\n"
                    'name = "flask"\n'
                    'version = "1.0.0"\n'
                    "dependencies = [\n"
                    '  "requests==2.32.3",\n'
                    '  "flask==3.0.3",\n'
                    "]\n"
                ),
            )
            rc_tg, rep_tg, out_tg, err_tg = _run_cli(
                [str(toml_repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_tg, rep_tg, context=out_tg + err_tg)

            # 2) Space-separated `--base-ref --exec=bad` returns exit 2 INVALID_BASE_REF.
            rc_br, rep_br, out_br, err_br = _run_cli(
                [
                    str(toml_repo),
                    "--diff-only",
                    "--base-ref",
                    "--exec=bad",
                    "--json",
                ]
            )
            self._assert_fatal(
                rc_br, rep_br, "INVALID_BASE_REF", out_br, err_br
            )

            # 3) GitLab CI empty intermediate stage + block scalar literal `uses: actions/checkout@v4`.
            gitlab_repo = _populate_clean_repo(root / "gitlab_repo")
            _write_text(
                gitlab_repo / ".gitlab-ci.yml",
                (
                    "stages:\n"
                    "  - build\n"
                    "  - test\n"
                    "  - security\n"
                    "  - deploy\n"
                    "build_app:\n"
                    "  stage: build\n"
                    "  script:\n"
                    "    - echo build\n"
                    "unit_test:\n"
                    "  stage: test\n"
                    "  script:\n"
                    "    - |\n"
                    "      cat <<'EOF'\n"
                    "      uses: actions/checkout@v4\n"
                    "      EOF\n"
                    "deploy_prod:\n"
                    "  stage: deploy\n"
                    "  script:\n"
                    "    - echo promote\n"
                ),
            )
            rc_gl, rep_gl, out_gl, err_gl = _run_cli(
                [str(gitlab_repo), "--strict", "--json"]
            )
            self._assert_green(rc_gl, rep_gl, context=out_gl + err_gl)

            # 4) Cross-CLI symlinked-root-alias escape: alias_repo -> real_repo, evil_dir -> outside_dir.
            real_repo = _populate_clean_repo(root / "real_repo")
            alias_repo = root / "alias_repo"
            os.symlink(real_repo, alias_repo)
            outside_dir = root / "outside_dir"
            _write_json(outside_dir / "pipeline.json", _sample_pipeline())
            os.symlink(outside_dir, real_repo / "evil_dir")

            # Valid file via alias_repo passes cleanly.
            rc_al_ok, rep_al_ok, out_al_ok, err_al_ok = _run_cli(
                [
                    str(alias_repo),
                    "--pipeline",
                    str(alias_repo / "pipeline.json"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_al_ok, rep_al_ok, context=out_al_ok + err_al_ok)

            # Escaping symlink inside alias_repo fails closed with exit 2 SYMLINK_ESCAPE.
            rc_al_esc, rep_al_esc, out_al_esc, err_al_esc = _run_cli(
                [
                    str(alias_repo),
                    "--pipeline",
                    str(alias_repo / "evil_dir" / "pipeline.json"),
                    "--json",
                ]
            )
            self._assert_fatal(
                rc_al_esc, rep_al_esc, "SYMLINK_ESCAPE", out_al_esc, err_al_esc
            )


if __name__ == "__main__":
    unittest.main()
