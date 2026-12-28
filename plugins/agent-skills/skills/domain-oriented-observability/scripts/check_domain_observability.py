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
"""Audits Python ASTs and manifests for domain-oriented observability (OBS01-OBS06).

Enforces Domain Probe isolation, structured logging hygiene, PII/credential
redaction, bounded metric label cardinality, probe test coverage, and safe
synthetic production monitoring contracts:
  OBS01  Raw print() or vendor telemetry SDK imports inside domain modules.
  OBS02  Unstructured string interpolation in logging calls.
  OBS03  Sensitive PII or secret fields emitted in log/metric/probe payloads.
  OBS04  High-cardinality dynamic keys passed as metric labels/tags.
  OBS05  Domain Probe manifest mismatch or concrete probe untested in suite.
  OBS06  Unsafe synthetic/canary/health check (timeout, isolation, or verdict).

Typical usage example:

    python3 -B scripts/check_domain_observability.py . --strict --json
    python3 -B scripts/check_domain_observability.py . --manifest observability.json --tests tests/
    python3 -B scripts/check_domain_observability.py . --diff-only --base-ref HEAD --strict --json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
from collections.abc import Callable, Sequence
import dataclasses
import fnmatch
import json
import math
import os
import pathlib
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "check_domain_observability"
DEFAULT_MANIFEST_NAME = "observability.json"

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

DOMAIN_EXCLUSION_TOKENS: frozenset[str] = frozenset({
    "probe",
    "probes",
    "observability",
    "telemetry",
    "metrics",
    "instrumentation",
    "cli",
    "main",
    "scripts",
})

DOMAIN_EXCLUSION_COMPOUNDS: tuple[str, ...] = (
    "logging_adapter",
    "logging_adapters",
)

STANDARD_PARENT_HINTS: frozenset[str] = (
    DEFAULT_DOMAIN_SEGMENTS
    | DOMAIN_EXCLUSION_TOKENS
    | frozenset({
        "src",
        "app",
        "lib",
        "pkg",
        "packages",
        "backend",
        "api",
        "server",
        "adapters",
        "infra",
        "infrastructure",
        "monitoring",
        "checks",
        "canaries",
        "synthetic",
    })
)

VENDOR_TELEMETRY_SDKS: frozenset[str] = frozenset({
    "datadog",
    "ddtrace",
    "opentelemetry",
    "prometheus_client",
    "statsd",
    "sentry_sdk",
    "newrelic",
    "honeycomb",
    "beeline",
    "opencensus",
})

LOG_STANDARD_METHODS: frozenset[str] = frozenset({
    "debug",
    "info",
    "warning",
    "warn",
    "error",
    "critical",
    "exception",
})

LOG_ALL_METHODS: frozenset[str] = LOG_STANDARD_METHODS | frozenset({"log"})

TELEMETRY_CALL_NAMES: frozenset[str] = frozenset({
    "increment",
    "decrement",
    "gauge",
    "histogram",
    "timing",
    "emit",
    "record",
    "record_metric",
    "set_attribute",
    "add_event",
    "track",
    "counter",
    "observe",
    "set_tag",
})

METRIC_CALL_NAMES: frozenset[str] = frozenset({
    "counter",
    "increment",
    "decrement",
    "gauge",
    "histogram",
    "timing",
    "observe",
    "record_metric",
    "labels",
    "record",
})

PROMETHEUS_METRIC_CTORS: frozenset[str] = frozenset({
    "Counter",
    "Gauge",
    "Histogram",
    "Summary",
})

METRIC_TAG_KWARGS: frozenset[str] = frozenset({
    "tags",
    "labels",
    "attributes",
})

METRIC_NON_LABEL_KWARGS: frozenset[str] = frozenset({
    "tags",
    "labels",
    "attributes",
    "value",
    "amount",
    "delta",
    "sample_rate",
    "unit",
    "description",
    "documentation",
    "name",
    "metric",
    "metric_name",
    "timestamp",
    "namespace",
    "subsystem",
    "registry",
    "buckets",
    "labelnames",
})

SENSITIVE_SINGLE_TOKENS: frozenset[str] = frozenset({
    "password",
    "passwd",
    "secret",
    "token",
    "ssn",
    "cvv",
    "authorization",
    "cookie",
    "cookies",
})

SENSITIVE_COMPOUND_SEQUENCES: tuple[tuple[str, ...], ...] = (
    ("api", "key"),
    ("access", "token"),
    ("refresh", "token"),
    ("auth", "token"),
    ("bearer", "token"),
    ("private", "key"),
    ("social", "security"),
    ("credit", "card"),
    ("card", "number"),
    ("session", "token"),
    ("client", "secret"),
)

SAFE_METADATA_SUFFIXES: tuple[str, ...] = (
    "_hash",
    "_digest",
    "_redacted",
    "_masked",
    "_present",
    "_configured",
    "_count",
    "_len",
    "_length",
    "_id",
    "_type",
    "_name",
    "_header_name",
)

SAFE_METADATA_BUILTINS: frozenset[str] = frozenset({
    "bool",
    "builtins.bool",
    "len",
    "builtins.len",
    "isinstance",
    "builtins.isinstance",
    "type",
    "builtins.type",
})

CRYPTO_HASH_NAMES: frozenset[str] = frozenset({
    "sha256",
    "sha384",
    "sha512",
    "sha1",
    "md5",
    "blake2b",
    "blake2s",
    "sha3_256",
    "sha3_512",
    "pbkdf2_hmac",
    "scrypt",
    "new",
})

HIGH_CARDINALITY_KEYS: frozenset[str] = frozenset({
    "user_id",
    "customer_id",
    "account_id",
    "session_id",
    "request_id",
    "trace_id",
    "span_id",
    "correlation_id",
    "order_id",
    "transaction_id",
    "uuid",
    "email",
    "ip",
    "ip_address",
    "client_ip",
    "url",
    "raw_url",
    "full_url",
    "timestamp",
    "created_at",
    "payload",
    "body",
})

HTTP_METHODS: frozenset[str] = frozenset({
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "request",
})

HTTP_MUTATING_METHODS: frozenset[str] = frozenset({
    "post",
    "put",
    "delete",
    "patch",
})

HTTP_CLIENT_CTORS: frozenset[str] = frozenset({
    "Client",
    "AsyncClient",
    "HTTPConnection",
    "HTTPSConnection",
})

SYNTHETIC_ISOLATION_MARKERS: tuple[str, ...] = (
    "synthetic",
    "canary",
    "dry_run",
    "dry-run",
    "x-synthetic",
    "x_synthetic",
    "excluderequests",
    "exclude_requests",
    "test_account",
    "test-account",
    "cleanup",
    "clean_up",
    "rollback",
    "teardown",
    "tear_down",
)

SYNTHETIC_FILE_PREFIXES: tuple[str, ...] = (
    "synthetic_",
    "canary_",
    "health_",
)

SYNTHETIC_FUNC_PREFIXES: tuple[str, ...] = (
    "synthetic_",
    "canary_",
    "health_check",
    "probe_health",
)

SYNTHETIC_ACTION_PREFIXES: tuple[str, ...] = (
    "run",
    "check",
    "probe",
    "verify",
    "ping",
    "execute",
    "test",
    "synthetic",
    "canary",
    "health",
)

VERDICT_CALL_PREFIXES: tuple[str, ...] = (
    "assert_",
    "verify_",
    "check_",
)

_LOGGER_NAME_RE = re.compile(
    r"^(?:[a-z0-9_]*_)?log(?:ger)?$|^logging$", re.IGNORECASE
)
_DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_CAMEL_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\b)|\d+")
_REDACT_VALUE_RE = re.compile(
    r"^(?:\*{3,}|\[?redacted\]?|<redacted>|\[?masked\]?|<masked>|x{4,})$",
    re.IGNORECASE,
)
_WIN_ABS_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
_SQL_MUTATION_RE = re.compile(
    r"\b(?:INSERT\s+INTO|UPDATE\s+[\w.\"`]+\s+SET|DELETE\s+FROM)\b"
    r"|^\s*(?:INSERT|UPDATE|DELETE)\b",
    re.IGNORECASE,
)
_SQL_CLEANUP_RE = re.compile(
    r"\b(?:DELETE\s+FROM|ROLLBACK(?:\s+TO\s+SAVEPOINT)?)\b"
    r"|^\s*(?:DELETE|ROLLBACK)\b",
    re.IGNORECASE,
)
_FINALLY_CLEANUP_TOKENS: tuple[str, ...] = (
    "cleanup",
    "clean_up",
    "rollback",
    "teardown",
    "tear_down",
    "delete",
    "remove",
    "purge",
    "revert",
    "undo",
)
_SQL_LINE_COMMENT_RE = re.compile(r"--[^\n]*")
_SQL_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_SQL_SINGLE_QUOTE_RE = re.compile(r"'(?:''|[^'])*'")
_TRY_NODE_TYPES: tuple[type[ast.AST], ...] = (
    (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
)


class FatalCliError(Exception):
    """Signals a fail-closed exit-2 operational, schema, or git error.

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


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic domain-observability audit finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `OBS01` through `OBS06`.
        wall: The observability invariant category associated with the finding.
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


@dataclasses.dataclass(frozen=True)
class ObservabilityManifest:
    """Holds a structurally validated `observability.json` manifest.

    Attributes:
        path: The resolved filesystem path to the manifest file.
        display_path: The portable relative POSIX display path to the manifest.
        domain_paths: The configured relative path prefixes or globs treated as
            domain modules.
        probe_adapter_paths: The configured relative path prefixes or globs
            exempted as Domain Probe adapter modules.
        probes: The validated Domain Probe contract entries declared in the
            manifest.
        synthetic_checks: The validated synthetic monitoring check entries
            declared in the manifest.
    """

    path: pathlib.Path
    display_path: str
    domain_paths: tuple[str, ...]
    probe_adapter_paths: tuple[str, ...]
    probes: tuple[dict[str, Any], ...]
    synthetic_checks: tuple[dict[str, Any], ...]


def _emit_fatal(
    code: str,
    message: str,
    instruction: str,
    as_json: bool,
) -> int:
    """Emits an exit-2 error payload as JSON (stdout) or text (stderr)."""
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


def _reject_json_constant(token: str) -> Any:
    """Rejects non-RFC-8259 JSON tokens (NaN, Infinity, -Infinity)."""
    raise ValueError(f"Non-standard JSON constant {token!r} is not allowed.")


def _is_strict_number(value: Any) -> bool:
    """Returns True for finite int/float values, explicitly rejecting bool."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def _tokenize_identifier(raw: str) -> tuple[str, ...]:
    """Splits snake_case, kebab-case, dot, or CamelCase into lowercase tokens."""
    tokens: list[str] = []
    for part in re.split(r"[^A-Za-z0-9]+", raw):
        if not part:
            continue
        sub = _CAMEL_SPLIT_RE.findall(part)
        if sub:
            tokens.extend(t.lower() for t in sub)
        else:
            tokens.append(part.lower())
    return tuple(tokens)


def _normalize_snake(raw: str) -> str:
    """Normalizes an identifier string into lowercase snake_case."""
    return "_".join(_tokenize_identifier(raw))


def _is_sensitive_identifier(raw: str) -> bool:
    """Returns True when an identifier/key represents sensitive PII/secrets."""
    norm = _normalize_snake(raw)
    if not norm:
        return False
    for suffix in SAFE_METADATA_SUFFIXES:
        if norm.endswith(suffix):
            return False
    tokens = tuple(norm.split("_"))
    for tok in tokens:
        if tok in SENSITIVE_SINGLE_TOKENS:
            return True
    for seq in SENSITIVE_COMPOUND_SEQUENCES:
        seq_len = len(seq)
        for i in range(len(tokens) - seq_len + 1):
            if tokens[i : i + seq_len] == seq:
                return True
    return False


def _is_redacted_placeholder(node: ast.AST | None) -> bool:
    """Returns True if AST node is a constant redaction placeholder string."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return bool(_REDACT_VALUE_RE.match(node.value.strip()))
    return False


def _is_high_cardinality_key(raw: str) -> bool:
    """Returns True when a metric label/tag key has unbounded cardinality."""
    norm = _normalize_snake(raw)
    return norm in HIGH_CARDINALITY_KEYS


def _has_skip_dir_component(parts: Sequence[str]) -> bool:
    """Returns True if any directory segment belongs to SKIP_DIRS."""
    return any(part in SKIP_DIRS for part in parts[:-1])


def _is_test_filename(path: pathlib.Path) -> bool:
    """Returns True if filename matches standard Python test conventions."""
    name = path.name
    return name.endswith(".py") and (
        name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )


def _is_test_path(fp: pathlib.Path, root: pathlib.Path) -> bool:
    """Returns True if file is a test file or sits inside a test directory."""
    if _is_test_filename(fp):
        return True
    if root.is_dir() and fp.is_relative_to(root):
        rel_parts = fp.relative_to(root).parts[:-1]
        if any(part.lower() in ("tests", "test") for part in rel_parts):
            return True
    return False


def _is_within_root(candidate: pathlib.Path, root: pathlib.Path) -> bool:
    """Returns True if resolved candidate is strictly inside resolved root."""
    cand_res = candidate.resolve()
    root_res = root.resolve()
    if root_res.is_file():
        return cand_res == root_res
    return cand_res.is_relative_to(root_res)


def _has_escaping_symlink(
    raw_path: pathlib.Path,
    confined_root: pathlib.Path,
) -> bool:
    """Checks whether raw_path or a symlink component inside root escapes root."""
    root_res = confined_root.resolve()
    try:
        resolved = raw_path.resolve(strict=False)
    except OSError:
        return raw_path.is_symlink()
    if resolved.is_relative_to(root_res):
        return False
    if raw_path.is_symlink():
        return True
    abs_root = pathlib.Path(os.path.abspath(str(confined_root)))
    abs_path = pathlib.Path(os.path.abspath(str(raw_path)))
    for base in (abs_root, root_res):
        if abs_path.is_relative_to(base):
            cur = abs_path
            while cur != base and cur.parent != cur:
                if cur.is_symlink():
                    return True
                cur = cur.parent
    return False


def _discover_files(
    root: pathlib.Path,
    predicate: Callable[[pathlib.Path], bool],
) -> list[pathlib.Path]:
    """Walks root with followlinks=False, ignoring symlinks escaping root."""
    root_res = root.resolve()
    if root_res.is_file():
        return [root_res] if predicate(root_res) else []
    found: list[pathlib.Path] = []
    for dirpath, dirnames, filenames in os.walk(root_res, followlinks=False):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in SKIP_DIRS
            and not (pathlib.Path(dirpath) / d).is_symlink()
        )
        for fname in sorted(filenames):
            cand = pathlib.Path(dirpath) / fname
            if cand.is_symlink():
                try:
                    resolved = cand.resolve(strict=True)
                except OSError:
                    continue
                if not resolved.is_relative_to(root_res):
                    continue
                cand = resolved
            if cand.is_file() and predicate(cand):
                found.append(cand.resolve())
    return sorted(set(found))


def _display_path_for(
    fp: pathlib.Path,
    target: pathlib.Path,
    repo_root: pathlib.Path,
    raw_target_arg: str,
    tests_root: pathlib.Path | None = None,
) -> str:
    """Returns a portable relative POSIX display path with zero host leaks."""
    fp_res = fp.resolve()
    target_res = target.resolve()
    repo_res = repo_root.resolve()
    if target_res.is_dir() and fp_res.is_relative_to(target_res):
        return fp_res.relative_to(target_res).as_posix()
    if target_res.is_file() and fp_res == target_res:
        raw_p = pathlib.Path(raw_target_arg)
        if not raw_p.is_absolute() and ".." not in raw_p.parts:
            return raw_p.as_posix()
        if fp_res.is_relative_to(repo_res):
            return fp_res.relative_to(repo_res).as_posix()
        return fp_res.name
    if fp_res.is_relative_to(repo_res):
        return fp_res.relative_to(repo_res).as_posix()
    if tests_root is not None:
        tr = tests_root.resolve()
        if tr.is_dir() and fp_res.is_relative_to(tr):
            return fp_res.relative_to(tr).as_posix()
        if tr.is_file() and fp_res == tr:
            return fp_res.name
    return fp_res.name


def _classification_parts_for(
    fp: pathlib.Path,
    target: pathlib.Path,
    repo_root: pathlib.Path,
    raw_target_arg: str,
    manifest: ObservabilityManifest | None = None,
) -> tuple[str, ...]:
    """Returns un-stripped project-relative path parts for module classification."""
    fp_res = fp.resolve()
    target_res = target.resolve()

    if manifest is not None:
        mroot = manifest.path.parent.resolve()
        if fp_res.is_relative_to(mroot):
            return fp_res.relative_to(mroot).parts

    if target_res.is_dir() and fp_res.is_relative_to(target_res):
        return fp_res.relative_to(target_res).parts

    repo_res = repo_root.resolve()
    if (
        target_res.is_file()
        and repo_res != target_res.parent
        and fp_res.is_relative_to(repo_res)
    ):
        return fp_res.relative_to(repo_res).parts

    raw_p = pathlib.Path(raw_target_arg)
    if (
        target_res.is_file()
        and fp_res == target_res
        and not raw_p.is_absolute()
        and ".." not in raw_p.parts
        and len(raw_p.parts) > 1
    ):
        return tuple(p for p in raw_p.parts if p and p != ".")

    try:
        top_proc = _run_git(fp_res.parent, ["rev-parse", "--show-toplevel"])
    except FatalCliError:
        top_proc = None
    if top_proc is not None and top_proc.returncode == 0 and top_proc.stdout.strip():
        groot = pathlib.Path(top_proc.stdout.strip()).resolve()
        if fp_res.is_relative_to(groot):
            return fp_res.relative_to(groot).parts

    parent_segs: list[str] = []
    cur = fp_res.parent
    for depth in range(3):
        name = cur.name
        if not name:
            break
        lower = name.lower()
        if depth == 0:
            if lower in ("tmp", "temp", "var", "home", "users"):
                break
            parent_segs.append(name)
        elif lower in STANDARD_PARENT_HINTS:
            parent_segs.append(name)
        else:
            break
        if cur.parent == cur:
            break
        cur = cur.parent
    parent_segs.reverse()
    return (*parent_segs, fp_res.name)


def _normalize_manifest_path_pattern(raw: str) -> str:
    """Normalizes a configured path prefix or glob pattern to POSIX form."""
    cleaned = raw.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.strip("/")


def _glob_match_linear(rel_posix: str, pattern: str) -> bool:
    """Linear-time segment DP glob matcher supporting ** without ReDoS."""
    path_parts = [p for p in rel_posix.split("/") if p]
    raw_pat_parts = [p for p in pattern.split("/") if p]
    pat_parts: list[str] = []
    for seg in raw_pat_parts:
        collapsed = re.sub(r"\*{2,}", "**", seg)
        if collapsed == "**" and pat_parts and pat_parts[-1] == "**":
            continue
        pat_parts.append(collapsed)

    n = len(path_parts)
    m = len(pat_parts)
    dp = [False] * (m + 1)
    dp[0] = True
    for j in range(1, m + 1):
        if pat_parts[j - 1] == "**":
            dp[j] = dp[j - 1]

    for i in range(1, n + 1):
        new_dp = [False] * (m + 1)
        pseg = path_parts[i - 1]
        for j in range(1, m + 1):
            gseg = pat_parts[j - 1]
            if gseg == "**":
                new_dp[j] = new_dp[j - 1] or dp[j]
            else:
                seg_pat = re.sub(r"\*{2,}", "*", gseg)
                if dp[j - 1] and fnmatch.fnmatchcase(pseg, seg_pat):
                    new_dp[j] = True
        dp = new_dp
    return dp[m]


def _matches_path_patterns(
    rel_posix: str,
    patterns: Sequence[str],
) -> bool:
    """Returns True if rel_posix matches any configured prefix or glob."""
    norm_rel = rel_posix.strip("/")
    for raw_pat in patterns:
        pat = _normalize_manifest_path_pattern(raw_pat)
        if not pat:
            continue
        if any(ch in pat for ch in "*?[]"):
            if _glob_match_linear(norm_rel, pat):
                return True
        elif norm_rel == pat or norm_rel.startswith(pat + "/"):
            return True
    return False


def _is_domain_module(
    classify_parts: Sequence[str],
    manifest: ObservabilityManifest | None,
) -> bool:
    """Classifies whether a Python source file is a domain module for OBS01."""
    if not classify_parts:
        return False
    rel_posix = "/".join(classify_parts)
    if manifest is not None and _matches_path_patterns(
        rel_posix, manifest.probe_adapter_paths
    ):
        return False

    dir_parts = classify_parts[:-1]
    stem = pathlib.Path(classify_parts[-1]).stem
    all_segments = list(dir_parts) + [stem]

    for seg in all_segments:
        norm = _normalize_snake(seg)
        for compound in DOMAIN_EXCLUSION_COMPOUNDS:
            if compound in norm:
                return False
        seg_tokens = set(_tokenize_identifier(seg))
        if seg_tokens & DOMAIN_EXCLUSION_TOKENS:
            return False

    if manifest is not None and manifest.domain_paths:
        if _matches_path_patterns(rel_posix, manifest.domain_paths):
            return True

    for seg in all_segments:
        if seg.lower() in DEFAULT_DOMAIN_SEGMENTS:
            return True
    return False


def _parse_python_file(
    fp: pathlib.Path,
    rel_path: str,
) -> tuple[ast.Module, list[str]]:
    """Reads and parses a Python file as UTF-8 (BOM-safe); exit 2 on failure."""
    try:
        raw_bytes = fp.read_bytes()
        source = raw_bytes.decode("utf-8")
        if source.startswith("\ufeff"):
            source = source[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read {rel_path} as valid UTF-8: {err}",
            f"Ensure {rel_path} is a readable UTF-8 Python source file.",
        ) from err
    try:
        tree = ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "SYNTAX_ERROR",
            f"Could not parse Python syntax in {rel_path}: {err}",
            f"Fix syntax errors or invalid bytes in {rel_path} before re-running.",
        ) from err
    return tree, source.splitlines()


def _load_manifest(
    manifest_path: pathlib.Path,
    display_path: str,
) -> ObservabilityManifest:
    """Loads and validates observability.json container types (fail-closed exit 2)."""
    try:
        raw = manifest_path.read_bytes().decode("utf-8")
        if raw.startswith("\ufeff"):
            raw = raw[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read manifest {display_path} as valid UTF-8: {err}",
            f"Ensure {display_path} is a readable UTF-8 JSON file.",
        ) from err

    try:
        data = json.loads(raw, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError) as err:
        raise FatalCliError(
            "INVALID_JSON",
            f"Manifest {display_path} contains invalid JSON: {err}",
            (
                f"Fix malformed JSON or non-standard constants (NaN/Infinity) "
                f"in {display_path}."
            ),
        ) from err

    if not isinstance(data, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} root must be a JSON object.",
            f"Replace the top-level JSON value in {display_path} with an object.",
        )

    def _validate_str_list(key: str) -> tuple[str, ...]:
        if key not in data:
            return ()
        val = data[key]
        if not isinstance(val, list) or not all(
            isinstance(item, str) for item in val
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} key `{key}` must be a list of strings.",
                f"Set `{key}` in {display_path} to a JSON array of path strings.",
            )
        return tuple(val)

    def _validate_dict_list(key: str) -> tuple[dict[str, Any], ...]:
        if key not in data:
            return ()
        val = data[key]
        if not isinstance(val, list) or not all(
            isinstance(item, dict) for item in val
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} key `{key}` must be a list of objects.",
                f"Set `{key}` in {display_path} to a JSON array of objects.",
            )
        return tuple(val)

    domain_paths = _validate_str_list("domain_paths")
    probe_adapter_paths = _validate_str_list("probe_adapter_paths")
    probes = _validate_dict_list("probes")
    synthetic_checks = _validate_dict_list("synthetic_checks")

    return ObservabilityManifest(
        path=manifest_path.resolve(),
        display_path=display_path,
        domain_paths=domain_paths,
        probe_adapter_paths=probe_adapter_paths,
        probes=probes,
        synthetic_checks=synthetic_checks,
    )


def _resolve_repo_relative_path(
    raw_path: str,
    repo_root: pathlib.Path,
) -> tuple[pathlib.Path | None, str | None]:
    """Resolves a repo-relative POSIX path strictly inside repo_root."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, "must be a non-empty repo-relative POSIX path"
    cleaned = raw_path.strip()
    if cleaned.startswith("/") or _WIN_ABS_PATH_RE.match(cleaned) or "\\" in cleaned:
        return None, f"path {raw_path!r} must be a repo-relative POSIX path"
    parts = pathlib.PurePosixPath(cleaned).parts
    if ".." in parts:
        return None, f"path {raw_path!r} contains parent traversal (`..`)"
    root_res = repo_root.resolve()
    cand = root_res.joinpath(*parts)
    if not cand.exists() and not cand.is_symlink():
        return None, f"path {raw_path!r} does not exist inside repository"
    try:
        resolved = cand.resolve(strict=True)
    except OSError:
        return None, f"path {raw_path!r} is a broken or unreadable symlink"
    if not resolved.is_relative_to(root_res):
        return None, f"path {raw_path!r} escapes repository root via symlink"
    if not resolved.is_file():
        return None, f"path {raw_path!r} is not a regular file"
    return resolved, None


def _collect_ast_identifiers(tree: ast.AST) -> set[str]:
    """Collects non-comment symbol references from a Python AST."""
    refs: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            refs.add(node.id)
        elif isinstance(node, ast.Attribute):
            refs.add(node.attr)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                refs.add(alias.name)
                if alias.asname:
                    refs.add(alias.asname)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                refs.add(alias.name.split(".")[-1])
                if alias.asname:
                    refs.add(alias.asname)
    return refs


def _is_abstract_or_protocol_class(cls_node: ast.ClassDef) -> bool:
    """Returns True if class is a Protocol/ABC or contains only stub methods."""
    for base in cls_node.bases:
        base_name = _dotted_name(base)
        if base_name is not None:
            tail = base_name.split(".")[-1]
            if tail in ("Protocol", "ABC", "Generic"):
                if tail != "Generic":
                    return True
        if isinstance(base, ast.Subscript):
            sub_name = _dotted_name(base.value)
            if sub_name is not None and sub_name.split(".")[-1] in (
                "Protocol",
                "ABC",
            ):
                return True
    for kw in cls_node.keywords:
        if kw.arg == "metaclass":
            meta_name = _dotted_name(kw.value)
            if meta_name is not None and meta_name.split(".")[-1] == "ABCMeta":
                return True

    methods = [
        item
        for item in cls_node.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    if not methods:
        return True
    for method in methods:
        for dec in method.decorator_list:
            dec_name = _dotted_name(dec)
            if dec_name is not None and dec_name.split(".")[-1] == "abstractmethod":
                return True

    if all(_is_stub_function(m) for m in methods):
        return True
    return False


def _is_stub_function(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Returns True if function body only contains docstring, pass, ..., or NotImplementedError."""
    stmts = list(fn.body)
    if (
        stmts
        and isinstance(stmts[0], ast.Expr)
        and isinstance(stmts[0].value, ast.Constant)
        and isinstance(stmts[0].value.value, str)
    ):
        stmts = stmts[1:]
    if not stmts:
        return True
    for stmt in stmts:
        if isinstance(stmt, ast.Pass):
            continue
        if (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and stmt.value.value is Ellipsis
        ):
            continue
        if isinstance(stmt, ast.Raise) and stmt.exc is not None:
            exc_name = _dotted_name(
                stmt.exc.func if isinstance(stmt.exc, ast.Call) else stmt.exc
            )
            if exc_name is not None and exc_name.split(".")[-1] == "NotImplementedError":
                continue
        return False
    return True


def _dotted_name(node: ast.AST | None) -> str | None:
    """Iteratively extracts dotted name from Name/Attribute chains."""
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return ".".join(parts)
    return None


def _is_constant_str_expr(node: ast.AST) -> bool:
    """Iteratively checks whether expr evaluates solely to concatenated str literals."""
    stack: list[ast.AST] = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            continue
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            stack.append(cur.left)
            stack.append(cur.right)
            continue
        return False
    return True


def _collect_module_import_aliases(
    tree: ast.Module,
) -> tuple[set[str], set[str], set[str], set[str], set[str]]:
    """Collects local aliases for logging, getLogger, requests, httpx, urlopen."""
    logging_aliases: set[str] = {"logging"}
    get_logger_aliases: set[str] = set()
    requests_aliases: set[str] = {"requests"}
    httpx_aliases: set[str] = {"httpx"}
    urlopen_aliases: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if alias.name == "logging":
                    logging_aliases.add(bound)
                elif alias.name == "requests":
                    requests_aliases.add(bound)
                elif alias.name == "httpx":
                    httpx_aliases.add(bound)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            for alias in node.names:
                bound = alias.asname or alias.name
                if mod == "logging" and alias.name == "getLogger":
                    get_logger_aliases.add(bound)
                elif mod == "urllib.request" and alias.name == "urlopen":
                    urlopen_aliases.add(bound)
    return (
        logging_aliases,
        get_logger_aliases,
        requests_aliases,
        httpx_aliases,
        urlopen_aliases,
    )


def _is_get_logger_call(
    node: ast.AST,
    logging_aliases: set[str],
    get_logger_aliases: set[str],
) -> bool:
    """Returns True if node calls logging.getLogger(...) or LoggerAdapter(...)."""
    if not isinstance(node, ast.Call):
        return False
    if isinstance(node.func, ast.Name) and node.func.id in get_logger_aliases:
        return True
    if isinstance(node.func, ast.Attribute):
        if node.func.attr in ("getLogger", "LoggerAdapter"):
            recv = _dotted_name(node.func.value)
            if recv in logging_aliases:
                return True
    return False


def _collect_bound_loggers(
    tree: ast.AST,
    logging_aliases: set[str],
    get_logger_aliases: set[str],
) -> tuple[set[str], set[str]]:
    """Collects variable and self-attribute names bound via logging.getLogger()."""
    var_loggers: set[str] = set()
    attr_loggers: set[str] = set()
    for node in ast.walk(tree):
        targets: list[ast.expr] = []
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
            value = node.value
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
            value = node.value
        if value is None or not _is_get_logger_call(
            value, logging_aliases, get_logger_aliases
        ):
            continue
        for tgt in targets:
            if isinstance(tgt, ast.Name):
                var_loggers.add(tgt.id)
            elif (
                isinstance(tgt, ast.Attribute)
                and isinstance(tgt.value, ast.Name)
                and tgt.value.id in ("self", "cls")
            ):
                attr_loggers.add(tgt.attr)
    return var_loggers, attr_loggers


def _is_logger_receiver(
    recv: ast.AST,
    logging_aliases: set[str],
    get_logger_aliases: set[str],
    var_loggers: set[str],
    attr_loggers: set[str],
) -> bool:
    """Returns True if call receiver is a recognized logger object."""
    if _is_get_logger_call(recv, logging_aliases, get_logger_aliases):
        return True
    if isinstance(recv, ast.Name):
        return bool(
            _LOGGER_NAME_RE.match(recv.id)
            or recv.id in logging_aliases
            or recv.id in var_loggers
        )
    if isinstance(recv, ast.Attribute):
        if _LOGGER_NAME_RE.match(recv.attr):
            return True
        if (
            isinstance(recv.value, ast.Name)
            and recv.value.id in ("self", "cls")
            and recv.attr in attr_loggers
        ):
            return True
    return False


def _is_probe_receiver(recv: ast.AST) -> bool:
    """Returns True if call receiver name denotes a Domain Probe / Instrumentation."""
    name: str | None = None
    if isinstance(recv, ast.Name):
        name = recv.id
    elif isinstance(recv, ast.Attribute):
        name = recv.attr
    if not name:
        return False
    lower = name.lower()
    return "probe" in lower or "instrumentation" in lower


def _is_obs03_target_call(
    call: ast.Call,
    logging_aliases: set[str],
    get_logger_aliases: set[str],
    var_loggers: set[str],
    attr_loggers: set[str],
) -> bool:
    """Returns True if call is a logging, telemetry/metric, or Domain Probe call."""
    if isinstance(call.func, ast.Attribute):
        method = call.func.attr
        recv = call.func.value
        if method in LOG_ALL_METHODS and _is_logger_receiver(
            recv, logging_aliases, get_logger_aliases, var_loggers, attr_loggers
        ):
            return True
        if method in TELEMETRY_CALL_NAMES or method.startswith("capture_"):
            return True
        if _is_probe_receiver(recv):
            return True
    elif isinstance(call.func, ast.Name):
        fname = call.func.id
        if fname in TELEMETRY_CALL_NAMES or fname.startswith("capture_"):
            return True
    return False


def _iter_scope_nodes(scope: ast.AST) -> list[ast.AST]:
    """Iterates AST nodes within scope without descending into nested defs/classes."""
    collected: list[ast.AST] = []
    queue: list[ast.AST] = list(ast.iter_child_nodes(scope))
    while queue:
        node = queue.pop(0)
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        collected.append(node)
        queue.extend(ast.iter_child_nodes(node))
    return collected


def _collect_local_container_assignments(
    scope: ast.AST,
) -> dict[str, list[ast.expr]]:
    """Maps variable names to assigned dict/list/tuple/set literals in scope."""
    mapping: dict[str, list[ast.expr]] = {}
    container_types = (ast.Dict, ast.List, ast.Tuple, ast.Set)
    for node in _iter_scope_nodes(scope):
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, container_types)
        ):
            mapping.setdefault(node.targets[0].id, []).append(node.value)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and isinstance(node.value, container_types)
        ):
            mapping.setdefault(node.target.id, []).append(node.value)
    return mapping


def _collect_local_str_assignments(scope: ast.AST) -> dict[str, str]:
    """Maps variable names to constant SQL/string literals in scope."""
    mapping: dict[str, str] = {}
    for node in _iter_scope_nodes(scope):
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            mapping[node.targets[0].id] = node.value.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            mapping[node.target.id] = node.value.value
    return mapping


def _is_safe_metadata_call(call: ast.Call) -> bool:
    """Returns True for non-exfiltrating metadata/hash wrappers (bool/len/hashlib)."""
    cname = _dotted_name(call.func) or ""
    if cname in SAFE_METADATA_BUILTINS:
        return True
    if cname.startswith("hashlib.") or cname == "hmac.digest":
        return True
    if isinstance(call.func, ast.Attribute) and call.func.attr in (
        "hexdigest",
        "digest",
    ):
        inner = call.func.value
        if isinstance(inner, ast.Call):
            inner_name = _dotted_name(inner.func) or ""
            tail = inner_name.split(".")[-1]
            if (
                inner_name.startswith(("hashlib.", "hmac."))
                or tail in CRYPTO_HASH_NAMES
            ):
                return True
    return False


def _find_sensitive_in_expr(
    expr: ast.AST,
    local_containers: dict[str, list[ast.expr]],
    seen_vars: set[str] | None = None,
) -> list[str]:
    """Iteratively inspects an AST expression for leaked sensitive PII/secrets."""
    hits: list[str] = []
    init_visited = frozenset(seen_vars) if seen_vars is not None else frozenset()
    stack: list[tuple[ast.AST, frozenset[str]]] = [(expr, init_visited)]

    while stack:
        cur, visited = stack.pop()
        if _is_redacted_placeholder(cur):
            continue

        if isinstance(cur, ast.Name):
            if _is_sensitive_identifier(cur.id):
                hits.append(cur.id)
            if cur.id in local_containers and cur.id not in visited:
                next_visited = visited | {cur.id}
                for c_node in reversed(local_containers[cur.id]):
                    stack.append((c_node, next_visited))
            continue

        if isinstance(cur, ast.Attribute):
            if _is_sensitive_identifier(cur.attr):
                hits.append(cur.attr)
            stack.append((cur.value, visited))
            continue

        if isinstance(cur, ast.Subscript):
            if isinstance(cur.slice, ast.Constant) and isinstance(
                cur.slice.value, str
            ):
                if _is_sensitive_identifier(cur.slice.value):
                    hits.append(cur.slice.value)
            else:
                stack.append((cur.slice, visited))
            stack.append((cur.value, visited))
            continue

        if isinstance(cur, ast.Dict):
            for k_node, v_node in reversed(list(zip(cur.keys, cur.values))):
                if _is_redacted_placeholder(v_node):
                    continue
                if v_node is not None:
                    stack.append((v_node, visited))
                if (
                    isinstance(k_node, ast.Constant)
                    and isinstance(k_node.value, str)
                    and _is_sensitive_identifier(k_node.value)
                ):
                    hits.append(k_node.value)
            continue

        if isinstance(cur, ast.JoinedStr):
            for part in reversed(cur.values):
                if isinstance(part, ast.FormattedValue):
                    stack.append((part.value, visited))
            continue

        if isinstance(cur, ast.Call):
            if _is_safe_metadata_call(cur):
                continue
            if (
                isinstance(cur.func, ast.Attribute)
                and cur.func.attr in ("get", "pop")
                and cur.args
                and isinstance(cur.args[0], ast.Constant)
                and isinstance(cur.args[0].value, str)
                and _is_sensitive_identifier(cur.args[0].value)
            ):
                hits.append(cur.args[0].value)
            for kw in reversed(cur.keywords):
                if _is_redacted_placeholder(kw.value):
                    continue
                stack.append((kw.value, visited))
                if kw.arg and _is_sensitive_identifier(kw.arg):
                    hits.append(kw.arg)
            for arg in reversed(cur.args):
                stack.append((arg, visited))
            if isinstance(cur.func, ast.Attribute):
                stack.append((cur.func.value, visited))
            continue

        if isinstance(cur, (ast.List, ast.Tuple, ast.Set)):
            for elt in reversed(cur.elts):
                stack.append((elt, visited))
            continue

        if isinstance(cur, ast.Starred):
            stack.append((cur.value, visited))
            continue

        if isinstance(cur, ast.BinOp):
            stack.append((cur.right, visited))
            stack.append((cur.left, visited))
            continue

        if isinstance(cur, ast.IfExp):
            stack.append((cur.orelse, visited))
            stack.append((cur.body, visited))
            continue

        if isinstance(cur, ast.UnaryOp):
            stack.append((cur.operand, visited))
            continue

    return hits


def _extract_tag_key_from_expr(expr: ast.AST) -> list[str]:
    """Extracts tag key prefixes from StatsD/Datadog tag string expressions."""
    keys: list[str] = []
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        for sep in (":", "="):
            if sep in expr.value:
                prefix = expr.value.split(sep, 1)[0].strip()
                if prefix:
                    keys.append(prefix)
                return keys
        return keys

    if isinstance(expr, ast.JoinedStr):
        if expr.values and isinstance(expr.values[0], ast.Constant):
            first = expr.values[0].value
            if isinstance(first, str):
                for sep in (":", "="):
                    if sep in first:
                        prefix = first.split(sep, 1)[0].strip()
                        if prefix:
                            keys.append(prefix)
                        return keys
        for part in expr.values:
            if isinstance(part, ast.FormattedValue):
                if isinstance(part.value, ast.Name):
                    keys.append(part.value.id)
                elif isinstance(part.value, ast.Attribute):
                    keys.append(part.value.attr)
        return keys

    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Mod)):
        if isinstance(expr.left, ast.Constant) and isinstance(
            expr.left.value, str
        ):
            for sep in (":", "="):
                if sep in expr.left.value:
                    prefix = expr.left.value.split(sep, 1)[0].strip()
                    if prefix:
                        keys.append(prefix)
                    return keys
        return keys

    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Attribute)
        and expr.func.attr == "format"
        and isinstance(expr.func.value, ast.Constant)
        and isinstance(expr.func.value.value, str)
    ):
        raw = expr.func.value.value
        for sep in (":", "="):
            if sep in raw:
                prefix = raw.split(sep, 1)[0].strip()
                if prefix:
                    keys.append(prefix)
                return keys
    return keys


def _extract_high_cardinality_from_container(
    node: ast.AST,
    local_containers: dict[str, list[ast.expr]],
    seen_vars: set[str] | None = None,
) -> list[str]:
    """Iteratively extracts high-cardinality metric label keys from containers."""
    found: list[str] = []
    init_visited = frozenset(seen_vars) if seen_vars is not None else frozenset()
    stack: list[tuple[ast.AST, frozenset[str]]] = [(node, init_visited)]

    while stack:
        cur, visited = stack.pop()
        if isinstance(cur, ast.Name):
            if cur.id in local_containers and cur.id not in visited:
                next_visited = visited | {cur.id}
                for c_node in reversed(local_containers[cur.id]):
                    stack.append((c_node, next_visited))
            continue

        if isinstance(cur, ast.Dict):
            for k_node in cur.keys:
                if isinstance(k_node, ast.Constant) and isinstance(
                    k_node.value, str
                ):
                    if _is_high_cardinality_key(k_node.value):
                        found.append(k_node.value)
        elif isinstance(cur, (ast.List, ast.Tuple, ast.Set)):
            for elt in reversed(cur.elts):
                if isinstance(elt, ast.Name) and elt.id in local_containers:
                    stack.append((elt, visited))
                    continue
                for candidate in _extract_tag_key_from_expr(elt):
                    if _is_high_cardinality_key(candidate):
                        found.append(candidate)
        elif isinstance(cur, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.Call)):
            for candidate in _extract_tag_key_from_expr(cur):
                if _is_high_cardinality_key(candidate):
                    found.append(candidate)

    return found


def _is_valid_finite_timeout_expr(expr: ast.AST) -> bool:
    """Iteratively checks that timeout expr is not None, bool, <=0, or non-finite."""
    stack: list[ast.AST] = [expr]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant):
            if cur.value is None or isinstance(cur.value, bool):
                return False
            if isinstance(cur.value, (int, float)):
                if not (math.isfinite(cur.value) and cur.value > 0):
                    return False
                continue
            return False

        if isinstance(cur, ast.UnaryOp) and isinstance(
            cur.op, (ast.USub, ast.UAdd)
        ):
            sign = 1
            inner: ast.AST = cur
            while isinstance(inner, ast.UnaryOp) and isinstance(
                inner.op, (ast.USub, ast.UAdd)
            ):
                if isinstance(inner.op, ast.USub):
                    sign = -sign
                inner = inner.operand
            if isinstance(inner, ast.Constant) and _is_strict_number(
                inner.value
            ):
                val = sign * inner.value
                if not (math.isfinite(val) and val > 0):
                    return False
                continue
            return False

        if isinstance(cur, (ast.Tuple, ast.List)):
            if len(cur.elts) != 2:
                return False
            stack.extend(cur.elts)
            continue

        if isinstance(cur, ast.Call):
            cname = _dotted_name(cur.func) or ""
            tail = cname.split(".")[-1]
            if tail == "float" and cur.args:
                if isinstance(cur.args[0], ast.Constant) and isinstance(
                    cur.args[0].value, str
                ):
                    try:
                        fval = float(cur.args[0].value)
                    except ValueError:
                        return False
                    if not (math.isfinite(fval) and fval > 0):
                        return False
                    continue
            if tail == "Timeout":
                all_vals = list(cur.args) + [kw.value for kw in cur.keywords]
                if not all_vals:
                    return False
                stack.extend(all_vals)
                continue
            continue

        if isinstance(cur, ast.Attribute):
            full = _dotted_name(cur) or ""
            if full in ("math.inf", "math.nan"):
                return False
            continue

    return True


def _call_has_valid_timeout(
    call: ast.Call,
    positional_timeout_index: int | None = None,
) -> bool:
    """Returns True if call supplies a finite positive timeout argument."""
    for kw in call.keywords:
        if kw.arg == "timeout":
            return _is_valid_finite_timeout_expr(kw.value)
    if (
        positional_timeout_index is not None
        and len(call.args) > positional_timeout_index
    ):
        return _is_valid_finite_timeout_expr(
            call.args[positional_timeout_index]
        )
    return False


def _collect_http_clients(
    scope: ast.AST,
    requests_aliases: set[str],
    httpx_aliases: set[str],
) -> tuple[set[str], set[str]]:
    """Collects (all_http_clients, clients_with_valid_timeout) in scope."""
    all_clients: set[str] = set()
    safe_clients: set[str] = set()

    def _classify_ctor(call: ast.Call) -> tuple[bool, bool]:
        if isinstance(call.func, ast.Attribute):
            recv = _dotted_name(call.func.value)
            if recv in httpx_aliases and call.func.attr in (
                "Client",
                "AsyncClient",
            ):
                return True, _call_has_valid_timeout(call)
            if recv in requests_aliases and call.func.attr == "Session":
                return True, False
        return False, False

    for node in ast.walk(scope):
        targets: list[ast.expr] = []
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
            value = node.value
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
            value = node.value
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None and isinstance(
                    item.context_expr, ast.Call
                ):
                    is_client, has_to = _classify_ctor(item.context_expr)
                    if is_client and isinstance(item.optional_vars, ast.Name):
                        all_clients.add(item.optional_vars.id)
                        if has_to:
                            safe_clients.add(item.optional_vars.id)
            continue
        if isinstance(value, ast.Call):
            is_client, has_to = _classify_ctor(value)
            if is_client:
                for tgt in targets:
                    if isinstance(tgt, ast.Name):
                        all_clients.add(tgt.id)
                        if has_to:
                            safe_clients.add(tgt.id)
    return all_clients, safe_clients


def _is_outbound_http_call(
    call: ast.Call,
    requests_aliases: set[str],
    httpx_aliases: set[str],
    urlopen_aliases: set[str],
    known_http_clients: set[str],
    safe_http_clients: set[str],
) -> tuple[bool, bool]:
    """Returns (is_http_call, has_valid_timeout) for OBS06 checks."""
    if isinstance(call.func, ast.Name):
        if call.func.id in urlopen_aliases:
            return True, _call_has_valid_timeout(call, positional_timeout_index=2)
        return False, True

    if not isinstance(call.func, ast.Attribute):
        return False, True

    method = call.func.attr
    full = _dotted_name(call.func) or ""
    recv_name = _dotted_name(call.func.value) or ""
    recv_tail = recv_name.split(".")[-1].lower() if recv_name else ""

    if full in ("urllib.request.urlopen", "request.urlopen"):
        return True, _call_has_valid_timeout(call, positional_timeout_index=2)

    if full in ("http.client.HTTPConnection", "http.client.HTTPSConnection"):
        return True, _call_has_valid_timeout(call, positional_timeout_index=2)

    if recv_name in requests_aliases and method in HTTP_METHODS:
        return True, _call_has_valid_timeout(call)

    if recv_name in httpx_aliases and method in HTTP_METHODS:
        return True, _call_has_valid_timeout(call)

    if method in HTTP_METHODS and (
        recv_tail
        in (
            "session",
            "client",
            "http",
            "http_client",
            "api_client",
            "async_client",
        )
        or recv_name in known_http_clients
        or recv_name in safe_http_clients
    ):
        has_to = (
            _call_has_valid_timeout(call)
            or (
                recv_name in safe_http_clients
                and not any(kw.arg == "timeout" for kw in call.keywords)
            )
        )
        return True, has_to

    return False, True


def _is_mutating_call_obs06(
    call: ast.Call,
    requests_aliases: set[str],
    httpx_aliases: set[str],
    local_strs: dict[str, str],
) -> str | None:
    """Returns mutation description if call mutates remote HTTP or SQL state."""
    if not isinstance(call.func, ast.Attribute):
        return None
    method = call.func.attr
    recv_name = _dotted_name(call.func.value) or ""
    recv_tail = recv_name.split(".")[-1].lower() if recv_name else ""

    if method in HTTP_MUTATING_METHODS:
        kw_names = {kw.arg for kw in call.keywords if kw.arg}
        looks_http = (
            recv_name in requests_aliases
            or recv_name in httpx_aliases
            or recv_tail
            in (
                "session",
                "client",
                "http",
                "http_client",
                "api_client",
                "async_client",
            )
            or bool(kw_names & {"headers", "json", "data", "timeout", "params"})
            or (
                bool(call.args)
                and isinstance(call.args[0], ast.Constant)
                and isinstance(call.args[0].value, str)
                and call.args[0].value.startswith(("http://", "https://", "/"))
            )
        )
        if looks_http:
            return f"HTTP {method.upper()} call"

    if method == "request" and (
        recv_name in requests_aliases
        or recv_name in httpx_aliases
        or recv_tail in ("session", "client", "http", "http_client", "api_client")
    ):
        verb_node: ast.AST | None = None
        for kw in call.keywords:
            if kw.arg == "method":
                verb_node = kw.value
                break
        if verb_node is None and call.args:
            verb_node = call.args[0]
        if (
            isinstance(verb_node, ast.Constant)
            and isinstance(verb_node.value, str)
            and verb_node.value.strip().lower() in HTTP_MUTATING_METHODS
        ):
            return f"HTTP {verb_node.value.strip().upper()} request"

    if method == "Request" and "urllib" in recv_name:
        for kw in call.keywords:
            if (
                kw.arg == "method"
                and isinstance(kw.value, ast.Constant)
                and isinstance(kw.value.value, str)
                and kw.value.value.strip().lower() in HTTP_MUTATING_METHODS
            ):
                return f"HTTP {kw.value.value.strip().upper()} urllib Request"

    if method in ("execute", "executemany", "executescript") and call.args:
        sql_text: str | None = None
        arg0 = call.args[0]
        if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            sql_text = arg0.value
        elif isinstance(arg0, ast.Name) and arg0.id in local_strs:
            sql_text = local_strs[arg0.id]
        elif isinstance(arg0, ast.JoinedStr):
            parts = [
                v.value
                for v in arg0.values
                if isinstance(v, ast.Constant) and isinstance(v.value, str)
            ]
            sql_text = " ".join(parts)
        if sql_text:
            cleaned = _SQL_BLOCK_COMMENT_RE.sub(" ", sql_text)
            cleaned = _SQL_LINE_COMMENT_RE.sub(" ", cleaned)
            cleaned = _SQL_SINGLE_QUOTE_RE.sub("''", cleaned)
            match = _SQL_MUTATION_RE.search(cleaned)
            if match:
                return f"SQL `{match.group(0).strip().split()[0].upper()}` mutation"
    return None


def _text_has_isolation_marker(text: str) -> bool:
    """Returns True if string contains a synthetic isolation marker."""
    lower = text.lower()
    return any(marker in lower for marker in SYNTHETIC_ISOLATION_MARKERS)


def _is_cleanup_call_in_finally(
    call: ast.Call,
    local_strs: dict[str, str],
) -> bool:
    """Returns True if a finally-block call performs genuine cleanup/rollback."""
    method = ""
    if isinstance(call.func, ast.Attribute):
        method = call.func.attr.lower()
    elif isinstance(call.func, ast.Name):
        method = call.func.id.lower()

    if method and any(tok in method for tok in _FINALLY_CLEANUP_TOKENS):
        return True

    if method == "request":
        verb_node: ast.AST | None = None
        for kw in call.keywords:
            if kw.arg == "method":
                verb_node = kw.value
                break
        if verb_node is None and call.args:
            verb_node = call.args[0]
        if (
            isinstance(verb_node, ast.Constant)
            and isinstance(verb_node.value, str)
            and verb_node.value.strip().lower() == "delete"
        ):
            return True

    if method in ("execute", "executemany", "executescript") and call.args:
        sql_text: str | None = None
        arg0 = call.args[0]
        if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            sql_text = arg0.value
        elif isinstance(arg0, ast.Name) and arg0.id in local_strs:
            sql_text = local_strs[arg0.id]
        elif isinstance(arg0, ast.JoinedStr):
            parts = [
                v.value
                for v in arg0.values
                if isinstance(v, ast.Constant) and isinstance(v.value, str)
            ]
            sql_text = " ".join(parts)
        if sql_text:
            cleaned = _SQL_BLOCK_COMMENT_RE.sub(" ", sql_text)
            cleaned = _SQL_LINE_COMMENT_RE.sub(" ", cleaned)
            cleaned = _SQL_SINGLE_QUOTE_RE.sub("''", cleaned)
            if _SQL_CLEANUP_RE.search(cleaned):
                return True

    return False


def _is_non_isolation_diagnostic_call(
    call: ast.Call,
    logging_aliases: set[str],
    get_logger_aliases: set[str],
    var_loggers: set[str],
    attr_loggers: set[str],
) -> bool:
    """Returns True for logging/print/warning/telemetry calls (not isolation)."""
    cname = _dotted_name(call.func) or ""
    if cname in ("print", "builtins.print", "warnings.warn"):
        return True
    if _is_obs03_target_call(
        call, logging_aliases, get_logger_aliases, var_loggers, attr_loggers
    ):
        return True
    if isinstance(call.func, ast.Attribute) and call.func.attr in METRIC_CALL_NAMES:
        return True
    return False


def _function_has_synthetic_isolation(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    local_strs: dict[str, str],
    logging_aliases: set[str],
    get_logger_aliases: set[str],
    var_loggers: set[str],
    attr_loggers: set[str],
) -> bool:
    """Returns True if function operational code/params/finally isolate state."""
    for arg in (
        list(fn.args.posonlyargs)
        + list(fn.args.args)
        + list(fn.args.kwonlyargs)
    ):
        if _text_has_isolation_marker(arg.arg):
            return True

    stack: list[ast.AST] = list(reversed(fn.body))
    while stack:
        node = stack.pop()
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(node, ast.Raise):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.Assert):
            stack.append(node.test)
            continue
        if isinstance(node, _TRY_NODE_TYPES):
            for fin_stmt in node.finalbody:
                for fin_node in ast.walk(fin_stmt):
                    if isinstance(fin_node, ast.Call):
                        if _is_cleanup_call_in_finally(fin_node, local_strs):
                            return True
            subs = list(node.body) + list(node.handlers) + list(node.orelse)
            for sub in reversed(subs):
                stack.append(sub)
            continue
        if isinstance(node, ast.Call):
            if _is_non_isolation_diagnostic_call(
                node,
                logging_aliases,
                get_logger_aliases,
                var_loggers,
                attr_loggers,
            ):
                continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _text_has_isolation_marker(node.value):
                return True
        elif isinstance(node, ast.Name):
            if _text_has_isolation_marker(node.id):
                return True
        elif isinstance(node, ast.Attribute):
            if _text_has_isolation_marker(node.attr):
                return True
        elif isinstance(node, ast.keyword) and node.arg:
            if _text_has_isolation_marker(node.arg):
                return True
        children = list(ast.iter_child_nodes(node))
        for child in reversed(children):
            stack.append(child)
    return False


def _function_has_outcome_verdict(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
) -> bool:
    """Returns True if synthetic/canary/health function asserts or verifies outcome."""
    has_compare = False
    has_verdict_return = False
    for node in ast.walk(fn):
        if isinstance(node, ast.Assert):
            return True
        if isinstance(node, ast.If):
            non_const_test = not isinstance(node.test, ast.Constant)
            for child in ast.walk(node):
                if isinstance(child, ast.Raise):
                    return True
                if (
                    non_const_test
                    and isinstance(child, ast.Return)
                    and child.value is not None
                    and isinstance(child.value, ast.Constant)
                    and isinstance(child.value.value, bool)
                ):
                    return True
        if isinstance(node, ast.Call):
            cname = _dotted_name(node.func) or ""
            tail = cname.split(".")[-1]
            if tail == "raise_for_status":
                return True
            if any(tail.startswith(pref) for pref in VERDICT_CALL_PREFIXES):
                return True
        if isinstance(node, ast.Compare):
            has_compare = True
        if isinstance(node, ast.Return) and node.value is not None:
            if isinstance(node.value, (ast.Compare, ast.BoolOp)) or (
                isinstance(node.value, ast.UnaryOp)
                and isinstance(node.value.op, ast.Not)
            ):
                return True
            if isinstance(
                node.value, (ast.Dict, ast.Name, ast.Subscript, ast.Call)
            ) or (
                isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, bool)
            ):
                has_verdict_return = True
    return has_compare and has_verdict_return


def _is_synthetic_file_stem(stem: str) -> bool:
    """Returns True if filename stem matches synthetic_*/canary_*/health_*."""
    lower = stem.lower()
    return any(lower.startswith(pref) for pref in SYNTHETIC_FILE_PREFIXES)


def _is_synthetic_func_name(name: str) -> bool:
    """Returns True if function name matches synthetic/canary/health check names."""
    lower = name.lower()
    return any(lower.startswith(pref) for pref in SYNTHETIC_FUNC_PREFIXES)


def _audit_source_module(
    tree: ast.Module,
    rel_path: str,
    classify_parts: Sequence[str],
    manifest: ObservabilityManifest | None,
    test_refs: set[str] | None,
) -> list[Finding]:
    """Audits one non-test Python source module for OBS01-OBS06 AST rules."""
    findings: list[Finding] = []
    is_domain = _is_domain_module(classify_parts, manifest)
    file_stem = pathlib.Path(classify_parts[-1]).stem if classify_parts else ""
    is_synth_file = _is_synthetic_file_stem(file_stem)

    (
        logging_aliases,
        get_logger_aliases,
        requests_aliases,
        httpx_aliases,
        urlopen_aliases,
    ) = _collect_module_import_aliases(tree)
    var_loggers, attr_loggers = _collect_bound_loggers(
        tree, logging_aliases, get_logger_aliases
    )

    # OBS01: Domain module raw print() or vendor telemetry SDK imports.
    if is_domain:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top_pkg = alias.name.split(".")[0]
                    if top_pkg in VENDOR_TELEMETRY_SDKS:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="OBS01",
                                wall="W3-MonolithLifecycle",
                                path=f"{rel_path}:{node.lineno}",
                                message=(
                                    f"Domain module imports vendor telemetry "
                                    f"SDK `{top_pkg}` directly."
                                ),
                                instruction=(
                                    f"Remove `{top_pkg}` from domain module "
                                    f"{rel_path} and inject a Domain Probe "
                                    "adapter implementing domain observations."
                                ),
                                span_start=node.lineno,
                                span_end=getattr(node, "end_lineno", node.lineno),
                            )
                        )
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    top_pkg = node.module.split(".")[0]
                    if top_pkg in VENDOR_TELEMETRY_SDKS:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="OBS01",
                                wall="W3-MonolithLifecycle",
                                path=f"{rel_path}:{node.lineno}",
                                message=(
                                    f"Domain module imports from vendor "
                                    f"telemetry SDK `{top_pkg}` directly."
                                ),
                                instruction=(
                                    f"Move `{top_pkg}` usage out of {rel_path} "
                                    "into a probe adapter module and inject a "
                                    "Domain Probe interface."
                                ),
                                span_start=node.lineno,
                                span_end=getattr(node, "end_lineno", node.lineno),
                            )
                        )
            elif isinstance(node, ast.Call):
                cname = _dotted_name(node.func)
                if cname in ("print", "builtins.print"):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="OBS01",
                            wall="W3-MonolithLifecycle",
                            path=f"{rel_path}:{node.lineno}",
                            message=(
                                "Domain module calls raw `print()` for "
                                "observability or diagnostics."
                            ),
                            instruction=(
                                f"Replace raw `print()` in {rel_path} with a "
                                "Domain Probe method call so domain logic "
                                "stays decoupled from I/O."
                            ),
                            span_start=node.lineno,
                            span_end=getattr(node, "end_lineno", node.lineno),
                        )
                    )

    # Walk scopes iteratively so local container lookups stay scope-bounded.
    module_containers = _collect_local_container_assignments(tree)
    scope_stack: list[tuple[ast.AST, dict[str, list[ast.expr]]]] = [
        (tree, module_containers)
    ]
    while scope_stack:
        cur_scope, local_containers = scope_stack.pop()
        queue: list[ast.AST] = list(ast.iter_child_nodes(cur_scope))
        while queue:
            node = queue.pop(0)
            if isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                child_containers = dict(local_containers)
                child_containers.update(
                    _collect_local_container_assignments(node)
                )
                scope_stack.append((node, child_containers))
                continue

            if isinstance(node, ast.Call):
                _check_call_obs02(
                    node,
                    rel_path,
                    logging_aliases,
                    get_logger_aliases,
                    var_loggers,
                    attr_loggers,
                    findings,
                )
                _check_call_obs03(
                    node,
                    rel_path,
                    logging_aliases,
                    get_logger_aliases,
                    var_loggers,
                    attr_loggers,
                    local_containers,
                    findings,
                )
                _check_call_obs04(node, rel_path, local_containers, findings)

            queue.extend(ast.iter_child_nodes(node))

    # OBS05 (AST): Concrete *Probe / *Instrumentation classes verified in tests.
    if test_refs is not None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                if node.name.endswith(("Probe", "Instrumentation")):
                    if not _is_abstract_or_protocol_class(node):
                        if node.name not in test_refs:
                            findings.append(
                                Finding(
                                    severity="WARNING",
                                    code="OBS05",
                                    wall="W5-AgentHarness",
                                    path=f"{rel_path}:{node.lineno}",
                                    message=(
                                        f"Concrete Domain Probe class "
                                        f"`{node.name}` has no references in "
                                        "the discovered test suite."
                                    ),
                                    instruction=(
                                        f"Add dedicated unit tests exercising "
                                        f"`{node.name}` instrumentation "
                                        "wiring and register the probe in "
                                        "observability.json."
                                    ),
                                    span_start=node.lineno,
                                    span_end=getattr(
                                        node, "end_lineno", node.lineno
                                    ),
                                )
                            )

    # OBS06 (AST): Synthetic / canary / health-check functions.
    candidate_fns: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
    all_public_fns: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _is_stub_function(node):
                if _is_synthetic_func_name(node.name):
                    candidate_fns.append(node)
                continue
            if _is_synthetic_func_name(node.name):
                candidate_fns.append(node)
            elif is_synth_file and not node.name.startswith("_"):
                all_public_fns.append(node)

    if is_synth_file:
        for fn in all_public_fns:
            if fn in candidate_fns:
                continue
            known_clients, safe_clients = _collect_http_clients(
                fn, requests_aliases, httpx_aliases
            )
            fn_strs = _collect_local_str_assignments(fn)
            has_io = any(
                _is_outbound_http_call(
                    c,
                    requests_aliases,
                    httpx_aliases,
                    urlopen_aliases,
                    known_clients,
                    safe_clients,
                )[0]
                or _is_mutating_call_obs06(
                    c, requests_aliases, httpx_aliases, fn_strs
                )
                is not None
                for c in ast.walk(fn)
                if isinstance(c, ast.Call)
            )
            if has_io or any(
                fn.name.lower().startswith(p) for p in SYNTHETIC_ACTION_PREFIXES
            ):
                candidate_fns.append(fn)
        if not candidate_fns and all_public_fns:
            candidate_fns.extend(all_public_fns)

    for fn in candidate_fns:
        _audit_synthetic_function_obs06(
            fn,
            rel_path,
            requests_aliases,
            httpx_aliases,
            urlopen_aliases,
            logging_aliases,
            get_logger_aliases,
            var_loggers,
            attr_loggers,
            findings,
        )

    return findings


def _check_call_obs02(
    call: ast.Call,
    rel_path: str,
    logging_aliases: set[str],
    get_logger_aliases: set[str],
    var_loggers: set[str],
    attr_loggers: set[str],
    findings: list[Finding],
) -> None:
    """Checks a Call node for OBS02 unstructured logging interpolation."""
    if not isinstance(call.func, ast.Attribute):
        return
    method = call.func.attr
    if method not in LOG_ALL_METHODS:
        return
    if not _is_logger_receiver(
        call.func.value,
        logging_aliases,
        get_logger_aliases,
        var_loggers,
        attr_loggers,
    ):
        return

    msg_expr: ast.AST | None = None
    for kw in call.keywords:
        if kw.arg == "msg":
            msg_expr = kw.value
            break
    if msg_expr is None:
        if method == "log":
            if len(call.args) >= 2:
                msg_expr = call.args[1]
        elif call.args:
            msg_expr = call.args[0]
    if msg_expr is None:
        return

    reason: str | None = None
    if isinstance(msg_expr, ast.JoinedStr):
        reason = "f-string interpolation"
    elif (
        isinstance(msg_expr, ast.Call)
        and isinstance(msg_expr.func, ast.Attribute)
        and msg_expr.func.attr == "format"
    ):
        reason = "`.format(...)` interpolation"
    elif isinstance(msg_expr, ast.BinOp) and isinstance(msg_expr.op, ast.Mod):
        reason = "eager `%` string formatting"
    elif (
        isinstance(msg_expr, ast.BinOp)
        and isinstance(msg_expr.op, ast.Add)
        and not _is_constant_str_expr(msg_expr)
    ):
        reason = "non-constant `+` string concatenation"

    if reason is not None:
        findings.append(
            Finding(
                severity="WARNING",
                code="OBS02",
                wall="W5-AgentHarness",
                path=f"{rel_path}:{call.lineno}",
                message=(
                    f"Logging call `.{method}(...)` uses unstructured "
                    f"{reason}."
                ),
                instruction=(
                    "Use lazy `%` format arguments or structured `extra={...}` "
                    "fields (or route through a Domain Probe) instead of "
                    "eagerly interpolating log strings."
                ),
                span_start=call.lineno,
                span_end=getattr(call, "end_lineno", call.lineno),
            )
        )


def _check_call_obs03(
    call: ast.Call,
    rel_path: str,
    logging_aliases: set[str],
    get_logger_aliases: set[str],
    var_loggers: set[str],
    attr_loggers: set[str],
    local_containers: dict[str, list[ast.expr]],
    findings: list[Finding],
) -> None:
    """Checks a Call node for OBS03 sensitive PII/credential leakage."""
    if not _is_obs03_target_call(
        call, logging_aliases, get_logger_aliases, var_loggers, attr_loggers
    ):
        return

    leaked: list[str] = []
    for arg in call.args:
        leaked.extend(_find_sensitive_in_expr(arg, local_containers))
    for kw in call.keywords:
        if _is_redacted_placeholder(kw.value):
            continue
        if kw.arg and _is_sensitive_identifier(kw.arg):
            leaked.append(kw.arg)
        leaked.extend(_find_sensitive_in_expr(kw.value, local_containers))

    if not leaked:
        return

    unique_fields: list[str] = []
    seen_norm: set[str] = set()
    for field in leaked:
        norm = _normalize_snake(field)
        if norm not in seen_norm:
            seen_norm.add(norm)
            unique_fields.append(field)

    joined = ", ".join(f"`{f}`" for f in unique_fields)
    findings.append(
        Finding(
            severity="ERROR",
            code="OBS03",
            wall="W1-Contract",
            path=f"{rel_path}:{call.lineno}",
            message=(
                f"Telemetry/logging/probe call exposes sensitive field(s): "
                f"{joined}."
            ),
            instruction=(
                "Remove raw credentials and PII from observability payloads "
                "or replace them with non-sensitive metadata (such as "
                "`*_present`, `*_hash`, or `\"[REDACTED]\"`)."
            ),
            span_start=call.lineno,
            span_end=getattr(call, "end_lineno", call.lineno),
        )
    )


def _check_call_obs04(
    call: ast.Call,
    rel_path: str,
    local_containers: dict[str, list[ast.expr]],
    findings: list[Finding],
) -> None:
    """Checks a Call node for OBS04 high-cardinality metric labels/tags."""
    if isinstance(call.func, ast.Attribute):
        method = call.func.attr
    elif isinstance(call.func, ast.Name):
        method = call.func.id
    else:
        return

    high_keys: list[str] = []

    if method in PROMETHEUS_METRIC_CTORS:
        labelnames_node: ast.AST | None = None
        for kw in call.keywords:
            if kw.arg == "labelnames":
                labelnames_node = kw.value
                break
        if labelnames_node is None and len(call.args) >= 3:
            labelnames_node = call.args[2]
        label_containers: list[ast.AST] = []
        if isinstance(labelnames_node, (ast.List, ast.Tuple, ast.Set)):
            label_containers.append(labelnames_node)
        elif (
            isinstance(labelnames_node, ast.Name)
            and labelnames_node.id in local_containers
        ):
            label_containers.extend(local_containers[labelnames_node.id])
        for container in label_containers:
            if isinstance(container, (ast.List, ast.Tuple, ast.Set)):
                for elt in container.elts:
                    if isinstance(elt, ast.Constant) and isinstance(
                        elt.value, str
                    ):
                        if _is_high_cardinality_key(elt.value):
                            high_keys.append(elt.value)
    elif method == "add":
        has_metric_kw = any(kw.arg in METRIC_TAG_KWARGS for kw in call.keywords)
        has_dict_second = len(call.args) >= 2 and (
            isinstance(call.args[1], ast.Dict)
            or (
                isinstance(call.args[1], ast.Name)
                and any(
                    isinstance(v, ast.Dict)
                    for v in local_containers.get(call.args[1].id, ())
                )
            )
        )
        if not (has_metric_kw or has_dict_second):
            return
        for kw in call.keywords:
            if kw.arg in METRIC_TAG_KWARGS:
                high_keys.extend(
                    _extract_high_cardinality_from_container(
                        kw.value, local_containers
                    )
                )
        if has_dict_second:
            high_keys.extend(
                _extract_high_cardinality_from_container(
                    call.args[1], local_containers
                )
            )
    elif method in METRIC_CALL_NAMES:
        for kw in call.keywords:
            if kw.arg in METRIC_TAG_KWARGS:
                high_keys.extend(
                    _extract_high_cardinality_from_container(
                        kw.value, local_containers
                    )
                )
            elif kw.arg and kw.arg not in METRIC_NON_LABEL_KWARGS:
                if _is_high_cardinality_key(kw.arg):
                    high_keys.append(kw.arg)
        if method == "labels":
            for arg in call.args:
                if isinstance(arg, ast.Name) and _is_high_cardinality_key(
                    arg.id
                ):
                    high_keys.append(arg.id)
                elif isinstance(
                    arg, ast.Attribute
                ) and _is_high_cardinality_key(arg.attr):
                    high_keys.append(arg.attr)
                elif (
                    isinstance(arg, ast.Subscript)
                    and isinstance(arg.slice, ast.Constant)
                    and isinstance(arg.slice.value, str)
                    and _is_high_cardinality_key(arg.slice.value)
                ):
                    high_keys.append(arg.slice.value)
                else:
                    high_keys.extend(
                        _extract_high_cardinality_from_container(
                            arg, local_containers
                        )
                    )
        else:
            for arg in call.args[1:]:
                high_keys.extend(
                    _extract_high_cardinality_from_container(
                        arg, local_containers
                    )
                )
    else:
        return

    if not high_keys:
        return

    unique_keys: list[str] = []
    seen: set[str] = set()
    for key in high_keys:
        norm = _normalize_snake(key)
        if norm not in seen:
            seen.add(norm)
            unique_keys.append(key)

    joined = ", ".join(f"`{k}`" for k in unique_keys)
    findings.append(
        Finding(
            severity="ERROR",
            code="OBS04",
            wall="W3-MonolithLifecycle",
            path=f"{rel_path}:{call.lineno}",
            message=(
                f"Metric call `.{method}(...)` uses high-cardinality "
                f"label/tag key(s): {joined}."
            ),
            instruction=(
                "Replace unbounded identifiers in metric labels with bounded "
                "dimensions (such as `status`, `region`, `tier`, or "
                "`route_template`) and keep unique IDs in structured logs or traces."
            ),
            span_start=call.lineno,
            span_end=getattr(call, "end_lineno", call.lineno),
        )
    )


def _audit_synthetic_function_obs06(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_path: str,
    requests_aliases: set[str],
    httpx_aliases: set[str],
    urlopen_aliases: set[str],
    logging_aliases: set[str],
    get_logger_aliases: set[str],
    var_loggers: set[str],
    attr_loggers: set[str],
    findings: list[Finding],
) -> None:
    """Audits a synthetic/canary/health function for OBS06 safety contracts."""
    known_clients, safe_clients = _collect_http_clients(
        fn, requests_aliases, httpx_aliases
    )
    local_strs = _collect_local_str_assignments(fn)
    has_isolation = _function_has_synthetic_isolation(
        fn,
        local_strs,
        logging_aliases,
        get_logger_aliases,
        var_loggers,
        attr_loggers,
    )

    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        is_http, has_timeout = _is_outbound_http_call(
            node,
            requests_aliases,
            httpx_aliases,
            urlopen_aliases,
            known_clients,
            safe_clients,
        )
        if is_http and not has_timeout:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="OBS06",
                    wall="W2-Parity",
                    path=f"{rel_path}:{node.lineno}",
                    message=(
                        f"Synthetic/health check `{fn.name}` performs an "
                        "outbound HTTP call without a finite positive timeout."
                    ),
                    instruction=(
                        f"Pass an explicit finite positive `timeout=` argument "
                        f"in `{fn.name}` so canary checks cannot hang indefinitely."
                    ),
                    span_start=node.lineno,
                    span_end=getattr(node, "end_lineno", node.lineno),
                )
            )

        mutation_desc = _is_mutating_call_obs06(
            node, requests_aliases, httpx_aliases, local_strs
        )
        if mutation_desc is not None and not has_isolation:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="OBS06",
                    wall="W2-Parity",
                    path=f"{rel_path}:{node.lineno}",
                    message=(
                        f"Synthetic/health check `{fn.name}` executes a "
                        f"state-mutating {mutation_desc} without synthetic "
                        "isolation or cleanup markers."
                    ),
                    instruction=(
                        f"Keep `{fn.name}` read-only or attach explicit "
                        "synthetic isolation (e.g., `X-Synthetic` header, "
                        "`excluderequests=true`, `dry_run=True`, or `finally:` cleanup)."
                    ),
                    span_start=node.lineno,
                    span_end=getattr(node, "end_lineno", node.lineno),
                )
            )

    if not _function_has_outcome_verdict(fn):
        findings.append(
            Finding(
                severity="ERROR",
                code="OBS06",
                wall="W2-Parity",
                path=f"{rel_path}:{fn.lineno}",
                message=(
                    f"Synthetic/health check `{fn.name}` lacks an explicit "
                    "outcome assertion, raise guard, or status verdict."
                ),
                instruction=(
                    f"Add an explicit `assert`, conditional `raise`, "
                    "`raise_for_status()`, or boolean status comparison in "
                    f"`{fn.name}` so failures trigger alerts."
                ),
                span_start=fn.lineno,
                span_end=getattr(fn, "end_lineno", fn.lineno),
            )
        )


def _audit_manifest_probes_obs05(
    manifest: ObservabilityManifest,
    repo_root: pathlib.Path,
) -> list[Finding]:
    """Validates manifest probes[] definitions, methods, and test coverage (OBS05)."""
    findings: list[Finding] = []
    disp = manifest.display_path

    for idx, entry in enumerate(manifest.probes):
        raw_name = entry.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            findings.append(
                Finding(
                    severity="WARNING",
                    code="OBS05",
                    wall="W5-AgentHarness",
                    path=disp,
                    message=(
                        f"Manifest `probes[{idx}]` is missing a non-empty "
                        "`name` string."
                    ),
                    instruction=(
                        "Declare a non-empty Domain Probe class `name` on "
                        f"every entry in `{disp}`."
                    ),
                )
            )
            continue
        probe_name = raw_name.strip()

        raw_mod = entry.get("module")
        if (
            not isinstance(raw_mod, str)
            or not raw_mod.strip()
            or not raw_mod.strip().endswith(".py")
        ):
            findings.append(
                Finding(
                    severity="WARNING",
                    code="OBS05",
                    wall="W5-AgentHarness",
                    path=disp,
                    message=(
                        f"Probe `{probe_name}` has invalid or missing `.py` "
                        "`module` path in manifest."
                    ),
                    instruction=(
                        f"Set `module` for `{probe_name}` in `{disp}` to an "
                        "existing repo-relative POSIX `.py` file path."
                    ),
                )
            )
            mod_path = None
        else:
            mod_path, mod_err = _resolve_repo_relative_path(raw_mod, repo_root)
            if mod_err is not None or mod_path is None:
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="OBS05",
                        wall="W5-AgentHarness",
                        path=disp,
                        message=(
                            f"Probe `{probe_name}` module invalid: {mod_err}."
                        ),
                        instruction=(
                            f"Point `probes[{idx}].module` in `{disp}` to an "
                            "existing Python module inside the repository."
                        ),
                    )
                )
                mod_path = None

        if mod_path is not None:
            mod_rel = mod_path.relative_to(repo_root.resolve()).as_posix()
            mod_tree, _ = _parse_python_file(mod_path, mod_rel)
            classes_by_name = {
                node.name: node
                for node in ast.walk(mod_tree)
                if isinstance(node, ast.ClassDef)
            }
            cls_node = classes_by_name.get(probe_name)
            if cls_node is None:
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="OBS05",
                        wall="W5-AgentHarness",
                        path=disp,
                        message=(
                            f"Probe class `{probe_name}` was not found in "
                            f"module `{raw_mod}`."
                        ),
                        instruction=(
                            f"Define class `{probe_name}` in `{raw_mod}` or "
                            f"update `probes[{idx}]` in `{disp}` to match."
                        ),
                    )
                )
            elif "events" in entry:
                raw_events = entry["events"]
                if not isinstance(raw_events, list) or not all(
                    isinstance(ev, str) and ev.strip() for ev in raw_events
                ):
                    findings.append(
                        Finding(
                            severity="WARNING",
                            code="OBS05",
                            wall="W5-AgentHarness",
                            path=disp,
                            message=(
                                f"Probe `{probe_name}` `events` must be a list "
                                "of non-empty method name strings."
                            ),
                            instruction=(
                                f"Set `events` for `{probe_name}` in `{disp}` "
                                "to a JSON array of Domain Observation method names."
                            ),
                        )
                    )
                else:
                    defined_methods = _collect_class_methods(
                        cls_node, classes_by_name
                    )
                    missing_events = [
                        ev.strip()
                        for ev in raw_events
                        if ev.strip() not in defined_methods
                    ]
                    if missing_events:
                        missing_str = ", ".join(
                            f"`{m}`" for m in missing_events
                        )
                        findings.append(
                            Finding(
                                severity="WARNING",
                                code="OBS05",
                                wall="W5-AgentHarness",
                                path=disp,
                                message=(
                                    f"Probe `{probe_name}` in `{raw_mod}` is "
                                    f"missing declared event method(s): "
                                    f"{missing_str}."
                                ),
                                instruction=(
                                    f"Implement {missing_str} on `{probe_name}` "
                                    f"in `{raw_mod}` or reconcile `events` in "
                                    f"`{disp}`."
                                ),
                            )
                        )

        raw_tests = entry.get("tests")
        if not isinstance(raw_tests, list) or not raw_tests:
            findings.append(
                Finding(
                    severity="WARNING",
                    code="OBS05",
                    wall="W5-AgentHarness",
                    path=disp,
                    message=(
                        f"Probe `{probe_name}` has missing or empty `tests` "
                        "list in manifest."
                    ),
                    instruction=(
                        f"Add one or more existing in-repo test file paths "
                        f"verifying `{probe_name}` under `tests` in `{disp}`."
                    ),
                )
            )
            continue

        for t_entry in raw_tests:
            if not isinstance(t_entry, str) or not t_entry.strip():
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="OBS05",
                        wall="W5-AgentHarness",
                        path=disp,
                        message=(
                            f"Probe `{probe_name}` contains a non-string or "
                            "empty entry in `tests`."
                        ),
                        instruction=(
                            f"Replace invalid `tests` entries for "
                            f"`{probe_name}` with repo-relative test file paths."
                        ),
                    )
                )
                continue
            raw_parts = t_entry.strip().split("::")
            file_part = raw_parts[0]
            selector_parts = raw_parts[1:]
            if selector_parts and (
                len(selector_parts) > 2
                or any(not seg.strip() for seg in selector_parts)
            ):
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="OBS05",
                        wall="W5-AgentHarness",
                        path=disp,
                        message=(
                            f"Probe `{probe_name}` has malformed test selector "
                            f"`{t_entry.strip()}`."
                        ),
                        instruction=(
                            f"Use `path/to/test.py`, `path/to/test.py::func`, "
                            "or `path/to/test.py::Class::method` in "
                            f"`probes[{idx}].tests`."
                        ),
                    )
                )
                continue
            test_path, test_err = _resolve_repo_relative_path(
                file_part, repo_root
            )
            if test_err is not None or test_path is None:
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="OBS05",
                        wall="W5-AgentHarness",
                        path=disp,
                        message=(
                            f"Probe `{probe_name}` test entry invalid: "
                            f"{test_err}."
                        ),
                        instruction=(
                            f"Point `probes[{idx}].tests` in `{disp}` to "
                            "existing test files inside the repository."
                        ),
                    )
                )
                continue
            if test_path.suffix.lower() != ".py":
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="OBS05",
                        wall="W5-AgentHarness",
                        path=disp,
                        message=(
                            f"Probe `{probe_name}` test entry `{file_part}` "
                            "is not a Python (`.py`) file."
                        ),
                        instruction=(
                            f"Point `probes[{idx}].tests` in `{disp}` to "
                            "Python `.py` test files exercising the probe."
                        ),
                    )
                )
                continue
            test_rel = test_path.relative_to(repo_root.resolve()).as_posix()
            test_tree, _ = _parse_python_file(test_path, test_rel)
            if selector_parts:
                sel_err = _validate_test_symbol_selector(
                    selector_parts, test_tree, file_part
                )
                if sel_err is not None:
                    findings.append(
                        Finding(
                            severity="WARNING",
                            code="OBS05",
                            wall="W5-AgentHarness",
                            path=disp,
                            message=(
                                f"Probe `{probe_name}` test selector invalid: "
                                f"{sel_err}."
                            ),
                            instruction=(
                                f"Ensure `{t_entry.strip()}` points to an "
                                "existing test function, class, or method in "
                                f"`{file_part}`."
                            ),
                        )
                    )
                    continue
            refs = _collect_ast_identifiers(test_tree)
            if probe_name not in refs:
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="OBS05",
                        wall="W5-AgentHarness",
                        path=disp,
                        message=(
                            f"Listed test file `{file_part}` does not "
                            f"reference probe `{probe_name}`."
                        ),
                        instruction=(
                            f"Add assertions exercising `{probe_name}` inside "
                            f"`{file_part}` so instrumentation stays tested."
                        ),
                    )
                )

    return findings


def _validate_test_symbol_selector(
    selector_parts: Sequence[str],
    test_tree: ast.Module,
    file_part: str,
) -> str | None:
    """Validates ::func, ::Class, or ::Class::method against a parsed test AST."""
    top_funcs = {
        node.name
        for node in test_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    top_classes = {
        node.name: node
        for node in test_tree.body
        if isinstance(node, ast.ClassDef)
    }
    if len(selector_parts) == 1:
        sym = selector_parts[0].strip()
        if sym not in top_funcs and sym not in top_classes:
            return f"symbol `{sym}` was not found in `{file_part}`"
        return None
    if len(selector_parts) == 2:
        cls_name = selector_parts[0].strip()
        meth_name = selector_parts[1].strip()
        cls_node = top_classes.get(cls_name)
        if cls_node is None:
            return f"class `{cls_name}` was not found in `{file_part}`"
        methods = _collect_class_methods(cls_node, top_classes)
        if meth_name not in methods:
            return (
                f"method `{meth_name}` was not found on class `{cls_name}` "
                f"in `{file_part}`"
            )
        return None
    return f"unsupported selector depth in `{file_part}`"


def _collect_class_methods(
    cls_node: ast.ClassDef,
    classes_by_name: dict[str, ast.ClassDef],
) -> set[str]:
    """Iteratively collects method names on cls_node and same-module bases."""
    seen: set[str] = set()
    methods: set[str] = set()
    stack: list[ast.ClassDef] = [cls_node]
    while stack:
        cur = stack.pop()
        if cur.name in seen:
            continue
        seen.add(cur.name)
        for item in cur.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods.add(item.name)
        for base in cur.bases:
            bname = _dotted_name(base)
            if bname and bname in classes_by_name and bname not in seen:
                stack.append(classes_by_name[bname])
    return methods


def _audit_manifest_synthetic_checks_obs06(
    manifest: ObservabilityManifest,
) -> list[Finding]:
    """Validates manifest synthetic_checks[] safety contracts (OBS06)."""
    findings: list[Finding] = []
    disp = manifest.display_path

    for idx, entry in enumerate(manifest.synthetic_checks):
        raw_name = entry.get("name")
        label = (
            raw_name.strip()
            if isinstance(raw_name, str) and raw_name.strip()
            else f"synthetic_checks[{idx}]"
        )

        timeout_val = entry.get("timeout_seconds")
        if not _is_strict_number(timeout_val) or timeout_val <= 0:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="OBS06",
                    wall="W2-Parity",
                    path=disp,
                    message=(
                        f"Synthetic check `{label}` is missing a finite "
                        "positive `timeout_seconds` value."
                    ),
                    instruction=(
                        f"Set `timeout_seconds` on `{label}` in `{disp}` to a "
                        "strict finite positive number (e.g., 5)."
                    ),
                )
            )

        assertions = entry.get("assertions")
        if (
            not isinstance(assertions, list)
            or not assertions
            or not all(isinstance(a, str) and a.strip() for a in assertions)
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="OBS06",
                    wall="W2-Parity",
                    path=disp,
                    message=(
                        f"Synthetic check `{label}` must declare a non-empty "
                        "`assertions` array of check descriptions."
                    ),
                    instruction=(
                        f"Add one or more non-empty outcome `assertions` on "
                        f"`{label}` in `{disp}` so regressions trigger alerts."
                    ),
                )
            )

        read_only = entry.get("read_only") is True
        has_header = (
            isinstance(entry.get("synthetic_header"), str)
            and bool(entry["synthetic_header"].strip())
        ) or (
            isinstance(entry.get("synthetic_header"), dict)
            and bool(entry["synthetic_header"])
        )
        has_tag = (
            isinstance(entry.get("synthetic_tag"), str)
            and bool(entry["synthetic_tag"].strip())
        )
        has_cleanup = (
            isinstance(entry.get("cleanup_hook"), str)
            and bool(entry["cleanup_hook"].strip())
        )
        if not (read_only or has_header or has_tag or has_cleanup):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="OBS06",
                    wall="W2-Parity",
                    path=disp,
                    message=(
                        f"Synthetic check `{label}` is neither `read_only: true` "
                        "nor isolated via `synthetic_header`, `synthetic_tag`, "
                        "or `cleanup_hook`."
                    ),
                    instruction=(
                        f"Mark `{label}` as `read_only: true` or declare an "
                        "explicit `synthetic_header`, `synthetic_tag`, or "
                        "`cleanup_hook` to isolate synthetic production traffic."
                    ),
                )
            )

    return findings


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
            f"Failed to execute git command: {err}",
            "Ensure `git` is installed and accessible on PATH, or omit --diff-only.",
        ) from err


def _unescape_git_path(raw: str) -> str:
    """Unescapes optional git C-quoted paths (e.g., filenames with quotes/slashes)."""
    s = raw.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        inner = s[1:-1]
        out = bytearray()
        i = 0
        n = len(inner)
        esc_map = {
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
                if nxt in esc_map:
                    out.append(esc_map[nxt])
                    i += 2
                    continue
                if "0" <= nxt <= "7":
                    oct_digits = inner[i + 1 : i + 4]
                    oct_len = 0
                    for d in oct_digits:
                        if "0" <= d <= "7":
                            oct_len += 1
                        else:
                            break
                    out.append(int(oct_digits[:oct_len], 8) & 0xFF)
                    i += 1 + oct_len
                    continue
            out.extend(ch.encode("utf-8"))
            i += 1
        return out.decode("utf-8", errors="replace")
    return s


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
    """Merges git diff maps while preserving full-file (None) precedence."""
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
    """Collects tracked+untracked git diff maps for every audited root."""
    git_roots: list[pathlib.Path] = []
    seen_git_roots: set[pathlib.Path] = set()

    for root in roots:
        probe = root if root.is_dir() else root.parent
        top_proc = _run_git(probe, ["rev-parse", "--show-toplevel"])
        if top_proc.returncode != 0 or not top_proc.stdout.strip():
            raise FatalCliError(
                "NOT_A_GIT_REPO",
                (
                    "`--diff-only` requires a git repository "
                    f"(not found for {root.name})."
                ),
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
            for raw_rel in untracked_proc.stdout.splitlines():
                rel = _unescape_git_path(raw_rel)
                if not rel:
                    continue
                fp = (groot / rel).resolve()
                if fp.is_file():
                    combined[fp] = None

    return combined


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
                "Pass one or more comma-separated file paths within the "
                "audited root(s), or omit --changed-files."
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
                (
                    "Ensure every path in --changed-files exists within the "
                    "audited root(s)."
                ),
            )

        if not any(_is_within_root(matched, root) for root in roots):
            raise FatalCliError(
                "INVALID_CHANGED_FILES",
                f"Changed file {item!r} resolves outside audited root scope.",
                (
                    "Restrict --changed-files entries strictly to files "
                    "inside the audited target root(s)."
                ),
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
    """Parses CLI options with JSON-aware error reporting."""
    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Read-only AST and manifest gate for domain-oriented "
            "observability (OBS01-OBS06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Target Python file, source directory, or repository root to audit.",
    )
    parser.add_argument(
        "--manifest",
        help=(
            "Optional path to observability.json (auto-discovered at "
            "<path>/observability.json when omitted)."
        ),
    )
    parser.add_argument(
        "--tests",
        "--tests-dir",
        dest="tests",
        metavar="PATH",
        help=(
            "Optional test file or directory for OBS05 concrete Domain Probe "
            "coverage lookup (auto-discovers test files under <path> when omitted)."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope AST rules (OBS01-OBS06) to changed files/lines while "
            "keeping manifest checks (OBS05/OBS06) manifest-wide."
        ),
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        help="Comma-separated changed file paths within the audited root(s).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (OBS02, OBS05) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def _resolve_explicit_manifest(
    raw_manifest: str,
    target: pathlib.Path,
    repo_root: pathlib.Path,
) -> pathlib.Path:
    """Resolves explicit --manifest path, preferring target before CWD."""
    cand = pathlib.Path(raw_manifest)
    if not cand.is_absolute() and target.is_dir():
        target_cand = target / cand
        if target_cand.exists() or target_cand.is_symlink():
            cand = target_cand

    if not cand.exists() and not cand.is_symlink():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"`--manifest` path does not exist: {raw_manifest}",
            "Pass an existing observability.json file path to --manifest.",
        )

    if _has_escaping_symlink(cand, repo_root):
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"`--manifest` symlink {raw_manifest!r} escapes the audited root.",
            "Keep observability.json strictly inside the audited repository.",
        )

    try:
        resolved = cand.resolve(strict=True)
    except OSError as err:
        raise FatalCliError(
            "INVALID_PATH",
            f"`--manifest` path {raw_manifest!r} is unreadable: {err}",
            "Replace broken symlinks or pass a readable JSON manifest file.",
        ) from err

    if not resolved.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"`--manifest` path {raw_manifest!r} is not a regular file.",
            "Pass a regular observability.json file path to --manifest.",
        )
    return resolved


def _resolve_explicit_tests(
    raw_tests: str,
    target: pathlib.Path,
    repo_root: pathlib.Path,
) -> pathlib.Path:
    """Resolves explicit --tests path, preferring target/repo_root before CWD."""
    cand = pathlib.Path(raw_tests)
    if not cand.is_absolute():
        bases: list[pathlib.Path] = []
        if target.is_dir():
            bases.append(target)
        if repo_root.is_dir() and repo_root not in bases:
            bases.append(repo_root)
        for base in bases:
            alt = base / cand
            if alt.exists() or alt.is_symlink():
                cand = alt
                break

    if not cand.exists() and not cand.is_symlink():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"`--tests` path does not exist: {raw_tests}",
            "Pass an existing test file or test directory path to --tests.",
        )

    if _has_escaping_symlink(cand, repo_root):
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"`--tests` symlink {raw_tests!r} escapes the audited root.",
            "Keep test paths strictly inside the audited repository.",
        )

    try:
        resolved = cand.resolve(strict=True)
    except OSError as err:
        raise FatalCliError(
            "INVALID_PATH",
            f"`--tests` path {raw_tests!r} is unreadable: {err}",
            "Pass a readable test file or directory path to --tests.",
        ) from err

    if not (resolved.is_dir() or resolved.is_file()):
        raise FatalCliError(
            "INVALID_PATH",
            f"`--tests` path {raw_tests!r} must be a file or directory.",
            "Pass an existing Python test file or directory to --tests.",
        )
    return resolved


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits observability manifests and Python modules against OBS01-OBS06.

    Args:
        args: The parsed command-line options namespace specifying the target
            path, optional manifest and test paths, diff scope, and strictness
            flags.

    Returns:
        A tuple of `(exit_code, report)` where `exit_code` is 0 when no errors
        are found or 1 otherwise, and `report` is the structured audit summary
        dictionary.

    Raises:
        FatalCliError: If the target path, manifest, test suite path, git diff
            state, or Python source file is missing, unreadable, or invalid.
        RecursionError: If a Python source file exceeds the AST parser nesting
            limit.
    """
    target_raw = pathlib.Path(args.path)
    if not target_raw.exists() and not target_raw.is_symlink():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing Python file, directory, or repository root.",
        )
    try:
        target = target_raw.resolve(strict=True)
    except OSError as err:
        raise FatalCliError(
            "INVALID_PATH",
            f"Target path is unreadable: {args.path} ({err})",
            "Fix broken symlinks or pass a readable file or directory.",
        ) from err

    repo_root = target if target.is_dir() else target.parent

    # Load explicit or auto-discovered observability.json manifest.
    manifest: ObservabilityManifest | None = None
    if args.manifest is not None:
        manifest_resolved = _resolve_explicit_manifest(
            args.manifest, target, repo_root
        )
        if target.is_relative_to(manifest_resolved.parent):
            repo_root = manifest_resolved.parent
        manifest_disp = _display_path_for(
            manifest_resolved, target, repo_root, args.path
        )
        manifest = _load_manifest(manifest_resolved, manifest_disp)
    elif target.is_dir():
        auto_manifest = target / DEFAULT_MANIFEST_NAME
        if auto_manifest.exists() or auto_manifest.is_symlink():
            if _has_escaping_symlink(auto_manifest, target):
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
            try:
                auto_res = auto_manifest.resolve(strict=True)
            except OSError as err:
                raise FatalCliError(
                    "INVALID_PATH",
                    f"Auto-discovered {DEFAULT_MANIFEST_NAME} is unreadable: {err}",
                    f"Fix or remove the broken {DEFAULT_MANIFEST_NAME} symlink.",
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
                    f"Ensure {DEFAULT_MANIFEST_NAME} is a regular UTF-8 JSON file.",
                )
            manifest = _load_manifest(auto_res, DEFAULT_MANIFEST_NAME)

    # Resolve optional explicit --tests path.
    tests_root: pathlib.Path | None = None
    if args.tests is not None:
        tests_root = _resolve_explicit_tests(args.tests, target, repo_root)

    audited_roots = [target] + ([tests_root] if tests_root is not None else [])

    # Discover full test suite for OBS05 (always full-suite even under --diff-only).
    discovered_tests: list[pathlib.Path] = []
    if tests_root is not None:
        if tests_root.is_file():
            discovered_tests = [tests_root]
        else:
            discovered_tests = _discover_files(
                tests_root, predicate=_is_test_filename
            )
            if not discovered_tests:
                discovered_tests = _discover_files(
                    tests_root,
                    predicate=lambda p: p.name.endswith(".py")
                    and p.name != "__init__.py",
                )
    elif manifest is not None and repo_root.is_dir():
        discovered_tests = _discover_files(
            repo_root,
            predicate=lambda p: _is_test_path(p, repo_root)
            and p.name.endswith(".py"),
        )
    elif target.is_dir():
        discovered_tests = _discover_files(
            target,
            predicate=lambda p: _is_test_path(p, target)
            and p.name.endswith(".py"),
        )

    test_refs: set[str] | None = None
    if tests_root is not None or discovered_tests:
        test_refs = set()
        for tfp in discovered_tests:
            trel = _display_path_for(
                tfp, target, repo_root, args.path, tests_root
            )
            ttree, _ = _parse_python_file(tfp, trel)
            test_refs.update(_collect_ast_identifiers(ttree))

    # Discover non-test Python source files under target.
    all_source_py = _discover_files(
        target,
        predicate=lambda p: p.name.endswith(".py")
        and not _is_test_path(p, target),
    )

    # Resolve diff map when --diff-only or --changed-files is active.
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_seen: set[str] = set()
    all_findings: list[Finding] = []

    # 1. Manifest-wide rules (OBS05 probes[], OBS06 synthetic_checks[]).
    if manifest is not None:
        checked_seen.add(manifest.display_path)
        all_findings.extend(_audit_manifest_probes_obs05(manifest, repo_root))
        all_findings.extend(_audit_manifest_synthetic_checks_obs06(manifest))

    # 2. Source AST rules (OBS01-OBS06, diff-scoped under --diff-only).
    for fp in all_source_py:
        if diff_map is not None and fp not in diff_map:
            continue
        rel = _display_path_for(fp, target, repo_root, args.path, tests_root)
        checked_seen.add(rel)
        tree, _lines = _parse_python_file(fp, rel)
        classify_parts = _classification_parts_for(
            fp, target, repo_root, args.path, manifest
        )
        file_findings = _audit_source_module(
            tree, rel, classify_parts, manifest, test_refs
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
        "checked_files": sorted(checked_seen),
        "findings": [f.to_dict() for f in final_findings],
    }
    return (0 if passed else 1), report


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the domain-observability audit from command-line arguments.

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
            f"Python AST nesting exceeded parser safety limit: {err}",
            "Simplify deeply nested Python expressions or statements before re-running.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
