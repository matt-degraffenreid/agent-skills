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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_data_product.py."""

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
    / "data-contracts-and-agent-ready-data"
    / "scripts"
    / "check_data_product.py"
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_data_product.py via python3 -B subprocess."""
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
    """Executes git inside an isolated temporary repository."""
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


def _sample_contract(
    *,
    version: str = "1.0.0",
    owner: Any = None,
    fitness_script: str | None = "checks/check_orders.py",
) -> dict[str, Any]:
    """Returns a clean, agent-ready canonical data contract."""
    if owner is None:
        owner = {"team": "commerce-data", "contact": "data-team@example.com"}
    fitness_entry: dict[str, Any] = {"id": "orders-freshness"}
    if fitness_script is not None:
        fitness_entry["script"] = fitness_script
    else:
        fitness_entry["command"] = "python3 -B checks/run_fitness.py"
    return {
        "id": "dp-orders-v1",
        "name": "orders_gold_table",
        "version": version,
        "status": "active",
        "owner": owner,
        "output_ports": [
            {
                "name": "orders_parquet",
                "type": "table",
                "location": "warehouse.commerce.orders_gold",
            }
        ],
        "sla": {
            "freshness_max_minutes": 15,
            "completeness_min_pct": 99.5,
            "availability_min_pct": 99.9,
        },
        "schema": {
            "fields": [
                {
                    "name": "id",
                    "type": "uuid",
                    "required": True,
                    "description": "Globally unique order identifier generated at checkout.",
                    "sensitivity": "internal",
                    "pii": False,
                },
                {
                    "name": "order_status",
                    "type": "string",
                    "required": True,
                    "enum": ["pending", "paid", "shipped"],
                    "description": "Lifecycle state of the customer purchase order.",
                    "sensitivity": "internal",
                    "pii": False,
                },
                {
                    "name": "total_amount",
                    "type": "integer",
                    "required": True,
                    "unit": "USD_cents",
                    "description": "Total order charge in integer currency cents.",
                    "sensitivity": "confidential",
                    "pii": False,
                },
                {
                    "name": "customer_note",
                    "type": "string",
                    "required": False,
                    "description": "Optional free-form delivery note supplied by customer.",
                    "sensitivity": "confidential",
                    "pii": True,
                },
            ]
        },
        "fitness_checks": [fitness_entry],
        "pipelines": [
            {
                "name": "daily-orders-etl",
                "entrypoint": "pipelines/orders_etl.py",
                "command": "python3 -B pipelines/orders_etl.py",
            }
        ],
    }


def _make_notebook(cells: list[dict[str, Any]]) -> dict[str, Any]:
    """Constructs a minimal valid nbformat v4 notebook object."""
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {},
        "cells": cells,
    }


class _DataProductAssertionMixin(unittest.TestCase):
    """Shared contract assertions for check_data_product.py JSON reports."""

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
        self.assertEqual(report["tool"], "check_data_product")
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
        self.assertEqual(report["tool"], "check_data_product")
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["warning_count"], 0)


class TestDataProductRulesRedToGreen(_DataProductAssertionMixin):
    """Red->Green mutation proofs and exemptions for DAT01 through DAT06."""

    def test_dat01_incomplete_manifest_and_owner_variants_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(repo / "checks" / "check_orders.py", "print('ok')\n")

            # Red: missing owner contact, bad semver, empty output_ports, unrecognized type & missing description.
            bad = _sample_contract(version="v1-beta", owner={"team": "commerce"})
            bad["output_ports"] = []
            bad["schema"]["fields"][0]["type"] = "magic_blob_type"
            bad["schema"]["fields"][1]["description"] = ""
            cfg = _write_json(repo / "data_contract.json", bad)

            rc, rep, _, _ = _run_cli(["--repo", str(repo), "--contract", str(cfg), "--json"])
            hits = self._assert_red(rc, rep, "DAT01", "W1-Contract")
            self.assertGreaterEqual(len(hits), 4)

            # Green 1: object owner {team, contact}.
            _write_json(repo / "data_contract.json", _sample_contract())
            rc_ok1, rep_ok1, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_ok1, rep_ok1)

            # Green 2: non-empty string owner accepted cleanly.
            _write_json(
                repo / "data_contract.json",
                _sample_contract(owner="commerce-data@example.com"),
            )
            rc_ok2, rep_ok2, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_ok2, rep_ok2)

    def test_dat02_sla_bounds_and_sensitivity_pii_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(repo / "checks" / "check_orders.py", "print('ok')\n")

            # Red: non-positive freshness, >100 completeness, invalid sensitivity, non-bool pii.
            bad = _sample_contract()
            bad["sla"] = {"freshness_max_minutes": 0, "completeness_min_pct": 105}
            bad["schema"]["fields"][0]["sensitivity"] = "top_secret"
            bad["schema"]["fields"][1]["pii"] = "no"
            cfg = _write_json(repo / "data_contract.json", bad)

            rc, rep, _, _ = _run_cli(["--repo", str(repo), "--contract", str(cfg), "--json"])
            hits = self._assert_red(rc, rep, "DAT02", "W1-Contract")
            self.assertGreaterEqual(len(hits), 4)

            # Red 2: bool passed for numeric SLA and completeness_min_pct == 0 must fail.
            for bad_sla in (
                {"freshness_max_minutes": True, "completeness_min_pct": False},
                {"freshness_max_minutes": 15, "completeness_min_pct": 0},
            ):
                bad_case = _sample_contract()
                bad_case["sla"] = bad_sla
                _write_json(repo / "data_contract.json", bad_case)
                rc_b, rep_b, _, _ = _run_cli(
                    ["--repo", str(repo), "--contract", str(cfg), "--json"]
                )
                self._assert_red(rc_b, rep_b, "DAT02", "W1-Contract")

            # Green: valid SLA bounds (including completeness_min_pct == 100 and extra keys) + sensitivity/pii.
            good_c = _sample_contract()
            good_c["sla"]["completeness_min_pct"] = 100
            _write_json(repo / "data_contract.json", good_c)
            rc_ok, rep_ok, _, _ = _run_cli(["--repo", str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_dat03_breaking_evolution_both_required_directions_modes_and_semver(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(repo / "checks" / "check_orders.py", "print('ok')\n")
            # Put a bad production notebook & broken auto-discovered contract in repo
            # to prove Mode 1 (--baseline + --candidate) stays completely isolated!
            _write_json(
                repo / "prod" / "bad_notebook.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 5, "source": "x = 1"}]
                ),
            )
            _write_json(repo / "data_contract.json", {"version": "broken"})

            base = _sample_contract(version="1.2.0")
            base_path = _write_json(repo / "contracts" / "v1.json", base)

            # Red 1 (Mode 1): removed field, narrowed enum, required true->false,
            # required false->true, new required without default, changed unit — all on 1.3.0!
            cand_bad = copy.deepcopy(base)
            cand_bad["version"] = "1.3.0"
            # Remove id (index 0)
            cand_bad["schema"]["fields"] = [
                # Narrowed enum ("shipped" removed) AND required true -> false!
                {
                    "name": "order_status",
                    "type": "string",
                    "required": False,
                    "enum": ["pending", "paid"],
                    "description": "Lifecycle state of the customer purchase order.",
                    "sensitivity": "internal",
                    "pii": False,
                },
                # Changed unit USD_cents -> EUR_cents
                {
                    "name": "total_amount",
                    "type": "integer",
                    "required": True,
                    "unit": "EUR_cents",
                    "description": "Total order charge in integer currency cents.",
                    "sensitivity": "confidential",
                    "pii": False,
                },
                # Tightened required false -> true + incompatible type string -> integer
                # + newly added enum constraint on previously unconstrained field
                {
                    "name": "customer_note",
                    "type": "integer",
                    "required": True,
                    "enum": [1, 2],
                    "description": "Optional free-form delivery note supplied by customer.",
                    "sensitivity": "confidential",
                    "pii": True,
                },
                # Brand-new required field with NO default
                {
                    "name": "warehouse_code",
                    "type": "string",
                    "required": True,
                    "description": "Fulfillment warehouse identifier for shipment routing.",
                    "sensitivity": "internal",
                    "pii": False,
                },
            ]
            cand_bad_path = _write_json(repo / "contracts" / "v1_3_bad.json", cand_bad)

            rc1, rep1, _, _ = _run_cli(
                [
                    "--repo",
                    str(repo),
                    "--baseline",
                    str(base_path),
                    "--candidate",
                    str(cand_bad_path),
                    "--json",
                ]
            )
            hits1 = self._assert_red(rc1, rep1, "DAT03", "W1-Contract")
            assert rep1 is not None
            # Mode 1 MUST NOT scan repo notebooks or repo/data_contract.json!
            codes1 = {f["code"] for f in rep1["findings"]}
            self.assertEqual(codes1, {"DAT03"})
            self.assertGreaterEqual(len(hits1), 6)

            # Explicitly verify isolated single-change checks for required: true->false and false->true.
            for label, field_name, new_req in (
                ("true_to_false", "order_status", False),
                ("false_to_true", "customer_note", True),
            ):
                mut = copy.deepcopy(base)
                mut["version"] = "1.2.1"
                for fld in mut["schema"]["fields"]:
                    if fld["name"] == field_name:
                        fld["required"] = new_req
                mut_p = _write_json(repo / "contracts" / f"{label}.json", mut)
                rc_m, rep_m, _, _ = _run_cli(
                    [
                        "--baseline",
                        str(base_path),
                        "--candidate",
                        str(mut_p),
                        "--json",
                    ]
                )
                self._assert_red(rc_m, rep_m, "DAT03", "W1-Contract")

            # Green 1 (Mode 1): additive evolution on minor bump (1.3.0):
            # widening integer -> number, adding enum value, adding optional field,
            # and adding new required field WITH default.
            cand_good = copy.deepcopy(base)
            cand_good["version"] = "1.3.0"
            cand_good["schema"]["fields"][1]["enum"].append("refunded")
            cand_good["schema"]["fields"][2]["type"] = "number"
            cand_good["schema"]["fields"].append(
                {
                    "name": "channel_name",
                    "type": "string",
                    "required": False,
                    "description": "Sales channel through which order was placed.",
                    "sensitivity": "internal",
                    "pii": False,
                }
            )
            cand_good["schema"]["fields"].append(
                {
                    "name": "currency_code",
                    "type": "string",
                    "required": True,
                    "default": "USD",
                    "description": "ISO currency code associated with the order total.",
                    "sensitivity": "internal",
                    "pii": False,
                }
            )
            cand_good_path = _write_json(repo / "contracts" / "v1_3_good.json", cand_good)
            rc_g1, rep_g1, _, _ = _run_cli(
                [
                    "--repo",
                    str(repo),
                    "--baseline",
                    str(base_path),
                    "--candidate",
                    str(cand_good_path),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_g1, rep_g1)

            # Green 2 (Mode 1): breaking changes allowed with major SemVer bump (2.0.0)!
            cand_major = copy.deepcopy(cand_bad)
            cand_major["version"] = "2.0.0"
            cand_major_path = _write_json(repo / "contracts" / "v2_0.json", cand_major)
            rc_g2, rep_g2, _, _ = _run_cli(
                [
                    "--repo",
                    str(repo),
                    "--baseline",
                    str(base_path),
                    "--candidate",
                    str(cand_major_path),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_g2, rep_g2)

            # Invalid SemVer in Mode 1 -> exit 2 (INVALID_SEMVER).
            bad_ver = copy.deepcopy(base)
            bad_ver["version"] = "not-semver"
            bad_ver_path = _write_json(repo / "contracts" / "bad_ver.json", bad_ver)
            rc_iv1, rep_iv1, _, _ = _run_cli(
                [
                    "--baseline",
                    str(base_path),
                    "--candidate",
                    str(bad_ver_path),
                    "--json",
                ]
            )
            self.assertEqual(rc_iv1, 2)
            assert rep_iv1 is not None
            self.assertEqual(rep_iv1["error"], "INVALID_SEMVER")

            # Invalid SemVer on --contract in Mode 2 (--contract + --baseline) -> DAT01 (exit 1),
            # AND conservatively treats major bump as False so breaking diff ALSO triggers DAT03!
            clean_repo = Path(tmp) / "mode2_repo"
            _write_text(clean_repo / "checks" / "check_orders.py", "print('ok')\n")
            mode2_contract = copy.deepcopy(cand_bad)
            mode2_contract["version"] = "bad-ver"
            m2_path = _write_json(clean_repo / "data_contract.json", mode2_contract)
            rc_m2, rep_m2, _, _ = _run_cli(
                [
                    "--repo",
                    str(clean_repo),
                    "--contract",
                    str(m2_path),
                    "--baseline",
                    str(base_path),
                    "--json",
                ]
            )
            self.assertEqual(rc_m2, 1)
            assert rep_m2 is not None
            m2_codes = {f["code"] for f in rep_m2["findings"]}
            self.assertIn("DAT01", m2_codes)
            self.assertIn("DAT03", m2_codes)

            # Invalid SemVer on --baseline in Mode 2 -> exit 2 (INVALID_SEMVER).
            rc_m2b, rep_m2b, _, _ = _run_cli(
                [
                    "--repo",
                    str(clean_repo),
                    "--contract",
                    str(base_path),
                    "--baseline",
                    str(bad_ver_path),
                    "--json",
                ]
            )
            self.assertEqual(rc_m2b, 2)
            assert rep_m2b is not None
            self.assertEqual(rep_m2b["error"], "INVALID_SEMVER")

    def test_dat04_production_notebooks_pipelines_secrets_and_execution_counts(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(repo / "checks" / "check_orders.py", "print('ok')\n")

            # Dynamically assemble synthetic tokens so zero literal secret prefixes appear in test source!
            syn_aws = "".join(["A", "K", "I", "A", "1234567890ABCDEF"])
            syn_gh = "".join(["g", "h", "p", "_", "A" * 36])
            syn_pem = "".join(["-----BE", "GIN RSA PRI", "VATE KEY-----"])

            # Red 1: production path .ipynb + pipeline referencing .ipynb, papermill,
            # jupyter nbconvert --execute, and jupyter execute.
            _write_json(
                repo / "prod" / "revenue_job.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            bad_contract = _sample_contract()
            bad_contract["pipelines"] = [
                {
                    "name": "nb-entry",
                    "entrypoint": "jobs/train.ipynb",
                    "command": "python3 run.py",
                },
                {
                    "name": "nb-papermill",
                    "entrypoint": "pipelines/run.py",
                    "command": "papermill notebooks/in.ipynb out.ipynb",
                },
                {
                    "name": "nb-nbconvert",
                    "entrypoint": "pipelines/run2.py",
                    "command": "jupyter nbconvert --to html --execute notebooks/in.ipynb",
                },
                {
                    "name": "nb-execute",
                    "entrypoint": "pipelines/run3.py",
                    "command": "jupyter execute notebooks/in.ipynb",
                },
            ]
            cfg = _write_json(repo / "data_contract.json", bad_contract)

            # Red 2: exploratory notebooks with (a) secrets in nbformat v4 str AND list[str] source,
            # (b) non-monotonic counts [1, 5, 3] and [2, 2], (c) leading/interleaved null [null, 1] & [1, null, 2].
            _write_json(
                repo / "notebooks" / "secret_str.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": f'AWS_KEY = "{syn_aws}"\n',
                        }
                    ]
                ),
            )
            _write_json(
                repo / "notebooks" / "secret_list.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": [
                                f'GH_TOKEN = "{syn_gh}"\n',
                                f'KEY_HEADER = "{syn_pem}"\n',
                            ],
                        }
                    ]
                ),
            )
            _write_json(
                repo / "notebooks" / "out_of_order.ipynb",
                _make_notebook(
                    [
                        {"cell_type": "code", "execution_count": 1, "source": "a = 1"},
                        {"cell_type": "code", "execution_count": 5, "source": "b = 2"},
                        {"cell_type": "code", "execution_count": 3, "source": "c = 3"},
                    ]
                ),
            )
            _write_json(
                repo / "notebooks" / "duplicate_count.ipynb",
                _make_notebook(
                    [
                        {"cell_type": "code", "execution_count": 2, "source": "a = 1"},
                        {"cell_type": "code", "execution_count": 2, "source": "b = 2"},
                    ]
                ),
            )
            _write_json(
                repo / "notebooks" / "leading_null.ipynb",
                _make_notebook(
                    [
                        {"cell_type": "code", "execution_count": None, "source": "a = 1"},
                        {"cell_type": "code", "execution_count": 1, "source": "b = 2"},
                    ]
                ),
            )
            _write_json(
                repo / "notebooks" / "interleaved_null.ipynb",
                _make_notebook(
                    [
                        {"cell_type": "code", "execution_count": 1, "source": "a = 1"},
                        {"cell_type": "code", "execution_count": None, "source": "b = 2"},
                        {"cell_type": "code", "execution_count": 2, "source": "c = 3"},
                    ]
                ),
            )

            rc, rep, _, _ = _run_cli(["--repo", str(repo), "--contract", str(cfg), "--json"])
            hits = self._assert_red(rc, rep, "DAT04", "W3-MonolithLifecycle")
            joined = " ".join(f["path"] + " " + f["message"] for f in hits)
            for expected_marker in (
                "revenue_job.ipynb",
                "secret_str.ipynb",
                "secret_list.ipynb",
                "out_of_order.ipynb",
                "duplicate_count.ipynb",
                "leading_null.ipynb",
                "interleaved_null.ipynb",
            ):
                self.assertIn(expected_marker, joined)
            # Also verify all 4 bad pipelines were flagged.
            self.assertGreaterEqual(len(hits), 11)

            # Green: clean exploratory notebooks under notebooks/ and research/
            # (strictly increasing counts AND all-null unexecuted notebook) + modular Python pipeline.
            clean_repo = Path(tmp) / "clean_nb_repo"
            _write_text(clean_repo / "checks" / "check_orders.py", "print('ok')\n")
            _write_json(clean_repo / "data_contract.json", _sample_contract())
            _write_json(
                clean_repo / "notebooks" / "eda_ordered.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "markdown",
                            "source": ["# Exploratory Analysis\n"],
                        },
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": ["import math\n", "val = math.sqrt(9)\n"],
                        },
                        {
                            "cell_type": "code",
                            "execution_count": 2,
                            "source": "assert val == 3.0\n",
                        },
                    ]
                ),
            )
            _write_json(
                clean_repo / "research" / "unexecuted.ipynb",
                _make_notebook(
                    [
                        {"cell_type": "code", "execution_count": None, "source": "x = 1"},
                        {"cell_type": "code", "execution_count": None, "source": "y = x + 1"},
                    ]
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                ["--repo", str(clean_repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_dat05_opaque_type_reaches_warning_vs_strict_without_dat01_and_exemptions(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(repo / "checks" / "check_orders.py", "print('ok')\n")

            # Critical invariant: ALL 6 opaque types ("any"/"object"/"variant"/"json"/"blob"/"unknown")
            # pass DAT01 so DAT05(a) emits non-strict WARNING (exit 0) and promotes to ERROR (exit 1) under --strict!
            opaque_only = _sample_contract()
            for otype in ("any", "object", "variant", "json", "blob", "unknown"):
                opaque_only["schema"]["fields"].append(
                    {
                        "name": f"raw_{otype}_payload",
                        "type": otype,
                        "required": False,
                        "description": f"Arbitrary upstream {otype} payload attached by partner.",
                        "sensitivity": "internal",
                        "pii": False,
                    }
                )
            cfg = _write_json(repo / "data_contract.json", opaque_only)

            rc_w, rep_w, _, _ = _run_cli(["--repo", str(repo), "--contract", str(cfg), "--json"])
            self.assertEqual(rc_w, 0)
            assert rep_w is not None
            self.assertTrue(rep_w["passed"])
            self.assertEqual(rep_w["error_count"], 0)
            self.assertEqual(rep_w["warning_count"], 6)
            self.assertTrue(
                all(
                    f["code"] == "DAT05"
                    and f["severity"] == "WARNING"
                    and f["wall"] == "W5-AgentHarness"
                    for f in rep_w["findings"]
                )
            )

            rc_s, rep_s, _, _ = _run_cli(
                ["--repo", str(repo), "--contract", str(cfg), "--strict", "--json"]
            )
            self._assert_red(rc_s, rep_s, "DAT05", "W5-AgentHarness")

            # Also test DAT05 (b) terse description, (c) cryptic field name, (d) missing unit.
            ambiguous = _sample_contract()
            ambiguous["schema"]["fields"].extend(
                [
                    {
                        "name": "col1",
                        "type": "string",
                        "required": False,
                        "description": "Short label note.",
                        "sensitivity": "internal",
                        "pii": False,
                    },
                    {
                        "name": "api_latency",
                        "type": "number",
                        "required": True,
                        "description": "Observed end-to-end backend response latency.",
                        "sensitivity": "internal",
                        "pii": False,
                    },
                    {
                        "name": "region_tag",
                        "type": "string",
                        "required": False,
                        "description": "Region.",
                        "sensitivity": "internal",
                        "pii": False,
                    },
                ]
            )
            _write_json(repo / "data_contract.json", ambiguous)
            rc_a, rep_a, _, _ = _run_cli(
                ["--repo", str(repo), "--contract", str(cfg), "--strict", "--json"]
            )
            hits_a = self._assert_red(rc_a, rep_a, "DAT05", "W5-AgentHarness")
            self.assertGreaterEqual(len(hits_a), 3)

            # Green: structured object WITH properties, "id" exempt, 2-char name WITH rich description,
            # explicit units & rich descriptions.
            clean = _sample_contract()
            clean["schema"]["fields"].extend(
                [
                    {
                        "name": "shipping_address",
                        "type": "object",
                        "required": False,
                        "description": "Structured destination postal address for fulfillment.",
                        "sensitivity": "confidential",
                        "pii": True,
                        "properties": {
                            "country_code": {"type": "string"},
                            "postal_code": {"type": "string"},
                        },
                    },
                    {
                        "name": "ab",
                        "type": "string",
                        "required": False,
                        "description": "Two-letter partner region abbreviation code for analytics.",
                        "sensitivity": "internal",
                        "pii": False,
                    },
                ]
            )
            _write_json(repo / "data_contract.json", clean)
            rc_ok, rep_ok, _, _ = _run_cli(
                ["--repo", str(repo), "--contract", str(cfg), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_dat06_fitness_checks_resolution_and_escape_guard_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as outer_tmp:
            outer = Path(outer_tmp)
            ext_script = _write_text(outer / "outside_check.py", "print('outside')\n")
            repo = outer / "repo"
            _write_text(repo / "checks" / "check_orders.py", "print('ok')\n")
            os.symlink(ext_script, repo / "checks" / "symlink_escape.py")

            # Red 1: empty fitness_checks.
            c1 = _sample_contract()
            c1["fitness_checks"] = []
            cfg1 = _write_json(repo / "c1.json", c1)
            rc1, rep1, _, _ = _run_cli(["--repo", str(repo), "--contract", str(cfg1), "--json"])
            self._assert_red(rc1, rep1, "DAT06", "W5-AgentHarness")

            # Red 2: entry missing both command and script; missing script; escaping '..' script
            # EVEN WHEN command is also set; external symlink script EVEN WHEN command is also set.
            c2 = _sample_contract()
            c2["fitness_checks"] = [
                {"id": "empty-entry"},
                {"id": "missing-script", "script": "checks/missing.py"},
                {
                    "id": "dotdot-escape",
                    "script": "../outside_check.py",
                    "command": "echo decoy",
                },
                {
                    "id": "symlink-escape",
                    "script": "checks/symlink_escape.py",
                    "command": "echo decoy",
                },
            ]
            cfg2 = _write_json(repo / "c2.json", c2)
            rc2, rep2, _, _ = _run_cli(["--repo", str(repo), "--contract", str(cfg2), "--json"])
            hits2 = self._assert_red(rc2, rep2, "DAT06", "W5-AgentHarness")
            self.assertEqual(len(hits2), 4)

            # Green: --contract WITHOUT explicit --repo resolves relative script against --contract's parent dir!
            nested_dir = repo / "products" / "orders"
            _write_text(nested_dir / "scripts" / "verify.py", "print('verified')\n")
            c_rel = _sample_contract(fitness_script="scripts/verify.py")
            cfg_rel = _write_json(nested_dir / "data_contract.json", c_rel)
            rc_rel, rep_rel, _, _ = _run_cli(
                ["--contract", str(cfg_rel), "--strict", "--json"]
            )
            self._assert_green(rc_rel, rep_rel)

            # Green: command-only fitness check without script passes.
            c_cmd = _sample_contract(fitness_script=None)
            cfg_cmd = _write_json(repo / "c_cmd.json", c_cmd)
            rc_cmd, rep_cmd, _, _ = _run_cli(
                ["--repo", str(repo), "--contract", str(cfg_cmd), "--strict", "--json"]
            )
            self._assert_green(rc_cmd, rep_cmd)


class TestDiffOnlyAndFailClosed(_DataProductAssertionMixin):
    """Tests Mode/flag validation, notebook --diff-only/--changed-files, and exit-2 hardening."""

    def test_invalid_flag_combinations_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            v1 = _write_json(root / "v1.json", _sample_contract(version="1.0.0"))
            v2 = _write_json(root / "v2.json", _sample_contract(version="1.1.0"))

            # --baseline alone or --candidate alone -> INCOMPLETE_EVOLUTION_PAIR (exit 2).
            for args in (
                ["--baseline", str(v1), "--json"],
                ["--candidate", str(v2), "--json"],
            ):
                rc, rep, _, _ = _run_cli(args)
                self.assertEqual(rc, 2)
                assert rep is not None
                self.assertFalse(rep["passed"])
                self.assertEqual(rep["error"], "INCOMPLETE_EVOLUTION_PAIR")

            # --contract + --candidate (with or without --baseline) -> CONFLICTING_CONTRACT_FLAGS (exit 2).
            for args in (
                ["--contract", str(v1), "--candidate", str(v2), "--json"],
                [
                    "--contract",
                    str(v1),
                    "--baseline",
                    str(v1),
                    "--candidate",
                    str(v2),
                    "--json",
                ],
            ):
                rc, rep, _, _ = _run_cli(args)
                self.assertEqual(rc, 2)
                assert rep is not None
                self.assertFalse(rep["passed"])
                self.assertEqual(rep["error"], "CONFLICTING_CONTRACT_FLAGS")

    def test_diff_only_notebooks_tracked_untracked_rename_spaced_nonascii_zero_commit_and_skip_dirs(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "nb_repo"
            repo.mkdir()
            _init_git_repo(repo)

            # Baseline commit: untouched bad notebook + clean notebooks.
            _write_json(
                repo / "prod" / "untouched_legacy.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            _write_json(
                repo / "notebooks" / "to_move.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            _write_json(
                repo / "notebooks" / "my café.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # 1) Pure git mv notebooks/to_move.ipynb -> prod/moved_prod.ipynb (becomes DAT04!).
            _git(repo, "mv", "notebooks/to_move.ipynb", "prod/moved_prod.ipynb")
            # 2) Edit spaced non-ASCII notebook with out-of-order counts.
            _write_json(
                repo / "notebooks" / "my café.ipynb",
                _make_notebook(
                    [
                        {"cell_type": "code", "execution_count": 4, "source": "a = 1"},
                        {"cell_type": "code", "execution_count": 2, "source": "b = 2"},
                    ]
                ),
            )
            # 3) Untracked violating notebook + violating notebook inside SKIP_DIRS (.venv).
            _write_json(
                repo / "prod" / "untracked_prod.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            _write_json(
                repo / ".venv" / "prod" / "ignored.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )

            rc, rep, out, err = _run_cli(
                ["--scan-notebooks", str(repo), "--diff-only", "--json"]
            )
            self.assertEqual(rc, 1, out + err)
            assert rep is not None
            self.assertTrue(rep["diff_only"])
            paths = " ".join(f["path"] for f in rep["findings"])
            self.assertNotIn("untouched_legacy.ipynb", paths)
            self.assertNotIn(".venv", paths)
            self.assertIn("moved_prod.ipynb", paths)
            self.assertIn("my café.ipynb", paths)
            self.assertIn("untracked_prod.ipynb", paths)

            # 0-commit git repo fallback.
            zrepo = root / "zero_nb"
            zrepo.mkdir()
            _init_git_repo(zrepo)
            _write_json(
                zrepo / "prod" / "staged.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            _git(zrepo, "add", "prod/staged.ipynb")
            rc_z, rep_z, _, _ = _run_cli(
                ["--scan-notebooks", str(zrepo), "--diff-only", "--json"]
            )
            self._assert_red(rc_z, rep_z, "DAT04", "W3-MonolithLifecycle")

    def test_fail_closed_exit_2_argparse_git_changed_files_corruption_and_recursion(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            _write_text(repo / "checks" / "check_orders.py", "print('ok')\n")
            good_cfg = _write_json(repo / "data_contract.json", _sample_contract())
            _write_json(
                repo / "notebooks" / "clean.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            outside_nb = _write_json(
                root / "outside.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )

            # 1) JSON-aware argparse error -> exit 2 JSON.
            rc_u, rep_u, _, _ = _run_cli(["--unknown-flag", "--json"])
            self.assertEqual(rc_u, 2)
            assert rep_u is not None
            self.assertFalse(rep_u["passed"])
            self.assertEqual(rep_u["error"], "CLI_USAGE_ERROR")

            # 2) Non-git --diff-only -> exit 2.
            rc_ng, rep_ng, _, _ = _run_cli(
                ["--scan-notebooks", str(repo), "--diff-only", "--json"]
            )
            self.assertEqual(rc_ng, 2)
            assert rep_ng is not None
            self.assertFalse(rep_ng["passed"])

            # 3) Invalid non-HEAD --base-ref -> exit 2.
            grepo = root / "grepo"
            grepo.mkdir()
            _init_git_repo(grepo)
            _write_json(
                grepo / "notebooks" / "ok.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            _git(grepo, "add", "-A")
            _git(grepo, "commit", "-m", "init")
            rc_ref, rep_ref, _, _ = _run_cli(
                [
                    "--scan-notebooks",
                    str(grepo),
                    "--diff-only",
                    "--base-ref",
                    "no-such-ref-xyz",
                    "--json",
                ]
            )
            self.assertEqual(rc_ref, 2)
            assert rep_ref is not None
            self.assertFalse(rep_ref["passed"])

            # 4) Empty/whitespace-only/missing/directory/escaping --changed-files -> exit 2.
            _write_json(
                repo / "prod" / "bad_ignored.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            for bad_cf in (
                "",
                "   ",
                ",",
                " , ",
                "notebooks/missing.ipynb",
                str(repo / "notebooks"),
                "../outside.ipynb",
                str(outside_nb),
            ):
                rc, rep, _, _ = _run_cli(
                    [
                        "--scan-notebooks",
                        str(repo),
                        "--changed-files",
                        bad_cf,
                        "--json",
                    ]
                )
                self.assertEqual(
                    rc, 2, f"Expected exit 2 for --changed-files={bad_cf!r}"
                )
                assert rep is not None
                self.assertFalse(rep["passed"])

            # Valid --changed-files scopes cleanly to notebooks/clean.ipynb (ignoring prod/bad_ignored.ipynb).
            rc_cf_ok, rep_cf_ok, _, _ = _run_cli(
                [
                    "--scan-notebooks",
                    str(repo),
                    "--changed-files",
                    "notebooks/clean.ipynb",
                    "--json",
                ]
            )
            self._assert_green(rc_cf_ok, rep_cf_ok)
            (repo / "prod" / "bad_ignored.ipynb").unlink()

            # 5) Missing explicit --contract / --scan-notebooks -> exit 2.
            for args in (
                ["--contract", str(root / "missing_contract.json"), "--json"],
                ["--scan-notebooks", str(root / "missing_nb_dir"), "--json"],
            ):
                rc, rep, _, _ = _run_cli(args)
                self.assertEqual(rc, 2)
                assert rep is not None
                self.assertFalse(rep["passed"])

            # 6) Non-UTF-8 JSON & notebook, non-finite JSON (NaN/Infinity), structural corruption -> exit 2.
            bin_json = root / "bin.json"
            bin_json.write_bytes(b"\xff\xfe\x00{}")
            rc_b1, rep_b1, out_b1, err_b1 = _run_cli(
                ["--contract", str(bin_json), "--json"]
            )
            self.assertEqual(rc_b1, 2, out_b1 + err_b1)
            self.assertNotIn("Traceback", out_b1 + err_b1)
            assert rep_b1 is not None
            self.assertFalse(rep_b1["passed"])

            bin_nb = root / "bin.ipynb"
            bin_nb.write_bytes(b"\xff\xfe\x00")
            rc_b2, rep_b2, out_b2, err_b2 = _run_cli(
                ["--scan-notebooks", str(bin_nb), "--json"]
            )
            self.assertEqual(rc_b2, 2, out_b2 + err_b2)
            self.assertNotIn("Traceback", out_b2 + err_b2)
            assert rep_b2 is not None
            self.assertFalse(rep_b2["passed"])

            for token in ("NaN", "Infinity"):
                nf = _write_text(
                    root / f"nf_{token}.json",
                    f'{{"version": "1.0.0", "sla": {{"freshness_max_minutes": {token}}}}}',
                )
                rc_nf, rep_nf, out_nf, err_nf = _run_cli(
                    ["--contract", str(nf), "--json"]
                )
                self.assertEqual(rc_nf, 2, out_nf + err_nf)
                self.assertNotIn("Traceback", out_nf + err_nf)
                assert rep_nf is not None
                self.assertFalse(rep_nf["passed"])

            # Structural corruption: wrong container types in contract & malformed nbformat cells/source.
            for idx, raw in enumerate(
                (
                    "[1, 2, 3]",
                    '{"version": "1.0.0", "schema": []}',
                    '{"version": "1.0.0", "schema": {"fields": "bad"}}',
                )
            ):
                bad_c = _write_text(root / f"corrupt_c_{idx}.json", raw)
                rc_c, rep_c, out_c, err_c = _run_cli(
                    ["--contract", str(bad_c), "--json"]
                )
                self.assertEqual(rc_c, 2, out_c + err_c)
                self.assertNotIn("Traceback", out_c + err_c)
                assert rep_c is not None
                self.assertFalse(rep_c["passed"])

            for idx, nb_payload in enumerate(
                (
                    {"nbformat": 4, "cells": "not-a-list"},
                    {
                        "nbformat": 4,
                        "cells": [
                            {"cell_type": "code", "execution_count": 1, "source": 12345}
                        ],
                    },
                )
            ):
                bad_nb = _write_json(root / f"corrupt_nb_{idx}.ipynb", nb_payload)
                rc_cn, rep_cn, out_cn, err_cn = _run_cli(
                    ["--scan-notebooks", str(bad_nb), "--json"]
                )
                self.assertEqual(rc_cn, 2, out_cn + err_cn)
                self.assertNotIn("Traceback", out_cn + err_cn)
                assert rep_cn is not None
                self.assertFalse(rep_cn["passed"])

            # 7) Symlink-escape safety during notebook scan walk & deep JSON RecursionError safety.
            sym_dir = root / "sym_nb"
            _write_json(
                sym_dir / "notebooks" / "ok.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            ext_bad_nb = _write_json(
                root / "ext_bad.ipynb",
                _make_notebook(
                    [
                        {"cell_type": "code", "execution_count": 5, "source": "a = 1"},
                        {"cell_type": "code", "execution_count": 1, "source": "b = 2"},
                    ]
                ),
            )
            os.symlink(ext_bad_nb, sym_dir / "notebooks" / "link_ext.ipynb")
            os.symlink(root / "missing.ipynb", sym_dir / "notebooks" / "broken.ipynb")
            rc_sym, rep_sym, out_sym, err_sym = _run_cli(
                ["--scan-notebooks", str(sym_dir), "--strict", "--json"]
            )
            self.assertEqual(rc_sym, 0, out_sym + err_sym)
            self.assertNotIn("Traceback", out_sym + err_sym)
            self._assert_green(rc_sym, rep_sym)

            deep_json = root / "deep_contract.json"
            deep_json.write_text(
                '{"meta": ' + '{"a":' * 1200 + "1" + "}" * 1200 + "}",
                encoding="utf-8",
            )
            rc_dj, rep_dj, out_dj, err_dj = _run_cli(
                ["--contract", str(deep_json), "--json"]
            )
            self.assertIn(rc_dj, (1, 2), out_dj + err_dj)
            self.assertNotIn("Traceback", out_dj + err_dj)
            assert rep_dj is not None
            self.assertFalse(rep_dj["passed"])

            # Text mode smoke check.
            rc_txt, _, stdout_txt, stderr_txt = _run_cli(
                ["--repo", str(repo), "--contract", str(good_cfg)]
            )
            self.assertEqual(rc_txt, 0)
            self.assertTrue(stdout_txt.strip())
            self.assertEqual(stderr_txt, "")


class TestGate2HardeningRegressions(_DataProductAssertionMixin):
    """Gate 2 P1/P2 regression proofs for check_data_product.py."""

    def test_mode_isolation_candidate_with_scan_notebooks_does_not_auto_discover_contract(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Broken data_contract.json in repo root must NOT be auto-discovered when --candidate is passed!
            _write_json(repo / "data_contract.json", {"version": "broken"})
            v1 = _write_json(
                repo / "contracts" / "v1.json", _sample_contract(version="1.0.0")
            )
            v2_ok_data = copy.deepcopy(_sample_contract(version="1.1.0"))
            v2_ok_data["schema"]["fields"].append(
                {
                    "name": "promo_code",
                    "type": "string",
                    "required": False,
                    "description": "Optional promotional code applied at checkout.",
                    "sensitivity": "internal",
                    "pii": False,
                }
            )
            v2_ok = _write_json(repo / "contracts" / "v2_ok.json", v2_ok_data)
            _write_json(
                repo / "notebooks" / "eda.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )

            # Green: --repo + --baseline + --candidate + --scan-notebooks skips data_contract.json.
            rc, rep, _, _ = _run_cli(
                [
                    "--repo",
                    str(repo),
                    "--baseline",
                    str(v1),
                    "--candidate",
                    str(v2_ok),
                    "--scan-notebooks",
                    str(repo / "notebooks"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc, rep)
            assert rep is not None
            self.assertNotIn("data_contract.json", rep["checked_files"])

            # Red: breaking candidate emits exactly one DAT03 (no duplicate from data_contract.json).
            v2_bad_data = copy.deepcopy(_sample_contract(version="1.1.0"))
            v2_bad_data["schema"]["fields"] = v2_bad_data["schema"]["fields"][1:]
            v2_bad = _write_json(repo / "contracts" / "v2_bad.json", v2_bad_data)
            rc_b, rep_b, _, _ = _run_cli(
                [
                    "--repo",
                    str(repo),
                    "--baseline",
                    str(v1),
                    "--candidate",
                    str(v2_bad),
                    "--scan-notebooks",
                    str(repo / "notebooks"),
                    "--json",
                ]
            )
            hits_b = self._assert_red(rc_b, rep_b, "DAT03", "W1-Contract")
            self.assertEqual(len(hits_b), 1)
            assert rep_b is not None
            self.assertNotIn("data_contract.json", rep_b["checked_files"])

    def test_dat04_repo_root_named_app_src_services_passes_while_prod_scan_and_symlink_caught(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Green: repo root basenames app / src / services with clean notebooks/eda.ipynb pass.
            for root_name in ("app", "src", "services"):
                repo = root / root_name
                _write_text(repo / "checks" / "check_orders.py", "print('ok')\n")
                _write_json(repo / "data_contract.json", _sample_contract())
                _write_json(
                    repo / "notebooks" / "eda.ipynb",
                    _make_notebook(
                        [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                    ),
                )
                rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                    ["--repo", str(repo), "--strict", "--json"]
                )
                self.assertEqual(rc_ok, 0, f"root={root_name}: {out_ok + err_ok}")
                self._assert_green(rc_ok, rep_ok)

            # Red 1: explicit --scan-notebooks <tmp>/app/prod still triggers DAT04.
            app_repo = root / "app"
            _write_json(
                app_repo / "prod" / "job.ipynb",
                _make_notebook(
                    [{"cell_type": "code", "execution_count": 1, "source": "x = 1"}]
                ),
            )
            rc_p, rep_p, _, _ = _run_cli(
                ["--scan-notebooks", str(app_repo / "prod"), "--json"]
            )
            self._assert_red(rc_p, rep_p, "DAT04", "W3-MonolithLifecycle")

            # Red 2: single-file symlink prod/link.ipynb -> ../notebooks/eda.ipynb triggers DAT04!
            prod_link = app_repo / "prod" / "link.ipynb"
            os.symlink(app_repo / "notebooks" / "eda.ipynb", prod_link)
            rc_l, rep_l, _, _ = _run_cli(
                ["--scan-notebooks", str(prod_link), "--json"]
            )
            self._assert_red(rc_l, rep_l, "DAT04", "W3-MonolithLifecycle")

    def test_dat04_jupyter_magics_bash_concat_secrets_and_readonly_env_exempt(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Dynamically build synthetic secret values to keep zero-leak hygiene.
            pw_val = "".join(["super_", "secret_", "prod_", "pass_42"])
            key_val = "".join(["prod_", "api_", "key_", "98765"])
            tok_val = "".join(["auth_", "bearer_", "tok_", "54321"])

            # Red: %env, !export, %%bash, binary concat, and os.getenv fallback each trigger DAT04
            # (placed in separate notebooks to verify every individual secret vector fires).
            bad_dir = root / "bad_nbs"
            _write_json(
                bad_dir / "notebooks" / "magic_env.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": f"%env DB_PASSWORD={pw_val}\n",
                        }
                    ]
                ),
            )
            _write_json(
                bad_dir / "notebooks" / "bang_export.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": f'!export API_KEY="{key_val}"\n',
                        }
                    ]
                ),
            )
            _write_json(
                bad_dir / "notebooks" / "bash_cell.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": f"%%bash\nexport AUTH_TOKEN={tok_val}\n",
                        }
                    ]
                ),
            )
            _write_json(
                bad_dir / "notebooks" / "concat_secret.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": 'api_key = "super_" + "secret_value_99"\n',
                        }
                    ]
                ),
            )
            _write_json(
                bad_dir / "notebooks" / "getenv_fallback.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": (
                                "import os\n"
                                'db_password = os.getenv("DB_PASSWORD", "dev_fallback")\n'
                            ),
                        }
                    ]
                ),
            )
            rc_r, rep_r, _, _ = _run_cli(
                ["--scan-notebooks", str(bad_dir), "--json"]
            )
            hits_r = self._assert_red(rc_r, rep_r, "DAT04", "W3-MonolithLifecycle")
            joined = " ".join(f["path"] for f in hits_r)
            for nb_name in (
                "magic_env.ipynb",
                "bang_export.ipynb",
                "bash_cell.ipynb",
                "concat_secret.ipynb",
                "getenv_fallback.ipynb",
            ):
                self.assertIn(nb_name, joined)
            self.assertGreaterEqual(len(hits_r), 5)

            # Green: read-only %env, $VAR/${VAR} env references, and non-sensitive %env pass cleanly.
            good_dir = root / "good_nbs"
            _write_json(
                good_dir / "notebooks" / "safe_magic.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": [
                                "%env DB_PASSWORD\n",
                                "%env DB_PASSWORD=$EXISTING_DB_PASSWORD\n",
                                "!export API_KEY=${RUNTIME_API_KEY}\n",
                                "%env LOG_LEVEL=INFO\n",
                            ],
                        }
                    ]
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                ["--scan-notebooks", str(good_dir), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_auto_discovered_contract_symlink_external_broken_and_internal(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ext_contract = _write_json(
                root / "ext_contract.json", _sample_contract(fitness_script=None)
            )

            # 1) External symlink <repo>/data_contract.json -> SYMLINK_ESCAPE exit 2.
            r_ext = root / "repo_ext"
            r_ext.mkdir()
            os.symlink(ext_contract, r_ext / "data_contract.json")
            rc1, rep1, out1, err1 = _run_cli(["--repo", str(r_ext), "--json"])
            self.assertEqual(rc1, 2, out1 + err1)
            self.assertNotIn("Traceback", out1 + err1)
            assert rep1 is not None
            self.assertFalse(rep1["passed"])
            self.assertEqual(rep1["error"], "SYMLINK_ESCAPE")

            # 2) Broken symlink <repo>/data_contract.json -> INVALID_MANIFEST exit 2.
            r_brk = root / "repo_broken"
            r_brk.mkdir()
            os.symlink(r_brk / "missing_target.json", r_brk / "data_contract.json")
            rc2, rep2, out2, err2 = _run_cli(["--repo", str(r_brk), "--json"])
            self.assertEqual(rc2, 2, out2 + err2)
            self.assertNotIn("Traceback", out2 + err2)
            assert rep2 is not None
            self.assertFalse(rep2["passed"])
            self.assertEqual(rep2["error"], "INVALID_MANIFEST")

            # 3) Internal symlink <repo>/data_contract.json -> contracts/real.json passes cleanly.
            r_int = root / "repo_internal"
            _write_text(r_int / "checks" / "check_orders.py", "print('ok')\n")
            real_c = _write_json(
                r_int / "contracts" / "real.json", _sample_contract()
            )
            os.symlink(real_c, r_int / "data_contract.json")
            rc3, rep3, out3, err3 = _run_cli(
                ["--repo", str(r_int), "--strict", "--json"]
            )
            self.assertEqual(rc3, 0, out3 + err3)
            self._assert_green(rc3, rep3)

    def test_dat03_falsy_non_null_defaults_and_deep_notebook_ast_recursion_safe(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = _write_json(root / "v1.json", _sample_contract(version="1.0.0"))

            # Green: newly added required: true fields with falsy non-null defaults (0, False, "").
            cand_ok = copy.deepcopy(_sample_contract(version="1.1.0"))
            cand_ok["schema"]["fields"].extend(
                [
                    {
                        "name": "retry_count",
                        "type": "integer",
                        "required": True,
                        "default": 0,
                        "description": "Number of fulfillment retry attempts performed.",
                        "sensitivity": "internal",
                        "pii": False,
                    },
                    {
                        "name": "is_expedited",
                        "type": "boolean",
                        "required": True,
                        "default": False,
                        "description": "Whether customer requested expedited shipping service.",
                        "sensitivity": "internal",
                        "pii": False,
                    },
                    {
                        "name": "coupon_code",
                        "type": "string",
                        "required": True,
                        "default": "",
                        "description": "Applied discount code string or empty when none.",
                        "sensitivity": "internal",
                        "pii": False,
                    },
                ]
            )
            cand_ok_p = _write_json(root / "v1_1_ok.json", cand_ok)
            rc_ok, rep_ok, _, _ = _run_cli(
                ["--baseline", str(base), "--candidate", str(cand_ok_p), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok)

            # Red: newly added required: true field with default: None must still trigger DAT03.
            cand_null = copy.deepcopy(_sample_contract(version="1.1.0"))
            cand_null["schema"]["fields"].append(
                {
                    "name": "region_id",
                    "type": "string",
                    "required": True,
                    "default": None,
                    "description": "Fulfillment geographic region identifier code.",
                    "sensitivity": "internal",
                    "pii": False,
                }
            )
            cand_null_p = _write_json(root / "v1_1_null.json", cand_null)
            rc_n, rep_n, _, _ = _run_cli(
                ["--baseline", str(base), "--candidate", str(cand_null_p), "--json"]
            )
            self._assert_red(rc_n, rep_n, "DAT03", "W1-Contract")

            # Deep Python AST inside notebook code cell must never crash with unhandled traceback.
            deep_nb = _write_json(
                root / "notebooks" / "deep_ast.ipynb",
                _make_notebook(
                    [
                        {
                            "cell_type": "code",
                            "execution_count": 1,
                            "source": "val = " + " + ".join(["x"] * 1200) + "\n",
                        }
                    ]
                ),
            )
            rc_d, rep_d, out_d, err_d = _run_cli(
                ["--scan-notebooks", str(deep_nb), "--json"]
            )
            self.assertIn(rc_d, (0, 2), out_d + err_d)
            self.assertNotIn("Traceback", out_d + err_d)
            assert rep_d is not None


if __name__ == "__main__":
    unittest.main()
