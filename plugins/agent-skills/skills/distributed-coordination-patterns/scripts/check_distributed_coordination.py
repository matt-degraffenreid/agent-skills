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
"""Audits cluster configs and Python ASTs for distributed coordination (DCP01-DCP06).

Enforces distributed coordination and consensus invariants:
  DCP01  Unsafe Quorum math or even-node consensus cluster without tie-breaker.
  DCP02  Missing Generation Clock / Fencing Token on leases or storage writes.
  DCP03  Unbounded Lease TTL or unsafe HeartBeat cadence (>= lease_ttl / 2).
  DCP04  Bare wall-clock ordering in conflict resolution / replication paths.
  DCP05  Unsynchronized concurrent state mutation in coordinator classes.
  DCP06  Uncommitted log reads past High-Water Mark or unbounded follower reads.

Typical usage example:

    python3 -B scripts/check_distributed_coordination.py . --strict --json
    python3 -B scripts/check_distributed_coordination.py . --config cluster_config.json --json
    python3 -B scripts/check_distributed_coordination.py . --diff-only --base-ref HEAD --strict
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
from collections.abc import Sequence
import dataclasses
import json
import math
import os
import pathlib
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "check_distributed_coordination"
DEFAULT_CONFIG_NAME = "cluster_config.json"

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

DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
IDENT_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\b)|\d+")

# DCP02: Coordination/storage context and fencing token tokens.
# Suffix `*` denotes a prefix match on whole tokens; `_` denotes adjacent tokens.
COORD_STORAGE_TOKENS: tuple[str, ...] = (
    "leader",
    "leaders",
    "lock",
    "locks",
    "lease",
    "leases",
    "coordinator",
    "coordinators",
    "replicated",
    "replication",
    "raft",
    "paxos",
    "fenc*",
    "storage",
    "wal",
    "state_machine",
)

WRITE_METHOD_EXACT: frozenset[str] = frozenset({
    "write",
    "put",
    "commit",
    "save",
    "persist",
})

WRITE_METHOD_PREFIXES: tuple[str, ...] = (
    "write_",
    "put_",
    "commit_",
    "save_",
    "persist_",
    "apply_leader_",
    "update_replicated_",
)

FENCING_EXACT_NAMES: frozenset[str] = frozenset({
    "generation",
    "epoch",
    "term",
    "fencing_token",
    "ballot",
    "lease_token",
    "expected_version",
    "version",
    "cas_version",
})

FENCING_SUFFIX_TOKENS: tuple[str, ...] = (
    "_generation",
    "_epoch",
    "_term",
    "_fencing_token",
    "_ballot",
    "_lease_token",
    "_expected_version",
    "_cas_version",
)

NON_FORWARDING_CALL_NAMES: frozenset[str] = frozenset({
    "print",
    "repr",
    "str",
    "format",
    "len",
    "type",
    "id",
    "int",
    "float",
    "bool",
    "bytes",
    "tuple",
    "list",
    "dict",
    "set",
})

LOG_RECEIVER_NAMES: frozenset[str] = frozenset({
    "log",
    "logger",
    "logging",
    "_log",
    "_logger",
})

# DCP03: Lease / lock acquisition calls and TTL keyword names.
LEASE_ACQUIRE_CALLS: frozenset[str] = frozenset({
    "acquire_lease",
    "acquire_lock",
    "grant_lease",
    "renew_lease",
    "elect_leader",
})

TTL_KEYWORD_NAMES: frozenset[str] = frozenset({
    "ttl",
    "ttl_ms",
    "ttl_seconds",
    "lease_ttl",
    "lease_ttl_ms",
    "timeout",
    "expires_in",
})

# DCP04: Conflict-resolution / ordering functions & logical clock tokens.
CONFLICT_EXACT_NAMES: frozenset[str] = frozenset({
    "resolve_conflict",
    "last_write_wins",
    "lww",
    "order_events",
    "compare_versions",
    "merge",
})

CONFLICT_PREFIXES: tuple[str, ...] = (
    "resolve_conflict",
    "merge_",
    "reconcile",
    "last_write_wins",
    "lww_",
    "order_events",
    "compare_version",
    "apply_replica",
    "handle_write",
)

DCP04_CLASS_TOKENS: tuple[str, ...] = (
    "replica",
    "replicas",
    "replicated",
    "replication",
    "coordinator",
    "coordinators",
    "cluster",
    "conflict_resolver",
)

DCP04_CLASS_METHOD_TOKENS: frozenset[str] = frozenset({
    "write",
    "merge",
    "order",
    "conflict",
    "apply",
    "reconcile",
    "lww",
    "replicate",
    "put",
    "commit",
    "update",
})

DCP04_BENIGN_PREFIXES: tuple[str, ...] = (
    "log_",
    "status",
    "get_status",
    "report_",
    "format_",
    "describe",
    "debug",
    "health",
    "emit_metric",
    "record_metric",
)

DCP04_VERSION_FIELD_TOKENS: frozenset[str] = frozenset({
    "version",
    "timestamp",
    "ts",
    "updated_at",
    "modified_at",
    "lww",
    "clock",
    "order",
    "seq",
})

LOGICAL_CLOCK_UNAMBIGUOUS_PHRASES: tuple[str, ...] = (
    "lamport",
    "hybrid_clock",
    "hybridclock",
    "hybrid_logical_clock",
    "hybrid_timestamp",
    "hybridtimestamp",
    "logical_clock",
    "logicalclock",
    "version_vector",
    "versionvector",
    "vector_clock",
    "vectorclock",
    "vclock",
    "cas_version",
    "monotonic_seq",
    "expected_version",
    "clock_bound",
    "fencing_token",
    "fencingtoken",
    "generation_clock",
    "generationclock",
    "gen_clock",
)

LOGICAL_CLOCK_STANDALONE_NAMES: frozenset[str] = frozenset({
    "term",
    "epoch",
    "generation",
    "tick",
    "ticks",
    "ballot",
    "hlc",
    "lamport",
    "vclock",
})

CONSENSUS_QUALIFIER_TOKENS: frozenset[str] = frozenset({
    "raft",
    "paxos",
    "current",
    "leader",
    "node",
    "vote",
    "voted",
    "election",
    "prev",
    "last",
    "next",
    "local",
    "remote",
    "entry",
    "log",
    "replica",
    "cluster",
    "lease",
    "fencing",
    "write",
    "commit",
    "min",
    "max",
    "peer",
    "server",
    "sender",
    "candidate",
    "follower",
    "ballot",
    "lock",
    "state",
    "storage",
    "monotone",
    "monotonic",
    "generation",
    "hlc",
    "lamport",
    "logical",
    "hybrid",
})

TICK_QUALIFIER_TOKENS: frozenset[str] = frozenset({
    "hlc",
    "lamport",
    "logical",
    "clock",
    "hybrid",
    "local",
    "remote",
    "node",
    "replica",
    "monotonic",
    "next",
    "last",
    "current",
})

WALL_CLOCK_EPOCH_QUALIFIERS: frozenset[str] = frozenset({
    "unix",
    "now",
    "sec",
    "secs",
    "second",
    "seconds",
    "ms",
    "millis",
    "millisecond",
    "milliseconds",
    "ns",
    "nanos",
    "nanosecond",
    "nanoseconds",
    "us",
    "micros",
    "microsecond",
    "microseconds",
    "time",
    "ts",
    "timestamp",
    "wall",
    "utc",
    "sys",
    "system",
    "posix",
})

# DCP05: Coordinator classes, concurrent handlers, locks & update queues.
DCP05_CLASS_TOKENS: tuple[str, ...] = (
    "coordinator",
    "coordinators",
    "leader",
    "leaders",
    "broker",
    "brokers",
    "replication",
    "replicated",
    "cluster",
    "consensus",
    "scheduler",
    "lease_manager",
    "state_machine",
)

CONCURRENT_HANDLER_EXACT: frozenset[str] = frozenset({
    "append_entries",
    "request_vote",
    "heartbeat",
})

CONCURRENT_HANDLER_PREFIXES: tuple[str, ...] = (
    "on_",
    "handle_",
    "receive_",
)

THREAD_SPAWN_TARGETS: frozenset[str] = frozenset({
    "threading.Thread",
    "Thread",
    "threading.Timer",
    "Timer",
    "concurrent.futures.ThreadPoolExecutor",
    "ThreadPoolExecutor",
    "_thread.start_new_thread",
    "start_new_thread",
})

MUTATING_COLLECTION_METHODS: frozenset[str] = frozenset({
    "append",
    "extend",
    "insert",
    "pop",
    "remove",
    "clear",
    "update",
    "setdefault",
    "add",
    "discard",
    "popitem",
    "sort",
    "reverse",
})

QUEUE_CONSTRUCTOR_TARGETS: frozenset[str] = frozenset({
    "queue.Queue",
    "Queue",
    "queue.SimpleQueue",
    "SimpleQueue",
    "queue.PriorityQueue",
    "PriorityQueue",
    "queue.LifoQueue",
    "LifoQueue",
    "asyncio.Queue",
    "asyncio.PriorityQueue",
    "asyncio.LifoQueue",
    "multiprocessing.Queue",
})

QUEUE_ENQUEUE_METHODS: frozenset[str] = frozenset({
    "put",
    "put_nowait",
    "enqueue",
    "submit_to_queue",
    "submit",
    "send",
})

QUEUE_ATTR_HINTS: tuple[str, ...] = (
    "queue",
    "mailbox",
    "inbox",
    "channel",
    "update_queue",
)

LOCK_CONSTRUCTOR_TARGETS: frozenset[str] = frozenset({
    "threading.Lock",
    "Lock",
    "threading.RLock",
    "RLock",
    "threading.Semaphore",
    "Semaphore",
    "threading.BoundedSemaphore",
    "BoundedSemaphore",
    "threading.Condition",
    "Condition",
    "asyncio.Lock",
    "asyncio.Semaphore",
    "multiprocessing.Lock",
    "multiprocessing.RLock",
})

LOCK_ATTR_HINTS: tuple[str, ...] = (
    "lock",
    "mutex",
    "rlock",
    "sem",
    "semaphore",
    "cond",
    "condition",
    "guard",
)

SYNC_PRIMITIVE_CONSTRUCTOR_TARGETS: frozenset[str] = frozenset({
    "threading.Event",
    "asyncio.Event",
    "multiprocessing.Event",
    "threading.Condition",
    "asyncio.Condition",
    "multiprocessing.Condition",
    "threading.Barrier",
    "asyncio.Barrier",
    "threading.Thread",
    "threading.Timer",
    "concurrent.futures.ThreadPoolExecutor",
    "ThreadPoolExecutor",
    "concurrent.futures.ProcessPoolExecutor",
    "ProcessPoolExecutor",
})

SYNC_PRIMITIVE_ANNOTATION_NAMES: frozenset[str] = frozenset({
    "Event",
    "Condition",
    "Barrier",
    "Thread",
    "Timer",
    "ThreadPoolExecutor",
    "ProcessPoolExecutor",
})

NON_STATE_SYNC_TOKENS: frozenset[str] = frozenset({
    "lock",
    "mutex",
    "rlock",
    "semaphore",
    "queue",
    "mailbox",
    "condition",
    "executor",
    "barrier",
})

LOGGER_CONSTRUCTOR_TARGETS: frozenset[str] = frozenset({
    "logging.getLogger",
    "getLogger",
    "structlog.get_logger",
    "get_logger",
    "logging.LoggerAdapter",
    "LoggerAdapter",
})

LOGGER_METHOD_NAMES: frozenset[str] = frozenset({
    "debug",
    "info",
    "warning",
    "warn",
    "error",
    "exception",
    "critical",
    "fatal",
    "log",
    "isEnabledFor",
    "bind",
    "setLevel",
    "addHandler",
    "removeHandler",
})

# DCP06: Replicated log readers and High-Water Mark guards.
LOG_READER_PREFIXES: tuple[str, ...] = (
    "read_log",
    "read_entry",
    "read_entries",
    "get_entry",
    "serve_read",
    "fetch_committed",
)

REPLICATED_LOG_ATTRS: frozenset[str] = frozenset({
    "log",
    "entries",
    "_log",
    "_entries",
    "replicated_log",
    "_replicated_log",
})

HWM_GUARD_NAMES: frozenset[str] = frozenset({
    "high_water_mark",
    "high_watermark",
    "hwm",
    "commit_index",
    "committed_index",
    "committed_offset",
    "max_committed",
})

_TRY_NODE_TYPES: tuple[type[ast.AST], ...] = (
    (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
)


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic distributed-coordination finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `DCP01` through `DCP06`.
        wall: The coordination invariant category associated with the finding.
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
        """Converts the finding to the six-key CLI report dictionary.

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
    """Signals a fail-closed exit-2 operational, config, or git error.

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
    """Emits an exit-2 fatal error payload as JSON (stdout) or text (stderr)."""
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


def _is_strict_int(val: Any) -> bool:
    """Returns True iff val is an int and explicitly not a bool."""
    return isinstance(val, int) and not isinstance(val, bool)


def _is_strict_number(val: Any) -> bool:
    """Returns True iff val is a finite int/float and explicitly not a bool."""
    return (
        isinstance(val, (int, float))
        and not isinstance(val, bool)
        and math.isfinite(val)
    )


def _is_non_empty_str(val: Any) -> bool:
    """Returns True iff val is a non-empty, non-whitespace string."""
    return isinstance(val, str) and bool(val.strip())


def _reject_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f"Non-standard JSON constant {token!r} is not allowed.")


def _ident_tokens(name: str) -> tuple[str, ...]:
    """Splits snake_case or CamelCase identifiers into lowercase tokens."""
    return tuple(tok.lower() for tok in IDENT_SPLIT_RE.findall(name))


def _node_span(node: ast.AST) -> tuple[int, int]:
    """Returns (start_line, end_line) for an AST node."""
    start = getattr(node, "lineno", 1)
    end = getattr(node, "end_lineno", start) or start
    return start, max(start, end)


def _attr_chain(node: ast.AST) -> tuple[str, ...] | None:
    """Extracts dotted attribute chain (e.g., ('a', 'b', 'c')) or None."""
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return tuple(parts)
    return None


def _build_import_aliases(
    stmts: Sequence[ast.stmt],
    base_aliases: dict[str, str] | None = None,
) -> dict[str, str]:
    """Maps imported local names to their canonical dotted module/symbol path."""
    aliases: dict[str, str] = dict(base_aliases) if base_aliases else {}
    for node in stmts:
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".", 1)[0]
                aliases[local] = (
                    alias.name
                    if alias.asname is not None
                    else alias.name.split(".", 1)[0]
                )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                aliases[local] = f"{mod}.{alias.name}" if mod else alias.name
    return aliases


def _resolve_dotted(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """Resolves a dotted attribute/name expression through module imports."""
    chain = _attr_chain(node)
    if not chain:
        return None
    head = chain[0]
    mapped = aliases.get(head)
    if mapped:
        if len(chain) == 1:
            return mapped
        return f"{mapped}.{'.'.join(chain[1:])}"
    return ".".join(chain)


def _is_test_py_file(rel_posix: str) -> bool:
    """Returns True if rel_posix refers to a Python test module."""
    norm = rel_posix.replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return False
    fname = parts[-1]
    if any(p.lower() in ("tests", "test") for p in parts[:-1]):
        return True
    return (
        fname.startswith("test_")
        or fname.endswith("_test.py")
        or fname == "conftest.py"
    )


def _has_skip_dir(parts: Sequence[str]) -> bool:
    """Returns True if any directory segment is in SKIP_DIRS."""
    return any(seg in SKIP_DIRS for seg in parts)


def _display_path_for(fp: pathlib.Path, target: pathlib.Path) -> str:
    """Formats a portable relative POSIX path without leaking host paths."""
    fp_res = fp.resolve()
    target_res = target.resolve()
    if target_res.is_dir() and fp_res.is_relative_to(target_res):
        return fp_res.relative_to(target_res).as_posix()
    if target_res.is_file() and fp_res == target_res:
        return target_res.name
    if target_res.is_file() and fp_res.is_relative_to(target_res.parent):
        return fp_res.relative_to(target_res.parent).as_posix()
    return fp_res.name


def _classification_path_parts(
    raw_input: pathlib.Path,
    fp: pathlib.Path,
    target: pathlib.Path,
) -> str:
    """Builds a scoped path string for module classification checks.

    Preserves immediate parent directory segments when targeting a single file
    such as `src/storage/wal_writer.py`, without leaking unrelated host prefix
    directories from absolute paths.
    """
    fp_res = fp.resolve()
    target_res = target.resolve()
    if target_res.is_dir() and fp_res.is_relative_to(target_res):
        return fp_res.relative_to(target_res).as_posix()
    raw_posix = raw_input.as_posix().replace("\\", "/")
    if raw_input.is_absolute():
        parts = [p for p in raw_posix.split("/") if p]
        return "/".join(parts[-3:])
    return raw_posix


def _discover_py_files(target: pathlib.Path) -> list[pathlib.Path]:
    """Discovers non-symlink-escaping Python files under target."""
    target_res = target.resolve()
    if target_res.is_file():
        return [target_res] if target_res.suffix.lower() == ".py" else []

    found: list[pathlib.Path] = []
    for dirpath, dirnames, filenames in os.walk(target_res, followlinks=False):
        base = pathlib.Path(dirpath)
        kept: list[str] = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS:
                continue
            dp = base / d
            if dp.is_symlink():
                continue
            kept.append(d)
        dirnames[:] = kept
        for fname in sorted(filenames):
            if not fname.endswith(".py"):
                continue
            fp = base / fname
            if fp.is_symlink():
                try:
                    resolved = fp.resolve(strict=True)
                except OSError:
                    continue
                if not resolved.is_relative_to(target_res) or not resolved.is_file():
                    continue
                found.append(resolved)
            else:
                found.append(fp.resolve())
    return sorted(set(found))


def _load_strict_json(fp: pathlib.Path, display_path: str) -> Any:
    """Loads UTF-8 strict JSON or raises FatalCliError exit 2."""
    try:
        raw_bytes = fp.read_bytes()
        text = raw_bytes.decode("utf-8")
        if text.startswith("\ufeff"):
            text = text[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Cannot read UTF-8 JSON file {display_path}: {err}",
            f"Ensure {display_path} is a readable UTF-8 JSON file and retry.",
        ) from err
    try:
        return json.loads(text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "INVALID_JSON",
            f"Invalid strict JSON in {display_path}: {err}",
            (
                f"Fix JSON syntax, nesting depth, or non-finite values in "
                f"{display_path} and re-run {TOOL_NAME}."
            ),
        ) from err


def _parse_python_file(
    fp: pathlib.Path,
    display_path: str,
) -> tuple[ast.Module, list[str]]:
    """Reads and parses a Python source file as UTF-8, failing closed with exit 2."""
    try:
        raw_bytes = fp.read_bytes()
        source = raw_bytes.decode("utf-8")
        if source.startswith("\ufeff"):
            source = source[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Cannot read Python file {display_path} as UTF-8: {err}",
            f"Ensure {display_path} is readable UTF-8 source code.",
        ) from err
    try:
        tree = ast.parse(source, filename=display_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "SYNTAX_ERROR",
            f"Cannot parse Python syntax in {display_path}: {err}",
            f"Fix syntax errors in {display_path} before re-running {TOOL_NAME}.",
        ) from err
    return tree, source.splitlines()


def _resolve_config_path(
    args_config: str | None,
    target_raw: pathlib.Path,
    target_res: pathlib.Path,
) -> tuple[pathlib.Path | None, str | None]:
    """Resolves explicit or auto-discovered cluster_config.json safely."""
    target_root = target_res if target_res.is_dir() else target_res.parent

    if args_config is None:
        if target_res.is_file() and target_res.suffix.lower() == ".json":
            return target_res, target_res.name
        if not target_res.is_dir():
            return None, None
        auto = target_res / DEFAULT_CONFIG_NAME
        if not auto.exists() and not auto.is_symlink():
            return None, None
        try:
            resolved = auto.resolve(strict=True)
        except OSError as err:
            try:
                non_strict = auto.resolve(strict=False)
                if not non_strict.is_relative_to(target_root):
                    raise FatalCliError(
                        "SYMLINK_ESCAPE",
                        (
                            f"Auto-discovered {DEFAULT_CONFIG_NAME} escapes "
                            "the audited target root via symlink."
                        ),
                        (
                            f"Keep {DEFAULT_CONFIG_NAME} strictly inside the "
                            "audited repository without external symlinks."
                        ),
                    ) from err
            except OSError:
                pass
            raise FatalCliError(
                "READ_ERROR",
                f"Auto-discovered {DEFAULT_CONFIG_NAME} is unreadable: {err}",
                f"Repair or replace the broken {DEFAULT_CONFIG_NAME} file.",
            ) from err
        if not resolved.is_relative_to(target_root):
            raise FatalCliError(
                "SYMLINK_ESCAPE",
                (
                    f"Auto-discovered {DEFAULT_CONFIG_NAME} escapes the "
                    "audited target root via symlink."
                ),
                (
                    f"Keep {DEFAULT_CONFIG_NAME} strictly inside the audited "
                    "repository without external symlinks."
                ),
            )
        if not resolved.is_file():
            raise FatalCliError(
                "INVALID_PATH",
                f"Auto-discovered {DEFAULT_CONFIG_NAME} is not a regular file.",
                f"Replace {DEFAULT_CONFIG_NAME} with a valid JSON file.",
            )
        return resolved, DEFAULT_CONFIG_NAME

    raw_cfg = pathlib.Path(args_config)
    cand = raw_cfg
    if (
        not raw_cfg.is_absolute()
        and not raw_cfg.exists()
        and not raw_cfg.is_symlink()
        and target_res.is_dir()
    ):
        alt = target_res / raw_cfg
        if alt.exists() or alt.is_symlink():
            cand = alt

    if not cand.exists() and not cand.is_symlink():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Explicit config path does not exist: {args_config}",
            "Pass an existing cluster_config.json path to --config.",
        )

    cand_lexical = pathlib.Path(os.path.abspath(str(cand)))
    has_parent_escape = ".." in raw_cfg.parts
    lexically_inside = cand_lexical.is_relative_to(target_root)

    try:
        resolved = cand.resolve(strict=True)
    except OSError as err:
        try:
            non_strict = cand.resolve(strict=False)
            if (cand.is_symlink() or lexically_inside) and not non_strict.is_relative_to(
                target_root
            ):
                raise FatalCliError(
                    "SYMLINK_ESCAPE",
                    f"Config path {args_config!r} escapes the audited root via symlink.",
                    "Point --config to a regular JSON file inside the audited root.",
                ) from err
        except OSError:
            pass
        raise FatalCliError(
            "READ_ERROR",
            f"Config path {args_config!r} is unreadable: {err}",
            "Ensure --config points to a readable JSON file.",
        ) from err

    if (
        cand.is_symlink() or lexically_inside or has_parent_escape
    ) and not resolved.is_relative_to(target_root):
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"Config path {args_config!r} resolves outside the audited root.",
            "Keep cluster_config.json strictly inside the audited root without external symlinks.",
        )

    if not resolved.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"Config path {args_config!r} is not a regular file.",
            "Pass a JSON file path (not a directory) to --config.",
        )

    return resolved, _display_path_for(resolved, target_res)


def _validate_config_containers(
    raw: Any,
    display_path: str,
) -> dict[str, Any]:
    """Validates cluster_config.json structural containers (exit 2 on violation)."""
    if not isinstance(raw, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"{display_path} top-level JSON must be an object.",
            (
                f"Set {display_path} root to a JSON object with optional "
                "`cluster`, `leases`, and `replication` sections."
            ),
        )

    if "cluster" in raw and not isinstance(raw["cluster"], dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"`cluster` in {display_path} must be a JSON object.",
            "Set `cluster` to an object with `nodes`, `read_quorum`, and `write_quorum`.",
        )

    if "leases" in raw:
        leases = raw["leases"]
        if not isinstance(leases, list) or not all(
            isinstance(item, dict) for item in leases
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"`leases` in {display_path} must be a JSON array of objects.",
                "Set `leases` to an array of lease configuration objects.",
            )

    if "replication" in raw:
        repl = raw["replication"]
        if not isinstance(repl, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"`replication` in {display_path} must be a JSON object.",
                "Set `replication` to an object declaring High-Water Mark settings.",
            )
        if (
            "follower_reads" in repl
            and repl["follower_reads"] is not None
            and not isinstance(repl["follower_reads"], dict)
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"`replication.follower_reads` in {display_path} must be a JSON object.",
                "Set `replication.follower_reads` to an object with `enabled` and staleness bounds.",
            )

    return raw


def _audit_cluster_config(
    config: dict[str, Any],
    display_path: str,
) -> list[Finding]:
    """Runs manifest-wide DCP01, DCP02, DCP03, and DCP06 checks on cluster_config.json."""
    findings: list[Finding] = []

    # DCP01: Quorum & consensus math.
    cluster = config.get("cluster")
    if isinstance(cluster, dict):
        nodes = cluster.get("nodes")
        read_q = cluster.get("read_quorum")
        write_q = cluster.get("write_quorum")
        consensus_mode = cluster.get("consensus_mode", True)
        tie_breaker = cluster.get("tie_breaker", False)

        nodes_ok = _is_strict_int(nodes) and nodes >= 1
        if not nodes_ok:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP01",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Cluster `nodes` must be an integer >= 1 (got {nodes!r})."
                    ),
                    instruction=(
                        "Set `cluster.nodes` to a positive integer (prefer odd "
                        "2f+1 sizes such as 3 or 5 for consensus clusters)."
                    ),
                )
            )

        rq_ok = _is_strict_int(read_q) and (
            1 <= read_q <= nodes if nodes_ok else read_q >= 1
        )
        if not rq_ok:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP01",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Cluster `read_quorum` must be an integer in [1, nodes] "
                        f"(got {read_q!r} for nodes={nodes!r})."
                    ),
                    instruction=(
                        "Set `cluster.read_quorum` to an integer between 1 and "
                        "`cluster.nodes` satisfying R + W > N."
                    ),
                )
            )

        wq_ok = _is_strict_int(write_q) and (
            1 <= write_q <= nodes if nodes_ok else write_q >= 1
        )
        if not wq_ok:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP01",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Cluster `write_quorum` must be an integer in [1, nodes] "
                        f"(got {write_q!r} for nodes={nodes!r})."
                    ),
                    instruction=(
                        "Set `cluster.write_quorum` to a strict majority integer "
                        "(> nodes // 2) up to `cluster.nodes`."
                    ),
                )
            )

        if not isinstance(consensus_mode, bool):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP01",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Cluster `consensus_mode` must be a boolean "
                        f"(got {consensus_mode!r})."
                    ),
                    instruction="Set `cluster.consensus_mode` to `true` or `false`.",
                )
            )

        if nodes_ok and rq_ok and wq_ok and nodes > 1:
            if read_q + write_q <= nodes:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DCP01",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"Unsafe quorum math: read_quorum ({read_q}) + "
                            f"write_quorum ({write_q}) <= nodes ({nodes}); reads "
                            "can miss committed writes."
                        ),
                        instruction=(
                            f"Increase `read_quorum` and/or `write_quorum` so "
                            f"`read_quorum + write_quorum > {nodes}` (e.g., "
                            f"majority {nodes // 2 + 1})."
                        ),
                    )
                )
            if write_q <= nodes // 2:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DCP01",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"Unsafe write quorum: write_quorum ({write_q}) <= "
                            f"nodes // 2 ({nodes // 2}); concurrent partitions "
                            "can cause split-brain writes."
                        ),
                        instruction=(
                            f"Set `cluster.write_quorum` to at least "
                            f"{nodes // 2 + 1} (strict Majority Quorum)."
                        ),
                    )
                )

        has_tie_breaker = (
            tie_breaker is True
            or _is_non_empty_str(tie_breaker)
            or (isinstance(tie_breaker, dict) and bool(tie_breaker))
        )
        if (
            nodes_ok
            and nodes > 1
            and consensus_mode is True
            and nodes % 2 == 0
            and not has_tie_breaker
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP01",
                    wall="W1-Contract",
                    path=display_path,
                    message=(
                        f"Even-node consensus cluster (nodes={nodes}) lacks an "
                        "external `tie_breaker`, risking split-vote livelock."
                    ),
                    instruction=(
                        f"Resize the consensus cluster to an odd 2f+1 count "
                        f"(e.g., {nodes + 1}) or configure an explicit `tie_breaker`."
                    ),
                )
            )

    # DCP02 & DCP03: Lease fencing tokens, TTL bounds, and heartbeat cadence.
    leases = config.get("leases")
    if isinstance(leases, list):
        for idx, lease in enumerate(leases):
            lname = (
                lease["name"].strip()
                if _is_non_empty_str(lease.get("name"))
                else f"leases[{idx}]"
            )
            if lease.get("fencing_token_enabled") is not True:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DCP02",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"Lease `{lname}` does not enable monotonic fencing "
                            "tokens (`fencing_token_enabled` must be true)."
                        ),
                        instruction=(
                            f"Set `fencing_token_enabled: true` on lease `{lname}` "
                            "and verify the monotonic Generation Clock on storage writes."
                        ),
                    )
                )

            ttl = lease.get("lease_ttl_ms")
            hb = lease.get("heartbeat_interval_ms")
            ttl_ok = _is_strict_number(ttl) and ttl > 0
            hb_ok = _is_strict_number(hb) and hb > 0

            if not ttl_ok:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DCP03",
                        wall="W3-MonolithLifecycle",
                        path=display_path,
                        message=(
                            f"Lease `{lname}` has missing or non-positive "
                            f"`lease_ttl_ms` ({ttl!r})."
                        ),
                        instruction=(
                            f"Configure a finite positive `lease_ttl_ms` on lease "
                            f"`{lname}` so crashed holders release resources."
                        ),
                    )
                )
            if not hb_ok:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DCP03",
                        wall="W3-MonolithLifecycle",
                        path=display_path,
                        message=(
                            f"Lease `{lname}` has missing or non-positive "
                            f"`heartbeat_interval_ms` ({hb!r})."
                        ),
                        instruction=(
                            f"Configure a finite positive `heartbeat_interval_ms` "
                            f"strictly below `lease_ttl_ms / 2` on lease `{lname}`."
                        ),
                    )
                )
            if ttl_ok and hb_ok and hb >= ttl / 2:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DCP03",
                        wall="W3-MonolithLifecycle",
                        path=display_path,
                        message=(
                            f"Lease `{lname}` heartbeat_interval_ms ({hb}) >= "
                            f"lease_ttl_ms / 2 ({ttl / 2:g}), risking spurious "
                            "expiry and split-brain under jitter."
                        ),
                        instruction=(
                            f"Lower `heartbeat_interval_ms` strictly below "
                            f"{ttl / 2:g} ms (recommended <= {ttl / 3:.0f} ms) or "
                            "increase `lease_ttl_ms`."
                        ),
                    )
                )

    # DCP06: High-Water Mark enforcement & follower-read staleness contract.
    repl = config.get("replication")
    if isinstance(repl, dict):
        if repl.get("high_water_mark_enforced") is not True:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP06",
                    wall="W2-Parity",
                    path=display_path,
                    message=(
                        "Replication config does not enforce High-Water Mark "
                        "reads (`high_water_mark_enforced` must be true)."
                    ),
                    instruction=(
                        "Set `replication.high_water_mark_enforced: true` so "
                        "clients never observe uncommitted log entries."
                    ),
                )
            )

        allow_uncommitted = repl.get("allow_uncommitted_reads", False)
        if allow_uncommitted is True or not isinstance(allow_uncommitted, bool):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP06",
                    wall="W2-Parity",
                    path=display_path,
                    message=(
                        "Replication config permits uncommitted reads "
                        f"(`allow_uncommitted_reads`={allow_uncommitted!r})."
                    ),
                    instruction=(
                        "Set `replication.allow_uncommitted_reads: false` and "
                        "restrict reads to entries at or below High-Water Mark."
                    ),
                )
            )

        follower_reads = repl.get("follower_reads")
        if isinstance(follower_reads, dict):
            fr_enabled = follower_reads.get("enabled", False)
            if not isinstance(fr_enabled, bool):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DCP06",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            "`replication.follower_reads.enabled` must be a "
                            f"boolean (got {fr_enabled!r})."
                        ),
                        instruction=(
                            "Set `replication.follower_reads.enabled` to true or false."
                        ),
                    )
                )
            elif fr_enabled is True:
                max_stale = follower_reads.get("max_staleness_ms")
                contract = follower_reads.get("staleness_contract")
                if not (_is_strict_number(max_stale) and max_stale > 0):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="DCP06",
                            wall="W2-Parity",
                            path=display_path,
                            message=(
                                "Follower reads are enabled without a positive "
                                f"finite `max_staleness_ms` (got {max_stale!r})."
                            ),
                            instruction=(
                                "Declare a positive finite `max_staleness_ms` "
                                "bound on `replication.follower_reads`."
                            ),
                        )
                    )
                if not _is_non_empty_str(contract):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="DCP06",
                            wall="W2-Parity",
                            path=display_path,
                            message=(
                                "Follower reads are enabled without an explicit "
                                "non-empty `staleness_contract`."
                            ),
                            instruction=(
                                "Document the bounded read-only staleness SLA in "
                                "`replication.follower_reads.staleness_contract`."
                            ),
                        )
                    )

    return findings


# ---------------------------------------------------------------------------
# AST Helpers
# ---------------------------------------------------------------------------


def _iter_func_nodes(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[ast.AST]:
    """Iteratively collects all AST nodes in func body (excluding nested defs)."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        nodes.append(cur)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return nodes


def _iter_expr_nodes(expr: ast.AST) -> list[ast.AST]:
    """Iteratively collects all AST nodes within an expression subtree."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = [expr]
    while stack:
        cur = stack.pop()
        nodes.append(cur)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return nodes


def _iter_expr_nodes_no_lambda(expr: ast.AST) -> list[ast.AST]:
    """Collects AST nodes within expr without descending into nested Lambdas."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = [expr]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Lambda):
            continue
        nodes.append(cur)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return nodes


def _is_stub_body(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True if a function body is solely docstring / pass / ... / NotImplementedError."""
    meaningful: list[ast.stmt] = []
    for idx, stmt in enumerate(stmts):
        if (
            idx == 0
            and isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            continue
        meaningful.append(stmt)
    if not meaningful:
        return True
    for stmt in meaningful:
        if isinstance(stmt, ast.Pass):
            continue
        if (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and stmt.value.value is Ellipsis
        ):
            continue
        if isinstance(stmt, ast.Raise) and stmt.exc is not None:
            exc = stmt.exc
            if isinstance(exc, ast.Call):
                chain = _attr_chain(exc.func)
                if chain and chain[-1] == "NotImplementedError":
                    continue
            elif isinstance(exc, ast.Name) and exc.id == "NotImplementedError":
                continue
        return False
    return True


def _is_abstractmethod(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Returns True if func is decorated with @abstractmethod."""
    for dec in func.decorator_list:
        chain = _attr_chain(dec)
        if chain and chain[-1] == "abstractmethod":
            return True
    return False


def _is_protocol_or_abc_class(cls: ast.ClassDef) -> bool:
    """Returns True if cls directly inherits from Protocol or ABC."""
    for base in cls.bases:
        chain = _attr_chain(base)
        if chain and chain[-1] in ("Protocol", "ABC"):
            return True
    return False


def _func_param_names(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[str]:
    """Returns all parameter names excluding leading self/cls."""
    all_args = [
        *func.args.posonlyargs,
        *func.args.args,
        *func.args.kwonlyargs,
    ]
    names = [a.arg for a in all_args]
    if names and names[0] in ("self", "cls"):
        names = names[1:]
    if func.args.vararg is not None:
        names.append(func.args.vararg.arg)
    if func.args.kwarg is not None:
        names.append(func.args.kwarg.arg)
    return names


def _is_fencing_name(name: str) -> bool:
    """Returns True if name represents a Generation Clock / Fencing Token."""
    low = name.lstrip("_").lower()
    if not low:
        return False
    if low in FENCING_EXACT_NAMES:
        return True
    return any(low.endswith(suf) for suf in FENCING_SUFFIX_TOKENS)


def _name_has_any_token(text: str, tokens: Sequence[str]) -> bool:
    """Whole-token matcher across path segments, SnakeCase, CamelCase, and hyphens.

    Supports explicit prefix patterns ending with `*` (e.g., `fenc*`) and
    multi-word compounds joined by `_` (e.g., `state_machine` matching adjacent
    tokens `('state', 'machine')` or exact token `'statemachine'`). Never does
    unbounded raw substring matching on short tokens like `wal`/`raft`/`lock`.
    """
    clean = text.replace("\\", "/")
    if clean.lower().endswith(".py"):
        clean = clean[:-3]
    segment_token_lists: list[tuple[str, ...]] = []
    all_tokens: set[str] = set()
    for seg in re.split(r"[/.\-]+", clean):
        if not seg:
            continue
        toks = _ident_tokens(seg)
        if toks:
            segment_token_lists.append(toks)
            all_tokens.update(toks)

    if not all_tokens:
        return False

    for spec in tokens:
        if spec.endswith("*"):
            prefix = spec[:-1]
            if any(t.startswith(prefix) for t in all_tokens):
                return True
        elif "_" in spec:
            parts = tuple(spec.split("_"))
            compact = spec.replace("_", "")
            if compact in all_tokens:
                return True
            plen = len(parts)
            for seg_toks in segment_token_lists:
                for idx in range(len(seg_toks) - plen + 1):
                    if seg_toks[idx : idx + plen] == parts:
                        return True
        else:
            if spec in all_tokens:
                return True
    return False


def _is_write_method_name(name: str) -> bool:
    """Returns True for leader/lock-protected storage write method names."""
    if name.startswith("_"):
        return False
    low = name.lower()
    if low in WRITE_METHOD_EXACT:
        return True
    return any(low.startswith(pref) for pref in WRITE_METHOD_PREFIXES)


def _is_logging_or_non_forwarding_call(call: ast.Call) -> bool:
    """Returns True for print/logging calls that do not count as fencing forwarding."""
    chain = _attr_chain(call.func)
    if not chain:
        return False
    if len(chain) == 1 and chain[0] in NON_FORWARDING_CALL_NAMES:
        return True
    if chain[0] in LOG_RECEIVER_NAMES:
        return True
    if (
        len(chain) >= 2
        and chain[0] in ("self", "cls")
        and chain[1] in LOG_RECEIVER_NAMES
    ):
        return True
    return False


def _is_dto_fencing_access(
    node: ast.AST,
    param_set: frozenset[str],
) -> bool:
    """Returns True for <param>.<fencing_attr>, <param>['<key>'], or <param>.get('<key>')."""
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id in param_set
        and _is_fencing_name(node.attr)
    ):
        return True
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id in param_set
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, str)
        and _is_fencing_name(node.slice.value)
    ):
        return True
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in param_set
        and node.func.attr == "get"
    ):
        key_expr: ast.AST | None = None
        if node.args:
            key_expr = node.args[0]
        else:
            for kw in node.keywords:
                if kw.arg == "key":
                    key_expr = kw.value
                    break
        if (
            isinstance(key_expr, ast.Constant)
            and isinstance(key_expr.value, str)
            and _is_fencing_name(key_expr.value)
        ):
            return True
    return False


def _expr_uses_fencing_token(
    expr: ast.AST,
    fencing_vars: frozenset[str],
    param_set: frozenset[str],
) -> bool:
    """Returns True if expr references a fencing variable or attribute/dict DTO token."""
    for sub in _iter_expr_nodes(expr):
        if isinstance(sub, ast.Name) and sub.id in fencing_vars:
            return True
        if _is_dto_fencing_access(sub, param_set):
            return True
    return False


def _audit_dcp02_function(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_path: str,
    qual_name: str,
) -> list[Finding]:
    """Enforces DCP02 on a single coordination/storage write method or function."""
    if _is_stub_body(func.body) or _is_abstractmethod(func):
        return []

    params = _func_param_names(func)
    param_set = frozenset(params)
    direct_fencing_params = {p for p in params if _is_fencing_name(p)}

    body_nodes = _iter_func_nodes(func)

    # Detect DTO fencing reads (<param>.<attr>, <param>["<key>"], <param>.get("<key>"))
    # and propagate local aliases to a fixed point.
    has_dto_fencing = any(
        _is_dto_fencing_access(node, param_set) for node in body_nodes
    )
    fencing_vars: set[str] = set(direct_fencing_params)
    changed = True
    while changed:
        changed = False
        frozen_now = frozenset(fencing_vars)
        for node in body_nodes:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                tgt = node.targets[0]
                if (
                    isinstance(tgt, ast.Name)
                    and tgt.id not in fencing_vars
                    and _expr_uses_fencing_token(
                        node.value, frozen_now, param_set
                    )
                ):
                    fencing_vars.add(tgt.id)
                    changed = True
            elif (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.value is not None
                and node.target.id not in fencing_vars
                and _expr_uses_fencing_token(
                    node.value, frozen_now, param_set
                )
            ):
                fencing_vars.add(node.target.id)
                changed = True

    start, end = _node_span(func)
    if not direct_fencing_params and not has_dto_fencing:
        return [
            Finding(
                severity="ERROR",
                code="DCP02",
                wall="W1-Contract",
                path=f"{rel_path}:{start}",
                message=(
                    f"Storage/leader write `{qual_name}` lacks a monotonic "
                    "Generation Clock / Fencing Token parameter or DTO field."
                ),
                instruction=(
                    f"Add a fencing token parameter (e.g., `generation`, `epoch`, "
                    f"`term`, or `fencing_token`) to `{qual_name}` and reject "
                    "stale tokens before persisting state."
                ),
                span_start=start,
                span_end=end,
            )
        ]

    fencing_frozen = frozenset(fencing_vars)
    validated_or_forwarded = False

    for node in body_nodes:
        if isinstance(node, ast.Compare):
            if _expr_uses_fencing_token(node, fencing_frozen, param_set):
                validated_or_forwarded = True
                break
        elif isinstance(node, (ast.If, ast.Assert, ast.IfExp)):
            if _expr_uses_fencing_token(node.test, fencing_frozen, param_set):
                validated_or_forwarded = True
                break
        elif isinstance(node, ast.Call):
            if _is_logging_or_non_forwarding_call(node):
                continue
            call_args: list[ast.AST] = [*node.args, *(kw.value for kw in node.keywords)]
            if any(
                _expr_uses_fencing_token(arg, fencing_frozen, param_set)
                for arg in call_args
            ):
                validated_or_forwarded = True
                break

    if not validated_or_forwarded:
        return [
            Finding(
                severity="ERROR",
                code="DCP02",
                wall="W1-Contract",
                path=f"{rel_path}:{start}",
                message=(
                    f"Storage/leader write `{qual_name}` accepts a fencing token "
                    "but never validates it in a guard or forwards it downstream."
                ),
                instruction=(
                    f"Compare the fencing token against the last persisted "
                    f"generation (rejecting stale writes) or forward it to a "
                    f"fenced downstream store call inside `{qual_name}`."
                ),
                span_start=start,
                span_end=end,
            )
        ]

    return []


# ---------------------------------------------------------------------------
# DCP03: AST Lease / Lock Acquisition TTL Checks
# ---------------------------------------------------------------------------


_UNSET = object()


def _extract_const_number_or_sentinel(
    expr: ast.AST,
    aliases: dict[str, str],
    const_env: dict[str, Any],
) -> Any:
    """Iteratively evaluates literal numeric/None/bool/inf/NaN constants or _UNSET."""
    sign = 1
    saw_unary = False
    cur: ast.AST = expr
    while isinstance(cur, ast.UnaryOp) and isinstance(
        cur.op, (ast.UAdd, ast.USub)
    ):
        saw_unary = True
        if isinstance(cur.op, ast.USub):
            sign = -sign
        cur = cur.operand

    val: Any = _UNSET
    if isinstance(cur, ast.Constant):
        if cur.value is None or isinstance(cur.value, (bool, int, float)):
            val = cur.value
    elif isinstance(cur, ast.Name):
        if cur.id in const_env:
            val = const_env[cur.id]
        else:
            resolved = aliases.get(cur.id, "")
            if resolved in ("math.inf", "inf"):
                val = math.inf
            elif resolved in ("math.nan", "nan"):
                val = math.nan
    elif isinstance(cur, ast.Attribute):
        resolved = _resolve_dotted(cur, aliases) or ""
        if resolved == "math.inf":
            val = math.inf
        elif resolved == "math.nan":
            val = math.nan
    elif isinstance(cur, ast.Call):
        resolved = _resolve_dotted(cur.func, aliases)
        if (
            resolved in ("float", "builtins.float")
            and len(cur.args) == 1
            and not cur.keywords
            and isinstance(cur.args[0], ast.Constant)
            and isinstance(cur.args[0].value, str)
        ):
            try:
                val = float(cur.args[0].value.strip())
            except ValueError:
                val = _UNSET

    if not saw_unary:
        return val
    if val is _UNSET or val is None or isinstance(val, bool):
        return _UNSET
    if isinstance(val, (int, float)):
        return -val if sign < 0 else +val
    return _UNSET


def _collect_simple_constants(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    base_env: dict[str, Any],
) -> dict[str, Any]:
    """Collects single-hop literal constant assignments in a statement block."""
    env = dict(base_env)
    for stmt in stmts:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            tgt = stmt.targets[0]
            if isinstance(tgt, ast.Name):
                val = _extract_const_number_or_sentinel(stmt.value, aliases, env)
                if val is not _UNSET:
                    env[tgt.id] = val
                else:
                    env.pop(tgt.id, None)
        elif (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and stmt.value is not None
        ):
            val = _extract_const_number_or_sentinel(stmt.value, aliases, env)
            if val is not _UNSET:
                env[stmt.target.id] = val
            else:
                env.pop(stmt.target.id, None)
    return env


def _audit_dcp03_calls_in_nodes(
    nodes: Sequence[ast.AST],
    aliases: dict[str, str],
    const_env: dict[str, Any],
    rel_path: str,
) -> list[Finding]:
    """Enforces DCP03 on lease/lock acquisition calls within AST nodes."""
    findings: list[Finding] = []
    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        chain = _attr_chain(node.func)
        if not chain:
            continue
        call_name = chain[-1]
        if call_name not in LEASE_ACQUIRE_CALLS:
            continue

        ttl_kw: ast.keyword | None = None
        for kw in node.keywords:
            if kw.arg in TTL_KEYWORD_NAMES:
                ttl_kw = kw
                break

        start, end = _node_span(node)
        if ttl_kw is None:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP03",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{start}",
                    message=(
                        f"Call `{call_name}(...)` omits an explicit bounded "
                        "TTL/timeout keyword argument."
                    ),
                    instruction=(
                        f"Pass a finite positive keyword TTL (e.g., "
                        f"`lease_ttl_ms=10000` or `ttl_seconds=10`) to `{call_name}`."
                    ),
                    span_start=start,
                    span_end=end,
                )
            )
            continue

        const_val = _extract_const_number_or_sentinel(
            ttl_kw.value, aliases, const_env
        )
        if const_val is _UNSET:
            continue
        invalid_reason: str | None = None
        if const_val is None:
            invalid_reason = "None (unbounded lease)"
        elif isinstance(const_val, bool):
            invalid_reason = f"boolean {const_val!r}"
        elif isinstance(const_val, (int, float)):
            if not math.isfinite(const_val):
                invalid_reason = f"non-finite {const_val!r}"
            elif const_val <= 0:
                invalid_reason = f"non-positive {const_val!r}"

        if invalid_reason is not None:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DCP03",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{start}",
                    message=(
                        f"Call `{call_name}({ttl_kw.arg}=...)` passes invalid "
                        f"lease TTL value: {invalid_reason}."
                    ),
                    instruction=(
                        f"Set `{ttl_kw.arg}` on `{call_name}` to a finite "
                        "positive duration (> 0) with heartbeat cadence < TTL / 2."
                    ),
                    span_start=start,
                    span_end=end,
                )
            )
    return findings


# ---------------------------------------------------------------------------
# DCP04: Bare Wall-Clock Ordering Checks
# ---------------------------------------------------------------------------


def _is_wall_clock_call(call: ast.Call, aliases: dict[str, str]) -> str | None:
    """Returns canonical wall-clock call label if call reads unsynced wall time."""
    resolved = _resolve_dotted(call.func, aliases)
    if resolved in (
        "time.time",
        "time.time_ns",
        "datetime.datetime.now",
        "datetime.now",
        "datetime.datetime.utcnow",
        "datetime.utcnow",
    ):
        return resolved
    return None


def _is_logical_clock_identifier(ident: str) -> bool:
    """Returns True only for genuine logical-clock / consensus identifiers.

    Rejects wall-clock epoch aliases (unix_epoch, now_epoch, epoch_ms,
    epoch_seconds) and unrelated business compounds (payment_term,
    search_term, long_term, ticket).
    """
    stripped = ident.strip().lstrip("_")
    if not stripped:
        return False
    low = stripped.lower()
    tokens = _ident_tokens(stripped)
    if not tokens:
        return False

    # Reject explicit Unix / wall-clock epoch aliases.
    if "epoch" in tokens and any(
        tok in WALL_CLOCK_EPOCH_QUALIFIERS for tok in tokens
    ):
        return False

    # Unambiguous logical-clock phrases (lamport, hybrid_clock, version_vector, etc.).
    if any(phrase in low for phrase in LOGICAL_CLOCK_UNAMBIGUOUS_PHRASES):
        return True

    # Exact standalone logical-clock / consensus names.
    if low in LOGICAL_CLOCK_STANDALONE_NAMES:
        return True

    # Whole-token `hlc` anywhere in identifier (e.g., hlc_ts, local_hlc, make_hlc).
    if "hlc" in tokens:
        return True

    # Consensus-qualified `term`, `epoch`, `generation`, or `ballot`.
    for core in ("term", "epoch", "generation", "ballot"):
        if core in tokens:
            others = [t for t in tokens if t != core]
            if others and all(t in CONSENSUS_QUALIFIER_TOKENS for t in others):
                return True

    # Clock-qualified `tick` / `ticks` (e.g., hlc_tick, lamport_tick, clock_ticks).
    for core in ("tick", "ticks"):
        if core in tokens:
            others = [t for t in tokens if t != core]
            if others and all(t in TICK_QUALIFIER_TOKENS for t in others):
                return True

    return False


def _expr_contains_wall_clock(
    expr: ast.AST,
    aliases: dict[str, str],
    tainted_vars: frozenset[str],
) -> bool:
    """Returns True if expr invokes a wall-clock call or reads a wall-clock variable."""
    for sub in _iter_expr_nodes(expr):
        if isinstance(sub, ast.Call) and _is_wall_clock_call(sub, aliases):
            return True
        if isinstance(sub, ast.Name) and sub.id in tainted_vars:
            return True
    return False


def _expr_has_non_tainted_logical_clock(
    expr: ast.AST,
    tainted_vars: frozenset[str],
) -> bool:
    """Returns True if expr references a genuine non-tainted logical clock."""
    for sub in _iter_expr_nodes(expr):
        if isinstance(sub, ast.Name):
            if sub.id not in tainted_vars and _is_logical_clock_identifier(
                sub.id
            ):
                return True
        elif isinstance(sub, ast.Attribute):
            if _is_logical_clock_identifier(sub.attr):
                return True
    return False


def _collect_wall_clock_tainted_names(
    body_nodes: Sequence[ast.AST],
    aliases: dict[str, str],
) -> tuple[set[str], set[str]]:
    """Collects local variables and `self.<attr>` assigned from wall-clock calls."""
    tainted_vars: set[str] = set()
    tainted_self_attrs: set[str] = set()
    changed = True
    while changed:
        changed = False
        frozen_vars = frozenset(tainted_vars)
        frozen_attrs = frozenset(tainted_self_attrs)

        def _rhs_tainted(expr: ast.AST) -> bool:
            for sub in _iter_expr_nodes(expr):
                if isinstance(sub, ast.Call) and _is_wall_clock_call(
                    sub, aliases
                ):
                    return True
                if isinstance(sub, ast.Name) and sub.id in frozen_vars:
                    return True
                if (
                    isinstance(sub, ast.Attribute)
                    and isinstance(sub.value, ast.Name)
                    and sub.value.id == "self"
                    and sub.attr in frozen_attrs
                ):
                    return True
            return False

        def _rhs_has_logical(expr: ast.AST) -> bool:
            for sub in _iter_expr_nodes(expr):
                if isinstance(sub, ast.Name):
                    if (
                        sub.id not in frozen_vars
                        and _is_logical_clock_identifier(sub.id)
                    ):
                        return True
                elif isinstance(sub, ast.Attribute):
                    if (
                        isinstance(sub.value, ast.Name)
                        and sub.value.id == "self"
                        and sub.attr in frozen_attrs
                    ):
                        continue
                    if _is_logical_clock_identifier(sub.attr):
                        return True
            return False

        for node in body_nodes:
            if isinstance(node, ast.Assign):
                if _rhs_tainted(node.value) and not _rhs_has_logical(
                    node.value
                ):
                    for tgt in node.targets:
                        if (
                            isinstance(tgt, ast.Name)
                            and tgt.id not in tainted_vars
                        ):
                            tainted_vars.add(tgt.id)
                            changed = True
                        elif (
                            isinstance(tgt, ast.Attribute)
                            and isinstance(tgt.value, ast.Name)
                            and tgt.value.id == "self"
                            and tgt.attr not in tainted_self_attrs
                        ):
                            tainted_self_attrs.add(tgt.attr)
                            changed = True
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                if _rhs_tainted(node.value) and not _rhs_has_logical(
                    node.value
                ):
                    if (
                        isinstance(node.target, ast.Name)
                        and node.target.id not in tainted_vars
                    ):
                        tainted_vars.add(node.target.id)
                        changed = True
                    elif (
                        isinstance(node.target, ast.Attribute)
                        and isinstance(node.target.value, ast.Name)
                        and node.target.value.id == "self"
                        and node.target.attr not in tainted_self_attrs
                    ):
                        tainted_self_attrs.add(node.target.attr)
                        changed = True
    return tainted_vars, tainted_self_attrs


def _has_logical_clock_guard(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    body_nodes: Sequence[ast.AST],
    aliases: dict[str, str],
    enclosing_class_name: str | None,
) -> bool:
    """Returns True if function (or HLC class) uses a genuine logical clock / VV / CAS."""
    if enclosing_class_name:
        cls_low = enclosing_class_name.lower()
        if any(
            tok in cls_low
            for tok in (
                "hybridclock",
                "hybrid_clock",
                "hybridlogicalclock",
                "lamportclock",
                "lamport_clock",
                "versionvector",
                "vectorclock",
            )
        ):
            return True

    tainted_vars, tainted_self_attrs = _collect_wall_clock_tainted_names(
        body_nodes, aliases
    )
    tainted_frozen = frozenset(tainted_vars)
    tainted_attrs_frozen = frozenset(tainted_self_attrs)

    # Collect dict-key constants paired directly with wall-clock values so
    # `{"epoch": time.time()}` cannot self-whitelist.
    tainted_dict_key_ids: set[int] = set()
    for node in body_nodes:
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if (
                    k is not None
                    and isinstance(k, ast.Constant)
                    and isinstance(k.value, str)
                    and _expr_contains_wall_clock(v, aliases, tainted_frozen)
                    and not _expr_has_non_tainted_logical_clock(
                        v, tainted_frozen
                    )
                ):
                    tainted_dict_key_ids.add(id(k))
        elif isinstance(node, ast.Assign):
            if _expr_contains_wall_clock(
                node.value, aliases, tainted_frozen
            ) and not _expr_has_non_tainted_logical_clock(
                node.value, tainted_frozen
            ):
                for tgt in node.targets:
                    if (
                        isinstance(tgt, ast.Subscript)
                        and isinstance(tgt.slice, ast.Constant)
                        and isinstance(tgt.slice.value, str)
                    ):
                        tainted_dict_key_ids.add(id(tgt.slice))
                    elif isinstance(tgt, ast.Attribute):
                        tainted_dict_key_ids.add(id(tgt))

    identifiers: list[str] = [
        p for p in _func_param_names(func) if p not in tainted_frozen
    ]
    identifiers.append(func.name)
    for node in body_nodes:
        if isinstance(node, ast.Name):
            if node.id not in tainted_frozen:
                identifiers.append(node.id)
        elif isinstance(node, ast.Attribute):
            if (
                isinstance(node.value, ast.Name)
                and node.value.id == "self"
                and node.attr in tainted_attrs_frozen
            ):
                continue
            if id(node) not in tainted_dict_key_ids:
                identifiers.append(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if (
                id(node) not in tainted_dict_key_ids
                and len(node.value) <= 40
                and " " not in node.value
            ):
                identifiers.append(node.value)

    return any(_is_logical_clock_identifier(ident) for ident in identifiers)


def _is_dcp04_benign_method(name: str) -> bool:
    """Returns True for benign logging/status/metrics methods exempt from DCP04."""
    low = name.lower()
    if low in ("__init__", "__repr__", "__str__"):
        return True
    return any(low.startswith(pref) for pref in DCP04_BENIGN_PREFIXES) or low.endswith(
        "_status"
    )


def _dcp04_wall_clock_used_in_version_compare_or_store(
    body_nodes: Sequence[ast.AST],
    aliases: dict[str, str],
) -> bool:
    """Returns True if wall-clock values feed comparisons or version/timestamp state."""
    wc_vars: set[str] = set()
    for node in body_nodes:
        if isinstance(node, ast.Assign):
            has_wc = any(
                isinstance(sub, ast.Call) and _is_wall_clock_call(sub, aliases)
                for sub in _iter_expr_nodes(node.value)
            )
            if has_wc:
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        wc_vars.add(tgt.id)
                    elif isinstance(tgt, ast.Attribute) and any(
                        tok in tgt.attr.lower()
                        for tok in DCP04_VERSION_FIELD_TOKENS
                    ):
                        return True
                    elif (
                        isinstance(tgt, ast.Subscript)
                        and isinstance(tgt.slice, ast.Constant)
                        and isinstance(tgt.slice.value, str)
                        and any(
                            tok in tgt.slice.value.lower()
                            for tok in DCP04_VERSION_FIELD_TOKENS
                        )
                    ):
                        return True
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            has_wc = any(
                isinstance(sub, ast.Call) and _is_wall_clock_call(sub, aliases)
                for sub in _iter_expr_nodes(node.value)
            )
            if has_wc and isinstance(node.target, ast.Name):
                wc_vars.add(node.target.id)

    for node in body_nodes:
        if isinstance(node, ast.Compare):
            for sub in _iter_expr_nodes(node):
                if isinstance(sub, ast.Call) and _is_wall_clock_call(sub, aliases):
                    return True
                if isinstance(sub, ast.Name) and sub.id in wc_vars:
                    return True
        elif isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if (
                    isinstance(k, ast.Constant)
                    and isinstance(k.value, str)
                    and any(
                        tok in k.value.lower()
                        for tok in DCP04_VERSION_FIELD_TOKENS
                    )
                ):
                    for sub in _iter_expr_nodes(v):
                        if isinstance(sub, ast.Call) and _is_wall_clock_call(
                            sub, aliases
                        ):
                            return True
                        if isinstance(sub, ast.Name) and sub.id in wc_vars:
                            return True
    return False


def _audit_dcp04_function(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: dict[str, str],
    rel_path: str,
    enclosing_class_name: str | None,
) -> list[Finding]:
    """Enforces DCP04: rejects bare wall-clock conflict/replication ordering."""
    if _is_dcp04_benign_method(func.name):
        return []

    fname_low = func.name.lower()
    in_explicit_func = fname_low in CONFLICT_EXACT_NAMES or any(
        fname_low.startswith(pref) for pref in CONFLICT_PREFIXES
    )
    in_coord_class = bool(
        enclosing_class_name
        and _name_has_any_token(enclosing_class_name, DCP04_CLASS_TOKENS)
    )
    class_method_match = in_coord_class and any(
        tok in DCP04_CLASS_METHOD_TOKENS for tok in _ident_tokens(func.name)
    )

    if not (in_explicit_func or in_coord_class):
        return []

    body_nodes = _iter_func_nodes(func)
    wall_calls: list[tuple[ast.Call, str]] = []
    for node in body_nodes:
        if isinstance(node, ast.Call):
            label = _is_wall_clock_call(node, aliases)
            if label is not None:
                wall_calls.append((node, label))
    if not wall_calls:
        return []

    if not in_explicit_func and not class_method_match:
        if not _dcp04_wall_clock_used_in_version_compare_or_store(
            body_nodes, aliases
        ):
            return []

    if _has_logical_clock_guard(func, body_nodes, aliases, enclosing_class_name):
        return []

    qual_name = (
        f"{enclosing_class_name}.{func.name}"
        if enclosing_class_name
        else func.name
    )
    findings: list[Finding] = []
    for call_node, label in wall_calls:
        start, end = _node_span(call_node)
        findings.append(
            Finding(
                severity="ERROR",
                code="DCP04",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:{start}",
                message=(
                    f"`{qual_name}` uses bare wall-clock `{label}()` for "
                    "conflict/replica ordering without a logical clock, "
                    "Version Vector, or CAS version."
                ),
                instruction=(
                    "Replace bare wall-clock ordering with a Lamport Clock, "
                    "Hybrid Logical Clock (HLC), Version Vector, or monotonic "
                    "compare-and-swap version token."
                ),
                span_start=start,
                span_end=end,
            )
        )
    return findings


# ---------------------------------------------------------------------------
# DCP05: Concurrent Coordinator State Mutation Checks
# ---------------------------------------------------------------------------


def _is_sync_helper_attr(attr_name: str) -> bool:
    """Returns True for unambiguous lock/queue/executor attributes via whole tokens."""
    return any(tok in NON_STATE_SYNC_TOKENS for tok in _ident_tokens(attr_name))


def _is_lock_context_expr(
    expr: ast.AST,
    lock_attrs: set[str],
) -> bool:
    """Returns True if a `with` context expression looks like a lock/mutex guard."""
    chain = _attr_chain(expr)
    if chain:
        if len(chain) == 2 and chain[0] == "self" and chain[1] in lock_attrs:
            return True
        tail = chain[-1].lower()
        return any(hint in tail for hint in LOCK_ATTR_HINTS)
    if isinstance(expr, ast.Call):
        cchain = _attr_chain(expr.func)
        if cchain:
            tail = cchain[-1].lower()
            return any(hint in tail for hint in LOCK_ATTR_HINTS) or tail == "locked"
    return False


def _is_lock_acquire_call(node: ast.AST, lock_attrs: set[str]) -> bool:
    """Returns True if node is `<lock>.acquire(...)`."""
    if not isinstance(node, ast.Call):
        return False
    chain = _attr_chain(node.func)
    if not chain or chain[-1] != "acquire":
        return False
    if len(chain) == 3 and chain[0] == "self" and chain[1] in lock_attrs:
        return True
    if len(chain) >= 2 and any(
        hint in chain[-2].lower() for hint in LOCK_ATTR_HINTS
    ):
        return True
    return len(chain) == 2 and chain[0] == "self"


def _is_lock_release_call(node: ast.AST) -> bool:
    """Returns True if node is `<lock>.release(...)`."""
    if not isinstance(node, ast.Call):
        return False
    chain = _attr_chain(node.func)
    return bool(chain and chain[-1] == "release")


def _is_queue_attr_name(name: str) -> bool:
    """Returns True if an attribute name denotes a Singular Update Queue."""
    low = name.lower()
    return any(hint in low for hint in QUEUE_ATTR_HINTS)


def _extract_self_attr_target(target: ast.AST) -> list[tuple[str, bool]]:
    """Extracts (attr_name, is_subscript) for all `self.<attr>` write targets."""
    results: list[tuple[str, bool]] = []
    stack: list[ast.AST] = [target]
    while stack:
        cur = stack.pop()
        if (
            isinstance(cur, ast.Attribute)
            and isinstance(cur.value, ast.Name)
            and cur.value.id == "self"
        ):
            results.append((cur.attr, False))
        elif isinstance(cur, ast.Subscript):
            # Walk nested subscripts (e.g., self.matrix[i][j] = v).
            base = cur.value
            while isinstance(base, ast.Subscript):
                base = base.value
            if (
                isinstance(base, ast.Attribute)
                and isinstance(base.value, ast.Name)
                and base.value.id == "self"
            ):
                results.append((base.attr, True))
        elif isinstance(cur, (ast.Tuple, ast.List)):
            stack.extend(cur.elts)
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)
    return results


def _class_queue_attrs(cls: ast.ClassDef, aliases: dict[str, str]) -> set[str]:
    """Collects `self.<attr>` names initialized as queues or named like queues."""
    q_attrs: set[str] = set()
    for item in cls.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in _iter_func_nodes(item):
                if isinstance(node, ast.Assign):
                    if isinstance(node.value, ast.Call):
                        resolved = _resolve_dotted(node.value.func, aliases) or ""
                        if resolved in QUEUE_CONSTRUCTOR_TARGETS or resolved.endswith(
                            "Queue"
                        ):
                            for tgt in node.targets:
                                for attr, is_sub in _extract_self_attr_target(tgt):
                                    if not is_sub:
                                        q_attrs.add(attr)
                elif (
                    isinstance(node, ast.AnnAssign)
                    and isinstance(node.target, ast.Attribute)
                    and isinstance(node.target.value, ast.Name)
                    and node.target.value.id == "self"
                ):
                    if node.value is not None and isinstance(node.value, ast.Call):
                        resolved = _resolve_dotted(node.value.func, aliases) or ""
                        if resolved in QUEUE_CONSTRUCTOR_TARGETS or resolved.endswith(
                            "Queue"
                        ):
                            q_attrs.add(node.target.attr)
                    ann_chain = _attr_chain(
                        node.annotation.value
                        if isinstance(node.annotation, ast.Subscript)
                        else node.annotation
                    )
                    if ann_chain and ann_chain[-1].endswith("Queue"):
                        q_attrs.add(node.target.attr)
    return q_attrs


def _method_is_queue_consumer(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    queue_attrs: set[str],
) -> bool:
    """Returns True if func dequeues work from a Singular Update Queue."""
    for node in _iter_func_nodes(func):
        if isinstance(node, ast.Call):
            chain = _attr_chain(node.func)
            if (
                chain
                and len(chain) == 3
                and chain[0] == "self"
                and (chain[1] in queue_attrs or _is_queue_attr_name(chain[1]))
                and chain[2] in ("get", "get_nowait")
            ):
                return True
    return False


def _class_lock_attrs(cls: ast.ClassDef, aliases: dict[str, str]) -> set[str]:
    """Collects `self.<attr>` names initialized as Lock/RLock/Semaphore/Condition."""
    l_attrs: set[str] = set()
    for item in cls.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in _iter_func_nodes(item):
                if isinstance(node, ast.Assign) and isinstance(
                    node.value, ast.Call
                ):
                    resolved = _resolve_dotted(node.value.func, aliases) or ""
                    if resolved in LOCK_CONSTRUCTOR_TARGETS or resolved.endswith(
                        ("Lock", "RLock", "Semaphore")
                    ):
                        for tgt in node.targets:
                            for attr, is_sub in _extract_self_attr_target(tgt):
                                if not is_sub:
                                    l_attrs.add(attr)
                elif (
                    isinstance(node, ast.AnnAssign)
                    and isinstance(node.target, ast.Attribute)
                    and isinstance(node.target.value, ast.Name)
                    and node.target.value.id == "self"
                    and node.value is not None
                    and isinstance(node.value, ast.Call)
                ):
                    resolved = _resolve_dotted(node.value.func, aliases) or ""
                    if resolved in LOCK_CONSTRUCTOR_TARGETS or resolved.endswith(
                        ("Lock", "RLock", "Semaphore")
                    ):
                        l_attrs.add(node.target.attr)
    return l_attrs


def _class_sync_primitive_attrs(
    cls: ast.ClassDef,
    aliases: dict[str, str],
) -> set[str]:
    """Collects `self.<attr>` names initialized/annotated as sync primitives."""
    s_attrs: set[str] = set()
    for item in cls.body:
        if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in _iter_func_nodes(item):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                resolved = _resolve_dotted(node.value.func, aliases) or ""
                if resolved in SYNC_PRIMITIVE_CONSTRUCTOR_TARGETS:
                    for tgt in node.targets:
                        for attr, is_sub in _extract_self_attr_target(tgt):
                            if not is_sub:
                                s_attrs.add(attr)
            elif (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Attribute)
                and isinstance(node.target.value, ast.Name)
                and node.target.value.id == "self"
            ):
                if node.value is not None and isinstance(node.value, ast.Call):
                    resolved = _resolve_dotted(node.value.func, aliases) or ""
                    if resolved in SYNC_PRIMITIVE_CONSTRUCTOR_TARGETS:
                        s_attrs.add(node.target.attr)
                ann_node = (
                    node.annotation.value
                    if isinstance(node.annotation, ast.Subscript)
                    else node.annotation
                )
                ann_resolved = _resolve_dotted(ann_node, aliases) or ""
                ann_chain = _attr_chain(ann_node)
                if ann_resolved in SYNC_PRIMITIVE_CONSTRUCTOR_TARGETS or (
                    ann_chain
                    and len(ann_chain) >= 2
                    and ann_chain[0] in ("threading", "asyncio", "multiprocessing")
                    and ann_chain[-1] in SYNC_PRIMITIVE_ANNOTATION_NAMES
                ):
                    s_attrs.add(node.target.attr)
    return s_attrs


def _block_releases_lock(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True if stmts directly calls `.release()` on a lock."""
    for stmt in stmts:
        if isinstance(stmt, ast.Expr) and _is_lock_release_call(stmt.value):
            return True
    return False


def _find_unguarded_mutations(
    stmts: Sequence[ast.stmt],
    queue_attrs: set[str],
    lock_attrs: set[str],
    sync_attrs: set[str] | None = None,
    locked: bool = False,
) -> list[tuple[ast.AST, str]]:
    """Iteratively finds unguarded `self.<attr>` mutations in a statement block."""
    exempt_sync = sync_attrs or set()
    unguarded: list[tuple[ast.AST, str]] = []
    # Work items: (statement_list, is_locked)
    stack: list[tuple[Sequence[ast.stmt], bool]] = [(stmts, locked)]

    while stack:
        blk, is_locked = stack.pop()
        local_locked = is_locked
        for stmt in blk:
            if isinstance(
                stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue

            if isinstance(stmt, ast.Expr) and _is_lock_acquire_call(
                stmt.value, lock_attrs
            ):
                local_locked = True
                continue
            if isinstance(stmt, ast.Expr) and _is_lock_release_call(stmt.value):
                local_locked = is_locked
                continue

            if isinstance(stmt, (ast.With, ast.AsyncWith)):
                enters_lock = local_locked or any(
                    _is_lock_context_expr(item.context_expr, lock_attrs)
                    for item in stmt.items
                )
                stack.append((stmt.body, enters_lock))
                continue

            if isinstance(stmt, ast.If):
                stack.append((stmt.orelse, local_locked))
                stack.append((stmt.body, local_locked))
                continue

            if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                stack.append((stmt.orelse, local_locked))
                stack.append((stmt.body, local_locked))
                continue

            if isinstance(stmt, _TRY_NODE_TYPES):
                stack.append((stmt.finalbody, local_locked))
                stack.append((stmt.orelse, local_locked))
                for handler in reversed(stmt.handlers):
                    stack.append((handler.body, local_locked))
                stack.append((stmt.body, local_locked))
                if _block_releases_lock(stmt.finalbody):
                    local_locked = is_locked
                continue

            if isinstance(stmt, ast.Match):
                for case in reversed(stmt.cases):
                    stack.append((case.body, local_locked))
                continue

            if local_locked:
                continue

            # Form 1 & Form 3: Assign / AnnAssign to self.<attr> or self.<attr>[...]
            if isinstance(stmt, ast.Assign):
                for tgt in stmt.targets:
                    for attr, is_sub in _extract_self_attr_target(tgt):
                        if is_sub or (
                            attr not in lock_attrs
                            and attr not in queue_attrs
                            and attr not in exempt_sync
                            and not _is_sync_helper_attr(attr)
                        ):
                            kind = (
                                f"self.{attr}[...]" if is_sub else f"self.{attr}"
                            )
                            unguarded.append((stmt, kind))
            elif isinstance(stmt, ast.AnnAssign):
                for attr, is_sub in _extract_self_attr_target(stmt.target):
                    if stmt.value is not None and (
                        is_sub
                        or (
                            attr not in lock_attrs
                            and attr not in queue_attrs
                            and attr not in exempt_sync
                            and not _is_sync_helper_attr(attr)
                        )
                    ):
                        kind = f"self.{attr}[...]" if is_sub else f"self.{attr}"
                        unguarded.append((stmt, kind))
            # Form 2 & Form 3: AugAssign to self.<attr> or self.<attr>[...]
            elif isinstance(stmt, ast.AugAssign):
                for attr, is_sub in _extract_self_attr_target(stmt.target):
                    if is_sub or (
                        attr not in lock_attrs
                        and attr not in queue_attrs
                        and attr not in exempt_sync
                        and not _is_sync_helper_attr(attr)
                    ):
                        kind = f"self.{attr}[...]" if is_sub else f"self.{attr}"
                        unguarded.append((stmt, kind))
            # Form 3 deletion: del self.<attr>[...] or del self.<attr>
            elif isinstance(stmt, ast.Delete):
                for tgt in stmt.targets:
                    for attr, is_sub in _extract_self_attr_target(tgt):
                        if is_sub or (
                            attr not in lock_attrs
                            and attr not in queue_attrs
                            and attr not in exempt_sync
                            and not _is_sync_helper_attr(attr)
                        ):
                            kind = (
                                f"del self.{attr}[...]"
                                if is_sub
                                else f"del self.{attr}"
                            )
                            unguarded.append((stmt, kind))

            # Form 4: Mutating collection calls on self.<attr>.<method>(...)
            for sub in _iter_expr_nodes_no_lambda(stmt):
                if not isinstance(sub, ast.Call):
                    continue
                chain = _attr_chain(sub.func)
                if not chain or len(chain) != 3 or chain[0] != "self":
                    continue
                attr, method = chain[1], chain[2]
                if attr in queue_attrs or _is_queue_attr_name(attr):
                    if method in QUEUE_ENQUEUE_METHODS or method in (
                        "get",
                        "get_nowait",
                        "task_done",
                    ):
                        continue
                if (
                    method in MUTATING_COLLECTION_METHODS
                    and attr not in lock_attrs
                    and attr not in exempt_sync
                    and not _is_sync_helper_attr(attr)
                ):
                    unguarded.append((sub, f"self.{attr}.{method}(...)"))

    return unguarded


def _find_unlocked_private_helper_calls(
    stmts: Sequence[ast.stmt],
    private_mutators: set[str],
    lock_attrs: set[str],
    locked: bool = False,
) -> list[tuple[ast.Call, str]]:
    """Finds unlocked calls to `self._helper(...)` where `_helper` mutates state."""
    calls: list[tuple[ast.Call, str]] = []
    stack: list[tuple[Sequence[ast.stmt], bool]] = [(stmts, locked)]

    while stack:
        blk, is_locked = stack.pop()
        local_locked = is_locked
        for stmt in blk:
            if isinstance(
                stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            if isinstance(stmt, ast.Expr) and _is_lock_acquire_call(
                stmt.value, lock_attrs
            ):
                local_locked = True
                continue
            if isinstance(stmt, ast.Expr) and _is_lock_release_call(stmt.value):
                local_locked = is_locked
                continue
            if isinstance(stmt, (ast.With, ast.AsyncWith)):
                enters_lock = local_locked or any(
                    _is_lock_context_expr(item.context_expr, lock_attrs)
                    for item in stmt.items
                )
                stack.append((stmt.body, enters_lock))
                continue
            if isinstance(stmt, ast.If):
                stack.append((stmt.orelse, local_locked))
                stack.append((stmt.body, local_locked))
                continue
            if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                stack.append((stmt.orelse, local_locked))
                stack.append((stmt.body, local_locked))
                continue
            if isinstance(stmt, _TRY_NODE_TYPES):
                stack.append((stmt.finalbody, local_locked))
                stack.append((stmt.orelse, local_locked))
                for handler in reversed(stmt.handlers):
                    stack.append((handler.body, local_locked))
                stack.append((stmt.body, local_locked))
                if _block_releases_lock(stmt.finalbody):
                    local_locked = is_locked
                continue
            if isinstance(stmt, ast.Match):
                for case in reversed(stmt.cases):
                    stack.append((case.body, local_locked))
                continue
            if local_locked:
                continue
            for sub in _iter_expr_nodes_no_lambda(stmt):
                if isinstance(sub, ast.Call):
                    chain = _attr_chain(sub.func)
                    if (
                        chain
                        and len(chain) == 2
                        and chain[0] == "self"
                        and chain[1] in private_mutators
                    ):
                        calls.append((sub, chain[1]))
    return calls


def _is_concurrent_handler_name(name: str) -> bool:
    """Returns True for concurrent coordinator handler method names."""
    low = name.lower()
    if low in CONCURRENT_HANDLER_EXACT:
        return True
    return any(low.startswith(pref) for pref in CONCURRENT_HANDLER_PREFIXES)


def _collect_nested_defs_in_stmts(
    stmts: Sequence[ast.stmt],
) -> dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Collects nested function/async-function closures defined inside stmts."""
    nested: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]] = {}
    stack: list[ast.stmt] = list(reversed(stmts))
    while stack:
        stmt = stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            nested.setdefault(stmt.name, []).append(stmt)
            continue
        if isinstance(stmt, ast.ClassDef):
            continue
        if isinstance(stmt, (ast.If, ast.For, ast.AsyncFor, ast.While)):
            stack.extend(reversed(stmt.orelse))
            stack.extend(reversed(stmt.body))
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            stack.extend(reversed(stmt.body))
        elif isinstance(stmt, _TRY_NODE_TYPES):
            stack.extend(reversed(stmt.finalbody))
            stack.extend(reversed(stmt.orelse))
            for handler in reversed(stmt.handlers):
                stack.extend(reversed(handler.body))
            stack.extend(reversed(stmt.body))
        elif isinstance(stmt, ast.Match):
            for case in reversed(stmt.cases):
                stack.extend(reversed(case.body))
    return nested


def _extract_spawned_target_expr(
    call: ast.Call,
    aliases: dict[str, str],
    queue_attrs: set[str],
) -> tuple[bool, ast.AST | None]:
    """Returns (is_thread_or_executor_spawn, target_callable_expr)."""
    resolved = _resolve_dotted(call.func, aliases) or ""
    chain = _attr_chain(call.func)
    tail = chain[-1] if chain else ""

    if resolved in THREAD_SPAWN_TARGETS or tail in (
        "Thread",
        "ThreadPoolExecutor",
        "Timer",
        "start_new_thread",
    ):
        for kw in call.keywords:
            if kw.arg in ("target", "function"):
                return True, kw.value
        if tail == "Thread" and len(call.args) >= 2:
            return True, call.args[1]
        if tail == "Timer" and len(call.args) >= 2:
            return True, call.args[1]
        if tail == "start_new_thread" and call.args:
            return True, call.args[0]
        return True, None

    if tail == "submit":
        # Avoid treating Singular Update Queue `.submit(...)` calls as thread spawns.
        if chain and len(chain) >= 2:
            recv = chain[-2]
            if recv in queue_attrs or _is_queue_attr_name(recv):
                return False, None
        target_expr: ast.AST | None = None
        if call.args:
            target_expr = call.args[0]
        else:
            for kw in call.keywords:
                if kw.arg == "fn":
                    target_expr = kw.value
                    break
        if target_expr is not None:
            return True, target_expr
    return False, None


def _audit_dcp05_class(
    cls: ast.ClassDef,
    aliases: dict[str, str],
    rel_path: str,
) -> list[Finding]:
    """Enforces DCP05 per mutating handler method and spawned closure in coordinators."""
    if not _name_has_any_token(cls.name, DCP05_CLASS_TOKENS):
        return []
    if _is_protocol_or_abc_class(cls):
        return []

    methods: list[ast.FunctionDef | ast.AsyncFunctionDef] = [
        item
        for item in cls.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    if not methods:
        return []

    queue_attrs = _class_queue_attrs(cls, aliases)
    lock_attrs = _class_lock_attrs(cls, aliases)
    sync_attrs = _class_sync_primitive_attrs(cls, aliases)

    spawns_threads = False
    thread_target_methods: set[str] = set()
    spawned_closures: list[
        tuple[
            ast.FunctionDef | ast.AsyncFunctionDef,
            ast.FunctionDef | ast.AsyncFunctionDef,
        ]
    ] = []
    spawned_lambdas: list[
        tuple[ast.FunctionDef | ast.AsyncFunctionDef, ast.Lambda]
    ] = []
    seen_closure_ids: set[int] = set()
    has_concurrent_handler = False

    for meth in methods:
        if _is_concurrent_handler_name(meth.name):
            has_concurrent_handler = True
        nested_defs = _collect_nested_defs_in_stmts(meth.body)
        for node in _iter_func_nodes(meth):
            if not isinstance(node, ast.Call):
                continue
            is_spawn, target_expr = _extract_spawned_target_expr(
                node, aliases, queue_attrs
            )
            if not is_spawn:
                continue
            spawns_threads = True
            if target_expr is None:
                continue
            if isinstance(target_expr, ast.Lambda):
                spawned_lambdas.append((meth, target_expr))
                continue
            tchain = _attr_chain(target_expr)
            if tchain and len(tchain) == 2 and tchain[0] == "self":
                thread_target_methods.add(tchain[1])
            elif (
                isinstance(target_expr, ast.Name)
                and target_expr.id in nested_defs
            ):
                for closure in nested_defs[target_expr.id]:
                    if id(closure) not in seen_closure_ids:
                        seen_closure_ids.add(id(closure))
                        spawned_closures.append((meth, closure))

    if not spawns_threads and not has_concurrent_handler:
        return []

    # Identify private helper methods that perform unguarded state mutations
    # (excluding single-threaded Singular Update Queue consumer loops).
    private_mutators: set[str] = set()
    for meth in methods:
        if not meth.name.startswith("_") or meth.name.startswith("__"):
            continue
        if _method_is_queue_consumer(meth, queue_attrs):
            continue
        if _find_unguarded_mutations(
            meth.body, queue_attrs, lock_attrs, sync_attrs, locked=False
        ):
            private_mutators.add(meth.name)

    findings: list[Finding] = []
    for meth in methods:
        if meth.name in ("__init__", "__new__", "__repr__", "__str__"):
            continue
        if _is_stub_body(meth.body):
            continue

        is_handler = _is_concurrent_handler_name(meth.name)
        is_thread_target = meth.name in thread_target_methods
        is_public = not meth.name.startswith("_")

        if not (is_handler or is_thread_target or is_public):
            continue

        # Exempt single-consumer Singular Update Queue worker loops when not
        # exposed as external concurrent handlers.
        if not is_handler and _method_is_queue_consumer(meth, queue_attrs):
            continue

        direct_unguarded = _find_unguarded_mutations(
            meth.body, queue_attrs, lock_attrs, sync_attrs, locked=False
        )
        helper_unguarded = _find_unlocked_private_helper_calls(
            meth.body, private_mutators, lock_attrs, locked=False
        )

        if direct_unguarded:
            first_node, mut_kind = direct_unguarded[0]
            start, end = _node_span(first_node)
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DCP05",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{start}",
                    message=(
                        f"Concurrent handler `{cls.name}.{meth.name}` mutates "
                        f"`{mut_kind}` without a lock guard or Singular Update Queue."
                    ),
                    instruction=(
                        f"Serialize state mutations in `{cls.name}.{meth.name}` "
                        "through a Singular Update Queue (`queue.Queue` + single "
                        "worker thread) or guard them inside `with self._lock:`."
                    ),
                    span_start=start,
                    span_end=end,
                )
            )
        elif helper_unguarded:
            first_call, helper_name = helper_unguarded[0]
            start, end = _node_span(first_call)
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DCP05",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{start}",
                    message=(
                        f"Concurrent handler `{cls.name}.{meth.name}` invokes "
                        f"mutating helper `self.{helper_name}()` without holding "
                        "a lock or routing through a Singular Update Queue."
                    ),
                    instruction=(
                        f"Wrap the `self.{helper_name}()` call in `with self._lock:` "
                        "or enqueue the update onto a Singular Update Queue."
                    ),
                    span_start=start,
                    span_end=end,
                )
            )

    # Audit nested local closures spawned via Thread(target=fn) / executor.submit(fn).
    for owner_meth, closure in spawned_closures:
        if _is_stub_body(closure.body):
            continue
        if _method_is_queue_consumer(closure, queue_attrs):
            continue
        direct_unguarded = _find_unguarded_mutations(
            closure.body, queue_attrs, lock_attrs, sync_attrs, locked=False
        )
        helper_unguarded = _find_unlocked_private_helper_calls(
            closure.body, private_mutators, lock_attrs, locked=False
        )
        if direct_unguarded:
            first_node, mut_kind = direct_unguarded[0]
            start, end = _node_span(first_node)
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DCP05",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{start}",
                    message=(
                        f"Spawned worker closure `{closure.name}` in "
                        f"`{cls.name}.{owner_meth.name}` mutates `{mut_kind}` "
                        "without a lock guard or Singular Update Queue."
                    ),
                    instruction=(
                        f"Guard state mutations inside `{closure.name}` with "
                        "`with self._lock:` or enqueue updates onto a Singular "
                        "Update Queue."
                    ),
                    span_start=start,
                    span_end=end,
                )
            )
        elif helper_unguarded:
            first_call, helper_name = helper_unguarded[0]
            start, end = _node_span(first_call)
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DCP05",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{start}",
                    message=(
                        f"Spawned worker closure `{closure.name}` in "
                        f"`{cls.name}.{owner_meth.name}` calls mutating helper "
                        f"`self.{helper_name}()` without holding a lock."
                    ),
                    instruction=(
                        f"Acquire `with self._lock:` inside `{closure.name}` "
                        f"around `self.{helper_name}()` or route mutations "
                        "through a Singular Update Queue."
                    ),
                    span_start=start,
                    span_end=end,
                )
            )

    # Audit lambda targets passed directly to Thread / executor.submit.
    for owner_meth, lam in spawned_lambdas:
        synthetic_stmt = ast.Expr(value=lam.body)
        direct_unguarded = _find_unguarded_mutations(
            [synthetic_stmt], queue_attrs, lock_attrs, sync_attrs, locked=False
        )
        helper_unguarded = _find_unlocked_private_helper_calls(
            [synthetic_stmt], private_mutators, lock_attrs, locked=False
        )
        if direct_unguarded or helper_unguarded:
            start, end = _node_span(lam)
            target_desc = (
                direct_unguarded[0][1]
                if direct_unguarded
                else f"self.{helper_unguarded[0][1]}()"
            )
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DCP05",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{start}",
                    message=(
                        f"Spawned lambda worker in `{cls.name}.{owner_meth.name}` "
                        f"mutates `{target_desc}` without a lock guard or "
                        "Singular Update Queue."
                    ),
                    instruction=(
                        "Replace the unguarded lambda worker with a locked "
                        "method or enqueue state updates onto a Singular Update Queue."
                    ),
                    span_start=start,
                    span_end=end,
                )
            )

    return findings


# ---------------------------------------------------------------------------
# DCP06: Replicated Log Reader High-Water Mark Checks
# ---------------------------------------------------------------------------


def _is_log_reader_name(name: str) -> bool:
    """Returns True if method/function name is a replicated-log reader."""
    low = name.lower()
    return any(low.startswith(pref) for pref in LOG_READER_PREFIXES)


def _is_hwm_ident_node(node: ast.AST) -> bool:
    """Returns True if node directly names a High-Water Mark / commit index."""
    if isinstance(node, ast.Name):
        return node.id.lstrip("_").lower() in HWM_GUARD_NAMES
    if isinstance(node, ast.Attribute):
        return node.attr.lstrip("_").lower() in HWM_GUARD_NAMES
    return False


def _expr_uses_hwm_non_format(
    expr: ast.AST | None,
    hwm_vars: frozenset[str],
) -> bool:
    """Returns True if expr uses HWM / derived bound outside formatting/logging."""
    if expr is None:
        return False
    stack: list[ast.AST] = [expr]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.JoinedStr):
            continue
        if (
            isinstance(cur, ast.BinOp)
            and isinstance(cur.op, ast.Mod)
            and isinstance(cur.left, ast.Constant)
            and isinstance(cur.left.value, str)
        ):
            continue
        if isinstance(cur, ast.Call):
            if _is_logging_or_non_forwarding_call(cur):
                chain = _attr_chain(cur.func)
                # Allow numeric conversions like int(self.hwm), reject print/str/format/log.
                if not (chain and len(chain) == 1 and chain[0] in ("int", "float")):
                    continue
            if (
                isinstance(cur.func, ast.Attribute)
                and cur.func.attr == "format"
            ):
                continue
        if _is_hwm_ident_node(cur):
            return True
        if isinstance(cur, ast.Name) and cur.id in hwm_vars:
            return True
        stack.extend(ast.iter_child_nodes(cur))
    return False


def _has_behavioral_hwm_clamp(body_nodes: Sequence[ast.AST]) -> bool:
    """Returns True only if HWM participates in a clamping/bounding expression.

    Accepts slicing, subscripting, comparison, if/assert guards, min()/range()/
    islice() bounds, or derived bound variables used in those constructs;
    rejects logging, formatting, printing, or unused variable assignment.
    """
    hwm_vars: set[str] = set()
    changed = True
    while changed:
        changed = False
        frozen = frozenset(hwm_vars)
        for node in body_nodes:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                tgt = node.targets[0]
                if (
                    isinstance(tgt, ast.Name)
                    and tgt.id not in hwm_vars
                    and _expr_uses_hwm_non_format(node.value, frozen)
                ):
                    hwm_vars.add(tgt.id)
                    changed = True
            elif (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.value is not None
                and node.target.id not in hwm_vars
                and _expr_uses_hwm_non_format(node.value, frozen)
            ):
                hwm_vars.add(node.target.id)
                changed = True

    hwm_frozen = frozenset(hwm_vars)
    for node in body_nodes:
        if isinstance(node, ast.Slice):
            if (
                _expr_uses_hwm_non_format(node.lower, hwm_frozen)
                or _expr_uses_hwm_non_format(node.upper, hwm_frozen)
                or _expr_uses_hwm_non_format(node.step, hwm_frozen)
            ):
                return True
        elif isinstance(node, ast.Subscript):
            if _expr_uses_hwm_non_format(node.slice, hwm_frozen):
                return True
        elif isinstance(node, ast.Compare):
            if _expr_uses_hwm_non_format(node, hwm_frozen):
                return True
        elif isinstance(node, (ast.If, ast.Assert, ast.IfExp)):
            if _expr_uses_hwm_non_format(node.test, hwm_frozen):
                return True
        elif isinstance(node, ast.Call):
            chain = _attr_chain(node.func)
            if chain and chain[-1] in ("min", "range", "islice"):
                call_args = [*node.args, *(kw.value for kw in node.keywords)]
                if any(
                    _expr_uses_hwm_non_format(arg, hwm_frozen)
                    for arg in call_args
                ):
                    return True
    return False


def _class_logger_attrs(cls: ast.ClassDef, aliases: dict[str, str]) -> set[str]:
    """Collects `self.<attr>` names initialized/annotated as standard loggers."""
    log_attrs: set[str] = set()
    for item in cls.body:
        if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in _iter_func_nodes(item):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                resolved = _resolve_dotted(node.value.func, aliases) or ""
                chain = _attr_chain(node.value.func)
                tail = chain[-1] if chain else ""
                if resolved in LOGGER_CONSTRUCTOR_TARGETS or tail in (
                    "getLogger",
                    "get_logger",
                    "LoggerAdapter",
                ):
                    for tgt in node.targets:
                        for attr, is_sub in _extract_self_attr_target(tgt):
                            if not is_sub:
                                log_attrs.add(attr)
            elif (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Attribute)
                and isinstance(node.target.value, ast.Name)
                and node.target.value.id == "self"
            ):
                if node.value is not None and isinstance(node.value, ast.Call):
                    resolved = _resolve_dotted(node.value.func, aliases) or ""
                    chain = _attr_chain(node.value.func)
                    tail = chain[-1] if chain else ""
                    if resolved in LOGGER_CONSTRUCTOR_TARGETS or tail in (
                        "getLogger",
                        "get_logger",
                        "LoggerAdapter",
                    ):
                        log_attrs.add(node.target.attr)
                ann_chain = _attr_chain(node.annotation)
                if ann_chain and ann_chain[-1] in ("Logger", "LoggerAdapter"):
                    log_attrs.add(node.target.attr)
    return log_attrs


def _find_replicated_log_accesses(
    body_nodes: Sequence[ast.AST],
    logger_attrs: frozenset[str] = frozenset(),
) -> list[ast.AST]:
    """Finds read accesses to `self.log`/`self.entries`, excluding logger method calls."""
    # Identify `self.log`/`self._log` nodes used strictly as receivers of
    # standard Python logger calls like `self._log.info(...)` / `self.log.debug(...)`.
    logger_receiver_ids: set[int] = set()
    for node in body_nodes:
        if (
            isinstance(node, ast.Attribute)
            and node.attr in LOGGER_METHOD_NAMES
            and isinstance(node.value, ast.Attribute)
            and isinstance(node.value.value, ast.Name)
            and node.value.value.id == "self"
            and node.value.attr in ("log", "_log")
        ):
            logger_receiver_ids.add(id(node.value))

    accesses: list[ast.AST] = []
    for node in body_nodes:
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "self"
            and node.attr in REPLICATED_LOG_ATTRS
            and node.attr not in logger_attrs
            and isinstance(node.ctx, ast.Load)
            and id(node) not in logger_receiver_ids
        ):
            accesses.append(node)
    return accesses


def _audit_dcp06_function(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_path: str,
    enclosing_class_name: str | None,
    logger_attrs: frozenset[str] = frozenset(),
) -> list[Finding]:
    """Enforces DCP06 on replicated-log reader methods lacking High-Water Mark clamp."""
    if not _is_log_reader_name(func.name) or _is_stub_body(func.body):
        return []
    body_nodes = _iter_func_nodes(func)
    accesses = _find_replicated_log_accesses(body_nodes, logger_attrs)
    if not accesses:
        return []
    if _has_behavioral_hwm_clamp(body_nodes):
        return []

    first_access = accesses[0]
    start, end = _node_span(first_access)
    qual_name = (
        f"{enclosing_class_name}.{func.name}"
        if enclosing_class_name
        else func.name
    )
    return [
        Finding(
            severity="ERROR",
            code="DCP06",
            wall="W2-Parity",
            path=f"{rel_path}:{start}",
            message=(
                f"Replicated-log reader `{qual_name}` reads log entries without "
                "enforcing a High-Water Mark / commit index bound."
            ),
            instruction=(
                f"Clamp slices, indexes, and returned entries in `{qual_name}` "
                "at or below `self.high_water_mark` / `self.commit_index` so "
                "uncommitted entries are never served to clients."
            ),
            span_start=start,
            span_end=end,
        )
    ]


# ---------------------------------------------------------------------------
# Module-Level AST Audit Orchestration
# ---------------------------------------------------------------------------


def _audit_nested_functions_iter(
    root_func: ast.FunctionDef | ast.AsyncFunctionDef,
    base_aliases: dict[str, str],
    base_consts: dict[str, Any],
    rel_path: str,
    in_coord_storage: bool,
    enclosing_class_name: str | None,
    logger_attrs: frozenset[str],
) -> list[Finding]:
    """Iteratively audits nested closures inside root_func (zero recursion)."""
    findings: list[Finding] = []
    worklist: list[
        tuple[
            ast.FunctionDef | ast.AsyncFunctionDef,
            dict[str, str],
            dict[str, Any],
        ]
    ] = []

    for defs in _collect_nested_defs_in_stmts(root_func.body).values():
        for nested in defs:
            worklist.append((nested, base_aliases, base_consts))

    while worklist:
        fn, cur_aliases, cur_consts = worklist.pop()
        fn_aliases = _build_import_aliases(fn.body, cur_aliases)
        fn_consts = _collect_simple_constants(fn.body, fn_aliases, cur_consts)
        fn_nodes = _iter_func_nodes(fn)
        qual_name = (
            f"{enclosing_class_name}.{fn.name}"
            if enclosing_class_name
            else fn.name
        )
        if in_coord_storage and _is_write_method_name(fn.name):
            findings.extend(_audit_dcp02_function(fn, rel_path, qual_name))
        findings.extend(
            _audit_dcp03_calls_in_nodes(
                fn_nodes, fn_aliases, fn_consts, rel_path
            )
        )
        findings.extend(
            _audit_dcp04_function(
                fn, fn_aliases, rel_path, enclosing_class_name
            )
        )
        findings.extend(
            _audit_dcp06_function(
                fn, rel_path, enclosing_class_name, logger_attrs
            )
        )
        for defs in _collect_nested_defs_in_stmts(fn.body).values():
            for child in defs:
                worklist.append((child, fn_aliases, fn_consts))

    return findings


def _audit_python_module(
    tree: ast.Module,
    rel_path: str,
    class_path: str,
) -> list[Finding]:
    """Runs DCP02, DCP03, DCP04, DCP05, and DCP06 AST checks on one Python module."""
    findings: list[Finding] = []
    aliases = _build_import_aliases(tree.body)
    mod_consts = _collect_simple_constants(tree.body, aliases, {})
    in_coord_storage_module = _name_has_any_token(
        class_path, COORD_STORAGE_TOKENS
    )

    # Top-level statements (outside functions/classes) for DCP03.
    top_nodes: list[ast.AST] = []
    for stmt in tree.body:
        if isinstance(
            stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        top_nodes.extend(_iter_expr_nodes(stmt))
    findings.extend(
        _audit_dcp03_calls_in_nodes(top_nodes, aliases, mod_consts, rel_path)
    )

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_aliases = _build_import_aliases(stmt.body, aliases)
            local_consts = _collect_simple_constants(
                stmt.body, fn_aliases, mod_consts
            )
            f_nodes = _iter_func_nodes(stmt)
            if in_coord_storage_module and _is_write_method_name(stmt.name):
                findings.extend(
                    _audit_dcp02_function(stmt, rel_path, stmt.name)
                )
            findings.extend(
                _audit_dcp03_calls_in_nodes(
                    f_nodes, fn_aliases, local_consts, rel_path
                )
            )
            findings.extend(
                _audit_dcp04_function(stmt, fn_aliases, rel_path, None)
            )
            findings.extend(_audit_dcp06_function(stmt, rel_path, None))
            findings.extend(
                _audit_nested_functions_iter(
                    stmt,
                    fn_aliases,
                    local_consts,
                    rel_path,
                    in_coord_storage_module,
                    None,
                    frozenset(),
                )
            )

        elif isinstance(stmt, ast.ClassDef):
            in_coord_storage_class = (
                in_coord_storage_module
                or _name_has_any_token(stmt.name, COORD_STORAGE_TOKENS)
            )
            is_abstract_cls = _is_protocol_or_abc_class(stmt)
            cls_consts = _collect_simple_constants(
                stmt.body, aliases, mod_consts
            )
            logger_attrs = frozenset(_class_logger_attrs(stmt, aliases))

            findings.extend(_audit_dcp05_class(stmt, aliases, rel_path))

            for member in stmt.body:
                if not isinstance(
                    member, (ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    continue
                meth_aliases = _build_import_aliases(member.body, aliases)
                meth_consts = _collect_simple_constants(
                    member.body, meth_aliases, cls_consts
                )
                m_nodes = _iter_func_nodes(member)
                qual_name = f"{stmt.name}.{member.name}"

                if (
                    not is_abstract_cls
                    and in_coord_storage_class
                    and _is_write_method_name(member.name)
                ):
                    findings.extend(
                        _audit_dcp02_function(member, rel_path, qual_name)
                    )
                findings.extend(
                    _audit_dcp03_calls_in_nodes(
                        m_nodes, meth_aliases, meth_consts, rel_path
                    )
                )
                findings.extend(
                    _audit_dcp04_function(
                        member, meth_aliases, rel_path, stmt.name
                    )
                )
                findings.extend(
                    _audit_dcp06_function(
                        member, rel_path, stmt.name, logger_attrs
                    )
                )
                findings.extend(
                    _audit_nested_functions_iter(
                        member,
                        meth_aliases,
                        meth_consts,
                        rel_path,
                        not is_abstract_cls and in_coord_storage_class,
                        stmt.name,
                        logger_attrs,
                    )
                )

    return findings


# ---------------------------------------------------------------------------
# Git Diff & Changed-Files Scoping (--diff-only / --changed-files)
# ---------------------------------------------------------------------------


def _run_git(cwd: pathlib.Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Runs read-only git command safely with UTF-8 replacement decoding."""
    try:
        return subprocess.run(
            ["git", "-C", str(cwd), "-c", "core.quotepath=false", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as err:
        raise FatalCliError(
            "GIT_DIFF_ERROR",
            f"Failed to execute git command: {err}",
            "Verify git is installed and accessible, or use --changed-files.",
        ) from err


def _unescape_git_path(raw: str) -> str:
    """Decodes git C-quoted paths (e.g., filenames with literal quotes/backslashes)."""
    if len(raw) < 2 or not (raw.startswith('"') and raw.endswith('"')):
        return raw
    inner = raw[1:-1]
    out = bytearray()
    i = 0
    n = len(inner)
    escape_map = {
        "a": 7,
        "b": 8,
        "t": 9,
        "n": 10,
        "v": 11,
        "f": 12,
        "r": 13,
        '"': 34,
        "\\": 92,
    }
    while i < n:
        ch = inner[i]
        if ch == "\\" and i + 1 < n:
            nxt = inner[i + 1]
            if nxt in escape_map:
                out.append(escape_map[nxt])
                i += 2
                continue
            if (
                i + 3 < n
                and inner[i + 1 : i + 4].isdigit()
                and all(c in "01234567" for c in inner[i + 1 : i + 4])
            ):
                out.append(int(inner[i + 1 : i + 4], 8))
                i += 4
                continue
        out.extend(ch.encode("utf-8"))
        i += 1
    return out.decode("utf-8", errors="replace")


def _parse_unified_diff(
    diff_text: str,
    git_root: pathlib.Path,
) -> dict[pathlib.Path, set[int] | None]:
    """Parses `git diff -M --unified=0` output into {abs_path: changed_lines|None}."""
    changed: dict[pathlib.Path, set[int] | None] = {}
    cur_file: pathlib.Path | None = None
    is_rename_or_copy = False

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            cur_file = None
            is_rename_or_copy = False
        elif line.startswith(("rename to ", "copy to ")):
            raw_target = _unescape_git_path(line.split(" ", 2)[2].strip())
            fp = (git_root / raw_target).resolve()
            changed[fp] = None
            cur_file = fp
            is_rename_or_copy = True
        elif line.startswith("+++ "):
            raw_target = line[4:].split("\t", 1)[0]
            if raw_target == "/dev/null":
                cur_file = None
                continue
            raw_target = _unescape_git_path(raw_target)
            if raw_target.startswith("b/"):
                raw_target = raw_target[2:]
            cur_file = (git_root / raw_target).resolve()
            if is_rename_or_copy:
                changed[cur_file] = None
            elif cur_file not in changed:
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
    """Merges git diff maps while giving None (full-file) precedence."""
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
    """Collects tracked+untracked diff maps for audited roots (fail-closed exit 2)."""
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
                        "Pass a valid commit/branch to --base-ref or specify "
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
            for rel in untracked_proc.stdout.splitlines():
                if not rel:
                    continue
                fp = (groot / _unescape_git_path(rel)).resolve()
                if fp.is_file():
                    combined[fp] = None

    return combined


def _is_within_root(candidate: pathlib.Path, root: pathlib.Path) -> bool:
    """Returns True if resolved candidate lies within resolved root."""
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
            "Pass comma-separated file paths inside <path>, or omit --changed-files.",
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
                f"Changed file {item!r} resolves outside audited target scope.",
                "Restrict --changed-files entries strictly to files inside <path>.",
            )
        resolved_map[matched] = None

    return resolved_map


def _span_intersects_lines(
    span_start: int | None,
    span_end: int | None,
    changed_lines: set[int] | None,
) -> bool:
    """Returns True if finding span intersects changed_lines (None = full file)."""
    if changed_lines is None or span_start is None:
        return True
    if not changed_lines:
        return False
    end = span_end if span_end is not None else span_start
    return any(ln in changed_lines for ln in range(span_start, end + 1))


# ---------------------------------------------------------------------------
# CLI Parsing, Execution & Output Rendering
# ---------------------------------------------------------------------------


def _render_text(report: dict[str, Any]) -> str:
    """Renders a concise human-readable report."""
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
    """Parses CLI options with JSON-aware usage error handling."""
    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Read-only cluster config and AST gate for distributed coordination "
            "and consensus invariants (DCP01-DCP06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Repository root, source directory, Python file, or cluster_config.json to audit.",
    )
    parser.add_argument(
        "--config",
        "--cluster-config",
        dest="config",
        metavar="PATH",
        help=(
            "Optional path to cluster_config.json (auto-discovered at "
            "<path>/cluster_config.json when omitted)."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope AST findings (DCP02-DCP06) to changed git files/lines while "
            "keeping cluster_config.json manifest rules active."
        ),
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only comparison (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        help="Comma-separated explicit changed file paths within <path>.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (DCP05) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits cluster configurations and Python modules against DCP01-DCP06.

    Args:
        args: The parsed command-line options namespace specifying the target
            path, optional cluster config, diff scope, and strictness flags.

    Returns:
        A tuple of `(exit_code, report)` where `exit_code` is 0 when no errors
        are found or 1 otherwise, and `report` is the structured audit summary
        dictionary.

    Raises:
        FatalCliError: If the target path, cluster configuration, git diff
            state, or Python source file is missing, unreadable, or invalid.
        RecursionError: If a Python source file exceeds the AST parser nesting
            limit.
    """
    target_raw = pathlib.Path(args.path)
    if not target_raw.exists() and not target_raw.is_symlink():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing repository root, source directory, or file path.",
        )
    try:
        target_res = target_raw.resolve(strict=True)
    except OSError as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Target path is unreadable: {args.path} ({err})",
            "Verify target path permissions and symlink integrity.",
        ) from err

    config_path, config_display = _resolve_config_path(
        args.config, target_raw, target_res
    )

    config_data: dict[str, Any] | None = None
    if config_path is not None and config_display is not None:
        raw_cfg = _load_strict_json(config_path, config_display)
        config_data = _validate_config_containers(raw_cfg, config_display)

    audited_roots = [target_res]
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_set: set[str] = set()
    all_findings: list[Finding] = []

    # 1. Manifest-wide checks on cluster_config.json (always active when loaded).
    if config_data is not None and config_display is not None:
        checked_set.add(config_display)
        all_findings.extend(_audit_cluster_config(config_data, config_display))

    # 2. Python AST checks (DCP02-DCP06, diff-scoped when diff_map is active).
    py_files = _discover_py_files(target_res)
    for fp in py_files:
        rel = _display_path_for(fp, target_res)
        if target_res.is_dir() and fp.is_relative_to(target_res):
            rel_parts = fp.relative_to(target_res).parts
            if _has_skip_dir(rel_parts[:-1]):
                continue
        if _is_test_py_file(rel):
            continue
        class_path = _classification_path_parts(target_raw, fp, target_res)
        if diff_map is not None and fp not in diff_map:
            continue

        checked_set.add(rel)
        tree, _lines = _parse_python_file(fp, rel)
        file_findings = _audit_python_module(tree, rel, class_path)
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

    # Promote WARNING findings to ERROR under --strict.
    final_findings: list[Finding] = []
    for f in all_findings:
        if args.strict and f.severity == "WARNING":
            final_findings.append(dataclasses.replace(f, severity="ERROR"))
        else:
            final_findings.append(f)

    error_count = sum(1 for f in final_findings if f.severity == "ERROR")
    warning_count = sum(1 for f in final_findings if f.severity == "WARNING")
    passed = error_count == 0
    report: dict[str, Any] = {
        "tool": TOOL_NAME,
        "passed": passed,
        "error_count": error_count,
        "warning_count": warning_count,
        "diff_only": bool(args.diff_only or args.changed_files is not None),
        "checked_files": sorted(checked_set),
        "findings": [f.to_dict() for f in final_findings],
    }
    return (0 if passed else 1), report


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the distributed-coordination audit from command-line arguments.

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
            "PARSE_LIMIT_EXCEEDED",
            f"AST nesting exceeded recursion limit: {err}",
            "Simplify deeply nested Python expressions before re-running.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
