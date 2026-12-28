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
"""Audits Python ASTs and catalogs for event-driven, CQRS, and bitemporal bounds.

Enforces rules EVT01-EVT06 covering event envelope metadata and schema versions,
past-tense immutable domain events, Command-Query Responsibility Segregation,
pure Event Sourcing projections/reducers, Event Notification vs. Event-Carried
State Transfer (ECST) contract hygiene, and append-only bitemporal schemas:

  EVT01  Event envelope missing required immutable metadata or schema_version.
  EVT02  Imperative command-verb event naming or mutable @dataclass *Event.
  EVT03  CQRS / CQS violation (query handler performing writes or emissions).
  EVT04  Impure Event Sourcing projection/reducer (clock, randomness, or I/O).
  EVT05  Conflated Event Notification vs. ECST contract in event catalog.
  EVT06  Bitemporal schema conflating actual/record time or allowing overwrite.

Typical usage example:

    python3 -B scripts/check_event_architecture.py . --strict --json
    python3 -B scripts/check_event_architecture.py src/ --catalog event_catalog.json --json
    python3 -B scripts/check_event_architecture.py . --diff-only --base-ref HEAD --strict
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

TOOL_NAME = "check_event_architecture"
DEFAULT_CATALOG_NAME = "event_catalog.json"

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

REQUIRED_ENVELOPE_FIELDS: tuple[str, ...] = (
    "event_id",
    "event_type",
    "schema_version",
    "occurred_at",
    "correlation_id",
)

IMPERATIVE_COMMAND_VERBS: frozenset[str] = frozenset({
    "create",
    "update",
    "delete",
    "remove",
    "process",
    "send",
    "execute",
    "handle",
    "do",
    "run",
    "set",
    "put",
    "post",
    "make",
    "build",
    "submit",
    "approve",
    "cancel",
    "charge",
    "refund",
})

TRAILING_IMPERATIVE_ACTION_VERBS: frozenset[str] = frozenset({
    "create",
    "update",
    "delete",
    "remove",
    "process",
    "send",
    "execute",
    "cancel",
    "submit",
    "approve",
    "charge",
    "refund",
})

EXCLUDED_EVENT_INFRA_NAMES: frozenset[str] = frozenset({
    "Event",
    "DomainEvent",
    "BaseEvent",
    "EventEnvelope",
    "EventStore",
    "EventBus",
    "EventHandler",
    "EventRouter",
    "EventDispatcher",
})

ENVELOPE_HELPER_SUFFIXES: tuple[str, ...] = (
    "Builder",
    "Validator",
    "Serializer",
    "Deserializer",
    "Factory",
    "Parser",
    "Handler",
    "Router",
    "Codec",
    "Mapper",
    "Encoder",
    "Decoder",
    "Adapter",
)

BITEMPORAL_NON_RECORD_SUFFIXES: tuple[str, ...] = (
    "Service",
    "Handler",
    "Repository",
    "Repo",
    "Store",
    "Manager",
    "Client",
    "Adapter",
    "Projection",
    "Reducer",
    "Controller",
    "Router",
    "Builder",
    "Validator",
    "Serializer",
    "Deserializer",
    "Query",
    "Test",
    "Tests",
)

VALID_EVENT_PATTERNS: frozenset[str] = frozenset({
    "notification",
    "ecst",
    "event_sourcing",
    "cqrs",
})

ACTUAL_TIME_FIELDS: frozenset[str] = frozenset({
    "effective_at",
    "actual_at",
    "valid_from",
    "valid_at",
    "as_of",
    "actual_date",
    "effective_date",
    "valid_time",
    "actual_start",
})

RECORD_TIME_FIELDS: frozenset[str] = frozenset({
    "recorded_at",
    "recorded_on",
    "system_time",
    "ingested_at",
    "logged_at",
    "record_date",
    "recorded_date",
    "record_start",
    "transaction_time",
})

QUERY_CLASS_SUFFIXES: tuple[str, ...] = (
    "QueryHandler",
    "QueryService",
    "ReadModel",
)

PROJECTION_CLASS_SUFFIXES: tuple[str, ...] = (
    "Projection",
    "Reducer",
    "Aggregate",
)

UNCONDITIONAL_WRITE_METHODS: frozenset[str] = frozenset({
    "save",
    "delete",
    "commit",
    "upsert",
    "bulk_save",
    "bulk_insert",
    "bulk_update",
    "insert_one",
    "insert_many",
    "update_one",
    "update_many",
    "delete_one",
    "delete_many",
    "replace_one",
    "put_item",
    "delete_item",
})

EVENT_EMIT_METHODS: frozenset[str] = frozenset({
    "publish",
    "emit",
    "dispatch",
    "append_event",
    "send_event",
})

DB_REPO_RECEIVER_TOKENS: frozenset[str] = frozenset({
    "db",
    "repo",
    "repository",
    "session",
    "store",
    "uow",
    "unit",
    "table",
    "collection",
    "dao",
    "cursor",
    "conn",
    "connection",
    "tx",
    "transaction",
    "orm",
    "storage",
    "ledger",
})

HTTP_MUTATION_METHODS: frozenset[str] = frozenset({
    "post",
    "put",
    "patch",
    "delete",
})

HTTP_RECEIVER_TOKENS: frozenset[str] = frozenset({
    "requests",
    "httpx",
    "http",
    "client",
    "api",
    "gateway",
    "session",
    "transport",
    "urllib",
})

SQL_EXECUTE_METHODS: frozenset[str] = frozenset({
    "execute",
    "executemany",
    "executescript",
})

IMPURE_WALL_CLOCK_CALLS: frozenset[str] = frozenset({
    "time.time",
    "time.time_ns",
    "time.monotonic",
    "time.monotonic_ns",
    "time.perf_counter",
    "time.sleep",
    "datetime.datetime.now",
    "datetime.datetime.utcnow",
    "datetime.datetime.today",
    "datetime.now",
    "datetime.utcnow",
    "datetime.today",
    "datetime.date.today",
    "date.today",
})

IMPURE_RANDOM_EXACT_CALLS: frozenset[str] = frozenset({
    "uuid.uuid4",
    "uuid.uuid1",
    "os.urandom",
})

IMPURE_RANDOM_PREFIXES: tuple[str, ...] = (
    "random.",
    "secrets.",
)

IMPURE_IO_EXACT_CALLS: frozenset[str] = frozenset({
    "urllib.request.urlopen",
    "urlopen",
    "os.system",
    "os.popen",
    "io.open",
    "codecs.open",
    "socket.create_connection",
    "socket.socket",
    "http.client.HTTPConnection",
    "http.client.HTTPSConnection",
})

IMPURE_IO_PREFIXES: tuple[str, ...] = (
    "requests.",
    "httpx.",
    "aiohttp.",
    "subprocess.",
)

IMPURE_ENV_CALLS: frozenset[str] = frozenset({
    "os.getenv",
    "os.environ.get",
    "os.environ.setdefault",
    "os.environ.pop",
})

HTTP_CLIENT_CTOR_TARGETS: frozenset[str] = frozenset({
    "requests.Session",
    "httpx.Client",
    "httpx.AsyncClient",
    "aiohttp.ClientSession",
    "urllib3.PoolManager",
    "urllib3.HTTPConnectionPool",
})

HTTP_CLIENT_REQUEST_METHODS: frozenset[str] = frozenset({
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "request",
})

HTTP_CLIENT_NET_TOKENS: frozenset[str] = frozenset({
    "http",
    "https",
    "api",
    "rest",
    "web",
    "external",
    "remote",
    "outbound",
    "aiohttp",
    "httpx",
    "requests",
    "urllib",
    "webhook",
})

HTTP_CLIENT_ROLE_TOKENS: frozenset[str] = frozenset({
    "client",
    "session",
    "conn",
    "connection",
    "transport",
    "gateway",
    "pool",
    "adapter",
    "caller",
    "fetcher",
    "sender",
})

PATH_IO_METHODS: frozenset[str] = frozenset({
    "read_text",
    "read_bytes",
    "write_text",
    "write_bytes",
})

SEMVER_RE = re.compile(r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$")
VERSION_SEGMENT_RE = re.compile(r"^v\d+$", re.IGNORECASE)
CAMEL_TOKEN_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+")
DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
QUERY_HANDLE_RE = re.compile(r"^handle_(?:[a-z0-9_]*_)?query(?:$|_)")
BITEMPORAL_CLASS_RE = re.compile(r"Bitemporal|HistoryRecord|TemporalRecord")
MUTATING_SQL_START_RE = re.compile(
    r"^\s*(?:INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE)\b",
    re.IGNORECASE,
)
MUTATING_SQL_CLAUSE_RE = re.compile(
    r"\b(?:"
    r"INSERT\s+INTO|"
    r"UPDATE\s+[A-Za-z0-9_.`\"\[\]]+\s+SET|"
    r"DELETE\s+FROM|"
    r"DROP\s+(?:TABLE|INDEX|VIEW|DATABASE|SCHEMA)|"
    r"ALTER\s+(?:TABLE|INDEX|VIEW|DATABASE|SCHEMA)|"
    r"CREATE\s+(?:TABLE|INDEX|VIEW|DATABASE|SCHEMA)|"
    r"TRUNCATE\s+TABLE|"
    r"REPLACE\s+INTO"
    r")\b",
    re.IGNORECASE,
)


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic event-architecture finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `EVT01` through `EVT06`.
        wall: The event-architecture invariant category associated with the
            finding.
        path: The portable relative POSIX path to the audited file.
        message: The human-readable description of the policy violation.
        instruction: The actionable remediation guidance for resolving the
            finding.
        span_start: Optional. The 1-based starting line number of the finding
            in the source file. Defaults to None.
        span_end: Optional. The 1-based ending line number of the finding in
            the source file. Defaults to None.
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
        """Converts the finding to the six-key JSON report dictionary.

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


class FatalCliError(Exception):
    """Signals a fail-closed exit-2 operational, catalog, or git error.

    Attributes:
        code: The machine-readable error code emitted in the failure payload.
        message: The human-readable summary of the fatal error.
        instruction: The actionable remediation step for the caller.
    """

    def __init__(self, code: str, message: str, instruction: str) -> None:
        """Creates a fatal CLI error with structured remediation metadata.

        Args:
            code: The machine-readable error identifier.
            message: The human-readable description of the failure.
            instruction: The remediation guidance for resolving the failure.
        """
        super().__init__(message)
        self.code = code
        self.message = message
        self.instruction = instruction


def _emit_fatal(
    code: str,
    message: str,
    instruction: str,
    as_json: bool,
) -> int:
    """Writes an exit-2 error payload as JSON (stdout) or text (stderr)."""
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


def _is_valid_schema_version(value: Any) -> bool:
    """Returns True for strict positive int (>= 1) or SemVer string (X.Y.Z)."""
    if _is_strict_int(value):
        return int(value) >= 1
    if isinstance(value, str):
        return bool(SEMVER_RE.match(value.strip()))
    return False


def _tokenize_piece(text: str) -> list[str]:
    """Splits a non-dotted identifier on _/- and CamelCase into lower tokens."""
    tokens: list[str] = []
    for chunk in re.split(r"[_-]+", text):
        if not chunk:
            continue
        found = CAMEL_TOKEN_RE.findall(chunk)
        if found:
            tokens.extend(tok.lower() for tok in found)
        else:
            tokens.append(chunk.lower())
    return tokens


def _find_trailing_imperative_verb(tokens: Sequence[str]) -> str | None:
    """Checks the final action token after stripping trailing Event/version tokens."""
    trimmed = list(tokens)
    while len(trimmed) > 1 and (
        trimmed[-1] == "event" or VERSION_SEGMENT_RE.match(trimmed[-1])
    ):
        trimmed.pop()
    if len(trimmed) >= 2 and trimmed[-1] in TRAILING_IMPERATIVE_ACTION_VERBS:
        return trimmed[-1]
    return None


def _find_imperative_event_verb(name: str) -> str | None:
    """Returns the offending imperative command verb token, or None if valid."""
    stripped = name.strip()
    if not stripped:
        return None
    if "." in stripped:
        segments = [seg for seg in stripped.split(".") if seg]
        if not segments:
            return None
        first_tokens = _tokenize_piece(segments[0])
        if first_tokens and first_tokens[0] in IMPERATIVE_COMMAND_VERBS:
            return first_tokens[0]
        non_ver_segments = list(segments)
        while len(non_ver_segments) > 1 and VERSION_SEGMENT_RE.match(
            non_ver_segments[-1]
        ):
            non_ver_segments.pop()
        if len(non_ver_segments) >= 2:
            action_tokens = _tokenize_piece(non_ver_segments[-1])
            if action_tokens and action_tokens[0] in IMPERATIVE_COMMAND_VERBS:
                return action_tokens[0]
            trailing = _find_trailing_imperative_verb(action_tokens)
            if trailing is not None:
                return trailing
        return None

    tokens = _tokenize_piece(stripped)
    if tokens and tokens[0] in IMPERATIVE_COMMAND_VERBS:
        return tokens[0]
    return _find_trailing_imperative_verb(tokens)


def _is_id_only_field(field_name: str) -> bool:
    """Returns True when a payload field name represents only an identifier."""
    stripped = field_name.strip()
    lower = stripped.lower()
    if lower == "id" or lower.endswith("_id"):
        return True
    if len(stripped) > 2 and stripped.endswith("Id"):
        return True
    return False


def _is_test_file(path: pathlib.Path) -> bool:
    """Returns True if filename matches Python test-module conventions."""
    name = path.name
    return name.endswith(".py") and (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )


def _has_skip_dir_component(rel_parts: Sequence[str]) -> bool:
    """Returns True if any directory component is in SKIP_DIRS."""
    return any(part in SKIP_DIRS for part in rel_parts[:-1])


def _is_in_test_dir(rel_parts: Sequence[str]) -> bool:
    """Returns True if any parent directory is named test or tests."""
    return any(part.lower() in ("test", "tests") for part in rel_parts[:-1])


def _display_path_for(
    fp: pathlib.Path,
    target: pathlib.Path,
) -> str:
    """Computes a portable relative POSIX path without leaking host paths."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
        if resolved.is_relative_to(target_res.parent):
            return resolved.relative_to(target_res.parent).as_posix()
        return resolved.name
    if resolved.is_relative_to(target_res):
        return resolved.relative_to(target_res).as_posix()
    return resolved.name


def _has_symlink_component_under(
    cand: pathlib.Path,
    anchor: pathlib.Path,
) -> bool:
    """Returns True if cand itself or a component beneath anchor is a symlink."""
    if cand.is_symlink():
        return True
    cand_abs = pathlib.Path(os.path.abspath(cand))
    anchor_abs = pathlib.Path(os.path.abspath(anchor))
    if not cand_abs.is_relative_to(anchor_abs):
        return False
    rel = cand_abs.relative_to(anchor_abs)
    acc = anchor_abs
    for part in rel.parts:
        acc = acc / part
        if acc.is_symlink():
            return True
    return False


def _discover_python_files(root: pathlib.Path) -> list[pathlib.Path]:
    """Discovers non-test .py files while skipping SKIP_DIRS and escapes."""
    root_res = root.resolve()
    if root_res.is_file():
        return [root_res] if root_res.suffix == ".py" else []

    found: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for dirpath, dirnames, filenames in os.walk(root_res, followlinks=False):
        base = pathlib.Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if dname in SKIP_DIRS or dname.lower() in ("test", "tests"):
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
            if not fname.endswith(".py"):
                continue
            cand = base / fname
            if _is_test_file(cand):
                continue
            try:
                resolved = cand.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_file():
                continue
            if not resolved.is_relative_to(root_res):
                continue
            rel_parts = resolved.relative_to(root_res).parts
            if _has_skip_dir_component(rel_parts) or _is_in_test_dir(rel_parts):
                continue
            if resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
    return found


def _load_json_strict(path: pathlib.Path, display_name: str) -> Any:
    """Reads and parses strict RFC-8259 JSON (BOM safe), failing closed with exit 2."""
    try:
        raw = path.read_text(encoding="utf-8")
        if raw.startswith("\ufeff"):
            raw = raw[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to read {display_name} as UTF-8: {err}",
            f"Ensure {display_name} is a readable UTF-8 JSON file.",
        ) from err
    try:
        return json.loads(raw, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "INVALID_JSON",
            f"Invalid JSON in {display_name}: {err}",
            f"Fix JSON syntax and remove non-finite constants in {display_name}.",
        ) from err


def _resolve_catalog_path(
    explicit_catalog: str | None,
    target: pathlib.Path,
    target_raw: pathlib.Path,
) -> tuple[pathlib.Path | None, str | None]:
    """Resolves explicit or auto-discovered event_catalog.json safely."""
    root_bound = target if target.is_dir() else target.parent
    raw_bound = target_raw if target.is_dir() else target_raw.parent

    if explicit_catalog is not None:
        raw = pathlib.Path(explicit_catalog)
        cand = raw
        if not raw.is_absolute() and not (raw.exists() or raw.is_symlink()):
            alt = root_bound / raw
            if alt.exists() or alt.is_symlink():
                cand = alt

        if not cand.exists() and not cand.is_symlink():
            raise FatalCliError(
                "PATH_NOT_FOUND",
                f"`--catalog` path does not exist: {explicit_catalog}",
                "Pass an existing event_catalog.json file path to --catalog.",
            )

        is_symlinked = _has_symlink_component_under(
            cand, raw_bound
        ) or _has_symlink_component_under(cand, root_bound)
        try:
            resolved = cand.resolve(strict=True)
        except OSError as err:
            if is_symlinked:
                raise FatalCliError(
                    "SYMLINK_ESCAPE",
                    (
                        f"`--catalog` symlink cannot be resolved safely: "
                        f"{cand.name}"
                    ),
                    "Replace broken or escaping symlinks with an in-repo catalog file.",
                ) from err
            raise FatalCliError(
                "PATH_NOT_FOUND",
                f"`--catalog` path could not be accessed: {cand.name}",
                "Pass a readable event_catalog.json file path to --catalog.",
            ) from err

        if is_symlinked and not resolved.is_relative_to(root_bound):
            raise FatalCliError(
                "SYMLINK_ESCAPE",
                (
                    f"`--catalog` symlink {cand.name!r} resolves outside the "
                    "audited root boundary."
                ),
                "Keep event_catalog.json strictly inside the audited root without escaping symlinks.",
            )

        if not resolved.is_file():
            raise FatalCliError(
                "INVALID_PATH",
                f"`--catalog` path is not a regular file: {cand.name}",
                "Pass a JSON file path (not a directory) to --catalog.",
            )
        return resolved, _display_path_for(resolved, target)

    if target.is_file() and target.suffix.lower() == ".json":
        return target, target.name

    if target.is_dir():
        auto = target / DEFAULT_CATALOG_NAME
        if auto.exists() or auto.is_symlink():
            try:
                resolved_auto = auto.resolve(strict=True)
            except OSError as err:
                raise FatalCliError(
                    "SYMLINK_ESCAPE" if auto.is_symlink() else "READ_ERROR",
                    f"Auto-discovered {DEFAULT_CATALOG_NAME} cannot be resolved: {err}",
                    f"Ensure {DEFAULT_CATALOG_NAME} is a valid readable file inside the target directory.",
                ) from err
            if not resolved_auto.is_relative_to(target):
                raise FatalCliError(
                    "SYMLINK_ESCAPE",
                    (
                        f"Auto-discovered {DEFAULT_CATALOG_NAME} symlink "
                        "resolves outside the audited target directory."
                    ),
                    f"Keep {DEFAULT_CATALOG_NAME} strictly inside the audited repository.",
                )
            if not resolved_auto.is_file():
                raise FatalCliError(
                    "INVALID_PATH",
                    f"Auto-discovered {DEFAULT_CATALOG_NAME} is not a regular file.",
                    f"Replace {DEFAULT_CATALOG_NAME} with a regular UTF-8 JSON file.",
                )
            return resolved_auto, DEFAULT_CATALOG_NAME

    return None, None


def _validate_catalog_structure(
    data: Any,
    display_path: str,
) -> tuple[list[str] | None, list[dict[str, Any]], list[dict[str, Any]]]:
    """Validates top-level event_catalog.json containers (exit 2 on schema corruption)."""
    if not isinstance(data, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Catalog {display_path} root must be a JSON object.",
            "Structure event_catalog.json as a JSON object with `events` and/or `temporal_models`.",
        )

    top_envelope: list[str] | None = None
    if "envelope_fields" in data:
        raw_env = data["envelope_fields"]
        if not isinstance(raw_env, list) or not all(
            isinstance(item, str) for item in raw_env
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Catalog {display_path} field `envelope_fields` must be a JSON array of strings.",
                "Set top-level `envelope_fields` to a list of immutable metadata field names.",
            )
        top_envelope = [item.strip() for item in raw_env if item.strip()]

    events: list[dict[str, Any]] = []
    if "events" in data:
        raw_events = data["events"]
        if not isinstance(raw_events, list):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Catalog {display_path} field `events` must be a JSON array.",
                "Define `events` as a JSON array of event contract objects.",
            )
        for idx, item in enumerate(raw_events):
            if not isinstance(item, dict):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Catalog {display_path} entry `events[{idx}]` must be a JSON object.",
                    "Represent every entry in `events` as a JSON object.",
                )
            events.append(item)

    temporal_models: list[dict[str, Any]] = []
    if "temporal_models" in data:
        raw_models = data["temporal_models"]
        if not isinstance(raw_models, list):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Catalog {display_path} field `temporal_models` must be a JSON array.",
                "Define `temporal_models` as a JSON array of temporal schema objects.",
            )
        for idx, item in enumerate(raw_models):
            if not isinstance(item, dict):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Catalog {display_path} entry `temporal_models[{idx}]` must be a JSON object.",
                    "Represent every entry in `temporal_models` as a JSON object.",
                )
            temporal_models.append(item)

    return top_envelope, events, temporal_models


def _audit_catalog(
    path: pathlib.Path,
    display_path: str,
) -> list[Finding]:
    """Audits event_catalog.json for EVT01, EVT02, EVT05, and EVT06."""
    data = _load_json_strict(path, display_path)
    top_envelope, events, temporal_models = _validate_catalog_structure(
        data, display_path
    )
    findings: list[Finding] = []

    if top_envelope is not None and not events:
        missing = [
            f for f in REQUIRED_ENVELOPE_FIELDS if f not in set(top_envelope)
        ]
        if missing:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="EVT01",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        "Top-level `envelope_fields` is missing required "
                        f"immutable metadata field(s): {', '.join(missing)}."
                    ),
                    instruction=(
                        "Add all five required immutable envelope fields "
                        "(event_id, event_type, schema_version, occurred_at, "
                        "correlation_id) to `envelope_fields`."
                    ),
                )
            )

    for idx, ev in enumerate(events):
        raw_name = ev.get("event_type")
        if isinstance(raw_name, str) and raw_name.strip():
            ev_label = f"'{raw_name.strip()}'"
        else:
            ev_label = f"events[{idx}]"

        # EVT01: Envelope metadata & schema_version.
        if "envelope_fields" in ev:
            raw_ev_env = ev["envelope_fields"]
            if not isinstance(raw_ev_env, list) or not all(
                isinstance(item, str) for item in raw_ev_env
            ):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="EVT01",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"Event {ev_label} field `envelope_fields` must "
                            "be a list of metadata field names."
                        ),
                        instruction=(
                            "Set `envelope_fields` to a list containing "
                            "event_id, event_type, schema_version, "
                            "occurred_at, and correlation_id."
                        ),
                    )
                )
                effective_env: set[str] | None = None
            else:
                effective_env = {
                    item.strip() for item in raw_ev_env if item.strip()
                }
        else:
            effective_env = set(top_envelope) if top_envelope is not None else set()

        if effective_env is not None:
            missing_env = [
                f for f in REQUIRED_ENVELOPE_FIELDS if f not in effective_env
            ]
            if missing_env:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="EVT01",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"Event {ev_label} envelope is missing required "
                            "immutable metadata field(s): "
                            f"{', '.join(missing_env)}."
                        ),
                        instruction=(
                            "Declare event_id, event_type, schema_version, "
                            "occurred_at, and correlation_id in top-level or "
                            "per-event `envelope_fields`."
                        ),
                    )
                )

        if "schema_version" not in ev or not _is_valid_schema_version(
            ev["schema_version"]
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="EVT01",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Event {ev_label} has missing or invalid "
                        f"`schema_version` ({ev.get('schema_version')!r}); "
                        "expected SemVer 'X.Y.Z' or integer >= 1."
                    ),
                    instruction=(
                        "Set `schema_version` to a strict SemVer string "
                        "(for example '1.0.0') or a positive integer >= 1."
                    ),
                )
            )

        # EVT02: Past-tense fact naming (no imperative command verbs).
        if not isinstance(raw_name, str) or not raw_name.strip():
            findings.append(
                Finding(
                    severity="ERROR",
                    code="EVT02",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Event entry events[{idx}] is missing a non-empty "
                        "string `event_type`."
                    ),
                    instruction=(
                        "Provide a past-tense domain fact name for "
                        "`event_type` (for example 'OrderPlaced' or 'order.placed')."
                    ),
                )
            )
        else:
            verb = _find_imperative_event_verb(raw_name)
            if verb is not None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="EVT02",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"Event {ev_label} uses imperative command verb "
                            f"{verb!r} instead of a past-tense domain fact."
                        ),
                        instruction=(
                            "Rename the event to a past-tense domain fact "
                            "(for example 'OrderCreated' or 'order.created') "
                            "or model it explicitly as a command."
                        ),
                    )
                )

        # EVT05: Event Notification vs. ECST contract discipline.
        pattern = ev.get("pattern")
        if not isinstance(pattern, str) or pattern not in VALID_EVENT_PATTERNS:
            findings.append(
                Finding(
                    severity="WARNING",
                    code="EVT05",
                    wall="W2-Parity",
                    path=display_path,
                    message=(
                        f"Event {ev_label} has missing or unrecognized "
                        f"`pattern` ({pattern!r}); valid patterns are "
                        "notification, ecst, event_sourcing, cqrs."
                    ),
                    instruction=(
                        "Classify the event explicitly as 'notification', "
                        "'ecst', 'event_sourcing', or 'cqrs' in event_catalog.json."
                    ),
                )
            )
        elif pattern == "ecst":
            raw_payload = ev.get("payload_fields")
            if not isinstance(raw_payload, list) or not all(
                isinstance(item, str) for item in raw_payload
            ):
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="EVT05",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"ECST event {ev_label} is missing a string list "
                            "`payload_fields` snapshot contract."
                        ),
                        instruction=(
                            "Declare at least two `payload_fields` on ECST "
                            "events including at least one non-ID state attribute "
                            "so consumers do not need source callbacks."
                        ),
                    )
                )
            else:
                cleaned = list(
                    dict.fromkeys(
                        item.strip() for item in raw_payload if item.strip()
                    )
                )
                has_state_attr = any(
                    not _is_id_only_field(field) for field in cleaned
                )
                if len(cleaned) < 2 or not has_state_attr:
                    findings.append(
                        Finding(
                            severity="WARNING",
                            code="EVT05",
                            wall="W2-Parity",
                            path=display_path,
                            message=(
                                f"ECST event {ev_label} carries insufficient "
                                f"state snapshot fields ({cleaned!r}); require "
                                ">= 2 fields with >= 1 non-*_id state attribute."
                            ),
                            instruction=(
                                "Include the changed state snapshot attributes "
                                "in `payload_fields` (at least 2 fields with "
                                "non-ID state), or reclassify as 'notification'."
                            ),
                        )
                    )
        elif pattern == "notification":
            cb = ev.get("callback_endpoint")
            src_api = ev.get("source_query_api")
            has_cb = isinstance(cb, str) and bool(cb.strip())
            has_src_api = isinstance(src_api, str) and bool(src_api.strip())
            if not (has_cb or has_src_api):
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="EVT05",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"Event Notification {ev_label} omits both "
                            "`callback_endpoint` and `source_query_api`."
                        ),
                        instruction=(
                            "Document an explicit `callback_endpoint` or "
                            "`source_query_api` for consumers querying details, "
                            "or switch to 'ecst' with state `payload_fields`."
                        ),
                    )
                )

    # EVT06: Bitemporal model schemas in catalog.
    for idx, tm in enumerate(temporal_models):
        raw_tm_name = tm.get("name")
        tm_label = (
            f"'{raw_tm_name.strip()}'"
            if isinstance(raw_tm_name, str) and raw_tm_name.strip()
            else f"temporal_models[{idx}]"
        )
        actual_field = tm.get("actual_time_field")
        record_field = tm.get("record_time_field")
        actual_ok = isinstance(actual_field, str) and bool(actual_field.strip())
        record_ok = isinstance(record_field, str) and bool(record_field.strip())

        if not actual_ok or not record_ok:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="EVT06",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Temporal model {tm_label} must declare non-empty "
                        "`actual_time_field` and `record_time_field`."
                    ),
                    instruction=(
                        "Separate actual/valid time (e.g. `effective_at`) and "
                        "record/transaction time (e.g. `recorded_at`) as "
                        "distinct fields on the temporal model."
                    ),
                )
            )
        elif actual_field.strip().lower() == record_field.strip().lower():
            findings.append(
                Finding(
                    severity="ERROR",
                    code="EVT06",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Temporal model {tm_label} conflates actual time and "
                        f"record time into the same field ({actual_field!r})."
                    ),
                    instruction=(
                        "Use two distinct fields for `actual_time_field` "
                        "(when a fact applied) and `record_time_field` "
                        "(when the system recorded it)."
                    ),
                )
            )

        if tm.get("append_only") is not True:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="EVT06",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Temporal model {tm_label} must enforce "
                        "`append_only: true` to preserve record history."
                    ),
                    instruction=(
                        "Set `append_only: true` and model retroactive "
                        "corrections by appending new versioned records."
                    ),
                )
            )

        if "mutable_overwrite" in tm and tm["mutable_overwrite"] is not False:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="EVT06",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Temporal model {tm_label} sets `mutable_overwrite` "
                        f"to {tm['mutable_overwrite']!r}; in-place overwrites "
                        "destroy audit record history."
                    ),
                    instruction=(
                        "Set `mutable_overwrite: false` (or omit it) and "
                        "append new bitemporal records instead of overwriting."
                    ),
                )
            )

    return findings


def _attr_chain(node: ast.expr) -> list[str] | None:
    """Extracts dotted attribute chain rooted at ast.Name, or None."""
    parts: list[str] = []
    cur: ast.expr = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return parts
    return None


def _collect_imports(stmts: Sequence[ast.stmt]) -> dict[str, str]:
    """Collects import aliases from a sequence of statements."""
    aliases: dict[str, str] = {}
    for stmt in stmts:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if alias.asname:
                    aliases[alias.asname] = alias.name
                else:
                    top = alias.name.split(".", 1)[0]
                    aliases[top] = top
        elif isinstance(stmt, ast.ImportFrom):
            if stmt.level != 0 or not stmt.module:
                continue
            for alias in stmt.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                aliases[local] = f"{stmt.module}.{alias.name}"
    return aliases


def _collect_nested_imports(node: ast.AST) -> dict[str, str]:
    """Collects imports inside a function body without entering nested defs."""
    aliases: dict[str, str] = {}
    stack: list[ast.AST] = list(reversed(getattr(node, "body", ())))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, (ast.Import, ast.ImportFrom)):
            aliases.update(_collect_imports([cur]))
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(cur))))
    return aliases


def _resolve_dotted(expr: ast.expr, aliases: dict[str, str]) -> str | None:
    """Resolves a dotted attribute chain against active import aliases."""
    parts = _attr_chain(expr)
    if not parts:
        return None
    resolved_head = aliases.get(parts[0])
    if resolved_head is None:
        return ".".join(parts)
    return ".".join([resolved_head, *parts[1:]])


def _extract_dataclass_decorator(
    cls: ast.ClassDef,
    aliases: dict[str, str],
) -> tuple[bool, bool, int]:
    """Returns (is_dataclass, is_frozen_true, decorator_lineno) for cls."""
    for dec in cls.decorator_list:
        if isinstance(dec, ast.Call):
            target = _resolve_dotted(dec.func, aliases)
            if target in ("dataclass", "dataclasses.dataclass"):
                frozen_true = False
                for kw in dec.keywords:
                    if (
                        kw.arg == "frozen"
                        and isinstance(kw.value, ast.Constant)
                        and kw.value.value is True
                    ):
                        frozen_true = True
                return True, frozen_true, dec.lineno
        else:
            target = _resolve_dotted(dec, aliases)
            if target in ("dataclass", "dataclasses.dataclass"):
                return True, False, dec.lineno
    return False, False, cls.lineno


def _extract_literal_constant(
    expr: ast.expr | None,
    aliases: dict[str, str] | None = None,
) -> Any:
    """Extracts a scalar literal (iterative: signed numerics & field(default=...))."""
    sign = 1
    saw_unary = False
    cur = expr
    active_aliases = aliases or {}
    while cur is not None:
        if isinstance(cur, ast.UnaryOp) and isinstance(
            cur.op, (ast.UAdd, ast.USub)
        ):
            if isinstance(cur.op, ast.USub):
                sign = -sign
            saw_unary = True
            cur = cur.operand
            continue
        if isinstance(cur, ast.Call) and not saw_unary:
            target = _resolve_dotted(cur.func, active_aliases)
            if target in ("field", "dataclasses.field"):
                default_expr: ast.expr | None = None
                for kw in cur.keywords:
                    if kw.arg == "default":
                        default_expr = kw.value
                        break
                cur = default_expr
                continue
            return None
        if isinstance(cur, ast.Constant):
            if saw_unary:
                if isinstance(cur.value, (int, float)) and not isinstance(
                    cur.value, bool
                ):
                    return cur.value if sign > 0 else -cur.value
                return None
            return cur.value
        return None
    return None


def _collect_direct_class_fields(
    cls: ast.ClassDef,
    aliases: dict[str, str] | None = None,
) -> tuple[set[str], dict[str, tuple[Any, int]]]:
    """Collects field names and literal defaults from class body and __init__."""
    fields: set[str] = set()
    literal_defaults: dict[str, tuple[Any, int]] = {}

    for stmt in cls.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            fname = stmt.target.id
            if not fname.startswith("__"):
                fields.add(fname)
                lit = _extract_literal_constant(stmt.value, aliases)
                if lit is not None:
                    literal_defaults[fname] = (lit, stmt.lineno)
        elif isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if not isinstance(tgt, ast.Name):
                    continue
                if tgt.id == "__slots__" and isinstance(
                    stmt.value, (ast.Tuple, ast.List, ast.Set)
                ):
                    for elt in stmt.value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(
                            elt.value, str
                        ):
                            fields.add(elt.value)
                elif not tgt.id.startswith("__"):
                    fields.add(tgt.id)
                    lit = _extract_literal_constant(stmt.value, aliases)
                    if lit is not None:
                        literal_defaults[tgt.id] = (lit, stmt.lineno)
        elif isinstance(
            stmt, (ast.FunctionDef, ast.AsyncFunctionDef)
        ) and stmt.name in ("__init__", "__new__"):
            # Inspect self.<attr> assignments in __init__ / __new__.
            self_name = (
                stmt.args.args[0].arg if stmt.args.args else "self"
            )
            param_defaults: dict[str, Any] = {}
            pos_args = list(stmt.args.posonlyargs) + list(stmt.args.args)
            if stmt.args.defaults:
                offset = len(pos_args) - len(stmt.args.defaults)
                for p_arg, p_def in zip(
                    pos_args[offset:], stmt.args.defaults
                ):
                    lit_def = _extract_literal_constant(p_def, aliases)
                    if lit_def is not None:
                        param_defaults[p_arg.arg] = lit_def
            for kw_arg, kw_def in zip(
                stmt.args.kwonlyargs, stmt.args.kw_defaults
            ):
                lit_def = _extract_literal_constant(kw_def, aliases)
                if lit_def is not None:
                    param_defaults[kw_arg.arg] = lit_def

            stack: list[ast.AST] = list(reversed(stmt.body))
            while stack:
                cur = stack.pop()
                if isinstance(
                    cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                ):
                    continue
                if isinstance(cur, ast.Assign):
                    for tgt in cur.targets:
                        if (
                            isinstance(tgt, ast.Attribute)
                            and isinstance(tgt.value, ast.Name)
                            and tgt.value.id == self_name
                        ):
                            fields.add(tgt.attr)
                            lit_val = _extract_literal_constant(
                                cur.value, aliases
                            )
                            if lit_val is not None:
                                literal_defaults[tgt.attr] = (
                                    lit_val,
                                    cur.lineno,
                                )
                            elif (
                                isinstance(cur.value, ast.Name)
                                and cur.value.id in param_defaults
                            ):
                                literal_defaults[tgt.attr] = (
                                    param_defaults[cur.value.id],
                                    cur.lineno,
                                )
                elif isinstance(cur, ast.AnnAssign):
                    tgt = cur.target
                    if (
                        isinstance(tgt, ast.Attribute)
                        and isinstance(tgt.value, ast.Name)
                        and tgt.value.id == self_name
                    ):
                        fields.add(tgt.attr)
                        lit_val = _extract_literal_constant(cur.value, aliases)
                        if lit_val is not None:
                            literal_defaults[tgt.attr] = (
                                lit_val,
                                cur.lineno,
                            )
                        elif (
                            isinstance(cur.value, ast.Name)
                            and cur.value.id in param_defaults
                        ):
                            literal_defaults[tgt.attr] = (
                                param_defaults[cur.value.id],
                                cur.lineno,
                            )
                stack.extend(reversed(list(ast.iter_child_nodes(cur))))

    return fields, literal_defaults


def _resolve_inherited_class_fields(
    cls: ast.ClassDef,
    class_index: dict[str, ast.ClassDef],
    aliases: dict[str, str] | None = None,
) -> tuple[set[str], dict[str, tuple[Any, int]]]:
    """Resolves fields across cls and any same-module base classes."""
    all_fields: set[str] = set()
    own_fields, own_defaults = _collect_direct_class_fields(cls, aliases)
    all_fields.update(own_fields)

    visited: set[str] = {cls.name}
    queue: list[ast.ClassDef] = [cls]
    while queue:
        cur = queue.pop(0)
        for base in cur.bases:
            base_name: str | None = None
            if isinstance(base, ast.Name):
                base_name = base.id
            elif isinstance(base, ast.Attribute):
                base_name = base.attr
            if base_name and base_name not in visited and base_name in class_index:
                visited.add(base_name)
                parent_cls = class_index[base_name]
                p_fields, _ = _collect_direct_class_fields(parent_cls, aliases)
                all_fields.update(p_fields)
                queue.append(parent_cls)

    return all_fields, own_defaults


def _is_envelope_class(cls_name: str) -> bool:
    """Returns True if cls_name represents an EventEnvelope data class."""
    if "EventEnvelope" not in cls_name:
        return False
    return not cls_name.endswith(ENVELOPE_HELPER_SUFFIXES)


def _is_domain_event_class(cls_name: str) -> bool:
    """Returns True if cls_name represents a concrete domain *Event class."""
    if cls_name in EXCLUDED_EVENT_INFRA_NAMES:
        return False
    if cls_name in ("AbstractEvent", "AbstractDomainEvent"):
        return False
    return cls_name.endswith("Event")


def _is_bitemporal_record_class(cls_name: str) -> bool:
    """Returns True if cls_name represents a bitemporal/temporal record."""
    if not BITEMPORAL_CLASS_RE.search(cls_name):
        return False
    return not cls_name.endswith(BITEMPORAL_NON_RECORD_SUFFIXES)


def _is_query_handler_function(
    func_name: str,
    enclosing_class: str | None,
) -> bool:
    """Returns True if function/method is a CQRS query handler or reader."""
    if func_name.startswith("get_or_create"):
        return False
    if enclosing_class and enclosing_class.endswith(QUERY_CLASS_SUFFIXES):
        if not func_name.startswith("_"):
            return True
    if func_name.startswith(("get_", "list_", "find_", "query_")):
        return True
    if QUERY_HANDLE_RE.match(func_name):
        return True
    return False


def _is_projection_function(
    func_name: str,
    enclosing_class: str | None,
) -> bool:
    """Returns True if function/method is an Event Sourcing projection/reducer."""
    if func_name in (
        "apply",
        "reduce",
        "project",
        "replay",
        "fold_events",
        "rebuild_state",
    ):
        return True
    if func_name.startswith((
        "apply_",
        "reduce_",
        "project_",
        "replay_",
        "fold_events_",
        "rebuild_state_",
    )):
        return True
    if enclosing_class and enclosing_class.endswith(PROJECTION_CLASS_SUFFIXES):
        if func_name.startswith(("on_", "when_")):
            return True
    return False


def _extract_sql_text(
    expr: ast.expr,
    local_strings: dict[str, str],
) -> str | None:
    """Extracts static SQL text fragments iteratively (1-hop var, f-string, +, %)."""
    fragments: list[str] = []
    stack: list[ast.expr] = [expr]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            if cur.value:
                fragments.append(cur.value)
            continue
        if isinstance(cur, ast.Name):
            resolved_str = local_strings.get(cur.id)
            if resolved_str:
                fragments.append(resolved_str)
            continue
        if isinstance(cur, ast.JoinedStr):
            parts: list[str] = []
            for val in cur.values:
                if isinstance(val, ast.Constant) and isinstance(val.value, str):
                    parts.append(val.value)
                else:
                    parts.append(" ? ")
            joined = "".join(parts)
            if joined:
                fragments.append(joined)
            continue
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            stack.append(cur.right)
            stack.append(cur.left)
            continue
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Mod):
            stack.append(cur.left)
            continue
        if (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Attribute)
            and cur.func.attr == "format"
        ):
            stack.append(cur.func.value)
            continue
        if isinstance(cur, ast.Call) and cur.args:
            is_text_wrapper = (
                isinstance(cur.func, ast.Name) and cur.func.id == "text"
            ) or (
                isinstance(cur.func, ast.Attribute) and cur.func.attr == "text"
            )
            if is_text_wrapper:
                stack.append(cur.args[0])
                continue
    combined = " ".join(fragments).strip()
    return combined or None


def _mask_sql_comments_and_literals(sql_text: str) -> str:
    """Masks SQL line/block comments and string literals preserving newlines."""
    out: list[str] = []
    idx = 0
    length = len(sql_text)
    while idx < length:
        ch = sql_text[idx]
        nxt = sql_text[idx + 1] if idx + 1 < length else ""

        # Line comment: -- ... \n
        if ch == "-" and nxt == "-":
            out.append(" ")
            out.append(" ")
            idx += 2
            while idx < length and sql_text[idx] != "\n":
                out.append(" ")
                idx += 1
            continue

        # Block comment: /* ... */
        if ch == "/" and nxt == "*":
            out.append(" ")
            out.append(" ")
            idx += 2
            while idx < length:
                if (
                    sql_text[idx] == "*"
                    and idx + 1 < length
                    and sql_text[idx + 1] == "/"
                ):
                    out.append(" ")
                    out.append(" ")
                    idx += 2
                    break
                out.append("\n" if sql_text[idx] == "\n" else " ")
                idx += 1
            continue

        # Single-quoted SQL string literal: '...' (with '' escape)
        if ch == "'":
            out.append(" ")
            idx += 1
            while idx < length:
                if sql_text[idx] == "'":
                    out.append(" ")
                    idx += 1
                    if idx < length and sql_text[idx] == "'":
                        out.append(" ")
                        idx += 1
                        continue
                    break
                out.append("\n" if sql_text[idx] == "\n" else " ")
                idx += 1
            continue

        # Dollar-quoted SQL string literal: $$...$$
        if ch == "$" and nxt == "$":
            out.append(" ")
            out.append(" ")
            idx += 2
            while idx < length:
                if (
                    sql_text[idx] == "$"
                    and idx + 1 < length
                    and sql_text[idx + 1] == "$"
                ):
                    out.append(" ")
                    out.append(" ")
                    idx += 2
                    break
                out.append("\n" if sql_text[idx] == "\n" else " ")
                idx += 1
            continue

        out.append(ch)
        idx += 1
    return "".join(out)


def _is_mutating_sql(sql_text: str) -> bool:
    """Returns True if sql_text performs a write or DDL mutation."""
    masked = _mask_sql_comments_and_literals(sql_text)
    return bool(
        MUTATING_SQL_START_RE.search(masked)
        or MUTATING_SQL_CLAUSE_RE.search(masked)
    )


def _is_python_list_insert_call(call: ast.Call) -> bool:
    """Returns True for 2-arg positional (index, value) Python list.insert calls."""
    if len(call.args) != 2 or call.keywords:
        return False
    first = call.args[0]
    if isinstance(first, (ast.Dict, ast.List, ast.Set, ast.Tuple)):
        return False
    if isinstance(first, ast.Constant) and isinstance(
        first.value, (str, bytes)
    ):
        return False
    return True


def _is_http_client_receiver(
    recv: ast.expr,
    local_dicts: set[str],
    local_http_clients: set[str],
) -> bool:
    """Returns True when recv identifies an outbound HTTP/API client object."""
    if isinstance(recv, ast.Name):
        if recv.id in local_dicts:
            return False
        if recv.id in local_http_clients:
            return True
    chain = _attr_chain(recv)
    if not chain:
        return False
    tail_tokens = set(_tokenize_piece(chain[-1]))
    if tail_tokens == {"http"}:
        return True
    if bool(tail_tokens & HTTP_CLIENT_NET_TOKENS) and bool(
        tail_tokens & HTTP_CLIENT_ROLE_TOKENS
    ):
        return True
    return False


def _receiver_tokens(expr: ast.expr) -> set[str]:
    """Extracts lowercase tokens from a call receiver expression."""
    chain = _attr_chain(expr)
    if not chain:
        return set()
    tail = chain[-1]
    tokens = set(_tokenize_piece(tail))
    if len(chain) >= 2 and chain[0] != "self":
        tokens.update(_tokenize_piece(chain[0]))
    elif len(chain) >= 3 and chain[0] == "self":
        tokens.update(_tokenize_piece(chain[1]))
    return tokens


def _collect_local_bindings_for_func(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: dict[str, str] | None = None,
) -> tuple[
    dict[str, str],
    set[str],
    set[str],
    set[str],
    set[str],
    set[str],
    set[str],
]:
    """Collects local strings, pure collection vars, path/HTTP vars, and bound names."""
    local_strings: dict[str, str] = {}
    local_lists: set[str] = set()
    local_dicts: set[str] = set()
    local_sets: set[str] = set()
    local_paths: set[str] = set()
    local_http_clients: set[str] = set()
    bound_names: set[str] = set()
    active_aliases = aliases or {}

    args = func.args
    for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
        bound_names.add(arg.arg)
    if args.vararg:
        bound_names.add(args.vararg.arg)
    if args.kwarg:
        bound_names.add(args.kwarg.arg)

    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            bound_names.add(cur.name)
            continue
        if isinstance(cur, (ast.With, ast.AsyncWith)):
            for item in cur.items:
                if isinstance(item.optional_vars, ast.Name):
                    bound_names.add(item.optional_vars.id)
                    ctx = item.context_expr
                    if (
                        isinstance(ctx, ast.Call)
                        and _resolve_dotted(ctx.func, active_aliases)
                        in HTTP_CLIENT_CTOR_TARGETS
                    ):
                        local_http_clients.add(item.optional_vars.id)
        elif isinstance(cur, ast.Assign):
            val = cur.value
            extracted = _extract_sql_text(val, local_strings)
            resolved_ctor = (
                _resolve_dotted(val.func, active_aliases)
                if isinstance(val, ast.Call)
                else None
            )
            is_path_ctor = resolved_ctor in ("pathlib.Path", "Path")
            is_http_ctor = resolved_ctor in HTTP_CLIENT_CTOR_TARGETS
            for tgt in cur.targets:
                if isinstance(tgt, ast.Name):
                    bound_names.add(tgt.id)
                    if extracted is not None:
                        local_strings[tgt.id] = extracted
                    if is_path_ctor:
                        local_paths.add(tgt.id)
                    if is_http_ctor:
                        local_http_clients.add(tgt.id)
                    if isinstance(val, (ast.List, ast.ListComp)) or (
                        isinstance(val, ast.Call)
                        and isinstance(val.func, ast.Name)
                        and val.func.id == "list"
                    ):
                        local_lists.add(tgt.id)
                    elif isinstance(val, (ast.Dict, ast.DictComp)) or (
                        isinstance(val, ast.Call)
                        and isinstance(val.func, ast.Name)
                        and val.func.id == "dict"
                    ):
                        local_dicts.add(tgt.id)
                    elif isinstance(val, (ast.Set, ast.SetComp)) or (
                        isinstance(val, ast.Call)
                        and isinstance(val.func, ast.Name)
                        and val.func.id == "set"
                    ):
                        local_sets.add(tgt.id)
        elif isinstance(cur, ast.AnnAssign) and isinstance(cur.target, ast.Name):
            bound_names.add(cur.target.id)
            if cur.value is not None:
                extracted = _extract_sql_text(cur.value, local_strings)
                if extracted is not None:
                    local_strings[cur.target.id] = extracted
                resolved_ctor = (
                    _resolve_dotted(cur.value.func, active_aliases)
                    if isinstance(cur.value, ast.Call)
                    else None
                )
                if resolved_ctor in ("pathlib.Path", "Path"):
                    local_paths.add(cur.target.id)
                if resolved_ctor in HTTP_CLIENT_CTOR_TARGETS:
                    local_http_clients.add(cur.target.id)
                if isinstance(cur.value, (ast.List, ast.ListComp)):
                    local_lists.add(cur.target.id)
                elif isinstance(cur.value, (ast.Dict, ast.DictComp)):
                    local_dicts.add(cur.target.id)
                elif isinstance(cur.value, (ast.Set, ast.SetComp)):
                    local_sets.add(cur.target.id)
        stack.extend(reversed(list(ast.iter_child_nodes(cur))))

    return (
        local_strings,
        local_lists,
        local_dicts,
        local_sets,
        local_paths,
        local_http_clients,
        bound_names,
    )


def _iter_func_nodes(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[list[ast.Call], list[ast.Subscript]]:
    """Iterates ast.Call and ast.Subscript nodes inside func (excluding nested defs)."""
    calls: list[ast.Call] = []
    subscripts: list[ast.Subscript] = []
    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, ast.Call):
            calls.append(cur)
        elif isinstance(cur, ast.Subscript):
            subscripts.append(cur)
        stack.extend(reversed(list(ast.iter_child_nodes(cur))))
    return calls, subscripts


def _audit_query_handler_evt03(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    enclosing_class: str | None,
    aliases: dict[str, str],
    rel_path: str,
) -> list[Finding]:
    """Audits one CQRS query handler for write mutations / emissions (EVT03)."""
    findings: list[Finding] = []
    local_aliases = dict(aliases)
    local_aliases.update(_collect_nested_imports(func))
    (
        local_strings,
        local_lists,
        local_dicts,
        local_sets,
        _local_paths,
        local_http_clients,
        _bound,
    ) = _collect_local_bindings_for_func(func, local_aliases)

    qual_name = (
        f"{enclosing_class}.{func.name}" if enclosing_class else func.name
    )
    instruction = (
        "Keep CQRS query handlers strictly read-only: remove state mutations, "
        "SQL writes, and event emissions, or move them into a dedicated "
        "Command handler."
    )

    calls, _subscripts = _iter_func_nodes(func)
    for call in calls:
        span_start = call.lineno
        span_end = call.end_lineno or call.lineno
        loc = f"{rel_path}:{span_start}"

        resolved = _resolve_dotted(call.func, local_aliases)
        if isinstance(call.func, ast.Attribute):
            method = call.func.attr
            recv = call.func.value
            recv_name = recv.id if isinstance(recv, ast.Name) else None
            recv_toks = _receiver_tokens(recv)

            # 1. Mutating SQL in .execute(...) / .executemany(...) / .executescript(...)
            if method in SQL_EXECUTE_METHODS:
                sql_expr: ast.expr | None = call.args[0] if call.args else None
                if sql_expr is None:
                    for kw in call.keywords:
                        if kw.arg in ("sql", "query", "statement"):
                            sql_expr = kw.value
                            break
                if sql_expr is not None:
                    sql_text = _extract_sql_text(sql_expr, local_strings)
                    if sql_text and _is_mutating_sql(sql_text):
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="EVT03",
                                wall="W3-MonolithLifecycle",
                                path=loc,
                                message=(
                                    f"Query handler `{qual_name}` executes "
                                    "mutating SQL via `.execute(...)`."
                                ),
                                instruction=instruction,
                                span_start=span_start,
                                span_end=span_end,
                            )
                        )
                        continue

            # 2. Event emission methods.
            if method in EVENT_EMIT_METHODS:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="EVT03",
                        wall="W3-MonolithLifecycle",
                        path=loc,
                        message=(
                            f"Query handler `{qual_name}` emits/publishes an "
                            f"event via `.{method}(...)`."
                        ),
                        instruction=instruction,
                        span_start=span_start,
                        span_end=span_end,
                    )
                )
                continue

            # 3. Unconditional repo/DB write calls.
            if method in UNCONDITIONAL_WRITE_METHODS:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="EVT03",
                        wall="W3-MonolithLifecycle",
                        path=loc,
                        message=(
                            f"Query handler `{qual_name}` performs a write "
                            f"mutation via `.{method}(...)`."
                        ),
                        instruction=instruction,
                        span_start=span_start,
                        span_end=span_end,
                    )
                )
                continue

            # 4. `.insert(...)` on DB/repo receivers or non-list-index shapes.
            if method == "insert":
                is_db_recv = bool(recv_toks & DB_REPO_RECEIVER_TOKENS)
                if recv_name not in local_lists and (
                    is_db_recv or not _is_python_list_insert_call(call)
                ):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="EVT03",
                            wall="W3-MonolithLifecycle",
                            path=loc,
                            message=(
                                f"Query handler `{qual_name}` performs a write "
                                "mutation via `.insert(...)`."
                            ),
                            instruction=instruction,
                            span_start=span_start,
                            span_end=span_end,
                        )
                    )
                    continue

            # 5. `.update(...)` / `.add(...)` on DB/repo/session/store/uow/table/collection receivers.
            if method in ("update", "add"):
                if (
                    recv_name not in local_dicts
                    and recv_name not in local_sets
                    and bool(recv_toks & DB_REPO_RECEIVER_TOKENS)
                ):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="EVT03",
                            wall="W3-MonolithLifecycle",
                            path=loc,
                            message=(
                                f"Query handler `{qual_name}` mutates storage "
                                f"via `.{method}(...)` on a DB/repository receiver."
                            ),
                            instruction=instruction,
                            span_start=span_start,
                            span_end=span_end,
                        )
                    )
                    continue

            # 6. Mutating HTTP calls (post/put/patch/delete or .request("POST", ...)).
            if method in HTTP_MUTATION_METHODS or method == "request":
                is_http_lib = bool(
                    resolved
                    and (
                        resolved.startswith("requests.")
                        or resolved.startswith("httpx.")
                        or resolved.startswith("aiohttp.")
                    )
                )
                is_http_recv = bool(
                    recv_toks & HTTP_RECEIVER_TOKENS
                ) or _is_http_client_receiver(
                    recv, local_dicts, local_http_clients
                )
                if is_http_lib or is_http_recv:
                    if method in HTTP_MUTATION_METHODS:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="EVT03",
                                wall="W3-MonolithLifecycle",
                                path=loc,
                                message=(
                                    f"Query handler `{qual_name}` performs a "
                                    f"mutating HTTP `.{method}(...)` call."
                                ),
                                instruction=instruction,
                                span_start=span_start,
                                span_end=span_end,
                            )
                        )
                        continue
                    verb_expr: ast.expr | None = (
                        call.args[0] if call.args else None
                    )
                    if verb_expr is None:
                        for kw in call.keywords:
                            if kw.arg == "method":
                                verb_expr = kw.value
                                break
                    verb_val = _extract_literal_constant(
                        verb_expr, local_aliases
                    )
                    if (
                        isinstance(verb_val, str)
                        and verb_val.strip().lower() in HTTP_MUTATION_METHODS
                    ):
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="EVT03",
                                wall="W3-MonolithLifecycle",
                                path=loc,
                                message=(
                                    f"Query handler `{qual_name}` performs a "
                                    f"mutating HTTP `.request({verb_val!r}, ...)` call."
                                ),
                                instruction=instruction,
                                span_start=span_start,
                                span_end=span_end,
                            )
                        )
                        continue

        elif isinstance(call.func, ast.Name):
            if call.func.id in EVENT_EMIT_METHODS:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="EVT03",
                        wall="W3-MonolithLifecycle",
                        path=loc,
                        message=(
                            f"Query handler `{qual_name}` emits an event via "
                            f"`{call.func.id}(...)`."
                        ),
                        instruction=instruction,
                        span_start=span_start,
                        span_end=span_end,
                    )
                )
            elif resolved and any(
                resolved == f"{pkg}.{verb}"
                for pkg in ("requests", "httpx", "aiohttp")
                for verb in HTTP_MUTATION_METHODS
            ):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="EVT03",
                        wall="W3-MonolithLifecycle",
                        path=loc,
                        message=(
                            f"Query handler `{qual_name}` performs a mutating "
                            f"HTTP call `{resolved}(...)`."
                        ),
                        instruction=instruction,
                        span_start=span_start,
                        span_end=span_end,
                    )
                )
            elif resolved in (
                "requests.request",
                "httpx.request",
                "aiohttp.request",
            ):
                verb_expr = call.args[0] if call.args else None
                if verb_expr is None:
                    for kw in call.keywords:
                        if kw.arg == "method":
                            verb_expr = kw.value
                            break
                verb_val = _extract_literal_constant(verb_expr, local_aliases)
                if (
                    isinstance(verb_val, str)
                    and verb_val.strip().lower() in HTTP_MUTATION_METHODS
                ):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="EVT03",
                            wall="W3-MonolithLifecycle",
                            path=loc,
                            message=(
                                f"Query handler `{qual_name}` performs a "
                                f"mutating HTTP call `{resolved}({verb_val!r}, ...)`."
                            ),
                            instruction=instruction,
                            span_start=span_start,
                            span_end=span_end,
                        )
                    )

    return findings


def _classify_impure_call(
    call: ast.Call,
    aliases: dict[str, str],
    bound_names: set[str],
    local_paths: set[str],
    local_dicts: set[str],
    local_http_clients: set[str],
) -> tuple[str, str] | None:
    """Returns (category, call_label) if call is impure for replay, else None."""
    resolved = _resolve_dotted(call.func, aliases)

    # Builtin open(...) when not shadowed locally.
    if isinstance(call.func, ast.Name) and call.func.id == "open":
        if "open" not in bound_names and "open" not in aliases:
            return "outbound I/O", "open(...)"

    if resolved is not None:
        if resolved in IMPURE_WALL_CLOCK_CALLS:
            return "wall-clock time", f"{resolved}(...)"
        if resolved in IMPURE_RANDOM_EXACT_CALLS or any(
            resolved.startswith(pref) for pref in IMPURE_RANDOM_PREFIXES
        ):
            return "non-deterministic randomness", f"{resolved}(...)"
        if resolved in IMPURE_ENV_CALLS:
            return "environment state", f"{resolved}(...)"
        if resolved in IMPURE_IO_EXACT_CALLS or any(
            resolved.startswith(pref) for pref in IMPURE_IO_PREFIXES
        ):
            return "outbound I/O", f"{resolved}(...)"

    if isinstance(call.func, ast.Attribute):
        method = call.func.attr
        if method in PATH_IO_METHODS:
            return "filesystem I/O", f".{method}(...)"
        if method == "open":
            if isinstance(call.func.value, ast.Name) and (
                call.func.value.id in local_paths
            ):
                return "filesystem I/O", "Path.open(...)"
            recv_resolved = _resolve_dotted(call.func.value, aliases)
            if recv_resolved in ("pathlib.Path", "Path") or (
                isinstance(call.func.value, ast.Call)
                and _resolve_dotted(call.func.value.func, aliases)
                in ("pathlib.Path", "Path")
            ):
                return "filesystem I/O", "Path.open(...)"
            recv_toks = _receiver_tokens(call.func.value)
            if recv_toks & {"path", "file", "filepath", "fpath"}:
                return "filesystem I/O", ".open(...)"
        if method in HTTP_CLIENT_REQUEST_METHODS and _is_http_client_receiver(
            call.func.value, local_dicts, local_http_clients
        ):
            return "outbound HTTP I/O", f".{method}(...)"

    return None


def _audit_projection_evt04(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    enclosing_class: str | None,
    aliases: dict[str, str],
    rel_path: str,
) -> list[Finding]:
    """Audits one Event Sourcing projection/reducer for replay impurity (EVT04)."""
    findings: list[Finding] = []
    local_aliases = dict(aliases)
    local_aliases.update(_collect_nested_imports(func))
    (
        _local_strings,
        _local_lists,
        local_dicts,
        _local_sets,
        local_paths,
        local_http_clients,
        bound_names,
    ) = _collect_local_bindings_for_func(func, local_aliases)

    qual_name = (
        f"{enclosing_class}.{func.name}" if enclosing_class else func.name
    )
    instruction = (
        "Keep Event Sourcing projections and reducers deterministic and pure: "
        "derive timestamps, configuration, and IDs from immutable event fields "
        "and move outbound I/O to asynchronous reaction handlers outside replay."
    )

    calls, subscripts = _iter_func_nodes(func)
    for call in calls:
        impure = _classify_impure_call(
            call,
            local_aliases,
            bound_names,
            local_paths,
            local_dicts,
            local_http_clients,
        )
        if impure is None:
            continue
        category, label = impure
        span_start = call.lineno
        span_end = call.end_lineno or call.lineno
        findings.append(
            Finding(
                severity="ERROR",
                code="EVT04",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:{span_start}",
                message=(
                    f"Projection/reducer `{qual_name}` calls impure "
                    f"{category} `{label}` during event replay."
                ),
                instruction=instruction,
                span_start=span_start,
                span_end=span_end,
            )
        )

    for sub in subscripts:
        resolved_val = _resolve_dotted(sub.value, local_aliases)
        if resolved_val == "os.environ":
            span_start = sub.lineno
            span_end = sub.end_lineno or sub.lineno
            findings.append(
                Finding(
                    severity="ERROR",
                    code="EVT04",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{span_start}",
                    message=(
                        f"Projection/reducer `{qual_name}` reads impure "
                        "environment state `os.environ[...]` during event replay."
                    ),
                    instruction=instruction,
                    span_start=span_start,
                    span_end=span_end,
                )
            )
    return findings


def _audit_python_module(
    tree: ast.Module,
    rel_path: str,
) -> list[Finding]:
    """Audits one non-test Python module for EVT01, EVT02, EVT03, EVT04, EVT06."""
    findings: list[Finding] = []
    module_aliases = _collect_imports(tree.body)

    # Index all classes defined in this module for single-module inheritance.
    class_index: dict[str, ast.ClassDef] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name not in class_index:
            class_index[node.name] = node

    work_stack: list[
        tuple[Sequence[ast.stmt], str | None, dict[str, str]]
    ] = [(tree.body, None, module_aliases)]

    while work_stack:
        stmts, enclosing_class, active_aliases = work_stack.pop()
        child_frames: list[
            tuple[Sequence[ast.stmt], str | None, dict[str, str]]
        ] = []
        for stmt in stmts:
            if isinstance(stmt, ast.ClassDef):
                cls = stmt
                span_start = cls.lineno
                span_end = cls.end_lineno or cls.lineno
                cls_loc = f"{rel_path}:{span_start}"
                fields, defaults = _resolve_inherited_class_fields(
                    cls, class_index, active_aliases
                )
                is_dc, is_frozen, dec_lineno = _extract_dataclass_decorator(
                    cls, active_aliases
                )

                # EVT01 (AST): *EventEnvelope classes.
                if _is_envelope_class(cls.name):
                    missing = [
                        f for f in REQUIRED_ENVELOPE_FIELDS if f not in fields
                    ]
                    if missing:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="EVT01",
                                wall="W1-Contract",
                                path=cls_loc,
                                message=(
                                    f"Envelope class `{cls.name}` is missing "
                                    "required immutable metadata field(s): "
                                    f"{', '.join(missing)}."
                                ),
                                instruction=(
                                    "Define event_id, event_type, "
                                    "schema_version, occurred_at, and "
                                    f"correlation_id on `{cls.name}`."
                                ),
                                span_start=span_start,
                                span_end=span_end,
                            )
                        )
                    if "schema_version" in defaults:
                        sv_val, sv_line = defaults["schema_version"]
                        if not _is_valid_schema_version(sv_val):
                            findings.append(
                                Finding(
                                    severity="ERROR",
                                    code="EVT01",
                                    wall="W1-Contract",
                                    path=f"{rel_path}:{sv_line}",
                                    message=(
                                        f"Envelope class `{cls.name}` defines "
                                        f"invalid default `schema_version` "
                                        f"({sv_val!r})."
                                    ),
                                    instruction=(
                                        "Set `schema_version` to a valid "
                                        "SemVer string ('X.Y.Z') or integer >= 1."
                                    ),
                                    span_start=sv_line,
                                    span_end=sv_line,
                                )
                            )

                # EVT02 (AST): Domain *Event naming and frozen dataclass check.
                if _is_domain_event_class(cls.name):
                    verb = _find_imperative_event_verb(cls.name)
                    if verb is not None:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="EVT02",
                                wall="W1-Contract",
                                path=cls_loc,
                                message=(
                                    f"Domain event class `{cls.name}` uses "
                                    f"imperative command verb {verb!r} "
                                    "instead of a past-tense fact."
                                ),
                                instruction=(
                                    f"Rename `{cls.name}` to a past-tense "
                                    "domain fact (e.g., `OrderCreatedEvent`) "
                                    "or model it as an explicit command."
                                ),
                                span_start=span_start,
                                span_end=span_end,
                            )
                        )
                    if is_dc and not is_frozen:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="EVT02",
                                wall="W1-Contract",
                                path=f"{rel_path}:{dec_lineno}",
                                message=(
                                    f"Domain event dataclass `{cls.name}` is "
                                    "mutable (missing `frozen=True`)."
                                ),
                                instruction=(
                                    f"Annotate `{cls.name}` with "
                                    "`@dataclass(frozen=True)` so domain "
                                    "event source data remains immutable."
                                ),
                                span_start=dec_lineno,
                                span_end=span_end,
                            )
                        )

                # EVT06 (AST): Bitemporal/temporal record classes.
                if _is_bitemporal_record_class(cls.name):
                    lower_fields = {f.lower() for f in fields}
                    has_actual = bool(lower_fields & ACTUAL_TIME_FIELDS)
                    has_record = bool(lower_fields & RECORD_TIME_FIELDS)
                    if not has_actual or not has_record:
                        missing_dims: list[str] = []
                        if not has_actual:
                            missing_dims.append(
                                "actual/valid time (e.g. `effective_at`)"
                            )
                        if not has_record:
                            missing_dims.append(
                                "record/transaction time (e.g. `recorded_at`)"
                            )
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="EVT06",
                                wall="W1-Contract",
                                path=cls_loc,
                                message=(
                                    f"Bitemporal record class `{cls.name}` is "
                                    "missing distinct "
                                    f"{' and '.join(missing_dims)}."
                                ),
                                instruction=(
                                    f"Declare both an actual-time field "
                                    "(such as `effective_at` or `valid_from`) "
                                    "and a record-time field (such as "
                                    f"`recorded_at`) on `{cls.name}`."
                                ),
                                span_start=span_start,
                                span_end=span_end,
                            )
                        )
                    if is_dc and not is_frozen:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="EVT06",
                                wall="W1-Contract",
                                path=f"{rel_path}:{dec_lineno}",
                                message=(
                                    f"Bitemporal record dataclass `{cls.name}` "
                                    "is mutable (missing `frozen=True`)."
                                ),
                                instruction=(
                                    f"Annotate `{cls.name}` with "
                                    "`@dataclass(frozen=True)` so historical "
                                    "bitemporal records stay append-only."
                                ),
                                span_start=dec_lineno,
                                span_end=span_end,
                            )
                        )

                child_frames.append((cls.body, cls.name, active_aliases))

            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if _is_query_handler_function(stmt.name, enclosing_class):
                    findings.extend(
                        _audit_query_handler_evt03(
                            stmt, enclosing_class, active_aliases, rel_path
                        )
                    )
                if _is_projection_function(stmt.name, enclosing_class):
                    findings.extend(
                        _audit_projection_evt04(
                            stmt, enclosing_class, active_aliases, rel_path
                        )
                    )
                # Inspect nested definitions within the function body iteratively.
                nested_aliases = dict(active_aliases)
                nested_aliases.update(_collect_nested_imports(stmt))
                child_frames.append((stmt.body, None, nested_aliases))

        for frame in reversed(child_frames):
            work_stack.append(frame)

    return findings


def _parse_python_file(
    fp: pathlib.Path,
    rel_path: str,
) -> ast.Module:
    """Reads and parses a Python file as UTF-8 (BOM safe), raising exit 2 on error."""
    try:
        raw_bytes = fp.read_bytes()
        source = raw_bytes.decode("utf-8")
        if source.startswith("\ufeff"):
            source = source[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read {rel_path} as valid UTF-8: {err}",
            f"Ensure {rel_path} is readable UTF-8 Python source code.",
        ) from err
    try:
        return ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "SYNTAX_ERROR",
            f"Could not parse Python syntax in {rel_path}: {err}",
            f"Fix Python syntax errors in {rel_path} before re-running.",
        ) from err


def _unescape_git_path(raw: str) -> str:
    """Unescapes a C-quoted git path (when git quotes paths with \" or \\)."""
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        inner = raw[1:-1]
        out = bytearray()
        idx = 0
        length = len(inner)
        escape_map = {
            "a": 0x07,
            "b": 0x08,
            "f": 0x0C,
            "n": 0x0A,
            "r": 0x0D,
            "t": 0x09,
            "v": 0x0B,
            "\\": 0x5C,
            '"': 0x22,
        }
        while idx < length:
            ch = inner[idx]
            if ch == "\\" and idx + 1 < length:
                nxt = inner[idx + 1]
                if nxt in escape_map:
                    out.append(escape_map[nxt])
                    idx += 2
                    continue
                if (
                    idx + 3 < length
                    and all(c in "01234567" for c in inner[idx + 1 : idx + 4])
                ):
                    out.append(int(inner[idx + 1 : idx + 4], 8))
                    idx += 4
                    continue
            out.extend(ch.encode("utf-8"))
            idx += 1
        return out.decode("utf-8", errors="replace")
    return raw


def _run_git(
    cwd: pathlib.Path,
    git_args: Sequence[str],
) -> subprocess.CompletedProcess[str]:
    """Runs read-only git command with core.quotepath=false (never shell=True)."""
    cmd = ["git", "-C", str(cwd), "-c", "core.quotepath=false", *git_args]
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as err:
        raise FatalCliError(
            "GIT_DIFF_ERROR",
            f"Failed to invoke git: {err}",
            "Ensure git is installed or pass --changed-files explicitly.",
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
            match = DIFF_HUNK_RE.match(line)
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
    """Collects tracked+untracked diff maps for audited roots (fail-closed)."""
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
                    "Run inside a git working tree, omit --diff-only, or "
                    "pass --changed-files <csv>."
                ),
            )
        groot = pathlib.Path(top_proc.stdout.strip()).resolve()
        if groot not in seen_git_roots:
            seen_git_roots.add(groot)
            git_roots.append(groot)

    combined: dict[pathlib.Path, set[int] | None] = {}
    for groot in git_roots:
        ref_proc = _run_git(
            groot,
            ["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"],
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
                        "Pass a valid commit or branch to --base-ref or "
                        "specify --changed-files explicitly."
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
            [
                "ls-files",
                "--others",
                "--exclude-standard",
                "--full-name",
                "--",
                ".",
            ],
        )
        if untracked_proc.returncode == 0:
            for raw_rel in untracked_proc.stdout.splitlines():
                if not raw_rel:
                    continue
                rel = _unescape_git_path(raw_rel)
                fp = (groot / rel).resolve()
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
    """Resolves --changed-files CSV strictly within audited roots."""
    items = [raw.strip() for raw in csv_value.split(",") if raw.strip()]
    if not items:
        raise FatalCliError(
            "INVALID_CHANGED_FILES",
            "`--changed-files` must contain at least one existing file path.",
            "Pass one or more comma-separated file paths inside <path> or omit --changed-files.",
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
                "Ensure every path in --changed-files exists inside <path>.",
            )

        if not any(_is_within_root(matched, root) for root in roots):
            raise FatalCliError(
                "INVALID_CHANGED_FILES",
                f"Changed file {item!r} resolves outside audited target root.",
                "Restrict --changed-files entries strictly to files within <path>.",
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
    """Parses CLI options using the JSON-aware argument parser."""
    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Read-only AST and catalog gate for event-driven, CQRS, and "
            "bitemporal architecture boundaries (EVT01-EVT06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Target Python file, event catalog, source directory, or repository root.",
    )
    parser.add_argument(
        "--catalog",
        help=(
            f"Optional path to {DEFAULT_CATALOG_NAME} (auto-discovered at "
            f"<path>/{DEFAULT_CATALOG_NAME} when omitted)."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope AST findings (EVT01-EVT04, EVT06) to changed files and "
            "line spans while keeping catalog checks active."
        ),
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        help="Comma-separated changed file paths strictly within <path>.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (EVT05) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits event catalogs and Python modules against EVT01-EVT06.

    Args:
        args: The parsed command-line options namespace specifying the target
            path, optional event catalog path, diff scope, and strictness flags.

    Returns:
        A tuple of `(exit_code, report)` where `exit_code` is 0 when no errors
        are found or 1 otherwise, and `report` is the structured audit summary
        dictionary.

    Raises:
        FatalCliError: If the target path, event catalog, git diff state, or
            Python source file is missing, unreadable, or invalid.
        RecursionError: If a Python source file exceeds the AST parser nesting
            limit.
    """
    target_raw = pathlib.Path(args.path)
    if not target_raw.exists():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing file, source directory, or repository root.",
        )
    target = target_raw.resolve()

    catalog_path, catalog_disp = _resolve_catalog_path(
        args.catalog, target, target_raw
    )

    audited_roots = [target]
    diff_only_active = bool(args.diff_only or args.changed_files is not None)
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_files: set[str] = set()
    all_findings: list[Finding] = []

    # 1. Audit event_catalog.json (always manifest-wide when present).
    if catalog_path is not None and catalog_disp is not None:
        checked_files.add(catalog_disp)
        all_findings.extend(_audit_catalog(catalog_path, catalog_disp))

    # 2. Audit non-test Python source modules (diff-scoped when diff_map is set).
    py_files = _discover_python_files(target)
    for fp in py_files:
        if diff_map is not None and fp not in diff_map:
            continue
        rel = _display_path_for(fp, target)
        checked_files.add(rel)
        tree = _parse_python_file(fp, rel)
        file_findings = _audit_python_module(tree, rel)
        if diff_map is not None:
            changed_lines = diff_map.get(fp)
            file_findings = [
                f
                for f in file_findings
                if _span_intersects_lines(
                    f.span_start, f.span_end, changed_lines
                )
            ]
        all_findings.extend(file_findings)

    final_findings: list[Finding] = []
    for finding in all_findings:
        if args.strict and finding.severity == "WARNING":
            final_findings.append(dataclasses.replace(finding, severity="ERROR"))
        else:
            final_findings.append(finding)

    error_count = sum(1 for f in final_findings if f.severity == "ERROR")
    warning_count = sum(1 for f in final_findings if f.severity == "WARNING")
    passed = error_count == 0

    report: dict[str, Any] = {
        "tool": TOOL_NAME,
        "passed": passed,
        "error_count": error_count,
        "warning_count": warning_count,
        "diff_only": diff_only_active,
        "checked_files": sorted(checked_files),
        "findings": [f.to_dict() for f in final_findings],
    }
    return (0 if passed else 1), report


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the event-architecture audit from command-line arguments.

    Args:
        argv: Optional. The command-line arguments to parse, excluding the
            program name. Defaults to None, which parses `sys.argv[1:]`.

    Returns:
        The process exit code: 0 when all checks pass, 1 when policy errors are
        found, or 2 when a fatal CLI, I/O, or parsing error occurs.

    Raises:
        SystemExit: If command-line argument parsing fails or `--help` is
            requested.
    """
    args = _parse_args(argv)
    try:
        code, report = run_audit(args)
    except FatalCliError as err:
        return _emit_fatal(err.code, err.message, err.instruction, args.as_json)
    except RecursionError as err:
        return _emit_fatal(
            "SYNTAX_ERROR",
            f"Input nesting depth exceeded safe analysis limits: {err}",
            "Simplify deeply nested Python expressions or structures and retry.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
