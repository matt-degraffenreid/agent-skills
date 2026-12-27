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
"""Broken-variant Red->Green mutation proofs and CLI tests for check_contracts.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = (
    REPO_ROOT
    / "engineering"
    / "skills"
    / "contract-driven-verification"
    / "scripts"
    / "check_contracts.py"
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
) -> tuple[int, dict[str, object] | None, str, str]:
    """Executes check_contracts.py in a clean python3 -B subprocess."""
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT_PATH), *args],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        check=False,
    )
    parsed: dict[str, object] | None = None
    if "--json" in args and proc.stdout.strip():
        parsed = json.loads(proc.stdout)
    return proc.returncode, parsed, proc.stdout, proc.stderr


def _write_json(path: Path, data: object) -> Path:
    """Writes formatted JSON to a path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def _write_text(path: Path, content: str) -> Path:
    """Writes dedented UTF-8 text to a path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
    return path


def _git(repo: Path, *args: str) -> None:
    """Runs a git command inside a temporary repository."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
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
    _git(repo, "config", "user.name", "Contract Tester")


def _sample_provider_schema(*, allow_additional: bool = False) -> dict[str, object]:
    """Returns a canonical strict provider JSON schema fixture."""
    return {
        "type": "object",
        "required": ["order_id", "amount_cents", "status"],
        "properties": {
            "order_id": {"type": "string"},
            "amount_cents": {"type": "integer"},
            "rate": {"type": "number"},
            "settled": {"type": "boolean"},
            "tier": {"type": "integer", "enum": [1, 2, 3]},
            "status": {"type": "string", "enum": ["pending", "paid", "refunded"]},
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["sku", "qty"],
                    "properties": {
                        "sku": {"type": "string"},
                        "qty": {"type": "integer"},
                    },
                    "additionalProperties": False,
                },
            },
        },
        "additionalProperties": allow_additional,
    }


class TestVerifyParityRules(unittest.TestCase):
    """Red->Green mutation proofs for verify-parity (CDC01, CDC02, CDC03)."""

    def test_cdc01_double_drift_and_bool_int_guard_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            provider = _write_json(
                root / "provider.json", _sample_provider_schema()
            )

            # Red 1: bool passed for integer/number and enum [1, 2, 3], plus missing/extra keys.
            bad_double = _write_json(
                root / "doubles" / "bad.json",
                {
                    "name": "drifted-order",
                    "payload": {
                        "order_id": "ord-1",
                        "amount_cents": True,
                        "rate": False,
                        "tier": True,
                        "invented_key": "ghost",
                        "items": [{"sku": "sku-1", "qty": True}],
                    },
                },
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(provider),
                "--doubles",
                str(bad_double),
                "--json",
            ])
            self.assertEqual(rc, 1)
            assert report is not None
            self.assertFalse(report["passed"])
            findings = report["findings"]
            assert isinstance(findings, list)
            codes = {f["code"] for f in findings}
            self.assertEqual(codes, {"CDC01"})
            self.assertTrue(all(f["wall"] == "W1-Contract" for f in findings))
            self.assertTrue(all(bool(f["instruction"]) for f in findings))
            messages = " ".join(f["message"] for f in findings)
            self.assertIn("amount_cents", messages)
            self.assertIn("rate", messages)
            self.assertIn("tier", messages)
            self.assertIn("status", messages)
            self.assertIn("invented_key", messages)
            self.assertIn("items[0].qty", messages)

            # Green: compliant double passes cleanly.
            good_double = _write_json(
                root / "doubles" / "good.json",
                {
                    "name": "valid-order",
                    "payload": {
                        "order_id": "ord-1",
                        "amount_cents": 2500,
                        "rate": 0.15,
                        "settled": True,
                        "tier": 2,
                        "status": "paid",
                        "items": [{"sku": "sku-1", "qty": 3}],
                    },
                },
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(provider),
                "--doubles",
                str(good_double),
                "--json",
            ])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])
            self.assertEqual(report["error_count"], 0)

    def test_cdc01_bare_payload_and_additional_properties_true(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            open_provider = _write_json(
                root / "provider_open.json",
                _sample_provider_schema(allow_additional=True),
            )
            bare_double = _write_json(
                root / "bare_order.json",
                {
                    "order_id": "ord-2",
                    "amount_cents": 100,
                    "status": "pending",
                    "extra_meta": "allowed-by-open-provider",
                },
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(open_provider),
                "--doubles",
                str(bare_double),
                "--json",
            ])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])

    def test_cdc02_provider_breaking_changes_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            consumer = _write_json(
                root / "consumers" / "billing.json",
                {
                    "consumer": "billing-ui",
                    "required": ["order_id", "amount_cents", "status"],
                    "properties": {
                        "order_id": {"type": "string"},
                        "amount_cents": {"type": "number"},
                        "status": {"type": "string", "enum": ["pending", "paid"]},
                    },
                },
            )

            # Red: provider removes order_id, makes amount_cents optional & string, narrows enum.
            broken_provider = _write_json(
                root / "provider_broken.json",
                {
                    "type": "object",
                    "required": ["status"],
                    "properties": {
                        "id": {"type": "string"},
                        "amount_cents": {"type": "string"},
                        "status": {"type": "string", "enum": ["pending"]},
                    },
                    "additionalProperties": False,
                },
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(broken_provider),
                "--consumers",
                str(consumer),
                "--json",
            ])
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertTrue(findings)
            self.assertTrue(all(f["code"] == "CDC02" for f in findings))
            self.assertTrue(all(f["wall"] == "W1-Contract" for f in findings))
            self.assertTrue(all(bool(f["instruction"]) for f in findings))
            combined = " ".join(f["message"] for f in findings)
            self.assertIn("order_id", combined)
            self.assertIn("amount_cents", combined)
            self.assertIn("status", combined)

            # Green: provider satisfies consumer obligations (integer satisfies number) + adds fields.
            fixed_provider = _write_json(
                root / "provider_fixed.json", _sample_provider_schema()
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(fixed_provider),
                "--consumers",
                str(consumer),
                "--json",
            ])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])
            self.assertEqual(report["error_count"], 0)

    def test_cdc03_tolerant_reader_parity_asymmetry_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Provider strictly sets additionalProperties: false (valid for provider!).
            provider = _write_json(
                root / "provider.json",
                _sample_provider_schema(allow_additional=False),
            )

            # Red 1: intolerant consumer sets additionalProperties: false.
            intolerant_consumer = _write_json(
                root / "consumers" / "intolerant.json",
                {
                    "consumer": "strict-reader",
                    "required": ["order_id", "status"],
                    "properties": {
                        "order_id": {"type": "string"},
                        "status": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(provider),
                "--consumers",
                str(intolerant_consumer),
                "--json",
            ])
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual([f["code"] for f in findings], ["CDC03"])
            self.assertIn("__tolerant_reader_probe__", findings[0]["message"])

            # Red 2: consumer rejects additive probe via maxProperties limit.
            max_props_consumer = _write_json(
                root / "consumers" / "max_props.json",
                {
                    "consumer": "capped-reader",
                    "required": ["order_id", "status"],
                    "properties": {
                        "order_id": {"type": "string"},
                        "status": {"type": "string"},
                    },
                    "maxProperties": 2,
                },
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(provider),
                "--consumers",
                str(max_props_consumer),
                "--json",
            ])
            self.assertEqual(rc, 1)
            assert report is not None
            self.assertEqual([f["code"] for f in report["findings"]], ["CDC03"])

            # Green: tolerant consumer omits additionalProperties (allows additive fields).
            tolerant_consumer = _write_json(
                root / "consumers" / "tolerant.json",
                {
                    "consumer": "tolerant-reader",
                    "required": ["order_id", "status"],
                    "properties": {
                        "order_id": {"type": "string"},
                        "status": {"type": "string"},
                    },
                },
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(provider),
                "--consumers",
                str(tolerant_consumer),
                "--json",
            ])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])

    def test_verify_parity_combined_consumers_and_doubles_directories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            provider = _write_json(
                root / "provider.json", _sample_provider_schema()
            )
            _write_json(
                root / "consumers" / "c1.json",
                {
                    "consumer": "orders-consumer",
                    "required": ["order_id", "amount_cents", "status"],
                    "properties": {
                        "order_id": {"type": "string"},
                        "amount_cents": {"type": "integer"},
                        "status": {"type": "string", "enum": ["pending", "paid"]},
                    },
                },
            )
            _write_json(
                root / "doubles" / "d1.json",
                {
                    "name": "order-double",
                    "payload": {
                        "order_id": "ord-99",
                        "amount_cents": 500,
                        "status": "paid",
                    },
                },
            )
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(provider),
                "--consumers",
                str(root / "consumers"),
                "--doubles",
                str(root / "doubles"),
                "--strict",
                "--json",
            ])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])
            self.assertEqual(report["tool"], "check_contracts")
            self.assertFalse(report["diff_only"])
            self.assertEqual(len(report["checked_files"]), 3)

            # Text mode smoke check (no --json flag).
            rc_txt, _, stdout_txt, stderr_txt = _run_cli([
                "verify-parity",
                "--provider",
                str(provider),
                "--consumers",
                str(root / "consumers"),
                "--doubles",
                str(root / "doubles"),
            ])
            self.assertEqual(rc_txt, 0)
            self.assertIn("check_contracts PASSED", stdout_txt)
            self.assertEqual(stderr_txt, "")


class TestAuditTestsRules(unittest.TestCase):
    """Red->Green AST mutation proofs for audit-tests (CDC03-CDC06)."""

    def test_cdc03_ast_intolerant_reader_without_comments_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            broken = _write_text(
                root / "test_intolerant.py",
                """
                import unittest

                class OrderModel:
                    model_config = ConfigDict(extra="forbid")

                class LegacyModel:
                    class Config:
                        extra = "forbid"

                SCHEMA = {"type": "object", "additionalProperties": False}

                def test_exact_keys():
                    resp = {"order_id": "1", "status": "paid"}
                    assert set(resp.keys()) == {"order_id", "status"}

                class TestExactUnittest(unittest.TestCase):
                    def test_keys(self):
                        payload = {"order_id": "1"}
                        self.assertEqual(payload.keys(), {"order_id"})
                """,
            )
            rc, report, _, _ = _run_cli(["audit-tests", str(broken), "--json"])
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual(len(findings), 5)
            self.assertTrue(all(f["code"] == "CDC03" for f in findings))
            self.assertTrue(all(f["wall"] == "W1-Contract" for f in findings))
            self.assertTrue(all(bool(f["instruction"]) for f in findings))

            fixed = _write_text(
                root / "test_tolerant.py",
                """
                import unittest

                class OrderModel:
                    model_config = ConfigDict(extra="ignore")

                def test_subset_keys():
                    resp = {"order_id": "1", "status": "paid", "new_field": "ok"}
                    assert {"order_id", "status"} <= set(resp.keys())
                    assert resp["order_id"] == "1"

                class TestTolerantUnittest(unittest.TestCase):
                    def test_subset(self):
                        payload = {"order_id": "1", "extra": 2}
                        self.assertTrue({"order_id"}.issubset(payload.keys()))
                """,
            )
            rc, report, _, _ = _run_cli(["audit-tests", str(fixed), "--json"])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])

    def test_cdc03_noteq_assert_not_equal_and_set_diff_guards_red_vs_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            broken = _write_text(
                root / "consumer_parser_intolerant.py",
                """
                import unittest

                EXPECTED_KEYS = {"order_id", "status"}
                ALLOWED_KEYS = {"order_id", "status", "total"}

                def parse_strict_noteq(payload: dict[str, object]) -> dict[str, object]:
                    if set(payload.keys()) != EXPECTED_KEYS:
                        raise ValueError("exact key mismatch")
                    return payload

                def parse_strict_diff_var(payload: dict[str, object]) -> dict[str, object]:
                    extra = set(payload.keys()) - ALLOWED_KEYS
                    if extra:
                        raise ValueError(f"unexpected keys: {extra}")
                    return payload

                def parse_strict_diff_inline(payload: dict[str, object]) -> dict[str, object]:
                    if payload.keys() - EXPECTED_KEYS:
                        raise ValueError("unknown keys")
                    return payload

                def test_strict_assert_not_extra():
                    payload = {"order_id": "1", "status": "paid"}
                    extra = payload.keys() - ALLOWED_KEYS
                    assert not extra

                class TestStrictNoteqUnittest(unittest.TestCase):
                    def test_noteq(self):
                        payload = {"order_id": "1", "status": "paid"}
                        self.assertNotEqual(set(payload.keys()), {"other"})
                """,
            )
            rc, report, _, _ = _run_cli(["audit-tests", str(broken), "--json"])
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual(len(findings), 5)
            self.assertTrue(all(f["code"] == "CDC03" for f in findings))
            self.assertTrue(all(f["wall"] == "W1-Contract" for f in findings))

            # Green: required-key missing checks and subset checks stay strictly GREEN.
            tolerant = _write_text(
                root / "consumer_parser_tolerant.py",
                """
                REQUIRED_KEYS = {"order_id", "status"}

                def parse_tolerant_missing_diff(payload: dict[str, object]) -> tuple[str, str]:
                    missing = REQUIRED_KEYS - set(payload.keys())
                    if missing:
                        raise ValueError(f"missing required keys: {missing}")
                    return str(payload["order_id"]), str(payload["status"])

                def parse_tolerant_issubset(payload: dict[str, object]) -> str:
                    if not REQUIRED_KEYS.issubset(payload.keys()):
                        raise ValueError("missing required keys")
                    return str(payload["order_id"])

                def parse_tolerant_lte(payload: dict[str, object]) -> str:
                    assert REQUIRED_KEYS <= set(payload.keys())
                    return str(payload["status"])
                """,
            )
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(tolerant), "--strict", "--json"]
            )
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])
            self.assertEqual(report["error_count"], 0)

    def test_cdc04_unowned_io_mocks_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            broken = _write_text(
                root / "test_green_fakes.py",
                """
                from unittest.mock import MagicMock, patch
                import httpx
                import requests as req
                from google import genai

                @patch("requests.post")
                def test_patch_requests(mock_post):
                    mock_post.return_value = MagicMock(status_code=200)
                    assert mock_post is not None

                def test_patch_object_and_aliases():
                    with patch.object(httpx.Client, "post", return_value=MagicMock()):
                        assert True
                    with patch.object(req, "get"):
                        assert True
                    with patch.object(genai, "Client"):
                        assert True

                def test_monkeypatch_setattr(monkeypatch):
                    monkeypatch.setattr(req, "post", lambda *a, **k: None)
                    monkeypatch.setattr("urllib.request.urlopen", lambda *a: None)
                    assert True

                def test_boundary_magic_mock():
                    payment_client = MagicMock()
                    api_gateway = MagicMock()
                    assert payment_client is not None and api_gateway is not None
                """,
            )
            rc, report, _, _ = _run_cli(["audit-tests", str(broken), "--json"])
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            codes = [f["code"] for f in findings]
            self.assertEqual(codes.count("CDC04"), 8)
            self.assertTrue(all(f["wall"] == "W5-AgentHarness" for f in findings))
            self.assertTrue(all(bool(f["instruction"]) for f in findings))

            fixed = _write_text(
                root / "test_stateful_fake.py",
                """
                class FakeBillingClient:
                    CONTRACT_SCHEMA = "contracts/provider.json"

                    def __init__(self):
                        self.records = []

                    def charge(self, order_id: str) -> dict[str, object]:
                        rec = {"order_id": order_id, "status": "paid"}
                        self.records.append(rec)
                        return rec

                def test_charge_with_stateful_fake():
                    fake = FakeBillingClient()
                    receipt = fake.charge("ord-10")
                    assert receipt["status"] == "paid"
                    assert len(fake.records) == 1
                """,
            )
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(fixed), "--strict", "--json"]
            )
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])

    def test_cdc04_stdlib_http_client_and_socket_patches_red(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            broken = _write_text(
                root / "test_stdlib_transport_patches.py",
                """
                import http.client as hc
                import socket as sock
                from unittest.mock import patch

                @patch("http.client.HTTPSConnection")
                def test_patch_https_connection(mock_conn):
                    assert mock_conn is not None

                @patch("socket.create_connection")
                def test_patch_socket_connection(mock_create):
                    assert mock_create is not None

                def test_patch_object_aliased_stdlib():
                    with patch.object(hc, "HTTPConnection"):
                        assert True
                    with patch.object(sock, "create_connection"):
                        assert True

                def test_monkeypatch_stdlib(monkeypatch):
                    monkeypatch.setattr(hc, "HTTPSConnection", object)
                    monkeypatch.setattr("socket.create_connection", lambda *a: None)
                    assert True
                """,
            )
            rc, report, _, _ = _run_cli(["audit-tests", str(broken), "--json"])
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual(len(findings), 6)
            self.assertTrue(all(f["code"] == "CDC04" for f in findings))
            self.assertTrue(all(f["wall"] == "W5-AgentHarness" for f in findings))

    def test_cdc05_interaction_only_vs_state_assertions_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            broken = _write_text(
                root / "test_mockist.py",
                """
                import unittest

                def test_only_assert_called_once():
                    spy.dispatch("ord-1")
                    spy.dispatch.assert_called_once()

                class TestMockistCase(unittest.TestCase):
                    def test_only_has_calls(self):
                        self.gateway.submit("ord-1")
                        self.gateway.submit.assert_has_calls([])

                    def test_only_not_called(self):
                        self.gateway.cancel.assert_not_called()
                """,
            )
            rc, report, _, _ = _run_cli(["audit-tests", str(broken), "--json"])
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual(len(findings), 3)
            self.assertTrue(all(f["code"] == "CDC05" for f in findings))
            self.assertTrue(all(f["wall"] == "W5-AgentHarness" for f in findings))

            fixed = _write_text(
                root / "test_classical.py",
                """
                import pytest
                import unittest

                def test_pytest_state_assert():
                    result = {"status": "paid"}
                    spy.dispatch.assert_called_once()
                    assert result["status"] == "paid"

                def test_pytest_raises_assert():
                    spy.dispatch.assert_not_called()
                    with pytest.raises(ValueError):
                        raise ValueError("invalid")

                class TestUnittestState(unittest.TestCase):
                    def test_self_assert_equal(self):
                        self.gateway.submit.assert_called_once()
                        self.assertEqual("paid", "paid")
                """,
            )
            rc, report, _, _ = _run_cli(["audit-tests", str(fixed), "--json"])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])

    def test_cdc06_unbound_external_double_and_local_utility_exemption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            broken = _write_text(
                root / "doubles.py",
                """
                class FakePaymentClient:
                    def charge(self, amount: int) -> dict[str, object]:
                        return {"amount": amount, "status": "paid"}

                class FakeClock:
                    def __init__(self, ticks: int = 0):
                        self.ticks = ticks

                    def now(self) -> int:
                        return self.ticks

                class StubRng:
                    def randint(self, a: int, b: int) -> int:
                        return a
                """,
            )
            # Without --strict: WARNING only -> exit 0, warning_count == 1 (only FakePaymentClient).
            rc, report, _, _ = _run_cli(["audit-tests", str(broken), "--json"])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])
            self.assertEqual(report["warning_count"], 1)
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual(findings[0]["code"], "CDC06")
            self.assertEqual(findings[0]["severity"], "WARNING")
            self.assertIn("FakePaymentClient", findings[0]["message"])

            # With --strict: promoted to ERROR -> exit 1.
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(broken), "--strict", "--json"]
            )
            self.assertEqual(rc, 1)
            assert report is not None
            self.assertEqual(report["error_count"], 1)
            self.assertEqual(report["findings"][0]["severity"], "ERROR")

            # Green: bound external doubles + exempted FakeClock/StubRng pass --strict.
            fixed = _write_text(
                root / "doubles_bound.py",
                """
                class FakePaymentClient:
                    CONTRACT_SCHEMA = "contracts/provider.json"

                    def charge(self, amount: int) -> dict[str, object]:
                        return {"amount": amount, "status": "paid"}

                class StubBillingGateway:
                    contract_ref = "contracts/provider.json"

                    def send(self, payload: dict[str, object]) -> dict[str, object]:
                        return payload

                class FakeOrderApi:
                    \"\"\"Stateful double bound to Contract: contracts/provider.json.\"\"\"

                    def fetch(self, order_id: str) -> dict[str, object]:
                        return {"order_id": order_id}

                class FakeClock:
                    def now(self) -> int:
                        return 100

                class StubRng:
                    def randint(self, low: int, high: int) -> int:
                        return low
                """,
            )
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(fixed), "--strict", "--json"]
            )
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])
            self.assertEqual(report["warning_count"], 0)

    def test_cdc06_private_and_suffix_doubles_red_vs_local_helpers_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            broken = _write_text(
                root / "doubles_variants.py",
                """
                class _FakePaymentClient:
                    def charge(self, amount: int) -> dict[str, object]:
                        return {"amount": amount, "status": "paid"}

                class CatalogClientStub:
                    def fetch(self, item_id: str) -> dict[str, object]:
                        return {"item_id": item_id}

                class PaymentGatewayFake:
                    def send(self, payload: dict[str, object]) -> dict[str, object]:
                        return payload

                class _FakeClock:
                    def now(self) -> int:
                        return 0

                class ClockFake:
                    def now(self) -> int:
                        return 1

                class SeededRngStub:
                    def randint(self, a: int, b: int) -> int:
                        return a
                """,
            )
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(broken), "--strict", "--json"]
            )
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual(len(findings), 3)
            self.assertTrue(all(f["code"] == "CDC06" for f in findings))
            flagged = " ".join(f["message"] for f in findings)
            self.assertIn("_FakePaymentClient", flagged)
            self.assertIn("CatalogClientStub", flagged)
            self.assertIn("PaymentGatewayFake", flagged)
            self.assertNotIn("Clock", flagged)
            self.assertNotIn("Rng", flagged)

            # Green: binding external variants leaves only exempted local helpers clean.
            fixed = _write_text(
                root / "doubles_variants_bound.py",
                """
                class _FakePaymentClient:
                    CONTRACT_SCHEMA = "contracts/provider.json"

                    def charge(self, amount: int) -> dict[str, object]:
                        return {"amount": amount, "status": "paid"}

                class CatalogClientStub:
                    contract_ref = "contracts/catalog.json"

                    def fetch(self, item_id: str) -> dict[str, object]:
                        return {"item_id": item_id}

                class PaymentGatewayFake:
                    \"\"\"Contract: contracts/payment.json\"\"\"

                    def send(self, payload: dict[str, object]) -> dict[str, object]:
                        return payload

                class _FakeClock:
                    def now(self) -> int:
                        return 0

                class ClockFake:
                    def now(self) -> int:
                        return 1

                class SeededRngStub:
                    def randint(self, a: int, b: int) -> int:
                        return a
                """,
            )
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(fixed), "--strict", "--json"]
            )
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])
            self.assertEqual(report["warning_count"], 0)


class TestDiffOnlyAndFailClosed(unittest.TestCase):
    """Tests --diff-only (tracked, untracked, span overlap, non-git) and exit-2 errors."""

    def test_diff_only_tracked_untracked_and_cdc05_span_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            tests_dir = repo / "tests"

            # Baseline commit: one legacy file with pre-existing CDC04, one clean test with state assert.
            _write_text(
                tests_dir / "test_legacy.py",
                """
                from unittest.mock import patch

                @patch("requests.get")
                def test_old_violation(mock_get):
                    assert mock_get is not None
                """,
            )
            target_file = _write_text(
                tests_dir / "test_checkout.py",
                """
                import unittest

                class TestCheckout(unittest.TestCase):
                    def test_submit(self):
                        result = {"status": "paid"}
                        self.gateway.charge.assert_called_once()
                        self.assertEqual(result["status"], "paid")
                """,
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline")

            # 1. Clean working tree -> --diff-only skips untouched legacy violation (Green).
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(tests_dir), "--diff-only", "--json"]
            )
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])
            self.assertTrue(report["diff_only"])
            self.assertEqual(report["checked_files"], [])

            # 2. Deleting `self.assertEqual` inside `test_submit` body triggers CDC05 via span overlap!
            _write_text(
                target_file,
                """
                import unittest

                class TestCheckout(unittest.TestCase):
                    def test_submit(self):
                        result = {"status": "paid"}
                        self.gateway.charge.assert_called_once()
                """,
            )
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(tests_dir), "--diff-only", "--json"]
            )
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual([f["code"] for f in findings], ["CDC05"])
            self.assertIn("test_checkout.py", findings[0]["path"])

            # Restore test_checkout.py and add an untracked file with a CDC04 violation.
            _git(repo, "checkout", "--", "tests/test_checkout.py")
            _write_text(
                tests_dir / "test_new_untracked.py",
                """
                from unittest.mock import MagicMock

                def test_untracked_green_fake():
                    client = MagicMock()
                    assert client is not None
                """,
            )
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(tests_dir), "--diff-only", "--json"]
            )
            self.assertEqual(rc, 1)
            assert report is not None
            findings = report["findings"]
            assert isinstance(findings, list)
            self.assertEqual([f["code"] for f in findings], ["CDC04"])
            self.assertIn("test_new_untracked.py", findings[0]["path"])

    def test_diff_only_non_git_exits_2_and_changed_files_works(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = _write_text(
                root / "test_bad.py",
                """
                from unittest.mock import MagicMock

                def test_bad():
                    gateway = MagicMock()
                    assert gateway is not None
                """,
            )
            good = _write_text(
                root / "test_good.py",
                """
                def test_good():
                    assert 2 + 2 == 4
                """,
            )
            # Non-git --diff-only without --changed-files MUST fail closed with exit 2.
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(root), "--diff-only", "--json"]
            )
            self.assertEqual(rc, 2)
            assert report is not None
            self.assertFalse(report["passed"])
            self.assertEqual(report["error"], "NOT_A_GIT_REPO")
            self.assertTrue(bool(report["instruction"]))

            # Explicit --changed-files works outside git.
            rc, report, _, _ = _run_cli([
                "audit-tests",
                str(root),
                "--diff-only",
                "--changed-files",
                str(good),
                "--json",
            ])
            self.assertEqual(rc, 0)
            assert report is not None
            self.assertTrue(report["passed"])

            rc, report, _, _ = _run_cli([
                "audit-tests",
                str(root),
                "--diff-only",
                "--changed-files",
                str(bad),
                "--json",
            ])
            self.assertEqual(rc, 1)
            assert report is not None
            self.assertEqual([f["code"] for f in report["findings"]], ["CDC04"])

    def test_exit_2_fail_closed_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            provider = _write_json(
                root / "provider.json", _sample_provider_schema()
            )
            malformed = _write_text(root / "bad.json", "{not valid json")
            bad_py = _write_text(root / "test_syntax.py", "def broken(:\n    pass\n")

            # 1. verify-parity omitting BOTH --consumers and --doubles -> exit 2.
            rc, report, _, _ = _run_cli(
                ["verify-parity", "--provider", str(provider), "--json"]
            )
            self.assertEqual(rc, 2)
            assert report is not None
            self.assertFalse(report["passed"])
            self.assertEqual(report["error"], "MISSING_VERIFICATION_TARGET")
            self.assertTrue(bool(report["instruction"]))

            # 2. verify-parity with malformed JSON -> exit 2.
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(malformed),
                "--doubles",
                str(provider),
                "--json",
            ])
            self.assertEqual(rc, 2)
            assert report is not None
            self.assertEqual(report["error"], "INVALID_JSON")

            # 3. verify-parity with missing path -> exit 2.
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(root / "missing.json"),
                "--doubles",
                str(provider),
                "--json",
            ])
            self.assertEqual(rc, 2)
            assert report is not None
            self.assertEqual(report["error"], "MISSING_PATH")

            # 4. verify-parity rejects --diff-only (usage error -> exit 2 with JSON).
            rc, report, _, _ = _run_cli([
                "verify-parity",
                "--provider",
                str(provider),
                "--doubles",
                str(provider),
                "--diff-only",
                "--json",
            ])
            self.assertEqual(rc, 2)
            assert report is not None
            self.assertFalse(report["passed"])
            self.assertEqual(report["error"], "CLI_USAGE_ERROR")
            self.assertTrue(bool(report["instruction"]))

            # 5. Argparse missing required --provider with --json -> exit 2 JSON.
            rc, report, _, _ = _run_cli(["verify-parity", "--json"])
            self.assertEqual(rc, 2)
            assert report is not None
            self.assertEqual(report["error"], "CLI_USAGE_ERROR")

            # 6. audit-tests on missing path and syntax error -> exit 2.
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(root / "nope.py"), "--json"]
            )
            self.assertEqual(rc, 2)
            assert report is not None
            self.assertEqual(report["error"], "MISSING_PATH")

            rc, report, _, _ = _run_cli(
                ["audit-tests", str(bad_py), "--json"]
            )
            self.assertEqual(rc, 2)
            assert report is not None
            self.assertEqual(report["error"], "SYNTAX_ERROR")

            # 7. Non-JSON exit-2 error writes structured text to stderr.
            rc_txt, _, stdout_txt, stderr_txt = _run_cli(
                ["verify-parity", "--provider", str(provider)]
            )
            self.assertEqual(rc_txt, 2)
            self.assertEqual(stdout_txt, "")
            self.assertIn("MISSING_VERIFICATION_TARGET", stderr_txt)

    def test_diff_only_zero_commit_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            tests_dir = repo / "tests"
            _write_text(
                tests_dir / "test_staged.py",
                """
                from unittest.mock import patch

                @patch("httpx.post")
                def test_staged_mock(mock_post):
                    assert mock_post is not None
                """,
            )
            _git(repo, "add", "tests/test_staged.py")
            rc, report, _, _ = _run_cli(
                ["audit-tests", str(tests_dir), "--diff-only", "--json"]
            )
            self.assertEqual(rc, 1)
            assert report is not None
            self.assertEqual([f["code"] for f in report["findings"]], ["CDC04"])

    def test_regression_non_utf8_and_nonfinite_json_fail_closed(self) -> None:
        """Non-UTF-8 .py/.json inputs and JSON NaN/Infinity fail closed with exit 2."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            provider = _write_json(
                root / "provider.json",
                {
                    "type": "object",
                    "required": ["score"],
                    "properties": {"score": {"type": "number"}},
                },
            )

            # 1. Non-UTF-8 Python test file -> exit 2 JSON, zero traceback.
            bad_py = root / "test_bin.py"
            bad_py.write_bytes(b"\xff\xfe\x00def test_x(): pass\n")
            rc_py, rep_py, out_py, err_py = _run_cli(
                ["audit-tests", str(bad_py), "--json"]
            )
            self.assertEqual(rc_py, 2, out_py + err_py)
            self.assertNotIn("Traceback", out_py + err_py)
            assert rep_py is not None
            self.assertFalse(rep_py["passed"])
            self.assertTrue(bool(rep_py.get("error")))

            # 2. Non-UTF-8 provider/double JSON -> exit 2 JSON, zero traceback.
            bad_json = root / "bad.json"
            bad_json.write_bytes(b"\xff\xfe\x00")
            for args in (
                ["verify-parity", "--provider", str(bad_json), "--doubles", str(provider), "--json"],
                ["verify-parity", "--provider", str(provider), "--doubles", str(bad_json), "--json"],
            ):
                rc_j, rep_j, out_j, err_j = _run_cli(args)
                self.assertEqual(rc_j, 2, out_j + err_j)
                self.assertNotIn("Traceback", out_j + err_j)
                assert rep_j is not None
                self.assertFalse(rep_j["passed"])
                self.assertTrue(bool(rep_j.get("error")))

            # 3. Non-standard JSON NaN / Infinity in test double must exit 2 (never pass).
            for token in ("NaN", "Infinity"):
                dbl = root / f"double_{token}.json"
                dbl.write_text(
                    f'{{"name": "d1", "payload": {{"score": {token}}}}}',
                    encoding="utf-8",
                )
                rc_nf, rep_nf, out_nf, err_nf = _run_cli([
                    "verify-parity",
                    "--provider",
                    str(provider),
                    "--doubles",
                    str(dbl),
                    "--json",
                ])
                self.assertEqual(rc_nf, 2, out_nf + err_nf)
                self.assertNotIn("Traceback", out_nf + err_nf)
                assert rep_nf is not None
                self.assertFalse(rep_nf["passed"])

    def test_regression_deep_schema_and_deep_ast_no_recursion_error(self) -> None:
        """Deeply nested JSON schemas and chained attributes must not raise RecursionError."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Deeply nested JSON schema must fail closed or validate cleanly without traceback.
            deep_schema = root / "deep_schema.json"
            deep_schema.write_text(
                '{"type":"object","properties":{"a":' * 1200
                + '{"type":"string"}'
                + "}}" * 1200,
                encoding="utf-8",
            )
            dbl = _write_json(root / "dbl.json", {"id": "1"})
            rc_s, rep_s, out_s, err_s = _run_cli([
                "verify-parity",
                "--provider",
                str(deep_schema),
                "--doubles",
                str(dbl),
                "--json",
            ])
            self.assertIn(rc_s, (1, 2), out_s + err_s)
            self.assertNotIn("Traceback", out_s + err_s)
            assert rep_s is not None
            self.assertFalse(rep_s["passed"])

            # 2. Valid deeply chained attribute expression must not crash audit-tests.
            deep_py = root / "test_deep_attr.py"
            deep_py.write_text(
                "def test_ok():\n    x" + ".a" * 1500 + "()\n    assert True\n",
                encoding="utf-8",
            )
            rc_a, rep_a, out_a, err_a = _run_cli(
                ["audit-tests", str(deep_py), "--json"]
            )
            self.assertEqual(rc_a, 0, out_a + err_a)
            self.assertNotIn("Traceback", out_a + err_a)
            assert rep_a is not None
            self.assertTrue(rep_a["passed"])

    def test_regression_diff_only_nonascii_and_zero_commit_unstaged(self) -> None:
        """--diff-only handles non-ASCII test filenames and unstaged edits in 0-commit repos."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Non-ASCII filename (requires core.quotepath=false in git diff).
            na_repo = root / "nonascii"
            na_repo.mkdir()
            _init_git_repo(na_repo)
            f_na = _write_text(na_repo / "test_café.py", "def test_ok():\n    assert True\n")
            _git(na_repo, "add", "-A")
            _git(na_repo, "commit", "-m", "baseline")
            _write_text(
                f_na,
                """
                from unittest.mock import patch

                @patch("requests.get")
                def test_bad(mock_get):
                    assert mock_get is not None
                """,
            )
            rc_na, rep_na, out_na, err_na = _run_cli(
                ["audit-tests", str(na_repo), "--diff-only", "--json"]
            )
            self.assertEqual(rc_na, 1, out_na + err_na)
            assert rep_na is not None
            self.assertIn("test_café.py", rep_na["checked_files"])
            self.assertIn("CDC04", [f["code"] for f in rep_na["findings"]])

            # 2. 0-commit repo: staged clean file followed by unstaged buggy edit.
            z_repo = root / "zero_unstaged"
            z_repo.mkdir()
            _init_git_repo(z_repo)
            f_z = _write_text(z_repo / "test_zero.py", "def test_ok():\n    assert True\n")
            _git(z_repo, "add", "test_zero.py")
            _write_text(
                f_z,
                """
                def test_ok():
                    assert True

                def test_unstaged_bad():
                    from unittest.mock import MagicMock
                    client = MagicMock()
                    assert client is not None
                """,
            )
            rc_z, rep_z, out_z, err_z = _run_cli(
                ["audit-tests", str(z_repo), "--diff-only", "--json"]
            )
            self.assertEqual(rc_z, 1, out_z + err_z)
            assert rep_z is not None
            self.assertIn("CDC04", [f["code"] for f in rep_z["findings"]])

    def test_changed_files_fail_closed_empty_missing_and_out_of_scope(self) -> None:
        """--changed-files fails closed (exit 2) on empty, missing, or escaping paths."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_dir = root / "tests"
            outside = _write_text(
                root / "outside.py",
                "def test_outside():\n    assert True\n",
            )
            good = _write_text(
                target_dir / "test_good.py",
                "def test_ok():\n    assert True\n",
            )
            bad = _write_text(
                target_dir / "test_bad.py",
                """
                from unittest.mock import MagicMock

                def test_bad():
                    client = MagicMock()
                    assert client is not None
                """,
            )

            # 1. Empty / whitespace / trailing comma --changed-files (with and without --diff-only) -> exit 2.
            for bad_csv in ("", "   ", "test_good.py,"):
                for extra_flags in (["--diff-only"], []):
                    rc, rep, out, err = _run_cli([
                        "audit-tests",
                        str(target_dir),
                        *extra_flags,
                        "--changed-files",
                        bad_csv,
                        "--json",
                    ])
                    self.assertEqual(rc, 2, out + err)
                    assert rep is not None
                    self.assertFalse(rep["passed"])
                    self.assertEqual(rep["error"], "INVALID_CHANGED_FILES")

            # 2. Nonexistent file -> exit 2 (with and without --diff-only).
            for extra_flags in (["--diff-only"], []):
                rc, rep, out, err = _run_cli([
                    "audit-tests",
                    str(target_dir),
                    *extra_flags,
                    "--changed-files",
                    "does_not_exist.py",
                    "--json",
                ])
                self.assertEqual(rc, 2, out + err)
                assert rep is not None
                self.assertEqual(rep["error"], "MISSING_CHANGED_FILE")

            # 3. Path escaping audited target directory -> exit 2 (with and without --diff-only).
            for escape_arg in ("../outside.py", str(outside)):
                for extra_flags in (["--diff-only"], []):
                    rc, rep, out, err = _run_cli([
                        "audit-tests",
                        str(target_dir),
                        *extra_flags,
                        "--changed-files",
                        escape_arg,
                        "--json",
                    ])
                    self.assertEqual(rc, 2, out + err)
                    assert rep is not None
                    self.assertEqual(rep["error"], "CHANGED_FILE_OUT_OF_SCOPE")

            # 4. Valid --changed-files WITHOUT --diff-only is honored (not silently ignored).
            rc_g, rep_g, _, _ = _run_cli([
                "audit-tests",
                str(target_dir),
                "--changed-files",
                str(good),
                "--json",
            ])
            self.assertEqual(rc_g, 0)
            assert rep_g is not None
            self.assertTrue(rep_g["passed"])
            self.assertEqual(rep_g["checked_files"], ["test_good.py"])

            rc_b, rep_b, _, _ = _run_cli([
                "audit-tests",
                str(target_dir),
                "--changed-files",
                str(bad),
                "--json",
            ])
            self.assertEqual(rc_b, 1)
            assert rep_b is not None
            self.assertEqual([f["code"] for f in rep_b["findings"]], ["CDC04"])

    def test_diff_only_spaces_subdir_and_pure_git_mv_rename(self) -> None:
        """--diff-only catches space filenames, git subdirs, and pure 100% git mv renames."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            sub_tests = repo / "pkg" / "tests"

            # Baseline commit: helper with mock outside sub_tests + clean space-named test.
            orig = _write_text(
                repo / "legacy_helper.py",
                """
                from unittest.mock import patch

                @patch("requests.post")
                def test_moved(mock_post):
                    assert mock_post is not None
                """,
            )
            spaced = _write_text(
                sub_tests / "test my billing.py",
                "def test_ok():\n    assert True\n",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # 1. Pure 100% git mv into sub_tests + edit to space-named file.
            _git(repo, "mv", str(orig.relative_to(repo)), "pkg/tests/test_moved.py")
            _write_text(
                spaced,
                """
                from unittest.mock import MagicMock

                def test_spaced_bad():
                    gateway = MagicMock()
                    assert gateway is not None
                """,
            )
            # Also add an untracked file in git subdirectory.
            _write_text(
                sub_tests / "test_untracked_sub.py",
                """
                from unittest.mock import patch

                @patch("socket.create_connection")
                def test_sock(mock_conn):
                    assert mock_conn is not None
                """,
            )

            rc, rep, out, err = _run_cli(
                ["audit-tests", str(sub_tests), "--diff-only", "--json"]
            )
            self.assertEqual(rc, 1, out + err)
            assert rep is not None
            checked = set(rep["checked_files"])
            self.assertIn("test_moved.py", checked)
            self.assertIn("test my billing.py", checked)
            self.assertIn("test_untracked_sub.py", checked)
            self.assertEqual(len(rep["findings"]), 3)
            self.assertTrue(all(f["code"] == "CDC04" for f in rep["findings"]))

    def test_nonfinite_json_in_provider_consumer_and_nul_byte_py(self) -> None:
        """NaN/-Infinity in provider/consumer JSON and NUL bytes in .py exit 2 cleanly."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            valid_provider = _write_json(
                root / "provider.json", _sample_provider_schema()
            )
            bad_provider = _write_text(
                root / "bad_provider.json",
                '{"type": "object", "properties": {"x": {"enum": [-Infinity]}}}',
            )
            bad_consumer = _write_text(
                root / "bad_consumer.json",
                '{"consumer": "c1", "properties": {"x": {"enum": [NaN]}}}',
            )
            for args in (
                ["verify-parity", "--provider", str(bad_provider), "--doubles", str(valid_provider), "--json"],
                ["verify-parity", "--provider", str(valid_provider), "--consumers", str(bad_consumer), "--json"],
            ):
                rc, rep, out, err = _run_cli(args)
                self.assertEqual(rc, 2, out + err)
                self.assertNotIn("Traceback", out + err)
                assert rep is not None
                self.assertEqual(rep["error"], "INVALID_JSON")

            nul_py = root / "test_nul.py"
            nul_py.write_bytes(b"def test_ok():\x00\n    assert True\n")
            rc_n, rep_n, out_n, err_n = _run_cli(
                ["audit-tests", str(nul_py), "--json"]
            )
            self.assertEqual(rc_n, 2, out_n + err_n)
            self.assertNotIn("Traceback", out_n + err_n)
            assert rep_n is not None
            self.assertEqual(rep_n["error"], "SYNTAX_ERROR")


if __name__ == "__main__":
    unittest.main()
