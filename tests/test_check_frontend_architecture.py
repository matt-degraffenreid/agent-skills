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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_frontend_architecture.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from typing import Any
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = (
    REPO_ROOT
    / "engineering"
    / "skills"
    / "frontend-modular-architecture"
    / "scripts"
    / "check_frontend_architecture.py"
)
TOOL_NAME = "check_frontend_architecture"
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


def _run_cli(
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Runs check_frontend_architecture.py via python3 -B subprocess."""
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
            "GIT_AUTHOR_NAME": "Frontend Tester",
            "GIT_AUTHOR_EMAIL": "tester@example.com",
            "GIT_COMMITTER_NAME": "Frontend Tester",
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
    _git(repo, "config", "user.name", "Frontend Tester")
    _git(repo, "config", "commit.gpgsign", "false")


def _sample_flat_tokens() -> dict[str, Any]:
    """Returns flat design-tokens.json schema."""
    return {
        "tokens": {
            "--color-primary": "#0055cc",
            "--color-surface": "#ffffff",
            "--space-4": "16px",
            "--font-body": "14px",
        }
    }


def _sample_w3c_tokens() -> dict[str, Any]:
    """Returns nested W3C Design Tokens schema with $type/$description metadata."""
    return {
        "color": {
            "primary": {
                "$value": "#0055cc",
                "$type": "color",
                "$description": "Primary brand action color",
            },
            "surface": {
                "$value": "#ffffff",
                "$type": "color",
            },
        },
        "space": {
            "4": {
                "$value": "16px",
                "$type": "dimension",
            }
        },
        "font": {
            "body": {
                "$value": "14px",
                "$type": "dimension",
            }
        },
    }


def _sample_mfe_boundaries() -> dict[str, Any]:
    """Returns valid mfe_boundaries.json schema."""
    return {
        "micro_frontends": {
            "checkout": {
                "path": "apps/checkout",
                "public_entry": "apps/checkout/src/index.ts",
            },
            "catalog": {
                "path": "apps/catalog",
                "public_entry": "apps/catalog/src/public.ts",
            },
        },
        "shared_packages": ["@acme/ui", "packages/shared"],
    }


def _populate_clean_repo(repo: Path) -> Path:
    """Creates a clean frontend repo satisfying FMA01-FMA06 and false-positive guards."""
    _write_json(repo / "design-tokens.json", _sample_flat_tokens())
    _write_json(repo / "mfe_boundaries.json", _sample_mfe_boundaries())

    # Clean presentation component (comments ignored, <= 4 hooks, no fetch, no inline colors).
    _write_text(
        repo / "src" / "components" / "OrderCard.tsx",
        (
            "import React, { useState, useMemo } from 'react';\n"
            "// fetch('https://api.example.com/ignored-comment')\n"
            "/* axios.get('https://api.example.com/ignored-block') */\n"
            "export function OrderCard({ items }: { items: number[] }) {\n"
            "  const [open, setOpen] = useState(false);\n"
            "  const count = useMemo(() => items.length, [items]);\n"
            "  return (\n"
            "    <section className='order-card'>\n"
            "      <button onClick={() => setOpen(!open)}>Orders: {count}</button>\n"
            "    </section>\n"
            "  );\n"
            "}\n"
        ),
    )

    # Exempt dedicated data hooks (top-level and nested under components/).
    _write_text(
        repo / "src" / "hooks" / "useOrders.ts",
        (
            "export async function loadDashboard(userId: string) {\n"
            "  const [profile, stats] = await Promise.all([\n"
            "    fetch('https://api.example.com/profile'),\n"
            "    fetch('https://api.example.com/stats'),\n"
            "  ]);\n"
            "  return { profile, stats, userId };\n"
            "}\n\n"
            "export async function loadDependent(id: string) {\n"
            "  const user = await fetch('https://api.example.com/users/' + id);\n"
            "  const orders = await fetch('https://api.example.com/orders/' + user.status);\n"
            "  return { user, orders };\n"
            "}\n\n"
            "export async function loadDestructured() {\n"
            "  const { id, accountId } = await fetchUser();\n"
            "  const acct = await fetch('https://api.example.com/acct/' + accountId);\n"
            "  return { id, acct };\n"
            "}\n\n"
            "export async function loadBranch(mode: string) {\n"
            "  if (mode === 'fast') {\n"
            "    return await fetch('https://api.example.com/fast');\n"
            "  } else {\n"
            "    return await fetch('https://api.example.com/full');\n"
            "  }\n"
            "}\n"
        ),
    )
    _write_text(
        repo / "src" / "components" / "checkout" / "hooks" / "useCheckoutQuery.ts",
        (
            "export async function useCheckoutQuery() {\n"
            "  return await fetch('https://api.example.com/checkout');\n"
            "}\n"
        ),
    )
    _write_text(
        repo / "src" / "components" / "useCartQuery.tsx",
        (
            "export async function useCartQuery() {\n"
            "  return await fetch('https://api.example.com/cart');\n"
            "}\n"
        ),
    )
    _write_text(
        repo / "src" / "services" / "orderService.ts",
        (
            "export async function fetchOrder(id: string) {\n"
            "  return await fetch('https://api.example.com/orders/' + id);\n"
            "}\n"
        ),
    )

    # Clean CSS with ID selectors (#bad, #facade), URL with https://, :root, 0px/1px, @media, tokens.css.
    _write_text(
        repo / "src" / "styles" / "tokens.css",
        ":root {\n  --color-primary: #0055cc;\n  --space-4: 16px;\n}\n",
    )
    _write_text(
        repo / "src" / "styles" / "card.css",
        (
            ":root {\n"
            "  --local-border: #112233;\n"
            "}\n"
            "/* color: #ff0000; padding: 32px; */\n"
            "#bad {\n"
            "  color: var(--color-primary);\n"
            "  border: 1px solid var(--local-border);\n"
            "  margin: 0px;\n"
            "}\n"
            "#facade {\n"
            "  padding: var(--space-4);\n"
            "  font-size: var(--font-body);\n"
            "  background-image: url(\"https://cdn.example.com/banner.png\");\n"
            "}\n"
            "@media (min-width: 768px) {\n"
            "  .card {\n"
            "    gap: var(--space-4);\n"
            "  }\n"
            "}\n"
        ),
    )

    # Clean pure domain module (zero DOM/browser globals; comments & strings ignored).
    _write_text(
        repo / "src" / "domain" / "pricing.ts",
        (
            "// document.querySelector('.price') is forbidden here\n"
            "export const DOC_KEY = 'window.localStorage';\n"
            "export function computeSubtotal(prices: number[]): number {\n"
            "  return prices.reduce((acc, p) => acc + p, 0);\n"
            "}\n"
        ),
    )
    # Exempt DOM adapter & view.
    _write_text(
        repo / "src" / "dom" / "storageAdapter.ts",
        (
            "export function readToken(): string | null {\n"
            "  return window.localStorage.getItem('session_token');\n"
            "}\n"
            "export function mountRoot(): HTMLElement | null {\n"
            "  return document.getElementById('app-root');\n"
            "}\n"
        ),
    )

    # Generic TypeScript .tsx with NO JSX tags (must NOT false-trigger FMA05!).
    _write_text(
        repo / "src" / "utils" / "genericHooks.tsx",
        (
            "import { useState, useEffect, useMemo, useCallback, useRef } from 'react';\n"
            "export function useComplexState() {\n"
            "  const [a] = useState<string>('');\n"
            "  const [b] = useState<number>(0);\n"
            "  const [c] = useState<boolean>(false);\n"
            "  const ref = useRef<Map<string, number>>(new Map<string, number>());\n"
            "  const memo = useMemo<string>(() => a + String(b), [a, b]);\n"
            "  const cb = useCallback<() => boolean>(() => c, [c]);\n"
            "  useEffect(() => { void ref.current; }, []);\n"
            "  return { memo, cb };\n"
            "}\n"
        ),
    )

    # Clean Micro Frontends obeying public_entry, shared_packages, equality checks, CustomEvent.
    _write_text(
        repo / "apps" / "catalog" / "src" / "public.ts",
        "export const CATALOG_VERSION = '1.0.0';\n",
    )
    _write_text(
        repo / "apps" / "catalog" / "src" / "internal" / "price.ts",
        "export function rawInternalPrice(): number { return 42; }\n",
    )
    _write_text(
        repo / "apps" / "checkout" / "src" / "calc.ts",
        "export function addTax(n: number): number { return n * 1.1; }\n",
    )
    _write_text(
        repo / "apps" / "checkout" / "src" / "index.ts",
        (
            "import { addTax } from './calc';\n"
            "import { CATALOG_VERSION } from '../../catalog/src/public';\n"
            "import { Button } from '@acme/ui';\n"
            "export function notifyCheckout(amount: number) {\n"
            "  if (window.mode === 'prod' || globalThis.env == 'stage') {\n"
            "    window.dispatchEvent(new CustomEvent('checkout:done', { detail: addTax(amount) }));\n"
            "  }\n"
            "  return { version: CATALOG_VERSION, Button };\n"
            "}\n"
        ),
    )

    # Skipped test & stories files (must never trigger FMA01/FMA03).
    _write_text(
        repo / "src" / "components" / "OrderCard.test.tsx",
        "export async function runTest() { await fetch('https://api.example.com/test'); }\n",
    )
    _write_text(
        repo / "src" / "components" / "OrderCard.stories.tsx",
        "export const Story = () => <div style={{ color: '#ff0000' }}>story</div>;\n",
    )
    _write_text(
        repo / "src" / "components" / "__tests__" / "helper.tsx",
        "export async function helper() { await fetch('https://api.example.com/mock'); }\n",
    )
    return repo


class _FrontendArchAssertionMixin(unittest.TestCase):
    """Shared black-box JSON contract assertions for check_frontend_architecture.py."""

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


class CheckFrontendArchitectureTests(_FrontendArchAssertionMixin):
    """Acceptance, Red->Green mutation, diff-only, and fail-closed tests for FMA01-FMA06."""

    def test_clean_repo_flat_and_w3c_tokens_bom_absent_manifests_and_hygiene(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            self._assert_green(rc, rep, context=out + err)
            assert rep is not None
            self.assertFalse(rep["diff_only"])
            self.assertIn("src/components/OrderCard.tsx", rep["checked_files"])
            self.assertIn("src/styles/card.css", rep["checked_files"])

            # Text output mode passes with zero tracebacks.
            rc_txt, _, out_txt, err_txt = _run_cli([str(repo), "--strict"])
            self.assertEqual(rc_txt, 0, out_txt + err_txt)
            self.assertNotIn("Traceback", out_txt + err_txt)

            # Nested W3C Design Tokens format ($value/$type/$description) passes!
            _write_json(repo / "design-tokens.json", _sample_w3c_tokens())
            rc_w3c, rep_w3c, out_w3c, err_w3c = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_w3c, rep_w3c, context=out_w3c + err_w3c)

            # UTF-8 BOM-prefixed JSON and TSX files parse cleanly.
            (repo / "design-tokens.json").write_bytes(
                ("\ufeff" + json.dumps(_sample_flat_tokens(), indent=2) + "\n").encode(
                    "utf-8"
                )
            )
            (repo / "src" / "components" / "BomBadge.tsx").write_bytes(
                "\ufeffexport const BomBadge = () => <span>ok</span>;\n".encode("utf-8")
            )
            rc_bom, rep_bom, out_bom, err_bom = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_bom, rep_bom, context=out_bom + err_bom)

            # Absent optional manifests run cleanly without error.
            (repo / "design-tokens.json").unlink()
            (repo / "mfe_boundaries.json").unlink()
            rc_nm, rep_nm, out_nm, err_nm = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_nm, rep_nm, context=out_nm + err_nm)

            # Zero bytecode artifacts created inside target repo.
            self.assertEqual(list(repo.rglob("__pycache__")), [])
            self.assertEqual(list(repo.rglob("*.pyc")), [])

    def test_fma01_network_in_presentation_and_https_url_safe_red_to_green(
        self,
    ) -> None:
        violations = [
            (
                "component_fetch_https",
                "src/components/BadCard.tsx",
                (
                    "export function BadCard() {\n"
                    "  const load = () => fetch('https://api.example.com/orders');\n"
                    "  return <button onClick={load}>Load</button>;\n"
                    "}\n"
                ),
            ),
            (
                "view_window_fetch",
                "src/views/CheckoutView.tsx",
                (
                    "export function CheckoutView() {\n"
                    "  const pay = () => window.fetch(\"https://api.example.com/pay\");\n"
                    "  return <button onClick={pay}>Pay</button>;\n"
                    "}\n"
                ),
            ),
            (
                "page_axios_get",
                "src/pages/CatalogPage.jsx",
                (
                    "import axios from 'axios';\n"
                    "export function CatalogPage() {\n"
                    "  const load = () => axios.get('https://api.example.com/items');\n"
                    "  return <button onClick={load}>Items</button>;\n"
                    "}\n"
                ),
            ),
            (
                "ui_axios_call",
                "src/ui/BillingModal.tsx",
                (
                    "import axios from 'axios';\n"
                    "export function BillingModal() {\n"
                    "  const run = () => axios({ url: 'https://api.example.com/bill' });\n"
                    "  return <div onClick={run}>Bill</div>;\n"
                    "}\n"
                ),
            ),
            (
                "named_card_outside_components_dir",
                "src/widgets/ProfileCard.tsx",
                (
                    "export function ProfileCard() {\n"
                    "  const run = () => fetch('https://api.example.com/profile');\n"
                    "  return <div onClick={run}>Profile</div>;\n"
                    "}\n"
                ),
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            for label, rel, body in violations:
                with self.subTest(fma01_case=label):
                    fp = _write_text(repo / rel, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "FMA01", "W3-MonolithLifecycle")
                    fp.unlink()

            # Green: clean repo with fetch isolated in hooks/ and services/.
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_fma02_request_waterfall_and_strict_promotion_red_to_green(
        self,
    ) -> None:
        waterfalls = [
            (
                "sequential_independent_fetch_async_fn",
                (
                    "export async function loadAll() {\n"
                    "  const users = await fetch('https://api.example.com/users');\n"
                    "  const stats = await fetch('https://api.example.com/stats');\n"
                    "  return { users, stats };\n"
                    "}\n"
                ),
            ),
            (
                "sequential_in_use_effect",
                (
                    "import { useEffect } from 'react';\n"
                    "export function useOverview(api: any, axios: any) {\n"
                    "  useEffect(() => {\n"
                    "    async function run() {\n"
                    "      const a = await axios.get('https://api.example.com/a');\n"
                    "      const b = await api.get('https://api.example.com/b');\n"
                    "      return [a, b];\n"
                    "    }\n"
                    "    void run();\n"
                    "  }, [api, axios]);\n"
                    "}\n"
                ),
            ),
            (
                "await_fetch_in_for_loop",
                (
                    "export async function loadBatch(ids: string[]) {\n"
                    "  const out = [];\n"
                    "  for (const id of ids) {\n"
                    "    out.push(await fetch('https://api.example.com/items/' + id));\n"
                    "  }\n"
                    "  return out;\n"
                    "}\n"
                ),
            ),
            (
                "await_client_in_while_loop",
                (
                    "export async function drainPages(client: any) {\n"
                    "  let more = true;\n"
                    "  while (more) {\n"
                    "    const res = await client.get('https://api.example.com/next');\n"
                    "    more = Boolean(res);\n"
                    "  }\n"
                    "}\n"
                ),
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            target = repo / "src" / "hooks" / "useWaterfall.ts"
            for label, body in waterfalls:
                with self.subTest(fma02_case=label):
                    _write_text(target, body)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "FMA02", "W3-MonolithLifecycle")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "FMA02", "W3-MonolithLifecycle")

            # Green: parallel Promise.all refactor passes cleanly!
            _write_text(
                target,
                (
                    "export async function loadAll() {\n"
                    "  const [users, stats] = await Promise.all([\n"
                    "    fetch('https://api.example.com/users'),\n"
                    "    fetch('https://api.example.com/stats'),\n"
                    "  ]);\n"
                    "  return { users, stats };\n"
                    "}\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_fma03_design_tokens_css_selectors_and_inline_jsx_red_to_green(
        self,
    ) -> None:
        css_violations = [
            ("hex_6", ".btn { color: #ff00aa; }\n"),
            ("hex_3", ".btn { color: #f0a; }\n"),
            ("hex_8", ".btn { background-color: #0055cc80; }\n"),
            ("rgb_color", ".btn { color: rgb(10, 20, 30); }\n"),
            ("rgba_color", ".btn { color: rgba(0, 0, 0, 0.5); }\n"),
            ("hsl_color", ".btn { color: hsl(210, 50%, 40%); }\n"),
            ("raw_padding_px", ".btn { padding: 16px; }\n"),
            ("raw_margin_px", ".btn { margin: 12px; }\n"),
            ("raw_gap_px", ".btn { gap: 8px; }\n"),
            ("raw_font_size_px", ".btn { font-size: 14px; }\n"),
            ("unknown_css_var", ".btn { color: var(--color-not-defined); }\n"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            bad_css = repo / "src" / "styles" / "bad.css"
            for label, css_body in css_violations:
                with self.subTest(css_case=label):
                    _write_text(bad_css, css_body)
                    rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_warning(rc_w, rep_w, "FMA03", "W2-Parity")
                    rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
                    self._assert_red(rc_s, rep_s, "FMA03", "W2-Parity")

            # When design-tokens.json is absent, .css hardcoded values are skipped cleanly!
            _write_text(bad_css, ".btn { color: #ff00aa; padding: 16px; }\n")
            (repo / "design-tokens.json").unlink()
            rc_notok, rep_notok, out_nt, err_nt = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_notok, rep_notok, context=out_nt + err_nt)

            # JSX inline style={{ ... }} STILL triggers FMA03 even when design-tokens.json is absent!
            inline_tsx = _write_text(
                repo / "src" / "components" / "InlineBox.tsx",
                (
                    "export function InlineBox() {\n"
                    "  return <div style={{ color: '#ff0000', padding: '16px' }}>Hi</div>;\n"
                    "}\n"
                ),
            )
            rc_jw, rep_jw, _, _ = _run_cli([str(repo), "--json"])
            self._assert_warning(rc_jw, rep_jw, "FMA03", "W2-Parity")
            rc_js, rep_js, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_js, rep_js, "FMA03", "W2-Parity")

            # Green: replace inline literal with CSS token var and restore design-tokens.json.
            _write_json(repo / "design-tokens.json", _sample_flat_tokens())
            _write_text(
                bad_css,
                "#bad { color: var(--color-primary); }\n#facade { padding: var(--space-4); }\n",
            )
            _write_text(
                inline_tsx,
                (
                    "export function InlineBox() {\n"
                    "  return <div style={{ color: 'var(--color-primary)' }}>Hi</div>;\n"
                    "}\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_fma04_segregated_dom_in_domain_logic_red_to_green(self) -> None:
        dom_leaks = [
            ("document_query_selector", "src/domain/cart.ts", "export const el = () => document.querySelector('.x');\n"),
            ("document_get_by_id", "src/models/user.ts", "export const el = () => document.getElementById('u');\n"),
            ("document_cookie", "src/logic/auth.ts", "export const c = () => document.cookie;\n"),
            ("inner_html", "src/logic/render.ts", "export function put(el: any, s: string) { el.innerHTML = s; }\n"),
            ("window_local_storage", "src/state/session.ts", "export const t = () => window.localStorage.getItem('k');\n"),
            ("window_location", "src/store/router.ts", "export const h = () => window.location.href;\n"),
            ("window_alert", "src/services/notify.ts", "export function warn() { window.alert('oops'); }\n"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            for label, rel, body in dom_leaks:
                with self.subTest(fma04_case=label):
                    fp = _write_text(repo / rel, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "FMA04", "W1-Contract")
                    fp.unlink()

            # Green: pure domain passes while src/dom/ adapter accessing DOM stays exempt.
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_fma05_monolithic_jsx_component_thresholds_and_ts_generic_guard(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            heavy = repo / "src" / "components" / "HeavyForm.tsx"

            # Red 1: > 4 raw React hooks with real JSX markup -> WARNING / strict ERROR.
            _write_text(
                heavy,
                (
                    "import { useState, useEffect, useMemo, useCallback, useRef } from 'react';\n"
                    "export function HeavyForm() {\n"
                    "  const [a, setA] = useState('');\n"
                    "  const [b] = useState(0);\n"
                    "  const ref = useRef(null);\n"
                    "  const total = useMemo(() => a.length + b, [a, b]);\n"
                    "  const reset = useCallback(() => setA(''), []);\n"
                    "  useEffect(() => { void ref.current; }, []);\n"
                    "  return <div onClick={reset}><span>{total}</span></div>;\n"
                    "}\n"
                ),
            )
            rc_w, rep_w, _, _ = _run_cli([str(repo), "--json"])
            self._assert_warning(rc_w, rep_w, "FMA05", "W3-MonolithLifecycle")
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_s, rep_s, "FMA05", "W3-MonolithLifecycle")

            # Red 2: > 150 lines AND >= 2 raw hooks with self-closing JSX tag.
            filler = "\n".join(f"  const line_{idx} = {idx};" for idx in range(155))
            _write_text(
                heavy,
                (
                    "import { useState, useEffect } from 'react';\n"
                    "export function HeavyForm() {\n"
                    "  const [v, setV] = useState('');\n"
                    "  useEffect(() => { setV('ready'); }, []);\n"
                    f"{filler}\n"
                    "  return <InputField value={v} />;\n"
                    "}\n"
                ),
            )
            rc_ln, rep_ln, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_ln, rep_ln, "FMA05", "W3-MonolithLifecycle")

            # Custom thresholds: 3-hook short component passes default (<= 4), fails --max-component-hooks 2!
            _write_text(
                heavy,
                (
                    "import { useState, useMemo, useCallback } from 'react';\n"
                    "export function HeavyForm() {\n"
                    "  const [a, setA] = useState('');\n"
                    "  const n = useMemo(() => a.length, [a]);\n"
                    "  const clear = useCallback(() => setA(''), []);\n"
                    "  return <button onClick={clear}>{n}</button>;\n"
                    "}\n"
                ),
            )
            rc_def, rep_def, out_def, err_def = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_def, rep_def, context=out_def + err_def)

            rc_th, rep_th, _, _ = _run_cli(
                [
                    str(repo),
                    "--max-component-hooks",
                    "2",
                    "--strict",
                    "--json",
                ]
            )
            self._assert_red(rc_th, rep_th, "FMA05", "W3-MonolithLifecycle")

            # Custom --max-component-lines override: 25-line component with 2 hooks passes default, fails 20.
            short_filler = "\n".join(f"  const x_{idx} = {idx};" for idx in range(18))
            _write_text(
                heavy,
                (
                    "import { useState, useEffect } from 'react';\n"
                    "export function HeavyForm() {\n"
                    "  const [a, setA] = useState('');\n"
                    "  useEffect(() => { setA('ok'); }, []);\n"
                    f"{short_filler}\n"
                    "  return <span>{a}</span>;\n"
                    "}\n"
                ),
            )
            rc_ldef, rep_ldef, out_ldef, err_ldef = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ldef, rep_ldef, context=out_ldef + err_ldef)
            rc_lth, rep_lth, _, _ = _run_cli(
                [str(repo), "--max-component-lines", "20", "--strict", "--json"]
            )
            self._assert_red(rc_lth, rep_lth, "FMA05", "W3-MonolithLifecycle")

            # Green: extract logic to headless hook, leaving thin presentation component.
            _write_text(
                heavy,
                (
                    "export function HeavyForm({ count, onClear }: { count: number; onClear: () => void }) {\n"
                    "  return <button onClick={onClear}>{count}</button>;\n"
                    "}\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_fma06_mfe_cross_import_and_global_state_write_red_to_green(
        self,
    ) -> None:
        mfe_breaches = [
            (
                "static_import_bypassing_public_entry",
                "import { rawInternalPrice } from '../../catalog/src/internal/price';\nexport const p = rawInternalPrice();\n",
            ),
            (
                "reexport_bypassing_public_entry",
                "export { rawInternalPrice } from '../../catalog/src/internal/price';\n",
            ),
            (
                "dynamic_import_bypassing_public_entry",
                "export const load = () => import('../../catalog/src/internal/price');\n",
            ),
            (
                "require_bypassing_public_entry",
                "export const mod = require('../../catalog/src/internal/price');\n",
            ),
            (
                "window_shared_mutable_write",
                "export function stash(x: unknown) { (window as any); window.sharedCart = x; }\n",
            ),
            (
                "globalthis_shared_mutable_write",
                "export function stash(x: unknown) { globalThis.mfeSharedState = x; }\n",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")
            target = repo / "apps" / "checkout" / "src" / "breach.ts"
            for label, body in mfe_breaches:
                with self.subTest(fma06_case=label):
                    _write_text(target, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "FMA06", "W1-Contract")

            # Green: import via public_entry + read-only equality check passes.
            _write_text(
                target,
                (
                    "import { CATALOG_VERSION } from '../../catalog/src/public';\n"
                    "export function ok() {\n"
                    "  return window.sharedCart === undefined ? CATALOG_VERSION : 'cached';\n"
                    "}\n"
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

            # 2) Git repo with pre-existing brownfield violation on untouched line.
            repo = _populate_clean_repo(root / "git_repo")
            _init_git_repo(repo)
            legacy_comp = _write_text(
                repo / "src" / "components" / "LegacyPanel.tsx",
                (
                    "export function LegacyPanel() {\n"
                    "  const bad = () => fetch('https://api.example.com/legacy');\n"
                    "  const label = 'v1';\n"
                    "  return <button onClick={bad}>{label}</button>;\n"
                    "}\n"
                ),
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "baseline brownfield")

            # Modify only clean line 3 -> untouched line 2 violation suppressed under --diff-only!
            _write_text(
                legacy_comp,
                (
                    "export function LegacyPanel() {\n"
                    "  const bad = () => fetch('https://api.example.com/legacy');\n"
                    "  const label = 'v2';\n"
                    "  return <button onClick={bad}>{label}</button>;\n"
                    "}\n"
                ),
            )
            rc_sup, rep_sup, out_sup, err_sup = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_green(rc_sup, rep_sup, context=out_sup + err_sup)
            assert rep_sup is not None
            self.assertTrue(rep_sup["diff_only"])

            # Modify line 2 -> violation IS caught!
            _write_text(
                legacy_comp,
                (
                    "export function LegacyPanel() {\n"
                    "  const bad = () => fetch('https://api.example.com/touched');\n"
                    "  const label = 'v2';\n"
                    "  return <button onClick={bad}>{label}</button>;\n"
                    "}\n"
                ),
            )
            rc_hit, rep_hit, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_hit, rep_hit, "FMA01", "W3-MonolithLifecycle")

            # Restore LegacyPanel; add untracked violating file -> caught by tracked+untracked union!
            _git(repo, "checkout", "--", "src/components/LegacyPanel.tsx")
            untracked = _write_text(
                repo / "src" / "domain" / "untracked_dom.ts",
                "export const badDom = () => document.getElementById('leak');\n",
            )
            rc_ut, rep_ut, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self._assert_red(rc_ut, rep_ut, "FMA04", "W1-Contract")
            untracked.unlink()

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
                    "src/components/LegacyPanel.tsx",
                    "--strict",
                    "--json",
                ]
            )
            self._assert_red(rc_cf, rep_cf, "FMA01", "W3-MonolithLifecycle")
            assert rep_cf is not None
            self.assertTrue(rep_cf["diff_only"])

            outside = _write_text(root / "outside.ts", "export const x = 1;\n")
            for bad_cf in ("", "src/missing.tsx", "src/components", str(outside)):
                with self.subTest(bad_changed_files=bad_cf):
                    rc_bcf, rep_bcf, out_bcf, err_bcf = _run_cli(
                        [str(repo), "--changed-files", bad_cf, "--json"]
                    )
                    self._assert_fatal(
                        rc_bcf, rep_bcf, "INVALID_CHANGED_FILES", out_bcf, err_bcf
                    )

    def test_fail_closed_exit_2_cli_thresholds_json_manifest_utf8_and_symlinks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) JSON-aware CLI usage error.
            rc_u, rep_u, out_u, err_u = _run_cli(["--json", "--unknown-flag"])
            self._assert_fatal(rc_u, rep_u, "CLI_USAGE_ERROR", out_u, err_u)

            # 2) Out-of-range numeric CLI flags -> exit 2 INVALID_ARGUMENT / CLI_USAGE_ERROR.
            for flag_arg in (
                "--max-component-hooks=0",
                "--max-component-hooks=-3",
                "--max-component-lines=0",
                "--max-component-lines=-10",
            ):
                with self.subTest(bad_threshold=flag_arg):
                    rc_t, rep_t, out_t, err_t = _run_cli(
                        [str(repo), flag_arg, "--json"]
                    )
                    self._assert_fatal(
                        rc_t,
                        rep_t,
                        {"INVALID_ARGUMENT", "CLI_USAGE_ERROR"},
                        out_t,
                        err_t,
                    )

            # 3) Missing path and missing explicit --tokens / --boundaries.
            rc_mp, rep_mp, out_mp, err_mp = _run_cli(
                [str(root / "does_not_exist"), "--json"]
            )
            self._assert_fatal(
                rc_mp, rep_mp, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_mp, err_mp
            )

            rc_tk, rep_tk, out_tk, err_tk = _run_cli(
                [str(repo), "--tokens", str(repo / "missing_tokens.json"), "--json"]
            )
            self._assert_fatal(
                rc_tk, rep_tk, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_tk, err_tk
            )

            rc_bd, rep_bd, out_bd, err_bd = _run_cli(
                [str(repo), "--boundaries", str(repo / "missing_mfe.json"), "--json"]
            )
            self._assert_fatal(
                rc_bd, rep_bd, {"PATH_NOT_FOUND", "INVALID_PATH"}, out_bd, err_bd
            )

            # 4) Malformed & non-RFC-8259 (NaN / Infinity) JSON -> INVALID_JSON.
            for bad_json in (
                '{"tokens": {',
                '{"tokens": {}, "x": NaN}',
                '{"tokens": {}, "x": Infinity}',
            ):
                with self.subTest(bad_json=bad_json):
                    _write_text(repo / "design-tokens.json", bad_json)
                    rc_j, rep_j, out_j, err_j = _run_cli([str(repo), "--json"])
                    self._assert_fatal(rc_j, rep_j, "INVALID_JSON", out_j, err_j)
            _write_json(repo / "design-tokens.json", _sample_flat_tokens())

            # 5) Invalid manifest shape -> INVALID_MANIFEST.
            _write_json(repo / "mfe_boundaries.json", ["not-an-object"])
            rc_im, rep_im, out_im, err_im = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_im, rep_im, "INVALID_MANIFEST", out_im, err_im)
            _write_json(repo / "mfe_boundaries.json", _sample_mfe_boundaries())

            # 6) Non-UTF-8 bytes in manifest and source -> READ_ERROR.
            (repo / "design-tokens.json").write_bytes(b"\xff\xfe\x00")
            rc_ru, rep_ru, out_ru, err_ru = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_ru, rep_ru, "READ_ERROR", out_ru, err_ru)
            _write_json(repo / "design-tokens.json", _sample_flat_tokens())

            bad_src = repo / "src" / "domain" / "bad_bytes.ts"
            bad_src.write_bytes(b"\x80\x81\x82")
            rc_su, rep_su, out_su, err_su = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_su, rep_su, "READ_ERROR", out_su, err_su)
            bad_src.unlink()

            # 7) Escaping symlinks on auto-discovered and explicit manifests -> SYMLINK_ESCAPE.
            ext_tokens = _write_json(root / "ext_tokens.json", _sample_flat_tokens())
            (repo / "design-tokens.json").unlink()
            os.symlink(ext_tokens, repo / "design-tokens.json")
            rc_se1, rep_se1, out_se1, err_se1 = _run_cli([str(repo), "--json"])
            self._assert_fatal(rc_se1, rep_se1, "SYMLINK_ESCAPE", out_se1, err_se1)

            rc_se2, rep_se2, out_se2, err_se2 = _run_cli(
                [
                    str(repo),
                    "--tokens",
                    str(repo / "design-tokens.json"),
                    "--json",
                ]
            )
            self._assert_fatal(rc_se2, rep_se2, "SYMLINK_ESCAPE", out_se2, err_se2)

    def test_r2_fma04_optional_chaining_globalthis_and_fma06_bracket_writes(
        self,
    ) -> None:
        fma04_cases = [
            (
                "optional_chain_window_location",
                "export const href = () => window?.location?.href;\n",
            ),
            (
                "optional_chain_document_query_selector",
                "export const el = () => document?.querySelector('.cart');\n",
            ),
            (
                "optional_chain_inner_html",
                "export const readHtml = (el: any) => el?.innerHTML;\n",
            ),
            (
                "globalthis_document_access",
                "export const root = () => globalThis.document.getElementById('root');\n",
            ),
            (
                "globalthis_window_storage",
                "export const tok = () => globalThis.window.localStorage.getItem('k');\n",
            ),
        ]
        fma06_bracket_cases = [
            (
                "window_double_quoted_bracket",
                'window["__MFE_CART__"] = { items: [] };\n',
                "__MFE_CART__",
            ),
            (
                "globalthis_single_quoted_bracket",
                "globalThis['sharedBus'] = { version: 1 };\n",
                "sharedBus",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            repo = _populate_clean_repo(Path(tmp) / "repo")

            # FMA04 Red: optional chaining & globalThis DOM/browser leaks inside domain/.
            domain_probe = repo / "src" / "domain" / "r2_dom_probe.ts"
            for label, body in fma04_cases:
                with self.subTest(r2_fma04=label):
                    _write_text(domain_probe, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    self._assert_red(rc, rep, "FMA04", "W1-Contract")

            # FMA04 Green false-positive guard: domain DTO property order?.document?.body passes!
            _write_text(
                domain_probe,
                (
                    "export function getDocumentBody(order: { document?: { body?: string } }): string {\n"
                    "  return order?.document?.body ?? '';\n"
                    "}\n"
                ),
            )
            rc_dom_ok, rep_dom_ok, out_dom, err_dom = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_dom_ok, rep_dom_ok, context=out_dom + err_dom)

            # FMA06 Red: bracket global writes trigger FMA06 and preserve unblanked key name!
            mfe_probe = repo / "apps" / "checkout" / "src" / "r2_global.ts"
            for label, body, expected_key in fma06_bracket_cases:
                with self.subTest(r2_fma06=label):
                    _write_text(mfe_probe, body)
                    rc, rep, _, _ = _run_cli([str(repo), "--json"])
                    hits = self._assert_red(rc, rep, "FMA06", "W1-Contract")
                    joined_messages = " ".join(h["message"] for h in hits)
                    self.assertIn(expected_key, joined_messages)

            # FMA06 Green: replace bracket state write with CustomEvent dispatch.
            _write_text(
                mfe_probe,
                (
                    "export function broadcastCart(): void {\n"
                    "  window.dispatchEvent(new CustomEvent('cart:sync'));\n"
                    "}\n"
                ),
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_ok, rep_ok, context=out_ok + err_ok)

    def test_gate2_redos_ts_generics_jsx_text_guards_alias_escape_and_polish(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _populate_clean_repo(root / "repo")

            # 1) P0 ReDoS timing regression: pathological nested parens finishes in < 1.0s with rc == 0.
            redos_file = _write_text(
                repo / "src" / "utils" / "redos_probe.ts",
                (
                    "export function probe(x: number) {\n"
                    "  for (()()()()()()()()()()()()()()()()()()()()()()()()()()()()()() x) {\n"
                    "    console.log(x);\n"
                    "  }\n"
                    "}\n"
                ),
            )
            t0 = time.monotonic()
            rc_rd, rep_rd, out_rd, err_rd = _run_cli(
                [str(repo), "--strict", "--json"], timeout=5.0
            )
            elapsed = time.monotonic() - t0
            self._assert_green(rc_rd, rep_rd, context=out_rd + err_rd)
            self.assertLess(elapsed, 1.0, f"ReDoS regression took {elapsed:.3f}s")
            redos_file.unlink()

            # 2) Inline object/function TS generics (FMA01, FMA02, FMA05) Red -> Green.
            gen_card = _write_text(
                repo / "src" / "components" / "GenCard.tsx",
                (
                    "import axios from 'axios';\n"
                    "export function GenCard() {\n"
                    "  const load = () => axios.get<{ id: string }>('/api/user');\n"
                    "  return <button onClick={load}>User</button>;\n"
                    "}\n"
                ),
            )
            rc_g1, rep_g1, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_g1, rep_g1, "FMA01", "W3-MonolithLifecycle")
            _write_text(
                gen_card,
                "export function GenCard({ onLoad }: { onLoad: () => void }) {\n  return <button onClick={onLoad}>User</button>;\n}\n",
            )
            rc_g1_ok, rep_g1_ok, out_g1, err_g1 = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_g1_ok, rep_g1_ok, context=out_g1 + err_g1)

            gen_wf = _write_text(
                repo / "src" / "hooks" / "useGenWaterfall.ts",
                (
                    "import axios from 'axios';\n"
                    "export async function loadBoth() {\n"
                    "  const u = await axios.get<{ id: string }>('/api/user');\n"
                    "  const s = await axios.get<{ total: number }>('/api/stats');\n"
                    "  return { u, s };\n"
                    "}\n"
                ),
            )
            rc_g2, rep_g2, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_g2, rep_g2, "FMA02", "W3-MonolithLifecycle")
            _write_text(
                gen_wf,
                (
                    "import axios from 'axios';\n"
                    "export async function loadBoth() {\n"
                    "  const [u, s] = await Promise.all([\n"
                    "    axios.get<{ id: string }>('/api/user'),\n"
                    "    axios.get<{ total: number }>('/api/stats'),\n"
                    "  ]);\n"
                    "  return { u, s };\n"
                    "}\n"
                ),
            )
            rc_g2_ok, rep_g2_ok, out_g2, err_g2 = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_g2_ok, rep_g2_ok, context=out_g2 + err_g2)

            gen_hooks = _write_text(
                repo / "src" / "components" / "GenHooks.tsx",
                (
                    "import { useState, useCallback, useMemo, useEffect } from 'react';\n"
                    "export function GenHooks() {\n"
                    "  const [u, setU] = useState<{ id: string } | null>(null);\n"
                    "  const [v] = useState<{ count: number } | null>(null);\n"
                    "  const reset = useCallback<() => void>(() => setU(null), []);\n"
                    "  const label = useMemo<string>(() => u?.id ?? String(v?.count ?? 0), [u, v]);\n"
                    "  useEffect(() => { void label; }, [label]);\n"
                    "  return <div onClick={reset}>{label}</div>;\n"
                    "}\n"
                ),
            )
            rc_g5, rep_g5, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_g5, rep_g5, "FMA05", "W3-MonolithLifecycle")
            _write_text(
                gen_hooks,
                "export function GenHooks({ label }: { label: string }) {\n  return <div>{label}</div>;\n}\n",
            )
            rc_g5_ok, rep_g5_ok, out_g5, err_g5 = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_g5_ok, rep_g5_ok, context=out_g5 + err_g5)

            # 3) FMA02 dependent fetch chains via intermediate template URL or params object pass Green!
            _write_text(
                repo / "src" / "hooks" / "useDepChain.ts",
                (
                    "import axios from 'axios';\n"
                    "export async function loadViaTemplate() {\n"
                    "  const user = await fetch('https://api.example.com/user');\n"
                    "  const url = `https://api.example.com/orders/${user.id}`;\n"
                    "  return await fetch(url);\n"
                    "}\n"
                    "export async function loadViaParams() {\n"
                    "  const user = await axios.get('/user');\n"
                    "  const params = { userId: user.id };\n"
                    "  return await axios.get('/orders', { params });\n"
                    "}\n"
                ),
            )
            rc_dc, rep_dc, out_dc, err_dc = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_dc, rep_dc, context=out_dc + err_dc)

            # 4) Bare '>' JSX slash guard triggers FMA01.
            slash_guard = _write_text(
                repo / "src" / "components" / "SlashGuard.tsx",
                (
                    "export function SlashGuard() {\n"
                    "  return <div><span>ok</span> / <span>{fetch('https://api.example.com/b')}</span></div>;\n"
                    "}\n"
                ),
            )
            rc_sg, rep_sg, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_sg, rep_sg, "FMA01", "W3-MonolithLifecycle")
            slash_guard.unlink()

            # 5) Escaped-quote JSX inline style triggers FMA03.
            esc_style = _write_text(
                repo / "src" / "components" / "EscapedStyle.tsx",
                (
                    "export function EscapedStyle() {\n"
                    '  return <div style={{ content: "a\\"b", padding: 24 }}>hi</div>;\n'
                    "}\n"
                ),
            )
            rc_es, rep_es, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_es, rep_es, "FMA03", "W2-Parity")
            esc_style.unlink()

            # 6) JSX text '/*' (FMA01) and JSX text 'https://' (FMA05) guards.
            jsx_star = _write_text(
                repo / "src" / "components" / "JsxSlashStar.tsx",
                (
                    "export function JsxSlashStar() {\n"
                    "  return <div><code>src/*</code><button onClick={() => fetch('https://api.example.com/x')}>go</button></div>;\n"
                    "}\n"
                ),
            )
            rc_js1, rep_js1, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_js1, rep_js1, "FMA01", "W3-MonolithLifecycle")
            jsx_star.unlink()

            jsx_https = _write_text(
                repo / "src" / "components" / "JsxHttpsText.tsx",
                (
                    "import { useState } from 'react';\n"
                    "export function JsxHttpsText() {\n"
                    "  const [a] = useState(1);\n"
                    "  const [b] = useState(2);\n"
                    "  const [c] = useState(3);\n"
                    "  const [d] = useState(4);\n"
                    "  const [e] = useState(5);\n"
                    "  return <p>Docs at https://example.com {a + b + c + d + e}</p>;\n"
                    "}\n"
                ),
            )
            rc_jh, rep_jh, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_jh, rep_jh, "FMA05", "W3-MonolithLifecycle")
            jsx_https.unlink()

            # 7) Polish controls: :root[data-theme="dark"] & content "#123456" pass FMA03;
            #    fragment </> with 5 hooks triggers FMA05; (window as any).bus = 1 triggers FMA06;
            #    --base-ref=-x without --diff-only returns exit 2 INVALID_BASE_REF.
            _write_text(
                repo / "src" / "styles" / "theme_polish.css",
                (
                    ':root[data-theme="dark"] {\n'
                    "  --color-primary: #112233;\n"
                    "}\n"
                    ".badge::after {\n"
                    '  content: "Order #123456";\n'
                    "}\n"
                ),
            )
            rc_pol, rep_pol, out_pol, err_pol = _run_cli(
                [str(repo), "--strict", "--json"]
            )
            self._assert_green(rc_pol, rep_pol, context=out_pol + err_pol)

            frag_comp = _write_text(
                repo / "src" / "components" / "FragHeavy.tsx",
                (
                    "import { useState } from 'react';\n"
                    "export function FragHeavy() {\n"
                    "  const [a] = useState(1);\n"
                    "  const [b] = useState(2);\n"
                    "  const [c] = useState(3);\n"
                    "  const [d] = useState(4);\n"
                    "  const [e] = useState(5);\n"
                    "  return <><span>{a + b + c + d + e}</span></>;\n"
                    "}\n"
                ),
            )
            rc_fr, rep_fr, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_fr, rep_fr, "FMA05", "W3-MonolithLifecycle")
            frag_comp.unlink()

            cast_win = _write_text(
                repo / "apps" / "checkout" / "src" / "cast_global.ts",
                "export function publish() { (window as any).bus = 1; }\n",
            )
            rc_cw, rep_cw, _, _ = _run_cli([str(repo), "--json"])
            self._assert_red(rc_cw, rep_cw, "FMA06", "W1-Contract")
            cast_win.unlink()

            rc_br, rep_br, out_br, err_br = _run_cli(
                [str(repo), "--base-ref=-x", "--json"]
            )
            self._assert_fatal(
                rc_br, rep_br, "INVALID_BASE_REF", out_br, err_br
            )

            # 8) Symlinked-root-alias escape: alias_repo -> real_repo, evil_dir -> outside_dir.
            real_repo = _populate_clean_repo(root / "real_repo")
            alias_repo = root / "alias_repo"
            os.symlink(real_repo, alias_repo)
            outside_dir = root / "outside_dir"
            _write_json(outside_dir / "design-tokens.json", _sample_flat_tokens())
            os.symlink(outside_dir, real_repo / "evil_dir")

            rc_al_ok, rep_al_ok, out_al_ok, err_al_ok = _run_cli(
                [
                    str(alias_repo),
                    "--tokens",
                    str(alias_repo / "design-tokens.json"),
                    "--strict",
                    "--json",
                ]
            )
            self._assert_green(rc_al_ok, rep_al_ok, context=out_al_ok + err_al_ok)

            rc_al_esc, rep_al_esc, out_al_esc, err_al_esc = _run_cli(
                [
                    str(alias_repo),
                    "--tokens",
                    str(alias_repo / "evil_dir" / "design-tokens.json"),
                    "--json",
                ]
            )
            self._assert_fatal(
                rc_al_esc, rep_al_esc, "SYMLINK_ESCAPE", out_al_esc, err_al_esc
            )


if __name__ == "__main__":
    unittest.main()
