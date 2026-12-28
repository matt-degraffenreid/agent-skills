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
"""Audits legacy modules, manifests, and git diffs for characterization safety.

Enforces rules LEG01-LEG06 covering characterization test coverage, seam
enabling-point extraction, golden-master SHA-256 verification, Tourist-Trap
simultaneous rewrite prevention, side-effect touchpoint documentation, and
hermetic test isolation.

Typical usage example:

    python3 -B check_legacy_seams.py --repo . --manifest legacy_manifest.json --json
    python3 -B check_legacy_seams.py --repo . --diff-only --base-ref HEAD --strict --json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
from collections.abc import Sequence
import dataclasses
import datetime
import hashlib
import json
import math
import os
import pathlib
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = 'check_legacy_seams'
DEFAULT_MANIFEST_NAME = 'legacy_manifest.json'
DEFAULT_MONOLITH_THRESHOLD = 300
DEFAULT_MAX_REWRITE_RATIO = 0.4

SKIP_DIRS: frozenset[str] = frozenset({
    '.git',
    '.hg',
    '.svn',
    '.venv',
    'venv',
    '__pycache__',
    '.pytest_cache',
    '.mypy_cache',
    '.ruff_cache',
    'node_modules',
    '.tox',
    'dist',
    'build',
})

SEAM_PARAM_EXACT_TOKENS: frozenset[str] = frozenset({
    'gateway',
    'client',
    'env',
    'environ',
    'db',
    'conn',
    'connection',
    'transport',
    'session',
    'provider',
    'fetcher',
    'opener',
    'runner',
    'http',
    'store',
    'repo',
    'clock',
    'seam',
    'fn',
    'func',
    'hook',
    'adapter',
    'service',
    'loader',
    'executor',
    'driver',
})

SEAM_PARAM_SUBSTR_TOKENS: tuple[str, ...] = (
    'gateway',
    'client',
    'environ',
    'connection',
    'transport',
    'session',
    'provider',
    'fetcher',
    'opener',
    'runner',
    'http',
    'store',
    'clock',
    'seam',
    'hook',
    'adapter',
    'service',
    'loader',
    'executor',
    'driver',
)

HTTP_CLIENT_METHODS: frozenset[str] = frozenset({
    'get',
    'post',
    'put',
    'patch',
    'delete',
    'head',
    'options',
    'request',
    'Session',
    'Client',
    'AsyncClient',
})

SUBPROCESS_CALLS: frozenset[str] = frozenset({
    'subprocess.run',
    'subprocess.Popen',
    'subprocess.call',
    'subprocess.check_call',
    'subprocess.check_output',
    'subprocess.getoutput',
    'subprocess.getstatusoutput',
    'os.system',
    'os.popen',
})

DB_CONNECT_CALLS: frozenset[str] = frozenset({
    'sqlite3.connect',
    'psycopg2.connect',
    'psycopg.connect',
    'pymysql.connect',
    'mysql.connector.connect',
})

OS_FILE_WRITE_FUNCS: frozenset[str] = frozenset({
    'os.remove',
    'os.unlink',
    'os.rename',
    'os.replace',
    'os.rmdir',
    'os.makedirs',
    'os.mkdir',
})

SHUTIL_READONLY_FUNCS: frozenset[str] = frozenset({
    'which',
    'disk_usage',
    'get_terminal_size',
    'get_archive_formats',
    'get_unpack_formats',
})

CONTAINER_MUTATING_METHODS: frozenset[str] = frozenset({
    'append',
    'extend',
    'insert',
    'pop',
    'remove',
    'clear',
    'update',
    'setdefault',
    'add',
    'discard',
    'popitem',
})

ENV_MUTATING_METHODS: frozenset[str] = frozenset({
    'update',
    'pop',
    'clear',
    'setdefault',
    'popitem',
})

ENV_RESTORE_METHODS: frozenset[str] = ENV_MUTATING_METHODS | frozenset({
    '__setitem__',
    '__delitem__',
})

ENV_READ_METHODS: frozenset[str] = frozenset({
    'get',
    'setdefault',
    'pop',
})

DIRECT_TEMP_FACTORY_CALLS: frozenset[str] = frozenset({
    'tempfile.mkdtemp',
    'mkdtemp',
    'tempfile.mkstemp',
    'mkstemp',
    'tempfile.gettempdir',
    'gettempdir',
})

CONTEXT_TEMP_FACTORY_CALLS: frozenset[str] = frozenset({
    'tempfile.TemporaryDirectory',
    'TemporaryDirectory',
    'tempfile.NamedTemporaryFile',
    'NamedTemporaryFile',
})

CLEANUP_FS_METHODS: frozenset[str] = frozenset({
    'unlink',
    'remove',
    'rmdir',
    'rmtree',
    'cleanup',
})

_ISO_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_SHA256_HEX_RE = re.compile(r'^[0-9a-fA-F]{64}$')
_DIFF_HUNK_RE = re.compile(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@')
_LEG02_EXEMPT_RE = re.compile(r'#\s*leg:\s*seam-extracted\s*--\s*\S+')
_CAMEL_SPLIT_RE = re.compile(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\b)|\d+')
_DB_WRITE_SQL_RE = re.compile(
    r'(?i)\b(?:'
    r'INSERT\s+INTO|'
    r'UPDATE\s+\S+\s+SET|'
    r'DELETE\s+FROM|'
    r'DROP\s+(?:TABLE|DATABASE|INDEX|VIEW|SCHEMA)|'
    r'ALTER\s+(?:TABLE|DATABASE|INDEX|VIEW|SCHEMA)|'
    r'CREATE\s+(?:TABLE|DATABASE|INDEX|VIEW|SCHEMA)|'
    r'REPLACE\s+INTO|'
    r'TRUNCATE\s+TABLE'
    r')\b'
)
_SKIP_ADD_RE = re.compile(
    r'^\s*(?:@(?:'
    r'unittest\.skip(?:If|Unless)?|'
    r'unittest\.expectedFailure|'
    r'pytest\.mark\.(?:skip|skipif|xfail)|'
    r'mark\.(?:skip|skipif|xfail)|'
    r'skip(?:If|Unless)?|'
    r'xfail|'
    r'expectedFailure'
    r')\b'
    r'|(?:self\.skipTest|pytest\.skip|pytest\.xfail)\s*\()'
)
_SKIP_DECORATOR_TARGETS: frozenset[str] = frozenset({
    'unittest.skip',
    'unittest.skipIf',
    'unittest.skipUnless',
    'unittest.expectedFailure',
    'pytest.mark.skip',
    'pytest.mark.skipif',
    'pytest.mark.xfail',
    'mark.skip',
    'mark.skipif',
    'mark.xfail',
    'skip',
    'skipIf',
    'skipUnless',
    'xfail',
    'expectedFailure',
})
_SKIP_INLINE_CALLS: frozenset[str] = frozenset({
    'self.skipTest',
    'pytest.skip',
    'pytest.xfail',
    'unittest.SkipTest',
})
_CHAR_TEST_TOKENS: frozenset[str] = frozenset({
    'char',
    'chars',
    'characterization',
    'golden',
    'baseline',
    'snapshot',
})
_TOKEN_SPLIT_RE = re.compile(r'[^a-z0-9]+')
_WIN_ABS_PATH_RE = re.compile(r'^[A-Za-z]:[\\/]')
_ASSERT_LINE_RE = re.compile(
    r'^\s*(?:assert\b|self\.assert\w+\s*\(|with\s+(?:self\.assertRaises|pytest\.raises))'
)
_TRY_NODE_TYPES: tuple[type[ast.AST], ...] = (
    (ast.Try, ast.TryStar) if hasattr(ast, 'TryStar') else (ast.Try,)
)


class FatalCliError(Exception):
    """Signals an unrecoverable CLI or schema error that exits with code 2.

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
    """Represents one legacy characterization or seam-isolation violation.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, from `LEG01` through `LEG06`.
        wall: The verification category label for the finding.
        path: The portable relative POSIX path of the audited file.
        message: A human-readable description of the violation.
        instruction: A concrete remediation step for resolving the violation.
    """

    severity: str
    code: str
    wall: str
    path: str
    message: str
    instruction: str

    def to_dict(self) -> dict[str, str]:
        """Converts the finding to the standard CLI JSON report mapping.

        Returns:
            A dictionary containing the `severity`, `code`, `wall`, `path`,
            `message`, and `instruction` fields.
        """
        return {
            'severity': self.severity,
            'code': self.code,
            'wall': self.wall,
            'path': self.path,
            'message': self.message,
            'instruction': self.instruction,
        }


@dataclasses.dataclass(frozen=True)
class ParsedFile:
    """Caches the parsed AST, source lines, and paths for one Python file.

    Attributes:
        rel_path: The repository-relative POSIX path of the file.
        abs_path: The resolved absolute filesystem path of the file.
        tree: The parsed `ast.Module` syntax tree.
        lines: A tuple of source text lines from the file.
        line_count: The total number of lines in the file.
    """

    rel_path: str
    abs_path: pathlib.Path
    tree: ast.Module
    lines: tuple[str, ...]
    line_count: int


@dataclasses.dataclass
class FileDiffStat:
    """Stores parsed git diff statistics and hunk details for one file.

    Attributes:
        git_rel: The git-root-relative POSIX path of the destination file.
        old_git_rel: The git-root-relative POSIX path before a rename, or
            `None` if the file was not renamed.
        repo_rel: The `--repo`-relative POSIX path of the file, or `None` if
            the file lies outside `--repo`.
        added_lines: Optional. The count of added lines in the diff. Defaults
            to `0`.
        deleted_lines: Optional. The count of deleted lines in the diff.
            Defaults to `0`.
        changed_line_nums: Optional. A set of 1-based line numbers modified in
            the new file. Defaults to an empty set.
        added_text_lines: Optional. A list of added source line strings.
            Defaults to an empty list.
        deleted_text_lines: Optional. A list of deleted source line strings.
            Defaults to an empty list.
        is_deleted: Optional. True if the file was deleted in the diff; false
            otherwise. Defaults to `False`.
        is_new_file: Optional. True if the file was newly added in the diff;
            false otherwise. Defaults to `False`.
        is_full_rename: Optional. True if the file was moved with 100%
            similarity and no hunk edits; false otherwise. Defaults to
            `False`.
    """

    git_rel: str
    old_git_rel: str | None
    repo_rel: str | None
    added_lines: int = 0
    deleted_lines: int = 0
    changed_line_nums: set[int] = dataclasses.field(default_factory=set)
    added_text_lines: list[str] = dataclasses.field(default_factory=list)
    deleted_text_lines: list[str] = dataclasses.field(default_factory=list)
    is_deleted: bool = False
    is_new_file: bool = False
    is_full_rename: bool = False


@dataclasses.dataclass(frozen=True)
class SeamSpec:
    """Represents one declared seam entry inside `legacy_modules[].seams`.

    Attributes:
        name: The descriptive name of the seam.
        enabling_point: The symbol or parameter name acting as the seam's
            enabling point.
    """

    name: str
    enabling_point: str


@dataclasses.dataclass(frozen=True)
class LegacyModuleEntry:
    """Stores one validated entry from `legacy_modules[]` in the manifest.

    Attributes:
        index: The 0-based index of the entry in `legacy_modules`.
        raw_path: The raw repository-relative path string declared in the
            manifest.
        characterization_tests: A tuple of repository-relative paths to
            characterization test files covering the module.
        golden_master: The repository-relative path to a golden-master JSON
            file, or `None` if not configured.
        seams: A tuple of `SeamSpec` declarations for the module.
        documented_side_effects: A frozenset of documented side-effect
            category identifiers for the module.
    """

    index: int
    raw_path: str
    characterization_tests: tuple[str, ...]
    golden_master: str | None
    seams: tuple[SeamSpec, ...]
    documented_side_effects: frozenset[str]


@dataclasses.dataclass(frozen=True)
class LegacyManifest:
    """Stores validated top-level configuration from `legacy_manifest.json`.

    Attributes:
        monolith_line_threshold: The line count above which an uncharacterized
            Python module is flagged as a monolith.
        max_rewrite_ratio: The maximum allowed fraction of changed lines in a
            single diff before flagging a simultaneous rewrite, in `(0, 1]`.
        exempt_paths: A tuple of POSIX glob patterns exempt from monolith and
            rewrite checks.
        legacy_modules: A tuple of validated `LegacyModuleEntry` records.
    """

    monolith_line_threshold: int
    max_rewrite_ratio: float
    exempt_paths: tuple[str, ...]
    legacy_modules: tuple[LegacyModuleEntry, ...]


@dataclasses.dataclass
class TestScopeCtx:
    """Tracks iterative control-flow and cleanup state for LEG06 hermeticity checks.

    Attributes:
        temp_dir_roots: A set of variable names bound to temporary directory
            roots created within the test scope.
        temp_child_vars: Optional. A set of variable names derived from
            `temp_dir_roots`. Defaults to an empty set.
        pending_temp_objs: Optional. A mapping of variable names to temporary
            context manager object names before entering a `with` block.
            Defaults to an empty dict.
        pending_temp_derived: Optional. A mapping of derived variable names to
            `(base_var, suffix)` tuples tied to pending temporary objects.
            Defaults to an empty dict.
        in_env_patch: Optional. True if execution is currently inside an
            environment-patching context; false otherwise. Defaults to
            `False`.
        patched_names: Optional. A frozenset of symbol or target names
            currently patched by `unittest.mock.patch` or `monkeypatch`.
            Defaults to an empty frozenset.
        finally_env_restored: Optional. True if an enclosing `finally` or
            cleanup hook restores `os.environ`; false otherwise. Defaults to
            `False`.
        finally_chdir_restored: Optional. True if an enclosing `finally` or
            cleanup hook restores the working directory; false otherwise.
            Defaults to `False`.
        finally_restored_globals: Optional. A frozenset of global variable
            names restored in an enclosing `finally` or cleanup hook. Defaults
            to an empty frozenset.
        finally_cleaned_file_vars: Optional. A frozenset of file path variable
            names removed in an enclosing `finally` or cleanup hook. Defaults
            to an empty frozenset.
        finally_cleaned_file_literals: Optional. A frozenset of file path
            string literals removed in an enclosing `finally` or cleanup hook.
            Defaults to an empty frozenset.
        in_finally: Optional. True if execution is currently inspecting a
            `finally` cleanup block; false otherwise. Defaults to `False`.
    """

    temp_dir_roots: set[str]
    temp_child_vars: set[str] = dataclasses.field(default_factory=set)
    pending_temp_objs: dict[str, str] = dataclasses.field(default_factory=dict)
    pending_temp_derived: dict[str, tuple[str, str]] = dataclasses.field(
        default_factory=dict
    )
    in_env_patch: bool = False
    patched_names: frozenset[str] = frozenset()
    finally_env_restored: bool = False
    finally_chdir_restored: bool = False
    finally_restored_globals: frozenset[str] = frozenset()
    finally_cleaned_file_vars: frozenset[str] = frozenset()
    finally_cleaned_file_literals: frozenset[str] = frozenset()
    in_finally: bool = False


def _emit_fatal_error(
    code: str,
    message: str,
    instruction: str,
    as_json: bool,
) -> int:
    """Emits a structured exit-2 error in JSON or plain text format."""
    if as_json:
        payload = {
            'tool': TOOL_NAME,
            'passed': False,
            'error': code,
            'message': message,
            'instruction': instruction,
        }
        sys.stdout.write(json.dumps(payload, indent=2) + '\n')
    else:
        sys.stderr.write(f'ERROR [{code}]: {message}\nAction: {instruction}\n')
    return 2


class _JsonAwareArgumentParser(argparse.ArgumentParser):
    """ArgumentParser emitting structured JSON on usage errors when --json is set."""

    def __init__(self, *args: Any, raw_argv: Sequence[str] = (), **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._raw_argv = tuple(raw_argv)

    def error(self, message: str) -> NoReturn:
        argv_to_check = self._raw_argv if self._raw_argv else sys.argv[1:]
        as_json = '--json' in argv_to_check
        code = _emit_fatal_error(
            code='CLI_USAGE_ERROR',
            message=message,
            instruction=(
                'Run with --help to inspect valid flags: --repo <dir>, '
                '[--manifest <legacy_manifest.json>], [--diff-only], '
                '[--base-ref HEAD], [--changed-files <csv>], [--strict], [--json].'
            ),
            as_json=as_json,
        )
        raise SystemExit(code)


def _is_strict_int(val: Any) -> bool:
    """Returns True iff val is an int and not a bool."""
    return isinstance(val, int) and not isinstance(val, bool)


def _is_strict_number(val: Any) -> bool:
    """Returns True iff val is a finite int/float and not a bool."""
    return (
        isinstance(val, (int, float))
        and not isinstance(val, bool)
        and math.isfinite(val)
    )


def _normalize_rel_path(path_str: str) -> str:
    """Normalizes a relative path string to POSIX format without leading ./."""
    clean = path_str.replace('\\', '/').strip()
    while clean.startswith('./'):
        clean = clean[2:]
    return clean


def _has_skip_dir_segment(rel_path: str) -> bool:
    """Returns True if any directory segment of rel_path is in SKIP_DIRS."""
    parts = _normalize_rel_path(rel_path).split('/')
    return any(part in SKIP_DIRS for part in parts[:-1])


def _is_test_py_path(rel_path: str) -> bool:
    """Returns True if rel_path points to a Python test module."""
    norm = _normalize_rel_path(rel_path)
    if not norm.endswith('.py'):
        return False
    parts = norm.split('/')
    fname = parts[-1]
    if any(p in ('tests', 'test') for p in parts[:-1]):
        return True
    return (
        fname.startswith('test_')
        or fname.endswith('_test.py')
        or fname == 'conftest.py'
    )


def _compile_glob(pattern: str) -> re.Pattern[str]:
    """Compiles a POSIX glob with portable Python 3.11+ recursive ** support."""
    pat = _normalize_rel_path(pattern)
    if pat.endswith('/'):
        pat += '**'
    regex_parts: list[str] = ['^']
    i = 0
    length = len(pat)
    while i < length:
        if pat[i : i + 3] == '**/':
            regex_parts.append('(?:.+/)?')
            i += 3
        elif pat[i : i + 3] == '/**' and (
            i + 3 == length or pat[i + 3] == '/'
        ):
            if i + 3 == length:
                regex_parts.append('/.*')
                i += 3
            else:
                regex_parts.append('(?:/|/.+/)')
                i += 4
        elif pat[i : i + 2] == '**':
            regex_parts.append('.*')
            i += 2
        elif pat[i] == '*':
            regex_parts.append('[^/]*')
            i += 1
        elif pat[i] == '?':
            regex_parts.append('[^/]')
            i += 1
        elif pat[i] == '[':
            close = pat.find(']', i + 1)
            if close == -1:
                regex_parts.append(re.escape(pat[i]))
                i += 1
            else:
                body = pat[i + 1 : close]
                if body.startswith('!'):
                    body = '^' + body[1:]
                regex_parts.append(f'[{body}]')
                i = close + 1
        else:
            regex_parts.append(re.escape(pat[i]))
            i += 1
    regex_parts.append('$')
    return re.compile(''.join(regex_parts))


def _matches_any_glob(rel_path: str, patterns: Sequence[str]) -> bool:
    """Returns True if rel_path matches any POSIX glob in patterns."""
    norm = _normalize_rel_path(rel_path)
    return any(bool(_compile_glob(p).match(norm)) for p in patterns)


def _reject_nonfinite_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f'Non-standard JSON constant {token!r} is not allowed.')


def _load_strict_json(path: pathlib.Path, display_path: str) -> Any:
    """Loads UTF-8 strict JSON or raises FatalCliError exit 2."""
    try:
        raw_text = path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            code='FILE_READ_ERROR',
            message=f'Cannot read UTF-8 JSON file {display_path}: {err}',
            instruction=(
                f'Ensure {display_path} is a readable UTF-8 JSON file before '
                f're-running {TOOL_NAME}.'
            ),
        ) from err
    try:
        return json.loads(
            raw_text, parse_constant=_reject_nonfinite_json_constant
        )
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            code='INVALID_JSON',
            message=f'Invalid strict JSON in {display_path}: {err}',
            instruction=(
                f'Fix JSON syntax, nesting depth, or non-finite values in '
                f'{display_path} and re-run {TOOL_NAME}.'
            ),
        ) from err


def _resolve_in_repo_file(
    raw_path: str,
    repo_resolved: pathlib.Path,
) -> tuple[pathlib.Path | None, str | None, str | None]:
    """Resolves a manifest-referenced file strictly inside repo_resolved.

    Returns (resolved_abs_path, repo_relative_posix, error_reason).
    Rejects empty paths, absolute paths, `..` traversal, missing files,
    directories, and external symlinks.
    """
    cleaned = raw_path.strip()
    if not cleaned:
        return None, None, 'path is empty'
    posix_raw = cleaned.replace('\\', '/')
    pure = pathlib.PurePosixPath(posix_raw)
    if pure.is_absolute() or re.match(r'^[A-Za-z]:/', posix_raw):
        return None, None, f'path {raw_path!r} escapes --repo root (absolute path)'
    if '..' in pure.parts:
        return (
            None,
            None,
            f'path {raw_path!r} contains `..` traversal escaping --repo root',
        )
    candidate = repo_resolved / _normalize_rel_path(posix_raw)
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        try:
            non_strict = candidate.resolve(strict=False)
            if not non_strict.is_relative_to(repo_resolved):
                return (
                    None,
                    None,
                    f'path {raw_path!r} escapes --repo root via symlink',
                )
        except OSError:
            pass
        return None, None, f'file does not exist inside --repo: {raw_path!r}'
    if not resolved.is_relative_to(repo_resolved):
        return (
            None,
            None,
            f'path {raw_path!r} escapes --repo root via external symlink',
        )
    if not resolved.is_file():
        return None, None, f'path {raw_path!r} is not a regular file'
    rel = candidate.relative_to(repo_resolved).as_posix()
    return resolved, _normalize_rel_path(rel), None


def _normalize_sha256(raw: Any) -> str | None:
    """Normalizes 64-hex SHA-256 string (optional sha256: prefix) to lowercase."""
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if cleaned.lower().startswith('sha256:'):
        cleaned = cleaned[7:].strip()
    if not _SHA256_HEX_RE.match(cleaned):
        return None
    return cleaned.lower()


def _is_valid_iso_date(raw: Any) -> bool:
    """Returns True iff raw is a strict valid calendar ISO YYYY-MM-DD string."""
    if not isinstance(raw, str):
        return False
    cleaned = raw.strip()
    if not _ISO_DATE_RE.match(cleaned):
        return False
    try:
        datetime.date.fromisoformat(cleaned)
    except ValueError:
        return False
    return True


def _validate_manifest_schema(raw: Any, manifest_label: str) -> LegacyManifest:
    """Validates legacy_manifest.json structure or raises FatalCliError."""
    if not isinstance(raw, dict):
        raise FatalCliError(
            code='INVALID_SCHEMA',
            message=f'{manifest_label} top-level JSON must be an object.',
            instruction=(
                f'Set {manifest_label} root to a JSON object containing '
                f'`legacy_modules` and optional thresholds.'
            ),
        )

    raw_thresh = raw.get('monolith_line_threshold', DEFAULT_MONOLITH_THRESHOLD)
    if not _is_strict_int(raw_thresh) or raw_thresh <= 0:
        raise FatalCliError(
            code='INVALID_SCHEMA',
            message=(
                f'`monolith_line_threshold` in {manifest_label} must be a '
                f'positive integer (got {raw_thresh!r}).'
            ),
            instruction='Set `monolith_line_threshold` to an integer > 0 (e.g. 300).',
        )

    raw_ratio = raw.get('max_rewrite_ratio', DEFAULT_MAX_REWRITE_RATIO)
    if not _is_strict_number(raw_ratio) or raw_ratio <= 0 or raw_ratio > 1.0:
        raise FatalCliError(
            code='INVALID_SCHEMA',
            message=(
                f'`max_rewrite_ratio` in {manifest_label} must be a finite '
                f'number in (0, 1] (got {raw_ratio!r}).'
            ),
            instruction='Set `max_rewrite_ratio` to a float between 0 and 1 (e.g. 0.4).',
        )

    raw_exempt = raw.get('exempt_paths', [])
    if not isinstance(raw_exempt, list) or not all(
        isinstance(p, str) for p in raw_exempt
    ):
        raise FatalCliError(
            code='INVALID_SCHEMA',
            message=f'`exempt_paths` in {manifest_label} must be a list of strings.',
            instruction='Set `exempt_paths` to an array of POSIX glob strings.',
        )

    raw_modules = raw.get('legacy_modules', [])
    if not isinstance(raw_modules, list):
        raise FatalCliError(
            code='INVALID_SCHEMA',
            message=f'`legacy_modules` in {manifest_label} must be a JSON array.',
            instruction='Set `legacy_modules` to an array of legacy module objects.',
        )

    parsed_modules: list[LegacyModuleEntry] = []
    for idx, entry in enumerate(raw_modules):
        if not isinstance(entry, dict):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=(
                    f'`legacy_modules[{idx}]` in {manifest_label} must be a '
                    f'JSON object.'
                ),
                instruction='Provide an object for every entry in `legacy_modules`.',
            )
        raw_path = entry.get('path', '')
        if raw_path is None:
            raw_path = ''
        if not isinstance(raw_path, str):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=(
                    f'`legacy_modules[{idx}].path` must be a string '
                    f'(got {type(raw_path).__name__}).'
                ),
                instruction='Set `path` to a repo-relative string path.',
            )

        raw_tests = entry.get('characterization_tests', [])
        if not isinstance(raw_tests, list) or not all(
            isinstance(t, str) for t in raw_tests
        ):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=(
                    f'`legacy_modules[{idx}].characterization_tests` must be '
                    f'an array of path strings.'
                ),
                instruction='Set `characterization_tests` to a list of repo-relative test file paths.',
            )

        raw_gm = entry.get('golden_master')
        if raw_gm is not None and not isinstance(raw_gm, str):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=(
                    f'`legacy_modules[{idx}].golden_master` must be a string '
                    f'path when present.'
                ),
                instruction='Set `golden_master` to a repo-relative JSON path or omit it.',
            )

        raw_seams = entry.get('seams', [])
        if not isinstance(raw_seams, list):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=f'`legacy_modules[{idx}].seams` must be a JSON array.',
                instruction='Set `seams` to an array of `{"name", "enabling_point"}` objects.',
            )
        seams: list[SeamSpec] = []
        for s_idx, s_item in enumerate(raw_seams):
            if not isinstance(s_item, dict):
                raise FatalCliError(
                    code='INVALID_SCHEMA',
                    message=(
                        f'`legacy_modules[{idx}].seams[{s_idx}]` must be a '
                        f'JSON object.'
                    ),
                    instruction='Declare each seam as `{"name": "...", "enabling_point": "..."}`.',
                )
            s_name = s_item.get('name', '')
            s_ep = s_item.get('enabling_point', '')
            if not isinstance(s_name, str) or not isinstance(s_ep, str):
                raise FatalCliError(
                    code='INVALID_SCHEMA',
                    message=(
                        f'`legacy_modules[{idx}].seams[{s_idx}]` `name` and '
                        f'`enabling_point` must be strings.'
                    ),
                    instruction='Provide string values for seam `name` and `enabling_point`.',
                )
            if s_name.strip() and s_ep.strip():
                seams.append(
                    SeamSpec(name=s_name.strip(), enabling_point=s_ep.strip())
                )

        raw_effects = entry.get('documented_side_effects', [])
        if not isinstance(raw_effects, list) or not all(
            isinstance(e, str) for e in raw_effects
        ):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=(
                    f'`legacy_modules[{idx}].documented_side_effects` must be '
                    f'an array of strings.'
                ),
                instruction='List documented side-effect categories as strings (e.g. `db_write`).',
            )

        parsed_modules.append(
            LegacyModuleEntry(
                index=idx,
                raw_path=raw_path,
                characterization_tests=tuple(raw_tests),
                golden_master=raw_gm,
                seams=tuple(seams),
                documented_side_effects=frozenset(
                    e.strip().lower() for e in raw_effects if e.strip()
                ),
            )
        )

    return LegacyManifest(
        monolith_line_threshold=raw_thresh,
        max_rewrite_ratio=float(raw_ratio),
        exempt_paths=tuple(raw_exempt),
        legacy_modules=tuple(parsed_modules),
    )


def _run_git(
    repo: pathlib.Path,
    args: Sequence[str],
    *,
    binary: bool = False,
) -> subprocess.CompletedProcess[Any]:
    """Runs a read-only git subprocess with core.quotepath=false."""
    if binary:
        return subprocess.run(
            ['git', '-c', 'core.quotepath=false', '-C', str(repo), *args],
            capture_output=True,
            check=False,
        )
    return subprocess.run(
        ['git', '-c', 'core.quotepath=false', '-C', str(repo), *args],
        capture_output=True,
        text=True,
        errors='replace',
        check=False,
    )


def _count_file_lines(file_path: pathlib.Path) -> int:
    """Counts lines in a file using raw bytes so UTF-8 errors stay in AST load."""
    try:
        return max(1, len(file_path.read_bytes().splitlines()))
    except OSError:
        return 1


def _strip_git_path(raw: str) -> str:
    """Normalizes a git diff header path, stripping trailing tab on spaced names."""
    cleaned = raw.rstrip('\r\n')
    if cleaned.endswith('\t'):
        cleaned = cleaned[:-1]
    if len(cleaned) >= 2 and cleaned[0] == '"' and cleaned[-1] == '"':
        cleaned = cleaned[1:-1]
    return _normalize_rel_path(cleaned)


def _map_git_path_to_repo_rel(
    git_root: pathlib.Path,
    repo_resolved: pathlib.Path,
    git_rel: str,
) -> tuple[str, pathlib.Path] | None:
    """Maps a git-root-relative path into repo_resolved, returning None if outside."""
    logical = git_root / git_rel
    try:
        rel_to_repo = logical.relative_to(repo_resolved).as_posix()
    except ValueError:
        return None
    return _normalize_rel_path(rel_to_repo), logical


def _parse_unified_zero_diff(
    diff_text: str,
    git_root: pathlib.Path,
    repo_resolved: pathlib.Path,
) -> list[FileDiffStat]:
    """Parses `git diff --unified=0 -M` into per-file diff stats."""
    stats: list[FileDiffStat] = []
    current: FileDiffStat | None = None
    pending_old: str | None = None
    pending_rename_from: str | None = None
    in_hunk = False

    def flush_current() -> None:
        nonlocal current
        if current is not None:
            stats.append(current)
            current = None

    for line in diff_text.splitlines():
        if line.startswith('diff --git '):
            flush_current()
            pending_old = None
            pending_rename_from = None
            in_hunk = False
            continue
        if line.startswith('rename from '):
            pending_rename_from = _strip_git_path(line[len('rename from ') :])
            continue
        if line.startswith('rename to '):
            renamed = _strip_git_path(line[len('rename to ') :])
            if renamed:
                mapped = _map_git_path_to_repo_rel(
                    git_root, repo_resolved, renamed
                )
                repo_rel = mapped[0] if mapped is not None else None
                current = FileDiffStat(
                    git_rel=renamed,
                    old_git_rel=pending_rename_from,
                    repo_rel=repo_rel,
                    is_full_rename=True,
                )
            continue
        if line.startswith('--- '):
            raw_old = line[4:].rstrip('\r\n')
            if raw_old.endswith('\t'):
                raw_old = raw_old[:-1]
            if raw_old == '/dev/null':
                pending_old = None
            else:
                if raw_old.startswith('a/'):
                    raw_old = raw_old[2:]
                pending_old = _strip_git_path(raw_old)
            in_hunk = False
            continue
        if line.startswith('+++ '):
            raw_new = line[4:].rstrip('\r\n')
            if raw_new.endswith('\t'):
                raw_new = raw_new[:-1]
            in_hunk = False
            if raw_new == '/dev/null':
                if pending_old:
                    mapped = _map_git_path_to_repo_rel(
                        git_root, repo_resolved, pending_old
                    )
                    repo_rel = mapped[0] if mapped is not None else None
                    current = FileDiffStat(
                        git_rel=pending_old,
                        old_git_rel=pending_old,
                        repo_rel=repo_rel,
                        is_deleted=True,
                    )
                continue
            if raw_new.startswith('b/'):
                raw_new = raw_new[2:]
            new_rel = _strip_git_path(raw_new)
            mapped = _map_git_path_to_repo_rel(git_root, repo_resolved, new_rel)
            repo_rel = mapped[0] if mapped is not None else None
            if current is not None and current.git_rel == new_rel:
                current.old_git_rel = pending_old or current.old_git_rel
                current.is_new_file = pending_old is None
            else:
                flush_current()
                current = FileDiffStat(
                    git_rel=new_rel,
                    old_git_rel=pending_old,
                    repo_rel=repo_rel,
                    is_new_file=pending_old is None,
                )
            continue
        if current is None:
            continue
        match = _DIFF_HUNK_RE.match(line)
        if match:
            in_hunk = True
            new_start = int(match.group(1))
            new_count = int(match.group(2)) if match.group(2) is not None else 1
            if new_count == 0:
                current.changed_line_nums.add(max(1, new_start))
            else:
                current.changed_line_nums.update(
                    range(new_start, new_start + new_count)
                )
            continue
        if in_hunk:
            if line.startswith('+') and not line.startswith('+++ '):
                current.added_lines += 1
                current.added_text_lines.append(line[1:])
            elif line.startswith('-') and not line.startswith('--- '):
                current.deleted_lines += 1
                current.deleted_text_lines.append(line[1:])
    flush_current()
    return stats


@dataclasses.dataclass
class DiffContext:
    """Stores resolved diff scope and git metadata for diff-scoped audits.

    Attributes:
        changed_lines: A mapping from repository-relative POSIX file paths to
            sets of changed 1-based line numbers, or `None` when auditing the
            full repository.
        git_root: The resolved top-level git repository path, or `None` when
            not running inside a git repository.
        has_base_commit: True if `base_ref` resolved to an existing git
            commit; false otherwise.
        base_ref: The git reference string used as the diff baseline.
        diff_stats_by_repo_rel: A mapping from repository-relative POSIX file
            paths to their parsed `FileDiffStat` records.
    """

    changed_lines: dict[str, set[int]] | None
    git_root: pathlib.Path | None
    has_base_commit: bool
    base_ref: str
    diff_stats_by_repo_rel: dict[str, FileDiffStat]


def _collect_diff_context(
    repo_resolved: pathlib.Path,
    diff_only: bool,
    base_ref: str,
    changed_files_csv: str | None,
) -> DiffContext:
    """Computes diff scope (tracked + untracked) and git diff metadata."""
    if changed_files_csv is not None:
        raw_entries = [
            entry.strip()
            for entry in changed_files_csv.split(',')
            if entry.strip()
        ]
        if not raw_entries:
            raise FatalCliError(
                code='INVALID_CHANGED_FILES',
                message='--changed-files must specify at least one file path.',
                instruction=(
                    'Pass one or more comma-separated existing file paths '
                    'inside --repo to --changed-files.'
                ),
            )
        result: dict[str, set[int]] = {}
        for entry in raw_entries:
            candidate = pathlib.Path(entry)
            if not candidate.is_absolute():
                candidate = repo_resolved / _normalize_rel_path(entry)
            try:
                resolved = candidate.resolve(strict=True)
            except OSError as err:
                raise FatalCliError(
                    code='INVALID_CHANGED_FILES',
                    message=f'--changed-files path does not exist: {entry!r} ({err}).',
                    instruction=(
                        'Pass only existing file paths inside --repo to '
                        '--changed-files.'
                    ),
                ) from err
            if not resolved.is_relative_to(repo_resolved):
                raise FatalCliError(
                    code='INVALID_CHANGED_FILES',
                    message=f'--changed-files path escapes --repo root: {entry!r}.',
                    instruction=(
                        'Pass only file paths contained inside --repo to '
                        '--changed-files.'
                    ),
                )
            if not resolved.is_file():
                raise FatalCliError(
                    code='INVALID_CHANGED_FILES',
                    message=f'--changed-files path is not a regular file: {entry!r}.',
                    instruction='Pass regular file paths (not directories) to --changed-files.',
                )
            rel = _normalize_rel_path(
                resolved.relative_to(repo_resolved).as_posix()
            )
            if _has_skip_dir_segment(rel):
                continue
            line_count = _count_file_lines(resolved)
            result[rel] = set(range(1, line_count + 1))
        return DiffContext(
            changed_lines=result,
            git_root=None,
            has_base_commit=False,
            base_ref=base_ref,
            diff_stats_by_repo_rel={},
        )

    if not diff_only:
        return DiffContext(
            changed_lines=None,
            git_root=None,
            has_base_commit=False,
            base_ref=base_ref,
            diff_stats_by_repo_rel={},
        )

    probe = _run_git(repo_resolved, ['rev-parse', '--is-inside-work-tree'])
    if probe.returncode != 0 or probe.stdout.strip().lower() != 'true':
        raise FatalCliError(
            code='NOT_A_GIT_REPO',
            message=(
                '--diff-only requires a git working tree (or explicit '
                '--changed-files).'
            ),
            instruction=(
                'Run inside a git repository or pass --changed-files <csv> '
                'to scope diff-only checks explicitly.'
            ),
        )

    top_proc = _run_git(repo_resolved, ['rev-parse', '--show-toplevel'])
    if top_proc.returncode != 0 or not top_proc.stdout.strip():
        raise FatalCliError(
            code='NOT_A_GIT_REPO',
            message='Unable to resolve git repository top-level directory.',
            instruction='Verify git metadata or pass --changed-files explicitly.',
        )
    git_root = pathlib.Path(top_proc.stdout.strip()).resolve()

    diff_outputs: list[str] = []
    has_base_commit = False
    mark_all_lines_for_zero_commit = False

    ref_check = _run_git(
        repo_resolved,
        ['rev-parse', '--verify', '--quiet', f'{base_ref}^{{commit}}'],
    )
    if ref_check.returncode == 0:
        has_base_commit = True
        diff_proc = _run_git(
            repo_resolved,
            ['diff', '--no-color', '--no-ext-diff', '-M', '--unified=0', base_ref],
        )
        if diff_proc.returncode != 0:
            raise FatalCliError(
                code='GIT_DIFF_FAILED',
                message=diff_proc.stderr.strip() or f'git diff {base_ref} failed.',
                instruction='Verify --base-ref points to a valid commit in the repository.',
            )
        diff_outputs.append(diff_proc.stdout)
    elif base_ref == 'HEAD':
        commits_probe = _run_git(repo_resolved, ['rev-list', '-n', '1', '--all'])
        if commits_probe.returncode == 0 and not commits_probe.stdout.strip():
            cached_proc = _run_git(
                repo_resolved,
                ['diff', '--cached', '--no-color', '--no-ext-diff', '-M', '--unified=0'],
            )
            unstaged_proc = _run_git(
                repo_resolved,
                ['diff', '--no-color', '--no-ext-diff', '-M', '--unified=0'],
            )
            diff_outputs.append(cached_proc.stdout)
            diff_outputs.append(unstaged_proc.stdout)
            mark_all_lines_for_zero_commit = True
        else:
            raise FatalCliError(
                code='INVALID_BASE_REF',
                message=f'Base ref {base_ref!r} could not be resolved.',
                instruction='Pass a valid commit/branch to --base-ref or create an initial commit.',
            )
    else:
        raise FatalCliError(
            code='INVALID_BASE_REF',
            message=f'Base ref {base_ref!r} does not exist in target repository.',
            instruction='Pass an existing commit, tag, or branch to --base-ref.',
        )

    changed: dict[str, set[int]] = {}
    diff_stats_map: dict[str, FileDiffStat] = {}

    for diff_text in diff_outputs:
        for stat in _parse_unified_zero_diff(diff_text, git_root, repo_resolved):
            if stat.repo_rel is None:
                continue
            if _has_skip_dir_segment(stat.repo_rel):
                continue
            diff_stats_map[stat.repo_rel] = stat
            if stat.is_deleted:
                continue
            logical = repo_resolved / stat.repo_rel
            if (
                (stat.is_full_rename or mark_all_lines_for_zero_commit)
                and logical.is_file()
            ):
                line_count = _count_file_lines(logical)
                changed.setdefault(stat.repo_rel, set()).update(
                    range(1, line_count + 1)
                )
            else:
                changed.setdefault(stat.repo_rel, set()).update(
                    stat.changed_line_nums
                )

    untracked_proc = _run_git(
        repo_resolved,
        ['ls-files', '--others', '--exclude-standard', '--full-name', '--', '.'],
    )
    if untracked_proc.returncode == 0:
        for raw_line in untracked_proc.stdout.splitlines():
            git_rel = _strip_git_path(raw_line)
            if not git_rel:
                continue
            mapped = _map_git_path_to_repo_rel(git_root, repo_resolved, git_rel)
            if mapped is None:
                continue
            repo_rel, logical = mapped
            if _has_skip_dir_segment(repo_rel):
                continue
            try:
                resolved = logical.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_relative_to(repo_resolved) or not resolved.is_file():
                continue
            line_count = _count_file_lines(resolved)
            changed.setdefault(repo_rel, set()).update(range(1, line_count + 1))

    return DiffContext(
        changed_lines=changed,
        git_root=git_root,
        has_base_commit=has_base_commit,
        base_ref=base_ref,
        diff_stats_by_repo_rel=diff_stats_map,
    )


def _span_intersects(
    start_line: int,
    end_line: int,
    changed_lines: set[int] | None,
) -> bool:
    """Returns True if changed_lines is None or overlaps [start_line, end_line]."""
    if changed_lines is None:
        return True
    lo = max(1, start_line)
    hi = max(lo, end_line)
    return any(lo <= ln <= hi for ln in changed_lines)


def _walk_python_files(repo_resolved: pathlib.Path) -> list[tuple[pathlib.Path, str]]:
    """Lists in-repo Python files as (abs_path, rel_posix), skipping external symlinks."""
    files: list[tuple[pathlib.Path, str]] = []
    for dirpath, dirnames, filenames in os.walk(repo_resolved):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = pathlib.Path(dirpath)
        for fname in sorted(filenames):
            if not fname.endswith('.py'):
                continue
            candidate = base / fname
            try:
                resolved = candidate.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_relative_to(repo_resolved):
                continue
            if not resolved.is_file():
                continue
            rel = _normalize_rel_path(
                candidate.relative_to(repo_resolved).as_posix()
            )
            files.append((resolved, rel))
    return files


def _parse_python_file(abs_path: pathlib.Path, rel_path: str) -> ParsedFile:
    """Parses a UTF-8 (including PEP-263 BOM) Python file into AST or exits 2."""
    try:
        source = abs_path.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            code='FILE_READ_ERROR',
            message=f'Cannot read UTF-8 Python file {rel_path}: {err}',
            instruction=(
                f'Ensure {rel_path} is a readable UTF-8 Python file before '
                f're-running {TOOL_NAME}.'
            ),
        ) from err
    try:
        tree = ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        lineno = getattr(err, 'lineno', None)
        loc = f'{rel_path}:{lineno}' if lineno is not None else rel_path
        msg = getattr(err, 'msg', str(err))
        raise FatalCliError(
            code='SYNTAX_ERROR',
            message=f'Python syntax/parse error in {loc}: {msg}',
            instruction=(
                f'Fix the Python syntax error in {rel_path} before '
                f're-running {TOOL_NAME}.'
            ),
        ) from err
    lines = tuple(source.splitlines())
    return ParsedFile(
        rel_path=rel_path,
        abs_path=abs_path,
        tree=tree,
        lines=lines,
        line_count=max(1, len(lines)),
    )


def _collect_imports(stmts: Sequence[ast.stmt]) -> dict[str, str]:
    """Extracts static import aliases {local_name: canonical_dotted_target}."""
    aliases: dict[str, str] = {}
    for stmt in stmts:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if alias.asname:
                    aliases[alias.asname] = alias.name
                else:
                    top = alias.name.split('.', 1)[0]
                    aliases[top] = top
        elif isinstance(stmt, ast.ImportFrom):
            if stmt.level != 0 or not stmt.module:
                continue
            for alias in stmt.names:
                if alias.name == '*':
                    continue
                local_name = alias.asname or alias.name
                aliases[local_name] = f'{stmt.module}.{alias.name}'
    return aliases


def _collect_nested_imports(node: ast.AST) -> dict[str, str]:
    """Iteratively collects imports inside a function body (skipping nested defs)."""
    aliases: dict[str, str] = {}
    stack: list[ast.AST] = list(reversed(getattr(node, 'body', ())))
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(cur, (ast.Import, ast.ImportFrom)):
            aliases.update(_collect_imports([cur]))
            continue
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return aliases


def _dotted_name(expr: ast.expr) -> str | None:
    """Iteratively builds dotted attribute name from Name/Attribute chain."""
    parts: list[str] = []
    cur: ast.expr = expr
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return '.'.join(parts)
    return None


def _resolve_dotted(
    expr: ast.expr,
    aliases: dict[str, str],
    shadowed: set[str] | None = None,
) -> str | None:
    """Resolves a dotted Name/Attribute expression through import aliases."""
    raw = _dotted_name(expr)
    if not raw:
        return None
    parts = raw.split('.')
    head = parts[0]
    if shadowed and head in shadowed:
        return None
    if head in aliases:
        mapped = aliases[head]
        if len(parts) == 1:
            return mapped
        return f'{mapped}.{".".join(parts[1:])}'
    return raw


def _is_self_attr(expr: ast.expr) -> bool:
    """Returns True if expr is rooted in `self.<attr>`."""
    cur: ast.expr = expr
    seen_attr = False
    while isinstance(cur, ast.Attribute):
        seen_attr = True
        cur = cur.value
    return seen_attr and isinstance(cur, ast.Name) and cur.id == 'self'


def _is_seam_param_name(name: str) -> bool:
    """Returns True iff parameter name contains a valid seam enabling-point token."""
    if not name or name in ('self', 'cls'):
        return False
    tokens: list[str] = []
    for chunk in name.split('_'):
        if not chunk:
            continue
        tokens.extend(t.lower() for t in _CAMEL_SPLIT_RE.findall(chunk))
    if any(tok in SEAM_PARAM_EXACT_TOKENS for tok in tokens):
        return True
    lower = name.lower()
    return any(sub in lower for sub in SEAM_PARAM_SUBSTR_TOKENS)


def _function_has_seam_param(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    is_method: bool,
) -> bool:
    """Returns True if function declares a seam-named enabling-point parameter."""
    all_args = [
        *func.args.posonlyargs,
        *func.args.args,
        *func.args.kwonlyargs,
    ]
    for idx, arg in enumerate(all_args):
        if is_method and idx == 0 and arg.arg in ('self', 'cls'):
            continue
        if _is_seam_param_name(arg.arg):
            return True
    return False


def _line_has_leg02_exemption(parsed: ParsedFile, lineno: int) -> bool:
    """Checks for `# leg: seam-extracted -- <reason>` comment on lineno."""
    if 1 <= lineno <= len(parsed.lines):
        return bool(_LEG02_EXEMPT_RE.search(parsed.lines[lineno - 1]))
    return False


def _collect_target_names(target: ast.expr, out: set[str]) -> None:
    """Iteratively collects bare ast.Name targets from an assignment target."""
    stack: list[ast.expr] = [target]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            out.add(cur.id)
        elif isinstance(cur, (ast.Tuple, ast.List)):
            stack.extend(reversed(cur.elts))
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)


def _extract_string_fragments(
    expr: ast.expr,
    local_str_vars: dict[str, str],
) -> str:
    """Iteratively extracts static string fragments from an AST expression."""
    parts: list[str] = []
    stack: list[ast.expr] = [expr]
    visited = 0
    while stack and visited < 128:
        visited += 1
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            parts.append(cur.value)
        elif isinstance(cur, ast.Name):
            val = local_str_vars.get(cur.id)
            if val:
                parts.append(val)
        elif isinstance(cur, ast.JoinedStr):
            for val_node in reversed(cur.values):
                if isinstance(val_node, ast.Constant) and isinstance(
                    val_node.value, str
                ):
                    stack.append(val_node)
                elif isinstance(val_node, ast.FormattedValue):
                    parts.append(' __VAR__ ')
        elif isinstance(cur, ast.BinOp) and isinstance(
            cur.op, (ast.Add, ast.Mod)
        ):
            stack.append(cur.right)
            stack.append(cur.left)
        elif (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Attribute)
            and cur.func.attr == 'format'
        ):
            stack.append(cur.func.value)
    return ''.join(parts)


def _is_write_open_mode(call: ast.Call, is_method_open: bool) -> bool:
    """Returns True if an open() or Path.open() call uses a write/append/create mode."""
    mode_arg: ast.expr | None = None
    pos_idx = 0 if is_method_open else 1
    if len(call.args) > pos_idx:
        mode_arg = call.args[pos_idx]
    for kw in call.keywords:
        if kw.arg == 'mode':
            mode_arg = kw.value
    if mode_arg is None:
        return False
    if isinstance(mode_arg, ast.Constant) and isinstance(mode_arg.value, str):
        return any(ch in mode_arg.value for ch in ('w', 'a', 'x', '+'))
    return False


def _detect_hardwired_leg02_target(
    node: ast.AST,
    aliases: dict[str, str],
    shadowed: set[str],
) -> str | None:
    """Returns a short description if node is a LEG02 hardwired dependency call."""
    if isinstance(node, ast.Subscript):
        if _is_self_attr(node.value):
            return None
        resolved = _resolve_dotted(node.value, aliases, shadowed)
        if resolved == 'os.environ':
            return 'os.environ[...]'
        return None

    if not isinstance(node, ast.Call):
        return None
    if _is_self_attr(node.func):
        return None
    resolved = _resolve_dotted(node.func, aliases, shadowed)
    if not resolved:
        return None

    if resolved == 'os.getenv':
        return 'os.getenv(...)'
    if resolved.startswith('os.environ.'):
        method = resolved.split('.', 2)[2]
        if method in ENV_READ_METHODS or method in ENV_MUTATING_METHODS:
            return f'os.environ.{method}(...)'
    if resolved in DB_CONNECT_CALLS:
        return f'{resolved}(...)'
    if resolved in SUBPROCESS_CALLS:
        return f'{resolved}(...)'
    if resolved in ('urllib.request.urlopen', 'urllib.request.urlretrieve'):
        return f'{resolved}(...)'
    if resolved.startswith('http.client.') and resolved.endswith('Connection'):
        return f'{resolved}(...)'
    if resolved.startswith('requests.'):
        method = resolved.split('.', 1)[1]
        if method in HTTP_CLIENT_METHODS:
            return f'requests.{method}(...)'
    if resolved.startswith('httpx.'):
        method = resolved.split('.', 1)[1]
        if method in HTTP_CLIENT_METHODS:
            return f'httpx.{method}(...)'
    return None


def _has_matching_char_test(
    monolith_rel: str,
    repo_files: Sequence[str],
) -> bool:
    """Returns True if repo_files has a characterization/golden test for monolith_rel."""
    stem = pathlib.PurePosixPath(monolith_rel).stem.lower()
    if not stem:
        return False
    for other_rel in repo_files:
        if other_rel == monolith_rel or not _is_test_py_path(other_rel):
            continue
        low = other_rel.lower()
        fname = pathlib.PurePosixPath(low).name
        if stem not in fname:
            continue
        tokens = set(t for t in _TOKEN_SPLIT_RE.split(low) if t)
        if tokens & _CHAR_TEST_TOKENS:
            return True
    return False


def _check_leg01(
    manifest: LegacyManifest | None,
    manifest_rel: str | None,
    repo_resolved: pathlib.Path,
    all_repo_py_files: Sequence[tuple[pathlib.Path, str]],
    diff_ctx: DiffContext,
    add_finding: Any,
) -> tuple[dict[str, tuple[LegacyModuleEntry, pathlib.Path]], set[str]]:
    """LEG01: Verifies legacy module paths, characterization tests, and monolith coverage.

    Returns (valid_legacy_modules_by_rel, valid_char_test_rels).
    """
    valid_modules: dict[str, tuple[LegacyModuleEntry, pathlib.Path]] = {}
    valid_char_tests: set[str] = set()
    covered_legacy_rels: set[str] = set()
    declared_legacy_rels: set[str] = set()

    if manifest is not None and manifest_rel is not None:
        for mod in manifest.legacy_modules:
            label = mod.raw_path.strip() or f'legacy_modules[{mod.index}]'
            loc = f'{manifest_rel}:{label}'
            mod_abs, mod_rel, mod_err = _resolve_in_repo_file(
                mod.raw_path, repo_resolved
            )
            if mod_err is not None or mod_abs is None or mod_rel is None:
                add_finding(
                    severity='ERROR',
                    code='LEG01',
                    wall='W5-AgentHarness',
                    path=loc,
                    message=(
                        f'Declared legacy module `legacy_modules[{mod.index}].path` '
                        f'is invalid: {mod_err}.'
                    ),
                    instruction=(
                        'Point `legacy_modules[].path` to an existing file '
                        'strictly inside --repo before running modernization edits.'
                    ),
                )
            else:
                valid_modules[mod_rel] = (mod, mod_abs)
                declared_legacy_rels.add(mod_rel)

            if not mod.characterization_tests:
                add_finding(
                    severity='ERROR',
                    code='LEG01',
                    wall='W5-AgentHarness',
                    path=loc,
                    message=(
                        f'Legacy module `{label}` declares empty '
                        f'`characterization_tests`.'
                    ),
                    instruction=(
                        'Add at least one existing in-repo characterization test '
                        'file pinning current legacy behavior before editing.'
                    ),
                )
                continue

            module_has_valid_test = False
            for raw_ct in mod.characterization_tests:
                ct_abs, ct_rel, ct_err = _resolve_in_repo_file(
                    raw_ct, repo_resolved
                )
                if ct_err is not None or ct_abs is None or ct_rel is None:
                    add_finding(
                        severity='ERROR',
                        code='LEG01',
                        wall='W5-AgentHarness',
                        path=loc,
                        message=(
                            f'Characterization test {raw_ct!r} for `{label}` is '
                            f'invalid: {ct_err}.'
                        ),
                        instruction=(
                            'Ensure every path in `characterization_tests` exists '
                            'strictly inside --repo without `..` or external symlinks.'
                        ),
                    )
                else:
                    valid_char_tests.add(ct_rel)
                    module_has_valid_test = True

            if mod_rel is not None and module_has_valid_test:
                covered_legacy_rels.add(mod_rel)

    # Under --diff-only / --changed-files, flag modified monoliths lacking characterization.
    if diff_ctx.changed_lines is not None:
        threshold = (
            manifest.monolith_line_threshold
            if manifest is not None
            else DEFAULT_MONOLITH_THRESHOLD
        )
        exempt_globs = manifest.exempt_paths if manifest is not None else ()
        all_rel_list = [rel for _, rel in all_repo_py_files]
        all_rel_set = set(all_rel_list)
        for rel_path in sorted(diff_ctx.changed_lines):
            if not rel_path.endswith('.py') or _is_test_py_path(rel_path):
                continue
            if _has_skip_dir_segment(rel_path):
                continue
            if exempt_globs and _matches_any_glob(rel_path, exempt_globs):
                continue
            if rel_path in covered_legacy_rels or rel_path in declared_legacy_rels:
                continue
            candidate = repo_resolved / rel_path
            try:
                resolved = candidate.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_relative_to(repo_resolved) or not resolved.is_file():
                continue
            line_count = _count_file_lines(resolved)
            if line_count <= threshold:
                continue
            combined_repo_files = (
                all_rel_list
                if rel_path in all_rel_set
                else [*all_rel_list, *diff_ctx.changed_lines.keys()]
            )
            if _has_matching_char_test(rel_path, combined_repo_files):
                continue
            add_finding(
                severity='ERROR',
                code='LEG01',
                wall='W5-AgentHarness',
                path=f'{rel_path}:1',
                message=(
                    f'Modified legacy monolith `{rel_path}` ({line_count} lines > '
                    f'threshold {threshold}) lacks a manifest characterization '
                    f'entry or matching characterization/golden test file.'
                ),
                instruction=(
                    'Register this module in `legacy_manifest.json` with existing '
                    '`characterization_tests` (or add a matching characterization '
                    'test file) before modifying it.'
                ),
            )

    return valid_modules, valid_char_tests


def _check_leg02_file(
    parsed: ParsedFile,
    changed_lines: set[int] | None,
    add_finding: Any,
) -> None:
    """LEG02: Detects hardwired dependencies inside public functions lacking seams."""
    module_aliases = _collect_imports(parsed.tree.body)
    instruction = (
        'Inject a seam-named enabling-point parameter (e.g., `http_client`, '
        '`db_conn`, `env`, `runner`) or route the call through `self.<collaborator>` '
        'so characterization tests can substitute a deterministic stub.'
    )

    # Iteratively gather top-level functions and class methods (and nested public defs).
    func_items: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, bool]] = []
    stack: list[tuple[ast.AST, bool]] = [
        (stmt, False) for stmt in reversed(parsed.tree.body)
    ]
    while stack:
        node, in_class = stack.pop()
        if isinstance(node, ast.ClassDef):
            for child in reversed(node.body):
                stack.append((child, True))
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func_items.append((node, in_class))
            for child in reversed(node.body):
                if isinstance(
                    child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                ):
                    stack.append((child, False))

    for func, is_method in func_items:
        if func.name.startswith('_'):
            continue
        if _line_has_leg02_exemption(parsed, func.lineno):
            continue
        if _function_has_seam_param(func, is_method):
            continue

        # Collect local shadows (parameter names + local variable assignments).
        shadowed: set[str] = set()
        for arg in (
            *func.args.posonlyargs,
            *func.args.args,
            *func.args.kwonlyargs,
        ):
            shadowed.add(arg.arg)
        if func.args.vararg:
            shadowed.add(func.args.vararg.arg)
        if func.args.kwarg:
            shadowed.add(func.args.kwarg.arg)

        local_aliases = dict(module_aliases)
        local_aliases.update(_collect_nested_imports(func))

        first_body_line = func.body[0].lineno if func.body else func.lineno
        header_end = max(func.lineno, first_body_line - 1)
        header_changed = _span_intersects(
            func.lineno, header_end, changed_lines
        )

        # Iteratively walk function body, evaluating RHS before recording shadows.
        expr_stack: list[tuple[str, Any]] = [
            ('node', stmt) for stmt in reversed(func.body)
        ]
        while expr_stack:
            kind, payload = expr_stack.pop()
            if kind == 'shadow':
                tgt_names, is_env_alias = payload
                for tname in tgt_names:
                    if is_env_alias:
                        local_aliases[tname] = 'os.environ'
                        shadowed.discard(tname)
                    else:
                        shadowed.add(tname)
                continue

            cur = payload
            if isinstance(
                cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            if isinstance(cur, ast.Assign):
                rhs_res = _resolve_dotted(cur.value, local_aliases, shadowed)
                tgt_names = [
                    tgt.id for tgt in cur.targets if isinstance(tgt, ast.Name)
                ]
                if tgt_names:
                    expr_stack.append(
                        ('shadow', (tgt_names, rhs_res == 'os.environ'))
                    )
                for tgt in reversed(cur.targets):
                    expr_stack.append(('node', tgt))
                expr_stack.append(('node', cur.value))
                continue
            if isinstance(cur, ast.AnnAssign) and cur.value is not None:
                rhs_res = _resolve_dotted(cur.value, local_aliases, shadowed)
                if isinstance(cur.target, ast.Name):
                    expr_stack.append(
                        ('shadow', ([cur.target.id], rhs_res == 'os.environ'))
                    )
                expr_stack.append(('node', cur.target))
                expr_stack.append(('node', cur.value))
                continue

            hit = _detect_hardwired_leg02_target(cur, local_aliases, shadowed)
            if hit is not None:
                lineno = getattr(cur, 'lineno', func.lineno)
                end_lineno = getattr(cur, 'end_lineno', None) or lineno
                if not _line_has_leg02_exemption(parsed, lineno):
                    if header_changed or _span_intersects(
                        lineno, end_lineno, changed_lines
                    ):
                        add_finding(
                            severity='ERROR',
                            code='LEG02',
                            wall='W3-MonolithLifecycle',
                            path=f'{parsed.rel_path}:{lineno}',
                            message=(
                                f'Public callable `{func.name}` directly invokes '
                                f'hardwired dependency `{hit}` without a '
                                f'seam-named enabling-point parameter or '
                                f'`self.<attr>` collaborator.'
                            ),
                            instruction=instruction,
                        )
                # Do not double-report inner subscript/call of the exact same node.
                if isinstance(cur, ast.Call):
                    for arg_node in reversed(cur.args):
                        expr_stack.append(('node', arg_node))
                    for kw_node in reversed(cur.keywords):
                        expr_stack.append(('node', kw_node.value))
                    continue

            children = list(ast.iter_child_nodes(cur))
            for child in reversed(children):
                expr_stack.append(('node', child))


def _check_leg03(
    manifest: LegacyManifest | None,
    manifest_rel: str | None,
    repo_resolved: pathlib.Path,
    valid_modules: dict[str, tuple[LegacyModuleEntry, pathlib.Path]],
    checked_files: set[str],
    add_finding: Any,
) -> None:
    """LEG03: Verifies golden-master files, ISO dates, SHA-256 hashes, and drift."""
    if manifest is None or manifest_rel is None:
        return

    mod_abs_by_idx: dict[int, tuple[str, pathlib.Path]] = {
        entry.index: (rel, abs_p) for rel, (entry, abs_p) in valid_modules.items()
    }
    instruction = (
        'Keep every declared `golden_master` inside --repo with a valid ISO '
        '`verified_at` date, non-empty `cases[]` carrying 64-hex SHA-256 '
        '`input_hash`/`output_hash`, `drift_detected: false`, and an up-to-date '
        '`baseline_file_sha256` (or `reverified: true` after re-capturing).'
    )

    for mod in manifest.legacy_modules:
        if mod.golden_master is None:
            continue
        label = mod.raw_path.strip() or f'legacy_modules[{mod.index}]'
        manifest_loc = f'{manifest_rel}:{label}'
        gm_abs, gm_rel, gm_err = _resolve_in_repo_file(
            mod.golden_master, repo_resolved
        )
        if gm_err is not None or gm_abs is None or gm_rel is None:
            add_finding(
                severity='ERROR',
                code='LEG03',
                wall='W1-Contract',
                path=manifest_loc,
                message=(
                    f'Golden master `{mod.golden_master}` for `{label}` is '
                    f'invalid: {gm_err}.'
                ),
                instruction=instruction,
            )
            continue

        checked_files.add(gm_rel)
        gm_data = _load_strict_json(gm_abs, gm_rel)
        if not isinstance(gm_data, dict):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=f'Golden master {gm_rel} top-level JSON must be an object.',
                instruction=f'Set {gm_rel} root to a JSON object with `verified_at` and `cases`.',
            )

        raw_cases = gm_data.get('cases')
        if raw_cases is not None and not isinstance(raw_cases, list):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=f'`cases` in golden master {gm_rel} must be a JSON array.',
                instruction=f'Set `cases` in {gm_rel} to a list of case objects.',
            )
        if isinstance(raw_cases, list):
            for c_idx, c_item in enumerate(raw_cases):
                if not isinstance(c_item, dict):
                    raise FatalCliError(
                        code='INVALID_SCHEMA',
                        message=(
                            f'`cases[{c_idx}]` in golden master {gm_rel} must '
                            f'be a JSON object.'
                        ),
                        instruction=f'Use JSON objects for every entry in `{gm_rel}:cases`.',
                    )

        drift = gm_data.get('drift_detected')
        if drift is not None and not isinstance(drift, bool):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=(
                    f'`drift_detected` in {gm_rel} must be a boolean '
                    f'(got {drift!r}).'
                ),
                instruction=f'Set `drift_detected` in {gm_rel} to true or false.',
            )

        reverified = gm_data.get('reverified')
        if reverified is not None and not isinstance(reverified, bool):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=(
                    f'`reverified` in {gm_rel} must be a boolean '
                    f'(got {reverified!r}).'
                ),
                instruction=f'Set `reverified` in {gm_rel} to true or false.',
            )

        if not _is_valid_iso_date(gm_data.get('verified_at')):
            add_finding(
                severity='ERROR',
                code='LEG03',
                wall='W1-Contract',
                path=gm_rel,
                message=(
                    f'Golden master `{gm_rel}` is missing a valid ISO '
                    f'`verified_at` date (YYYY-MM-DD).'
                ),
                instruction=instruction,
            )

        if not raw_cases:
            add_finding(
                severity='ERROR',
                code='LEG03',
                wall='W1-Contract',
                path=gm_rel,
                message=f'Golden master `{gm_rel}` has missing or empty `cases[]`.',
                instruction=instruction,
            )
        else:
            for c_idx, case in enumerate(raw_cases):
                cid = str(case.get('id') or f'cases[{c_idx}]')
                in_hash = _normalize_sha256(case.get('input_hash'))
                out_hash = _normalize_sha256(case.get('output_hash'))
                if in_hash is None or out_hash is None:
                    missing_fields: list[str] = []
                    if in_hash is None:
                        missing_fields.append('input_hash')
                    if out_hash is None:
                        missing_fields.append('output_hash')
                    add_finding(
                        severity='ERROR',
                        code='LEG03',
                        wall='W1-Contract',
                        path=f'{gm_rel}:{cid}',
                        message=(
                            f'Golden master case `{cid}` has missing or invalid '
                            f'64-hex SHA-256 {", ".join(missing_fields)}.'
                        ),
                        instruction=instruction,
                    )

        if drift is True:
            add_finding(
                severity='ERROR',
                code='LEG03',
                wall='W1-Contract',
                path=gm_rel,
                message=(
                    f'Golden master `{gm_rel}` reports unresolved '
                    f'`drift_detected: true`.'
                ),
                instruction=instruction,
            )

        if 'baseline_file_sha256' in gm_data and gm_data['baseline_file_sha256'] is not None:
            expected_sha = _normalize_sha256(gm_data['baseline_file_sha256'])
            if expected_sha is None:
                add_finding(
                    severity='ERROR',
                    code='LEG03',
                    wall='W1-Contract',
                    path=gm_rel,
                    message=(
                        f'Golden master `{gm_rel}` has invalid 64-hex SHA-256 '
                        f'`baseline_file_sha256`.'
                    ),
                    instruction=instruction,
                )
            elif mod.index in mod_abs_by_idx:
                mod_rel, mod_abs = mod_abs_by_idx[mod.index]
                try:
                    live_sha = hashlib.sha256(mod_abs.read_bytes()).hexdigest().lower()
                except OSError:
                    live_sha = ''
                if live_sha and live_sha != expected_sha and reverified is not True:
                    add_finding(
                        severity='ERROR',
                        code='LEG03',
                        wall='W1-Contract',
                        path=gm_rel,
                        message=(
                            f'Golden master `{gm_rel}` `baseline_file_sha256` '
                            f'disagrees with live SHA-256 of `{mod_rel}` without '
                            f'`reverified: true`.'
                        ),
                        instruction=instruction,
                    )


def _count_ast_assertions(source: str) -> int | None:
    """Iteratively counts behavioral assertions/raises in Python test source."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return None
    count = 0
    stack: list[ast.AST] = [tree]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Assert):
            count += 1
        elif isinstance(cur, ast.Call):
            dotted = _dotted_name(cur.func) or ''
            last = dotted.rsplit('.', 1)[-1]
            if (
                dotted.startswith('self.assert')
                or dotted in ('pytest.raises', 'pytest.warns')
                or last in ('assertRaises', 'assertWarns', 'assertLogs')
            ):
                count += 1
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return count


def _count_ast_skips(source: str) -> int | None:
    """Iteratively counts skip/xfail decorators and inline skip calls (alias-aware)."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return None
    module_aliases = _collect_imports(tree.body)
    count = 0
    stack: list[tuple[ast.AST, dict[str, str]]] = [(tree, module_aliases)]
    while stack:
        cur, aliases = stack.pop()
        cur_aliases = aliases
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
            cur_aliases = dict(aliases)
            cur_aliases.update(_collect_nested_imports(cur))
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            for dec in cur.decorator_list:
                dec_expr = dec.func if isinstance(dec, ast.Call) else dec
                resolved = _resolve_dotted(dec_expr, aliases) or ''
                raw = _dotted_name(dec_expr) or ''
                if (
                    resolved in _SKIP_DECORATOR_TARGETS
                    or raw in _SKIP_DECORATOR_TARGETS
                ):
                    count += 1
        elif isinstance(cur, ast.Call):
            resolved = _resolve_dotted(cur.func, cur_aliases) or ''
            raw = _dotted_name(cur.func) or ''
            if (
                resolved in _SKIP_INLINE_CALLS
                or raw in _SKIP_INLINE_CALLS
                or resolved in ('unittest.SkipTest', 'pytest.skip', 'pytest.xfail')
            ):
                count += 1
        children = list(ast.iter_child_nodes(cur))
        for child in reversed(children):
            stack.append((child, cur_aliases))
    return count


def _char_test_weakened_in_diff(
    ct_rel: str,
    repo_resolved: pathlib.Path,
    diff_ctx: DiffContext,
) -> str | None:
    """Returns a reason string if declared characterization test was deleted/weakened."""
    if diff_ctx.git_root is None:
        return None
    stat = diff_ctx.diff_stats_by_repo_rel.get(ct_rel)
    live_path = repo_resolved / ct_rel

    # Compute git-root-relative path of ct_rel.
    try:
        ct_git_rel = (repo_resolved / ct_rel).relative_to(diff_ctx.git_root).as_posix()
    except ValueError:
        ct_git_rel = ct_rel

    if stat is not None and stat.is_deleted:
        return f'characterization test `{ct_rel}` was deleted in this diff'

    base_show = _run_git(
        diff_ctx.git_root,
        ['show', f'{diff_ctx.base_ref}:{ct_git_rel}'],
        binary=True,
    )
    if base_show.returncode == 0 and not live_path.is_file():
        return f'characterization test `{ct_rel}` was removed from working tree'

    if stat is None:
        return None

    if base_show.returncode == 0 and live_path.is_file():
        base_text = base_show.stdout.decode('utf-8-sig', errors='replace')
        try:
            live_text = live_path.read_text(encoding='utf-8-sig', errors='replace')
        except OSError:
            live_text = ''
        base_skips = _count_ast_skips(base_text)
        live_skips = _count_ast_skips(live_text)
        if (
            base_skips is not None
            and live_skips is not None
            and live_skips > base_skips
        ):
            return (
                f'skip/xfail directive added to characterization test '
                f'`{ct_rel}` ({base_skips} -> {live_skips})'
            )
        base_asserts = _count_ast_assertions(base_text)
        live_asserts = _count_ast_assertions(live_text)
        if (
            base_asserts is not None
            and live_asserts is not None
            and live_asserts < base_asserts
        ):
            return (
                f'characterization test `{ct_rel}` lost assertions '
                f'({base_asserts} -> {live_asserts})'
            )

    for added_ln in stat.added_text_lines:
        if _SKIP_ADD_RE.match(added_ln):
            return f'skip/xfail directive added to characterization test `{ct_rel}`'

    deleted_asserts = sum(
        1 for ln in stat.deleted_text_lines if _ASSERT_LINE_RE.match(ln)
    )
    added_asserts = sum(
        1 for ln in stat.added_text_lines if _ASSERT_LINE_RE.match(ln)
    )
    if deleted_asserts > added_asserts:
        return (
            f'characterization test `{ct_rel}` deleted {deleted_asserts} '
            f'assertion line(s) in diff'
        )
    return None


def _check_leg04(
    manifest: LegacyManifest | None,
    repo_resolved: pathlib.Path,
    valid_modules: dict[str, tuple[LegacyModuleEntry, pathlib.Path]],
    diff_ctx: DiffContext,
    add_finding: Any,
) -> None:
    """LEG04: Blocks Tourist-Trap high-churn rewrites without seams or intact baselines."""
    if not diff_ctx.has_base_commit or diff_ctx.git_root is None:
        return

    threshold = (
        manifest.monolith_line_threshold
        if manifest is not None
        else DEFAULT_MONOLITH_THRESHOLD
    )
    max_ratio = (
        manifest.max_rewrite_ratio
        if manifest is not None
        else DEFAULT_MAX_REWRITE_RATIO
    )
    exempt_globs = manifest.exempt_paths if manifest is not None else ()
    instruction = (
        'Avoid simultaneous Tourist-Trap rewrites: first declare and extract '
        'minimal enabling-point seams in `legacy_manifest.json`, keep '
        'characterization tests intact without skips/deleted assertions, and '
        'modernize in incremental slices below `max_rewrite_ratio`.'
    )

    for repo_rel, stat in sorted(diff_ctx.diff_stats_by_repo_rel.items()):
        if stat.is_deleted or stat.is_new_file:
            continue
        if not repo_rel.endswith('.py') or _is_test_py_path(repo_rel):
            continue
        if exempt_globs and _matches_any_glob(repo_rel, exempt_globs):
            continue

        base_git_rel = stat.old_git_rel or stat.git_rel
        show_proc = _run_git(
            diff_ctx.git_root,
            ['show', f'{diff_ctx.base_ref}:{base_git_rel}'],
            binary=True,
        )
        # Brand-new files absent at <base_ref> are strictly exempt.
        if show_proc.returncode != 0:
            continue

        base_lines = max(1, len(show_proc.stdout.splitlines()))
        rewrite_ratio = max(stat.added_lines, stat.deleted_lines) / base_lines
        if rewrite_ratio <= max_ratio:
            continue

        mod_pair = valid_modules.get(repo_rel)
        if mod_pair is None and base_lines <= threshold:
            continue

        reasons: list[str] = []
        if mod_pair is None:
            reasons.append(
                f'undeclared monolith ({base_lines} base lines > {threshold}) '
                f'has no wrapped seams'
            )
        else:
            mod_entry, _ = mod_pair
            if not mod_entry.seams:
                reasons.append('declared `seams` list is empty `[]`')
            for raw_ct in mod_entry.characterization_tests:
                norm_ct = _normalize_rel_path(raw_ct)
                weak_reason = _char_test_weakened_in_diff(
                    norm_ct, repo_resolved, diff_ctx
                )
                if weak_reason is not None:
                    reasons.append(weak_reason)

        if reasons:
            add_finding(
                severity='ERROR',
                code='LEG04',
                wall='W5-AgentHarness',
                path=f'{repo_rel}:1',
                message=(
                    f'Tourist-Trap rewrite detected on `{repo_rel}`: '
                    f'rewrite_ratio={rewrite_ratio:.2f} > {max_ratio:.2f} '
                    f'(+{stat.added_lines}/-{stat.deleted_lines} over '
                    f'{base_lines} base lines) while {"; ".join(reasons)}.'
                ),
                instruction=instruction,
            )


def _collect_module_globals(tree: ast.Module) -> set[str]:
    """Collects top-level module variable names bound via Assign/AnnAssign."""
    names: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                _collect_target_names(tgt, names)
        elif isinstance(stmt, ast.AnnAssign):
            _collect_target_names(stmt.target, names)
    return names


def _is_path_rename_or_replace_call(
    call: ast.Call,
    non_path_vars: set[str],
) -> bool:
    """Returns True iff a .rename()/.replace() call matches Path(target) semantics."""
    if not isinstance(call.func, ast.Attribute):
        return False
    recv = call.func.value
    if isinstance(recv, (ast.Constant, ast.JoinedStr)):
        return False
    if isinstance(recv, ast.Call):
        r_attr = recv.func.attr if isinstance(recv.func, ast.Attribute) else ''
        r_name = _dotted_name(recv.func) or ''
        if r_name == 'str' or r_attr in (
            'strip',
            'lstrip',
            'rstrip',
            'lower',
            'upper',
            'title',
            'format',
            'join',
            'decode',
            'replace',
        ):
            return False
    if isinstance(recv, ast.Name) and recv.id in non_path_vars:
        return False

    if len(call.args) == 1 and not call.keywords:
        target_arg = call.args[0]
    elif (
        not call.args
        and len(call.keywords) == 1
        and call.keywords[0].arg == 'target'
    ):
        target_arg = call.keywords[0].value
    else:
        return False

    if isinstance(target_arg, (ast.Dict, ast.DictComp, ast.Lambda)):
        return False
    if (
        isinstance(target_arg, ast.Attribute)
        and isinstance(target_arg.value, ast.Name)
        and target_arg.value.id in ('str', 'int', 'float')
    ):
        return False
    return True


def _collect_str_assignments(
    stmts: Sequence[ast.stmt],
    seed: dict[str, str] | None = None,
) -> dict[str, str]:
    """Iteratively collects simple string-constant assignments from stmts."""
    str_vars: dict[str, str] = dict(seed) if seed else {}
    pre_stack: list[ast.AST] = list(reversed(stmts))
    while pre_stack:
        cur = pre_stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, ast.Assign) and len(cur.targets) == 1:
            tgt = cur.targets[0]
            if isinstance(tgt, ast.Name):
                frag = _extract_string_fragments(cur.value, str_vars)
                if frag:
                    str_vars[tgt.id] = frag
        elif (
            isinstance(cur, ast.AnnAssign)
            and cur.value is not None
            and isinstance(cur.target, ast.Name)
        ):
            frag = _extract_string_fragments(cur.value, str_vars)
            if frag:
                str_vars[cur.target.id] = frag
        children = list(ast.iter_child_nodes(cur))
        pre_stack.extend(reversed(children))
    return str_vars


def _detect_side_effects_in_file(
    parsed: ParsedFile,
    changed_lines: set[int] | None,
) -> dict[str, int]:
    """Iteratively detects LEG05 side-effect categories -> first offending lineno."""
    detected: dict[str, int] = {}
    module_aliases = _collect_imports(parsed.tree.body)
    module_globals = _collect_module_globals(parsed.tree)
    module_str_vars = _collect_str_assignments(parsed.tree.body)

    def record(cat: str, node: ast.AST) -> None:
        lineno = getattr(node, 'lineno', 1)
        end_lineno = getattr(node, 'end_lineno', None) or lineno
        if not _span_intersects(lineno, end_lineno, changed_lines):
            return
        if cat not in detected or lineno < detected[cat]:
            detected[cat] = lineno

    def scan_block(
        stmts: Sequence[ast.stmt],
        aliases: dict[str, str],
        explicit_globals: set[str],
        local_bindings: set[str],
        in_function: bool,
        base_str_vars: dict[str, str],
        non_path_vars: set[str],
    ) -> None:
        inherited_strs = {
            k: v
            for k, v in base_str_vars.items()
            if k not in local_bindings or k in explicit_globals
        }
        local_str_vars = _collect_str_assignments(stmts, seed=inherited_strs)

        stack: list[ast.AST] = list(reversed(stmts))
        while stack:
            cur = stack.pop()
            if isinstance(
                cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue

            # Global state writes via Assign / AugAssign / AnnAssign / Delete.
            if isinstance(cur, ast.Assign):
                for tgt in cur.targets:
                    if isinstance(tgt, ast.Subscript):
                        res = _resolve_dotted(tgt.value, aliases)
                        if res == 'os.environ':
                            record('global_state', cur)
                        elif (
                            in_function
                            and isinstance(tgt.value, ast.Name)
                            and (
                                tgt.value.id in explicit_globals
                                or (
                                    tgt.value.id in module_globals
                                    and tgt.value.id not in local_bindings
                                )
                            )
                        ):
                            record('global_state', cur)
                    elif (
                        in_function
                        and isinstance(tgt, ast.Name)
                        and tgt.id in explicit_globals
                    ):
                        record('global_state', cur)
            elif isinstance(cur, ast.AugAssign):
                if _resolve_dotted(cur.target, aliases) == 'os.environ':
                    record('global_state', cur)
                elif (
                    in_function
                    and isinstance(cur.target, ast.Name)
                    and (
                        cur.target.id in explicit_globals
                        or (
                            cur.target.id in module_globals
                            and cur.target.id not in local_bindings
                        )
                    )
                ):
                    record('global_state', cur)
                elif isinstance(cur.target, ast.Subscript):
                    if _resolve_dotted(cur.target.value, aliases) == 'os.environ':
                        record('global_state', cur)
            elif isinstance(cur, ast.AnnAssign) and cur.value is not None:
                if (
                    in_function
                    and isinstance(cur.target, ast.Name)
                    and cur.target.id in explicit_globals
                ):
                    record('global_state', cur)
            elif isinstance(cur, ast.Delete):
                for tgt in cur.targets:
                    if isinstance(tgt, ast.Subscript):
                        res = _resolve_dotted(tgt.value, aliases)
                        if res == 'os.environ':
                            record('global_state', cur)
                        elif (
                            in_function
                            and isinstance(tgt.value, ast.Name)
                            and (
                                tgt.value.id in explicit_globals
                                or (
                                    tgt.value.id in module_globals
                                    and tgt.value.id not in local_bindings
                                )
                            )
                        ):
                            record('global_state', cur)
                    elif (
                        in_function
                        and isinstance(tgt, ast.Name)
                        and tgt.id in explicit_globals
                    ):
                        record('global_state', cur)

            if isinstance(cur, ast.Call):
                resolved = _resolve_dotted(cur.func, aliases) or ''
                attr_name = (
                    cur.func.attr if isinstance(cur.func, ast.Attribute) else ''
                )

                # file_write
                if resolved in ('open', 'builtins.open', 'io.open'):
                    if _is_write_open_mode(cur, is_method_open=False):
                        record('file_write', cur)
                elif attr_name == 'open' and _is_write_open_mode(
                    cur, is_method_open=True
                ):
                    record('file_write', cur)
                elif attr_name in ('write_text', 'write_bytes'):
                    record('file_write', cur)
                elif resolved in OS_FILE_WRITE_FUNCS:
                    record('file_write', cur)
                elif attr_name == 'unlink' and not cur.args:
                    record('file_write', cur)
                elif attr_name in (
                    'rename',
                    'replace',
                ) and _is_path_rename_or_replace_call(cur, non_path_vars):
                    record('file_write', cur)
                elif resolved.startswith('shutil.'):
                    fn = resolved.split('.', 1)[1]
                    if fn not in SHUTIL_READONLY_FUNCS:
                        record('file_write', cur)

                # http_request
                if resolved.startswith('requests.'):
                    if resolved.split('.', 1)[1] in HTTP_CLIENT_METHODS:
                        record('http_request', cur)
                elif resolved.startswith('httpx.'):
                    if resolved.split('.', 1)[1] in HTTP_CLIENT_METHODS:
                        record('http_request', cur)
                elif resolved in (
                    'urllib.request.urlopen',
                    'urllib.request.urlretrieve',
                    'socket.create_connection',
                ):
                    record('http_request', cur)
                elif resolved.startswith('http.client.'):
                    record('http_request', cur)

                # subprocess
                if resolved in SUBPROCESS_CALLS or (
                    resolved.startswith('subprocess.')
                    and resolved.split('.', 1)[1]
                    in ('run', 'Popen', 'call', 'check_call', 'check_output')
                ):
                    record('subprocess', cur)

                # db_write
                if attr_name == 'commit' and not cur.args and not cur.keywords:
                    record('db_write', cur)
                elif attr_name in ('execute', 'executemany', 'executescript'):
                    sql_expr: ast.expr | None = (
                        cur.args[0] if cur.args else None
                    )
                    for kw in cur.keywords:
                        if kw.arg in ('sql', 'query', 'statement'):
                            sql_expr = kw.value
                    if sql_expr is not None:
                        sql_text = _extract_string_fragments(
                            sql_expr, local_str_vars
                        )
                        if _DB_WRITE_SQL_RE.search(sql_text):
                            record('db_write', cur)

                # global_state via env / container mutation
                if resolved in ('os.putenv', 'os.unsetenv'):
                    record('global_state', cur)
                elif resolved.startswith('os.environ.'):
                    if resolved.split('.', 2)[2] in ENV_MUTATING_METHODS:
                        record('global_state', cur)
                elif (
                    in_function
                    and isinstance(cur.func, ast.Attribute)
                    and attr_name in CONTAINER_MUTATING_METHODS
                    and isinstance(cur.func.value, ast.Name)
                    and (
                        cur.func.value.id in explicit_globals
                        or (
                            cur.func.value.id in module_globals
                            and cur.func.value.id not in local_bindings
                        )
                    )
                ):
                    record('global_state', cur)

            children = list(ast.iter_child_nodes(cur))
            stack.extend(reversed(children))

    # Scan module-level statements.
    scan_block(
        parsed.tree.body,
        module_aliases,
        explicit_globals=set(),
        local_bindings=set(),
        in_function=False,
        base_str_vars=module_str_vars,
        non_path_vars=set(module_str_vars.keys()),
    )

    # Iteratively scan every function/method in the module.
    fn_stack: list[ast.AST] = list(reversed(parsed.tree.body))
    while fn_stack:
        node = fn_stack.pop()
        if isinstance(node, ast.ClassDef):
            fn_stack.extend(reversed(node.body))
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            exp_globals, loc_binds = _analyze_func_bindings(node)
            fn_aliases = dict(module_aliases)
            fn_aliases.update(_collect_nested_imports(node))
            non_path: set[str] = set()
            for arg in (
                *node.args.posonlyargs,
                *node.args.args,
                *node.args.kwonlyargs,
            ):
                if arg.annotation is not None:
                    ann = (_dotted_name(arg.annotation) or '').lower()
                    if ann in (
                        'str',
                        'bytes',
                        'datetime',
                        'datetime.datetime',
                        'datetime.date',
                        'datetime.time',
                        'date',
                        'time',
                        'dataframe',
                        'pd.dataframe',
                        'series',
                        'pd.series',
                    ):
                        non_path.add(arg.arg)
            scan_block(
                node.body,
                fn_aliases,
                explicit_globals=exp_globals,
                local_bindings=loc_binds,
                in_function=True,
                base_str_vars=module_str_vars,
                non_path_vars=non_path,
            )
            for child in reversed(node.body):
                if isinstance(
                    child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                ):
                    fn_stack.append(child)

    return detected


def _analyze_func_bindings(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[set[str], set[str]]:
    """Iteratively collects (explicit_globals, local_bindings) inside func."""
    explicit_globals: set[str] = set()
    local_bindings: set[str] = set()

    for arg in (
        *func.args.posonlyargs,
        *func.args.args,
        *func.args.kwonlyargs,
    ):
        local_bindings.add(arg.arg)
    if func.args.vararg:
        local_bindings.add(func.args.vararg.arg)
    if func.args.kwarg:
        local_bindings.add(func.args.kwarg.arg)

    # Pass 1: find all `global` declarations first.
    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, ast.Global):
            explicit_globals.update(cur.names)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))

    # Pass 2: collect non-global local bindings.
    stack = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            local_bindings.add(cur.name)
            continue
        if isinstance(cur, ast.Assign):
            for tgt in cur.targets:
                tmp: set[str] = set()
                _collect_target_names(tgt, tmp)
                local_bindings.update(tmp - explicit_globals)
        elif isinstance(cur, ast.AnnAssign) and cur.value is not None:
            tmp = set()
            _collect_target_names(cur.target, tmp)
            local_bindings.update(tmp - explicit_globals)
        elif isinstance(cur, (ast.For, ast.AsyncFor)):
            tmp = set()
            _collect_target_names(cur.target, tmp)
            local_bindings.update(tmp - explicit_globals)
        elif isinstance(cur, (ast.With, ast.AsyncWith)):
            for item in cur.items:
                if item.optional_vars is not None:
                    tmp = set()
                    _collect_target_names(item.optional_vars, tmp)
                    local_bindings.update(tmp - explicit_globals)
        elif isinstance(cur, ast.ExceptHandler) and cur.name:
            local_bindings.add(cur.name)
        elif isinstance(cur, ast.NamedExpr):
            if cur.target.id not in explicit_globals:
                local_bindings.add(cur.target.id)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))

    return explicit_globals, local_bindings


def _check_leg05(
    valid_modules: dict[str, tuple[LegacyModuleEntry, pathlib.Path]],
    parsed_cache: dict[str, ParsedFile],
    manifest_rel: str | None,
    diff_ctx: DiffContext,
    add_finding: Any,
) -> None:
    """LEG05: Flags undocumented side-effect categories in declared legacy modules."""
    manifest_touched = (
        diff_ctx.changed_lines is not None
        and manifest_rel is not None
        and manifest_rel in diff_ctx.changed_lines
    )

    for rel_path, (mod_entry, _) in sorted(valid_modules.items()):
        parsed = parsed_cache.get(rel_path)
        if parsed is None:
            continue
        file_changed: set[int] | None = None
        if diff_ctx.changed_lines is not None and not manifest_touched:
            if rel_path not in diff_ctx.changed_lines:
                continue
            file_changed = diff_ctx.changed_lines[rel_path]

        detected = _detect_side_effects_in_file(parsed, file_changed)
        for category, lineno in sorted(detected.items()):
            if category in mod_entry.documented_side_effects:
                continue
            add_finding(
                severity='WARNING',
                code='LEG05',
                wall='W2-Parity',
                path=f'{rel_path}:{lineno}',
                message=(
                    f'Legacy module `{rel_path}` performs undocumented '
                    f'`{category}` side effect omitted from '
                    f'`documented_side_effects`.'
                ),
                instruction=(
                    f'Add `{category}` to `documented_side_effects` for '
                    f'`{rel_path}` in `legacy_manifest.json` (or wrap the '
                    f'side effect behind an injected seam).'
                ),
            )


def _iter_direct_exprs(stmt: ast.stmt) -> list[ast.expr]:
    """Returns top-level expressions directly evaluated by stmt (not child blocks)."""
    exprs: list[ast.expr] = []
    if isinstance(stmt, ast.Expr):
        exprs.append(stmt.value)
    elif isinstance(stmt, ast.Assign):
        exprs.append(stmt.value)
        exprs.extend(stmt.targets)
    elif isinstance(stmt, ast.AnnAssign):
        if stmt.value is not None:
            exprs.append(stmt.value)
        exprs.append(stmt.target)
    elif isinstance(stmt, ast.AugAssign):
        exprs.append(stmt.value)
        exprs.append(stmt.target)
    elif isinstance(stmt, ast.Delete):
        exprs.extend(stmt.targets)
    elif isinstance(stmt, ast.Return) and stmt.value is not None:
        exprs.append(stmt.value)
    elif isinstance(stmt, ast.Assert):
        exprs.append(stmt.test)
        if stmt.msg is not None:
            exprs.append(stmt.msg)
    elif isinstance(stmt, ast.Raise):
        if stmt.exc is not None:
            exprs.append(stmt.exc)
        if stmt.cause is not None:
            exprs.append(stmt.cause)
    elif isinstance(stmt, (ast.If, ast.While)):
        exprs.append(stmt.test)
    elif isinstance(stmt, (ast.For, ast.AsyncFor)):
        exprs.append(stmt.iter)
    return exprs


def _is_absolute_path_literal(expr: ast.expr) -> bool:
    """Returns True if expr is or wraps an absolute filesystem path literal."""
    cur: ast.expr = expr
    for _ in range(16):
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            val = cur.value
            return (
                val.startswith('/')
                or val.startswith('\\')
                or bool(_WIN_ABS_PATH_RE.match(val))
            )
        if isinstance(cur, ast.JoinedStr) and cur.values:
            first = cur.values[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                val = first.value
                return (
                    val.startswith('/')
                    or val.startswith('\\')
                    or bool(_WIN_ABS_PATH_RE.match(val))
                )
            return False
        if isinstance(cur, ast.Call):
            dotted = _dotted_name(cur.func) or ''
            if (
                dotted
                in (
                    'Path',
                    'pathlib.Path',
                    'PurePath',
                    'pathlib.PurePath',
                    'PurePosixPath',
                    'PosixPath',
                    'str',
                    'os.fspath',
                )
                and cur.args
            ):
                if any(_is_absolute_path_literal(a) for a in cur.args):
                    return True
                return False
            return False
        return False
    return False


def _expr_contains_parent_escape(expr: ast.expr) -> bool:
    """Returns True if expr contains literal `..` path traversal or `.parent`."""
    stack: list[ast.AST] = [expr]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            parts = pathlib.PurePosixPath(cur.value.replace('\\', '/')).parts
            if '..' in parts:
                return True
        elif isinstance(cur, ast.Attribute) and cur.attr == 'parent':
            return True
        stack.extend(ast.iter_child_nodes(cur))
    return False


def _context_temp_factory_kind(
    expr: ast.expr,
    aliases: dict[str, str],
) -> str | None:
    """Returns 'root' for TemporaryDirectory(), 'child' for NamedTemporaryFile()."""
    if not isinstance(expr, ast.Call):
        return None
    resolved = _resolve_dotted(expr.func, aliases) or ''
    if resolved in ('tempfile.TemporaryDirectory', 'TemporaryDirectory'):
        return 'root'
    if resolved in ('tempfile.NamedTemporaryFile', 'NamedTemporaryFile'):
        return 'child'
    return None


def _is_trivial_rel_segment(expr: ast.expr) -> bool:
    """Returns True for empty or '.' constant segments that do not descend."""
    return isinstance(expr, ast.Constant) and expr.value in ('', '.')


def _classify_temp_expr(
    expr: ast.expr,
    temp_dir_roots: set[str],
    temp_child_vars: set[str],
    aliases: dict[str, str],
    *,
    allow_context_factory: bool = False,
) -> tuple[str, str | None] | None:
    """Iteratively classifies a temp-rooted expression as ('root'|'child', root_var).

    Rejects `..`, `.parent`, absolute RHS/join segments, and `.with_name`/
    `.with_suffix`/`.with_stem` invoked on a temp-directory root (which would
    create a sibling outside the temp directory) while allowing them on strict
    child paths inside a temp directory.
    """
    if _expr_contains_parent_escape(expr):
        return None

    ops: list[str] = []
    cur: ast.expr = expr
    base_kind: str | None = None
    base_var: str | None = None

    for _ in range(64):
        if isinstance(cur, ast.Name):
            if cur.id in temp_child_vars:
                base_kind, base_var = 'child', cur.id
                break
            if cur.id in temp_dir_roots:
                base_kind, base_var = 'root', cur.id
                break
            return None
        if isinstance(cur, ast.Attribute):
            dn = _dotted_name(cur)
            if dn and dn in temp_child_vars:
                base_kind, base_var = 'child', dn
                break
            if dn and dn in temp_dir_roots:
                base_kind, base_var = 'root', dn
                break
            if cur.attr == 'name':
                ops.append('preserve')
                cur = cur.value
                continue
            return None
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div):
            if _is_absolute_path_literal(cur.right):
                return None
            ops.append(
                'preserve' if _is_trivial_rel_segment(cur.right) else 'descend'
            )
            cur = cur.left
            continue
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            if (
                isinstance(cur.right, ast.Constant)
                and isinstance(cur.right.value, str)
                and (
                    cur.right.value.startswith('/')
                    or cur.right.value.startswith('\\')
                )
            ):
                ops.append('descend')
            else:
                ops.append('add_noslash')
            cur = cur.left
            continue
        if isinstance(cur, ast.JoinedStr):
            if not cur.values:
                return None
            first = cur.values[0]
            if not isinstance(first, ast.FormattedValue):
                return None
            has_sep = False
            if len(cur.values) > 1:
                nxt = cur.values[1]
                if (
                    isinstance(nxt, ast.Constant)
                    and isinstance(nxt.value, str)
                    and (nxt.value.startswith('/') or nxt.value.startswith('\\'))
                ):
                    has_sep = True
            ops.append('descend' if has_sep else 'add_noslash')
            cur = first.value
            continue
        if isinstance(cur, ast.Subscript):
            ops.append('preserve')
            cur = cur.value
            continue
        if isinstance(cur, ast.Call):
            resolved = _resolve_dotted(cur.func, aliases) or ''
            if resolved in ('tempfile.mkstemp', 'mkstemp'):
                base_kind, base_var = 'child', None
                break
            if resolved in DIRECT_TEMP_FACTORY_CALLS:
                base_kind, base_var = 'root', None
                break
            if allow_context_factory:
                ctx_kind = _context_temp_factory_kind(cur, aliases)
                if ctx_kind is not None:
                    base_kind, base_var = ctx_kind, None
                    break
            if (
                isinstance(cur.func, ast.Attribute)
                and cur.func.attr == 'mktemp'
                and isinstance(cur.func.value, ast.Name)
                and (
                    cur.func.value.id in temp_dir_roots
                    or cur.func.value.id in temp_child_vars
                )
            ):
                base_kind, base_var = 'root', cur.func.value.id
                break
            if resolved in (
                'Path',
                'pathlib.Path',
                'PurePath',
                'pathlib.PurePath',
                'PurePosixPath',
                'PosixPath',
                'str',
                'os.fspath',
            ):
                if not cur.args:
                    return None
                for extra in cur.args[1:]:
                    if _is_absolute_path_literal(extra):
                        return None
                has_child = any(
                    not _is_trivial_rel_segment(e) for e in cur.args[1:]
                )
                ops.append('descend' if has_child else 'preserve')
                cur = cur.args[0]
                continue
            if resolved == 'os.path.join':
                if not cur.args:
                    return None
                for extra in cur.args[1:]:
                    if _is_absolute_path_literal(extra):
                        return None
                has_child = any(
                    not _is_trivial_rel_segment(e) for e in cur.args[1:]
                )
                ops.append('descend' if has_child else 'preserve')
                cur = cur.args[0]
                continue
            if isinstance(cur.func, ast.Attribute):
                attr = cur.func.attr
                if attr == 'joinpath':
                    for arg in cur.args:
                        if _is_absolute_path_literal(arg):
                            return None
                    has_child = any(
                        not _is_trivial_rel_segment(a) for a in cur.args
                    )
                    ops.append('descend' if has_child else 'preserve')
                    cur = cur.func.value
                    continue
                if attr in ('resolve', 'absolute', 'as_posix'):
                    ops.append('preserve')
                    cur = cur.func.value
                    continue
                if attr in ('with_name', 'with_suffix', 'with_stem'):
                    for arg in cur.args:
                        if _is_absolute_path_literal(arg):
                            return None
                    ops.append('sibling_op')
                    cur = cur.func.value
                    continue
            return None
        return None
    else:
        return None

    if base_kind is None:
        return None

    kind = base_kind
    for op in reversed(ops):
        if op == 'descend':
            kind = 'child'
        elif op == 'preserve':
            continue
        elif op in ('sibling_op', 'add_noslash'):
            if kind != 'child':
                return None
            kind = 'child'
    return kind, base_var


def _extract_target_id_and_literal(
    expr: ast.expr,
) -> tuple[str | None, str | None]:
    """Extracts root variable/self.attr name or string literal for per-target cleanup."""
    cur: ast.expr = expr
    steps = 0
    while steps < 32:
        steps += 1
        if isinstance(cur, ast.Name):
            return cur.id, None
        if isinstance(cur, ast.Attribute):
            if cur.attr == 'name':
                cur = cur.value
                continue
            dn = _dotted_name(cur)
            if dn and dn.startswith('self.'):
                return dn, None
            break
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            return None, cur.value
        if isinstance(cur, ast.Call):
            dotted = _dotted_name(cur.func) or ''
            if dotted in ('Path', 'pathlib.Path', 'str', 'os.fspath') and cur.args:
                cur = cur.args[0]
                continue
        break
    return None, None


@dataclasses.dataclass
class CleanupSummary:
    """Summarizes resources restored by a `finally`, `addCleanup`, or `tearDown` block.

    Attributes:
        env_restored: Optional. True if the cleanup block restores
            `os.environ`; false otherwise. Defaults to `False`.
        chdir_restored: Optional. True if the cleanup block restores the
            current working directory; false otherwise. Defaults to `False`.
        restored_globals: Optional. A set of global variable names restored by
            the cleanup block. Defaults to an empty set.
        cleaned_file_vars: Optional. A set of file path variable names removed
            by the cleanup block. Defaults to an empty set.
        cleaned_file_literals: Optional. A set of file path string literals
            removed by the cleanup block. Defaults to an empty set.
    """

    env_restored: bool = False
    chdir_restored: bool = False
    restored_globals: set[str] = dataclasses.field(default_factory=set)
    cleaned_file_vars: set[str] = dataclasses.field(default_factory=set)
    cleaned_file_literals: set[str] = dataclasses.field(default_factory=set)


def _summarize_cleanup_nodes(
    nodes: Sequence[ast.AST],
    aliases: dict[str, str],
) -> CleanupSummary:
    """Iteratively inspects cleanup statements to identify restored resources."""
    summary = CleanupSummary()
    stack: list[ast.AST] = list(reversed(nodes))
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Assign):
            for tgt in cur.targets:
                if isinstance(tgt, ast.Name):
                    summary.restored_globals.add(tgt.id)
                elif isinstance(tgt, ast.Subscript):
                    res = _resolve_dotted(tgt.value, aliases) or ''
                    if res == 'os.environ':
                        summary.env_restored = True
                    elif isinstance(tgt.value, ast.Name):
                        summary.restored_globals.add(tgt.value.id)
                    elif isinstance(tgt.value, ast.Attribute):
                        dn = _dotted_name(tgt.value)
                        if dn:
                            summary.restored_globals.add(dn)
                            summary.restored_globals.add(tgt.value.attr)
                elif isinstance(tgt, ast.Attribute):
                    dn = _dotted_name(tgt)
                    if dn:
                        summary.restored_globals.add(dn)
                        summary.restored_globals.add(tgt.attr)
        elif isinstance(cur, ast.Delete):
            for tgt in cur.targets:
                if isinstance(tgt, ast.Subscript):
                    res = _resolve_dotted(tgt.value, aliases) or ''
                    if res == 'os.environ':
                        summary.env_restored = True
                    elif isinstance(tgt.value, ast.Name):
                        summary.restored_globals.add(tgt.value.id)
                    elif isinstance(tgt.value, ast.Attribute):
                        dn = _dotted_name(tgt.value)
                        if dn:
                            summary.restored_globals.add(dn)
                            summary.restored_globals.add(tgt.value.attr)
                elif isinstance(tgt, ast.Name):
                    summary.restored_globals.add(tgt.id)
        elif isinstance(cur, ast.AugAssign):
            if _resolve_dotted(cur.target, aliases) == 'os.environ':
                summary.env_restored = True
            elif isinstance(cur.target, ast.Name):
                summary.restored_globals.add(cur.target.id)
            elif isinstance(cur.target, ast.Attribute):
                dn = _dotted_name(cur.target)
                if dn:
                    summary.restored_globals.add(dn)
                    summary.restored_globals.add(cur.target.attr)
        elif isinstance(cur, ast.Call):
            res = _resolve_dotted(cur.func, aliases) or ''
            attr = cur.func.attr if isinstance(cur.func, ast.Attribute) else ''
            if res in ('os.putenv', 'os.unsetenv') or (
                res.startswith('os.environ.')
                and res.split('.', 2)[2] in ENV_RESTORE_METHODS
            ):
                summary.env_restored = True
            if res == 'os.chdir':
                summary.chdir_restored = True
            if attr in CONTAINER_MUTATING_METHODS and isinstance(
                cur.func, ast.Attribute
            ):
                if isinstance(cur.func.value, ast.Name):
                    summary.restored_globals.add(cur.func.value.id)
                else:
                    dn = _dotted_name(cur.func.value)
                    if dn:
                        summary.restored_globals.add(dn)
                        summary.restored_globals.add(dn.rsplit('.', 1)[-1])
            if (
                res in ('os.unlink', 'os.remove', 'os.rmdir', 'shutil.rmtree')
                and cur.args
            ):
                vname, lit = _extract_target_id_and_literal(cur.args[0])
                if vname:
                    summary.cleaned_file_vars.add(vname)
                if lit:
                    summary.cleaned_file_literals.add(lit)
            elif attr in CLEANUP_FS_METHODS and isinstance(
                cur.func, ast.Attribute
            ):
                vname, lit = _extract_target_id_and_literal(cur.func.value)
                if vname:
                    summary.cleaned_file_vars.add(vname)
                if lit:
                    summary.cleaned_file_literals.add(lit)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return summary


def _summarize_add_cleanup_calls(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    local_helpers: dict[str, ast.FunctionDef | ast.AsyncFunctionDef],
) -> CleanupSummary:
    """Iteratively inspects addCleanup(...) calls in stmts."""
    summary = CleanupSummary()
    stack: list[ast.AST] = list(reversed(stmts))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, ast.Call):
            dotted = _dotted_name(cur.func) or ''
            if dotted in ('self.addCleanup', 'addCleanup') and cur.args:
                cb = cur.args[0]
                cb_res = _resolve_dotted(cb, aliases) or ''
                cb_attr = cb.attr if isinstance(cb, ast.Attribute) else ''
                if cb_res == 'os.chdir':
                    summary.chdir_restored = True
                if cb_res in ('os.putenv', 'os.unsetenv') or (
                    cb_res.startswith('os.environ.')
                    and cb_res.split('.', 2)[2] in ENV_RESTORE_METHODS
                ):
                    summary.env_restored = True
                if cb_res in (
                    'os.unlink',
                    'os.remove',
                    'os.rmdir',
                    'shutil.rmtree',
                ) and len(cur.args) >= 2:
                    vname, lit = _extract_target_id_and_literal(cur.args[1])
                    if vname:
                        summary.cleaned_file_vars.add(vname)
                    if lit:
                        summary.cleaned_file_literals.add(lit)
                elif cb_attr in CLEANUP_FS_METHODS and isinstance(
                    cb, ast.Attribute
                ):
                    vname, lit = _extract_target_id_and_literal(cb.value)
                    if vname:
                        summary.cleaned_file_vars.add(vname)
                    if lit:
                        summary.cleaned_file_literals.add(lit)
                elif cb_attr in CONTAINER_MUTATING_METHODS and isinstance(
                    cb, ast.Attribute
                ):
                    if isinstance(cb.value, ast.Name):
                        summary.restored_globals.add(cb.value.id)
                    else:
                        dn = _dotted_name(cb.value)
                        if dn:
                            summary.restored_globals.add(dn)
                            summary.restored_globals.add(dn.rsplit('.', 1)[-1])
                elif cb_res == 'setattr' and len(cur.args) >= 3:
                    obj_name = _dotted_name(cur.args[1])
                    if (
                        obj_name
                        and isinstance(cur.args[2], ast.Constant)
                        and isinstance(cur.args[2].value, str)
                    ):
                        summary.restored_globals.add(
                            f'{obj_name}.{cur.args[2].value}'
                        )
                        summary.restored_globals.add(cur.args[2].value)
                elif isinstance(cb, ast.Name) and cb.id in local_helpers:
                    sub = _summarize_cleanup_nodes(
                        local_helpers[cb.id].body, aliases
                    )
                    summary.env_restored |= sub.env_restored
                    summary.chdir_restored |= sub.chdir_restored
                    summary.restored_globals.update(sub.restored_globals)
                    summary.cleaned_file_vars.update(sub.cleaned_file_vars)
                    summary.cleaned_file_literals.update(
                        sub.cleaned_file_literals
                    )
                elif isinstance(cb, ast.Lambda):
                    sub = _summarize_cleanup_nodes([cb.body], aliases)
                    summary.env_restored |= sub.env_restored
                    summary.chdir_restored |= sub.chdir_restored
                    summary.restored_globals.update(sub.restored_globals)
                    summary.cleaned_file_vars.update(sub.cleaned_file_vars)
                    summary.cleaned_file_literals.update(
                        sub.cleaned_file_literals
                    )
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return summary


def _extract_patch_context(
    context_expr: ast.expr,
    aliases: dict[str, str],
) -> tuple[bool, set[str]]:
    """Extracts (is_env_patch, patched_global_names) from a `with` context expr."""
    if not isinstance(context_expr, ast.Call):
        return False, set()
    res = _resolve_dotted(context_expr.func, aliases) or ''
    is_patch_dict = res in (
        'patch.dict',
        'mock.patch.dict',
        'unittest.mock.patch.dict',
    )
    is_patch_obj = res in (
        'patch.object',
        'mock.patch.object',
        'unittest.mock.patch.object',
    )
    is_patch = res in ('patch', 'mock.patch', 'unittest.mock.patch')
    if not (is_patch_dict or is_patch_obj or is_patch):
        return False, set()

    env_patched = False
    names: set[str] = set()
    if is_patch_dict and context_expr.args:
        arg0 = context_expr.args[0]
        if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            if arg0.value in ('os.environ', 'environ'):
                env_patched = True
            else:
                names.add(arg0.value)
                names.add(arg0.value.rsplit('.', 1)[-1])
        else:
            r0 = _resolve_dotted(arg0, aliases) or _dotted_name(arg0) or ''
            if r0 == 'os.environ':
                env_patched = True
            elif r0:
                names.add(r0)
                names.add(r0.rsplit('.', 1)[-1])
    elif is_patch_obj and len(context_expr.args) >= 2:
        obj_name = _dotted_name(context_expr.args[0])
        attr_arg = context_expr.args[1]
        if isinstance(attr_arg, ast.Constant) and isinstance(
            attr_arg.value, str
        ):
            names.add(attr_arg.value)
            if obj_name:
                names.add(f'{obj_name}.{attr_arg.value}')
    elif is_patch and context_expr.args:
        arg0 = context_expr.args[0]
        if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
            names.add(arg0.value)
            parts = arg0.value.split('.')
            if parts:
                names.add(parts[-1])
            if len(parts) >= 2:
                names.add('.'.join(parts[-2:]))
    return env_patched, names


def _check_leg06_file(
    parsed: ParsedFile,
    changed_lines: set[int] | None,
    add_finding: Any,
) -> None:
    """LEG06: Enforces hermetic env, global-state, and per-target file isolation."""
    module_aliases = _collect_imports(parsed.tree.body)
    module_globals = _collect_module_globals(parsed.tree)
    imported_module_names: set[str] = set()
    imported_global_names: set[str] = set()
    for stmt in parsed.tree.body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                local = alias.asname or alias.name.split('.', 1)[0]
                if local != 'os':
                    imported_module_names.add(local)
        elif isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                if alias.name == '*':
                    continue
                local = alias.asname or alias.name
                if module_aliases.get(local) != 'os.environ':
                    imported_global_names.add(local)

    instruction_env = (
        'Restore environment/CWD mutations with `unittest.mock.patch.dict`, '
        '`monkeypatch.setenv`/`chdir`, `try...finally`, or `addCleanup`.'
    )
    instruction_global = (
        'Restore shared module-level global state mutations with '
        '`try...finally`, `addCleanup`, `patch`, or `monkeypatch` so tests '
        'remain order-independent.'
    )
    instruction_fs = (
        'Direct every filesystem write target to a local `TemporaryDirectory` '
        'or `tmp_path` variable (or explicitly clean up that target in '
        '`finally`/`addCleanup`).'
    )

    # Collect test functions with optional enclosing class cleanup & setUp temp attrs.
    test_funcs: list[
        tuple[
            ast.FunctionDef | ast.AsyncFunctionDef,
            CleanupSummary,
            set[str],
            set[str],
        ]
    ] = []
    for stmt in parsed.tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name.startswith('test_'):
                test_funcs.append((stmt, CleanupSummary(), set(), set()))
        elif isinstance(stmt, ast.ClassDef):
            cls_cleanup = CleanupSummary()
            setup_stmts: list[ast.stmt] = []
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if item.name == 'tearDown':
                        sub = _summarize_cleanup_nodes(
                            item.body, module_aliases
                        )
                        cls_cleanup.env_restored |= sub.env_restored
                        cls_cleanup.chdir_restored |= sub.chdir_restored
                        cls_cleanup.restored_globals.update(
                            sub.restored_globals
                        )
                        cls_cleanup.cleaned_file_vars.update(
                            sub.cleaned_file_vars
                        )
                        cls_cleanup.cleaned_file_literals.update(
                            sub.cleaned_file_literals
                        )
                    elif item.name == 'setUp':
                        setup_stmts.extend(item.body)
                        helpers = {
                            c.name: c
                            for c in item.body
                            if isinstance(
                                c, (ast.FunctionDef, ast.AsyncFunctionDef)
                            )
                        }
                        sub = _summarize_add_cleanup_calls(
                            item.body, module_aliases, helpers
                        )
                        cls_cleanup.env_restored |= sub.env_restored
                        cls_cleanup.chdir_restored |= sub.chdir_restored
                        cls_cleanup.restored_globals.update(
                            sub.restored_globals
                        )
                        cls_cleanup.cleaned_file_vars.update(
                            sub.cleaned_file_vars
                        )
                        cls_cleanup.cleaned_file_literals.update(
                            sub.cleaned_file_literals
                        )
            cls_temp_roots: set[str] = set()
            cls_temp_children: set[str] = set()
            for s_stmt in setup_stmts:
                if isinstance(s_stmt, ast.Assign):
                    rhs = s_stmt.value
                    for tgt in s_stmt.targets:
                        dn = _dotted_name(tgt)
                        if not dn or not dn.startswith('self.'):
                            continue
                        ctx_kind = _context_temp_factory_kind(
                            rhs, module_aliases
                        )
                        if ctx_kind is not None:
                            if dn in cls_cleanup.cleaned_file_vars:
                                if ctx_kind == 'child':
                                    cls_temp_children.add(dn)
                                else:
                                    cls_temp_roots.add(dn)
                        else:
                            classified = _classify_temp_expr(
                                rhs,
                                cls_temp_roots,
                                cls_temp_children,
                                module_aliases,
                            )
                            if classified is not None:
                                if classified[0] == 'child':
                                    cls_temp_children.add(dn)
                                else:
                                    cls_temp_roots.add(dn)
            for item in stmt.body:
                if isinstance(
                    item, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and item.name.startswith('test_'):
                    test_funcs.append(
                        (
                            item,
                            cls_cleanup,
                            set(cls_temp_roots),
                            set(cls_temp_children),
                        )
                    )

    for func, cls_cleanup, cls_temp_roots, cls_temp_children in test_funcs:
        fn_end = getattr(func, 'end_lineno', None) or func.lineno
        if not _span_intersects(func.lineno, fn_end, changed_lines):
            continue

        fn_aliases = dict(module_aliases)
        fn_aliases.update(_collect_nested_imports(func))
        explicit_globals, local_bindings = _analyze_func_bindings(func)

        local_helpers: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        helper_stack: list[ast.AST] = list(reversed(func.body))
        while helper_stack:
            h_node = helper_stack.pop()
            if isinstance(h_node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                local_helpers[h_node.name] = h_node
                continue
            if isinstance(h_node, ast.ClassDef):
                continue
            helper_stack.extend(reversed(list(ast.iter_child_nodes(h_node))))

        fn_cleanup = _summarize_add_cleanup_calls(
            func.body, fn_aliases, local_helpers
        )
        fn_cleanup.env_restored |= cls_cleanup.env_restored
        fn_cleanup.chdir_restored |= cls_cleanup.chdir_restored
        fn_cleanup.restored_globals.update(cls_cleanup.restored_globals)
        fn_cleanup.cleaned_file_vars.update(cls_cleanup.cleaned_file_vars)
        fn_cleanup.cleaned_file_literals.update(
            cls_cleanup.cleaned_file_literals
        )

        # Seed temp_dir_roots from pytest temp fixtures and cleaned setUp attrs.
        init_temp_roots: set[str] = set(cls_temp_roots)
        init_temp_children: set[str] = set(cls_temp_children)
        for arg in (
            *func.args.posonlyargs,
            *func.args.args,
            *func.args.kwonlyargs,
        ):
            if any(tok in arg.arg.lower() for tok in ('tmp_path', 'tmpdir')):
                init_temp_roots.add(arg.arg)

        def is_global_protected(target_key: str, ctx: TestScopeCtx) -> bool:
            leaf = target_key.rsplit('.', 1)[-1]
            return (
                target_key in ctx.finally_restored_globals
                or leaf in ctx.finally_restored_globals
                or target_key in ctx.patched_names
                or leaf in ctx.patched_names
                or target_key in fn_cleanup.restored_globals
                or leaf in fn_cleanup.restored_globals
            )

        def is_fs_target_protected(
            target_expr: ast.expr, ctx: TestScopeCtx
        ) -> bool:
            if (
                _classify_temp_expr(
                    target_expr,
                    ctx.temp_dir_roots,
                    ctx.temp_child_vars,
                    fn_aliases,
                    allow_context_factory=False,
                )
                is not None
            ):
                return True
            vname, lit = _extract_target_id_and_literal(target_expr)
            if vname and (
                vname in ctx.finally_cleaned_file_vars
                or vname in fn_cleanup.cleaned_file_vars
            ):
                return True
            if lit and (
                lit in ctx.finally_cleaned_file_literals
                or lit in fn_cleanup.cleaned_file_literals
            ):
                return True
            return False

        def is_shared_global_name(var_name: str) -> bool:
            return var_name in explicit_globals or (
                (
                    var_name in module_globals
                    or var_name in imported_global_names
                )
                and var_name not in local_bindings
            )

        def is_unshadowed_imported_module(var_name: str) -> bool:
            return (
                var_name in imported_module_names
                and var_name not in local_bindings
            )

        def inspect_exprs(
            exprs: Sequence[ast.expr],
            default_lineno: int,
            ctx: TestScopeCtx,
        ) -> None:
            if ctx.in_finally:
                return
            e_stack: list[ast.AST] = list(reversed(exprs))
            while e_stack:
                expr_node = e_stack.pop()
                if isinstance(expr_node, ast.Call):
                    c_line = getattr(expr_node, 'lineno', default_lineno)
                    res = _resolve_dotted(expr_node.func, fn_aliases) or ''
                    attr = (
                        expr_node.func.attr
                        if isinstance(expr_node.func, ast.Attribute)
                        else ''
                    )

                    # (a) env / CWD mutation calls
                    if res in ('os.putenv', 'os.unsetenv') or (
                        res.startswith('os.environ.')
                        and res.split('.', 2)[2] in ENV_MUTATING_METHODS
                    ):
                        if not (
                            ctx.in_env_patch
                            or ctx.finally_env_restored
                            or fn_cleanup.env_restored
                        ):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{c_line}',
                                message=(
                                    f'Test `{func.name}` mutates process '
                                    f'environment via `{res}(...)` without '
                                    f'restoration.'
                                ),
                                instruction=instruction_env,
                            )
                    elif res == 'os.chdir':
                        if not (
                            ctx.finally_chdir_restored
                            or fn_cleanup.chdir_restored
                        ):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{c_line}',
                                message=(
                                    f'Test `{func.name}` changes working '
                                    f'directory via `os.chdir(...)` without '
                                    f'`try...finally` or `addCleanup` restoration.'
                                ),
                                instruction=instruction_env,
                            )

                    # (b) container method mutations on module-level or imported globals
                    if attr in CONTAINER_MUTATING_METHODS and isinstance(
                        expr_node.func, ast.Attribute
                    ):
                        recv = expr_node.func.value
                        if isinstance(recv, ast.Name) and is_shared_global_name(
                            recv.id
                        ):
                            if not is_global_protected(recv.id, ctx):
                                add_finding(
                                    severity='ERROR',
                                    code='LEG06',
                                    wall='W3-MonolithLifecycle',
                                    path=f'{parsed.rel_path}:{c_line}',
                                    message=(
                                        f'Test `{func.name}` mutates shared '
                                        f'module global `{recv.id}.{attr}(...)` '
                                        f'without restoration.'
                                    ),
                                    instruction=instruction_global,
                                )
                        elif (
                            isinstance(recv, ast.Attribute)
                            and isinstance(recv.value, ast.Name)
                            and is_unshadowed_imported_module(recv.value.id)
                        ):
                            key = f'{recv.value.id}.{recv.attr}'
                            if not is_global_protected(key, ctx):
                                add_finding(
                                    severity='ERROR',
                                    code='LEG06',
                                    wall='W3-MonolithLifecycle',
                                    path=f'{parsed.rel_path}:{c_line}',
                                    message=(
                                        f'Test `{func.name}` mutates imported '
                                        f'module global `{key}.{attr}(...)` '
                                        f'without restoration.'
                                    ),
                                    instruction=instruction_global,
                                )

                    # (c) per-write-target filesystem writes
                    fs_target: ast.expr | None = None
                    fs_op: str | None = None
                    if res in ('open', 'builtins.open', 'io.open'):
                        if _is_write_open_mode(expr_node, is_method_open=False):
                            fs_op = 'open(..., write)'
                            if expr_node.args:
                                fs_target = expr_node.args[0]
                            else:
                                for kw in expr_node.keywords:
                                    if kw.arg == 'file':
                                        fs_target = kw.value
                    elif attr == 'open' and isinstance(
                        expr_node.func, ast.Attribute
                    ):
                        if _is_write_open_mode(expr_node, is_method_open=True):
                            fs_op = 'Path.open(..., write)'
                            fs_target = expr_node.func.value
                    elif attr in ('write_text', 'write_bytes') and isinstance(
                        expr_node.func, ast.Attribute
                    ):
                        fs_op = f'Path.{attr}(...)'
                        fs_target = expr_node.func.value

                    if fs_op is not None and fs_target is not None:
                        if not is_fs_target_protected(fs_target, ctx):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{c_line}',
                                message=(
                                    f'Test `{func.name}` writes via `{fs_op}` to '
                                    f'a target path not derived from a local '
                                    f'`TemporaryDirectory`/`tmp_path` variable '
                                    f'or cleaned up in `finally`/`addCleanup`.'
                                ),
                                instruction=instruction_fs,
                            )

                for child in reversed(list(ast.iter_child_nodes(expr_node))):
                    e_stack.append(child)

        def inspect_stmt_mutations(stmt: ast.stmt, ctx: TestScopeCtx) -> None:
            if ctx.in_finally:
                return
            lineno = getattr(stmt, 'lineno', func.lineno)

            # (a) & (b) statement-level assignment / augassign / delete checks.
            if isinstance(stmt, ast.Assign):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Subscript):
                        res = _resolve_dotted(tgt.value, fn_aliases) or ''
                        if res == 'os.environ':
                            if not (
                                ctx.in_env_patch
                                or ctx.finally_env_restored
                                or fn_cleanup.env_restored
                            ):
                                add_finding(
                                    severity='ERROR',
                                    code='LEG06',
                                    wall='W3-MonolithLifecycle',
                                    path=f'{parsed.rel_path}:{lineno}',
                                    message=(
                                        f'Test `{func.name}` mutates `os.environ` '
                                        f'without `patch.dict`, `try...finally`, '
                                        f'or `addCleanup` restoration.'
                                    ),
                                    instruction=instruction_env,
                                )
                        elif isinstance(tgt.value, ast.Name) and is_shared_global_name(
                            tgt.value.id
                        ):
                            if not is_global_protected(tgt.value.id, ctx):
                                add_finding(
                                    severity='ERROR',
                                    code='LEG06',
                                    wall='W3-MonolithLifecycle',
                                    path=f'{parsed.rel_path}:{lineno}',
                                    message=(
                                        f'Test `{func.name}` mutates shared '
                                        f'module global `{tgt.value.id}` without '
                                        f'restoration.'
                                    ),
                                    instruction=instruction_global,
                                )
                        elif (
                            isinstance(tgt.value, ast.Attribute)
                            and isinstance(tgt.value.value, ast.Name)
                            and is_unshadowed_imported_module(tgt.value.value.id)
                        ):
                            key = f'{tgt.value.value.id}.{tgt.value.attr}'
                            if not is_global_protected(key, ctx):
                                add_finding(
                                    severity='ERROR',
                                    code='LEG06',
                                    wall='W3-MonolithLifecycle',
                                    path=f'{parsed.rel_path}:{lineno}',
                                    message=(
                                        f'Test `{func.name}` mutates imported '
                                        f'module global `{key}` without restoration.'
                                    ),
                                    instruction=instruction_global,
                                )
                    elif isinstance(tgt, ast.Name) and tgt.id in explicit_globals:
                        if not is_global_protected(tgt.id, ctx):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{lineno}',
                                message=(
                                    f'Test `{func.name}` rebinds global '
                                    f'`{tgt.id}` without restoration.'
                                ),
                                instruction=instruction_global,
                            )
                    elif (
                        isinstance(tgt, ast.Attribute)
                        and isinstance(tgt.value, ast.Name)
                        and is_unshadowed_imported_module(tgt.value.id)
                    ):
                        key = f'{tgt.value.id}.{tgt.attr}'
                        if not is_global_protected(key, ctx):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{lineno}',
                                message=(
                                    f'Test `{func.name}` rebinds imported '
                                    f'module attribute `{key}` without restoration.'
                                ),
                                instruction=instruction_global,
                            )
            elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                if (
                    isinstance(stmt.target, ast.Name)
                    and stmt.target.id in explicit_globals
                    and not is_global_protected(stmt.target.id, ctx)
                ):
                    add_finding(
                        severity='ERROR',
                        code='LEG06',
                        wall='W3-MonolithLifecycle',
                        path=f'{parsed.rel_path}:{lineno}',
                        message=(
                            f'Test `{func.name}` rebinds global '
                            f'`{stmt.target.id}` without restoration.'
                        ),
                        instruction=instruction_global,
                    )
            elif isinstance(stmt, ast.AugAssign):
                if _resolve_dotted(stmt.target, fn_aliases) == 'os.environ':
                    if not (
                        ctx.in_env_patch
                        or ctx.finally_env_restored
                        or fn_cleanup.env_restored
                    ):
                        add_finding(
                            severity='ERROR',
                            code='LEG06',
                            wall='W3-MonolithLifecycle',
                            path=f'{parsed.rel_path}:{lineno}',
                            message=(
                                f'Test `{func.name}` mutates `os.environ` via '
                                f'augmented assignment without restoration.'
                            ),
                            instruction=instruction_env,
                        )
                elif isinstance(stmt.target, ast.Name) and is_shared_global_name(
                    stmt.target.id
                ):
                    if not is_global_protected(stmt.target.id, ctx):
                        add_finding(
                            severity='ERROR',
                            code='LEG06',
                            wall='W3-MonolithLifecycle',
                            path=f'{parsed.rel_path}:{lineno}',
                            message=(
                                f'Test `{func.name}` mutates shared module '
                                f'global `{stmt.target.id}` via augmented '
                                f'assignment without restoration.'
                            ),
                            instruction=instruction_global,
                        )
                elif (
                    isinstance(stmt.target, ast.Attribute)
                    and isinstance(stmt.target.value, ast.Name)
                    and is_unshadowed_imported_module(stmt.target.value.id)
                ):
                    key = f'{stmt.target.value.id}.{stmt.target.attr}'
                    if not is_global_protected(key, ctx):
                        add_finding(
                            severity='ERROR',
                            code='LEG06',
                            wall='W3-MonolithLifecycle',
                            path=f'{parsed.rel_path}:{lineno}',
                            message=(
                                f'Test `{func.name}` mutates imported module '
                                f'global `{key}` via augmented assignment '
                                f'without restoration.'
                            ),
                            instruction=instruction_global,
                        )
                elif isinstance(stmt.target, ast.Subscript):
                    res = _resolve_dotted(stmt.target.value, fn_aliases) or ''
                    if res == 'os.environ':
                        if not (
                            ctx.in_env_patch
                            or ctx.finally_env_restored
                            or fn_cleanup.env_restored
                        ):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{lineno}',
                                message=(
                                    f'Test `{func.name}` mutates `os.environ` '
                                    f'without restoration.'
                                ),
                                instruction=instruction_env,
                            )
                    elif isinstance(
                        stmt.target.value, ast.Name
                    ) and is_shared_global_name(stmt.target.value.id):
                        if not is_global_protected(stmt.target.value.id, ctx):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{lineno}',
                                message=(
                                    f'Test `{func.name}` mutates shared module '
                                    f'global `{stmt.target.value.id}` via '
                                    f'augmented assignment without restoration.'
                                ),
                                instruction=instruction_global,
                            )
                    elif (
                        isinstance(stmt.target.value, ast.Attribute)
                        and isinstance(stmt.target.value.value, ast.Name)
                        and is_unshadowed_imported_module(
                            stmt.target.value.value.id
                        )
                    ):
                        key = (
                            f'{stmt.target.value.value.id}.'
                            f'{stmt.target.value.attr}'
                        )
                        if not is_global_protected(key, ctx):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{lineno}',
                                message=(
                                    f'Test `{func.name}` mutates imported '
                                    f'module global `{key}` via augmented '
                                    f'assignment without restoration.'
                                ),
                                instruction=instruction_global,
                            )
            elif isinstance(stmt, ast.Delete):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Subscript):
                        res = _resolve_dotted(tgt.value, fn_aliases) or ''
                        if res == 'os.environ':
                            if not (
                                ctx.in_env_patch
                                or ctx.finally_env_restored
                                or fn_cleanup.env_restored
                            ):
                                add_finding(
                                    severity='ERROR',
                                    code='LEG06',
                                    wall='W3-MonolithLifecycle',
                                    path=f'{parsed.rel_path}:{lineno}',
                                    message=(
                                        f'Test `{func.name}` deletes key from '
                                        f'`os.environ` without restoration.'
                                    ),
                                    instruction=instruction_env,
                                )
                        elif isinstance(tgt.value, ast.Name) and is_shared_global_name(
                            tgt.value.id
                        ):
                            if not is_global_protected(tgt.value.id, ctx):
                                add_finding(
                                    severity='ERROR',
                                    code='LEG06',
                                    wall='W3-MonolithLifecycle',
                                    path=f'{parsed.rel_path}:{lineno}',
                                    message=(
                                        f'Test `{func.name}` deletes element from '
                                        f'shared module global `{tgt.value.id}` '
                                        f'without restoration.'
                                    ),
                                    instruction=instruction_global,
                                )
                        elif (
                            isinstance(tgt.value, ast.Attribute)
                            and isinstance(tgt.value.value, ast.Name)
                            and is_unshadowed_imported_module(tgt.value.value.id)
                        ):
                            key = f'{tgt.value.value.id}.{tgt.value.attr}'
                            if not is_global_protected(key, ctx):
                                add_finding(
                                    severity='ERROR',
                                    code='LEG06',
                                    wall='W3-MonolithLifecycle',
                                    path=f'{parsed.rel_path}:{lineno}',
                                    message=(
                                        f'Test `{func.name}` deletes element from '
                                        f'imported module global `{key}` without '
                                        f'restoration.'
                                    ),
                                    instruction=instruction_global,
                                )
                    elif isinstance(tgt, ast.Name) and tgt.id in explicit_globals:
                        if not is_global_protected(tgt.id, ctx):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{lineno}',
                                message=(
                                    f'Test `{func.name}` deletes global '
                                    f'`{tgt.id}` without restoration.'
                                ),
                                instruction=instruction_global,
                            )
                    elif (
                        isinstance(tgt, ast.Attribute)
                        and isinstance(tgt.value, ast.Name)
                        and is_unshadowed_imported_module(tgt.value.id)
                    ):
                        key = f'{tgt.value.id}.{tgt.attr}'
                        if not is_global_protected(key, ctx):
                            add_finding(
                                severity='ERROR',
                                code='LEG06',
                                wall='W3-MonolithLifecycle',
                                path=f'{parsed.rel_path}:{lineno}',
                                message=(
                                    f'Test `{func.name}` deletes imported '
                                    f'module attribute `{key}` without restoration.'
                                ),
                                instruction=instruction_global,
                            )

            inspect_exprs(_iter_direct_exprs(stmt), lineno, ctx)

        # Check function decorators for @patch / @patch.dict / @patch.object.
        init_env_patch = False
        init_patched: set[str] = set()
        for dec in func.decorator_list:
            ev_p, p_names = _extract_patch_context(dec, fn_aliases)
            if ev_p:
                init_env_patch = True
            init_patched.update(p_names)

        # Iterative statement walk preserving sequential temp_dir_roots/temp_child_vars.
        work_stack: list[tuple[Sequence[ast.stmt], int, TestScopeCtx]] = [
            (
                func.body,
                0,
                TestScopeCtx(
                    temp_dir_roots=set(init_temp_roots),
                    temp_child_vars=set(init_temp_children),
                    in_env_patch=init_env_patch,
                    patched_names=frozenset(init_patched),
                ),
            )
        ]
        while work_stack:
            stmts_seq, idx, ctx = work_stack.pop()
            if idx >= len(stmts_seq):
                continue
            stmt = stmts_seq[idx]
            # Schedule next sibling statement after this statement finishes.
            if idx + 1 < len(stmts_seq):
                work_stack.append((stmts_seq, idx + 1, ctx))

            if isinstance(
                stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue

            inspect_stmt_mutations(stmt, ctx)

            def clear_temp_key(target_ctx: TestScopeCtx, key: str) -> None:
                target_ctx.temp_dir_roots.discard(key)
                target_ctx.temp_child_vars.discard(key)
                target_ctx.pending_temp_objs.pop(key, None)
                target_ctx.pending_temp_derived.pop(key, None)

            def bind_temp_expr(
                target_ctx: TestScopeCtx,
                targets: Sequence[ast.expr],
                rhs: ast.expr,
                *,
                allow_context_factory: bool = False,
            ) -> None:
                t_keys: set[str] = set()
                for tgt in targets:
                    if isinstance(tgt, ast.Attribute):
                        dn = _dotted_name(tgt)
                        if dn and dn.startswith('self.'):
                            t_keys.add(dn)
                    else:
                        _collect_target_names(tgt, t_keys)
                if not t_keys:
                    return
                ctx_kind = _context_temp_factory_kind(rhs, fn_aliases)
                if ctx_kind is not None and not allow_context_factory:
                    for key in t_keys:
                        clear_temp_key(target_ctx, key)
                        if (
                            key in fn_cleanup.cleaned_file_vars
                            or key in target_ctx.finally_cleaned_file_vars
                        ):
                            if ctx_kind == 'child':
                                target_ctx.temp_child_vars.add(key)
                            else:
                                target_ctx.temp_dir_roots.add(key)
                        else:
                            target_ctx.pending_temp_objs[key] = ctx_kind
                    return
                classified = _classify_temp_expr(
                    rhs,
                    target_ctx.temp_dir_roots,
                    target_ctx.temp_child_vars,
                    fn_aliases,
                    allow_context_factory=allow_context_factory,
                )
                if classified is not None:
                    kind = classified[0]
                    for key in t_keys:
                        clear_temp_key(target_ctx, key)
                        if kind == 'child':
                            target_ctx.temp_child_vars.add(key)
                        else:
                            target_ctx.temp_dir_roots.add(key)
                    return

                pending_roots = {
                    k
                    for k, v in target_ctx.pending_temp_objs.items()
                    if v == 'root'
                } | {
                    k
                    for k, (_, v) in target_ctx.pending_temp_derived.items()
                    if v == 'root'
                }
                pending_children = {
                    k
                    for k, v in target_ctx.pending_temp_objs.items()
                    if v == 'child'
                } | {
                    k
                    for k, (_, v) in target_ctx.pending_temp_derived.items()
                    if v == 'child'
                }
                p_classified = _classify_temp_expr(
                    rhs,
                    pending_roots,
                    pending_children,
                    fn_aliases,
                    allow_context_factory=False,
                )
                if p_classified is not None and p_classified[1] is not None:
                    p_kind, p_base = p_classified
                    origin = (
                        target_ctx.pending_temp_derived[p_base][0]
                        if p_base in target_ctx.pending_temp_derived
                        else p_base
                    )
                    for key in t_keys:
                        clear_temp_key(target_ctx, key)
                        target_ctx.pending_temp_derived[key] = (origin, p_kind)
                else:
                    for key in t_keys:
                        clear_temp_key(target_ctx, key)

            if isinstance(stmt, ast.Assign):
                bind_temp_expr(ctx, stmt.targets, stmt.value)
            elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
                bind_temp_expr(ctx, [stmt.target], stmt.value)

            # Recurse iteratively into compound statement children.
            if isinstance(stmt, (ast.With, ast.AsyncWith)):
                cur_ctx = TestScopeCtx(
                    temp_dir_roots=set(ctx.temp_dir_roots),
                    temp_child_vars=set(ctx.temp_child_vars),
                    pending_temp_objs=dict(ctx.pending_temp_objs),
                    pending_temp_derived=dict(ctx.pending_temp_derived),
                    in_env_patch=ctx.in_env_patch,
                    patched_names=ctx.patched_names,
                    finally_env_restored=ctx.finally_env_restored,
                    finally_chdir_restored=ctx.finally_chdir_restored,
                    finally_restored_globals=ctx.finally_restored_globals,
                    finally_cleaned_file_vars=ctx.finally_cleaned_file_vars,
                    finally_cleaned_file_literals=ctx.finally_cleaned_file_literals,
                    in_finally=ctx.in_finally,
                )
                # Evaluate multi-item `with` headers incrementally left-to-right.
                for item in stmt.items:
                    item_line = getattr(item.context_expr, 'lineno', stmt.lineno)
                    inspect_exprs([item.context_expr], item_line, cur_ctx)
                    if item.optional_vars is not None:
                        bind_temp_expr(
                            cur_ctx,
                            [item.optional_vars],
                            item.context_expr,
                            allow_context_factory=True,
                        )
                    ev_p, p_names = _extract_patch_context(
                        item.context_expr, fn_aliases
                    )
                    if ev_p:
                        cur_ctx.in_env_patch = True
                    if p_names:
                        cur_ctx.patched_names = (
                            cur_ctx.patched_names | frozenset(p_names)
                        )
                work_stack.append((stmt.body, 0, cur_ctx))
            elif isinstance(stmt, _TRY_NODE_TYPES):
                f_sum = (
                    _summarize_cleanup_nodes(stmt.finalbody, fn_aliases)
                    if stmt.finalbody
                    else CleanupSummary()
                )
                newly_cleaned = {
                    v: kind
                    for v, kind in ctx.pending_temp_objs.items()
                    if v in f_sum.cleaned_file_vars
                }
                promoted_roots = set(ctx.temp_dir_roots)
                promoted_children = set(ctx.temp_child_vars)
                for v, kind in newly_cleaned.items():
                    if kind == 'child':
                        promoted_children.add(v)
                    else:
                        promoted_roots.add(v)
                remaining_pending = {
                    v: kind
                    for v, kind in ctx.pending_temp_objs.items()
                    if v not in newly_cleaned
                }
                remaining_derived: dict[str, tuple[str, str]] = {}
                for k, (orig, d_kind) in ctx.pending_temp_derived.items():
                    if orig in newly_cleaned:
                        if d_kind == 'child':
                            promoted_children.add(k)
                        else:
                            promoted_roots.add(k)
                    else:
                        remaining_derived[k] = (orig, d_kind)
                try_ctx = TestScopeCtx(
                    temp_dir_roots=promoted_roots,
                    temp_child_vars=promoted_children,
                    pending_temp_objs=remaining_pending,
                    pending_temp_derived=remaining_derived,
                    in_env_patch=ctx.in_env_patch,
                    patched_names=ctx.patched_names,
                    finally_env_restored=(
                        ctx.finally_env_restored or f_sum.env_restored
                    ),
                    finally_chdir_restored=(
                        ctx.finally_chdir_restored or f_sum.chdir_restored
                    ),
                    finally_restored_globals=(
                        ctx.finally_restored_globals
                        | frozenset(f_sum.restored_globals)
                    ),
                    finally_cleaned_file_vars=(
                        ctx.finally_cleaned_file_vars
                        | frozenset(f_sum.cleaned_file_vars)
                    ),
                    finally_cleaned_file_literals=(
                        ctx.finally_cleaned_file_literals
                        | frozenset(f_sum.cleaned_file_literals)
                    ),
                    in_finally=ctx.in_finally,
                )
                if stmt.finalbody:
                    fin_ctx = TestScopeCtx(
                        temp_dir_roots=set(ctx.temp_dir_roots),
                        temp_child_vars=set(ctx.temp_child_vars),
                        pending_temp_objs=dict(ctx.pending_temp_objs),
                        pending_temp_derived=dict(ctx.pending_temp_derived),
                        in_env_patch=ctx.in_env_patch,
                        patched_names=ctx.patched_names,
                        finally_env_restored=ctx.finally_env_restored,
                        finally_chdir_restored=ctx.finally_chdir_restored,
                        finally_restored_globals=ctx.finally_restored_globals,
                        finally_cleaned_file_vars=ctx.finally_cleaned_file_vars,
                        finally_cleaned_file_literals=ctx.finally_cleaned_file_literals,
                        in_finally=True,
                    )
                    work_stack.append((stmt.finalbody, 0, fin_ctx))
                if stmt.orelse:
                    work_stack.append((stmt.orelse, 0, try_ctx))
                for handler in reversed(stmt.handlers):
                    work_stack.append((handler.body, 0, try_ctx))
                work_stack.append((stmt.body, 0, try_ctx))
            elif isinstance(stmt, ast.If):
                if stmt.orelse:
                    else_ctx = dataclasses.replace(
                        ctx,
                        temp_dir_roots=set(ctx.temp_dir_roots),
                        temp_child_vars=set(ctx.temp_child_vars),
                        pending_temp_objs=dict(ctx.pending_temp_objs),
                        pending_temp_derived=dict(ctx.pending_temp_derived),
                    )
                    work_stack.append((stmt.orelse, 0, else_ctx))
                body_ctx = dataclasses.replace(
                    ctx,
                    temp_dir_roots=set(ctx.temp_dir_roots),
                    temp_child_vars=set(ctx.temp_child_vars),
                    pending_temp_objs=dict(ctx.pending_temp_objs),
                    pending_temp_derived=dict(ctx.pending_temp_derived),
                )
                work_stack.append((stmt.body, 0, body_ctx))
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                if stmt.orelse:
                    else_ctx = dataclasses.replace(
                        ctx,
                        temp_dir_roots=set(ctx.temp_dir_roots),
                        temp_child_vars=set(ctx.temp_child_vars),
                        pending_temp_objs=dict(ctx.pending_temp_objs),
                        pending_temp_derived=dict(ctx.pending_temp_derived),
                    )
                    work_stack.append((stmt.orelse, 0, else_ctx))
                body_ctx = dataclasses.replace(
                    ctx,
                    temp_dir_roots=set(ctx.temp_dir_roots),
                    temp_child_vars=set(ctx.temp_child_vars),
                    pending_temp_objs=dict(ctx.pending_temp_objs),
                    pending_temp_derived=dict(ctx.pending_temp_derived),
                )
                work_stack.append((stmt.body, 0, body_ctx))


def _render_text(report: dict[str, Any]) -> str:
    """Renders a concise human-readable report."""
    lines: list[str] = []
    status = 'PASS' if report['passed'] else 'FAIL'
    lines.append(
        f'[{status}] {report["tool"]}: '
        f'errors={report["error_count"]} '
        f'warnings={report["warning_count"]} '
        f'files={len(report["checked_files"])} '
        f'diff_only={report["diff_only"]}'
    )
    for item in report['findings']:
        lines.append(
            f'  - {item["severity"]} {item["code"]} [{item["wall"]}] '
            f'{item["path"]}: {item["message"]}'
        )
        lines.append(f'    Action: {item["instruction"]}')
    return '\n'.join(lines)


def _build_parser(raw_argv: Sequence[str] = ()) -> _JsonAwareArgumentParser:
    """Builds the CLI argument parser for check_legacy_seams."""
    parser = _JsonAwareArgumentParser(
        raw_argv=raw_argv,
        description=(
            'Read-only AST, manifest, and git-diff gate for legacy '
            'characterization and seam discovery (rules LEG01-LEG06).'
        ),
    )
    parser.add_argument(
        '--repo',
        default='.',
        help='Target repository root directory (default: .).',
    )
    parser.add_argument(
        '--manifest',
        help=(
            'Path to legacy_manifest.json (auto-discovers '
            '<repo>/legacy_manifest.json when omitted; runs AST-only '
            'LEG02/LEG06 when absent).'
        ),
    )
    parser.add_argument(
        '--diff-only',
        action='store_true',
        help=(
            'Scope AST checks (LEG02/LEG05/LEG06) to git diff + untracked '
            'files; keeps manifest integrity (LEG01/LEG03) and rewrite-ratio '
            '(LEG04) active.'
        ),
    )
    parser.add_argument(
        '--base-ref',
        default='HEAD',
        help='Git base ref for --diff-only and LEG04 (default: HEAD).',
    )
    parser.add_argument(
        '--changed-files',
        help='Comma-separated repo paths for explicit diff-only scoping.',
    )
    parser.add_argument(
        '--strict',
        action='store_true',
        help='Promote WARNING findings (e.g. LEG05) to ERROR.',
    )
    parser.add_argument(
        '--json',
        action='store_true',
        dest='as_json',
        help='Emit structured JSON output to stdout.',
    )
    return parser


def _run_checks(args: argparse.Namespace) -> dict[str, Any]:
    """Executes applicable LEG01-LEG06 checks and returns the JSON report dict."""
    repo = pathlib.Path(args.repo)
    if not repo.is_dir():
        raise FatalCliError(
            code='INVALID_REPO',
            message=f'--repo is not an existing directory: {args.repo}',
            instruction='Pass an existing directory path to --repo.',
        )
    repo_resolved = repo.resolve()

    manifest: LegacyManifest | None = None
    manifest_rel: str | None = None
    checked_files: set[str] = set()

    if args.manifest is not None:
        m_path = pathlib.Path(args.manifest)
        if not m_path.is_file():
            alt = repo_resolved / args.manifest
            if alt.is_file():
                m_path = alt
            else:
                raise FatalCliError(
                    code='MISSING_MANIFEST',
                    message=f'Legacy manifest file not found: {args.manifest}',
                    instruction='Pass an existing JSON file path to --manifest.',
                )
        m_resolved = m_path.resolve()
        if m_resolved.is_relative_to(repo_resolved):
            manifest_rel = _normalize_rel_path(
                m_resolved.relative_to(repo_resolved).as_posix()
            )
        else:
            manifest_rel = m_resolved.name
        raw_manifest = _load_strict_json(m_resolved, manifest_rel)
        manifest = _validate_manifest_schema(raw_manifest, manifest_rel)
        checked_files.add(manifest_rel)
    else:
        default_path = repo_resolved / DEFAULT_MANIFEST_NAME
        if default_path.exists() or default_path.is_symlink():
            try:
                m_resolved = default_path.resolve(strict=True)
            except OSError as err:
                raise FatalCliError(
                    code='MISSING_MANIFEST',
                    message=f'Unreadable {DEFAULT_MANIFEST_NAME}: {err}',
                    instruction=f'Fix or remove broken {DEFAULT_MANIFEST_NAME}.',
                ) from err
            if not m_resolved.is_relative_to(repo_resolved):
                raise FatalCliError(
                    code='INVALID_MANIFEST',
                    message=(
                        f'Auto-discovered {DEFAULT_MANIFEST_NAME} escapes '
                        f'--repo root via symlink.'
                    ),
                    instruction=f'Store {DEFAULT_MANIFEST_NAME} directly inside --repo.',
                )
            manifest_rel = DEFAULT_MANIFEST_NAME
            raw_manifest = _load_strict_json(m_resolved, manifest_rel)
            manifest = _validate_manifest_schema(raw_manifest, manifest_rel)
            checked_files.add(manifest_rel)

    diff_ctx = _collect_diff_context(
        repo_resolved=repo_resolved,
        diff_only=bool(args.diff_only),
        base_ref=args.base_ref,
        changed_files_csv=args.changed_files,
    )

    findings: list[Finding] = []

    def add_finding(
        *,
        severity: str,
        code: str,
        wall: str,
        path: str,
        message: str,
        instruction: str,
    ) -> None:
        eff_sev = (
            'ERROR' if (args.strict and severity == 'WARNING') else severity
        )
        findings.append(
            Finding(
                severity=eff_sev,
                code=code,
                wall=wall,
                path=path,
                message=message,
                instruction=instruction,
            )
        )

    all_repo_py_files = _walk_python_files(repo_resolved)
    repo_py_by_rel: dict[str, pathlib.Path] = {
        rel: abs_p for abs_p, rel in all_repo_py_files
    }
    exempt_globs = manifest.exempt_paths if manifest is not None else ()

    # LEG01: Manifest legacy paths, characterization_tests, & diff monoliths.
    valid_modules, valid_char_tests = _check_leg01(
        manifest=manifest,
        manifest_rel=manifest_rel,
        repo_resolved=repo_resolved,
        all_repo_py_files=all_repo_py_files,
        diff_ctx=diff_ctx,
        add_finding=add_finding,
    )

    parsed_cache: dict[str, ParsedFile] = {}

    def get_parsed(abs_p: pathlib.Path, rel: str) -> ParsedFile:
        cached = parsed_cache.get(rel)
        if cached is not None:
            return cached
        pf = _parse_python_file(abs_p, rel)
        parsed_cache[rel] = pf
        checked_files.add(rel)
        return pf

    # LEG02: Seam enabling-point audit.
    if manifest is not None:
        leg02_targets: list[tuple[pathlib.Path, str]] = [
            (abs_p, rel)
            for rel, (_, abs_p) in sorted(valid_modules.items())
            if rel.endswith('.py') and not _is_test_py_path(rel)
        ]
    else:
        leg02_targets = [
            (abs_p, rel)
            for abs_p, rel in all_repo_py_files
            if not _is_test_py_path(rel)
        ]

    for abs_p, rel in leg02_targets:
        if exempt_globs and _matches_any_glob(rel, exempt_globs):
            continue
        file_changed: set[int] | None = None
        if diff_ctx.changed_lines is not None:
            if rel not in diff_ctx.changed_lines:
                continue
            file_changed = diff_ctx.changed_lines[rel]
        pf = get_parsed(abs_p, rel)
        _check_leg02_file(pf, file_changed, add_finding)

    # LEG03: Golden-master SHA-256 & drift verification.
    _check_leg03(
        manifest=manifest,
        manifest_rel=manifest_rel,
        repo_resolved=repo_resolved,
        valid_modules=valid_modules,
        checked_files=checked_files,
        add_finding=add_finding,
    )

    # LEG04: Tourist-Trap simultaneous rewrite check (active on git diff).
    _check_leg04(
        manifest=manifest,
        repo_resolved=repo_resolved,
        valid_modules=valid_modules,
        diff_ctx=diff_ctx,
        add_finding=add_finding,
    )

    # LEG05: Side-effect touchpoint inventory on declared legacy modules.
    if manifest is not None:
        manifest_touched = (
            diff_ctx.changed_lines is not None
            and manifest_rel is not None
            and manifest_rel in diff_ctx.changed_lines
        )
        for rel, (_, abs_p) in sorted(valid_modules.items()):
            if not rel.endswith('.py'):
                continue
            if (
                diff_ctx.changed_lines is not None
                and not manifest_touched
                and rel not in diff_ctx.changed_lines
            ):
                continue
            get_parsed(abs_p, rel)
        _check_leg05(
            valid_modules=valid_modules,
            parsed_cache=parsed_cache,
            manifest_rel=manifest_rel,
            diff_ctx=diff_ctx,
            add_finding=add_finding,
        )

    # LEG06: Hermeticity audit on characterization_tests + repo test_*.py files.
    leg06_target_rels: set[str] = set(valid_char_tests)
    for _, rel in all_repo_py_files:
        if _is_test_py_path(rel):
            leg06_target_rels.add(rel)

    for rel in sorted(leg06_target_rels):
        if not rel.endswith('.py'):
            continue
        if _has_skip_dir_segment(rel):
            continue
        if exempt_globs and _matches_any_glob(rel, exempt_globs):
            continue
        file_changed = None
        if diff_ctx.changed_lines is not None:
            if rel not in diff_ctx.changed_lines:
                continue
            file_changed = diff_ctx.changed_lines[rel]
        abs_p = repo_py_by_rel.get(rel)
        if abs_p is None:
            cand = (repo_resolved / rel).resolve()
            if not cand.is_relative_to(repo_resolved) or not cand.is_file():
                continue
            abs_p = cand
        pf = get_parsed(abs_p, rel)
        _check_leg06_file(pf, file_changed, add_finding)

    error_count = sum(1 for f in findings if f.severity == 'ERROR')
    warning_count = sum(1 for f in findings if f.severity == 'WARNING')
    return {
        'tool': TOOL_NAME,
        'passed': error_count == 0,
        'error_count': error_count,
        'warning_count': warning_count,
        'diff_only': bool(args.diff_only),
        'checked_files': sorted(checked_files),
        'findings': [f.to_dict() for f in findings],
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the legacy seam audit CLI and prints the report.

    Args:
        argv: Optional. The sequence of CLI argument strings to parse.
            Defaults to `None`, which reads from `sys.argv[1:]`.

    Returns:
        The process exit code: `0` if all checks pass, `1` if any error-level
        finding is reported, or `2` if a fatal CLI or schema error occurs.

    Raises:
        SystemExit: If argument parsing fails or `--help` is requested.
    """
    raw_argv = tuple(argv) if argv is not None else tuple(sys.argv[1:])
    parser = _build_parser(raw_argv)
    args = parser.parse_args(argv)
    try:
        report = _run_checks(args)
    except FatalCliError as err:
        return _emit_fatal_error(
            code=err.code,
            message=err.message,
            instruction=err.instruction,
            as_json=bool(args.as_json),
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + '\n')
    else:
        sys.stdout.write(_render_text(report) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
