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
"""Audits Python test suites, declarative test-data tables, and shell modules against rules TAD01 through TAD06.

Enforces tests-as-data integrity, anti-green-fake assertion discipline,
verification-shape balance, and Humble Object shell separation:
  TAD01  Assertion-free test function (zero reachable behavioral assertions)
  TAD02  Tautological/constant-true assertions or failure-swallowing except
  TAD03  Unticketed/unjustified skip/xfail or disabled test body
  TAD04  Invalid declarative test-data table (*.cases.json / parametrize)
  TAD05  Inverted test pyramid / excessive broad-stack E2E ratio
  TAD06  Logic-heavy non-Humble shell mixing branching with direct I/O

Typical usage example:

    python3 -B scripts/audit_test_architecture.py tests/ --src src/ --strict --json
    python3 -B scripts/audit_test_architecture.py . --manifest test_shape.json --json
    python3 -B scripts/audit_test_architecture.py tests/ --src src/ --diff-only --strict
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

TOOL_NAME = "audit_test_architecture"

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

DEFAULT_MAX_E2E_RATIO = 0.25
DEFAULT_MAX_SHELL_COMPLEXITY = 6
MIN_TREE_TESTS_FOR_TAD05 = 4
MIN_SKIP_DESC_CHARS = 10

CASE_INPUT_KEYS: tuple[str, ...] = ("input", "inputs", "given")
CASE_EXPECTED_KEYS: tuple[str, ...] = (
    "expected",
    "expected_error",
    "expect",
    "then",
)

HELPER_ASSERT_PREFIXES: tuple[str, ...] = (
    "assert_",
    "_assert",
    "verify_",
    "_verify",
    "check_",
    "_check",
)

SHELL_STEM_TOKENS: frozenset[str] = frozenset({
    "cli",
    "view",
    "views",
    "handler",
    "handlers",
    "route",
    "routes",
    "ui",
    "app",
    "server",
    "main",
    "controller",
    "controllers",
    "endpoint",
    "endpoints",
})

SHELL_DIR_TOKENS: frozenset[str] = frozenset({
    "cli",
    "view",
    "views",
    "handler",
    "handlers",
    "route",
    "routes",
    "ui",
    "controller",
    "controllers",
    "endpoint",
    "endpoints",
})

SHELL_DECORATOR_RECEIVERS: frozenset[str] = frozenset({
    "app",
    "router",
    "bp",
    "blueprint",
    "api",
})

SHELL_ROUTE_METHODS: frozenset[str] = frozenset({
    "route",
    "api_route",
    "get",
    "post",
    "put",
    "delete",
    "patch",
    "head",
    "options",
    "websocket",
    "command",
})

DIRECT_IO_BUILTINS: frozenset[str] = frozenset({
    "input",
    "print",
    "open",
})

DIRECT_IO_MODULES: frozenset[str] = frozenset({
    "requests",
    "httpx",
    "subprocess",
})

DIRECT_IO_CALLS: frozenset[str] = frozenset({
    "sys.stdout.write",
    "sys.stderr.write",
    "sys.stdin.read",
    "sys.stdin.readline",
    "sqlite3.connect",
    "psycopg2.connect",
    "os.system",
    "os.popen",
    "urllib.request.urlopen",
})

DIRECT_IO_METHODS: frozenset[str] = frozenset({
    "execute",
    "executemany",
    "executescript",
    "read_text",
    "write_text",
    "read_bytes",
    "write_bytes",
})

UNITTEST_EQUALITY_ASSERTS: frozenset[str] = frozenset({
    "assertEqual",
    "assertEquals",
    "assertIs",
    "assertListEqual",
    "assertDictEqual",
    "assertSetEqual",
    "assertTupleEqual",
    "assertMultiLineEqual",
    "assertSequenceEqual",
    "assertCountEqual",
})

UNITTEST_INEQUALITY_ASSERTS: frozenset[str] = frozenset({
    "assertNotEqual",
    "assertNotEquals",
    "assertIsNot",
})

BROAD_EXCEPTION_NAMES: frozenset[str] = frozenset({
    "Exception",
    "BaseException",
    "AssertionError",
    "builtins.Exception",
    "builtins.BaseException",
    "builtins.AssertionError",
})

SKIP_DECORATOR_TARGETS: frozenset[str] = frozenset({
    "unittest.skip",
    "unittest.skipIf",
    "unittest.skipUnless",
    "unittest.case.skip",
    "unittest.case.skipIf",
    "unittest.case.skipUnless",
    "pytest.mark.skip",
    "pytest.mark.skipif",
    "pytest.mark.xfail",
})

INLINE_SKIP_CALLS: frozenset[str] = frozenset({
    "pytest.skip",
    "pytest.xfail",
})

PYTEST_ASSERTION_CALLS: frozenset[str] = frozenset({
    "pytest.raises",
    "pytest.warns",
    "pytest.deprecated_call",
    "pytest.fail",
})

DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
TOKEN_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)|[0-9]+")
TICKET_REF_RE = re.compile(
    r"(?:\b[A-Z]{2,10}-\d+\b|#\d+\b|(?i:\b(?:issue|ticket)[-_ ]?\d+\b))"
)
E2E_STEM_RE = re.compile(r"(?:^|_)e2e(?:_|$)", re.IGNORECASE)
ALLOW_HUMBLE_RE = re.compile(r"#\s*tad:\s*allow-humble\s*--\s*(\S.*)")


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic test-architecture finding.

    Attributes:
        severity: The finding severity, either `"ERROR"` or `"WARNING"`.
        code: The rule identifier, such as `"TAD01"`.
        wall: The governance wall category for the rule.
        path: The portable relative POSIX path of the audited file.
        message: The human-readable description of the violation.
        instruction: The actionable remediation guidance for resolving the
            finding.
        span_start: Optional. The 1-based starting line number of the audited
            AST node, or `None` for file-wide findings.
        span_end: Optional. The 1-based ending line number of the audited AST
            node, or `None` for file-wide findings.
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
        """Converts the finding into a JSON-serializable dictionary.

        Returns:
            A dictionary containing `severity`, `code`, `wall`, `path`,
            `message`, and `instruction`.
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
class ShapeManifest:
    """Holds parsed and validated configuration from a `test_shape.json` manifest.

    Attributes:
        path: The resolved filesystem path to the manifest file.
        display_path: The portable relative POSIX display path for reporting.
        unit: The declared number of unit tests.
        subcutaneous: The declared number of subcutaneous tests.
        integration: The declared number of integration tests.
        e2e: The declared number of end-to-end tests.
        max_e2e_ratio: The maximum allowed ratio of end-to-end tests to total
            tests, from 0.0 to 1.0.
        max_shell_complexity: The maximum allowed cyclomatic complexity for
            non-exempt shell functions with direct I/O.
        exempt_patterns: A tuple of compiled regex patterns matching relative
            POSIX paths exempt from audit rules.
    """

    path: pathlib.Path
    display_path: str
    unit: int
    subcutaneous: int
    integration: int
    e2e: int
    max_e2e_ratio: float
    max_shell_complexity: int
    exempt_patterns: tuple[re.Pattern[str], ...]


class FatalCliError(Exception):
    """Represents a fail-closed CLI error that exits with status code 2.

    Attributes:
        code: The machine-readable error code, such as `"PATH_NOT_FOUND"`.
        message: The human-readable error message.
        instruction: The actionable remediation guidance for the caller.
    """

    def __init__(self, code: str, message: str, instruction: str) -> None:
        """Creates a fatal CLI error with a machine-readable code and remediation guidance.

        Args:
            code: The machine-readable error code.
            message: The human-readable error description.
            instruction: The actionable remediation instruction for the caller.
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
    """Returns True for int values while excluding bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> bool:
    """Returns True for finite int/float values while excluding bool."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _compile_glob(pattern: str) -> re.Pattern[str]:
    """Compiles a portable POSIX glob supporting **, *, and ?."""
    norm = pattern.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    out: list[str] = ["^"]
    idx = 0
    length = len(norm)
    while idx < length:
        ch = norm[idx]
        if ch == "*":
            if idx + 1 < length and norm[idx + 1] == "*":
                if idx + 2 < length and norm[idx + 2] == "/":
                    out.append("(?:.*/)?")
                    idx += 3
                    continue
                out.append(".*")
                idx += 2
                continue
            out.append("[^/]*")
            idx += 1
        elif ch == "?":
            out.append("[^/]")
            idx += 1
        else:
            out.append(re.escape(ch))
            idx += 1
    out.append("$")
    return re.compile("".join(out))


def _matches_exempt(
    rel_posix: str,
    exempt_patterns: Sequence[re.Pattern[str]],
) -> bool:
    """Returns True if a portable POSIX path matches any exempt glob."""
    if not exempt_patterns:
        return False
    norm = rel_posix.lstrip("./")
    return any(pat.match(norm) for pat in exempt_patterns)


def _split_tokens(identifier: str) -> set[str]:
    """Splits snake_case, kebab-case, or CamelCase into lowercase tokens."""
    tokens: set[str] = set()
    for part in re.split(r"[_.-]+", identifier):
        if not part:
            continue
        found = TOKEN_SPLIT_RE.findall(part)
        if found:
            tokens.update(tok.lower() for tok in found)
        else:
            tokens.add(part.lower())
    return tokens


def _is_test_file(path: pathlib.Path) -> bool:
    """Returns True if filename follows Python test-module conventions."""
    name = path.name
    return name.endswith(".py") and (
        name.startswith("test_") or name.endswith("_test.py")
    )


def _is_cases_json(path: pathlib.Path) -> bool:
    """Returns True if filename is a declarative *.cases.json test table."""
    return path.name.endswith(".cases.json")


def _has_skip_dir_component(rel_parts: Sequence[str]) -> bool:
    """Returns True if any directory component is in SKIP_DIRS."""
    return any(part in SKIP_DIRS for part in rel_parts[:-1])


def _display_path_for(
    fp: pathlib.Path,
    target: pathlib.Path,
    src_root: pathlib.Path | None = None,
) -> str:
    """Computes a portable relative POSIX path without leaking host dirs."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
    elif resolved.is_relative_to(target_res):
        return resolved.relative_to(target_res).as_posix()

    if src_root is not None:
        src_res = src_root.resolve()
        if src_res.is_file():
            if resolved == src_res:
                return resolved.name
        elif resolved.is_relative_to(src_res):
            rel = resolved.relative_to(src_res).as_posix()
            return f"{src_res.name}/{rel}"
    return resolved.name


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


def _load_json_strict(path: pathlib.Path, label: str) -> Any:
    """Reads and parses strict RFC-8259 JSON, failing closed with exit 2."""
    if not path.exists():
        raise FatalCliError(
            "MISSING_PATH",
            f"{label} path does not exist: {path.name}",
            f"Pass an existing readable UTF-8 JSON file for {label}.",
        )
    if not path.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"{label} path is not a regular file: {path.name}",
            f"Pass a valid JSON file path for {label}.",
        )
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to read {label} as UTF-8 ({path.name}): {err}",
            f"Ensure {path.name} is a valid UTF-8 encoded JSON file.",
        ) from err
    try:
        return json.loads(raw, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "INVALID_JSON",
            f"Invalid JSON in {label} ({path.name}): {err}",
            f"Fix JSON syntax or non-finite numbers in {path.name} and retry.",
        ) from err


def _load_shape_manifest(
    path: pathlib.Path,
    display_path: str,
) -> ShapeManifest:
    """Loads and validates test_shape.json, raising exit 2 on corruption."""
    data = _load_json_strict(path, "test_shape manifest")
    if not isinstance(data, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} root must be a JSON object.",
            "Define test_shape.json as a JSON object with layer counts.",
        )

    counts: dict[str, int] = {}
    for key in ("unit", "subcutaneous", "integration", "e2e"):
        raw_val = data.get(key, 0)
        if not _is_strict_int(raw_val) or raw_val < 0:
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Manifest {display_path} field `{key}` must be a "
                    f"non-negative integer (got {raw_val!r})."
                ),
                f"Set `{key}` to a non-negative integer count in test_shape.json.",
            )
        counts[key] = int(raw_val)

    raw_ratio = data.get("max_e2e_ratio", DEFAULT_MAX_E2E_RATIO)
    if not _is_strict_number(raw_ratio) or not (0.0 <= float(raw_ratio) <= 1.0):
        raise FatalCliError(
            "INVALID_MANIFEST",
            (
                f"Manifest {display_path} field `max_e2e_ratio` must be a "
                f"finite number in [0.0, 1.0] (got {raw_ratio!r})."
            ),
            "Set `max_e2e_ratio` to a number between 0.0 and 1.0 (default 0.25).",
        )

    raw_complexity = data.get(
        "max_shell_complexity", DEFAULT_MAX_SHELL_COMPLEXITY
    )
    if not _is_strict_int(raw_complexity) or raw_complexity < 1:
        raise FatalCliError(
            "INVALID_MANIFEST",
            (
                f"Manifest {display_path} field `max_shell_complexity` must be "
                f"an integer >= 1 (got {raw_complexity!r})."
            ),
            "Set `max_shell_complexity` to a positive integer (default 6).",
        )

    raw_exempt = data.get("exempt_paths", [])
    if not isinstance(raw_exempt, list) or not all(
        isinstance(item, str) for item in raw_exempt
    ):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} field `exempt_paths` must be a list of strings.",
            "Set `exempt_paths` to a JSON array of POSIX glob strings.",
        )

    patterns = tuple(_compile_glob(pat) for pat in raw_exempt if pat.strip())
    return ShapeManifest(
        path=path.resolve(),
        display_path=display_path,
        unit=counts["unit"],
        subcutaneous=counts["subcutaneous"],
        integration=counts["integration"],
        e2e=counts["e2e"],
        max_e2e_ratio=float(raw_ratio),
        max_shell_complexity=int(raw_complexity),
        exempt_patterns=patterns,
    )


def _audit_cases_json(
    path: pathlib.Path,
    rel_path: str,
) -> list[Finding]:
    """Validates a declarative *.cases.json test-data table (TAD04)."""
    data = _load_json_strict(path, f"cases table {rel_path}")
    findings: list[Finding] = []
    instruction = (
        "Ensure the declarative *.cases.json table has a non-empty list of "
        "case objects with unique non-empty id/name, input/inputs/given, and "
        "expected/expected_error/expect/then keys."
    )

    if isinstance(data, list):
        cases = data
    elif isinstance(data, dict):
        if "cases" not in data:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD04",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Test-data table {rel_path} is missing required "
                        "`cases` list."
                    ),
                    instruction=instruction,
                )
            )
            return findings
        raw_cases = data["cases"]
        if not isinstance(raw_cases, list):
            raise FatalCliError(
                "INVALID_CASES_SCHEMA",
                (
                    f"Test-data table {rel_path} field `cases` must be a "
                    f"JSON array (got {type(raw_cases).__name__})."
                ),
                "Define `cases` as a JSON array of test-case objects.",
            )
        cases = raw_cases
    else:
        raise FatalCliError(
            "INVALID_CASES_SCHEMA",
            (
                f"Test-data table {rel_path} root must be a JSON array or "
                f"object with `cases` (got {type(data).__name__})."
            ),
            "Wrap declarative test cases in a JSON array or `{\"cases\": [...]}`.",
        )

    if not cases:
        findings.append(
            Finding(
                severity="ERROR",
                code="TAD04",
                wall="W1-Contract",
                path=rel_path,
                message=f"Test-data table {rel_path} contains zero test cases.",
                instruction=instruction,
            )
        )
        return findings

    seen_ids: dict[str, int] = {}
    for idx, entry in enumerate(cases):
        if not isinstance(entry, dict):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD04",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Case index {idx} in {rel_path} must be a JSON object "
                        f"(got {type(entry).__name__})."
                    ),
                    instruction=instruction,
                )
            )
            continue

        raw_id = entry["id"] if "id" in entry else entry.get("name")
        if not isinstance(raw_id, str) or not raw_id.strip():
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD04",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Case index {idx} in {rel_path} is missing a "
                        "non-empty string `id` (or `name`)."
                    ),
                    instruction=instruction,
                )
            )
            case_label = f"index {idx}"
        else:
            case_id = raw_id.strip()
            case_label = f"'{case_id}'"
            if case_id in seen_ids:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="TAD04",
                        wall="W1-Contract",
                        path=rel_path,
                        message=(
                            f"Duplicate case id {case_label} at index {idx} "
                            f"(first seen at index {seen_ids[case_id]})."
                        ),
                        instruction=instruction,
                    )
                )
            else:
                seen_ids[case_id] = idx

        # Key-presence checks only (valid falsy values 0, False, "", None, [], {} pass).
        if not any(key in entry for key in CASE_INPUT_KEYS):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD04",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Case {case_label} in {rel_path} is missing required "
                        "input key (`input`, `inputs`, or `given`)."
                    ),
                    instruction=instruction,
                )
            )
        if not any(key in entry for key in CASE_EXPECTED_KEYS):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD04",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Case {case_label} in {rel_path} is missing required "
                        "expectation key (`expected`, `expected_error`, "
                        "`expect`, or `then`)."
                    ),
                    instruction=instruction,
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
    """Collects top-level import aliases from a sequence of statements."""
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
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return aliases


def _collect_target_names(target: ast.expr, out: set[str]) -> None:
    """Collects bare ast.Name identifiers bound by an assignment target."""
    stack: list[ast.expr] = [target]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            out.add(cur.id)
        elif isinstance(cur, (ast.Tuple, ast.List)):
            stack.extend(reversed(cur.elts))
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)


def _collect_local_bindings(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> set[str]:
    """Collects local parameter/variable names inside a function (iterative)."""
    bound: set[str] = set()
    args = func.args
    for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
        bound.add(arg.arg)
    if args.vararg:
        bound.add(args.vararg.arg)
    if args.kwarg:
        bound.add(args.kwarg.arg)

    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            bound.add(cur.name)
            continue
        if isinstance(cur, ast.Assign):
            for tgt in cur.targets:
                _collect_target_names(tgt, bound)
        elif isinstance(cur, ast.AnnAssign):
            if cur.value is not None:
                _collect_target_names(cur.target, bound)
        elif isinstance(cur, (ast.For, ast.AsyncFor)):
            _collect_target_names(cur.target, bound)
        elif isinstance(cur, (ast.With, ast.AsyncWith)):
            for item in cur.items:
                if item.optional_vars is not None:
                    _collect_target_names(item.optional_vars, bound)
        elif isinstance(cur, ast.ExceptHandler):
            if cur.name:
                bound.add(cur.name)
        elif isinstance(cur, ast.NamedExpr):
            bound.add(cur.target.id)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return bound


def _resolve_dotted(
    expr: ast.expr,
    aliases: dict[str, str],
) -> str | None:
    """Resolves a dotted attribute chain against active import aliases."""
    parts = _attr_chain(expr)
    if not parts:
        return None
    head = parts[0]
    resolved_head = aliases.get(head)
    if resolved_head is None:
        return ".".join(parts)
    return ".".join([resolved_head, *parts[1:]])


def _contains_ast_call(expr: ast.AST) -> bool:
    """Returns True if expr contains any ast.Call node (iterative)."""
    stack: list[ast.AST] = [expr]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Call):
            return True
        stack.extend(ast.iter_child_nodes(cur))
    return False


_UNSET = object()


def _try_eval_const(expr: ast.expr) -> Any:
    """Safely evaluates pure literal AST expressions without eval() (iterative)."""
    # Bottom-up evaluation using an explicit stack of (node, expanded).
    stack: list[tuple[ast.AST, bool]] = [(expr, False)]
    results: dict[int, Any] = {}

    while stack:
        node, expanded = stack.pop()
        nid = id(node)
        if isinstance(node, ast.Constant):
            results[nid] = node.value
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(
            node.op, (ast.UAdd, ast.USub, ast.Not)
        ):
            if not expanded:
                stack.append((node, True))
                stack.append((node.operand, False))
                continue
            val = results.get(id(node.operand), _UNSET)
            if val is _UNSET:
                return _UNSET
            if isinstance(node.op, ast.Not):
                results[nid] = not bool(val)
            elif isinstance(val, (int, float)) and not isinstance(val, bool):
                results[nid] = +val if isinstance(node.op, ast.UAdd) else -val
            else:
                return _UNSET
            continue
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            if not expanded:
                stack.append((node, True))
                for elt in reversed(node.elts):
                    stack.append((elt, False))
                continue
            vals: list[Any] = []
            for elt in node.elts:
                ev = results.get(id(elt), _UNSET)
                if ev is _UNSET:
                    return _UNSET
                vals.append(ev)
            if isinstance(node, ast.Tuple):
                results[nid] = tuple(vals)
            elif isinstance(node, ast.List):
                results[nid] = vals
            else:
                try:
                    results[nid] = frozenset(vals)
                except TypeError:
                    return _UNSET
            continue
        if isinstance(node, ast.Dict):
            if any(k is None for k in node.keys):
                return _UNSET
            if not expanded:
                stack.append((node, True))
                for k, v in reversed(list(zip(node.keys, node.values))):
                    assert k is not None
                    stack.append((v, False))
                    stack.append((k, False))
                continue
            out_dict: dict[Any, Any] = {}
            for k, v in zip(node.keys, node.values):
                assert k is not None
                kv = results.get(id(k), _UNSET)
                vv = results.get(id(v), _UNSET)
                if kv is _UNSET or vv is _UNSET:
                    return _UNSET
                try:
                    out_dict[kv] = vv
                except TypeError:
                    return _UNSET
            results[nid] = out_dict
            continue
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult)
        ):
            if not expanded:
                stack.append((node, True))
                stack.append((node.right, False))
                stack.append((node.left, False))
                continue
            lv = results.get(id(node.left), _UNSET)
            rv = results.get(id(node.right), _UNSET)
            if lv is _UNSET or rv is _UNSET:
                return _UNSET
            if (
                isinstance(node.op, ast.Add)
                and isinstance(lv, str)
                and isinstance(rv, str)
            ):
                results[nid] = lv + rv
            elif (
                isinstance(lv, (int, float))
                and not isinstance(lv, bool)
                and isinstance(rv, (int, float))
                and not isinstance(rv, bool)
            ):
                if isinstance(node.op, ast.Add):
                    results[nid] = lv + rv
                elif isinstance(node.op, ast.Sub):
                    results[nid] = lv - rv
                else:
                    results[nid] = lv * rv
            else:
                return _UNSET
            continue
        return _UNSET

    return results.get(id(expr), _UNSET)


def _canonicalize_const(value: Any) -> Any:
    """Produces a hashable, type-tagged key so 0 != False and 1 != True."""
    out_slots: list[Any] = [None]
    work: list[tuple[int, Any, bool, list[int]]] = [(0, value, False, [])]

    while work:
        slot, cur, expanded, child_slots = work.pop()
        if isinstance(cur, (bool, int, float, str, bytes)) or cur is None:
            out_slots[slot] = (type(cur).__name__, cur)
        elif isinstance(cur, (tuple, list)):
            if not expanded:
                cslots: list[int] = []
                for _ in cur:
                    cslots.append(len(out_slots))
                    out_slots.append(None)
                work.append((slot, cur, True, cslots))
                for cslot, item in reversed(list(zip(cslots, cur))):
                    work.append((cslot, item, False, []))
            else:
                out_slots[slot] = (
                    type(cur).__name__,
                    tuple(out_slots[cs] for cs in child_slots),
                )
        elif isinstance(cur, (set, frozenset)):
            if not expanded:
                items = list(cur)
                cslots = []
                for _ in items:
                    cslots.append(len(out_slots))
                    out_slots.append(None)
                work.append((slot, items, True, cslots))
                for cslot, item in reversed(list(zip(cslots, items))):
                    work.append((cslot, item, False, []))
            else:
                out_slots[slot] = (
                    "set",
                    frozenset(out_slots[cs] for cs in child_slots),
                )
        elif isinstance(cur, dict):
            if not expanded:
                pairs = list(cur.items())
                cslots = []
                for _ in pairs:
                    cslots.append(len(out_slots))
                    out_slots.append(None)
                    cslots.append(len(out_slots))
                    out_slots.append(None)
                work.append((slot, cur, True, cslots))
                for idx in range(len(pairs) - 1, -1, -1):
                    k, v = pairs[idx]
                    work.append((cslots[2 * idx + 1], v, False, []))
                    work.append((cslots[2 * idx], k, False, []))
            else:
                items_key = frozenset(
                    (out_slots[child_slots[i]], out_slots[child_slots[i + 1]])
                    for i in range(0, len(child_slots), 2)
                )
                out_slots[slot] = ("dict", items_key)
        else:
            return _UNSET

    return out_slots[0]


def _const_bool_value(expr: ast.expr) -> bool | None:
    """Determines compile-time boolean truthiness if constant, else None."""
    # Iterative bottom-up evaluation to stay RecursionError-safe.
    out_slots: list[bool | None] = [None]
    work: list[tuple[int, ast.expr, bool, list[int]]] = [(0, expr, False, [])]

    while work:
        slot, node, expanded, child_slots = work.pop()
        if isinstance(node, ast.Constant):
            out_slots[slot] = bool(node.value)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            if not expanded:
                cslot = len(out_slots)
                out_slots.append(None)
                work.append((slot, node, True, [cslot]))
                work.append((cslot, node.operand, False, []))
            else:
                inner = out_slots[child_slots[0]]
                out_slots[slot] = (not inner) if inner is not None else None
        elif isinstance(node, ast.UnaryOp) and isinstance(
            node.op, (ast.UAdd, ast.USub)
        ):
            val = _try_eval_const(node)
            out_slots[slot] = bool(val) if val is not _UNSET else None
        elif isinstance(node, ast.BoolOp):
            if not expanded:
                cslots: list[int] = []
                for _ in node.values:
                    cslots.append(len(out_slots))
                    out_slots.append(None)
                work.append((slot, node, True, cslots))
                for cslot, sub in reversed(list(zip(cslots, node.values))):
                    work.append((cslot, sub, False, []))
            else:
                vals = [out_slots[cs] for cs in child_slots]
                if isinstance(node.op, ast.And):
                    if any(v is False for v in vals):
                        out_slots[slot] = False
                    elif all(v is True for v in vals):
                        out_slots[slot] = True
                    else:
                        out_slots[slot] = None
                else:
                    if any(v is True for v in vals):
                        out_slots[slot] = True
                    elif all(v is False for v in vals):
                        out_slots[slot] = False
                    else:
                        out_slots[slot] = None
        elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            if not node.elts:
                out_slots[slot] = False
            elif any(not isinstance(e, ast.Starred) for e in node.elts):
                # At least one concrete element guarantees truthiness.
                out_slots[slot] = True
            else:
                # Only starred unpackings (*items) may be empty at runtime.
                out_slots[slot] = None
        elif isinstance(node, ast.Dict):
            if not node.keys:
                out_slots[slot] = False
            elif any(k is not None for k in node.keys):
                out_slots[slot] = True
            else:
                out_slots[slot] = None
        elif isinstance(node, ast.Compare):
            out_slots[slot] = _eval_const_compare(node)
        else:
            out_slots[slot] = None

    return out_slots[0]


def _ast_structurally_equal(left: ast.AST, right: ast.AST) -> bool:
    """Compares two AST subtrees structurally using an explicit stack."""
    stack: list[tuple[Any, Any]] = [(left, right)]
    while stack:
        a, b = stack.pop()
        if type(a) is not type(b):
            return False
        if isinstance(a, ast.AST):
            fields = a._fields
            if fields != b._fields:
                return False
            for fname in reversed(fields):
                stack.append((getattr(a, fname), getattr(b, fname)))
        elif isinstance(a, list):
            if len(a) != len(b):
                return False
            for item_a, item_b in reversed(list(zip(a, b))):
                stack.append((item_a, item_b))
        elif a != b:
            return False
    return True


def _eval_const_compare(node: ast.Compare) -> bool | None:
    """Evaluates a comparison if every operand is a pure literal constant."""
    left_val = _try_eval_const(node.left)
    if left_val is _UNSET:
        return None
    cur = left_val
    for op, comp in zip(node.ops, node.comparators):
        right_val = _try_eval_const(comp)
        if right_val is _UNSET:
            return None
        try:
            if isinstance(op, ast.Eq):
                ok = cur == right_val
            elif isinstance(op, ast.NotEq):
                ok = cur != right_val
            elif isinstance(op, ast.Lt):
                ok = cur < right_val
            elif isinstance(op, ast.LtE):
                ok = cur <= right_val
            elif isinstance(op, ast.Gt):
                ok = cur > right_val
            elif isinstance(op, ast.GtE):
                ok = cur >= right_val
            elif isinstance(op, ast.Is):
                ok = cur is right_val
            elif isinstance(op, ast.IsNot):
                ok = cur is not right_val
            elif isinstance(op, ast.In):
                ok = cur in right_val
            elif isinstance(op, ast.NotIn):
                ok = cur not in right_val
            else:
                return None
        except TypeError:
            return None
        if not ok:
            return False
        cur = right_val
    return True


def _is_tautological_compare(node: ast.Compare) -> str | None:
    """Returns reason string if ast.Compare is a constant-true tautology."""
    const_res = _eval_const_compare(node)
    if const_res is True:
        return "constant-true comparison always evaluates to True"

    # Check reflexivity (X == X, X is X, X <= X, X >= X) without ast.Call.
    operands = [node.left, *node.comparators]
    all_reflexive = True
    for op, lhs, rhs in zip(node.ops, operands, operands[1:]):
        if not isinstance(op, (ast.Eq, ast.Is, ast.LtE, ast.GtE)):
            all_reflexive = False
            break
        if _contains_ast_call(lhs) or _contains_ast_call(rhs):
            all_reflexive = False
            break
        if not _ast_structurally_equal(lhs, rhs):
            all_reflexive = False
            break
    if all_reflexive and node.ops:
        return (
            "self-comparing assertion (`X == X` / `X is X`) with zero calls "
            "is tautological"
        )
    return None


def _is_always_non_none_expr(expr: ast.expr) -> bool:
    """Returns True for non-None literals or literal containers."""
    if isinstance(expr, ast.Constant):
        return expr.value is not None
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set, ast.Dict, ast.JoinedStr)):
        return True
    return False


def _node_span(node: ast.AST) -> tuple[int, int]:
    """Returns (start_line, end_line) for an AST node."""
    start = getattr(node, "lineno", 1)
    end = getattr(node, "end_lineno", start) or start
    return start, max(start, end)


def _iter_reachable_nodes_in_stmts(
    stmts: Sequence[ast.stmt],
) -> list[ast.AST]:
    """Collects reachable AST nodes within a block, skipping dead code.

    Skips:
      - Nested FunctionDef / AsyncFunctionDef / ClassDef bodies
      - Statements after an unconditional Return / Raise in the same block
      - Body of constant-false `if False:` / `if 0:` / `while False:` blocks
      - Else branch of constant-true `if True:` blocks
    """
    collected: list[ast.AST] = []
    # Stack entries are ("block", stmts_list) or ("expr", ast_node).
    stack: list[tuple[str, Any]] = [("block", list(stmts))]

    while stack:
        kind, payload = stack.pop()
        if kind == "expr":
            expr_stack: list[ast.AST] = [payload]
            while expr_stack:
                cur = expr_stack.pop()
                if isinstance(
                    cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                ):
                    continue
                collected.append(cur)
                children = list(ast.iter_child_nodes(cur))
                expr_stack.extend(reversed(children))
            continue

        # kind == "block"
        block_stmts: list[ast.stmt] = payload
        # Truncate statements after an unconditional return/raise/break/continue.
        live_stmts: list[ast.stmt] = []
        for stmt in block_stmts:
            live_stmts.append(stmt)
            if isinstance(stmt, (ast.Return, ast.Raise)):
                break
            if isinstance(stmt, ast.If):
                cval = _const_bool_value(stmt.test)
                if cval is True and _block_always_terminates(stmt.body):
                    break
                if cval is False and _block_always_terminates(stmt.orelse):
                    break

        # Push in reverse order so collected preserves source order.
        for stmt in reversed(live_stmts):
            if isinstance(
                stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            if isinstance(stmt, ast.If):
                cval = _const_bool_value(stmt.test)
                if cval is False:
                    stack.append(("block", stmt.orelse))
                elif cval is True:
                    stack.append(("block", stmt.body))
                else:
                    stack.append(("block", stmt.orelse))
                    stack.append(("block", stmt.body))
                    stack.append(("expr", stmt.test))
            elif isinstance(stmt, ast.While):
                cval = _const_bool_value(stmt.test)
                if cval is False:
                    stack.append(("block", stmt.orelse))
                else:
                    stack.append(("block", stmt.orelse))
                    stack.append(("block", stmt.body))
                    stack.append(("expr", stmt.test))
            elif isinstance(stmt, (ast.For, ast.AsyncFor)):
                stack.append(("block", stmt.orelse))
                stack.append(("block", stmt.body))
                stack.append(("expr", stmt.iter))
                stack.append(("expr", stmt.target))
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                stack.append(("block", stmt.body))
                for item in reversed(stmt.items):
                    if item.optional_vars is not None:
                        stack.append(("expr", item.optional_vars))
                    stack.append(("expr", item.context_expr))
            elif isinstance(stmt, ast.Try) or (
                hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar)
            ):
                stack.append(("block", stmt.finalbody))
                stack.append(("block", stmt.orelse))
                for handler in reversed(stmt.handlers):
                    stack.append(("block", handler.body))
                    if handler.type is not None:
                        stack.append(("expr", handler.type))
                    collected.append(handler)
                stack.append(("block", stmt.body))
            elif isinstance(stmt, ast.Match):
                for case in reversed(stmt.cases):
                    stack.append(("block", case.body))
                    if case.guard is not None:
                        stack.append(("expr", case.guard))
                stack.append(("expr", stmt.subject))
            else:
                stack.append(("expr", stmt))

    return collected


def _block_always_terminates(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True if a statement sequence unconditionally returns/raises."""
    cur_blocks: list[Sequence[ast.stmt]] = [stmts]
    while cur_blocks:
        blk = cur_blocks.pop()
        for stmt in blk:
            if isinstance(stmt, (ast.Return, ast.Raise)):
                return True
            if isinstance(stmt, ast.If):
                cval = _const_bool_value(stmt.test)
                if cval is True:
                    cur_blocks.append(stmt.body)
                    break
                if cval is False:
                    cur_blocks.append(stmt.orelse)
                    break
    return False


def _iter_all_nodes_in_func(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[ast.AST]:
    """Iteratively collects all AST nodes inside func (excluding nested defs)."""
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


def _node_is_direct_assertion(
    node: ast.AST,
    aliases: dict[str, str],
) -> bool:
    """Returns True if node is a direct behavioral assertion or raises check."""
    if isinstance(node, ast.Assert):
        return True
    if isinstance(node, ast.Raise) and node.exc is not None:
        if isinstance(node.exc, ast.Call):
            parts = _attr_chain(node.exc.func)
            if parts and parts[-1] == "AssertionError":
                return True
        elif isinstance(node.exc, ast.Name) and node.exc.id == "AssertionError":
            return True
    if isinstance(node, ast.Call):
        resolved = _resolve_dotted(node.func, aliases)
        if resolved in PYTEST_ASSERTION_CALLS:
            return True
        if isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr in ("assertRaises", "assertWarns", "assertLogs", "assertNoLogs"):
                return True
            if attr == "fail":
                return True
            if isinstance(node.func.value, ast.Name) and node.func.value.id in (
                "self",
                "cls",
            ):
                if attr.startswith("assert"):
                    return True
            elif attr.startswith("assert") and len(attr) > 6 and attr[6].isupper():
                # e.g., tc.assertEqual(...)
                return True
        elif isinstance(node.func, ast.Name):
            if node.func.id == "fail":
                return True
    return False


def _call_matches_helper_name(
    call: ast.Call,
    enclosing_class_name: str | None,
    known_classes: set[str] | None = None,
    class_bases: dict[str, list[str]] | None = None,
) -> list[tuple[str, str, str]]:
    """Returns candidate (scope_kind, owner_name, helper_name) tuples.

    scope_kind is 'module' (owner_name == '') or 'class' (owner_name == class).
    Supports module helpers, `self`/`cls` methods, `ClassName.helper(...)`,
    and `super().helper(...)`.
    """
    if isinstance(call.func, ast.Name):
        name = call.func.id
        if name.startswith(HELPER_ASSERT_PREFIXES):
            return [("module", "", name)]
    elif isinstance(call.func, ast.Attribute):
        attr = call.func.attr
        if attr.startswith(HELPER_ASSERT_PREFIXES):
            if isinstance(call.func.value, ast.Name):
                recv = call.func.value.id
                if recv in ("self", "cls") and enclosing_class_name:
                    return [("class", enclosing_class_name, attr)]
                if known_classes and recv in known_classes:
                    return [("class", recv, attr)]
                if enclosing_class_name and recv == enclosing_class_name:
                    return [("class", enclosing_class_name, attr)]
            elif (
                enclosing_class_name
                and class_bases
                and isinstance(call.func.value, ast.Call)
                and isinstance(call.func.value.func, ast.Name)
                and call.func.value.func.id == "super"
            ):
                return [
                    ("class", bname, attr)
                    for bname in class_bases.get(enclosing_class_name, ())
                ]
    return []


def _extract_kw_or_pos(
    call: ast.Call,
    kw_map: dict[str, ast.expr],
    kw_names: Sequence[str],
    pos_index: int,
) -> ast.expr | None:
    """Extracts an argument expression by keyword aliases or positional index."""
    for name in kw_names:
        if name in kw_map:
            return kw_map[name]
    if len(call.args) > pos_index:
        return call.args[pos_index]
    return None


def _tautology_message_for_node(
    node: ast.AST,
    aliases: dict[str, str],
    subject_label: str,
) -> str | None:
    """Returns a TAD02 violation message if node is tautological, else None."""
    if isinstance(node, ast.Assert):
        test_expr = node.test
        cbool = _const_bool_value(test_expr)
        # Exempt intentional fail guards (`assert False, "msg"`).
        if cbool is False:
            return None
        if cbool is True:
            return (
                f"{subject_label} contains constant-true assertion that can "
                "never fail."
            )
        if isinstance(test_expr, ast.Compare):
            reason = _is_tautological_compare(test_expr)
            if reason:
                return f"{subject_label} contains tautological assertion: {reason}."
        return None

    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        attr = node.func.attr
        kw_map = {
            kw.arg: kw.value for kw in node.keywords if kw.arg is not None
        }
        if attr == "assertTrue":
            arg = _extract_kw_or_pos(node, kw_map, ("expr",), 0)
            if arg is not None:
                cbool = _const_bool_value(arg)
                taut_reason = (
                    _is_tautological_compare(arg)
                    if isinstance(arg, ast.Compare)
                    else None
                )
                if cbool is True or taut_reason is not None:
                    return (
                        f"{subject_label} calls `assertTrue` on a "
                        "constant-true or tautological expression."
                    )
        elif attr == "assertFalse":
            arg = _extract_kw_or_pos(node, kw_map, ("expr",), 0)
            if arg is not None and _const_bool_value(arg) is False:
                return (
                    f"{subject_label} calls `assertFalse` on a constant-false "
                    "expression."
                )
        elif attr == "assertIsNotNone":
            arg = _extract_kw_or_pos(node, kw_map, ("obj", "expr"), 0)
            if arg is not None and _is_always_non_none_expr(arg):
                return (
                    f"{subject_label} calls `assertIsNotNone` on a non-None "
                    "literal."
                )
        elif attr == "assertIsNone":
            arg = _extract_kw_or_pos(node, kw_map, ("obj", "expr"), 0)
            if (
                arg is not None
                and isinstance(arg, ast.Constant)
                and arg.value is None
            ):
                return (
                    f"{subject_label} calls `assertIsNone(None)` which is "
                    "always true."
                )
        elif attr in UNITTEST_EQUALITY_ASSERTS:
            first = _extract_kw_or_pos(
                node,
                kw_map,
                ("first", "expr1", "list1", "d1", "set1", "tuple1", "seq1"),
                0,
            )
            second = _extract_kw_or_pos(
                node,
                kw_map,
                ("second", "expr2", "list2", "d2", "set2", "tuple2", "seq2"),
                1,
            )
            if first is not None and second is not None:
                same_ast = (
                    not _contains_ast_call(first)
                    and not _contains_ast_call(second)
                    and _ast_structurally_equal(first, second)
                )
                c1 = _try_eval_const(first)
                c2 = _try_eval_const(second)
                const_eq = (
                    c1 is not _UNSET
                    and c2 is not _UNSET
                    and (c1 is c2 if attr == "assertIs" else c1 == c2)
                )
                if same_ast or const_eq:
                    return (
                        f"{subject_label} calls `{attr}` with identical "
                        "side-effect-free or constant operands."
                    )
        elif attr in UNITTEST_INEQUALITY_ASSERTS:
            first = _extract_kw_or_pos(node, kw_map, ("first", "expr1"), 0)
            second = _extract_kw_or_pos(node, kw_map, ("second", "expr2"), 1)
            if first is not None and second is not None:
                c1 = _try_eval_const(first)
                c2 = _try_eval_const(second)
                if c1 is not _UNSET and c2 is not _UNSET:
                    always_true = (
                        c1 is not c2 if attr == "assertIsNot" else c1 != c2
                    )
                    if always_true:
                        return (
                            f"{subject_label} calls `{attr}` on distinct "
                            "compile-time constants."
                        )
    elif isinstance(node, ast.ExceptHandler):
        if _is_broad_exception_handler(
            node, aliases
        ) and _handler_swallows_failures(node):
            return (
                f"{subject_label} uses a broad exception handler with no-op "
                "`pass` that silently swallows failures."
            )
    return None


def _node_is_non_tautological_assertion(
    node: ast.AST,
    aliases: dict[str, str],
) -> bool:
    """Returns True if node is a genuine non-tautological behavioral assertion."""
    if not _node_is_direct_assertion(node, aliases):
        return False
    return _tautology_message_for_node(node, aliases, "Helper") is None


def _compute_assertion_bearing_helpers(
    tree: ast.Module,
    module_aliases: dict[str, str],
) -> tuple[set[str], dict[str, set[str]], dict[str, list[str]]]:
    """Computes module-level and class-level helpers containing real assertions.

    Propagates assertion-bearing helpers across transitive helper calls and
    same-module class inheritance (e.g., mixin base classes), while excluding
    tautology-only helpers (`def _assert_ok(): assert True`) and respecting
    method overrides in subclasses.
    """
    module_funcs: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    class_methods: dict[str, dict[str, ast.FunctionDef | ast.AsyncFunctionDef]] = {}
    class_defined_all: dict[str, set[str]] = {}
    class_bases: dict[str, list[str]] = {}

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name.startswith(HELPER_ASSERT_PREFIXES):
                module_funcs[stmt.name] = stmt
        elif isinstance(stmt, ast.ClassDef):
            class_bases[stmt.name] = [
                base.id for base in stmt.bases if isinstance(base, ast.Name)
            ]
            defined_names: set[str] = set()
            methods: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defined_names.add(item.name)
                    if item.name.startswith(HELPER_ASSERT_PREFIXES):
                        methods[item.name] = item
            class_defined_all[stmt.name] = defined_names
            class_methods[stmt.name] = methods

    known_classes = set(class_bases.keys())

    mod_direct: set[str] = set()
    mod_calls: dict[str, set[tuple[str, str, str]]] = {}
    for name, fn in module_funcs.items():
        merged = {**module_aliases, **_collect_nested_imports(fn)}
        nodes = _iter_reachable_nodes_in_stmts(fn.body)
        if any(_node_is_non_tautological_assertion(n, merged) for n in nodes):
            mod_direct.add(name)
        callees: set[tuple[str, str, str]] = set()
        for n in nodes:
            if isinstance(n, ast.Call):
                callees.update(
                    _call_matches_helper_name(n, None, known_classes, class_bases)
                )
        mod_calls[name] = callees

    cls_direct: dict[str, set[str]] = {c: set() for c in known_classes}
    cls_calls: dict[str, dict[str, set[tuple[str, str, str]]]] = {
        c: {} for c in known_classes
    }
    for cname, methods in class_methods.items():
        for mname, fn in methods.items():
            merged = {**module_aliases, **_collect_nested_imports(fn)}
            nodes = _iter_reachable_nodes_in_stmts(fn.body)
            if any(
                _node_is_non_tautological_assertion(n, merged) for n in nodes
            ):
                cls_direct[cname].add(mname)
            callees = set()
            for n in nodes:
                if isinstance(n, ast.Call):
                    callees.update(
                        _call_matches_helper_name(
                            n, cname, known_classes, class_bases
                        )
                    )
            cls_calls[cname][mname] = callees

    # Cycle-safe fixed-point propagation over inheritance + helper calls.
    changed = True
    while changed:
        changed = False
        # 1. Propagate inherited helpers from same-module base classes.
        for cname, bases in class_bases.items():
            defined_here = class_defined_all.get(cname, set())
            for bname in bases:
                if bname not in cls_direct:
                    continue
                for mname in cls_direct[bname]:
                    if mname in defined_here:
                        continue
                    if mname not in cls_direct[cname]:
                        cls_direct[cname].add(mname)
                        changed = True

        # 2. Propagate module-level transitive helper calls.
        for name, callees in mod_calls.items():
            if name in mod_direct:
                continue
            for sk, owner, hname in callees:
                if (sk == "module" and hname in mod_direct) or (
                    sk == "class" and hname in cls_direct.get(owner, set())
                ):
                    mod_direct.add(name)
                    changed = True
                    break

        # 3. Propagate class-level transitive helper calls.
        for cname, cmap in cls_calls.items():
            for mname, callees in cmap.items():
                if mname in cls_direct[cname]:
                    continue
                for sk, owner, hname in callees:
                    if (
                        sk == "class" and hname in cls_direct.get(owner, set())
                    ) or (sk == "module" and hname in mod_direct):
                        cls_direct[cname].add(mname)
                        changed = True
                        break

    return mod_direct, cls_direct, class_bases


def _nodes_have_behavioral_assertion(
    nodes: Sequence[ast.AST],
    aliases: dict[str, str],
    enclosing_class_name: str | None,
    mod_helpers: set[str],
    cls_helpers: dict[str, set[str]],
    class_bases: dict[str, list[str]] | None = None,
) -> bool:
    """Returns True if nodes contain a direct assertion or assertion-bearing helper."""
    known_classes = set(cls_helpers.keys())
    for node in nodes:
        if _node_is_direct_assertion(node, aliases):
            return True
        if isinstance(node, ast.Call):
            for sk, owner, hname in _call_matches_helper_name(
                node, enclosing_class_name, known_classes, class_bases
            ):
                if sk == "module" and hname in mod_helpers:
                    return True
                if sk == "class" and hname in cls_helpers.get(owner, set()):
                    return True
    return False


def _extract_string_literal(expr: ast.expr | None) -> str | None:
    """Extracts static string literal text from an AST expression, if constant."""
    if expr is None:
        return None
    val = _try_eval_const(expr)
    if isinstance(val, str):
        return val
    return None


def _is_valid_ticketed_reason(reason: str | None) -> bool:
    """Returns True if skip reason includes a portable ticket ref and >=10 char desc."""
    if not reason or not reason.strip():
        return False
    if not TICKET_REF_RE.search(reason):
        return False
    desc = TICKET_REF_RE.sub("", reason).strip(" \t\n\r:-–—()[].,;")
    return len(desc) >= MIN_SKIP_DESC_CHARS


def _classify_skip_decorator(
    dec: ast.expr,
    aliases: dict[str, str],
) -> tuple[str | None, str | None, bool]:
    """Returns (skip_kind, reason_str, is_unconditional_skip) for skip/xfail."""
    if isinstance(dec, ast.Call):
        resolved = _resolve_dotted(dec.func, aliases)
        if resolved not in SKIP_DECORATOR_TARGETS:
            return None, None, False
        kw_map = {kw.arg: kw.value for kw in dec.keywords if kw.arg is not None}
        reason_expr: ast.expr | None = kw_map.get("reason")
        is_unconditional = False
        if resolved in (
            "unittest.skip",
            "unittest.case.skip",
            "pytest.mark.skip",
        ):
            is_unconditional = True
            if reason_expr is None:
                reason_expr = dec.args[0] if dec.args else None
        elif resolved in (
            "unittest.skipIf",
            "unittest.case.skipIf",
            "pytest.mark.skipif",
        ):
            cond = kw_map.get("condition") or (
                dec.args[0] if dec.args else None
            )
            is_unconditional = cond is not None and _const_bool_value(cond) is True
            if reason_expr is None:
                reason_expr = dec.args[1] if len(dec.args) >= 2 else None
        elif resolved in (
            "unittest.skipUnless",
            "unittest.case.skipUnless",
        ):
            cond = kw_map.get("condition") or (
                dec.args[0] if dec.args else None
            )
            is_unconditional = (
                cond is not None and _const_bool_value(cond) is False
            )
            if reason_expr is None:
                reason_expr = dec.args[1] if len(dec.args) >= 2 else None
        elif resolved == "pytest.mark.xfail":
            # xfail executes the test body and must never exempt TAD01.
            is_unconditional = False
        return resolved, _extract_string_literal(reason_expr), is_unconditional

    # Bare decorator without parentheses, e.g., @pytest.mark.skip or @pytest.mark.xfail.
    resolved = _resolve_dotted(dec, aliases)
    if resolved in SKIP_DECORATOR_TARGETS:
        is_unconditional = resolved in (
            "unittest.skip",
            "unittest.case.skip",
            "pytest.mark.skip",
        )
        return resolved, None, is_unconditional
    return None, None, False


def _has_unconditional_valid_inline_skip(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: dict[str, str],
) -> bool:
    """Returns True if an unconditional top-level skipTest/pytest.skip has a ticket."""
    cur_stmts: list[ast.stmt] = list(func.body)
    idx = 0
    while idx < len(cur_stmts):
        stmt = cur_stmts[idx]
        if isinstance(stmt, (ast.Return, ast.Raise)):
            return False
        if isinstance(stmt, ast.If):
            cval = _const_bool_value(stmt.test)
            if cval is True:
                cur_stmts = [*stmt.body, *cur_stmts[idx + 1 :]]
                idx = 0
                continue
            if cval is False:
                cur_stmts = [*stmt.orelse, *cur_stmts[idx + 1 :]]
                idx = 0
                continue
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            kw_map = {
                kw.arg: kw.value for kw in call.keywords if kw.arg is not None
            }
            resolved = _resolve_dotted(call.func, aliases)
            reason_expr: ast.expr | None = None
            is_skip_call = False
            if resolved == "pytest.skip":
                is_skip_call = True
                reason_expr = _extract_kw_or_pos(
                    call, kw_map, ("reason", "msg"), 0
                )
            elif (
                isinstance(call.func, ast.Attribute)
                and call.func.attr == "skipTest"
            ):
                is_skip_call = True
                reason_expr = _extract_kw_or_pos(call, kw_map, ("reason",), 0)
            if is_skip_call:
                reason = _extract_string_literal(reason_expr)
                if _is_valid_ticketed_reason(reason):
                    return True
        idx += 1
    return False


def _is_e2e_decorator(dec: ast.expr, aliases: dict[str, str]) -> bool:
    """Returns True if decorator marks a test or class as E2E."""
    target = dec.func if isinstance(dec, ast.Call) else dec
    resolved = _resolve_dotted(target, aliases)
    if not resolved:
        return False
    return resolved in ("e2e", "pytest.mark.e2e", "mark.e2e")


def _find_unconditional_return_disable(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: dict[str, str],
    enclosing_class_name: str | None,
    mod_helpers: set[str],
    cls_helpers: dict[str, set[str]],
    class_bases: dict[str, list[str]] | None = None,
) -> ast.Return | None:
    """Detects an unconditional top-level return disabling a test body (TAD03).

    Fires when an unconditional `return` appears in the top-level flow (including
    inside `if True:`) AND either:
      - Dead statements follow the `return`, OR
      - Zero behavioral assertions ran before (or inside) the `return`.
    """
    prefix_stmts: list[ast.stmt] = []
    cur_stmts: list[ast.stmt] = list(func.body)
    idx = 0
    while idx < len(cur_stmts):
        stmt = cur_stmts[idx]
        if isinstance(stmt, ast.Return):
            has_dead_after = (idx + 1) < len(cur_stmts)
            before_nodes = _iter_reachable_nodes_in_stmts([*prefix_stmts, stmt])
            has_assert_before = _nodes_have_behavioral_assertion(
                before_nodes,
                aliases,
                enclosing_class_name,
                mod_helpers,
                cls_helpers,
                class_bases,
            )
            if has_dead_after or not has_assert_before:
                return stmt
            return None
        if isinstance(stmt, ast.If):
            cval = _const_bool_value(stmt.test)
            if cval is True:
                # Flatten `if True:` body into top-level sequence for inspection.
                cur_stmts = [*stmt.body, *cur_stmts[idx + 1 :]]
                idx = 0
                continue
            if cval is False:
                cur_stmts = [*stmt.orelse, *cur_stmts[idx + 1 :]]
                idx = 0
                continue
        prefix_stmts.append(stmt)
        idx += 1
    return None


def _is_broad_exception_handler(
    handler: ast.ExceptHandler,
    aliases: dict[str, str],
) -> bool:
    """Returns True for bare except:, Exception, BaseException, or AssertionError."""
    if handler.type is None:
        return True
    if isinstance(handler.type, ast.Tuple):
        for elt in handler.type.elts:
            resolved = _resolve_dotted(elt, aliases)
            if resolved in BROAD_EXCEPTION_NAMES:
                return True
        return False
    resolved = _resolve_dotted(handler.type, aliases)
    return resolved in BROAD_EXCEPTION_NAMES


def _handler_swallows_failures(handler: ast.ExceptHandler) -> bool:
    """Returns True if an except handler body is pure pass/.../bare return."""
    if not handler.body:
        return True
    for stmt in handler.body:
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            # Ellipsis (`...`) or string literal only.
            continue
        if isinstance(stmt, ast.Return) and stmt.value is None:
            continue
        return False
    return True


def _audit_tautologies_in_test(
    nodes: Sequence[ast.AST],
    aliases: dict[str, str],
    rel_path: str,
    func_name: str,
    findings: list[Finding],
    *,
    subject_kind: str = "Test",
) -> None:
    """Audits reachable nodes of a test_* or assert helper for TAD02 green fakes."""
    instruction = (
        "Replace tautological/constant-true assertions or failure-swallowing "
        "except blocks with behavioral assertions verifying real computed "
        "outputs or specific expected exceptions."
    )
    subject_label = f"{subject_kind} `{func_name}`"

    for node in nodes:
        msg = _tautology_message_for_node(node, aliases, subject_label)
        if msg is not None:
            start, end = _node_span(node)
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD02",
                    wall="W5-AgentHarness",
                    path=f"{rel_path}:{start}",
                    message=msg,
                    instruction=instruction,
                    span_start=start,
                    span_end=end,
                )
            )


def _audit_parametrize_decorator(
    dec: ast.expr,
    aliases: dict[str, str],
    module_exprs: dict[str, ast.expr],
    rel_path: str,
    target_name: str,
    findings: list[Finding],
) -> None:
    """Checks @pytest.mark.parametrize for empty tables or duplicate cases (TAD04)."""
    if not isinstance(dec, ast.Call):
        return
    resolved = _resolve_dotted(dec.func, aliases)
    if resolved not in ("pytest.mark.parametrize", "mark.parametrize"):
        return

    kw_map = {kw.arg: kw.value for kw in dec.keywords if kw.arg is not None}
    argvalues = kw_map.get("argvalues") or (
        dec.args[1] if len(dec.args) >= 2 else None
    )
    if argvalues is None:
        return
    if isinstance(argvalues, ast.Name) and argvalues.id in module_exprs:
        argvalues = module_exprs[argvalues.id]
    if not isinstance(argvalues, (ast.List, ast.Tuple, ast.Set)):
        return

    start, end = _node_span(dec)
    instruction = (
        "Provide a non-empty parametrize case table with distinct test cases "
        "(or move large tabular specs into a schema-validated *.cases.json file)."
    )

    if not argvalues.elts:
        findings.append(
            Finding(
                severity="ERROR",
                code="TAD04",
                wall="W1-Contract",
                path=f"{rel_path}:{start}",
                message=(
                    f"`@pytest.mark.parametrize` on `{target_name}` defines an "
                    "empty case list."
                ),
                instruction=instruction,
                span_start=start,
                span_end=end,
            )
        )
        return

    seen_values: dict[Any, int] = {}
    seen_param_ids: dict[str, int] = {}
    for idx, elt in enumerate(argvalues.elts):
        case_expr: ast.expr = elt
        # Handle pytest.param(*values, id="...")
        if isinstance(elt, ast.Call):
            elt_resolved = _resolve_dotted(elt.func, aliases)
            if elt_resolved in ("pytest.param", "param"):
                p_kw = {
                    kw.arg: kw.value for kw in elt.keywords if kw.arg is not None
                }
                pid = _extract_string_literal(p_kw.get("id"))
                if pid is not None:
                    norm_pid = pid.strip()
                    if norm_pid in seen_param_ids:
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="TAD04",
                                wall="W1-Contract",
                                path=f"{rel_path}:{start}",
                                message=(
                                    f"`@pytest.mark.parametrize` on `{target_name}` "
                                    f"has duplicate pytest.param id '{norm_pid}'."
                                ),
                                instruction=instruction,
                                span_start=start,
                                span_end=end,
                            )
                        )
                    else:
                        seen_param_ids[norm_pid] = idx
                # Also check duplicate constant values inside pytest.param.
                vals_tuple = ast.Tuple(elts=list(elt.args), ctx=ast.Load())
                case_expr = vals_tuple

        const_val = _try_eval_const(case_expr)
        if const_val is _UNSET:
            continue
        key = _canonicalize_const(const_val)
        if key is _UNSET:
            continue
        if key in seen_values:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD04",
                    wall="W1-Contract",
                    path=f"{rel_path}:{start}",
                    message=(
                        f"`@pytest.mark.parametrize` on `{target_name}` contains "
                        f"duplicate constant case at index {idx} "
                        f"(first seen at index {seen_values[key]})."
                    ),
                    instruction=instruction,
                    span_start=start,
                    span_end=end,
                )
            )
        else:
            seen_values[key] = idx


def _audit_test_module(
    tree: ast.Module,
    rel_path: str,
) -> tuple[list[Finding], int, int]:
    """Audits one Python test module for TAD01-TAD04 and counts fast/e2e tests.

    Returns (findings, fast_test_count, e2e_test_count).
    """
    findings: list[Finding] = []
    module_aliases = _collect_imports(tree.body)
    module_exprs: dict[str, ast.expr] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name):
                    module_exprs[tgt.id] = stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            if isinstance(stmt.target, ast.Name):
                module_exprs[stmt.target.id] = stmt.value

    mod_helpers, cls_helpers, class_bases = _compute_assertion_bearing_helpers(
        tree, module_aliases
    )

    p = pathlib.PurePosixPath(rel_path)
    file_is_e2e = any(
        part.lower() == "e2e" for part in p.parts[:-1]
    ) or bool(E2E_STEM_RE.search(p.stem))

    fast_count = 0
    e2e_count = 0

    skip_instruction = (
        "Either re-enable the test or supply a skip/xfail reason with a "
        "portable ticket reference (e.g., `ISSUE-412: awaiting parser fix`, "
        ">= 10 char description)."
    )
    tad01_instruction = (
        "Add at least one reachable behavioral assertion (`assert`, "
        "`self.assert*`, `pytest.raises`, or an assertion-bearing helper) "
        "verifying observable behavior."
    )

    def check_test_func(
        func: ast.FunctionDef | ast.AsyncFunctionDef,
        enclosing_class: ast.ClassDef | None,
        class_valid_skip: bool,
        class_is_e2e: bool,
    ) -> None:
        nonlocal fast_count, e2e_count
        merged_aliases = {**module_aliases, **_collect_nested_imports(func)}
        cls_name = enclosing_class.name if enclosing_class else None
        qual_name = f"{cls_name}.{func.name}" if cls_name else func.name

        func_is_e2e = (
            file_is_e2e
            or class_is_e2e
            or any(_is_e2e_decorator(d, merged_aliases) for d in func.decorator_list)
        )
        if func_is_e2e:
            e2e_count += 1
        else:
            fast_count += 1

        # TAD04: parametrize checks on function decorators.
        for dec in func.decorator_list:
            _audit_parametrize_decorator(
                dec, merged_aliases, module_exprs, rel_path, qual_name, findings
            )

        # TAD03 (1): skip/xfail decorators on test function.
        valid_skip = class_valid_skip
        for dec in func.decorator_list:
            skip_kind, reason, is_uncond = _classify_skip_decorator(
                dec, merged_aliases
            )
            if skip_kind is None:
                continue
            if _is_valid_ticketed_reason(reason):
                if is_uncond:
                    valid_skip = True
            else:
                d_start, d_end = _node_span(dec)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="TAD03",
                        wall="W5-AgentHarness",
                        path=f"{rel_path}:{d_start}",
                        message=(
                            f"Test `{qual_name}` uses `{skip_kind}` without a "
                            "portable ticketed reason (>= 10 char description)."
                        ),
                        instruction=skip_instruction,
                        span_start=d_start,
                        span_end=d_end,
                    )
                )

        # Reachable AST nodes inside test function.
        reachable_nodes = _iter_reachable_nodes_in_stmts(func.body)

        # TAD03 (1b): inline self.skipTest(...) / pytest.skip(...) / pytest.xfail(...).
        for node in reachable_nodes:
            if not isinstance(node, ast.Call):
                continue
            is_inline_skip = False
            skip_label = ""
            reason_expr: ast.expr | None = None
            kw_map = {
                kw.arg: kw.value for kw in node.keywords if kw.arg is not None
            }
            resolved = _resolve_dotted(node.func, merged_aliases)
            if resolved in INLINE_SKIP_CALLS:
                is_inline_skip = True
                skip_label = resolved
                reason_expr = _extract_kw_or_pos(
                    node, kw_map, ("reason", "msg"), 0
                )
            elif (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "skipTest"
            ):
                is_inline_skip = True
                skip_label = "self.skipTest"
                reason_expr = _extract_kw_or_pos(node, kw_map, ("reason",), 0)
            if is_inline_skip:
                reason = _extract_string_literal(reason_expr)
                if not _is_valid_ticketed_reason(reason):
                    s_start, s_end = _node_span(node)
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="TAD03",
                            wall="W5-AgentHarness",
                            path=f"{rel_path}:{s_start}",
                            message=(
                                f"Test `{qual_name}` calls `{skip_label}` "
                                "without a portable ticketed reason "
                                "(>= 10 char description)."
                            ),
                            instruction=skip_instruction,
                            span_start=s_start,
                            span_end=s_end,
                        )
                    )

        # Only unconditional top-level skipTest/pytest.skip exempts TAD01.
        if not valid_skip and _has_unconditional_valid_inline_skip(
            func, merged_aliases
        ):
            valid_skip = True

        # TAD03 (2): disabled test body (unconditional return or if False gating assertions).
        disabled_body = False
        uncond_ret = _find_unconditional_return_disable(
            func, merged_aliases, cls_name, mod_helpers, cls_helpers, class_bases
        )
        if uncond_ret is not None:
            disabled_body = True
            r_start, r_end = _node_span(uncond_ret)
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD03",
                    wall="W5-AgentHarness",
                    path=f"{rel_path}:{r_start}",
                    message=(
                        f"Test `{qual_name}` has a disabled body via "
                        "unconditional top-level `return`."
                    ),
                    instruction=(
                        "Remove the unconditional early `return` so assertions "
                        "execute, or replace with a ticketed skip decorator."
                    ),
                    span_start=r_start,
                    span_end=r_end,
                )
            )

        has_reachable_assert = _nodes_have_behavioral_assertion(
            reachable_nodes,
            merged_aliases,
            cls_name,
            mod_helpers,
            cls_helpers,
            class_bases,
        )

        if not disabled_body and not has_reachable_assert:
            all_nodes = _iter_all_nodes_in_func(func)
            has_any_assert = _nodes_have_behavioral_assertion(
                all_nodes,
                merged_aliases,
                cls_name,
                mod_helpers,
                cls_helpers,
                class_bases,
            )
            if has_any_assert:
                disabled_body = True
                f_start, f_end = _node_span(func)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="TAD03",
                        wall="W5-AgentHarness",
                        path=f"{rel_path}:{f_start}",
                        message=(
                            f"Test `{qual_name}` disables all assertions inside "
                            "a constant-false branch (`if False:` / `if 0:`)."
                        ),
                        instruction=(
                            "Remove the constant-false guard so assertions run, "
                            "or replace with a ticketed skip decorator."
                        ),
                        span_start=f_start,
                        span_end=f_end,
                    )
                )

        # TAD01: assertion-free test function (exempt valid skips & TAD03 disabled bodies).
        if not valid_skip and not disabled_body and not has_reachable_assert:
            f_start, f_end = _node_span(func)
            findings.append(
                Finding(
                    severity="ERROR",
                    code="TAD01",
                    wall="W5-AgentHarness",
                    path=f"{rel_path}:{f_start}",
                    message=(
                        f"Test `{qual_name}` has zero reachable behavioral "
                        "assertions (assertion-free test)."
                    ),
                    instruction=tad01_instruction,
                    span_start=f_start,
                    span_end=f_end,
                )
            )

        # TAD02: tautological assertions & swallowed exceptions in reachable body.
        _audit_tautologies_in_test(
            reachable_nodes, merged_aliases, rel_path, qual_name, findings
        )

    # Walk top-level statements and direct class bodies iteratively.
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name.startswith("test_"):
                check_test_func(stmt, None, False, False)
            elif stmt.name.startswith(HELPER_ASSERT_PREFIXES):
                merged = {**module_aliases, **_collect_nested_imports(stmt)}
                helper_nodes = _iter_reachable_nodes_in_stmts(stmt.body)
                _audit_tautologies_in_test(
                    helper_nodes,
                    merged,
                    rel_path,
                    stmt.name,
                    findings,
                    subject_kind="Assertion helper",
                )
        elif isinstance(stmt, ast.ClassDef):
            # Audit helper methods on every class (including base/mixin classes).
            for item in stmt.body:
                if (
                    isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and item.name.startswith(HELPER_ASSERT_PREFIXES)
                ):
                    merged = {**module_aliases, **_collect_nested_imports(item)}
                    helper_nodes = _iter_reachable_nodes_in_stmts(item.body)
                    _audit_tautologies_in_test(
                        helper_nodes,
                        merged,
                        rel_path,
                        f"{stmt.name}.{item.name}",
                        findings,
                        subject_kind="Assertion helper",
                    )

            test_methods = [
                item
                for item in stmt.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and item.name.startswith("test_")
            ]
            if not test_methods:
                continue
            class_valid_skip = False
            class_is_e2e = any(
                _is_e2e_decorator(d, module_aliases)
                for d in stmt.decorator_list
            )
            for dec in stmt.decorator_list:
                _audit_parametrize_decorator(
                    dec,
                    module_aliases,
                    module_exprs,
                    rel_path,
                    stmt.name,
                    findings,
                )
                skip_kind, reason, is_uncond = _classify_skip_decorator(
                    dec, module_aliases
                )
                if skip_kind is None:
                    continue
                if _is_valid_ticketed_reason(reason):
                    if is_uncond:
                        class_valid_skip = True
                else:
                    d_start, d_end = _node_span(dec)
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="TAD03",
                            wall="W5-AgentHarness",
                            path=f"{rel_path}:{d_start}",
                            message=(
                                f"Test class `{stmt.name}` uses `{skip_kind}` "
                                "without a portable ticketed reason "
                                "(>= 10 char description)."
                            ),
                            instruction=skip_instruction,
                            span_start=d_start,
                            span_end=d_end,
                        )
                    )
            for method in test_methods:
                check_test_func(method, stmt, class_valid_skip, class_is_e2e)

    return findings, fast_count, e2e_count


def _is_shell_module_path(shell_rel_path: str) -> bool:
    """Returns True if module stem or presentation dir denotes a UI/CLI/IO shell.

    Matches generic names (`app`, `server`, `main`) only on the module file
    stem (`app.py`, `server.py`, `main.py`), never on arbitrary parent package
    directories (e.g., `app/domain/pricing.py`).
    """
    p = pathlib.PurePosixPath(shell_rel_path)
    if _split_tokens(p.stem) & SHELL_STEM_TOKENS:
        return True
    for part in p.parts[:-1]:
        if _split_tokens(part) & SHELL_DIR_TOKENS:
            return True
    return False


def _has_shell_decorator(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: dict[str, str],
) -> bool:
    """Returns True if func has @app.route, @router.*, or @click.command."""
    for dec in func.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        resolved = _resolve_dotted(target, aliases)
        if resolved in (
            "click.command",
            "click.group",
            "click.core.command",
        ):
            return True
        if isinstance(target, ast.Attribute) and isinstance(
            target.value, ast.Name
        ):
            recv = target.value.id.lower()
            attr = target.attr.lower()
            if recv == "router":
                return True
            if recv in SHELL_DECORATOR_RECEIVERS and attr in SHELL_ROUTE_METHODS:
                return True
    return False


def _func_calls_direct_io(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: dict[str, str],
) -> bool:
    """Returns True if function body calls direct I/O (iterative, no nested defs)."""
    local_bindings = _collect_local_bindings(func)
    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, ast.Call):
            if isinstance(cur.func, ast.Name):
                fname = cur.func.id
                if fname in DIRECT_IO_BUILTINS and fname not in local_bindings:
                    return True
                resolved = aliases.get(fname)
                if resolved in DIRECT_IO_CALLS or (
                    resolved
                    and resolved.split(".", 1)[0] in DIRECT_IO_MODULES
                ):
                    return True
            elif isinstance(cur.func, ast.Attribute):
                if cur.func.attr in DIRECT_IO_METHODS:
                    return True
                resolved = _resolve_dotted(cur.func, aliases)
                if resolved:
                    if resolved in DIRECT_IO_CALLS:
                        return True
                    root_mod = resolved.split(".", 1)[0]
                    if root_mod in DIRECT_IO_MODULES:
                        return True
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return False


def _mccabe_complexity(func: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Computes McCabe cyclomatic complexity iteratively (excludes nested defs)."""
    complexity = 1
    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(
            cur,
            (
                ast.If,
                ast.IfExp,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
            ),
        ):
            complexity += 1
        elif isinstance(cur, ast.BoolOp):
            complexity += max(0, len(cur.values) - 1)
        elif isinstance(cur, ast.comprehension):
            complexity += 1 + len(cur.ifs)
        elif isinstance(cur, ast.match_case):
            is_wildcard = (
                isinstance(cur.pattern, ast.MatchAs)
                and cur.pattern.pattern is None
                and cur.pattern.name is None
                and cur.guard is None
            )
            if not is_wildcard:
                complexity += 1
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return complexity


def _has_allow_humble_comment(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    source_lines: Sequence[str],
) -> bool:
    """Checks for `# tad: allow-humble -- <reason>` on or above def/decorators."""
    candidate_lines: set[int] = {func.lineno}
    if func.decorator_list:
        first_dec = min(d.lineno for d in func.decorator_list)
        for ln in range(max(1, first_dec - 1), func.lineno + 1):
            candidate_lines.add(ln)
    elif func.lineno > 1:
        candidate_lines.add(func.lineno - 1)

    for ln in candidate_lines:
        if 1 <= ln <= len(source_lines):
            if ALLOW_HUMBLE_RE.search(source_lines[ln - 1]):
                return True
    return False


def _audit_shell_module_tad06(
    tree: ast.Module,
    source_lines: Sequence[str],
    rel_path: str,
    shell_rel_path: str,
    max_complexity: int,
    strict: bool,
) -> list[Finding]:
    """Audits non-test shell modules for Humble Object violations (TAD06)."""
    findings: list[Finding] = []
    module_aliases = _collect_imports(tree.body)
    path_is_shell = _is_shell_module_path(shell_rel_path)
    severity = "ERROR" if strict else "WARNING"
    instruction = (
        "Extract branching and domain decision logic into a pure, I/O-free "
        "collaborator module and keep the UI/CLI/HTTP shell humble "
        f"(McCabe complexity <= {max_complexity})."
    )

    work: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, str | None]] = []
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            work.append((stmt, None))
        elif isinstance(stmt, ast.ClassDef):
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    work.append((item, stmt.name))

    for func, cls_name in work:
        merged_aliases = {**module_aliases, **_collect_nested_imports(func)}
        if not path_is_shell and not _has_shell_decorator(func, merged_aliases):
            continue
        if _has_allow_humble_comment(func, source_lines):
            continue
        if not _func_calls_direct_io(func, merged_aliases):
            continue
        complexity = _mccabe_complexity(func)
        if complexity <= max_complexity:
            continue

        start, end = _node_span(func)
        qual_name = f"{cls_name}.{func.name}" if cls_name else func.name
        findings.append(
            Finding(
                severity=severity,
                code="TAD06",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:{start}",
                message=(
                    f"Non-Humble shell `{qual_name}` mixes direct I/O with "
                    f"McCabe complexity {complexity} (> {max_complexity})."
                ),
                instruction=instruction,
                span_start=start,
                span_end=end,
            )
        )

    return findings


def _evaluate_tad05_manifest(
    manifest: ShapeManifest,
    strict: bool,
) -> list[Finding]:
    """Evaluates test-shape balance against test_shape.json (TAD05)."""
    severity = "ERROR" if strict else "WARNING"
    fast = manifest.unit + manifest.subcutaneous + manifest.integration
    total = fast + manifest.e2e
    instruction = (
        "Shift behavioral coverage down into fast unit, subcutaneous, or "
        "narrow integration tests (or declarative test tables) so broad-stack "
        f"E2E tests stay <= {manifest.max_e2e_ratio:.0%} and <= fast tests."
    )
    if total == 0:
        return [
            Finding(
                severity=severity,
                code="TAD05",
                wall="W3-MonolithLifecycle",
                path=manifest.display_path,
                message=(
                    f"Test-shape manifest {manifest.display_path} reports "
                    "total=0 tests."
                ),
                instruction=(
                    "Record non-zero automated test counts across unit, "
                    "subcutaneous, integration, and e2e layers in test_shape.json."
                ),
            )
        ]
    ratio = manifest.e2e / total
    if manifest.e2e > fast or ratio > manifest.max_e2e_ratio:
        return [
            Finding(
                severity=severity,
                code="TAD05",
                wall="W3-MonolithLifecycle",
                path=manifest.display_path,
                message=(
                    f"Inverted test shape in {manifest.display_path}: "
                    f"e2e={manifest.e2e}, fast={fast} (total={total}, "
                    f"e2e_ratio={ratio:.2%} > max {manifest.max_e2e_ratio:.2%})."
                ),
                instruction=instruction,
            )
        ]
    return []


def _evaluate_tad05_tree(
    fast_count: int,
    e2e_count: int,
    target_label: str,
    strict: bool,
) -> list[Finding]:
    """Evaluates full-tree test-shape telemetry when no manifest is present."""
    total = fast_count + e2e_count
    if e2e_count == 0 or total < MIN_TREE_TESTS_FOR_TAD05:
        return []
    ratio = e2e_count / total
    if e2e_count > fast_count or ratio > DEFAULT_MAX_E2E_RATIO:
        severity = "ERROR" if strict else "WARNING"
        return [
            Finding(
                severity=severity,
                code="TAD05",
                wall="W3-MonolithLifecycle",
                path=target_label,
                message=(
                    f"Inverted test pyramid across test tree: e2e={e2e_count}, "
                    f"fast={fast_count} (total={total}, "
                    f"e2e_ratio={ratio:.2%} > {DEFAULT_MAX_E2E_RATIO:.0%})."
                ),
                instruction=(
                    "Rebalance the suite by pushing domain cases into fast "
                    "unit/subcutaneous tests and keeping broad-stack E2E tests "
                    "to a narrow smoke layer (<= 25%)."
                ),
            )
        ]
    return []


def _run_git(
    cwd: pathlib.Path,
    args: Sequence[str],
) -> subprocess.CompletedProcess[str]:
    """Executes a read-only git command with quotepath disabled."""
    return subprocess.run(
        ["git", "-C", str(cwd), "-c", "core.quotepath=false", *args],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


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
                    "Run inside a git working tree for every audited root "
                    "(<path> and --src), omit --diff-only, or pass "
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
            ["ls-files", "--others", "--exclude-standard", "--full-name", "--", "."],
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
                "Pass one or more comma-separated file paths within <path> "
                "(or --src), or omit --changed-files."
            ),
        )

    git_roots: list[pathlib.Path] = []
    seen_groots: set[pathlib.Path] = set()
    for root in roots:
        probe = root if root.is_dir() else root.parent
        top_proc = _run_git(probe, ["rev-parse", "--show-toplevel"])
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
                "CHANGED_FILE_NOT_FOUND",
                f"Changed file path does not exist: {item!r}",
                (
                    "Ensure every path in --changed-files exists within <path> "
                    "or --src."
                ),
            )

        if not any(_is_within_root(matched, root) for root in roots):
            raise FatalCliError(
                "CHANGED_FILE_OUTSIDE_TARGET",
                (
                    f"Changed file {item!r} resolves outside audited root "
                    "scope (<path> and --src)."
                ),
                (
                    "Restrict --changed-files entries strictly to files inside "
                    "<path> or --src."
                ),
            )
        resolved_map[matched] = None

    return resolved_map


def _parse_python_file(
    fp: pathlib.Path,
    rel_path: str,
) -> tuple[ast.Module, list[str]]:
    """Reads and parses a Python file as UTF-8 (PEP-263 BOM safe), exit 2 on error."""
    try:
        raw_bytes = fp.read_bytes()
        source = raw_bytes.decode("utf-8")
        if source.startswith("\ufeff"):
            source = source[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "UNREADABLE_PATH",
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


def _filter_non_skip_root_files(
    files: Sequence[pathlib.Path],
    root: pathlib.Path,
) -> list[pathlib.Path]:
    """Filters out any file whose relative path passes through SKIP_DIRS."""
    root_res = root.resolve()
    kept: list[pathlib.Path] = []
    for fp in files:
        fp_res = fp.resolve()
        if root_res.is_dir() and fp_res.is_relative_to(root_res):
            rel_parts = fp_res.relative_to(root_res).parts
            if _has_skip_dir_component(rel_parts):
                continue
        kept.append(fp_res)
    return kept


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
            "Read-only AST and test-data table gate for test architecture "
            "(TAD01-TAD06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Test file, test directory, or repository root to audit.",
    )
    parser.add_argument(
        "--manifest",
        help=(
            "Optional path to test_shape.json (auto-discovered at "
            "<path>/test_shape.json when omitted)."
        ),
    )
    parser.add_argument(
        "--src",
        help="Optional production source file or directory for TAD06 Humble Object audit.",
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope TAD01-TAD04 and TAD06 to changed files/lines while keeping "
            "TAD05 full-tree/manifest-wide."
        ),
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        help="Comma-separated changed file paths within <path> or --src.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (TAD05, TAD06) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Runs all TAD01 through TAD06 test-architecture checks for the parsed CLI arguments.

    Args:
        args: The parsed command-line arguments namespace containing target
            paths, manifest options, diff filters, and strictness flags.

    Returns:
        A tuple of `(exit_code, report)`, where `exit_code` is 0 when no error
        findings remain and 1 otherwise, and `report` is a JSON-serializable
        audit summary dictionary.

    Raises:
        FatalCliError: If a target, source, or manifest path is missing,
            unreadable, invalid JSON, or escapes the audited root.
    """
    target_raw = pathlib.Path(args.path)
    if not target_raw.exists():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing test file, test directory, or repository root.",
        )
    target = target_raw.resolve()

    src_root: pathlib.Path | None = None
    if args.src is not None:
        src_raw = pathlib.Path(args.src)
        if not src_raw.exists():
            raise FatalCliError(
                "PATH_NOT_FOUND",
                f"`--src` path does not exist: {args.src}",
                "Pass an existing production source file or directory to --src.",
            )
        src_root = src_raw.resolve()

    # Load explicit or auto-discovered test_shape.json manifest.
    manifest: ShapeManifest | None = None
    if args.manifest is not None:
        manifest_raw = pathlib.Path(args.manifest)
        if not manifest_raw.exists():
            raise FatalCliError(
                "MISSING_MANIFEST",
                f"`--manifest` path does not exist: {args.manifest}",
                "Pass an existing test_shape.json file path to --manifest.",
            )
        manifest_disp = _display_path_for(manifest_raw, target, src_root)
        manifest = _load_shape_manifest(manifest_raw, manifest_disp)
    elif target.is_dir():
        auto_manifest = target / "test_shape.json"
        if auto_manifest.exists() or auto_manifest.is_symlink():
            try:
                auto_res = auto_manifest.resolve(strict=True)
            except OSError as err:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Auto-discovered test_shape.json is unreadable: {err}",
                    "Fix or remove the broken test_shape.json symlink.",
                ) from err
            if not auto_res.is_relative_to(target):
                raise FatalCliError(
                    "SYMLINK_ESCAPE",
                    "Auto-discovered test_shape.json escapes the audited target root.",
                    "Keep test_shape.json strictly inside the audited repository.",
                )
            manifest = _load_shape_manifest(auto_res, "test_shape.json")

    exempt_patterns = manifest.exempt_patterns if manifest else ()
    max_shell_complexity = (
        manifest.max_shell_complexity
        if manifest
        else DEFAULT_MAX_SHELL_COMPLEXITY
    )

    audited_roots = [target] + ([src_root] if src_root is not None else [])

    # Discover test files, *.cases.json tables, and production shell candidates.
    all_test_files = _filter_non_skip_root_files(
        _discover_files(target, predicate=_is_test_file),
        target,
    )
    all_cases_files = _filter_non_skip_root_files(
        _discover_files(target, predicate=_is_cases_json),
        target,
    )

    tad06_root = src_root if src_root is not None else target
    raw_src_py = _filter_non_skip_root_files(
        _discover_files(
            tad06_root,
            predicate=lambda p: p.name.endswith(".py")
            and not _is_test_file(p)
            and p.name != "conftest.py",
        ),
        tad06_root,
    )
    all_shell_files: list[pathlib.Path] = []
    for fp in raw_src_py:
        if src_root is None and target.is_dir():
            rel_parts = fp.relative_to(target).parts
            if any(part.lower() in ("tests", "test") for part in rel_parts[:-1]):
                continue
        all_shell_files.append(fp)

    # Resolve diff map if --diff-only or --changed-files is active.
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.diff_only:
        if args.changed_files is not None:
            diff_map = _resolve_changed_files_csv(
                args.changed_files, audited_roots
            )
        else:
            diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)
    elif args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)

    checked_files: list[str] = []
    checked_seen: set[str] = set()
    all_findings: list[Finding] = []

    def mark_checked(rel: str) -> None:
        if rel not in checked_seen:
            checked_seen.add(rel)
            checked_files.append(rel)

    # 1. Audit test Python files (TAD01-TAD04 + full-tree TAD05 telemetry).
    total_fast = 0
    total_e2e = 0
    for fp in all_test_files:
        rel = _display_path_for(fp, target, src_root)
        in_diff = diff_map is None or fp in diff_map
        need_for_tad05 = manifest is None

        if not in_diff and not need_for_tad05:
            continue

        tree, _lines = _parse_python_file(fp, rel)
        file_findings, fast_cnt, e2e_cnt = _audit_test_module(tree, rel)
        total_fast += fast_cnt
        total_e2e += e2e_cnt

        if not in_diff:
            continue

        mark_checked(rel)
        if _matches_exempt(rel, exempt_patterns):
            continue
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

    # 2. Audit declarative *.cases.json tables (TAD04).
    for fp in all_cases_files:
        if diff_map is not None and fp not in diff_map:
            continue
        rel = _display_path_for(fp, target, src_root)
        mark_checked(rel)
        if _matches_exempt(rel, exempt_patterns):
            continue
        all_findings.extend(_audit_cases_json(fp, rel))

    # 3. Audit test-shape balance (TAD05 — always manifest-wide / full-tree).
    if manifest is not None:
        mark_checked(manifest.display_path)
        all_findings.extend(_evaluate_tad05_manifest(manifest, args.strict))
    else:
        tree_label = target.name if target.is_file() else "."
        all_findings.extend(
            _evaluate_tad05_tree(total_fast, total_e2e, tree_label, args.strict)
        )

    # 4. Audit non-test shell modules for Humble Object violations (TAD06).
    for fp in all_shell_files:
        if diff_map is not None and fp not in diff_map:
            continue
        rel = _display_path_for(fp, target, src_root)
        shell_rel = (
            fp.name
            if tad06_root.is_file()
            else fp.relative_to(tad06_root).as_posix()
        )
        mark_checked(rel)
        if _matches_exempt(rel, exempt_patterns):
            continue
        tree, source_lines = _parse_python_file(fp, rel)
        shell_findings = _audit_shell_module_tad06(
            tree, source_lines, rel, shell_rel, max_shell_complexity, args.strict
        )
        if diff_map is not None:
            changed_lines = diff_map.get(fp)
            shell_findings = [
                f
                for f in shell_findings
                if _span_intersects_lines(
                    f.span_start, f.span_end, changed_lines
                )
            ]
        all_findings.extend(shell_findings)

    # Promote any remaining WARNING findings under --strict before counting.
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
        "diff_only": bool(args.diff_only),
        "checked_files": checked_files,
        "findings": [f.to_dict() for f in final_findings],
    }
    return (0 if passed else 1), report


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the test-architecture audit CLI and writes the formatted report.

    Args:
        argv: Optional. A sequence of command-line arguments to parse. Defaults
            to None, which reads arguments from `sys.argv`.

    Returns:
        The process exit code: 0 when all checks pass, 1 when findings fail the
        gate, or 2 when a fatal CLI error occurs.
    """
    args = _parse_args(argv)
    try:
        code, report = run_audit(args)
    except FatalCliError as err:
        return _emit_fatal(err.code, err.message, err.instruction, args.as_json)

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
