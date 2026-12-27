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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_domain_observability.py."""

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
    / "domain-oriented-observability"
    / "scripts"
    / "check_domain_observability.py"
)
FINDING_KEYS = frozenset(
    {"severity", "code", "wall", "path", "message", "instruction"}
)


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_domain_observability.py via python3 -B subprocess."""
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
            "GIT_AUTHOR_NAME": "Observability Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Observability Tester",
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
    _git(repo, "config", "user.name", "Observability Tester")
    _git(repo, "config", "commit.gpgsign", "false")


def _sample_manifest() -> dict[str, Any]:
    """Returns a valid observability.json manifest."""
    return {
        "domain_paths": ["src/domain"],
        "probe_adapter_paths": ["src/probes"],
        "probes": [
            {
                "name": "CheckoutDomainProbe",
                "module": "src/probes/checkout_probe.py",
                "events": ["order_placed", "discount_applied"],
                "tests": ["tests/test_checkout_probe.py"],
            }
        ],
        "synthetic_checks": [
            {
                "name": "checkout-health",
                "endpoint": "https://api.example.com/health",
                "timeout_seconds": 5,
                "read_only": True,
                "assertions": ["status == 200"],
            },
            {
                "name": "synthetic-order-roundtrip",
                "endpoint": "https://api.example.com/orders",
                "timeout_seconds": 8.5,
                "read_only": False,
                "synthetic_header": "X-Synthetic-Check: true",
                "assertions": ["status == 201", "cleanup_succeeded"],
            },
        ],
    }


def _populate_clean_repo(repo: Path) -> Path:
    """Creates a clean repo satisfying OBS01-OBS06 and false-positive guards."""
    _write_json(repo / "observability.json", _sample_manifest())
    _write_text(
        repo / "src" / "probes" / "checkout_probe.py",
        (
            "from abc import ABC, abstractmethod\n"
            "import logging\n"
            "from typing import Protocol\n\n"
            "logger = logging.getLogger(__name__)\n\n"
            "class OrderProbeProtocol(Protocol):\n"
            "    def order_placed(self, tier: str) -> None: ...\n\n"
            "class AbstractOrderProbe(ABC):\n"
            "    @abstractmethod\n"
            "    def order_placed(self, tier: str) -> None:\n"
            "        raise NotImplementedError\n\n"
            "class CheckoutDomainProbe:\n"
            "    def __init__(self, metrics) -> None:\n"
            "        self._metrics = metrics\n"
            "        self._seen_users: set[str] = set()\n\n"
            "    def order_placed(self, user_id: str, region: str) -> None:\n"
            "        self._seen_users.add(user_id)\n"
            "        logger.info(\n"
            "            'order placed in %s',\n"
            "            region,\n"
            "            extra={\n"
            "                'password_hash': 'sha256:abc',\n"
            "                'token_present': True,\n"
            "                'api_key_redacted': True,\n"
            "                'secret_masked': True,\n"
            "                'card_number_count': 1,\n"
            "                'authorization_header_name': 'Authorization',\n"
            "                'secret': '[REDACTED]',\n"
            "                'token': '***',\n"
            "            },\n"
            "        )\n"
            "        self._metrics.increment(\n"
            "            'checkout.orders',\n"
            "            tags={'region': region, 'outcome': 'ok', 'tier': 'gold'},\n"
            "        )\n\n"
            "    def discount_applied(self, route_template: str) -> None:\n"
            "        self._metrics.histogram(\n"
            "            'checkout.discount',\n"
            "            10,\n"
            "            labels={'route_template': route_template, 'status': '200'},\n"
            "        )\n"
        ),
    )
    _write_text(
        repo / "src" / "domain" / "checkout.py",
        (
            "class CheckoutService:\n"
            "    def __init__(self, probe) -> None:\n"
            "        self._probe = probe\n\n"
            "    def place_order(self, user_id: str, region: str) -> str:\n"
            "        self._probe.order_placed(user_id=user_id, region=region)\n"
            "        return 'placed'\n"
        ),
    )
    _write_text(
        repo / "src" / "cli" / "main.py",
        (
            "def main() -> None:\n"
            "    print('checkout service ready')\n"
        ),
    )
    _write_text(
        repo / "src" / "checks" / "synthetic_checkout.py",
        (
            "import httpx\n"
            "import requests\n\n"
            "def synthetic_health_check() -> bool:\n"
            "    with httpx.Client(timeout=5.0) as client:\n"
            "        resp = client.get('https://api.example.com/health')\n"
            "    assert resp.status_code == 200\n"
            "    return True\n\n"
            "def canary_order_check() -> bool:\n"
            "    resp = requests.post(\n"
            "        'https://api.example.com/orders',\n"
            "        headers={'X-Synthetic-Check': 'true'},\n"
            "        timeout=5.0,\n"
            "    )\n"
            "    if resp.status_code != 201:\n"
            "        raise RuntimeError('canary failed')\n"
            "    return True\n"
        ),
    )
    _write_text(
        repo / "tests" / "test_checkout_probe.py",
        (
            "from src.probes.checkout_probe import CheckoutDomainProbe\n\n"
            "def test_checkout_domain_probe() -> None:\n"
            "    assert CheckoutDomainProbe is not None\n"
        ),
    )
    return repo


class _ObservabilityAssertionMixin(unittest.TestCase):
    """Shared black-box JSON contract assertions for check_domain_observability.py."""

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
        self.assertEqual(report["tool"], "check_domain_observability")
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
        self.assertEqual(report["tool"], "check_domain_observability")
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
        self.assertEqual(report["tool"], "check_domain_observability")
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
        error_code: str,
        out: str,
        err: str,
    ) -> None:
        self.assertEqual(rc, 2, f"Expected exit 2 ({error_code}), out={out!r} err={err!r}")
        self.assertNotIn("Traceback", out + err)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertEqual(report["tool"], "check_domain_observability")
        self.assertFalse(report["passed"])
        self.assertEqual(report["error"], error_code)
        self.assertTrue(str(report.get("message", "")).strip())
        self.assertTrue(str(report.get("instruction", "")).strip())


class CheckDomainObservabilityTests(_ObservabilityAssertionMixin):
    """Acceptance, Red->Green mutation, diff-only, and fail-closed tests."""

    def test_clean_repo_false_positive_guards_and_no_manifest_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc, rep, context=out + err)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("observability.json", rep["checked_files"])
            self.assertIn("src/domain/checkout.py", rep["checked_files"])

            # Text output mode passes cleanly.
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertNotIn("Traceback", out_txt + err_txt)

            # Without observability.json, AST rules still run cleanly.
            (repo / "observability.json").unlink()
            rc_nm, rep_nm, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_nm, rep_nm)

            # Zero bytecode artifacts created in target repo.
            self.assertEqual(list(repo.rglob("__pycache__")), [])
            self.assertEqual(list(repo.rglob("*.pyc")), [])

    def test_obs01_domain_print_vendor_sdks_and_single_file_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            billing = repo / "src" / "domain" / "billing.py"
            _write_text(
                billing,
                (
                    "import datadog\n"
                    "from opentelemetry import trace\n"
                    "import prometheus_client\n"
                    "import statsd\n"
                    "import sentry_sdk\n\n"
                    "def charge(amount: int) -> int:\n"
                    "    print('charging', amount)\n"
                    "    return amount\n"
                ),
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "OBS01", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 6)

            # Single-file target src/domain/billing.py still classifies as domain module.
            rc_sf, rep_sf, _, _ = _run_cli([str(billing), "--json"])
            self._assert_red(rc_sf, rep_sf, "OBS01", "W3-MonolithLifecycle")

            # Vendor SDK import inside probe adapter module is allowed.
            _write_text(
                repo / "src" / "probes" / "otel_adapter.py",
                "from opentelemetry import trace\nTRACER = trace\n",
            )
            # Refactor domain file to injected probe -> Green.
            _write_text(
                billing,
                (
                    "def charge(amount: int, probe) -> int:\n"
                    "    probe.charge_recorded(amount)\n"
                    "    return amount\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_obs02_unstructured_logging_warning_and_strict_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            service_py = repo / "src" / "app" / "worker.py"
            _write_text(
                service_py,
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n"
                    "audit_stream = logging.getLogger('audit')\n\n"
                    "class Runner:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._log = logging.getLogger('runner')\n\n"
                    "    def run(self, status: str, catalog) -> None:\n"
                    "        logger.info(f'status={status}')\n"
                    "        logging.warning('status={}'.format(status))\n"
                    "        self._log.error('status=%s' % status)\n"
                    "        audit_stream.debug('status=' + status)\n"
                    "        logger.log(logging.INFO, f'level status={status}')\n"
                    "        logger.info(msg=f'kw status={status}')\n"
                    "        catalog.info(f'non-logger receiver {status}')\n"
                ),
            )
            # Without --strict: OBS02 is WARNING (exit 0).
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            hits_w = self._assert_warning(rc_w, rep_w, "OBS02", "W5-AgentHarness")
            self.assertEqual(len(hits_w), 6)

            # With --strict: promoted to ERROR (exit 1).
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_s, rep_s, "OBS02", "W5-AgentHarness")

            # Green: lazy % formatting + structured extra.
            _write_text(
                service_py,
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n\n"
                    "def run(status: str, catalog) -> None:\n"
                    "    logger.info('job completed', extra={'status': status})\n"
                    "    logger.info('constant ' + 'message %s', status)\n"
                    "    logger.log(logging.INFO, 'job %s', status)\n"
                    "    catalog.info(f'non-logger receiver {status}')\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_obs03_pii_and_credentials_across_ast_vectors_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            leak_py = repo / "src" / "app" / "auth_events.py"
            _write_text(
                leak_py,
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n\n"
                    "def report_auth(probe, metrics, user, headers, access_token, ssn, pw) -> None:\n"
                    "    probe.auth_failed(password=pw)\n"
                    "    logger.info('auth', extra={'api_key': pw})\n"
                    "    metrics.emit('card_ev', payload={'credit_card': pw})\n"
                    "    logger.info('tok %s', access_token)\n"
                    "    probe.record_login(user.password)\n"
                    "    logger.info('hdr %s', headers['authorization'])\n"
                    "    logger.warning(f'bad ssn {ssn}')\n"
                ),
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "OBS03", "W1-Contract")
            self.assertGreaterEqual(len(hits), 7)

            # Green: only safe metadata suffixes & redaction placeholders.
            _write_text(
                leak_py,
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n\n"
                    "def report_auth(probe, metrics, password_hash: str) -> None:\n"
                    "    probe.auth_failed(password_present=True, secret='[REDACTED]')\n"
                    "    logger.info(\n"
                    "        'auth failed',\n"
                    "        extra={'password_hash': password_hash, 'api_key': '***', 'token_len': 32},\n"
                    "    )\n"
                    "    metrics.emit('card_ev', payload={'card_number_masked': True})\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_obs04_high_cardinality_metric_labels_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            metrics_py = repo / "src" / "app" / "telemetry_calls.py"
            _write_text(
                metrics_py,
                (
                    "def emit_bad(metrics, counter, meter, uid: str, rid: str, oid: str, tid: str, ip: str) -> None:\n"
                    "    seen = set()\n"
                    "    seen.add(uid)\n"
                    "    metrics.increment('orders', tags={'user_id': uid})\n"
                    "    meter.add(1, attributes={'request_id': rid})\n"
                    "    counter.labels(order_id=oid)\n"
                    "    metrics.gauge('lat', 5, tags=['email:user@example.com', f'trace_id:{tid}'])\n"
                    "    counter.add(1, {'ip_address': ip})\n"
                ),
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "OBS04", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits), 5)
            # Ensure set.add(uid) on line 3 was NOT flagged.
            self.assertFalse(any(h["path"].endswith(":3") for h in hits))

            # Green: low-cardinality bounded labels + set.add(uid) kept intact.
            _write_text(
                metrics_py,
                (
                    "def emit_good(metrics, counter, meter, uid: str) -> None:\n"
                    "    seen = set()\n"
                    "    seen.add(uid)\n"
                    "    metrics.increment('orders', tags={'region': 'us-east', 'outcome': 'ok'})\n"
                    "    meter.add(1, attributes={'method': 'POST', 'status': '201'})\n"
                    "    counter.labels(tier='pro', error_code='none')\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_obs05_probe_manifest_and_untested_concrete_probe_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # Red 1 (manifest): missing module, missing class, missing event, empty tests, unreferenced test.
            bad_probe_entries: list[tuple[str, dict[str, Any]]] = [
                (
                    "missing_module",
                    {
                        "name": "CheckoutDomainProbe",
                        "module": "src/probes/missing.py",
                        "events": ["order_placed"],
                        "tests": ["tests/test_checkout_probe.py"],
                    },
                ),
                (
                    "missing_class",
                    {
                        "name": "NonexistentProbe",
                        "module": "src/probes/checkout_probe.py",
                        "events": ["order_placed"],
                        "tests": ["tests/test_checkout_probe.py"],
                    },
                ),
                (
                    "missing_event_method",
                    {
                        "name": "CheckoutDomainProbe",
                        "module": "src/probes/checkout_probe.py",
                        "events": ["order_placed", "missing_event"],
                        "tests": ["tests/test_checkout_probe.py"],
                    },
                ),
                (
                    "empty_tests",
                    {
                        "name": "CheckoutDomainProbe",
                        "module": "src/probes/checkout_probe.py",
                        "events": ["order_placed"],
                        "tests": [],
                    },
                ),
                (
                    "test_missing_probe_ref",
                    {
                        "name": "CheckoutDomainProbe",
                        "module": "src/probes/checkout_probe.py",
                        "events": ["order_placed"],
                        "tests": ["tests/test_unrelated.py"],
                    },
                ),
                (
                    "escaping_module_path",
                    {
                        "name": "CheckoutDomainProbe",
                        "module": "../outside_probe.py",
                        "events": ["order_placed"],
                        "tests": ["tests/test_checkout_probe.py"],
                    },
                ),
                (
                    "escaping_test_path",
                    {
                        "name": "CheckoutDomainProbe",
                        "module": "src/probes/checkout_probe.py",
                        "events": ["order_placed"],
                        "tests": ["../outside_test.py"],
                    },
                ),
            ]
            _write_text(
                repo / "tests" / "test_unrelated.py",
                "def test_other() -> None:\n    assert 1 + 1 == 2\n",
            )
            for label, probe_entry in bad_probe_entries:
                with self.subTest(manifest_case=label):
                    manifest = _sample_manifest()
                    manifest["probes"] = [probe_entry]
                    _write_json(repo / "observability.json", manifest)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "OBS05", "W5-AgentHarness")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "OBS05", "W5-AgentHarness")

            # Red 2 (AST): new concrete probe class untested in test suite.
            _write_json(repo / "observability.json", _sample_manifest())
            untested_probe = _write_text(
                repo / "src" / "probes" / "payment_probe.py",
                (
                    "class PaymentDomainProbe:\n"
                    "    def payment_settled(self) -> None:\n"
                    "        return None\n"
                ),
            )
            rc_u, rep_u, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_u, rep_u, "OBS05", "W5-AgentHarness")

            # Green: add test referencing PaymentDomainProbe.
            _write_text(
                repo / "tests" / "test_payment_probe.py",
                (
                    "from src.probes.payment_probe import PaymentDomainProbe\n\n"
                    "def test_payment_probe() -> None:\n"
                    "    probe = PaymentDomainProbe()\n"
                    "    assert probe.payment_settled() is None\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)
            self.assertTrue(untested_probe.is_file())

    def test_obs06_synthetic_monitoring_manifest_and_ast_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # Red 1 (manifest): invalid timeout (0, bool True), empty assertions, unisolated mutation.
            bad_checks: list[tuple[str, dict[str, Any]]] = [
                (
                    "zero_timeout",
                    {
                        "name": "bad-timeout",
                        "endpoint": "https://api.example.com/health",
                        "timeout_seconds": 0,
                        "read_only": True,
                        "assertions": ["status == 200"],
                    },
                ),
                (
                    "bool_timeout_trap",
                    {
                        "name": "bool-timeout",
                        "endpoint": "https://api.example.com/health",
                        "timeout_seconds": True,
                        "read_only": True,
                        "assertions": ["status == 200"],
                    },
                ),
                (
                    "empty_assertions",
                    {
                        "name": "no-assert",
                        "endpoint": "https://api.example.com/health",
                        "timeout_seconds": 5,
                        "read_only": True,
                        "assertions": [],
                    },
                ),
                (
                    "unisolated_mutation",
                    {
                        "name": "mutating-live",
                        "endpoint": "https://api.example.com/orders",
                        "timeout_seconds": 5,
                        "read_only": False,
                        "assertions": ["status == 201"],
                    },
                ),
            ]
            for label, check in bad_checks:
                with self.subTest(manifest_check=label):
                    manifest = _sample_manifest()
                    manifest["synthetic_checks"] = [check]
                    _write_json(repo / "observability.json", manifest)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "OBS06", "W2-Parity")

            # Red 2 (AST): missing timeout, unisolated POST, missing outcome verdict.
            _write_json(repo / "observability.json", _sample_manifest())
            syn_py = repo / "src" / "checks" / "synthetic_bad.py"
            ast_variants = {
                "missing_timeout": (
                    "import requests\n"
                    "def synthetic_ping() -> bool:\n"
                    "    resp = requests.get('https://api.example.com/health')\n"
                    "    assert resp.status_code == 200\n"
                    "    return True\n"
                ),
                "bool_timeout_ast": (
                    "import requests\n"
                    "def synthetic_ping() -> bool:\n"
                    "    resp = requests.get('https://api.example.com/health', timeout=True)\n"
                    "    assert resp.status_code == 200\n"
                    "    return True\n"
                ),
                "unisolated_post": (
                    "import requests\n"
                    "def canary_write() -> bool:\n"
                    "    resp = requests.post('https://api.example.com/orders', timeout=5)\n"
                    "    assert resp.status_code == 201\n"
                    "    return True\n"
                ),
                "unisolated_sql_insert": (
                    "def synthetic_db_write(cursor) -> bool:\n"
                    "    cursor.execute('INSERT INTO orders (id) VALUES (1)')\n"
                    "    assert cursor.rowcount == 1\n"
                    "    return True\n"
                ),
                "missing_verdict": (
                    "import requests\n"
                    "def health_check_noop() -> None:\n"
                    "    requests.get('https://api.example.com/health', timeout=5)\n"
                ),
            }
            for label, code in ast_variants.items():
                with self.subTest(ast_check=label):
                    _write_text(syn_py, code)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "OBS06", "W2-Parity")

            # Green: cleanup in finally + finite timeout + explicit verdict.
            _write_text(
                syn_py,
                (
                    "import requests\n"
                    "def canary_write(cleanup) -> bool:\n"
                    "    try:\n"
                    "        resp = requests.post('https://api.example.com/orders', timeout=5)\n"
                    "        assert resp.status_code == 201\n"
                    "    finally:\n"
                    "        cleanup()\n"
                    "    return True\n"
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_ok, rep_ok)

    def test_diff_only_changed_files_and_obs05_full_suite_lookup(self) -> None:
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

            # 2) Zero-commit repo catches unstaged/untracked violations under --diff-only.
            repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(repo)
            legacy_dom = repo / "src" / "domain" / "legacy_billing.py"
            _write_text(
                legacy_dom,
                (
                    "def old_charge(amount: int) -> int:\n"
                    "    print('legacy brownfield', amount)\n"
                    "    return amount\n\n"
                    "def pure_math(x: int) -> int:\n"
                    "    return x + 1\n"
                ),
            )
            rc_zc, rep_zc, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_zc, rep_zc, "OBS01", "W3-MonolithLifecycle")
            assert rep_zc is not None
            self.assertTrue(rep_zc["diff_only"])

            # 3) Commit baseline; edit unrelated line in legacy_billing.py AND edit already-tested probe -> PASS!
            # Verifies BOTH hunk-span intersection AND OBS05 full-suite test lookup under --diff-only.
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline")
            _write_text(
                legacy_dom,
                (
                    "def old_charge(amount: int) -> int:\n"
                    "    print('legacy brownfield', amount)\n"
                    "    return amount\n\n"
                    "def pure_math(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            probe_file = repo / "src" / "probes" / "checkout_probe.py"
            probe_file.write_text(
                probe_file.read_text(encoding="utf-8") + "\n# minor probe edit\n",
                encoding="utf-8",
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

            # 4) Touch violating line -> caught (repo + single-file target!).
            _write_text(
                legacy_dom,
                (
                    "def old_charge(amount: int) -> int:\n"
                    "    print('touched violation', amount)\n"
                    "    return amount\n\n"
                    "def pure_math(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            rc_tr, rep_tr, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_tr, rep_tr, "OBS01", "W3-MonolithLifecycle")

            rc_sf, rep_sf, _, _ = _run_cli(
                [str(legacy_dom), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_sf, rep_sf, "OBS01", "W3-MonolithLifecycle")

            # 5) Untracked file union catches new violating file + new untested probe triggers OBS05.
            _git(repo, "checkout", "--", "src/domain/legacy_billing.py")
            untracked = _write_text(
                repo / "src" / "domain" / "untracked_service.py",
                "import datadog\ndef run(): return 1\n",
            )
            rc_ut, rep_ut, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ut, rep_ut, "OBS01", "W3-MonolithLifecycle")
            untracked.unlink()

            untested_new_probe = _write_text(
                repo / "src" / "probes" / "untested_new_probe.py",
                "class UntestedNewProbe:\n    def happened(self) -> None:\n        return None\n",
            )
            rc_np, rep_np, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_np, rep_np, "OBS05", "W5-AgentHarness")
            untested_new_probe.unlink()

            # Pure git mv rename of brownfield domain file is audited full-file under --diff-only.
            _git(
                repo,
                "mv",
                "src/domain/legacy_billing.py",
                "src/domain/legacy_billing_renamed.py",
            )
            rc_mv, rep_mv, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_mv, rep_mv, "OBS01", "W3-MonolithLifecycle")
            _git(
                repo,
                "mv",
                "src/domain/legacy_billing_renamed.py",
                "src/domain/legacy_billing.py",
            )

            # Manifest-wide OBS06 still fires under --diff-only even when observability.json is unchanged in diff!
            bad_manifest = _sample_manifest()
            bad_manifest["synthetic_checks"][0]["timeout_seconds"] = 0
            _write_json(repo / "observability.json", bad_manifest)
            _git(repo, "add", "observability.json")
            _git(repo, "commit", "-m", "commit bad synthetic timeout")
            rc_mw, rep_mw, _, _ = _run_cli(
                [str(repo), "--diff-only", "--json"]
            )
            self._assert_red(rc_mw, rep_mw, "OBS06", "W2-Parity")
            _write_json(repo / "observability.json", _sample_manifest())
            _git(repo, "add", "observability.json")
            _git(repo, "commit", "-m", "restore clean manifest")

            # 6) Invalid --base-ref -> exit 2 INVALID_BASE_REF.
            rc_br, rep_br, out_br, err_br = _run_cli(
                [
                    str(repo),
                    "--diff-only",
                    "--base-ref",
                    "no_such_ref_999",
                    "--json",
                ]
            )
            self._assert_fatal(rc_br, rep_br, "INVALID_BASE_REF", out_br, err_br)

            # 7) --changed-files valid vs invalid/escaping/dir.
            rc_cf, rep_cf, _, _ = _run_cli(
                [
                    str(repo),
                    "--changed-files",
                    "src/domain/legacy_billing.py",
                    "--strict",
                    "--json",
                ]
            )
            self._assert_red(rc_cf, rep_cf, "OBS01", "W3-MonolithLifecycle")

            outside_py = _write_text(root / "outside.py", "x = 1\n")
            for bad_cf in ("", "missing.py", "src/domain", str(outside_py)):
                with self.subTest(bad_changed_files=bad_cf):
                    rc_bcf, rep_bcf, out_bcf, err_bcf = _run_cli(
                        [str(repo), "--changed-files", bad_cf, "--json"]
                    )
                    self._assert_fatal(
                        rc_bcf, rep_bcf, "INVALID_CHANGED_FILES", out_bcf, err_bcf
                    )

    def test_fail_closed_exit_2_cli_json_manifest_syntax_utf8_and_symlinks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) JSON-aware CLI usage error.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal(rc_u, rep_u, "CLI_USAGE_ERROR", out_u, err_u)

            # 2) Missing target path / explicit --manifest / explicit --tests.
            rc_mp, rep_mp, out_mp, err_mp = _run_cli(
                [str(root / "missing_dir"), "--json"]
            )
            self._assert_fatal(rc_mp, rep_mp, "PATH_NOT_FOUND", out_mp, err_mp)

            rc_mm, rep_mm, out_mm, err_mm = _run_cli(
                [str(repo), "--manifest", str(repo / "nope.json"), "--json"]
            )
            self._assert_fatal(rc_mm, rep_mm, "PATH_NOT_FOUND", out_mm, err_mm)

            rc_mt, rep_mt, out_mt, err_mt = _run_cli(
                [str(repo), "--tests", str(repo / "nope_tests"), "--json"]
            )
            self._assert_fatal(rc_mt, rep_mt, "PATH_NOT_FOUND", out_mt, err_mt)

            # 3) Strict RFC-8259 JSON (NaN, Infinity) -> INVALID_JSON.
            for bad_json in ('{"probes": [], "x": NaN}', '{"probes": [], "x": Infinity}'):
                _write_text(repo / "observability.json", bad_json)
                rc_j, rep_j, out_j, err_j = _run_cli([str(repo), "--json"])
                self._assert_fatal(rc_j, rep_j, "INVALID_JSON", out_j, err_j)

            # 4) Malformed manifest containers -> INVALID_MANIFEST.
            for bad_manifest in (
                [],
                {"probes": {}},
                {"probes": ["not-a-dict"]},
                {"synthetic_checks": "invalid"},
                {"domain_paths": "src/domain"},
                {"domain_paths": [True]},
            ):
                _write_json(repo / "observability.json", bad_manifest)
                rc_im, rep_im, out_im, err_im = _run_cli([str(repo), "--json"])
                self._assert_fatal(rc_im, rep_im, "INVALID_MANIFEST", out_im, err_im)

            # 5) Non-UTF-8 manifest -> READ_ERROR.
            (repo / "observability.json").write_bytes(b"\xff\xfe\x00")
            rc_ru, rep_ru, out_ru, err_ru = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_ru, rep_ru, "READ_ERROR", out_ru, err_ru)
            _write_json(repo / "observability.json", _sample_manifest())

            # 6) SyntaxError and non-UTF-8 Python file -> SYNTAX_ERROR / READ_ERROR.
            broken_py = _write_text(repo / "src" / "broken.py", "def bad(:\n")
            rc_sy, rep_sy, out_sy, err_sy = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_sy, rep_sy, "SYNTAX_ERROR", out_sy, err_sy)
            broken_py.write_bytes(b"\x80\x81\x82")
            rc_pyu, rep_pyu, out_pyu, err_pyu = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_pyu, rep_pyu, "READ_ERROR", out_pyu, err_pyu)
            broken_py.unlink()

            # Deeply nested AST expression must not crash with unhandled RecursionError.
            deep_py = _write_text(
                repo / "src" / "deep_expr.py",
                "val = " + " + ".join(["x"] * 1200) + "\n",
            )
            rc_dp, rep_dp, out_dp, err_dp = _run_cli([str(repo), "--json"])
            self.assertIn(rc_dp, (0, 2), out_dp + err_dp)
            self.assertNotIn("Traceback", out_dp + err_dp)
            self.assertIsNotNone(rep_dp)
            deep_py.unlink()

            # 7) Auto-discovered & explicit manifest symlink escape -> SYMLINK_ESCAPE.
            ext_manifest = _write_json(
                root / "ext_observability.json", _sample_manifest()
            )
            (repo / "observability.json").unlink()
            os.symlink(ext_manifest, repo / "observability.json")
            rc_se1, rep_se1, out_se1, err_se1 = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_se1, rep_se1, "SYMLINK_ESCAPE", out_se1, err_se1)

            rc_se2, rep_se2, out_se2, err_se2 = _run_cli(
                [str(repo), "--manifest", str(repo / "observability.json"), "--json"]
            )
            self._assert_fatal(rc_se2, rep_se2, "SYMLINK_ESCAPE", out_se2, err_se2)

    def test_r2_m2_1_m2_2_compound_block_locals_and_suffixed_loggers_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # M2.1: Compound-block (try/except/with/if) local dicts & tag lists resolved for OBS03 & OBS04.
            compound_py = repo / "src" / "app" / "compound_telemetry.py"
            _write_text(
                compound_py,
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n\n"
                    "def emit_compound(metrics, ctx_mgr, uid: str, tid: str, secret_val: str, flag: bool) -> None:\n"
                    "    try:\n"
                    "        with ctx_mgr():\n"
                    "            if flag:\n"
                    "                extra_data = {'api_key': secret_val}\n"
                    "                logger.info('auth attempt', extra=extra_data)\n"
                    "                card_tags = {'user_id': uid}\n"
                    "                metrics.increment('orders', tags=card_tags)\n"
                    "    except RuntimeError:\n"
                    "        tag_list = [f'trace_id:{tid}']\n"
                    "        metrics.gauge('latency', 12, tags=tag_list)\n"
                ),
            )
            rc_c, rep_c, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_c, rep_c, "OBS03", "W1-Contract")
            self._assert_red(rc_c, rep_c, "OBS04", "W3-MonolithLifecycle")

            # Green for M2.1: compound-block locals use safe metadata and bounded low-cardinality tags.
            _write_text(
                compound_py,
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n\n"
                    "def emit_compound(metrics, ctx_mgr, flag: bool) -> None:\n"
                    "    try:\n"
                    "        with ctx_mgr():\n"
                    "            if flag:\n"
                    "                extra_data = {'api_key_masked': True}\n"
                    "                logger.info('auth attempt', extra=extra_data)\n"
                    "                card_tags = {'region': 'us-east'}\n"
                    "                metrics.increment('orders', tags=card_tags)\n"
                    "    except RuntimeError:\n"
                    "        tag_list = ['outcome:error']\n"
                    "        metrics.gauge('latency', 12, tags=tag_list)\n"
                ),
            )
            rc_cok, rep_cok, out_cok, err_cok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_cok, rep_cok, context=out_cok + err_cok)
            compound_py.unlink()

            # M2.2: Suffixed/injected logger attributes (self._audit_logger, app_logger) audited
            # for OBS02 & OBS03 while non-logger words (catalog, dialog) stay ignored.
            suffixed_py = repo / "src" / "app" / "suffixed_loggers.py"
            _write_text(
                suffixed_py,
                (
                    "class AuditService:\n"
                    "    def __init__(self, audit_logger, dialog) -> None:\n"
                    "        self._audit_logger = audit_logger\n"
                    "        self.dialog = dialog\n\n"
                    "    def process(self, app_logger, catalog, order_id: str, pw: str, access_token: str) -> None:\n"
                    "        self._audit_logger.info(f'order {order_id}')\n"
                    "        app_logger.warning('order {}'.format(order_id))\n"
                    "        self._audit_logger.info('auth', extra={'password': pw})\n"
                    "        app_logger.info('tok %s', access_token)\n"
                    "        catalog.info(f'catalog entry {order_id}')\n"
                    "        self.dialog.warning(f'dialog prompt {order_id}')\n"
                ),
            )
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            hits_o2 = self._assert_red(rc_s, rep_s, "OBS02", "W5-AgentHarness")
            hits_o3 = self._assert_red(rc_s, rep_s, "OBS03", "W1-Contract")
            self.assertEqual(len(hits_o2), 2)
            self.assertEqual(len(hits_o3), 2)

            # Green for M2.2: fix logger calls; keep catalog/dialog f-strings intact!
            _write_text(
                suffixed_py,
                (
                    "class AuditService:\n"
                    "    def __init__(self, audit_logger, dialog) -> None:\n"
                    "        self._audit_logger = audit_logger\n"
                    "        self.dialog = dialog\n\n"
                    "    def process(self, app_logger, catalog, order_id: str, password_hash: str) -> None:\n"
                    "        self._audit_logger.info('order %s', order_id)\n"
                    "        app_logger.warning('order %s', order_id)\n"
                    "        self._audit_logger.info('auth', extra={'password_hash': password_hash})\n"
                    "        app_logger.info('tok present', extra={'token_present': True})\n"
                    "        catalog.info(f'catalog entry {order_id}')\n"
                    "        self.dialog.warning(f'dialog prompt {order_id}')\n"
                ),
            )
            rc_sok, rep_sok, out_sok, err_sok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_sok, rep_sok, context=out_sok + err_sok)

    def test_r2_m2_3_m2_4_finally_non_cleanup_and_probe_test_selectors_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # M2.3 (OBS06): finally block with only non-cleanup calls (client.close() / logger.info())
            # MUST still fail OBS06; actual cleanup (delete / rollback / cleanup) passes!
            syn_py = repo / "src" / "checks" / "synthetic_finally.py"
            non_cleanup_variants = {
                "finally_client_close_only": (
                    "import requests\n"
                    "def canary_create(client) -> bool:\n"
                    "    try:\n"
                    "        resp = requests.post('https://api.example.com/orders', timeout=5)\n"
                    "        assert resp.status_code == 201\n"
                    "    finally:\n"
                    "        client.close()\n"
                    "    return True\n"
                ),
                "finally_logger_info_only": (
                    "import logging\n"
                    "import requests\n"
                    "logger = logging.getLogger(__name__)\n"
                    "def canary_create() -> bool:\n"
                    "    try:\n"
                    "        resp = requests.post('https://api.example.com/orders', timeout=5)\n"
                    "        assert resp.status_code == 201\n"
                    "    finally:\n"
                    "        logger.info('canary done')\n"
                    "    return True\n"
                ),
                "docstring_and_raise_prose_not_isolation": (
                    "import requests\n"
                    "def canary_create() -> bool:\n"
                    "    '''Runs a synthetic canary order write.'''\n"
                    "    resp = requests.post('https://api.example.com/orders', timeout=5)\n"
                    "    if resp.status_code != 201:\n"
                    "        raise RuntimeError('canary failed')\n"
                    "    return True\n"
                ),
            }
            for label, code in non_cleanup_variants.items():
                with self.subTest(finally_bad=label):
                    _write_text(syn_py, code)
                    rc_b, rep_b, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_b, rep_b, "OBS06", "W2-Parity")

            cleanup_variants = {
                "finally_http_delete": (
                    "import requests\n"
                    "def canary_create() -> bool:\n"
                    "    try:\n"
                    "        resp = requests.post('https://api.example.com/orders', timeout=5)\n"
                    "        assert resp.status_code == 201\n"
                    "    finally:\n"
                    "        requests.delete('https://api.example.com/orders/1', timeout=5)\n"
                    "    return True\n"
                ),
                "finally_rollback": (
                    "import requests\n"
                    "def canary_create(conn) -> bool:\n"
                    "    try:\n"
                    "        resp = requests.post('https://api.example.com/orders', timeout=5)\n"
                    "        assert resp.status_code == 201\n"
                    "    finally:\n"
                    "        conn.rollback()\n"
                    "    return True\n"
                ),
                "finally_cleanup_helper": (
                    "import requests\n"
                    "def canary_create(cleanup_order) -> bool:\n"
                    "    try:\n"
                    "        resp = requests.post('https://api.example.com/orders', timeout=5)\n"
                    "        assert resp.status_code == 201\n"
                    "    finally:\n"
                    "        cleanup_order()\n"
                    "    return True\n"
                ),
            }
            for label, code in cleanup_variants.items():
                with self.subTest(finally_good=label):
                    _write_text(syn_py, code)
                    rc_g, rep_g, out_g, err_g = _run_cli(
                        [str(repo), "--strict", "--json"]
                    )
                    self._assert_green(rc_g, rep_g, context=f"{label}: {out_g + err_g}")
            syn_py.unlink()

            # M2.4 (OBS05): probes[].tests validates ::func and ::Class::method selectors!
            _write_text(
                repo / "tests" / "test_checkout_probe.py",
                (
                    "import unittest\n"
                    "from src.probes.checkout_probe import CheckoutDomainProbe\n\n"
                    "def test_checkout_domain_probe() -> None:\n"
                    "    assert CheckoutDomainProbe is not None\n\n"
                    "class CheckoutProbeTests(unittest.TestCase):\n"
                    "    def test_probe_method(self) -> None:\n"
                    "        self.assertIsNotNone(CheckoutDomainProbe)\n"
                ),
            )
            bad_selectors = [
                ["tests/test_checkout_probe.py::missing_func"],
                ["tests/test_checkout_probe.py::CheckoutProbeTests::missing_method"],
                ["tests/test_checkout_probe.py::MissingClass::test_probe_method"],
            ]
            for selectors in bad_selectors:
                with self.subTest(bad_selector=selectors):
                    manifest = _sample_manifest()
                    manifest["probes"][0]["tests"] = selectors
                    _write_json(repo / "observability.json", manifest)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "OBS05", "W5-AgentHarness")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "OBS05", "W5-AgentHarness")

            # Green for M2.4: valid ::func and ::Class::method selectors both pass!
            good_manifest = _sample_manifest()
            good_manifest["probes"][0]["tests"] = [
                "tests/test_checkout_probe.py::test_checkout_domain_probe",
                "tests/test_checkout_probe.py::CheckoutProbeTests::test_probe_method",
            ]
            _write_json(repo / "observability.json", good_manifest)
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_gate2_p0_2_p0_3_p1_5_deep_ast_glob_redos_and_missing_git(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")
            _init_git_repo(repo)
            raw_sibling = repo / "assets" / "blob.bin"
            raw_sibling.parent.mkdir(parents=True, exist_ok=True)
            raw_sibling.write_bytes(b"\xff\xfe\x80\x81initial\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline")

            # Non-UTF-8 tracked sibling file under --diff-only succeeds cleanly.
            raw_sibling.write_bytes(b"\xff\xfe\x80\x81updated\x99\n")
            rc_bin, rep_bin, out_bin, err_bin = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_bin, rep_bin, context=out_bin + err_bin)

            # Missing git on PATH: --changed-files succeeds (exit 0); --diff-only -> GIT_DIFF_ERROR (exit 2).
            empty_path = root / "empty_bin"
            empty_path.mkdir()
            no_git_env = {**os.environ, "PATH": str(empty_path)}
            rc_cf, rep_cf, out_cf, err_cf = _run_cli(
                [
                    str(repo),
                    "--changed-files",
                    "src/domain/checkout.py",
                    "--strict",
                    "--json",
                ],
                env=no_git_env,
            )
            self._assert_green(rc_cf, rep_cf, context=out_cf + err_cf)

            rc_ng, rep_ng, out_ng, err_ng = _run_cli(
                [str(repo), "--diff-only", "--json"],
                env=no_git_env,
            )
            self._assert_fatal(rc_ng, rep_ng, "GIT_DIFF_ERROR", out_ng, err_ng)

            # P0-2 + Shard1 P1-5: 1000-branch elif, 1000-term + inside logging.info(...), 1000-deep unary ops.
            elif_lines = ["def deep_elif(x: int) -> int:\n", "    if x == 0:\n", "        return 0\n"]
            for idx in range(1, 1001):
                elif_lines.append(f"    elif x == {idx}:\n        return {idx}\n")
            elif_lines.append("    return -1\n")
            _write_text(repo / "src" / "app" / "deep_elif.py", "".join(elif_lines))
            _write_text(
                repo / "src" / "app" / "deep_log.py",
                (
                    "import logging\n\n"
                    "def deep_emit(val: int, flag: bool) -> bool:\n"
                    f"    logging.info('sum=%s', {' + '.join(['val'] * 1000)})\n"
                    f"    logging.info({' + '.join(['\"a\"'] * 1000)})\n"
                    f"    return {'not ' * 1000}flag\n"
                ),
            )
            rc_ast, rep_ast, out_ast, err_ast = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ast, rep_ast, context=out_ast + err_ast)

            # P0-3: exponential 12x **/ glob in domain_paths completes fast (< 2.0s) without ReDoS hang.
            _write_text(
                repo / "a" / "b" / "c" / "d" / "e" / "f" / "g" / "h" / "i" / "j" / "k" / "l" / "leaf.py",
                "def ok() -> int:\n    return 1\n",
            )
            manifest = _sample_manifest()
            manifest["domain_paths"] = ["src/domain", "**/" * 12 + "domain/**"]
            _write_json(repo / "observability.json", manifest)
            rc_g, rep_g, out_g, err_g = _run_cli(
                [str(repo), "--strict", "--json"],
                timeout=2.0,
            )
            self._assert_green(rc_g, rep_g, context=out_g + err_g)

    def test_gate2_p1_1_to_p1_7_pii_chains_canonical_cwd_subdir_verdict_and_test_ancestor(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # Shard1 P1-1: OBS03 catches PII/credential method chains.
            chains_py = repo / "src" / "app" / "pii_chains.py"
            _write_text(
                chains_py,
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n\n"
                    "def leak_chains(probe, user, access_token: str, headers: dict[str, str]) -> None:\n"
                    "    logger.info('p=%s', user.password.strip())\n"
                    "    logger.info('t=%s', access_token.lower())\n"
                    "    logger.info('h1=%s', headers['authorization'].strip())\n"
                    "    logger.info('h2=%s', headers.get('Authorization', '').strip())\n"
                    "    probe.auth_failed(val=user.api_key.replace('-', ''))\n"
                ),
            )
            rc_p1, rep_p1, _, _ = _run_cli([str(repo), "--json"])
            hits_p1 = self._assert_red(rc_p1, rep_p1, "OBS03", "W1-Contract")
            self.assertGreaterEqual(len(hits_p1), 5)

            # Shard1 P1-2: Verbatim canonical "After (Passes OBS03)" snippet passes under --strict.
            _write_text(
                chains_py,
                (
                    "import logging\n\n"
                    "logger = logging.getLogger(__name__)\n\n"
                    "def safe_auth_log(user, token_digest: str) -> None:\n"
                    "    logger.info(\n"
                    "        'auth checked',\n"
                    "        extra={\n"
                    "            'password_present': bool(user.password),\n"
                    "            'token_hash': token_digest,\n"
                    "        },\n"
                    "    )\n"
                ),
            )
            rc_p2, rep_p2, out_p2, err_p2 = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc_p2, rep_p2, context=out_p2 + err_p2)
            chains_py.unlink()

            # Shard1 P1-3: CWD decoy collision — relative --manifest / --tests prefers <target>.
            decoy_cwd = root / "decoy_cwd"
            _write_json(
                decoy_cwd / "observability.json",
                {
                    "synthetic_checks": [
                        {
                            "name": "broken-decoy",
                            "endpoint": "https://api.example.com/health",
                            "timeout_seconds": 0,
                            "read_only": True,
                            "assertions": [],
                        }
                    ]
                },
            )
            _write_text(
                decoy_cwd / "tests" / "test_decoy.py",
                "def test_nothing() -> None:\n    assert 1 == 1\n",
            )
            rc_p3, rep_p3, out_p3, err_p3 = _run_cli(
                [
                    str(repo),
                    "--manifest",
                    "observability.json",
                    "--tests",
                    "tests",
                    "--strict",
                    "--json",
                ],
                cwd=decoy_cwd,
            )
            self._assert_green(rc_p3, rep_p3, context=out_p3 + err_p3)

            # Shard1 P1-4: Subdirectory target src/ with root manifest resolves probes[], domain_paths,
            # and probe_adapter_paths accurately!
            manifest = _sample_manifest()
            manifest["domain_paths"] = ["src/domain", "src/custom_biz"]
            manifest["probe_adapter_paths"] = ["src/probes", "src/custom_adapters"]
            _write_json(repo / "observability.json", manifest)
            _write_text(
                repo / "src" / "custom_adapters" / "dd_adapter.py",
                "import datadog\nCLIENT = datadog\n",
            )
            custom_biz_py = _write_text(
                repo / "src" / "custom_biz" / "orders.py",
                "def place(probe) -> None:\n    probe.order_placed('u1', 'us-east')\n",
            )
            rc_p4g, rep_p4g, out_p4g, err_p4g = _run_cli(
                [
                    str(repo / "src"),
                    "--manifest",
                    "observability.json",
                    "--tests",
                    "tests",
                    "--strict",
                    "--json",
                ],
                cwd=repo,
            )
            self._assert_green(rc_p4g, rep_p4g, context=out_p4g + err_p4g)

            _write_text(
                custom_biz_py,
                "def place() -> None:\n    print('domain stdout leak')\n",
            )
            rc_p4r, rep_p4r, _, _ = _run_cli(
                [
                    str(repo / "src"),
                    "--manifest",
                    "observability.json",
                    "--tests",
                    "tests",
                    "--strict",
                    "--json",
                ],
                cwd=repo,
            )
            self._assert_red(rc_p4r, rep_p4r, "OBS01", "W3-MonolithLifecycle")
            _write_text(
                custom_biz_py,
                "def place(probe) -> None:\n    probe.order_placed('u1', 'us-east')\n",
            )

            # Shard1 P1-6: OBS06 passes idiomatic if/return True/return False while rejecting bare return True / -1.
            verdict_py = repo / "src" / "checks" / "synthetic_verdict.py"
            _write_text(
                verdict_py,
                (
                    "import requests\n\n"
                    "def synthetic_status_check() -> bool:\n"
                    "    resp = requests.get('https://api.example.com/health', timeout=5)\n"
                    "    if resp.status_code == 200:\n"
                    "        return True\n"
                    "    return False\n"
                ),
            )
            rc_p6g, rep_p6g, out_p6g, err_p6g = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_p6g, rep_p6g, context=out_p6g + err_p6g)

            for bare_ret in ("return True", "return -1"):
                with self.subTest(unconditional_return=bare_ret):
                    _write_text(
                        verdict_py,
                        (
                            "import requests\n\n"
                            "def synthetic_status_check():\n"
                            "    requests.get('https://api.example.com/health', timeout=5)\n"
                            f"    {bare_ret}\n"
                        ),
                    )
                    rc_p6r, rep_p6r, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_p6r, rep_p6r, "OBS06", "W2-Parity")
            verdict_py.unlink()

            # Shard1 P1-7: Single-file target under temp path with test_* ancestor dir STILL triggers OBS01!
            nested_billing = _write_text(
                root / "test_cli_case" / "src" / "domain" / "billing.py",
                (
                    "import datadog\n\n"
                    "def charge(amount: int) -> int:\n"
                    "    print('charging', amount)\n"
                    "    return amount\n"
                ),
            )
            rc_p7, rep_p7, _, _ = _run_cli([str(nested_billing), "--json"])
            hits_p7 = self._assert_red(rc_p7, rep_p7, "OBS01", "W3-MonolithLifecycle")
            self.assertGreaterEqual(len(hits_p7), 2)


if __name__ == "__main__":
    unittest.main()
