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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_resilience_boundaries.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import time
from typing import Any
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = (
    REPO_ROOT
    / "engineering"
    / "skills"
    / "resilient-integration-patterns"
    / "scripts"
    / "check_resilience_boundaries.py"
)
FINDING_KEYS = frozenset(
    {"severity", "code", "wall", "path", "message", "instruction"}
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_resilience_boundaries.py via python3 -B subprocess."""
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


def _write_text(path: Path, content: str) -> Path:
    """Writes dedented UTF-8 text to path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
    return path


def _write_json(path: Path, payload: object) -> Path:
    """Writes formatted JSON to path, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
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
    """Initializes a self-contained git repository with deterministic identity."""
    _git(repo, "init")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "Test Contributor")


def _clean_manifest() -> dict[str, Any]:
    """Returns a valid, strictly bounded resilience.json manifest."""
    return {
        "domain_paths": ["src/domain"],
        "gateway_paths": ["src/gateways"],
        "service_ownership": {
            "current_service": "orders",
            "owned_tables": ["orders", "order_lines"],
            "foreign_tables": {
                "invoices": "billing",
                "ledger_entries": "accounting",
            },
            "shared_database_services": [
                {"service": "orders", "access": "read_write"},
                {"service": "analytics", "access": "read_replica"},
                {"service": "migrator", "access": "migration_exempt"},
            ],
        },
        "resource_pools": [
            {
                "name": "orders_db_pool",
                "max_connections": 20,
                "acquire_timeout_ms": 1500,
            }
        ],
        "circuit_breakers": [
            {
                "name": "billing_api_breaker",
                "failure_threshold": 5,
                "reset_timeout_seconds": 30,
                "half_open_max_probes": 2,
            }
        ],
    }


class _ResilienceAssertionMixin(unittest.TestCase):
    """Shared contract assertions for check_resilience_boundaries.py JSON reports."""

    def _assert_finding_schema(self, finding: dict[str, Any]) -> None:
        self.assertEqual(frozenset(finding.keys()), FINDING_KEYS)
        for key in FINDING_KEYS:
            self.assertIsInstance(finding[key], str)
            self.assertTrue(finding[key].strip(), f"Empty {key} in {finding}")
        self.assertFalse(
            finding["path"].startswith("/"),
            f"Absolute path leaked in finding: {finding['path']}",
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
        self.assertEqual(report["tool"], "check_resilience_boundaries")
        self.assertFalse(report["passed"])
        self.assertGreaterEqual(report["error_count"], 1)
        self.assertIsInstance(report["checked_files"], list)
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
        self.assertEqual(report["tool"], "check_resilience_boundaries")
        self.assertTrue(report["passed"])
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["warning_count"], 0)
        self.assertEqual(report["findings"], [])
        self.assertIsInstance(report["checked_files"], list)

    def _assert_exit2(
        self,
        rc: int,
        report: dict[str, Any] | None,
        expected_error: str,
        raw_output: str = "",
    ) -> None:
        self.assertEqual(rc, 2, raw_output)
        self.assertNotIn("Traceback", raw_output)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_resilience_boundaries")
        self.assertFalse(report["passed"])
        self.assertEqual(report["error"], expected_error)
        self.assertTrue(str(report.get("message", "")).strip())
        self.assertTrue(str(report.get("instruction", "")).strip())


class TestResilienceRulesRedToGreen(_ResilienceAssertionMixin):
    """Clean fixture + Red->Green mutation proofs and false-positive guards for RES01-RES06."""

    def test_clean_repository_passes_strict_with_zero_errors_and_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "resilience.json", _clean_manifest())
            _write_text(
                repo / "src" / "domain" / "pricing.py",
                """
                from dataclasses import dataclass

                @dataclass(frozen=True)
                class Quote:
                    order_id: str
                    total_cents: int

                def calculate_quote(gateway, order_id: str) -> Quote:
                    rate = gateway.fetch_tax_rate(order_id)
                    return Quote(order_id=order_id, total_cents=int(1000 * rate))
                """,
            )
            _write_text(
                repo / "src" / "gateways" / "billing_gateway.py",
                """
                import logging
                import time
                import httpx
                import requests
                from sqlalchemy import create_engine

                LOGGER = logging.getLogger(__name__)

                class BillingGateway:
                    def __init__(self, breaker):
                        self.breaker = breaker
                        self.client = httpx.Client(timeout=httpx.Timeout(5.0, connect=2.0))
                        self.engine = create_engine(
                            "sqlite:///orders.db", pool_size=10, max_overflow=0
                        )

                    def fetch_tax_rate(self, order_id: str) -> float:
                        for attempt in range(3):
                            if not self.breaker.allow_request():
                                raise RuntimeError("circuit open")
                            try:
                                resp = self.client.get(
                                    f"https://billing.example.com/rates/{order_id}"
                                )
                                return float(resp.json()["rate"])
                            except httpx.HTTPError as exc:
                                LOGGER.warning("billing retry %s: %s", attempt, exc)
                                self.breaker.record_failure()
                                time.sleep(0.1 * (attempt + 1))
                        raise RuntimeError("exhausted retries")

                    def fetch_batch(self, order_ids: list[str]) -> list[int]:
                        statuses = []
                        for item in order_ids:
                            resp = requests.get(
                                f"https://billing.example.com/orders/{item}",
                                timeout=(2.0, 5.0),
                            )
                            statuses.append(resp.status_code)
                        return statuses
                """,
            )
            _write_text(
                repo / "sql" / "orders_query.sql",
                """
                -- Never read FROM invoices directly; use billing API.
                SELECT id, total_cents, 'FROM invoices' AS note
                FROM orders
                JOIN order_lines ON order_lines.order_id = orders.id
                LEFT JOIN invoices_archive ON invoices_archive.order_id = orders.id;
                """,
            )

            rc, report, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self._assert_green(rc, report)
            assert report is not None
            self.assertFalse(report["diff_only"])
            self.assertTrue(any("pricing.py" in p for p in report["checked_files"]))

    def test_res01_missing_or_invalid_timeout_and_valid_variants_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: missing/invalid timeouts across supported remote/process APIs
            # AND an invalid per-call timeout=None overriding a valid httpx.Client timeout.
            _write_text(
                repo / "src" / "gateways" / "remote_calls.py",
                """
                import http.client
                import socket
                import subprocess
                import urllib.request
                import httpx
                import requests

                def bad_calls():
                    requests.get("https://api.example.com/a")
                    requests.post("https://api.example.com/b", timeout=None)
                    requests.put("https://api.example.com/c", timeout=0)
                    requests.delete("https://api.example.com/d", timeout=-5)
                    requests.get("https://api.example.com/e", timeout=True)
                    requests.get("https://api.example.com/f", timeout=(3.0, 0))
                    requests.get("https://api.example.com/g", timeout=float("inf"))
                    httpx.get("https://api.example.com/h", timeout=httpx.Timeout(None))
                    httpx.post("https://api.example.com/i", timeout=httpx.Timeout(0.0))
                    urllib.request.urlopen("https://api.example.com/j")
                    subprocess.run(["/usr/bin/true"], check=True)
                    socket.create_connection(("api.example.com", 443))
                    http.client.HTTPSConnection("api.example.com")

                    client = httpx.Client(timeout=5.0)
                    client.get("https://api.example.com/override", timeout=None)
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "RES01", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 14)

            # Green: finite positive scalars, 2-tuple (connect, read), httpx.Timeout(...),
            # and client-level timeout inheritance on httpx.Client / httpx.AsyncClient.
            _write_text(
                repo / "src" / "gateways" / "remote_calls.py",
                """
                import http.client
                import socket
                import subprocess
                import urllib.request
                import httpx
                import requests

                async def good_calls():
                    requests.get("https://api.example.com/a", timeout=5)
                    requests.post("https://api.example.com/b", timeout=(2.5, 10.0))
                    httpx.get("https://api.example.com/c", timeout=httpx.Timeout(5.0, connect=2.0))
                    urllib.request.urlopen("https://api.example.com/d", timeout=4.0)
                    subprocess.run(["/usr/bin/true"], timeout=10, check=True)
                    socket.create_connection(("api.example.com", 443), timeout=3.0)
                    http.client.HTTPSConnection("api.example.com", timeout=5.0)

                    with httpx.Client(timeout=5.0) as client:
                        client.get("https://api.example.com/inherited")
                        client.post("https://api.example.com/valid-override", timeout=3.0)

                    async with httpx.AsyncClient(timeout=httpx.Timeout(6.0, read=4.0)) as aclient:
                        await aclient.get("https://api.example.com/async-inherited")
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_res02_silent_remote_error_swallowing_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "src" / "gateways" / "silent_fail.py",
                """
                import requests

                def swallow_bare():
                    try:
                        return requests.get("https://api.example.com/1", timeout=3.0)
                    except:
                        pass

                def swallow_broad_return_none(gateway):
                    try:
                        return gateway.fetch_profile("u1")
                    except Exception:
                        return None

                def swallow_tuple_ellipsis(client):
                    try:
                        client.send_event({"ok": 1})
                    except (TimeoutError, ConnectionError):
                        ...

                def swallow_continue_in_loop(ids):
                    out = []
                    for item in ids:
                        try:
                            out.append(
                                requests.get(
                                    f"https://api.example.com/items/{item}", timeout=2.0
                                )
                            )
                        except requests.RequestException:
                            continue
                    return out
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "RES02", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 4)

            # Green: explicit logging, re-raising, circuit-breaker recording, and non-remote parse.
            _write_text(
                repo / "src" / "gateways" / "silent_fail.py",
                """
                import logging
                import requests

                LOGGER = logging.getLogger(__name__)

                def handle_with_log():
                    try:
                        return requests.get("https://api.example.com/1", timeout=3.0)
                    except requests.RequestException as exc:
                        LOGGER.error("remote call failed: %s", exc)
                        return None

                def handle_with_breaker(gateway, breaker):
                    try:
                        return gateway.fetch_profile("u1")
                    except TimeoutError:
                        breaker.record_failure()
                        raise

                def non_remote_parse(raw: str) -> int:
                    try:
                        return int(raw)
                    except ValueError:
                        return 0
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_res03_retry_storm_and_batch_loop_exemption_red_then_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: unbounded while True loop AND tight retry loop with zero backoff/breaker.
            _write_text(
                repo / "src" / "gateways" / "retrying.py",
                """
                import logging
                import requests

                LOGGER = logging.getLogger(__name__)

                def infinite_retry():
                    while True:
                        try:
                            return requests.get("https://api.example.com/health", timeout=2.0)
                        except requests.RequestException as exc:
                            LOGGER.warning("retrying forever: %s", exc)

                def tight_bounded_retry():
                    for attempt in range(5):
                        try:
                            return requests.get("https://api.example.com/order", timeout=2.0)
                        except requests.RequestException as exc:
                            LOGGER.warning("tight retry %s: %s", attempt, exc)
                    raise RuntimeError("failed")
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "RES03", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 2)

            # Green: bounded retry with backoff/jitter, bounded retry with circuit breaker,
            # AND batch loop `for item in items:` exempted from RES03!
            _write_text(
                repo / "src" / "gateways" / "retrying.py",
                """
                import logging
                import random
                import time
                import requests

                LOGGER = logging.getLogger(__name__)

                def retry_with_backoff():
                    for attempt in range(3):
                        try:
                            return requests.get("https://api.example.com/order", timeout=2.0)
                        except requests.RequestException as exc:
                            LOGGER.warning("retry %s: %s", attempt, exc)
                            time.sleep((0.2 * (2 ** attempt)) + random.uniform(0, 0.05))
                    raise RuntimeError("failed")

                def retry_with_breaker(breaker):
                    for attempt in range(3):
                        if not breaker.allow_request():
                            raise RuntimeError("breaker open")
                        try:
                            return requests.get("https://api.example.com/order", timeout=2.0)
                        except requests.RequestException as exc:
                            LOGGER.warning("retry %s: %s", attempt, exc)
                            breaker.record_failure()
                    raise RuntimeError("failed")

                def fetch_batch(items: list[str]) -> list[int]:
                    results = []
                    for item in items:
                        try:
                            resp = requests.get(
                                f"https://api.example.com/items/{item}", timeout=2.0
                            )
                            results.append(resp.status_code)
                        except requests.RequestException as exc:
                            LOGGER.error("item %s failed: %s", item, exc)
                    return results
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_res04_wire_leak_warning_vs_strict_and_single_file_domain_classification(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            domain_file = _write_text(
                repo / "src" / "domain" / "pricing.py",
                """
                import json
                import requests

                def load_price(resp):
                    _ = requests.get("https://pricing.example.com/base", timeout=3.0)
                    raw_val = resp.json()["raw_price_cents"]
                    meta = resp.json().get("currency")
                    parsed = json.loads(resp.text)
                    status = resp.status_code
                    return raw_val, meta, parsed, status
                """,
            )

            # Without --strict: RES04 is WARNING -> exit 0, warning_count >= 1.
            rc_w, rep_w, out_w, err_w = _run_cli([str(repo), "--json"])
            self.assertEqual(rc_w, 0, out_w + err_w)
            assert rep_w is not None
            self.assertTrue(rep_w["passed"])
            self.assertEqual(rep_w["error_count"], 0)
            self.assertGreaterEqual(rep_w["warning_count"], 4)
            self.assertTrue(
                all(
                    f["code"] == "RES04"
                    and f["severity"] == "WARNING"
                    and f["wall"] == "W1-Contract"
                    for f in rep_w["findings"]
                )
            )

            # With --strict: promoted to ERROR -> exit 1.
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_s, rep_s, "RES04", "W1-Contract")

            # Single-file target src/domain/pricing.py MUST still be classified as a domain module!
            rc_single, rep_single, _, _ = _run_cli(
                [str(domain_file), "--strict", "--json"]
            )
            self._assert_red(rc_single, rep_single, "RES04", "W1-Contract")

            # Green: move HTTP & wire parsing into src/gateways/pricing_gateway.py; keep domain pure.
            _write_text(
                domain_file,
                """
                def load_price(pricing_gateway, sku: str) -> int:
                    return pricing_gateway.get_price_cents(sku)
                """,
            )
            _write_text(
                repo / "src" / "gateways" / "pricing_gateway.py",
                """
                import requests

                class PricingGateway:
                    def get_price_cents(self, sku: str) -> int:
                        resp = requests.get(
                            f"https://pricing.example.com/skus/{sku}", timeout=3.0
                        )
                        if resp.status_code != 200:
                            raise RuntimeError("pricing unavailable")
                        return int(resp.json()["price_cents"])
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_res05_integration_db_foreign_tables_word_boundaries_comments_and_shared_writers(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: SQL & ORM foreign-table access + multiple read_write shared_database_services.
            bad_manifest = _clean_manifest()
            bad_manifest["service_ownership"]["shared_database_services"] = [
                "orders",
                {"service": "billing", "access": "read_write"},
                {"service": "analytics", "access": "read_only"},
            ]
            _write_json(repo / "resilience.json", bad_manifest)
            _write_text(
                repo / "src" / "repo" / "bad_queries.py",
                """
                from sqlalchemy import MetaData, Table

                METADATA = MetaData()
                FOREIGN_TBL = Table("invoices", METADATA)

                class ForeignModel:
                    __tablename__ = "ledger_entries"

                def read_foreign(cur):
                    cur.execute("SELECT id FROM billing.invoices WHERE status = %s", ("open",))
                    cur.execute('UPDATE "invoices" SET paid = true WHERE id = 1')
                """,
            )
            _write_text(
                repo / "sql" / "bad_join.sql",
                """
                SELECT o.id, i.amount
                FROM orders o
                JOIN `invoices` i ON i.order_id = o.id;
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "RES05", "W2-Parity")
            self.assertGreaterEqual(len(hits), 5)

            # Green: strict word boundary (invoices_archive), SQL comments & quoted string literals,
            # owned tables, and single writer + read_replica/read_only/migration_exempt shared DB.
            good_manifest = _clean_manifest()
            good_manifest["service_ownership"]["shared_database_services"] = [
                {"service": "orders", "access": "read_write"},
                {"service": "reporting", "access": "read_only"},
                {"service": "warehouse_sync", "access": "read_replica"},
                {"service": "schema_migrator", "access": "migration_exempt"},
            ]
            _write_json(repo / "resilience.json", good_manifest)
            _write_text(
                repo / "src" / "repo" / "bad_queries.py",
                """
                class OrderModel:
                    __tablename__ = "orders"

                def read_owned(cur):
                    cur.execute(
                        "SELECT id, 'FROM invoices' AS label FROM orders WHERE active = true"
                    )
                    cur.execute("SELECT id FROM invoices_archive WHERE archived = true")
                """,
            )
            _write_text(
                repo / "sql" / "bad_join.sql",
                """
                -- Do NOT JOIN invoices here; fetch via billing API
                /* DELETE FROM ledger_entries */
                SELECT id, 'UPDATE invoices SET paid = true' AS doc_note
                FROM orders
                JOIN order_lines ON order_lines.order_id = orders.id
                LEFT JOIN my_invoices ON my_invoices.order_id = orders.id;
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_res06_resource_pools_circuit_breakers_and_max_overflow_zero_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: misconfigured pools/breakers (including bool-for-int traps) + unbounded AST pools.
            bad_manifest = {
                "resource_pools": [
                    {"name": "zero_pool", "max_connections": 0, "acquire_timeout_ms": 500},
                    {"name": "bool_pool", "max_connections": True, "acquire_timeout_ms": False},
                    {"name": "no_timeout_pool", "pool_size": 10},
                ],
                "circuit_breakers": [
                    {
                        "name": "bad_breaker",
                        "failure_threshold": 0,
                        "reset_timeout_seconds": -5,
                        "half_open_max_probes": 0,
                    },
                    {
                        "name": "bool_breaker",
                        "failure_threshold": True,
                        "reset_timeout_seconds": 10,
                        "half_open_max_probes": True,
                    },
                ],
            }
            _write_json(repo / "resilience.json", bad_manifest)
            _write_text(
                repo / "src" / "gateways" / "pools.py",
                """
                from concurrent.futures import ThreadPoolExecutor
                import httpx
                from sqlalchemy import create_engine

                def create_unbounded():
                    ex = ThreadPoolExecutor(max_workers=None)
                    eng1 = create_engine("sqlite:///a.db", pool_size=0, max_overflow=-1)
                    eng2 = create_engine("sqlite:///b.db", pool_size=5, max_overflow=None)
                    lim = httpx.Limits(max_connections=None)
                    conn = TCPConnector(limit=0)
                    return ex, eng1, eng2, lim, conn
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "RES06", "W2-Parity")
            self.assertGreaterEqual(len(hits), 10)

            # Green: valid bounded configs + explicit max_overflow=0 allowed!
            _write_json(repo / "resilience.json", _clean_manifest())
            _write_text(
                repo / "src" / "gateways" / "pools.py",
                """
                from concurrent.futures import ThreadPoolExecutor
                import httpx
                from sqlalchemy import create_engine

                def create_bounded():
                    ex = ThreadPoolExecutor(max_workers=8)
                    eng = create_engine("sqlite:///a.db", pool_size=10, max_overflow=0)
                    lim = httpx.Limits(max_connections=32, max_keepalive_connections=16)
                    conn = TCPConnector(limit=32)
                    return ex, eng, lim, conn
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


class TestResilienceDiffOnlyAndFailClosed(_ResilienceAssertionMixin):
    """Tests --diff-only git semantics, --changed-files, and exit-2 fail-closed inputs."""

    def test_diff_only_hunk_span_multiline_untracked_zero_commit_and_single_file(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "git_repo"
            repo.mkdir()
            _init_git_repo(repo)

            # Baseline commit with untouched brownfield RES01 violation and a clean multi-line call.
            _write_text(
                repo / "src" / "gateways" / "untouched.py",
                """
                import requests

                def legacy_fetch():
                    return requests.get("https://legacy.example.com/data")
                """,
            )
            _write_text(
                repo / "src" / "gateways" / "multiline.py",
                """
                import requests

                def untouched_bad():
                    return requests.get("https://legacy.example.com/old")

                def touched_multiline():
                    return requests.post(
                        "https://api.example.com/v1/orders",
                        json={"qty": 1},
                        headers={"Accept": "application/json"},
                    )
                """,
            )
            _write_text(
                repo / "src" / "domain" / "pricing.py",
                """
                def clean_price(gw):
                    return gw.get_price()
                """,
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Touch only the inner argument line of touched_multiline (leaving untouched_bad alone),
            # add an untracked violation, and add a violation inside SKIP_DIRS (node_modules).
            _write_text(
                repo / "src" / "gateways" / "multiline.py",
                """
                import requests

                def untouched_bad():
                    return requests.get("https://legacy.example.com/old")

                def touched_multiline():
                    return requests.post(
                        "https://api.example.com/v1/orders",
                        json={"qty": 2},
                        headers={"Accept": "application/json"},
                    )
                """,
            )
            _write_text(
                repo / "src" / "gateways" / "untracked_bad.py",
                """
                import requests

                def new_untracked():
                    return requests.get("https://api.example.com/new")
                """,
            )
            _write_text(
                repo / "node_modules" / "vendor_bad.py",
                """
                import requests

                def ignored():
                    return requests.get("https://vendor.example.com/ignored")
                """,
            )

            rc, rep, out, err = _run_cli([str(repo), "--diff-only", "--json"])
            self.assertEqual(rc, 1, out + err)
            assert rep is not None
            self.assertTrue(rep["diff_only"])
            paths = [f["path"] for f in rep["findings"]]
            self.assertFalse(any("untouched.py" in p for p in paths))
            self.assertFalse(any("node_modules" in p for p in paths))
            multi_hits = [f for f in rep["findings"] if "multiline.py" in f["path"]]
            self.assertEqual(len(multi_hits), 1)
            self.assertEqual(multi_hits[0]["code"], "RES01")
            self.assertTrue(any("untracked_bad.py" in p for p in paths))

            # Single-file target under --diff-only (git -C must use parent dir, not file path!).
            _write_text(
                repo / "src" / "domain" / "pricing.py",
                """
                import requests

                def leaked_price():
                    return requests.get("https://pricing.example.com/p", timeout=3.0).json()["p"]
                """,
            )
            rc_sf, rep_sf, out_sf, err_sf = _run_cli(
                [
                    str(repo / "src" / "domain" / "pricing.py"),
                    "--diff-only",
                    "--strict",
                    "--json",
                ]
            )
            self.assertNotIn("Traceback", out_sf + err_sf)
            self._assert_red(rc_sf, rep_sf, "RES04", "W1-Contract")

            # Zero-commit git repo fallback.
            zrepo = root / "zero_repo"
            zrepo.mkdir()
            _init_git_repo(zrepo)
            _write_text(
                zrepo / "src" / "gateways" / "staged.py",
                """
                import requests

                def staged_bad():
                    return requests.get("https://api.example.com/staged")
                """,
            )
            _git(zrepo, "add", "src/gateways/staged.py")
            rc_z, rep_z, _, _ = _run_cli([str(zrepo), "--diff-only", "--json"])
            self._assert_red(rc_z, rep_z, "RES01", "W3-MonolithLifecycle")

    def test_fail_closed_exit_2_cli_git_changed_files_json_manifest_syntax_and_symlinks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            _write_text(repo / "src" / "clean.py", "def ok(x):\n    return x + 1\n")
            _write_text(
                repo / "src" / "gateways" / "other_bad.py",
                "import requests\ndef bad():\n    return requests.get('https://api.example.com')\n",
            )
            outside = _write_text(root / "outside.py", "def out():\n    return 1\n")

            # 1) JSON-aware CLI usage error -> exit 2.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_exit2(rc_u, rep_u, "CLI_USAGE_ERROR", out_u + err_u)

            # 2) Non-git temp dir under --diff-only -> exit 2 (NOT_A_GIT_REPO) in JSON & text modes.
            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [str(repo), "--diff-only", "--json"]
            )
            self._assert_exit2(rc_ng, rep_ng, "NOT_A_GIT_REPO", out_ng + err_ng)
            rc_ng_txt, _, _, err_ng_txt = _run_cli([str(repo), "--diff-only"])
            self.assertEqual(rc_ng_txt, 2)
            self.assertTrue(err_ng_txt.strip())

            # 3) Invalid --base-ref inside a real git repo -> exit 2 (INVALID_BASE_REF).
            grepo = root / "grepo"
            grepo.mkdir()
            _init_git_repo(grepo)
            _write_text(grepo / "app.py", "def ok():\n    return 1\n")
            _git(grepo, "add", "-A")
            _git(grepo, "commit", "-m", "init")
            rc_ref, rep_ref, out_ref, err_ref = _run_cli(
                [str(grepo), "--diff-only", "--base-ref", "no-such-ref", "--json"]
            )
            self._assert_exit2(rc_ref, rep_ref, "INVALID_BASE_REF", out_ref + err_ref)

            # 4) --changed-files: valid file scopes cleanly; empty/missing/dir/escaping -> exit 2.
            rc_cf_ok, rep_cf_ok, _, _ = _run_cli(
                [str(repo), "--changed-files", "src/clean.py", "--strict", "--json"]
            )
            self._assert_green(rc_cf_ok, rep_cf_ok)
            assert rep_cf_ok is not None
            self.assertTrue(rep_cf_ok["diff_only"])

            for bad_cf in (
                "",
                "   ",
                "src/missing.py",
                str(repo / "src"),
                "../outside.py",
                str(outside),
            ):
                rc_cf, rep_cf, out_cf, err_cf = _run_cli(
                    [str(repo), "--changed-files", bad_cf, "--json"]
                )
                self._assert_exit2(
                    rc_cf, rep_cf, "INVALID_CHANGED_FILES", out_cf + err_cf
                )
            (repo / "src" / "gateways" / "other_bad.py").unlink()

            # 5) Missing target path and missing explicit --manifest -> exit 2 (PATH_NOT_FOUND).
            for args in (
                [str(root / "does_not_exist"), "--json"],
                [str(repo), "--manifest", str(root / "missing.json"), "--json"],
            ):
                rc_m, rep_m, out_m, err_m = _run_cli(args)
                self._assert_exit2(rc_m, rep_m, "PATH_NOT_FOUND", out_m + err_m)

            # 6) Strict RFC-8259 NaN / Infinity / -Infinity JSON -> exit 2 (INVALID_JSON).
            for token in ("NaN", "Infinity", "-Infinity"):
                bad_j = _write_text(
                    repo / "manifests" / f"nan_{token}.json",
                    f'{{"resource_pools": [{{"name": "p", "max_connections": {token}}}]}}',
                )
                rc_j, rep_j, out_j, err_j = _run_cli(
                    [str(repo), "--manifest", str(bad_j), "--json"]
                )
                self._assert_exit2(rc_j, rep_j, "INVALID_JSON", out_j + err_j)

            # 7) Malformed manifest containers & non-dict elements -> exit 2 (INVALID_MANIFEST).
            for idx, raw in enumerate(
                (
                    "[1, 2, 3]",
                    '{"resource_pools": "not-a-list"}',
                    '{"circuit_breakers": [123]}',
                    '{"service_ownership": "not-an-object"}',
                    '{"domain_paths": "src/domain"}',
                )
            ):
                bad_m = _write_text(repo / "manifests" / f"malformed_{idx}.json", raw)
                rc_mf, rep_mf, out_mf, err_mf = _run_cli(
                    [str(repo), "--manifest", str(bad_m), "--json"]
                )
                self._assert_exit2(rc_mf, rep_mf, "INVALID_MANIFEST", out_mf + err_mf)

            # 8) Python syntax error -> exit 2 (SYNTAX_ERROR).
            r_syn = root / "r_syn"
            _write_text(r_syn / "broken.py", "def broken(:\n    pass\n")
            rc_syn, rep_syn, out_syn, err_syn = _run_cli([str(r_syn), "--json"])
            self._assert_exit2(rc_syn, rep_syn, "SYNTAX_ERROR", out_syn + err_syn)

            # 9) Non-UTF-8 .py file -> exit 2 (READ_ERROR).
            r_bin = root / "r_bin"
            r_bin.mkdir()
            (r_bin / "bad_encoding.py").write_bytes(b"\xff\xfe\x00def x(): pass\n")
            rc_bin, rep_bin, out_bin, err_bin = _run_cli([str(r_bin), "--json"])
            self._assert_exit2(rc_bin, rep_bin, "READ_ERROR", out_bin + err_bin)

            # 10) Auto-discovered & explicit manifest symlink escape -> exit 2 (SYMLINK_ESCAPE).
            ext_manifest = _write_json(root / "external_resilience.json", _clean_manifest())
            r_sym_auto = root / "r_sym_auto"
            _write_text(r_sym_auto / "ok.py", "def ok():\n    return 1\n")
            os.symlink(ext_manifest, r_sym_auto / "resilience.json")
            rc_sa, rep_sa, out_sa, err_sa = _run_cli([str(r_sym_auto), "--json"])
            self._assert_exit2(rc_sa, rep_sa, "SYMLINK_ESCAPE", out_sa + err_sa)

            r_sym_exp = root / "r_sym_exp"
            _write_text(r_sym_exp / "ok.py", "def ok():\n    return 1\n")
            os.symlink(ext_manifest, r_sym_exp / "custom_manifest.json")
            rc_se, rep_se, out_se, err_se = _run_cli(
                [
                    str(r_sym_exp),
                    "--manifest",
                    str(r_sym_exp / "custom_manifest.json"),
                    "--json",
                ]
            )
            self._assert_exit2(rc_se, rep_se, "SYMLINK_ESCAPE", out_se + err_se)

            # 11) Text-mode clean smoke check.
            rc_txt, _, stdout_txt, stderr_txt = _run_cli([str(repo)])
            self.assertEqual(rc_txt, 0)
            self.assertTrue(stdout_txt.strip())
            self.assertEqual(stderr_txt, "")


class TestResilienceAdversarialEdgeCases(_ResilienceAssertionMixin):
    """Adversarial edge-case & regression tests for check_resilience_boundaries.py."""

    def test_res01_extended_apis_client_attribute_and_invalid_timeout_shapes(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            target = _write_text(
                repo / "src" / "gateways" / "extended_calls.py",
                """
                import http.client
                import subprocess
                import httpx
                import requests

                class ApiCaller:
                    def __init__(self):
                        self.client = httpx.Client(timeout=5.0)
                        self.raw_client = httpx.Client()

                    def bad_variants(self):
                        requests.head("https://api.example.com/h")
                        requests.options("https://api.example.com/o")
                        requests.patch("https://api.example.com/p")
                        requests.request("GET", "https://api.example.com/r", timeout=(1.0, 2.0, 3.0))
                        requests.get("https://api.example.com/nan", timeout=float("nan"))
                        httpx.get("https://api.example.com/t", timeout=httpx.Timeout(connect=2.0, read=-1.0))
                        subprocess.call(["/usr/bin/true"])
                        subprocess.check_call(["/usr/bin/true"])
                        subprocess.check_output(["/usr/bin/true"])
                        http.client.HTTPConnection("api.example.com")
                        self.client.get("https://api.example.com/bad-override", timeout=0)
                        self.raw_client.get("https://api.example.com/no-default")

                    def good_inherited(self):
                        return self.client.get("https://api.example.com/ok")
                """,
            )
            src_lines = target.read_text(encoding="utf-8").splitlines()
            expected_bad_markers = (
                "self.raw_client = httpx.Client()",
                'requests.head("https://api.example.com/h")',
                'requests.options("https://api.example.com/o")',
                'requests.patch("https://api.example.com/p")',
                'requests.request("GET"',
                'timeout=float("nan")',
                "httpx.Timeout(connect=2.0, read=-1.0)",
                'subprocess.call(["/usr/bin/true"])',
                'subprocess.check_call(["/usr/bin/true"])',
                'subprocess.check_output(["/usr/bin/true"])',
                'http.client.HTTPConnection("api.example.com")',
                "bad-override",
                "no-default",
            )
            expected_bad_lines = {
                next(i for i, ln in enumerate(src_lines, 1) if marker in ln)
                for marker in expected_bad_markers
            }
            good_inherited_line = next(
                i
                for i, ln in enumerate(src_lines, 1)
                if 'self.client.get("https://api.example.com/ok")' in ln
            )

            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "RES01", "W3-MonolithLifecycle")
            hit_lines = {int(h["path"].rsplit(":", 1)[1]) for h in hits}
            self.assertTrue(
                all(
                    h["path"].startswith("src/gateways/extended_calls.py:")
                    for h in hits
                )
            )
            self.assertEqual(hit_lines, expected_bad_lines)
            self.assertNotIn(good_inherited_line, hit_lines)

    def test_res02_and_res03_variants_base_exception_empty_returns_and_while_retries(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "src" / "gateways" / "res02_res03_edges.py",
                """
                import logging
                import requests

                LOGGER = logging.getLogger(__name__)

                def silent_empty_list(adapter):
                    try:
                        return adapter.charge("ord-1")
                    except BaseException:
                        return []

                def silent_false_fetch():
                    try:
                        return fetch_account("acct-1")
                    except OSError:
                        return False

                def while_counter_no_backoff():
                    retries = 0
                    while retries < 3:
                        try:
                            return requests.get("https://api.example.com/x", timeout=2.0)
                        except requests.RequestException as exc:
                            LOGGER.warning("attempt %s: %s", retries, exc)
                            retries += 1
                    raise RuntimeError("failed")

                def for_retry_list_no_backoff():
                    for retry in [1, 2, 3]:
                        try:
                            return requests.get("https://api.example.com/y", timeout=2.0)
                        except requests.RequestException as exc:
                            LOGGER.warning("retry %s: %s", retry, exc)
                    raise RuntimeError("failed")
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            self.assertEqual(rc, 1)
            assert rep is not None
            res02 = [f for f in rep["findings"] if f["code"] == "RES02"]
            res03 = [f for f in rep["findings"] if f["code"] == "RES03"]
            self.assertEqual(len(res02), 2)
            self.assertEqual(len(res03), 2)

            # Green: bounded while True with explicit attempt counter + sleep backoff.
            _write_text(
                repo / "src" / "gateways" / "res02_res03_edges.py",
                """
                import logging
                import time
                import requests

                LOGGER = logging.getLogger(__name__)

                def bounded_while_with_backoff():
                    attempts = 0
                    while True:
                        try:
                            return requests.get("https://api.example.com/x", timeout=2.0)
                        except requests.RequestException as exc:
                            attempts += 1
                            LOGGER.warning("attempt %s: %s", attempts, exc)
                            if attempts >= 3:
                                raise
                            time.sleep(0.2 * attempts)
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_res04_custom_paths_httpx_urllib_and_adapter_stem_exemption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(
                repo / "resilience.json",
                {
                    "domain_paths": ["pkg/business"],
                    "gateway_paths": ["pkg/business/outbound"],
                },
            )
            _write_text(
                repo / "pkg" / "business" / "ledger.py",
                """
                import httpx
                import urllib.request

                def load():
                    return httpx.get("https://api.example.com", timeout=2.0), urllib.request
                """,
            )
            # Exempted via gateway_paths override and via adapter stem.
            _write_text(
                repo / "pkg" / "business" / "outbound" / "wire.py",
                """
                import httpx

                def fetch():
                    return httpx.get("https://api.example.com", timeout=2.0).json()["v"]
                """,
            )
            _write_text(
                repo / "pkg" / "business" / "billing_adapter.py",
                """
                import requests

                def fetch():
                    return requests.get("https://api.example.com", timeout=2.0).json()["v"]
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--strict", "--json"])
            hits = self._assert_red(rc, rep, "RES04", "W1-Contract")
            self.assertTrue(all("ledger.py" in h["path"] for h in hits))
            self.assertGreaterEqual(len(hits), 2)

    def test_res05_foreign_tables_list_manifest_wide_diff_only_and_non_utf8_sql(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "git_mwide"
            repo.mkdir()
            _init_git_repo(repo)
            _write_json(
                repo / "resilience.json",
                {
                    "service_ownership": {
                        "current_service": "orders",
                        "owned_tables": ["orders"],
                        "foreign_tables": ["invoices", "payments"],
                        "shared_database_services": ["orders", "billing"],
                    },
                    "resource_pools": [
                        {"name": "alt_pool", "pool_size": 12, "timeout_seconds": 3.5}
                    ],
                    "circuit_breakers": [
                        {
                            "name": "bad_cb",
                            "failure_threshold": 0,
                            "reset_timeout_seconds": 10,
                            "half_open_max_probes": 1,
                        }
                    ],
                },
            )
            _write_text(
                repo / "sql" / "bad_delete.sql",
                "DELETE FROM payments WHERE id = 1;\nINSERT INTO invoices (id) VALUES (1);\n",
            )
            _write_text(repo / "src" / "clean.py", "def ok():\n    return 1\n")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Touch only src/clean.py; under --diff-only, manifest-wide RES05 shared DB
            # and RES06 bad circuit breaker MUST still trigger, while untouched sql/bad_delete.sql is ignored!
            _write_text(repo / "src" / "clean.py", "def ok():\n    return 2\n")
            rc_d, rep_d, _, _ = _run_cli([str(repo), "--diff-only", "--json"])
            self.assertEqual(rc_d, 1)
            assert rep_d is not None
            codes = {f["code"] for f in rep_d["findings"]}
            self.assertIn("RES05", codes)
            self.assertIn("RES06", codes)
            self.assertFalse(
                any("bad_delete.sql" in f["path"] for f in rep_d["findings"])
            )

            # Full scan catches list-typed foreign_tables in SQL (DELETE FROM + INSERT INTO).
            rc_full, rep_full, _, _ = _run_cli([str(repo), "--json"])
            self.assertEqual(rc_full, 1)
            assert rep_full is not None
            sql_hits = [
                f
                for f in rep_full["findings"]
                if f["code"] == "RES05" and "bad_delete.sql" in f["path"]
            ]
            self.assertEqual(len(sql_hits), 2)

            # Non-UTF-8 .sql file -> exit 2 (READ_ERROR).
            r_sql = root / "r_bad_sql"
            _write_json(r_sql / "resilience.json", _clean_manifest())
            (r_sql / "bad.sql").write_bytes(b"\xff\xfeSELECT * FROM orders;\n")
            rc_bs, rep_bs, out_bs, err_bs = _run_cli([str(r_sql), "--json"])
            self._assert_exit2(rc_bs, rep_bs, "READ_ERROR", out_bs + err_bs)

    def test_res06_extra_pool_constructors_bom_and_walk_symlink_skip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "pools_repo"
            _write_text(
                repo / "src" / "gateways" / "more_pools.py",
                """
                from concurrent.futures import ProcessPoolExecutor

                def make_pools():
                    p1 = ProcessPoolExecutor(max_workers=None)
                    p2 = ConnectionPool(max_connections=None)
                    p3 = SimpleConnectionPool(1, None)
                    p4 = ThreadedConnectionPool(1, 0)
                    p5 = PoolManager(maxsize=0)
                    return p1, p2, p3, p4, p5
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "RES06", "W2-Parity")
            self.assertGreaterEqual(len(hits), 4)

            # UTF-8 BOM + escaping file symlink during walk safely ignored -> Green.
            clean = root / "bom_and_sym"
            (clean / "src").mkdir(parents=True)
            (clean / "src" / "bom.py").write_bytes(
                b"\xef\xbb\xbfdef safe_fn(x):\n    return x + 1\n"
            )
            ext_bad = _write_text(
                root / "ext_bad.py",
                "import requests\ndef bad():\n    return requests.get('https://api.example.com')\n",
            )
            os.symlink(ext_bad, clean / "src" / "escaped_link.py")
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(clean), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


class TestResilienceR2HillClimbRegressions(_ResilienceAssertionMixin):
    """R1->R2 hill-climb regression tests (M5.1-M5.3) for check_resilience_boundaries.py."""

    def test_m5_1_pagination_fail_fast_passes_while_fallthrough_retry_fails_res03(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: retry loops whose except handler falls through or continues without backoff+bound.
            _write_text(
                repo / "src" / "gateways" / "pagination_and_retry.py",
                """
                import logging
                import requests

                LOGGER = logging.getLogger(__name__)

                def retry_continue_no_backoff():
                    for attempt in range(4):
                        try:
                            return requests.get("https://api.example.com/a", timeout=2.0)
                        except requests.RequestException as exc:
                            LOGGER.warning("retry %s failed: %s", attempt, exc)
                            continue
                    raise RuntimeError("exhausted")

                def retry_fallthrough_while_cursor(cursor):
                    while cursor:
                        try:
                            resp = requests.get(
                                f"https://api.example.com/p?c={cursor}", timeout=2.0
                            )
                            cursor = resp.json().get("next")
                        except requests.RequestException as exc:
                            LOGGER.warning("transient page error: %s", exc)
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "RES03", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 2)

            # Green: while cursor pagination and batch loop with fail-fast log+raise,
            # plus bounded retry with explicit backoff.
            _write_text(
                repo / "src" / "gateways" / "pagination_and_retry.py",
                """
                import logging
                import time
                import requests

                LOGGER = logging.getLogger(__name__)

                def paginate_fail_fast(cursor: str | None) -> list[dict]:
                    pages = []
                    while cursor:
                        try:
                            resp = requests.get(
                                f"https://api.example.com/p?c={cursor}", timeout=2.0
                            )
                            data = resp.json()
                            pages.append(data)
                            cursor = data.get("next")
                        except requests.RequestException as exc:
                            LOGGER.error("pagination aborted: %s", exc)
                            raise
                    return pages

                def batch_fail_fast(order_ids: list[str]) -> list[int]:
                    statuses = []
                    for oid in order_ids:
                        try:
                            resp = requests.get(
                                f"https://api.example.com/orders/{oid}", timeout=2.0
                            )
                            statuses.append(resp.status_code)
                        except requests.RequestException as exc:
                            LOGGER.error("batch item %s failed: %s", oid, exc)
                            raise
                    return statuses

                def retry_bounded_with_backoff():
                    for attempt in range(3):
                        try:
                            return requests.get("https://api.example.com/a", timeout=2.0)
                        except requests.RequestException as exc:
                            LOGGER.warning("retry %s failed: %s", attempt, exc)
                            time.sleep(0.1 * (attempt + 1))
                            continue
                    raise RuntimeError("exhausted")
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m5_2_try_star_silent_fallback_assignments_and_bare_break_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: Python 3.11+ except* pass, silent fallback assignments ({}, None, [], _ = exc),
            # and bare break with zero logging/raise/breaker recording.
            _write_text(
                repo / "src" / "gateways" / "silent_variants.py",
                """
                import requests

                def swallow_try_star():
                    try:
                        return requests.get("https://api.example.com/1", timeout=2.0)
                    except* TimeoutError:
                        pass

                def swallow_assign_dict(gateway):
                    result = {"cached": True}
                    try:
                        result = gateway.fetch_summary()
                    except Exception:
                        result = {}
                    return result

                def swallow_assign_none(gateway):
                    try:
                        result = gateway.fetch_detail()
                    except OSError:
                        result = None
                    return result

                def swallow_assign_list(client):
                    try:
                        result = client.list_items()
                    except ConnectionError:
                        result = []
                    return result

                def swallow_discard_exc(client):
                    try:
                        client.notify()
                    except Exception as exc:
                        _ = exc

                def swallow_bare_break(ids):
                    out = []
                    for item in ids:
                        try:
                            out.append(
                                requests.get(
                                    f"https://api.example.com/i/{item}", timeout=2.0
                                )
                            )
                        except requests.RequestException:
                            break
                    return out
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "RES02", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 6)

            # Green: every handler logs, re-raises, or records breaker failure.
            _write_text(
                repo / "src" / "gateways" / "silent_variants.py",
                """
                import logging
                import requests

                LOGGER = logging.getLogger(__name__)

                def handle_try_star(breaker):
                    try:
                        return requests.get("https://api.example.com/1", timeout=2.0)
                    except* TimeoutError as eg:
                        breaker.record_failure()
                        LOGGER.error("timeout group: %s", eg)
                        return None

                def handle_assign_with_log(gateway):
                    try:
                        result = gateway.fetch_summary()
                    except Exception as exc:
                        LOGGER.warning("fallback empty summary: %s", exc)
                        result = {}
                    return result

                def handle_break_with_log(ids):
                    out = []
                    for item in ids:
                        try:
                            out.append(
                                requests.get(
                                    f"https://api.example.com/i/{item}", timeout=2.0
                                )
                            )
                        except requests.RequestException as exc:
                            LOGGER.error("aborting batch at %s: %s", item, exc)
                            break
                    return out
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m5_3_english_prose_log_strings_exempt_while_legacy_comma_join_caught_res05(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "resilience.json", _clean_manifest())

            # Red: legacy SQL comma-joins in both .sql and .py must trigger RES05.
            _write_text(
                repo / "sql" / "comma_join.sql",
                """
                SELECT o.id, b.total
                FROM orders o, invoices b
                WHERE o.id = b.order_id;
                """,
            )
            _write_text(
                repo / "src" / "repo" / "comma_join.py",
                """
                def legacy_join(cur):
                    return cur.execute(
                        "SELECT o.id FROM orders o, billing.invoices b WHERE o.id = b.order_id"
                    )
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "RES05", "W2-Parity")
            self.assertEqual(len(hits), 2)

            # Green: remove legacy comma-joins and verify plain English log/error strings
            # mentioning "from <foreign_table>" do NOT false-positive!
            (repo / "sql" / "comma_join.sql").unlink()
            _write_text(
                repo / "src" / "repo" / "comma_join.py",
                """
                import logging

                LOGGER = logging.getLogger(__name__)

                def owned_query_with_english_logs(cur, order_id: int):
                    LOGGER.info("synchronizing totals from invoices api for order %s", order_id)
                    row = cur.execute(
                        "SELECT id FROM orders WHERE id = %s",
                        (order_id,),
                    ).fetchone()
                    if row is None:
                        raise RuntimeError(
                            "missing upstream confirmation from ledger_entries feed"
                        )
                    return row
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


class TestResilienceGate2Regressions(_ResilienceAssertionMixin):
    """Gate 2 P0/P1 regression tests for check_resilience_boundaries.py."""

    def test_p0_2_deep_valid_asts_complete_without_recursion_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            elif_lines = ["def deep_elif(x: int) -> int:", "    if x == 0:", "        return 0"]
            for i in range(1, 1000):
                elif_lines.append(f"    elif x == {i}:")
                elif_lines.append(f"        return {i}")
            elif_lines.append("    else:")
            elif_lines.append("        return -1")
            _write_text(repo / "src" / "deep_elif.py", "\n".join(elif_lines) + "\n")

            add_expr = " + ".join(["x"] * 1000)
            _write_text(
                repo / "src" / "deep_add.py",
                f"def deep_add(x: int) -> int:\n    return {add_expr}\n",
            )

            unary_expr = ("not " * 1000) + "flag"
            _write_text(
                repo / "src" / "deep_unary.py",
                f"def deep_unary(flag: bool) -> bool:\n    return {unary_expr}\n",
            )

            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self.assertNotIn("Traceback", out + err)
            self._assert_green(rc, rep)

    def test_p0_3_exponential_glob_pattern_completes_fast_without_redos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(
                repo / "resilience.json",
                {"domain_paths": [("**/" * 12) + "pricing.py"]},
            )
            nested = repo / "src"
            for seg in "abcdefghijklmnop":
                nested = nested / seg
            _write_text(nested / "other.py", "def ok(x: int) -> int:\n    return x + 1\n")

            t0 = time.monotonic()
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            elapsed = time.monotonic() - t0
            self.assertEqual(rc, 0, out + err)
            self.assertLess(elapsed, 2.0, f"Glob matching took too long: {elapsed:.2f}s")
            self._assert_green(rc, rep)

    def test_challenger2_p1_1_large_repetitive_sql_string_completes_fast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "resilience.json", _clean_manifest())
            big_select = ("SELECT " * 8000) + "1 FROM orders"
            _write_text(
                repo / "src" / "repo" / "big_sql.py",
                f'SQL = "{big_select}"\n\ndef run(cur):\n    return cur.execute(SQL)\n',
            )
            mixed_sql = (
                ("SELECT " * 2000)
                + ("FROM orders " * 2000)
                + "JOIN order_lines ON order_lines.order_id = orders.id;\n"
            )
            _write_text(repo / "sql" / "big_query.sql", mixed_sql)

            t0 = time.monotonic()
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            elapsed = time.monotonic() - t0
            self.assertEqual(rc, 0, out + err)
            self.assertLess(elapsed, 2.0, f"SQL scanning took too long: {elapsed:.2f}s")
            self._assert_green(rc, rep)

    def test_shard3_p1_1_res04_lexical_scoping_across_functions_under_diff_only(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            pricing = _write_text(
                repo / "src" / "domain" / "pricing.py",
                """
                def legacy_fn(resp):
                    data = resp.json()
                    return data["legacy"]

                def clean_fn(data: dict) -> str:
                    return data["v1"]
                """,
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Edit only clean_fn(data) to access data["k"]; untouched legacy_fn's `data = resp.json()`
            # MUST NOT leak into clean_fn and cause a RES04 false positive!
            _write_text(
                pricing,
                """
                def legacy_fn(resp):
                    data = resp.json()
                    return data["legacy"]

                def clean_fn(data: dict) -> str:
                    return data["k"]
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

            # Positive control: parsing resp.json() inside clean_fn itself MUST still trigger RES04!
            _write_text(
                pricing,
                """
                def legacy_fn(resp):
                    data = resp.json()
                    return data["legacy"]

                def clean_fn(resp) -> str:
                    data = resp.json()
                    return data["k"]
                """,
            )
            rc_red, rep_red, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_red, rep_red, "RES04", "W1-Contract")

    def test_shard3_p1_3_missing_git_changed_files_passes_and_diff_only_exits_2(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(repo / "app.py", "def ok(x: int) -> int:\n    return x + 1\n")

            rc_cf, rep_cf, out_cf, err_cf = _run_cli(
                [str(repo), "--changed-files", "app.py", "--strict", "--json"],
                env={"PATH": ""},
            )
            self.assertEqual(rc_cf, 0, out_cf + err_cf)
            self.assertNotIn("Traceback", out_cf + err_cf)
            self._assert_green(rc_cf, rep_cf)

            rc_diff, rep_diff, out_diff, err_diff = _run_cli(
                [str(repo), "--diff-only", "--json"],
                env={"PATH": ""},
            )
            self._assert_exit2(rc_diff, rep_diff, "GIT_DIFF_ERROR", out_diff + err_diff)


if __name__ == "__main__":
    unittest.main()
