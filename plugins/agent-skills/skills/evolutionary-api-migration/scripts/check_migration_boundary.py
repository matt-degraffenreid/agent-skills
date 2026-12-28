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
"""Audits evolutionary API migrations against AST and manifest boundaries.

Enforces rules EVO01-EVO06 covering Hexagonal SDK isolation, Parallel Change
(Expand-Migrate-Contract) signature compatibility, repo-wide legacy caller
retirement, Branch by Abstraction seam integrity, transitional sunset bounds,
and Strangler Fig parity proof.

Typical usage example:

    python3 -B check_migration_boundary.py --repo . --config migration_manifest.json --json
    python3 -B check_migration_boundary.py --old-interface v1.py --new-interface v2.py --json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
from collections.abc import Sequence
import dataclasses
import datetime
import json
import os
import pathlib
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = 'check_migration_boundary'
VALID_PHASES: frozenset[str] = frozenset({
    'expand',
    'migrate',
    'divert',
    'contract',
})
SKIP_DIRS: frozenset[str] = frozenset({
    '.git',
    '.venv',
    'venv',
    '__pycache__',
    '.pytest_cache',
    '.mypy_cache',
    '.ruff_cache',
    'node_modules',
})
_ISO_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_DIFF_HUNK_RE = re.compile(r'^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@')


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
    """Represents one evolutionary API migration boundary violation.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, from `EVO01` through `EVO06`.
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
class ImportRecord:
    """Stores one static or dynamic import occurrence extracted from an AST.

    Attributes:
        module: The resolved dotted module name being imported.
        symbol: The imported symbol name for `from ... import ...` statements,
            or `None` for plain module imports.
        lineno: The 1-based starting line number of the import statement.
        end_lineno: The 1-based ending line number of the import statement.
        scope_start: The 1-based starting line number of the enclosing
            function scope, or `lineno` for module-level imports.
        scope_end: The 1-based ending line number of the enclosing function
            scope, or `end_lineno` for module-level imports.
    """

    module: str
    symbol: str | None
    lineno: int
    end_lineno: int
    scope_start: int
    scope_end: int


@dataclasses.dataclass(frozen=True)
class ParamInfo:
    """Stores metadata for one callable parameter extracted from an AST.

    Attributes:
        name: The parameter identifier.
        has_default: True if the parameter declares a default value; false
            otherwise.
    """

    name: str
    has_default: bool


@dataclasses.dataclass(frozen=True)
class CallableSig:
    """Stores a normalized callable signature for compatibility diffing.

    Attributes:
        qualname: The qualified name of the function or method.
        lineno: The 1-based line number of the callable definition.
        is_async: True if the callable is declared with `async def`; false
            otherwise.
        posonly: The positional-only parameters in declaration order.
        regular: The positional-or-keyword parameters in declaration order.
        vararg: True if the callable accepts `*args`; false otherwise.
        kwonly: The keyword-only parameters in declaration order.
        kwarg: True if the callable accepts `**kwargs`; false otherwise.
    """

    qualname: str
    lineno: int
    is_async: bool
    posonly: tuple[ParamInfo, ...]
    regular: tuple[ParamInfo, ...]
    vararg: bool
    kwonly: tuple[ParamInfo, ...]
    kwarg: bool


@dataclasses.dataclass(frozen=True)
class ParsedFile:
    """Caches the parsed AST and normalized paths for one Python source file.

    Attributes:
        rel_path: The repository-relative POSIX path of the file.
        abs_path: The resolved absolute filesystem path of the file.
        module_name: The dotted Python module name derived from `rel_path`.
        tree: The parsed `ast.Module` syntax tree.
        line_count: The total number of lines in the file (at least 1).
    """

    rel_path: str
    abs_path: pathlib.Path
    module_name: str
    tree: ast.Module
    line_count: int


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

    def error(self, message: str) -> NoReturn:
        as_json = '--json' in sys.argv[1:]
        code = _emit_fatal_error(
            code='CLI_USAGE_ERROR',
            message=message,
            instruction=(
                'Run with --help to inspect required flags: provide --config '
                '<manifest.json>, or provide both --old-interface and '
                '--new-interface.'
            ),
            as_json=as_json,
        )
        raise SystemExit(code)


def _normalize_rel_path(path_str: str) -> str:
    """Normalizes a relative path string to POSIX format without leading ./."""
    clean = path_str.replace('\\', '/').strip()
    while clean.startswith('./'):
        clean = clean[2:]
    return clean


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


def _glob_matches(rel_path: str, pattern: str) -> bool:
    """Returns True if a POSIX relative path matches a glob pattern."""
    norm_path = _normalize_rel_path(rel_path)
    return bool(_compile_glob(pattern).match(norm_path))


def _matches_any_glob(rel_path: str, patterns: Sequence[str]) -> bool:
    """Returns True if rel_path matches any glob in patterns."""
    return any(_glob_matches(rel_path, pat) for pat in patterns)


def _module_matches(imported: str, target: str) -> bool:
    """Checks exact or dotted-submodule match on dot boundaries."""
    clean_imp = imported.lstrip('.')
    clean_tgt = target.lstrip('.')
    if not clean_imp or not clean_tgt:
        return False
    return clean_imp == clean_tgt or clean_imp.startswith(clean_tgt + '.')


def _path_to_module(rel_path: str) -> str:
    """Converts a repo-relative Python path into a dotted module name."""
    norm = _normalize_rel_path(rel_path)
    if norm.endswith('/__init__.py'):
        norm = norm[: -len('/__init__.py')]
    elif norm == '__init__.py':
        return ''
    elif norm.endswith('.py'):
        norm = norm[:-3]
    return norm.replace('/', '.')


def _is_seam_path(rel_path: str, seam_spec: str) -> bool:
    """Matches abstraction_seam specified as a file path or dotted module."""
    if not seam_spec:
        return False
    norm_rel = _normalize_rel_path(rel_path)
    norm_seam = _normalize_rel_path(seam_spec)
    if norm_rel == norm_seam:
        return True
    if '/' not in norm_seam and not norm_seam.endswith('.py'):
        seam_as_file = norm_seam.replace('.', '/') + '.py'
        seam_as_pkg = norm_seam.replace('.', '/') + '/__init__.py'
        return norm_rel in (seam_as_file, seam_as_pkg)
    return False


def _parse_iso_date(raw: str, field_name: str, code: str) -> datetime.date:
    """Strictly parses YYYY-MM-DD ISO dates or raises FatalCliError."""
    if not isinstance(raw, str) or not _ISO_DATE_RE.match(raw.strip()):
        raise FatalCliError(
            code=code,
            message=f'{field_name} must be a strict ISO YYYY-MM-DD date, got {raw!r}.',
            instruction=f'Provide {field_name} in YYYY-MM-DD format (e.g., 2027-03-01).',
        )
    try:
        return datetime.date.fromisoformat(raw.strip())
    except ValueError as err:
        raise FatalCliError(
            code=code,
            message=f'Invalid calendar date for {field_name}: {raw!r} ({err}).',
            instruction=f'Provide a valid calendar date in YYYY-MM-DD format for {field_name}.',
        ) from err


def _run_git(repo: pathlib.Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Runs a read-only git subprocess in the target repository."""
    return subprocess.run(
        ['git', '-c', 'core.quotepath=false', '-C', str(repo), *args],
        capture_output=True,
        text=True,
        errors='replace',
        check=False,
    )


def _reject_nonfinite_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f'Non-standard JSON constant {token!r} is not allowed.')


def _count_file_lines(file_path: pathlib.Path) -> int:
    """Counts lines in a file without decoding UTF-8 so non-UTF-8 fails in AST load."""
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


def _parse_unified_zero_diff(
    diff_text: str,
) -> tuple[dict[str, set[int]], set[str]]:
    """Parses `git diff --unified=0` into (line_map, full_file_paths).

    Paths in both collections are git-root-relative POSIX paths. `full_file_paths`
    captures `rename to <path>` destinations (including pure 100%-similarity
    `git mv` moves that emit no `+++ b/...` hunk).
    """
    changed: dict[str, set[int]] = {}
    full_files: set[str] = set()
    current_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith('rename to '):
            renamed = _strip_git_path(line[len('rename to ') :])
            if renamed:
                full_files.add(renamed)
            continue
        if line.startswith('+++ '):
            target = line[4:].rstrip('\r\n')
            if target.endswith('\t'):
                target = target[:-1]
            if target == '/dev/null':
                current_file = None
                continue
            if target.startswith('b/'):
                target = target[2:]
            current_file = _strip_git_path(target)
            changed.setdefault(current_file, set())
            continue
        if current_file is None:
            continue
        match = _DIFF_HUNK_RE.match(line)
        if not match:
            continue
        new_start = int(match.group(1))
        new_count = int(match.group(2)) if match.group(2) is not None else 1
        if new_count == 0:
            changed[current_file].add(max(1, new_start))
        else:
            changed[current_file].update(
                range(new_start, new_start + new_count)
            )
    return changed, full_files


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


def _collect_diff_scope(
    repo: pathlib.Path,
    diff_only: bool,
    base_ref: str,
    changed_files_csv: str | None,
) -> dict[str, set[int]] | None:
    """Computes changed files and line numbers for --diff-only mode.

    Returns None when full-repo scanning is active, or a mapping from
    repo-relative POSIX path to changed 1-based line numbers.
    """
    repo_resolved = repo.resolve()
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
                    instruction=(
                        'Pass file paths (not directories) to --changed-files.'
                    ),
                )
            rel = resolved.relative_to(repo_resolved).as_posix()
            line_count = _count_file_lines(resolved)
            result[rel] = set(range(1, line_count + 1))
        return result

    if not diff_only:
        return None

    probe = _run_git(repo_resolved, ['rev-parse', '--is-inside-work-tree'])
    if probe.returncode != 0 or probe.stdout.strip().lower() != 'true':
        raise FatalCliError(
            code='NOT_A_GIT_REPO',
            message=(
                f'--diff-only requires a git repository (or explicit '
                f'--changed-files): {repo}'
            ),
            instruction=(
                'Run inside a git working tree or pass --changed-files <csv> '
                'to scope diff-only checks explicitly.'
            ),
        )

    top_proc = _run_git(repo_resolved, ['rev-parse', '--show-toplevel'])
    if top_proc.returncode != 0 or not top_proc.stdout.strip():
        raise FatalCliError(
            code='NOT_A_GIT_REPO',
            message=f'Unable to resolve git repository root for {repo}.',
            instruction='Verify git metadata or pass --changed-files explicitly.',
        )
    git_root = pathlib.Path(top_proc.stdout.strip()).resolve()

    diff_outputs: list[str] = []
    mark_all_lines_for_zero_commit = False

    ref_check = _run_git(
        repo_resolved,
        ['rev-parse', '--verify', '--quiet', f'{base_ref}^{{commit}}'],
    )
    if ref_check.returncode == 0:
        diff_proc = _run_git(
            repo_resolved,
            ['diff', '--no-ext-diff', '-M', '--unified=0', base_ref],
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
                ['diff', '--cached', '--no-ext-diff', '-M', '--unified=0'],
            )
            unstaged_proc = _run_git(
                repo_resolved,
                ['diff', '--no-ext-diff', '-M', '--unified=0'],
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
            message=f'Base ref {base_ref!r} does not exist in {repo}.',
            instruction='Pass an existing commit, tag, or branch to --base-ref.',
        )

    changed: dict[str, set[int]] = {}
    for diff_text in diff_outputs:
        raw_changed, full_git_paths = _parse_unified_zero_diff(diff_text)
        for git_rel, lines in raw_changed.items():
            mapped = _map_git_path_to_repo_rel(git_root, repo_resolved, git_rel)
            if mapped is None:
                continue
            repo_rel, logical_path = mapped
            if mark_all_lines_for_zero_commit and logical_path.is_file():
                line_count = _count_file_lines(logical_path)
                changed.setdefault(repo_rel, set()).update(
                    range(1, line_count + 1)
                )
            else:
                changed.setdefault(repo_rel, set()).update(lines)
        for git_rel in full_git_paths:
            mapped = _map_git_path_to_repo_rel(git_root, repo_resolved, git_rel)
            if mapped is None:
                continue
            repo_rel, logical_path = mapped
            if logical_path.is_file():
                line_count = _count_file_lines(logical_path)
                changed.setdefault(repo_rel, set()).update(
                    range(1, line_count + 1)
                )

    untracked_proc = _run_git(
        repo_resolved, ['ls-files', '--others', '--exclude-standard']
    )
    if untracked_proc.returncode == 0:
        for raw_line in untracked_proc.stdout.splitlines():
            rel = _strip_git_path(raw_line)
            if not rel:
                continue
            full = repo_resolved / rel
            if full.is_file():
                line_count = _count_file_lines(full)
                changed.setdefault(rel, set()).update(
                    range(1, line_count + 1)
                )
    return changed


def _span_intersects(
    start_line: int,
    end_line: int,
    changed_lines: set[int],
) -> bool:
    """Returns True if [start_line, end_line] overlaps changed_lines."""
    lo = max(1, start_line)
    hi = max(lo, end_line)
    return any(lo <= ln <= hi for ln in changed_lines)


def _walk_python_files(repo: pathlib.Path) -> list[tuple[pathlib.Path, str]]:
    """Lists in-repo Python files as (abs_path, rel_posix), skipping external/broken symlinks."""
    repo_resolved = repo.resolve()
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
            rel = candidate.relative_to(repo_resolved).as_posix()
            files.append((candidate, rel))
    return files


def _parse_python_file(
    abs_path: pathlib.Path,
    rel_path: str,
) -> ParsedFile:
    """Parses a Python file with AST or raises FatalCliError on read/UTF-8/syntax error."""
    try:
        source = abs_path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            code='FILE_READ_ERROR',
            message=f'Cannot read UTF-8 Python file {rel_path}: {err}',
            instruction=(
                f'Ensure {rel_path} is a readable UTF-8 Python source file '
                f'before re-running the migration gate.'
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
                f're-running the migration gate.'
            ),
        ) from err
    return ParsedFile(
        rel_path=rel_path,
        abs_path=abs_path,
        module_name=_path_to_module(rel_path),
        tree=tree,
        line_count=max(1, len(source.splitlines())),
    )


def _resolve_relative_import(
    current_rel_path: str,
    level: int,
    module: str | None,
) -> str:
    """Resolves a relative Python import into a repo-relative dotted module."""
    norm = _normalize_rel_path(current_rel_path)
    parts = norm.split('/')
    pkg_parts = parts[:-1]
    up = max(0, level - 1)
    if up >= len(pkg_parts):
        base_parts: list[str] = []
    else:
        base_parts = pkg_parts[: len(pkg_parts) - up]
    if module:
        base_parts.extend(module.split('.'))
    return '.'.join(p for p in base_parts if p)


def _extract_imports(parsed: ParsedFile) -> list[ImportRecord]:
    """Iteratively extracts static imports and dynamic-import literals with enclosing spans."""
    records: list[ImportRecord] = []
    stack: list[tuple[ast.AST, tuple[int, int] | None]] = [(parsed.tree, None)]

    while stack:
        node, func_span = stack.pop()
        cur_span = func_span
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_ln = getattr(node, 'end_lineno', None) or node.lineno
            cur_span = (node.lineno, end_ln)

        if isinstance(node, ast.Import):
            end_ln = getattr(node, 'end_lineno', None) or node.lineno
            s_start, s_end = cur_span if cur_span else (node.lineno, end_ln)
            for alias in node.names:
                records.append(
                    ImportRecord(
                        module=alias.name,
                        symbol=None,
                        lineno=node.lineno,
                        end_lineno=end_ln,
                        scope_start=s_start,
                        scope_end=s_end,
                    )
                )
            continue

        if isinstance(node, ast.ImportFrom):
            end_ln = getattr(node, 'end_lineno', None) or node.lineno
            s_start, s_end = cur_span if cur_span else (node.lineno, end_ln)
            if node.level > 0:
                base_mod = _resolve_relative_import(
                    parsed.rel_path, node.level, node.module
                )
            else:
                base_mod = node.module or ''
            for alias in node.names:
                if base_mod:
                    records.append(
                        ImportRecord(
                            module=base_mod,
                            symbol=alias.name,
                            lineno=node.lineno,
                            end_lineno=end_ln,
                            scope_start=s_start,
                            scope_end=s_end,
                        )
                    )
                    if alias.name != '*':
                        records.append(
                            ImportRecord(
                                module=f'{base_mod}.{alias.name}',
                                symbol=alias.name,
                                lineno=node.lineno,
                                end_lineno=end_ln,
                                scope_start=s_start,
                                scope_end=s_end,
                            )
                        )
                elif alias.name != '*':
                    records.append(
                        ImportRecord(
                            module=alias.name,
                            symbol=alias.name,
                            lineno=node.lineno,
                            end_lineno=end_ln,
                            scope_start=s_start,
                            scope_end=s_end,
                        )
                    )
            continue

        if isinstance(node, ast.Call):
            dyn_target = _extract_dynamic_import_literal(node)
            if dyn_target:
                end_ln = getattr(node, 'end_lineno', None) or node.lineno
                s_start, s_end = (
                    cur_span if cur_span else (node.lineno, end_ln)
                )
                records.append(
                    ImportRecord(
                        module=dyn_target,
                        symbol=None,
                        lineno=node.lineno,
                        end_lineno=end_ln,
                        scope_start=s_start,
                        scope_end=s_end,
                    )
                )

        children = list(ast.iter_child_nodes(node))
        for child in reversed(children):
            stack.append((child, cur_span))

    return records


def _extract_dynamic_import_literal(call: ast.Call) -> str | None:
    """Extracts string literal module from importlib.import_module / __import__."""
    func = call.func
    is_dyn = False
    if isinstance(func, ast.Name) and func.id == '__import__':
        is_dyn = True
    elif isinstance(func, ast.Attribute) and func.attr == 'import_module':
        is_dyn = True
    if not is_dyn or not call.args:
        return None
    first = call.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def _has_staticmethod_decorator(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> bool:
    """Returns True if a method carries @staticmethod."""
    for dec in node.decorator_list:
        if isinstance(dec, ast.Name) and dec.id == 'staticmethod':
            return True
        if isinstance(dec, ast.Attribute) and dec.attr == 'staticmethod':
            return True
    return False


def _extract_callable_sig(
    qualname: str,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    strip_receiver: bool,
) -> CallableSig:
    """Extracts full Python parameter signature from an AST function node."""
    args_node = node.args
    posonly_raw = list(args_node.posonlyargs)
    regular_raw = list(args_node.args)
    defaults = list(args_node.defaults)

    all_pos_raw = posonly_raw + regular_raw
    num_without_default = len(all_pos_raw) - len(defaults)
    pos_with_flags = [
        ParamInfo(name=arg.arg, has_default=(idx >= num_without_default))
        for idx, arg in enumerate(all_pos_raw)
    ]

    posonly_count = len(posonly_raw)
    posonly_list = pos_with_flags[:posonly_count]
    regular_list = pos_with_flags[posonly_count:]

    if strip_receiver:
        if posonly_list:
            posonly_list = posonly_list[1:]
        elif regular_list:
            regular_list = regular_list[1:]

    kwonly_list: list[ParamInfo] = []
    for kw_arg, kw_def in zip(args_node.kwonlyargs, args_node.kw_defaults):
        kwonly_list.append(
            ParamInfo(name=kw_arg.arg, has_default=(kw_def is not None))
        )

    return CallableSig(
        qualname=qualname,
        lineno=node.lineno,
        is_async=isinstance(node, ast.AsyncFunctionDef),
        posonly=tuple(posonly_list),
        regular=tuple(regular_list),
        vararg=args_node.vararg is not None,
        kwonly=tuple(kwonly_list),
        kwarg=args_node.kwarg is not None,
    )


def _extract_public_interface(
    parsed: ParsedFile,
) -> tuple[dict[str, CallableSig], dict[str, int]]:
    """Extracts public functions, public classes, public methods, and __init__."""
    callables: dict[str, CallableSig] = {}
    classes: dict[str, int] = {}

    for stmt in parsed.tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name.startswith('_'):
                continue
            callables[stmt.name] = _extract_callable_sig(
                stmt.name, stmt, strip_receiver=False
            )
        elif isinstance(stmt, ast.ClassDef):
            if stmt.name.startswith('_'):
                continue
            classes[stmt.name] = stmt.lineno
            has_explicit_init = False
            for member in stmt.body:
                if not isinstance(
                    member, (ast.FunctionDef, ast.AsyncFunctionDef)
                ):
                    continue
                if member.name != '__init__' and member.name.startswith('_'):
                    continue
                if member.name == '__init__':
                    has_explicit_init = True
                qual = f'{stmt.name}.{member.name}'
                strip_self = not _has_staticmethod_decorator(member)
                callables[qual] = _extract_callable_sig(
                    qual, member, strip_receiver=strip_self
                )
            if not has_explicit_init and not stmt.bases:
                qual = f'{stmt.name}.__init__'
                callables[qual] = CallableSig(
                    qualname=qual,
                    lineno=stmt.lineno,
                    is_async=False,
                    posonly=(),
                    regular=(),
                    vararg=False,
                    kwonly=(),
                    kwarg=False,
                )
    return callables, classes


def _compare_callable_signatures(
    old_sig: CallableSig,
    new_sig: CallableSig,
) -> list[str]:
    """Returns backward-incompatible signature changes from old_sig to new_sig."""
    reasons: list[str] = []

    if old_sig.is_async != new_sig.is_async:
        old_kind = 'async def' if old_sig.is_async else 'def'
        new_kind = 'async def' if new_sig.is_async else 'def'
        reasons.append(
            f'changed calling convention from `{old_kind}` to `{new_kind}`'
        )

    if old_sig.vararg and not new_sig.vararg:
        reasons.append('removed variadic `*args` parameter')
    if old_sig.kwarg and not new_sig.kwarg:
        reasons.append('removed variadic `**kwargs` parameter')

    old_all_pos = old_sig.posonly + old_sig.regular
    new_all_pos = new_sig.posonly + new_sig.regular
    new_regular_map = {p.name: p for p in new_sig.regular}
    new_kwonly_map = {p.name: p for p in new_sig.kwonly}
    new_posonly_names = {p.name for p in new_sig.posonly}
    old_named_map = {
        p.name: p for p in (old_sig.regular + old_sig.kwonly)
    }
    old_required_kwonly = {
        p.name for p in old_sig.kwonly if not p.has_default
    }

    # Check removed positional-only slots when variadic *args is not present.
    if len(new_all_pos) < len(old_sig.posonly) and not new_sig.vararg:
        removed_slots = [p.name for p in old_sig.posonly[len(new_all_pos) :]]
        reasons.append(
            f'removed positional-only parameter(s) {", ".join(removed_slots)}'
        )

    # Check existing positional slots for newly required defaults or renamed regular params.
    for idx in range(min(len(old_all_pos), len(new_all_pos))):
        old_p = old_all_pos[idx]
        new_p = new_all_pos[idx]
        if old_p.has_default and not new_p.has_default:
            reasons.append(
                f'made previously optional parameter `{old_p.name}` required'
            )
        if idx >= len(old_sig.posonly):
            if new_p.name != old_p.name:
                reasons.append(
                    f'changed positional parameter #{idx + 1} from `{old_p.name}` to `{new_p.name}`'
                )

    # Check every old regular parameter remains passable both positionally and by keyword.
    for old_p in old_sig.regular:
        if old_p.name in new_regular_map:
            continue
        if old_p.name in new_kwonly_map:
            reasons.append(
                f'demoted positional-or-keyword parameter `{old_p.name}` to '
                f'keyword-only (breaks positional callers)'
            )
            if old_p.has_default and not new_kwonly_map[old_p.name].has_default:
                reasons.append(
                    f'made previously optional parameter `{old_p.name}` required'
                )
        elif old_p.name in new_posonly_names:
            reasons.append(
                f'restricted parameter `{old_p.name}` to positional-only'
            )
        else:
            reasons.append(f'removed parameter `{old_p.name}`')

    # Check every old keyword-only parameter still exists and did not lose default.
    for old_kw in old_sig.kwonly:
        new_match = new_kwonly_map.get(old_kw.name) or new_regular_map.get(
            old_kw.name
        )
        if new_match is None:
            reasons.append(f'removed keyword-only parameter `{old_kw.name}`')
        elif old_kw.has_default and not new_match.has_default:
            reasons.append(
                f'made previously optional keyword-only parameter `{old_kw.name}` required'
            )

    # Check newly added positional parameters without defaults.
    for new_p in new_all_pos[len(old_all_pos) :]:
        if not new_p.has_default and new_p.name not in old_required_kwonly:
            reasons.append(
                f'added required parameter `{new_p.name}` without a default value'
            )

    # Check newly added keyword-only parameters without defaults.
    for new_kw in new_sig.kwonly:
        if new_kw.name not in old_named_map and not new_kw.has_default:
            reasons.append(
                f'added required keyword-only parameter `{new_kw.name}` without a default value'
            )

    # Preserve order while removing exact duplicates.
    deduped: list[str] = []
    seen: set[str] = set()
    for item in reasons:
        if item not in seen:
            seen.add(item)
            deduped.append(item)
    return deduped


def _check_interface_pair(
    old_parsed: ParsedFile,
    new_parsed: ParsedFile,
    label: str,
    add_finding: Any,
) -> None:
    """Runs EVO02 comparison between an old and new Python interface file."""
    old_callables, old_classes = _extract_public_interface(old_parsed)
    new_callables, new_classes = _extract_public_interface(new_parsed)

    instruction = (
        'Keep the old signature functioning (or add default values / a parallel '
        'method) during expand and migrate; remove legacy symbols or parameters '
        'only in the contract phase.'
    )

    removed_classes: set[str] = set()
    for cls_name, cls_line in sorted(old_classes.items()):
        if cls_name not in new_classes:
            removed_classes.add(cls_name)
            add_finding(
                severity='ERROR',
                code='EVO02',
                wall='W1-Contract',
                path=f'{new_parsed.rel_path}:1',
                message=(
                    f'[{label}] Public class `{cls_name}` (defined at '
                    f'{old_parsed.rel_path}:{cls_line}) was removed before contract.'
                ),
                instruction=instruction,
            )

    for qualname, old_sig in sorted(old_callables.items()):
        if '.' in qualname:
            cls_prefix = qualname.split('.', 1)[0]
            if cls_prefix in removed_classes:
                continue
        new_sig = new_callables.get(qualname)
        if new_sig is None:
            add_finding(
                severity='ERROR',
                code='EVO02',
                wall='W1-Contract',
                path=f'{new_parsed.rel_path}:1',
                message=(
                    f'[{label}] Public symbol `{qualname}` (defined at '
                    f'{old_parsed.rel_path}:{old_sig.lineno}) was removed before contract.'
                ),
                instruction=instruction,
            )
            continue

        reasons = _compare_callable_signatures(old_sig, new_sig)
        for reason in reasons:
            add_finding(
                severity='ERROR',
                code='EVO02',
                wall='W1-Contract',
                path=f'{new_parsed.rel_path}:{new_sig.lineno}',
                message=(
                    f'[{label}] Breaking signature change on `{qualname}`: {reason}.'
                ),
                instruction=instruction,
            )


def _validate_manifest_schema(raw: Any, config_label: str) -> dict[str, Any]:
    """Validates migration_manifest.json structure or raises FatalCliError."""
    if not isinstance(raw, dict):
        raise FatalCliError(
            code='INVALID_SCHEMA',
            message=f'{config_label} top-level JSON must be an object.',
            instruction='Provide a JSON object with optional `isolated_dependencies` and `migrations` arrays.',
        )

    iso_deps = raw.get('isolated_dependencies', [])
    if not isinstance(iso_deps, list):
        raise FatalCliError(
            code='INVALID_SCHEMA',
            message='`isolated_dependencies` must be a JSON array.',
            instruction='Set `isolated_dependencies` to a list of dependency isolation objects.',
        )
    for idx, dep in enumerate(iso_deps):
        if not isinstance(dep, dict):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=f'`isolated_dependencies[{idx}]` must be a JSON object.',
                instruction='Provide `{name, forbid_imports, allowed_adapter_paths}` objects.',
            )
        for key in ('forbid_imports', 'allowed_adapter_paths'):
            val = dep.get(key, [])
            if not isinstance(val, list) or not all(
                isinstance(x, str) for x in val
            ):
                raise FatalCliError(
                    code='INVALID_SCHEMA',
                    message=f'`isolated_dependencies[{idx}].{key}` must be an array of strings.',
                    instruction=f'Use a list of string entries for `{key}`.',
                )

    migrations = raw.get('migrations', [])
    if not isinstance(migrations, list):
        raise FatalCliError(
            code='INVALID_SCHEMA',
            message='`migrations` must be a JSON array.',
            instruction='Set `migrations` to a list of migration phase objects.',
        )
    for idx, mig in enumerate(migrations):
        if not isinstance(mig, dict):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=f'`migrations[{idx}]` must be a JSON object.',
                instruction='Define each migration entry as a JSON object.',
            )
        phase = mig.get('phase')
        if not isinstance(phase, str) or phase not in VALID_PHASES:
            raise FatalCliError(
                code='INVALID_PHASE',
                message=(
                    f'`migrations[{idx}].phase` must be one of '
                    f'{sorted(VALID_PHASES)}, got {phase!r}.'
                ),
                instruction='Set `phase` to `expand`, `migrate`, `divert`, or `contract`.',
            )
        allowed = mig.get('allowed_adapter_paths', [])
        if not isinstance(allowed, list) or not all(
            isinstance(x, str) for x in allowed
        ):
            raise FatalCliError(
                code='INVALID_SCHEMA',
                message=f'`migrations[{idx}].allowed_adapter_paths` must be an array of strings.',
                instruction='Set `allowed_adapter_paths` to a list of glob strings.',
            )
        sunset = mig.get('sunset_date')
        if sunset is not None and sunset != '':
            _parse_iso_date(
                sunset,
                field_name=f'migrations[{idx}].sunset_date',
                code='INVALID_SUNSET_DATE',
            )

    return {
        'isolated_dependencies': iso_deps,
        'migrations': migrations,
    }


def _resolve_cli_interface_file(
    raw_path: str,
    repo: pathlib.Path,
    flag_name: str,
) -> tuple[pathlib.Path, str]:
    """Resolves a CLI --old-interface / --new-interface file path."""
    direct = pathlib.Path(raw_path)
    repo_resolved = repo.resolve()
    if direct.is_file():
        resolved = direct.resolve()
        if resolved.is_relative_to(repo_resolved):
            return resolved, resolved.relative_to(repo_resolved).as_posix()
        return resolved, resolved.name
    candidate = (repo_resolved / raw_path).resolve()
    if candidate.is_file():
        if candidate.is_relative_to(repo_resolved):
            return candidate, candidate.relative_to(repo_resolved).as_posix()
        return candidate, candidate.name
    raise FatalCliError(
        code='MISSING_INTERFACE_FILE',
        message=f'{flag_name} file not found: {raw_path}',
        instruction=f'Pass an existing Python file path to {flag_name}.',
    )


def _resolve_manifest_interface_file(
    raw_path: str,
    repo: pathlib.Path,
    mig_id: str,
    field_name: str,
) -> tuple[pathlib.Path, str]:
    """Resolves an interface file declared inside migration_manifest.json."""
    repo_resolved = repo.resolve()
    try:
        candidate = (repo_resolved / raw_path).resolve()
    except OSError as err:
        raise FatalCliError(
            code='INVALID_INTERFACE_PATH',
            message=(
                f'Migration `{mig_id}` field `{field_name}` cannot be resolved: '
                f'{raw_path} ({err})'
            ),
            instruction=f'Set `{field_name}` to a valid relative file path inside the repository.',
        ) from err
    if not candidate.is_relative_to(repo_resolved):
        raise FatalCliError(
            code='INVALID_INTERFACE_PATH',
            message=(
                f'Migration `{mig_id}` field `{field_name}` escapes --repo: {raw_path}'
            ),
            instruction=f'Set `{field_name}` to a relative file path inside the repository.',
        )
    if not candidate.is_file():
        raise FatalCliError(
            code='MISSING_INTERFACE_FILE',
            message=(
                f'Migration `{mig_id}` field `{field_name}` does not exist: {raw_path}'
            ),
            instruction=f'Point `{field_name}` to an existing Python file inside --repo.',
        )
    return candidate, candidate.relative_to(repo_resolved).as_posix()


def _check_evo01(
    parsed_files: dict[str, ParsedFile],
    imports_cache: dict[str, list[ImportRecord]],
    isolated_dependencies: Sequence[dict[str, Any]],
    diff_scope: dict[str, set[int]] | None,
    add_finding: Any,
) -> None:
    """EVO01: Flags forbidden vendor/SDK imports outside allowed_adapter_paths."""
    for rel_path, parsed in sorted(parsed_files.items()):
        changed_lines = (
            diff_scope.get(rel_path) if diff_scope is not None else None
        )
        if diff_scope is not None and changed_lines is None:
            continue
        file_imports = imports_cache[rel_path]
        for dep in isolated_dependencies:
            dep_name = str(dep.get('name') or 'isolated-dependency')
            forbid_list = dep.get('forbid_imports', [])
            allowed_globs = dep.get('allowed_adapter_paths', [])
            if _matches_any_glob(rel_path, allowed_globs):
                continue
            reported_lines: set[tuple[int, str]] = set()
            for rec in file_imports:
                if changed_lines is not None and not _span_intersects(
                    rec.scope_start, rec.scope_end, changed_lines
                ):
                    continue
                for forbidden in forbid_list:
                    if not _module_matches(rec.module, forbidden):
                        continue
                    key = (rec.lineno, forbidden)
                    if key in reported_lines:
                        continue
                    reported_lines.add(key)
                    add_finding(
                        severity='ERROR',
                        code='EVO01',
                        wall='W2-Parity',
                        path=f'{rel_path}:{rec.lineno}',
                        message=(
                            f'Dependency `{dep_name}` leaks forbidden import '
                            f'`{rec.module}` outside allowed adapter paths '
                            f'({", ".join(allowed_globs) or "none"}).'
                        ),
                        instruction=(
                            f'Route `{forbidden}` usage through a Hexagonal '
                            f'adapter/gateway under allowed_adapter_paths '
                            f'instead of importing it in `{rel_path}`.'
                        ),
                    )
                    break


def _check_evo03(
    parsed_files: dict[str, ParsedFile],
    imports_cache: dict[str, list[ImportRecord]],
    migrations: Sequence[dict[str, Any]],
    repo: pathlib.Path,
    add_finding: Any,
) -> None:
    """EVO03: Always repo-wide check for live legacy callers in contract phase."""
    repo_resolved = repo.resolve()
    for mig in migrations:
        if mig.get('phase') != 'contract':
            continue
        mig_id = str(mig.get('id') or 'migration')
        legacy_mod = str(mig.get('legacy_module') or '').strip()
        legacy_sym = str(mig.get('legacy_symbol') or '').strip()
        allowed_globs = list(mig.get('allowed_adapter_paths', []))
        if not legacy_mod and not legacy_sym:
            continue

        exempt_exact: set[str] = set()
        for opt_key in ('old_interface', 'parity_test'):
            raw_opt = mig.get(opt_key)
            if isinstance(raw_opt, str) and raw_opt.strip():
                try:
                    cand = (repo_resolved / raw_opt.strip()).resolve()
                except OSError:
                    continue
                if cand.is_relative_to(repo_resolved):
                    exempt_exact.add(cand.relative_to(repo_resolved).as_posix())

        for rel_path, parsed in sorted(parsed_files.items()):
            if rel_path in exempt_exact:
                continue
            if _matches_any_glob(rel_path, allowed_globs):
                continue
            if legacy_mod and _module_matches(parsed.module_name, legacy_mod):
                continue

            hit_lines: dict[int, str] = {}
            for rec in imports_cache[rel_path]:
                if legacy_mod and _module_matches(rec.module, legacy_mod):
                    hit_lines.setdefault(
                        rec.lineno, f'imports legacy module `{rec.module}`'
                    )
                elif legacy_sym and rec.symbol == legacy_sym:
                    hit_lines.setdefault(
                        rec.lineno, f'imports legacy symbol `{legacy_sym}`'
                    )

            if legacy_sym:
                for node in ast.walk(parsed.tree):
                    if (
                        isinstance(node, ast.Name)
                        and isinstance(node.ctx, ast.Load)
                        and node.id == legacy_sym
                    ):
                        hit_lines.setdefault(
                            node.lineno,
                            f'references legacy symbol `{legacy_sym}`',
                        )
                    elif (
                        isinstance(node, ast.Attribute)
                        and isinstance(node.ctx, ast.Load)
                        and node.attr == legacy_sym
                    ):
                        hit_lines.setdefault(
                            node.lineno,
                            f'accesses legacy attribute `.{legacy_sym}`',
                        )

            for lineno, detail in sorted(hit_lines.items()):
                add_finding(
                    severity='ERROR',
                    code='EVO03',
                    wall='W2-Parity',
                    path=f'{rel_path}:{lineno}',
                    message=(
                        f'[{mig_id}] Active caller in contract phase {detail} '
                        f'outside allowed_adapter_paths.'
                    ),
                    instruction=(
                        f'Migrate all remaining callers of '
                        f'`{legacy_sym or legacy_mod}` before executing the '
                        f'contract deletion phase.'
                    ),
                )


def _check_evo04(
    parsed_files: dict[str, ParsedFile],
    imports_cache: dict[str, list[ImportRecord]],
    migrations: Sequence[dict[str, Any]],
    repo: pathlib.Path,
    diff_scope: dict[str, set[int]] | None,
    add_finding: Any,
) -> None:
    """EVO04: Flags callers bypassing abstraction_seam or mixing legacy+replacement."""
    repo_resolved = repo.resolve()
    for mig in migrations:
        mig_id = str(mig.get('id') or 'migration')
        legacy_mod = str(mig.get('legacy_module') or '').strip()
        replacement_mod = str(mig.get('replacement_module') or '').strip()
        seam_spec = str(mig.get('abstraction_seam') or '').strip()
        allowed_globs = list(mig.get('allowed_adapter_paths', []))
        if not replacement_mod:
            continue

        parity_rel: str | None = None
        raw_parity = mig.get('parity_test')
        if isinstance(raw_parity, str) and raw_parity.strip():
            try:
                cand = (repo_resolved / raw_parity.strip()).resolve()
            except OSError:
                cand = None
            if cand is not None and cand.is_relative_to(repo_resolved):
                parity_rel = cand.relative_to(repo_resolved).as_posix()

        for rel_path, parsed in sorted(parsed_files.items()):
            changed_lines = (
                diff_scope.get(rel_path) if diff_scope is not None else None
            )
            if diff_scope is not None and changed_lines is None:
                continue
            if _is_seam_path(rel_path, seam_spec):
                continue
            if _matches_any_glob(rel_path, allowed_globs):
                continue
            if parity_rel and rel_path == parity_rel:
                continue
            if _module_matches(parsed.module_name, replacement_mod):
                continue

            legacy_hits: list[ImportRecord] = []
            replacement_hits: list[ImportRecord] = []
            for rec in imports_cache[rel_path]:
                if legacy_mod and _module_matches(rec.module, legacy_mod):
                    legacy_hits.append(rec)
                if _module_matches(rec.module, replacement_mod):
                    replacement_hits.append(rec)

            if not replacement_hits:
                continue

            relevant_records = legacy_hits + replacement_hits
            if changed_lines is not None and not any(
                _span_intersects(r.scope_start, r.scope_end, changed_lines)
                for r in relevant_records
            ):
                continue

            first_rep = min(replacement_hits, key=lambda r: r.lineno)
            if legacy_hits:
                add_finding(
                    severity='ERROR',
                    code='EVO04',
                    wall='W2-Parity',
                    path=f'{rel_path}:{first_rep.lineno}',
                    message=(
                        f'[{mig_id}] Caller imports both legacy module '
                        f'`{legacy_mod}` and replacement module '
                        f'`{replacement_mod}` directly.'
                    ),
                    instruction=(
                        f'Route callers solely through `{seam_spec or "the abstraction seam"}` '
                        f'and keep both implementations behind the seam during migration.'
                    ),
                )
            elif seam_spec:
                add_finding(
                    severity='ERROR',
                    code='EVO04',
                    wall='W2-Parity',
                    path=f'{rel_path}:{first_rep.lineno}',
                    message=(
                        f'[{mig_id}] Caller directly imports replacement module '
                        f'`{replacement_mod}` while abstraction seam '
                        f'`{seam_spec}` is active.'
                    ),
                    instruction=(
                        f'Route callers solely through `{seam_spec}` and keep '
                        f'both implementations behind the seam during migration.'
                    ),
                )


def _is_test_py_path(rel_path: str) -> bool:
    """Returns True if a repo-relative Python path belongs to a test suite."""
    norm = _normalize_rel_path(rel_path)
    parts = norm.split('/')
    if any(part in ('tests', 'test', '__tests__') for part in parts[:-1]):
        return True
    fname = parts[-1]
    return (
        fname.startswith('test_')
        or fname.endswith('_test.py')
        or fname == 'conftest.py'
    )


def _dotted_attr_name(node: ast.AST) -> str | None:
    """Reconstructs a dotted attribute chain like `cfg.USE_NEW` if static."""
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return '.'.join(reversed(parts))
    return None


def _collect_docstring_const_ids(tree: ast.Module) -> set[int]:
    """Returns object IDs of docstring ast.Constant nodes to ignore as code."""
    doc_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node,
            (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
        ):
            if node.body and isinstance(node.body[0], ast.Expr):
                val = node.body[0].value
                if isinstance(val, ast.Constant) and isinstance(val.value, str):
                    doc_ids.add(id(val))
    return doc_ids


def _ast_references_switch(tree: ast.Module, switch: str) -> bool:
    """Returns True if AST references switch in executable code (not comments/docstrings)."""
    doc_ids = _collect_docstring_const_ids(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in doc_ids:
                continue
            if node.value == switch:
                return True
        elif isinstance(node, ast.Name) and node.id == switch:
            return True
        elif isinstance(node, ast.Attribute):
            if node.attr == switch or _dotted_attr_name(node) == switch:
                return True
        elif isinstance(node, ast.ImportFrom):
            if any(
                alias.name == switch or alias.asname == switch
                for alias in node.names
            ):
                return True
    return False


def _check_evo05(
    migrations: Sequence[dict[str, Any]],
    today: datetime.date,
    config_rel: str,
    prod_parsed_files: dict[str, ParsedFile],
    add_finding: Any,
) -> None:
    """EVO05: Always manifest-wide sunset and wired rollback check for active phases."""
    instruction = (
        'Complete remaining caller migrations and contract the legacy path, '
        'or record an explicit renewed sunset_date (YYYY-MM-DD) and wire '
        'rollback_switch in production seam/adapter code.'
    )
    for mig in migrations:
        phase = str(mig.get('phase'))
        if phase not in ('expand', 'migrate', 'divert'):
            continue
        mig_id = str(mig.get('id') or 'migration')
        seam_spec = str(mig.get('abstraction_seam') or '').strip()
        loc = f'{config_rel}:{mig_id}'
        raw_sunset = mig.get('sunset_date')
        if raw_sunset is None or (isinstance(raw_sunset, str) and not raw_sunset.strip()):
            add_finding(
                severity='WARNING',
                code='EVO05',
                wall='W2-Parity',
                path=loc,
                message=(
                    f'[{mig_id}] Migration in `{phase}` phase is missing a '
                    f'`sunset_date`.'
                ),
                instruction=instruction,
            )
        else:
            parsed_sunset = _parse_iso_date(
                raw_sunset,
                field_name=f'{mig_id}.sunset_date',
                code='INVALID_SUNSET_DATE',
            )
            if parsed_sunset < today:
                add_finding(
                    severity='WARNING',
                    code='EVO05',
                    wall='W2-Parity',
                    path=loc,
                    message=(
                        f'[{mig_id}] Transitional migration in `{phase}` phase '
                        f'passed sunset_date {parsed_sunset.isoformat()} '
                        f'(today={today.isoformat()}).'
                    ),
                    instruction=instruction,
                )

        rollback = mig.get('rollback_switch')
        if not isinstance(rollback, str) or not rollback.strip():
            add_finding(
                severity='WARNING',
                code='EVO05',
                wall='W2-Parity',
                path=loc,
                message=(
                    f'[{mig_id}] Migration in `{phase}` phase is missing a '
                    f'non-empty `rollback_switch`.'
                ),
                instruction=instruction,
            )
        elif prod_parsed_files:
            switch_name = rollback.strip()
            wired = any(
                _ast_references_switch(pf.tree, switch_name)
                for pf in prod_parsed_files.values()
            )
            if not wired:
                seam_hint = seam_spec or 'the abstraction seam or adapter'
                add_finding(
                    severity='WARNING',
                    code='EVO05',
                    wall='W2-Parity',
                    path=loc,
                    message=(
                        f'[{mig_id}] Declared rollback_switch `{switch_name}` '
                        f'in `{phase}` phase is unreferenced in production '
                        f'code (dead toggle).'
                    ),
                    instruction=(
                        f'Wire rollback_switch `{switch_name}` into '
                        f'`{seam_hint}` (e.g., env/config check gating legacy '
                        f'vs. replacement) so traffic can roll back safely.'
                    ),
                )


def _check_evo06(
    migrations: Sequence[dict[str, Any]],
    repo: pathlib.Path,
    config_rel: str,
    add_finding: Any,
) -> None:
    """EVO06: Always manifest-wide parity proof check for divert/contract."""
    repo_resolved = repo.resolve()
    instruction = (
        'Add an existing parallel-run/parity test file inside --repo in '
        '`parity_test` AND set `parity_verified: true` only after it passes.'
    )
    for mig in migrations:
        phase = str(mig.get('phase'))
        if phase not in ('divert', 'contract'):
            continue
        mig_id = str(mig.get('id') or 'migration')
        loc = f'{config_rel}:{mig_id}'

        raw_parity_test = mig.get('parity_test')
        parity_verified = mig.get('parity_verified')
        reasons: list[str] = []

        if not isinstance(raw_parity_test, str) or not raw_parity_test.strip():
            reasons.append('`parity_test` is missing or empty')
        else:
            try:
                candidate = (repo_resolved / raw_parity_test.strip()).resolve()
            except OSError as err:
                reasons.append(
                    f'`parity_test` path {raw_parity_test!r} cannot be resolved ({err})'
                )
            else:
                if not candidate.is_relative_to(repo_resolved):
                    reasons.append(
                        f'`parity_test` path {raw_parity_test!r} escapes --repo root'
                    )
                elif not candidate.is_file():
                    reasons.append(
                        f'`parity_test` file does not exist inside --repo: {raw_parity_test!r}'
                    )

        if parity_verified is not True:
            reasons.append(
                f'`parity_verified` must be boolean true (got {parity_verified!r})'
            )

        if reasons:
            add_finding(
                severity='ERROR',
                code='EVO06',
                wall='W1-Contract',
                path=loc,
                message=(
                    f'[{mig_id}] Unverified `{phase}` transition: '
                    f'{"; ".join(reasons)}.'
                ),
                instruction=instruction,
            )


def _render_text(report: dict[str, Any]) -> str:
    """Renders a concise human-readable text report."""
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


def _build_parser() -> _JsonAwareArgumentParser:
    """Builds the CLI argument parser for check_migration_boundary."""
    parser = _JsonAwareArgumentParser(
        description=(
            'Read-only AST and manifest gate for evolutionary API migrations '
            '(rules EVO01-EVO06).'
        )
    )
    parser.add_argument(
        '--repo',
        default='.',
        help='Target repository root directory (default: .).',
    )
    parser.add_argument(
        '--config',
        help=(
            'Path to migration_manifest.json (optional only when both '
            '--old-interface and --new-interface are provided).'
        ),
    )
    parser.add_argument(
        '--old-interface',
        help='Path to baseline Python interface file for EVO02 signature diff.',
    )
    parser.add_argument(
        '--new-interface',
        help='Path to evolved Python interface file for EVO02 signature diff.',
    )
    parser.add_argument(
        '--today',
        help='Override current date in strict ISO YYYY-MM-DD format for EVO05.',
    )
    parser.add_argument(
        '--diff-only',
        action='store_true',
        help=(
            'Scope EVO01/EVO04 (and manifest EVO02) to git diff + untracked '
            'files; EVO03/EVO05/EVO06 always remain repo/manifest-wide.'
        ),
    )
    parser.add_argument(
        '--base-ref',
        default='HEAD',
        help='Git base ref for --diff-only (default: HEAD).',
    )
    parser.add_argument(
        '--changed-files',
        help='Comma-separated repo paths for explicit diff-only scoping.',
    )
    parser.add_argument(
        '--strict',
        action='store_true',
        help='Promote WARNING findings (e.g. EVO05) to ERROR.',
    )
    parser.add_argument(
        '--json',
        action='store_true',
        dest='as_json',
        help='Emit structured JSON output to stdout.',
    )
    return parser


def _run_checks(args: argparse.Namespace) -> dict[str, Any]:
    """Executes all applicable EVO01-EVO06 checks and returns the report dict."""
    repo = pathlib.Path(args.repo).resolve()
    if not repo.is_dir():
        raise FatalCliError(
            code='INVALID_REPO',
            message=f'--repo is not an existing directory: {args.repo}',
            instruction='Pass an existing directory path to --repo.',
        )

    has_old = bool(args.old_interface)
    has_new = bool(args.new_interface)
    if has_old != has_new:
        raise FatalCliError(
            code='INCOMPLETE_INTERFACE_PAIR',
            message='Both --old-interface and --new-interface must be provided together.',
            instruction='Pass both --old-interface <v1.py> and --new-interface <v2.py>.',
        )
    if not args.config and not (has_old and has_new):
        raise FatalCliError(
            code='MISSING_CONFIG',
            message='--config is required unless both --old-interface and --new-interface are provided.',
            instruction='Pass --config <migration_manifest.json> or both --old-interface and --new-interface.',
        )

    if args.today is not None:
        today = _parse_iso_date(args.today, '--today', 'INVALID_DATE')
    else:
        today = datetime.date.today()

    manifest: dict[str, Any] = {'isolated_dependencies': [], 'migrations': []}
    config_rel = 'migration_manifest.json'
    if args.config:
        cfg_path = pathlib.Path(args.config)
        if not cfg_path.is_file():
            alt_cfg = repo / args.config
            if alt_cfg.is_file():
                cfg_path = alt_cfg
            else:
                raise FatalCliError(
                    code='MISSING_CONFIG',
                    message=f'Migration manifest file not found: {args.config}',
                    instruction='Pass an existing JSON file path to --config.',
                )
        cfg_resolved = cfg_path.resolve()
        if cfg_resolved.is_relative_to(repo):
            config_rel = cfg_resolved.relative_to(repo).as_posix()
        else:
            config_rel = cfg_resolved.name
        try:
            raw_json = json.loads(
                cfg_resolved.read_text(encoding='utf-8'),
                parse_constant=_reject_nonfinite_json_constant,
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as err:
            raise FatalCliError(
                code='INVALID_JSON',
                message=f'Failed to parse strict UTF-8 JSON in {config_rel}: {err}',
                instruction=f'Fix UTF-8/JSON syntax or non-finite values in {config_rel} and re-run.',
            ) from err
        manifest = _validate_manifest_schema(raw_json, config_rel)

    diff_scope = _collect_diff_scope(
        repo=repo,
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
        eff_sev = 'ERROR' if (args.strict and severity == 'WARNING') else severity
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

    checked_files: set[str] = set()

    # Direct CLI --old-interface / --new-interface EVO02 check.
    if has_old and has_new:
        old_abs, old_rel = _resolve_cli_interface_file(
            args.old_interface, repo, '--old-interface'
        )
        new_abs, new_rel = _resolve_cli_interface_file(
            args.new_interface, repo, '--new-interface'
        )
        old_parsed = _parse_python_file(old_abs, old_rel)
        new_parsed = _parse_python_file(new_abs, new_rel)
        checked_files.update({old_rel, new_rel})
        _check_interface_pair(old_parsed, new_parsed, 'cli-interface', add_finding)

    iso_deps = manifest['isolated_dependencies']
    migrations = manifest['migrations']

    if args.config:
        # Parse repository Python files needed for EVO01, EVO03, EVO04.
        has_contract = any(m.get('phase') == 'contract' for m in migrations)
        repo_py_paths = _walk_python_files(repo)
        parsed_files: dict[str, ParsedFile] = {}
        imports_cache: dict[str, list[ImportRecord]] = {}

        for py_path, rel in repo_py_paths:
            # Parse every file if not diff-only OR if EVO03 needs repo-wide scan
            # OR if the file is in diff_scope.
            if (
                diff_scope is not None
                and not has_contract
                and rel not in diff_scope
            ):
                continue
            parsed = _parse_python_file(py_path, rel)
            parsed_files[rel] = parsed
            imports_cache[rel] = _extract_imports(parsed)
            checked_files.add(rel)

        # EVO01: Hexagonal SDK isolation.
        if iso_deps:
            _check_evo01(
                parsed_files, imports_cache, iso_deps, diff_scope, add_finding
            )

        # EVO02: Manifest-declared interface pairs before contract phase.
        for mig in migrations:
            mig_id = str(mig.get('id') or 'migration')
            phase = str(mig.get('phase'))
            raw_old = mig.get('old_interface')
            raw_new = mig.get('new_interface')
            if not raw_old and not raw_new:
                continue
            if bool(raw_old) != bool(raw_new):
                raise FatalCliError(
                    code='INCOMPLETE_INTERFACE_PAIR',
                    message=(
                        f'Migration `{mig_id}` must set both `old_interface` '
                        f'and `new_interface` when declaring interface checks.'
                    ),
                    instruction='Specify both `old_interface` and `new_interface` paths.',
                )
            if phase == 'contract':
                continue
            old_abs, old_rel = _resolve_manifest_interface_file(
                str(raw_old), repo, mig_id, 'old_interface'
            )
            new_abs, new_rel = _resolve_manifest_interface_file(
                str(raw_new), repo, mig_id, 'new_interface'
            )
            if (
                diff_scope is not None
                and old_rel not in diff_scope
                and new_rel not in diff_scope
                and config_rel not in diff_scope
            ):
                continue
            old_p = parsed_files.get(old_rel) or _parse_python_file(
                old_abs, old_rel
            )
            new_p = parsed_files.get(new_rel) or _parse_python_file(
                new_abs, new_rel
            )
            checked_files.update({old_rel, new_rel})
            _check_interface_pair(old_p, new_p, mig_id, add_finding)

        # EVO03: Always repo-wide active caller scan in contract phase.
        _check_evo03(parsed_files, imports_cache, migrations, repo, add_finding)

        # EVO04: Branch by Abstraction seam bypass.
        _check_evo04(
            parsed_files,
            imports_cache,
            migrations,
            repo,
            diff_scope,
            add_finding,
        )

        # EVO05: Always manifest-wide sunset & wired rollback check across prod files.
        has_active_rollback = any(
            m.get('phase') in ('expand', 'migrate', 'divert')
            and isinstance(m.get('rollback_switch'), str)
            and m.get('rollback_switch', '').strip()
            for m in migrations
        )
        prod_parsed_files: dict[str, ParsedFile] = {}
        if has_active_rollback:
            for py_path, rel in repo_py_paths:
                if _is_test_py_path(rel):
                    continue
                if rel in parsed_files:
                    prod_parsed_files[rel] = parsed_files[rel]
                else:
                    prod_parsed_files[rel] = _parse_python_file(py_path, rel)
        _check_evo05(
            migrations, today, config_rel, prod_parsed_files, add_finding
        )

        # EVO06: Always manifest-wide Strangler Fig parity proof check.
        _check_evo06(migrations, repo, config_rel, add_finding)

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
    """Runs the migration boundary CLI and prints the audit report.

    Args:
        argv: Optional. The sequence of CLI argument strings to parse.
            Defaults to `None`, which reads from `sys.argv[1:]`.

    Returns:
        The process exit code: `0` if all checks pass, `1` if any error-level
        finding is reported, or `2` if a fatal CLI or schema error occurs.

    Raises:
        SystemExit: If argument parsing fails or `--help` is requested.
    """
    parser = _build_parser()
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
