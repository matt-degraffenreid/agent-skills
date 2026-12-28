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
"""Audits Python ASTs, SQL files, and manifests for resilience boundaries (RES01-RES06).

Enforces resilient distributed integration boundaries:
  RES01  Outbound remote/process call missing explicit finite timeout.
  RES02  Silent failure swallowing on remote calls without log/raise/breaker.
  RES03  Retry storm hazard (unbounded retry or missing backoff/jitter & breaker).
  RES04  External transport imports or raw wire payloads leaking into domain code.
  RES05  Integration Database anti-pattern (foreign table access or multi-writer DB).
  RES06  Unbounded resource pool or misconfigured circuit breaker (manifest & AST).

Typical usage example:

    python3 -B scripts/check_resilience_boundaries.py . --strict --json
    python3 -B scripts/check_resilience_boundaries.py . --manifest resilience.json --json
    python3 -B scripts/check_resilience_boundaries.py . --diff-only --base-ref HEAD --strict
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

TOOL_NAME = "check_resilience_boundaries"
DEFAULT_MANIFEST_NAME = "resilience.json"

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

DEFAULT_DOMAIN_SEGMENTS: frozenset[str] = frozenset({
    "domain",
    "core",
    "model",
    "models",
    "entities",
    "use_cases",
    "services",
})

GATEWAY_EXCLUDE_TOKENS: frozenset[str] = frozenset({
    "gateway",
    "gateways",
    "adapter",
    "adapters",
    "client",
    "clients",
    "connector",
    "connectors",
    "integration",
    "integrations",
    "http",
    "transport",
    "cli",
    "main",
})

REQUESTS_HTTP_METHODS: frozenset[str] = frozenset({
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "request",
})

HTTPX_HTTP_METHODS: frozenset[str] = frozenset({
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "request",
    "stream",
    "send",
})

HTTPX_CLIENT_CLASSES: frozenset[str] = frozenset({
    "Client",
    "AsyncClient",
})

SUBPROCESS_CALL_METHODS: frozenset[str] = frozenset({
    "run",
    "call",
    "check_call",
    "check_output",
})

HTTP_CLIENT_CLASSES: frozenset[str] = frozenset({
    "HTTPConnection",
    "HTTPSConnection",
})

DOMAIN_TRANSPORT_MODULES: frozenset[str] = frozenset({
    "requests",
    "httpx",
    "urllib.request",
    "http.client",
    "aiohttp",
})

BROAD_OR_TRANSPORT_EXCEPTIONS: frozenset[str] = frozenset({
    "Exception",
    "BaseException",
    "OSError",
    "IOError",
    "TimeoutError",
    "ConnectionError",
    "ConnectionRefusedError",
    "ConnectionResetError",
    "ConnectionAbortedError",
    "BrokenPipeError",
    "RequestException",
    "HTTPError",
    "URLError",
    "Timeout",
    "ConnectTimeout",
    "ReadTimeout",
    "TimeoutException",
    "TransportError",
    "NetworkError",
    "SubprocessError",
    "TimeoutExpired",
    "CalledProcessError",
})

REMOTE_RECEIVER_TOKENS: frozenset[str] = frozenset({
    "client",
    "gateway",
    "adapter",
    "connector",
    "transport",
    "remote",
    "upstream",
    "http",
    "rpc",
    "grpc",
    "stub",
    "session",
})

REMOTE_FUNC_PREFIXES: tuple[str, ...] = (
    "fetch_",
    "call_",
    "invoke_remote",
    "send_request",
    "request_",
)

RESPONSE_VAR_NAMES: frozenset[str] = frozenset({
    "resp",
    "response",
    "http_resp",
    "http_response",
    "api_resp",
    "api_response",
    "raw_resp",
    "raw_response",
    "res",
})

LOG_RECEIVER_RE = re.compile(r"(?i)^(?:_?log(?:ger)?|logging|audit_log(?:ger)?)$")
LOG_METHOD_NAMES: frozenset[str] = frozenset({
    "debug",
    "info",
    "warning",
    "warn",
    "error",
    "critical",
    "exception",
    "log",
})

BREAKER_OR_PROBE_TOKENS: frozenset[str] = frozenset({
    "breaker",
    "circuit",
    "trip",
    "probe",
    "metric",
    "metrics",
    "counter",
    "increment",
    "alert",
    "notify",
    "telemetry",
    "sentry",
    "observer",
})

BREAKER_OR_PROBE_CALLS: frozenset[str] = frozenset({
    "record_failure",
    "on_failure",
    "record_error",
    "capture_exception",
    "report_error",
    "trip_breaker",
    "open_circuit",
    "mark_failed",
    "allow_request",
    "is_open",
})

RETRY_VAR_TOKENS: frozenset[str] = frozenset({
    "attempt",
    "attempts",
    "retry",
    "retries",
    "tries",
    "try_num",
    "try_idx",
    "retry_num",
    "retry_idx",
})

BACKOFF_TOKENS: frozenset[str] = frozenset({
    "sleep",
    "backoff",
    "jitter",
    "wait",
    "delay",
    "retry_after",
})

BREAKER_GUARD_TOKENS: frozenset[str] = frozenset({
    "breaker",
    "circuit",
    "allow_request",
    "is_open",
    "half_open",
})

PAGINATION_TOKENS: frozenset[str] = frozenset({
    "cursor",
    "next_cursor",
    "next_page",
    "next_url",
    "page_token",
    "next_token",
    "has_more",
    "continuation",
    "continuation_token",
})

POOL_CONSTRUCTOR_NAMES: frozenset[str] = frozenset({
    "ThreadPoolExecutor",
    "ProcessPoolExecutor",
    "create_engine",
    "ConnectionPool",
    "SimpleConnectionPool",
    "ThreadedConnectionPool",
    "PoolManager",
    "TCPConnector",
    "Limits",
})

EXEMPT_SHARED_DB_MODES: frozenset[str] = frozenset({
    "read_only",
    "read_replica",
    "migration_exempt",
})

SQL_EXEC_CALL_NAMES: frozenset[str] = frozenset({
    "execute",
    "executemany",
    "executescript",
    "exec_driver_sql",
    "execute_query",
    "exec_sql",
    "run_sql",
    "text",
    "raw",
    "read_sql",
    "read_sql_query",
    "read_sql_table",
    "fetchall",
    "fetchone",
    "fetchval",
    "fetchrow",
})

_SQL_DIRECT_CLAUSE_RE = re.compile(
    r"(?i)(?:\bINSERT\b(?:\s+OR\s+[A-Z]+|\s+IGNORE)?\s+INTO\b"
    r"|\bDELETE\s+FROM\b"
    r"|\b(?:TRUNCATE|ALTER|DROP|CREATE)\s+TABLE\b)"
)

_SQL_PAIR_RES: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = (
    (re.compile(r"(?i)\bSELECT\b"), re.compile(r"(?i)\bFROM\b")),
    (re.compile(r"(?i)\bUPDATE\b"), re.compile(r"(?i)\bSET\b")),
    (re.compile(r"(?i)\bJOIN\b"), re.compile(r"(?i)\b(?:ON|USING)\b")),
)


def _has_structural_sql(masked: str) -> bool:
    """Linear-time O(N) check for structural SQL syntax (zero backtracking)."""
    if _SQL_DIRECT_CLAUSE_RE.search(masked):
        return True
    for kw1_re, kw2_re in _SQL_PAIR_RES:
        m1 = kw1_re.search(masked)
        if m1 is not None:
            m2 = kw2_re.search(masked, m1.end())
            if m2 is not None and m2.start() > m1.end():
                return True
    return False

_TRY_NODE_TYPES: tuple[type[ast.AST], ...] = (
    (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
)

DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
TOKEN_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)|[0-9]+")
RETRY_COMMENT_RE = re.compile(r"(?i)#.*\bretr(?:y|ies|ying)\b")


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic resilience-boundary finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `RES01` through `RES06`.
        wall: The resilience invariant category associated with the finding.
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


@dataclasses.dataclass(frozen=True)
class ServiceOwnership:
    """Holds a validated database ownership declaration for RES05 checks.

    Attributes:
        source_display_path: The portable relative POSIX path to the manifest
            or standalone ownership file.
        current_service: The name of the service being audited.
        owned_tables: The table names owned by `current_service`.
        foreign_tables: A mapping from foreign table names to their owning
            service names.
        shared_database_services: Pairs of `(service_name, access_mode)` for
            other services sharing the same database instance.
    """

    source_display_path: str
    current_service: str
    owned_tables: tuple[str, ...]
    foreign_tables: dict[str, str]
    shared_database_services: tuple[tuple[str, str], ...]


@dataclasses.dataclass(frozen=True)
class ResilienceManifest:
    """Holds a structurally validated `resilience.json` manifest.

    Attributes:
        path: The resolved filesystem path to the manifest file.
        display_path: The portable relative POSIX display path to the manifest.
        domain_paths: The configured relative path prefixes or globs treated as
            domain modules.
        gateway_paths: The configured relative path prefixes or globs exempted
            as external integration gateway modules.
        service_ownership: Optional. The validated database ownership
            configuration declared in the manifest, or None when omitted.
        resource_pools: The validated resource pool configuration dictionaries
            declared in the manifest.
        circuit_breakers: The validated circuit breaker configuration
            dictionaries declared in the manifest.
    """

    path: pathlib.Path
    display_path: str
    domain_paths: tuple[str, ...]
    gateway_paths: tuple[str, ...]
    service_ownership: ServiceOwnership | None
    resource_pools: tuple[dict[str, Any], ...]
    circuit_breakers: tuple[dict[str, Any], ...]


class FatalCliError(Exception):
    """Signals a fail-closed exit-2 operational, manifest, or git error.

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
    """Writes a structured exit-2 error to stdout (JSON) or stderr (text)."""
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
    """Rejects non-RFC-8259 JSON constants such as NaN and Infinity."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _is_strict_int(value: Any) -> bool:
    """Returns True for int values while explicitly excluding bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> bool:
    """Returns True for finite int/float values while excluding bool."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _split_tokens(identifier: str) -> set[str]:
    """Splits snake_case, kebab-case, dot, or CamelCase into lowercase tokens."""
    tokens: set[str] = set()
    for part in re.split(r"[_.\-/]+", identifier):
        if not part:
            continue
        found = TOKEN_SPLIT_RE.findall(part)
        if found:
            tokens.update(tok.lower() for tok in found)
        else:
            tokens.add(part.lower())
    return tokens


def _normalize_rel_posix(raw: str) -> str:
    """Normalizes a relative POSIX path string without leading ./."""
    clean = raw.replace("\\", "/").strip()
    while clean.startswith("./"):
        clean = clean[2:]
    return clean.rstrip("/")


def _tokenize_glob_segment(seg_pat: str) -> list[tuple[str, Any]]:
    """Tokenizes a single POSIX glob segment (collapsing consecutive `*`)."""
    tokens: list[tuple[str, Any]] = []
    idx = 0
    length = len(seg_pat)
    while idx < length:
        ch = seg_pat[idx]
        if ch == "*":
            while idx < length and seg_pat[idx] == "*":
                idx += 1
            tokens.append(("star", None))
        elif ch == "?":
            tokens.append(("qmark", None))
            idx += 1
        elif ch == "[":
            end = idx + 1
            if end < length and seg_pat[end] in ("!", "^"):
                end += 1
            if end < length and seg_pat[end] == "]":
                end += 1
            while end < length and seg_pat[end] != "]":
                end += 1
            if end >= length:
                tokens.append(("lit", "["))
                idx += 1
            else:
                body = seg_pat[idx + 1 : end]
                neg = False
                if body and body[0] in ("!", "^"):
                    neg = True
                    body = body[1:]
                chars: set[str] = set()
                ranges: list[tuple[str, str]] = []
                pos = 0
                blen = len(body)
                while pos < blen:
                    if pos + 2 < blen and body[pos + 1] == "-":
                        lo, hi = body[pos], body[pos + 2]
                        if lo <= hi:
                            ranges.append((lo, hi))
                        pos += 3
                    else:
                        chars.add(body[pos])
                        pos += 1
                tokens.append(("class", (neg, chars, tuple(ranges))))
                idx = end + 1
        else:
            tokens.append(("lit", ch))
            idx += 1
    return tokens


def _match_glob_segment(seg_pat: str, seg_val: str) -> bool:
    """Polynomial-time DP matcher for one path segment (`*`, `?`, `[...]`)."""
    tokens = _tokenize_glob_segment(seg_pat)
    n = len(seg_val)
    dp = [False] * (n + 1)
    dp[0] = True
    for kind, data in tokens:
        nxt = [False] * (n + 1)
        if kind == "star":
            seen = False
            for j in range(n + 1):
                if dp[j]:
                    seen = True
                nxt[j] = seen
        elif kind == "qmark":
            for j in range(n):
                if dp[j]:
                    nxt[j + 1] = True
        elif kind == "lit":
            for j in range(n):
                if dp[j] and seg_val[j] == data:
                    nxt[j + 1] = True
        else:
            neg, chars, ranges = data
            for j in range(n):
                if not dp[j]:
                    continue
                ch = seg_val[j]
                matched = ch in chars or any(lo <= ch <= hi for lo, hi in ranges)
                if matched != neg:
                    nxt[j + 1] = True
        dp = nxt
    return dp[n]


def _glob_match(pattern: str, candidate: str) -> bool:
    """Linear/polynomial segment-wise DP POSIX glob matcher (ReDoS-free)."""
    norm_pat = _normalize_rel_posix(pattern)
    norm_val = _normalize_rel_posix(candidate)
    if not norm_pat:
        return not norm_val

    raw_pat_segs = [seg for seg in norm_pat.split("/") if seg]
    pat_segs: list[str] = []
    for seg in raw_pat_segs:
        # Collapse consecutive `**` segments so `**/**/...` stays O(1).
        if seg == "**" and pat_segs and pat_segs[-1] == "**":
            continue
        pat_segs.append(seg)

    val_segs = [seg for seg in norm_val.split("/") if seg]
    n = len(val_segs)
    dp = [False] * (n + 1)
    dp[0] = True

    for pseg in pat_segs:
        nxt = [False] * (n + 1)
        if pseg == "**":
            seen = False
            for j in range(n + 1):
                if dp[j]:
                    seen = True
                nxt[j] = seen
        else:
            for j in range(n):
                if dp[j] and _match_glob_segment(pseg, val_segs[j]):
                    nxt[j + 1] = True
        dp = nxt
        if not any(dp):
            return False
    return dp[n]


def _path_matches_configured(
    rel_posix: str,
    parts: Sequence[str],
    configured: Sequence[str],
) -> bool:
    """Checks whether a file path matches configured path prefixes, globs, or dirs."""
    norm_rel = _normalize_rel_posix(rel_posix)
    norm_parts_lower = [p.lower() for p in parts]
    joined_lower = "/".join(norm_parts_lower)
    for raw_pat in configured:
        pat = _normalize_rel_posix(raw_pat)
        if not pat:
            continue
        if any(ch in pat for ch in ("*", "?", "[")):
            if _glob_match(pat, norm_rel) or _glob_match(
                pat.lower(), joined_lower
            ):
                return True
        else:
            pat_lower = pat.lower()
            if (
                norm_rel.lower() == pat_lower
                or norm_rel.lower().startswith(pat_lower + "/")
                or joined_lower.endswith("/" + pat_lower)
                or f"/{pat_lower}/" in f"/{joined_lower}/"
                or pat_lower in norm_parts_lower[:-1]
            ):
                return True
    return False


def _is_test_file(path: pathlib.Path) -> bool:
    """Returns True for Python test modules or pytest conftest modules."""
    name = path.name
    return name.endswith(".py") and (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )


def _is_in_test_dir(fp: pathlib.Path, target: pathlib.Path) -> bool:
    """Returns True if fp sits inside a tests/ or test/ directory under target."""
    if not target.is_dir():
        return False
    try:
        rel_parts = fp.resolve().relative_to(target.resolve()).parts[:-1]
    except ValueError:
        return False
    return any(part.lower() in ("tests", "test") for part in rel_parts)


def _has_skip_dir_component(rel_parts: Sequence[str]) -> bool:
    """Returns True if any parent directory component is in SKIP_DIRS."""
    return any(part in SKIP_DIRS for part in rel_parts[:-1])


def _display_path_for(fp: pathlib.Path, target: pathlib.Path) -> str:
    """Computes a portable relative POSIX path without leaking host directories."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
        try:
            return resolved.relative_to(target_res.parent).as_posix()
        except ValueError:
            return resolved.name
    if resolved.is_relative_to(target_res):
        rel = resolved.relative_to(target_res).as_posix()
        return rel if rel and rel != "." else resolved.name
    return resolved.name


def _discover_files(
    root: pathlib.Path,
    *,
    suffixes: frozenset[str],
) -> list[pathlib.Path]:
    """Discovers files under root while skipping SKIP_DIRS and escaping symlinks."""
    root_res = root.resolve()
    if root_res.is_file():
        return [root_res] if root_res.suffix.lower() in suffixes else []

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
            if cand.suffix.lower() not in suffixes:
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


def _has_symlink_component(
    path_obj: pathlib.Path,
    stop_root: pathlib.Path,
) -> bool:
    """Returns True if path_obj or any ancestor down to stop_root is a symlink."""
    cur = path_obj
    stop_abs = pathlib.Path(os.path.abspath(stop_root))
    cur_abs = pathlib.Path(os.path.abspath(cur))
    if cur.is_symlink():
        return True
    try:
        rel = cur_abs.relative_to(stop_abs)
    except ValueError:
        return cur.is_symlink()
    probe = stop_abs
    for part in rel.parts:
        probe = probe / part
        if probe.is_symlink():
            return True
    return False


def _resolve_config_file(
    raw_arg: str,
    target: pathlib.Path,
    label: str,
) -> tuple[pathlib.Path, str]:
    """Resolves an explicit --manifest/--ownership path with fail-closed checks."""
    confinement_root = target if target.is_dir() else target.parent
    raw_path = pathlib.Path(raw_arg)
    if raw_path.is_absolute():
        cand = raw_path
    elif raw_path.exists() or raw_path.is_symlink():
        cand = raw_path
    elif (confinement_root / raw_path).exists() or (
        confinement_root / raw_path
    ).is_symlink():
        cand = confinement_root / raw_path
    else:
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"{label} path does not exist: {raw_arg}",
            f"Pass an existing readable UTF-8 JSON file for {label}.",
        )

    if not (cand.exists() or cand.is_symlink()):
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"{label} path does not exist: {raw_arg}",
            f"Pass an existing readable UTF-8 JSON file for {label}.",
        )

    is_sym = _has_symlink_component(cand, confinement_root)
    try:
        resolved = cand.resolve(strict=True)
    except OSError as err:
        if is_sym:
            target_unresolved = cand.resolve(strict=False)
            if not target_unresolved.is_relative_to(confinement_root.resolve()):
                raise FatalCliError(
                    "SYMLINK_ESCAPE",
                    f"{label} symlink escapes the audited target root.",
                    f"Keep {label} strictly inside the audited repository.",
                ) from err
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to resolve {label} ({cand.name}): {err}",
            f"Fix or replace the broken {label} file or symlink.",
        ) from err

    if is_sym and not resolved.is_relative_to(confinement_root.resolve()):
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"{label} symlink resolves outside the audited target root.",
            f"Keep {label} strictly inside the audited repository.",
        )

    if not resolved.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"{label} path is not a regular file: {cand.name}",
            f"Pass a valid JSON file path for {label}.",
        )

    return resolved, _display_path_for(resolved, target)


def _load_json_strict(path: pathlib.Path, display_path: str, label: str) -> Any:
    """Reads and parses strict RFC-8259 JSON, failing closed with exit 2."""
    try:
        raw = path.read_text(encoding="utf-8")
        if raw.startswith("\ufeff"):
            raw = raw[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to read {label} as UTF-8 ({display_path}): {err}",
            f"Ensure {display_path} is a readable UTF-8 JSON file.",
        ) from err
    try:
        return json.loads(raw, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "INVALID_JSON",
            f"Invalid JSON in {label} ({display_path}): {err}",
            f"Fix JSON syntax or non-finite numbers in {display_path} and retry.",
        ) from err


def _parse_str_list(
    data: dict[str, Any],
    key: str,
    display_path: str,
) -> tuple[str, ...]:
    """Validates an optional JSON array of strings (exit 2 on wrong container)."""
    if key not in data or data[key] is None:
        return ()
    raw = data[key]
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} field `{key}` must be a JSON array of strings.",
            f"Set `{key}` to a list of string paths or identifiers in {display_path}.",
        )
    return tuple(item.strip() for item in raw if item.strip())


def _parse_service_ownership(
    raw: Any,
    display_path: str,
) -> ServiceOwnership:
    """Validates service_ownership container structure (exit 2 on corruption)."""
    if not isinstance(raw, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} field `service_ownership` must be a JSON object.",
            f"Define `service_ownership` as a JSON object in {display_path}.",
        )

    current_service = raw.get("current_service", "")
    if current_service is None:
        current_service = ""
    if not isinstance(current_service, str):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} field `service_ownership.current_service` must be a string.",
            "Set `current_service` to the owning service name string.",
        )

    owned_tables = _parse_str_list(raw, "owned_tables", display_path)

    foreign_tables: dict[str, str] = {}
    if "foreign_tables" in raw and raw["foreign_tables"] is not None:
        raw_ft = raw["foreign_tables"]
        if isinstance(raw_ft, dict):
            for tbl, owner in raw_ft.items():
                if not isinstance(tbl, str) or not isinstance(owner, str):
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        (
                            f"Manifest {display_path} `service_ownership.foreign_tables` "
                            "object entries must map string table names to string owners."
                        ),
                        "Map each foreign table string to its owning service name string.",
                    )
                if tbl.strip():
                    foreign_tables[tbl.strip().lower()] = owner.strip() or "another service"
        elif isinstance(raw_ft, list):
            for item in raw_ft:
                if not isinstance(item, str):
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        (
                            f"Manifest {display_path} `service_ownership.foreign_tables` "
                            "array must contain only string table names."
                        ),
                        "List foreign table names as strings or a table->service object.",
                    )
                if item.strip():
                    foreign_tables[item.strip().lower()] = "another service"
        else:
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Manifest {display_path} field `service_ownership.foreign_tables` "
                    "must be a JSON object or array of strings."
                ),
                "Set `foreign_tables` to an object `{table: owner}` or list of table names.",
            )

    shared_entries: list[tuple[str, str]] = []
    if (
        "shared_database_services" in raw
        and raw["shared_database_services"] is not None
    ):
        raw_shared = raw["shared_database_services"]
        if not isinstance(raw_shared, list):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Manifest {display_path} field `service_ownership.shared_database_services` "
                    "must be a JSON array."
                ),
                "Set `shared_database_services` to a list of service strings or access objects.",
            )
        for idx, entry in enumerate(raw_shared):
            if isinstance(entry, str):
                if entry.strip():
                    shared_entries.append((entry.strip(), "read_write"))
            elif isinstance(entry, dict):
                svc = entry.get("service")
                if not isinstance(svc, str) or not svc.strip():
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        (
                            f"Manifest {display_path} `shared_database_services[{idx}]` "
                            "must include a non-empty string `service`."
                        ),
                        "Provide a non-empty `service` string on each shared database entry.",
                    )
                access_raw = entry.get("access", "read_write")
                if access_raw is None:
                    access_raw = "read_write"
                if not isinstance(access_raw, str):
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        (
                            f"Manifest {display_path} `shared_database_services[{idx}].access` "
                            "must be a string."
                        ),
                        (
                            "Set `access` to one of `read_write`, `read_only`, "
                            "`read_replica`, or `migration_exempt`."
                        ),
                    )
                shared_entries.append((svc.strip(), access_raw.strip().lower()))
            else:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Manifest {display_path} `shared_database_services[{idx}]` "
                        "must be a string or JSON object."
                    ),
                    "Use strings or `{service, access}` objects inside `shared_database_services`.",
                )

    return ServiceOwnership(
        source_display_path=display_path,
        current_service=current_service.strip(),
        owned_tables=owned_tables,
        foreign_tables=foreign_tables,
        shared_database_services=tuple(shared_entries),
    )


def _parse_object_list(
    data: dict[str, Any],
    key: str,
    display_path: str,
) -> tuple[dict[str, Any], ...]:
    """Validates an optional JSON array of dict objects (exit 2 on corruption)."""
    if key not in data or data[key] is None:
        return ()
    raw = data[key]
    if not isinstance(raw, list):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} field `{key}` must be a JSON array.",
            f"Set `{key}` to a JSON array of configuration objects in {display_path}.",
        )
    items: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Manifest {display_path} element `{key}[{idx}]` must be a "
                    f"JSON object (got {type(entry).__name__})."
                ),
                f"Ensure every element in `{key}` is a JSON object.",
            )
        items.append(entry)
    return tuple(items)


def _load_manifest(
    path: pathlib.Path,
    display_path: str,
) -> ResilienceManifest:
    """Loads and validates resilience.json container types."""
    data = _load_json_strict(path, display_path, "resilience manifest")
    if not isinstance(data, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} root must be a JSON object.",
            "Define resilience.json as a top-level JSON object.",
        )

    domain_paths = _parse_str_list(data, "domain_paths", display_path)
    gateway_paths = _parse_str_list(data, "gateway_paths", display_path)

    ownership: ServiceOwnership | None = None
    if "service_ownership" in data and data["service_ownership"] is not None:
        ownership = _parse_service_ownership(
            data["service_ownership"], display_path
        )

    resource_pools = _parse_object_list(data, "resource_pools", display_path)
    circuit_breakers = _parse_object_list(
        data, "circuit_breakers", display_path
    )

    return ResilienceManifest(
        path=path,
        display_path=display_path,
        domain_paths=domain_paths,
        gateway_paths=gateway_paths,
        service_ownership=ownership,
        resource_pools=resource_pools,
        circuit_breakers=circuit_breakers,
    )


def _load_standalone_ownership(
    path: pathlib.Path,
    display_path: str,
) -> ServiceOwnership:
    """Loads a standalone --ownership JSON file."""
    data = _load_json_strict(path, display_path, "ownership manifest")
    if not isinstance(data, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Ownership manifest {display_path} root must be a JSON object.",
            "Define the ownership manifest as a JSON object.",
        )
    if "service_ownership" in data and isinstance(data["service_ownership"], dict):
        return _parse_service_ownership(data["service_ownership"], display_path)
    return _parse_service_ownership(data, display_path)


# ---------------------------------------------------------------------------
# Manifest-Wide Rules (RES05 shared DB writers & RES06 pools / breakers)
# ---------------------------------------------------------------------------


def _audit_manifest_ownership_res05(ownership: ServiceOwnership) -> list[Finding]:
    """Checks shared_database_services for multi-writer Integration DB (RES05)."""
    writers: list[str] = []
    seen: set[str] = set()
    for svc_name, access in ownership.shared_database_services:
        if access in EXEMPT_SHARED_DB_MODES:
            continue
        key = svc_name.lower()
        if key not in seen:
            seen.add(key)
            writers.append(svc_name)
    if len(writers) > 1:
        writer_list = ", ".join(writers)
        return [
            Finding(
                severity="ERROR",
                code="RES05",
                wall="W2-Parity",
                path=ownership.source_display_path,
                message=(
                    "Integration Database anti-pattern: multiple services have "
                    f"read_write access to a shared database ({writer_list})."
                ),
                instruction=(
                    "Isolate write ownership to a single Application Database "
                    "service and expose cross-service access via published APIs "
                    "or a read-only reporting replica."
                ),
            )
        ]
    return []


def _audit_manifest_pools_and_breakers_res06(
    manifest: ResilienceManifest,
) -> list[Finding]:
    """Checks resource_pools[] and circuit_breakers[] bounds in resilience.json."""
    findings: list[Finding] = []

    for idx, pool in enumerate(manifest.resource_pools):
        raw_name = pool.get("name")
        label = (
            raw_name.strip()
            if isinstance(raw_name, str) and raw_name.strip()
            else f"resource_pools[{idx}]"
        )
        problems: list[str] = []

        has_size_key = ("max_connections" in pool) or ("pool_size" in pool)
        if not has_size_key:
            problems.append("missing `max_connections` or `pool_size` (>= 1)")
        else:
            for size_key in ("max_connections", "pool_size"):
                if size_key in pool:
                    val = pool[size_key]
                    if not _is_strict_int(val) or val < 1:
                        problems.append(
                            f"`{size_key}` must be a strict integer >= 1 (got {val!r})"
                        )

        has_timeout_key = (
            ("acquire_timeout_ms" in pool) or ("timeout_seconds" in pool)
        )
        if not has_timeout_key:
            problems.append(
                "missing `acquire_timeout_ms` or `timeout_seconds` (> 0)"
            )
        else:
            for t_key in ("acquire_timeout_ms", "timeout_seconds"):
                if t_key in pool:
                    val = pool[t_key]
                    if not _is_strict_number(val) or float(val) <= 0.0:
                        problems.append(
                            f"`{t_key}` must be a positive finite number > 0 (got {val!r})"
                        )

        if "max_overflow" in pool:
            ov = pool["max_overflow"]
            if not _is_strict_int(ov) or ov < 0:
                problems.append(
                    f"`max_overflow` must be a strict integer >= 0 (got {ov!r})"
                )

        if problems:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="RES06",
                    wall="W2-Parity",
                    path=manifest.display_path,
                    message=(
                        f"Resource pool '{label}' has unbounded or invalid "
                        f"limits: {'; '.join(problems)}."
                    ),
                    instruction=(
                        f"Configure resource pool '{label}' with a strict "
                        "integer `max_connections`/`pool_size` >= 1 and a "
                        "positive finite `acquire_timeout_ms` or `timeout_seconds`."
                    ),
                )
            )

    for idx, breaker in enumerate(manifest.circuit_breakers):
        raw_name = breaker.get("name")
        label = (
            raw_name.strip()
            if isinstance(raw_name, str) and raw_name.strip()
            else f"circuit_breakers[{idx}]"
        )
        problems = []

        if "failure_threshold" not in breaker:
            problems.append("missing `failure_threshold` (>= 1)")
        else:
            ft = breaker["failure_threshold"]
            if not _is_strict_int(ft) or ft < 1:
                problems.append(
                    f"`failure_threshold` must be a strict integer >= 1 (got {ft!r})"
                )

        if "reset_timeout_seconds" not in breaker:
            problems.append("missing `reset_timeout_seconds` (> 0)")
        else:
            rt = breaker["reset_timeout_seconds"]
            if not _is_strict_number(rt) or float(rt) <= 0.0:
                problems.append(
                    f"`reset_timeout_seconds` must be a positive finite number > 0 (got {rt!r})"
                )

        if "half_open_max_probes" not in breaker:
            problems.append("missing `half_open_max_probes` (>= 1)")
        else:
            hp = breaker["half_open_max_probes"]
            if not _is_strict_int(hp) or hp < 1:
                problems.append(
                    f"`half_open_max_probes` must be a strict integer >= 1 (got {hp!r})"
                )

        if problems:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="RES06",
                    wall="W2-Parity",
                    path=manifest.display_path,
                    message=(
                        f"Circuit breaker '{label}' is misconfigured: "
                        f"{'; '.join(problems)}."
                    ),
                    instruction=(
                        f"Set strict integer `failure_threshold` >= 1, positive "
                        "finite `reset_timeout_seconds` > 0, and strict integer "
                        f"`half_open_max_probes` >= 1 on circuit breaker '{label}'."
                    ),
                )
            )

    return findings


# ---------------------------------------------------------------------------
# SQL Comment/String Masking & Foreign Table Detection (RES05)
# ---------------------------------------------------------------------------


def _mask_sql_comments_and_strings(sql_text: str) -> str:
    """Replaces SQL comments and single-quoted literals with spaces, preserving \\n."""
    out: list[str] = []
    idx = 0
    length = len(sql_text)
    while idx < length:
        ch = sql_text[idx]
        nxt = sql_text[idx + 1] if idx + 1 < length else ""

        # Line comment: -- ... \n
        if ch == "-" and nxt == "-":
            out.append("  ")
            idx += 2
            while idx < length and sql_text[idx] != "\n":
                out.append(" ")
                idx += 1
            continue

        # Block comment: /* ... */
        if ch == "/" and nxt == "*":
            out.append("  ")
            idx += 2
            while idx < length:
                if (
                    sql_text[idx] == "*"
                    and idx + 1 < length
                    and sql_text[idx + 1] == "/"
                ):
                    out.append("  ")
                    idx += 2
                    break
                out.append("\n" if sql_text[idx] == "\n" else " ")
                idx += 1
            continue

        # Single-quoted string literal: '...' with '' escape
        if ch == "'":
            out.append(" ")
            idx += 1
            while idx < length:
                c = sql_text[idx]
                if c == "'":
                    if idx + 1 < length and sql_text[idx + 1] == "'":
                        out.append("  ")
                        idx += 2
                        continue
                    out.append(" ")
                    idx += 1
                    break
                out.append("\n" if c == "\n" else " ")
                idx += 1
            continue

        out.append(ch)
        idx += 1
    return "".join(out)


def _build_foreign_table_regexes(
    foreign_tables: dict[str, str],
) -> tuple[tuple[str, str, re.Pattern[str]], ...]:
    """Compiles strict boundary SQL reference patterns (including comma-joins)."""
    schema_ident = (
        r'(?:"[A-Za-z_][A-Za-z0-9_$]*"|`[A-Za-z_][A-Za-z0-9_$]*`|'
        r"\[[A-Za-z_][A-Za-z0-9_$]*\]|[A-Za-z_][A-Za-z0-9_$]*)"
    )
    clause_prefix = (
        r"\b(?:FROM|JOIN|INTO|UPDATE|DELETE\s+FROM|"
        r"TRUNCATE(?:\s+TABLE)?|TABLE)\s+(?:ONLY\s+)?"
    )
    sql_clause_stop = (
        r"(?:WHERE|JOIN|LEFT|RIGHT|INNER|OUTER|FULL|CROSS|NATURAL|"
        r"ON|USING|GROUP|ORDER|HAVING|LIMIT|OFFSET|UNION|INTERSECT|"
        r"EXCEPT|SET|VALUES|RETURNING|FOR|WINDOW|FETCH)\b"
    )
    table_item = (
        rf"(?:{schema_ident}\s*\.\s*)?{schema_ident}"
        rf"(?:\s+(?:AS\s+)?(?!{sql_clause_stop})[A-Za-z_][A-Za-z0-9_$]*)?"
    )
    comma_join_prefix = (
        rf"\bFROM\s+(?:ONLY\s+)?(?:{table_item}\s*,\s*)+"
    )

    compiled: list[tuple[str, str, re.Pattern[str]]] = []
    for raw_table, owner in sorted(foreign_tables.items()):
        clean = raw_table.strip().strip('"`[]').lower()
        if not clean:
            continue
        if "." in clean:
            schema_part, tbl_part = clean.split(".", 1)
            schema_esc = re.escape(schema_part)
            tbl_esc = re.escape(tbl_part)
            schema_pat = (
                rf'(?:"{schema_esc}"|`{schema_esc}`|\[{schema_esc}\]|'
                rf"(?<![A-Za-z0-9_$]){schema_esc}(?![A-Za-z0-9_$]))"
            )
            tbl_pat = (
                rf'(?:"{tbl_esc}"|`{tbl_esc}`|\[{tbl_esc}\]|'
                rf"(?<![A-Za-z0-9_$]){tbl_esc}(?![A-Za-z0-9_$]))"
            )
            target_pat = rf"{schema_pat}\s*\.\s*{tbl_pat}"
        else:
            tbl_esc = re.escape(clean)
            tbl_pat = (
                rf'(?:"{tbl_esc}"|`{tbl_esc}`|\[{tbl_esc}\]|'
                rf"(?<![A-Za-z0-9_$]){tbl_esc}(?![A-Za-z0-9_$]))"
            )
            target_pat = rf"(?:{schema_ident}\s*\.\s*)?{tbl_pat}"
        full_pat = (
            rf"(?:{clause_prefix}|{comma_join_prefix})(?P<tbl>{target_pat})"
        )
        compiled.append((clean, owner, re.compile(full_pat, re.IGNORECASE)))
    return tuple(compiled)


def _match_foreign_table_name(
    candidate: str,
    foreign_tables: dict[str, str],
) -> tuple[str, str] | None:
    """Matches an ORM table string against declared foreign_tables."""
    norm = candidate.strip().strip('"`[]').lower()
    if not norm:
        return None
    if norm in foreign_tables:
        return norm, foreign_tables[norm]
    if "." in norm:
        bare = norm.split(".", 1)[1].strip('"`[]')
        if bare in foreign_tables:
            return bare, foreign_tables[bare]
    return None


def _audit_sql_file_res05(
    sql_path: pathlib.Path,
    rel_path: str,
    table_regexes: Sequence[tuple[str, str, re.Pattern[str]]],
) -> list[Finding]:
    """Scans a .sql file for foreign table references (RES05)."""
    try:
        raw = sql_path.read_text(encoding="utf-8")
        if raw.startswith("\ufeff"):
            raw = raw[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read SQL file {rel_path} as valid UTF-8: {err}",
            f"Ensure {rel_path} is readable UTF-8 SQL text.",
        ) from err

    masked = _mask_sql_comments_and_strings(raw)
    findings: list[Finding] = []
    seen_hits: set[tuple[int, str]] = set()
    for table_name, owner, regex in table_regexes:
        for match in regex.finditer(masked):
            tbl_pos = match.start("tbl") if "tbl" in match.groupdict() else match.start()
            lineno = masked.count("\n", 0, tbl_pos) + 1
            hit_key = (lineno, table_name)
            if hit_key in seen_hits:
                continue
            seen_hits.add(hit_key)
            findings.append(
                Finding(
                    severity="ERROR",
                    code="RES05",
                    wall="W2-Parity",
                    path=f"{rel_path}:{lineno}",
                    message=(
                        f"Integration Database violation: SQL query references "
                        f"foreign table `{table_name}` owned by '{owner}'."
                    ),
                    instruction=(
                        f"Remove direct SQL access to `{table_name}` and query "
                        f"'{owner}' through its published API or read replica."
                    ),
                    span_start=lineno,
                    span_end=lineno,
                )
            )
    findings.sort(key=lambda f: (f.span_start or 0, f.message))
    return findings


# ---------------------------------------------------------------------------
# Python AST Inspection Helpers
# ---------------------------------------------------------------------------


def _parse_python_file(
    fp: pathlib.Path,
    rel_path: str,
) -> tuple[ast.Module, list[str]]:
    """Reads and parses a Python file as UTF-8, failing closed with exit 2."""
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


def _dotted_name(node: ast.AST) -> str | None:
    """Extracts a dotted identifier string from Name/Attribute nodes."""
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


@dataclasses.dataclass
class _ImportContext:
    """Resolved module and symbol import aliases for one Python module."""

    module_aliases: dict[str, str]
    symbol_aliases: dict[str, str]

    def resolve_call(self, func: ast.AST) -> str | None:
        """Resolves a Call.func AST node to its canonical dotted symbol name."""
        dotted = _dotted_name(func)
        if not dotted:
            return None
        parts = dotted.split(".")
        head = parts[0]
        if head in self.symbol_aliases:
            base = self.symbol_aliases[head]
            return ".".join([base, *parts[1:]])
        if head in self.module_aliases:
            base = self.module_aliases[head]
            return ".".join([base, *parts[1:]])
        return dotted


def _collect_imports(tree: ast.Module) -> _ImportContext:
    """Collects top-level and nested imports/aliases in a Python module."""
    mod_aliases: dict[str, str] = {}
    sym_aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    mod_aliases[alias.asname] = alias.name
                else:
                    top = alias.name.split(".", 1)[0]
                    mod_aliases[top] = top
        elif isinstance(node, ast.ImportFrom):
            if not node.module:
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                sym_aliases[local] = f"{node.module}.{alias.name}"
    return _ImportContext(mod_aliases, sym_aliases)


def _extract_literal_value(
    node: ast.AST,
    constants: dict[str, Any],
) -> tuple[bool, Any]:
    """Iteratively evaluates constant/unary/float('inf')/math.inf AST nodes."""
    cur: ast.AST = node
    neg_parity = False
    had_unary = False
    while isinstance(cur, ast.UnaryOp) and isinstance(
        cur.op, (ast.USub, ast.UAdd)
    ):
        had_unary = True
        if isinstance(cur.op, ast.USub):
            neg_parity = not neg_parity
        cur = cur.operand

    ok = False
    val: Any = None
    if isinstance(cur, ast.Constant):
        ok, val = True, cur.value
    elif isinstance(cur, ast.Name):
        if cur.id in constants:
            ok, val = True, constants[cur.id]
    elif isinstance(cur, ast.Attribute):
        dotted = _dotted_name(cur)
        if dotted in ("math.inf", "float.inf"):
            ok, val = True, math.inf
        elif dotted == "math.nan":
            ok, val = True, math.nan
    elif isinstance(cur, ast.Call):
        fn = _dotted_name(cur.func)
        if fn == "float" and len(cur.args) == 1 and not cur.keywords:
            arg0 = cur.args[0]
            arg_val: Any = None
            if isinstance(arg0, ast.Constant):
                arg_val = arg0.value
            elif isinstance(arg0, ast.Name) and arg0.id in constants:
                arg_val = constants[arg0.id]
            if isinstance(arg_val, str):
                try:
                    ok, val = True, float(arg_val)
                except ValueError:
                    return False, None

    if not ok:
        return False, None
    if had_unary:
        if _is_strict_number(val) or isinstance(val, float):
            return True, (-val if neg_parity else +val)
        return False, None
    return True, val


def _collect_simple_constants(stmts: Sequence[ast.stmt]) -> dict[str, Any]:
    """Collects 1-hop simple constant assignments in a statement block."""
    consts: dict[str, Any] = {}
    for stmt in stmts:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target = stmt.targets[0]
            if isinstance(target, ast.Name):
                ok, val = _extract_literal_value(stmt.value, consts)
                if ok:
                    consts[target.id] = val
                else:
                    consts.pop(target.id, None)
        elif (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and stmt.value is not None
        ):
            ok, val = _extract_literal_value(stmt.value, consts)
            if ok:
                consts[stmt.target.id] = val
            else:
                consts.pop(stmt.target.id, None)
    return consts


def _get_kwarg(call: ast.Call, name: str) -> ast.AST | None:
    """Returns the value AST node for keyword argument `name`, if present."""
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def _is_valid_positive_scalar(
    node: ast.AST,
    constants: dict[str, Any],
) -> bool:
    """Returns False if node statically resolves to None/bool/<=0/non-finite."""
    ok, val = _extract_literal_value(node, constants)
    if not ok:
        # Dynamic expression (variable/attribute/call) not known to be invalid.
        return True
    if val is None or isinstance(val, bool):
        return False
    if isinstance(val, (int, float)):
        return math.isfinite(float(val)) and float(val) > 0.0
    return False


def _is_valid_timeout_expr(
    node: ast.AST,
    imports: _ImportContext,
    constants: dict[str, Any],
) -> bool:
    """Validates a timeout= expression per RES01 (scalar, 2-tuple, httpx.Timeout)."""
    if isinstance(node, (ast.Tuple, ast.List)):
        if len(node.elts) != 2:
            return False
        return all(
            _is_valid_positive_scalar(el, constants) for el in node.elts
        )

    if isinstance(node, ast.Call):
        resolved = imports.resolve_call(node.func)
        if resolved in ("httpx.Timeout", "Timeout"):
            if not node.args and not node.keywords:
                return False
            kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg}
            # Reject any explicitly invalid timeout sub-argument.
            explicit_parts = ("connect", "read", "write", "pool")
            has_default = False
            default_is_none = False
            if node.args:
                has_default = True
                ok, val = _extract_literal_value(node.args[0], constants)
                if ok and val is None:
                    default_is_none = True
                elif not _is_valid_positive_scalar(node.args[0], constants):
                    return False
                for extra in node.args[1:]:
                    if not _is_valid_positive_scalar(extra, constants):
                        return False
            if "timeout" in kw_map:
                has_default = True
                ok, val = _extract_literal_value(kw_map["timeout"], constants)
                if ok and val is None:
                    default_is_none = True
                elif not _is_valid_positive_scalar(kw_map["timeout"], constants):
                    return False

            for part in explicit_parts:
                if part in kw_map:
                    if not _is_valid_positive_scalar(kw_map[part], constants):
                        return False

            if default_is_none or not has_default:
                # All 4 phases must be explicitly configured with valid values.
                return all(part in kw_map for part in explicit_parts)
            return True

        # Reject float("inf") / float("nan") / bool(...)
        ok, val = _extract_literal_value(node, constants)
        if ok:
            return (
                val is not None
                and not isinstance(val, bool)
                and isinstance(val, (int, float))
                and math.isfinite(float(val))
                and float(val) > 0.0
            )
        return True

    return _is_valid_positive_scalar(node, constants)


def _walk_scope_nodes(node: ast.AST) -> list[ast.AST]:
    """Walks AST children in source order within the same scope (no nested defs)."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = list(reversed(list(ast.iter_child_nodes(node))))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        nodes.append(cur)
        stack.extend(reversed(list(ast.iter_child_nodes(cur))))
    return nodes


def _iter_stmt_nodes(stmts: Sequence[ast.stmt]) -> list[ast.AST]:
    """Collects all AST nodes inside stmts without descending into nested defs."""
    out: list[ast.AST] = []
    for stmt in stmts:
        if isinstance(
            stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        out.append(stmt)
        out.extend(_walk_scope_nodes(stmt))
    return out


def _is_remote_call(
    call: ast.Call,
    imports: _ImportContext,
    tracked_clients: dict[str, tuple[str, bool]],
) -> bool:
    """Returns True if call performs an outbound remote/process/external request."""
    resolved = imports.resolve_call(call.func)
    if resolved:
        parts = resolved.split(".")
        head = parts[0]
        tail = parts[-1]
        if head == "requests" and tail in REQUESTS_HTTP_METHODS:
            return True
        if head == "httpx" and (
            tail in HTTPX_HTTP_METHODS or tail in HTTPX_CLIENT_CLASSES
        ):
            return True
        if resolved in ("urllib.request.urlopen", "urlopen"):
            return True
        if head == "subprocess" and tail in SUBPROCESS_CALL_METHODS:
            return True
        if head == "socket" and tail in ("create_connection", "connect"):
            return True
        if resolved in (
            "http.client.HTTPConnection",
            "http.client.HTTPSConnection",
        ):
            return True
        if head == "aiohttp":
            return True
        if tail.startswith(REMOTE_FUNC_PREFIXES):
            return True

    if isinstance(call.func, ast.Attribute):
        recv = _dotted_name(call.func.value)
        if recv:
            if recv in tracked_clients:
                return True
            recv_tokens = _split_tokens(recv)
            if recv_tokens & REMOTE_RECEIVER_TOKENS:
                return True
        if call.func.attr.startswith(REMOTE_FUNC_PREFIXES):
            return True

    return False


# ---------------------------------------------------------------------------
# RES01: Missing Explicit Finite Timeout
# ---------------------------------------------------------------------------


def _track_client_binding(
    target_node: ast.AST,
    value_node: ast.AST,
    imports: _ImportContext,
    constants: dict[str, Any],
    clients: dict[str, tuple[str, bool]],
) -> None:
    """Records httpx.Client/AsyncClient or requests.Session variable bindings."""
    if not isinstance(value_node, ast.Call):
        return
    name = _dotted_name(target_node)
    if not name:
        return
    resolved = imports.resolve_call(value_node.func)
    if resolved in ("httpx.Client", "httpx.AsyncClient"):
        t_node = _get_kwarg(value_node, "timeout")
        has_valid = t_node is not None and _is_valid_timeout_expr(
            t_node, imports, constants
        )
        clients[name] = ("httpx_client", has_valid)
    elif resolved == "requests.Session":
        clients[name] = ("requests_session", False)


def _collect_tracked_clients(
    stmts: Sequence[ast.stmt],
    imports: _ImportContext,
    constants: dict[str, Any],
    base_clients: dict[str, tuple[str, bool]] | None = None,
) -> dict[str, tuple[str, bool]]:
    """Collects client bindings in a statement block and with-contexts."""
    clients: dict[str, tuple[str, bool]] = dict(base_clients or {})
    for node in _iter_stmt_nodes(stmts):
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                _track_client_binding(
                    tgt, node.value, imports, constants, clients
                )
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            _track_client_binding(
                node.target, node.value, imports, constants, clients
            )
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    _track_client_binding(
                        item.optional_vars,
                        item.context_expr,
                        imports,
                        constants,
                        clients,
                    )
    return clients


def _check_call_timeout_res01(
    call: ast.Call,
    rel_path: str,
    imports: _ImportContext,
    constants: dict[str, Any],
    clients: dict[str, tuple[str, bool]],
) -> Finding | None:
    """Evaluates a single Call node for RES01 timeout compliance."""
    resolved = imports.resolve_call(call.func)
    call_label: str | None = None
    timeout_node: ast.AST | None = _get_kwarg(call, "timeout")
    has_positional_timeout = False

    if resolved:
        parts = resolved.split(".")
        head = parts[0]
        tail = parts[-1]
        if head == "requests" and tail in REQUESTS_HTTP_METHODS:
            call_label = f"requests.{tail}"
        elif head == "httpx" and tail in (
            HTTPX_HTTP_METHODS | HTTPX_CLIENT_CLASSES
        ):
            call_label = f"httpx.{tail}"
        elif resolved == "urllib.request.urlopen":
            call_label = "urllib.request.urlopen"
            if timeout_node is None and len(call.args) >= 3:
                timeout_node = call.args[2]
                has_positional_timeout = True
        elif head == "subprocess" and tail in SUBPROCESS_CALL_METHODS:
            call_label = f"subprocess.{tail}"
        elif resolved == "socket.create_connection":
            call_label = "socket.create_connection"
            if timeout_node is None and len(call.args) >= 2:
                timeout_node = call.args[1]
                has_positional_timeout = True
        elif resolved in (
            "http.client.HTTPConnection",
            "http.client.HTTPSConnection",
        ):
            call_label = resolved
            if timeout_node is None and len(call.args) >= 3:
                timeout_node = call.args[2]
                has_positional_timeout = True

    if call_label is None and isinstance(call.func, ast.Attribute):
        recv = _dotted_name(call.func.value)
        method = call.func.attr
        if recv and recv in clients:
            kind, client_has_timeout = clients[recv]
            if kind == "httpx_client" and method in HTTPX_HTTP_METHODS:
                if timeout_node is None and client_has_timeout:
                    return None
                call_label = f"{recv}.{method}"
            elif kind == "requests_session" and method in REQUESTS_HTTP_METHODS:
                call_label = f"{recv}.{method}"

    if call_label is None:
        return None

    lineno = call.lineno
    end_lineno = call.end_lineno or lineno

    if timeout_node is None and not has_positional_timeout:
        return Finding(
            severity="ERROR",
            code="RES01",
            wall="W3-MonolithLifecycle",
            path=f"{rel_path}:{lineno}",
            message=(
                f"Outbound call `{call_label}(...)` is missing an explicit "
                "finite `timeout=` argument."
            ),
            instruction=(
                f"Pass a positive finite `timeout=` (e.g., `timeout=5.0` or "
                "`timeout=(3.0, 10.0)`) to prevent unbounded hangs and "
                "cascading resource exhaustion."
            ),
            span_start=lineno,
            span_end=end_lineno,
        )

    if timeout_node is not None and not _is_valid_timeout_expr(
        timeout_node, imports, constants
    ):
        return Finding(
            severity="ERROR",
            code="RES01",
            wall="W3-MonolithLifecycle",
            path=f"{rel_path}:{lineno}",
            message=(
                f"Outbound call `{call_label}(...)` specifies a non-finite, "
                "null, boolean, or non-positive `timeout`."
            ),
            instruction=(
                f"Replace the invalid timeout on `{call_label}` with a "
                "positive finite number, 2-tuple `(connect, read)`, or "
                "positive `httpx.Timeout(...)`."
            ),
            span_start=lineno,
            span_end=end_lineno,
        )

    return None


# ---------------------------------------------------------------------------
# RES02: Silent Failure Swallowing on Remote Calls
# ---------------------------------------------------------------------------


def _handler_catches_broad_or_transport(handler: ast.ExceptHandler) -> bool:
    """Returns True for bare except or broad/transport exception handlers."""
    if handler.type is None:
        return True
    targets: list[ast.AST] = (
        list(handler.type.elts)
        if isinstance(handler.type, ast.Tuple)
        else [handler.type]
    )
    for item in targets:
        dotted = _dotted_name(item)
        if not dotted:
            continue
        tail = dotted.split(".")[-1]
        if tail in BROAD_OR_TRANSPORT_EXCEPTIONS or dotted == "socket.timeout":
            return True
    return False


def _handler_has_observability_or_propagation(
    handler: ast.ExceptHandler,
) -> bool:
    """Returns True if handler logs, re-raises, or records breaker/probe state."""
    for node in _iter_stmt_nodes(handler.body):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Call):
            dotted = _dotted_name(node.func)
            if not dotted:
                continue
            parts = dotted.split(".")
            tail = parts[-1]
            tail_lower = tail.lower()
            if tail_lower in LOG_METHOD_NAMES:
                recv = parts[-2] if len(parts) >= 2 else ""
                if LOG_RECEIVER_RE.match(recv) or "log" in recv.lower():
                    return True
            if tail_lower in BREAKER_OR_PROBE_CALLS:
                return True
            all_tokens = _split_tokens(dotted)
            if all_tokens & BREAKER_OR_PROBE_TOKENS:
                return True
            if tail_lower.startswith(("log_", "warn_", "record_", "report_")):
                return True
    return False


def _is_empty_or_falsy_return_expr(node: ast.AST | None) -> bool:
    """Returns True for None, False, '', [], {}, (), set(), list(), dict()."""
    if node is None:
        return True
    if isinstance(node, ast.Constant):
        return node.value in (None, False, "")
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)) and not node.elts:
        return True
    if isinstance(node, ast.Dict) and not node.keys:
        return True
    if isinstance(node, ast.Call) and not node.args and not node.keywords:
        fn = _dotted_name(node.func)
        if fn in ("dict", "list", "set", "tuple", "str"):
            return True
    return False


def _is_silent_swallow_body(
    stmts: Sequence[ast.stmt],
    exc_name: str | None = None,
) -> bool:
    """Returns True if body silently swallows via pass/break/continue/empty assign/return."""
    if not stmts:
        return True
    silent_vars: set[str] = set()
    for stmt in stmts:
        if isinstance(stmt, (ast.Pass, ast.Continue, ast.Break)):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            if stmt.value.value is Ellipsis or isinstance(stmt.value.value, str):
                continue
            return False
        if isinstance(stmt, ast.Assign):
            is_discard_exc = (
                len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and stmt.targets[0].id == "_"
                and (
                    isinstance(stmt.value, ast.Constant)
                    or (
                        isinstance(stmt.value, ast.Name)
                        and (exc_name is None or stmt.value.id == exc_name)
                    )
                )
            )
            if is_discard_exc:
                continue
            if _is_empty_or_falsy_return_expr(stmt.value) or (
                isinstance(stmt.value, ast.Name)
                and stmt.value.id in silent_vars
            ):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        silent_vars.add(tgt.id)
                continue
            return False
        if isinstance(stmt, ast.AnnAssign):
            if stmt.value is None:
                continue
            is_discard_exc = (
                isinstance(stmt.target, ast.Name)
                and stmt.target.id == "_"
                and (
                    isinstance(stmt.value, ast.Constant)
                    or (
                        isinstance(stmt.value, ast.Name)
                        and (exc_name is None or stmt.value.id == exc_name)
                    )
                )
            )
            if is_discard_exc:
                continue
            if _is_empty_or_falsy_return_expr(stmt.value) or (
                isinstance(stmt.value, ast.Name)
                and stmt.value.id in silent_vars
            ):
                if isinstance(stmt.target, ast.Name):
                    silent_vars.add(stmt.target.id)
                continue
            return False
        if isinstance(stmt, ast.Return):
            if _is_empty_or_falsy_return_expr(stmt.value) or (
                isinstance(stmt.value, ast.Name)
                and stmt.value.id in silent_vars
            ):
                continue
            return False
        return False
    return True


def _check_try_res02(
    try_node: Any,
    rel_path: str,
    imports: _ImportContext,
    clients: dict[str, tuple[str, bool]],
) -> list[Finding]:
    """Checks a try/except (and Python 3.11+ try/except*) block for silent swallowing."""
    has_remote = any(
        isinstance(n, ast.Call) and _is_remote_call(n, imports, clients)
        for n in _iter_stmt_nodes(try_node.body)
    )
    if not has_remote:
        return []

    is_star = hasattr(ast, "TryStar") and isinstance(try_node, ast.TryStar)
    kw_prefix = "except*" if is_star else "except"

    findings: list[Finding] = []
    for handler in try_node.handlers:
        if not _handler_catches_broad_or_transport(handler):
            continue
        if _handler_has_observability_or_propagation(handler):
            continue
        if not _is_silent_swallow_body(handler.body, handler.name):
            continue
        lineno = handler.lineno
        end_lineno = handler.end_lineno or lineno
        if handler.type is None:
            exc_desc = "bare `except:`"
        else:
            try:
                exc_desc = f"`{kw_prefix} {ast.unparse(handler.type)}:`"
            except RecursionError:
                exc_desc = f"`{kw_prefix} <nested_exception>:`"
        findings.append(
            Finding(
                severity="ERROR",
                code="RES02",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:{lineno}",
                message=(
                    f"Silent failure swallowing: {exc_desc} suppresses remote "
                    "call errors without logging, re-raising, or tripping a "
                    "circuit breaker."
                ),
                instruction=(
                    "Log the failure with structured context, record it on the "
                    "circuit breaker or domain probe, and propagate or return "
                    "an explicit degraded result."
                ),
                span_start=lineno,
                span_end=end_lineno,
            )
        )
    return findings


# ---------------------------------------------------------------------------
# RES03: Retry Storm Hazard (Unbounded Loop or Missing Backoff & Breaker)
# ---------------------------------------------------------------------------


def _loop_has_max_attempts_guard(while_node: ast.While) -> bool:
    """Returns True if while loop bounds retries via a finite attempt counter."""
    # Check condition comparison on a mutated variable (e.g. attempts < 3).
    mutated_vars: set[str] = set()
    body_nodes = _iter_stmt_nodes(while_node.body)
    for node in body_nodes:
        if isinstance(node, ast.AugAssign) and isinstance(
            node.target, ast.Name
        ):
            mutated_vars.add(node.target.id)
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and isinstance(
                    node.value, ast.BinOp
                ):
                    mutated_vars.add(tgt.id)

    test_names = {
        n.id for n in ast.walk(while_node.test) if isinstance(n, ast.Name)
    }
    if isinstance(while_node.test, (ast.Compare, ast.BoolOp)):
        if any(
            isinstance(n, ast.Compare)
            for n in [while_node.test, *ast.walk(while_node.test)]
        ) and (test_names & mutated_vars):
            return True

    # Check body guard: if attempts >= max_retries: break / raise / return
    for node in body_nodes:
        if not isinstance(node, ast.If):
            continue
        cond_names = {
            n.id for n in ast.walk(node.test) if isinstance(n, ast.Name)
        }
        has_cmp = isinstance(node.test, ast.Compare) or any(
            isinstance(n, ast.Compare) for n in ast.walk(node.test)
        )
        exits = any(
            isinstance(s, (ast.Break, ast.Raise, ast.Return))
            for s in _iter_stmt_nodes(node.body)
        )
        if has_cmp and exits and (cond_names & mutated_vars):
            return True

    return False


def _stmts_always_exit_loop(stmts: Sequence[ast.stmt]) -> bool:
    """Iteratively checks if stmts unconditionally exit the enclosing loop/function."""
    # Post-order iterative evaluation over blocks & control-flow statements.
    # Each stack item is (kind, obj, expanded):
    #   kind == "block": obj is tuple[ast.stmt, ...] (identified by id())
    #   kind == "stmt":  obj is a single ast.stmt (identified by id())
    root_block = tuple(stmts)
    results: dict[int, bool] = {}
    stack: list[tuple[str, Any, bool]] = [("block", root_block, False)]

    while stack:
        kind, obj, expanded = stack.pop()
        obj_id = id(obj)
        if obj_id in results:
            continue

        if kind == "block":
            if not expanded:
                # Find the relevant prefix up to the first direct Continue/exit.
                child_stmts: list[ast.stmt] = []
                decided: bool | None = None
                for st in obj:
                    if isinstance(st, ast.Continue):
                        decided = False
                        break
                    if isinstance(st, (ast.Raise, ast.Return, ast.Break)):
                        decided = True
                        break
                    if isinstance(
                        st,
                        (
                            ast.If,
                            ast.With,
                            ast.AsyncWith,
                            *_TRY_NODE_TYPES,
                        ),
                    ):
                        child_stmts.append(st)
                if not child_stmts:
                    results[obj_id] = bool(decided)
                    continue
                # Store (obj, child_stmts, decided) for evaluation after children.
                stack.append(("block_eval", (obj_id, child_stmts, decided), True))
                for st in reversed(child_stmts):
                    stack.append(("stmt", st, False))
            continue

        if kind == "block_eval":
            target_id, child_stmts, decided = obj
            if any(results.get(id(st), False) for st in child_stmts):
                results[target_id] = True
            else:
                results[target_id] = bool(decided)
            continue

        # kind == "stmt"
        if isinstance(obj, ast.If):
            # Flatten elif chains iteratively so 1000-branch elif uses O(1) stack.
            branches: list[tuple[ast.stmt, ...]] = []
            cur_if: ast.If = obj
            while True:
                branches.append(tuple(cur_if.body))
                if len(cur_if.orelse) == 1 and isinstance(
                    cur_if.orelse[0], ast.If
                ):
                    cur_if = cur_if.orelse[0]
                else:
                    final_else = tuple(cur_if.orelse)
                    break
            if not final_else:
                results[obj_id] = False
                continue
            branches.append(final_else)
            stack.append(("if_eval", (obj_id, branches), True))
            for br in reversed(branches):
                stack.append(("block", br, False))
        elif kind == "if_eval":
            target_id, branches = obj
            results[target_id] = all(
                results.get(id(br), False) for br in branches
            )
        elif isinstance(obj, (ast.With, ast.AsyncWith)):
            body_blk = tuple(obj.body)
            stack.append(("with_eval", (obj_id, body_blk), True))
            stack.append(("block", body_blk, False))
        elif kind == "with_eval":
            target_id, body_blk = obj
            results[target_id] = results.get(id(body_blk), False)
        elif isinstance(obj, _TRY_NODE_TYPES):
            final_blk = tuple(obj.finalbody)
            body_blk = tuple(obj.body)
            orelse_blk = tuple(obj.orelse)
            handler_blks = [tuple(h.body) for h in obj.handlers]
            stack.append(
                (
                    "try_eval",
                    (obj_id, final_blk, body_blk, orelse_blk, handler_blks),
                    True,
                )
            )
            for blk in [final_blk, body_blk, orelse_blk, *handler_blks]:
                if blk:
                    stack.append(("block", blk, False))
        elif kind == "try_eval":
            target_id, final_blk, body_blk, orelse_blk, handler_blks = obj
            if final_blk and results.get(id(final_blk), False):
                results[target_id] = True
            else:
                body_exits = (
                    bool(body_blk) and results.get(id(body_blk), False)
                ) or (bool(orelse_blk) and results.get(id(orelse_blk), False))
                handlers_exit = all(
                    bool(hb) and results.get(id(hb), False)
                    for hb in handler_blks
                )
                results[target_id] = bool(body_exits and handlers_exit)
        else:
            results[obj_id] = False

    return results.get(id(root_block), False)


def _try_can_continue_loop(try_node: Any) -> bool:
    """Returns True if at least one except handler can continue/re-enter a loop."""
    if not try_node.handlers:
        return False
    return any(
        not _stmts_always_exit_loop(handler.body)
        for handler in try_node.handlers
    )


def _is_pagination_while(while_node: ast.While) -> bool:
    """Returns True for non-retry cursor/page pagination while loops."""
    has_retrying_try = any(
        isinstance(n, _TRY_NODE_TYPES) and _try_can_continue_loop(n)
        for n in _iter_stmt_nodes(while_node.body)
    )
    if has_retrying_try:
        return False
    test_tokens: set[str] = set()
    for n in ast.walk(while_node.test):
        if isinstance(n, ast.Name):
            test_tokens.add(n.id.lower())
            test_tokens.update(_split_tokens(n.id))
        elif isinstance(n, ast.Attribute):
            test_tokens.add(n.attr.lower())
            test_tokens.update(_split_tokens(n.attr))
    return bool(test_tokens & PAGINATION_TOKENS)


def _loop_has_backoff_or_jitter(
    loop_nodes: Sequence[ast.AST],
    constants: dict[str, Any],
) -> bool:
    """Returns True if loop invokes a non-zero backoff/jitter/sleep delay."""
    for node in loop_nodes:
        if not isinstance(node, ast.Call):
            continue
        dotted = _dotted_name(node.func)
        if not dotted:
            continue
        tokens = _split_tokens(dotted)
        tail = dotted.split(".")[-1].lower()
        if tail == "sleep" or (tokens & BACKOFF_TOKENS):
            # Reject explicit sleep(0) / sleep(-1).
            if tail == "sleep" and node.args:
                ok, val = _extract_literal_value(node.args[0], constants)
                if ok and (
                    val is None
                    or isinstance(val, bool)
                    or (isinstance(val, (int, float)) and float(val) <= 0.0)
                ):
                    continue
            return True
    return False


def _nodes_have_breaker_guard(nodes: Sequence[ast.AST]) -> bool:
    """Returns True if loop/function checks or wraps calls with a circuit breaker."""
    for node in nodes:
        if isinstance(node, ast.Name):
            if node.id.lower() in BREAKER_GUARD_TOKENS or (
                _split_tokens(node.id) & BREAKER_GUARD_TOKENS
            ):
                return True
        elif isinstance(node, ast.Attribute):
            if node.attr.lower() in BREAKER_GUARD_TOKENS or (
                _split_tokens(node.attr) & BREAKER_GUARD_TOKENS
            ):
                return True
    return False


def _is_range_call(iter_node: ast.AST) -> bool:
    """Iteratively checks if iter_node is range(...) or enumerate(range(...))."""
    cur: ast.AST = iter_node
    while isinstance(cur, ast.Call):
        fn = _dotted_name(cur.func)
        if fn in ("range", "builtins.range"):
            return True
        if fn in ("enumerate", "builtins.enumerate") and cur.args:
            cur = cur.args[0]
            continue
        break
    return False


def _is_retry_for_loop(
    for_node: ast.For | ast.AsyncFor,
    source_lines: Sequence[str],
    enclosing_func_name: str | None,
) -> bool:
    """Distinguishes bounded retry loops from batch iteration over distinct items."""
    target_names: set[str] = set()
    for n in ast.walk(for_node.target):
        if isinstance(n, ast.Name):
            target_names.add(n.id.lower())
            target_names.update(_split_tokens(n.id))

    if target_names & RETRY_VAR_TOKENS:
        return True

    if _is_range_call(for_node.iter):
        return True

    # Check retry comment on the loop line or immediately preceding line.
    lineno = for_node.lineno
    for check_ln in (lineno - 1, lineno):
        if 1 <= check_ln <= len(source_lines):
            if RETRY_COMMENT_RE.search(source_lines[check_ln - 1]):
                return True

    if enclosing_func_name and (
        _split_tokens(enclosing_func_name) & {"retry", "retries"}
    ):
        iter_tokens: set[str] = set()
        for n in ast.walk(for_node.iter):
            if isinstance(n, ast.Name):
                iter_tokens.update(_split_tokens(n.id))
        if iter_tokens & RETRY_VAR_TOKENS:
            return True

    return False


def _loop_retries_on_failure(loop_body: Sequence[ast.stmt]) -> bool:
    """Iteratively checks if loop catches exceptions to retry or branches to retry."""
    stack: list[Sequence[ast.stmt]] = [loop_body]
    while stack:
        stmts = stack.pop()
        for stmt in stmts:
            if isinstance(
                stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            if isinstance(stmt, ast.Continue):
                return True
            if isinstance(stmt, _TRY_NODE_TYPES):
                if _try_can_continue_loop(stmt):
                    return True
                if stmt.finalbody:
                    stack.append(stmt.finalbody)
                if stmt.orelse:
                    stack.append(stmt.orelse)
                if stmt.body:
                    stack.append(stmt.body)
                # Skip handlers that unconditionally raise/return/break (fail-fast).
                continue
            if isinstance(stmt, ast.If):
                has_return_or_break = any(
                    isinstance(s, (ast.Return, ast.Break))
                    for s in _iter_stmt_nodes(stmt.body)
                )
                if has_return_or_break:
                    return True
                if stmt.orelse:
                    stack.append(stmt.orelse)
                if stmt.body:
                    stack.append(stmt.body)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                if stmt.body:
                    stack.append(stmt.body)
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                if stmt.orelse:
                    stack.append(stmt.orelse)
                if stmt.body:
                    stack.append(stmt.body)
    return False


def _check_loop_res03(
    loop_node: ast.While | ast.For | ast.AsyncFor,
    rel_path: str,
    imports: _ImportContext,
    constants: dict[str, Any],
    clients: dict[str, tuple[str, bool]],
    source_lines: Sequence[str],
    enclosing_func_name: str | None,
    enclosing_func_nodes: Sequence[ast.AST],
) -> Finding | None:
    """Evaluates a while/for loop for RES03 retry-storm hazards."""
    loop_nodes = _iter_stmt_nodes(loop_node.body)
    has_remote = any(
        isinstance(n, ast.Call) and _is_remote_call(n, imports, clients)
        for n in loop_nodes
    )
    if not has_remote:
        return None

    lineno = loop_node.lineno
    end_lineno = loop_node.end_lineno or lineno

    if isinstance(loop_node, ast.While):
        if _is_pagination_while(loop_node):
            return None
        is_unconditional = isinstance(
            loop_node.test, ast.Constant
        ) and bool(loop_node.test.value)
        has_bound = _loop_has_max_attempts_guard(loop_node)
        retries_err = _loop_retries_on_failure(loop_node.body)

        if not has_bound and (is_unconditional or retries_err):
            return Finding(
                severity="ERROR",
                code="RES03",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:{lineno}",
                message=(
                    "Retry storm hazard: unbounded `while` loop performs "
                    "remote calls without a finite max-attempts guard."
                ),
                instruction=(
                    "Bound retries with an explicit max-attempts counter, "
                    "exponential backoff with jitter, and a circuit-breaker guard."
                ),
                span_start=lineno,
                span_end=end_lineno,
            )

        if has_bound and retries_err:
            has_backoff = _loop_has_backoff_or_jitter(loop_nodes, constants)
            has_breaker = _nodes_have_breaker_guard(
                loop_nodes
            ) or _nodes_have_breaker_guard(enclosing_func_nodes)
            if not has_backoff and not has_breaker:
                return Finding(
                    severity="ERROR",
                    code="RES03",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:{lineno}",
                    message=(
                        "Retry storm hazard: retry `while` loop over remote "
                        "calls lacks both backoff/jitter delay and a "
                        "circuit-breaker guard."
                    ),
                    instruction=(
                        "Add exponential backoff with jitter (e.g., "
                        "`time.sleep(backoff)`) or guard calls behind a "
                        "circuit breaker to prevent amplifying supplier outages."
                    ),
                    span_start=lineno,
                    span_end=end_lineno,
                )
        return None

    # ast.For / ast.AsyncFor
    if not _is_retry_for_loop(loop_node, source_lines, enclosing_func_name):
        return None
    if not _loop_retries_on_failure(loop_node.body):
        return None

    has_backoff = _loop_has_backoff_or_jitter(loop_nodes, constants)
    has_breaker = _nodes_have_breaker_guard(
        loop_nodes
    ) or _nodes_have_breaker_guard(enclosing_func_nodes)
    if not has_backoff and not has_breaker:
        return Finding(
            severity="ERROR",
            code="RES03",
            wall="W3-MonolithLifecycle",
            path=f"{rel_path}:{lineno}",
            message=(
                "Retry storm hazard: bounded retry loop over remote calls "
                "lacks both backoff/jitter delay and a circuit-breaker guard."
            ),
            instruction=(
                "Introduce bounded exponential backoff with jitter between "
                "attempts or wrap the remote call in a circuit breaker."
            ),
            span_start=lineno,
            span_end=end_lineno,
        )
    return None


# ---------------------------------------------------------------------------
# RES04: External Transport / Wire Payload Leaking into Domain Modules
# ---------------------------------------------------------------------------


def _classification_parts(
    fp: pathlib.Path,
    target: pathlib.Path,
) -> tuple[str, tuple[str, ...], str | None]:
    """Returns (rel_posix, dir_parts_for_cls, exact_root_dir_name) for RES04."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_dir() and resolved.is_relative_to(target_res):
        rel = resolved.relative_to(target_res)
        return rel.as_posix(), rel.parts, target_res.name.lower()
    # Single-file mode: preserve up to 2 immediate parent directory segments
    # (e.g. `src/domain/pricing.py`) without pulling in temp-dir prefixes.
    parent_chain: list[str] = []
    cur = resolved.parent
    for _ in range(3):
        if cur == cur.parent or cur.name in ("tmp", "var", "private", "home", "Users"):
            break
        parent_chain.append(cur.name)
        cur = cur.parent
    parent_chain.reverse()
    parts = (*parent_chain, resolved.name)
    return _display_path_for(resolved, target_res), parts, None


def _is_domain_module(
    fp: pathlib.Path,
    target: pathlib.Path,
    manifest: ResilienceManifest | None,
) -> bool:
    """Classifies whether a Python module belongs to domain logic (RES04)."""
    rel_posix, cls_parts, exact_root_name = _classification_parts(fp, target)
    in_dir_mode = target.resolve().is_dir()

    # 1. Explicit gateway_paths exclusions take precedence.
    if manifest and manifest.gateway_paths:
        if _path_matches_configured(rel_posix, cls_parts, manifest.gateway_paths):
            return False

    # 2. Default gateway/adapter/transport/CLI exclusions.
    # Use exact token splitting so "main" never matches substring of "domain".
    stem_tokens = _split_tokens(fp.stem)
    if stem_tokens & GATEWAY_EXCLUDE_TOKENS:
        return False
    if in_dir_mode:
        dir_tokens: set[str] = set()
        for part in cls_parts[:-1]:
            dir_tokens.update(_split_tokens(part))
        if dir_tokens & GATEWAY_EXCLUDE_TOKENS:
            return False
        if exact_root_name and exact_root_name in GATEWAY_EXCLUDE_TOKENS:
            return False
    else:
        # In single-file mode, check immediate parent segments for gateway tokens
        # only on exact/clean package names (avoid temp dir prefix collisions).
        for part in cls_parts[:-1]:
            part_lower = part.lower()
            if part_lower in GATEWAY_EXCLUDE_TOKENS:
                return False
            if not part_lower.startswith(("tmp", "temp", "test_", "pytest")):
                if _split_tokens(part) & GATEWAY_EXCLUDE_TOKENS:
                    return False

    # 3. Configured domain_paths if present; otherwise default domain segments.
    if manifest and manifest.domain_paths:
        return _path_matches_configured(
            rel_posix, cls_parts, manifest.domain_paths
        )

    dir_parts_lower = {p.lower() for p in cls_parts[:-1]}
    if exact_root_name and exact_root_name in DEFAULT_DOMAIN_SEGMENTS:
        return True
    return bool(dir_parts_lower & DEFAULT_DOMAIN_SEGMENTS)


def _is_json_call(node: ast.AST) -> bool:
    """Returns True if node is `<expr>.json()`."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "json"
        and not node.args
        and not node.keywords
    )


def _is_response_like_expr(node: ast.AST, *, allow_short_r: bool = False) -> bool:
    """Returns True if node looks like an HTTP response object or call result."""
    if isinstance(node, ast.Call):
        return True
    dotted = _dotted_name(node)
    if not dotted:
        return False
    tail = dotted.split(".")[-1].lower()
    if tail in RESPONSE_VAR_NAMES or (allow_short_r and tail == "r"):
        return True
    tokens = _split_tokens(tail)
    return bool(tokens & {"resp", "response"})


def _iter_immediate_child_scopes(
    stmts: Sequence[ast.stmt],
) -> list[ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef]:
    """Iteratively finds direct child ClassDef/FunctionDef/AsyncFunctionDef nodes."""
    found: list[ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef] = []
    stack: list[ast.AST] = list(reversed(stmts))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            found.append(cur)
            continue
        children = [
            child
            for child in ast.iter_child_nodes(cur)
            if isinstance(
                child,
                (
                    ast.ClassDef,
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                    ast.stmt,
                    ast.ExceptHandler,
                    ast.match_case,
                ),
            )
        ]
        stack.extend(reversed(children))
    return found


def _function_param_names(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> set[str]:
    """Returns all parameter names bound by a function/method signature."""
    names: set[str] = set()
    args = func_node.args
    for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
        names.add(arg.arg)
    if args.vararg is not None:
        names.add(args.vararg.arg)
    if args.kwarg is not None:
        names.add(args.kwarg.arg)
    return names


def _audit_domain_leaks_res04(
    tree: ast.Module,
    rel_path: str,
    imports: _ImportContext,
) -> list[Finding]:
    """Detects direct transport imports and lexically-scoped raw wire parsing."""
    findings: list[Finding] = []
    seen_lines: set[tuple[int, str]] = set()

    def add_finding(
        lineno: int,
        end_lineno: int,
        tag: str,
        message: str,
        instruction: str,
    ) -> None:
        key = (lineno, tag)
        if key in seen_lines:
            return
        seen_lines.add(key)
        findings.append(
            Finding(
                severity="WARNING",
                code="RES04",
                wall="W1-Contract",
                path=f"{rel_path}:{lineno}",
                message=message,
                instruction=instruction,
                span_start=lineno,
                span_end=end_lineno,
            )
        )

    # 1. Direct transport imports anywhere inside domain modules.
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".", 1)[0]
                if (
                    alias.name in DOMAIN_TRANSPORT_MODULES
                    or top in ("requests", "httpx", "aiohttp")
                ):
                    add_finding(
                        node.lineno,
                        node.end_lineno or node.lineno,
                        f"import:{alias.name}",
                        (
                            f"External transport module `{alias.name}` imported "
                            "directly inside a domain module."
                        ),
                        (
                            "Move HTTP/transport calls into a dedicated "
                            "Connection/Gateway adapter module and inject a "
                            "domain-typed interface into domain code."
                        ),
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            mod = node.module
            top = mod.split(".", 1)[0]
            imported_request = mod == "urllib" and any(
                a.name == "request" for a in node.names
            )
            imported_http_client = mod == "http" and any(
                a.name == "client" for a in node.names
            )
            if (
                mod in DOMAIN_TRANSPORT_MODULES
                or top in ("requests", "httpx", "aiohttp")
                or imported_request
                or imported_http_client
            ):
                add_finding(
                    node.lineno,
                    node.end_lineno or node.lineno,
                    f"from:{mod}",
                    (
                        f"External transport dependency `{mod}` imported "
                        "directly inside a domain module."
                    ),
                    (
                        "Isolate external service transport inside a Gateway "
                        "or Connection adapter and pass domain objects into "
                        "this module."
                    ),
                )

    # 2. Raw wire payload parsing scoped per lexical scope (never leaking across
    #    sibling functions or shadowed function parameters).
    # Stack item: (stmts, enclosing_json_vars, is_class_body)
    scope_stack: list[tuple[Sequence[ast.stmt], set[str], bool]] = [
        (tree.body, set(), False)
    ]

    while scope_stack:
        stmts, enclosing_json_vars, is_class_body = scope_stack.pop()
        scope_nodes = _iter_stmt_nodes(stmts)
        # Collect local `<resp>.json()` bindings and local variable assignments
        # in this lexical scope only (non-descending) so local bindings shadow
        # enclosing names without ever leaking across sibling functions.
        local_assigned: set[str] = set()
        local_wire_vars: set[str] = set()
        for node in scope_nodes:
            if isinstance(node, ast.Assign):
                is_wire_json = (
                    _is_json_call(node.value)
                    and isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Attribute)
                    and _is_response_like_expr(node.value.func.value)
                )
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        local_assigned.add(tgt.id)
                        if is_wire_json:
                            local_wire_vars.add(tgt.id)
            elif (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.value is not None
            ):
                is_wire_json = (
                    _is_json_call(node.value)
                    and isinstance(node.value, ast.Call)
                    and isinstance(node.value.func, ast.Attribute)
                    and _is_response_like_expr(node.value.func.value)
                )
                local_assigned.add(node.target.id)
                if is_wire_json:
                    local_wire_vars.add(node.target.id)
        json_payload_vars: set[str] = (
            enclosing_json_vars - local_assigned
        ) | local_wire_vars

        for node in scope_nodes:
            # resp.json()["key"] or payload["key"] where payload = resp.json()
            if isinstance(node, ast.Subscript):
                if _is_json_call(node.value):
                    add_finding(
                        node.lineno,
                        node.end_lineno or node.lineno,
                        "wire_subscript",
                        (
                            "Raw external wire payload subscripted directly via "
                            "`.json()[...]` inside a domain module."
                        ),
                        (
                            "Translate external JSON structures into domain value "
                            "objects inside a dedicated Gateway/Adapter boundary."
                        ),
                    )
                elif (
                    isinstance(node.value, ast.Name)
                    and node.value.id in json_payload_vars
                ):
                    add_finding(
                        node.lineno,
                        node.end_lineno or node.lineno,
                        "wire_var_subscript",
                        (
                            f"Raw external JSON response variable `{node.value.id}` "
                            "subscripted directly inside a domain module."
                        ),
                        (
                            "Parse and translate external response dicts inside a "
                            "Gateway adapter before passing typed data to domain logic."
                        ),
                    )

            # response.json().get(...) / payload.get(...) / json.loads(resp.text)
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute):
                    if node.func.attr in (
                        "get",
                        "pop",
                        "items",
                        "keys",
                        "values",
                    ):
                        if _is_json_call(node.func.value):
                            add_finding(
                                node.lineno,
                                node.end_lineno or node.lineno,
                                "wire_json_get",
                                (
                                    "Raw external wire payload accessed via "
                                    f"`.json().{node.func.attr}(...)` inside a "
                                    "domain module."
                                ),
                                (
                                    "Encapsulate external JSON parsing in a "
                                    "Gateway class that returns domain-context models."
                                ),
                            )
                        elif (
                            isinstance(node.func.value, ast.Name)
                            and node.func.value.id in json_payload_vars
                        ):
                            add_finding(
                                node.lineno,
                                node.end_lineno or node.lineno,
                                "wire_var_get",
                                (
                                    "Raw external JSON response variable "
                                    f"`{node.func.value.id}.{node.func.attr}(...)` "
                                    "parsed directly inside a domain module."
                                ),
                                (
                                    "Move response JSON unpacking into a Gateway "
                                    "adapter so domain code stays decoupled from "
                                    "wire schemas."
                                ),
                            )
                    elif (
                        node.func.attr == "raise_for_status"
                        and _is_response_like_expr(
                            node.func.value, allow_short_r=True
                        )
                    ):
                        add_finding(
                            node.lineno,
                            node.end_lineno or node.lineno,
                            "wire_raise_for_status",
                            (
                                "HTTP wire response method `.raise_for_status()` "
                                "leaks transport protocol handling into domain code."
                            ),
                            (
                                "Handle HTTP status codes inside a Connection or "
                                "Gateway adapter and raise domain-level exceptions."
                            ),
                        )

                resolved = imports.resolve_call(node.func)
                if resolved in ("json.loads", "loads") and node.args:
                    arg0 = node.args[0]
                    is_wire_body = False
                    if isinstance(arg0, ast.Attribute) and arg0.attr in (
                        "text",
                        "content",
                        "body",
                    ):
                        if _is_response_like_expr(
                            arg0.value, allow_short_r=True
                        ):
                            is_wire_body = True
                    elif (
                        isinstance(arg0, ast.Call)
                        and isinstance(arg0.func, ast.Attribute)
                        and arg0.func.attr == "read"
                        and _is_response_like_expr(
                            arg0.func.value, allow_short_r=True
                        )
                    ):
                        is_wire_body = True
                    if is_wire_body:
                        add_finding(
                            node.lineno,
                            node.end_lineno or node.lineno,
                            "wire_json_loads",
                            (
                                "Raw external response body parsed via "
                                "`json.loads(...)` directly inside a domain module."
                            ),
                            (
                                "Move wire-body JSON decoding into a Gateway "
                                "adapter that exposes domain-meaningful objects."
                            ),
                        )

            # response.status_code
            elif isinstance(node, ast.Attribute) and node.attr == "status_code":
                if _is_response_like_expr(node.value, allow_short_r=True):
                    add_finding(
                        node.lineno,
                        node.end_lineno or node.lineno,
                        "wire_status_code",
                        (
                            "HTTP protocol field `.status_code` accessed directly "
                            "inside a domain module."
                        ),
                        (
                            "Translate HTTP status codes into domain outcomes or "
                            "exceptions inside a Connection/Gateway boundary."
                        ),
                    )

        # In Python, class-body names are not visible as bare closures to methods;
        # methods inherit from the scope enclosing the class, not the class body.
        child_inherited = (
            set(enclosing_json_vars) if is_class_body else set(json_payload_vars)
        )
        child_scopes = _iter_immediate_child_scopes(stmts)
        for child in reversed(child_scopes):
            if isinstance(child, ast.ClassDef):
                scope_stack.append((child.body, set(child_inherited), True))
            else:
                params = _function_param_names(child)
                scope_stack.append(
                    (child.body, child_inherited - params, False)
                )

    return findings


# ---------------------------------------------------------------------------
# RES05 (Python AST): Foreign Table SQL Strings & ORM Bindings
# ---------------------------------------------------------------------------


def _collect_docstring_nodes(tree: ast.Module) -> set[int]:
    """Returns id() of AST Constant nodes that serve as module/class/def docstrings."""
    doc_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                doc_ids.add(id(node.body[0].value))
    return doc_ids


def _joined_str_template(node: ast.JoinedStr) -> str:
    """Reconstructs static fragments of an f-string with safe placeholder tokens."""
    parts: list[str] = []
    for val in node.values:
        if isinstance(val, ast.Constant) and isinstance(val.value, str):
            parts.append(val.value)
        else:
            parts.append(" __expr__ ")
    return "".join(parts)


def _collect_sql_call_string_ids(
    tree: ast.Module,
    imports: _ImportContext,
) -> set[int]:
    """Returns id() of string/f-string nodes passed into SQL execution calls."""
    sql_str_ids: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        resolved = imports.resolve_call(node.func)
        tail = resolved.split(".")[-1].lower() if resolved else ""
        if tail not in SQL_EXEC_CALL_NAMES:
            continue
        arg_nodes: list[ast.AST] = list(node.args) + [
            kw.value for kw in node.keywords
        ]
        for arg in arg_nodes:
            for sub in ast.walk(arg):
                if isinstance(sub, (ast.Constant, ast.JoinedStr)):
                    sql_str_ids.add(id(sub))
    return sql_str_ids


def _audit_python_foreign_tables_res05(
    tree: ast.Module,
    rel_path: str,
    imports: _ImportContext,
    foreign_tables: dict[str, str],
    table_regexes: Sequence[tuple[str, str, re.Pattern[str]]],
) -> list[Finding]:
    """Detects SQL string queries and ORM bindings targeting foreign tables."""
    findings: list[Finding] = []
    seen_hits: set[tuple[int, str]] = set()
    doc_ids = _collect_docstring_nodes(tree)
    sql_call_str_ids = _collect_sql_call_string_ids(tree, imports)

    # Track strings inside JoinedStr so we inspect the full f-string once.
    joined_child_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            for part in node.values:
                if isinstance(part, ast.Constant):
                    joined_child_ids.add(id(part))

    def record_hit(
        lineno: int,
        end_lineno: int,
        table_name: str,
        owner: str,
        kind: str,
    ) -> None:
        key = (lineno, table_name)
        if key in seen_hits:
            return
        seen_hits.add(key)
        findings.append(
            Finding(
                severity="ERROR",
                code="RES05",
                wall="W2-Parity",
                path=f"{rel_path}:{lineno}",
                message=(
                    f"Integration Database violation: {kind} accesses foreign "
                    f"table `{table_name}` owned by '{owner}'."
                ),
                instruction=(
                    f"Eliminate direct database coupling to `{table_name}` and "
                    f"integrate with '{owner}' via its service API or a "
                    "read-only reporting projection."
                ),
                span_start=lineno,
                span_end=end_lineno,
            )
        )

    for node in ast.walk(tree):
        # 1. ORM __tablename__ = "foreign_table" or Meta.db_table = "foreign_table"
        if isinstance(node, ast.Assign):
            if isinstance(node.value, ast.Constant) and isinstance(
                node.value.value, str
            ):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id in (
                        "__tablename__",
                        "db_table",
                    ):
                        matched = _match_foreign_table_name(
                            node.value.value, foreign_tables
                        )
                        if matched:
                            record_hit(
                                node.lineno,
                                node.end_lineno or node.lineno,
                                matched[0],
                                matched[1],
                                f"ORM `{tgt.id}` binding",
                            )
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id in ("__tablename__", "db_table")
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            matched = _match_foreign_table_name(
                node.value.value, foreign_tables
            )
            if matched:
                record_hit(
                    node.lineno,
                    node.end_lineno or node.lineno,
                    matched[0],
                    matched[1],
                    f"ORM `{node.target.id}` binding",
                )

        # 2. SQLAlchemy Table("foreign_table", metadata, ...)
        elif isinstance(node, ast.Call):
            resolved = imports.resolve_call(node.func)
            tail = resolved.split(".")[-1] if resolved else ""
            if tail == "Table":
                name_arg: ast.AST | None = (
                    node.args[0] if node.args else _get_kwarg(node, "name")
                )
                if isinstance(name_arg, ast.Constant) and isinstance(
                    name_arg.value, str
                ):
                    matched = _match_foreign_table_name(
                        name_arg.value, foreign_tables
                    )
                    if matched:
                        record_hit(
                            node.lineno,
                            node.end_lineno or node.lineno,
                            matched[0],
                            matched[1],
                            "ORM `Table(...)` binding",
                        )

        # 3. SQL string literals and f-strings
        sql_text: str | None = None
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in doc_ids
            and id(node) not in joined_child_ids
        ):
            sql_text = node.value
        elif isinstance(node, ast.JoinedStr):
            sql_text = _joined_str_template(node)

        if sql_text:
            masked = _mask_sql_comments_and_strings(sql_text)
            in_sql_call = id(node) in sql_call_str_ids
            if not in_sql_call and not _has_structural_sql(masked):
                continue
            for table_name, owner, regex in table_regexes:
                match = regex.search(masked)
                if match:
                    record_hit(
                        node.lineno,
                        node.end_lineno or node.lineno,
                        table_name,
                        owner,
                        "embedded SQL query",
                    )

    return findings


# ---------------------------------------------------------------------------
# RES06 (Python AST): Unbounded Resource Pool / Executor Constructors
# ---------------------------------------------------------------------------


def _check_unbounded_pool_call_res06(
    call: ast.Call,
    rel_path: str,
    imports: _ImportContext,
    constants: dict[str, Any],
) -> Finding | None:
    """Checks pool/executor constructor calls for explicit unbounded arguments."""
    resolved = imports.resolve_call(call.func)
    if not resolved:
        return None
    tail = resolved.split(".")[-1]
    if tail not in POOL_CONSTRUCTOR_NAMES:
        return None
    if tail == "Limits" and resolved not in ("httpx.Limits", "Limits"):
        return None

    violations: list[str] = []

    def check_positive_bound(param_name: str, arg_node: ast.AST) -> None:
        ok, val = _extract_literal_value(arg_node, constants)
        if not ok:
            return
        if val is None or isinstance(val, bool):
            violations.append(f"`{param_name}={val!r}`")
        elif isinstance(val, (int, float)) and (
            not math.isfinite(float(val)) or float(val) <= 0.0
        ):
            violations.append(f"`{param_name}={val!r}`")

    def check_non_negative_bound(param_name: str, arg_node: ast.AST) -> None:
        ok, val = _extract_literal_value(arg_node, constants)
        if not ok:
            return
        if val is None or isinstance(val, bool):
            violations.append(f"`{param_name}={val!r}`")
        elif isinstance(val, (int, float)) and (
            not math.isfinite(float(val)) or float(val) < 0.0
        ):
            violations.append(f"`{param_name}={val!r}`")

    kw_map = {kw.arg: kw.value for kw in call.keywords if kw.arg}

    if tail in ("ThreadPoolExecutor", "ProcessPoolExecutor"):
        if "max_workers" in kw_map:
            check_positive_bound("max_workers", kw_map["max_workers"])
        elif call.args:
            check_positive_bound("max_workers", call.args[0])

    elif tail == "create_engine":
        for key in ("pool_size", "pool_timeout"):
            if key in kw_map:
                check_positive_bound(key, kw_map[key])
        if "max_overflow" in kw_map:
            # max_overflow=0 is strictly bounded; < 0 or None is unbounded.
            check_non_negative_bound("max_overflow", kw_map["max_overflow"])

    elif tail == "ConnectionPool":
        for key in ("max_connections", "pool_size", "maxsize"):
            if key in kw_map:
                check_positive_bound(key, kw_map[key])

    elif tail in ("SimpleConnectionPool", "ThreadedConnectionPool"):
        if "maxconn" in kw_map:
            check_positive_bound("maxconn", kw_map["maxconn"])
        elif len(call.args) >= 2:
            check_positive_bound("maxconn", call.args[1])
        for key in ("max_connections", "pool_size"):
            if key in kw_map:
                check_positive_bound(key, kw_map[key])

    elif tail == "PoolManager":
        for key in ("maxsize", "num_pools", "max_connections"):
            if key in kw_map:
                check_positive_bound(key, kw_map[key])

    elif tail == "TCPConnector":
        if "limit" in kw_map:
            check_positive_bound("limit", kw_map["limit"])
        if "limit_per_host" in kw_map:
            # limit_per_host=0 delegates to global limit; reject None/<0/bool.
            check_non_negative_bound(
                "limit_per_host", kw_map["limit_per_host"]
            )

    elif tail == "Limits":
        for key in ("max_connections", "max_keepalive_connections"):
            if key in kw_map:
                check_positive_bound(key, kw_map[key])

    if not violations:
        return None

    lineno = call.lineno
    end_lineno = call.end_lineno or lineno
    return Finding(
        severity="ERROR",
        code="RES06",
        wall="W2-Parity",
        path=f"{rel_path}:{lineno}",
        message=(
            f"Unbounded resource pool in `{tail}(...)`: "
            f"{', '.join(violations)} removes finite capacity limits."
        ),
        instruction=(
            f"Pass explicit finite positive bounds to `{tail}(...)` "
            "(and keep `max_overflow >= 0`) so slow dependencies cannot "
            "exhaust threads, sockets, or database connections."
        ),
        span_start=lineno,
        span_end=end_lineno,
    )


# ---------------------------------------------------------------------------
# Unified Python Module Auditor (RES01-RES06)
# ---------------------------------------------------------------------------


def _audit_python_module(
    fp: pathlib.Path,
    rel_path: str,
    target: pathlib.Path,
    manifest: ResilienceManifest | None,
    foreign_tables: dict[str, str],
    table_regexes: Sequence[tuple[str, str, re.Pattern[str]]],
) -> list[Finding]:
    """Runs all applicable Python AST checks (RES01-RES06) on one module."""
    tree, source_lines = _parse_python_file(fp, rel_path)
    imports = _collect_imports(tree)
    module_consts = _collect_simple_constants(tree.body)
    module_clients = _collect_tracked_clients(tree.body, imports, module_consts)

    findings: list[Finding] = []

    # Iterative lexical-scope stack: (stmts, parent_consts, parent_clients, func_name)
    scope_stack: list[
        tuple[
            Sequence[ast.stmt],
            dict[str, Any],
            dict[str, tuple[str, bool]],
            str | None,
        ]
    ] = [(tree.body, module_consts, module_clients, None)]

    while scope_stack:
        stmts, parent_consts, parent_clients, func_name = scope_stack.pop()
        local_consts = dict(parent_consts)
        local_consts.update(_collect_simple_constants(stmts))
        local_clients = _collect_tracked_clients(
            stmts, imports, local_consts, parent_clients
        )
        scope_nodes = _iter_stmt_nodes(stmts)

        for node in scope_nodes:
            if isinstance(node, ast.Call):
                f1 = _check_call_timeout_res01(
                    node, rel_path, imports, local_consts, local_clients
                )
                if f1 is not None:
                    findings.append(f1)
                f6 = _check_unbounded_pool_call_res06(
                    node, rel_path, imports, local_consts
                )
                if f6 is not None:
                    findings.append(f6)
            elif isinstance(node, _TRY_NODE_TYPES):
                findings.extend(
                    _check_try_res02(node, rel_path, imports, local_clients)
                )
            elif isinstance(node, (ast.While, ast.For, ast.AsyncFor)):
                f3 = _check_loop_res03(
                    node,
                    rel_path,
                    imports,
                    local_consts,
                    local_clients,
                    source_lines,
                    func_name,
                    scope_nodes,
                )
                if f3 is not None:
                    findings.append(f3)

        child_scopes = _iter_immediate_child_scopes(stmts)
        for child in reversed(child_scopes):
            if isinstance(child, ast.ClassDef):
                class_consts = dict(local_consts)
                class_consts.update(_collect_simple_constants(child.body))
                class_clients = dict(local_clients)
                # Collect self.<client> bindings from __init__ so methods see them.
                for item in child.body:
                    if (
                        isinstance(
                            item, (ast.FunctionDef, ast.AsyncFunctionDef)
                        )
                        and item.name == "__init__"
                    ):
                        init_consts = dict(class_consts)
                        init_consts.update(_collect_simple_constants(item.body))
                        class_clients.update(
                            _collect_tracked_clients(
                                item.body, imports, init_consts, class_clients
                            )
                        )
                scope_stack.append(
                    (child.body, class_consts, class_clients, None)
                )
            else:
                scope_stack.append(
                    (child.body, local_consts, local_clients, child.name)
                )

    if _is_domain_module(fp, target, manifest):
        findings.extend(_audit_domain_leaks_res04(tree, rel_path, imports))

    if foreign_tables and table_regexes:
        findings.extend(
            _audit_python_foreign_tables_res05(
                tree, rel_path, imports, foreign_tables, table_regexes
            )
        )

    return findings


# ---------------------------------------------------------------------------
# Git Diff & --changed-files Resolution
# ---------------------------------------------------------------------------


def _run_git(
    cwd: pathlib.Path,
    args: Sequence[str],
) -> subprocess.CompletedProcess[str]:
    """Executes a read-only git command with quotepath disabled."""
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
            f"Unable to invoke git for --diff-only: {err}",
            "Install git or pass --changed-files explicitly.",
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
            rel = line[len("rename to ") :].rstrip("\t")
            cur_file = (git_root / rel).resolve()
            changed[cur_file] = None
        elif line.startswith("copy to "):
            rel = line[len("copy to ") :].rstrip("\t")
            cur_file = (git_root / rel).resolve()
            changed[cur_file] = None
        elif line.startswith("+++ "):
            raw_target = line[4:].split("\t", 1)[0]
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
                    "Run inside a git working tree for the audited path, omit "
                    "--diff-only, or pass --changed-files <csv>."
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
                fp = (groot / rel).resolve()
                if fp.is_file():
                    combined[fp] = None

    return combined


def _is_within_root(candidate: pathlib.Path, root: pathlib.Path) -> bool:
    """Returns True if resolved candidate lies strictly within resolved root."""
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
                "Pass one or more comma-separated file paths within <path>, "
                "or omit --changed-files."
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
                "Ensure every path in --changed-files exists within <path>.",
            )

        if not any(_is_within_root(matched, root) for root in roots):
            raise FatalCliError(
                "INVALID_CHANGED_FILES",
                f"Changed file {item!r} resolves outside the audited root scope.",
                "Restrict --changed-files entries strictly to files inside <path>.",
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
# CLI Entrypoint & Orchestration
# ---------------------------------------------------------------------------


def _render_text(report: dict[str, Any]) -> str:
    """Renders a concise human-readable audit summary."""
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
            "Read-only AST, SQL, and manifest gate for resilient integration "
            "boundaries (RES01-RES06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Target file, source directory, or repository root to audit.",
    )
    parser.add_argument(
        "--manifest",
        "--config",
        dest="manifest",
        help=(
            "Optional path to resilience.json (auto-discovered at "
            "<path>/resilience.json when omitted)."
        ),
    )
    parser.add_argument(
        "--ownership",
        help=(
            "Optional standalone service_ownership JSON override for RES05 "
            "foreign-table and shared-database checks."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope diff-eligible AST/SQL findings to changed files and lines "
            "while keeping manifest-wide RES05/RES06 config checks active."
        ),
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        help="Comma-separated changed file paths strictly contained within <path>.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (RES04) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits resilience manifests, Python modules, and SQL files against RES01-RES06.

    Args:
        args: The parsed command-line options namespace specifying the target
            path, optional manifest and ownership paths, diff scope, and
            strictness flags.

    Returns:
        A tuple of `(exit_code, report)` where `exit_code` is 0 when no errors
        are found or 1 otherwise, and `report` is the structured audit summary
        dictionary.

    Raises:
        FatalCliError: If the target path, manifest, ownership file, git diff
            state, or source file is missing, unreadable, or invalid.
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

    # Load explicit or auto-discovered resilience.json manifest.
    manifest: ResilienceManifest | None = None
    if args.manifest is not None:
        m_path, m_disp = _resolve_config_file(
            args.manifest, target, "--manifest"
        )
        manifest = _load_manifest(m_path, m_disp)
    elif target.is_dir():
        auto_manifest = target / DEFAULT_MANIFEST_NAME
        if auto_manifest.exists() or auto_manifest.is_symlink():
            try:
                auto_res = auto_manifest.resolve(strict=True)
            except OSError as err:
                if auto_manifest.is_symlink():
                    unresolved = auto_manifest.resolve(strict=False)
                    if not unresolved.is_relative_to(target):
                        raise FatalCliError(
                            "SYMLINK_ESCAPE",
                            (
                                f"Auto-discovered {DEFAULT_MANIFEST_NAME} "
                                "escapes the audited target root."
                            ),
                            (
                                f"Keep {DEFAULT_MANIFEST_NAME} strictly inside "
                                "the audited repository."
                            ),
                        ) from err
                raise FatalCliError(
                    "READ_ERROR",
                    f"Auto-discovered {DEFAULT_MANIFEST_NAME} is unreadable: {err}",
                    f"Fix or remove the broken {DEFAULT_MANIFEST_NAME} file or symlink.",
                ) from err
            if not auto_res.is_relative_to(target):
                raise FatalCliError(
                    "SYMLINK_ESCAPE",
                    (
                        f"Auto-discovered {DEFAULT_MANIFEST_NAME} escapes "
                        "the audited target root."
                    ),
                    (
                        f"Keep {DEFAULT_MANIFEST_NAME} strictly inside the "
                        "audited repository."
                    ),
                )
            if not auto_res.is_file():
                raise FatalCliError(
                    "INVALID_PATH",
                    f"Auto-discovered {DEFAULT_MANIFEST_NAME} is not a regular file.",
                    f"Replace {DEFAULT_MANIFEST_NAME} with a regular UTF-8 JSON file.",
                )
            manifest = _load_manifest(auto_res, DEFAULT_MANIFEST_NAME)

    # Optional standalone --ownership override.
    ownership: ServiceOwnership | None = (
        manifest.service_ownership if manifest is not None else None
    )
    if args.ownership is not None:
        own_path, own_disp = _resolve_config_file(
            args.ownership, target, "--ownership"
        )
        ownership = _load_standalone_ownership(own_path, own_disp)

    audited_roots = [target]

    # Resolve diff map when --diff-only or --changed-files is active.
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(
            args.changed_files, audited_roots
        )
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_seen: set[str] = set()
    all_findings: list[Finding] = []

    # 1. Manifest-wide checks (always active even under --diff-only).
    if manifest is not None:
        checked_seen.add(manifest.display_path)
        all_findings.extend(_audit_manifest_pools_and_breakers_res06(manifest))

    if ownership is not None:
        checked_seen.add(ownership.source_display_path)
        all_findings.extend(_audit_manifest_ownership_res05(ownership))

    foreign_tables = ownership.foreign_tables if ownership is not None else {}
    table_regexes = (
        _build_foreign_table_regexes(foreign_tables) if foreign_tables else ()
    )

    # 2. Discover and audit non-test Python files (RES01-RES06).
    py_files = _discover_files(target, suffixes=frozenset({".py"}))
    for fp in py_files:
        if target.is_dir():
            rel_parts = fp.relative_to(target).parts
            if _has_skip_dir_component(rel_parts):
                continue
            if _is_test_file(fp) or _is_in_test_dir(fp, target):
                continue
        elif _is_test_file(fp):
            continue

        if diff_map is not None and fp not in diff_map:
            continue

        rel = _display_path_for(fp, target)
        checked_seen.add(rel)
        file_findings = _audit_python_module(
            fp, rel, target, manifest, foreign_tables, table_regexes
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

    # 3. Discover and audit SQL files for foreign table access (RES05).
    if foreign_tables and table_regexes:
        sql_files = _discover_files(target, suffixes=frozenset({".sql"}))
        for fp in sql_files:
            if target.is_dir():
                rel_parts = fp.relative_to(target).parts
                if _has_skip_dir_component(rel_parts):
                    continue
                if _is_in_test_dir(fp, target):
                    continue

            if diff_map is not None and fp not in diff_map:
                continue

            rel = _display_path_for(fp, target)
            checked_seen.add(rel)
            sql_findings = _audit_sql_file_res05(fp, rel, table_regexes)
            if diff_map is not None:
                changed_lines = diff_map.get(fp)
                sql_findings = [
                    f
                    for f in sql_findings
                    if _span_intersects_lines(
                        f.span_start, f.span_end, changed_lines
                    )
                ]
            all_findings.extend(sql_findings)

    # Promote WARNINGs to ERRORs under --strict.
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
        "checked_files": sorted(checked_seen),
        "findings": [f.to_dict() for f in final_findings],
    }
    return (0 if passed else 1), report


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the resilience-boundary audit from command-line arguments.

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
            f"Input exceeded safe nesting limit during analysis: {err}",
            "Simplify deeply nested syntax constructs and re-run the gate.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
