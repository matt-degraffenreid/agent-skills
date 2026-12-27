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
"""Broken-variant Red->Green mutation proofs for check_migration_boundary.py."""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import os
import pathlib
import subprocess
import tempfile
from typing import Any
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT_PATH = (
    REPO_ROOT
    / 'engineering'
    / 'skills'
    / 'evolutionary-api-migration'
    / 'scripts'
    / 'check_migration_boundary.py'
)


def _write(base: pathlib.Path, rel: str, content: str) -> pathlib.Path:
    """Writes a UTF-8 file relative to base, creating parent directories."""
    target = base / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding='utf-8')
    return target


def _write_json(base: pathlib.Path, rel: str, payload: dict[str, Any]) -> pathlib.Path:
    """Writes formatted JSON relative to base."""
    return _write(base, rel, json.dumps(payload, indent=2) + '\n')


def _run_cli(
    args: list[str],
    cwd: pathlib.Path | None = None,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Executes check_migration_boundary.py via python3 -B subprocess."""
    proc = subprocess.run(
        [sys.executable, '-B', str(SCRIPT_PATH), *args],
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    parsed: dict[str, Any] | None = None
    if '--json' in args and proc.stdout.strip():
        parsed = json.loads(proc.stdout)
    return proc.returncode, parsed, proc.stdout, proc.stderr


def _git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Runs git in an isolated temporary repository."""
    env = os.environ.copy()
    env.update({
        'GIT_AUTHOR_NAME': 'Test Contributor',
        'GIT_AUTHOR_EMAIL': 'tester@example.com',
        'GIT_COMMITTER_NAME': 'Test Contributor',
        'GIT_COMMITTER_EMAIL': 'tester@example.com',
    })
    proc = subprocess.run(
        ['git', '-C', str(repo), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f'git {" ".join(args)} failed ({proc.returncode}): {proc.stderr}'
        )
    return proc


class CheckMigrationBoundaryTest(unittest.TestCase):
    """Red->Green mutation proofs for EVO01-EVO06, --diff-only, and exit 2."""

    def _assert_red(
        self,
        rc: int,
        report: dict[str, Any] | None,
        expected_code: str,
        expected_wall: str,
    ) -> list[dict[str, Any]]:
        """Asserts a clean exit-1 failure with expected rule, wall, and instruction."""
        self.assertEqual(rc, 1)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertFalse(report['passed'])
        self.assertGreaterEqual(report['error_count'], 1)
        matching = [f for f in report['findings'] if f['code'] == expected_code]
        self.assertTrue(
            matching,
            f'Expected finding {expected_code}, got: {report["findings"]}',
        )
        for item in matching:
            self.assertEqual(item['wall'], expected_wall)
            self.assertTrue(item['instruction'].strip())
        return matching

    def _assert_green(
        self,
        rc: int,
        report: dict[str, Any] | None,
    ) -> None:
        """Asserts a clean exit-0 pass with zero errors."""
        self.assertEqual(rc, 0)
        self.assertIsNotNone(report)
        assert report is not None
        self.assertTrue(report['passed'])
        self.assertEqual(report['error_count'], 0)

    def test_evo01_dot_prefix_and_recursive_adapter_exemption(self) -> None:
        """EVO01 Red->Green: domain leak fails; adapter/** and sibling prefix pass."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            cfg = _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [
                        {
                            'name': 'vendor-llm',
                            'forbid_imports': ['vendor_sdk'],
                            'allowed_adapter_paths': ['adapters/**'],
                        }
                    ],
                    'migrations': [],
                },
            )
            # Red: domain imports vendor_sdk and vendor_sdk.client.
            _write(
                repo,
                'domain/summarizer.py',
                'import vendor_sdk\nfrom vendor_sdk.client import Client\n',
            )
            _write(
                repo,
                'adapters/sub/gateway.py',
                'import vendor_sdk.client\n',
            )
            rc, report, _, _ = _run_cli(
                ['--repo', str(repo), '--config', str(cfg), '--json']
            )
            hits = self._assert_red(rc, report, 'EVO01', 'W2-Parity')
            self.assertTrue(
                all(h['path'].startswith('domain/summarizer.py:') for h in hits)
            )
            self.assertEqual(len(hits), 2)

            # Green: domain removes vendor_sdk, uses dot-boundary sibling name
            # `vendor_sdk_compat`, while nested adapters/** retains vendor_sdk.
            _write(
                repo,
                'domain/summarizer.py',
                'import vendor_sdk_compat\nfrom adapters.sub.gateway import Client\n',
            )
            _write(
                repo,
                'adapters/direct_gateway.py',
                'import vendor_sdk\n',
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                ['--repo', str(repo), '--config', str(cfg), '--json']
            )
            self._assert_green(rc_ok, rep_ok)

    def test_evo02_signature_diff_kwonly_init_variadics_and_defaults(self) -> None:
        """EVO02 Red->Green: breaking kwonly/__init__/required fails; defaults pass."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            old_iface = _write(
                repo,
                'interfaces/v1.py',
                (
                    'def fetch(item_id: str, /, limit: int = 10, *args, timeout: int = 5, **kwargs):\n'
                    '    pass\n\n'
                    'def _private_helper(a: int):\n'
                    '    pass\n\n'
                    'class BillingClient:\n'
                    '    def __init__(self, endpoint: str):\n'
                    '        pass\n'
                    '    def charge(self, amount: int, *, currency: str = "USD"):\n'
                    '        pass\n'
                    '    def _internal(self, x: int):\n'
                    '        pass\n'
                ),
            )
            # Red: added required kwonly, added required __init__ param,
            # added required regular param, and removed **kwargs.
            bad_new = _write(
                repo,
                'interfaces/v2_bad.py',
                (
                    'def fetch(item_id: str, /, limit: int = 10, extra: str = "x", *args, timeout: int = 5, mode: str):\n'
                    '    pass\n\n'
                    'class BillingClient:\n'
                    '    def __init__(self, endpoint: str, region: str):\n'
                    '        pass\n'
                    '    def charge(self, amount: int, tenant: str, *, currency: str = "USD"):\n'
                    '        pass\n'
                ),
            )
            # Note: --config omitted intentionally because both interface flags are given.
            rc, report, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(old_iface),
                    '--new-interface',
                    str(bad_new),
                    '--json',
                ]
            )
            hits = self._assert_red(rc, report, 'EVO02', 'W1-Contract')
            joined_msgs = ' '.join(h['message'] for h in hits)
            self.assertIn('**kwargs', joined_msgs)
            self.assertIn('mode', joined_msgs)
            self.assertIn('BillingClient.__init__', joined_msgs)
            self.assertIn('region', joined_msgs)
            self.assertIn('tenant', joined_msgs)
            self.assertNotIn('_private_helper', joined_msgs)
            self.assertNotIn('_internal', joined_msgs)

            # Green: added optional regular param, added optional kwonly param,
            # added optional __init__ param, kept *args/**kwargs, relaxed posonly,
            # and deleted _private helpers cleanly.
            good_new = _write(
                repo,
                'interfaces/v2_good.py',
                (
                    'def fetch(item_id: str, limit: int = 10, extra: str = "x", *args, timeout: int = 5, mode: str = "fast", **kwargs):\n'
                    '    pass\n\n'
                    'class BillingClient:\n'
                    '    def __init__(self, endpoint: str, region: str = "us-east"):\n'
                    '        pass\n'
                    '    def charge(self, amount: int, tenant: str = "default", *, currency: str = "USD", **extra):\n'
                    '        pass\n'
                ),
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(old_iface),
                    '--new-interface',
                    str(good_new),
                    '--json',
                ]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_evo02_manifest_driven_expand_fails_and_contract_allows_removal(self) -> None:
        """EVO02 via manifest: breaking removal fails in expand, allowed in contract."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _write(repo, 'interfaces/v1.py', 'def fetch_v1(x: str):\n    pass\n')
            _write(repo, 'interfaces/v2.py', 'def fetch_v2(x: str):\n    pass\n')
            _write(repo, 'tests/test_parity.py', 'assert True\n')
            cfg = _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-iface',
                            'phase': 'expand',
                            'old_interface': 'interfaces/v1.py',
                            'new_interface': 'interfaces/v2.py',
                            'sunset_date': '2028-01-01',
                            'rollback_switch': 'USE_V2',
                        }
                    ],
                },
            )
            rc, report, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--json',
                ]
            )
            self._assert_red(rc, report, 'EVO02', 'W1-Contract')

            # Contract phase permits removing fetch_v1 when zero callers remain + parity proved.
            _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-iface',
                            'phase': 'contract',
                            'legacy_symbol': 'fetch_v1',
                            'old_interface': 'interfaces/v1.py',
                            'new_interface': 'interfaces/v2.py',
                            'parity_test': 'tests/test_parity.py',
                            'parity_verified': True,
                        }
                    ],
                },
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--json',
                ]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_evo02_removed_public_symbol_and_posonly_tightening(self) -> None:
        """EVO02 Red->Green: removed function and regular->posonly fail."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            v1 = _write(
                repo,
                'v1.py',
                'def keep(alpha: int):\n    pass\n\ndef drop_me():\n    pass\n',
            )
            v2_bad = _write(
                repo,
                'v2_bad.py',
                'def keep(alpha: int, /):\n    pass\n',
            )
            rc, report, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(v1),
                    '--new-interface',
                    str(v2_bad),
                    '--json',
                ]
            )
            hits = self._assert_red(rc, report, 'EVO02', 'W1-Contract')
            joined = ' '.join(h['message'] for h in hits)
            self.assertIn('drop_me', joined)
            self.assertIn('positional-only', joined)

            v2_ok = _write(
                repo,
                'v2_ok.py',
                'def keep(alpha: int, *args, **kwargs):\n    pass\n\ndef drop_me():\n    pass\n',
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(v1),
                    '--new-interface',
                    str(v2_ok),
                    '--json',
                ]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_evo03_contract_callers_stay_repo_wide_under_diff_only(self) -> None:
        """EVO03 Red->Green: active callers fail even when untouched under --diff-only."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _write(repo, 'tests/test_parity.py', 'import legacy_client\n')
            _write(repo, 'legacy_client.py', 'def fetch_v1(x):\n    return x\n')
            _write(repo, 'app/clean.py', 'VALUE = 1\n')
            _write(
                repo,
                'app/stale_caller.py',
                'from legacy_client import fetch_v1\n\ndef run():\n    return fetch_v1("a")\n',
            )
            _write(
                repo,
                'app/attr_caller.py',
                'def run(client):\n    return client.fetch_v1("b")\n',
            )
            cfg = _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-contract',
                            'phase': 'contract',
                            'legacy_module': 'legacy_client',
                            'legacy_symbol': 'fetch_v1',
                            'replacement_module': 'new_client',
                            'allowed_adapter_paths': ['adapters/**'],
                            'parity_test': 'tests/test_parity.py',
                            'parity_verified': True,
                        }
                    ],
                },
            )
            # Red EVEN under --diff-only scoped to an unrelated clean file!
            rc, report, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--diff-only',
                    '--changed-files',
                    'app/clean.py',
                    '--json',
                ]
            )
            hits = self._assert_red(rc, report, 'EVO03', 'W2-Parity')
            self.assertTrue(
                any(h['path'].startswith('app/stale_caller.py:') for h in hits)
            )
            self.assertTrue(
                any(h['path'].startswith('app/attr_caller.py:') for h in hits)
            )

            # Green: caller migrated off legacy_client/fetch_v1; adapter exemption ok.
            _write(
                repo,
                'app/stale_caller.py',
                'from ports.client_seam import fetch_v2\n\ndef run():\n    return fetch_v2("a")\n',
            )
            _write(
                repo,
                'app/attr_caller.py',
                'def run(client):\n    return client.fetch_v2("b")\n',
            )
            _write(
                repo,
                'adapters/legacy_bridge.py',
                'from legacy_client import fetch_v1\n',
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--diff-only',
                    '--changed-files',
                    'app/clean.py',
                    '--json',
                ]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_evo04_seam_auto_exempt_and_caller_bypass_flagged(self) -> None:
        """EVO04 Red->Green: abstraction_seam is auto-exempt; direct caller imports fail."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            cfg = _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-seam',
                            'phase': 'migrate',
                            'legacy_module': 'legacy_client',
                            'replacement_module': 'new_client',
                            'abstraction_seam': 'ports/client_seam.py',
                            'allowed_adapter_paths': ['adapters/**'],
                            'sunset_date': '2028-01-01',
                            'rollback_switch': 'USE_NEW_CLIENT',
                        }
                    ],
                },
            )
            # Seam itself imports BOTH legacy and replacement (NOT in allowed_adapter_paths)
            # and wires the declared rollback switch.
            _write(
                repo,
                'ports/client_seam.py',
                (
                    'import os\n'
                    'import legacy_client\n'
                    'import new_client\n\n'
                    'def call_client():\n'
                    '    return new_client if os.environ.get("USE_NEW_CLIENT") else legacy_client\n'
                ),
            )
            # Red 1: caller directly imports replacement_module while seam is active.
            _write(repo, 'app/direct_caller.py', 'import new_client\n')
            # Red 2: caller imports BOTH legacy and replacement.
            _write(
                repo,
                'app/mixed_caller.py',
                'import legacy_client\nimport new_client\n',
            )
            rc, report, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--json',
                ]
            )
            hits = self._assert_red(rc, report, 'EVO04', 'W2-Parity')
            hit_files = {h['path'].split(':')[0] for h in hits}
            self.assertIn('app/direct_caller.py', hit_files)
            self.assertIn('app/mixed_caller.py', hit_files)
            self.assertNotIn('ports/client_seam.py', hit_files)

            # Green: callers route strictly through ports.client_seam.
            _write(repo, 'app/direct_caller.py', 'import ports.client_seam\n')
            _write(repo, 'app/mixed_caller.py', 'from ports import client_seam\n')
            rc_ok, rep_ok, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--json',
                ]
            )
            self._assert_green(rc_ok, rep_ok)

    def test_evo05_sunset_rollback_strict_and_invalid_date_exit_2(self) -> None:
        """EVO05 Red->Green: past sunset warns/fails under --strict; bad dates exit 2."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _write(repo, 'app/clean.py', 'X = 1\n')
            cfg = _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-zombie',
                            'phase': 'migrate',
                            'legacy_module': 'legacy_client',
                            'replacement_module': 'new_client',
                            'sunset_date': '2026-01-01',
                            'rollback_switch': '',
                        }
                    ],
                },
            )
            # Without --strict: WARNING only, exit 0.
            rc_warn, rep_warn, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--json',
                ]
            )
            self.assertEqual(rc_warn, 0)
            assert rep_warn is not None
            self.assertGreaterEqual(rep_warn['warning_count'], 2)
            self.assertTrue(
                all(f['code'] == 'EVO05' for f in rep_warn['findings'])
            )

            # With --strict AND --diff-only on unrelated file: stays manifest-wide -> exit 1!
            rc_strict, rep_strict, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--diff-only',
                    '--changed-files',
                    'app/clean.py',
                    '--strict',
                    '--json',
                ]
            )
            self._assert_red(rc_strict, rep_strict, 'EVO05', 'W2-Parity')

            # Invalid --today date format -> exit 2 with JSON error.
            for bad_date in ('2026/12/26', '20261226', 'not-a-date', '2026-02-30'):
                rc_bad, rep_bad, _, _ = _run_cli(
                    [
                        '--repo',
                        str(repo),
                        '--config',
                        str(cfg),
                        '--today',
                        bad_date,
                        '--json',
                    ]
                )
                self.assertEqual(rc_bad, 2, f'Expected exit 2 for {bad_date}')
                assert rep_bad is not None
                self.assertFalse(rep_bad['passed'])
                self.assertEqual(rep_bad['error'], 'INVALID_DATE')

            # Invalid sunset_date in manifest -> exit 2 with JSON error.
            bad_sunset_cfg = _write_json(
                repo,
                'bad_sunset.json',
                {
                    'migrations': [
                        {
                            'id': 'mig-bad-date',
                            'phase': 'expand',
                            'sunset_date': '03-01-2027',
                            'rollback_switch': 'USE_NEW',
                        }
                    ]
                },
            )
            rc_ms, rep_ms, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(bad_sunset_cfg),
                    '--json',
                ]
            )
            self.assertEqual(rc_ms, 2)
            assert rep_ms is not None
            self.assertEqual(rep_ms['error'], 'INVALID_SUNSET_DATE')

            # Green: valid future sunset_date + rollback_switch wired in production seam.
            _write(
                repo,
                'ports/client_seam.py',
                (
                    'import os\n\n'
                    'def use_new() -> bool:\n'
                    '    return os.environ.get("ENABLE_NEW_CLIENT") == "1"\n'
                ),
            )
            _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-zombie',
                            'phase': 'migrate',
                            'legacy_module': 'legacy_client',
                            'replacement_module': 'new_client',
                            'sunset_date': '2027-06-01',
                            'rollback_switch': 'ENABLE_NEW_CLIENT',
                        }
                    ],
                },
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--strict',
                    '--json',
                ]
            )
            self._assert_green(rc_ok, rep_ok)
            assert rep_ok is not None
            self.assertEqual(rep_ok['warning_count'], 0)

    def test_evo02_positional_demoted_to_kwonly_via_varargs_or_star(self) -> None:
        """EVO02 Red->Green: demoting positional param to kwonly via *args or * fails; appending defaults/*args passes."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            v1 = _write(repo, 'v1.py', 'def fetch(a, b):\n    pass\n')

            # Red 1: def fetch(a, *args, b) makes b required keyword-only -> breaks fetch(1, 2).
            v2_varargs_req = _write(
                repo, 'v2_varargs_req.py', 'def fetch(a, *args, b):\n    pass\n'
            )
            rc1, rep1, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(v1),
                    '--new-interface',
                    str(v2_varargs_req),
                    '--json',
                ]
            )
            hits1 = self._assert_red(rc1, rep1, 'EVO02', 'W1-Contract')
            self.assertIn('keyword-only', hits1[0]['message'])

            # Red 2: def fetch(a, *args, b=None) demotes b out of positional slot 1.
            v2_varargs_opt = _write(
                repo,
                'v2_varargs_opt.py',
                'def fetch(a, *args, b=None):\n    pass\n',
            )
            rc2, rep2, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(v1),
                    '--new-interface',
                    str(v2_varargs_opt),
                    '--json',
                ]
            )
            self._assert_red(rc2, rep2, 'EVO02', 'W1-Contract')

            # Red 3: def fetch(a, *, b=1) breaks positional fetch(1, 2) with TypeError.
            v2_star = _write(
                repo, 'v2_star.py', 'def fetch(a, *, b=1):\n    pass\n'
            )
            rc3, rep3, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(v1),
                    '--new-interface',
                    str(v2_star),
                    '--json',
                ]
            )
            self._assert_red(rc3, rep3, 'EVO02', 'W1-Contract')

            # Green 1: def fetch(a, b, c=None) preserves a and b positionally.
            v2_default = _write(
                repo, 'v2_default.py', 'def fetch(a, b, c=None):\n    pass\n'
            )
            rc_ok1, rep_ok1, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(v1),
                    '--new-interface',
                    str(v2_default),
                    '--json',
                ]
            )
            self._assert_green(rc_ok1, rep_ok1)

            # Green 2: def fetch(a, b, *args) keeps b at positional index 1.
            v2_keep_varargs = _write(
                repo,
                'v2_keep_varargs.py',
                'def fetch(a, b, *args):\n    pass\n',
            )
            rc_ok2, rep_ok2, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--old-interface',
                    str(v1),
                    '--new-interface',
                    str(v2_keep_varargs),
                    '--json',
                ]
            )
            self._assert_green(rc_ok2, rep_ok2)

    def test_evo05_dead_unreferenced_rollback_switch_and_wired_seam(self) -> None:
        """EVO05 Red->Green: unwired manifest rollback_switch fails under --strict; wired seam passes."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            # Only comment/docstring + test reference: must NOT count as wired production toggle.
            _write(
                repo,
                'ports/backend_seam.py',
                (
                    '"""DEAD_TOGGLE_NOT_IN_CODE."""\n'
                    '# DEAD_TOGGLE_NOT_IN_CODE\n'
                    'def call_backend() -> str:\n'
                    '    return "legacy"\n'
                ),
            )
            _write(
                repo,
                'tests/test_seam.py',
                'FLAG = "DEAD_TOGGLE_NOT_IN_CODE"\n',
            )
            _write(repo, 'app/clean.py', 'VAL = 1\n')
            cfg = _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-dead-toggle',
                            'phase': 'migrate',
                            'abstraction_seam': 'ports/backend_seam.py',
                            'sunset_date': '2028-01-01',
                            'rollback_switch': 'DEAD_TOGGLE_NOT_IN_CODE',
                        }
                    ],
                },
            )
            # Red under --strict even with --diff-only on an unrelated file.
            rc_red, rep_red, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--diff-only',
                    '--changed-files',
                    'app/clean.py',
                    '--strict',
                    '--json',
                ]
            )
            hits = self._assert_red(rc_red, rep_red, 'EVO05', 'W2-Parity')
            self.assertIn('DEAD_TOGGLE_NOT_IN_CODE', hits[0]['message'])

            # Green: wire USE_NEW_BACKEND in ports/backend_seam.py; passes even under --diff-only!
            _write(
                repo,
                'ports/backend_seam.py',
                (
                    'import os\n\n'
                    'def call_backend() -> str:\n'
                    '    if os.environ.get("USE_NEW_BACKEND") == "1":\n'
                    '        return "new"\n'
                    '    return "legacy"\n'
                ),
            )
            _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-dead-toggle',
                            'phase': 'migrate',
                            'abstraction_seam': 'ports/backend_seam.py',
                            'sunset_date': '2028-01-01',
                            'rollback_switch': 'USE_NEW_BACKEND',
                        }
                    ],
                },
            )
            rc_ok, rep_ok, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--today',
                    '2026-12-26',
                    '--diff-only',
                    '--changed-files',
                    'app/clean.py',
                    '--strict',
                    '--json',
                ]
            )
            self._assert_green(rc_ok, rep_ok)
            assert rep_ok is not None
            self.assertEqual(rep_ok['warning_count'], 0)

        # Graceful skip when repo contains zero non-test production .py files.
        with tempfile.TemporaryDirectory() as empty_tmp:
            empty_repo = pathlib.Path(empty_tmp)
            _write(empty_repo, 'tests/test_only.py', 'assert True\n')
            empty_cfg = _write_json(
                empty_repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'mig-manifest-only',
                            'phase': 'expand',
                            'sunset_date': '2028-01-01',
                            'rollback_switch': 'USE_NEW_BACKEND',
                        }
                    ],
                },
            )
            rc_empty, rep_empty, _, _ = _run_cli(
                [
                    '--repo',
                    str(empty_repo),
                    '--config',
                    str(empty_cfg),
                    '--today',
                    '2026-12-26',
                    '--strict',
                    '--json',
                ]
            )
            self._assert_green(rc_empty, rep_empty)
            assert rep_empty is not None
            self.assertEqual(rep_empty['warning_count'], 0)

    def test_evo06_parity_test_verified_and_path_traversal_guard(self) -> None:
        """EVO06 Red->Green: requires BOTH in-repo parity_test AND parity_verified: true."""
        with tempfile.TemporaryDirectory() as outer_tmp:
            outer = pathlib.Path(outer_tmp)
            repo = outer / 'repo'
            repo.mkdir()
            # Existing file OUTSIDE --repo to test '..' traversal rejection.
            _write(outer, 'outside_parity.py', 'assert True\n')
            _write(repo, 'tests/test_parity.py', 'assert True\n')
            _write(
                repo,
                'app/clean.py',
                'import os\n\nUSE_NEW_FLAG = os.environ.get("USE_NEW") == "1"\n',
            )

            def run_with_mig(mig_override: dict[str, Any]) -> tuple[int, dict[str, Any] | None]:
                base_mig: dict[str, Any] = {
                    'id': 'mig-divert',
                    'phase': 'divert',
                    'sunset_date': '2028-01-01',
                    'rollback_switch': 'USE_NEW',
                }
                base_mig.update(mig_override)
                cfg = _write_json(
                    repo,
                    'migration_manifest.json',
                    {'isolated_dependencies': [], 'migrations': [base_mig]},
                )
                rc, rep, _, _ = _run_cli(
                    [
                        '--repo',
                        str(repo),
                        '--config',
                        str(cfg),
                        '--today',
                        '2026-12-26',
                        '--diff-only',
                        '--changed-files',
                        'app/clean.py',
                        '--json',
                    ]
                )
                return rc, rep

            # Red 1: parity_verified: true alone (missing parity_test).
            rc1, rep1 = run_with_mig({'parity_verified': True})
            self._assert_red(rc1, rep1, 'EVO06', 'W1-Contract')

            # Red 2: existing parity_test alone (parity_verified: false).
            rc2, rep2 = run_with_mig(
                {'parity_test': 'tests/test_parity.py', 'parity_verified': False}
            )
            self._assert_red(rc2, rep2, 'EVO06', 'W1-Contract')

            # Red 3: nonexistent parity_test inside repo.
            rc3, rep3 = run_with_mig(
                {'parity_test': 'tests/missing.py', 'parity_verified': True}
            )
            self._assert_red(rc3, rep3, 'EVO06', 'W1-Contract')

            # Red 4: '..' path traversal resolving to an existing file OUTSIDE --repo.
            rc4, rep4 = run_with_mig(
                {'parity_test': '../outside_parity.py', 'parity_verified': True}
            )
            hits4 = self._assert_red(rc4, rep4, 'EVO06', 'W1-Contract')
            self.assertIn('escapes --repo', hits4[0]['message'])

            # Green: BOTH existing in-repo parity_test AND parity_verified: true.
            rc_ok, rep_ok = run_with_mig(
                {'parity_test': 'tests/test_parity.py', 'parity_verified': True}
            )
            self._assert_green(rc_ok, rep_ok)

    def test_diff_only_in_git_repo_tracked_untracked_and_span_intersection(self) -> None:
        """Git --diff-only ignores untouched baseline debt and catches tracked + untracked violations."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _git(repo, 'init')
            cfg = _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [
                        {
                            'name': 'vendor-sdk',
                            'forbid_imports': ['vendor_sdk'],
                            'allowed_adapter_paths': ['adapters/**'],
                        }
                    ],
                    'migrations': [],
                },
            )
            # Pre-existing untouched debt committed in baseline.
            _write(repo, 'domain/legacy_debt.py', 'import vendor_sdk\n')
            _write(
                repo,
                'domain/func_debt.py',
                (
                    'def handle():\n'
                    '    import vendor_sdk\n'
                    '    x = 1\n'
                    '    return x\n'
                ),
            )
            _write(repo, 'domain/clean.py', 'A = 1\n')
            _git(repo, 'add', '.')
            _git(repo, 'commit', '-m', 'chore: baseline')

            # 1) Edit only clean.py -> untouched debt ignored -> exit 0.
            _write(repo, 'domain/clean.py', 'A = 2\n')
            rc0, rep0, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--diff-only',
                    '--json',
                ]
            )
            self._assert_green(rc0, rep0)
            assert rep0 is not None
            self.assertTrue(rep0['diff_only'])

            # 2) Edit line inside func_debt.py enclosing function body -> span intersects -> exit 1!
            _write(
                repo,
                'domain/func_debt.py',
                (
                    'def handle():\n'
                    '    import vendor_sdk\n'
                    '    x = 2\n'
                    '    return x\n'
                ),
            )
            rc1, rep1, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--diff-only',
                    '--json',
                ]
            )
            hits1 = self._assert_red(rc1, rep1, 'EVO01', 'W2-Parity')
            self.assertTrue(
                any(h['path'].startswith('domain/func_debt.py:') for h in hits1)
            )
            # Revert func_debt.py back to HEAD.
            _git(repo, 'checkout', '--', 'domain/func_debt.py')

            # 3) Add brand-new UNTRACKED file with violation -> caught under --diff-only -> exit 1!
            _write(repo, 'domain/brand_new.py', 'import vendor_sdk\n')
            rc2, rep2, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--diff-only',
                    '--json',
                ]
            )
            hits2 = self._assert_red(rc2, rep2, 'EVO01', 'W2-Parity')
            self.assertTrue(
                any(h['path'].startswith('domain/brand_new.py:') for h in hits2)
            )

    def test_diff_only_zero_commit_git_repo_fallback(self) -> None:
        """0-commit git init repo falls back cleanly to staged + untracked diff."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            _git(repo, 'init')
            cfg = _write_json(
                repo,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [
                        {
                            'name': 'vendor-sdk',
                            'forbid_imports': ['vendor_sdk'],
                            'allowed_adapter_paths': ['adapters/**'],
                        }
                    ],
                    'migrations': [],
                },
            )
            _write(repo, 'domain/new_staged.py', 'import vendor_sdk\n')
            _git(repo, 'add', 'domain/new_staged.py')
            rc, rep, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(cfg),
                    '--diff-only',
                    '--json',
                ]
            )
            self._assert_red(rc, rep, 'EVO01', 'W2-Parity')

    def test_fail_closed_exit_2_errors_and_json_argparse(self) -> None:
        """Non-git --diff-only, bad JSON/schema, missing config, syntax error, and CLI usage exit 2."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = pathlib.Path(tmp)
            valid_cfg = _write_json(
                repo,
                'valid.json',
                {'isolated_dependencies': [], 'migrations': []},
            )

            # 1) Non-git --diff-only without --changed-files -> exit 2.
            rc1, rep1, _, _ = _run_cli(
                [
                    '--repo',
                    str(repo),
                    '--config',
                    str(valid_cfg),
                    '--diff-only',
                    '--json',
                ]
            )
            self.assertEqual(rc1, 2)
            assert rep1 is not None
            self.assertEqual(rep1['error'], 'NOT_A_GIT_REPO')

            # 2) Missing --config without both --old-interface and --new-interface -> exit 2.
            rc2, rep2, _, _ = _run_cli(['--repo', str(repo), '--json'])
            self.assertEqual(rc2, 2)
            assert rep2 is not None
            self.assertEqual(rep2['error'], 'MISSING_CONFIG')

            # 3) Only --old-interface without --new-interface -> exit 2.
            v1 = _write(repo, 'v1.py', 'def f(): pass\n')
            rc3, rep3, _, _ = _run_cli(
                ['--repo', str(repo), '--old-interface', str(v1), '--json']
            )
            self.assertEqual(rc3, 2)
            assert rep3 is not None
            self.assertEqual(rep3['error'], 'INCOMPLETE_INTERFACE_PAIR')

            # 4) Invalid JSON manifest -> exit 2.
            bad_json = _write(repo, 'bad.json', '{not valid json')
            rc4, rep4, _, _ = _run_cli(
                ['--repo', str(repo), '--config', str(bad_json), '--json']
            )
            self.assertEqual(rc4, 2)
            assert rep4 is not None
            self.assertEqual(rep4['error'], 'INVALID_JSON')

            # 5) Invalid phase in manifest -> exit 2.
            bad_phase = _write_json(
                repo,
                'bad_phase.json',
                {'migrations': [{'id': 'm1', 'phase': 'destroy'}]},
            )
            rc5, rep5, _, _ = _run_cli(
                ['--repo', str(repo), '--config', str(bad_phase), '--json']
            )
            self.assertEqual(rc5, 2)
            assert rep5 is not None
            self.assertEqual(rep5['error'], 'INVALID_PHASE')

            # 6) Unknown argparse flag with --json -> exit 2 + JSON payload on stdout.
            rc6, rep6, _, _ = _run_cli(['--unknown-flag', '--json'])
            self.assertEqual(rc6, 2)
            assert rep6 is not None
            self.assertFalse(rep6['passed'])
            self.assertEqual(rep6['error'], 'CLI_USAGE_ERROR')

            # 7) Python syntax error in scanned source file -> exit 2.
            _write(repo, 'broken.py', 'def broken(:\n')
            rc7, rep7, _, _ = _run_cli(
                ['--repo', str(repo), '--config', str(valid_cfg), '--json']
            )
            self.assertEqual(rc7, 2)
            assert rep7 is not None
            self.assertEqual(rep7['error'], 'SYNTAX_ERROR')

    def test_regression_symlink_escape_no_crash_and_evo06_reject(self) -> None:
        """Symlinked .py/parity_test/interface escaping --repo must never crash with ValueError."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            outside = root / 'outside'
            outside.mkdir()
            ext_file = outside / 'external.py'
            ext_file.write_text('def ext(): pass\n', encoding='utf-8')

            # 1) Symlinked parity_test pointing outside --repo must trigger EVO06 (exit 1), not ValueError!
            repo1 = root / 'repo_parity'
            (repo1 / 'tests').mkdir(parents=True)
            _write(repo1, 'app.py', 'USE_NEW = True\n')
            os.symlink(ext_file, repo1 / 'tests' / 'test_parity.py')
            cfg1 = _write_json(
                repo1,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'm1',
                            'phase': 'divert',
                            'sunset_date': '2028-01-01',
                            'rollback_switch': 'USE_NEW',
                            'parity_test': 'tests/test_parity.py',
                            'parity_verified': True,
                        }
                    ],
                },
            )
            rc1, rep1, out1, err1 = _run_cli([
                '--repo',
                str(repo1),
                '--config',
                str(cfg1),
                '--today',
                '2026-12-26',
                '--json',
            ])
            self.assertNotIn('Traceback', out1 + err1)
            self._assert_red(rc1, rep1, 'EVO06', 'W1-Contract')

            # 2) Symlinked old_interface pointing outside --repo must exit 2 with valid JSON.
            repo2 = root / 'repo_iface'
            repo2.mkdir()
            os.symlink(ext_file, repo2 / 'v1.py')
            _write(repo2, 'v2.py', 'def ext(): pass\n')
            cfg2 = _write_json(
                repo2,
                'migration_manifest.json',
                {
                    'isolated_dependencies': [],
                    'migrations': [
                        {
                            'id': 'm2',
                            'phase': 'expand',
                            'old_interface': 'v1.py',
                            'new_interface': 'v2.py',
                            'sunset_date': '2028-01-01',
                            'rollback_switch': 'FLAG',
                        }
                    ],
                },
            )
            rc2, rep2, out2, err2 = _run_cli([
                '--repo',
                str(repo2),
                '--config',
                str(cfg2),
                '--today',
                '2026-12-26',
                '--json',
            ])
            self.assertEqual(rc2, 2, out2 + err2)
            self.assertNotIn('Traceback', out2 + err2)
            assert rep2 is not None
            self.assertFalse(rep2['passed'])

    def test_regression_non_utf8_deep_ast_and_nonfinite_json(self) -> None:
        """Non-UTF-8 files and JSON NaN exit 2; deep AST does not crash with RecursionError."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            valid_cfg = _write_json(
                root,
                'valid.json',
                {
                    'isolated_dependencies': [
                        {
                            'name': 'sdk',
                            'forbid_imports': ['vendor_sdk'],
                            'allowed_adapter_paths': [],
                        }
                    ],
                    'migrations': [],
                },
            )

            # 1) Non-UTF-8 Python source file -> exit 2 JSON, no traceback.
            r_bin = root / 'r_bin'
            r_bin.mkdir()
            (r_bin / 'bad.py').write_bytes(b'\xff\xfe\x00def x(): pass\n')
            rc1, rep1, out1, err1 = _run_cli([
                '--repo', str(r_bin), '--config', str(valid_cfg), '--json'
            ])
            self.assertEqual(rc1, 2, out1 + err1)
            self.assertNotIn('Traceback', out1 + err1)
            assert rep1 is not None
            self.assertFalse(rep1['passed'])

            # 2) Non-UTF-8 config JSON and non-standard JSON NaN -> exit 2 JSON, no traceback.
            r_clean = root / 'r_clean'
            r_clean.mkdir()
            _write(r_clean, 'app.py', 'X = 1\n')
            bin_cfg = root / 'bin_cfg.json'
            bin_cfg.write_bytes(b'\xff\xfe\x00')
            rc2, rep2, out2, err2 = _run_cli([
                '--repo', str(r_clean), '--config', str(bin_cfg), '--json'
            ])
            self.assertEqual(rc2, 2, out2 + err2)
            self.assertNotIn('Traceback', out2 + err2)
            assert rep2 is not None
            self.assertFalse(rep2['passed'])

            nan_cfg = root / 'nan_cfg.json'
            nan_cfg.write_text(
                '{"extra": NaN, "isolated_dependencies": [], "migrations": []}',
                encoding='utf-8',
            )
            rc3, rep3, out3, err3 = _run_cli([
                '--repo', str(r_clean), '--config', str(nan_cfg), '--json'
            ])
            self.assertEqual(rc3, 2, out3 + err3)
            self.assertNotIn('Traceback', out3 + err3)
            assert rep3 is not None
            self.assertFalse(rep3['passed'])

            # 3) Deeply nested valid Python expression -> exit 0, no RecursionError.
            r_deep = root / 'r_deep'
            r_deep.mkdir()
            expr = ' + '.join(['x'] * 1500)
            _write(r_deep, 'deep.py', f'def calc(x):\n    return {expr}\n')
            rc4, rep4, out4, err4 = _run_cli([
                '--repo', str(r_deep), '--config', str(valid_cfg), '--json'
            ])
            self.assertEqual(rc4, 0, out4 + err4)
            self.assertNotIn('Traceback', out4 + err4)
            self._assert_green(rc4, rep4)

    def test_regression_diff_only_subdir_nonascii_rename_zero_commit_and_escape(
        self,
    ) -> None:
        """--diff-only covers subdirs, non-ASCII names, pure git mv, 0-commit edits, and .. escape."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            iso_cfg_data: dict[str, Any] = {
                'isolated_dependencies': [
                    {
                        'name': 'sdk',
                        'forbid_imports': ['vendor_sdk'],
                        'allowed_adapter_paths': ['adapters/**'],
                    }
                ],
                'migrations': [],
            }

            # 1) Subdirectory --repo inside outer git repo must catch tracked modifications.
            outer = root / 'outer'
            sub = outer / 'subpkg'
            sub.mkdir(parents=True)
            cfg_sub = _write_json(sub, 'mig.json', iso_cfg_data)
            _write(sub, 'domain/clean.py', 'X = 1\n')
            _git(outer, 'init')
            _git(outer, 'add', '-A')
            _git(outer, 'commit', '-m', 'baseline')
            _write(sub, 'domain/clean.py', 'import vendor_sdk\n')
            rc_s, rep_s, _, _ = _run_cli([
                '--repo', str(sub), '--config', str(cfg_sub), '--diff-only', '--json'
            ])
            self._assert_red(rc_s, rep_s, 'EVO01', 'W2-Parity')

            # 2) Non-ASCII tracked filename (core.quotepath=false).
            na = root / 'nonascii'
            na.mkdir()
            cfg_na = _write_json(na, 'mig.json', iso_cfg_data)
            _write(na, 'domain/café.py', 'X = 1\n')
            _git(na, 'init')
            _git(na, 'add', '-A')
            _git(na, 'commit', '-m', 'baseline')
            _write(na, 'domain/café.py', 'import vendor_sdk\n')
            rc_na, rep_na, _, _ = _run_cli([
                '--repo', str(na), '--config', str(cfg_na), '--diff-only', '--json'
            ])
            self._assert_red(rc_na, rep_na, 'EVO01', 'W2-Parity')

            # 3) Pure git mv adapters/sdk_user.py -> domain/sdk_user.py.
            mv = root / 'rename'
            mv.mkdir()
            cfg_mv = _write_json(mv, 'mig.json', iso_cfg_data)
            _write(mv, 'adapters/sdk_user.py', 'import vendor_sdk\n')
            _write(mv, 'domain/__init__.py', '')
            _git(mv, 'init')
            _git(mv, 'add', '-A')
            _git(mv, 'commit', '-m', 'baseline')
            _git(mv, 'mv', 'adapters/sdk_user.py', 'domain/sdk_user.py')
            rc_mv, rep_mv, _, _ = _run_cli([
                '--repo', str(mv), '--config', str(cfg_mv), '--diff-only', '--json'
            ])
            self._assert_red(rc_mv, rep_mv, 'EVO01', 'W2-Parity')

            # 4) 0-commit repo: staged clean file followed by unstaged forbidden import.
            z = root / 'zero_unstaged'
            z.mkdir()
            cfg_z = _write_json(z, 'mig.json', iso_cfg_data)
            _write(z, 'domain/mod.py', 'X = 1\n')
            _git(z, 'init')
            _git(z, 'add', '-A')
            _write(z, 'domain/mod.py', 'X = 1\n\nimport vendor_sdk\n')
            rc_z, rep_z, _, _ = _run_cli([
                '--repo', str(z), '--config', str(cfg_z), '--diff-only', '--json'
            ])
            self._assert_red(rc_z, rep_z, 'EVO01', 'W2-Parity')

            # 5) --changed-files escaping --repo must fail closed (exit 2), not silently pass.
            outside_f = root / 'outside.py'
            outside_f.write_text('import vendor_sdk\n', encoding='utf-8')
            rc_e, rep_e, out_e, err_e = _run_cli([
                '--repo',
                str(na),
                '--config',
                str(cfg_na),
                '--changed-files',
                '../outside.py',
                '--json',
            ])
            self.assertEqual(rc_e, 2, out_e + err_e)
            assert rep_e is not None
            self.assertFalse(rep_e['passed'])


if __name__ == '__main__':
    unittest.main()
