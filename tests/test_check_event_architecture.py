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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_event_architecture.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import copy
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
    / "event-driven-and-cqrs-boundaries"
    / "scripts"
    / "check_event_architecture.py"
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_event_architecture.py via python3 -B subprocess."""
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        cwd=str(cwd) if cwd is not None else None,
        env=env,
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
    """Writes dedented UTF-8 text to path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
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
    """Initializes a self-contained temporary git repository."""
    _git(repo, "init")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "Test Contributor")


def _sample_catalog() -> dict[str, Any]:
    """Returns a clean canonical event_catalog.json."""
    return {
        "envelope_fields": [
            "event_id",
            "event_type",
            "schema_version",
            "occurred_at",
            "correlation_id",
        ],
        "events": [
            {
                "event_type": "order.placed",
                "pattern": "ecst",
                "schema_version": "1.0.0",
                "payload_fields": ["order_id", "total_cents", "currency"],
            },
            {
                "event_type": "InvoiceIssued",
                "pattern": "notification",
                "schema_version": 2,
                "callback_endpoint": "https://billing.example.com/v1/invoices/{invoice_id}",
            },
            {
                "event_type": "ShipmentDispatched",
                "pattern": "notification",
                "schema_version": "1.2.0",
                "source_query_api": "https://shipping.example.org/v1/shipments",
            },
            {
                "event_type": "LedgerEntryRecorded",
                "pattern": "event_sourcing",
                "schema_version": "2.0.0",
            },
            {
                "event_type": "CatalogReadModelSynced",
                "pattern": "cqrs",
                "schema_version": 1,
            },
        ],
        "temporal_models": [
            {
                "name": "PolicyCoverageHistory",
                "bitemporal": True,
                "actual_time_field": "effective_at",
                "record_time_field": "recorded_at",
                "append_only": True,
                "mutable_overwrite": False,
            }
        ],
    }


class _EventArchitectureAssertionMixin(unittest.TestCase):
    """Shared JSON contract assertions for check_event_architecture.py."""

    def _assert_finding_schema(self, finding: dict[str, Any]) -> None:
        expected_keys = {"severity", "code", "wall", "path", "message", "instruction"}
        self.assertEqual(set(finding.keys()), expected_keys)
        for key in expected_keys:
            self.assertIsInstance(finding[key], str)
            self.assertTrue(finding[key].strip(), f"Empty {key} in {finding}")
        self.assertFalse(
            finding["path"].startswith("/"),
            f"Finding path must be relative POSIX, got {finding['path']!r}",
        )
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
        self.assertEqual(report["tool"], "check_event_architecture")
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

    def _assert_warning_pass(
        self,
        rc: int,
        report: dict[str, Any] | None,
        code: str,
        wall: str,
    ) -> list[dict[str, Any]]:
        self.assertEqual(rc, 0)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_event_architecture")
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertGreaterEqual(report["warning_count"], 1)
        findings = report["findings"]
        assert isinstance(findings, list)
        matches = [f for f in findings if f["code"] == code]
        self.assertTrue(matches, f"Expected {code} warning, got findings={findings}")
        for item in matches:
            self._assert_finding_schema(item)
            self.assertEqual(item["wall"], wall)
            self.assertEqual(item["severity"], "WARNING")
        return matches

    def _assert_green(
        self,
        rc: int,
        report: dict[str, Any] | None,
    ) -> None:
        self.assertEqual(rc, 0)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_event_architecture")
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["warning_count"], 0)
        self.assertEqual(report["findings"], [])
        self.assertIsInstance(report["checked_files"], list)
        self.assertEqual(report["checked_files"], sorted(report["checked_files"]))

    def _assert_fatal_error(
        self,
        rc: int,
        report: dict[str, Any] | None,
        stdout: str,
        stderr: str,
        *,
        expected_error: str | None = None,
    ) -> None:
        self.assertEqual(rc, 2, f"Expected exit 2, got {rc}: {stdout} {stderr}")
        self.assertNotIn("Traceback", stdout + stderr)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_event_architecture")
        self.assertFalse(report["passed"])
        self.assertIsInstance(report["error"], str)
        self.assertTrue(report["error"].strip())
        self.assertIsInstance(report["message"], str)
        self.assertTrue(report["message"].strip())
        self.assertIsInstance(report["instruction"], str)
        self.assertTrue(report["instruction"].strip())
        if expected_error is not None:
            self.assertEqual(report["error"], expected_error)


class TestEventArchitectureCleanAndGuards(_EventArchitectureAssertionMixin):
    """Clean baseline acceptance and explicit false-positive guards."""

    def test_clean_repo_with_all_false_positive_guards_passes_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "event_catalog.json", _sample_catalog())
            _write_text(
                repo / "src" / "events.py",
                """
                from dataclasses import dataclass
                from datetime import datetime
                import uuid

                @dataclass(frozen=True)
                class OrderEventEnvelope:
                    event_id: str
                    event_type: str
                    schema_version: str
                    occurred_at: str
                    correlation_id: str

                @dataclass(frozen=True)
                class DocumentSignedEvent:
                    document_id: str

                @dataclass(frozen=True)
                class SettingsChangedEvent:
                    tenant_id: str

                @dataclass(frozen=True)
                class PostalAddressChangedEvent:
                    customer_id: str

                @dataclass(frozen=True)
                class RunbookExecutedEvent:
                    runbook_id: str

                class EventStore:
                    def append(self, item):
                        return item

                class EventBus:
                    def subscribe(self, handler):
                        return handler

                class EventHandler:
                    def register(self, name):
                        return name

                class OrderQueryHandler:
                    def __init__(self, repo_client):
                        self._repo = repo_client

                    def get_order_summary(self, order_id: str) -> dict:
                        row = self._repo.execute(
                            "SELECT id, updated_at FROM orders WHERE id = ?",
                            (order_id,),
                        )
                        summary = {"id": order_id}
                        summary.update({"status": "confirmed"})
                        seen = set()
                        seen.add(order_id)
                        return {"row": row, "summary": summary, "seen": sorted(seen)}

                def get_or_create_profile(db_session, profile_id: str):
                    db_session.save({"profile_id": profile_id})
                    return profile_id

                def apply_order_placed(state: dict, event: dict) -> dict:
                    occurred = datetime.fromisoformat(event["occurred_at"])
                    derived = uuid.uuid5(uuid.NAMESPACE_DNS, event["event_id"])
                    next_state = dict(state)
                    next_state["last_occurred"] = occurred.isoformat()
                    next_state["derived_id"] = str(derived)
                    return next_state

                @dataclass(frozen=True)
                class PolicyBitemporalRecord:
                    policy_id: str
                    effective_at: str
                    recorded_at: str
                """,
            )
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self._assert_green(rc, rep)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("event_catalog.json", rep["checked_files"])
            self.assertIn("src/events.py", rep["checked_files"])

            # Text output smoke check (no --json).
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertTrue(out_txt.strip())
            self.assertEqual(err_txt, "")

    def test_ast_only_mode_without_catalog_and_utf8_bom_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            target = repo / "domain" / "bom_events.py"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(
                b"\xef\xbb\xbffrom dataclasses import dataclass\n\n"
                b"@dataclass(frozen=True)\n"
                b"class PaymentCapturedEvent:\n"
                b"    payment_id: str\n"
            )
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self._assert_green(rc, rep)


class TestEventArchitectureRulesRedToGreen(_EventArchitectureAssertionMixin):
    """Red->Green mutation proofs for EVT01 through EVT06."""

    def test_evt01_envelope_fields_and_schema_version_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Catalog missing envelope fields + invalid schema_version variants
            # including bool-for-int trap (`True`), zero, and malformed string.
            bad_catalog = {
                "envelope_fields": ["event_id", "event_type", "schema_version"],
                "events": [
                    {
                        "event_type": "order.placed",
                        "pattern": "ecst",
                        "schema_version": "v1-beta",
                        "payload_fields": ["order_id", "total_cents"],
                    },
                    {
                        "event_type": "InvoiceIssued",
                        "pattern": "notification",
                        "schema_version": True,
                        "callback_endpoint": "https://api.example.com/invoices",
                    },
                    {
                        "event_type": "AccountOpened",
                        "pattern": "event_sourcing",
                        "schema_version": 0,
                    },
                ],
            }
            _write_json(repo / "event_catalog.json", bad_catalog)
            # Red 2: Python *EventEnvelope classes missing required fields
            # (both class annotations and __init__ assignments).
            _write_text(
                repo / "src" / "envelopes.py",
                """
                from dataclasses import dataclass

                @dataclass(frozen=True)
                class BillingEventEnvelope:
                    event_id: str
                    event_type: str
                    schema_version: str

                class ShippingEventEnvelope:
                    def __init__(self, event_id: str, event_type: str):
                        self.event_id = event_id
                        self.event_type = event_type
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "EVT01", "W1-Contract")
            self.assertGreaterEqual(len(hits), 5)
            hit_paths = " ".join(h["path"] for h in hits)
            self.assertIn("event_catalog.json", hit_paths)
            self.assertIn("src/envelopes.py:", hit_paths)

            # Green: complete 5 envelope fields + valid SemVer / positive int schema_version.
            _write_json(repo / "event_catalog.json", _sample_catalog())
            _write_text(
                repo / "src" / "envelopes.py",
                """
                from dataclasses import dataclass

                @dataclass(frozen=True)
                class BillingEventEnvelope:
                    event_id: str
                    event_type: str
                    schema_version: str
                    occurred_at: str
                    correlation_id: str

                class ShippingEventEnvelope:
                    def __init__(
                        self,
                        event_id: str,
                        event_type: str,
                        schema_version: int,
                        occurred_at: str,
                        correlation_id: str,
                    ):
                        self.event_id = event_id
                        self.event_type = event_type
                        self.schema_version = schema_version
                        self.occurred_at = occurred_at
                        self.correlation_id = correlation_id
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_evt02_imperative_event_names_and_mutable_dataclass_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Catalog imperative event_type names (first token & post-dot verb).
            bad_catalog = _sample_catalog()
            bad_catalog["events"] = [
                {
                    "event_type": "order.create",
                    "pattern": "ecst",
                    "schema_version": "1.0.0",
                    "payload_fields": ["order_id", "amount"],
                },
                {
                    "event_type": "ProcessPayment",
                    "pattern": "notification",
                    "schema_version": "1.0.0",
                    "callback_endpoint": "https://api.example.com/payments",
                },
                {
                    "event_type": "send_receipt",
                    "pattern": "event_sourcing",
                    "schema_version": 1,
                },
            ]
            _write_json(repo / "event_catalog.json", bad_catalog)

            # Red 2: Python imperative *Event classes and mutable @dataclass *Event.
            _write_text(
                repo / "src" / "domain_events.py",
                """
                from dataclasses import dataclass

                @dataclass(frozen=True)
                class CreateOrderEvent:
                    order_id: str

                @dataclass(frozen=True)
                class ChargeCustomerEvent:
                    customer_id: str

                @dataclass
                class OrderPlacedEvent:
                    order_id: str
                    total_cents: int
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "EVT02", "W1-Contract")
            self.assertGreaterEqual(len(hits), 6)

            # Green: past-tense event names + frozen=True + whole-token false-positive guards.
            _write_json(repo / "event_catalog.json", _sample_catalog())
            _write_text(
                repo / "src" / "domain_events.py",
                """
                from dataclasses import dataclass

                @dataclass(frozen=True)
                class OrderCreatedEvent:
                    order_id: str

                @dataclass(frozen=True)
                class CustomerChargedEvent:
                    customer_id: str

                @dataclass(frozen=True)
                class DocumentSignedEvent:
                    document_id: str

                @dataclass(frozen=True)
                class SettingsChangedEvent:
                    account_id: str

                @dataclass(frozen=True)
                class PostalAddressChangedEvent:
                    address_id: str

                @dataclass(frozen=True)
                class RunbookExecutedEvent:
                    runbook_id: str

                class EventStore:
                    pass

                class EventBus:
                    pass

                class EventHandler:
                    pass
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_evt03_cqrs_query_side_effects_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: SQL write, repo/session writes (.save/.update/.add/.commit),
            # event emission (.publish/.emit), and mutating HTTP in query handlers.
            _write_text(
                repo / "src" / "queries.py",
                """
                import requests

                class OrderQueryHandler:
                    def __init__(self, db_session, event_bus):
                        self.db_session = db_session
                        self.event_bus = event_bus

                    def fetch_dashboard(self, order_id: str):
                        self.db_session.execute(
                            "UPDATE orders SET viewed = 1 WHERE id = ?",
                            (order_id,),
                        )
                        self.event_bus.publish({"order_id": order_id})
                        return order_id

                def get_customer_orders(repo, customer_id: str):
                    repo.save({"customer_id": customer_id})
                    return []

                def list_active_items(db_session, item_id: str):
                    db_session.add({"id": item_id})
                    db_session.update({"id": item_id})
                    db_session.commit()
                    return []

                def query_remote_inventory(sku: str):
                    requests.post("https://inventory.example.com/audit", json={"sku": sku})
                    return sku
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "EVT03", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 5)

            # Green: pure read queries, SELECT updated_at, local dict.update / set.add,
            # and get_or_create_* exemption.
            _write_text(
                repo / "src" / "queries.py",
                """
                class OrderQueryHandler:
                    def __init__(self, db_session):
                        self.db_session = db_session

                    def fetch_dashboard(self, order_id: str) -> dict:
                        rows = self.db_session.execute(
                            "SELECT id, updated_at FROM orders WHERE id = ?",
                            (order_id,),
                        )
                        out = {"order_id": order_id}
                        out.update({"count": len(rows)})
                        tags = set()
                        tags.add("dashboard")
                        return {"out": out, "tags": sorted(tags)}

                def get_customer_orders(repo, customer_id: str) -> list:
                    return repo.execute(
                        "SELECT id, updated_at FROM orders WHERE customer_id = ?",
                        (customer_id,),
                    )

                def get_or_create_customer(db_session, customer_id: str):
                    db_session.save({"id": customer_id})
                    return customer_id
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_evt04_impure_projection_replay_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: wall-clock, randomness, and outbound network/filesystem I/O inside
            # projections, reducers, and aggregate handlers.
            _write_text(
                repo / "src" / "projections.py",
                """
                from datetime import date, datetime
                from pathlib import Path
                import random
                import requests
                import time
                import uuid

                def apply_order_created(state: dict, event: dict) -> dict:
                    next_state = dict(state)
                    next_state["ts"] = time.time()
                    next_state["now"] = datetime.now().isoformat()
                    next_state["day"] = date.today().isoformat()
                    return next_state

                def reduce_balance(state: dict, event: dict) -> dict:
                    next_state = dict(state)
                    next_state["nonce"] = random.random()
                    next_state["id"] = str(uuid.uuid4())
                    return next_state

                class OrderProjection:
                    def on_order_placed(self, state: dict, event: dict) -> dict:
                        requests.get("https://rates.example.com/usd", timeout=2)
                        Path("cache.txt").read_text(encoding="utf-8")
                        return state
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "EVT04", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 7)

            # Green: deterministic replay using event payload, datetime.fromisoformat, uuid.uuid5.
            _write_text(
                repo / "src" / "projections.py",
                """
                from datetime import datetime
                import uuid

                def apply_order_created(state: dict, event: dict) -> dict:
                    next_state = dict(state)
                    parsed_at = datetime.fromisoformat(event["occurred_at"])
                    next_state["occurred_at"] = parsed_at.isoformat()
                    next_state["order_id"] = event["order_id"]
                    return next_state

                def reduce_balance(state: dict, event: dict) -> dict:
                    next_state = dict(state)
                    next_state["entry_id"] = str(
                        uuid.uuid5(uuid.NAMESPACE_DNS, event["event_id"])
                    )
                    next_state["balance"] = state.get("balance", 0) + event["amount"]
                    return next_state

                class OrderProjection:
                    def on_order_placed(self, state: dict, event: dict) -> dict:
                        next_state = dict(state)
                        next_state["count"] = state.get("count", 0) + 1
                        return next_state
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_evt05_ecst_and_notification_warning_then_strict_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red/Warning: ECST missing state fields (only *_id), Notification missing callback/query API,
            # and unknown pattern.
            bad_catalog = {
                "envelope_fields": [
                    "event_id",
                    "event_type",
                    "schema_version",
                    "occurred_at",
                    "correlation_id",
                ],
                "events": [
                    {
                        "event_type": "OrderPlaced",
                        "pattern": "ecst",
                        "schema_version": "1.0.0",
                        "payload_fields": ["order_id", "customer_id"],
                    },
                    {
                        "event_type": "InvoiceIssued",
                        "pattern": "notification",
                        "schema_version": "1.0.0",
                    },
                    {
                        "event_type": "LedgerSynced",
                        "pattern": "mystery_pattern",
                        "schema_version": "1.0.0",
                    },
                ],
            }
            _write_json(repo / "event_catalog.json", bad_catalog)

            # Non-strict: WARNING -> exit 0.
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            w_hits = self._assert_warning_pass(rc_w, rep_w, "EVT05", "W2-Parity")
            self.assertEqual(len(w_hits), 3)

            # Strict: promoted to ERROR -> exit 1.
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            s_hits = self._assert_red(rc_s, rep_s, "EVT05", "W2-Parity")
            self.assertEqual(len(s_hits), 3)

            # Green: properly specified ECST & Notification contracts.
            _write_json(repo / "event_catalog.json", _sample_catalog())
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_evt06_bitemporal_conflation_and_mutability_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Catalog conflated timestamps, append_only=False, mutable_overwrite=True.
            bad_catalog = _sample_catalog()
            bad_catalog["temporal_models"] = [
                {
                    "name": "ConflatedPolicy",
                    "bitemporal": True,
                    "actual_time_field": "updated_at",
                    "record_time_field": "updated_at",
                    "append_only": True,
                },
                {
                    "name": "MutableHistory",
                    "bitemporal": True,
                    "actual_time_field": "effective_at",
                    "record_time_field": "recorded_at",
                    "append_only": False,
                    "mutable_overwrite": True,
                },
            ]
            _write_json(repo / "event_catalog.json", bad_catalog)

            # Red 2: Python *Bitemporal* / *HistoryRecord* missing record_time or frozen=True.
            _write_text(
                repo / "src" / "temporal.py",
                """
                from dataclasses import dataclass

                @dataclass(frozen=True)
                class RateBitemporalRecord:
                    rate_id: str
                    effective_at: str

                @dataclass
                class AccountHistoryRecord:
                    account_id: str
                    effective_at: str
                    recorded_at: str
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "EVT06", "W1-Contract")
            self.assertGreaterEqual(len(hits), 4)

            # Green: distinct actual_time & record_time, append_only=True, frozen dataclasses.
            _write_json(repo / "event_catalog.json", _sample_catalog())
            _write_text(
                repo / "src" / "temporal.py",
                """
                from dataclasses import dataclass

                @dataclass(frozen=True)
                class RateBitemporalRecord:
                    rate_id: str
                    effective_at: str
                    recorded_at: str

                @dataclass(frozen=True)
                class AccountHistoryRecord:
                    account_id: str
                    valid_from: str
                    system_time: str

                @dataclass(frozen=True)
                class LedgerTemporalRecord:
                    ledger_id: str
                    as_of: str
                    ingested_at: str
                """,
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_adversarial_edge_cases_per_event_envelope_frozen_false_and_sql_columns(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Per-event envelope_fields override omits correlation_id even though top-level has all 5;
            # ECST with single non-id field (<2 fields) triggers EVT05; negative schema_version triggers EVT01.
            cat = _sample_catalog()
            cat["events"] = [
                {
                    "event_type": "order.placed",
                    "pattern": "ecst",
                    "schema_version": "1.0.0",
                    "envelope_fields": [
                        "event_id",
                        "event_type",
                        "schema_version",
                        "occurred_at",
                    ],
                    "payload_fields": ["total_cents"],
                },
                {
                    "event_type": "billing.invoice.send",
                    "pattern": "notification",
                    "schema_version": -1,
                    "callback_endpoint": "",
                },
                {
                    "event_type": "OrderConfirmed",
                    "pattern": "event_sourcing",
                    "schema_version": 1.5,
                },
            ]
            cat["temporal_models"] = [
                {
                    "name": "StringBoolHistory",
                    "actual_time_field": "effective_at",
                    "record_time_field": "recorded_at",
                    "append_only": "true",
                }
            ]
            _write_json(repo / "event_catalog.json", cat)

            # Red 2: Explicit @dataclass(frozen=False), qualified @dataclasses.dataclass,
            # *QueryService / *ReadModel / handle_*_query mutations, and *Aggregate.when_* /
            # fold_events / rebuild_state I/O.
            _write_text(
                repo / "src" / "adversarial.py",
                """
                import dataclasses
                from dataclasses import dataclass
                import os
                import secrets
                import subprocess
                import time
                import uuid

                @dataclass(frozen=False)
                class ShipmentDeliveredEvent:
                    shipment_id: str

                @dataclasses.dataclass
                class InvoicePaidEvent:
                    invoice_id: str

                class BillingQueryService:
                    def list_invoices(self, uow):
                        uow.add({"id": "inv-1"})
                        return []

                def handle_balance_query(store, account_id: str):
                    store.update({"account_id": account_id})
                    return {}

                class OrderAggregate:
                    def when_order_shipped(self, state: dict, event: dict) -> dict:
                        _ = time.monotonic()
                        _ = secrets.token_hex(8)
                        _ = os.urandom(4)
                        subprocess.run(["echo", "bad"], check=False)
                        return state

                def fold_events(events: list) -> dict:
                    return {"id": str(uuid.uuid1()), "count": len(events)}

                def rebuild_state(events: list) -> dict:
                    with open("snapshot.json", "r", encoding="utf-8") as fh:
                        return {"raw": fh.read(), "n": len(events)}
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 1)
            assert rep is not None
            codes = {f["code"] for f in rep["findings"]}
            for expected_code in ("EVT01", "EVT02", "EVT03", "EVT04", "EVT05", "EVT06"):
                self.assertIn(expected_code, codes, f"Missing {expected_code} in {rep['findings']}")

            # Green: per-event complete envelope without top-level envelope_fields,
            # SELECT with created_at/updated_at/deleted_at columns, private helper in QueryHandler,
            # and infra EventStore/EventRouter/EventDispatcher classes.
            green_repo = Path(tmp) / "green_edge"
            _write_json(
                green_repo / "event_catalog.json",
                {
                    "events": [
                        {
                            "event_type": "order-created",
                            "pattern": "ecst",
                            "schema_version": "0.1.0",
                            "envelope_fields": [
                                "event_id",
                                "event_type",
                                "schema_version",
                                "occurred_at",
                                "correlation_id",
                            ],
                            "payload_fields": ["order_id", "status"],
                        }
                    ]
                },
            )
            _write_text(
                green_repo / "src" / "clean_edge.py",
                """
                from dataclasses import dataclass

                @dataclass
                class EventStore:
                    uri: str

                @dataclass
                class EventRouter:
                    routes: dict

                @dataclass
                class EventDispatcher:
                    handlers: list

                class CatalogReadModel:
                    def __init__(self, db):
                        self._db = db

                    def _format_row(self, row: dict) -> dict:
                        merged = dict(row)
                        merged.update({"formatted": True})
                        return merged

                    def find_catalog_items(self, category: str) -> list:
                        rows = self._db.execute(
                            "SELECT id, created_at, updated_at, deleted_at FROM items WHERE category = ?",
                            (category,),
                        )
                        return [self._format_row(r) for r in rows]
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(green_repo), "--strict", "--json"]
            )
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

            # Direct single-file catalog positional argument passes cleanly.
            rc_cat, rep_cat, out_cat, err_cat = _run_cli(
                [str(green_repo / "event_catalog.json"), "--strict", "--json"]
            )
            self.assertEqual(rc_cat, 0, out_cat + err_cat)
            self._assert_green(rc_cat, rep_cat)


class TestEventArchitectureDiffOnlyAndFailClosed(_EventArchitectureAssertionMixin):
    """Tests --diff-only, --changed-files, single-file mode, and exit-2 fail-closed behavior."""

    def test_diff_only_hunk_intersection_untracked_single_file_and_zero_commit(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "git_repo"
            repo.mkdir()
            _init_git_repo(repo)

            # Baseline commit containing pre-existing brownfield EVT04 debt.
            _write_json(repo / "event_catalog.json", _sample_catalog())
            _write_text(
                repo / "src" / "untouched_debt.py",
                """
                import time

                def apply_legacy(state: dict, event: dict) -> dict:
                    return {"ts": time.time()}
                """,
            )
            _write_text(
                repo / "src" / "spanned.py",
                """
                import time

                def apply_old(state: dict, event: dict) -> dict:
                    return {"ts": time.time()}

                def apply_new(state: dict, event: dict) -> dict:
                    return dict(state)
                """,
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Touch only apply_new in spanned.py + add untracked bad file + SKIP_DIRS file.
            _write_text(
                repo / "src" / "spanned.py",
                """
                import time

                def apply_old(state: dict, event: dict) -> dict:
                    return {"ts": time.time()}

                def apply_new(state: dict, event: dict) -> dict:
                    return {"now": time.time()}
                """,
            )
            _write_text(
                repo / "src" / "untracked_bad.py",
                """
                from dataclasses import dataclass

                @dataclass
                class OrderCancelledEvent:
                    order_id: str
                """,
            )
            _write_text(
                repo / "node_modules" / "ignored_bad.py",
                """
                import time

                def apply_ignored(state: dict, event: dict) -> dict:
                    return {"ts": time.time()}
                """,
            )

            rc, rep, out, err = _run_cli([str(repo), "--diff-only", "--json"])
            self.assertEqual(rc, 1, out + err)
            assert rep is not None
            self.assertTrue(rep["diff_only"])
            paths = " ".join(f["path"] for f in rep["findings"])
            self.assertNotIn("untouched_debt.py", paths)
            self.assertNotIn("node_modules", paths)
            spanned_hits = [f for f in rep["findings"] if "spanned.py" in f["path"]]
            self.assertEqual(len(spanned_hits), 1)
            self.assertEqual(spanned_hits[0]["code"], "EVT04")
            self.assertIn("untracked_bad.py", paths)

            # Single-file target under --diff-only inside git repo (must not fail git -C <file>).
            rc_sf, rep_sf, out_sf, err_sf = _run_cli(
                [str(repo / "src" / "spanned.py"), "--diff-only", "--json"]
            )
            self.assertEqual(rc_sf, 1, out_sf + err_sf)
            sf_hits = self._assert_red(rc_sf, rep_sf, "EVT04", "W3-MonolithLifecycle")
            self.assertEqual(len(sf_hits), 1)

            # Zero-commit git repo fallback.
            zrepo = root / "zero_repo"
            zrepo.mkdir()
            _init_git_repo(zrepo)
            _write_text(
                zrepo / "src" / "staged_bad.py",
                """
                import uuid

                def reduce_orders(state: dict, event: dict) -> dict:
                    return {"id": str(uuid.uuid4())}
                """,
            )
            _git(zrepo, "add", "src/staged_bad.py")
            rc_z, rep_z, _, _ = _run_cli([str(zrepo), "--diff-only", "--json"])
            self._assert_red(rc_z, rep_z, "EVT04", "W3-MonolithLifecycle")

            # Catalog checks stay active under --diff-only even when event_catalog.json is untouched,
            # AND git mv renamed file + explicit valid --base-ref HEAD~1 work cleanly.
            crepo = root / "cat_diff_repo"
            crepo.mkdir()
            _init_git_repo(crepo)
            bad_cat = _sample_catalog()
            bad_cat["envelope_fields"] = ["event_id"]
            _write_json(crepo / "event_catalog.json", bad_cat)
            _write_text(
                crepo / "src" / "mover.py",
                """
                from dataclasses import dataclass

                @dataclass
                class MovedOrderEvent:
                    order_id: str
                """,
            )
            _git(crepo, "add", "-A")
            _git(crepo, "commit", "-m", "commit1")
            _git(crepo, "mv", "src/mover.py", "src/moved_event.py")
            _git(crepo, "commit", "-m", "commit2")

            rc_mv, rep_mv, out_mv, err_mv = _run_cli(
                [str(crepo), "--diff-only", "--base-ref", "HEAD~1", "--json"]
            )
            self.assertEqual(rc_mv, 1, out_mv + err_mv)
            assert rep_mv is not None
            mv_codes = {f["code"] for f in rep_mv["findings"]}
            self.assertIn("EVT01", mv_codes)
            self.assertIn("EVT02", mv_codes)
            self.assertTrue(
                any("moved_event.py" in f["path"] for f in rep_mv["findings"])
            )

    def test_changed_files_and_fail_closed_exit_2_matrix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            _write_text(repo / "src" / "clean.py", "def pure(x):\n    return x\n")
            _write_text(
                repo / "src" / "bad_ignored.py",
                """
                import time

                def apply_bad(state, event):
                    return time.time()
                """,
            )
            outside = _write_text(root / "outside.py", "def out():\n    return 1\n")

            # Valid --changed-files scopes cleanly to clean.py (ignoring bad_ignored.py).
            rc_cf, rep_cf, _, _ = _run_cli(
                [str(repo), "--changed-files", "src/clean.py", "--strict", "--json"]
            )
            self._assert_green(rc_cf, rep_cf)
            assert rep_cf is not None
            self.assertTrue(rep_cf["diff_only"])

            # Invalid/escaping --changed-files -> exit 2.
            for bad_cf in (
                "",
                "   ",
                "src/missing.py",
                str(repo / "src"),
                "../outside.py",
                str(outside),
            ):
                rc, rep, out, err = _run_cli(
                    [str(repo), "--changed-files", bad_cf, "--json"]
                )
                self._assert_fatal_error(rc, rep, out, err)

            (repo / "src" / "bad_ignored.py").unlink()

            # 1) JSON-aware CLI usage error -> exit 2.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal_error(
                rc_u, rep_u, out_u, err_u, expected_error="CLI_USAGE_ERROR"
            )

            # 2) Non-git temp dir with --diff-only -> exit 2 (NOT_A_GIT_REPO) in JSON & text mode.
            rc_ng, rep_ng, out_ng, err_ng = _run_cli([str(repo), "--diff-only", "--json"])
            self._assert_fatal_error(
                rc_ng, rep_ng, out_ng, err_ng, expected_error="NOT_A_GIT_REPO"
            )
            rc_ng_txt, _, out_ng_txt, err_ng_txt = _run_cli([str(repo), "--diff-only"])
            self.assertEqual(rc_ng_txt, 2)
            self.assertNotIn("Traceback", out_ng_txt + err_ng_txt)
            self.assertTrue((out_ng_txt + err_ng_txt).strip())

            # 3) Invalid --base-ref in git repo -> exit 2.
            grepo = root / "grepo"
            grepo.mkdir()
            _init_git_repo(grepo)
            _write_text(grepo / "app.py", "def ok():\n    return 1\n")
            _git(grepo, "add", "-A")
            _git(grepo, "commit", "-m", "init")
            rc_ref, rep_ref, out_ref, err_ref = _run_cli(
                [
                    str(grepo),
                    "--diff-only",
                    "--base-ref",
                    "no-such-ref-999",
                    "--json",
                ]
            )
            self._assert_fatal_error(
                rc_ref, rep_ref, out_ref, err_ref, expected_error="INVALID_BASE_REF"
            )

            # 4) Missing positional path, missing explicit --catalog, and directory --catalog -> exit 2.
            for args in (
                [str(root / "does_not_exist"), "--json"],
                [str(repo), "--catalog", str(root / "missing_catalog.json"), "--json"],
                [str(repo), "--catalog", str(repo / "src"), "--json"],
            ):
                rc_m, rep_m, out_m, err_m = _run_cli(args)
                self._assert_fatal_error(rc_m, rep_m, out_m, err_m)

            # Non-UTF-8 catalog -> READ_ERROR exit 2.
            bad_utf8_cat = root / "bad_utf8_catalog.json"
            bad_utf8_cat.write_bytes(b"\xff\xfe{}")
            rc_uc, rep_uc, out_uc, err_uc = _run_cli(
                [str(repo), "--catalog", str(bad_utf8_cat), "--json"]
            )
            self._assert_fatal_error(
                rc_uc, rep_uc, out_uc, err_uc, expected_error="READ_ERROR"
            )

            # 5) Strict RFC-8259 NaN / Infinity / malformed JSON -> exit 2 (INVALID_JSON).
            for idx, raw_json in enumerate(
                (
                    '{"events": [{"schema_version": NaN}]}',
                    '{"events": [{"schema_version": Infinity}]}',
                    '{"events": [{"schema_version": -Infinity}]}',
                    '{"events": [unterminated',
                )
            ):
                bad_cat = _write_text(root / f"bad_json_{idx}.json", raw_json)
                rc_j, rep_j, out_j, err_j = _run_cli(
                    [str(repo), "--catalog", str(bad_cat), "--json"]
                )
                self._assert_fatal_error(
                    rc_j, rep_j, out_j, err_j, expected_error="INVALID_JSON"
                )

            # 6) Malformed manifest containers -> exit 2 (INVALID_MANIFEST).
            for idx, raw_manifest in enumerate(
                (
                    "[1, 2, 3]",
                    '{"events": "not-a-list"}',
                    '{"events": ["not-an-object"]}',
                    '{"envelope_fields": "not-a-list"}',
                    '{"temporal_models": {"bad": true}}',
                    '{"temporal_models": [123]}',
                )
            ):
                bad_m = _write_text(root / f"bad_manifest_{idx}.json", raw_manifest)
                rc_im, rep_im, out_im, err_im = _run_cli(
                    [str(repo), "--catalog", str(bad_m), "--json"]
                )
                self._assert_fatal_error(
                    rc_im, rep_im, out_im, err_im, expected_error="INVALID_MANIFEST"
                )

            # 7) Python SYNTAX_ERROR and non-UTF-8 READ_ERROR -> exit 2.
            r_syn = root / "r_syn"
            _write_text(r_syn / "broken.py", "def broken(:\n    pass\n")
            rc_syn, rep_syn, out_syn, err_syn = _run_cli([str(r_syn), "--json"])
            self._assert_fatal_error(
                rc_syn, rep_syn, out_syn, err_syn, expected_error="SYNTAX_ERROR"
            )

            r_bin = root / "r_bin"
            r_bin.mkdir()
            (r_bin / "binary.py").write_bytes(b"\xff\xfe\x00def x(): pass\n")
            rc_bin, rep_bin, out_bin, err_bin = _run_cli([str(r_bin), "--json"])
            self._assert_fatal_error(
                rc_bin, rep_bin, out_bin, err_bin, expected_error="READ_ERROR"
            )

            # 8) Symlink escapes: auto-discovered catalog & explicit --catalog symlink -> SYMLINK_ESCAPE,
            # while escaping .py symlink inside tree walk is skipped safely.
            ext_catalog = _write_json(root / "ext_catalog.json", _sample_catalog())

            r_auto_sym = root / "r_auto_sym"
            _write_text(r_auto_sym / "ok.py", "def ok():\n    return 1\n")
            os.symlink(ext_catalog, r_auto_sym / "event_catalog.json")
            rc_as, rep_as, out_as, err_as = _run_cli([str(r_auto_sym), "--json"])
            self._assert_fatal_error(
                rc_as, rep_as, out_as, err_as, expected_error="SYMLINK_ESCAPE"
            )

            r_exp_sym = root / "r_exp_sym"
            _write_text(r_exp_sym / "ok.py", "def ok():\n    return 1\n")
            sym_cat = r_exp_sym / "custom_catalog.json"
            os.symlink(ext_catalog, sym_cat)
            rc_es, rep_es, out_es, err_es = _run_cli(
                [str(r_exp_sym), "--catalog", str(sym_cat), "--json"]
            )
            self._assert_fatal_error(
                rc_es, rep_es, out_es, err_es, expected_error="SYMLINK_ESCAPE"
            )

            r_walk_sym = root / "r_walk_sym"
            _write_text(r_walk_sym / "ok.py", "def ok():\n    return 1\n")
            ext_bad_py = _write_text(
                root / "ext_bad.py",
                "import time\ndef apply_ext(s, e):\n    return time.time()\n",
            )
            os.symlink(ext_bad_py, r_walk_sym / "linked_outside.py")
            rc_ws, rep_ws, out_ws, err_ws = _run_cli(
                [str(r_walk_sym), "--strict", "--json"]
            )
            self.assertEqual(rc_ws, 0, out_ws + err_ws)
            self._assert_green(rc_ws, rep_ws)


class TestEventArchitectureR2Regressions(_EventArchitectureAssertionMixin):
    """Permanent R1->R2 class-level Red->Green regressions (M3.1-M3.4)."""

    def test_m3_1_evt03_sql_comments_and_literals_vs_comment_prefixed_writes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: comment-prefixed real SQL writes MUST still be caught by EVT03.
            _write_text(
                repo / "src" / "queries.py",
                """
                def get_order_audit(db_session, order_id: str):
                    db_session.execute(
                        "-- audit cleanup\\nDELETE FROM orders WHERE id = ?",
                        (order_id,),
                    )
                    db_session.execute(
                        "/* touch row */ UPDATE orders SET status = 'archived' WHERE id = ?",
                        (order_id,),
                    )
                    return order_id
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "EVT03", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 2)

            # Green: clean SELECT with SQL comments / string literals mentioning write keywords.
            _write_text(
                repo / "src" / "queries.py",
                """
                def get_order_audit(db_session, order_id: str):
                    return db_session.execute(
                        "SELECT id, 'DELETE FROM archive' AS note "
                        "FROM orders -- UPDATE note\\n"
                        "WHERE id = ? /* DROP TABLE ignored */",
                        (order_id,),
                    )
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m3_2_evt03_python_list_insert_exempt_vs_db_repo_insert_caught(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: DB / repo / collection .insert(...) mutations inside query handlers MUST be caught.
            _write_text(
                repo / "src" / "queries.py",
                """
                class OrderQueryHandler:
                    def __init__(self, db_session, orders_repo):
                        self.db_session = db_session
                        self.orders_repo = orders_repo

                    def get_recent_orders(self, row: dict):
                        self.db_session.insert(row)
                        self.orders_repo.insert(row)
                        return [row]

                def list_items(table, item: dict):
                    table.insert(item)
                    return [item]
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "EVT03", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 3)

            # Green: pure Python list.insert(0, x) on local, param, and helper lists passes cleanly.
            _write_text(
                repo / "src" / "queries.py",
                """
                def _prepend_header(rows: list, header: str) -> list:
                    rows.insert(0, header)
                    return rows

                class OrderQueryHandler:
                    def get_recent_orders(self, extra_items: list) -> list:
                        items = ["order-2", "order-3"]
                        items.insert(0, "order-1")
                        extra_items.insert(0, "summary")
                        return _prepend_header(items, "header")

                def list_items(items: list) -> list:
                    items.insert(0, "first")
                    return items
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m3_3_evt02_noun_first_imperative_verbs_and_evt01_field_default_schema_version(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: Noun-first imperative event verbs in catalog & Python classes (EVT02)
            # plus invalid dataclasses.field(default="v1") schema_version on EventEnvelope (EVT01).
            bad_catalog = _sample_catalog()
            bad_catalog["events"] = [
                {
                    "event_type": "order_create",
                    "pattern": "ecst",
                    "schema_version": "1.0.0",
                    "payload_fields": ["order_id", "total_cents"],
                },
                {
                    "event_type": "billing.order_delete.v1",
                    "pattern": "notification",
                    "schema_version": "1.0.0",
                    "callback_endpoint": "https://billing.example.com/v1/orders",
                },
            ]
            _write_json(repo / "event_catalog.json", bad_catalog)
            _write_text(
                repo / "src" / "events.py",
                """
                from dataclasses import dataclass, field

                @dataclass(frozen=True)
                class BillingEventEnvelope:
                    event_id: str
                    event_type: str
                    occurred_at: str
                    correlation_id: str
                    schema_version: str = field(default="v1")

                @dataclass(frozen=True)
                class OrderCreateEvent:
                    order_id: str

                @dataclass(frozen=True)
                class PaymentProcessEvent:
                    payment_id: str
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            evt01_hits = self._assert_red(rc_red, rep_red, "EVT01", "W1-Contract")
            evt02_hits = self._assert_red(rc_red, rep_red, "EVT02", "W1-Contract")
            self.assertGreaterEqual(len(evt01_hits), 1)
            self.assertGreaterEqual(len(evt02_hits), 4)

            # Green: valid field(default="1.0.0"), past-tense participles, and whole-token guards.
            good_catalog = _sample_catalog()
            good_catalog["events"] = [
                {
                    "event_type": "order_created",
                    "pattern": "ecst",
                    "schema_version": "1.0.0",
                    "payload_fields": ["order_id", "total_cents"],
                },
                {
                    "event_type": "billing.order_deleted.v1",
                    "pattern": "notification",
                    "schema_version": "1.0.0",
                    "callback_endpoint": "https://billing.example.com/v1/orders",
                },
            ]
            _write_json(repo / "event_catalog.json", good_catalog)
            _write_text(
                repo / "src" / "events.py",
                """
                from dataclasses import dataclass, field

                @dataclass(frozen=True)
                class BillingEventEnvelope:
                    event_id: str
                    event_type: str
                    occurred_at: str
                    correlation_id: str
                    schema_version: str = field(default="1.0.0")

                @dataclass(frozen=True)
                class OrderCreatedEvent:
                    order_id: str

                @dataclass(frozen=True)
                class DocumentSignedEvent:
                    document_id: str

                @dataclass(frozen=True)
                class SettingsChangedEvent:
                    tenant_id: str

                @dataclass(frozen=True)
                class PostalAddressChangedEvent:
                    customer_id: str

                @dataclass(frozen=True)
                class RunbookExecutedEvent:
                    runbook_id: str
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m3_4_evt04_env_aiohttp_and_http_client_caught_vs_state_dict_get_clean(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: os.getenv, os.environ[...], aiohttp, and self.http_client.get(...) inside
            # projections/reducers MUST be caught by EVT04.
            _write_text(
                repo / "src" / "projections.py",
                """
                import aiohttp
                import os

                def apply_pricing_event(state: dict, event: dict) -> dict:
                    region = os.getenv("PRICING_REGION", "us")
                    currency = os.environ["DEFAULT_CURRENCY"]
                    return {**state, "region": region, "currency": currency}

                async def project_fx_rates(state: dict, event: dict) -> dict:
                    async with aiohttp.ClientSession() as session:
                        _ = session
                    return state

                class OrderProjection:
                    def __init__(self, http_client):
                        self.http_client = http_client

                    def on_order_placed(self, state: dict, event: dict) -> dict:
                        resp = self.http_client.get("https://rates.example.com/latest")
                        return {**state, "rate": resp}
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "EVT04", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 4)

            # Green: pure dict .get() on state/event dicts inside projections/reducers passes.
            _write_text(
                repo / "src" / "projections.py",
                """
                def apply_pricing_event(state: dict, event: dict) -> dict:
                    total = state.get("total", 0) + event.get("amount", 0)
                    region = event.get("region", state.get("region", "us"))
                    return {**state, "total": total, "region": region}

                class OrderProjection:
                    def on_order_placed(self, state: dict, event: dict) -> dict:
                        count = state.get("count", 0) + 1
                        currency = event.get("currency", "USD")
                        return {**state, "count": count, "currency": currency}
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


class TestEventArchitectureGate2Regressions(_EventArchitectureAssertionMixin):
    """Permanent Gate 2 P0/P1 regression tests (P0-1, P0-2, Shard2 P1-5)."""

    def test_p0_1_non_utf8_git_diff_sibling_and_missing_git_on_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "git_repo"
            repo.mkdir()
            _init_git_repo(repo)

            # Commit a text-like sibling file and a clean Python module.
            sibling = repo / "notes" / "legacy.txt"
            sibling.parent.mkdir(parents=True, exist_ok=True)
            sibling.write_bytes(b"header\nlatin1-before\n")
            _write_text(repo / "src" / "clean.py", "def ok(x):\n    return x\n")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Mutate the tracked sibling with raw non-UTF-8 bytes (no NUL so git emits raw diff lines).
            sibling.write_bytes(b"header\n\xff\xfe\x80\x81\n")
            _write_text(repo / "src" / "clean.py", "def ok(x):\n    return x + 1\n")

            rc_diff, rep_diff, out_diff, err_diff = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self.assertEqual(rc_diff, 0, out_diff + err_diff)
            self.assertNotIn("Traceback", out_diff + err_diff)
            self.assertNotIn("UnicodeDecodeError", out_diff + err_diff)
            self._assert_green(rc_diff, rep_diff)

            # Missing `git` on PATH: --changed-files succeeds (exit 0), --diff-only exits 2 (GIT_DIFF_ERROR).
            empty_bin = root / "empty_bin"
            empty_bin.mkdir()
            no_git_env = {
                k: v for k, v in os.environ.items() if k != "PATH"
            } | {"PATH": str(empty_bin)}

            rc_cf, rep_cf, out_cf, err_cf = _run_cli(
                [str(repo), "--changed-files", "src/clean.py", "--strict", "--json"],
                env=no_git_env,
            )
            self.assertEqual(rc_cf, 0, out_cf + err_cf)
            self._assert_green(rc_cf, rep_cf)

            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [str(repo), "--diff-only", "--json"],
                env=no_git_env,
            )
            self._assert_fatal_error(
                rc_ng, rep_ng, out_ng, err_ng, expected_error="GIT_DIFF_ERROR"
            )

    def test_p0_2_deep_valid_python_asts_no_recursion_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # 1) 1000-branch elif chain
            elif_lines = ["def route_code(code: int) -> int:", "    if code == 0:", "        return 0"]
            for i in range(1, 1000):
                elif_lines.append(f"    elif code == {i}:")
                elif_lines.append(f"        return {i}")
            elif_lines.append("    return -1\n")
            _write_text(repo / "src" / "deep_elif.py", "\n".join(elif_lines))

            # 2) 1000-term + expression
            plus_expr = " + ".join(["x"] * 1000)
            _write_text(
                repo / "src" / "deep_add.py",
                f"def sum_many(x: int) -> int:\n    return {plus_expr}\n",
            )

            # 3) 1000-deep unary ops
            unary_expr = ("not " * 1000) + "flag"
            _write_text(
                repo / "src" / "deep_unary.py",
                f"def invert_many(flag: bool) -> bool:\n    return {unary_expr}\n",
            )

            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self.assertNotIn("Traceback", out + err)
            self.assertNotIn("RecursionError", out + err)
            self._assert_green(rc, rep)

    def test_p1_5_evt03_context_managed_http_clients_writes_caught_vs_readonly_clean(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: context-managed httpx.Client, requests.Session, and aiohttp.ClientSession
            # performing mutating POST/PUT inside query handlers MUST be caught by EVT03.
            _write_text(
                repo / "src" / "queries.py",
                """
                import aiohttp
                import httpx
                import requests

                def get_order_status(order_id: str):
                    with httpx.Client(timeout=5.0) as client:
                        return client.post(
                            f"https://orders.example.com/{order_id}/audit",
                            json={"viewed": True},
                        )

                def list_invoices(account_id: str):
                    with requests.Session() as sess:
                        return sess.put(
                            f"https://billing.example.com/{account_id}",
                            json={"touched": True},
                        )

                async def query_remote_profile(user_id: str):
                    async with aiohttp.ClientSession() as session:
                        return await session.post(
                            f"https://profiles.example.com/{user_id}/hit"
                        )
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "EVT03", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 3)

            # Green: read-only GET / HEAD / OPTIONS via the same context-managed clients pass cleanly.
            _write_text(
                repo / "src" / "queries.py",
                """
                import aiohttp
                import httpx
                import requests

                def get_order_status(order_id: str):
                    with httpx.Client(timeout=5.0) as client:
                        return client.get(f"https://orders.example.com/{order_id}")

                def list_invoices(account_id: str):
                    with requests.Session() as sess:
                        sess.head(f"https://billing.example.com/{account_id}")
                        return sess.options(f"https://billing.example.com/{account_id}")

                async def query_remote_profile(user_id: str):
                    async with aiohttp.ClientSession() as session:
                        return await session.get(
                            f"https://profiles.example.com/{user_id}"
                        )
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


if __name__ == "__main__":
    unittest.main()
