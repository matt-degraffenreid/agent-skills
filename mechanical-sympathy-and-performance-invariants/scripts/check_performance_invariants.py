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
"""Audits Python codebases and benchmarks for performance invariants (PRF01-PRF06).

Enforces mechanical sympathy, LMAX single-writer, Threshold Test, and
distribution-aware benchmarking invariants:
  PRF01  N+1 remote, database, or file I/O inside loops or comprehensions
  PRF02  Unbounded in-memory queue missing positive maxsize/maxlen backpressure
  PRF03  Naive average-only benchmark/budget, low sample count, or bad percentiles
  PRF04  Threshold Test regression failure against baseline or hard budget ceilings
  PRF05  Hot-loop O(N^2) string/bytes concat, list.insert(0), or loop re.compile
  PRF06  Multi-writer shared mutable state contention without lock or queue seam

Typical usage example:

    python3 -B check_performance_invariants.py . --strict --json
    python3 -B check_performance_invariants.py . --benchmark benchmark.json --baseline baseline.json --json
    python3 -B check_performance_invariants.py . --diff-only --base-ref HEAD --strict --json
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

TOOL_NAME = "check_performance_invariants"
DEFAULT_BENCHMARK_NAME = "benchmark.json"
DEFAULT_BASELINE_NAMES: tuple[str, ...] = ("baseline.json", "perf_budget.json")
DEFAULT_MIN_SAMPLES = 30
DEFAULT_MAX_REGRESSION_PCT = 10.0
FLOAT_TOLERANCE = 1e-9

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

HTTP_LIB_MODULES: frozenset[str] = frozenset({
    "requests",
    "httpx",
    "aiohttp",
})

HTTP_VERBS: frozenset[str] = frozenset({
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "request",
    "send",
})

HTTP_CLIENT_CTOR_SUFFIXES: tuple[str, ...] = (
    "requests.Session",
    "httpx.Client",
    "httpx.AsyncClient",
    "aiohttp.ClientSession",
    "urllib3.PoolManager",
    "urllib3.HTTPConnectionPool",
    "urllib3.HTTPSConnectionPool",
)

HTTP_RECEIVER_QUALIFIERS: frozenset[str] = frozenset({
    "http",
    "https",
    "httpx",
    "aiohttp",
    "requests",
    "rest",
    "api",
    "web",
})

HTTP_RECEIVER_NOUNS: frozenset[str] = frozenset({
    "client",
    "session",
    "requester",
    "fetcher",
})

DB_RECEIVER_TOKENS: frozenset[str] = frozenset({
    "cursor",
    "cur",
    "session",
    "sess",
    "conn",
    "connection",
    "db",
    "database",
    "tx",
    "txn",
    "transaction",
    "engine",
    "pool",
    "dao",
    "repo",
    "repository",
})

DB_QUERY_METHODS: frozenset[str] = frozenset({
    "execute",
    "scalar",
    "scalars",
    "query",
})

ORM_GET_EXACT_NAMES: frozenset[str] = frozenset({
    "session",
    "sess",
    "db",
    "database",
    "db_session",
    "async_session",
    "orm_session",
    "sql_session",
    "sa_session",
    "sqlalchemy_session",
})

ORM_GET_EXCLUDED_TOKENS: frozenset[str] = frozenset({
    "cache",
    "dict",
    "map",
    "mapping",
    "config",
    "settings",
    "data",
    "state",
    "headers",
    "cookie",
    "cookies",
    "flask",
})

DB_SESSION_CTOR_SUFFIXES: tuple[str, ...] = (
    "sqlalchemy.orm.Session",
    "sqlalchemy.ext.asyncio.AsyncSession",
    "Session",
    "AsyncSession",
    "SessionLocal",
    "AsyncSessionLocal",
)

PATH_IO_METHODS: frozenset[str] = frozenset({
    "read_text",
    "write_text",
    "read_bytes",
    "write_bytes",
})

BOUNDED_QUEUE_CTORS: frozenset[str] = frozenset({
    "queue.Queue",
    "queue.LifoQueue",
    "queue.PriorityQueue",
    "asyncio.Queue",
    "asyncio.LifoQueue",
    "asyncio.PriorityQueue",
    "multiprocessing.Queue",
    "multiprocessing.JoinableQueue",
})

UNBOUNDED_QUEUE_CTORS: frozenset[str] = frozenset({
    "queue.SimpleQueue",
    "multiprocessing.SimpleQueue",
})

DEQUE_QUEUE_NAME_TOKENS: frozenset[str] = frozenset({
    "queue",
    "queues",
    "buffer",
    "buffers",
    "ring",
    "backlog",
    "pending",
})

DEQUE_QUEUE_MODULE_TOKENS: frozenset[str] = frozenset({
    "queue",
    "queues",
    "worker",
    "workers",
    "pipeline",
    "pipelines",
})

CONCURRENCY_MODULES: frozenset[str] = frozenset({
    "threading",
    "concurrent.futures",
    "multiprocessing",
})

CONCURRENCY_PRIMITIVE_CTORS: frozenset[str] = frozenset({
    "threading.Thread",
    "threading.Lock",
    "threading.RLock",
    "threading.Semaphore",
    "threading.BoundedSemaphore",
    "threading.Condition",
    "threading.Barrier",
    "threading.Event",
    "concurrent.futures.ThreadPoolExecutor",
    "concurrent.futures.ProcessPoolExecutor",
    "multiprocessing.Process",
    "multiprocessing.Lock",
    "multiprocessing.RLock",
    "multiprocessing.Semaphore",
    "asyncio.Lock",
    "asyncio.Semaphore",
    "asyncio.BoundedSemaphore",
    "asyncio.Condition",
    "asyncio.TaskGroup",
})

LOCK_CTOR_QUALIFIED: frozenset[str] = frozenset({
    "threading.Lock",
    "threading.RLock",
    "threading.Semaphore",
    "threading.BoundedSemaphore",
    "threading.Condition",
    "multiprocessing.Lock",
    "multiprocessing.RLock",
    "multiprocessing.Semaphore",
    "asyncio.Lock",
    "asyncio.Semaphore",
    "asyncio.BoundedSemaphore",
    "asyncio.Condition",
})

LOCK_NAME_TOKENS: frozenset[str] = frozenset({
    "lock",
    "locks",
    "rlock",
    "mutex",
    "sem",
    "semaphore",
    "cond",
    "condition",
    "guard",
})

MUTATING_CONTAINER_METHODS: frozenset[str] = frozenset({
    "append",
    "appendleft",
    "extend",
    "extendleft",
    "insert",
    "pop",
    "popleft",
    "popitem",
    "clear",
    "update",
    "remove",
    "add",
    "discard",
    "setdefault",
    "sort",
    "reverse",
})

MUTABLE_CONTAINER_CTORS: frozenset[str] = frozenset({
    "dict",
    "list",
    "set",
    "bytearray",
    "collections.defaultdict",
    "collections.Counter",
    "collections.OrderedDict",
    "collections.deque",
})

MUTABLE_TYPE_NAMES: frozenset[str] = frozenset({
    "dict",
    "Dict",
    "list",
    "List",
    "set",
    "Set",
    "defaultdict",
    "DefaultDict",
    "Counter",
    "OrderedDict",
    "deque",
    "bytearray",
})

MEAN_METRIC_KEYS: tuple[str, ...] = (
    "mean_ms",
    "mean",
    "avg_ms",
    "avg",
    "average_ms",
    "average",
)

BUDGET_MEAN_KEYS: tuple[str, ...] = (
    "mean_ms",
    "mean",
    "avg_ms",
    "avg",
    "average_ms",
    "average",
    "max_mean_ms",
    "max_mean",
    "baseline_mean_ms",
    "baseline_mean",
    "max_avg_ms",
    "max_avg",
    "baseline_avg_ms",
    "baseline_avg",
)

BUDGET_TAIL_KEYS: tuple[str, ...] = (
    "baseline_p95_ms",
    "baseline_p95",
    "baseline_p99_ms",
    "baseline_p99",
    "max_p95_ms",
    "max_p95",
    "max_p99_ms",
    "max_p99",
)

UNPREFIXED_BUDGET_TAIL_KEYS: tuple[str, ...] = (
    "p95_ms",
    "p95",
    "p99_ms",
    "p99",
)

BUDGET_NUMERIC_KEYS: tuple[str, ...] = (
    "baseline_p95_ms",
    "baseline_p95",
    "baseline_p99_ms",
    "baseline_p99",
    "max_p95_ms",
    "max_p95",
    "max_p99_ms",
    "max_p99",
    "baseline_throughput_rps",
    "baseline_throughput",
    "min_throughput_rps",
    "min_throughput",
    "max_regression_pct",
    *BUDGET_MEAN_KEYS,
)

BENCHMARK_NUMERIC_KEYS: tuple[str, ...] = (
    "sample_count",
    "p50_ms",
    "p50",
    "p95_ms",
    "p95",
    "p99_ms",
    "p99",
    "throughput_rps",
    "throughput",
    *MEAN_METRIC_KEYS,
)

TAIL_PERCENTILE_RE = re.compile(
    r"(?:^|[^a-z0-9])(p(?:90|95|99|999|99_9)|quantiles?|percentiles?)(?:$|[^a-z0-9])",
    re.IGNORECASE,
)
METRIC_KEY_STR_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
LOGGING_METHODS: frozenset[str] = frozenset({
    "debug",
    "info",
    "warning",
    "warn",
    "error",
    "critical",
    "exception",
    "log",
})
UNARY_ASSERT_METHODS: frozenset[str] = frozenset({
    "assertTrue",
    "assertFalse",
    "assertIsNone",
    "assertIsNotNone",
})

MEAN_FUNC_NAMES: frozenset[str] = frozenset({
    "mean",
    "fmean",
    "avg",
    "average",
    "statistics.mean",
    "statistics.fmean",
    "numpy.mean",
    "np.mean",
})

MEAN_IDENT_NAMES: frozenset[str] = frozenset({
    "mean",
    "avg",
    "average",
    "mean_ms",
    "avg_ms",
    "average_ms",
    "mean_latency",
    "avg_latency",
    "average_latency",
    "mean_duration",
    "avg_duration",
})

DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
TOKEN_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\b)|\d+")
PERF_FUNC_NAME_RE = re.compile(
    r"^(?:bench_|benchmark_|perf_|"
    r"(?:check|assert|verify|compare|evaluate|test)_.*"
    r"(?:latency|perf|performance|throughput|timing|duration|benchmark)$|"
    r".*(?:_benchmark|_perf_check|_latency_check)$)",
    re.IGNORECASE,
)


class FatalCliError(Exception):
    """Represents a fail-closed exit-2 error with remediation guidance.

    Attributes:
        code: The machine-readable error code.
        message: The human-readable summary of the failure.
        instruction: The remediation guidance for resolving the error.
    """

    def __init__(self, code: str, message: str, instruction: str) -> None:
        """Creates a fatal CLI error with structured remediation guidance.

        Args:
            code: The machine-readable error code.
            message: The human-readable summary of the failure.
            instruction: The remediation guidance for resolving the error.
        """
        super().__init__(message)
        self.code = code
        self.message = message
        self.instruction = instruction


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic performance-invariant audit finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `PRF01` through `PRF06`.
        wall: The architectural guardrail category for the finding.
        path: The portable display path, optionally suffixed with a line number.
        message: The description of the detected violation.
        instruction: The actionable remediation guidance.
        span_start: Optional. The 1-based starting line number of the finding.
            Defaults to None.
        span_end: Optional. The 1-based ending line number of the finding.
            Defaults to None.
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
        """Converts the finding to the shared six-key JSON dictionary.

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
class ImportAliases:
    """Stores module-level import aliases resolved from a Python AST.

    Attributes:
        module_aliases: A mapping from local alias names to imported module
            names.
        symbol_aliases: A mapping from local symbol names to fully qualified
            imported symbol names.
        imported_modules: A frozenset of top-level and dotted module names
            imported by the file.
    """

    module_aliases: dict[str, str]
    symbol_aliases: dict[str, str]
    imported_modules: frozenset[str]


@dataclasses.dataclass(frozen=True)
class BenchmarkDoc:
    """Stores a loaded `benchmark.json` artifact.

    Attributes:
        path: The resolved filesystem path to the benchmark JSON file.
        display_path: The portable relative POSIX path shown in reports.
        benchmarks: A tuple of benchmark measurement dictionaries.
        inline_budgets: A mapping from benchmark names to inline budget
            dictionaries declared alongside measurements.
    """

    path: pathlib.Path
    display_path: str
    benchmarks: tuple[dict[str, Any], ...]
    inline_budgets: dict[str, dict[str, Any]]


@dataclasses.dataclass(frozen=True)
class BaselineDoc:
    """Stores a loaded `baseline.json` or `perf_budget.json` artifact.

    Attributes:
        path: The resolved filesystem path to the baseline JSON file.
        display_path: The portable relative POSIX path shown in reports.
        budgets: A mapping from benchmark names to baseline or budget threshold
            dictionaries.
        min_sample_count: The minimum required sample count declared in the
            file, or None if omitted.
        max_regression_pct: The maximum allowed regression percentage declared
            in the file, or None if omitted.
    """

    path: pathlib.Path
    display_path: str
    budgets: dict[str, dict[str, Any]]
    min_sample_count: int | None
    max_regression_pct: float | None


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
                "flags and pass an existing target path."
            ),
            as_json,
        )
        raise SystemExit(code)


def _reject_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _split_ident_tokens(name: str) -> tuple[str, ...]:
    """Splits a snake_case, kebab-case, or CamelCase identifier into tokens."""
    return tuple(tok.lower() for tok in TOKEN_SPLIT_RE.findall(name))


def _has_skip_dir_component(parts: Sequence[str]) -> bool:
    """Returns True if any directory segment is in SKIP_DIRS."""
    return any(part in SKIP_DIRS for part in parts[:-1])


def _is_test_py_file(fp: pathlib.Path, root: pathlib.Path | None = None) -> bool:
    """Returns True if fp is a Python unit-test module or conftest.py."""
    if fp.suffix != ".py":
        return False
    name = fp.name
    if (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    ):
        return True
    if root is not None:
        root_res = root.resolve()
        fp_res = fp.resolve()
        if root_res.is_dir() and fp_res.is_relative_to(root_res):
            rel_dirs = fp_res.relative_to(root_res).parts[:-1]
            if any(part.lower() in ("tests", "test") for part in rel_dirs):
                return True
    return False


def _check_symlink_escape(
    raw_path: pathlib.Path,
    audited_root: pathlib.Path,
    label: str,
) -> pathlib.Path:
    """Resolves raw_path and fails closed with SYMLINK_ESCAPE if a symlink escapes."""
    root_res = audited_root.resolve()
    base_abs = (
        raw_path if raw_path.is_absolute() else (pathlib.Path.cwd() / raw_path)
    )

    # Walk every path component lexically (without collapsing symlinks first)
    # so escaping symlinks inside audited_root are caught even when audited_root
    # is accessed through a symlinked directory alias (e.g., alias_repo -> real_repo).
    symlink_involved = raw_path.is_symlink()
    cur = (
        pathlib.Path(base_abs.anchor)
        if base_abs.anchor
        else pathlib.Path(".")
    )
    parts = base_abs.parts[1:] if base_abs.anchor else base_abs.parts
    entered_root = cur.resolve(strict=False) == root_res
    for part in parts:
        cur = cur / part
        cur_res = cur.resolve(strict=False)
        if cur_res == root_res or cur_res.is_relative_to(root_res):
            entered_root = True
        elif entered_root and cur.is_symlink():
            raise FatalCliError(
                "SYMLINK_ESCAPE",
                f"{label} symlink resolves outside the audited root.",
                f"Keep {label} strictly inside the audited repository root.",
            )
        if entered_root and cur.is_symlink():
            symlink_involved = True

    if symlink_involved:
        non_strict = raw_path.resolve(strict=False)
        if not non_strict.is_relative_to(root_res):
            raise FatalCliError(
                "SYMLINK_ESCAPE",
                f"{label} symlink resolves outside the audited root.",
                f"Keep {label} strictly inside the audited repository root.",
            )

    if not raw_path.exists():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"{label} path does not exist: {raw_path}",
            f"Pass an existing path for {label} or omit the flag.",
        )

    try:
        resolved = raw_path.resolve(strict=True)
    except OSError as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to resolve {label} path ({raw_path.name}): {err}",
            f"Verify permissions and symlink integrity for {label}.",
        ) from err

    if symlink_involved and not resolved.is_relative_to(root_res):
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"{label} symlink resolves outside the audited root.",
            f"Keep {label} strictly inside the audited repository root.",
        )
    return resolved


def _display_path_for(fp: pathlib.Path, target: pathlib.Path) -> str:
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


def _discover_py_files(root: pathlib.Path) -> list[pathlib.Path]:
    """Discovers .py files under root skipping SKIP_DIRS and escaping symlinks."""
    root_res = root.resolve()
    if root_res.is_file():
        return [root_res] if root_res.suffix == ".py" else []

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
            if not fname.endswith(".py"):
                continue
            cand = base / fname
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


def _parse_python_file(
    fp: pathlib.Path,
    rel_path: str,
) -> tuple[ast.Module, list[str]]:
    """Reads and parses a Python file as UTF-8 (BOM-safe), exit 2 on failure."""
    try:
        raw_bytes = fp.read_bytes()
        source = raw_bytes.decode("utf-8")
        if source.startswith("\ufeff"):
            source = source[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read {rel_path} as valid UTF-8: {err}",
            f"Ensure {rel_path} is readable UTF-8 source code.",
        ) from err
    try:
        tree = ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "SYNTAX_ERROR",
            f"Could not parse Python syntax in {rel_path}: {err}",
            f"Fix syntax errors or null bytes in {rel_path} before re-running.",
        ) from err
    return tree, source.splitlines()


def _read_json_object(
    fp: pathlib.Path,
    display_path: str,
    label: str,
) -> dict[str, Any]:
    """Reads a BOM-safe strict RFC-8259 JSON object file (fail-closed exit 2)."""
    if not fp.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"{label} path is not a regular file: {display_path}",
            f"Pass a regular JSON file path for {label}.",
        )
    try:
        raw_bytes = fp.read_bytes()
        raw_text = raw_bytes.decode("utf-8")
        if raw_text.startswith("\ufeff"):
            raw_text = raw_text[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to read {label} {display_path} as UTF-8: {err}",
            f"Ensure {display_path} is a readable UTF-8 JSON file.",
        ) from err
    try:
        parsed = json.loads(raw_text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "INVALID_JSON",
            f"Invalid JSON in {display_path}: {err}",
            f"Fix JSON syntax or non-finite constants in {display_path}.",
        ) from err
    if not isinstance(parsed, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"{label} {display_path} root must be a JSON object.",
            f"Format {display_path} as a top-level JSON object.",
        )
    return parsed


def _parse_optional_manifest_limits(
    parsed: dict[str, Any],
    display_path: str,
) -> tuple[int | None, float | None]:
    """Validates optional top-level min_sample_count and max_regression_pct."""
    min_samples: int | None = None
    if "min_sample_count" in parsed:
        raw_ms = parsed["min_sample_count"]
        if isinstance(raw_ms, bool) or not isinstance(raw_ms, int) or raw_ms <= 0:
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Manifest {display_path} field `min_sample_count` must be "
                    f"a positive integer (got {raw_ms!r})."
                ),
                "Set `min_sample_count` to a positive integer (e.g., 30).",
            )
        min_samples = raw_ms

    max_reg: float | None = None
    if "max_regression_pct" in parsed:
        raw_mr = parsed["max_regression_pct"]
        if (
            isinstance(raw_mr, bool)
            or not isinstance(raw_mr, (int, float))
            or not math.isfinite(float(raw_mr))
            or float(raw_mr) < 0.0
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Manifest {display_path} field `max_regression_pct` must "
                    f"be a finite number >= 0 (got {raw_mr!r})."
                ),
                "Set `max_regression_pct` to a finite non-negative number (e.g., 10.0).",
            )
        max_reg = float(raw_mr)

    return min_samples, max_reg


def _parse_budgets_dict(
    raw_budgets: Any,
    display_path: str,
) -> dict[str, dict[str, Any]]:
    """Validates structural shape of a `budgets` object."""
    if not isinstance(raw_budgets, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} field `budgets` must be a JSON object.",
            "Map each benchmark name in `budgets` to a budget threshold object.",
        )
    out: dict[str, dict[str, Any]] = {}
    for name, entry in raw_budgets.items():
        if not isinstance(name, str) or not name.strip():
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} contains an empty benchmark key in `budgets`.",
                "Use non-empty benchmark name strings as keys inside `budgets`.",
            )
        if not isinstance(entry, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Manifest {display_path} entry `budgets[{name!r}]` must "
                    f"be a JSON object (got {type(entry).__name__})."
                ),
                f"Define `budgets[{name!r}]` as a JSON object of threshold limits.",
            )
        out[name.strip()] = entry
    return out


def _load_benchmark_doc(
    fp: pathlib.Path,
    display_path: str,
) -> BenchmarkDoc:
    """Loads and structurally validates benchmark.json."""
    parsed = _read_json_object(fp, display_path, "Benchmark")
    if "benchmarks" not in parsed or not isinstance(parsed["benchmarks"], list):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Benchmark {display_path} must define a top-level `benchmarks` list.",
            'Add `"benchmarks": [...]` with per-operation percentile entries.',
        )
    entries: list[dict[str, Any]] = []
    for idx, entry in enumerate(parsed["benchmarks"]):
        if not isinstance(entry, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Benchmark {display_path} entry `benchmarks[{idx}]` must "
                    f"be a JSON object (got {type(entry).__name__})."
                ),
                "Represent every benchmark result as a JSON object.",
            )
        entries.append(entry)

    inline_budgets: dict[str, dict[str, Any]] = {}
    if "budgets" in parsed:
        inline_budgets = _parse_budgets_dict(parsed["budgets"], display_path)

    # Candidate benchmark.json must never govern or relax min_sample_count or
    # max_regression_pct (only CLI flags and external baseline.json may).
    return BenchmarkDoc(
        path=fp.resolve(),
        display_path=display_path,
        benchmarks=tuple(entries),
        inline_budgets=inline_budgets,
    )


def _load_baseline_doc(
    fp: pathlib.Path,
    display_path: str,
) -> BaselineDoc:
    """Loads and structurally validates baseline.json / perf_budget.json."""
    parsed = _read_json_object(fp, display_path, "Baseline")
    if "budgets" not in parsed:
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Baseline {display_path} must define a top-level `budgets` object.",
            'Add `"budgets": {"<name>": {...}}` with tail-percentile limits.',
        )
    budgets = _parse_budgets_dict(parsed["budgets"], display_path)
    min_samples, max_reg = _parse_optional_manifest_limits(parsed, display_path)
    return BaselineDoc(
        path=fp.resolve(),
        display_path=display_path,
        budgets=budgets,
        min_sample_count=min_samples,
        max_regression_pct=max_reg,
    )


def _run_git(cwd: pathlib.Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Runs git safely without shell=True and with UTF-8 replacement decoding."""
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
            f"Unable to execute git: {err}",
            "Install git or pass --changed-files instead of --diff-only.",
        ) from err


def _unquote_git_path(raw: str) -> str:
    """Unquotes a git C-quoted path (when literal quotes/backslashes appear)."""
    if len(raw) < 2 or raw[0] != '"' or raw[-1] != '"':
        return raw
    inner = raw[1:-1]
    buf = bytearray()
    idx = 0
    length = len(inner)
    simple_map = {
        "a": b"\a",
        "b": b"\b",
        "f": b"\f",
        "n": b"\n",
        "r": b"\r",
        "t": b"\t",
        "v": b"\v",
        "\\": b"\\",
        '"': b'"',
    }
    while idx < length:
        ch = inner[idx]
        if ch == "\\" and idx + 1 < length:
            nxt = inner[idx + 1]
            if nxt in simple_map:
                buf.extend(simple_map[nxt])
                idx += 2
                continue
            if (
                idx + 3 < length
                and inner[idx + 1] in "01234567"
                and inner[idx + 2] in "01234567"
                and inner[idx + 3] in "01234567"
            ):
                buf.append(int(inner[idx + 1 : idx + 4], 8) & 0xFF)
                idx += 4
                continue
        buf.extend(ch.encode("utf-8", errors="replace"))
        idx += 1
    return buf.decode("utf-8", errors="replace")


def _parse_unified_diff(
    diff_text: str,
    git_root: pathlib.Path,
) -> dict[pathlib.Path, set[int] | None]:
    """Parses `git diff -M --unified=0` into resolved path -> changed line set."""
    changed: dict[pathlib.Path, set[int] | None] = {}
    cur_file: pathlib.Path | None = None
    pending_full_file = False

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            cur_file = None
            pending_full_file = False
        elif line.startswith(("rename to ", "copy to ")):
            target_rel = _unquote_git_path(line.split(" ", 2)[2].strip())
            if target_rel:
                cur_file = (git_root / target_rel).resolve()
                changed[cur_file] = None
                pending_full_file = True
        elif line.startswith("+++ "):
            raw_target = _unquote_git_path(line[4:].split("\t", 1)[0])
            if raw_target == "/dev/null":
                cur_file = None
                continue
            if raw_target.startswith("b/"):
                raw_target = raw_target[2:]
            cur_file = (git_root / raw_target).resolve()
            if pending_full_file:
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
    """Merges git diff maps while preserving None (full-file) precedence."""
    for fp, lines in src.items():
        if lines is None:
            dest[fp] = None
        elif fp not in dest:
            dest[fp] = set(lines)
        else:
            existing = dest[fp]
            if isinstance(existing, set):
                existing.update(lines)


def _validate_base_ref(base_ref: str) -> str:
    """Rejects empty, whitespace-only, or leading-dash base refs (exit 2)."""
    cleaned = base_ref.strip()
    if not cleaned or cleaned != base_ref or cleaned.startswith("-"):
        raise FatalCliError(
            "INVALID_BASE_REF",
            f"Invalid git `--base-ref` value {base_ref!r}.",
            "Pass a non-empty git commit, tag, or branch not starting with `-`.",
        )
    return cleaned


def _collect_git_diff_for_roots(
    roots: Sequence[pathlib.Path],
    base_ref: str,
) -> dict[pathlib.Path, set[int] | None]:
    """Collects tracked+untracked diff maps for audited roots (fail-closed)."""
    safe_ref = _validate_base_ref(base_ref)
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
                    "Run inside a git working tree, omit --diff-only, or pass "
                    "--changed-files <csv>."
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
            ["rev-parse", "--verify", "--quiet", f"{safe_ref}^{{commit}}"],
        )
        if ref_proc.returncode != 0:
            rev_list = _run_git(groot, ["rev-list", "-n", "1", "--all"])
            is_zero_commit = (
                safe_ref == "HEAD"
                and rev_list.returncode == 0
                and not rev_list.stdout.strip()
            )
            if not is_zero_commit:
                raise FatalCliError(
                    "INVALID_BASE_REF",
                    f"Git base ref {safe_ref!r} could not be resolved.",
                    (
                        "Pass a valid git commit/branch to --base-ref or use "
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
                    "--",
                ],
                [
                    "diff",
                    "-M",
                    "--no-color",
                    "--no-ext-diff",
                    "--unified=0",
                    "--",
                ],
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
                    safe_ref,
                    "--",
                ],
            )
            if proc.returncode != 0:
                raise FatalCliError(
                    "GIT_DIFF_ERROR",
                    proc.stderr.strip() or f"git diff {safe_ref} failed.",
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
                rel = _unquote_git_path(raw_rel)
                if not rel:
                    continue
                fp = (groot / rel).resolve()
                if fp.is_file():
                    combined[fp] = None

    return combined


def _is_within_root(candidate: pathlib.Path, root: pathlib.Path) -> bool:
    """Returns True if resolved candidate lies strictly inside resolved root."""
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
            "Pass comma-separated file paths inside <path> or omit --changed-files.",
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
                "Ensure every path in --changed-files exists inside the audited root.",
            )

        if not any(_is_within_root(matched, root) for root in roots):
            raise FatalCliError(
                "INVALID_CHANGED_FILES",
                f"Changed file {item!r} resolves outside the audited root scope.",
                "Restrict --changed-files strictly to files inside the audited root.",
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
# AST Utilities
# ---------------------------------------------------------------------------


def _dotted_expr(node: ast.AST) -> str | None:
    """Extracts dotted name from Name/Attribute iteratively (recursion-safe)."""
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return ".".join(parts)
    return None


def _collect_module_imports(tree: ast.Module) -> ImportAliases:
    """Collects module and symbol import aliases via iterative AST traversal."""
    module_aliases: dict[str, str] = {}
    symbol_aliases: dict[str, str] = {}
    imported_modules: set[str] = set()

    stack: list[ast.AST] = list(reversed(tree.body))
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name
                imported_modules.add(mod)
                top = mod.split(".", 1)[0]
                imported_modules.add(top)
                if alias.asname:
                    module_aliases[alias.asname] = mod
                else:
                    module_aliases[mod] = mod
                    module_aliases[top] = top
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod:
                imported_modules.add(mod)
                imported_modules.add(mod.split(".", 1)[0])
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                qualified = f"{mod}.{alias.name}" if mod else alias.name
                symbol_aliases[local] = qualified
                if mod:
                    imported_modules.add(qualified)
        else:
            children = list(ast.iter_child_nodes(node))
            if children:
                stack.extend(reversed(children))

    return ImportAliases(
        module_aliases=module_aliases,
        symbol_aliases=symbol_aliases,
        imported_modules=frozenset(imported_modules),
    )


def _resolve_dotted(dotted: str, aliases: ImportAliases) -> str:
    """Resolves a dotted expression through module and symbol import aliases."""
    if dotted in aliases.symbol_aliases:
        return aliases.symbol_aliases[dotted]
    parts = dotted.split(".")
    # Try longest prefix in module_aliases, then symbol_aliases on head.
    for split_idx in range(len(parts), 0, -1):
        prefix = ".".join(parts[:split_idx])
        suffix = parts[split_idx:]
        if prefix in aliases.symbol_aliases:
            resolved_head = aliases.symbol_aliases[prefix]
            return ".".join([resolved_head, *suffix]) if suffix else resolved_head
        if prefix in aliases.module_aliases:
            resolved_head = aliases.module_aliases[prefix]
            return ".".join([resolved_head, *suffix]) if suffix else resolved_head
    return dotted


def _resolve_call_qualified(
    call: ast.Call,
    aliases: ImportAliases,
) -> tuple[str | None, str | None, str | None]:
    """Returns (qualified_name, receiver_dotted, attr_name) for an ast.Call."""
    dotted = _dotted_expr(call.func)
    if dotted is not None:
        resolved = _resolve_dotted(dotted, aliases)
        if "." in dotted:
            recv, attr = dotted.rsplit(".", 1)
            return resolved, recv, attr
        return resolved, None, dotted

    if isinstance(call.func, ast.Attribute):
        # Chained call such as Path(p).read_text() or session().execute(...)
        attr = call.func.attr
        if isinstance(call.func.value, ast.Call):
            inner_q, _, _ = _resolve_call_qualified(call.func.value, aliases)
            if inner_q is not None:
                return f"{inner_q}.{attr}", inner_q, attr
        return attr, None, attr
    return None, None, None


def _has_suppression_comment(
    source_lines: Sequence[str],
    tag: str,
    lines_to_check: Sequence[int],
) -> bool:
    """Checks for `# prf: <tag> -- <non-empty reason>` on candidate lines."""
    pat = re.compile(rf"#\s*prf:\s*{re.escape(tag)}\s*--\s*\S+")
    seen: set[int] = set()
    for ln in lines_to_check:
        for cand in (ln, ln - 1):
            if cand < 1 or cand > len(source_lines) or cand in seen:
                continue
            seen.add(cand)
            if pat.search(source_lines[cand - 1]):
                return True
    return False


def _has_tail_percentile_token(text: str) -> bool:
    """Returns True if identifier or string references p95/p99/quantiles/percentile."""
    normalized = CAMEL_BOUNDARY_RE.sub(r"\1_\2", text)
    return bool(TAIL_PERCENTILE_RE.search(normalized))


def _eval_int_const(
    node: ast.AST,
    const_map: dict[str, int | bool | None],
) -> tuple[bool, int | bool | None]:
    """Evaluates integer, boolean, or None constants. Returns (is_known, value)."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return True, node.value
        if isinstance(node.value, int):
            return True, node.value
        if node.value is None:
            return True, None
        return False, None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        ok, val = _eval_int_const(node.operand, const_map)
        if ok and isinstance(val, int) and not isinstance(val, bool):
            return True, (-val if isinstance(node.op, ast.USub) else val)
        return False, None
    if isinstance(node, ast.Name) and node.id in const_map:
        return True, const_map[node.id]
    return False, None


def _classify_capacity_arg(
    node: ast.AST,
    const_map: dict[str, int | bool | None],
) -> tuple[str, str]:
    """Classifies a queue maxsize/maxlen argument as 'valid', 'invalid', or 'dynamic'.

    Returns (status, detail).
    """
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return "invalid", f"boolean {node.value!r}"
        if node.value is None:
            return "invalid", "None"
        if isinstance(node.value, int):
            if node.value > 0:
                return "valid", str(node.value)
            return "invalid", str(node.value)
        if isinstance(node.value, float):
            return "invalid", repr(node.value)
        return "invalid", repr(node.value)

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        ok, val = _eval_int_const(node, const_map)
        if ok and isinstance(val, int) and not isinstance(val, bool):
            if val > 0:
                return "valid", str(val)
            return "invalid", str(val)
        return "dynamic", "expression"

    if isinstance(node, ast.Name):
        if node.id in const_map:
            val = const_map[node.id]
            if isinstance(val, bool):
                return "invalid", f"{node.id}={val!r}"
            if val is None:
                return "invalid", f"{node.id}=None"
            if val <= 0:
                return "invalid", f"{node.id}={val}"
            return "valid", f"{node.id}={val}"
        return "dynamic", node.id

    return "dynamic", "expression"


def _collect_int_constants(stmts: Sequence[ast.stmt]) -> dict[str, int | bool | None]:
    """Collects simple constant int/bool/None assignments in a statement block."""
    consts: dict[str, int | bool | None] = {}
    for stmt in stmts:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            tgt = stmt.targets[0]
            if isinstance(tgt, ast.Name):
                ok, val = _eval_int_const(stmt.value, consts)
                if ok:
                    consts[tgt.id] = val
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if stmt.value is not None:
                ok, val = _eval_int_const(stmt.value, consts)
                if ok:
                    consts[stmt.target.id] = val
    return consts


def _iter_names_in_expr(node: ast.AST) -> set[str]:
    """Returns all ast.Name identifiers referenced inside an expression."""
    names: set[str] = set()
    stack: list[ast.AST] = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            names.add(cur.id)
        else:
            stack.extend(ast.iter_child_nodes(cur))
    return names


def _extract_target_names(target: ast.AST) -> set[str]:
    """Extracts bound variable names from an assignment/for target."""
    names: set[str] = set()
    stack: list[ast.AST] = [target]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            names.add(cur.id)
        elif isinstance(cur, (ast.Tuple, ast.List, ast.Starred)):
            stack.extend(ast.iter_child_nodes(cur))
    return names


def _collect_assigned_names_in_stmts(stmts: Sequence[ast.stmt]) -> set[str]:
    """Collects variable names assigned within statements (non-nested scopes)."""
    assigned: set[str] = set()
    stack: list[ast.AST] = list(stmts)
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(cur, ast.Assign):
            for tgt in cur.targets:
                assigned.update(_extract_target_names(tgt))
        elif isinstance(cur, ast.AnnAssign):
            assigned.update(_extract_target_names(cur.target))
        elif isinstance(cur, ast.AugAssign):
            assigned.update(_extract_target_names(cur.target))
        elif isinstance(cur, (ast.For, ast.AsyncFor)):
            assigned.update(_extract_target_names(cur.target))
        elif isinstance(cur, ast.NamedExpr):
            assigned.update(_extract_target_names(cur.target))
        elif isinstance(cur, ast.With) or isinstance(cur, ast.AsyncWith):
            for item in cur.items:
                if item.optional_vars is not None:
                    assigned.update(_extract_target_names(item.optional_vars))
        stack.extend(ast.iter_child_nodes(cur))
    return assigned


# ---------------------------------------------------------------------------
# Rule PRF01: N+1 Remote / DB / File I/O Inside Loops & Comprehensions
# ---------------------------------------------------------------------------


def _collect_http_client_vars(
    stmts: Sequence[ast.stmt],
    aliases: ImportAliases,
) -> set[str]:
    """Identifies variables assigned from known HTTP client constructors."""
    clients: set[str] = set()
    stack: list[ast.AST] = list(stmts)
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Assign) and isinstance(cur.value, ast.Call):
            qual, _, _ = _resolve_call_qualified(cur.value, aliases)
            if qual is not None and any(
                qual == suffix or qual.endswith(f".{suffix}")
                for suffix in HTTP_CLIENT_CTOR_SUFFIXES
            ):
                for tgt in cur.targets:
                    dotted = _dotted_expr(tgt)
                    if dotted:
                        clients.add(dotted)
        elif (
            isinstance(cur, ast.AnnAssign)
            and cur.value is not None
            and isinstance(cur.value, ast.Call)
        ):
            qual, _, _ = _resolve_call_qualified(cur.value, aliases)
            if qual is not None and any(
                qual == suffix or qual.endswith(f".{suffix}")
                for suffix in HTTP_CLIENT_CTOR_SUFFIXES
            ):
                dotted = _dotted_expr(cur.target)
                if dotted:
                    clients.add(dotted)
        elif isinstance(cur, (ast.With, ast.AsyncWith)):
            for item in cur.items:
                if isinstance(item.context_expr, ast.Call) and item.optional_vars:
                    qual, _, _ = _resolve_call_qualified(item.context_expr, aliases)
                    if qual is not None and any(
                        qual == suffix or qual.endswith(f".{suffix}")
                        for suffix in HTTP_CLIENT_CTOR_SUFFIXES
                    ):
                        dotted = _dotted_expr(item.optional_vars)
                        if dotted:
                            clients.add(dotted)
        stack.extend(ast.iter_child_nodes(cur))
    return clients


def _collect_db_session_vars(
    stmts: Sequence[ast.stmt],
    aliases: ImportAliases,
) -> set[str]:
    """Identifies variables assigned from known ORM/SQLAlchemy session constructors."""
    sessions: set[str] = set()
    stack: list[ast.AST] = list(stmts)
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Assign) and isinstance(cur.value, ast.Call):
            qual, _, _ = _resolve_call_qualified(cur.value, aliases)
            if qual is not None and any(
                qual == suffix or qual.endswith(f".{suffix}")
                for suffix in DB_SESSION_CTOR_SUFFIXES
            ):
                for tgt in cur.targets:
                    dotted = _dotted_expr(tgt)
                    if dotted:
                        sessions.add(dotted)
        elif (
            isinstance(cur, ast.AnnAssign)
            and cur.value is not None
            and isinstance(cur.value, ast.Call)
        ):
            qual, _, _ = _resolve_call_qualified(cur.value, aliases)
            if qual is not None and any(
                qual == suffix or qual.endswith(f".{suffix}")
                for suffix in DB_SESSION_CTOR_SUFFIXES
            ):
                dotted = _dotted_expr(cur.target)
                if dotted:
                    sessions.add(dotted)
        elif isinstance(cur, (ast.With, ast.AsyncWith)):
            for item in cur.items:
                if isinstance(item.context_expr, ast.Call) and item.optional_vars:
                    qual, _, _ = _resolve_call_qualified(item.context_expr, aliases)
                    if qual is not None and any(
                        qual == suffix or qual.endswith(f".{suffix}")
                        for suffix in DB_SESSION_CTOR_SUFFIXES
                    ):
                        dotted = _dotted_expr(item.optional_vars)
                        if dotted:
                            sessions.add(dotted)
        stack.extend(ast.iter_child_nodes(cur))
    return sessions


def _is_orm_get_receiver(
    recv: str,
    db_session_vars: set[str],
) -> bool:
    """Returns True if receiver is a DB/ORM session (excluding dicts/caches)."""
    if recv in db_session_vars:
        return True
    last_seg = recv.rsplit(".", 1)[-1]
    clean = last_seg.strip("_").lower()
    if clean in ORM_GET_EXACT_NAMES:
        return True
    tokens = set(_split_ident_tokens(last_seg))
    if tokens & ORM_GET_EXCLUDED_TOKENS:
        return False
    return bool(
        (tokens & {"db", "database", "orm", "sql", "sqlalchemy", "async"})
        and (tokens & {"session", "sess"})
    )


def _classify_loop_io_call(
    call: ast.Call,
    aliases: ImportAliases,
    http_client_vars: set[str],
    db_session_vars: set[str],
) -> tuple[str, str] | None:
    """Returns (io_kind, display_call) if call is N+1 HTTP/DB/file I/O."""
    qual, recv, attr = _resolve_call_qualified(call, aliases)
    if qual is None:
        return None

    # 1. Direct HTTP libraries (requests.*, httpx.*, aiohttp.*) and urlopen.
    if "." in qual:
        head, tail = qual.rsplit(".", 1)
        top = head.split(".", 1)[0]
        if top in HTTP_LIB_MODULES and tail in HTTP_VERBS:
            return "HTTP", qual
    if qual == "urllib.request.urlopen" or attr == "urlopen":
        return "HTTP", qual

    # 2. HTTP client variables (known ctor or explicit http_client/api_client name).
    if recv is not None and attr in HTTP_VERBS:
        if recv in http_client_vars:
            return "HTTP", f"{recv}.{attr}"
        last_seg = recv.rsplit(".", 1)[-1]
        tokens = set(_split_ident_tokens(last_seg))
        if (tokens & HTTP_RECEIVER_QUALIFIERS) and (tokens & HTTP_RECEIVER_NOUNS):
            return "HTTP", f"{recv}.{attr}"

    # 3. Single-row DB / SQLAlchemy ORM calls (execute, scalar, scalars, query, session/db.get).
    if recv is not None:
        last_seg = recv.rsplit(".", 1)[-1]
        tokens = set(_split_ident_tokens(last_seg))
        if attr in DB_QUERY_METHODS and (
            recv in db_session_vars or bool(tokens & DB_RECEIVER_TOKENS)
        ):
            return "DB", f"{recv}.{attr}"
        if attr == "get" and _is_orm_get_receiver(recv, db_session_vars):
            return "DB", f"{recv}.{attr}"

    # 4. Per-item file open / Path.read_text / Path.write_text / read_bytes / write_bytes.
    if qual in ("open", "builtins.open", "io.open", "os.open"):
        return "file", qual
    if attr in PATH_IO_METHODS:
        return "file", f"{recv}.{attr}" if recv else qual
    if attr == "open" and recv is not None:
        if recv == "pathlib.Path" or recv.endswith(".Path"):
            return "file", f"{recv}.open"
        last_seg = recv.rsplit(".", 1)[-1]
        if set(_split_ident_tokens(last_seg)) & {"path", "file", "filepath"}:
            return "file", f"{recv}.open"

    return None


def _audit_prf01_module(
    tree: ast.Module,
    source_lines: Sequence[str],
    rel_path: str,
    aliases: ImportAliases,
) -> list[Finding]:
    """Audits PRF01 (N+1 remote/DB/file I/O inside loops and comprehensions)."""
    findings: list[Finding] = []
    module_http_clients = _collect_http_client_vars(tree.body, aliases)
    module_db_sessions = _collect_db_session_vars(tree.body, aliases)

    def _scan_expr_or_stmt(
        node: ast.AST,
        loop_headers: tuple[int, ...],
        http_clients: set[str],
        db_sessions: set[str],
    ) -> None:
        # Iterative traversal with explicit loop-header context stack.
        stack: list[tuple[ast.AST, tuple[int, ...], set[str], set[str]]] = [
            (node, loop_headers, http_clients, db_sessions)
        ]
        while stack:
            cur, headers, clients, sessions = stack.pop()

            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                local_clients = clients | _collect_http_client_vars(cur.body, aliases)
                local_sessions = sessions | _collect_db_session_vars(cur.body, aliases)
                # Inspect decorators in outer context, body in fresh non-loop context.
                for dec in cur.decorator_list:
                    stack.append((dec, headers, clients, sessions))
                for stmt in reversed(cur.body):
                    stack.append((stmt, (), local_clients, local_sessions))
                continue

            if isinstance(cur, ast.ClassDef):
                local_clients = clients | _collect_http_client_vars(cur.body, aliases)
                local_sessions = sessions | _collect_db_session_vars(cur.body, aliases)
                for dec in cur.decorator_list:
                    stack.append((dec, headers, clients, sessions))
                for stmt in reversed(cur.body):
                    stack.append((stmt, (), local_clients, local_sessions))
                continue

            if isinstance(cur, (ast.For, ast.AsyncFor)):
                # Iter runs ONCE before looping; body & orelse run inside loop context.
                stack.append((cur.iter, headers, clients, sessions))
                next_headers = (*headers, cur.lineno)
                for stmt in reversed(cur.orelse):
                    stack.append((stmt, headers, clients, sessions))
                for stmt in reversed(cur.body):
                    stack.append((stmt, next_headers, clients, sessions))
                continue

            if isinstance(cur, ast.While):
                next_headers = (*headers, cur.lineno)
                stack.append((cur.test, next_headers, clients, sessions))
                for stmt in reversed(cur.orelse):
                    stack.append((stmt, headers, clients, sessions))
                for stmt in reversed(cur.body):
                    stack.append((stmt, next_headers, clients, sessions))
                continue

            if isinstance(
                cur, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
            ):
                comp_headers = (*headers, cur.lineno)
                for gen_idx, gen in enumerate(cur.generators):
                    # First generator's iter executes once in outer context;
                    # subsequent generators' iters and all `ifs` execute per item.
                    iter_headers = headers if gen_idx == 0 else comp_headers
                    stack.append((gen.iter, iter_headers, clients, sessions))
                    for if_expr in gen.ifs:
                        stack.append((if_expr, comp_headers, clients, sessions))
                if isinstance(cur, ast.DictComp):
                    stack.append((cur.key, comp_headers, clients, sessions))
                    stack.append((cur.value, comp_headers, clients, sessions))
                else:
                    stack.append((cur.elt, comp_headers, clients, sessions))
                continue

            if isinstance(cur, ast.Call) and headers:
                io_hit = _classify_loop_io_call(cur, aliases, clients, sessions)
                if io_hit is not None:
                    io_kind, call_disp = io_hit
                    check_lines = [cur.lineno, *headers]
                    if not _has_suppression_comment(
                        source_lines, "allow-loop-io", check_lines
                    ):
                        end_ln = getattr(cur, "end_lineno", cur.lineno) or cur.lineno
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="PRF01",
                                wall="W3-MonolithLifecycle",
                                path=f"{rel_path}:{cur.lineno}",
                                message=(
                                    f"Potential N+1 {io_kind} I/O call `{call_disp}` "
                                    "executed inside a loop or comprehension."
                                ),
                                instruction=(
                                    f"Batch or prefetch `{call_disp}` outside the loop "
                                    "(e.g., `executemany`, bulk `IN (...)` query, or single "
                                    "sequential scan) or document an explicit "
                                    "`# prf: allow-loop-io -- <reason>` justification."
                                ),
                                span_start=cur.lineno,
                                span_end=end_ln,
                            )
                        )
                # Continue scanning call arguments in case of nested calls/comprehensions.
                children = list(ast.iter_child_nodes(cur))
                if children:
                    stack.extend(
                        (child, headers, clients, sessions)
                        for child in reversed(children)
                    )
                continue

            children = list(ast.iter_child_nodes(cur))
            if children:
                stack.extend(
                    (child, headers, clients, sessions)
                    for child in reversed(children)
                )

    for stmt in tree.body:
        _scan_expr_or_stmt(stmt, (), module_http_clients, module_db_sessions)
    return findings


# ---------------------------------------------------------------------------
# Rule PRF02: Unbounded In-Memory Queues
# ---------------------------------------------------------------------------


def _is_queue_module_path(rel_path: str) -> bool:
    """Returns True if rel_path indicates a queue, worker, or pipeline module."""
    stem_tokens: set[str] = set()
    for part in pathlib.PurePosixPath(rel_path).parts:
        clean = part[:-3] if part.endswith(".py") else part
        stem_tokens.update(_split_ident_tokens(clean))
    return bool(stem_tokens & DEQUE_QUEUE_MODULE_TOKENS)


def _target_looks_like_queue(target: ast.AST | None) -> bool:
    """Returns True if assignment target name contains queue/buffer/ring tokens."""
    if target is None:
        return False
    dotted = _dotted_expr(target)
    if dotted is None:
        return False
    last_seg = dotted.rsplit(".", 1)[-1]
    tokens = set(_split_ident_tokens(last_seg))
    return bool(tokens & DEQUE_QUEUE_NAME_TOKENS)


def _audit_prf02_module(
    tree: ast.Module,
    rel_path: str,
    aliases: ImportAliases,
) -> list[Finding]:
    """Audits PRF02 (unbounded in-memory Queue / SimpleQueue / deque)."""
    findings: list[Finding] = []
    module_consts = _collect_int_constants(tree.body)
    in_queue_module = _is_queue_module_path(rel_path)

    def _check_call(
        call: ast.Call,
        const_map: dict[str, int | bool | None],
        assign_target: ast.AST | None,
    ) -> None:
        qual, _, _ = _resolve_call_qualified(call, aliases)
        if qual is None:
            return
        end_ln = getattr(call, "end_lineno", call.lineno) or call.lineno

        # 1. Unconditionally unbounded queue.SimpleQueue().
        if qual in UNBOUNDED_QUEUE_CTORS:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF02",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{call.lineno}",
                    message=(
                        f"Unbounded queue `{qual}()` has no backpressure capacity limit."
                    ),
                    instruction=(
                        f"Replace `{qual}()` with a bounded `queue.Queue(maxsize=N)` "
                        "(e.g., `maxsize=1024`) to enforce explicit backpressure."
                    ),
                    span_start=call.lineno,
                    span_end=end_ln,
                )
            )
            return

        # 2. Bounded-capable stdlib Queue classes requiring positive maxsize.
        if qual in BOUNDED_QUEUE_CTORS:
            maxsize_node: ast.AST | None = None
            for kw in call.keywords:
                if kw.arg == "maxsize":
                    maxsize_node = kw.value
                    break
            if maxsize_node is None and call.args:
                maxsize_node = call.args[0]

            if maxsize_node is None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF02",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:{call.lineno}",
                        message=(
                            f"Unbounded in-memory queue `{qual}()` omits positive `maxsize`."
                        ),
                        instruction=(
                            f"Pass a positive integer capacity such as `{qual}(maxsize=1024)` "
                            "to bound memory growth and apply backpressure."
                        ),
                        span_start=call.lineno,
                        span_end=end_ln,
                    )
                )
                return

            status, detail = _classify_capacity_arg(maxsize_node, const_map)
            if status == "invalid":
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF02",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:{call.lineno}",
                        message=(
                            f"Unbounded queue `{qual}(maxsize={detail})` uses non-positive "
                            "or invalid `maxsize`."
                        ),
                        instruction=(
                            f"Set `maxsize` on `{qual}` to a positive integer (> 0) "
                            "to enforce bounded backpressure."
                        ),
                        span_start=call.lineno,
                        span_end=end_ln,
                    )
                )
            return

        # 3. collections.deque used as a queue/buffer/ring or in queue/worker/pipeline modules.
        if qual == "collections.deque":
            if not (in_queue_module or _target_looks_like_queue(assign_target)):
                return
            maxlen_node: ast.AST | None = None
            for kw in call.keywords:
                if kw.arg == "maxlen":
                    maxlen_node = kw.value
                    break
            if maxlen_node is None and len(call.args) >= 2:
                maxlen_node = call.args[1]

            if maxlen_node is None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF02",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:{call.lineno}",
                        message=(
                            "Unbounded `collections.deque()` used as queue/buffer "
                            "without positive `maxlen`."
                        ),
                        instruction=(
                            "Specify a positive `maxlen` (e.g., `deque(maxlen=1024)` "
                            "or `deque(items, 1024)`) to bound in-memory buffering."
                        ),
                        span_start=call.lineno,
                        span_end=end_ln,
                    )
                )
                return

            status, detail = _classify_capacity_arg(maxlen_node, const_map)
            if status == "invalid":
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF02",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:{call.lineno}",
                        message=(
                            f"Unbounded `collections.deque(maxlen={detail})` uses "
                            "non-positive or invalid `maxlen`."
                        ),
                        instruction=(
                            "Set `maxlen` on `collections.deque` to a positive integer "
                            "(> 0) to cap queue growth."
                        ),
                        span_start=call.lineno,
                        span_end=end_ln,
                    )
                )

    def _walk_scope(
        stmts: Sequence[ast.stmt],
        inherited_consts: dict[str, int | bool | None],
    ) -> None:
        local_consts = dict(inherited_consts)
        local_consts.update(_collect_int_constants(stmts))

        # Iterative walk over statements in this scope.
        stack: list[tuple[ast.AST, ast.AST | None]] = [
            (stmt, None) for stmt in reversed(stmts)
        ]
        while stack:
            cur, assign_target = stack.pop()
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                _walk_scope(cur.body, local_consts)
                for dec in cur.decorator_list:
                    stack.append((dec, None))
                continue
            if isinstance(cur, ast.Assign):
                tgt = cur.targets[0] if len(cur.targets) == 1 else None
                stack.append((cur.value, tgt))
                continue
            if isinstance(cur, ast.AnnAssign):
                if cur.value is not None:
                    stack.append((cur.value, cur.target))
                continue
            if isinstance(cur, ast.Call):
                _check_call(cur, local_consts, assign_target)
                # Also inspect nested calls inside arguments (without carrying assign_target).
                for arg in cur.args:
                    stack.append((arg, None))
                for kw in cur.keywords:
                    stack.append((kw.value, None))
                if isinstance(cur.func, ast.Attribute):
                    stack.append((cur.func.value, None))
                continue
            children = list(ast.iter_child_nodes(cur))
            if children:
                stack.extend((child, None) for child in reversed(children))

    _walk_scope(tree.body, module_consts)
    return findings


# ---------------------------------------------------------------------------
# Rule PRF03 (JSON + Python AST) & Rule PRF04 (Threshold Test Comparator)
# ---------------------------------------------------------------------------


def _is_valid_nonneg_number(value: Any) -> bool:
    """Returns True if value is a finite non-negative int/float (not bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    fval = float(value)
    return math.isfinite(fval) and fval >= 0.0


def _first_present(
    mapping: dict[str, Any],
    keys: Sequence[str],
) -> tuple[str | None, Any]:
    """Returns (key, value) for the first key present in mapping."""
    for k in keys:
        if k in mapping:
            return k, mapping[k]
    return None, None


def _audit_budget_entries_prf03(
    budgets: dict[str, dict[str, Any]],
    display_path: str,
) -> list[Finding]:
    """Validates budget objects against PRF03 (average-only or invalid metrics)."""
    findings: list[Finding] = []
    for name in sorted(budgets):
        budget = budgets[name]
        # 1. Reject boolean, negative, or non-numeric budget values.
        for key in BUDGET_NUMERIC_KEYS:
            if key not in budget:
                continue
            val = budget[key]
            if not _is_valid_nonneg_number(val):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF03",
                        wall="W5-AgentHarness",
                        path=display_path,
                        message=(
                            f"Budget `{name}` field `{key}` has invalid metric "
                            f"value {val!r} (must be a non-negative finite number)."
                        ),
                        instruction=(
                            f"Replace `{key}` in budget `{name}` with a finite "
                            "non-negative number (never boolean or negative)."
                        ),
                    )
                )

        # 2. Reject average-only budgets and unprefixed unenforced tail keys.
        has_mean = any(k in budget for k in BUDGET_MEAN_KEYS)
        has_tail = any(k in budget for k in BUDGET_TAIL_KEYS)
        unprefixed = [k for k in UNPREFIXED_BUDGET_TAIL_KEYS if k in budget]
        if unprefixed and not has_tail:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF03",
                    wall="W5-AgentHarness",
                    path=display_path,
                    message=(
                        f"Budget `{name}` uses unprefixed key(s) "
                        f"{', '.join(unprefixed)} which are not enforced by "
                        "Threshold Tests."
                    ),
                    instruction=(
                        f"Replace unprefixed percentile keys in budget `{name}` "
                        "with canonical `baseline_p95_ms`/`max_p95_ms` and "
                        "`baseline_p99_ms`/`max_p99_ms` fields."
                    ),
                )
            )
        if has_mean and not has_tail:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF03",
                    wall="W5-AgentHarness",
                    path=display_path,
                    message=(
                        f"Budget `{name}` specifies mean/average limits without "
                        "tail percentiles (`p95`/`p99`)."
                    ),
                    instruction=(
                        f"Define `baseline_p95_ms`/`max_p95_ms` and "
                        f"`baseline_p99_ms`/`max_p99_ms` for budget `{name}` "
                        "instead of relying solely on averages."
                    ),
                )
            )

        # 3. Reject inverted budget percentiles (p95 > p99).
        for p95_keys, p99_keys, label in (
            (("max_p95_ms", "max_p95"), ("max_p99_ms", "max_p99"), "max"),
            (
                ("baseline_p95_ms", "baseline_p95"),
                ("baseline_p99_ms", "baseline_p99"),
                "baseline",
            ),
        ):
            _, v95 = _first_present(budget, p95_keys)
            _, v99 = _first_present(budget, p99_keys)
            if (
                _is_valid_nonneg_number(v95)
                and _is_valid_nonneg_number(v99)
                and float(v95) > float(v99) + FLOAT_TOLERANCE
            ):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF03",
                        wall="W5-AgentHarness",
                        path=display_path,
                        message=(
                            f"Budget `{name}` has inverted {label} percentiles "
                            f"(p95={v95} > p99={v99})."
                        ),
                        instruction=(
                            f"Ensure monotonic percentiles (`p95 <= p99`) in "
                            f"budget `{name}` inside {display_path}."
                        ),
                    )
                )
    return findings


def _audit_benchmarks_and_thresholds(
    benchmark_doc: BenchmarkDoc | None,
    baseline_doc: BaselineDoc | None,
    cli_min_samples: int | None,
    cli_max_regression_pct: float | None,
) -> list[Finding]:
    """Audits JSON benchmark entries (PRF03) and Threshold Tests (PRF04)."""
    findings: list[Finding] = []

    # Determine effective min_samples: CLI > baseline.json > built-in default (30).
    # Candidate benchmark.json is intentionally excluded to prevent self-waiver.
    effective_min_samples = DEFAULT_MIN_SAMPLES
    if baseline_doc is not None and baseline_doc.min_sample_count is not None:
        effective_min_samples = baseline_doc.min_sample_count
    if cli_min_samples is not None:
        effective_min_samples = cli_min_samples

    # Determine default max_regression_pct: CLI > baseline.json > built-in default (10.0).
    # Candidate benchmark.json is intentionally excluded to prevent self-waiver.
    default_max_reg = DEFAULT_MAX_REGRESSION_PCT
    if baseline_doc is not None and baseline_doc.max_regression_pct is not None:
        default_max_reg = baseline_doc.max_regression_pct
    if cli_max_regression_pct is not None:
        default_max_reg = cli_max_regression_pct

    # Validate budgets from both manifests for PRF03.
    if benchmark_doc is not None and benchmark_doc.inline_budgets:
        findings.extend(
            _audit_budget_entries_prf03(
                benchmark_doc.inline_budgets, benchmark_doc.display_path
            )
        )
    if baseline_doc is not None and baseline_doc.budgets:
        findings.extend(
            _audit_budget_entries_prf03(
                baseline_doc.budgets, baseline_doc.display_path
            )
        )

    if benchmark_doc is None:
        return findings

    bpath = benchmark_doc.display_path
    candidates: dict[str, dict[str, float | None]] = {}
    seen_names: set[str] = set()

    for idx, entry in enumerate(benchmark_doc.benchmarks):
        raw_name = entry.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF03",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"Benchmark entry `benchmarks[{idx}]` is missing a "
                        "non-empty string `name`."
                    ),
                    instruction=(
                        "Add a unique non-empty `name` string to every entry in "
                        f"`benchmarks` inside {bpath}."
                    ),
                )
            )
            label = f"benchmarks[{idx}]"
            bench_name: str | None = None
        else:
            bench_name = raw_name.strip()
            label = f"benchmark `{bench_name}`"
            if bench_name in seen_names:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF03",
                        wall="W5-AgentHarness",
                        path=bpath,
                        message=(
                            f"Duplicate benchmark entry `{bench_name}` in {bpath}."
                        ),
                        instruction=(
                            f"Keep only one canonical result entry per benchmark "
                            f"name (`{bench_name}`) in {bpath}."
                        ),
                    )
                )
            seen_names.add(bench_name)

        # 1. Validate all present numeric fields (reject bool, negative, non-numeric).
        invalid_keys: set[str] = set()
        for key in BENCHMARK_NUMERIC_KEYS:
            if key not in entry:
                continue
            val = entry[key]
            if key == "sample_count":
                if (
                    isinstance(val, bool)
                    or not isinstance(val, int)
                    or val < 0
                ):
                    invalid_keys.add(key)
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="PRF03",
                            wall="W5-AgentHarness",
                            path=bpath,
                            message=(
                                f"{label} has invalid `sample_count` {val!r} "
                                "(must be a non-negative integer, not boolean)."
                            ),
                            instruction=(
                                f"Record an integer `sample_count >= {effective_min_samples}` "
                                f"for {label} in {bpath}."
                            ),
                        )
                    )
            else:
                if not _is_valid_nonneg_number(val):
                    invalid_keys.add(key)
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="PRF03",
                            wall="W5-AgentHarness",
                            path=bpath,
                            message=(
                                f"{label} field `{key}` has invalid metric value "
                                f"{val!r} (must be a non-negative finite number)."
                            ),
                            instruction=(
                                f"Fix `{key}` on {label} to a finite non-negative "
                                f"numeric measurement in {bpath}."
                            ),
                        )
                    )

        # 2. Sample count sufficiency check.
        if "sample_count" not in entry:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF03",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"{label} omits required `sample_count` "
                        f"(minimum {effective_min_samples})."
                    ),
                    instruction=(
                        f"Add `sample_count` (>= {effective_min_samples}) to {label} "
                        "so tail percentiles reflect an adequate sample size."
                    ),
                )
            )
        elif "sample_count" not in invalid_keys:
            sc = entry["sample_count"]
            if sc < effective_min_samples:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF03",
                        wall="W5-AgentHarness",
                        path=bpath,
                        message=(
                            f"{label} has insufficient `sample_count` ({sc} < "
                            f"{effective_min_samples})."
                        ),
                        instruction=(
                            f"Collect at least {effective_min_samples} samples for "
                            f"{label} before comparing tail percentiles."
                        ),
                    )
                )

        # 3. Extract percentiles & throughput.
        p50_k, raw_p50 = _first_present(entry, ("p50_ms", "p50"))
        p95_k, raw_p95 = _first_present(entry, ("p95_ms", "p95"))
        p99_k, raw_p99 = _first_present(entry, ("p99_ms", "p99"))
        rps_k, raw_rps = _first_present(entry, ("throughput_rps", "throughput"))
        has_mean = any(k in entry for k in MEAN_METRIC_KEYS)

        p50 = (
            float(raw_p50)
            if p50_k is not None and p50_k not in invalid_keys
            else None
        )
        p95 = (
            float(raw_p95)
            if p95_k is not None and p95_k not in invalid_keys
            else None
        )
        p99 = (
            float(raw_p99)
            if p99_k is not None and p99_k not in invalid_keys
            else None
        )
        rps = (
            float(raw_rps)
            if rps_k is not None and rps_k not in invalid_keys
            else None
        )

        # Require both p95 and p99 (not mean/avg alone).
        if p95_k is None or p99_k is None:
            missing_parts: list[str] = []
            if p95_k is None:
                missing_parts.append("p95_ms")
            if p99_k is None:
                missing_parts.append("p99_ms")
            mean_note = (
                " (comparing mean/average alone hides outliers and bimodal tails)"
                if has_mean
                else ""
            )
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF03",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"{label} is missing required tail percentile(s) "
                        f"{', '.join(missing_parts)}{mean_note}."
                    ),
                    instruction=(
                        f"Report both `p95_ms` and `p99_ms` alongside `sample_count` "
                        f"for {label} in {bpath} instead of average-only metrics."
                    ),
                )
            )

        # 4. Monotonicity check: p50 <= p95 <= p99.
        if p95 is not None and p99 is not None and p95 > p99 + FLOAT_TOLERANCE:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF03",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"{label} has inverted impossible percentiles: "
                        f"p95 ({p95}) > p99 ({p99})."
                    ),
                    instruction=(
                        f"Fix percentile calculation for {label} so monotonic "
                        "order `p50 <= p95 <= p99` holds."
                    ),
                )
            )
        if p50 is not None and p95 is not None and p50 > p95 + FLOAT_TOLERANCE:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF03",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"{label} has inverted impossible percentiles: "
                        f"p50 ({p50}) > p95 ({p95})."
                    ),
                    instruction=(
                        f"Fix percentile calculation for {label} so monotonic "
                        "order `p50 <= p95 <= p99` holds."
                    ),
                )
            )
        elif (
            p50 is not None
            and p95 is None
            and p99 is not None
            and p50 > p99 + FLOAT_TOLERANCE
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF03",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"{label} has inverted impossible percentiles: "
                        f"p50 ({p50}) > p99 ({p99})."
                    ),
                    instruction=(
                        f"Fix percentile calculation for {label} so monotonic "
                        "order `p50 <= p95 <= p99` holds."
                    ),
                )
            )

        if bench_name is not None and bench_name not in candidates:
            candidates[bench_name] = {
                "p95": p95,
                "p99": p99,
                "throughput": rps,
            }

    # PRF04: Merge budgets with external baseline taking precedence per benchmark.
    merged_budgets: dict[str, tuple[dict[str, Any], str]] = {}
    for name, budget in benchmark_doc.inline_budgets.items():
        merged_budgets[name] = (budget, benchmark_doc.display_path)
    if baseline_doc is not None:
        for name, budget in baseline_doc.budgets.items():
            merged_budgets[name] = (budget, baseline_doc.display_path)

    for bench_name in sorted(merged_budgets):
        budget, budget_src = merged_budgets[bench_name]
        if bench_name not in candidates:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF04",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"Budgeted benchmark `{bench_name}` (defined in {budget_src}) "
                        f"is missing from candidate results in {bpath}."
                    ),
                    instruction=(
                        f"Run and include benchmark `{bench_name}` in {bpath} "
                        "so its Threshold Test cannot be silently skipped."
                    ),
                )
            )
            continue

        cand = candidates[bench_name]
        # Precedence: CLI --max-regression-pct > per-benchmark budgets.<name>.max_regression_pct
        # > top-level baseline.json max_regression_pct > benchmark.json > built-in 10.0.
        if cli_max_regression_pct is not None:
            pct = cli_max_regression_pct
        else:
            raw_entry_pct = budget.get("max_regression_pct")
            if _is_valid_nonneg_number(raw_entry_pct):
                pct = float(raw_entry_pct)
            else:
                pct = default_max_reg

        # Hard ceilings: max_p95_ms / max_p99_ms.
        _, max_p95 = _first_present(budget, ("max_p95_ms", "max_p95"))
        if (
            cand["p95"] is not None
            and _is_valid_nonneg_number(max_p95)
            and cand["p95"] > float(max_p95) + FLOAT_TOLERANCE
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF04",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"Threshold Test failed for `{bench_name}`: p95_ms "
                        f"({cand['p95']:.4g}) exceeds ceiling max_p95_ms "
                        f"({float(max_p95):.4g}) from {budget_src}."
                    ),
                    instruction=(
                        f"Optimize `{bench_name}` to bring `p95_ms` at or below "
                        f"{float(max_p95):.4g} ms before merging."
                    ),
                )
            )

        _, max_p99 = _first_present(budget, ("max_p99_ms", "max_p99"))
        if (
            cand["p99"] is not None
            and _is_valid_nonneg_number(max_p99)
            and cand["p99"] > float(max_p99) + FLOAT_TOLERANCE
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="PRF04",
                    wall="W5-AgentHarness",
                    path=bpath,
                    message=(
                        f"Threshold Test failed for `{bench_name}`: p99_ms "
                        f"({cand['p99']:.4g}) exceeds ceiling max_p99_ms "
                        f"({float(max_p99):.4g}) from {budget_src}."
                    ),
                    instruction=(
                        f"Optimize `{bench_name}` to bring `p99_ms` at or below "
                        f"{float(max_p99):.4g} ms before merging."
                    ),
                )
            )

        # Relative baseline regression checks: baseline_p95_ms / baseline_p99_ms.
        _, base_p95 = _first_present(budget, ("baseline_p95_ms", "baseline_p95"))
        if cand["p95"] is not None and _is_valid_nonneg_number(base_p95):
            limit_p95 = float(base_p95) * (1.0 + pct / 100.0)
            if cand["p95"] > limit_p95 + FLOAT_TOLERANCE:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF04",
                        wall="W5-AgentHarness",
                        path=bpath,
                        message=(
                            f"Threshold Test regression for `{bench_name}`: p95_ms "
                            f"({cand['p95']:.4g}) exceeds baseline "
                            f"{float(base_p95):.4g} + {pct:.4g}% ({limit_p95:.4g})."
                        ),
                        instruction=(
                            f"Profile `{bench_name}` and eliminate the p95 latency "
                            f"regression (target <= {limit_p95:.4g} ms)."
                        ),
                    )
                )

        _, base_p99 = _first_present(budget, ("baseline_p99_ms", "baseline_p99"))
        if cand["p99"] is not None and _is_valid_nonneg_number(base_p99):
            limit_p99 = float(base_p99) * (1.0 + pct / 100.0)
            if cand["p99"] > limit_p99 + FLOAT_TOLERANCE:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF04",
                        wall="W5-AgentHarness",
                        path=bpath,
                        message=(
                            f"Threshold Test regression for `{bench_name}`: p99_ms "
                            f"({cand['p99']:.4g}) exceeds baseline "
                            f"{float(base_p99):.4g} + {pct:.4g}% ({limit_p99:.4g})."
                        ),
                        instruction=(
                            f"Profile `{bench_name}` and eliminate the p99 tail "
                            f"regression (target <= {limit_p99:.4g} ms)."
                        ),
                    )
                )

        # Throughput floor checks: min_throughput_rps / baseline_throughput_rps.
        _, min_rps = _first_present(
            budget, ("min_throughput_rps", "min_throughput")
        )
        if _is_valid_nonneg_number(min_rps):
            if cand["throughput"] is None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF04",
                        wall="W5-AgentHarness",
                        path=bpath,
                        message=(
                            f"Threshold Test failed for `{bench_name}`: missing "
                            f"`throughput_rps` required by min_throughput_rps "
                            f"({float(min_rps):.4g}) in {budget_src}."
                        ),
                        instruction=(
                            f"Measure and include `throughput_rps` (>= {float(min_rps):.4g}) "
                            f"for `{bench_name}` in {bpath}."
                        ),
                    )
                )
            elif cand["throughput"] < float(min_rps) - FLOAT_TOLERANCE:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF04",
                        wall="W5-AgentHarness",
                        path=bpath,
                        message=(
                            f"Threshold Test failed for `{bench_name}`: throughput_rps "
                            f"({cand['throughput']:.4g}) is below floor "
                            f"min_throughput_rps ({float(min_rps):.4g})."
                        ),
                        instruction=(
                            f"Restore throughput of `{bench_name}` to at least "
                            f"{float(min_rps):.4g} req/s before merging."
                        ),
                    )
                )

        _, base_rps = _first_present(
            budget, ("baseline_throughput_rps", "baseline_throughput")
        )
        if _is_valid_nonneg_number(base_rps):
            floor_rps = float(base_rps) * (1.0 - pct / 100.0)
            if cand["throughput"] is None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF04",
                        wall="W5-AgentHarness",
                        path=bpath,
                        message=(
                            f"Threshold Test failed for `{bench_name}`: missing "
                            f"`throughput_rps` required by baseline_throughput_rps "
                            f"({float(base_rps):.4g}) in {budget_src}."
                        ),
                        instruction=(
                            f"Measure and include `throughput_rps` (>= {floor_rps:.4g}) "
                            f"for `{bench_name}` in {bpath}."
                        ),
                    )
                )
            elif cand["throughput"] < floor_rps - FLOAT_TOLERANCE:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="PRF04",
                        wall="W5-AgentHarness",
                        path=bpath,
                        message=(
                            f"Threshold Test regression for `{bench_name}`: "
                            f"throughput_rps ({cand['throughput']:.4g}) fell below "
                            f"baseline {float(base_rps):.4g} - {pct:.4g}% "
                            f"({floor_rps:.4g})."
                        ),
                        instruction=(
                            f"Profile `{bench_name}` and restore throughput to at "
                            f"least {floor_rps:.4g} req/s."
                        ),
                    )
                )

    return findings


def _is_sum_div_len(node: ast.AST) -> bool:
    """Returns True if node represents `sum(...) / len(...)`."""
    if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Div):
        return False
    left = node.left
    right = node.right
    if not (isinstance(left, ast.Call) and isinstance(right, ast.Call)):
        return False
    return _dotted_expr(left.func) == "sum" and _dotted_expr(right.func) == "len"


def _audit_prf03_python_module(
    tree: ast.Module,
    rel_path: str,
    aliases: ImportAliases,
) -> list[Finding]:
    """Audits PRF03 on Python benchmark/perf checker functions asserting mean only."""
    findings: list[Finding] = []
    stack: list[ast.AST] = list(reversed(tree.body))

    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if PERF_FUNC_NAME_RE.match(node.name):
                has_mean = False
                has_check = False
                has_tail = False
                mean_vars: set[str] = set()

                inner: list[ast.AST] = list(reversed(node.body))
                while inner:
                    cur = inner.pop()
                    if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        continue
                    # Skip docstrings and bare string literal statements.
                    if (
                        isinstance(cur, ast.Expr)
                        and isinstance(cur.value, ast.Constant)
                        and isinstance(cur.value.value, str)
                    ):
                        continue
                    # Skip exception messages in `raise ...("TODO: add p95")`.
                    if isinstance(cur, ast.Raise):
                        continue
                    # Inspect ONLY `cur.test` on `assert` (never `cur.msg`).
                    if isinstance(cur, ast.Assert):
                        has_check = True
                        inner.append(cur.test)
                        continue
                    if isinstance(cur, ast.Compare):
                        has_check = True
                    elif isinstance(cur, ast.Call):
                        qual, _, attr = _resolve_call_qualified(cur, aliases)
                        # Skip print/logging diagnostic calls so message text cannot spoof tail checks.
                        if (
                            qual in ("print", "builtins.print")
                            or (qual and qual.startswith("logging."))
                            or (attr in LOGGING_METHODS)
                        ):
                            continue
                        if qual in MEAN_FUNC_NAMES or attr in ("mean", "fmean", "avg"):
                            has_mean = True
                        if qual and _has_tail_percentile_token(qual):
                            has_tail = True
                        if attr and attr.startswith("assert"):
                            has_check = True
                            # Ignore assertion failure message argument/keyword (`msg=`).
                            msg_idx = 1 if attr in UNARY_ASSERT_METHODS else 2
                            inner.append(cur.func)
                            for arg_idx, arg in enumerate(cur.args):
                                if (
                                    arg_idx >= msg_idx
                                    and isinstance(arg, ast.Constant)
                                    and isinstance(arg.value, str)
                                ):
                                    continue
                                inner.append(arg)
                            for kw in cur.keywords:
                                if kw.arg == "msg":
                                    continue
                                inner.append(kw.value)
                            continue
                    elif _is_sum_div_len(cur):
                        has_mean = True
                    elif isinstance(cur, ast.Assign):
                        if (
                            isinstance(cur.value, ast.Call)
                            and _resolve_call_qualified(cur.value, aliases)[0]
                            in MEAN_FUNC_NAMES
                        ) or _is_sum_div_len(cur.value):
                            for tgt in cur.targets:
                                mean_vars.update(_extract_target_names(tgt))
                    elif isinstance(cur, ast.Name):
                        low = cur.id.lower()
                        if low in MEAN_IDENT_NAMES or cur.id in mean_vars:
                            has_mean = True
                        if _has_tail_percentile_token(cur.id):
                            has_tail = True
                    elif isinstance(cur, ast.Attribute):
                        low = cur.attr.lower()
                        if low in MEAN_IDENT_NAMES:
                            has_mean = True
                        if _has_tail_percentile_token(cur.attr):
                            has_tail = True
                    elif isinstance(cur, ast.Constant) and isinstance(cur.value, str):
                        if METRIC_KEY_STR_RE.match(cur.value):
                            low_s = cur.value.lower()
                            if low_s in MEAN_IDENT_NAMES:
                                has_mean = True
                            if _has_tail_percentile_token(cur.value):
                                has_tail = True

                    children = list(ast.iter_child_nodes(cur))
                    if children:
                        inner.extend(reversed(children))

                if has_mean and has_check and not has_tail:
                    end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="PRF03",
                            wall="W5-AgentHarness",
                            path=f"{rel_path}:{node.lineno}",
                            message=(
                                f"Performance check `{node.name}` compares mean/average "
                                "alone without tail-percentile (`p95`/`p99`) assertions."
                            ),
                            instruction=(
                                f"Add `p95` and `p99` percentile checks (e.g., via "
                                "`statistics.quantiles`) and verify sample count in "
                                f"`{node.name}`."
                            ),
                            span_start=node.lineno,
                            span_end=end_ln,
                        )
                    )
            # Still inspect nested functions if any.
            stack.extend(reversed(node.body))
        elif isinstance(node, ast.ClassDef):
            stack.extend(reversed(node.body))

    return findings


# ---------------------------------------------------------------------------
# Rule PRF05: Hot-Loop Allocation / Quadratic Anti-Pattern
# ---------------------------------------------------------------------------


def _annotation_is_str_or_bytes(ann: ast.AST | None) -> bool:
    """Returns True if type annotation explicitly denotes str or bytes."""
    if ann is None:
        return False
    dotted = _dotted_expr(ann)
    return dotted in ("str", "bytes", "builtins.str", "builtins.bytes")


def _expr_is_str_or_bytes(
    expr: ast.AST,
    str_vars: set[str],
    aliases: ImportAliases,
) -> bool:
    """Returns True if expression evaluates to str or bytes."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, (str, bytes)):
        return True
    if isinstance(expr, ast.JoinedStr):
        return True
    if isinstance(expr, ast.Name) and expr.id in str_vars:
        return True
    if isinstance(expr, ast.Call):
        qual, _, _ = _resolve_call_qualified(expr, aliases)
        if qual in ("str", "bytes", "builtins.str", "builtins.bytes"):
            return True
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        return _expr_is_str_or_bytes(
            expr.left, str_vars, aliases
        ) or _expr_is_str_or_bytes(expr.right, str_vars, aliases)
    return False


def _collect_str_vars(
    stmts: Sequence[ast.stmt],
    args: ast.arguments | None,
    aliases: ImportAliases,
) -> set[str]:
    """Collects variables annotated or initialized as str/bytes in scope."""
    str_vars: set[str] = set()
    if args is not None:
        for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
            if _annotation_is_str_or_bytes(arg.annotation):
                str_vars.add(arg.arg)

    # Linear source-order pass over assignments in this scope (including outer loops).
    stack: list[ast.AST] = list(reversed(stmts))
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(cur, ast.AnnAssign) and isinstance(cur.target, ast.Name):
            if _annotation_is_str_or_bytes(cur.annotation):
                str_vars.add(cur.target.id)
            elif cur.value is not None and _expr_is_str_or_bytes(
                cur.value, str_vars, aliases
            ):
                str_vars.add(cur.target.id)
        elif isinstance(cur, ast.Assign):
            if _expr_is_str_or_bytes(cur.value, str_vars, aliases):
                for tgt in cur.targets:
                    if isinstance(tgt, ast.Name):
                        str_vars.add(tgt.id)
        elif isinstance(
            cur,
            (ast.If, ast.With, ast.AsyncWith, ast.Try, ast.For, ast.AsyncFor, ast.While),
        ):
            children = list(ast.iter_child_nodes(cur))
            if children:
                stack.extend(reversed(children))
    return str_vars


def _audit_prf05_module(
    tree: ast.Module,
    source_lines: Sequence[str],
    rel_path: str,
    aliases: ImportAliases,
) -> list[Finding]:
    """Audits PRF05 (hot-loop string/bytes concat, list.insert(0), loop re.compile)."""
    findings: list[Finding] = []

    def _scan_scope(
        stmts: Sequence[ast.stmt],
        str_vars: set[str],
    ) -> None:
        # Stack item: (node, loop_headers, loop_varying_names)
        stack: list[tuple[ast.AST, tuple[int, ...], frozenset[str]]] = [
            (stmt, (), frozenset()) for stmt in reversed(stmts)
        ]
        while stack:
            cur, headers, varying = stack.pop()

            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_str_vars = str_vars | _collect_str_vars(
                    cur.body, cur.args, aliases
                )
                _scan_scope(cur.body, fn_str_vars)
                continue

            if isinstance(cur, ast.ClassDef):
                cls_str_vars = str_vars | _collect_str_vars(
                    cur.body, None, aliases
                )
                _scan_scope(cur.body, cls_str_vars)
                continue

            if isinstance(cur, (ast.For, ast.AsyncFor)):
                next_headers = (*headers, cur.lineno)
                loop_vars = (
                    varying
                    | _extract_target_names(cur.target)
                    | _collect_assigned_names_in_stmts(cur.body)
                )
                for stmt in reversed(cur.orelse):
                    stack.append((stmt, headers, varying))
                for stmt in reversed(cur.body):
                    stack.append((stmt, next_headers, loop_vars))
                continue

            if isinstance(cur, ast.While):
                next_headers = (*headers, cur.lineno)
                loop_vars = varying | _collect_assigned_names_in_stmts(cur.body)
                for stmt in reversed(cur.orelse):
                    stack.append((stmt, headers, varying))
                for stmt in reversed(cur.body):
                    stack.append((stmt, next_headers, loop_vars))
                continue

            if headers:
                # 1a. AugAssign `buf += ...` on str/bytes.
                if isinstance(cur, ast.AugAssign) and isinstance(cur.op, ast.Add):
                    tgt_dotted = _dotted_expr(cur.target)
                    tgt_is_str = (
                        isinstance(cur.target, ast.Name)
                        and cur.target.id in str_vars
                    )
                    rhs_is_str = _expr_is_str_or_bytes(
                        cur.value, str_vars, aliases
                    )
                    if tgt_is_str or rhs_is_str:
                        if not _has_suppression_comment(
                            source_lines,
                            "allow-hot-alloc",
                            [cur.lineno, *headers],
                        ):
                            end_ln = (
                                getattr(cur, "end_lineno", cur.lineno)
                                or cur.lineno
                            )
                            findings.append(
                                Finding(
                                    severity="WARNING",
                                    code="PRF05",
                                    wall="W3-MonolithLifecycle",
                                    path=f"{rel_path}:{cur.lineno}",
                                    message=(
                                        f"Quadratic string/bytes concatenation "
                                        f"`{tgt_dotted or 'value'} += ...` inside loop."
                                    ),
                                    instruction=(
                                        "Accumulate chunks in a list (`parts.append(...)`) "
                                        "and join once after the loop (`''.join(parts)` or "
                                        "`b''.join(parts)`)."
                                    ),
                                    span_start=cur.lineno,
                                    span_end=end_ln,
                                )
                            )

                # 1b. Rebinding `buf = buf + <str/bytes/f-string>`.
                elif (
                    isinstance(cur, ast.Assign)
                    and len(cur.targets) == 1
                    and isinstance(cur.value, ast.BinOp)
                    and isinstance(cur.value.op, ast.Add)
                ):
                    tgt_d = _dotted_expr(cur.targets[0])
                    left_d = _dotted_expr(cur.value.left)
                    right_d = _dotted_expr(cur.value.right)
                    if tgt_d is not None and (tgt_d == left_d or tgt_d == right_d):
                        other = (
                            cur.value.right if tgt_d == left_d else cur.value.left
                        )
                        tgt_is_str = (
                            isinstance(cur.targets[0], ast.Name)
                            and cur.targets[0].id in str_vars
                        )
                        other_is_str = _expr_is_str_or_bytes(
                            other, str_vars, aliases
                        )
                        if tgt_is_str or other_is_str:
                            if not _has_suppression_comment(
                                source_lines,
                                "allow-hot-alloc",
                                [cur.lineno, *headers],
                            ):
                                end_ln = (
                                    getattr(cur, "end_lineno", cur.lineno)
                                    or cur.lineno
                                )
                                findings.append(
                                    Finding(
                                        severity="WARNING",
                                        code="PRF05",
                                        wall="W3-MonolithLifecycle",
                                        path=f"{rel_path}:{cur.lineno}",
                                        message=(
                                            f"Quadratic string/bytes rebinding "
                                            f"`{tgt_d} = {tgt_d} + ...` inside loop."
                                        ),
                                        instruction=(
                                            "Collect pieces in a list inside the loop and "
                                            "call `''.join(parts)` or `b''.join(parts)` once "
                                            "after the loop finishes."
                                        ),
                                        span_start=cur.lineno,
                                        span_end=end_ln,
                                    )
                                )

                # 2. `<list>.insert(0, ...)` inside loop.
                elif isinstance(cur, ast.Call):
                    qual, recv, attr = _resolve_call_qualified(cur, aliases)
                    if (
                        attr == "insert"
                        and len(cur.args) >= 2
                        and isinstance(cur.args[0], ast.Constant)
                        and not isinstance(cur.args[0].value, bool)
                        and cur.args[0].value == 0
                    ):
                        if not _has_suppression_comment(
                            source_lines,
                            "allow-hot-alloc",
                            [cur.lineno, *headers],
                        ):
                            end_ln = (
                                getattr(cur, "end_lineno", cur.lineno)
                                or cur.lineno
                            )
                            findings.append(
                                Finding(
                                    severity="WARNING",
                                    code="PRF05",
                                    wall="W3-MonolithLifecycle",
                                    path=f"{rel_path}:{cur.lineno}",
                                    message=(
                                        f"O(N) head insertion `{recv or 'list'}.insert(0, ...)` "
                                        "inside a loop causes O(N^2) shifting."
                                    ),
                                    instruction=(
                                        "Use a bounded `collections.deque(maxlen=N).appendleft(...)` "
                                        "or append to the list and reverse once after the loop."
                                    ),
                                    span_start=cur.lineno,
                                    span_end=end_ln,
                                )
                            )

                    # 3. `re.compile(<loop-invariant pattern>)` inside loop.
                    elif qual == "re.compile":
                        pat_node: ast.AST | None = None
                        if cur.args:
                            pat_node = cur.args[0]
                        else:
                            for kw in cur.keywords:
                                if kw.arg == "pattern":
                                    pat_node = kw.value
                                    break
                        is_invariant = False
                        if pat_node is not None:
                            if isinstance(pat_node, ast.Constant) and isinstance(
                                pat_node.value, (str, bytes)
                            ):
                                is_invariant = True
                            else:
                                ref_names = _iter_names_in_expr(pat_node)
                                if ref_names and not (ref_names & varying):
                                    is_invariant = True
                        if is_invariant and not _has_suppression_comment(
                            source_lines,
                            "allow-hot-alloc",
                            [cur.lineno, *headers],
                        ):
                            end_ln = (
                                getattr(cur, "end_lineno", cur.lineno)
                                or cur.lineno
                            )
                            findings.append(
                                Finding(
                                    severity="WARNING",
                                    code="PRF05",
                                    wall="W3-MonolithLifecycle",
                                    path=f"{rel_path}:{cur.lineno}",
                                    message=(
                                        "Loop-invariant `re.compile(...)` called repeatedly "
                                        "inside a loop."
                                    ),
                                    instruction=(
                                        "Hoist `re.compile(...)` to a module-level constant "
                                        "or before the loop to avoid repeated regex compilation."
                                    ),
                                    span_start=cur.lineno,
                                    span_end=end_ln,
                                )
                            )

            children = list(ast.iter_child_nodes(cur))
            if children:
                stack.extend(
                    (child, headers, varying) for child in reversed(children)
                )

    mod_str_vars = _collect_str_vars(tree.body, None, aliases)
    _scan_scope(tree.body, mod_str_vars)
    return findings


# ---------------------------------------------------------------------------
# Rule PRF06: Multi-Writer Shared Mutable State Contention
# ---------------------------------------------------------------------------


def _module_uses_concurrency(
    tree: ast.Module,
    aliases: ImportAliases,
) -> bool:
    """Returns True if module imports or uses multithreading/concurrent async."""
    for mod in aliases.imported_modules:
        if mod in CONCURRENCY_MODULES or any(
            mod.startswith(f"{cm}.") for cm in CONCURRENCY_MODULES
        ):
            return True

    stack: list[ast.AST] = list(tree.body)
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Call):
            qual, _, attr = _resolve_call_qualified(cur, aliases)
            if qual in (
                "asyncio.gather",
                "asyncio.create_task",
                "asyncio.TaskGroup",
                "asyncio.to_thread",
                "threading.Thread",
                "concurrent.futures.ThreadPoolExecutor",
                "concurrent.futures.ProcessPoolExecutor",
            ):
                return True
            if attr in ("create_task", "ThreadPoolExecutor"):
                return True
        stack.extend(ast.iter_child_nodes(cur))
    return False


def _is_mutable_container_init(
    expr: ast.AST | None,
    ann: ast.AST | None,
    aliases: ImportAliases,
) -> bool:
    """Returns True if assignment creates a mutable container (excluding Queues)."""
    if isinstance(expr, (ast.Dict, ast.List, ast.Set)):
        return True
    if isinstance(expr, ast.Call):
        qual, _, _ = _resolve_call_qualified(expr, aliases)
        if qual in BOUNDED_QUEUE_CTORS or qual in UNBOUNDED_QUEUE_CTORS:
            return False
        if qual in MUTABLE_CONTAINER_CTORS:
            return True
    if ann is not None:
        base = ann.value if isinstance(ann, ast.Subscript) else ann
        dotted = _dotted_expr(base)
        if dotted is not None:
            short = dotted.rsplit(".", 1)[-1]
            if short in MUTABLE_TYPE_NAMES:
                return True
    return False


def _is_lock_context_expr(
    expr: ast.AST,
    lock_vars: set[str],
    aliases: ImportAliases,
) -> bool:
    """Returns True if a `with`/`async with` context expression is a lock."""
    dotted = _dotted_expr(expr)
    if dotted is not None:
        if dotted in lock_vars:
            return True
        last_seg = dotted.rsplit(".", 1)[-1]
        if set(_split_ident_tokens(last_seg)) & LOCK_NAME_TOKENS:
            return True
    if isinstance(expr, ast.Call):
        qual, recv, attr = _resolve_call_qualified(expr, aliases)
        if qual in LOCK_CTOR_QUALIFIED:
            return True
        if attr and (set(_split_ident_tokens(attr)) & LOCK_NAME_TOKENS):
            return True
        if recv and recv in lock_vars:
            return True
    return False


def _collect_lock_vars_in_stmts(
    stmts: Sequence[ast.stmt],
    aliases: ImportAliases,
) -> set[str]:
    """Collects variable/attribute names bound to lock/semaphore primitives."""
    locks: set[str] = set()
    stack: list[ast.AST] = list(stmts)
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Assign) and isinstance(cur.value, ast.Call):
            qual, _, _ = _resolve_call_qualified(cur.value, aliases)
            if qual in LOCK_CTOR_QUALIFIED:
                for tgt in cur.targets:
                    d = _dotted_expr(tgt)
                    if d:
                        locks.add(d)
        elif (
            isinstance(cur, ast.AnnAssign)
            and cur.value is not None
            and isinstance(cur.value, ast.Call)
        ):
            qual, _, _ = _resolve_call_qualified(cur.value, aliases)
            if qual in LOCK_CTOR_QUALIFIED:
                d = _dotted_expr(cur.target)
                if d:
                    locks.add(d)
        stack.extend(ast.iter_child_nodes(cur))
    return locks


def _collect_concurrency_targets(
    tree: ast.Module,
    aliases: ImportAliases,
) -> tuple[set[str], set[tuple[str | None, str]], set[str]]:
    """Finds concurrency target functions, target (class_or_None, method), and concurrent classes."""
    defined_classes: set[str] = {
        stmt.name for stmt in tree.body if isinstance(stmt, ast.ClassDef)
    }
    var_to_class: dict[str, str] = {}
    target_funcs: set[str] = set()
    target_methods: set[tuple[str | None, str]] = set()
    concurrent_classes: set[str] = set()

    # Pass 1: map simple variable -> ClassName instantiations & check class bodies.
    for stmt in tree.body:
        if isinstance(stmt, ast.ClassDef):
            # Check inheritance from Thread / Process.
            for base in stmt.bases:
                bd = _dotted_expr(base)
                if bd:
                    resolved_b = _resolve_dotted(bd, aliases)
                    if resolved_b in (
                        "threading.Thread",
                        "multiprocessing.Process",
                    ) or bd.rsplit(".", 1)[-1] in ("Thread", "Process"):
                        concurrent_classes.add(stmt.name)
            # Check class body for concurrency primitives / locks / fan-out.
            cstack: list[ast.AST] = list(stmt.body)
            while cstack:
                cnode = cstack.pop()
                if isinstance(cnode, ast.Call):
                    qual, _, attr = _resolve_call_qualified(cnode, aliases)
                    if qual in CONCURRENCY_PRIMITIVE_CTORS or qual in (
                        "asyncio.gather",
                        "asyncio.create_task",
                        "asyncio.to_thread",
                    ) or attr in ("create_task", "submit"):
                        concurrent_classes.add(stmt.name)
                elif isinstance(cnode, ast.AnnAssign) and cnode.annotation:
                    ann_d = _dotted_expr(
                        cnode.annotation.value
                        if isinstance(cnode.annotation, ast.Subscript)
                        else cnode.annotation
                    )
                    if ann_d:
                        res_ann = _resolve_dotted(ann_d, aliases)
                        if res_ann in CONCURRENCY_PRIMITIVE_CTORS:
                            concurrent_classes.add(stmt.name)
                cstack.extend(ast.iter_child_nodes(cnode))

    def _record_target_expr(
        expr: ast.AST,
        enclosing_class: str | None,
        local_var_class: dict[str, str],
    ) -> None:
        if isinstance(expr, ast.Name):
            target_funcs.add(expr.id)
        elif isinstance(expr, ast.Attribute):
            recv = _dotted_expr(expr.value)
            if recv == "self" and enclosing_class is not None:
                target_methods.add((enclosing_class, expr.attr))
            elif recv in local_var_class:
                cls_name = local_var_class[recv]
                target_methods.add((cls_name, expr.attr))
            elif recv in defined_classes:
                target_methods.add((recv, expr.attr))
            else:
                target_methods.add((None, expr.attr))

    def _record_coro_expr(
        expr: ast.AST,
        enclosing_class: str | None,
        local_var_class: dict[str, str],
    ) -> None:
        if isinstance(expr, ast.Call):
            _record_target_expr(expr.func, enclosing_class, local_var_class)
        elif isinstance(expr, ast.Starred):
            _record_coro_expr(expr.value, enclosing_class, local_var_class)
        elif isinstance(expr, (ast.GeneratorExp, ast.ListComp)):
            _record_coro_expr(expr.elt, enclosing_class, local_var_class)
        elif isinstance(expr, (ast.List, ast.Tuple)):
            for elt in expr.elts:
                _record_coro_expr(elt, enclosing_class, local_var_class)

    # Pass 2: walk scopes to collect var->class and concurrency target references.
    def _scan_for_targets(
        stmts: Sequence[ast.stmt],
        enclosing_class: str | None,
        inherited_vc: dict[str, str],
    ) -> None:
        local_vc = dict(inherited_vc)
        # First pick up `x = SomeClass(...)` bindings in this scope.
        for s in stmts:
            if (
                isinstance(s, ast.Assign)
                and len(s.targets) == 1
                and isinstance(s.targets[0], ast.Name)
                and isinstance(s.value, ast.Call)
            ):
                cname = _dotted_expr(s.value.func)
                if cname in defined_classes:
                    local_vc[s.targets[0].id] = cname
            elif (
                isinstance(s, ast.AnnAssign)
                and isinstance(s.target, ast.Name)
                and isinstance(s.value, ast.Call)
            ):
                cname = _dotted_expr(s.value.func)
                if cname in defined_classes:
                    local_vc[s.target.id] = cname

        stack: list[ast.AST] = list(reversed(stmts))
        while stack:
            cur = stack.pop()
            if isinstance(cur, ast.ClassDef):
                _scan_for_targets(cur.body, cur.name, local_vc)
                continue
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _scan_for_targets(cur.body, enclosing_class, local_vc)
                continue
            if isinstance(cur, ast.Call):
                qual, _, attr = _resolve_call_qualified(cur, aliases)
                if qual in ("threading.Thread", "multiprocessing.Process"):
                    tgt_expr: ast.AST | None = None
                    for kw in cur.keywords:
                        if kw.arg == "target":
                            tgt_expr = kw.value
                            break
                    if tgt_expr is None and len(cur.args) >= 2:
                        tgt_expr = cur.args[1]
                    if tgt_expr is not None:
                        _record_target_expr(tgt_expr, enclosing_class, local_vc)
                elif attr in ("submit", "map") and cur.args:
                    _record_target_expr(cur.args[0], enclosing_class, local_vc)
                elif qual == "asyncio.to_thread" and cur.args:
                    _record_target_expr(cur.args[0], enclosing_class, local_vc)
                elif (
                    qual == "asyncio.create_task" or attr == "create_task"
                ) and cur.args:
                    _record_coro_expr(cur.args[0], enclosing_class, local_vc)
                elif qual == "asyncio.gather":
                    for arg in cur.args:
                        _record_coro_expr(arg, enclosing_class, local_vc)
            children = list(ast.iter_child_nodes(cur))
            if children:
                stack.extend(reversed(children))

    _scan_for_targets(tree.body, None, var_to_class)
    return target_funcs, target_methods, concurrent_classes


def _audit_prf06_module(
    tree: ast.Module,
    source_lines: Sequence[str],
    rel_path: str,
    aliases: ImportAliases,
) -> list[Finding]:
    """Audits PRF06 (multi-writer shared mutable state contention)."""
    if not _module_uses_concurrency(tree, aliases):
        return []

    findings: list[Finding] = []
    module_locks = _collect_lock_vars_in_stmts(tree.body, aliases)
    target_funcs, target_methods, concurrent_classes = (
        _collect_concurrency_targets(tree, aliases)
    )

    # Identify module-level mutable containers (excluding queues & locks).
    module_containers: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            if _is_mutable_container_init(stmt.value, None, aliases):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name) and tgt.id not in module_locks:
                        module_containers.add(tgt.id)
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if _is_mutable_container_init(stmt.value, stmt.annotation, aliases):
                if stmt.target.id not in module_locks:
                    module_containers.add(stmt.target.id)

    def _is_method_concurrent(cls_name: str | None, fn_name: str) -> bool:
        if cls_name is None:
            return False
        if fn_name in ("__init__", "__post_init__", "__new__"):
            return False
        if cls_name in concurrent_classes:
            return True
        return (cls_name, fn_name) in target_methods or (
            None,
            fn_name,
        ) in target_methods

    def _check_function(
        fn: ast.FunctionDef | ast.AsyncFunctionDef,
        cls_name: str | None,
        cls_lineno: int | None,
        cls_locks: set[str],
        outer_containers: set[str],
    ) -> None:
        header_lines = [fn.lineno]
        if cls_lineno is not None:
            header_lines.append(cls_lineno)
        if _has_suppression_comment(source_lines, "single-writer", header_lines):
            return

        param_names: set[str] = {
            arg.arg
            for arg in (
                *fn.args.posonlyargs,
                *fn.args.args,
                *fn.args.kwonlyargs,
            )
        }
        if fn.args.vararg:
            param_names.add(fn.args.vararg.arg)
        if fn.args.kwarg:
            param_names.add(fn.args.kwarg.arg)

        # Collect global/nonlocal declarations and local rebindings inside fn.
        declared_globals: set[str] = set()
        declared_nonlocals: set[str] = set()
        local_assigned: set[str] = set()
        local_containers: set[str] = set()
        fn_locks = module_locks | cls_locks | _collect_lock_vars_in_stmts(
            fn.body, aliases
        )

        scan_stack: list[ast.AST] = list(fn.body)
        while scan_stack:
            s = scan_stack.pop()
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(s, ast.Global):
                declared_globals.update(s.names)
            elif isinstance(s, ast.Nonlocal):
                declared_nonlocals.update(s.names)
            elif isinstance(s, ast.Assign):
                is_mc = _is_mutable_container_init(s.value, None, aliases)
                for tgt in s.targets:
                    if isinstance(tgt, ast.Name):
                        local_assigned.add(tgt.id)
                        if is_mc:
                            local_containers.add(tgt.id)
            elif isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name):
                local_assigned.add(s.target.id)
                if _is_mutable_container_init(s.value, s.annotation, aliases):
                    local_containers.add(s.target.id)
            scan_stack.extend(ast.iter_child_nodes(s))

        # Active shared module containers visible in fn (not shadowed by param/local).
        shadowed = param_names | (local_assigned - declared_globals)
        visible_mod_containers = (module_containers - shadowed) | declared_globals
        is_concurrent_method = _is_method_concurrent(cls_name, fn.name)
        is_target_closure = fn.name in target_funcs and bool(outer_containers)
        visible_outer_containers = (
            (outer_containers - (param_names | (local_assigned - declared_nonlocals)))
            | declared_nonlocals
            if is_target_closure
            else set()
        )

        # Track whether a mutation occurred at lock_depth == 0.
        def _emit_prf06(node: ast.AST, target_desc: str, scope_desc: str) -> None:
            if _has_suppression_comment(
                source_lines, "single-writer", [node.lineno, *header_lines]
            ):
                return
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            findings.append(
                Finding(
                    severity="WARNING",
                    code="PRF06",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{node.lineno}",
                    message=(
                        f"Unsynchronized mutation of {scope_desc} `{target_desc}` "
                        f"inside concurrent path `{fn.name}`."
                    ),
                    instruction=(
                        f"Route writes to `{target_desc}` through a Single-Writer "
                        "bounded queue/actor, guard with `with <lock>:` / `async with <lock>:`, "
                        "or document `# prf: single-writer -- <reason>`."
                    ),
                    span_start=node.lineno,
                    span_end=end_ln,
                )
            )

        def _unwrap_shared_root(node: ast.AST) -> tuple[ast.AST, bool]:
            """Iteratively unwraps chained Subscript/Attribute to root Name or self.<attr>."""
            cur = node
            had_subscript = False
            while True:
                if isinstance(cur, ast.Subscript):
                    had_subscript = True
                    cur = cur.value
                    continue
                if isinstance(cur, ast.Attribute):
                    if isinstance(cur.value, ast.Name) and cur.value.id == "self":
                        return cur, had_subscript
                    cur = cur.value
                    continue
                return cur, had_subscript

        def _check_mutation_target(
            target: ast.AST,
            stmt_node: ast.AST,
            is_attr_or_subscript_write: bool,
        ) -> None:
            # 1. Direct variable write (only if declared global/nonlocal).
            if isinstance(target, ast.Name) and not is_attr_or_subscript_write:
                if target.id in declared_globals:
                    _emit_prf06(stmt_node, target.id, "module global")
                elif is_target_closure and target.id in declared_nonlocals:
                    _emit_prf06(stmt_node, target.id, "captured shared variable")
                return

            # 2. Subscript / nested subscript / chained attribute mutation:
            #    `M[k] = v`, `M[k]['x'] = v`, `self.data[k]['v'] = v`, `self._state = ...`.
            if isinstance(target, (ast.Subscript, ast.Attribute)):
                root, had_sub = _unwrap_shared_root(target)
                suffix = "[...]" if had_sub else ""
                if isinstance(root, ast.Name):
                    if root.id in visible_mod_containers:
                        _emit_prf06(
                            stmt_node, f"{root.id}{suffix}", "shared module state"
                        )
                    elif root.id in visible_outer_containers:
                        _emit_prf06(
                            stmt_node, f"{root.id}{suffix}", "captured shared state"
                        )
                elif (
                    is_concurrent_method
                    and isinstance(root, ast.Attribute)
                    and isinstance(root.value, ast.Name)
                    and root.value.id == "self"
                ):
                    _emit_prf06(
                        stmt_node,
                        f"self.{root.attr}{suffix}",
                        "shared instance state",
                    )

        # Walk statements tracking lock_depth.
        stmt_stack: list[tuple[ast.AST, int]] = [
            (s, 0) for s in reversed(fn.body)
        ]
        while stmt_stack:
            cur, lock_depth = stmt_stack.pop()

            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _check_function(
                    cur,
                    cls_name,
                    cls_lineno,
                    fn_locks,
                    outer_containers | local_containers,
                )
                continue

            if isinstance(cur, ast.ClassDef):
                _check_class(cur)
                continue

            if isinstance(cur, (ast.With, ast.AsyncWith)):
                is_lock = any(
                    _is_lock_context_expr(item.context_expr, fn_locks, aliases)
                    for item in cur.items
                )
                next_depth = lock_depth + (1 if is_lock else 0)
                for s in reversed(cur.body):
                    stmt_stack.append((s, next_depth))
                continue

            if lock_depth == 0:
                if isinstance(cur, ast.Assign):
                    for tgt in cur.targets:
                        _check_mutation_target(
                            tgt, cur, isinstance(tgt, (ast.Subscript, ast.Attribute))
                        )
                elif isinstance(cur, ast.AnnAssign) and cur.value is not None:
                    _check_mutation_target(
                        cur.target,
                        cur,
                        isinstance(cur.target, (ast.Subscript, ast.Attribute)),
                    )
                elif isinstance(cur, ast.AugAssign):
                    _check_mutation_target(
                        cur.target,
                        cur,
                        isinstance(cur.target, (ast.Subscript, ast.Attribute)),
                    )
                elif isinstance(cur, ast.Delete):
                    for tgt in cur.targets:
                        _check_mutation_target(
                            tgt, cur, isinstance(tgt, (ast.Subscript, ast.Attribute))
                        )
                elif (
                    isinstance(cur, ast.Call)
                    and isinstance(cur.func, ast.Attribute)
                    and cur.func.attr in MUTATING_CONTAINER_METHODS
                ):
                    attr = cur.func.attr
                    root, had_sub = _unwrap_shared_root(cur.func.value)
                    suffix = "[...]" if had_sub else ""
                    if isinstance(root, ast.Name):
                        if root.id in visible_mod_containers:
                            _emit_prf06(
                                cur,
                                f"{root.id}{suffix}.{attr}()",
                                "shared module container",
                            )
                        elif root.id in visible_outer_containers:
                            _emit_prf06(
                                cur,
                                f"{root.id}{suffix}.{attr}()",
                                "captured shared container",
                            )
                    elif (
                        is_concurrent_method
                        and isinstance(root, ast.Attribute)
                        and isinstance(root.value, ast.Name)
                        and root.value.id == "self"
                    ):
                        _emit_prf06(
                            cur,
                            f"self.{root.attr}{suffix}.{attr}()",
                            "shared instance container",
                        )

            children = list(ast.iter_child_nodes(cur))
            if children:
                stmt_stack.extend((c, lock_depth) for c in reversed(children))

    def _check_class(cls_node: ast.ClassDef) -> None:
        cls_locks = _collect_lock_vars_in_stmts(cls_node.body, aliases)
        for item in cls_node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _check_function(item, cls_node.name, cls_node.lineno, cls_locks, set())
            elif isinstance(item, ast.ClassDef):
                _check_class(item)

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _check_function(stmt, None, None, set(), set())
        elif isinstance(stmt, ast.ClassDef):
            _check_class(stmt)

    return findings


# ---------------------------------------------------------------------------
# CLI Parsing, Orchestration, Sorting & Text Rendering
# ---------------------------------------------------------------------------


def _finding_sort_key(finding: Finding) -> tuple[str, int, str, str]:
    """Deterministic sort key: (file_path, span_start or 0, code, message)."""
    base_path = (
        finding.path.rsplit(":", 1)[0]
        if finding.span_start is not None
        and finding.path.endswith(f":{finding.span_start}")
        else finding.path
    )
    return (base_path, finding.span_start or 0, finding.code, finding.message)


def _render_text(report: dict[str, Any]) -> str:
    """Renders human-readable audit report."""
    status = "PASS" if report["passed"] else "FAIL"
    lines = [
        (
            f"{report['tool']}: {status} "
            f"(errors={report['error_count']}, warnings={report['warning_count']}, "
            f"checked_files={len(report['checked_files'])}, "
            f"diff_only={report['diff_only']})"
        )
    ]
    for f in report["findings"]:
        lines.append(
            f"  [{f['severity']}] {f['code']} ({f['wall']}) {f['path']}: {f['message']}"
        )
        lines.append(f"    Instruction: {f['instruction']}")
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parses CLI arguments using JSON-aware argparse error handling."""
    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Deterministic read-only AST and benchmark gate enforcing "
            "mechanical sympathy, bounded queues, tail-percentile threshold "
            "tests, hot-loop allocation hygiene, and Single-Writer isolation "
            "(PRF01-PRF06)."
        ),
    )
    parser.add_argument(
        "path",
        help=(
            "Repository root, source directory, Python file, or single JSON "
            "benchmark file to audit."
        ),
    )
    parser.add_argument(
        "--benchmark",
        help=(
            "Optional path to benchmark.json (auto-discovered at "
            "<path>/benchmark.json when omitted)."
        ),
    )
    parser.add_argument(
        "--baseline",
        help=(
            "Optional path to baseline.json / perf_budget.json (auto-discovered "
            "at <path>/baseline.json or <path>/perf_budget.json when omitted)."
        ),
    )
    parser.add_argument(
        "--min-samples",
        type=int,
        default=None,
        help=(
            "Minimum sample_count required per benchmark entry. Precedence: "
            "CLI --min-samples > baseline.json min_sample_count > built-in "
            "default 30."
        ),
    )
    parser.add_argument(
        "--max-regression-pct",
        type=float,
        default=None,
        help=(
            "Maximum allowed regression percentage over baseline. Precedence: "
            "explicit CLI --max-regression-pct (overrides both top-level and "
            "per-benchmark budgets.<name>.max_regression_pct) > per-benchmark "
            "budgets.<name>.max_regression_pct > top-level baseline.json "
            "max_regression_pct > built-in default 10.0."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope Python AST rules (PRF01-PRF03, PRF05-PRF06) to changed "
            "files/lines while keeping JSON benchmark/threshold rules active."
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
        help="Promote WARNING findings (PRF05, PRF06) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def _resolve_cli_secondary_path(
    raw_arg: str,
    candidate_roots: Sequence[pathlib.Path],
) -> pathlib.Path:
    """Resolves a relative CLI path preferring audited roots over CWD."""
    cand = pathlib.Path(raw_arg)
    if not cand.is_absolute():
        for root in candidate_roots:
            if not root.is_dir():
                continue
            alt = root / cand
            if alt.exists() or alt.is_symlink():
                return alt
    return cand


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits the target path against all PRF01-PRF06 rules.

    Args:
        args: The parsed command-line arguments namespace.

    Returns:
        A tuple of `(exit_code, report)` where `exit_code` is `0` when no
        errors are found or `1` otherwise, and `report` is the structured audit
        report dictionary.

    Raises:
        FatalCliError: If an argument is invalid, a target or configuration
            path is missing or escapes the audited root, a file cannot be read
            or parsed, or git diff collection fails.
        RecursionError: If deeply nested Python or JSON input exceeds the
            parser recursion limit.
    """
    if args.min_samples is not None and args.min_samples <= 0:
        raise FatalCliError(
            "INVALID_ARGUMENT",
            f"`--min-samples` must be a positive integer (got {args.min_samples}).",
            "Pass a positive integer >= 1 to --min-samples (default: 30).",
        )
    if args.max_regression_pct is not None and (
        not math.isfinite(args.max_regression_pct)
        or args.max_regression_pct < 0.0
    ):
        raise FatalCliError(
            "INVALID_ARGUMENT",
            (
                "`--max-regression-pct` must be a finite number >= 0 "
                f"(got {args.max_regression_pct})."
            ),
            "Pass a finite non-negative float (e.g., 10.0) to --max-regression-pct.",
        )

    _validate_base_ref(args.base_ref)

    target_raw = pathlib.Path(args.path)
    if not target_raw.exists():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing repository root, directory, Python file, or benchmark JSON file.",
        )
    target = target_raw.resolve()
    if not (target.is_dir() or target.is_file()):
        raise FatalCliError(
            "INVALID_PATH",
            f"Target path is neither a regular file nor a directory: {args.path}",
            f"Pass a regular file or directory path to {TOOL_NAME}.",
        )

    audited_root = target if target.is_dir() else target.parent

    # Resolve explicit or auto-discovered benchmark.json.
    benchmark_doc: BenchmarkDoc | None = None
    if args.benchmark is not None:
        bench_cand = _resolve_cli_secondary_path(args.benchmark, (audited_root,))
        bench_res = _check_symlink_escape(bench_cand, audited_root, "--benchmark")
        bench_disp = _display_path_for(bench_res, target)
        benchmark_doc = _load_benchmark_doc(bench_res, bench_disp)
    elif target.is_file() and target.suffix == ".json":
        benchmark_doc = _load_benchmark_doc(target, target.name)
    elif target.is_dir():
        auto_bench = target / DEFAULT_BENCHMARK_NAME
        if auto_bench.exists() or auto_bench.is_symlink():
            bench_res = _check_symlink_escape(
                auto_bench, audited_root, DEFAULT_BENCHMARK_NAME
            )
            benchmark_doc = _load_benchmark_doc(bench_res, DEFAULT_BENCHMARK_NAME)

    # Resolve explicit or auto-discovered baseline.json / perf_budget.json.
    baseline_doc: BaselineDoc | None = None
    if args.baseline is not None:
        base_cand = _resolve_cli_secondary_path(args.baseline, (audited_root,))
        base_res = _check_symlink_escape(base_cand, audited_root, "--baseline")
        base_disp = _display_path_for(base_res, target)
        baseline_doc = _load_baseline_doc(base_res, base_disp)
    elif target.is_dir():
        for default_name in DEFAULT_BASELINE_NAMES:
            auto_base = target / default_name
            if auto_base.exists() or auto_base.is_symlink():
                base_res = _check_symlink_escape(
                    auto_base, audited_root, default_name
                )
                baseline_doc = _load_baseline_doc(base_res, default_name)
                break

    audited_roots: list[pathlib.Path] = [target]
    diff_active = bool(args.diff_only or args.changed_files is not None)
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_files: set[str] = set()
    all_findings: list[Finding] = []

    # 1. Manifest-wide JSON rules: PRF03 (JSON) + PRF04 (Threshold Tests).
    if benchmark_doc is not None:
        checked_files.add(benchmark_doc.display_path)
    if baseline_doc is not None:
        checked_files.add(baseline_doc.display_path)
    if benchmark_doc is not None or baseline_doc is not None:
        all_findings.extend(
            _audit_benchmarks_and_thresholds(
                benchmark_doc,
                baseline_doc,
                args.min_samples,
                args.max_regression_pct,
            )
        )

    # 2. Source-code Python AST rules: PRF01, PRF02, PRF03 (Python), PRF05, PRF06.
    py_files = _discover_py_files(target)
    for fp in py_files:
        if target.is_dir() and fp.is_relative_to(target):
            if _has_skip_dir_component(fp.relative_to(target).parts):
                continue
        if diff_map is not None and fp not in diff_map:
            continue

        is_test = target.is_dir() and _is_test_py_file(fp, target)
        rel = _display_path_for(fp, target)
        tree, source_lines = _parse_python_file(fp, rel)
        aliases = _collect_module_imports(tree)

        file_findings: list[Finding] = []
        if is_test:
            # Test modules only check PRF03 perf assertions (never prod loop/queue rules).
            file_findings.extend(_audit_prf03_python_module(tree, rel, aliases))
            if file_findings:
                checked_files.add(rel)
        else:
            checked_files.add(rel)
            file_findings.extend(
                _audit_prf01_module(tree, source_lines, rel, aliases)
            )
            file_findings.extend(_audit_prf02_module(tree, rel, aliases))
            file_findings.extend(_audit_prf03_python_module(tree, rel, aliases))
            file_findings.extend(
                _audit_prf05_module(tree, source_lines, rel, aliases)
            )
            file_findings.extend(
                _audit_prf06_module(tree, source_lines, rel, aliases)
            )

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

    # Promote WARNING findings to ERROR when --strict is enabled.
    promoted: list[Finding] = []
    for f in all_findings:
        if args.strict and f.severity == "WARNING":
            promoted.append(dataclasses.replace(f, severity="ERROR"))
        else:
            promoted.append(f)

    promoted.sort(key=_finding_sort_key)

    error_count = sum(1 for f in promoted if f.severity == "ERROR")
    warning_count = sum(1 for f in promoted if f.severity == "WARNING")
    passed = error_count == 0
    report: dict[str, Any] = {
        "tool": TOOL_NAME,
        "passed": passed,
        "error_count": error_count,
        "warning_count": warning_count,
        "diff_only": diff_active,
        "checked_files": sorted(checked_files),
        "findings": [f.to_dict() for f in promoted],
    }
    return (0 if passed else 1), report


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the CLI audit and writes the formatted report to stdout.

    Args:
        argv: Optional. The command-line argument sequence to parse. Defaults
            to None, which reads arguments from `sys.argv[1:]`.

    Returns:
        The process exit code: `0` when the audit passes, `1` when audit errors
        are reported, or `2` on fatal CLI, I/O, or parse errors.
    """
    args = _parse_args(argv)
    try:
        code, report = run_audit(args)
    except FatalCliError as err:
        return _emit_fatal(err.code, err.message, err.instruction, args.as_json)
    except RecursionError as err:
        return _emit_fatal(
            "PARSE_LIMIT_EXCEEDED",
            f"Input exceeded maximum nesting depth during analysis: {err}",
            "Simplify deeply nested Python expressions or control flow and retry.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
