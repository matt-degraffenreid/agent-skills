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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_domain_boundaries.py."""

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
    / "bounded-context-and-domain-modeling"
    / "scripts"
    / "check_domain_boundaries.py"
)
TOOL_NAME = "check_domain_boundaries"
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
    """Runs check_domain_boundaries.py via python3 -B subprocess."""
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
            "GIT_AUTHOR_NAME": "Domain Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Domain Tester",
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
    _git(repo, "config", "user.name", "Domain Tester")
    _git(repo, "config", "commit.gpgsign", "false")


def _sample_context_map() -> dict[str, Any]:
    """Returns a clean context_map.json with two contexts, shared kernel, and aggregates."""
    return {
        "contexts": {
            "billing": {
                "paths": ["src/billing"],
                "public_facades": ["src/billing/facade.py"],
                "aggregates": {
                    "Order": {
                        "root": "src/billing/domain/order_aggregate.py",
                        "internal_entities": ["OrderLine"],
                        "internal_modules": ["src/billing/order_line.py"],
                    }
                },
            },
            "shipping": {
                "paths": ["src/shipping"],
                "public_facades": ["src/shipping/api.py"],
            },
        },
        "shared_kernel": ["src/shared"],
        "domain_paths": ["src/billing/domain", "src/shipping/domain"],
        "value_object_paths": ["src/shared/vo"],
        "anemic_min_fields": 3,
    }


def _sample_glossary() -> dict[str, Any]:
    """Returns a clean glossary.json with ubiquitous terms and banned synonyms."""
    return {
        "context": "commerce",
        "terms": {
            "Order": "Confirmed purchase commitment owned by a customer.",
            "Invoice": "Immutable financial billing record issued after checkout.",
            "Shipment": "Physical parcel dispatched from a fulfillment hub.",
        },
        "banned_synonyms": {
            "Bill": "Invoice",
            "shopping_cart": "Order",
            "line item": "OrderLine",
        },
    }


def _populate_clean_repo(repo: Path) -> Path:
    """Creates a clean repository satisfying DDD01-DDD06 and false-positive guards."""
    _write_json(repo / "context_map.json", _sample_context_map())
    _write_json(repo / "glossary.json", _sample_glossary())

    # Shared Kernel Value Objects (frozen dataclass, NamedTuple, custom __setattr__).
    _write_text(
        repo / "src" / "shared" / "money.py",
        (
            "from dataclasses import dataclass\n"
            "from decimal import Decimal\n\n"
            "@dataclass(frozen=True)\n"
            "class Money:\n"
            "    amount: Decimal\n"
            "    currency: str\n"
            "    tags: tuple[str, ...] = ()\n"
        ),
    )
    _write_text(
        repo / "src" / "shared" / "vo" / "coordinates.py",
        (
            "from typing import NamedTuple\n\n"
            "class Coordinates(NamedTuple):\n"
            "    latitude: float\n"
            "    longitude: float\n\n"
            "class EmailVO:\n"
            "    def __init__(self, raw: str) -> None:\n"
            "        object.__setattr__(self, 'raw', raw)\n\n"
            "    def __setattr__(self, name: str, value: object) -> None:\n"
            "        raise AttributeError(f'EmailVO is immutable: {name}')\n"
        ),
    )

    # Billing context: internal entity, internal module, aggregate root, facade, exempt DTOs.
    _write_text(
        repo / "src" / "billing" / "order_line.py",
        (
            "from dataclasses import dataclass\n\n"
            "@dataclass(frozen=True)\n"
            "class OrderLine:\n"
            "    sku: str\n"
            "    quantity: int\n"
            "    unit_cents: int\n"
        ),
    )
    _write_text(
        repo / "src" / "billing" / "internal_ledger.py",
        (
            "def compute_balance(entries: tuple[int, ...]) -> int:\n"
            "    return sum(entries)\n"
        ),
    )
    _write_text(
        repo / "src" / "billing" / "domain" / "order_aggregate.py",
        (
            "import copy\n"
            "from types import MappingProxyType\n"
            "from billing.order_line import OrderLine\n\n"
            "class Order:\n"
            "    def __init__(self, order_id: str, customer_id: str, currency: str) -> None:\n"
            "        self.order_id = order_id\n"
            "        self.customer_id = customer_id\n"
            "        self.currency = currency\n"
            "        self._items: list[OrderLine] = []\n"
            "        self._labels: dict[str, str] = {}\n"
            "        self._flags: set[str] = set()\n\n"
            "    @property\n"
            "    def items(self) -> tuple[OrderLine, ...]:\n"
            "        return tuple(self._items)\n\n"
            "    def items_copy(self) -> list[OrderLine]:\n"
            "        return self._items.copy()\n\n"
            "    def items_slice(self) -> list[OrderLine]:\n"
            "        return self._items[:]\n\n"
            "    def items_list_copy(self) -> list[OrderLine]:\n"
            "        return list(self._items)\n\n"
            "    def labels_readonly(self) -> MappingProxyType:\n"
            "        return MappingProxyType(self._labels)\n\n"
            "    def labels_copy(self) -> dict[str, str]:\n"
            "        return dict(self._labels)\n\n"
            "    def flags_frozen(self) -> frozenset[str]:\n"
            "        return frozenset(self._flags)\n\n"
            "    def flags_set_copy(self) -> set[str]:\n"
            "        return set(self._flags)\n\n"
            "    def deep_items(self) -> list[OrderLine]:\n"
            "        return copy.deepcopy(self._items)\n\n"
            "    def shallow_items(self) -> list[OrderLine]:\n"
            "        return copy.copy(self._items)\n\n"
            "    def add_line(self, sku: str, qty: int, unit_cents: int) -> None:\n"
            "        if qty <= 0:\n"
            "            raise ValueError('quantity must be positive')\n"
            "        self._items.append(OrderLine(sku=sku, quantity=qty, unit_cents=unit_cents))\n\n"
            "    def total_cents(self) -> int:\n"
            "        return sum(line.quantity * line.unit_cents for line in self._items)\n"
        ),
    )
    _write_text(
        repo / "src" / "billing" / "domain" / "exempt_types.py",
        (
            "from abc import ABC, abstractmethod\n"
            "from dataclasses import dataclass\n"
            "from enum import Enum\n"
            "from typing import NamedTuple, Protocol, TypedDict\n\n"
            "class OrderDTO:\n"
            "    order_id: str\n"
            "    customer_id: str\n"
            "    status: str\n"
            "    currency: str\n\n"
            "class CreateOrderRequest:\n"
            "    customer_id: str\n"
            "    sku: str\n"
            "    quantity: int\n\n"
            "class OrderResponse:\n"
            "    order_id: str\n"
            "    total_cents: int\n"
            "    currency: str\n\n"
            "class OrderEvent:\n"
            "    event_id: str\n"
            "    order_id: str\n"
            "    occurred_at: str\n\n"
            "class OrderConfig:\n"
            "    max_items: int\n"
            "    currency: str\n"
            "    region: str\n\n"
            "@dataclass(frozen=True)\n"
            "class FrozenSnapshot:\n"
            "    a: str\n"
            "    b: str\n"
            "    c: int\n\n"
            "class OrderTuple(NamedTuple):\n"
            "    a: str\n"
            "    b: str\n"
            "    c: int\n\n"
            "class OrderPayload(TypedDict):\n"
            "    a: str\n"
            "    b: str\n"
            "    c: int\n\n"
            "class OrderStatus(Enum):\n"
            "    DRAFT = 'draft'\n"
            "    CONFIRMED = 'confirmed'\n"
            "    CANCELLED = 'cancelled'\n\n"
            "class OrderPort(Protocol):\n"
            "    order_id: str\n"
            "    customer_id: str\n"
            "    currency: str\n\n"
            "class AbstractOrder(ABC):\n"
            "    order_id: str\n"
            "    customer_id: str\n"
            "    currency: str\n\n"
            "    @abstractmethod\n"
            "    def state(self) -> str:\n"
            "        raise NotImplementedError\n\n"
            "class OrderError(Exception):\n"
            "    code: str\n"
            "    detail: str\n"
            "    retryable: bool\n\n"
            "class LegacyProjection:  # ddd: allow-anemic -- read-model row\n"
            "    order_id: str\n"
            "    customer_id: str\n"
            "    currency: str\n"
        ),
    )
    _write_text(
        repo / "src" / "billing" / "facade.py",
        (
            "from billing.internal_ledger import compute_balance\n"
            "from shared.money import Money\n\n"
            "def billing_cycle_summary(entries: tuple[int, ...]) -> int:\n"
            "    return compute_balance(entries)\n\n"
            "def invoice_currency(money: Money) -> str:\n"
            "    return money.currency\n"
        ),
    )

    # Shipping context: valid facade import, non-VO EmailSender/AddressService, stdlib guards.
    _write_text(
        repo / "src" / "shipping" / "api.py",
        (
            "from billing.facade import billing_cycle_summary\n"
            "from shared.money import Money\n\n"
            "def dispatch_summary(entries: tuple[int, ...], fee: Money) -> tuple[int, str]:\n"
            "    return billing_cycle_summary(entries), fee.currency\n"
        ),
    )
    _write_text(
        repo / "src" / "shipping" / "notifiers.py",
        (
            "import os\n"
            "import sys\n\n"
            "class EmailSender:\n"
            "    def __init__(self, endpoint: str) -> None:\n"
            "        self.endpoint = endpoint\n"
            "        self.sent_count = 0\n\n"
            "    def send(self, recipient: str) -> None:\n"
            "        self.sent_count += 1\n"
            "        local_log: list[str] = []\n"
            "        local_log.append(recipient)\n\n"
            "class AddressService:\n"
            "    def __init__(self, region: str) -> None:\n"
            "        self.region = region\n\n"
            "    def normalize_env(self) -> None:\n"
            "        sys.path.append('vendor_plugins')\n"
            "        os.environ['SHIPPING_REGION'] = self.region\n"
        ),
    )

    # Test file containing banned synonym should be ignored by DDD06.
    _write_text(
        repo / "tests" / "test_order_fixture.py",
        (
            "def test_shopping_cart_alias_ignored() -> None:\n"
            "    shopping_cart = ['sku-1']\n"
            "    assert len(shopping_cart) == 1\n"
        ),
    )
    return repo


class _DomainBoundaryAssertionMixin(unittest.TestCase):
    """Shared black-box JSON contract assertions for check_domain_boundaries.py."""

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


class CheckDomainBoundariesTests(_DomainBoundaryAssertionMixin):
    """Acceptance, Red->Green mutation, --strict, --diff-only, and fail-closed tests."""

    def test_clean_repo_text_json_bom_and_absent_optional_manifests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # 1) Strict JSON clean pass.
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc, rep, context=out + err)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("src/billing/domain/order_aggregate.py", rep["checked_files"])

            # 2) Text mode clean pass without traceback.
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertNotIn("Traceback", out_txt + err_txt)

            # 3) UTF-8 BOM Python and JSON manifests parse cleanly.
            (repo / "src" / "shipping" / "bom_clean.py").write_bytes(
                "\ufeffdef pure_ship_weight(grams: int) -> int:\n    return grams\n".encode(
                    "utf-8"
                )
            )
            (repo / "glossary.json").write_bytes(
                ("\ufeff" + json.dumps(_sample_glossary(), indent=2) + "\n").encode(
                    "utf-8"
                )
            )
            rc_bom, rep_bom, out_bom, err_bom = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_bom, rep_bom, context=out_bom + err_bom)

            # 4) Explicit --context-map and --glossary flags pass cleanly.
            rc_ex, rep_ex, out_ex, err_ex = _run_cli(
                [
                    str(repo),
                    "--context-map",
                    str(repo / "context_map.json"),
                    "--glossary",
                    str(repo / "glossary.json"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_ex, rep_ex, context=out_ex + err_ex)

            # 5) Absent optional manifests (both context_map.json and glossary.json deleted).
            (repo / "context_map.json").unlink()
            (repo / "glossary.json").unlink()
            rc_nm, rep_nm, out_nm, err_nm = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_nm, rep_nm, context=out_nm + err_nm)

            # 6) Zero bytecode artifacts created inside target repo.
            self.assertEqual(list(repo.rglob("__pycache__")), [])
            self.assertEqual(list(repo.rglob("*.pyc")), [])

    def test_ddd01_cross_bounded_context_internal_imports_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            shipping_mod = repo / "src" / "shipping" / "violator.py"

            bad_imports = {
                "src_stripped_from_import": (
                    "from billing.internal_ledger import compute_balance\n"
                    "def run() -> int:\n    return compute_balance((1, 2))\n"
                ),
                "from_pkg_submodule_import": (
                    "from billing import internal_ledger\n"
                    "def run() -> int:\n    return internal_ledger.compute_balance((1,))\n"
                ),
                "direct_dotted_import": (
                    "import billing.internal_ledger\n"
                    "def run() -> int:\n    return billing.internal_ledger.compute_balance((1,))\n"
                ),
                "relative_cross_context_import": (
                    "from ..billing.internal_ledger import compute_balance\n"
                    "def run() -> int:\n    return compute_balance((1,))\n"
                ),
            }
            for label, src in bad_imports.items():
                with self.subTest(variant=label):
                    _write_text(shipping_mod, src)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "DDD01", "W1-Contract")

            # Green: switch to billing public facade + shared kernel.
            _write_text(
                shipping_mod,
                (
                    "from billing.facade import billing_cycle_summary\n"
                    "from shared.money import Money\n"
                    "def run(fee: Money) -> tuple[int, str]:\n"
                    "    return billing_cycle_summary((1, 2)), fee.currency\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ddd02_mutable_value_objects_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            vo_file = repo / "src" / "shared" / "vo" / "bad_vo.py"

            bad_vos = {
                "unfrozen_dataclass_vo": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass\n"
                    "class QuantityVO:\n"
                    "    value: int\n"
                ),
                "exact_name_money_unfrozen": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass\n"
                    "class Address:\n"
                    "    city: str\n"
                ),
                "setter_property_on_vo": (
                    "class DiscountValueObject:\n"
                    "    def __init__(self, pct: int) -> None:\n"
                    "        self._pct = pct\n\n"
                    "    @property\n"
                    "    def pct(self) -> int:\n"
                    "        return self._pct\n\n"
                    "    @pct.setter\n"
                    "    def pct(self, val: int) -> None:\n"
                    "        self._pct = val\n"
                ),
                "mutating_method_on_vo": (
                    "class Percentage:\n"
                    "    def __init__(self, bps: int) -> None:\n"
                    "        self.bps = bps\n\n"
                    "    def set_bps(self, bps: int) -> None:\n"
                    "        self.bps = bps\n"
                ),
                "frozen_vo_with_mutable_list_field": (
                    "from dataclasses import dataclass, field\n\n"
                    "@dataclass(frozen=True)\n"
                    "class TagSetVO:\n"
                    "    labels: list[str] = field(default_factory=list)\n"
                ),
                "frozen_vo_with_mutable_class_container": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class CurrencyVO:\n"
                    "    code: str\n"
                    "    RATES = {}\n"
                ),
                "vo_with_annotated_class_list": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class RateVO:\n"
                    "    code: str\n"
                    "    TAGS: list[str] = []\n"
                ),
            }
            for label, src in bad_vos.items():
                with self.subTest(variant=label):
                    _write_text(vo_file, src)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "DDD02", "W1-Contract")

            # Green: immutable frozen dataclass with tuple/frozenset fields.
            _write_text(
                vo_file,
                (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class QuantityVO:\n"
                    "    value: int\n"
                    "    labels: tuple[str, ...] = ()\n"
                    "    flags: frozenset[str] = frozenset()\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ddd03_encapsulated_collection_leak_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            leak_file = repo / "src" / "billing" / "domain" / "catalog.py"

            leaks = {
                "property_returns_list": (
                    "class Catalog:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._entries: list[str] = []\n\n"
                    "    @property\n"
                    "    def entries(self) -> list[str]:\n"
                    "        return self._entries\n\n"
                    "    def add_entry(self, sku: str) -> None:\n"
                    "        self._entries.append(sku)\n"
                ),
                "getter_returns_dict": (
                    "class Catalog:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._prices: dict[str, int] = {}\n\n"
                    "    def get_prices(self) -> dict[str, int]:\n"
                    "        return self._prices\n\n"
                    "    def register(self, sku: str, cents: int) -> None:\n"
                    "        self._prices[sku] = cents\n"
                ),
                "dataclass_default_factory_set_leak": (
                    "from dataclasses import dataclass, field\n\n"
                    "@dataclass\n"
                    "class Catalog:\n"
                    "    _tags: set[str] = field(default_factory=set)\n\n"
                    "    @property\n"
                    "    def tags(self) -> set[str]:\n"
                    "        return self._tags\n\n"
                    "    def tag(self, label: str) -> None:\n"
                    "        self._tags.add(label)\n"
                ),
            }
            for label, src in leaks.items():
                with self.subTest(variant=label):
                    _write_text(leak_file, src)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "DDD03", "W3-MonolithLifecycle")

            # Green: defensive copies and immutable wrappers.
            _write_text(
                leak_file,
                (
                    "from types import MappingProxyType\n\n"
                    "class Catalog:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._entries: list[str] = []\n"
                    "        self._prices: dict[str, int] = {}\n"
                    "        self._tags: set[str] = set()\n\n"
                    "    @property\n"
                    "    def entries(self) -> tuple[str, ...]:\n"
                    "        return tuple(self._entries)\n\n"
                    "    def get_prices(self) -> MappingProxyType:\n"
                    "        return MappingProxyType(self._prices)\n\n"
                    "    @property\n"
                    "    def tags(self) -> frozenset[str]:\n"
                    "        return frozenset(self._tags)\n\n"
                    "    def register(self, sku: str, cents: int) -> None:\n"
                    "        self._entries.append(sku)\n"
                    "        self._prices[sku] = cents\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ddd04_anemic_domain_model_and_strict_promotion_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            anemic_file = repo / "src" / "billing" / "domain" / "invoice.py"

            # Red 1: domain entity with 3 fields and only trivial getters/to_dict -> WARNING / strict ERROR.
            _write_text(
                anemic_file,
                (
                    "class Invoice:\n"
                    "    def __init__(self, invoice_id: str, total_cents: int, status: str) -> None:\n"
                    "        self.invoice_id = invoice_id\n"
                    "        self.total_cents = total_cents\n"
                    "        self.status = status\n\n"
                    "    def get_status(self) -> str:\n"
                    "        return self.status\n\n"
                    "    def to_dict(self) -> dict[str, object]:\n"
                    "        return {'id': self.invoice_id, 'total': self.total_cents, 'status': self.status}\n"
                ),
            )
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            self._assert_warning(rc_w, rep_w, "DDD04", "W3-MonolithLifecycle")

            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_s, rep_s, "DDD04", "W3-MonolithLifecycle")

            # Custom --anemic-min-fields 4 raises threshold above 3 fields -> Green!
            rc_th, rep_th, out_th, err_th = _run_cli(
                [str(repo), "--anemic-min-fields", "4", "--strict", "--json"]
            )
            self._assert_green(rc_th, rep_th, context=out_th + err_th)

            # Red 2: procedural *Service mutating >= 2 attributes on passed entity parameter.
            _write_text(
                anemic_file,
                (
                    "class Invoice:\n"
                    "    def __init__(self, invoice_id: str, total_cents: int, status: str) -> None:\n"
                    "        self.invoice_id = invoice_id\n"
                    "        self.total_cents = total_cents\n"
                    "        self.status = status\n\n"
                    "    def mark_paid(self, reference: str) -> None:\n"
                    "        if self.status == 'paid':\n"
                    "            raise ValueError('already paid')\n"
                    "        self.status = f'paid:{reference}'\n\n"
                    "class InvoiceService:\n"
                    "    def settle(self, invoice: Invoice) -> None:\n"
                    "        invoice.status = 'paid'\n"
                    "        invoice.total_cents = 0\n"
                ),
            )
            rc_sw, rep_sw, _, _ = _run_cli([str(repo), "--json"])
            self._assert_warning(rc_sw, rep_sw, "DDD04", "W3-MonolithLifecycle")
            rc_ss, rep_ss, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_ss, rep_ss, "DDD04", "W3-MonolithLifecycle")

            # Green: delegate state transition to Invoice entity method.
            _write_text(
                anemic_file,
                (
                    "class Invoice:\n"
                    "    def __init__(self, invoice_id: str, total_cents: int, status: str) -> None:\n"
                    "        self.invoice_id = invoice_id\n"
                    "        self.total_cents = total_cents\n"
                    "        self.status = status\n\n"
                    "    def mark_paid(self, reference: str) -> None:\n"
                    "        if self.status == 'paid':\n"
                    "            raise ValueError('already paid')\n"
                    "        self.status = f'paid:{reference}'\n\n"
                    "class InvoiceService:\n"
                    "    def settle(self, invoice: Invoice, reference: str) -> None:\n"
                    "        invoice.mark_paid(reference)\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ddd05_aggregate_root_mutation_and_internal_entity_leak_red_to_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            service_file = repo / "src" / "billing" / "order_service.py"

            bad_mutations = {
                "direct_nested_append": (
                    "def add_bonus(order, item) -> None:\n"
                    "    order.line_items.append(item)\n"
                ),
                "two_hop_self_order_items_append": (
                    "class OrderCoordinator:\n"
                    "    def __init__(self, order) -> None:\n"
                    "        self.order = order\n\n"
                    "    def append_bonus(self, item) -> None:\n"
                    "        self.order.items.append(item)\n"
                ),
                "nested_dict_subscript_assign": (
                    "def stamp_meta(order) -> None:\n"
                    "    order.metadata['channel'] = 'web'\n"
                ),
                "nested_dict_subscript_del": (
                    "def clear_meta(order) -> None:\n"
                    "    del order.metadata['channel']\n"
                ),
                "nested_set_add_and_clear": (
                    "def tag_order(order) -> None:\n"
                    "    order.flags.add('expedited')\n"
                ),
                "import_internal_entity_outside_root": (
                    "from billing.order_line import OrderLine\n\n"
                    "def build_line() -> OrderLine:\n"
                    "    return OrderLine(sku='A1', quantity=1, unit_cents=100)\n"
                ),
            }
            for label, src in bad_mutations.items():
                with self.subTest(variant=label):
                    _write_text(service_file, src)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "DDD05", "W1-Contract")

            # Green: call Aggregate Root method; stdlib sys.path.append stays clean.
            _write_text(
                service_file,
                (
                    "import sys\n\n"
                    "class OrderCoordinator:\n"
                    "    def __init__(self, order) -> None:\n"
                    "        self.order = order\n\n"
                    "    def add_sku(self, sku: str) -> None:\n"
                    "        sys.path.append('plugins')\n"
                    "        self.order.add_line(sku=sku, qty=1, unit_cents=500)\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_ddd06_ubiquitous_language_glossary_drift_red_to_green(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # Red 1: empty definition in glossary.json -> WARNING / strict ERROR.
            bad_glossary = _sample_glossary()
            bad_glossary["terms"]["Invoice"] = "   "
            _write_json(repo / "glossary.json", bad_glossary)
            rc_gw, rep_gw, _, _ = _run_cli([str(repo), "--json"])
            self._assert_warning(rc_gw, rep_gw, "DDD06", "W2-Parity")
            rc_gs, rep_gs, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_gs, rep_gs, "DDD06", "W2-Parity")

            # Restore clean glossary; also verify deprecated_synonyms alias works.
            _write_json(repo / "glossary.json", _sample_glossary())
            drift_file = repo / "src" / "billing" / "domain" / "drift.py"
            drift_variants = {
                "camelcase_whole_token_bill": (
                    "class CustomerBill:\n"
                    "    def total(self) -> int:\n        return 0\n"
                ),
                "multi_word_snake_shopping_cart": (
                    "def create_shopping_cart() -> dict[str, int]:\n"
                    "    return {}\n"
                ),
                "multi_word_space_line_item_camelcase": (
                    "class OrderSummary:\n"
                    "    line_item: str\n\n"
                    "    def describe(self) -> str:\n        return self.line_item\n"
                ),
            }
            for label, src in drift_variants.items():
                with self.subTest(variant=label):
                    _write_text(drift_file, src)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "DDD06", "W2-Parity")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "DDD06", "W2-Parity")

            # Also verify deprecated_synonyms alias triggers DDD06 identically.
            alias_glossary = {
                "terms": _sample_glossary()["terms"],
                "deprecated_synonyms": {"trolley": "Order"},
            }
            _write_json(repo / "glossary.json", alias_glossary)
            _write_text(
                drift_file,
                "def build_trolley() -> dict[str, int]:\n    return {}\n",
            )
            rc_as, rep_as, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_as, rep_as, "DDD06", "W2-Parity")

            # Green: rename to canonical ubiquitous language terms (plus substring guard billing_cycle).
            _write_json(repo / "glossary.json", _sample_glossary())
            _write_text(
                drift_file,
                (
                    "class CustomerInvoice:\n"
                    "    order_line: str\n\n"
                    "    def billing_cycle_code(self) -> str:\n"
                    "        return self.order_line\n"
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

            # 2) Git repo with pre-existing legacy violation committed on baseline.
            repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(repo)
            legacy_file = _write_text(
                repo / "src" / "shipping" / "legacy.py",
                (
                    "from billing.internal_ledger import compute_balance\n\n"
                    "def legacy_call() -> int:\n"
                    "    return compute_balance((1,))\n\n"
                    "def clean_helper(x: int) -> int:\n"
                    "    return x + 1\n"
                ),
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline")

            # Edit only untouched clean line -> pre-existing DDD01 suppressed!
            _write_text(
                legacy_file,
                (
                    "from billing.internal_ledger import compute_balance\n\n"
                    "def legacy_call() -> int:\n"
                    "    return compute_balance((1,))\n\n"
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

            # Touch violating import line -> DDD01 caught under --diff-only!
            _write_text(
                legacy_file,
                (
                    "from billing.internal_ledger import compute_balance as bal\n\n"
                    "def legacy_call() -> int:\n"
                    "    return bal((1,))\n\n"
                    "def clean_helper(x: int) -> int:\n"
                    "    return x + 2\n"
                ),
            )
            rc_tr, rep_tr, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_tr, rep_tr, "DDD01", "W1-Contract")

            # Restore legacy_file; add untracked violating file -> caught by tracked+untracked union!
            _git(repo, "checkout", "--", "src/shipping/legacy.py")
            untracked = _write_text(
                repo / "src" / "shipping" / "new_untracked.py",
                "def mutate(order) -> None:\n    order.line_items.append('x')\n",
            )
            rc_ut, rep_ut, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ut, rep_ut, "DDD05", "W1-Contract")
            untracked.unlink()

            # Manifest-wide glossary missing-definition check stays active under --diff-only!
            bad_gl = _sample_glossary()
            bad_gl["terms"]["Order"] = ""
            _write_json(repo / "glossary.json", bad_gl)
            rc_gl, rep_gl, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_gl, rep_gl, "DDD06", "W2-Parity")
            _git(repo, "checkout", "--", "glossary.json")

            # Invalid and leading-dash --base-ref -> exit 2 INVALID_BASE_REF.
            for bad_ref in ("no_such_ref_999", "--exec=bad", "   "):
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

            # --changed-files valid catches legacy violation; invalid fails closed exit 2.
            rc_cf, rep_cf, _, _ = _run_cli(
                [
                    str(repo),
                    "--changed-files",
                    "src/shipping/legacy.py",
                    "--json",
                ]
            )
            self._assert_red(rc_cf, rep_cf, "DDD01", "W1-Contract")
            assert rep_cf is not None
            self.assertTrue(rep_cf["diff_only"])

            outside = _write_text(root / "outside.py", "x = 1\n")
            for bad_cf in ("", "missing.py", "src/shipping", str(outside)):
                with self.subTest(bad_changed_files=bad_cf):
                    rc_bcf, rep_bcf, out_bcf, err_bcf = _run_cli(
                        [str(repo), "--changed-files", bad_cf, "--json"]
                    )
                    self._assert_fatal(
                        rc_bcf, rep_bcf, "INVALID_CHANGED_FILES", out_bcf, err_bcf
                    )

    def test_fail_closed_exit_2_inputs_json_syntax_utf8_symlinks_and_flags(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) JSON-aware CLI usage error.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal(rc_u, rep_u, "CLI_USAGE_ERROR", out_u, err_u)

            # 2) Out-of-range numeric threshold (--anemic-min-fields <= 0).
            for bad_val in ("0", "-3"):
                with self.subTest(anemic_min_fields=bad_val):
                    rc_n, rep_n, out_n, err_n = _run_cli(
                        [str(repo), "--anemic-min-fields", bad_val, "--json"]
                    )
                    self._assert_fatal(
                        rc_n,
                        rep_n,
                        {"INVALID_ARGUMENT", "CLI_USAGE_ERROR"},
                        out_n,
                        err_n,
                    )

            # 3) Missing root path and missing explicit manifests.
            rc_mp, rep_mp, out_mp, err_mp = _run_cli(
                [str(root / "missing_dir"), "--json"]
            )
            self._assert_fatal(
                rc_mp, rep_mp, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_mp, err_mp
            )
            for flag in ("--context-map", "--glossary"):
                rc_mf, rep_mf, out_mf, err_mf = _run_cli(
                    [str(repo), flag, str(repo / "missing.json"), "--json"]
                )
                self._assert_fatal(
                    rc_mf,
                    rep_mf,
                    {"PATH_NOT_FOUND", "INVALID_PATH"},
                    out_mf,
                    err_mf,
                )

            # 4) Malformed & non-finite JSON (NaN, Infinity) -> INVALID_JSON.
            for bad_json in (
                "{broken",
                '{"contexts": {}, "x": NaN}',
                '{"contexts": {}, "x": Infinity}',
            ):
                _write_text(repo / "context_map.json", bad_json)
                rc_j, rep_j, out_j, err_j = _run_cli([str(repo), "--json"])
                self._assert_fatal(rc_j, rep_j, "INVALID_JSON", out_j, err_j)
            _write_json(repo / "context_map.json", _sample_context_map())

            # 5) Non-UTF-8 manifest and Python source -> READ_ERROR.
            (repo / "glossary.json").write_bytes(b"\xff\xfe\x00")
            rc_rg, rep_rg, out_rg, err_rg = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_rg, rep_rg, "READ_ERROR", out_rg, err_rg)
            _write_json(repo / "glossary.json", _sample_glossary())

            broken_py = _write_text(repo / "src" / "broken.py", "def oops(:\n")
            rc_sy, rep_sy, out_sy, err_sy = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_sy, rep_sy, "SYNTAX_ERROR", out_sy, err_sy)
            broken_py.write_bytes(b"\x80\x81\x82")
            rc_pyu, rep_pyu, out_pyu, err_pyu = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_pyu, rep_pyu, "READ_ERROR", out_pyu, err_pyu)
            broken_py.unlink()

            # 6) Escaping symlink for auto-discovered & explicit manifest -> SYMLINK_ESCAPE.
            ext_map = _write_json(root / "ext_context_map.json", _sample_context_map())
            (repo / "context_map.json").unlink()
            os.symlink(ext_map, repo / "context_map.json")
            rc_se1, rep_se1, out_se1, err_se1 = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_se1, rep_se1, "SYMLINK_ESCAPE", out_se1, err_se1)

            rc_se2, rep_se2, out_se2, err_se2 = _run_cli(
                [
                    str(repo),
                    "--context-map",
                    str(repo / "context_map.json"),
                    "--json",
                ]
            )
            self._assert_fatal(rc_se2, rep_se2, "SYMLINK_ESCAPE", out_se2, err_se2)

            # Restore manifest; escaping symlink inside src/ walk is safely skipped.
            (repo / "context_map.json").unlink()
            _write_json(repo / "context_map.json", _sample_context_map())
            ext_py = _write_text(root / "ext_bad.py", "def oops(:\n")
            os.symlink(ext_py, repo / "src" / "shipping" / "escape_link.py")
            rc_sk, rep_sk, out_sk, err_sk = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_sk, rep_sk, context=out_sk + err_sk)

    def test_r1_hardening_ddd02_nested_mutables_ddd03_alias_ddd05_augassign(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # 1) DDD03: single-step & multi-step local alias return of mutable collection -> Red;
            # reassigning to immutable tuple(self._labels) -> Green.
            alias_file = repo / "src" / "billing" / "domain" / "alias_leak.py"
            for label, body in (
                (
                    "single_step_alias",
                    (
                        "class LabelBook:\n"
                        "    def __init__(self) -> None:\n"
                        "        self._labels: list[str] = []\n\n"
                        "    def get_labels(self) -> list[str]:\n"
                        "        labels = self._labels\n"
                        "        return labels\n\n"
                        "    def record(self, tag: str) -> None:\n"
                        "        self._labels.append(tag)\n"
                    ),
                ),
                (
                    "multi_step_alias",
                    (
                        "class LabelBook:\n"
                        "    def __init__(self) -> None:\n"
                        "        self._labels: list[str] = []\n\n"
                        "    @property\n"
                        "    def labels(self) -> list[str]:\n"
                        "        tmp = self._labels\n"
                        "        out = tmp\n"
                        "        return out\n\n"
                        "    def record(self, tag: str) -> None:\n"
                        "        self._labels.append(tag)\n"
                    ),
                ),
            ):
                with self.subTest(ddd03_alias=label):
                    _write_text(alias_file, body)
                    rc_al, rep_al, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_al, rep_al, "DDD03", "W3-MonolithLifecycle")

            _write_text(
                alias_file,
                (
                    "class LabelBook:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._labels: list[str] = []\n\n"
                    "    def get_labels(self) -> tuple[str, ...]:\n"
                    "        labels = self._labels\n"
                    "        labels = tuple(self._labels)\n"
                    "        return labels\n\n"
                    "    def record(self, tag: str) -> None:\n"
                    "        self._labels.append(tag)\n"
                ),
            )
            rc_al_ok, rep_al_ok, out_al_ok, err_al_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_al_ok, rep_al_ok, context=out_al_ok + err_al_ok)
            alias_file.unlink()

            # 2) DDD02: nested mutable container inside immutable generic -> Red;
            # nested immutable generic -> Green.
            vo_file = repo / "src" / "shared" / "vo" / "nested_vo.py"
            for label, body in (
                (
                    "tuple_of_list",
                    (
                        "from dataclasses import dataclass\n\n"
                        "@dataclass(frozen=True)\n"
                        "class MatrixVO:\n"
                        "    rows: tuple[list[int], ...] = ()\n"
                    ),
                ),
                (
                    "optional_dict",
                    (
                        "from dataclasses import dataclass\n"
                        "from typing import Optional\n\n"
                        "@dataclass(frozen=True)\n"
                        "class MetadataVO:\n"
                        "    meta: Optional[dict[str, str]] = None\n"
                    ),
                ),
            ):
                with self.subTest(ddd02_nested=label):
                    _write_text(vo_file, body)
                    rc_nv, rep_nv, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_nv, rep_nv, "DDD02", "W1-Contract")

            _write_text(
                vo_file,
                (
                    "from dataclasses import dataclass\n"
                    "from typing import Optional\n\n"
                    "@dataclass(frozen=True)\n"
                    "class MatrixVO:\n"
                    "    rows: tuple[tuple[int, ...], ...] = ()\n"
                    "    meta: Optional[tuple[tuple[str, str], ...]] = None\n"
                ),
            )
            rc_nv_ok, rep_nv_ok, out_nv_ok, err_nv_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_nv_ok, rep_nv_ok, context=out_nv_ok + err_nv_ok)
            vo_file.unlink()

            # 3) DDD05: augmented assignment `order.tags |= {"urgent"}` triggers DDD05
            # and reports `|=` in finding message (not hardcoded `+=`).
            aug_file = repo / "src" / "billing" / "order_tagger.py"
            _write_text(
                aug_file,
                (
                    "def mark_urgent(order) -> None:\n"
                    "    order.tags |= {'urgent'}\n"
                ),
            )
            rc_aug, rep_aug, _, _ = _run_cli([str(repo), "--json"])
            hits_aug = self._assert_red(rc_aug, rep_aug, "DDD05", "W1-Contract")
            aug_messages = " ".join(h["message"] for h in hits_aug)
            self.assertIn("|=", aug_messages)
            self.assertNotIn("+=", aug_messages)

            _write_text(
                aug_file,
                (
                    "def mark_urgent(order) -> None:\n"
                    "    order.add_line(sku='URGENT', qty=1, unit_cents=100)\n"
                ),
            )
            rc_aug_ok, rep_aug_ok, out_aug_ok, err_aug_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_aug_ok, rep_aug_ok, context=out_aug_ok + err_aug_ok)

    def test_gate2_regressions_unicode_ddd01_ddd02_ddd03_ddd06_and_symlink_alias(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) DDD06: Unicode + UPPER_SNAKE_CASE tokenizer (Red & Green guards).
            uni_glossary = {
                "context": "commerce",
                "terms": _sample_glossary()["terms"],
                "banned_synonyms": {
                    "Bill": "Invoice",
                    "SHOPPING_CART": "Order",
                    "пользователь": "Account",
                    "café": "Storefront",
                },
            }
            _write_json(repo / "glossary.json", uni_glossary)
            uni_file = repo / "src" / "billing" / "domain" / "unicode_terms.py"
            for label, body in (
                (
                    "upper_snake_bill_amount",
                    (
                        "class InvoiceMetrics:\n"
                        "    BILL_AMOUNT: int = 0\n\n"
                        "    def current(self) -> int:\n"
                        "        return self.BILL_AMOUNT\n"
                    ),
                ),
                (
                    "cyrillic_camelcase",
                    (
                        "class ПользовательRecord:\n"
                        "    def active(self) -> bool:\n"
                        "        return True\n"
                    ),
                ),
                (
                    "accented_cafe_camelcase",
                    (
                        "class CaféOrder:\n"
                        "    def active(self) -> bool:\n"
                        "        return True\n"
                    ),
                ),
            ):
                with self.subTest(ddd06_unicode=label):
                    _write_text(uni_file, body)
                    rc_u, rep_u, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_u, rep_u, "DDD06", "W2-Parity")

            # Green guards: cart_weight does NOT match SHOPPING_CART; CafOrder does NOT match café.
            _write_text(
                uni_file,
                (
                    "class CafOrder:\n"
                    "    cart_weight: int = 10\n\n"
                    "    def total_weight(self) -> int:\n"
                    "        return self.cart_weight\n"
                ),
            )
            rc_ug, rep_ug, out_ug, err_ug = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ug, rep_ug, context=out_ug + err_ug)
            uni_file.unlink()
            _write_json(repo / "glossary.json", _sample_glossary())

            # 2) DDD03: non-container collaborator guard (`DbSession`) passes cleanly.
            collab_file = _write_text(
                repo / "src" / "billing" / "domain" / "uow.py",
                (
                    "class DbSession:\n"
                    "    def add(self, entity: object) -> None:\n"
                    "        _ = entity\n\n"
                    "class OrderUnitOfWork:\n"
                    "    def __init__(self, session: DbSession) -> None:\n"
                    "        self._session: DbSession = session\n\n"
                    "    def track(self, order: object) -> None:\n"
                    "        self._session.add(order)\n\n"
                    "    @property\n"
                    "    def session(self) -> DbSession:\n"
                    "        return self._session\n"
                ),
            )
            rc_co, rep_co, out_co, err_co = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_co, rep_co, context=out_co + err_co)
            collab_file.unlink()

            # 3) DDD03: yield, tuple return, and tuple unpacking leaks (Red) vs safe guards (Green).
            leak_file = repo / "src" / "billing" / "domain" / "tuple_yield_leak.py"
            for label, body in (
                (
                    "yield_self_items",
                    (
                        "class Basket:\n"
                        "    def __init__(self) -> None:\n"
                        "        self._items: list[str] = []\n\n"
                        "    def get_items(self):\n"
                        "        yield self._items\n\n"
                        "    def add(self, sku: str) -> None:\n"
                        "        self._items.append(sku)\n"
                    ),
                ),
                (
                    "tuple_return_leak",
                    (
                        "class Basket:\n"
                        "    def __init__(self) -> None:\n"
                        "        self._items: list[str] = []\n\n"
                        "    def get_snapshot(self):\n"
                        "        return self._items, len(self._items)\n\n"
                        "    def add(self, sku: str) -> None:\n"
                        "        self._items.append(sku)\n"
                    ),
                ),
                (
                    "tuple_unpacking_leak",
                    (
                        "class Basket:\n"
                        "    def __init__(self) -> None:\n"
                        "        self._items: list[str] = []\n\n"
                        "    def get_items(self):\n"
                        "        items, count = self._items, len(self._items)\n"
                        "        _ = count\n"
                        "        return items\n\n"
                        "    def add(self, sku: str) -> None:\n"
                        "        self._items.append(sku)\n"
                    ),
                ),
            ):
                with self.subTest(ddd03_leak=label):
                    _write_text(leak_file, body)
                    rc_lk, rep_lk, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_lk, rep_lk, "DDD03", "W3-MonolithLifecycle")

            _write_text(
                leak_file,
                (
                    "class Basket:\n"
                    "    def __init__(self) -> None:\n"
                    "        self._items: list[str] = []\n\n"
                    "    def iter_items(self):\n"
                    "        yield from self._items\n\n"
                    "    def get_snapshot(self) -> tuple[tuple[str, ...], int]:\n"
                    "        return tuple(self._items), len(self._items)\n\n"
                    "    def add(self, sku: str) -> None:\n"
                    "        self._items.append(sku)\n"
                ),
            )
            rc_lg, rep_lg, out_lg, err_lg = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_lg, rep_lg, context=out_lg + err_lg)
            leak_file.unlink()

            # 4) DDD02: delattr(self, "amount") and object.__delattr__(self, "amount") inside a VO.
            vo_del = repo / "src" / "shared" / "vo" / "delattr_vo.py"
            for label, body in (
                (
                    "builtin_delattr",
                    (
                        "from dataclasses import dataclass\n\n"
                        "@dataclass(frozen=True)\n"
                        "class PriceVO:\n"
                        "    amount: int\n\n"
                        "    def clear(self) -> None:\n"
                        "        delattr(self, 'amount')\n"
                    ),
                ),
                (
                    "object_dunder_delattr",
                    (
                        "from dataclasses import dataclass\n\n"
                        "@dataclass(frozen=True)\n"
                        "class PriceVO:\n"
                        "    amount: int\n\n"
                        "    def clear(self) -> None:\n"
                        "        object.__delattr__(self, 'amount')\n"
                    ),
                ),
            ):
                with self.subTest(ddd02_delattr=label):
                    _write_text(vo_del, body)
                    rc_dv, rep_dv, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc_dv, rep_dv, "DDD02", "W1-Contract")
            vo_del.unlink()

            # 5) DDD01: root-ascending relative imports in flat layout (`from .. import context_b`, `from ... import context_b`).
            flat_repo = root / "flat_repo"
            _write_json(
                flat_repo / "context_map.json",
                {
                    "contexts": {
                        "context_a": {
                            "paths": ["context_a"],
                            "public_facades": ["context_a/api.py"],
                        },
                        "context_b": {
                            "paths": ["context_b"],
                            "public_facades": ["context_b/api.py"],
                        },
                    }
                },
            )
            _write_text(flat_repo / "context_a" / "__init__.py", "")
            _write_text(flat_repo / "context_a" / "sub" / "__init__.py", "")
            _write_text(flat_repo / "context_b" / "__init__.py", "")
            _write_text(
                flat_repo / "context_b" / "api.py",
                "def ok() -> int:\n    return 1\n",
            )
            _write_text(
                flat_repo / "context_b" / "internal.py",
                "def secret() -> int:\n    return 2\n",
            )
            for label, rel_path, code in (
                (
                    "two_dot_root_ascending",
                    flat_repo / "context_a" / "mod.py",
                    "from .. import context_b\n\ndef run() -> object:\n    return context_b\n",
                ),
                (
                    "three_dot_root_ascending",
                    flat_repo / "context_a" / "sub" / "mod.py",
                    "from ... import context_b\n\ndef run() -> object:\n    return context_b\n",
                ),
            ):
                with self.subTest(ddd01_flat_rel=label):
                    _write_text(rel_path, code)
                    rc_fr, rep_fr, _, _ = _run_cli([str(flat_repo), "--json"])
                    self._assert_red(rc_fr, rep_fr, "DDD01", "W1-Contract")
                    rel_path.unlink()

            # 6) Symlinked-root-alias escape: alias_repo -> real_repo, real_repo/evil_dir -> outside_dir.
            real_repo = _populate_clean_repo(root / "real_repo")
            alias_repo = root / "alias_repo"
            os.symlink(real_repo, alias_repo)
            outside_dir = root / "outside_dir"
            _write_json(outside_dir / "context_map.json", _sample_context_map())
            os.symlink(outside_dir, real_repo / "evil_dir")

            rc_al_ok, rep_al_ok, out_al_ok, err_al_ok = _run_cli(
                [
                    str(alias_repo),
                    "--context-map",
                    str(alias_repo / "context_map.json"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_al_ok, rep_al_ok, context=out_al_ok + err_al_ok)

            rc_al_esc, rep_al_esc, out_al_esc, err_al_esc = _run_cli(
                [
                    str(alias_repo),
                    "--context-map",
                    str(alias_repo / "evil_dir" / "context_map.json"),
                    "--json",
                ]
            )
            self._assert_fatal(
                rc_al_esc, rep_al_esc, "SYMLINK_ESCAPE", out_al_esc, err_al_esc
            )


if __name__ == "__main__":
    unittest.main()
