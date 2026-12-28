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
"""Audits SQL migrations, database policies, and Python data-access code (DBM01-DBM06).

Enforces Evolutionary Database Design, Expand-Contract zero-downtime migration
safety, rollback parity, parameterized data access, idempotent and non-locking
DDL, and explicit schema versioning for schemaless JSON/document persistence:
  DBM01  Non-monotonic, duplicate, or unversioned migration filenames
  DBM02  Destructive zero-downtime-breaking DDL without governance annotation
  DBM03  Irreversible forward migration lacking paired down file or rollback SQL
  DBM04  Unparameterized dynamic SQL or runtime schema-mutating DDL in app code
  DBM05  Non-idempotent CREATE TABLE/INDEX or locking CREATE INDEX
  DBM06  Unversioned schemaless JSON/document columns, writes, or reads

Typical usage example:

    python3 -B check_db_migrations.py . --strict --json
    python3 -B check_db_migrations.py src/ --migrations-dir migrations/ --policy db_policy.json --json
    python3 -B check_db_migrations.py . --diff-only --base-ref HEAD --strict --json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
from collections.abc import Sequence
import dataclasses
import json
import os
import pathlib
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "check_db_migrations"
DEFAULT_POLICY_NAME = "db_policy.json"

SKIP_DIRS: frozenset[str] = frozenset({
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    ".tox",
    "dist",
    "build",
})

ROLLBACK_DIR_NAMES: frozenset[str] = frozenset({"down", "rollback"})

MIGRATION_EXEMPT_DIR_NAMES: frozenset[str] = frozenset({
    "migrations",
    "migration",
    "alembic",
    "scripts",
})

MIGRATION_EXEMPT_STEM_SUBSTRS: tuple[str, ...] = (
    "migrate",
    "migration",
    "bootstrap",
    "schema_init",
)

SQL_EXEC_METHODS: frozenset[str] = frozenset({
    "execute",
    "executemany",
    "executescript",
    "text",
    "raw",
})

SQL_EXEC_DIRECT_CALLS: frozenset[str] = frozenset({"text", "raw"})

DB_RECEIVER_TOKENS: frozenset[str] = frozenset({
    "cur",
    "cursor",
    "conn",
    "connection",
    "db",
    "session",
    "engine",
    "tx",
    "txn",
    "sql",
    "sa",
    "sqlalchemy",
    "objects",
})

DOC_WRITE_METHODS: frozenset[str] = frozenset({
    "insert_one",
    "insert_many",
    "replace_one",
    "put_item",
    "set_document",
})

DOC_READ_METHODS: frozenset[str] = frozenset({
    "find_one",
    "get_item",
})

SCHEMA_HELPER_PREFIXES: tuple[str, ...] = (
    "validate_",
    "parse_",
    "serialize_",
    "deserialize_",
    "migrate_document",
)

ROLLBACK_PLACEHOLDER_TOKENS: frozenset[str] = frozenset({
    "none",
    "na",
    "todo",
    "tbd",
    "irreversible",
    "manual",
    "placeholder",
})

_MIGRATION_FILE_RE = re.compile(
    r"^(?:V)?(\d+)[_-][A-Za-z0-9][A-Za-z0-9_.-]*\.sql$"
)
_DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_IDENT_SPLIT_RE = re.compile(r"[^A-Za-z0-9]+")
_CAMEL_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\b)|\d+")
_SQL_WORD_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9_]*\b")

_SQL_KEYWORD_RE = re.compile(
    r"(?i)\b(?:"
    r"SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|TRUNCATE|"
    r"WITH|MERGE|REPLACE|WHERE|FROM|INTO"
    r")\b"
)

_RUNTIME_DDL_RE = re.compile(
    r"(?i)\b(?:"
    r"CREATE\s+(?:(?:TEMP|TEMPORARY|UNLOGGED|GLOBAL\s+TEMPORARY|LOCAL\s+TEMPORARY)\s+)?TABLE|"
    r"ALTER\s+TABLE|"
    r"DROP\s+TABLE|"
    r"DROP\s+COLUMN|"
    r"TRUNCATE\s+TABLE|"
    r"CREATE\s+(?:UNIQUE\s+)?INDEX|"
    r"DROP\s+INDEX"
    r")\b"
)

_DOWN_SECTION_RE = re.compile(
    r"(?i)^\s*--\s*(?:"
    r"\+\s*(?:migrate|goose)\s+down\b|"
    r"migrate\s*:\s*down\b|"
    r"down(?:\s+migration)?\s*[:\-]?\s*$|"
    r"rollback(?:\s+migration)?\s*[:\-]?\s*$"
    r")"
)
_INLINE_ROLLBACK_RE = re.compile(r"(?i)^\s*--\s*rollback\s*:\s*(.+?)\s*$")
_EXPAND_CONTRACT_RE = re.compile(r"(?i)--\s*expand-contract\s*:\s*contract\b")
_ALLOW_DESTRUCTIVE_RE = re.compile(r"(?i)--\s*allow-destructive\s*:\s*(.+)$")
_ALLOW_LOCKING_INDEX_RE = re.compile(
    r"(?i)--\s*allow-locking-index\s*:\s*(.+)$"
)
_SCHEMA_ADAPTER_RE = re.compile(r"(?i)--\s*schema-adapter\s*:\s*(\S+)")

_TX_WRAPPER_RE = re.compile(
    r"(?i)^\s*(?:BEGIN(?:\s+TRANSACTION|\s+WORK)?|START\s+TRANSACTION)\s*$"
)
_DROP_TABLE_RE = re.compile(r"(?i)\bDROP\s+TABLE\b")
_DROP_COLUMN_RE = re.compile(r"(?i)\bDROP\s+COLUMN\b")
_RENAME_COLUMN_RE = re.compile(r"(?i)\bRENAME\s+COLUMN\b")
_RENAME_TO_RE = re.compile(r"(?i)\bRENAME\s+TO\b")
_TRUNCATE_TABLE_RE = re.compile(r"(?i)\bTRUNCATE\s+TABLE\b")
_ALTER_COL_TYPE_CLAUSE_RE = re.compile(
    r"(?i)^\s*ALTER\s+(?:COLUMN\s+)?"
    r"(?:\"[^\"]+\"|`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*)\s+"
    r"(?:SET\s+DATA\s+)?TYPE\b"
)
_MODIFY_COL_CLAUSE_RE = re.compile(r"(?i)^\s*MODIFY\s+COLUMN\b")
_ALTER_TABLE_HEAD_RE = re.compile(
    r"(?i)^\s*ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?"
    r"((?:\"[^\"]+\"|`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*)"
    r"(?:\.(?:\"[^\"]+\"|`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*))?)\s+([\s\S]+)$"
)
_ADD_COL_CLAUSE_RE = re.compile(
    r"(?i)^\s*ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?"
    r"(?!(?:CONSTRAINT|PRIMARY\s+KEY|FOREIGN\s+KEY|UNIQUE|CHECK|INDEX|KEY|PARTITION)\b)"
    r"(\"[^\"]+\"|`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*)\s+([\s\S]+)$"
)
_CREATE_TABLE_RE = re.compile(
    r"(?i)^\s*CREATE\s+(?:(?:TEMP|TEMPORARY|UNLOGGED|GLOBAL\s+TEMPORARY|LOCAL\s+TEMPORARY)\s+)?TABLE\b"
)
_CREATE_TABLE_INE_RE = re.compile(
    r"(?i)^\s*CREATE\s+(?:(?:TEMP|TEMPORARY|UNLOGGED|GLOBAL\s+TEMPORARY|LOCAL\s+TEMPORARY)\s+)?"
    r"TABLE\s+IF\s+NOT\s+EXISTS\b"
)
_CREATE_TABLE_NAME_RE = re.compile(
    r"(?i)^\s*CREATE\s+(?:(?:TEMP|TEMPORARY|UNLOGGED|GLOBAL\s+TEMPORARY|LOCAL\s+TEMPORARY)\s+)?"
    r"TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?"
    r"((?:\"[^\"]+\"|`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*)"
    r"(?:\.(?:\"[^\"]+\"|`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*))?)\s*\("
)
_CREATE_INDEX_RE = re.compile(r"(?i)^\s*CREATE\s+(?:UNIQUE\s+)?INDEX\b")
_SCHEMALESS_SQL_TYPE_RE = re.compile(
    r"(?i)^\s*(?:(?:\"[^\"]+\"|`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*)\s*\.\s*)?"
    r"(?:JSONB|JSON|VARIANT|DOCUMENT)\b"
)
_TABLE_CONSTRAINT_START_RE = re.compile(
    r"(?i)^\s*(?:CONSTRAINT|PRIMARY\s+KEY|FOREIGN\s+KEY|UNIQUE|CHECK|EXCLUDE|INDEX|KEY)\b"
)
_COL_DEF_HEAD_RE = re.compile(
    r"^\s*(\"[^\"]+\"|`[^`]+`|[A-Za-z_][A-Za-z0-9_$]*)\s+([\s\S]+)$"
)


class FatalCliError(Exception):
    """Signals an unrecoverable CLI or input error that exits with code 2.

    Attributes:
        code: A machine-readable error code describing the failure.
        message: A human-readable explanation of the error.
        instruction: A remediation action for correcting the input or command.
    """

    def __init__(self, code: str, message: str, instruction: str) -> None:
        """Creates a fatal CLI error with structured remediation metadata.

        Args:
            code: A machine-readable error identifier.
            message: A human-readable description of the failure.
            instruction: A remediation instruction for the caller.
        """
        super().__init__(message)
        self.code = code
        self.message = message
        self.instruction = instruction


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents one evolutionary database migration or data-access violation.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, from `DBM01` through `DBM06`.
        wall: The verification category label for the finding.
        path: The portable relative POSIX path of the audited file.
        message: A human-readable description of the violation.
        instruction: A concrete remediation step for resolving the violation.
        span_start: Optional. The 1-based starting line number of the
            violation, or `None` when not tied to a line span. Defaults to
            `None`.
        span_end: Optional. The 1-based ending line number of the violation,
            or `None` when not tied to a line span. Defaults to `None`.
    """

    severity: str
    code: str
    wall: str
    path: str
    message: str
    instruction: str
    span_start: int | None = None
    span_end: int | None = None

    def to_dict(self) -> dict[str, str]:
        """Converts the finding to the shared 6-key CLI JSON report mapping.

        Returns:
            A dictionary containing the `severity`, `code`, `wall`, `path`,
            `message`, and `instruction` fields.
        """
        return {
            "severity": self.severity,
            "code": self.code,
            "wall": self.wall,
            "path": self.path,
            "message": self.message,
            "instruction": self.instruction,
        }


@dataclasses.dataclass(frozen=True)
class DbPolicy:
    """Stores validated configuration loaded from `db_policy.json`.

    Attributes:
        path: The resolved filesystem path to the policy file, or `None` when
            using default policy settings.
        display_path: The portable relative POSIX path of the policy file, or
            `None` when using defaults.
        require_concurrent_index: Optional. True if `CREATE INDEX` statements
            must use `CONCURRENTLY` unless annotated; false otherwise.
            Defaults to `True`.
        require_down_migration: Optional. True if forward migrations require a
            paired down migration or rollback SQL; false otherwise. Defaults
            to `True`.
        latest_applied_version: Optional. The highest migration version
            already applied in production, or `None` if unset. Defaults to
            `None`.
        applied_versions: Optional. A tuple of integer migration versions
            recorded as applied, or `None` if unset. Defaults to `None`.
        schemaless_columns: Optional. A frozenset of lowercase column names
            tracked as schemaless JSON or document payloads. Defaults to an
            empty frozenset.
        schemaless_collections: Optional. A frozenset of lowercase collection
            names tracked as schemaless document stores. Defaults to an empty
            frozenset.
    """

    path: pathlib.Path | None
    display_path: str | None
    require_concurrent_index: bool = True
    require_down_migration: bool = True
    latest_applied_version: int | None = None
    applied_versions: tuple[int, ...] | None = None
    schemaless_columns: frozenset[str] = frozenset()
    schemaless_collections: frozenset[str] = frozenset()


@dataclasses.dataclass(frozen=True)
class SqlStatement:
    """Stores one top-level SQL statement with its source line span and comments.

    Attributes:
        masked_sql: The SQL statement text with comments and string literals
            replaced by spaces while preserving newlines.
        stmt_start: The 1-based starting line number of the statement.
        stmt_end: The 1-based ending line number of the statement.
        attached_comments: A tuple of `--` comments directly preceding or
            inline with the statement.
        header_comments: A tuple of file-level header `--` comments applicable
            to all statements in the migration file.
    """

    masked_sql: str
    stmt_start: int
    stmt_end: int
    attached_comments: tuple[str, ...]
    header_comments: tuple[str, ...]


def _emit_fatal(
    code: str,
    message: str,
    instruction: str,
    as_json: bool,
) -> int:
    """Emits a structured exit-2 error to stdout (--json) or stderr (text)."""
    if as_json:
        payload = {
            "tool": TOOL_NAME,
            "passed": False,
            "error": code,
            "message": message,
            "instruction": instruction,
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    else:
        sys.stderr.write(f"ERROR [{code}]: {message}\n")
        sys.stderr.write(f"Instruction: {instruction}\n")
    return 2


class _JsonAwareArgumentParser(argparse.ArgumentParser):
    """ArgumentParser emitting structured JSON on usage errors with --json."""

    _active_argv: Sequence[str] | None = None

    def parse_args(  # type: ignore[override]
        self,
        args: Sequence[str] | None = None,
        namespace: argparse.Namespace | None = None,
    ) -> argparse.Namespace:
        prev = _JsonAwareArgumentParser._active_argv
        _JsonAwareArgumentParser._active_argv = (
            list(args) if args is not None else sys.argv[1:]
        )
        try:
            return super().parse_args(args, namespace)
        finally:
            _JsonAwareArgumentParser._active_argv = prev

    def error(self, message: str) -> NoReturn:
        raw_argv = (
            _JsonAwareArgumentParser._active_argv
            if _JsonAwareArgumentParser._active_argv is not None
            else sys.argv[1:]
        )
        as_json = "--json" in raw_argv
        code = _emit_fatal(
            "CLI_USAGE_ERROR",
            message,
            (
                f"Run `python3 -B {TOOL_NAME}.py --help` to inspect valid "
                "arguments and pass an existing target path."
            ),
            as_json,
        )
        raise SystemExit(code)


def _reject_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _is_strict_int(value: Any) -> bool:
    """Returns True for int values while strictly excluding bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _read_text_utf8(fp: pathlib.Path, label: str) -> str:
    """Reads a UTF-8 file, stripping UTF-8 BOM and failing closed on errors."""
    try:
        raw = fp.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to read {label} as UTF-8: {err}",
            f"Ensure {label} is a readable UTF-8 text file.",
        ) from err
    if raw.startswith("\ufeff"):
        raw = raw[1:]
    return raw


def _display_path_for(
    fp: pathlib.Path,
    target: pathlib.Path,
    migrations_dir: pathlib.Path | None = None,
) -> str:
    """Computes a portable relative POSIX path without leaking host dirs."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
    elif resolved.is_relative_to(target_res):
        return resolved.relative_to(target_res).as_posix()

    if migrations_dir is not None:
        mig_res = migrations_dir.resolve()
        if resolved.is_relative_to(mig_res):
            rel = resolved.relative_to(mig_res).as_posix()
            return f"{mig_res.name}/{rel}"
    return resolved.name


def _has_skip_dir_component(rel_parts: Sequence[str]) -> bool:
    """Returns True if any directory component is in SKIP_DIRS."""
    return any(part in SKIP_DIRS for part in rel_parts[:-1])


def _is_test_py(fp: pathlib.Path, rel_parts: Sequence[str]) -> bool:
    """Returns True if a Python file is a test module or under tests/."""
    name = fp.name
    if not name.endswith(".py"):
        return False
    if name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py":
        return True
    return any(part.lower() in ("tests", "test") for part in rel_parts[:-1])


def _is_rollback_sql(fp: pathlib.Path, rel_parts: Sequence[str]) -> bool:
    """Returns True if a SQL file is a down/rollback script or under down/rollback."""
    lower_name = fp.name.lower()
    if lower_name.endswith(".down.sql") or lower_name.endswith("_down.sql"):
        return True
    return any(part.lower() in ROLLBACK_DIR_NAMES for part in rel_parts[:-1])


def _is_migration_exempt_py(
    fp: pathlib.Path,
    target: pathlib.Path,
    raw_target_arg: str,
) -> bool:
    """Classifies whether a Python module is a migration/bootstrap script."""
    if target.is_dir() and fp.resolve().is_relative_to(target.resolve()):
        parts = fp.resolve().relative_to(target.resolve()).parts
    else:
        raw_path = pathlib.Path(raw_target_arg)
        if not raw_path.is_absolute():
            parts = raw_path.parts
        else:
            # Avoid host temp-directory prefix leakage on absolute single-file paths.
            parent_name = fp.parent.name
            parts = (parent_name, fp.name) if parent_name else (fp.name,)

    dir_parts = parts[:-1]
    if any(part.lower() in MIGRATION_EXEMPT_DIR_NAMES for part in dir_parts):
        return True
    stem_lower = fp.stem.lower()
    return any(sub in stem_lower for sub in MIGRATION_EXEMPT_STEM_SUBSTRS)


def _check_symlink_escape(
    cand: pathlib.Path,
    resolved: pathlib.Path,
    target_root: pathlib.Path,
    target_raw_root_abs: pathlib.Path,
    label: str,
) -> None:
    """Fails closed with SYMLINK_ESCAPE if a symlinked path escapes target root."""
    cand_abs = pathlib.Path(os.path.abspath(cand))
    within_raw_target = (
        cand_abs.is_relative_to(target_raw_root_abs)
        or cand_abs.is_relative_to(target_root)
    )
    if (cand.is_symlink() or within_raw_target) and not resolved.is_relative_to(
        target_root
    ):
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"{label} symlink resolves outside the audited root.",
            f"Keep {label} strictly inside the audited repository without external symlinks.",
        )


def _resolve_cli_subpath(
    raw_arg: str,
    target_root: pathlib.Path,
) -> pathlib.Path:
    """Resolves a CLI path argument against cwd or target_root without following links."""
    cand = pathlib.Path(raw_arg)
    if cand.is_absolute() or cand.exists() or cand.is_symlink():
        return cand
    alt = target_root / cand
    if alt.exists() or alt.is_symlink():
        return alt
    return cand


def _discover_files(
    root: pathlib.Path,
    *,
    predicate: Any,
) -> list[pathlib.Path]:
    """Discovers files under root while skipping SKIP_DIRS and escaping symlinks."""
    root_res = root.resolve()
    if root_res.is_file():
        return [root_res] if predicate(root_res) else []

    found: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for dirpath, dirnames, filenames in os.walk(root_res, followlinks=False):
        base = pathlib.Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if dname in SKIP_DIRS:
                continue
            cand_dir = base / dname
            if cand_dir.is_symlink():
                try:
                    resolved_dir = cand_dir.resolve(strict=True)
                except OSError:
                    continue
                if not resolved_dir.is_relative_to(root_res):
                    continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            cand = base / fname
            if not predicate(cand):
                continue
            try:
                resolved = cand.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_file():
                continue
            if not resolved.is_relative_to(root_res):
                continue
            if resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
    return found


def _load_db_policy(path: pathlib.Path, display_path: str) -> DbPolicy:
    """Loads and strictly validates db_policy.json, raising exit 2 on schema error."""
    raw = _read_text_utf8(path, f"policy file {display_path}")
    try:
        data = json.loads(raw, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "INVALID_JSON",
            f"Invalid JSON in policy {display_path}: {err}",
            f"Fix JSON syntax or non-finite numbers in {display_path} and retry.",
        ) from err

    if not isinstance(data, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Policy {display_path} root must be a JSON object.",
            "Define db_policy.json as a JSON object.",
        )

    req_concurrent = data.get("require_concurrent_index", True)
    if not isinstance(req_concurrent, bool):
        raise FatalCliError(
            "INVALID_MANIFEST",
            (
                f"Policy {display_path} field `require_concurrent_index` must "
                f"be a boolean (got {req_concurrent!r})."
            ),
            "Set `require_concurrent_index` to true or false in db_policy.json.",
        )

    req_down = data.get("require_down_migration", True)
    if not isinstance(req_down, bool):
        raise FatalCliError(
            "INVALID_MANIFEST",
            (
                f"Policy {display_path} field `require_down_migration` must "
                f"be a boolean (got {req_down!r})."
            ),
            "Set `require_down_migration` to true or false in db_policy.json.",
        )

    latest_ver: int | None = None
    if "latest_applied_version" in data and data["latest_applied_version"] is not None:
        raw_latest = data["latest_applied_version"]
        if not _is_strict_int(raw_latest) or raw_latest < 0:
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Policy {display_path} field `latest_applied_version` must "
                    f"be a non-negative integer (got {raw_latest!r})."
                ),
                "Set `latest_applied_version` to an integer >= 0 in db_policy.json.",
            )
        latest_ver = int(raw_latest)

    applied_vers: tuple[int, ...] | None = None
    if "applied_versions" in data and data["applied_versions"] is not None:
        raw_applied = data["applied_versions"]
        if not isinstance(raw_applied, list):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Policy {display_path} field `applied_versions` must be a JSON array.",
                "Set `applied_versions` to an array of positive integers.",
            )
        parsed_vers: list[int] = []
        for idx, item in enumerate(raw_applied):
            if not _is_strict_int(item) or item < 0:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Policy {display_path} `applied_versions[{idx}]` must "
                        f"be a non-negative integer (got {item!r})."
                    ),
                    "Store only integer migration numbers inside `applied_versions`.",
                )
            parsed_vers.append(int(item))
        applied_vers = tuple(parsed_vers)

    def _parse_str_list(field: str) -> frozenset[str]:
        raw_list = data.get(field, [])
        if raw_list is None:
            return frozenset()
        if not isinstance(raw_list, list) or not all(
            isinstance(x, str) for x in raw_list
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Policy {display_path} field `{field}` must be an array of strings.",
                f"Set `{field}` to a JSON array of column or collection names.",
            )
        return frozenset(x.strip().lower() for x in raw_list if x.strip())

    return DbPolicy(
        path=path.resolve(),
        display_path=display_path,
        require_concurrent_index=req_concurrent,
        require_down_migration=req_down,
        latest_applied_version=latest_ver,
        applied_versions=applied_vers,
        schemaless_columns=_parse_str_list("schemaless_columns"),
        schemaless_collections=_parse_str_list("schemaless_collections"),
    )


# ---------------------------------------------------------------------------
# Newline-preserving SQL lexing, masking, down-section splitting & statements
# ---------------------------------------------------------------------------


def _scan_sql_tokens(
    raw_sql: str,
) -> tuple[str, list[tuple[int, str]]]:
    """Masks SQL comments and string literals with spaces, preserving newlines.

    Returns:
        (masked_sql, line_comments) where line_comments is a list of
        (1-based line_number, raw_comment_text) for `-- ...` comments outside
        strings and block comments.
    """
    out: list[str] = []
    comments: list[tuple[int, str]] = []
    n = len(raw_sql)
    i = 0
    line_no = 1

    while i < n:
        ch = raw_sql[i]

        # Line comment: -- ... \n
        if ch == "-" and i + 1 < n and raw_sql[i + 1] == "-":
            start = i
            while i < n and raw_sql[i] != "\n":
                out.append(" ")
                i += 1
            comments.append((line_no, raw_sql[start:i]))
            continue

        # Block comment: /* ... */ (supports nesting)
        if ch == "/" and i + 1 < n and raw_sql[i + 1] == "*":
            depth = 1
            out.append(" ")
            out.append(" ")
            i += 2
            while i < n and depth > 0:
                if raw_sql[i] == "/" and i + 1 < n and raw_sql[i + 1] == "*":
                    depth += 1
                    out.append(" ")
                    out.append(" ")
                    i += 2
                elif raw_sql[i] == "*" and i + 1 < n and raw_sql[i + 1] == "/":
                    depth -= 1
                    out.append(" ")
                    out.append(" ")
                    i += 2
                else:
                    if raw_sql[i] == "\n":
                        out.append("\n")
                        line_no += 1
                    else:
                        out.append(" ")
                    i += 1
            continue

        # Single-quoted string literal: '...' (with '' escape; E'...' supports \')
        if ch == "'":
            prev_ch = raw_sql[i - 1] if i > 0 else ""
            prev_prev = raw_sql[i - 2] if i > 1 else ""
            is_escape_str = prev_ch in ("e", "E") and (
                not prev_prev or not (prev_prev.isalnum() or prev_prev == "_")
            )
            out.append(" ")
            i += 1
            while i < n:
                c = raw_sql[i]
                if is_escape_str and c == "\\" and i + 1 < n:
                    out.append(" ")
                    if raw_sql[i + 1] == "\n":
                        out.append("\n")
                        line_no += 1
                    else:
                        out.append(" ")
                    i += 2
                    continue
                if c == "'":
                    out.append(" ")
                    i += 1
                    if i < n and raw_sql[i] == "'":
                        out.append(" ")
                        i += 1
                        continue
                    break
                if c == "\n":
                    out.append("\n")
                    line_no += 1
                else:
                    out.append(" ")
                i += 1
            continue

        # PostgreSQL dollar-quoted string literal: $tag$...$tag$
        if ch == "$" and (
            i == 0 or not (raw_sql[i - 1].isalnum() or raw_sql[i - 1] == "_")
        ):
            tag_end = raw_sql.find("$", i + 1)
            if tag_end != -1:
                tag = raw_sql[i + 1 : tag_end]
                if tag == "" or (
                    (tag[0].isalpha() or tag[0] == "_")
                    and all(c.isalnum() or c == "_" for c in tag)
                ):
                    delim = raw_sql[i : tag_end + 1]
                    close_pos = raw_sql.find(delim, tag_end + 1)
                    end_pos = (
                        close_pos + len(delim) if close_pos != -1 else n
                    )
                    for k in range(i, end_pos):
                        if raw_sql[k] == "\n":
                            out.append("\n")
                            line_no += 1
                        else:
                            out.append(" ")
                    i = end_pos
                    continue

        # Double-quoted or backtick identifiers: preserve content, ignore -- / ' inside
        if ch in ('"', "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = raw_sql[i]
                out.append(c)
                if c == "\n":
                    line_no += 1
                i += 1
                if c == quote:
                    if i < n and raw_sql[i] == quote:
                        out.append(raw_sql[i])
                        i += 1
                        continue
                    break
            continue

        if ch == "\n":
            line_no += 1
        out.append(ch)
        i += 1

    return "".join(out), comments


def _mask_sql_comments_only(raw_sql: str) -> str:
    """Masks only SQL comments (preserving SQL tokens and newlines)."""
    out: list[str] = []
    n = len(raw_sql)
    i = 0
    while i < n:
        ch = raw_sql[i]
        if ch == "-" and i + 1 < n and raw_sql[i + 1] == "-":
            while i < n and raw_sql[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if ch == "/" and i + 1 < n and raw_sql[i + 1] == "*":
            depth = 1
            out.append(" ")
            out.append(" ")
            i += 2
            while i < n and depth > 0:
                if raw_sql[i] == "/" and i + 1 < n and raw_sql[i + 1] == "*":
                    depth += 1
                    out.append(" ")
                    out.append(" ")
                    i += 2
                elif raw_sql[i] == "*" and i + 1 < n and raw_sql[i + 1] == "/":
                    depth -= 1
                    out.append(" ")
                    out.append(" ")
                    i += 2
                else:
                    out.append("\n" if raw_sql[i] == "\n" else " ")
                    i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _split_up_and_down_sql(
    raw_sql: str,
) -> tuple[str, list[tuple[int, str]], bool]:
    """Splits forward SQL from any inline down/rollback section.

    Returns:
        (masked_up_sql, up_comments, has_inline_rollback)
    """
    masked_full, all_comments = _scan_sql_tokens(raw_sql)
    raw_lines = raw_sql.splitlines()

    down_marker_line: int | None = None
    has_inline_rollback_cmd = False

    for lineno, comment_text in all_comments:
        full_line = raw_lines[lineno - 1] if 1 <= lineno <= len(raw_lines) else comment_text
        if _DOWN_SECTION_RE.match(full_line):
            down_marker_line = lineno
            break
        inline_match = _INLINE_ROLLBACK_RE.match(full_line)
        if inline_match:
            rollback_body = inline_match.group(1)
            # Strip nested trailing -- comment if any.
            rollback_body = rollback_body.split("--", 1)[0].strip()
            words = [w.lower() for w in _SQL_WORD_RE.findall(rollback_body)]
            if words and not all(w in ROLLBACK_PLACEHOLDER_TOKENS for w in words):
                has_inline_rollback_cmd = True

    if down_marker_line is None:
        return masked_full, all_comments, has_inline_rollback_cmd

    # Compute forward SQL (lines strictly before down_marker_line) and down SQL.
    masked_lines = masked_full.splitlines(keepends=True)
    up_masked = "".join(masked_lines[: down_marker_line - 1])
    up_comments = [(ln, txt) for ln, txt in all_comments if ln < down_marker_line]

    down_raw = "\n".join(raw_lines[down_marker_line:])
    down_no_comments = _mask_sql_comments_only(down_raw)
    has_down_section_sql = bool(_SQL_WORD_RE.search(down_no_comments))
    return up_masked, up_comments, (has_inline_rollback_cmd or has_down_section_sql)


def _extract_sql_statements(
    masked_up_sql: str,
    up_comments: Sequence[tuple[int, str]],
) -> list[SqlStatement]:
    """Splits masked forward SQL into statements with exact [start, end] line spans."""
    raw_chunks: list[tuple[str, int, int]] = []
    start = 0
    for idx, ch in enumerate(masked_up_sql):
        if ch == ";":
            chunk = masked_up_sql[start:idx]
            if chunk.strip():
                raw_chunks.append((chunk, start, idx))
            start = idx + 1
    if start < len(masked_up_sql):
        tail = masked_up_sql[start:]
        if tail.strip():
            raw_chunks.append((tail, start, len(masked_up_sql)))

    if not raw_chunks:
        return []

    first_non_ws = raw_chunks[0][1] + (
        len(raw_chunks[0][0]) - len(raw_chunks[0][0].lstrip())
    )
    first_stmt_line = 1 + masked_up_sql.count("\n", 0, first_non_ws)
    header_comments = tuple(
        txt for ln, txt in up_comments if ln < first_stmt_line
    )

    statements: list[SqlStatement] = []
    prev_end_line = 0
    pending_tx_comments: list[str] = []

    for chunk, chunk_start, _chunk_end in raw_chunks:
        ltrim = len(chunk) - len(chunk.lstrip())
        rtrim = len(chunk.rstrip())
        s_pos = chunk_start + ltrim
        e_pos = chunk_start + max(ltrim, rtrim - 1)
        stmt_start = 1 + masked_up_sql.count("\n", 0, s_pos)
        stmt_end = 1 + masked_up_sql.count("\n", 0, e_pos)
        stmt_text = chunk.strip()

        local_comments = [
            txt
            for ln, txt in up_comments
            if prev_end_line < ln <= stmt_end
        ]
        prev_end_line = stmt_end

        if _TX_WRAPPER_RE.match(stmt_text):
            pending_tx_comments.extend(local_comments)
            continue

        attached = tuple(pending_tx_comments + local_comments)
        pending_tx_comments = []
        statements.append(
            SqlStatement(
                masked_sql=stmt_text,
                stmt_start=stmt_start,
                stmt_end=stmt_end,
                attached_comments=attached,
                header_comments=header_comments,
            )
        )
    return statements


def _split_top_level_commas(text: str) -> list[str]:
    """Splits SQL text on commas outside parentheses and quoted identifiers."""
    parts: list[str] = []
    depth = 0
    in_quote: str | None = None
    start = 0
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if in_quote is not None:
            if ch == in_quote:
                if i + 1 < n and text[i + 1] == in_quote:
                    i += 2
                    continue
                in_quote = None
            i += 1
            continue
        if ch in ('"', "`"):
            in_quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
        i += 1
    parts.append(text[start:])
    return parts


def _extract_balanced_parens(text: str, open_idx: int) -> str | None:
    """Returns inner content of balanced (...) starting at open_idx."""
    depth = 0
    in_quote: str | None = None
    n = len(text)
    i = open_idx
    while i < n:
        ch = text[i]
        if in_quote is not None:
            if ch == in_quote:
                if i + 1 < n and text[i + 1] == in_quote:
                    i += 2
                    continue
                in_quote = None
            i += 1
            continue
        if ch in ('"', "`"):
            in_quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
        i += 1
    return None


def _normalize_sql_ident(raw: str) -> str:
    """Normalizes a possibly schema-qualified or quoted SQL identifier."""
    parts = [p.strip().strip('"').strip("`").lower() for p in raw.split(".")]
    return ".".join(p for p in parts if p)


def _has_expand_contract_or_destructive_exemption(stmt: SqlStatement) -> bool:
    """Checks for -- expand-contract: contract or -- allow-destructive: <reason>."""
    for comment in stmt.header_comments:
        if _EXPAND_CONTRACT_RE.search(comment):
            return True
    for comment in stmt.attached_comments:
        if _EXPAND_CONTRACT_RE.search(comment):
            return True
        m = _ALLOW_DESTRUCTIVE_RE.search(comment)
        if m and len(m.group(1).strip()) >= 5:
            return True
    return False


def _has_locking_index_exemption(stmt: SqlStatement) -> bool:
    """Checks for -- allow-locking-index: <reason >= 5 chars>."""
    for comment in stmt.attached_comments:
        m = _ALLOW_LOCKING_INDEX_RE.search(comment)
        if m and len(m.group(1).strip()) >= 5:
            return True
    return False


def _has_schema_adapter_annotation(stmt: SqlStatement) -> bool:
    """Checks for -- schema-adapter: <adapter> on statement or file header."""
    for comment in (*stmt.header_comments, *stmt.attached_comments):
        if _SCHEMA_ADAPTER_RE.search(comment):
            return True
    return False


# ---------------------------------------------------------------------------
# Rules DBM01, DBM02, DBM03, DBM05, DBM06 (SQL migrations)
# ---------------------------------------------------------------------------


def _audit_dbm01_sequence(
    forward_sql_files: Sequence[pathlib.Path],
    target: pathlib.Path,
    migrations_dir: pathlib.Path | None,
    policy: DbPolicy,
    diff_map: dict[pathlib.Path, set[int] | None] | None,
) -> list[Finding]:
    """Audits migration filename versioning, uniqueness, and monotonicity (DBM01)."""
    findings: list[Finding] = []
    versioned: list[tuple[int, pathlib.Path, str]] = []
    by_version: dict[int, list[tuple[pathlib.Path, str]]] = {}

    for fp in forward_sql_files:
        rel = _display_path_for(fp, target, migrations_dir)
        m = _MIGRATION_FILE_RE.match(fp.name)
        if not m:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DBM01",
                    wall="W2-Parity",
                    path=rel,
                    message=(
                        f"Forward migration filename `{fp.name}` is unversioned "
                        "or does not follow `<version>_<description>.sql`."
                    ),
                    instruction=(
                        "Rename the migration with a monotonic positive integer "
                        "prefix (e.g., `0001_create_orders.sql` or `V001_create_orders.sql`)."
                    ),
                )
            )
            continue

        ver = int(m.group(1))
        if ver < 1:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DBM01",
                    wall="W2-Parity",
                    path=rel,
                    message=(
                        f"Forward migration `{fp.name}` has non-positive "
                        f"version `{ver}` (must be >= 1)."
                    ),
                    instruction=(
                        "Assign a strictly positive monotonic migration version "
                        "(e.g., `0001_...sql`)."
                    ),
                )
            )
            continue

        versioned.append((ver, fp, rel))
        by_version.setdefault(ver, []).append((fp, rel))

    # Detect duplicate numeric versions (e.g., 0002_a.sql vs 2_b.sql).
    for ver, entries in sorted(by_version.items()):
        if len(entries) > 1:
            names = ", ".join(fp.name for fp, _ in entries)
            for _fp, rel in entries[1:]:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DBM01",
                        wall="W2-Parity",
                        path=rel,
                        message=(
                            f"Duplicate numeric migration version {ver} "
                            f"across files: {names}."
                        ),
                        instruction=(
                            "Renumber the newer migration to a unique version "
                            "strictly greater than all existing migrations."
                        ),
                    )
                )

    # Monotonicity checks against db_policy.json.
    if policy.applied_versions is not None:
        applied_set = set(policy.applied_versions)
        threshold = max(applied_set) if applied_set else 0
        if policy.latest_applied_version is not None:
            threshold = max(threshold, policy.latest_applied_version)
        for ver, _fp, rel in versioned:
            if ver not in applied_set and ver <= threshold:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DBM01",
                        wall="W2-Parity",
                        path=rel,
                        message=(
                            f"Unapplied migration version {ver} is not strictly "
                            f"greater than applied high-water version {threshold}."
                        ),
                        instruction=(
                            f"Renumber this migration to a version > {threshold} "
                            "so migrations stay strictly monotonic."
                        ),
                    )
                )
    elif policy.latest_applied_version is not None:
        latest = policy.latest_applied_version
        if diff_map is not None:
            for ver, fp, rel in versioned:
                if fp in diff_map and ver <= latest:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="DBM01",
                            wall="W2-Parity",
                            path=rel,
                            message=(
                                f"Added/modified migration version {ver} must be "
                                f"strictly greater than latest_applied_version ({latest})."
                            ),
                            instruction=(
                                f"Never mutate applied migrations; create a new "
                                f"forward migration numbered > {latest}."
                            ),
                        )
                    )
        else:
            if versioned:
                max_ver = max(ver for ver, _, _ in versioned)
                if max_ver < latest:
                    target_disp = (
                        policy.display_path
                        if policy.display_path is not None
                        else (migrations_dir.name if migrations_dir else target.name)
                    )
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="DBM01",
                            wall="W2-Parity",
                            path=target_disp,
                            message=(
                                f"Highest migration version ({max_ver}) is behind "
                                f"policy latest_applied_version ({latest})."
                            ),
                            instruction=(
                                "Restore missing applied migrations or align "
                                "`latest_applied_version` in db_policy.json."
                            ),
                        )
                    )
            elif latest > 0:
                target_disp = (
                    policy.display_path
                    if policy.display_path is not None
                    else (migrations_dir.name if migrations_dir else target.name)
                )
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DBM01",
                        wall="W2-Parity",
                        path=target_disp,
                        message=(
                            f"No valid versioned migrations found while policy "
                            f"declares latest_applied_version={latest}."
                        ),
                        instruction=(
                            "Restore applied migrations in --migrations-dir or "
                            "update `latest_applied_version` in db_policy.json."
                        ),
                    )
                )

    return findings


def _find_paired_down_file(
    fp: pathlib.Path,
    allowed_roots: Sequence[pathlib.Path],
) -> pathlib.Path | None:
    """Finds a non-empty paired down migration file with at least one SQL token."""
    stem_full = fp.name[:-4] if fp.name.lower().endswith(".sql") else fp.stem
    lower_stem = stem_full.lower()
    if lower_stem.endswith(".up") or lower_stem.endswith("_up"):
        base = stem_full[:-3]
    else:
        base = stem_full

    parent = fp.parent
    candidates: list[pathlib.Path] = [
        parent / f"{base}.down.sql",
        parent / f"{base}_down.sql",
        parent / "down" / fp.name,
        parent / "down" / f"{base}.sql",
        parent / "down" / f"{base}.down.sql",
        parent / "down" / f"{base}_down.sql",
        parent / "rollback" / fp.name,
        parent / "rollback" / f"{base}.sql",
    ]
    seen: set[pathlib.Path] = set()
    for cand in candidates:
        if not cand.exists() and not cand.is_symlink():
            continue
        try:
            res = cand.resolve(strict=True)
        except OSError:
            continue
        if res in seen or not res.is_file():
            continue
        seen.add(res)
        if not any(
            res.is_relative_to(r if r.is_dir() else r.parent)
            for r in allowed_roots
        ):
            continue
        raw_down = _read_text_utf8(res, f"rollback migration {res.name}")
        no_comments = _mask_sql_comments_only(raw_down)
        if _SQL_WORD_RE.search(no_comments):
            return res
    return None


def _audit_sql_migration_file(
    fp: pathlib.Path,
    rel_path: str,
    policy: DbPolicy,
    allowed_roots: Sequence[pathlib.Path],
) -> list[Finding]:
    """Audits one forward SQL migration for DBM02, DBM03, DBM05, and DBM06."""
    raw_sql = _read_text_utf8(fp, f"SQL migration {rel_path}")
    masked_up, up_comments, has_inline_rollback = _split_up_and_down_sql(raw_sql)
    statements = _extract_sql_statements(masked_up, up_comments)

    findings: list[Finding] = []

    # Pre-scan tables that define or add a `schema_version` column in this migration.
    tables_with_schema_version: set[str] = set()
    for stmt in statements:
        ct_match = _CREATE_TABLE_NAME_RE.match(stmt.masked_sql)
        if ct_match:
            tbl = _normalize_sql_ident(ct_match.group(1))
            open_idx = stmt.masked_sql.find("(", ct_match.end() - 1)
            body = (
                _extract_balanced_parens(stmt.masked_sql, open_idx)
                if open_idx != -1
                else None
            )
            if body is not None:
                for col_item in _split_top_level_commas(body):
                    if _TABLE_CONSTRAINT_START_RE.match(col_item):
                        continue
                    cm = _COL_DEF_HEAD_RE.match(col_item)
                    if cm and _normalize_sql_ident(cm.group(1)) == "schema_version":
                        tables_with_schema_version.add(tbl)
            continue

        at_match = _ALTER_TABLE_HEAD_RE.match(stmt.masked_sql)
        if at_match:
            tbl = _normalize_sql_ident(at_match.group(1))
            for clause in _split_top_level_commas(at_match.group(2)):
                add_m = _ADD_COL_CLAUSE_RE.match(clause)
                if add_m and _normalize_sql_ident(add_m.group(1)) == "schema_version":
                    tables_with_schema_version.add(tbl)

    # DBM02, DBM05, DBM06 per statement.
    for stmt in statements:
        sql = stmt.masked_sql
        loc = f"{rel_path}:{stmt.stmt_start}"

        # --- DBM02: Destructive / zero-downtime-breaking DDL ---
        destructive_reasons: list[str] = []
        if _DROP_TABLE_RE.search(sql):
            destructive_reasons.append("DROP TABLE")
        if _DROP_COLUMN_RE.search(sql):
            destructive_reasons.append("DROP COLUMN")
        if _RENAME_COLUMN_RE.search(sql):
            destructive_reasons.append("RENAME COLUMN")
        if _RENAME_TO_RE.search(sql):
            destructive_reasons.append("RENAME TO")
        if _TRUNCATE_TABLE_RE.search(sql):
            destructive_reasons.append("TRUNCATE TABLE")

        at_match = _ALTER_TABLE_HEAD_RE.match(sql)
        if at_match:
            has_alter_type = False
            has_modify_col = False
            for clause in _split_top_level_commas(at_match.group(2)):
                if not has_alter_type and _ALTER_COL_TYPE_CLAUSE_RE.match(clause):
                    has_alter_type = True
                    destructive_reasons.append("ALTER COLUMN ... TYPE")
                if not has_modify_col and _MODIFY_COL_CLAUSE_RE.match(clause):
                    has_modify_col = True
                    destructive_reasons.append("MODIFY COLUMN")
                add_m = _ADD_COL_CLAUSE_RE.match(clause)
                if add_m:
                    col_name = add_m.group(1).strip().strip('"').strip("`")
                    col_spec = add_m.group(2)
                    has_not_null = bool(re.search(r"(?i)\bNOT\s+NULL\b", col_spec))
                    has_default = bool(re.search(r"(?i)\bDEFAULT\b", col_spec))
                    if has_not_null and not has_default:
                        destructive_reasons.append(
                            f"ADD COLUMN {col_name} NOT NULL without DEFAULT"
                        )

        if destructive_reasons and not _has_expand_contract_or_destructive_exemption(stmt):
            joined = ", ".join(destructive_reasons)
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DBM02",
                    wall="W1-Contract",
                    path=loc,
                    message=(
                        f"Destructive or zero-downtime-breaking DDL ({joined}) "
                        "lacks an Expand-Contract governance annotation."
                    ),
                    instruction=(
                        "Use Expand-Contract (add nullable/defaulted column, "
                        "backfill, migrate callers) or annotate an approved "
                        "contract step with `-- expand-contract: contract` or "
                        "`-- allow-destructive: <reason>`."
                    ),
                    span_start=stmt.stmt_start,
                    span_end=stmt.stmt_end,
                )
            )

        # --- DBM05: Non-idempotent CREATE TABLE/INDEX or locking CREATE INDEX ---
        if _CREATE_TABLE_RE.match(sql) and not _CREATE_TABLE_INE_RE.match(sql):
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DBM05",
                    wall="W3-MonolithLifecycle",
                    path=loc,
                    message="Non-idempotent CREATE TABLE statement is missing `IF NOT EXISTS`.",
                    instruction=(
                        "Add `IF NOT EXISTS` to `CREATE TABLE` so replayed "
                        "migrations remain safe and idempotent."
                    ),
                    span_start=stmt.stmt_start,
                    span_end=stmt.stmt_end,
                )
            )
        elif _CREATE_INDEX_RE.match(sql):
            on_match = re.search(r"(?i)\bON\b", sql)
            header = sql[: on_match.start()] if on_match else sql
            has_ine = bool(re.search(r"(?i)\bIF\s+NOT\s+EXISTS\b", header))
            has_conc = bool(re.search(r"(?i)\bCONCURRENTLY\b", header))
            missing_parts: list[str] = []
            if not has_ine:
                missing_parts.append("`IF NOT EXISTS`")
            if (
                policy.require_concurrent_index
                and not has_conc
                and not _has_locking_index_exemption(stmt)
            ):
                missing_parts.append("`CONCURRENTLY`")
            if missing_parts:
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="DBM05",
                        wall="W3-MonolithLifecycle",
                        path=loc,
                        message=(
                            "CREATE INDEX statement is missing "
                            + " and ".join(missing_parts)
                            + "."
                        ),
                        instruction=(
                            "Use `CREATE [UNIQUE] INDEX CONCURRENTLY IF NOT EXISTS` "
                            "or annotate intentional offline locks with "
                            "`-- allow-locking-index: <reason>`."
                        ),
                        span_start=stmt.stmt_start,
                        span_end=stmt.stmt_end,
                    )
                )

        # --- DBM06 (SQL): Schemaless JSON/JSONB/VARIANT/DOCUMENT columns ---
        if not _has_schema_adapter_annotation(stmt):
            ct_match = _CREATE_TABLE_NAME_RE.match(sql)
            if ct_match:
                tbl = _normalize_sql_ident(ct_match.group(1))
                open_idx = sql.find("(", ct_match.end() - 1)
                body = (
                    _extract_balanced_parens(sql, open_idx)
                    if open_idx != -1
                    else None
                )
                if body is not None and tbl not in tables_with_schema_version:
                    bad_cols: list[str] = []
                    for col_item in _split_top_level_commas(body):
                        if _TABLE_CONSTRAINT_START_RE.match(col_item):
                            continue
                        cm = _COL_DEF_HEAD_RE.match(col_item)
                        if cm and _SCHEMALESS_SQL_TYPE_RE.match(cm.group(2)):
                            bad_cols.append(cm.group(1).strip().strip('"').strip("`"))
                    if bad_cols:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="DBM06",
                                wall="W1-Contract",
                                path=loc,
                                message=(
                                    f"Table `{tbl}` defines schemaless column(s) "
                                    f"({', '.join(bad_cols)}) without a companion "
                                    "`schema_version` column or `-- schema-adapter:`."
                                ),
                                instruction=(
                                    "Add a companion `schema_version` column to the "
                                    "table/migration or annotate with "
                                    "`-- schema-adapter: <adapter_name>`."
                                ),
                                span_start=stmt.stmt_start,
                                span_end=stmt.stmt_end,
                            )
                        )
            elif at_match:
                tbl = _normalize_sql_ident(at_match.group(1))
                if tbl not in tables_with_schema_version:
                    bad_cols = []
                    for clause in _split_top_level_commas(at_match.group(2)):
                        add_m = _ADD_COL_CLAUSE_RE.match(clause)
                        if add_m and _SCHEMALESS_SQL_TYPE_RE.match(add_m.group(2)):
                            bad_cols.append(add_m.group(1).strip().strip('"').strip("`"))
                    if bad_cols:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="DBM06",
                                wall="W1-Contract",
                                path=loc,
                                message=(
                                    f"ALTER TABLE `{tbl}` adds schemaless column(s) "
                                    f"({', '.join(bad_cols)}) without a companion "
                                    "`schema_version` column or `-- schema-adapter:`."
                                ),
                                instruction=(
                                    "Add a companion `schema_version` column in the "
                                    "same table/migration or annotate with "
                                    "`-- schema-adapter: <adapter_name>`."
                                ),
                                span_start=stmt.stmt_start,
                                span_end=stmt.stmt_end,
                            )
                        )

    # --- DBM03: Paired down migration or non-empty inline rollback ---
    if policy.require_down_migration and not has_inline_rollback:
        paired = _find_paired_down_file(fp, allowed_roots)
        if paired is None:
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DBM03",
                    wall="W2-Parity",
                    path=rel_path,
                    message=(
                        f"Forward migration `{fp.name}` has neither a non-empty "
                        "paired down file nor an inline rollback SQL section."
                    ),
                    instruction=(
                        "Add a non-empty paired `<base>.down.sql` / `<base>_down.sql` "
                        "/ `down/<filename>` script or an inline `-- rollback: <sql>` "
                        "/ `-- down` section with executable rollback SQL."
                    ),
                    span_start=None,
                    span_end=None,
                )
            )

    return findings


# ---------------------------------------------------------------------------
# Rules DBM04 & DBM06 (Python AST)
# ---------------------------------------------------------------------------


def _parse_python_file(fp: pathlib.Path, rel_path: str) -> ast.Module:
    """Reads and parses a Python file as UTF-8, failing closed with exit 2."""
    source = _read_text_utf8(fp, f"Python file {rel_path}")
    try:
        return ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "SYNTAX_ERROR",
            f"Could not parse Python syntax in {rel_path}: {err}",
            f"Fix syntax errors or null bytes in {rel_path} before re-running.",
        ) from err


def _dotted_parts(node: ast.AST) -> list[str]:
    """Extracts identifier segments from Name/Attribute/Subscript chains."""
    parts: list[str] = []
    cur: ast.AST | None = node
    while cur is not None:
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
            break
        if isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
            continue
        if isinstance(cur, ast.Subscript):
            if isinstance(cur.slice, ast.Constant) and isinstance(
                cur.slice.value, str
            ):
                parts.append(cur.slice.value)
            cur = cur.value
            continue
        break
    parts.reverse()
    return parts


def _split_identifier_tokens(name: str) -> set[str]:
    """Splits snake_case / CamelCase identifiers into lowercase tokens."""
    tokens: set[str] = set()
    for part in _IDENT_SPLIT_RE.split(name):
        if not part:
            continue
        tokens.add(part.lower())
        for tok in _CAMEL_SPLIT_RE.findall(part):
            tokens.add(tok.lower())
    return tokens


JSON_MODULE_NAMES: frozenset[str] = frozenset({
    "json",
    "ujson",
    "orjson",
    "simplejson",
})

SQL_MODULE_PREFIXES: tuple[str, ...] = (
    "sqlalchemy",
    "sqlite3",
    "psycopg",
    "psycopg2",
    "pymysql",
    "mysql",
    "asyncpg",
    "aiosqlite",
    "sqlmodel",
    "django.db",
)

EXPLICIT_SCHEMA_HELPER_PREFIXES: tuple[str, ...] = (
    "migrate_document",
    "deserialize_document",
)


@dataclasses.dataclass(frozen=True)
class _ImportAliases:
    """Tracks imported JSON and SQL aliases within a Python lexical scope."""

    json_modules: frozenset[str] = frozenset({"json"})
    json_dumps_names: frozenset[str] = frozenset()
    json_loads_names: frozenset[str] = frozenset()
    sql_modules: frozenset[str] = frozenset()
    explicit_sql_builder_names: frozenset[str] = frozenset()


def _is_sql_module_name(mod_name: str) -> bool:
    """Returns True if an imported module path belongs to a known SQL library."""
    low = mod_name.strip().lower()
    return any(
        low == pref or low.startswith(f"{pref}.")
        for pref in SQL_MODULE_PREFIXES
    )


def _collect_import_aliases(
    stmts: Sequence[ast.stmt],
    base: _ImportAliases | None = None,
) -> _ImportAliases:
    """Collects JSON and SQL import aliases from direct statements in a scope."""
    json_mods = set(base.json_modules if base else {"json"})
    dumps_names = set(base.json_dumps_names if base else set())
    loads_names = set(base.json_loads_names if base else set())
    sql_mods = set(base.sql_modules if base else set())
    sql_builders = set(base.explicit_sql_builder_names if base else set())

    for node in _iter_scope_nodes(stmts):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".", 1)[0]
                root_mod = alias.name.split(".", 1)[0].lower()
                if root_mod in JSON_MODULE_NAMES:
                    json_mods.add(local)
                if _is_sql_module_name(alias.name):
                    sql_mods.add(local)
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").strip()
            root_mod = mod.split(".", 1)[0].lower() if mod else ""
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                if root_mod in JSON_MODULE_NAMES:
                    if alias.name == "dumps":
                        dumps_names.add(local)
                    elif alias.name == "loads":
                        loads_names.add(local)
                if _is_sql_module_name(mod):
                    if alias.name in SQL_EXEC_DIRECT_CALLS:
                        sql_builders.add(local)
                    elif alias.name.lower() in ("sql", "sa"):
                        sql_mods.add(local)

    return _ImportAliases(
        json_modules=frozenset(json_mods),
        json_dumps_names=frozenset(dumps_names),
        json_loads_names=frozenset(loads_names),
        sql_modules=frozenset(sql_mods),
        explicit_sql_builder_names=frozenset(sql_builders),
    )


def _is_db_like_receiver(
    recv: ast.AST,
    aliases: _ImportAliases | None = None,
) -> bool:
    """Returns True if an execute() receiver looks like a DB/SQL object."""
    sql_mods = aliases.sql_modules if aliases else frozenset()
    for seg in _dotted_parts(recv):
        if seg in sql_mods:
            return True
        if seg.lower() in DB_RECEIVER_TOKENS:
            return True
        if _split_identifier_tokens(seg) & DB_RECEIVER_TOKENS:
            return True
    return False


def _is_explicit_schema_adapter_call(call: ast.Call) -> bool:
    """Returns True if call explicitly references a schema/adapter/migration helper."""
    parts = _dotted_parts(call.func)
    if not parts:
        return False
    callee_lower = parts[-1].lower()
    if any(
        callee_lower.startswith(pref)
        for pref in EXPLICIT_SCHEMA_HELPER_PREFIXES
    ):
        return True
    for seg in parts:
        seg_lower = seg.lower()
        if "schema" in seg_lower or "adapter" in seg_lower:
            return True
    return False


def _is_schema_helper_call(call: ast.Call) -> bool:
    """Returns True if a call invokes a schema validation/adapter helper."""
    if _is_explicit_schema_adapter_call(call):
        return True
    parts = _dotted_parts(call.func)
    if not parts:
        return False
    callee_lower = parts[-1].lower()
    return any(callee_lower.startswith(pref) for pref in SCHEMA_HELPER_PREFIXES)


def _is_schemaless_column_name(
    name: str,
    schemaless_columns: frozenset[str],
) -> bool:
    """Returns True if an identifier denotes a schemaless JSON/document target."""
    low = name.strip().lower()
    if not low:
        return False
    if low in schemaless_columns:
        return True
    return low.endswith("_json") or low == "document" or low.endswith("_document")


def _is_schemaless_collection_receiver(
    recv: ast.AST,
    schemaless_collections: frozenset[str],
) -> bool:
    """Returns True if a receiver matches a configured or named doc collection."""
    for seg in _dotted_parts(recv):
        low = seg.lower()
        if low in schemaless_collections:
            return True
        if "collection" in low or low == "docs" or low.endswith("_docs") or low.startswith("docs_"):
            return True
    return False


def _analyze_sql_expr(
    expr: ast.AST,
    local_vars: dict[str, tuple[bool, bool, str]],
    class_vars: dict[str, tuple[bool, bool, str]] | None = None,
) -> tuple[bool, bool, str]:
    """Iteratively classifies a SQL expression as (is_dynamic, is_static_str, frags)."""
    # Iterative worklist flattening nested +, %, and .format() chains with O(1) stack depth.
    any_dynamic = False
    all_static = True
    frags: list[str] = []
    stack: list[ast.AST] = [expr]

    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            stack.append(cur.right)
            stack.append(cur.left)
            continue
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Mod):
            any_dynamic = True
            all_static = False
            stack.append(cur.left)
            continue
        if (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Attribute)
            and cur.func.attr == "format"
        ):
            any_dynamic = True
            all_static = False
            stack.append(cur.func.value)
            continue
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            frags.append(cur.value)
            continue
        if isinstance(cur, ast.Name):
            if cur.id in local_vars:
                vdyn, vstat, vfrag = local_vars[cur.id]
                if vdyn:
                    any_dynamic = True
                if not vstat:
                    all_static = False
                if vfrag:
                    frags.append(vfrag)
            else:
                all_static = False
            continue
        if (
            isinstance(cur, ast.Attribute)
            and class_vars
            and isinstance(cur.value, ast.Name)
            and cur.value.id in ("self", "cls")
            and cur.attr in class_vars
        ):
            vdyn, vstat, vfrag = class_vars[cur.attr]
            if vdyn:
                any_dynamic = True
            if not vstat:
                all_static = False
            if vfrag:
                frags.append(vfrag)
            continue
        if isinstance(cur, ast.JoinedStr):
            has_fmt = any(isinstance(v, ast.FormattedValue) for v in cur.values)
            if has_fmt:
                any_dynamic = True
                all_static = False
            jfrags = " ".join(
                v.value
                for v in cur.values
                if isinstance(v, ast.Constant) and isinstance(v.value, str)
            )
            if jfrags:
                frags.append(jfrags)
            continue
        all_static = False

    combined = " ".join(f for f in frags if f).strip()
    is_add_root = isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add)
    if any_dynamic:
        return True, False, combined
    if is_add_root:
        if all_static:
            return False, True, combined
        return True, False, combined
    return False, all_static, combined


def _dict_has_schema_version(node: ast.Dict) -> bool:
    """Returns True if an ast.Dict literal contains string key 'schema_version'."""
    for key in node.keys:
        if isinstance(key, ast.Constant) and key.value == "schema_version":
            return True
    return False


def _expr_references_schemaless_target(
    node: ast.AST,
    schemaless_columns: frozenset[str],
) -> bool:
    """Returns True if an argument/target expression references a schemaless column."""
    for seg in _dotted_parts(node):
        if _is_schemaless_column_name(seg, schemaless_columns):
            return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        # e.g., row.get("payload_json")
        if node.func.attr == "get" and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                if _is_schemaless_column_name(first.value, schemaless_columns):
                    return True
    return False


def _is_json_call(
    call: ast.Call,
    method_name: str,
    aliases: _ImportAliases | None = None,
) -> bool:
    """Returns True if call invokes json.<method_name> or an imported alias."""
    json_mods = aliases.json_modules if aliases else frozenset({"json"})
    if isinstance(call.func, ast.Attribute) and call.func.attr == method_name:
        parts = _dotted_parts(call.func.value)
        return bool(parts) and parts[-1] in json_mods
    if isinstance(call.func, ast.Name) and aliases is not None:
        if method_name == "dumps":
            return call.func.id in aliases.json_dumps_names
        if method_name == "loads":
            return call.func.id in aliases.json_loads_names
    return False


def _iter_scope_nodes(stmts: Sequence[ast.stmt]) -> list[ast.AST]:
    """Yields AST nodes within the current function/module without entering nested defs."""
    result: list[ast.AST] = []
    stack: list[ast.AST] = list(reversed(stmts))
    while stack:
        node = stack.pop()
        result.append(node)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for child in reversed(list(ast.iter_child_nodes(node))):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            stack.append(child)
    return result


def _scope_has_explicit_schema_guard(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True if scope checks schema_version or calls an explicit schema/adapter helper."""
    for node in _iter_scope_nodes(stmts):
        if isinstance(node, ast.Constant) and node.value == "schema_version":
            return True
        if isinstance(node, ast.Attribute) and node.attr == "schema_version":
            return True
        if isinstance(node, ast.Name) and node.id == "schema_version":
            return True
        if isinstance(node, ast.Call) and _is_explicit_schema_adapter_call(node):
            return True
    return False


def _collect_validated_read_call_ids(
    stmts: Sequence[ast.stmt],
    aliases: _ImportAliases,
    policy: DbPolicy,
) -> set[int]:
    """Finds read call IDs whose return values are consumed by a schema/doc helper."""
    local_schemaless_vars: set[str] = set()
    var_to_reads: dict[str, set[int]] = {}
    validated: set[int] = set()

    def _is_candidate_read_call(
        call: ast.Call,
        assigned_targets: Sequence[ast.AST],
    ) -> bool:
        if _is_json_call(call, "loads", aliases) and call.args:
            arg0 = call.args[0]
            if isinstance(arg0, ast.Name) and arg0.id in local_schemaless_vars:
                return True
            if _expr_references_schemaless_target(arg0, policy.schemaless_columns):
                return True
            if any(
                _expr_references_schemaless_target(t, policy.schemaless_columns)
                for t in assigned_targets
            ):
                return True
        if (
            isinstance(call.func, ast.Attribute)
            and call.func.attr in DOC_READ_METHODS
            and _is_schemaless_collection_receiver(
                call.func.value, policy.schemaless_collections
            )
        ):
            return True
        return False

    def _inspect_helper_calls(
        expr: ast.AST,
        assigned_targets: Sequence[ast.AST],
    ) -> None:
        for node in ast.walk(expr):
            if not (isinstance(node, ast.Call) and _is_schema_helper_call(node)):
                continue
            arg_exprs: list[ast.AST] = list(node.args) + [
                kw.value for kw in node.keywords
            ]
            for aexpr in arg_exprs:
                for sub in ast.walk(aexpr):
                    if isinstance(sub, ast.Call) and _is_candidate_read_call(
                        sub, assigned_targets
                    ):
                        validated.add(id(sub))
                    elif isinstance(sub, ast.Name) and sub.id in var_to_reads:
                        validated.update(var_to_reads[sub.id])

    stmt_stack: list[ast.stmt] = list(reversed(stmts))
    while stmt_stack:
        stmt = stmt_stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(stmt, ast.Assign):
            targets = list(stmt.targets)
            val = stmt.value
            _inspect_helper_calls(val, targets)
            rhs_read_ids: set[int] = set()
            for sub in ast.walk(val):
                if isinstance(sub, ast.Call) and _is_candidate_read_call(
                    sub, targets
                ):
                    rhs_read_ids.add(id(sub))
                elif isinstance(sub, ast.Name) and sub.id in var_to_reads:
                    rhs_read_ids.update(var_to_reads[sub.id])
            for tgt in targets:
                if isinstance(tgt, ast.Name):
                    if _expr_references_schemaless_target(
                        val, policy.schemaless_columns
                    ):
                        local_schemaless_vars.add(tgt.id)
                    if rhs_read_ids:
                        var_to_reads[tgt.id] = set(rhs_read_ids)
                    else:
                        var_to_reads.pop(tgt.id, None)
            continue
        if isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets = [stmt.target]
            val = stmt.value
            _inspect_helper_calls(val, targets)
            rhs_read_ids = set()
            for sub in ast.walk(val):
                if isinstance(sub, ast.Call) and _is_candidate_read_call(
                    sub, targets
                ):
                    rhs_read_ids.add(id(sub))
                elif isinstance(sub, ast.Name) and sub.id in var_to_reads:
                    rhs_read_ids.update(var_to_reads[sub.id])
            if isinstance(stmt.target, ast.Name):
                if _expr_references_schemaless_target(
                    val, policy.schemaless_columns
                ):
                    local_schemaless_vars.add(stmt.target.id)
                if rhs_read_ids:
                    var_to_reads[stmt.target.id] = set(rhs_read_ids)
                else:
                    var_to_reads.pop(stmt.target.id, None)
            continue

        # Inspect expression slots on non-assignment statements.
        exprs: list[ast.AST] = []
        if isinstance(stmt, ast.Return) and stmt.value is not None:
            exprs.append(stmt.value)
        elif isinstance(stmt, ast.Expr):
            exprs.append(stmt.value)
        elif isinstance(stmt, ast.AugAssign):
            exprs.append(stmt.value)
        elif isinstance(stmt, ast.If):
            exprs.append(stmt.test)
        elif isinstance(stmt, ast.While):
            exprs.append(stmt.test)
        elif isinstance(stmt, (ast.For, ast.AsyncFor)):
            exprs.append(stmt.iter)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            exprs.extend(item.context_expr for item in stmt.items)
        elif isinstance(stmt, ast.Assert):
            exprs.append(stmt.test)
        for ex in exprs:
            _inspect_helper_calls(ex, ())

        child_blocks: list[Sequence[ast.stmt]] = []
        if isinstance(stmt, ast.If):
            child_blocks.extend((stmt.body, stmt.orelse))
        elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            child_blocks.extend((stmt.body, stmt.orelse))
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            child_blocks.append(stmt.body)
        elif isinstance(stmt, ast.Try) or (
            hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar)
        ):
            child_blocks.append(stmt.body)
            for handler in stmt.handlers:
                child_blocks.append(handler.body)
            child_blocks.extend((stmt.orelse, stmt.finalbody))
        elif hasattr(ast, "Match") and isinstance(stmt, ast.Match):
            for case in stmt.cases:
                child_blocks.append(case.body)
        for block in reversed(child_blocks):
            if block:
                stmt_stack.extend(reversed(block))

    return validated


def _extract_param_names(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> set[str]:
    """Collects parameter names declared by a function so they shadow globals."""
    args = func_node.args
    names = {
        a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)
    }
    if args.vararg is not None:
        names.add(args.vararg.arg)
    if args.kwarg is not None:
        names.add(args.kwarg.arg)
    return names


def _collect_static_sql_vars(
    stmts: Sequence[ast.stmt],
    base_vars: dict[str, tuple[bool, bool, str]] | None = None,
) -> dict[str, tuple[bool, bool, str]]:
    """Pre-collects static string assignments from direct statements in a scope."""
    collected: dict[str, tuple[bool, bool, str]] = dict(base_vars or {})
    for stmt in stmts:
        if isinstance(stmt, ast.Assign):
            info = _analyze_sql_expr(stmt.value, collected)
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name):
                    collected[tgt.id] = info
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            info = _analyze_sql_expr(stmt.value, collected)
            if isinstance(stmt.target, ast.Name):
                collected[stmt.target.id] = info
    return collected


def _audit_py_scope(
    stmts: Sequence[ast.stmt],
    rel_path: str,
    is_migration_module: bool,
    policy: DbPolicy,
    findings: list[Finding],
    pending_scopes: list[
        tuple[
            Sequence[ast.stmt],
            _ImportAliases | None,
            dict[str, tuple[bool, bool, str]],
            dict[str, tuple[bool, bool, str]] | None,
        ]
    ],
    *,
    parent_aliases: _ImportAliases | None = None,
    inherited_sql_vars: dict[str, tuple[bool, bool, str]] | None = None,
    class_sql_vars: dict[str, tuple[bool, bool, str]] | None = None,
) -> None:
    """Iteratively audits one Python lexical scope (module or function) for DBM04 and DBM06."""
    aliases = _collect_import_aliases(stmts, parent_aliases)
    local_sql_vars: dict[str, tuple[bool, bool, str]] = dict(
        inherited_sql_vars or {}
    )
    # Maps local var -> "raw_unversioned" | "safe"
    local_doc_status: dict[str, str] = {}
    # Maps local var assigned from json.dumps(doc) -> (doc_status, call_node)
    local_json_dumps_vars: dict[str, tuple[str, ast.Call]] = {}
    # Tracks local vars holding raw values extracted from schemaless columns
    local_schemaless_vars: set[str] = set()
    # Targeted DBM06 read validation: explicit schema/adapter guard OR per-read consumption.
    scope_has_explicit_guard = _scope_has_explicit_schema_guard(stmts)
    validated_read_call_ids = (
        set()
        if scope_has_explicit_guard
        else _collect_validated_read_call_ids(stmts, aliases, policy)
    )
    # Track calls already inspected as part of an Assign / outer execute() to avoid dupes.
    checked_json_dumps_ids: set[int] = set()
    checked_json_loads_ids: set[int] = set()

    def _classify_doc_expr(expr: ast.AST) -> str:
        """Iteratively classifies a document payload: raw_unversioned | safe | unknown."""
        is_root_dict = isinstance(expr, ast.Dict)
        work: list[ast.AST] = [expr]
        seen: set[int] = set()
        while work:
            cur = work.pop()
            if id(cur) in seen:
                continue
            seen.add(id(cur))
            if isinstance(cur, ast.Dict):
                if _dict_has_schema_version(cur):
                    return "safe"
                for k, v in zip(cur.keys, cur.values):
                    if k is None:
                        work.append(v)
                continue
            if isinstance(cur, ast.Call):
                if _is_schema_helper_call(cur):
                    return "safe"
                if isinstance(cur.func, ast.Attribute):
                    work.append(cur.func.value)
                continue
            if isinstance(cur, ast.Name):
                status = local_doc_status.get(cur.id, "unknown")
                if status == "safe":
                    return "safe"
                if cur is expr:
                    return status
        return "raw_unversioned" if is_root_dict else "unknown"

    def _check_doc_write_arg(doc_expr: ast.AST, call_node: ast.Call, label: str) -> None:
        if isinstance(doc_expr, (ast.List, ast.Tuple)):
            for elt in doc_expr.elts:
                if _classify_doc_expr(elt) == "raw_unversioned":
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="DBM06",
                            wall="W1-Contract",
                            path=f"{rel_path}:{call_node.lineno}",
                            message=(
                                f"Unversioned schemaless document write via `{label}` "
                                "passes a raw dict literal lacking `schema_version`."
                            ),
                            instruction=(
                                "Include an explicit `schema_version` field in the "
                                "document or serialize it through a schema adapter/validator."
                            ),
                            span_start=call_node.lineno,
                            span_end=call_node.end_lineno or call_node.lineno,
                        )
                    )
                    return
            return
        if _classify_doc_expr(doc_expr) == "raw_unversioned":
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DBM06",
                    wall="W1-Contract",
                    path=f"{rel_path}:{call_node.lineno}",
                    message=(
                        f"Unversioned schemaless document write via `{label}` "
                        "passes a raw dict literal lacking `schema_version`."
                    ),
                    instruction=(
                        "Include an explicit `schema_version` field in the "
                        "document or serialize it through a schema adapter/validator."
                    ),
                    span_start=call_node.lineno,
                    span_end=call_node.end_lineno or call_node.lineno,
                )
            )

    def _check_call_node(call: ast.Call, assigned_targets: Sequence[ast.AST]) -> None:
        # 1. DBM04: SQL execute / executemany / executescript / text / raw
        sql_arg: ast.AST | None = None
        is_db_recv = False
        is_sql_call = False
        if isinstance(call.func, ast.Attribute) and call.func.attr in SQL_EXEC_METHODS:
            is_sql_call = True
            is_db_recv = _is_db_like_receiver(call.func.value, aliases)
        elif isinstance(call.func, ast.Name) and (
            call.func.id in SQL_EXEC_DIRECT_CALLS
            or call.func.id in aliases.explicit_sql_builder_names
        ):
            is_sql_call = True
            is_db_recv = call.func.id in aliases.explicit_sql_builder_names

        if is_sql_call:
            if call.args:
                sql_arg = call.args[0]
            else:
                for kw in call.keywords:
                    if kw.arg in ("sql", "query", "statement", "stmt", "text"):
                        sql_arg = kw.value
                        break

        if is_sql_call and sql_arg is not None:
            is_dyn, _is_stat, frags = _analyze_sql_expr(
                sql_arg, local_sql_vars, class_sql_vars
            )
            has_sql_kw = bool(_SQL_KEYWORD_RE.search(frags))
            has_runtime_ddl = (
                not is_migration_module
                and bool(_RUNTIME_DDL_RE.search(frags))
            )
            bad_dyn = is_dyn and (is_db_recv or has_sql_kw)
            if bad_dyn or has_runtime_ddl:
                reasons: list[str] = []
                if bad_dyn:
                    reasons.append("unparameterized dynamic SQL construction")
                if has_runtime_ddl:
                    reasons.append("schema-mutating DDL inside runtime application code")
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DBM04",
                        wall="W1-Contract",
                        path=f"{rel_path}:{call.lineno}",
                        message=(
                            "SQL boundary violation: " + " and ".join(reasons) + "."
                        ),
                        instruction=(
                            "Use parameterized SQL bind placeholders for dynamic "
                            "values and move all schema-mutating DDL into versioned "
                            "migration files."
                        ),
                        span_start=call.lineno,
                        span_end=call.end_lineno or call.lineno,
                    )
                )

            # Check if SQL references a schemaless column and params contain json.dumps(raw_dict).
            sql_mentions_schemaless = any(
                _is_schemaless_column_name(tok, policy.schemaless_columns)
                for tok in _SQL_WORD_RE.findall(frags)
            )
            if sql_mentions_schemaless:
                param_exprs: list[ast.AST] = list(call.args[1:]) + [
                    kw.value
                    for kw in call.keywords
                    if kw.arg not in ("sql", "query", "statement", "stmt", "text")
                ]
                for p_expr in param_exprs:
                    for sub in ast.walk(p_expr):
                        if (
                            isinstance(sub, ast.Call)
                            and _is_json_call(sub, "dumps", aliases)
                            and sub.args
                            and id(sub) not in checked_json_dumps_ids
                        ):
                            checked_json_dumps_ids.add(id(sub))
                            _check_doc_write_arg(sub.args[0], sub, "json.dumps")
                        elif (
                            isinstance(sub, ast.Name)
                            and sub.id in local_json_dumps_vars
                        ):
                            d_status, d_call = local_json_dumps_vars[sub.id]
                            if (
                                d_status == "raw_unversioned"
                                and id(d_call) not in checked_json_dumps_ids
                            ):
                                checked_json_dumps_ids.add(id(d_call))
                                _check_doc_write_arg(
                                    d_call.args[0], d_call, "json.dumps"
                                )

        # 2. DBM06 (Python writes): document-store methods
        if isinstance(call.func, ast.Attribute) and call.func.attr in DOC_WRITE_METHODS:
            mname = call.func.attr
            doc_arg: ast.AST | None = None
            if mname == "replace_one":
                if len(call.args) >= 2:
                    doc_arg = call.args[1]
                else:
                    for kw in call.keywords:
                        if kw.arg in ("replacement", "document", "doc"):
                            doc_arg = kw.value
                            break
            elif mname == "put_item":
                for kw in call.keywords:
                    if kw.arg in ("Item", "item", "document", "doc"):
                        doc_arg = kw.value
                        break
                if doc_arg is None and call.args:
                    doc_arg = call.args[0]
            elif mname == "set_document":
                for kw in call.keywords:
                    if kw.arg in ("document", "doc", "data", "payload"):
                        doc_arg = kw.value
                        break
                if doc_arg is None and call.args:
                    doc_arg = call.args[1] if len(call.args) >= 2 else call.args[0]
            else:  # insert_one / insert_many
                if call.args:
                    doc_arg = call.args[0]
                else:
                    for kw in call.keywords:
                        if kw.arg in ("document", "documents", "doc", "docs"):
                            doc_arg = kw.value
                            break
            if doc_arg is not None:
                _check_doc_write_arg(doc_arg, call, mname)

        # Check keyword arguments like save(payload_json=json.dumps(doc))
        for kw in call.keywords:
            if (
                kw.arg
                and _is_schemaless_column_name(kw.arg, policy.schemaless_columns)
                and isinstance(kw.value, ast.Call)
                and _is_json_call(kw.value, "dumps", aliases)
                and kw.value.args
            ):
                checked_json_dumps_ids.add(id(kw.value))
                _check_doc_write_arg(kw.value.args[0], kw.value, "json.dumps")

        # Check json.dumps(doc) assigned to a schemaless target variable/subscript
        if (
            _is_json_call(call, "dumps", aliases)
            and call.args
            and id(call) not in checked_json_dumps_ids
        ):
            if any(
                _expr_references_schemaless_target(t, policy.schemaless_columns)
                for t in assigned_targets
            ):
                checked_json_dumps_ids.add(id(call))
                _check_doc_write_arg(call.args[0], call, "json.dumps")

        # 3. DBM06 (Python reads): json.loads(...) on schemaless targets
        if (
            _is_json_call(call, "loads", aliases)
            and call.args
            and id(call) not in checked_json_loads_ids
        ):
            arg0 = call.args[0]
            arg_is_local_schemaless = (
                isinstance(arg0, ast.Name) and arg0.id in local_schemaless_vars
            )
            target_matches = (
                arg_is_local_schemaless
                or _expr_references_schemaless_target(
                    arg0, policy.schemaless_columns
                )
                or any(
                    _expr_references_schemaless_target(t, policy.schemaless_columns)
                    for t in assigned_targets
                )
            )
            if target_matches:
                checked_json_loads_ids.add(id(call))
                if not (
                    scope_has_explicit_guard
                    or id(call) in validated_read_call_ids
                ):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="DBM06",
                            wall="W1-Contract",
                            path=f"{rel_path}:{call.lineno}",
                            message=(
                                "Schemaless JSON read via `json.loads(...)` "
                                "neither checks `schema_version` nor delegates "
                                "to a schema validation/adapter helper."
                            ),
                            instruction=(
                                "Inspect `schema_version` on the decoded document "
                                "or route it through a dedicated schema adapter/validator."
                            ),
                            span_start=call.lineno,
                            span_end=call.end_lineno or call.lineno,
                        )
                    )

        # 4. DBM06 (Python reads): .find_one / .get_item on schemaless collections
        if (
            isinstance(call.func, ast.Attribute)
            and call.func.attr in DOC_READ_METHODS
            and _is_schemaless_collection_receiver(
                call.func.value, policy.schemaless_collections
            )
        ):
            if not (
                scope_has_explicit_guard
                or id(call) in validated_read_call_ids
            ):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DBM06",
                        wall="W1-Contract",
                        path=f"{rel_path}:{call.lineno}",
                        message=(
                            f"Schemaless document read via `.{call.func.attr}(...)` "
                            "neither checks `schema_version` nor delegates to a "
                            "schema validation/adapter helper."
                        ),
                        instruction=(
                            "Validate or dispatch on `schema_version` when reading "
                            "schemaless documents, or delegate to a schema adapter."
                        ),
                        span_start=call.lineno,
                        span_end=call.end_lineno or call.lineno,
                    )
                )

    def _child_sql_vars_for(
        func_node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> dict[str, tuple[bool, bool, str]]:
        params = _extract_param_names(func_node)
        return {
            k: v
            for k, v in local_sql_vars.items()
            if k not in params
        }

    def _enqueue_class_def(root_cls: ast.ClassDef) -> None:
        cls_stack: list[
            tuple[ast.ClassDef, dict[str, tuple[bool, bool, str]] | None]
        ] = [(root_cls, class_sql_vars)]
        while cls_stack:
            cls_node, parent_cls_vars = cls_stack.pop()
            cls_consts = _collect_static_sql_vars(cls_node.body, parent_cls_vars)
            nested_classes: list[
                tuple[ast.ClassDef, dict[str, tuple[bool, bool, str]] | None]
            ] = []
            for item in cls_node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    pending_scopes.append(
                        (
                            item.body,
                            aliases,
                            _child_sql_vars_for(item),
                            cls_consts,
                        )
                    )
                elif isinstance(item, ast.ClassDef):
                    nested_classes.append((item, cls_consts))
            cls_stack.extend(reversed(nested_classes))

    stmt_stack: list[ast.stmt] = list(reversed(stmts))
    while stmt_stack:
        stmt = stmt_stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            pending_scopes.append(
                (
                    stmt.body,
                    aliases,
                    _child_sql_vars_for(stmt),
                    class_sql_vars,
                )
            )
            continue
        if isinstance(stmt, ast.ClassDef):
            _enqueue_class_def(stmt)
            continue

        # Track 1-hop local assignments and in-place schema_version mutations.
        assigned_targets: list[ast.AST] = []
        if isinstance(stmt, ast.Assign):
            assigned_targets = list(stmt.targets)
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name):
                    local_sql_vars[tgt.id] = _analyze_sql_expr(
                        stmt.value, local_sql_vars, class_sql_vars
                    )
                    local_doc_status[tgt.id] = _classify_doc_expr(stmt.value)
                    if (
                        isinstance(stmt.value, ast.Call)
                        and _is_json_call(stmt.value, "dumps", aliases)
                        and stmt.value.args
                    ):
                        local_json_dumps_vars[tgt.id] = (
                            _classify_doc_expr(stmt.value.args[0]),
                            stmt.value,
                        )
                    if _expr_references_schemaless_target(
                        stmt.value, policy.schemaless_columns
                    ):
                        local_schemaless_vars.add(tgt.id)
                elif (
                    isinstance(tgt, ast.Subscript)
                    and isinstance(tgt.value, ast.Name)
                    and isinstance(tgt.slice, ast.Constant)
                    and tgt.slice.value == "schema_version"
                ):
                    local_doc_status[tgt.value.id] = "safe"
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            assigned_targets = [stmt.target]
            if isinstance(stmt.target, ast.Name):
                local_sql_vars[stmt.target.id] = _analyze_sql_expr(
                    stmt.value, local_sql_vars, class_sql_vars
                )
                local_doc_status[stmt.target.id] = _classify_doc_expr(stmt.value)
                if (
                    isinstance(stmt.value, ast.Call)
                    and _is_json_call(stmt.value, "dumps", aliases)
                    and stmt.value.args
                ):
                    local_json_dumps_vars[stmt.target.id] = (
                        _classify_doc_expr(stmt.value.args[0]),
                        stmt.value,
                    )
                if _expr_references_schemaless_target(
                    stmt.value, policy.schemaless_columns
                ):
                    local_schemaless_vars.add(stmt.target.id)
        elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.op, ast.Add):
            if isinstance(stmt.target, ast.Name):
                prev_dyn, prev_stat, prev_frags = local_sql_vars.get(
                    stmt.target.id, (False, False, "")
                )
                rdyn, rstat, rfrags = _analyze_sql_expr(
                    stmt.value, local_sql_vars, class_sql_vars
                )
                combined = f"{prev_frags} {rfrags}".strip()
                if not prev_dyn and not rdyn and prev_stat and rstat:
                    local_sql_vars[stmt.target.id] = (False, True, combined)
                else:
                    local_sql_vars[stmt.target.id] = (True, False, combined)
        elif (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Call)
            and isinstance(stmt.value.func, ast.Attribute)
            and isinstance(stmt.value.func.value, ast.Name)
        ):
            var_name = stmt.value.func.value.id
            if stmt.value.func.attr == "setdefault" and stmt.value.args:
                if (
                    isinstance(stmt.value.args[0], ast.Constant)
                    and stmt.value.args[0].value == "schema_version"
                ):
                    local_doc_status[var_name] = "safe"
            elif stmt.value.func.attr == "update" and stmt.value.args:
                if isinstance(stmt.value.args[0], ast.Dict) and _dict_has_schema_version(
                    stmt.value.args[0]
                ):
                    local_doc_status[var_name] = "safe"

        # Walk non-body expressions of this statement for calls.
        expr_roots: list[ast.AST] = []
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            if stmt.value is not None:
                expr_roots.append(stmt.value)
        elif isinstance(stmt, ast.AugAssign):
            expr_roots.append(stmt.value)
        elif isinstance(stmt, ast.Return) and stmt.value is not None:
            expr_roots.append(stmt.value)
        elif isinstance(stmt, ast.Expr):
            expr_roots.append(stmt.value)
        elif isinstance(stmt, ast.If):
            expr_roots.append(stmt.test)
        elif isinstance(stmt, ast.While):
            expr_roots.append(stmt.test)
        elif isinstance(stmt, (ast.For, ast.AsyncFor)):
            expr_roots.append(stmt.iter)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            for item in stmt.items:
                expr_roots.append(item.context_expr)
        elif isinstance(stmt, ast.Assert):
            expr_roots.append(stmt.test)

        for root in expr_roots:
            for sub in ast.walk(root):
                if isinstance(sub, ast.Dict):
                    for dk, dv in zip(sub.keys, sub.values):
                        if (
                            isinstance(dk, ast.Constant)
                            and isinstance(dk.value, str)
                            and _is_schemaless_column_name(
                                dk.value, policy.schemaless_columns
                            )
                            and isinstance(dv, ast.Call)
                            and _is_json_call(dv, "dumps", aliases)
                            and dv.args
                            and id(dv) not in checked_json_dumps_ids
                        ):
                            checked_json_dumps_ids.add(id(dv))
                            _check_doc_write_arg(
                                dv.args[0], dv, "json.dumps"
                            )
                elif isinstance(sub, ast.Call):
                    _check_call_node(
                        sub,
                        assigned_targets if sub is root else (),
                    )

        # Enqueue compound statement blocks in execution order without recursion.
        child_blocks: list[Sequence[ast.stmt]] = []
        if isinstance(stmt, ast.If):
            child_blocks.extend((stmt.body, stmt.orelse))
        elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            child_blocks.extend((stmt.body, stmt.orelse))
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            child_blocks.append(stmt.body)
        elif isinstance(stmt, ast.Try) or (
            hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar)
        ):
            child_blocks.append(stmt.body)
            for handler in stmt.handlers:
                child_blocks.append(handler.body)
            child_blocks.extend((stmt.orelse, stmt.finalbody))
        elif hasattr(ast, "Match") and isinstance(stmt, ast.Match):
            for case in stmt.cases:
                child_blocks.append(case.body)
        for block in reversed(child_blocks):
            if block:
                stmt_stack.extend(reversed(block))


def _audit_python_file(
    fp: pathlib.Path,
    rel_path: str,
    is_migration_module: bool,
    policy: DbPolicy,
) -> list[Finding]:
    """Audits one non-test Python file for DBM04 and DBM06 using an iterative worklist."""
    tree = _parse_python_file(fp, rel_path)
    module_sql_vars = _collect_static_sql_vars(tree.body)
    findings: list[Finding] = []
    pending_scopes: list[
        tuple[
            Sequence[ast.stmt],
            _ImportAliases | None,
            dict[str, tuple[bool, bool, str]],
            dict[str, tuple[bool, bool, str]] | None,
        ]
    ] = [(tree.body, None, module_sql_vars, None)]
    idx = 0
    while idx < len(pending_scopes):
        scope_stmts, p_aliases, inh_vars, cls_vars = pending_scopes[idx]
        idx += 1
        _audit_py_scope(
            scope_stmts,
            rel_path,
            is_migration_module,
            policy,
            findings,
            pending_scopes,
            parent_aliases=p_aliases,
            inherited_sql_vars=inh_vars,
            class_sql_vars=cls_vars,
        )
    return findings


# ---------------------------------------------------------------------------
# Git --diff-only & --changed-files support (shared CLI contract)
# ---------------------------------------------------------------------------


def _unescape_git_path(raw: str) -> str:
    """Unescapes a git C-quoted path if wrapped in double quotes."""
    if len(raw) < 2 or not (raw.startswith('"') and raw.endswith('"')):
        return raw
    inner = raw[1:-1]
    buf = bytearray()
    n = len(inner)
    i = 0
    simple = {
        "a": 0x07,
        "b": 0x08,
        "f": 0x0C,
        "n": 0x0A,
        "r": 0x0D,
        "t": 0x09,
        "v": 0x0B,
        "\\": ord("\\"),
        '"': ord('"'),
    }
    while i < n:
        ch = inner[i]
        if ch == "\\" and i + 1 < n:
            nxt = inner[i + 1]
            if nxt in simple:
                buf.append(simple[nxt])
                i += 2
                continue
            if (
                i + 3 < n
                and all(c in "01234567" for c in inner[i + 1 : i + 4])
            ):
                buf.append(int(inner[i + 1 : i + 4], 8) & 0xFF)
                i += 4
                continue
        buf.extend(ch.encode("utf-8", errors="replace"))
        i += 1
    return buf.decode("utf-8", errors="replace")


def _run_git(
    cwd: pathlib.Path,
    args: Sequence[str],
) -> subprocess.CompletedProcess[str]:
    """Executes a read-only git command with quotepath disabled, failing closed on OSError."""
    try:
        return subprocess.run(
            ["git", "-C", str(cwd), "-c", "core.quotepath=false", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as err:
        raise FatalCliError(
            "GIT_DIFF_ERROR",
            f"Unable to invoke git for diff discovery: {err}",
            (
                "Ensure `git` is installed and available on PATH, omit "
                "--diff-only, or pass --changed-files <csv>."
            ),
        ) from err


def _parse_unified_diff(
    diff_text: str,
    git_root: pathlib.Path,
) -> dict[pathlib.Path, set[int] | None]:
    """Parses git diff --unified=0 output into {resolved_path: lines | None}."""
    changed: dict[pathlib.Path, set[int] | None] = {}
    cur_file: pathlib.Path | None = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            cur_file = None
        elif line.startswith("rename to "):
            rel = _unescape_git_path(line[len("rename to ") :].rstrip("\t"))
            cur_file = (git_root / rel).resolve()
            changed[cur_file] = None
        elif line.startswith("copy to "):
            rel = _unescape_git_path(line[len("copy to ") :].rstrip("\t"))
            cur_file = (git_root / rel).resolve()
            changed[cur_file] = None
        elif line.startswith("+++ "):
            raw_target = _unescape_git_path(line[4:].split("\t", 1)[0])
            if raw_target == "/dev/null":
                cur_file = None
                continue
            if raw_target.startswith("b/"):
                raw_target = raw_target[2:]
            cur_file = (git_root / raw_target).resolve()
            if cur_file not in changed:
                changed[cur_file] = set()
        elif cur_file is not None and line.startswith("@@ "):
            match = _DIFF_HUNK_RE.match(line)
            if not match:
                continue
            cur_lines = changed.get(cur_file)
            if not isinstance(cur_lines, set):
                continue
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            if count == 0:
                cur_lines.add(max(1, start))
            else:
                cur_lines.update(range(start, start + count))
    return changed


def _merge_diff_maps(
    dest: dict[pathlib.Path, set[int] | None],
    src: dict[pathlib.Path, set[int] | None],
) -> None:
    """Merges git diff maps, preserving None (full-file) precedence."""
    for fp, lines in src.items():
        if lines is None:
            dest[fp] = None
        elif fp not in dest:
            dest[fp] = set(lines)
        else:
            existing = dest[fp]
            if isinstance(existing, set):
                existing.update(lines)


def _collect_git_diff_for_roots(
    roots: Sequence[pathlib.Path],
    base_ref: str,
) -> dict[pathlib.Path, set[int] | None]:
    """Collects tracked+untracked diff maps for every audited root (fail-closed)."""
    git_roots: list[pathlib.Path] = []
    seen_git_roots: set[pathlib.Path] = set()

    for root in roots:
        probe = root if root.is_dir() else root.parent
        top_proc = _run_git(probe, ["rev-parse", "--show-toplevel"])
        if top_proc.returncode != 0 or not top_proc.stdout.strip():
            raise FatalCliError(
                "NOT_A_GIT_REPO",
                f"`--diff-only` requires a git repository (not found for {root.name}).",
                (
                    "Run inside a git working tree for every audited root, "
                    "omit --diff-only, or pass --changed-files <csv>."
                ),
            )
        groot = pathlib.Path(top_proc.stdout.strip()).resolve()
        if groot not in seen_git_roots:
            seen_git_roots.add(groot)
            git_roots.append(groot)

    combined: dict[pathlib.Path, set[int] | None] = {}
    for groot in git_roots:
        ref_proc = _run_git(
            groot, ["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"]
        )
        if ref_proc.returncode != 0:
            rev_list = _run_git(groot, ["rev-list", "-n", "1", "--all"])
            is_zero_commit = (
                base_ref == "HEAD"
                and rev_list.returncode == 0
                and not rev_list.stdout.strip()
            )
            if not is_zero_commit:
                raise FatalCliError(
                    "INVALID_BASE_REF",
                    f"Git base ref {base_ref!r} could not be resolved.",
                    (
                        "Pass a valid commit or branch to --base-ref or specify "
                        "--changed-files explicitly."
                    ),
                )
            for diff_args in (
                [
                    "diff",
                    "--cached",
                    "-M",
                    "--no-color",
                    "--no-ext-diff",
                    "--unified=0",
                ],
                ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0"],
            ):
                proc = _run_git(groot, diff_args)
                if proc.returncode != 0:
                    raise FatalCliError(
                        "GIT_DIFF_ERROR",
                        proc.stderr.strip() or "git diff failed.",
                        "Verify git repository state and retry.",
                    )
                _merge_diff_maps(
                    combined, _parse_unified_diff(proc.stdout, groot)
                )
        else:
            proc = _run_git(
                groot,
                [
                    "diff",
                    "-M",
                    "--no-color",
                    "--no-ext-diff",
                    "--unified=0",
                    base_ref,
                ],
            )
            if proc.returncode != 0:
                raise FatalCliError(
                    "GIT_DIFF_ERROR",
                    proc.stderr.strip() or f"git diff {base_ref} failed.",
                    "Verify --base-ref and git repository status.",
                )
            _merge_diff_maps(combined, _parse_unified_diff(proc.stdout, groot))

        untracked_proc = _run_git(
            groot,
            ["ls-files", "--others", "--exclude-standard", "--full-name", "--", "."],
        )
        if untracked_proc.returncode == 0:
            for rel in untracked_proc.stdout.splitlines():
                if not rel:
                    continue
                fp = (groot / _unescape_git_path(rel)).resolve()
                if fp.is_file():
                    combined[fp] = None

    return combined


def _is_within_root(candidate: pathlib.Path, root: pathlib.Path) -> bool:
    """Returns True if resolved candidate is inside resolved root."""
    cand_res = candidate.resolve()
    root_res = root.resolve()
    if root_res.is_file():
        return cand_res == root_res
    return cand_res.is_relative_to(root_res)


def _resolve_changed_files_csv(
    csv_value: str,
    roots: Sequence[pathlib.Path],
) -> dict[pathlib.Path, set[int] | None]:
    """Resolves --changed-files CSV strictly within the union of audited roots."""
    items = [raw.strip() for raw in csv_value.split(",") if raw.strip()]
    if not items:
        raise FatalCliError(
            "INVALID_CHANGED_FILES",
            "`--changed-files` must contain at least one existing file path.",
            (
                "Pass one or more comma-separated file paths within audited "
                "roots, or omit --changed-files."
            ),
        )

    git_roots: list[pathlib.Path] = []
    seen_groots: set[pathlib.Path] = set()
    for root in roots:
        probe = root if root.is_dir() else root.parent
        try:
            top_proc = _run_git(probe, ["rev-parse", "--show-toplevel"])
        except FatalCliError:
            continue
        if top_proc.returncode == 0 and top_proc.stdout.strip():
            groot = pathlib.Path(top_proc.stdout.strip()).resolve()
            if groot not in seen_groots:
                seen_groots.add(groot)
                git_roots.append(groot)

    resolved_map: dict[pathlib.Path, set[int] | None] = {}
    for item in items:
        p = pathlib.Path(item)
        candidates: list[pathlib.Path] = []
        if p.is_absolute():
            candidates.append(p)
        else:
            for root in roots:
                base = root if root.is_dir() else root.parent
                candidates.append(base / p)
            candidates.append(pathlib.Path.cwd() / p)
            for groot in git_roots:
                candidates.append(groot / p)

        matched: pathlib.Path | None = None
        matched_is_dir = False
        for cand in candidates:
            try:
                res = cand.resolve(strict=True)
            except OSError:
                continue
            if res.is_dir():
                matched_is_dir = True
                continue
            if res.is_file():
                matched = res
                break

        if matched is None:
            if matched_is_dir:
                raise FatalCliError(
                    "INVALID_CHANGED_FILES",
                    f"Changed file entry {item!r} is a directory, not a file.",
                    "Pass regular file paths to --changed-files, not directories.",
                )
            raise FatalCliError(
                "INVALID_CHANGED_FILES",
                f"Changed file path does not exist: {item!r}",
                "Ensure every path in --changed-files exists inside audited roots.",
            )

        if not any(_is_within_root(matched, root) for root in roots):
            raise FatalCliError(
                "INVALID_CHANGED_FILES",
                f"Changed file {item!r} resolves outside the audited root scope.",
                "Restrict --changed-files entries strictly to files inside audited roots.",
            )
        resolved_map[matched] = None

    return resolved_map


def _span_intersects_lines(
    span_start: int | None,
    span_end: int | None,
    changed_lines: set[int] | None,
) -> bool:
    """Returns True if finding span overlaps changed_lines (None = full file)."""
    if changed_lines is None or span_start is None:
        return True
    if not changed_lines:
        return False
    end = span_end if span_end is not None else span_start
    return any(ln in changed_lines for ln in range(span_start, end + 1))


# ---------------------------------------------------------------------------
# CLI Parsing, Orchestration & Rendering
# ---------------------------------------------------------------------------


def _render_text(report: dict[str, Any]) -> str:
    """Renders a concise human-readable audit report."""
    lines: list[str] = []
    for item in report["findings"]:
        lines.append(
            f"[{item['severity']}] {item['code']} [{item['wall']}] "
            f"{item['path']}: {item['message']}"
        )
        lines.append(f"  Fix: {item['instruction']}")
    status = "PASSED" if report["passed"] else "FAILED"
    lines.append(
        f"{TOOL_NAME} {status}: files={len(report['checked_files'])} "
        f"errors={report['error_count']} warnings={report['warning_count']} "
        f"diff_only={report['diff_only']}"
    )
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parses CLI arguments using the JSON-aware ArgumentParser."""
    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Read-only Evolutionary Database Design & SQL migration gate "
            "(DBM01-DBM06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Repository root, source directory, migrations directory, or single .sql/.py file.",
    )
    parser.add_argument(
        "--migrations-dir",
        help=(
            "Optional migrations directory (auto-discovered at <path>/migrations, "
            "<path>/db/migrations, or <path> when .sql files sit directly inside)."
        ),
    )
    parser.add_argument(
        "--policy",
        help=(
            "Optional path to db_policy.json (auto-discovered at "
            "<path>/db_policy.json when omitted)."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope DBM02-DBM06 to changed files and changed line spans while "
            "keeping DBM01 migration sequence checks directory-wide."
        ),
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        help="Comma-separated changed file paths strictly within audited roots.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (DBM03, DBM05) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits SQL migrations and Python data-access files for DBM01-DBM06 rules.

    Args:
        args: A parsed CLI namespace containing `path`, `migrations_dir`,
            `policy`, `diff_only`, `base_ref`, `changed_files`, and `strict`.

    Returns:
        A tuple of `(exit_code, report)` where `exit_code` is `0` when no
        error-level findings exist and `1` otherwise, and `report` is a JSON-
        serializable dictionary of audit results.

    Raises:
        FatalCliError: If the target path, migrations directory, policy file,
            or diff scope is missing, unreadable, invalid, or escapes the
            audited root via a symlink.
        RecursionError: If an input file exceeds Python's maximum nesting
            depth during parsing or analysis.
    """
    target_raw = pathlib.Path(args.path)
    if not target_raw.exists() and not target_raw.is_symlink():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing repository, migrations directory, or .sql/.py file.",
        )
    try:
        target = target_raw.resolve(strict=True)
    except OSError as err:
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path could not be resolved ({args.path}): {err}",
            "Pass an existing readable path without broken symlinks.",
        ) from err

    target_root = target if target.is_dir() else target.parent
    target_raw_root_abs = pathlib.Path(
        os.path.abspath(target_raw if target_raw.is_dir() else target_raw.parent)
    )

    # 1. Resolve explicit or auto-discovered --migrations-dir.
    migrations_dir: pathlib.Path | None = None
    if args.migrations_dir is not None:
        mig_cand = _resolve_cli_subpath(args.migrations_dir, target_root)
        if not mig_cand.exists() and not mig_cand.is_symlink():
            raise FatalCliError(
                "PATH_NOT_FOUND",
                f"`--migrations-dir` path does not exist: {args.migrations_dir}",
                "Pass an existing migrations directory to --migrations-dir.",
            )
        try:
            mig_res = mig_cand.resolve(strict=True)
        except OSError as err:
            raise FatalCliError(
                "PATH_NOT_FOUND",
                f"`--migrations-dir` could not be resolved: {err}",
                "Fix broken symlinks and pass a valid migrations directory.",
            ) from err
        _check_symlink_escape(
            mig_cand, mig_res, target_root, target_raw_root_abs, "--migrations-dir"
        )
        if not mig_res.is_dir():
            raise FatalCliError(
                "INVALID_PATH",
                f"`--migrations-dir` must be a directory: {args.migrations_dir}",
                "Pass a directory containing SQL migrations to --migrations-dir.",
            )
        migrations_dir = mig_res
    elif target.is_dir():
        for rel_mig in ("migrations", "db/migrations"):
            cand = target / rel_mig
            if cand.exists() or cand.is_symlink():
                try:
                    cand_res = cand.resolve(strict=True)
                except OSError as err:
                    raise FatalCliError(
                        "PATH_NOT_FOUND",
                        f"Auto-discovered `{rel_mig}` is a broken symlink: {err}",
                        f"Replace or remove the broken `{rel_mig}` symlink.",
                    ) from err
                _check_symlink_escape(
                    cand, cand_res, target_root, target_raw_root_abs, rel_mig
                )
                if cand_res.is_dir():
                    migrations_dir = cand_res
                    break
        if migrations_dir is None:
            direct_sql = any(
                child.is_file() and child.suffix.lower() == ".sql"
                for child in target.iterdir()
                if not child.is_symlink()
                or (
                    child.exists()
                    and child.resolve().is_relative_to(target)
                )
            )
            if direct_sql:
                migrations_dir = target

    # 2. Resolve explicit or auto-discovered db_policy.json.
    policy = DbPolicy(path=None, display_path=None)
    if args.policy is not None:
        pol_cand = _resolve_cli_subpath(args.policy, target_root)
        if not pol_cand.exists() and not pol_cand.is_symlink():
            raise FatalCliError(
                "PATH_NOT_FOUND",
                f"`--policy` path does not exist: {args.policy}",
                "Pass an existing db_policy.json file to --policy.",
            )
        try:
            pol_res = pol_cand.resolve(strict=True)
        except OSError as err:
            raise FatalCliError(
                "PATH_NOT_FOUND",
                f"`--policy` could not be resolved: {err}",
                "Fix broken symlinks and pass a readable db_policy.json file.",
            ) from err
        _check_symlink_escape(
            pol_cand, pol_res, target_root, target_raw_root_abs, "--policy"
        )
        if not pol_res.is_file():
            raise FatalCliError(
                "INVALID_PATH",
                f"`--policy` path is not a regular file: {args.policy}",
                "Pass a regular JSON file path to --policy.",
            )
        pol_disp = _display_path_for(pol_res, target, migrations_dir)
        policy = _load_db_policy(pol_res, pol_disp)
    elif target.is_dir():
        auto_pol = target / DEFAULT_POLICY_NAME
        if auto_pol.exists() or auto_pol.is_symlink():
            try:
                pol_res = auto_pol.resolve(strict=True)
            except OSError as err:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Auto-discovered `{DEFAULT_POLICY_NAME}` is unreadable: {err}",
                    f"Replace or remove the broken `{DEFAULT_POLICY_NAME}` symlink.",
                ) from err
            _check_symlink_escape(
                auto_pol, pol_res, target_root, target_raw_root_abs, DEFAULT_POLICY_NAME
            )
            if not pol_res.is_file():
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Auto-discovered `{DEFAULT_POLICY_NAME}` is not a regular file.",
                    f"Ensure `{DEFAULT_POLICY_NAME}` is a regular UTF-8 JSON file.",
                )
            policy = _load_db_policy(pol_res, DEFAULT_POLICY_NAME)

    # 3. Collect audited roots and resolve diff_map if diff-scoped.
    audited_roots: list[pathlib.Path] = [target]
    if migrations_dir is not None and migrations_dir not in audited_roots:
        audited_roots.append(migrations_dir)

    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_seen: set[str] = set()
    all_findings: list[Finding] = []

    if policy.display_path is not None:
        checked_seen.add(policy.display_path)

    # 4. Discover and audit SQL migrations (DBM01, DBM02, DBM03, DBM05, DBM06).
    forward_sql_files: list[pathlib.Path] = []
    if migrations_dir is not None:
        raw_sqls = _discover_files(
            migrations_dir,
            predicate=lambda p: p.suffix.lower() == ".sql",
        )
        for fp in raw_sqls:
            rel_parts = fp.relative_to(migrations_dir).parts
            if _has_skip_dir_component(rel_parts):
                continue
            if _is_rollback_sql(fp, rel_parts):
                continue
            forward_sql_files.append(fp)
    elif target.is_file() and target.suffix.lower() == ".sql":
        raw_parts = pathlib.Path(args.path).parts
        if not _is_rollback_sql(target, raw_parts):
            forward_sql_files.append(target)

    if forward_sql_files or (
        migrations_dir is not None and policy.latest_applied_version is not None
    ):
        dbm01_findings = _audit_dbm01_sequence(
            forward_sql_files, target, migrations_dir, policy, diff_map
        )
        all_findings.extend(dbm01_findings)
        for f in dbm01_findings:
            checked_seen.add(f.path.split(":", 1)[0])
        if diff_map is None:
            for fp in forward_sql_files:
                checked_seen.add(_display_path_for(fp, target, migrations_dir))

    for fp in forward_sql_files:
        if diff_map is not None and fp not in diff_map:
            continue
        rel = _display_path_for(fp, target, migrations_dir)
        checked_seen.add(rel)
        sql_findings = _audit_sql_migration_file(fp, rel, policy, audited_roots)
        if diff_map is not None:
            changed_lines = diff_map.get(fp)
            sql_findings = [
                f
                for f in sql_findings
                if _span_intersects_lines(f.span_start, f.span_end, changed_lines)
            ]
        all_findings.extend(sql_findings)

    # 5. Discover and audit non-test Python files (DBM04, DBM06).
    py_files: list[pathlib.Path] = []
    if target.is_file():
        if target.suffix.lower() == ".py":
            raw_parts = pathlib.Path(args.path).parts
            if not _is_test_py(target, raw_parts):
                py_files.append(target)
    else:
        raw_pys = _discover_files(
            target,
            predicate=lambda p: p.suffix.lower() == ".py",
        )
        for fp in raw_pys:
            rel_parts = fp.relative_to(target).parts
            if _has_skip_dir_component(rel_parts):
                continue
            if _is_test_py(fp, rel_parts):
                continue
            py_files.append(fp)

    for fp in py_files:
        if diff_map is not None and fp not in diff_map:
            continue
        rel = _display_path_for(fp, target, migrations_dir)
        checked_seen.add(rel)
        is_mig_mod = _is_migration_exempt_py(fp, target, args.path)
        py_findings = _audit_python_file(fp, rel, is_mig_mod, policy)
        if diff_map is not None:
            changed_lines = diff_map.get(fp)
            py_findings = [
                f
                for f in py_findings
                if _span_intersects_lines(f.span_start, f.span_end, changed_lines)
            ]
        all_findings.extend(py_findings)

    # 6. Apply --strict promotion and build deterministic report.
    final_findings: list[Finding] = []
    for f in all_findings:
        if args.strict and f.severity == "WARNING":
            final_findings.append(dataclasses.replace(f, severity="ERROR"))
        else:
            final_findings.append(f)

    final_findings.sort(
        key=lambda f: (
            f.path.split(":", 1)[0],
            f.span_start if f.span_start is not None else 0,
            f.code,
            f.message,
        )
    )
    error_count = sum(1 for f in final_findings if f.severity == "ERROR")
    warning_count = sum(1 for f in final_findings if f.severity == "WARNING")
    passed = error_count == 0
    report: dict[str, Any] = {
        "tool": TOOL_NAME,
        "passed": passed,
        "error_count": error_count,
        "warning_count": warning_count,
        "diff_only": bool(args.diff_only or args.changed_files is not None),
        "checked_files": sorted(checked_seen),
        "findings": [f.to_dict() for f in final_findings],
    }
    return (0 if passed else 1), report


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the database migration audit CLI and prints the report.

    Args:
        argv: Optional. The sequence of CLI argument strings to parse.
            Defaults to `None`, which reads from `sys.argv[1:]`.

    Returns:
        The process exit code: `0` if all checks pass, `1` if any error-level
        finding is reported, or `2` if a fatal CLI, input, or nesting error
        occurs.

    Raises:
        SystemExit: If argument parsing fails or `--help` is requested.
    """
    args = _parse_args(argv)
    try:
        code, report = run_audit(args)
    except FatalCliError as err:
        return _emit_fatal(err.code, err.message, err.instruction, args.as_json)
    except RecursionError as err:
        return _emit_fatal(
            "SYNTAX_ERROR",
            f"Input exceeded maximum nesting depth during analysis: {err}",
            "Simplify deeply nested expressions or blocks and retry.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
