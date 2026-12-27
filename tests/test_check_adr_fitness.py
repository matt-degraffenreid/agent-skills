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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_adr_fitness.py."""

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
    / "architecture-decision-records-and-fitness"
    / "scripts"
    / "check_adr_fitness.py"
)
TOOL_NAME = "check_adr_fitness"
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
    """Runs check_adr_fitness.py via python3 -B subprocess."""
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
            "GIT_AUTHOR_NAME": "ADR Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "ADR Tester",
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
    _git(repo, "config", "user.name", "ADR Tester")
    _git(repo, "config", "commit.gpgsign", "false")


def _sample_radar() -> dict[str, Any]:
    """Returns a ring-keyed tech_radar.json."""
    return {
        "default": ["pydantic", "httpx"],
        "trial": ["duckdb"],
        "retire": ["legacy-orm", "old_rpc"],
    }


def _sample_policy() -> dict[str, Any]:
    """Returns a clean adr_policy.json defining DIP rules."""
    return {
        "dip_rules": [
            {
                "high_level_paths": ["src/domain", "src/application"],
                "forbidden_concrete_imports": [
                    "adapters",
                    "infrastructure",
                    "persistence",
                    "sql_driver",
                ],
                "allowed_ports": ["ports", "interfaces", "protocols"],
            }
        ]
    }


ADR_0001_ACCEPTED = (
    "# ADR-0001: Use Hexagonal Ports\n\n"
    "Status: Accepted\n"
    "fitness_check: tests/test_architecture_fit.py\n\n"
    "## Context\n\n"
    "Domain logic must remain decoupled from database drivers.\n\n"
    "## Decision\n\n"
    "High-level domain packages import only abstract Protocol ports.\n\n"
    "## Consequences\n\n"
    "Concrete adapters are wired exclusively in composition roots.\n"
)

ADR_0002_SUPERSEDED = (
    "# ADR-0002: Single-Node Queue\n\n"
    "Status: Superseded by ADR-0003\n\n"
    "## Context\n\n"
    "Early prototype needed minimal operational overhead.\n\n"
    "## Decision\n\n"
    "Run a single-node queue for initial alpha traffic.\n\n"
    "## Consequences\n\n"
    "Throughput bottlenecks appear under burst load.\n"
)

ADR_0003_SUPERSEDES = (
    "# ADR-0003: Partitioned Event Queue\n\n"
    "## Status\n\n"
    "Accepted\n\n"
    "Supersedes: [ADR-0002](0002-single-node-queue.md)\n\n"
    "## Context\n\n"
    "Production traffic requires horizontal partition scaling.\n\n"
    "## Decision\n\n"
    "Adopt a partitioned queue with idempotent consumer offsets.\n\n"
    "## Consequences\n\n"
    "Requires partition key governance and replay tests.\n\n"
    "## Fitness Function\n\n"
    "Enforced via [Architecture Fit](tests/test_architecture_fit.py).\n"
)

ADR_0004_PROPOSED = (
    "# ADR-0004: Edge Response Cache\n\n"
    "Status: Proposed\n\n"
    "## Context\n\n"
    "Read-heavy catalog queries have predictable TTL windows.\n\n"
    "## Decision\n\n"
    "Introduce a read-through cache behind the catalog port.\n\n"
    "## Consequences\n\n"
    "Cache invalidation policy must be validated before acceptance.\n\n"
    "## Fitness Function\n\n"
    "TBD\n"
)

ADR_0005_NO_FITNESS = (
    "# ADR-0005: Standardize UTC Timestamps\n\n"
    "Status: Accepted\n\n"
    "## Context\n\n"
    "Mixed local timezones cause reconciliation drift.\n\n"
    "## Decision\n\n"
    "Store and emit all timestamps in UTC ISO-8601.\n\n"
    "## Consequences\n\n"
    "Clients format dates for local presentation.\n"
)


def _populate_clean_repo(repo: Path) -> Path:
    """Creates a clean repository satisfying ADR01-ADR06 and false-positive guards."""
    _write_json(repo / "tech_radar.json", _sample_radar())
    _write_json(repo / "adr_policy.json", _sample_policy())

    # Excluded non-ADR files + valid numbered ADRs.
    _write_text(repo / "docs" / "adr" / "README.md", "# Architecture Decision Records\n")
    _write_text(repo / "docs" / "adr" / "index.md", "# ADR Index\n")
    _write_text(repo / "docs" / "adr" / "template.md", "# ADR Template\n")
    _write_text(repo / "docs" / "adr" / "0001-use-hexagonal-ports.md", ADR_0001_ACCEPTED)
    _write_text(repo / "docs" / "adr" / "0002-single-node-queue.md", ADR_0002_SUPERSEDED)
    _write_text(
        repo / "docs" / "adr" / "0003-partitioned-event-queue.md", ADR_0003_SUPERSEDES
    )
    _write_text(repo / "docs" / "adr" / "0004-edge-response-cache.md", ADR_0004_PROPOSED)
    _write_text(
        repo / "docs" / "adr" / "0005-standardize-utc-timestamps.md", ADR_0005_NO_FITNESS
    )

    # Non-empty fitness function script backing ADR-0001 and ADR-0003.
    _write_text(
        repo / "tests" / "test_architecture_fit.py",
        (
            "def test_ports_isolated() -> None:\n"
            "    allowed = ('ports', 'interfaces')\n"
            "    assert 'ports' in allowed\n"
        ),
    )

    # Clean dependency files (commented retired tech must NOT trigger ADR04).
    _write_text(
        repo / "requirements.txt",
        (
            "# legacy-orm==1.0.0\n"
            "pydantic==2.8.0\n"
            "duckdb==1.0.0\n"
        ),
    )
    _write_text(
        repo / "pyproject.toml",
        (
            "[project]\n"
            'name = "clean-arch-app"\n'
            'version = "0.1.0"\n'
            'dependencies = ["pydantic==2.8.0", "httpx==0.27.0"]\n\n'
            "[project.optional-dependencies]\n"
            'analytics = ["duckdb==1.0.0"]\n'
        ),
    )

    # Clean hexagonal code: ports, adapters, domain using port + string literal guard, exempt wiring.
    _write_text(
        repo / "src" / "ports" / "order_repo.py",
        (
            "from typing import Protocol\n\n"
            "class OrderRepoPort(Protocol):\n"
            "    def load(self, order_id: str) -> dict[str, str]: ...\n"
        ),
    )
    _write_text(
        repo / "src" / "adapters" / "sql_order_repo.py",
        (
            "class SqlOrderRepo:\n"
            "    def load(self, order_id: str) -> dict[str, str]:\n"
            "        return {'id': order_id}\n"
        ),
    )
    _write_text(
        repo / "src" / "domain" / "order_service.py",
        (
            "from ports.order_repo import OrderRepoPort\n\n"
            "RETIRED_NOTE = 'migrated away from legacy_orm and old_rpc'\n\n"
            "def fetch_order(repo: OrderRepoPort, order_id: str) -> dict[str, str]:\n"
            "    return repo.load(order_id)\n"
        ),
    )
    _write_text(
        repo / "src" / "wiring" / "bootstrap.py",
        (
            "from adapters.sql_order_repo import SqlOrderRepo\n"
            "from domain.order_service import fetch_order\n\n"
            "def wire_and_load(order_id: str) -> dict[str, str]:\n"
            "    return fetch_order(SqlOrderRepo(), order_id)\n"
        ),
    )
    return repo


class _AdrFitnessAssertionMixin(unittest.TestCase):
    """Shared black-box JSON contract assertions for check_adr_fitness.py."""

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
        expected_codes: str | set[str],
        out: str,
        err: str,
    ) -> None:
        allowed = (
            {expected_codes} if isinstance(expected_codes, str) else expected_codes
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
        self.assertIn(report["error"], allowed)
        self.assertTrue(str(report["message"]).strip())
        self.assertTrue(str(report["instruction"]).strip())


class CheckAdrFitnessTests(_AdrFitnessAssertionMixin):
    """Acceptance, Red->Green mutation, --strict, --diff-only, and fail-closed tests."""

    def test_clean_repo_text_json_bom_formats_and_absent_optional_manifests(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # 1) Strict JSON pass.
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc, rep, context=out + err)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("docs/adr/0001-use-hexagonal-ports.md", rep["checked_files"])

            # 2) Text output mode passes without traceback.
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertNotIn("Traceback", out_txt + err_txt)

            # 3) Alternative technologies-array tech_radar.json & fitness_policy.json fallback pass.
            _write_json(
                repo / "tech_radar.json",
                {
                    "technologies": [
                        {"name": "Pydantic", "ring": "default", "packages": ["pydantic"]},
                        {"name": "DuckDB", "ring": "trial", "packages": ["duckdb"]},
                        {
                            "name": "LegacyORM",
                            "ring": "retire",
                            "packages": ["legacy-orm"],
                            "imports": ["legacy_orm"],
                        },
                    ]
                },
            )
            (repo / "adr_policy.json").rename(repo / "fitness_policy.json")
            rc_alt, rep_alt, out_alt, err_alt = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_alt, rep_alt, context=out_alt + err_alt)

            # 4) UTF-8 BOM ADR, JSON, and Python files parse cleanly.
            (repo / "docs" / "adr" / "0001-use-hexagonal-ports.md").write_bytes(
                ("\ufeff" + ADR_0001_ACCEPTED).encode("utf-8")
            )
            (repo / "src" / "domain" / "bom_clean.py").write_bytes(
                "\ufeffdef pure_calc(x: int) -> int:\n    return x * 2\n".encode("utf-8")
            )
            rc_bom, rep_bom, out_bom, err_bom = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_bom, rep_bom, context=out_bom + err_bom)

            # 5) Explicit --adr-dir, --radar, --policy flags pass cleanly.
            rc_ex, rep_ex, out_ex, err_ex = _run_cli(
                [
                    str(repo),
                    "--adr-dir",
                    str(repo / "docs" / "adr"),
                    "--radar",
                    str(repo / "tech_radar.json"),
                    "--policy",
                    str(repo / "fitness_policy.json"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_ex, rep_ex, context=out_ex + err_ex)

            # 6) Absent optional manifests (tech_radar.json + fitness_policy.json deleted) pass.
            (repo / "tech_radar.json").unlink()
            (repo / "fitness_policy.json").unlink()
            rc_nm, rep_nm, out_nm, err_nm = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_nm, rep_nm, context=out_nm + err_nm)

            # 7) Zero bytecode artifacts created inside target repo.
            self.assertEqual(list(repo.rglob("__pycache__")), [])
            self.assertEqual(list(repo.rglob("*.pyc")), [])

    def test_adr01_malformed_filenames_status_and_sections_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            adr_dir = repo / "docs" / "adr"

            valid_body = (
                "# ADR-0006: Valid Body\n\n"
                "Status: Accepted\n\n"
                "## Context\n\nNeed clarity.\n\n"
                "## Decision\n\nAdopt clarity.\n\n"
                "## Consequences\n\nEasier maintenance.\n"
            )

            # Bad filename patterns: 0000 prefix, non-numbered slug, duplicate 0001 number.
            for bad_name in ("0000-zero-prefix.md", "missing-number.md", "0001-duplicate.md"):
                with self.subTest(bad_filename=bad_name):
                    p = _write_text(adr_dir / bad_name, valid_body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "ADR01", "W1-Contract")
                    p.unlink()

            # Content defects: invalid status, missing section, empty section, fenced-only heading.
            bad_contents = {
                "invalid_status": (
                    "# ADR-0006: Bad Status\n\n"
                    "Status: Draft\n\n"
                    "## Context\n\nCtx.\n\n"
                    "## Decision\n\nDec.\n\n"
                    "## Consequences\n\nCons.\n"
                ),
                "missing_consequences": (
                    "# ADR-0006: Missing Section\n\n"
                    "Status: Accepted\n\n"
                    "## Context\n\nCtx.\n\n"
                    "## Decision\n\nDec.\n"
                ),
                "empty_decision_section": (
                    "# ADR-0006: Empty Decision\n\n"
                    "Status: Accepted\n\n"
                    "## Context\n\nCtx.\n\n"
                    "## Decision\n\n\n"
                    "## Consequences\n\nCons.\n"
                ),
                "heading_only_in_fenced_code_block": (
                    "# ADR-0006: Fenced Heading\n\n"
                    "Status: Accepted\n\n"
                    "## Context\n\nCtx.\n\n"
                    "```markdown\n"
                    "## Decision\n\nFake decision inside fence.\n"
                    "```\n\n"
                    "## Consequences\n\nCons.\n"
                ),
            }
            target = adr_dir / "0006-checked-adr.md"
            for label, text in bad_contents.items():
                with self.subTest(variant=label):
                    _write_text(target, text)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "ADR01", "W1-Contract")

            # Green: valid ADR-0006 with heading-style Status section.
            _write_text(
                target,
                (
                    "# ADR-0006: Heading Status\n\n"
                    "## Status\n\n"
                    "Accepted\n\n"
                    "## Context\n\nNeed uniform retries.\n\n"
                    "## Decision\n\nUse bounded exponential backoff.\n\n"
                    "## Consequences\n\nTransient spikes recover cleanly.\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_adr02_superseding_link_integrity_and_reciprocity_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            adr_dir = repo / "docs" / "adr"

            # (a) Superseded ADR missing target reference.
            _write_text(
                adr_dir / "0002-single-node-queue.md",
                ADR_0002_SUPERSEDED.replace(
                    "Status: Superseded by ADR-0003", "Status: Superseded"
                ),
            )
            rc_a, rep_a, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_a, rep_a, "ADR02", "W2-Parity")

            # (b1) Superseded ADR pointing to missing target ADR-9999.
            _write_text(
                adr_dir / "0002-single-node-queue.md",
                ADR_0002_SUPERSEDED.replace("ADR-0003", "ADR-9999"),
            )
            rc_b1, rep_b1, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_b1, rep_b1, "ADR02", "W2-Parity")

            # (b2) Self-superseding ADR-0002 -> ADR-0002.
            _write_text(
                adr_dir / "0002-single-node-queue.md",
                ADR_0002_SUPERSEDED.replace("ADR-0003", "ADR-0002"),
            )
            rc_b2, rep_b2, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_b2, rep_b2, "ADR02", "W2-Parity")

            # (c) Target ADR-0003 lacks reciprocal Supersedes: ADR-0002.
            _write_text(adr_dir / "0002-single-node-queue.md", ADR_0002_SUPERSEDED)
            _write_text(
                adr_dir / "0003-partitioned-event-queue.md",
                ADR_0003_SUPERSEDES.replace(
                    "Supersedes: [ADR-0002](0002-single-node-queue.md)\n\n", ""
                ),
            )
            rc_c, rep_c, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_c, rep_c, "ADR02", "W2-Parity")

            # (d) ADR-0003 declares Supersedes: ADR-0005 where ADR-0005 is still Accepted (not Superseded).
            _write_text(
                adr_dir / "0003-partitioned-event-queue.md",
                ADR_0003_SUPERSEDES.replace(
                    "Supersedes: [ADR-0002](0002-single-node-queue.md)",
                    "Supersedes: ADR-0002\nSupersedes: ADR-0005",
                ),
            )
            rc_d, rep_d, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_d, rep_d, "ADR02", "W2-Parity")

            # Green: heading-style `## Status\n\nSuperseded by [ADR-0003](...)` + reciprocal Supersedes.
            _write_text(
                adr_dir / "0002-single-node-queue.md",
                ADR_0002_SUPERSEDED.replace(
                    "Status: Superseded by ADR-0003",
                    "## Status\n\nSuperseded by [ADR-0003](0003-partitioned-event-queue.md)",
                ),
            )
            _write_text(
                adr_dir / "0003-partitioned-event-queue.md", ADR_0003_SUPERSEDES
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_adr03_accepted_adr_immutability_status_flip_vs_decision_edit(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1) --changed-files in a non-git dir cleanly skips git-history ADR03 without crashing.
            non_git = _populate_clean_repo(root / "non_git")
            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [
                    str(non_git),
                    "--changed-files",
                    "docs/adr/0001-use-hexagonal-ports.md",
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_ng, rep_ng, context=out_ng + err_ng)

            # 2) Initialize git repo and commit baseline ADRs.
            repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(repo)
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline ADRs")

            adr1 = repo / "docs" / "adr" / "0001-use-hexagonal-ports.md"
            adr4 = repo / "docs" / "adr" / "0004-edge-response-cache.md"

            # Green A: Pure status flip Accepted -> Superseded by ADR-0006 (Decision body UNCHANGED) PASSES!
            _write_text(
                adr1,
                ADR_0001_ACCEPTED.replace(
                    "Status: Accepted", "Status: Superseded by ADR-0006"
                ),
            )
            adr6 = _write_text(
                repo / "docs" / "adr" / "0006-clean-ports-v2.md",
                (
                    "# ADR-0006: Clean Ports v2\n\n"
                    "Status: Accepted\n"
                    "Supersedes: ADR-0001\n\n"
                    "## Context\n\nExtend hexagonal boundaries to workers.\n\n"
                    "## Decision\n\nRequire Protocol ports across API and worker modules.\n\n"
                    "## Consequences\n\nUnified isolation across all runtimes.\n"
                ),
            )
            rc_sf, rep_sf, out_sf, err_sf = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_sf, rep_sf, context=out_sf + err_sf)
            adr6.unlink()
            _git(repo, "checkout", "--", "docs/adr/0001-use-hexagonal-ports.md")

            # Green B: Pure status flip Accepted -> Deprecated (Decision body UNCHANGED) PASSES!
            _write_text(
                adr1,
                ADR_0001_ACCEPTED.replace("Status: Accepted", "Status: Deprecated"),
            )
            rc_dep, rep_dep, out_dep, err_dep = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_dep, rep_dep, context=out_dep + err_dep)
            _git(repo, "checkout", "--", "docs/adr/0001-use-hexagonal-ports.md")

            # Green C: Editing Proposed ADR-0004 Decision body PASSES!
            _write_text(
                adr4,
                ADR_0004_PROPOSED.replace(
                    "Introduce a read-through cache behind the catalog port.",
                    "Introduce an in-memory LRU cache behind the catalog port.",
                ),
            )
            rc_pr, rep_pr, out_pr, err_pr = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_pr, rep_pr, context=out_pr + err_pr)
            _git(repo, "checkout", "--", "docs/adr/0004-edge-response-cache.md")

            # Red 1: Rewriting ## Decision body of committed Accepted ADR-0001 triggers ADR03!
            _write_text(
                adr1,
                ADR_0001_ACCEPTED.replace(
                    "High-level domain packages import only abstract Protocol ports.",
                    "High-level domain packages may import concrete SQL adapters directly.",
                ),
            )
            rc_ed, rep_ed, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ed, rep_ed, "ADR03", "W2-Parity")
            _git(repo, "checkout", "--", "docs/adr/0001-use-hexagonal-ports.md")

            # Red 2: Deleting committed Accepted ADR-0001 triggers ADR03!
            adr1.unlink()
            rc_del, rep_del, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_del, rep_del, "ADR03", "W2-Parity")
            _git(repo, "checkout", "--", "docs/adr/0001-use-hexagonal-ports.md")

            # Red 3: Renaming committed Accepted ADR via git mv and altering Decision triggers ADR03!
            renamed = repo / "docs" / "adr" / "0001-renamed-ports.md"
            _git(
                repo,
                "mv",
                "docs/adr/0001-use-hexagonal-ports.md",
                "docs/adr/0001-renamed-ports.md",
            )
            _write_text(
                renamed,
                ADR_0001_ACCEPTED.replace(
                    "High-level domain packages import only abstract Protocol ports.",
                    "Silently altered decision after rename.",
                ),
            )
            rc_mv, rep_mv, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_mv, rep_mv, "ADR03", "W2-Parity")

    def test_adr04_retired_technology_requirements_pyproject_and_imports_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # Red 1: retired package reintroduced in requirements.txt (PEP 503 _ vs - normalized).
            _write_text(
                repo / "requirements.txt",
                "pydantic==2.8.0\nlegacy_orm==1.4.2\n",
            )
            rc_req, rep_req, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_req, rep_req, "ADR04", "W2-Parity")
            _write_text(repo / "requirements.txt", "# legacy-orm==1.0.0\npydantic==2.8.0\n")

            # Red 2: retired package reintroduced in pyproject.toml dependencies & optional-dependencies.
            _write_text(
                repo / "pyproject.toml",
                (
                    "[project]\n"
                    'name = "app"\n'
                    'version = "0.1.0"\n'
                    'dependencies = ["pydantic==2.8.0", "legacy-orm>=1.0"]\n'
                ),
            )
            rc_pp1, rep_pp1, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_pp1, rep_pp1, "ADR04", "W2-Parity")

            _write_text(
                repo / "pyproject.toml",
                (
                    "[project]\n"
                    'name = "app"\n'
                    'version = "0.1.0"\n'
                    'dependencies = ["pydantic==2.8.0"]\n\n'
                    "[project.optional-dependencies]\n"
                    'rpc = ["old-rpc==0.9.0"]\n'
                ),
            )
            rc_pp2, rep_pp2, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_pp2, rep_pp2, "ADR04", "W2-Parity")
            _write_text(
                repo / "pyproject.toml",
                '[project]\nname = "app"\nversion = "0.1.0"\ndependencies = ["pydantic==2.8.0"]\n',
            )

            # Red 3: retired import in non-test Python file (both import & from-import).
            bad_py = repo / "src" / "adapters" / "retired_usage.py"
            for code in (
                "import legacy_orm\n\ndef ping() -> int:\n    return 1\n",
                "from old_rpc.client import call_remote\n\ndef ping() -> int:\n    return 1\n",
            ):
                with self.subTest(code=code.splitlines()[0]):
                    _write_text(bad_py, code)
                    rc_py, rep_py, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_py, rep_py, "ADR04", "W2-Parity")

            # Green: remove retired import; retired string literal & test import stay clean.
            bad_py.unlink()
            _write_text(
                repo / "tests" / "test_legacy_shim.py",
                "def test_note() -> None:\n    note = 'legacy_orm removed'\n    assert 'legacy_orm' in note\n",
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_adr05_unbacked_fitness_claims_and_strict_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")
            adr1 = repo / "docs" / "adr" / "0001-use-hexagonal-ports.md"
            empty_check = _write_text(repo / "tests" / "empty_check.py", "   \n\t\n")
            _write_text(root / "outside_check.py", "assert True\n")

            bad_fitness_variants = {
                "missing_file_path": ADR_0001_ACCEPTED.replace(
                    "fitness_check: tests/test_architecture_fit.py",
                    "fitness_check: tests/does_not_exist.py",
                ),
                "escaping_repo_path": ADR_0001_ACCEPTED.replace(
                    "fitness_check: tests/test_architecture_fit.py",
                    "fitness_check: ../../../outside_check.py",
                ),
                "directory_not_regular_file": ADR_0001_ACCEPTED.replace(
                    "fitness_check: tests/test_architecture_fit.py",
                    "fitness_check: tests",
                ),
                "empty_whitespace_only_file": ADR_0001_ACCEPTED.replace(
                    "fitness_check: tests/test_architecture_fit.py",
                    "fitness_check: tests/empty_check.py",
                ),
                "placeholder_tbd_in_fitness_section": (
                    "# ADR-0001: Use Hexagonal Ports\n\n"
                    "Status: Accepted\n\n"
                    "## Context\n\nNeed isolation.\n\n"
                    "## Decision\n\nUse ports.\n\n"
                    "## Consequences\n\nDecoupled adapters.\n\n"
                    "## Fitness Function\n\n"
                    "TODO\n"
                ),
            }
            for label, content in bad_fitness_variants.items():
                with self.subTest(variant=label):
                    _write_text(adr1, content)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "ADR05", "W5-AgentHarness")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "ADR05", "W5-AgentHarness")

            # Green: valid backticked repo-relative path AND ./ relative to ADR dir both pass!
            local_check = _write_text(
                repo / "docs" / "adr" / "verify_ports.py",
                "def check() -> bool:\n    return True\n",
            )
            for green_ref in (
                "fitness_check: `tests/test_architecture_fit.py`",
                "fitness_check: ./verify_ports.py",
            ):
                _write_text(
                    adr1,
                    ADR_0001_ACCEPTED.replace(
                        "fitness_check: tests/test_architecture_fit.py", green_ref
                    ),
                )
                rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                    [str(repo), "--strict", "--json"]
                )
                self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)
            empty_check.unlink()
            local_check.unlink()

    def test_adr06_dependency_inversion_policy_and_defaults_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            domain_mod = repo / "src" / "domain" / "order_service.py"

            # Red 1: domain imports concrete adapter (with adr_policy.json present).
            _write_text(
                domain_mod,
                (
                    "from adapters.sql_order_repo import SqlOrderRepo\n\n"
                    "def fetch_order(order_id: str) -> dict[str, str]:\n"
                    "    return SqlOrderRepo().load(order_id)\n"
                ),
            )
            rc_p, rep_p, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_p, rep_p, "ADR06", "W3-MonolithLifecycle")

            # Red 2: custom forbidden_concrete_imports entry (`sql_driver`) in adr_policy.json.
            _write_text(
                domain_mod,
                (
                    "import sql_driver\n\n"
                    "def ping() -> object:\n"
                    "    return sql_driver\n"
                ),
            )
            rc_c, rep_c, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_c, rep_c, "ADR06", "W3-MonolithLifecycle")

            # Red 3: default DIP rules still catch domain -> adapters even when adr_policy.json is absent!
            (repo / "adr_policy.json").unlink()
            _write_text(
                domain_mod,
                (
                    "from adapters.sql_order_repo import SqlOrderRepo\n\n"
                    "def fetch_order(order_id: str) -> dict[str, str]:\n"
                    "    return SqlOrderRepo().load(order_id)\n"
                ),
            )
            rc_def, rep_def, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_def, rep_def, "ADR06", "W3-MonolithLifecycle")

            # Green: restore abstract Protocol port import; composition root src/wiring/bootstrap.py stays exempt!
            _write_json(repo / "adr_policy.json", _sample_policy())
            _write_text(
                domain_mod,
                (
                    "from ports.order_repo import OrderRepoPort\n\n"
                    "def fetch_order(repo: OrderRepoPort, order_id: str) -> dict[str, str]:\n"
                    "    return repo.load(order_id)\n"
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

            # 2) Git repo with pre-existing DIP violation committed on baseline.
            repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(repo)
            legacy_dom = _write_text(
                repo / "src" / "domain" / "legacy_dip.py",
                (
                    "from adapters.sql_order_repo import SqlOrderRepo\n\n"
                    "def load_legacy(order_id: str) -> dict[str, str]:\n"
                    "    return SqlOrderRepo().load(order_id)\n\n"
                    "def clean_helper(x: int) -> int:\n"
                    "    return x + 1\n"
                ),
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline")

            # Edit only untouched clean helper -> pre-existing ADR06 suppressed!
            _write_text(
                legacy_dom,
                (
                    "from adapters.sql_order_repo import SqlOrderRepo\n\n"
                    "def load_legacy(order_id: str) -> dict[str, str]:\n"
                    "    return SqlOrderRepo().load(order_id)\n\n"
                    "def clean_helper(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            rc_un, rep_un, out_un, err_un = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_un, rep_un, context=out_un + err_un)
            assert rep_un is not None
            self.assertTrue(rep_un["diff_only"])

            # Touch violating import line -> ADR06 caught!
            _write_text(
                legacy_dom,
                (
                    "from adapters.sql_order_repo import SqlOrderRepo as Repo\n\n"
                    "def load_legacy(order_id: str) -> dict[str, str]:\n"
                    "    return Repo().load(order_id)\n\n"
                    "def clean_helper(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            rc_tr, rep_tr, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_tr, rep_tr, "ADR06", "W3-MonolithLifecycle")
            _git(repo, "checkout", "--", "src/domain/legacy_dip.py")

            # Untracked new violating domain file -> caught by tracked+untracked union!
            untracked = _write_text(
                repo / "src" / "domain" / "new_breach.py",
                "import persistence\n\ndef run() -> object:\n    return persistence\n",
            )
            rc_ut, rep_ut, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ut, rep_ut, "ADR06", "W3-MonolithLifecycle")
            untracked.unlink()

            # Invalid and leading-dash --base-ref -> exit 2 INVALID_BASE_REF.
            for bad_ref in ("no_such_ref_999", "--exec=bad", "  "):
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

            # --changed-files valid catches legacy ADR06; invalid fails closed exit 2.
            rc_cf, rep_cf, _, _ = _run_cli(
                [str(repo), "--changed-files", "src/domain/legacy_dip.py", "--json"]
            )
            self._assert_red(rc_cf, rep_cf, "ADR06", "W3-MonolithLifecycle")
            assert rep_cf is not None
            self.assertTrue(rep_cf["diff_only"])

            outside = _write_text(root / "outside.py", "x = 1\n")
            for bad_cf in ("", "missing.py", "src/domain", str(outside)):
                with self.subTest(bad_changed_files=bad_cf):
                    rc_bcf, rep_bcf, out_bcf, err_bcf = _run_cli(
                        [str(repo), "--changed-files", bad_cf, "--json"]
                    )
                    self._assert_fatal(
                        rc_bcf, rep_bcf, "INVALID_CHANGED_FILES", out_bcf, err_bcf
                    )

    def test_fail_closed_exit_2_cli_json_toml_syntax_utf8_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) JSON-aware CLI usage error.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal(rc_u, rep_u, "CLI_USAGE_ERROR", out_u, err_u)

            # 2) Missing root path and missing explicit --adr-dir / --radar / --policy.
            rc_mp, rep_mp, out_mp, err_mp = _run_cli(
                [str(root / "missing_dir"), "--json"]
            )
            self._assert_fatal(
                rc_mp, rep_mp, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_mp, err_mp
            )
            for flag in ("--adr-dir", "--radar", "--policy"):
                rc_mf, rep_mf, out_mf, err_mf = _run_cli(
                    [str(repo), flag, str(repo / "missing_target"), "--json"]
                )
                self._assert_fatal(
                    rc_mf,
                    rep_mf,
                    {"PATH_NOT_FOUND", "INVALID_PATH"},
                    out_mf,
                    err_mf,
                )

            # 3) Malformed & non-finite JSON (NaN, Infinity) -> INVALID_JSON.
            for bad_json in (
                "{broken",
                '{"default": [], "x": NaN}',
                '{"default": [], "x": Infinity}',
            ):
                _write_text(repo / "tech_radar.json", bad_json)
                rc_j, rep_j, out_j, err_j = _run_cli([str(repo), "--json"])
                self._assert_fatal(rc_j, rep_j, "INVALID_JSON", out_j, err_j)
            _write_json(repo / "tech_radar.json", _sample_radar())

            # 4) Broken pyproject.toml syntax -> exit 2 INVALID_TOML.
            _write_text(repo / "pyproject.toml", "[project\nname = 'broken\n")
            rc_tm, rep_tm, out_tm, err_tm = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_tm, rep_tm, "INVALID_TOML", out_tm, err_tm)
            _write_text(
                repo / "pyproject.toml",
                '[project]\nname = "app"\nversion = "0.1.0"\ndependencies = []\n',
            )

            # 5) Non-UTF-8 manifest, ADR, and Python SyntaxError/UTF-8 -> READ_ERROR / SYNTAX_ERROR.
            (repo / "adr_policy.json").write_bytes(b"\xff\xfe\x00")
            rc_rp, rep_rp, out_rp, err_rp = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_rp, rep_rp, "READ_ERROR", out_rp, err_rp)
            _write_json(repo / "adr_policy.json", _sample_policy())

            broken_py = _write_text(repo / "src" / "domain" / "broken.py", "def bad(:\n")
            rc_sy, rep_sy, out_sy, err_sy = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_sy, rep_sy, "SYNTAX_ERROR", out_sy, err_sy)
            broken_py.write_bytes(b"\x80\x81\x82")
            rc_pyu, rep_pyu, out_pyu, err_pyu = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_pyu, rep_pyu, "READ_ERROR", out_pyu, err_pyu)
            broken_py.unlink()

            # 6) Escaping symlink for radar manifest and --adr-dir -> SYMLINK_ESCAPE.
            ext_radar = _write_json(root / "ext_radar.json", _sample_radar())
            (repo / "tech_radar.json").unlink()
            os.symlink(ext_radar, repo / "tech_radar.json")
            rc_se1, rep_se1, out_se1, err_se1 = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_se1, rep_se1, "SYMLINK_ESCAPE", out_se1, err_se1)

            rc_se2, rep_se2, out_se2, err_se2 = _run_cli(
                [str(repo), "--radar", str(repo / "tech_radar.json"), "--json"]
            )
            self._assert_fatal(rc_se2, rep_se2, "SYMLINK_ESCAPE", out_se2, err_se2)
            (repo / "tech_radar.json").unlink()
            _write_json(repo / "tech_radar.json", _sample_radar())

            ext_adr_dir = root / "ext_adrs"
            ext_adr_dir.mkdir()
            os.symlink(ext_adr_dir, repo / "linked_adrs")
            rc_se3, rep_se3, out_se3, err_se3 = _run_cli(
                [str(repo), "--adr-dir", str(repo / "linked_adrs"), "--json"]
            )
            self._assert_fatal(rc_se3, rep_se3, "SYMLINK_ESCAPE", out_se3, err_se3)

    def test_r1_hardening_adr01_adr02_madr_metadata_and_adr04_pyproject_sections(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            adr_dir = repo / "docs" / "adr"

            # 1) ADR01 / ADR02: Valid MADR bold metadata & 2-column Markdown table metadata -> Green!
            _write_text(
                adr_dir / "0006-madr-bold-accepted.md",
                (
                    "# ADR-0006: MADR Bold Accepted\n\n"
                    "**Status:** Accepted\n\n"
                    "## Context\n\nNeed bold metadata support.\n\n"
                    "## Decision\n\nAdopt MADR bold metadata lines.\n\n"
                    "## Consequences\n\nConsistent documentation across tools.\n"
                ),
            )
            _write_text(
                adr_dir / "0007-madr-bold-superseded.md",
                (
                    "# ADR-0007: MADR Bold Superseded\n\n"
                    "- **Status:** Superseded by ADR-0008\n\n"
                    "## Context\n\nInitial bold transport decision.\n\n"
                    "## Decision\n\nUse polling worker.\n\n"
                    "## Consequences\n\nHigher idle latency.\n"
                ),
            )
            _write_text(
                adr_dir / "0008-madr-bold-supersedes.md",
                (
                    "# ADR-0008: MADR Bold Supersedes\n\n"
                    "**Status:** Accepted\n"
                    "**Supersedes:** ADR-0007\n\n"
                    "## Context\n\nNeed low-latency event delivery.\n\n"
                    "## Decision\n\nUse push stream consumer.\n\n"
                    "## Consequences\n\nLower latency with backpressure controls.\n"
                ),
            )
            _write_text(
                adr_dir / "0009-madr-table-accepted.md",
                (
                    "# ADR-0009: MADR Table Accepted\n\n"
                    "| Field | Value |\n"
                    "| --- | --- |\n"
                    "| Status | Accepted |\n\n"
                    "## Context\n\nTeams use Markdown tables for ADR headers.\n\n"
                    "## Decision\n\nSupport 2-column table metadata.\n\n"
                    "## Consequences\n\nZero false parse failures on table headers.\n"
                ),
            )
            _write_text(
                adr_dir / "0010-madr-table-superseded.md",
                (
                    "# ADR-0010: MADR Table Superseded\n\n"
                    "| Field | Value |\n"
                    "| --- | --- |\n"
                    "| **Status** | Superseded by ADR-0011 |\n\n"
                    "## Context\n\nLegacy serializer format.\n\n"
                    "## Decision\n\nUse XML payloads.\n\n"
                    "## Consequences\n\nVerbose wire size.\n"
                ),
            )
            _write_text(
                adr_dir / "0011-madr-table-supersedes.md",
                (
                    "# ADR-0011: MADR Table Supersedes\n\n"
                    "| Field | Value |\n"
                    "| --- | --- |\n"
                    "| **Status** | Accepted |\n"
                    "| **Supersedes** | ADR-0010 |\n\n"
                    "## Context\n\nNeed compact schema-validated payloads.\n\n"
                    "## Decision\n\nAdopt canonical JSON schema payloads.\n\n"
                    "## Consequences\n\nSmaller payloads and stricter validation.\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

            # Invalid bold and table status still fail ADR01!
            bad_madr = adr_dir / "0012-invalid-madr.md"
            for label, header in (
                ("invalid_bold_status", "**Status:** Draft\n"),
                (
                    "invalid_table_status",
                    "| Field | Value |\n| --- | --- |\n| Status | Draft |\n",
                ),
            ):
                with self.subTest(madr_invalid=label):
                    _write_text(
                        bad_madr,
                        (
                            "# ADR-0012: Invalid MADR Status\n\n"
                            f"{header}\n"
                            "## Context\n\nCtx.\n\n"
                            "## Decision\n\nDec.\n\n"
                            "## Consequences\n\nCons.\n"
                        ),
                    )
                    rc_bad, rep_bad, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_bad, rep_bad, "ADR01", "W1-Contract")
            bad_madr.unlink()

            # 2) ADR04: Retired package in pyproject.toml [build-system].requires
            # and PEP 735 [dependency-groups] (alongside {include-group = ...}) -> Red;
            # removing retired package while retaining include-group -> Green.
            _write_text(
                repo / "pyproject.toml",
                (
                    "[build-system]\n"
                    'requires = ["setuptools>=68", "legacy-orm==1.2.0"]\n'
                    'build-backend = "setuptools.build_meta"\n\n'
                    "[project]\n"
                    'name = "clean-arch-app"\n'
                    'version = "0.1.0"\n'
                    'dependencies = ["pydantic==2.8.0"]\n'
                ),
            )
            rc_bs, rep_bs, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_bs, rep_bs, "ADR04", "W2-Parity")

            _write_text(
                repo / "pyproject.toml",
                (
                    "[build-system]\n"
                    'requires = ["setuptools>=68"]\n'
                    'build-backend = "setuptools.build_meta"\n\n'
                    "[project]\n"
                    'name = "clean-arch-app"\n'
                    'version = "0.1.0"\n'
                    'dependencies = ["pydantic==2.8.0"]\n\n'
                    "[dependency-groups]\n"
                    'dev = ["httpx==0.27.0"]\n'
                    'ci = [{include-group = "dev"}, "old-rpc==0.9.0"]\n'
                ),
            )
            rc_dg, rep_dg, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_dg, rep_dg, "ADR04", "W2-Parity")

            _write_text(
                repo / "pyproject.toml",
                (
                    "[build-system]\n"
                    'requires = ["setuptools>=68"]\n'
                    'build-backend = "setuptools.build_meta"\n\n'
                    "[project]\n"
                    'name = "clean-arch-app"\n'
                    'version = "0.1.0"\n'
                    'dependencies = ["pydantic==2.8.0"]\n\n'
                    "[dependency-groups]\n"
                    'dev = ["httpx==0.27.0"]\n'
                    'ci = [{include-group = "dev"}, "duckdb==1.0.0"]\n'
                ),
            )
            rc_dg_ok, rep_dg_ok, out_dg_ok, err_dg_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_dg_ok, rep_dg_ok, context=out_dg_ok + err_dg_ok)

    def test_gate2_regressions_typechange_alias_adr02_adr03_adr05_adr06(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1) P0 typechanged Accepted ADR symlink escape under --diff-only -> exit 2 SYMLINK_ESCAPE.
            git_repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(git_repo)
            _git(git_repo, "add", ".")
            _git(git_repo, "commit", "-m", "baseline ADRs")

            outside_adr = _write_text(root / "outside_adr.md", ADR_0001_ACCEPTED)
            adr1 = git_repo / "docs" / "adr" / "0001-use-hexagonal-ports.md"
            adr1.unlink()
            os.symlink(outside_adr, adr1)
            rc_tc, rep_tc, out_tc, err_tc = _run_cli(
                [str(git_repo), "--diff-only", "--json"]
            )
            self._assert_fatal(rc_tc, rep_tc, "SYMLINK_ESCAPE", out_tc, err_tc)
            adr1.unlink()
            _git(git_repo, "checkout", "--", "docs/adr/0001-use-hexagonal-ports.md")

            # 2) ADR03: out-of-dir move (`git mv docs/adr/0001... archive/0001...`)
            # and Status Accepted -> Proposed downgrade (Decision unchanged) both trigger ADR03.
            (git_repo / "archive").mkdir()
            _git(
                git_repo,
                "mv",
                "docs/adr/0001-use-hexagonal-ports.md",
                "archive/0001-use-hexagonal-ports.md",
            )
            rc_mv, rep_mv, _, _ = _run_cli(
                [str(git_repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_mv, rep_mv, "ADR03", "W2-Parity")
            _git(
                git_repo,
                "mv",
                "archive/0001-use-hexagonal-ports.md",
                "docs/adr/0001-use-hexagonal-ports.md",
            )

            _write_text(
                adr1,
                ADR_0001_ACCEPTED.replace("Status: Accepted", "Status: Proposed"),
            )
            rc_pr, rep_pr, _, _ = _run_cli(
                [str(git_repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_pr, rep_pr, "ADR03", "W2-Parity")
            _git(git_repo, "checkout", "--", "docs/adr/0001-use-hexagonal-ports.md")

            # 3) Symlinked-root-alias escape: alias_repo -> real_repo, real_repo/evil_dir -> outside_dir.
            real_repo = _populate_clean_repo(root / "real_repo")
            alias_repo = root / "alias_repo"
            os.symlink(real_repo, alias_repo)
            outside_dir = root / "outside_dir"
            _write_json(outside_dir / "tech_radar.json", _sample_radar())
            os.symlink(outside_dir, real_repo / "evil_dir")

            rc_al_ok, rep_al_ok, out_al_ok, err_al_ok = _run_cli(
                [
                    str(alias_repo),
                    "--radar",
                    str(alias_repo / "tech_radar.json"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_al_ok, rep_al_ok, context=out_al_ok + err_al_ok)

            rc_al_esc, rep_al_esc, out_al_esc, err_al_esc = _run_cli(
                [
                    str(alias_repo),
                    "--radar",
                    str(alias_repo / "evil_dir" / "tech_radar.json"),
                    "--json",
                ]
            )
            self._assert_fatal(
                rc_al_esc, rep_al_esc, "SYMLINK_ESCAPE", out_al_esc, err_al_esc
            )

            # 4) ADR05: multi-token CLI fitness commands & Windows backslash paths.
            repo = _populate_clean_repo(root / "fitness_repo")
            _write_text(
                repo / "scripts" / "check_dip.py",
                "def check() -> int:\n    return 0\n",
            )
            _write_text(
                repo / "scripts" / "real.py",
                "def check() -> int:\n    return 0\n",
            )
            f_adr = repo / "docs" / "adr" / "0001-use-hexagonal-ports.md"
            for label, body in (
                (
                    "multi_token_dot_arg",
                    (
                        "# ADR-0001: Use Hexagonal Ports\n\n"
                        "Status: Accepted\n\n"
                        "## Context\n\nNeed isolation.\n\n"
                        "## Decision\n\nUse ports.\n\n"
                        "## Consequences\n\nDecoupled adapters.\n\n"
                        "## Fitness Function\n\n"
                        "Run `python3 -B scripts/check_dip.py . --strict`\n"
                    ),
                ),
                (
                    "multi_token_src_arg",
                    ADR_0001_ACCEPTED.replace(
                        "fitness_check: tests/test_architecture_fit.py",
                        "fitness_check: python3 -B scripts/check_dip.py src/ --strict",
                    ),
                ),
                (
                    "windows_backslash_real_script",
                    ADR_0001_ACCEPTED.replace(
                        "fitness_check: tests/test_architecture_fit.py",
                        r"fitness_check: python3 scripts\real.py",
                    ),
                ),
            ):
                with self.subTest(adr05_green=label):
                    _write_text(f_adr, body)
                    rc_g, rep_g, out_g, err_g = _run_cli(
                        [str(repo), "--strict", "--json"]
                    )
                    self._assert_green(rc_g, rep_g, context=out_g + err_g)

            for label, bad_claim in (
                ("single_token_dot", "fitness_check: ."),
                ("windows_traversal_escape", r"fitness_check: ..\..\..\..\etc\passwd"),
                ("windows_missing_script", r"fitness_check: scripts\missing_check.py"),
            ):
                with self.subTest(adr05_red=label):
                    _write_text(
                        f_adr,
                        ADR_0001_ACCEPTED.replace(
                            "fitness_check: tests/test_architecture_fit.py",
                            bad_claim,
                        ),
                    )
                    rc_r, rep_r, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_r, rep_r, "ADR05", "W5-AgentHarness")

            # 5) ADR02: 4-digit year guard (`in 2026`) -> Green; 2-cycle & 3-cycle -> Red!
            year_repo = root / "year_repo"
            _write_text(
                year_repo / "docs" / "adr" / "0001-old-choice.md",
                (
                    "# ADR-0001: Old Choice\n\n"
                    "Status: Superseded by ADR-0002 in 2026\n\n"
                    "## Context\n\nInitial design.\n\n"
                    "## Decision\n\nUse v1.\n\n"
                    "## Consequences\n\nReplaced later.\n"
                ),
            )
            _write_text(
                year_repo / "docs" / "adr" / "0002-new-choice.md",
                (
                    "# ADR-0002: New Choice\n\n"
                    "Status: Accepted\n"
                    "Supersedes: ADR-0001\n\n"
                    "## Context\n\nScale requirements.\n\n"
                    "## Decision\n\nUse v2.\n\n"
                    "## Consequences\n\nImproved throughput.\n"
                ),
            )
            rc_yr, rep_yr, out_yr, err_yr = _run_cli(
                [str(year_repo), "--strict", "--json"]
            )
            self._assert_green(rc_yr, rep_yr, context=out_yr + err_yr)

            # 2-cycle (0001 <-> 0002).
            cyc2 = root / "cycle2_repo"
            _write_text(
                cyc2 / "docs" / "adr" / "0001-first.md",
                (
                    "# ADR-0001: First\n\n"
                    "Status: Superseded by ADR-0002\n"
                    "Supersedes: ADR-0002\n\n"
                    "## Context\n\nCtx.\n\n## Decision\n\nDec.\n\n## Consequences\n\nCons.\n"
                ),
            )
            _write_text(
                cyc2 / "docs" / "adr" / "0002-second.md",
                (
                    "# ADR-0002: Second\n\n"
                    "Status: Superseded by ADR-0001\n"
                    "Supersedes: ADR-0001\n\n"
                    "## Context\n\nCtx.\n\n## Decision\n\nDec.\n\n## Consequences\n\nCons.\n"
                ),
            )
            rc_c2, rep_c2, _, _ = _run_cli([str(cyc2), "--json"])
            self._assert_red(rc_c2, rep_c2, "ADR02", "W2-Parity")

            # 3-cycle (0001 -> 0002 -> 0003 -> 0001).
            cyc3 = root / "cycle3_repo"
            for num, sup_by, sup_of in (
                ("0001", "ADR-0002", "ADR-0003"),
                ("0002", "ADR-0003", "ADR-0001"),
                ("0003", "ADR-0001", "ADR-0002"),
            ):
                _write_text(
                    cyc3 / "docs" / "adr" / f"{num}-node.md",
                    (
                        f"# ADR-{num}: Node\n\n"
                        f"Status: Superseded by {sup_by}\n"
                        f"Supersedes: {sup_of}\n\n"
                        "## Context\n\nCtx.\n\n## Decision\n\nDec.\n\n## Consequences\n\nCons.\n"
                    ),
                )
            rc_c3, rep_c3, _, _ = _run_cli([str(cyc3), "--json"])
            self._assert_red(rc_c3, rep_c3, "ADR02", "W2-Parity")

            # 6) ADR06: DIP symbol-name guard (`from domain.constants import db` -> Green),
            # concrete adapter port leaks (`from adapters.network import ports`, `from adapters.ports import PgPortImpl` -> Red),
            # and single-file CLI invocation (`<repo>/domain/svc1.py` -> Red).
            dip_repo = _populate_clean_repo(root / "dip_repo")
            _write_text(
                dip_repo / "src" / "domain" / "constants.py",
                "db = 'logical_alias'\n",
            )
            dom_svc = dip_repo / "src" / "domain" / "order_service.py"
            _write_text(
                dom_svc,
                (
                    "from domain.constants import db\n\n"
                    "def label() -> str:\n"
                    "    return db\n"
                ),
            )
            rc_dg_ok, rep_dg_ok, out_dg_ok, err_dg_ok = _run_cli(
                [str(dip_repo), "--strict", "--json"]
            )
            self._assert_green(rc_dg_ok, rep_dg_ok, context=out_dg_ok + err_dg_ok)

            for label, bad_imp in (
                (
                    "adapters_network_ports_symbol",
                    "from adapters.network import ports\n\ndef x() -> object:\n    return ports\n",
                ),
                (
                    "adapters_ports_concrete_impl",
                    "from adapters.ports import PgPortImpl\n\ndef x() -> object:\n    return PgPortImpl\n",
                ),
            ):
                with self.subTest(adr06_symbol=label):
                    _write_text(dom_svc, bad_imp)
                    rc_di, rep_di, _, _ = _run_cli([str(dip_repo), "--json"])
                    self._assert_red(rc_di, rep_di, "ADR06", "W3-MonolithLifecycle")

            # Single-file CLI target `<repo>/domain/svc1.py` catches concrete adapter import.
            single_file = _write_text(
                dip_repo / "domain" / "svc1.py",
                (
                    "from adapters.sql_order_repo import SqlOrderRepo\n\n"
                    "def load(oid: str) -> dict[str, str]:\n"
                    "    return SqlOrderRepo().load(oid)\n"
                ),
            )
            rc_sf, rep_sf, _, _ = _run_cli([str(single_file), "--json"])
            self._assert_red(rc_sf, rep_sf, "ADR06", "W3-MonolithLifecycle")

            # 7) P1-R1: ADR06 single-segment allowed_ports precedence (default + explicit policy).
            ports_repo = root / "ports_prec_repo"
            use_ports = _write_text(
                ports_repo / "domain" / "use_ports.py",
                (
                    "from ports.db import DbPort\n"
                    "from domain.ports.db import DomainDbPort\n"
                    "from protocols.persistence import PersistenceProtocol\n"
                    "from interfaces.infra import InfraPort\n"
                    "from ..ports.db import RelDbPort\n\n"
                    "def wire_types() -> tuple[object, ...]:\n"
                    "    return (DbPort, DomainDbPort, PersistenceProtocol, InfraPort, RelDbPort)\n"
                ),
            )
            # Green under default policy (no adr_policy.json).
            rc_pd, rep_pd, out_pd, err_pd = _run_cli(
                [str(ports_repo), "--strict", "--json"]
            )
            self._assert_green(rc_pd, rep_pd, context=out_pd + err_pd)

            # Green under explicit single-segment allowed_ports policy.
            _write_json(
                ports_repo / "adr_policy.json",
                {
                    "dip_rules": [
                        {
                            "high_level_paths": ["domain"],
                            "forbidden_concrete_imports": [
                                "adapters",
                                "infra",
                                "infrastructure",
                                "persistence",
                                "db",
                            ],
                            "allowed_ports": ["ports", "protocols", "interfaces"],
                        }
                    ]
                },
            )
            rc_pe, rep_pe, out_pe, err_pe = _run_cli(
                [str(ports_repo), "--strict", "--json"]
            )
            self._assert_green(rc_pe, rep_pe, context=out_pe + err_pe)

            # Red preserved for concrete adapter imports under explicit & default policies.
            for label, bad_imp in (
                (
                    "explicit_adapters_ports",
                    "from adapters.ports import PgPortImpl\n\ndef x() -> object:\n    return PgPortImpl\n",
                ),
                (
                    "explicit_adapters_network_ports",
                    "from adapters.network import ports\n\ndef x() -> object:\n    return ports\n",
                ),
            ):
                with self.subTest(p1_r1_red=label):
                    _write_text(use_ports, bad_imp)
                    rc_pr1, rep_pr1, _, _ = _run_cli(
                        [str(ports_repo), "--strict", "--json"]
                    )
                    self._assert_red(rc_pr1, rep_pr1, "ADR06", "W3-MonolithLifecycle")


if __name__ == "__main__":
    unittest.main()
