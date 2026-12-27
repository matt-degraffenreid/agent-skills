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
"""Black-box acceptance, Red->Green mutation, and regression tests for check_db_migrations.py."""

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
    / "evolutionary-database-design"
    / "scripts"
    / "check_db_migrations.py"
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
    """Runs check_db_migrations.py via python3 -B subprocess."""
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


def _clean_policy() -> dict[str, Any]:
    """Returns a clean canonical db_policy.json object."""
    return {
        "require_concurrent_index": True,
        "require_down_migration": True,
        "latest_applied_version": 2,
        "applied_versions": [1, 2],
        "schemaless_columns": ["profile_json", "attributes"],
        "schemaless_collections": ["user_profiles"],
    }


class _DbMigrationAssertionMixin(unittest.TestCase):
    """Shared contract assertions for check_db_migrations.py JSON reports."""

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
        self.assertEqual(report["tool"], "check_db_migrations")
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
        self.assertEqual(report["tool"], "check_db_migrations")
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
        self.assertEqual(report["tool"], "check_db_migrations")
        self.assertFalse(report["passed"])
        self.assertEqual(report["error"], expected_error)
        self.assertTrue(str(report.get("message", "")).strip())
        self.assertTrue(str(report.get("instruction", "")).strip())


class TestDbMigrationRulesRedToGreen(_DbMigrationAssertionMixin):
    """Clean fixture + Red->Green mutation proofs and false-positive guards for DBM01-DBM06."""

    def test_clean_repository_and_rollback_exclusions_pass_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "db_policy.json", _clean_policy())

            # Forward migration 1: .up.sql paired with .down.sql (containing DROP TABLE!).
            _write_text(
                repo / "migrations" / "0001_init.up.sql",
                """
                -- Comment mentioning DROP TABLE legacy_orders; must be ignored.
                /* Block comment with TRUNCATE TABLE accounts; must be ignored. */
                CREATE TABLE IF NOT EXISTS orders (
                    id BIGSERIAL PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'pending',
                    profile_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                    schema_version INTEGER NOT NULL DEFAULT 1
                );
                INSERT INTO audit_log (note) VALUES ('DROP TABLE users''s copy');
                DO $$
                BEGIN
                    PERFORM 'DROP COLUMN fake_col';
                END
                $$;
                """,
            )
            _write_text(
                repo / "migrations" / "0001_init.down.sql",
                "DROP TABLE IF EXISTS orders;\n",
            )

            # Forward migration 2: concurrent unique index + temp table + inline rollback section.
            _write_text(
                repo / "migrations" / "0002_indexes.sql",
                """
                CREATE TEMP TABLE IF NOT EXISTS staging_orders (
                    id BIGINT PRIMARY KEY
                );
                CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_id_status
                    ON orders (id, status);
                -- +migrate Down
                DROP INDEX CONCURRENTLY IF EXISTS idx_orders_id_status;
                """,
            )

            # Forward migration 3: contract phase with explicit governance annotation + _down.sql pair.
            _write_text(
                repo / "migrations" / "0003_contract_legacy.sql",
                """
                -- expand-contract: contract
                ALTER TABLE orders DROP COLUMN IF EXISTS legacy_code;
                """,
            )
            _write_text(
                repo / "migrations" / "0003_contract_legacy_down.sql",
                "ALTER TABLE orders ADD COLUMN legacy_code TEXT;\n",
            )

            # Extra rollback files under down/ and rollback/ must NEVER trigger forward rules.
            _write_text(
                repo / "migrations" / "down" / "unversioned_manual_down.sql",
                "DROP TABLE scratch_data;\nCREATE TABLE raw_no_if_not_exists (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "rollback" / "rollback_notes.sql",
                "TRUNCATE TABLE staging_events;\n",
            )

            # Clean runtime Python code: parameterized SQL, non-DB .execute(), versioned JSONB adapter.
            _write_text(
                repo / "src" / "app" / "orders_repo.py",
                """
                import json

                def find_order(cursor, order_id: int):
                    return cursor.execute(
                        "SELECT id, status FROM orders WHERE id = %s",
                        (order_id,),
                    ).fetchone()

                def run_workflow(workflow, step_id: str):
                    return workflow.execute(f"run-step-{step_id}")

                def save_profile(user_profiles, user_id: str, email: str):
                    user_profiles.insert_one(
                        {"user_id": user_id, "email": email, "schema_version": 2}
                    )

                def load_profile(user_profiles, user_id: str):
                    doc = user_profiles.find_one({"user_id": user_id})
                    if doc and doc["schema_version"] == 2:
                        return doc
                    return None

                def encode_profile(payload: dict) -> str:
                    profile_json = json.dumps({**payload, "schema_version": 1})
                    return profile_json

                def decode_profile(profile_json: str) -> dict:
                    data = json.loads(profile_json)
                    version = data.get("schema_version", 1)
                    return {"version": version, "data": data}
                """,
            )

            # Migration bootstrap helper exempted from runtime DDL check (DBM04).
            _write_text(
                repo / "scripts" / "schema_init.py",
                """
                def bootstrap_schema(conn):
                    conn.execute("CREATE TABLE IF NOT EXISTS schema_meta (v INT)")
                """,
            )

            rc, report, out, err = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc, 0, out + err)
            self._assert_green(rc, report)
            assert report is not None
            self.assertFalse(report["diff_only"])

    def test_dbm01_migration_filenames_duplicates_and_applied_versions_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red 1: unversioned filename, version 0, duplicate numeric versions (0002 vs 2),
            # and out-of-order migration version below max(applied_versions).
            _write_json(
                repo / "db_policy.json",
                {
                    "require_down_migration": False,
                    "applied_versions": [1, 2, 4],
                    "latest_applied_version": 4,
                },
            )
            _write_text(
                repo / "migrations" / "add_users.sql",
                "CREATE TABLE IF NOT EXISTS users (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0000_zero.sql",
                "CREATE TABLE IF NOT EXISTS zero_tbl (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0001_init.sql",
                "CREATE TABLE IF NOT EXISTS t1 (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0002_a.sql",
                "CREATE TABLE IF NOT EXISTS t2a (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "2_b.sql",
                "CREATE TABLE IF NOT EXISTS t2b (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0003_out_of_order.sql",
                "CREATE TABLE IF NOT EXISTS t3 (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0004_applied.sql",
                "CREATE TABLE IF NOT EXISTS t4 (id INT);\n",
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DBM01", "W2-Parity")
            self.assertGreaterEqual(len(hits), 4)

            # Red 2: latest_applied_version only (no applied_versions) with max(versions) < latest.
            repo2 = Path(tmp) / "repo_latest"
            _write_json(
                repo2 / "db_policy.json",
                {"require_down_migration": False, "latest_applied_version": 5},
            )
            _write_text(
                repo2 / "migrations" / "0001_init.sql",
                "CREATE TABLE IF NOT EXISTS t1 (id INT);\n",
            )
            _write_text(
                repo2 / "migrations" / "0002_next.sql",
                "CREATE TABLE IF NOT EXISTS t2 (id INT);\n",
            )
            rc_l, rep_l, _, _ = _run_cli([str(repo2), "--json"])
            self._assert_red(rc_l, rep_l, "DBM01", "W2-Parity")

            # Green: monotonic unique versions >= 1 with V-prefix and new version > max(applied_versions).
            clean = Path(tmp) / "repo_clean"
            _write_json(
                clean / "db_policy.json",
                {
                    "require_down_migration": False,
                    "applied_versions": [1, 2],
                    "latest_applied_version": 2,
                },
            )
            _write_text(
                clean / "migrations" / "0001_init.sql",
                "CREATE TABLE IF NOT EXISTS t1 (id INT);\n",
            )
            _write_text(
                clean / "migrations" / "V002_orders.sql",
                "CREATE TABLE IF NOT EXISTS t2 (id INT);\n",
            )
            _write_text(
                clean / "migrations" / "0003_items.up.sql",
                "CREATE TABLE IF NOT EXISTS t3 (id INT);\n",
            )
            _write_text(
                clean / "migrations" / "0003_items.down.sql",
                "DROP TABLE IF EXISTS t3;\n",
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(clean), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_dbm02_destructive_ddl_multicolumn_add_and_masking_guards_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "db_policy.json", {"require_down_migration": False})

            # Red: every destructive DDL form, including multi-column ALTER TABLE where
            # an earlier DEFAULT column MUST NOT mask a later ADD COLUMN ... NOT NULL!
            _write_text(
                repo / "migrations" / "0001_destructive.sql",
                """
                DROP TABLE legacy_orders;
                ALTER TABLE orders DROP COLUMN old_code;
                ALTER TABLE orders RENAME COLUMN price TO total_price;
                ALTER TABLE orders RENAME TO orders_v2;
                ALTER TABLE orders ALTER COLUMN amount TYPE BIGINT;
                ALTER TABLE orders MODIFY COLUMN status VARCHAR(32);
                TRUNCATE TABLE temp_events;
                ALTER TABLE orders
                    ADD COLUMN safe_note TEXT NOT NULL DEFAULT '',
                    ADD COLUMN unsafe_required INT NOT NULL;
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DBM02", "W1-Contract")
            self.assertEqual(len(hits), 8)

            # Green: safe ADD COLUMN NOT NULL DEFAULT, governance annotations
            # (-- expand-contract: contract and -- allow-destructive: <reason>),
            # plus comments, single-quoted strings, dollar-quoted strings, and down sections!
            _write_text(
                repo / "migrations" / "0001_destructive.sql",
                """
                -- DROP TABLE commented_out;
                /* TRUNCATE TABLE block_commented; */
                INSERT INTO docs (body) VALUES ('ALTER TABLE x DROP COLUMN y''s value');
                DO $$
                BEGIN
                    PERFORM 'DROP TABLE dollar_quoted; ALTER TABLE x RENAME TO y;';
                END
                $$;
                ALTER TABLE orders
                    ADD COLUMN safe_a TEXT NOT NULL DEFAULT 'none',
                    ADD COLUMN safe_b INT NOT NULL DEFAULT 0;
                -- +migrate Down
                DROP TABLE IF EXISTS orders;
                """,
            )
            _write_text(
                repo / "migrations" / "0002_contract_cleanup.sql",
                """
                -- expand-contract: contract
                ALTER TABLE orders DROP COLUMN legacy_code;
                """,
            )
            _write_text(
                repo / "migrations" / "0003_approved_truncate.sql",
                """
                -- allow-destructive: ephemeral staging table rebuilt nightly
                TRUNCATE TABLE staging_cache;
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_dbm03_rollback_parity_warning_vs_strict_and_down_pairing_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: (1) missing down file & inline rollback, (2) comment-only empty paired down file,
            # (3) empty inline -- +migrate Down section with no SQL tokens.
            _write_text(
                repo / "migrations" / "0001_missing_rollback.sql",
                "CREATE TABLE IF NOT EXISTS t1 (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0002_empty_down.up.sql",
                "CREATE TABLE IF NOT EXISTS t2 (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0002_empty_down.down.sql",
                "-- TODO: write rollback SQL later\n",
            )
            _write_text(
                repo / "migrations" / "0003_empty_inline.sql",
                """
                CREATE TABLE IF NOT EXISTS t3 (id INT);
                -- +migrate Down
                -- no rollback statements yet
                """,
            )

            # Without --strict: DBM03 is WARNING -> exit 0.
            rc_w, rep_w, out_w, err_w = _run_cli([str(repo), "--json"])
            self.assertEqual(rc_w, 0, out_w + err_w)
            assert rep_w is not None
            self.assertTrue(rep_w["passed"])
            self.assertEqual(rep_w["error_count"], 0)
            self.assertEqual(rep_w["warning_count"], 3)
            self.assertTrue(
                all(
                    f["code"] == "DBM03"
                    and f["severity"] == "WARNING"
                    and f["wall"] == "W2-Parity"
                    for f in rep_w["findings"]
                )
            )

            # With --strict: promoted to ERROR -> exit 1.
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            hits_s = self._assert_red(rc_s, rep_s, "DBM03", "W2-Parity")
            self.assertEqual(len(hits_s), 3)

            # Green: all supported rollback pairings (.up/.down, _up/_down, _down, down/<file>, -- rollback:, -- down).
            _write_text(
                repo / "migrations" / "down" / "0001_missing_rollback.sql",
                "DROP TABLE IF EXISTS t1;\n",
            )
            _write_text(
                repo / "migrations" / "0002_empty_down.down.sql",
                "DROP TABLE IF EXISTS t2;\n",
            )
            _write_text(
                repo / "migrations" / "0003_empty_inline.sql",
                """
                CREATE TABLE IF NOT EXISTS t3 (id INT);
                -- rollback: DROP TABLE IF EXISTS t3;
                """,
            )
            _write_text(
                repo / "migrations" / "0004_underscore.sql",
                "CREATE TABLE IF NOT EXISTS t4 (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0004_underscore_down.sql",
                "DROP TABLE IF EXISTS t4;\n",
            )
            _write_text(
                repo / "migrations" / "0005_migrate_down.sql",
                """
                CREATE TABLE IF NOT EXISTS t5 (id INT);
                -- migrate:down
                DROP TABLE IF EXISTS t5;
                """,
            )
            _write_text(
                repo / "migrations" / "0006_up_suffix_up.sql",
                "CREATE TABLE IF NOT EXISTS t6 (id INT);\n",
            )
            _write_text(
                repo / "migrations" / "0006_up_suffix_down.sql",
                "DROP TABLE IF EXISTS t6;\n",
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

            # Green 2: require_down_migration: false cleanly disables DBM03.
            repo_opt = Path(tmp) / "opt_out"
            _write_json(repo_opt / "db_policy.json", {"require_down_migration": False})
            _write_text(
                repo_opt / "migrations" / "0001_only_forward.sql",
                "CREATE TABLE IF NOT EXISTS t1 (id INT);\n",
            )
            rc_opt, rep_opt, out_opt, err_opt = _run_cli(
                [str(repo_opt), "--strict", "--json"]
            )
            self.assertEqual(rc_opt, 0, out_opt + err_opt)
            self._assert_green(rc_opt, rep_opt)

    def test_dbm04_dynamic_sql_and_runtime_ddl_vs_parameterized_and_bootstrap_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            app_file = _write_text(
                repo / "src" / "app" / "handlers.py",
                """
                from sqlalchemy import text

                def bad_queries(cursor, session, user_id, name):
                    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
                    cursor.executemany("INSERT INTO logs VALUES ('{}')".format(name), [])
                    session.execute("DELETE FROM sessions WHERE user = '%s'" % user_id)
                    cursor.execute("SELECT * FROM users WHERE name = '" + name + "'")
                    q = f"UPDATE accounts SET name = '{name}' WHERE id = {user_id}"
                    cursor.execute(q)
                    text(f"SELECT * FROM orders WHERE id = {user_id}")
                    cursor.execute("CREATE TABLE runtime_tmp (id INT)")
                    session.execute("ALTER TABLE users ADD COLUMN hack TEXT")
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DBM04", "W1-Contract")
            self.assertEqual(len(hits), 8)

            # Single-file target src/app/handlers.py still enforces runtime DDL classification.
            rc_sf, rep_sf, _, _ = _run_cli([str(app_file), "--json"])
            self._assert_red(rc_sf, rep_sf, "DBM04", "W1-Contract")

            # Green: parameterized SQL, non-DB .execute(), AND migration/bootstrap exemptions.
            _write_text(
                app_file,
                """
                from sqlalchemy import text

                def good_queries(cursor, session, workflow, user_id, name, step_name):
                    cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
                    session.execute(
                        text("SELECT * FROM orders WHERE owner = :owner"),
                        {"owner": name},
                    )
                    return workflow.execute(f"pipeline-step:{step_name}")
                """,
            )
            _write_text(
                repo / "migrations" / "runner.py",
                """
                def apply_ddl(conn):
                    conn.execute("CREATE TABLE IF NOT EXISTS applied_log (v INT)")
                """,
            )
            _write_text(
                repo / "alembic" / "env.py",
                """
                def ensure_meta(conn):
                    conn.execute("ALTER TABLE alembic_version ADD COLUMN note TEXT")
                """,
            )
            _write_text(
                repo / "db" / "bootstrap_db.py",
                """
                def init_db(conn):
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_meta ON applied_log (v)")
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_dbm05_idempotent_ddl_concurrent_index_warning_vs_strict_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(
                repo / "db_policy.json",
                {"require_down_migration": False, "require_concurrent_index": True},
            )
            # Red: CREATE TABLE / CREATE TEMP TABLE without IF NOT EXISTS,
            # CREATE INDEX without IF NOT EXISTS or CONCURRENTLY,
            # CREATE UNIQUE INDEX IF NOT EXISTS without CONCURRENTLY.
            _write_text(
                repo / "migrations" / "0001_non_idempotent.sql",
                """
                CREATE TABLE orders (id BIGINT PRIMARY KEY);
                CREATE TEMP TABLE temp_orders (id BIGINT);
                CREATE INDEX idx_orders_a ON orders (id);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_u ON orders (id);
                """,
            )

            # Without --strict: DBM05 is WARNING -> exit 0.
            rc_w, rep_w, out_w, err_w = _run_cli([str(repo), "--json"])
            self.assertEqual(rc_w, 0, out_w + err_w)
            assert rep_w is not None
            self.assertTrue(rep_w["passed"])
            self.assertEqual(rep_w["error_count"], 0)
            self.assertGreaterEqual(rep_w["warning_count"], 4)
            self.assertTrue(
                all(
                    f["code"] == "DBM05"
                    and f["severity"] == "WARNING"
                    and f["wall"] == "W3-MonolithLifecycle"
                    for f in rep_w["findings"]
                )
            )

            # With --strict: promoted to ERROR -> exit 1.
            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            self._assert_red(rc_s, rep_s, "DBM05", "W3-MonolithLifecycle")

            # Green: CREATE TEMP TABLE IF NOT EXISTS, CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS,
            # CREATE INDEX CONCURRENTLY IF NOT EXISTS, and -- allow-locking-index annotation.
            _write_text(
                repo / "migrations" / "0001_non_idempotent.sql",
                """
                CREATE TABLE IF NOT EXISTS orders (id BIGINT PRIMARY KEY);
                CREATE TEMP TABLE IF NOT EXISTS temp_orders (id BIGINT);
                CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_a ON orders (id);
                CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS idx_orders_u ON orders (id);
                -- allow-locking-index: brand-new empty lookup table
                CREATE INDEX IF NOT EXISTS idx_orders_empty ON orders (id);
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_dbm06_schemaless_sql_and_python_writes_and_reads_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(
                repo / "db_policy.json",
                {
                    "require_down_migration": False,
                    "schemaless_columns": ["payload_json", "extra_attrs"],
                    "schemaless_collections": ["customer_docs"],
                },
            )
            # Red: SQL JSONB without schema_version/adapter, Python raw doc writes, Python raw doc reads.
            _write_text(
                repo / "migrations" / "0001_unversioned_json.sql",
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    id BIGINT PRIMARY KEY,
                    payload_json JSONB NOT NULL
                );
                ALTER TABLE profiles ADD COLUMN extra_attrs JSON;
                """,
            )
            _write_text(
                repo / "src" / "app" / "docs_store.py",
                """
                import json

                def write_raw_doc(customer_docs, uid: str):
                    customer_docs.insert_one({"uid": uid, "tier": "gold"})

                def write_raw_json(row_store, uid: str):
                    payload_json = json.dumps({"uid": uid, "tier": "gold"})
                    row_store.save(payload_json)

                def read_raw_doc(customer_docs, uid: str):
                    doc = customer_docs.find_one({"uid": uid})
                    return doc["tier"]

                def read_raw_json(payload_json: str):
                    data = json.loads(payload_json)
                    return data["tier"]
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DBM06", "W1-Contract")
            self.assertEqual(len(hits), 6)

            # Green: companion schema_version column, -- schema-adapter: annotation,
            # explicit "schema_version" in writes/reads, and validation/adapter helpers!
            _write_text(
                repo / "migrations" / "0001_unversioned_json.sql",
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    id BIGINT PRIMARY KEY,
                    payload_json JSONB NOT NULL,
                    schema_version INTEGER NOT NULL DEFAULT 1
                );
                -- schema-adapter: ProfileAttrsAdapter
                ALTER TABLE profiles ADD COLUMN extra_attrs JSON;
                """,
            )
            _write_text(
                repo / "src" / "app" / "docs_store.py",
                """
                import json

                def serialize_profile(uid: str, tier: str) -> dict:
                    return {"uid": uid, "tier": tier, "schema_version": 2}

                def validate_profile(raw: dict) -> dict:
                    if raw.get("schema_version") != 2:
                        raise ValueError("unsupported schema")
                    return raw

                def write_versioned_doc(customer_docs, uid: str):
                    customer_docs.insert_one(
                        {"uid": uid, "tier": "gold", "schema_version": 2}
                    )

                def write_adapted_json(row_store, uid: str):
                    payload_json = json.dumps(serialize_profile(uid, "gold"))
                    row_store.save(payload_json)

                def read_versioned_doc(customer_docs, uid: str):
                    doc = customer_docs.find_one({"uid": uid})
                    if doc and doc["schema_version"] == 2:
                        return doc["tier"]
                    return None

                def read_adapted_json(payload_json: str):
                    data = validate_profile(json.loads(payload_json))
                    return data["tier"]
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


class TestDbMigrationDiffOnlyAndFailClosed(_DbMigrationAssertionMixin):
    """Tests --diff-only (multi-line SQL, multi-root, zero-commit, single-file), --changed-files, and exit 2."""

    def test_diff_only_multiline_sql_untracked_zero_commit_single_file_and_multi_root(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "git_repo"
            repo.mkdir()
            _init_git_repo(repo)

            # Baseline commit with untouched brownfield DBM02/DBM04 debt + multi-line SQL migration.
            _write_json(repo / "db_policy.json", {"require_down_migration": False})
            _write_text(
                repo / "migrations" / "0001_untouched_debt.sql",
                "DROP TABLE very_old_table;\n",
            )
            _write_text(
                repo / "migrations" / "0002_multiline.sql",
                """
                ALTER TABLE orders
                    ADD COLUMN notes TEXT DEFAULT 'v1',
                    DROP COLUMN deprecated_flag;
                """,
            )
            _write_text(
                repo / "src" / "app" / "untouched_app.py",
                """
                def legacy_q(cur, uid):
                    return cur.execute(f"SELECT * FROM users WHERE id = {uid}")
                """,
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Edit only line 2 of the multi-line ALTER TABLE statement in 0002_multiline.sql,
            # and add an untracked migration with a DBM05 violation.
            _write_text(
                repo / "migrations" / "0002_multiline.sql",
                """
                ALTER TABLE orders
                    ADD COLUMN notes TEXT DEFAULT 'v2',
                    DROP COLUMN deprecated_flag;
                """,
            )
            _write_text(
                repo / "migrations" / "0003_untracked_bad.sql",
                "CREATE TABLE untracked_no_if_not_exists (id INT);\n",
            )

            rc, rep, out, err = _run_cli([str(repo), "--diff-only", "--strict", "--json"])
            self.assertEqual(rc, 1, out + err)
            assert rep is not None
            self.assertTrue(rep["diff_only"])
            paths = [f["path"] for f in rep["findings"]]
            self.assertFalse(any("0001_untouched_debt.sql" in p for p in paths))
            self.assertFalse(any("untouched_app.py" in p for p in paths))
            self.assertTrue(
                any(
                    f["code"] == "DBM02" and "0002_multiline.sql" in f["path"]
                    for f in rep["findings"]
                )
            )
            self.assertTrue(
                any(
                    f["code"] == "DBM05" and "0003_untracked_bad.sql" in f["path"]
                    for f in rep["findings"]
                )
            )

            # Single-file target under --diff-only (git -C must use parent dir, not file path!).
            rc_sf, rep_sf, out_sf, err_sf = _run_cli(
                [
                    str(repo / "migrations" / "0002_multiline.sql"),
                    "--diff-only",
                    "--json",
                ]
            )
            self.assertNotIn("Traceback", out_sf + err_sf)
            self._assert_red(rc_sf, rep_sf, "DBM02", "W1-Contract")

            # Zero-commit git repo fallback.
            zrepo = root / "zero_repo"
            zrepo.mkdir()
            _init_git_repo(zrepo)
            _write_json(zrepo / "db_policy.json", {"require_down_migration": False})
            _write_text(
                zrepo / "migrations" / "0001_staged.sql",
                "DROP TABLE staging_bad;\n",
            )
            _git(zrepo, "add", "-A")
            rc_z, rep_z, _, _ = _run_cli([str(zrepo), "--diff-only", "--json"])
            self._assert_red(rc_z, rep_z, "DBM02", "W1-Contract")

            # Multi-root --migrations-dir union (separate app git repo + separate migrations git repo).
            app_repo = root / "app_repo"
            mig_repo = root / "mig_repo"
            app_repo.mkdir()
            mig_repo.mkdir()
            _init_git_repo(app_repo)
            _init_git_repo(mig_repo)
            _write_json(app_repo / "db_policy.json", {"require_down_migration": False})
            _write_text(
                app_repo / "src" / "repo.py",
                """
                def clean_select(cur, oid):
                    return cur.execute("SELECT id FROM orders WHERE id = %s", (oid,))
                """,
            )
            _write_text(
                mig_repo / "0001_init.sql",
                "CREATE TABLE IF NOT EXISTS orders (id INT);\n",
            )
            _git(app_repo, "add", "-A")
            _git(app_repo, "commit", "-m", "app baseline")
            _git(mig_repo, "add", "-A")
            _git(mig_repo, "commit", "-m", "mig baseline")

            # Add an untracked destructive migration ONLY in mig_repo while app_repo is clean.
            _write_text(mig_repo / "0002_drop.sql", "DROP TABLE orders;\n")
            rc_mr, rep_mr, out_mr, err_mr = _run_cli(
                [
                    str(app_repo),
                    "--migrations-dir",
                    str(mig_repo),
                    "--diff-only",
                    "--json",
                ]
            )
            self.assertNotIn("Traceback", out_mr + err_mr)
            self._assert_red(rc_mr, rep_mr, "DBM02", "W1-Contract")

            # Also verify --changed-files accepts a valid file inside secondary --migrations-dir root.
            rc_mcf, rep_mcf, out_mcf, err_mcf = _run_cli(
                [
                    str(app_repo),
                    "--migrations-dir",
                    str(mig_repo),
                    "--changed-files",
                    str(mig_repo / "0002_drop.sql"),
                    "--json",
                ]
            )
            self.assertNotIn("Traceback", out_mcf + err_mcf)
            self._assert_red(rc_mcf, rep_mcf, "DBM02", "W1-Contract")

    def test_fail_closed_exit_2_cli_git_changed_files_json_policy_syntax_encoding_and_symlinks(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            _write_text(
                repo / "src" / "clean.py",
                'def ok(cur, oid):\n    return cur.execute("SELECT 1 WHERE id = %s", (oid,))\n',
            )
            _write_text(
                repo / "src" / "ignored_bad.py",
                'def bad(cur, oid):\n    return cur.execute(f"SELECT * FROM t WHERE id = {oid}")\n',
            )
            outside = _write_text(root / "outside.py", "def out():\n    return 1\n")

            # 1) JSON-aware CLI usage error -> exit 2 (CLI_USAGE_ERROR).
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

            # 3) Invalid --base-ref inside git repo -> exit 2 (INVALID_BASE_REF).
            grepo = root / "grepo"
            grepo.mkdir()
            _init_git_repo(grepo)
            _write_text(grepo / "app.py", "def ok():\n    return 1\n")
            _git(grepo, "add", "-A")
            _git(grepo, "commit", "-m", "init")
            rc_ref, rep_ref, out_ref, err_ref = _run_cli(
                [str(grepo), "--diff-only", "--base-ref", "nonexistent-ref", "--json"]
            )
            self._assert_exit2(rc_ref, rep_ref, "INVALID_BASE_REF", out_ref + err_ref)

            # 4) --changed-files: valid file passes; empty/missing/dir/escaping -> exit 2.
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
            (repo / "src" / "ignored_bad.py").unlink()

            # 5) Missing target / explicit --policy / explicit --migrations-dir -> exit 2.
            for args in (
                [str(root / "missing_target"), "--json"],
                [str(repo), "--policy", str(root / "missing_policy.json"), "--json"],
                [str(repo), "--migrations-dir", str(root / "missing_migs"), "--json"],
            ):
                rc_m, rep_m, out_m, err_m = _run_cli(args)
                self._assert_exit2(rc_m, rep_m, "PATH_NOT_FOUND", out_m + err_m)

            # 6) Strict RFC-8259 NaN / Infinity / -Infinity JSON -> exit 2 (INVALID_JSON).
            for token in ("NaN", "Infinity", "-Infinity"):
                bad_j = _write_text(
                    repo / "policies" / f"nan_{token}.json",
                    f'{{"latest_applied_version": {token}}}',
                )
                rc_j, rep_j, out_j, err_j = _run_cli(
                    [str(repo), "--policy", str(bad_j), "--json"]
                )
                self._assert_exit2(rc_j, rep_j, "INVALID_JSON", out_j + err_j)

            # 7) Malformed policy containers & bool-for-int / wrong-type traps -> exit 2 (INVALID_MANIFEST).
            for idx, raw in enumerate(
                (
                    "[1, 2]",
                    '{"require_concurrent_index": "yes"}',
                    '{"require_down_migration": 1}',
                    '{"latest_applied_version": true}',
                    '{"applied_versions": [1, false]}',
                    '{"applied_versions": "1,2"}',
                    '{"schemaless_columns": "payload_json"}',
                )
            ):
                bad_p = _write_text(repo / "policies" / f"bad_policy_{idx}.json", raw)
                rc_p, rep_p, out_p, err_p = _run_cli(
                    [str(repo), "--policy", str(bad_p), "--json"]
                )
                self._assert_exit2(rc_p, rep_p, "INVALID_MANIFEST", out_p + err_p)

            # 8) Python syntax error -> exit 2 (SYNTAX_ERROR).
            r_syn = root / "r_syn"
            _write_text(r_syn / "broken.py", "def broken(:\n    pass\n")
            rc_syn, rep_syn, out_syn, err_syn = _run_cli([str(r_syn), "--json"])
            self._assert_exit2(rc_syn, rep_syn, "SYNTAX_ERROR", out_syn + err_syn)

            # 9) Non-UTF-8 .py AND non-UTF-8 .sql files -> exit 2 (READ_ERROR).
            r_bin_py = root / "r_bin_py"
            r_bin_py.mkdir()
            (r_bin_py / "bad.py").write_bytes(b"\xff\xfe\x00def x(): pass\n")
            rc_bp, rep_bp, out_bp, err_bp = _run_cli([str(r_bin_py), "--json"])
            self._assert_exit2(rc_bp, rep_bp, "READ_ERROR", out_bp + err_bp)

            r_bin_sql = root / "r_bin_sql"
            (r_bin_sql / "migrations").mkdir(parents=True)
            (r_bin_sql / "migrations" / "0001_bad.sql").write_bytes(
                b"\xff\xfeCREATE TABLE x (id INT);\n"
            )
            rc_bs, rep_bs, out_bs, err_bs = _run_cli([str(r_bin_sql), "--json"])
            self._assert_exit2(rc_bs, rep_bs, "READ_ERROR", out_bs + err_bs)

            # 10) Auto-discovered & explicit policy symlink escape -> exit 2 (SYMLINK_ESCAPE).
            ext_policy = _write_json(root / "external_policy.json", _clean_policy())
            r_sym_auto = root / "r_sym_auto"
            _write_text(r_sym_auto / "ok.py", "def ok():\n    return 1\n")
            os.symlink(ext_policy, r_sym_auto / "db_policy.json")
            rc_sa, rep_sa, out_sa, err_sa = _run_cli([str(r_sym_auto), "--json"])
            self._assert_exit2(rc_sa, rep_sa, "SYMLINK_ESCAPE", out_sa + err_sa)

            r_sym_exp = root / "r_sym_exp"
            _write_text(r_sym_exp / "ok.py", "def ok():\n    return 1\n")
            os.symlink(ext_policy, r_sym_exp / "custom_policy.json")
            rc_se, rep_se, out_se, err_se = _run_cli(
                [
                    str(r_sym_exp),
                    "--policy",
                    str(r_sym_exp / "custom_policy.json"),
                    "--json",
                ]
            )
            self._assert_exit2(rc_se, rep_se, "SYMLINK_ESCAPE", out_se + err_se)

            # 11) Text-mode clean smoke check.
            clean_txt = root / "clean_txt"
            _write_text(clean_txt / "app.py", "def ok():\n    return 1\n")
            rc_txt, _, stdout_txt, stderr_txt = _run_cli([str(clean_txt)])
            self.assertEqual(rc_txt, 0)
            self.assertTrue(stdout_txt.strip())
            self.assertEqual(stderr_txt, "")


class TestDbMigrationAdversarialEdgeCases(_DbMigrationAssertionMixin):
    """Adversarial edge-case & regression tests for check_db_migrations.py."""

    def test_dbm01_latest_applied_diff_only_and_directory_wide_sequence_plus_autodiscovery(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1) latest_applied_version under --diff-only catches newly added version <= latest,
            # while passing newly added version > latest; DBM01 remains directory-wide.
            repo = root / "git_seq"
            repo.mkdir()
            _init_git_repo(repo)
            _write_json(
                repo / "db_policy.json",
                {"require_down_migration": False, "latest_applied_version": 5},
            )
            _write_text(
                repo / "db" / "migrations" / "0001_init.sql",
                "CREATE TABLE IF NOT EXISTS t1 (id INT);\n",
            )
            _write_text(
                repo / "db" / "migrations" / "0005_applied.sql",
                "CREATE TABLE IF NOT EXISTS t5 (id INT);\n",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Add an out-of-order untracked migration with version 3 <= 5.
            _write_text(
                repo / "db" / "migrations" / "0003_backdated.sql",
                "CREATE TABLE IF NOT EXISTS t3 (id INT);\n",
            )
            rc_bad, rep_bad, _, _ = _run_cli([str(repo), "--diff-only", "--json"])
            self._assert_red(rc_bad, rep_bad, "DBM01", "W2-Parity")

            # Replace with version 6 > 5 -> Green!
            (repo / "db" / "migrations" / "0003_backdated.sql").unlink()
            _write_text(
                repo / "db" / "migrations" / "0006_forward.sql",
                "CREATE TABLE IF NOT EXISTS t6 (id INT);\n",
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

            # 2) Auto-discover direct <path> when .sql files sit directly inside <path>.
            flat = root / "flat_sql"
            _write_text(
                flat / "0001_flat.sql",
                "CREATE TABLE IF NOT EXISTS flat_t (id INT);\n-- rollback: DROP TABLE IF EXISTS flat_t;\n",
            )
            rc_f, rep_f, out_f, err_f = _run_cli([str(flat), "--strict", "--json"])
            self.assertEqual(rc_f, 0, out_f + err_f)
            self._assert_green(rc_f, rep_f)

    def test_dbm02_short_reason_rejected_and_add_without_column_keyword_caught(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "db_policy.json", {"require_down_migration": False})
            _write_text(
                repo / "migrations" / "0001_short_reason.sql",
                """
                -- allow-destructive: bad
                DROP TABLE legacy_items;
                ALTER TABLE orders ADD required_flag BOOLEAN NOT NULL;
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "DBM02", "W1-Contract")
            self.assertEqual(len(hits), 2)

    def test_dbm03_file_level_diff_only_ignores_untouched_and_flags_touched(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo)
            _write_text(
                repo / "migrations" / "0001_old_no_rollback.sql",
                "CREATE TABLE IF NOT EXISTS t1 (id INT);\n",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "baseline")

            # Add a clean migration with rollback -> untouched 0001 must NOT trigger DBM03 under --diff-only.
            _write_text(
                repo / "migrations" / "0002_reversible.sql",
                "CREATE TABLE IF NOT EXISTS t2 (id INT);\n-- rollback: DROP TABLE IF EXISTS t2;\n",
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

            # Add an irreversible migration -> MUST trigger DBM03 under --diff-only!
            _write_text(
                repo / "migrations" / "0003_irreversible.sql",
                "CREATE TABLE IF NOT EXISTS t3 (id INT);\n",
            )
            rc_red, rep_red, _, _ = _run_cli(
                [str(repo), "--diff-only", "--strict", "--json"]
            )
            hits = self._assert_red(rc_red, rep_red, "DBM03", "W2-Parity")
            self.assertEqual(len(hits), 1)
            self.assertIn("0003_irreversible.sql", hits[0]["path"])

    def test_dbm04_executescript_raw_sql_keyword_receiver_ddl_variants_and_test_exemption(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "src" / "app" / "db_ops.py",
                """
                def risky_ops(conn, runner, model_cls, uid, table_suffix):
                    conn.executescript(f"DELETE FROM logs_{table_suffix}")
                    model_cls.objects.raw(f"SELECT * FROM items WHERE id = {uid}")
                    runner.execute(f"SELECT * FROM accounts WHERE id = {uid}")
                    conn.execute("DROP TABLE temp_cache")
                    conn.execute("TRUNCATE TABLE audit_tmp")
                    conn.execute("CREATE INDEX idx_tmp ON orders (id)")
                    conn.execute("DROP INDEX idx_tmp")
                """,
            )
            # Test files under tests/ must be exempted from DBM04.
            _write_text(
                repo / "tests" / "test_sql_helpers.py",
                """
                def test_dynamic_in_test_only(conn):
                    table = "fixture_tbl"
                    conn.execute(f"CREATE TABLE {table} (id INT)")
                    assert table == "fixture_tbl"
                """,
            )
            rc, rep, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc, rep, "DBM04", "W1-Contract")
            self.assertEqual(len(hits), 7)
            self.assertFalse(any("tests/" in h["path"] for h in hits))

    def test_dbm05_temporary_unlogged_short_reason_and_policy_opt_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(
                repo / "db_policy.json",
                {"require_down_migration": False, "require_concurrent_index": True},
            )
            _write_text(
                repo / "migrations" / "0001_tables.sql",
                """
                CREATE TEMPORARY TABLE scratch_a (id INT);
                CREATE UNLOGGED TABLE scratch_b (id INT);
                -- allow-locking-index: ok
                CREATE INDEX IF NOT EXISTS idx_short ON orders (id);
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--strict", "--json"])
            hits = self._assert_red(rc_red, rep_red, "DBM05", "W3-MonolithLifecycle")
            self.assertEqual(len(hits), 3)

            # Fix tables + disable require_concurrent_index in policy -> Green.
            _write_json(
                repo / "db_policy.json",
                {"require_down_migration": False, "require_concurrent_index": False},
            )
            _write_text(
                repo / "migrations" / "0001_tables.sql",
                """
                CREATE TEMPORARY TABLE IF NOT EXISTS scratch_a (id INT);
                CREATE UNLOGGED TABLE IF NOT EXISTS scratch_b (id INT);
                CREATE INDEX IF NOT EXISTS idx_non_concurrent ON orders (id);
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_dbm06_variant_document_write_read_methods_and_utf8_bom(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(
                repo / "db_policy.json",
                {
                    "require_down_migration": False,
                    "schemaless_collections": ["events_docs"],
                },
            )
            _write_text(
                repo / "migrations" / "0001_variant.sql",
                """
                CREATE TABLE IF NOT EXISTS analytics_events (
                    id BIGINT PRIMARY KEY,
                    raw_blob VARIANT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS archive_docs (
                    id BIGINT PRIMARY KEY,
                    body DOCUMENT NOT NULL
                );
                """,
            )
            _write_text(
                repo / "src" / "app" / "doc_methods.py",
                """
                def bad_doc_ops(events_docs, doc_id: str):
                    events_docs.insert_many([{"id": doc_id, "kind": "click"}])
                    events_docs.replace_one({"id": doc_id}, {"id": doc_id, "kind": "view"})
                    events_docs.put_item(Item={"id": doc_id, "kind": "tap"})
                    events_docs.set_document({"id": doc_id, "kind": "open"})
                    item = events_docs.get_item(Key={"id": doc_id})
                    return item["kind"]
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DBM06", "W1-Contract")
            self.assertEqual(len(hits), 7)

            # Green: parse/adapter helpers + schema_version + UTF-8 BOM on .sql & .py files!
            (repo / "migrations" / "0001_variant.sql").write_bytes(
                b"\xef\xbb\xbfCREATE TABLE IF NOT EXISTS analytics_events (\n"
                b"    id BIGINT PRIMARY KEY,\n"
                b"    raw_blob VARIANT NOT NULL,\n"
                b"    schema_version INTEGER NOT NULL DEFAULT 1\n"
                b");\n"
            )
            (repo / "src" / "app" / "doc_methods.py").write_bytes(
                b"\xef\xbb\xbfdef parse_document(raw):\n"
                b"    return raw\n\n"
                b"def good_doc_ops(events_docs, doc_id: str):\n"
                b"    events_docs.insert_many([{'id': doc_id, 'schema_version': 1}])\n"
                b"    item = parse_document(events_docs.get_item(Key={'id': doc_id}))\n"
                b"    return item\n"
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


class TestDbMigrationR2HillClimbRegressions(_DbMigrationAssertionMixin):
    """R1->R2 hill-climb regression tests (M6.1-M6.3) for check_db_migrations.py."""

    def test_m6_1_import_aliases_static_concat_and_module_level_runtime_ddl_red_then_green(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(
                repo / "db_policy.json",
                {
                    "require_down_migration": False,
                    "schemaless_columns": ["profile_json"],
                },
            )
            # Red: aliased sqlalchemy text, module-level RUNTIME_DDL, dynamic concat on BASE_SELECT,
            # and aliased `from json import dumps, loads` unversioned writes/reads.
            _write_text(
                repo / "src" / "app" / "aliased_queries.py",
                """
                from json import dumps, loads
                from sqlalchemy import text as sa_text

                BASE_SELECT = "SELECT id, status FROM orders"
                RUNTIME_DDL = "CREATE TABLE runtime_shadow (id INT)"

                def bad_aliased_sql(cursor, oid: int):
                    cursor.execute(sa_text(f"SELECT * FROM orders WHERE id = {oid}"))
                    cursor.execute(RUNTIME_DDL)
                    cursor.execute(BASE_SELECT + " WHERE id = " + str(oid))

                def bad_aliased_json(store, uid: str, profile_json: str):
                    payload_json = dumps({"uid": uid, "tier": "silver"})
                    store.save(profile_json=dumps({"uid": uid, "tier": "bronze"}))
                    parsed = loads(profile_json)
                    return parsed["tier"], payload_json
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            self.assertEqual(rc_red, 1)
            assert rep_red is not None
            dbm04_hits = [f for f in rep_red["findings"] if f["code"] == "DBM04"]
            dbm06_hits = [f for f in rep_red["findings"] if f["code"] == "DBM06"]
            self.assertEqual(len(dbm04_hits), 3)
            self.assertEqual(len(dbm06_hits), 3)
            for item in dbm04_hits + dbm06_hits:
                self._assert_finding_schema(item)
                self.assertEqual(item["wall"], "W1-Contract")
                self.assertEqual(item["severity"], "ERROR")

            # Green: static module-level BASE_SELECT + " WHERE id = %s" parameterized,
            # parameterized sa_text(...), and versioned aliased dumps/loads!
            _write_text(
                repo / "src" / "app" / "aliased_queries.py",
                """
                from json import dumps, loads
                from sqlalchemy import text as sa_text

                BASE_SELECT = "SELECT id, status FROM orders"

                def good_aliased_sql(cursor, oid: int):
                    cursor.execute(BASE_SELECT + " WHERE id = %s", (oid,))
                    cursor.execute(
                        sa_text("SELECT id FROM orders WHERE id = :oid"),
                        {"oid": oid},
                    )

                def good_aliased_json(store, uid: str, profile_json: str):
                    payload_json = dumps(
                        {"uid": uid, "tier": "silver", "schema_version": 1}
                    )
                    store.save(
                        profile_json=dumps(
                            {"uid": uid, "tier": "bronze", "schema_version": 1}
                        )
                    )
                    parsed = loads(profile_json)
                    if parsed.get("schema_version") == 1:
                        return parsed["tier"], payload_json
                    return None, payload_json
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m6_2_unrelated_parse_helper_still_flags_dbm06_until_result_validated(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(
                repo / "db_policy.json",
                {
                    "require_down_migration": False,
                    "schemaless_columns": ["profile_json"],
                    "schemaless_collections": ["user_profiles"],
                },
            )
            # Red: calling unrelated parse_order_id(...) in the same function MUST NOT exempt
            # unvalidated document reads from DBM06!
            _write_text(
                repo / "src" / "app" / "profile_reader.py",
                """
                import json

                def parse_order_id(raw_id: str) -> str:
                    return raw_id.strip()

                def read_collection_with_unrelated_parse(user_profiles, raw_id: str):
                    oid = parse_order_id(raw_id)
                    doc = user_profiles.find_one({"order_id": oid})
                    return doc["tier"]

                def read_json_with_unrelated_parse(profile_json: str, raw_id: str):
                    oid = parse_order_id(raw_id)
                    payload = json.loads(profile_json)
                    return oid, payload["tier"]
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DBM06", "W1-Contract")
            self.assertEqual(len(hits), 2)

            # Green: read results explicitly consumed by a schema/validation adapter or checked for schema_version.
            _write_text(
                repo / "src" / "app" / "profile_reader.py",
                """
                import json

                def parse_order_id(raw_id: str) -> str:
                    return raw_id.strip()

                def validate_profile(doc: dict) -> dict:
                    if doc.get("schema_version") != 1:
                        raise ValueError("unsupported schema_version")
                    return doc

                def read_collection_validated(user_profiles, raw_id: str):
                    oid = parse_order_id(raw_id)
                    doc = validate_profile(user_profiles.find_one({"order_id": oid}))
                    return doc["tier"]

                def read_json_checked(profile_json: str, raw_id: str):
                    oid = parse_order_id(raw_id)
                    payload = json.loads(profile_json)
                    if payload.get("schema_version") != 1:
                        raise ValueError("bad version")
                    return oid, payload["tier"]
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

    def test_m6_3_multiline_rollback_header_splits_cleanly_while_empty_rollback_flags_dbm03(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Red: `-- rollback:` header followed ONLY by comments (no executable SQL) flags DBM03,
            # with zero DBM02 false positives.
            _write_text(
                repo / "migrations" / "0001_audit_events.sql",
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    id BIGSERIAL PRIMARY KEY,
                    event_name TEXT NOT NULL
                );
                -- rollback:
                -- TODO: add DROP TABLE IF EXISTS audit_events;
                """,
            )
            rc_w, rep_w, out_w, err_w = _run_cli([str(repo), "--json"])
            self.assertEqual(rc_w, 0, out_w + err_w)
            assert rep_w is not None
            self.assertEqual(rep_w["error_count"], 0)
            self.assertEqual(rep_w["warning_count"], 1)
            self.assertEqual(rep_w["findings"][0]["code"], "DBM03")
            self.assertEqual(rep_w["findings"][0]["severity"], "WARNING")

            rc_s, rep_s, _, _ = _run_cli([str(repo), "--strict", "--json"])
            hits_s = self._assert_red(rc_s, rep_s, "DBM03", "W2-Parity")
            self.assertEqual(len(hits_s), 1)

            # Green: multiline `-- rollback:\nDROP TABLE IF EXISTS audit_events;` splits rollback
            # cleanly from forward DDL -> zero DBM02 and zero DBM03 under --strict!
            _write_text(
                repo / "migrations" / "0001_audit_events.sql",
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    id BIGSERIAL PRIMARY KEY,
                    event_name TEXT NOT NULL
                );
                -- rollback:
                DROP TABLE IF EXISTS audit_events;
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)


class TestDbMigrationGate2Regressions(_DbMigrationAssertionMixin):
    """Gate 2 P0/P1 regression tests for check_db_migrations.py."""

    def test_p0_2_deep_valid_asts_complete_and_deep_dynamic_concat_triggers_dbm04(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = root / "clean_deep"
            elif_lines = ["def deep_elif(x: int) -> int:", "    if x == 0:", "        return 0"]
            for i in range(1, 1000):
                elif_lines.append(f"    elif x == {i}:")
                elif_lines.append(f"        return {i}")
            elif_lines.append("    else:")
            elif_lines.append("        return -1")
            _write_text(clean / "src" / "deep_elif.py", "\n".join(elif_lines) + "\n")

            add_expr = " + ".join(["x"] * 1000)
            _write_text(
                clean / "src" / "deep_add.py",
                f"def deep_add(x: int) -> int:\n    return {add_expr}\n",
            )

            unary_expr = ("not " * 1000) + "flag"
            _write_text(
                clean / "src" / "deep_unary.py",
                f"def deep_unary(flag: bool) -> bool:\n    return {unary_expr}\n",
            )

            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(clean), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self.assertNotIn("Traceback", out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

            # Deep 1000-term '+' concatenation ending in dynamic value MUST still trigger DBM04 without RecursionError.
            bad = root / "bad_deep_sql"
            dyn_concat = " + ".join(['"SELECT 1"'] + ['" + 1"'] * 998 + ["str(uid)"])
            _write_text(
                bad / "src" / "app" / "deep_sql.py",
                f"def run_bad(cursor, uid: int):\n    return cursor.execute({dyn_concat})\n",
            )
            rc_red, rep_red, out_red, err_red = _run_cli([str(bad), "--json"])
            self.assertNotIn("Traceback", out_red + err_red)
            self._assert_red(rc_red, rep_red, "DBM04", "W1-Contract")

    def test_challenger2_p1_1_large_repetitive_alter_table_sql_completes_fast(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "db_policy.json", {"require_down_migration": False})
            big_sql = ("ALTER TABLE t " * 4000) + "ADD COLUMN note TEXT DEFAULT '';\n"
            _write_text(repo / "migrations" / "0001_big_alter.sql", big_sql)

            t0 = time.monotonic()
            rc, rep, out, err = _run_cli([str(repo), "--strict", "--json"])
            elapsed = time.monotonic() - t0
            self.assertEqual(rc, 0, out + err)
            self.assertLess(elapsed, 2.0, f"SQL scanning took too long: {elapsed:.2f}s")
            self._assert_green(rc, rep)

    def test_shard3_p1_2_references_document_variant_exempt_while_pg_catalog_jsonb_flagged(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_json(repo / "db_policy.json", {"require_down_migration": False})
            # Green: REFERENCES document (id) and REFERENCES variant (id) are FK table names, NOT schemaless types!
            _write_text(
                repo / "migrations" / "0001_fk_refs.sql",
                """
                CREATE TABLE IF NOT EXISTS item_links (
                    id BIGSERIAL PRIMARY KEY,
                    doc_id BIGINT NOT NULL REFERENCES document (id),
                    var_id BIGINT REFERENCES variant (id)
                );
                ALTER TABLE item_links
                    ADD COLUMN parent_doc_id BIGINT REFERENCES document (id);
                """,
            )
            rc_ok, rep_ok, out_ok, err_ok = _run_cli([str(repo), "--strict", "--json"])
            self.assertEqual(rc_ok, 0, out_ok + err_ok)
            self._assert_green(rc_ok, rep_ok)

            # Red: pg_catalog.jsonb and VARIANT column types MUST still trigger DBM06!
            _write_text(
                repo / "migrations" / "0002_real_schemaless.sql",
                """
                CREATE TABLE IF NOT EXISTS event_blobs (
                    id BIGSERIAL PRIMARY KEY,
                    meta pg_catalog.jsonb NOT NULL
                );
                ALTER TABLE event_blobs ADD COLUMN extra VARIANT;
                """,
            )
            rc_red, rep_red, _, _ = _run_cli([str(repo), "--json"])
            hits = self._assert_red(rc_red, rep_red, "DBM06", "W1-Contract")
            self.assertEqual(len(hits), 2)

    def test_shard3_p1_3_missing_git_changed_files_passes_and_diff_only_exits_2(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _write_text(
                repo / "app.py",
                'def ok(cur, oid: int):\n    return cur.execute("SELECT 1 WHERE id = %s", (oid,))\n',
            )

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
