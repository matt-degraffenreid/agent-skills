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
"""Audits Python codebases and codemod manifests for refactoring safety (REF01-REF06).

Enforces safe refactoring and automated codemod rules:
  REF01  God Class exceeding line, method, or field cohesion thresholds
  REF02  Boolean Flag Argument branching control flow inside a function
  REF03  Data Clump (>=3 repeated parameter names across >=3 signatures)
  REF04  Command-Query Separation (CQS) breach in query functions/methods
  REF05  Exception-for-routine-validation smell instead of Notification
  REF06  Non-idempotent codemod transform or Refactoring Boundary breach

Typical usage example:

    python3 -B check_refactoring_safety.py . --strict --json
    python3 -B check_refactoring_safety.py . --verify-idempotent --codemod codemods/rename.py --json
    python3 -B check_refactoring_safety.py . --diff-only --base-ref HEAD --strict --json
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
import tempfile
from typing import Any, NoReturn

TOOL_NAME = "check_refactoring_safety"
DEFAULT_MANIFEST_NAME = "codemod_manifest.json"
DEFAULT_MAX_CLASS_LINES = 200
DEFAULT_MAX_CLASS_METHODS = 15
DEFAULT_MAX_CLASS_FIELDS = 10
CODEMOD_TIMEOUT_SECONDS = 30
MAX_CLUMP_CLOSURES = 4096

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

EXEMPT_CLASS_BASES: frozenset[str] = frozenset({
    "Enum",
    "IntEnum",
    "StrEnum",
    "Flag",
    "IntFlag",
    "TypedDict",
    "TestCase",
    "IsolatedAsyncioTestCase",
})

CLI_ENTRYPOINT_NAMES: frozenset[str] = frozenset({
    "main",
    "_parse_args",
    "parse_args",
})

FLAG_PARAM_PREFIXES: tuple[str, ...] = (
    "is_",
    "use_",
    "enable_",
    "with_",
    "skip_",
    "force_",
)

CLUMP_EXCLUDED_PARAMS: frozenset[str] = frozenset({
    "self",
    "cls",
    "args",
    "kwargs",
    "ctx",
    "context",
})

PARAM_OBJECT_SUFFIXES: tuple[str, ...] = (
    "Params",
    "Config",
    "Spec",
    "Context",
)

QUERY_PREFIXES: tuple[str, ...] = (
    "get_",
    "is_",
    "has_",
    "find_",
    "compute_",
    "calculate_",
    "lookup_",
    "read_",
    "fetch_",
    "list_",
    "count_",
)

MUTATING_CONTAINER_METHODS: frozenset[str] = frozenset({
    "append",
    "extend",
    "insert",
    "pop",
    "clear",
    "update",
    "remove",
    "add",
    "setdefault",
    "discard",
    "popitem",
    "sort",
    "reverse",
})

UNCONDITIONAL_EXTERNAL_WRITE_METHODS: frozenset[str] = frozenset({
    "write_text",
    "write_bytes",
    "post",
    "put",
    "patch",
    "delete",
    "save",
    "commit",
})

CONTEXTUAL_DB_WRITE_METHODS: frozenset[str] = frozenset({
    "insert",
    "update",
})

LOCAL_CONTAINER_CONSTRUCTORS: frozenset[str] = frozenset({
    "list",
    "dict",
    "set",
    "deque",
    "defaultdict",
    "Counter",
    "OrderedDict",
})

VALIDATION_EXC_NAMES: frozenset[str] = frozenset({
    "ValueError",
    "ValidationError",
    "TypeError",
})

DIFF_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
TRY_STMT_TYPES: tuple[type[ast.AST], ...] = (
    (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
)
WIN_ABS_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
VALIDATION_FN_RE = re.compile(
    r"^_?(?:validate(?:_.*)?|check_.*_input|verify_.*_input)$"
)
ALLOW_LARGE_RE = re.compile(
    r"#\s*ref:\s*allow-large\s*--\s*\S+", re.IGNORECASE
)
ALLOW_FLAG_RE = re.compile(
    r"#\s*ref:\s*allow-flag\s*--\s*\S+", re.IGNORECASE
)
ALLOW_CQS_RE = re.compile(
    r"#\s*ref:\s*allow-cqs\s*--\s*\S+", re.IGNORECASE
)
ALLOW_CLUMP_RE = re.compile(
    r"#\s*ref:\s*allow-clump\s*--\s*\S+", re.IGNORECASE
)
ALLOW_THROW_RE = re.compile(
    r"#\s*ref:\s*allow-(?:throw|raise)\s*--\s*\S+", re.IGNORECASE
)
TEST_ASSERT_LINE_RE = re.compile(
    r"^\s*(?:assert\b|(?:with\s+)?(?:self\.assert[A-Za-z0-9_]*|pytest\.raises)\s*\()"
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
    """Represents a single deterministic refactoring safety audit finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `REF01` through `REF06`.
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
class DeclarativeRule:
    """Represents a compiled regex transformation rule from a codemod manifest.

    Attributes:
        pattern: The raw regular expression pattern string.
        replacement: The `re.sub` replacement template string.
        regex: The compiled regular expression object.
    """

    pattern: str
    replacement: str
    regex: re.Pattern[str]


@dataclasses.dataclass(frozen=True)
class RefactoringBoundarySpec:
    """Holds declared refactoring boundary metadata from a manifest.

    Attributes:
        structural_changes: A tuple of declared structural refactoring
            descriptions.
        behavior_changes: A tuple of declared behavioral change descriptions.
        modified_test_assertions: True if the manifest declares that test
            assertions were modified; false otherwise.
    """

    structural_changes: tuple[str, ...]
    behavior_changes: tuple[str, ...]
    modified_test_assertions: bool


@dataclasses.dataclass(frozen=True)
class PassSnapshots:
    """Holds recorded sample input and first-pass/second-pass codemod outputs.

    Attributes:
        sample_input: Optional. The inline sample input text. Defaults to None.
        pass1: Optional. The inline output after applying the transform once.
            Defaults to None.
        pass2: Optional. The inline output after applying the transform twice.
            Defaults to None.
        pass1_path: Optional. A `(display_path, resolved_path)` tuple for the
            first-pass output artifact. Defaults to None.
        pass2_path: Optional. A `(display_path, resolved_path)` tuple for the
            second-pass output artifact. Defaults to None.
    """

    sample_input: str | None = None
    pass1: str | None = None
    pass2: str | None = None
    pass1_path: tuple[str, pathlib.Path] | None = None
    pass2_path: tuple[str, pathlib.Path] | None = None


@dataclasses.dataclass(frozen=True)
class CodemodManifest:
    """Stores a loaded and validated `codemod_manifest.json` specification.

    Attributes:
        path: The resolved filesystem path to the manifest file.
        display_path: The portable relative POSIX path shown in reports.
        name: The declared codemod name, or None if omitted.
        phase: The declared refactoring phase, or None if omitted.
        idempotency_verified: True if the manifest claims idempotency was
            verified, false if explicitly unverified, or None if omitted.
        codemod_script: The declared repo-relative codemod script path, or None
            if omitted.
        target_fixtures: A tuple of `(display_path, resolved_path)` pairs for
            fixture files to test.
        rules: A tuple of compiled declarative regex transformation rules.
        snapshots: The recorded sample input and pass1/pass2 snapshots.
        refactoring_boundary: The declared refactoring boundary specification,
            or None if omitted.
    """

    path: pathlib.Path
    display_path: str
    name: str | None
    phase: str | None
    idempotency_verified: bool | None
    codemod_script: str | None
    target_fixtures: tuple[tuple[str, pathlib.Path], ...]
    rules: tuple[DeclarativeRule, ...]
    snapshots: PassSnapshots
    refactoring_boundary: RefactoringBoundarySpec | None


@dataclasses.dataclass(frozen=True)
class ParsedModule:
    """Holds the parsed AST and source lines for a Python module.

    Attributes:
        fp: The resolved filesystem path to the Python file.
        rel_path: The portable relative POSIX path shown in reports.
        tree: The parsed Python abstract syntax tree.
        source_lines: A tuple of raw source lines from the file.
    """

    fp: pathlib.Path
    rel_path: str
    tree: ast.Module
    source_lines: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class Ref06Context:
    """Holds immutable execution parameters for REF06 idempotency and boundary checks.

    Attributes:
        manifest: The loaded codemod manifest, or None if no manifest is active.
        verify_idempotent: True if active idempotency verification is enabled;
            false otherwise.
        codemod_script: The resolved path to an explicit CLI codemod script, or
            None if not provided.
        codemod_display: The portable display path of the CLI codemod script,
            or None if not provided.
        prod_py_files: A tuple of resolved non-test Python source file paths.
        target: The resolved target file or directory path being audited.
        diff_only_git_mode: True if running in git `--diff-only` mode without
            `--changed-files`; false otherwise.
        test_assertion_edits: A tuple of `(path, display_path, line_number,
            line_text)` records for modified test assertions in the git diff.
    """

    manifest: CodemodManifest | None
    verify_idempotent: bool
    codemod_script: pathlib.Path | None
    codemod_display: str | None
    prod_py_files: tuple[pathlib.Path, ...]
    target: pathlib.Path
    diff_only_git_mode: bool
    test_assertion_edits: tuple[tuple[pathlib.Path, str, int, str], ...]


@dataclasses.dataclass(frozen=True)
class FunctionSignatureRecord:
    """Captures function signature metadata for package-wide REF03 Data Clump checks.

    Attributes:
        fp: The resolved filesystem path to the defining Python module.
        rel_path: The portable relative POSIX path shown in reports.
        qualname: The qualified function or method name within the module.
        logical_key: The deduplication key identifying the logical signature.
        params: A frozenset of eligible parameter names in the signature.
        lineno: The 1-based starting line number of the definition.
        end_lineno: The 1-based ending line number of the definition.
    """

    fp: pathlib.Path
    rel_path: str
    qualname: str
    logical_key: str
    params: frozenset[str]
    lineno: int
    end_lineno: int


def _emit_fatal_json(err: FatalCliError) -> int:
    """Writes an exit-2 error payload as structured JSON to stdout."""
    payload = {
        "tool": TOOL_NAME,
        "passed": False,
        "error": err.code,
        "message": err.message,
        "instruction": err.instruction,
    }
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return 2


def _emit_fatal_text(err: FatalCliError) -> int:
    """Writes an exit-2 error payload as concise text to stderr."""
    sys.stderr.write(f"ERROR [{err.code}]: {err.message}\n")
    sys.stderr.write(f"Instruction: {err.instruction}\n")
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
        err = FatalCliError(
            "CLI_USAGE_ERROR",
            message,
            (
                f"Run `python3 -B {TOOL_NAME}.py --help` to inspect valid "
                "flags and pass an existing target path."
            ),
        )
        code = (
            _emit_fatal_json(err)
            if "--json" in raw_argv
            else _emit_fatal_text(err)
        )
        raise SystemExit(code)


def _reject_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _normalize_posix(path_str: str) -> str:
    """Normalizes a relative path string to clean POSIX form."""
    clean = path_str.strip().replace("\\", "/")
    while clean.startswith("./"):
        clean = clean[2:]
    return clean.rstrip("/")


def _read_utf8_bom_safe(fp: pathlib.Path, display_path: str) -> str:
    """Reads a UTF-8 text file stripping any leading UTF-8 BOM."""
    try:
        raw = fp.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read {display_path} as valid UTF-8: {err}",
            f"Ensure {display_path} is a readable UTF-8 text file.",
        ) from err
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


def _has_skip_dir_component(parts: Sequence[str]) -> bool:
    """Returns True if any directory segment is in SKIP_DIRS."""
    return any(part in SKIP_DIRS for part in parts[:-1])


def _is_test_py_file(fp: pathlib.Path, root: pathlib.Path | None = None) -> bool:
    """Returns True if fp is a Python test module or conftest.py."""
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


def _is_test_rel_posix(rel_posix: str) -> bool:
    """Returns True if rel_posix is a standard Python test module path."""
    norm = _normalize_posix(rel_posix)
    if not norm.endswith(".py"):
        return False
    parts = pathlib.PurePosixPath(norm).parts
    if not parts:
        return False
    if any(part.lower() in ("tests", "test") for part in parts[:-1]):
        return True
    fname = parts[-1]
    return fname.startswith("test_") or fname.endswith("_test.py")


def _has_symlink_below_root(
    raw_path: pathlib.Path,
    candidate_roots: Sequence[pathlib.Path],
) -> bool:
    """Returns True if raw_path or any component below an audited root is a symlink."""
    if raw_path.is_symlink():
        return True
    abs_lex = pathlib.Path(os.path.abspath(str(raw_path)))
    raw_abs = (
        raw_path if raw_path.is_absolute() else (pathlib.Path.cwd() / raw_path)
    )
    resolved_roots = tuple(r.resolve() for r in candidate_roots)

    for cand_path in (abs_lex, raw_abs):
        for base in candidate_roots:
            base_lex = pathlib.Path(os.path.abspath(str(base)))
            try:
                rel = cand_path.relative_to(base_lex)
            except ValueError:
                continue
            cur = base_lex
            for part in rel.parts:
                if part in ("", "."):
                    continue
                if part == "..":
                    break
                cur = cur / part
                if cur.is_symlink():
                    return True

        # Also catch paths entering an audited root via an external symlink alias.
        parts = cand_path.parts
        if len(parts) >= 2:
            cur = pathlib.Path(parts[0])
            entered_root = False
            for part in parts[1:]:
                if part in ("", "."):
                    continue
                if part == "..":
                    break
                cur = cur / part
                if entered_root and cur.is_symlink():
                    return True
                if not entered_root:
                    try:
                        cur_res = cur.resolve(strict=False)
                    except OSError:
                        continue
                    if any(cur_res.is_relative_to(rr) for rr in resolved_roots):
                        entered_root = True
    return False


def _check_symlink_escape(
    raw_path: pathlib.Path,
    audited_root: pathlib.Path,
    label: str,
    raw_root: pathlib.Path | None = None,
) -> pathlib.Path:
    """Resolves raw_path and fails closed with SYMLINK_ESCAPE if a symlink escapes."""
    root_res = audited_root.resolve()
    roots_to_check: tuple[pathlib.Path, ...] = (
        (root_res, raw_root) if raw_root is not None else (root_res,)
    )
    symlink_involved = _has_symlink_below_root(raw_path, roots_to_check)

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
            f"{label} resolves outside the audited root.",
            f"Keep {label} strictly inside the audited repository root.",
        )
    return resolved


def _check_confined_path(
    raw_path: pathlib.Path,
    audited_root: pathlib.Path,
    label: str,
    raw_root: pathlib.Path | None = None,
) -> pathlib.Path:
    """Resolves raw_path and enforces strict confinement inside audited_root."""
    resolved = _check_symlink_escape(
        raw_path, audited_root, label, raw_root=raw_root
    )
    if not resolved.is_relative_to(audited_root.resolve()):
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"{label} resolves outside the audited root.",
            f"Keep {label} strictly inside the audited repository root.",
        )
    return resolved


def _resolve_manifest_in_repo_path(
    raw_path: str,
    repo_root: pathlib.Path,
    field_name: str,
) -> pathlib.Path:
    """Resolves a manifest-referenced file strictly inside repo_root (exit 2)."""
    cleaned = raw_path.strip()
    if not cleaned:
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest field `{field_name}` contains an empty path.",
            f"Provide a non-empty repo-relative path for `{field_name}`.",
        )
    posix_raw = cleaned.replace("\\", "/")
    pure = pathlib.PurePosixPath(posix_raw)
    if pure.is_absolute() or WIN_ABS_PATH_RE.match(posix_raw):
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"Manifest path `{field_name}` ({raw_path!r}) escapes repository root.",
            f"Use a relative path strictly inside the audited root for `{field_name}`.",
        )
    if ".." in pure.parts:
        raise FatalCliError(
            "SYMLINK_ESCAPE",
            f"Manifest path `{field_name}` ({raw_path!r}) traverses outside repository root.",
            f"Remove `..` traversal from `{field_name}` so it stays inside the root.",
        )
    cand = repo_root.resolve() / _normalize_posix(posix_raw)
    resolved = _check_confined_path(cand, repo_root, field_name)
    if not resolved.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"Manifest path `{field_name}` ({raw_path!r}) is not a regular file.",
            f"Point `{field_name}` to an existing regular file inside the repository.",
        )
    return resolved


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


def _display_path_for(
    fp: pathlib.Path,
    target: pathlib.Path,
    secondary_roots: Sequence[pathlib.Path] = (),
) -> str:
    """Computes a portable relative POSIX path without leaking host paths."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
    elif resolved.is_relative_to(target_res):
        return resolved.relative_to(target_res).as_posix()

    for sec in secondary_roots:
        sec_res = sec.resolve()
        if sec_res.is_file():
            if resolved == sec_res:
                return resolved.name
        elif resolved.is_relative_to(sec_res):
            return f"{sec_res.name}/{resolved.relative_to(sec_res).as_posix()}"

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
) -> ParsedModule:
    """Reads and parses a Python file as UTF-8 (BOM-safe), exit 2 on failure."""
    source = _read_utf8_bom_safe(fp, rel_path)
    try:
        tree = ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "SYNTAX_ERROR",
            f"Could not parse Python syntax in {rel_path}: {err}",
            f"Fix syntax errors or null bytes in {rel_path} before re-running.",
        ) from err
    return ParsedModule(
        fp=fp,
        rel_path=rel_path,
        tree=tree,
        source_lines=tuple(source.splitlines()),
    )


def _validate_regex_replacement(
    compiled: re.Pattern[str],
    replacement: str,
) -> list[str]:
    """Validates a Python re.sub replacement template, returning error messages."""
    errors: list[str] = []
    idx = 0
    length = len(replacement)
    while idx < length:
        if replacement[idx] != "\\":
            idx += 1
            continue
        if idx + 1 >= length:
            errors.append("bad escape (trailing backslash at end of replacement)")
            break
        ch = replacement[idx + 1]
        if ch == "\\" or ch in "abfnrtv":
            idx += 2
            continue
        if ch == "g":
            if idx + 2 >= length or replacement[idx + 2] != "<":
                errors.append(f"missing '<' after \\g at position {idx}")
                idx += 2
                continue
            close = replacement.find(">", idx + 3)
            if close == -1:
                errors.append(f"unterminated group reference at position {idx}")
                break
            ref = replacement[idx + 3 : close]
            if not ref:
                errors.append(f"missing group name in \\g<> at position {idx}")
            elif ref.isascii() and (
                ref.isdigit()
                or (ref[0] in "+-" and len(ref) > 1 and ref[1:].isdigit())
            ):
                gnum = int(ref)
                if gnum < 0 or gnum > compiled.groups:
                    errors.append(
                        f"invalid group reference {gnum} at position {idx}"
                    )
            elif not ref.isidentifier():
                errors.append(f"invalid group name {ref!r} at position {idx}")
            elif ref not in compiled.groupindex:
                errors.append(f"unknown group name {ref!r} at position {idx}")
            idx = close + 1
            continue
        if ch in "0123456789":
            if ch == "0":
                end = idx + 2
                while (
                    end < length
                    and end - (idx + 1) < 3
                    and replacement[end] in "01234567"
                ):
                    end += 1
                idx = end
                continue
            if (
                idx + 3 < length
                and replacement[idx + 1] in "01234567"
                and replacement[idx + 2] in "01234567"
                and replacement[idx + 3] in "01234567"
            ):
                oct_str = replacement[idx + 1 : idx + 4]
                if int(oct_str, 8) > 0o377:
                    errors.append(
                        f"octal escape \\{oct_str} outside range 0-0o377 at position {idx}"
                    )
                idx += 4
                continue
            end = idx + 2
            if end < length and replacement[end] in "0123456789":
                end += 1
            gnum = int(replacement[idx + 1 : end])
            if gnum < 1 or gnum > compiled.groups:
                errors.append(
                    f"invalid group reference {gnum} at position {idx}"
                )
            idx = end
            continue
        if ch.isascii() and ch.isalpha():
            errors.append(f"bad escape \\{ch} at position {idx}")
        idx += 2
    return errors


def _load_manifest(
    manifest_path: pathlib.Path,
    display_path: str,
    repo_root: pathlib.Path,
) -> CodemodManifest:
    """Loads and validates codemod_manifest.json (fail-closed exit 2)."""
    if not manifest_path.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"Manifest path is not a regular file: {display_path}",
            "Pass a regular codemod_manifest.json file path to --manifest.",
        )
    raw_text = _read_utf8_bom_safe(manifest_path, display_path)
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
            f"Manifest {display_path} root must be a JSON object.",
            "Define codemod_manifest.json as a top-level JSON object.",
        )

    def opt_str(key: str) -> str | None:
        if key not in parsed or parsed[key] is None:
            return None
        val = parsed[key]
        if not isinstance(val, str):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} field `{key}` must be a string.",
                f"Set `{key}` to a valid string value in {display_path}.",
            )
        return val

    name = opt_str("name")
    phase = opt_str("phase")
    codemod_script = opt_str("codemod_script")
    sample_input = opt_str("sample_input")
    pass1 = opt_str("pass1")
    pass2 = opt_str("pass2")

    idempotency_verified: bool | None = None
    if "idempotency_verified" in parsed and parsed["idempotency_verified"] is not None:
        raw_idem = parsed["idempotency_verified"]
        if not isinstance(raw_idem, bool):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} field `idempotency_verified` must be a boolean.",
                "Set `idempotency_verified` to true or false in codemod_manifest.json.",
            )
        idempotency_verified = raw_idem

    target_fixtures: list[tuple[str, pathlib.Path]] = []
    if "target_fixtures" in parsed and parsed["target_fixtures"] is not None:
        raw_fix = parsed["target_fixtures"]
        if not isinstance(raw_fix, list) or not all(
            isinstance(item, str) for item in raw_fix
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} field `target_fixtures` must be a list of path strings.",
                "Set `target_fixtures` to a JSON array of repo-relative file paths.",
            )
        for idx, rel_fix in enumerate(raw_fix):
            res_fix = _resolve_manifest_in_repo_path(
                rel_fix, repo_root, f"target_fixtures[{idx}]"
            )
            target_fixtures.append((_normalize_posix(rel_fix), res_fix))

    rules: list[DeclarativeRule] = []
    if "rules" in parsed and parsed["rules"] is not None:
        raw_rules = parsed["rules"]
        if not isinstance(raw_rules, list):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} field `rules` must be a list of rule objects.",
                "Set `rules` to an array of `{\"pattern\": ..., \"replacement\": ...}` objects.",
            )
        for idx, entry in enumerate(raw_rules):
            if not isinstance(entry, dict):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Manifest {display_path} entry `rules[{idx}]` must be a JSON object.",
                    "Represent each declarative rule with `pattern` and `replacement` strings.",
                )
            pat = entry.get("pattern")
            rep = entry.get("replacement")
            if not isinstance(pat, str) or not isinstance(rep, str):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Manifest {display_path} entry `rules[{idx}]` requires "
                        "string `pattern` and `replacement` fields."
                    ),
                    "Provide string `pattern` and `replacement` values for every rule.",
                )
            try:
                compiled = re.compile(pat)
            except re.error as err:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Invalid regular expression in `rules[{idx}].pattern`: {err}",
                    f"Fix the regex syntax in `rules[{idx}].pattern` inside {display_path}.",
                ) from err
            rep_errors = _validate_regex_replacement(compiled, rep)
            if rep_errors:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Invalid regex replacement template in `rules[{idx}].replacement`: {'; '.join(rep_errors)}",
                    f"Fix the group reference or escape syntax in `rules[{idx}].replacement` inside {display_path}.",
                )
            rules.append(DeclarativeRule(pattern=pat, replacement=rep, regex=compiled))

    pass1_path: tuple[str, pathlib.Path] | None = None
    raw_p1_path = opt_str("pass1_path")
    if raw_p1_path is not None:
        pass1_path = (
            _normalize_posix(raw_p1_path),
            _resolve_manifest_in_repo_path(raw_p1_path, repo_root, "pass1_path"),
        )

    pass2_path: tuple[str, pathlib.Path] | None = None
    raw_p2_path = opt_str("pass2_path")
    if raw_p2_path is not None:
        pass2_path = (
            _normalize_posix(raw_p2_path),
            _resolve_manifest_in_repo_path(raw_p2_path, repo_root, "pass2_path"),
        )

    rb_spec: RefactoringBoundarySpec | None = None
    if "refactoring_boundary" in parsed and parsed["refactoring_boundary"] is not None:
        raw_rb = parsed["refactoring_boundary"]
        if not isinstance(raw_rb, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} field `refactoring_boundary` must be a JSON object.",
                "Set `refactoring_boundary` to an object with structural/behavior change lists.",
            )
        raw_struct = raw_rb.get("structural_changes", [])
        raw_behav = raw_rb.get("behavior_changes", [])
        raw_mod_assert = raw_rb.get("modified_test_assertions", False)
        if not isinstance(raw_struct, list) or not all(
            isinstance(x, str) for x in raw_struct
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                "Field `refactoring_boundary.structural_changes` must be a list of strings.",
                "Provide a JSON array of changed structural file paths or descriptions.",
            )
        if not isinstance(raw_behav, list) or not all(
            isinstance(x, str) for x in raw_behav
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                "Field `refactoring_boundary.behavior_changes` must be a list of strings.",
                "Provide a JSON array of behavior changes (empty for pure refactoring).",
            )
        if not isinstance(raw_mod_assert, bool):
            raise FatalCliError(
                "INVALID_MANIFEST",
                "Field `refactoring_boundary.modified_test_assertions` must be a boolean.",
                "Set `modified_test_assertions` to true or false.",
            )
        rb_spec = RefactoringBoundarySpec(
            structural_changes=tuple(x.strip() for x in raw_struct if x.strip()),
            behavior_changes=tuple(x.strip() for x in raw_behav if x.strip()),
            modified_test_assertions=raw_mod_assert,
        )

    return CodemodManifest(
        path=manifest_path.resolve(),
        display_path=display_path,
        name=name,
        phase=phase,
        idempotency_verified=idempotency_verified,
        codemod_script=codemod_script,
        target_fixtures=tuple(target_fixtures),
        rules=tuple(rules),
        snapshots=PassSnapshots(
            sample_input=sample_input,
            pass1=pass1,
            pass2=pass2,
            pass1_path=pass1_path,
            pass2_path=pass2_path,
        ),
        refactoring_boundary=rb_spec,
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
) -> tuple[dict[pathlib.Path, set[int] | None], list[tuple[pathlib.Path, str, int, str]]]:
    """Parses `git diff -M --unified=0` into line maps and test assertion edits."""
    changed: dict[pathlib.Path, set[int] | None] = {}
    test_assertion_edits: list[tuple[pathlib.Path, str, int, str]] = []
    cur_file: pathlib.Path | None = None
    cur_rel: str = ""
    prev_rel: str = ""
    deleted_test_file: tuple[pathlib.Path, str] | None = None
    pending_full_file = False
    cur_new_line = 1
    cur_old_line = 1

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            cur_file = None
            cur_rel = ""
            prev_rel = ""
            deleted_test_file = None
            pending_full_file = False
        elif line.startswith(("rename to ", "copy to ")):
            target_rel = _unquote_git_path(line.split(" ", 2)[2].strip())
            if target_rel:
                cur_rel = _normalize_posix(target_rel)
                cur_file = (git_root / target_rel).resolve()
                changed[cur_file] = None
                pending_full_file = True
        elif line.startswith("--- "):
            raw_src = _unquote_git_path(line[4:].split("\t", 1)[0])
            if raw_src != "/dev/null":
                if raw_src.startswith("a/"):
                    raw_src = raw_src[2:]
                prev_rel = _normalize_posix(raw_src)
        elif line.startswith("+++ "):
            raw_target = _unquote_git_path(line[4:].split("\t", 1)[0])
            if raw_target == "/dev/null":
                cur_file = None
                cur_rel = ""
                if prev_rel and _is_test_rel_posix(prev_rel):
                    deleted_test_file = (
                        (git_root / prev_rel).resolve(strict=False),
                        prev_rel,
                    )
                continue
            deleted_test_file = None
            if raw_target.startswith("b/"):
                raw_target = raw_target[2:]
            cur_rel = _normalize_posix(raw_target)
            cur_file = (git_root / raw_target).resolve()
            if pending_full_file:
                changed[cur_file] = None
            elif cur_file not in changed:
                changed[cur_file] = set()
        elif (cur_file is not None or deleted_test_file is not None) and line.startswith("@@ "):
            match = DIFF_HUNK_RE.match(line)
            if not match:
                continue
            old_start = int(match.group(1))
            new_start = int(match.group(3))
            new_count = int(match.group(4)) if match.group(4) is not None else 1
            cur_old_line = max(1, old_start)
            cur_new_line = max(1, new_start)
            if cur_file is not None:
                cur_lines = changed.get(cur_file)
                if isinstance(cur_lines, set):
                    if new_count == 0:
                        cur_lines.add(max(1, new_start))
                    else:
                        cur_lines.update(range(new_start, new_start + new_count))
        elif deleted_test_file is not None:
            if line.startswith("-") and not line.startswith("--- "):
                content = line[1:]
                if TEST_ASSERT_LINE_RE.match(content):
                    test_assertion_edits.append(
                        (
                            deleted_test_file[0],
                            deleted_test_file[1],
                            cur_old_line,
                            content.strip(),
                        )
                    )
                cur_old_line += 1
        elif cur_file is not None and _is_test_rel_posix(cur_rel):
            if line.startswith("+") and not line.startswith("+++ "):
                content = line[1:]
                if TEST_ASSERT_LINE_RE.match(content):
                    test_assertion_edits.append(
                        (cur_file, cur_rel, cur_new_line, content.strip())
                    )
                cur_new_line += 1
            elif line.startswith("-") and not line.startswith("--- "):
                content = line[1:]
                if TEST_ASSERT_LINE_RE.match(content):
                    test_assertion_edits.append(
                        (cur_file, cur_rel, cur_new_line, content.strip())
                    )
                cur_old_line += 1
            elif not line.startswith("\\"):
                cur_new_line += 1
                cur_old_line += 1
    return changed, test_assertion_edits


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


def _validate_base_ref(base_ref: str) -> None:
    """Rejects empty, whitespace, or leading-dash --base-ref values."""
    if (
        not base_ref
        or not base_ref.strip()
        or base_ref.strip().startswith("-")
        or any(ch.isspace() for ch in base_ref)
    ):
        raise FatalCliError(
            "INVALID_BASE_REF",
            f"Invalid `--base-ref` value {base_ref!r}; must not be empty or start with '-'.",
            "Pass a valid git commit SHA, tag, or branch name to --base-ref.",
        )


def _collect_git_diff_for_roots(
    roots: Sequence[pathlib.Path],
    base_ref: str,
) -> tuple[dict[pathlib.Path, set[int] | None], list[tuple[pathlib.Path, str, int, str]]]:
    """Collects tracked+untracked diff maps and test assertion edits (fail-closed)."""
    _validate_base_ref(base_ref)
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
    all_assertion_edits: list[tuple[pathlib.Path, str, int, str]] = []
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
                dmap, aedits = _parse_unified_diff(proc.stdout, groot)
                _merge_diff_maps(combined, dmap)
                all_assertion_edits.extend(aedits)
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
                    "--",
                ],
            )
            if proc.returncode != 0:
                raise FatalCliError(
                    "GIT_DIFF_ERROR",
                    proc.stderr.strip() or f"git diff {base_ref} failed.",
                    "Verify --base-ref and git repository status.",
                )
            dmap, aedits = _parse_unified_diff(proc.stdout, groot)
            _merge_diff_maps(combined, dmap)
            all_assertion_edits.extend(aedits)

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

    return combined, all_assertion_edits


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


def _decorator_tail_name(dec: ast.expr) -> str | None:
    """Extracts the base/attribute name of a decorator expression."""
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _is_overload_func(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Returns True if function carries an @overload decorator."""
    return any(_decorator_tail_name(d) == "overload" for d in fn.decorator_list)


def _is_dataclass_class(cls: ast.ClassDef) -> bool:
    """Returns True if class carries a @dataclass decorator."""
    return any(_decorator_tail_name(d) == "dataclass" for d in cls.decorator_list)


def _base_tail_name(base: ast.expr) -> str | None:
    """Extracts the leaf name of a class base expression."""
    if isinstance(base, ast.Subscript):
        return _base_tail_name(base.value)
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    return None


def _has_comment_marker(
    source_lines: Sequence[str],
    start_line: int,
    end_line: int,
    pattern: re.Pattern[str],
) -> bool:
    """Checks 1-indexed source lines [start_line..end_line] for a comment marker."""
    lo = max(1, start_line)
    hi = min(len(source_lines), end_line)
    for ln in range(lo, hi + 1):
        if pattern.search(source_lines[ln - 1]):
            return True
    return False


def _header_start_line(
    node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
) -> int:
    """Returns the earliest line among decorators or the def/class header."""
    if node.decorator_list:
        return min(
            min(d.lineno for d in node.decorator_list),
            node.lineno,
        )
    return node.lineno


def _iter_own_scope_nodes(stmts: Sequence[ast.stmt]) -> list[ast.AST]:
    """Iteratively yields AST nodes inside stmts skipping nested defs/classes."""
    result: list[ast.AST] = []
    stack: list[ast.AST] = list(reversed(stmts))
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        result.append(cur)
        children = list(ast.iter_child_nodes(cur))
        for child in reversed(children):
            stack.append(child)
    return result


def _collect_self_attr_targets(target: ast.expr, self_name: str, out: set[str]) -> None:
    """Collects self.<attr> field names from an assignment target expression."""
    stack: list[ast.expr] = [target]
    while stack:
        cur = stack.pop()
        if (
            isinstance(cur, ast.Attribute)
            and isinstance(cur.value, ast.Name)
            and cur.value.id == self_name
        ):
            out.add(cur.attr)
        elif isinstance(cur, (ast.Tuple, ast.List)):
            stack.extend(cur.elts)
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)


def _is_classvar_annotation(annotation: ast.expr | None) -> bool:
    """Returns True if annotation is typing.ClassVar / ClassVar[...]."""
    if annotation is None:
        return False
    if isinstance(annotation, ast.Subscript):
        return _is_classvar_annotation(annotation.value)
    if isinstance(annotation, ast.Name):
        return annotation.id == "ClassVar"
    if isinstance(annotation, ast.Attribute):
        return annotation.attr == "ClassVar"
    return False


def _iter_compound_child_stmts(stmt: ast.AST) -> list[ast.stmt]:
    """Returns direct child statements of a compound statement in source order."""
    if isinstance(stmt, (ast.If, ast.For, ast.AsyncFor, ast.While)):
        return [*stmt.body, *stmt.orelse]
    if isinstance(stmt, (ast.With, ast.AsyncWith)):
        return list(stmt.body)
    if isinstance(stmt, TRY_STMT_TYPES):
        children: list[ast.stmt] = list(stmt.body)
        for handler in stmt.handlers:
            children.extend(handler.body)
        children.extend(stmt.orelse)
        children.extend(stmt.finalbody)
        return children
    if isinstance(stmt, ast.Match):
        children = []
        for case in stmt.cases:
            children.extend(case.body)
        return children
    return []


def _iter_class_own_stmts(body: Sequence[ast.stmt]) -> list[ast.stmt]:
    """Iterates statements directly belonging to a class (entering compound blocks)."""
    result: list[ast.stmt] = []
    stack: list[ast.stmt] = list(reversed(body))
    while stack:
        stmt = stack.pop()
        result.append(stmt)
        if not isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in reversed(_iter_compound_child_stmts(stmt)):
                stack.append(child)
    return result


def _count_class_fields(cls: ast.ClassDef) -> int:
    """Counts distinct class AnnAssign fields and self.<attr> in __init__."""
    fields: set[str] = set()
    for stmt in _iter_class_own_stmts(cls.body):
        if (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and not _is_classvar_annotation(stmt.annotation)
        ):
            fields.add(stmt.target.id)
        elif isinstance(stmt, ast.FunctionDef) and stmt.name == "__init__":
            self_name = stmt.args.args[0].arg if stmt.args.args else "self"
            for node in _iter_own_scope_nodes(stmt.body):
                if isinstance(node, ast.Assign):
                    for tgt in node.targets:
                        _collect_self_attr_targets(tgt, self_name, fields)
                elif isinstance(node, ast.AnnAssign):
                    _collect_self_attr_targets(node.target, self_name, fields)
    return len(fields)


def _audit_ref01_module(
    mod: ParsedModule,
    max_lines: int,
    max_methods: int,
    max_fields: int,
) -> list[Finding]:
    """Audits REF01: God Class exceeding line, method, or field thresholds."""
    tree = mod.tree
    source_lines = mod.source_lines
    rel_path = mod.rel_path
    findings: list[Finding] = []
    stack: list[ast.AST] = list(reversed(tree.body))
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.ClassDef):
            base_names = {
                bname
                for b in cur.bases
                if (bname := _base_tail_name(b)) is not None
            }
            is_exempt_base = bool(base_names & EXEMPT_CLASS_BASES)
            hdr_start = _header_start_line(cur)
            is_comment_exempt = _has_comment_marker(
                source_lines, hdr_start - 1, cur.lineno, ALLOW_LARGE_RE
            )
            if not is_exempt_base and not is_comment_exempt:
                end_ln = cur.end_lineno if cur.end_lineno is not None else cur.lineno
                cls_lines = end_ln - cur.lineno + 1
                method_count = sum(
                    1
                    for stmt in _iter_class_own_stmts(cur.body)
                    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and not _is_overload_func(stmt)
                )
                field_count = _count_class_fields(cur)

                breaches: list[str] = []
                if cls_lines > max_lines:
                    breaches.append(f"lines={cls_lines}>{max_lines}")
                if method_count > max_methods:
                    breaches.append(f"methods={method_count}>{max_methods}")
                if field_count > max_fields:
                    breaches.append(f"fields={field_count}>{max_fields}")

                if breaches:
                    findings.append(
                        Finding(
                            severity="WARNING",
                            code="REF01",
                            wall="W3-MonolithLifecycle",
                            path=f"{rel_path}:{cur.lineno}",
                            message=(
                                f"Class {cur.name!r} exceeds cohesion limits "
                                f"({', '.join(breaches)})."
                            ),
                            instruction=(
                                f"Decompose {cur.name!r} by grouping cohesive "
                                "methods and extracting focused collaborator "
                                "classes with covering tests (or justify with "
                                "`# ref: allow-large -- <reason>`)."
                            ),
                            span_start=cur.lineno,
                            span_end=end_ln,
                        )
                    )
            for child in reversed(cur.body):
                stack.append(child)
        elif isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in reversed(cur.body):
                stack.append(child)
        else:
            for child in reversed(_iter_compound_child_stmts(cur)):
                stack.append(child)
    return findings


def _is_bool_annotation(annotation: ast.expr) -> bool:
    """Returns True if annotation denotes bool or Optional[bool] / bool | None."""
    if isinstance(annotation, ast.Name):
        return annotation.id == "bool"
    if isinstance(annotation, ast.Attribute):
        return annotation.attr == "bool"
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        cleaned = annotation.value.replace(" ", "")
        return cleaned in {
            "bool",
            "Optional[bool]",
            "bool|None",
            "None|bool",
            "Union[bool,None]",
            "Union[None,bool]",
        }
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        sides = (annotation.left, annotation.right)
        has_bool = any(_is_bool_annotation(s) for s in sides)
        has_none = any(
            isinstance(s, ast.Constant) and s.value is None for s in sides
        )
        return has_bool and has_none
    if isinstance(annotation, ast.Subscript):
        base = _base_tail_name(annotation.value)
        if base == "Optional":
            return _is_bool_annotation(annotation.slice)
        if base == "Union" and isinstance(annotation.slice, ast.Tuple):
            elts = annotation.slice.elts
            if len(elts) == 2:
                has_bool = any(_is_bool_annotation(e) for e in elts)
                has_none = any(
                    isinstance(e, ast.Constant) and e.value is None for e in elts
                )
                return has_bool and has_none
    return False


def _is_non_bool_literal_default(default: ast.expr | None) -> bool:
    """Returns True if default is an explicit non-bool, non-None literal."""
    if default is None:
        return False
    if isinstance(default, ast.Constant):
        if default.value is None or isinstance(default.value, bool):
            return False
        return True
    if isinstance(default, (ast.List, ast.Dict, ast.Tuple, ast.Set)):
        return True
    if isinstance(default, ast.UnaryOp) and isinstance(
        default.op, (ast.USub, ast.UAdd)
    ):
        return isinstance(default.operand, ast.Constant) and not isinstance(
            default.operand.value, bool
        )
    return False


def _extract_bool_flag_params(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[str]:
    """Extracts candidate boolean flag parameter names from fn signature."""
    pos_args = [*fn.args.posonlyargs, *fn.args.args]
    pos_defaults: list[ast.expr | None] = [None] * (
        len(pos_args) - len(fn.args.defaults)
    ) + list(fn.args.defaults)

    all_pairs: list[tuple[ast.arg, ast.expr | None]] = list(
        zip(pos_args, pos_defaults)
    ) + list(zip(fn.args.kwonlyargs, fn.args.kw_defaults))

    flag_params: list[str] = []
    for arg, default in all_pairs:
        pname = arg.arg
        if pname in ("self", "cls"):
            continue
        ann = arg.annotation
        if ann is not None:
            if _is_bool_annotation(ann):
                flag_params.append(pname)
            continue
        if isinstance(default, ast.Constant) and isinstance(default.value, bool):
            flag_params.append(pname)
            continue
        if pname.lower().startswith(FLAG_PARAM_PREFIXES) and not _is_non_bool_literal_default(
            default
        ):
            flag_params.append(pname)
    return flag_params


def _test_branches_on_param(test: ast.expr, param_name: str) -> bool:
    """Returns True if a boolean/conditional test expression branches on param."""
    stack: list[ast.expr] = [test]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            if cur.id == param_name:
                return True
        elif isinstance(cur, ast.UnaryOp) and isinstance(cur.op, ast.Not):
            stack.append(cur.operand)
        elif isinstance(cur, ast.BoolOp):
            stack.extend(cur.values)
        elif isinstance(cur, ast.Compare):
            if all(
                isinstance(op, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq))
                for op in cur.ops
            ):
                if isinstance(cur.left, ast.Name) and cur.left.id == param_name:
                    return True
                for comp in cur.comparators:
                    if isinstance(comp, ast.Name) and comp.id == param_name:
                        return True
        elif isinstance(cur, ast.IfExp):
            stack.append(cur.test)
        elif (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Name)
            and cur.func.id == "bool"
            and len(cur.args) == 1
        ):
            stack.append(cur.args[0])
    return False


def _match_subject_branches_on_param(subject: ast.expr, param_name: str) -> bool:
    """Returns True if an ast.Match subject branches directly on param."""
    stack: list[ast.expr] = [subject]
    while stack:
        cur = stack.pop()
        if _test_branches_on_param(cur, param_name):
            return True
        if isinstance(cur, (ast.Tuple, ast.List, ast.Set)):
            stack.extend(cur.elts)
        elif isinstance(cur, ast.Dict):
            stack.extend(cur.values)
            stack.extend(k for k in cur.keys if k is not None)
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)
    return False


def _audit_ref02_module(mod: ParsedModule) -> list[Finding]:
    """Audits REF02: Boolean Flag Argument branching inside function body."""
    tree = mod.tree
    source_lines = mod.source_lines
    rel_path = mod.rel_path
    findings: list[Finding] = []
    stack: list[tuple[ast.AST, str | None]] = [
        (stmt, None) for stmt in reversed(tree.body)
    ]
    while stack:
        cur, cls_name = stack.pop()
        if isinstance(cur, ast.ClassDef):
            for child in reversed(cur.body):
                stack.append((child, cur.name))
            continue
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not _is_overload_func(cur) and cur.name not in CLI_ENTRYPOINT_NAMES:
                hdr_start = _header_start_line(cur)
                body_start = cur.body[0].lineno if cur.body else cur.lineno
                if not _has_comment_marker(
                    source_lines, hdr_start - 1, body_start, ALLOW_FLAG_RE
                ):
                    candidates = _extract_bool_flag_params(cur)
                    if candidates:
                        branched: list[str] = []
                        own_nodes = _iter_own_scope_nodes(cur.body)
                        branch_tests: list[ast.expr] = []
                        match_subjects: list[ast.expr] = []
                        for node in own_nodes:
                            if isinstance(node, (ast.If, ast.IfExp)):
                                branch_tests.append(node.test)
                            elif isinstance(node, ast.Match):
                                match_subjects.append(node.subject)
                            elif (
                                isinstance(node, ast.match_case)
                                and node.guard is not None
                            ):
                                branch_tests.append(node.guard)
                        for pname in candidates:
                            if any(
                                _test_branches_on_param(t, pname)
                                for t in branch_tests
                            ) or any(
                                _match_subject_branches_on_param(s, pname)
                                for s in match_subjects
                            ):
                                branched.append(pname)
                        if branched:
                            end_ln = (
                                cur.end_lineno
                                if cur.end_lineno is not None
                                else cur.lineno
                            )
                            qname = (
                                f"{cls_name}.{cur.name}" if cls_name else cur.name
                            )
                            formatted = ", ".join(repr(p) for p in branched)
                            findings.append(
                                Finding(
                                    severity="WARNING",
                                    code="REF02",
                                    wall="W3-MonolithLifecycle",
                                    path=f"{rel_path}:{cur.lineno}",
                                    message=(
                                        f"Function {qname!r} uses boolean flag "
                                        f"argument(s) ({formatted}) to branch "
                                        "control flow."
                                    ),
                                    instruction=(
                                        f"Split {qname!r} into separate "
                                        "intention-revealing functions or "
                                        "derive behavior from a domain object "
                                        "(or justify with `# ref: allow-flag -- <reason>`)."
                                    ),
                                    span_start=cur.lineno,
                                    span_end=end_ln,
                                )
                            )
            for child in reversed(cur.body):
                stack.append((child, None))
            continue
        for child in reversed(_iter_compound_child_stmts(cur)):
            stack.append((child, cls_name))
    return findings


def _collect_signatures_for_ref03(
    mod: ParsedModule,
) -> tuple[list[FunctionSignatureRecord], dict[str, tuple[str, ...]]]:
    """Collects non-exempt function/method signatures and class bases for REF03."""
    tree = mod.tree
    source_lines = mod.source_lines
    fp = mod.fp
    rel_path = mod.rel_path
    records: list[FunctionSignatureRecord] = []
    class_bases: dict[str, tuple[str, ...]] = {}
    stack: list[tuple[ast.AST, ast.ClassDef | None]] = [
        (stmt, None) for stmt in reversed(tree.body)
    ]
    while stack:
        cur, enclosing_cls = stack.pop()
        if isinstance(cur, ast.ClassDef):
            bases = tuple(
                bname
                for b in cur.bases
                if (bname := _base_tail_name(b)) is not None
                and bname not in ("object", "Protocol", "ABC", "Generic")
            )
            if bases:
                class_bases[cur.name] = bases
            for child in reversed(cur.body):
                stack.append((child, cur))
            continue
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not _is_overload_func(cur):
                skip_param_obj_init = False
                if cur.name == "__init__" and enclosing_cls is not None:
                    if _is_dataclass_class(enclosing_cls) or enclosing_cls.name.endswith(
                        PARAM_OBJECT_SUFFIXES
                    ):
                        skip_param_obj_init = True
                hdr_start = _header_start_line(cur)
                body_start = cur.body[0].lineno if cur.body else cur.lineno
                is_exempt = skip_param_obj_init or _has_comment_marker(
                    source_lines, hdr_start - 1, body_start, ALLOW_CLUMP_RE
                )
                if not is_exempt:
                    all_args = [
                        *cur.args.posonlyargs,
                        *cur.args.args,
                        *cur.args.kwonlyargs,
                    ]
                    param_set = frozenset(
                        a.arg
                        for a in all_args
                        if a.arg not in CLUMP_EXCLUDED_PARAMS
                    )
                    if len(param_set) >= 3:
                        if enclosing_cls is not None:
                            qualname = f"{enclosing_cls.name}.{cur.name}"
                            if cur.name == "__init__":
                                logical_key = f"init:{enclosing_cls.name}"
                            else:
                                logical_key = f"method:{cur.name}"
                        else:
                            qualname = cur.name
                            logical_key = f"func:{rel_path}:{cur.name}"
                        end_ln = (
                            cur.end_lineno
                            if cur.end_lineno is not None
                            else cur.lineno
                        )
                        records.append(
                            FunctionSignatureRecord(
                                fp=fp,
                                rel_path=rel_path,
                                qualname=qualname,
                                logical_key=logical_key,
                                params=param_set,
                                lineno=cur.lineno,
                                end_lineno=end_ln,
                            )
                        )
            for child in reversed(cur.body):
                stack.append((child, None))
            continue
        for child in reversed(_iter_compound_child_stmts(cur)):
            stack.append((child, enclosing_cls))
    return records, class_bases


def _resolve_root_init_class(
    cls_name: str,
    class_bases: dict[str, tuple[str, ...]],
) -> str:
    """Resolves a subclass name to its highest ancestor in class_bases."""
    cur = cls_name
    visited: set[str] = {cur}
    while cur in class_bases:
        parent = class_bases[cur][0]
        if parent in visited:
            break
        visited.add(parent)
        cur = parent
    return cur


def _audit_ref03_package(
    signatures: Sequence[FunctionSignatureRecord],
    class_bases: dict[str, tuple[str, ...]],
    diff_map: dict[pathlib.Path, set[int] | None] | None,
) -> list[Finding]:
    """Finds maximal Data Clumps (>=3 params across >=3 logical signatures)."""
    if len(signatures) < 3:
        return []

    normalized_sigs: list[FunctionSignatureRecord] = []
    for sig in signatures:
        if sig.logical_key.startswith("init:"):
            cls_name = sig.logical_key[5:]
            root_cls = _resolve_root_init_class(cls_name, class_bases)
            if root_cls != cls_name:
                sig = dataclasses.replace(sig, logical_key=f"init:{root_cls}")
        normalized_sigs.append(sig)
    signatures = normalized_sigs

    param_to_keys: dict[str, set[str]] = {}
    for sig in signatures:
        for pname in sig.params:
            param_to_keys.setdefault(pname, set()).add(sig.logical_key)

    frequent_params = frozenset(
        pname for pname, keys in param_to_keys.items() if len(keys) >= 3
    )
    if len(frequent_params) < 3:
        return []

    filtered_sigs: list[tuple[FunctionSignatureRecord, frozenset[str]]] = []
    for sig in signatures:
        reduced = sig.params & frequent_params
        if len(reduced) >= 3:
            filtered_sigs.append((sig, reduced))
    if len(filtered_sigs) < 3:
        return []

    # Compute intersection closure of parameter sets (bounded for safety).
    closures: set[frozenset[str]] = set()
    for _, pset in filtered_sigs:
        additions: list[frozenset[str]] = [pset]
        for existing in closures:
            inter = existing & pset
            if len(inter) >= 3 and inter not in closures:
                additions.append(inter)
        for item in additions:
            closures.add(item)
            if len(closures) >= MAX_CLUMP_CLOSURES:
                break
        if len(closures) >= MAX_CLUMP_CLOSURES:
            break

    frequent_clumps: dict[frozenset[str], list[FunctionSignatureRecord]] = {}
    for cand in closures:
        supporting = [sig for sig, pset in filtered_sigs if cand <= pset]
        distinct_keys = {sig.logical_key for sig in supporting}
        if len(distinct_keys) >= 3:
            frequent_clumps[cand] = sorted(
                supporting, key=lambda s: (s.rel_path, s.lineno, s.qualname)
            )

    if not frequent_clumps:
        return []

    # Keep ONLY maximal clumps (no strictly larger frequent clump exists).
    all_freq_sets = list(frequent_clumps.keys())
    maximal_clumps = [
        clump
        for clump in all_freq_sets
        if not any(clump < other for other in all_freq_sets)
    ]
    maximal_clumps.sort(key=lambda s: sorted(s))

    findings: list[Finding] = []
    for clump in maximal_clumps:
        supporting = frequent_clumps[clump]
        primary = supporting[0]
        if diff_map is not None:
            changed_matches = [
                sig
                for sig in supporting
                if sig.fp in diff_map
                and _span_intersects_lines(
                    sig.lineno, sig.end_lineno, diff_map[sig.fp]
                )
            ]
            if not changed_matches:
                continue
            primary = changed_matches[0]

        params_list = ", ".join(sorted(clump))
        unique_names: list[str] = []
        seen_names: set[str] = set()
        for sig in supporting:
            if sig.qualname not in seen_names:
                seen_names.add(sig.qualname)
                unique_names.append(sig.qualname)
        shown_sigs = ", ".join(unique_names[:5])
        if len(unique_names) > 5:
            shown_sigs += f" (+{len(unique_names) - 5} more)"

        findings.append(
            Finding(
                severity="WARNING",
                code="REF03",
                wall="W1-Contract",
                path=f"{primary.rel_path}:{primary.lineno}",
                message=(
                    f"Data Clump ({params_list}) repeats across "
                    f"{len({s.logical_key for s in supporting})} distinct "
                    f"signatures ({shown_sigs})."
                ),
                instruction=(
                    f"Extract parameters ({params_list}) into a cohesive "
                    "frozen @dataclass Parameter Object / Value Object and "
                    "pass it to those signatures."
                ),
                span_start=primary.lineno,
                span_end=primary.end_lineno,
            )
        )
    return findings


def _is_memo_attr(attr_name: str) -> bool:
    """Returns True for private memoization/cache attributes on self."""
    return (
        attr_name in ("_cache", "_memo")
        or attr_name.startswith(("_cache_", "_memo", "_cached_"))
        or (attr_name.startswith("_") and attr_name.endswith("_cache"))
    )


def _root_name_of(expr: ast.expr) -> tuple[str | None, list[str]]:
    """Returns (root Name id, attribute chain) for an expression."""
    attrs: list[str] = []
    cur = expr
    while isinstance(cur, (ast.Attribute, ast.Subscript)):
        if isinstance(cur, ast.Attribute):
            attrs.append(cur.attr)
            cur = cur.value
        else:
            cur = cur.value
    attrs.reverse()
    if isinstance(cur, ast.Name):
        return cur.id, attrs
    return None, attrs


def _is_local_container_rhs(rhs: ast.expr | None) -> bool:
    """Returns True if rhs constructs a fresh local container literal/object."""
    if rhs is None:
        return False
    if isinstance(rhs, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
        return True
    if isinstance(rhs, ast.Call):
        cname = _base_tail_name(rhs.func)
        return cname in LOCAL_CONTAINER_CONSTRUCTORS
    return False


def _open_call_is_write_mode(call: ast.Call) -> bool:
    """Returns True if open(...) or Path.open(...) uses a write/append mode."""
    is_builtin_open = isinstance(call.func, ast.Name) and call.func.id == "open"
    is_method_open = isinstance(call.func, ast.Attribute) and call.func.attr == "open"
    if not (is_builtin_open or is_method_open):
        return False

    mode_node: ast.expr | None = None
    for kw in call.keywords:
        if kw.arg == "mode":
            mode_node = kw.value
            break
    if mode_node is None:
        pos_idx = 1 if is_builtin_open else 0
        if len(call.args) > pos_idx:
            mode_node = call.args[pos_idx]
    if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str):
        return any(ch in mode_node.value for ch in ("w", "a", "x", "+"))
    return False


def _collect_target_names(target: ast.expr, out: set[str]) -> None:
    """Collects top-level bound Name ids from an assignment target."""
    stack: list[ast.expr] = [target]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            out.add(cur.id)
        elif isinstance(cur, (ast.Tuple, ast.List)):
            stack.extend(cur.elts)
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)


def _collect_module_level_names(tree: ast.Module) -> frozenset[str]:
    """Collects top-level module variable and imported symbol names."""
    names: set[str] = set()
    stack: list[ast.stmt] = list(reversed(tree.body))
    while stack:
        stmt = stack.pop()
        if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                _collect_target_names(tgt, names)
        elif isinstance(stmt, ast.AnnAssign):
            _collect_target_names(stmt.target, names)
        elif isinstance(stmt, ast.Import):
            for alias in stmt.names:
                bound = alias.asname if alias.asname else alias.name.split(".", 1)[0]
                if bound:
                    names.add(bound)
        elif isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                if alias.name == "*":
                    continue
                bound = alias.asname if alias.asname else alias.name
                if bound:
                    names.add(bound)
        else:
            for child in reversed(_iter_compound_child_stmts(stmt)):
                stack.append(child)
    return frozenset(names)


def _audit_ref04_function(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    cls_name: str | None,
    module_names: frozenset[str],
    source_lines: Sequence[str],
    rel_path: str,
) -> list[Finding]:
    """Audits one query function/method for REF04 CQS mutations."""
    if _is_overload_func(fn) or not fn.name.startswith(QUERY_PREFIXES):
        return []
    hdr_start = _header_start_line(fn)
    body_start = fn.body[0].lineno if fn.body else fn.lineno
    if _has_comment_marker(source_lines, hdr_start - 1, body_start, ALLOW_CQS_RE):
        return []

    self_name: str | None = None
    pos_args = [*fn.args.posonlyargs, *fn.args.args]
    if cls_name is not None and pos_args and pos_args[0].arg in ("self", "cls"):
        self_name = pos_args[0].arg

    param_names: set[str] = {
        a.arg for a in (*pos_args, *fn.args.kwonlyargs) if a.arg != self_name
    }
    if fn.args.vararg is not None:
        param_names.add(fn.args.vararg.arg)
    if fn.args.kwarg is not None:
        param_names.add(fn.args.kwarg.arg)

    own_nodes = _iter_own_scope_nodes(fn.body)
    global_or_nonlocal: set[str] = set()
    local_assigned: set[str] = set()
    local_containers: set[str] = set()

    for node in own_nodes:
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            global_or_nonlocal.update(node.names)
        elif isinstance(node, ast.Assign):
            is_lc = _is_local_container_rhs(node.value)
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    local_assigned.add(tgt.id)
                    if is_lc:
                        local_containers.add(tgt.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            local_assigned.add(node.target.id)
            if _is_local_container_rhs(node.value):
                local_containers.add(node.target.id)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            if isinstance(node.target, ast.Name):
                local_assigned.add(node.target.id)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if isinstance(item.optional_vars, ast.Name):
                    local_assigned.add(item.optional_vars.id)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            local_assigned.add(node.name)
        elif isinstance(node, ast.NamedExpr):
            local_assigned.add(node.target.id)

    local_assigned -= global_or_nonlocal
    local_containers -= global_or_nonlocal
    qname = f"{cls_name}.{fn.name}" if cls_name else fn.name
    findings: list[Finding] = []
    reported_lines: set[int] = set()

    def record_violation(node: ast.AST, reason: str) -> None:
        ln = getattr(node, "lineno", fn.lineno)
        end_ln = getattr(node, "end_lineno", ln) or ln
        if ln in reported_lines:
            return
        if _has_comment_marker(source_lines, ln, ln, ALLOW_CQS_RE):
            return
        reported_lines.add(ln)
        findings.append(
            Finding(
                severity="ERROR",
                code="REF04",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:{ln}",
                message=(
                    f"Query {qname!r} violates Command-Query Separation "
                    f"({reason})."
                ),
                instruction=(
                    f"Remove side-effecting mutation from query {qname!r} and "
                    "separate state mutation into a dedicated command method "
                    "(or justify with `# ref: allow-cqs -- <reason>`)."
                ),
                span_start=ln,
                span_end=end_ln,
            )
        )

    def check_mutation_target(target: ast.expr, stmt_node: ast.AST) -> None:
        stack: list[ast.expr] = [target]
        while stack:
            cur = stack.pop()
            if isinstance(cur, (ast.Tuple, ast.List)):
                stack.extend(cur.elts)
                continue
            if isinstance(cur, ast.Starred):
                stack.append(cur.value)
                continue
            if isinstance(cur, ast.Name):
                if cur.id in global_or_nonlocal:
                    record_violation(
                        stmt_node, f"mutates global/nonlocal variable {cur.id!r}"
                    )
                continue
            root, attrs = _root_name_of(cur)
            if root is None:
                continue
            if self_name is not None and root == self_name:
                if attrs and _is_memo_attr(attrs[0]):
                    continue
                attr_desc = ".".join([self_name, *attrs]) if attrs else self_name
                record_violation(stmt_node, f"mutates {attr_desc!r}")
            elif root in global_or_nonlocal or (
                root in module_names
                and root not in local_assigned
                and root not in param_names
            ):
                record_violation(
                    stmt_node, f"mutates module-level state {root!r}"
                )
            elif root in param_names:
                record_violation(
                    stmt_node, f"mutates passed parameter {root!r}"
                )

    for node in own_nodes:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                check_mutation_target(tgt, node)
        elif isinstance(node, ast.AugAssign):
            check_mutation_target(node.target, node)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            check_mutation_target(node.target, node)
        elif isinstance(node, ast.Delete):
            for tgt in node.targets:
                check_mutation_target(tgt, node)
        elif isinstance(node, ast.NamedExpr):
            check_mutation_target(node.target, node)
        elif isinstance(node, ast.Call):
            if _open_call_is_write_mode(node):
                record_violation(node, "opens file in write/append mode")
                continue
            if isinstance(node.func, ast.Name) and node.func.id in (
                "setattr",
                "delattr",
            ):
                if node.args:
                    root, _ = _root_name_of(node.args[0])
                    if root == self_name:
                        attr_arg = (
                            node.args[1].value
                            if len(node.args) > 1
                            and isinstance(node.args[1], ast.Constant)
                            and isinstance(node.args[1].value, str)
                            else ""
                        )
                        if not _is_memo_attr(attr_arg):
                            record_violation(
                                node, f"calls {node.func.id} on {self_name}"
                            )
                    elif root in param_names or root in global_or_nonlocal:
                        record_violation(
                            node, f"calls {node.func.id} on {root!r}"
                        )
                continue
            if isinstance(node.func, ast.Attribute):
                method = node.func.attr
                recv = node.func.value
                root, attrs = _root_name_of(recv)

                if method in UNCONDITIONAL_EXTERNAL_WRITE_METHODS:
                    record_violation(node, f"calls external write method `.{method}()`")
                    continue

                if method in MUTATING_CONTAINER_METHODS:
                    if self_name is not None and root == self_name:
                        if attrs and _is_memo_attr(attrs[0]):
                            continue
                        attr_desc = (
                            ".".join([self_name, *attrs]) if attrs else self_name
                        )
                        record_violation(
                            node, f"calls `.{method}()` on {attr_desc!r}"
                        )
                    elif root in global_or_nonlocal or (
                        root in module_names
                        and root not in local_assigned
                        and root not in param_names
                    ):
                        record_violation(
                            node, f"calls `.{method}()` on module-level {root!r}"
                        )
                    elif root in param_names:
                        record_violation(
                            node, f"calls `.{method}()` on parameter {root!r}"
                        )
                    elif (
                        method in CONTEXTUAL_DB_WRITE_METHODS
                        and root is not None
                        and root not in local_containers
                        and root not in local_assigned
                    ):
                        record_violation(
                            node, f"calls external write method `.{method}()` on {root!r}"
                        )

    return findings


def _audit_ref04_module(mod: ParsedModule) -> list[Finding]:
    """Audits REF04: Command-Query Separation across all functions/methods."""
    tree = mod.tree
    source_lines = mod.source_lines
    rel_path = mod.rel_path
    findings: list[Finding] = []
    module_names = _collect_module_level_names(tree)
    stack: list[tuple[ast.AST, str | None]] = [
        (stmt, None) for stmt in reversed(tree.body)
    ]
    while stack:
        cur, cls_name = stack.pop()
        if isinstance(cur, ast.ClassDef):
            for child in reversed(cur.body):
                stack.append((child, cur.name))
        elif isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            findings.extend(
                _audit_ref04_function(
                    cur, cls_name, module_names, source_lines, rel_path
                )
            )
            for child in reversed(cur.body):
                stack.append((child, None))
        else:
            for child in reversed(_iter_compound_child_stmts(cur)):
                stack.append((child, cls_name))
    return findings


def _raise_exc_name(node: ast.Raise) -> str | None:
    """Extracts the raised exception class name from an ast.Raise node."""
    exc = node.exc
    if exc is None:
        return None
    target = exc.func if isinstance(exc, ast.Call) else exc
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _is_validation_raise_stmt(stmt: ast.stmt) -> bool:
    """Returns True if stmt raises ValueError, ValidationError, or TypeError."""
    if not isinstance(stmt, ast.Raise):
        return False
    ename = _raise_exc_name(stmt)
    if ename is None:
        return False
    return ename in VALIDATION_EXC_NAMES or ename.endswith("ValidationError")


def _count_if_validation_raises(stmts: Sequence[ast.stmt]) -> int:
    """Counts independent `if ...: raise ValueError|ValidationError|TypeError` checks."""
    count = 0
    stack: list[ast.stmt] = list(reversed(stmts))
    while stack:
        stmt = stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(stmt, ast.If):
            if any(_is_validation_raise_stmt(s) for s in stmt.body):
                count += 1
            else:
                for child in reversed(stmt.body):
                    stack.append(child)
            for child in reversed(stmt.orelse):
                stack.append(child)
        elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
            for child in reversed(stmt.body):
                stack.append(child)
            if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                for child in reversed(stmt.orelse):
                    stack.append(child)
        elif isinstance(stmt, TRY_STMT_TYPES):
            for child in reversed(stmt.body):
                stack.append(child)
            for handler in stmt.handlers:
                for child in reversed(handler.body):
                    stack.append(child)
            for child in reversed(stmt.orelse):
                stack.append(child)
            for child in reversed(stmt.finalbody):
                stack.append(child)
        elif isinstance(stmt, ast.Match):
            for case in reversed(stmt.cases):
                for child in reversed(case.body):
                    stack.append(child)
    return count


def _audit_ref05_module(mod: ParsedModule) -> list[Finding]:
    """Audits REF05: Exception-for-routine-validation smell."""
    tree = mod.tree
    source_lines = mod.source_lines
    rel_path = mod.rel_path
    findings: list[Finding] = []
    stack: list[tuple[ast.AST, str | None]] = [
        (stmt, None) for stmt in reversed(tree.body)
    ]
    while stack:
        cur, cls_name = stack.pop()
        if isinstance(cur, ast.ClassDef):
            for child in reversed(cur.body):
                stack.append((child, cur.name))
        elif isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not _is_overload_func(cur) and VALIDATION_FN_RE.match(cur.name):
                hdr_start = _header_start_line(cur)
                body_start = cur.body[0].lineno if cur.body else cur.lineno
                if not _has_comment_marker(
                    source_lines, hdr_start - 1, body_start, ALLOW_THROW_RE
                ):
                    raise_checks = _count_if_validation_raises(cur.body)
                    if raise_checks >= 2:
                        end_ln = (
                            cur.end_lineno
                            if cur.end_lineno is not None
                            else cur.lineno
                        )
                        qname = (
                            f"{cls_name}.{cur.name}" if cls_name else cur.name
                        )
                        findings.append(
                            Finding(
                                severity="WARNING",
                                code="REF05",
                                wall="W1-Contract",
                                path=f"{rel_path}:{cur.lineno}",
                                message=(
                                    f"Validation function {qname!r} raises "
                                    f"exceptions across {raise_checks} separate "
                                    "`if` checks instead of accumulating errors."
                                ),
                                instruction=(
                                    f"Refactor {qname!r} to accumulate all "
                                    "independent validation failures in a "
                                    "Notification object or error list and "
                                    "return it to callers."
                                ),
                                span_start=cur.lineno,
                                span_end=end_ln,
                            )
                        )
            for child in reversed(cur.body):
                stack.append((child, None))
        else:
            for child in reversed(_iter_compound_child_stmts(cur)):
                stack.append((child, cls_name))
    return findings


def _apply_declarative_rules(
    text: str,
    rules: Sequence[DeclarativeRule],
) -> str:
    """Applies declarative regex rules sequentially (fail-closed exit 2)."""
    out = text
    for idx, rule in enumerate(rules):
        try:
            out = rule.regex.sub(rule.replacement, out)
        except (re.error, IndexError) as err:
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Declarative rule `rules[{idx}]` failed during substitution: {err}",
                "Fix the regex pattern or replacement template in codemod_manifest.json.",
            ) from err
    return out


def _verify_codemod_script_idempotent(
    codemod_script: pathlib.Path,
    script_display: str,
    fixtures: Sequence[tuple[str, str, str]],
) -> tuple[list[Finding], bool]:
    """Runs trusted --codemod script twice per fixture in isolated tempdirs."""
    findings: list[Finding] = []
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    for label, original_text, suffix in fixtures:
        with tempfile.TemporaryDirectory(prefix="ref06_idem_") as tmp_dir:
            tmp_file = pathlib.Path(tmp_dir) / f"fixture{suffix or '.py'}"
            tmp_file.write_text(original_text, encoding="utf-8")

            try:
                proc1 = subprocess.run(
                    [sys.executable, "-B", str(codemod_script), str(tmp_file)],
                    cwd=str(tmp_dir),
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=CODEMOD_TIMEOUT_SECONDS,
                    shell=False,
                    check=False,
                )
            except subprocess.TimeoutExpired as err:
                raise FatalCliError(
                    "CODEMOD_TIMEOUT",
                    (
                        f"Codemod {script_display} timed out after "
                        f"{CODEMOD_TIMEOUT_SECONDS}s on pass 1 ({label})."
                    ),
                    "Ensure the codemod terminates promptly on fixture files.",
                ) from err
            except OSError as err:
                raise FatalCliError(
                    "CODEMOD_EXEC_ERROR",
                    f"Unable to execute codemod {script_display}: {err}",
                    "Verify the Python interpreter and codemod script path.",
                ) from err

            if proc1.returncode != 0:
                detail = (proc1.stderr or proc1.stdout).strip().splitlines()
                summary = detail[0][:160] if detail else f"exit={proc1.returncode}"
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="REF06",
                        wall="W5-AgentHarness",
                        path=script_display,
                        message=(
                            f"Codemod exited non-zero ({proc1.returncode}) on "
                            f"pass 1 for fixture {label!r}: {summary}"
                        ),
                        instruction=(
                            "Fix the codemod script so it succeeds (exit 0) "
                            "cleanly on every target fixture."
                        ),
                    )
                )
                continue

            after1 = tmp_file.read_text(encoding="utf-8", errors="replace")
            used_stdout_mode = after1 == original_text and bool(proc1.stdout)
            if used_stdout_mode:
                pass1 = proc1.stdout
                tmp_file.write_text(pass1, encoding="utf-8")
            else:
                pass1 = after1

            try:
                proc2 = subprocess.run(
                    [sys.executable, "-B", str(codemod_script), str(tmp_file)],
                    cwd=str(tmp_dir),
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=CODEMOD_TIMEOUT_SECONDS,
                    shell=False,
                    check=False,
                )
            except subprocess.TimeoutExpired as err:
                raise FatalCliError(
                    "CODEMOD_TIMEOUT",
                    (
                        f"Codemod {script_display} timed out after "
                        f"{CODEMOD_TIMEOUT_SECONDS}s on pass 2 ({label})."
                    ),
                    "Ensure the codemod terminates promptly on already-transformed files.",
                ) from err
            except OSError as err:
                raise FatalCliError(
                    "CODEMOD_EXEC_ERROR",
                    f"Unable to execute codemod {script_display} on pass 2: {err}",
                    "Verify the Python interpreter and codemod script path.",
                ) from err

            if proc2.returncode != 0:
                detail = (proc2.stderr or proc2.stdout).strip().splitlines()
                summary = detail[0][:160] if detail else f"exit={proc2.returncode}"
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="REF06",
                        wall="W5-AgentHarness",
                        path=script_display,
                        message=(
                            f"Codemod exited non-zero ({proc2.returncode}) on "
                            f"pass 2 for fixture {label!r}: {summary}"
                        ),
                        instruction=(
                            "Make the codemod safely handle already-transformed "
                            "files with exit status 0."
                        ),
                    )
                )
                continue

            after2 = tmp_file.read_text(encoding="utf-8", errors="replace")
            if used_stdout_mode:
                pass2 = proc2.stdout if after2 == pass1 else after2
            else:
                pass2 = after2

            if pass2 != pass1:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="REF06",
                        wall="W5-AgentHarness",
                        path=script_display,
                        message=(
                            f"Codemod is non-idempotent on fixture {label!r}: "
                            "second pass output differs from first pass (f(f(x)) != f(x))."
                        ),
                        instruction=(
                            "Guard the AST or pattern transform so applying the "
                            "codemod twice yields byte-identical output."
                        ),
                    )
                )

    return findings, (len(findings) == 0 and len(fixtures) > 0)


def _audit_ref06(ctx: Ref06Context) -> list[Finding]:
    """Audits REF06: codemod idempotency and Refactoring Boundary integrity."""
    manifest = ctx.manifest
    verify_idempotent = ctx.verify_idempotent
    codemod_script = ctx.codemod_script
    codemod_display = ctx.codemod_display
    prod_py_files = ctx.prod_py_files
    target = ctx.target
    diff_only_git_mode = ctx.diff_only_git_mode
    test_assertion_edits = ctx.test_assertion_edits
    findings: list[Finding] = []
    live_verify_passed = False
    mpath = manifest.display_path if manifest is not None else (codemod_display or ".")

    # (a) Declarative rules applied twice on sample_input / target_fixtures.
    rules_checked_count = 0
    rules_failed = False
    if manifest is not None and manifest.rules:
        rule_inputs: list[tuple[str, str]] = []
        if manifest.snapshots.sample_input is not None:
            rule_inputs.append(("sample_input", manifest.snapshots.sample_input))
        for label, fp in manifest.target_fixtures:
            rule_inputs.append((label, _read_utf8_bom_safe(fp, label)))
        if verify_idempotent and codemod_script is None and not rule_inputs:
            for fp in prod_py_files:
                rel = _display_path_for(fp, target)
                rule_inputs.append((rel, _read_utf8_bom_safe(fp, rel)))

        for label, text in rule_inputs:
            rules_checked_count += 1
            pass1 = _apply_declarative_rules(text, manifest.rules)
            pass2 = _apply_declarative_rules(pass1, manifest.rules)
            if pass2 != pass1:
                rules_failed = True
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="REF06",
                        wall="W5-AgentHarness",
                        path=mpath,
                        message=(
                            f"Declarative codemod rules are non-idempotent on "
                            f"{label!r}: second pass output differs from first pass."
                        ),
                        instruction=(
                            "Tighten regex rule patterns so already-migrated code "
                            "is not rewritten on a second pass (f(f(x)) == f(x))."
                        ),
                    )
                )

    # (b) Recorded pass1 vs pass2 (and pass1_path vs pass2_path).
    if manifest is not None:
        snaps = manifest.snapshots
        if (snaps.pass1 is None) != (snaps.pass2 is None):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="REF06",
                    wall="W5-AgentHarness",
                    path=mpath,
                    message=(
                        "Manifest provides only one of `pass1` / `pass2`; both "
                        "passes are required to verify idempotency."
                    ),
                    instruction=(
                        "Record both `pass1` and `pass2` outputs in "
                        "codemod_manifest.json or remove the partial snapshot."
                    ),
                )
            )
        elif snaps.pass1 is not None and snaps.pass2 is not None:
            if snaps.pass1 != snaps.pass2:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="REF06",
                        wall="W5-AgentHarness",
                        path=mpath,
                        message=(
                            "Recorded `pass2` output differs from `pass1` output "
                            "in codemod_manifest.json (non-idempotent codemod)."
                        ),
                        instruction=(
                            "Fix the codemod so applying it twice yields identical "
                            "output and re-record matching `pass1` and `pass2`."
                        ),
                    )
                )

        if (snaps.pass1_path is None) != (snaps.pass2_path is None):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="REF06",
                    wall="W5-AgentHarness",
                    path=mpath,
                    message=(
                        "Manifest provides only one of `pass1_path` / `pass2_path`; "
                        "both pass files are required."
                    ),
                    instruction=(
                        "Provide both `pass1_path` and `pass2_path` in "
                        "codemod_manifest.json."
                    ),
                )
            )
        elif snaps.pass1_path is not None and snaps.pass2_path is not None:
            p1_label, p1_fp = snaps.pass1_path
            p2_label, p2_fp = snaps.pass2_path
            c1 = _read_utf8_bom_safe(p1_fp, p1_label)
            c2 = _read_utf8_bom_safe(p2_fp, p2_label)
            if c1 != c2:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="REF06",
                        wall="W5-AgentHarness",
                        path=mpath,
                        message=(
                            f"Recorded `{p2_label}` differs from `{p1_label}` "
                            "(non-idempotent codemod output)."
                        ),
                        instruction=(
                            "Ensure repeated codemod execution produces identical "
                            "pass1 and pass2 artifact files."
                        ),
                    )
                )

    # (d) Explicit trusted-script opt-in verification ONLY when BOTH
    # --verify-idempotent and --codemod <script> are supplied.
    if verify_idempotent:
        if codemod_script is not None and codemod_display is not None:
            script_fixtures: list[tuple[str, str, str]] = []
            if manifest is not None and manifest.target_fixtures:
                for label, fp in manifest.target_fixtures:
                    script_fixtures.append(
                        (label, _read_utf8_bom_safe(fp, label), fp.suffix or ".py")
                    )
            elif manifest is not None and manifest.snapshots.sample_input is not None:
                script_fixtures.append(
                    ("sample_input", manifest.snapshots.sample_input, ".py")
                )
            else:
                for fp in prod_py_files:
                    if fp.resolve() == codemod_script.resolve():
                        continue
                    rel = _display_path_for(fp, target)
                    script_fixtures.append(
                        (rel, _read_utf8_bom_safe(fp, rel), fp.suffix or ".py")
                    )
            if not script_fixtures:
                raise FatalCliError(
                    "NO_VERIFICATION_TARGETS",
                    "`--verify-idempotent` found zero target fixtures or source files.",
                    (
                        "Declare `target_fixtures` / `sample_input` in "
                        "codemod_manifest.json or include target source files."
                    ),
                )
            script_findings, script_ok = _verify_codemod_script_idempotent(
                codemod_script, codemod_display, script_fixtures
            )
            findings.extend(script_findings)
            live_verify_passed = script_ok and not rules_failed
        else:
            if manifest is None or not manifest.rules or rules_checked_count == 0:
                raise FatalCliError(
                    "NO_VERIFICATION_TARGETS",
                    (
                        "`--verify-idempotent` has no declarative `rules` + "
                        "fixtures and no explicit `--codemod <script>` "
                        "(manifest `codemod_script` is never auto-executed)."
                    ),
                    (
                        "Pass `--codemod <script>` inside the audited root or "
                        "provide declarative `rules` with `sample_input`/"
                        "`target_fixtures` in codemod_manifest.json."
                    ),
                )
            live_verify_passed = not rules_failed

    # (c) Require idempotency_verified: true unless live verification passed.
    if manifest is not None:
        if manifest.idempotency_verified is not True and not live_verify_passed:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="REF06",
                    wall="W5-AgentHarness",
                    path=mpath,
                    message=(
                        "Manifest does not attest `idempotency_verified: true` "
                        "and no passing `--verify-idempotent` run occurred."
                    ),
                    instruction=(
                        "Verify codemod idempotency via `--verify-idempotent` "
                        "(with declarative rules or `--codemod <script>`) and "
                        "set `\"idempotency_verified\": true` in codemod_manifest.json."
                    ),
                )
            )

    # (e) Refactoring Boundary enforcement.
    if manifest is not None and manifest.refactoring_boundary is not None:
        rb = manifest.refactoring_boundary
        if rb.modified_test_assertions:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="REF06",
                    wall="W5-AgentHarness",
                    path=mpath,
                    message=(
                        "Refactoring Boundary violated: `modified_test_assertions` "
                        "is true inside a structural refactoring manifest."
                    ),
                    instruction=(
                        "Separate structural refactoring from test-assertion "
                        "updates into distinct commits so existing assertions "
                        "remain green across the refactoring boundary."
                    ),
                )
            )
        if rb.behavior_changes and (
            rb.structural_changes or manifest.phase == "refactoring"
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="REF06",
                    wall="W5-AgentHarness",
                    path=mpath,
                    message=(
                        "Refactoring Boundary violated: structural refactoring "
                        f"mixes behavior changes ({', '.join(rb.behavior_changes[:3])})."
                    ),
                    instruction=(
                        "Wear one hat at a time: land behavior-preserving "
                        "structural changes first with `behavior_changes: []`, "
                        "then apply behavioral edits in a follow-up commit."
                    ),
                )
            )

    if (
        diff_only_git_mode
        and manifest is not None
        and manifest.phase == "refactoring"
        and test_assertion_edits
    ):
        seen_test_files: set[tuple[str, int]] = set()
        for fp, git_rel, ln, _ in test_assertion_edits:
            disp = _display_path_for(fp, target) if fp.exists() else git_rel
            key = (disp, ln)
            if key in seen_test_files:
                continue
            seen_test_files.add(key)
            findings.append(
                Finding(
                    severity="ERROR",
                    code="REF06",
                    wall="W5-AgentHarness",
                    path=f"{disp}:{ln}",
                    message=(
                        f"Refactoring Boundary violated: git diff modifies a "
                        f"test assertion in {disp!r} while `phase` is 'refactoring'."
                    ),
                    instruction=(
                        "Revert test-assertion edits from this refactoring diff "
                        "and move behavioral test changes to a separate commit."
                    ),
                    span_start=ln,
                    span_end=ln,
                )
            )

    return findings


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
            "Read-only AST, manifest, and codemod idempotency safety gate "
            "(REF01-REF06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Repository root, source directory, Python file, or manifest to audit.",
    )
    parser.add_argument(
        "--manifest",
        help=(
            "Optional path to codemod_manifest.json (auto-discovered at "
            "<path>/codemod_manifest.json when omitted)."
        ),
    )
    parser.add_argument(
        "--verify-idempotent",
        action="store_true",
        help=(
            "Actively verify codemod idempotency (f(f(x)) == f(x)) using "
            "declarative rules or an explicitly passed --codemod script."
        ),
    )
    parser.add_argument(
        "--codemod",
        help=(
            "Explicit trusted Python codemod script inside the audited root "
            "to execute only when paired with --verify-idempotent."
        ),
    )
    parser.add_argument(
        "--max-class-lines",
        type=int,
        default=DEFAULT_MAX_CLASS_LINES,
        help=f"REF01 max lines per class (default: {DEFAULT_MAX_CLASS_LINES}).",
    )
    parser.add_argument(
        "--max-class-methods",
        type=int,
        default=DEFAULT_MAX_CLASS_METHODS,
        help=f"REF01 max methods per class (default: {DEFAULT_MAX_CLASS_METHODS}).",
    )
    parser.add_argument(
        "--max-class-fields",
        type=int,
        default=DEFAULT_MAX_CLASS_FIELDS,
        help=f"REF01 max fields per class (default: {DEFAULT_MAX_CLASS_FIELDS}).",
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope AST rules (REF01-REF05) to changed files/lines while "
            "keeping REF06 manifest/boundary verification active."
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
        help="Promote WARNING findings (REF01, REF02, REF03, REF05) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits the target path against all REF01-REF06 rules.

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
    for flag, val in (
        ("--max-class-lines", args.max_class_lines),
        ("--max-class-methods", args.max_class_methods),
        ("--max-class-fields", args.max_class_fields),
    ):
        if val <= 0:
            raise FatalCliError(
                "INVALID_ARGUMENT",
                f"`{flag}` must be a positive integer (got {val}).",
                f"Pass an integer >= 1 to `{flag}`.",
            )

    _validate_base_ref(args.base_ref)

    target_raw = pathlib.Path(args.path)
    if not target_raw.exists():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing repository root, directory, or file.",
        )
    target = target_raw.resolve()
    if not (target.is_dir() or target.is_file()):
        raise FatalCliError(
            "INVALID_PATH",
            f"Target path is neither a regular file nor a directory: {args.path}",
            "Pass a regular file or directory path to check_refactoring_safety.",
        )

    audited_root = target if target.is_dir() else target.parent
    raw_root = pathlib.Path(
        os.path.abspath(str(target_raw if target.is_dir() else target_raw.parent))
    )

    # Resolve explicit or auto-discovered codemod_manifest.json.
    manifest: CodemodManifest | None = None
    if args.manifest is not None:
        manifest_cand = _resolve_cli_secondary_path(
            args.manifest, (audited_root,)
        )
        manifest_res = _check_symlink_escape(
            manifest_cand, audited_root, "--manifest", raw_root=raw_root
        )
        manifest_root = (
            manifest_res.parent.resolve()
            if audited_root.is_relative_to(manifest_res.parent.resolve())
            else audited_root
        )
        manifest_disp = _display_path_for(manifest_res, target)
        manifest = _load_manifest(manifest_res, manifest_disp, manifest_root)
    elif target.is_file() and target.suffix == ".json":
        manifest = _load_manifest(target, target.name, audited_root)
    elif target.is_dir():
        auto_manifest = target / DEFAULT_MANIFEST_NAME
        if auto_manifest.exists() or auto_manifest.is_symlink():
            manifest_res = _check_symlink_escape(
                auto_manifest, audited_root, DEFAULT_MANIFEST_NAME, raw_root=raw_root
            )
            manifest = _load_manifest(
                manifest_res, DEFAULT_MANIFEST_NAME, audited_root
            )

    # Validate explicit --codemod script strictly inside audited_root.
    codemod_script: pathlib.Path | None = None
    codemod_display: str | None = None
    if args.codemod is not None:
        cm_cand = _resolve_cli_secondary_path(args.codemod, (audited_root,))
        cm_res = _check_confined_path(
            cm_cand, audited_root, "--codemod", raw_root=raw_root
        )
        if not cm_res.is_file():
            raise FatalCliError(
                "INVALID_PATH",
                f"`--codemod` path is not a regular file: {args.codemod}",
                "Pass a regular Python codemod script file inside the audited root.",
            )
        codemod_script = cm_res
        codemod_display = _display_path_for(cm_res, target)

    audited_roots: list[pathlib.Path] = [target]
    diff_active = bool(args.diff_only or args.changed_files is not None)
    diff_only_git_mode = bool(args.diff_only and args.changed_files is None)
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    test_assertion_edits: list[tuple[pathlib.Path, str, int, str]] = []

    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map, test_assertion_edits = _collect_git_diff_for_roots(
            audited_roots, args.base_ref
        )

    checked_files: set[str] = set()
    all_findings: list[Finding] = []
    if manifest is not None:
        checked_files.add(manifest.display_path)
    if codemod_display is not None and args.verify_idempotent:
        checked_files.add(codemod_display)

    # Discover non-test Python files for AST rules (REF01-REF05).
    all_py_files = _discover_py_files(target)
    prod_py_files: list[pathlib.Path] = []
    for fp in all_py_files:
        if target.is_dir() and fp.is_relative_to(target):
            if _has_skip_dir_component(fp.relative_to(target).parts):
                continue
        if _is_test_py_file(fp, target if target.is_dir() else None):
            continue
        prod_py_files.append(fp)

    all_signatures: list[FunctionSignatureRecord] = []
    all_class_bases: dict[str, tuple[str, ...]] = {}
    for fp in prod_py_files:
        rel = _display_path_for(fp, target)
        in_diff = diff_map is None or fp in diff_map
        if in_diff:
            checked_files.add(rel)
            mod = _parse_python_file(fp, rel)
        else:
            try:
                mod = _parse_python_file(fp, rel)
            except FatalCliError:
                continue

        file_sigs, file_bases = _collect_signatures_for_ref03(mod)
        all_signatures.extend(file_sigs)
        all_class_bases.update(file_bases)

        if not in_diff:
            continue

        file_findings: list[Finding] = []
        file_findings.extend(
            _audit_ref01_module(
                mod,
                args.max_class_lines,
                args.max_class_methods,
                args.max_class_fields,
            )
        )
        file_findings.extend(_audit_ref02_module(mod))
        file_findings.extend(_audit_ref04_module(mod))
        file_findings.extend(_audit_ref05_module(mod))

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

    # REF03: Package-wide maximal Data Clumps (filtered to changed sigs in diff mode).
    all_findings.extend(
        _audit_ref03_package(all_signatures, all_class_bases, diff_map)
    )

    # REF06: Codemod idempotency and Refactoring Boundary checks.
    all_findings.extend(
        _audit_ref06(
            Ref06Context(
                manifest=manifest,
                verify_idempotent=args.verify_idempotent,
                codemod_script=codemod_script,
                codemod_display=codemod_display,
                prod_py_files=tuple(prod_py_files),
                target=target,
                diff_only_git_mode=diff_only_git_mode,
                test_assertion_edits=tuple(test_assertion_edits),
            )
        )
    )

    # Promote WARNING findings to ERROR when --strict is enabled and sort deterministically.
    final_findings: list[Finding] = []
    for f in all_findings:
        if args.strict and f.severity == "WARNING":
            final_findings.append(dataclasses.replace(f, severity="ERROR"))
        else:
            final_findings.append(f)

    final_findings.sort(
        key=lambda f: (
            f.path.split(":", 1)[0],
            f.span_start or 0,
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
        "diff_only": diff_active,
        "checked_files": sorted(checked_files),
        "findings": [f.to_dict() for f in final_findings],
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
        return _emit_fatal_json(err) if args.as_json else _emit_fatal_text(err)
    except RecursionError as err:
        fatal = FatalCliError(
            "PARSE_LIMIT_EXCEEDED",
            f"Input exceeded maximum nesting depth during analysis: {err}",
            "Simplify deeply nested Python expressions or control flow and retry.",
        )
        return _emit_fatal_json(fatal) if args.as_json else _emit_fatal_text(fatal)

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
