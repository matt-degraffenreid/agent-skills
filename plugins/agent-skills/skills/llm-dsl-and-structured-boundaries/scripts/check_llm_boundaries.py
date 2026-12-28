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
"""Audits LLM boundary manifests, prompt templates, and Python code against DSL rules.

Inspects LLM boundary manifests (`llm_boundaries.json`), prompt template files,
and Python repositories against six rules (`DSL01`-`DSL06`):

  - DSL01: Loose LLM tool or function JSON schema (`additionalProperties`,
    `required`, or `types`).
  - DSL02: Unsafe execution, regex scraping, or unvalidated `json.loads` on LLM
    output.
  - DSL03: Missing or escaping in-repo deterministic output validator on a
    prompt boundary.
  - DSL04: Unpinned prompt version, missing or empty eval fixture, or invalid
    template path.
  - DSL05: Terse or missing tool or parameter descriptions, or unenumerated
    mode flags.
  - DSL06: Domain branching logic or executable code or SQL leaking into prompt
    prose.

Typical usage:

    python3 -B scripts/check_llm_boundaries.py --repo . --strict --json
    python3 -B scripts/check_llm_boundaries.py --repo . --diff-only --strict
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
from collections.abc import Iterable, Sequence
import dataclasses
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "check_llm_boundaries"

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

VALID_JSON_TYPES: frozenset[str] = frozenset({
    "string",
    "integer",
    "number",
    "boolean",
    "array",
    "object",
    "null",
})

DISCRIMINATOR_PARAM_NAMES: frozenset[str] = frozenset({
    "mode",
    "action",
    "operation",
    "op",
    "kind",
    "type",
    "command",
    "task",
    "format",
    "strategy",
})

LLM_OUTPUT_VAR_NAMES: frozenset[str] = frozenset({
    "llm_output",
    "model_output",
    "completion",
    "llm_response",
    "llm_text",
    "raw_completion",
    "model_response",
    "model_text",
    "ai_output",
    "ai_response",
    "raw_llm_output",
    "chat_completion",
    "generation",
})

LLM_CALL_SIMPLE_NAMES: frozenset[str] = frozenset({
    "complete",
    "generate",
    "generate_content",
    "chat",
    "ask_llm",
    "call_llm",
    "invoke_llm",
    "run_llm",
    "query_llm",
    "prompt_llm",
    "chat_complete",
    "create_completion",
    "create_chat_completion",
    "generate_text",
})

LLM_CALL_SUFFIX_PAIRS: frozenset[tuple[str, str]] = frozenset({
    ("responses", "create"),
    ("messages", "create"),
    ("completions", "create"),
    ("models", "generate_content"),
    ("models", "generate"),
    ("chat", "complete"),
    ("llm", "invoke"),
    ("model", "invoke"),
    ("llm", "generate"),
    ("model", "generate"),
    ("llm", "complete"),
    ("model", "complete"),
})

STRING_PROPAGATION_METHODS: frozenset[str] = frozenset({
    "strip",
    "lstrip",
    "rstrip",
    "lower",
    "upper",
    "casefold",
    "replace",
    "removeprefix",
    "removesuffix",
    "split",
    "splitlines",
    "partition",
    "rpartition",
    "expandtabs",
    "decode",
    "encode",
    "get",
    "pop",
})

STRING_CLEANER_PREFIXES: tuple[str, ...] = (
    "strip_",
    "clean_",
    "trim_",
    "sanitize_",
    "extract_",
    "unwrap_",
    "normalize_",
    "unfence_",
)

PROMPT_STR_WRAPPER_METHODS: frozenset[str] = frozenset({
    "strip",
    "lstrip",
    "rstrip",
    "format",
    "format_map",
    "replace",
    "removeprefix",
    "removesuffix",
    "lower",
    "upper",
})

REGEX_SCRAPE_METHODS: frozenset[str] = frozenset({
    "search",
    "match",
    "findall",
    "finditer",
    "fullmatch",
})

SUBPROCESS_CALL_NAMES: frozenset[str] = frozenset({
    "run",
    "Popen",
    "call",
    "check_call",
    "check_output",
})

VALIDATOR_EXACT_NAMES: frozenset[str] = frozenset({
    "model_validate",
    "model_validate_json",
    "parse_obj",
    "parse_raw",
    "from_dict",
    "from_json",
    "check_schema",
    "typeadapter",
    "compile_dsl",
    "compile_grammar",
})

NON_VALIDATOR_PARSE_NAMES: frozenset[str] = frozenset({
    "parse_args",
    "parse_known_args",
    "parse_intermixed_args",
    "parse_known_intermixed_args",
    "parse_qs",
    "parse_qsl",
})

MIN_DESCRIPTION_CHARS = 12
MIN_DESCRIPTION_WORDS = 3
BUSINESS_RULE_LINE_THRESHOLD = 4

_SEMVER_RE = re.compile(r"^v?\d+\.\d+\.\d+$")
_DIFF_FILE_RE = re.compile(r"^\+\+\+ b/(.+?)\t?$")
_DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_RENAME_TO_PREFIX = "rename to "

_ALLOW_PROMPT_RULES_RE = re.compile(
    r"#\s*dsl:\s*allow-prompt-rules\s*--\s*\S"
)
_BUSINESS_RULE_LINE_RE = re.compile(
    r"(?i)(?:\bif\b.*\bthen\b"
    r"|\belse\s+if\b"
    r"|\botherwise\b"
    r"|\bwhen\b.*\b(?:apply|charge|deduct|calculate|multiply|divide|route|reject)\b"
    r"|\b(?:tax|discount|fee|rate|price|score|penalty)\s*(?:is|[=<>]=?)\s*\d)"
)
_EMBEDDED_DEF_RE = re.compile(
    r"(?m)^\s*(?:async\s+)?def\s+[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)"
    r"\s*(?:->\s*[^:\n]+)?\s*:"
)
_SQL_COL_ITEM = (
    r"(?:\*|(?:DISTINCT\s+)?(?:[A-Za-z_][A-Za-z0-9_.*]*|\w+\([^)]*\))"
    r"(?:\s+AS\s+[A-Za-z_][A-Za-z0-9_]*)?)"
)
_SQL_PREDICATE_LHS = r"(?:NOT\s+)?(?:[A-Za-z_][A-Za-z0-9_.]*|\w+\([^)]*\))"
_SQL_SCALAR_LIT = r"(?:\d+(?:\.\d+)?|'[^']*'|\"[^\"]*\"|%s|\?|:[A-Za-z_]\w*|\$\d+)"
_SQL_PREDICATE_OP = (
    r"(?:=|!=|<>|<=|>=|<|>"
    r"|\bIS\s+(?:NOT\s+)?(?:NULL|TRUE|FALSE|UNKNOWN)\b"
    r"|(?:\bNOT\s+)?\bIN\s*\("
    r"|(?:\bNOT\s+)?\bI?LIKE\s+"
    + _SQL_SCALAR_LIT
    + r"|(?:\bNOT\s+)?\bBETWEEN\s+"
    + _SQL_SCALAR_LIT
    + r"\s+AND\b)"
)
_EMBEDDED_SQL_RE = re.compile(
    r"(?i)\bSELECT\s+"
    + _SQL_COL_ITEM
    + r"(?:\s*,\s*"
    + _SQL_COL_ITEM
    + r")*\s+FROM\s+[A-Za-z_][A-Za-z0-9_.]*"
    r"(?:\s+(?:AS\s+)?[A-Za-z_][A-Za-z0-9_]*)?"
    r"(?:\s+(?:(?:INNER|LEFT|RIGHT|FULL|CROSS)\s+)?JOIN\s+\S+"
    r"(?:\s+(?:AS\s+)?\w+)?\s+ON\s+[^\n;]+)*"
    r"\s+WHERE\s+"
    + _SQL_PREDICATE_LHS
    + r"\s*"
    + _SQL_PREDICATE_OP
)


class BoundaryUsageError(Exception):
    """Represents a structured CLI, config, git, or parse error with exit code 2.

    Attributes:
        code: The machine-readable error identifier.
        message: The human-readable description of the failure.
        instruction: The actionable remediation step for the caller.
    """

    def __init__(self, code: str, message: str, instruction: str) -> None:
        """Creates a structured usage error with remediation guidance.

        Args:
            code: The machine-readable error identifier.
            message: The human-readable description of the failure.
            instruction: The actionable remediation step for the caller.
        """
        super().__init__(message)
        self.code = code
        self.message = message
        self.instruction = instruction


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic LLM boundary finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `DSL01` through `DSL06`.
        wall: The boundary category associated with the rule.
        path: The repo-relative file path and optional line location.
        message: The description of the detected boundary violation.
        instruction: The actionable remediation guidance for the finding.
    """

    severity: str
    code: str
    wall: str
    path: str
    message: str
    instruction: str

    def to_dict(self) -> dict[str, str]:
        """Converts the finding into the shared CLI JSON report dictionary.

        Returns:
            A dictionary mapping each finding attribute name to its string
            value.
        """
        return dataclasses.asdict(self)


def _make_finding(
    severity: str,
    code: str,
    wall: str,
    path: str,
    message: str,
    instruction: str,
    *,
    strict: bool,
) -> Finding:
    """Builds a Finding promoting WARNING to ERROR when `--strict` is active."""
    eff_sev = "ERROR" if (strict and severity == "WARNING") else severity
    return Finding(
        severity=eff_sev,
        code=code,
        wall=wall,
        path=path,
        message=message,
        instruction=instruction,
    )


def _emit_exit2(
    code: str,
    message: str,
    instruction: str,
    *,
    as_json: bool,
) -> int:
    """Writes a structured JSON or stderr exit-2 error payload."""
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
        sys.stderr.write(f"Action: {instruction}\n")
    return 2


class JsonAwareArgumentParser(argparse.ArgumentParser):
    """Parses CLI arguments and emits structured JSON errors when `--json` is set."""

    def __init__(
        self, *args: Any, raw_argv: Sequence[str] = (), **kwargs: Any
    ) -> None:
        """Creates an argument parser aware of the `--json` output flag.

        Args:
            *args: The positional arguments forwarded to
                `argparse.ArgumentParser`.
            raw_argv: Optional. The raw CLI argument sequence inspected for
                `--json` before full parsing completes. Defaults to an empty
                tuple.
            **kwargs: The keyword arguments forwarded to
                `argparse.ArgumentParser`.
        """
        super().__init__(*args, **kwargs)
        self._raw_argv = tuple(raw_argv)

    def error(self, message: str) -> NoReturn:
        """Emits a structured CLI usage error and exits with status code 2.

        Args:
            message: The argument parsing error message.

        Raises:
            SystemExit: Always raised with status code 2 after writing the
                error payload.
        """
        _emit_exit2(
            "CLI_USAGE_ERROR",
            message,
            "Run with `--help` to inspect valid flags and arguments.",
            as_json="--json" in self._raw_argv,
        )
        raise SystemExit(2)


def _normalize_posix(value: str) -> str:
    """Normalizes path/glob separators and strips leading `./` or `/`."""
    norm = value.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def _compile_glob(pattern: str) -> re.Pattern[str]:
    """Compiles a portable POSIX glob supporting recursive `**` on Python 3.11+."""
    norm = _normalize_posix(pattern)
    parts: list[str] = ["^"]
    idx = 0
    length = len(norm)
    while idx < length:
        if norm[idx : idx + 4] == "/**/":
            parts.append("/(?:[^/]+/)*")
            idx += 4
        elif norm[idx : idx + 3] == "/**" and idx + 3 == length:
            parts.append("(?:/.*)")
            idx += 3
        elif norm[idx : idx + 3] == "**/":
            parts.append("(?:[^/]+/)*")
            idx += 3
        elif norm[idx : idx + 2] == "**":
            parts.append(".*")
            idx += 2
        elif norm[idx] == "*":
            parts.append("[^/]*")
            idx += 1
        elif norm[idx] == "?":
            parts.append("[^/]")
            idx += 1
        else:
            parts.append(re.escape(norm[idx]))
            idx += 1
    parts.append("$")
    return re.compile("".join(parts))


def _matches_any_glob(rel_posix_path: str, patterns: Sequence[str]) -> bool:
    """Returns True if `rel_posix_path` matches any glob in `patterns`."""
    norm_path = _normalize_posix(rel_posix_path)
    return any(bool(_compile_glob(pat).match(norm_path)) for pat in patterns)


def _in_skip_dir(rel_posix_path: str) -> bool:
    """Returns True when any parent directory segment belongs to `SKIP_DIRS`."""
    return any(part in SKIP_DIRS for part in Path(rel_posix_path).parts[:-1])


def _is_clear_description(value: Any) -> bool:
    """Returns True when description has >= 12 chars and >= 3 alphanumeric words."""
    if not isinstance(value, str):
        return False
    cleaned = value.strip()
    if len(cleaned) < MIN_DESCRIPTION_CHARS:
        return False
    words = [tok for tok in cleaned.split() if any(ch.isalnum() for ch in tok)]
    return len(words) >= MIN_DESCRIPTION_WORDS


def _reject_nonfinite_json(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (`NaN`, `Infinity`, `-Infinity`)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _run_git(repo: Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Executes a read-only git command inside `repo` with quotepath disabled."""
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=false", *args],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def _parse_unified_zero_diff(diff_text: str) -> tuple[dict[str, set[int]], set[str]]:
    """Extracts changed 1-based line numbers and renamed destination paths."""
    changed: dict[str, set[int]] = {}
    renamed: set[str] = set()
    current_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith(_RENAME_TO_PREFIX):
            dest = line[len(_RENAME_TO_PREFIX) :].rstrip("\t")
            if dest:
                renamed.add(dest)
            continue
        if line.startswith("+++ "):
            match = _DIFF_FILE_RE.match(line)
            current_file = match.group(1) if match else None
            if current_file is not None:
                changed.setdefault(current_file, set())
            continue
        if current_file is None:
            continue
        hunk = _DIFF_HUNK_RE.match(line)
        if not hunk:
            continue
        new_start = int(hunk.group(1))
        new_count = int(hunk.group(2)) if hunk.group(2) is not None else 1
        lines = changed.setdefault(current_file, set())
        if new_count == 0:
            lines.add(max(1, new_start))
        else:
            lines.update(range(new_start, new_start + new_count))
    return changed, renamed


def _all_line_numbers(file_path: Path) -> set[int]:
    """Returns 1..N line numbers for an existing text file (at least {1})."""
    try:
        line_count = len(
            file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        )
    except OSError:
        return {1}
    return set(range(1, max(1, line_count) + 1))


def _resolve_git_root(repo: Path) -> Path:
    """Verifies `repo` is inside a git work tree and returns its root path."""
    inside = _run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        raise BoundaryUsageError(
            "NOT_A_GIT_REPO",
            "`--diff-only` requires a git working tree.",
            "Run inside a git repository or pass `--changed-files <csv>` explicitly.",
        )
    top_proc = _run_git(repo, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0:
        raise BoundaryUsageError(
            "GIT_TOPLEVEL_ERROR",
            "Failed to resolve git repository top-level directory.",
            "Verify git repository integrity or pass `--changed-files <csv>`.",
        )
    return Path(top_proc.stdout.strip()).resolve()


def _fetch_git_diff_outputs(repo: Path, base_ref: str) -> list[str]:
    """Returns unified=0 git diff texts (with rename detection), handling 0-commit repos."""
    ref_check = _run_git(
        repo, ["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"]
    )
    if ref_check.returncode == 0:
        proc = _run_git(
            repo,
            ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0", base_ref],
        )
        if proc.returncode != 0:
            raise BoundaryUsageError(
                "GIT_DIFF_FAILED",
                proc.stderr.strip() or f"git diff against {base_ref!r} failed.",
                "Verify `--base-ref` points to a valid commit or ref.",
            )
        return [proc.stdout]

    if base_ref != "HEAD":
        raise BoundaryUsageError(
            "INVALID_BASE_REF",
            f"Git base ref {base_ref!r} does not resolve to a valid commit.",
            "Pass an existing git ref to `--base-ref` (e.g., `HEAD` or `main`).",
        )

    commits_check = _run_git(repo, ["rev-list", "-n", "1", "--all"])
    if commits_check.returncode == 0 and commits_check.stdout.strip():
        raise BoundaryUsageError(
            "INVALID_BASE_REF",
            "Git `HEAD` does not resolve to a commit in this repository.",
            "Pass a valid commit ref to `--base-ref` or commit staged work.",
        )

    outputs: list[str] = []
    for extra in (["--cached"], []):
        proc = _run_git(
            repo,
            ["diff", "-M", "--no-color", "--no-ext-diff", *extra, "--unified=0"],
        )
        if proc.returncode == 0:
            outputs.append(proc.stdout)
    return outputs


def _map_git_path_to_repo(
    git_root: Path,
    repo_resolved: Path,
    git_rel_str: str,
) -> tuple[str, Path] | None:
    """Maps a git-root-relative path to a repo-relative POSIX path with symlink guard."""
    candidate = git_root / git_rel_str
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if not resolved.is_file() or not resolved.is_relative_to(repo_resolved):
        return None
    try:
        rel_to_repo = candidate.resolve(strict=False).relative_to(repo_resolved)
    except ValueError:
        return None
    return rel_to_repo.as_posix(), resolved


def _add_full_git_paths(
    git_root: Path,
    repo_resolved: Path,
    git_paths: Iterable[str],
    repo_changed: dict[str, set[int]],
) -> None:
    """Marks all lines of each existing repo-scoped git path as changed."""
    for git_rel in git_paths:
        if not git_rel:
            continue
        mapped = _map_git_path_to_repo(git_root, repo_resolved, git_rel)
        if mapped is not None:
            repo_changed.setdefault(mapped[0], set()).update(
                _all_line_numbers(mapped[1])
            )


def _collect_git_diff_lines(repo: Path, base_ref: str) -> dict[str, set[int]]:
    """Collects changed lines from tracked git diff, renames, and untracked files."""
    git_root = _resolve_git_root(repo)
    repo_resolved = repo.resolve()

    git_changed: dict[str, set[int]] = {}
    git_renamed: set[str] = set()
    for diff_text in _fetch_git_diff_outputs(repo, base_ref):
        parsed_lines, parsed_renamed = _parse_unified_zero_diff(diff_text)
        git_renamed.update(parsed_renamed)
        for rel_git, lines in parsed_lines.items():
            git_changed.setdefault(rel_git, set()).update(lines)

    untracked_proc = _run_git(
        repo,
        ["ls-files", "--others", "--exclude-standard", "--full-name", "--", "."],
    )
    if untracked_proc.returncode != 0:
        raise BoundaryUsageError(
            "GIT_LS_FILES_FAILED",
            untracked_proc.stderr.strip() or "Failed to list untracked files.",
            "Verify git repository state or pass `--changed-files <csv>`.",
        )

    repo_changed: dict[str, set[int]] = {}
    for git_rel, lines in git_changed.items():
        mapped = _map_git_path_to_repo(git_root, repo_resolved, git_rel)
        if mapped is not None:
            repo_changed.setdefault(mapped[0], set()).update(lines or {1})

    _add_full_git_paths(git_root, repo_resolved, git_renamed, repo_changed)
    _add_full_git_paths(
        git_root,
        repo_resolved,
        (raw.rstrip("\r\n") for raw in untracked_proc.stdout.splitlines()),
        repo_changed,
    )
    return repo_changed


def _collect_explicit_changed_files(
    repo: Path,
    changed_files_csv: str,
) -> dict[str, set[int]]:
    """Normalizes `--changed-files` CSV entries to repo-relative line sets (fail-closed)."""
    tokens = [raw.strip() for raw in changed_files_csv.split(",") if raw.strip()]
    if not tokens:
        raise BoundaryUsageError(
            "INVALID_CHANGED_FILES",
            "`--changed-files` must specify at least one non-empty file path.",
            "Provide one or more comma-separated repo-relative paths, or omit `--changed-files`.",
        )

    repo_resolved = repo.resolve()
    result: dict[str, set[int]] = {}
    for token in tokens:
        candidate = Path(token)
        raw_full = candidate if candidate.is_absolute() else (repo_resolved / candidate)
        try:
            full_path = raw_full.resolve(strict=True)
        except OSError as err:
            non_strict = raw_full.resolve(strict=False)
            if not non_strict.is_relative_to(repo_resolved):
                raise BoundaryUsageError(
                    "CHANGED_FILE_OUTSIDE_REPO",
                    f"Changed file {token!r} resolves outside `--repo`.",
                    "Provide repo-relative paths strictly inside `--repo` to `--changed-files`.",
                ) from err
            raise BoundaryUsageError(
                "CHANGED_FILE_NOT_FOUND",
                f"Changed file {token!r} does not exist inside `--repo`.",
                "Verify every path passed to `--changed-files` exists as a regular file.",
            ) from err
        if not full_path.is_relative_to(repo_resolved):
            raise BoundaryUsageError(
                "CHANGED_FILE_OUTSIDE_REPO",
                f"Changed file {token!r} resolves outside `--repo`.",
                "Provide repo-relative paths strictly inside `--repo` to `--changed-files`.",
            )
        if not full_path.is_file():
            raise BoundaryUsageError(
                "CHANGED_FILE_NOT_FOUND",
                f"Changed file {token!r} is not a regular file.",
                "Pass file paths (not directories) to `--changed-files`.",
            )
        rel_repo = full_path.relative_to(repo_resolved).as_posix()
        result[rel_repo] = _all_line_numbers(full_path)
    return result


def _resolve_diff_line_map(
    repo: Path,
    *,
    diff_only: bool,
    base_ref: str,
    changed_files_csv: str | None,
) -> dict[str, set[int]] | None:
    """Computes the optional per-file changed line map for diff-scoped audits."""
    if changed_files_csv is not None:
        return _collect_explicit_changed_files(repo, changed_files_csv)
    if diff_only:
        return _collect_git_diff_lines(repo, base_ref)
    return None


def _resolve_manifest_path(repo: Path, explicit_manifest: str | None) -> Path | None:
    """Resolves explicit or auto-discovered `<repo>/llm_boundaries.json` fail-closed."""
    repo_resolved = repo.resolve()
    if explicit_manifest is None:
        candidate = repo_resolved / "llm_boundaries.json"
        if not candidate.exists() and not candidate.is_symlink():
            return None
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError) as err:
            raise BoundaryUsageError(
                "MANIFEST_UNREADABLE",
                "Auto-discovered `llm_boundaries.json` is a broken or unreadable symlink.",
                "Replace `llm_boundaries.json` with a regular UTF-8 JSON file inside `--repo`.",
            ) from err
        if not resolved.is_relative_to(repo_resolved):
            raise BoundaryUsageError(
                "MANIFEST_OUTSIDE_REPO",
                "Auto-discovered `llm_boundaries.json` resolves outside `--repo`.",
                "Keep `llm_boundaries.json` strictly inside `--repo` without external symlinks.",
            )
        if not resolved.is_file():
            raise BoundaryUsageError(
                "MANIFEST_UNREADABLE",
                "Auto-discovered `llm_boundaries.json` is not a regular file.",
                "Replace `llm_boundaries.json` with a regular UTF-8 JSON file.",
            )
        return resolved

    mpath = Path(explicit_manifest)
    if mpath.is_absolute():
        cand = mpath
    else:
        repo_cand = repo_resolved / mpath
        if repo_cand.is_file():
            cand = repo_cand
        elif mpath.is_file():
            cand = mpath
        else:
            raise BoundaryUsageError(
                "MANIFEST_NOT_FOUND",
                f"Boundary manifest not found: {explicit_manifest}",
                "Create `llm_boundaries.json` or pass an existing file path to `--manifest`.",
            )

    try:
        resolved = cand.resolve(strict=True)
    except (OSError, RuntimeError) as err:
        raise BoundaryUsageError(
            "MANIFEST_NOT_FOUND",
            f"Boundary manifest not found or unreadable: {explicit_manifest}",
            "Pass an existing readable JSON file path to `--manifest`.",
        ) from err
    if not resolved.is_file():
        raise BoundaryUsageError(
            "MANIFEST_NOT_FOUND",
            f"Boundary manifest is not a regular file: {explicit_manifest}",
            "Pass a regular JSON file path (not a directory) to `--manifest`.",
        )
    return resolved


def _validate_schema_containers_iteratively(
    root_params: dict[str, Any],
    tool_label: str,
) -> None:
    """Validates structural container types inside a tool JSON Schema iteratively."""
    stack: list[tuple[Any, str]] = [(root_params, f"{tool_label}.parameters")]
    while stack:
        cur, cur_path = stack.pop()
        if not isinstance(cur, dict):
            raise BoundaryUsageError(
                "MANIFEST_INVALID_SCHEMA",
                f"Schema node at `{cur_path}` must be a JSON object.",
                "Ensure every JSON Schema definition in `parameters` is a JSON object.",
            )
        if "properties" in cur and cur["properties"] is not None:
            props = cur["properties"]
            if not isinstance(props, dict):
                raise BoundaryUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`{cur_path}.properties` must be a JSON object mapping names to schemas.",
                    "Define `properties` as a JSON object of `{name: {type: ...}}` entries.",
                )
            for key, sub in reversed(list(props.items())):
                if not isinstance(sub, dict):
                    raise BoundaryUsageError(
                        "MANIFEST_INVALID_SCHEMA",
                        f"Property schema `{cur_path}.properties.{key}` must be a JSON object.",
                        "Represent each property schema as a JSON object with explicit `type`.",
                    )
                stack.append((sub, f"{cur_path}.properties.{key}"))
        if "items" in cur and cur["items"] is not None:
            items = cur["items"]
            if not isinstance(items, dict):
                raise BoundaryUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`{cur_path}.items` must be a JSON object schema.",
                    "Define array `items` as a JSON Schema object describing each element.",
                )
            stack.append((items, f"{cur_path}.items"))
        for defs_key in ("$defs", "definitions"):
            if defs_key in cur and cur[defs_key] is not None:
                defs_map = cur[defs_key]
                if not isinstance(defs_map, dict):
                    raise BoundaryUsageError(
                        "MANIFEST_INVALID_SCHEMA",
                        f"`{cur_path}.{defs_key}` must be a JSON object mapping names to schemas.",
                        f"Define `{defs_key}` as a JSON object of reusable sub-schema objects.",
                    )
                for def_name, sub_def in reversed(list(defs_map.items())):
                    if not isinstance(sub_def, dict):
                        raise BoundaryUsageError(
                            "MANIFEST_INVALID_SCHEMA",
                            f"Sub-schema `{cur_path}.{defs_key}.{def_name}` must be a JSON object.",
                            f"Represent each entry in `{defs_key}` as a JSON Schema object.",
                        )
                    stack.append((sub_def, f"{cur_path}.{defs_key}.{def_name}"))
        for comb_key in ("anyOf", "oneOf", "allOf"):
            if comb_key in cur and cur[comb_key] is not None:
                branches = cur[comb_key]
                if not isinstance(branches, list) or not all(
                    isinstance(b, dict) for b in branches
                ):
                    raise BoundaryUsageError(
                        "MANIFEST_INVALID_SCHEMA",
                        f"`{cur_path}.{comb_key}` must be a JSON array of schema objects.",
                        f"Set `{comb_key}` to a list of valid JSON Schema objects.",
                    )
                for b_idx in range(len(branches) - 1, -1, -1):
                    stack.append((branches[b_idx], f"{cur_path}.{comb_key}[{b_idx}]"))


def _validate_manifest_structure(data: dict[str, Any]) -> None:
    """Validates top-level and nested container types in `llm_boundaries.json`."""
    for list_key in ("prompts", "tools"):
        if list_key in data:
            val = data[list_key]
            if not isinstance(val, list) or not all(isinstance(x, dict) for x in val):
                raise BoundaryUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`{list_key}` must be a JSON array of objects.",
                    f"Set `{list_key}` to a JSON array of object definitions in `llm_boundaries.json`.",
                )

    if "exempt_paths" in data:
        exempt = data["exempt_paths"]
        if not isinstance(exempt, list) or not all(isinstance(x, str) for x in exempt):
            raise BoundaryUsageError(
                "MANIFEST_INVALID_SCHEMA",
                "`exempt_paths` must be a JSON array of glob strings.",
                "Set `exempt_paths` to a list of repo-relative POSIX path globs.",
            )

    for idx, tool in enumerate(data.get("tools", [])):
        if "parameters" in tool and tool["parameters"] is not None:
            params = tool["parameters"]
            tlabel = str(tool.get("name") or f"tools[{idx}]")
            if not isinstance(params, dict):
                raise BoundaryUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"Tool `{tlabel}` `parameters` must be a JSON Schema object.",
                    "Define `parameters` as a JSON object with `type: 'object'`, `properties`, `required`, and `additionalProperties: false`.",
                )
            _validate_schema_containers_iteratively(params, tlabel)


def _load_manifest(
    repo: Path,
    explicit_manifest: str | None,
) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """Loads explicit or auto-discovered `llm_boundaries.json`.

    Returns `(data, display_path, repo_relative_path_or_none)`.
    """
    resolved = _resolve_manifest_path(repo, explicit_manifest)
    if resolved is None:
        return None, None, None

    try:
        raw_text = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise BoundaryUsageError(
            "MANIFEST_UNREADABLE",
            f"Unable to read boundary manifest {resolved.name}: {err}",
            "Ensure `llm_boundaries.json` is readable UTF-8 text.",
        ) from err

    try:
        data = json.loads(raw_text, parse_constant=_reject_nonfinite_json)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise BoundaryUsageError(
            "MANIFEST_INVALID_JSON",
            f"Malformed JSON in boundary manifest {resolved.name}: {err}",
            "Fix JSON syntax errors or non-standard constants (`NaN`/`Infinity`) and re-run.",
        ) from err

    if not isinstance(data, dict):
        raise BoundaryUsageError(
            "MANIFEST_INVALID_SCHEMA",
            "Boundary manifest root must be a JSON object.",
            "Wrap `prompts`, `tools`, and optional `exempt_paths` inside a JSON object `{...}`.",
        )

    _validate_manifest_structure(data)
    repo_resolved = repo.resolve()
    try:
        rel_repo = resolved.relative_to(repo_resolved).as_posix()
        return data, rel_repo, rel_repo
    except ValueError:
        return data, resolved.name, None


def _resolve_repo_file(repo: Path, raw_rel: str) -> tuple[Path | None, str | None]:
    """Resolves a manifest-referenced file strictly inside `repo`.

    Rejects absolute paths, `..` traversal segments, and external symlinks.
    Returns `(resolved_path, None)` on success, or `(None, 'escapes_repo' | 'missing')`.
    """
    cleaned = raw_rel.strip().replace("\\", "/")
    if not cleaned:
        return None, "missing"
    rel_obj = Path(cleaned)
    if rel_obj.is_absolute() or ".." in rel_obj.parts:
        return None, "escapes_repo"
    repo_resolved = repo.resolve()
    candidate = repo_resolved / rel_obj
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        non_strict = candidate.resolve(strict=False)
        if not non_strict.is_relative_to(repo_resolved):
            return None, "escapes_repo"
        return None, "missing"
    if not resolved.is_relative_to(repo_resolved):
        return None, "escapes_repo"
    if not resolved.is_file():
        return None, "missing"
    return resolved, None


def _parse_schema_types(node: dict[str, Any]) -> tuple[list[str], bool]:
    """Parses a JSON Schema `type` field into `(types, is_valid)`."""
    if "type" not in node:
        return [], True
    raw = node["type"]
    if isinstance(raw, str):
        return ([raw], True) if raw in VALID_JSON_TYPES else ([], False)
    if isinstance(raw, list) and raw and all(
        isinstance(t, str) and t in VALID_JSON_TYPES for t in raw
    ):
        return list(raw), True
    return [], False


def _has_combinator_branches(node: dict[str, Any]) -> bool:
    """Returns True when schema specifies a non-empty `anyOf`/`oneOf`/`allOf` list."""
    return any(
        isinstance(node.get(key), list) and bool(node[key])
        for key in ("anyOf", "oneOf", "allOf")
    )


def _check_dsl01_node(
    node: dict[str, Any],
    node_path: str,
    is_root_params: bool,
    manifest_display: str,
    *,
    strict: bool,
) -> tuple[list[Finding], list[tuple[dict[str, Any], str]]]:
    """Audits one JSON Schema node for DSL01 and returns `(findings, child_nodes)`."""
    findings: list[Finding] = []
    children: list[tuple[dict[str, Any], str]] = []

    types, type_valid = _parse_schema_types(node)
    if not type_valid:
        findings.append(
            _make_finding(
                "ERROR",
                "DSL01",
                "W1-Contract",
                manifest_display,
                f"Schema node `{node_path}` declares invalid `type` ({node.get('type')!r}).",
                (
                    "Set `type` to a valid JSON Schema primitive (`string`, `integer`, "
                    "`number`, `boolean`, `array`, `object`, `null`) or valid union list."
                ),
                strict=strict,
            )
        )

    if "enum" in node:
        enum_val = node["enum"]
        if not isinstance(enum_val, list) or not enum_val:
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL01",
                    "W1-Contract",
                    manifest_display,
                    f"Schema node `{node_path}` declares an invalid or empty `enum`.",
                    "Provide a non-empty JSON array of concrete allowed values in `enum`.",
                    strict=strict,
                )
            )

    if "$ref" in node:
        ref_val = node["$ref"]
        if not isinstance(ref_val, str) or not ref_val.strip():
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL01",
                    "W1-Contract",
                    manifest_display,
                    f"Schema node `{node_path}` declares an invalid or empty `$ref`.",
                    "Set `$ref` to a valid non-empty JSON Pointer targeting a strict sub-schema.",
                    strict=strict,
                )
            )

    has_valid_enum = isinstance(node.get("enum"), list) and bool(node["enum"])
    has_const = "const" in node
    has_valid_ref = isinstance(node.get("$ref"), str) and bool(node["$ref"].strip())
    has_constraint = (
        bool(types)
        or has_valid_enum
        or has_const
        or has_valid_ref
        or _has_combinator_branches(node)
    )

    if is_root_params and type_valid and "object" not in types:
        findings.append(
            _make_finding(
                "ERROR",
                "DSL01",
                "W1-Contract",
                manifest_display,
                f"Tool schema `{node_path}` must explicitly declare `type: 'object'` (got {node.get('type')!r}).",
                "Set tool `parameters.type` to `'object'` with explicit `properties`, `required`, and `additionalProperties: false`.",
                strict=strict,
            )
        )
    elif not is_root_params and type_valid and not has_constraint:
        findings.append(
            _make_finding(
                "ERROR",
                "DSL01",
                "W1-Contract",
                manifest_display,
                f"Schema node `{node_path}` lacks an explicit valid `type`, `enum`, or `const`.",
                "Specify a concrete JSON Schema `type`, `enum`, or `const` constraint on every parameter and element schema.",
                strict=strict,
            )
        )

    is_object = is_root_params or "object" in types or "properties" in node
    if is_object:
        if node.get("additionalProperties") is not False:
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL01",
                    "W1-Contract",
                    manifest_display,
                    (
                        f"Object schema `{node_path}` must explicitly set "
                        "`additionalProperties: false` to block undeclared model keys."
                    ),
                    "Add `\"additionalProperties\": false` to every tool `parameters` and nested object schema.",
                    strict=strict,
                )
            )

        props = node.get("properties")
        if not isinstance(props, dict):
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL01",
                    "W1-Contract",
                    manifest_display,
                    f"Object schema `{node_path}` omits a `properties` mapping.",
                    "Declare explicit typed `properties` on every object schema rather than accepting unconstrained maps.",
                    strict=strict,
                )
            )
            props = None

        if "required" not in node:
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL01",
                    "W1-Contract",
                    manifest_display,
                    f"Object schema `{node_path}` omits an explicit `required` array.",
                    "Add an explicit `required` array listing required property keys (or `[]` if all properties are optional).",
                    strict=strict,
                )
            )
        else:
            req = node["required"]
            if not isinstance(req, list) or not all(
                isinstance(k, str) and bool(k.strip()) for k in req
            ):
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL01",
                        "W1-Contract",
                        manifest_display,
                        f"Object schema `{node_path}` has invalid `required` value ({req!r}).",
                        "Set `required` to a JSON array of non-empty property name strings.",
                        strict=strict,
                    )
                )
            elif props is not None:
                unknown = [k for k in req if k not in props]
                if unknown:
                    findings.append(
                        _make_finding(
                            "ERROR",
                            "DSL01",
                            "W1-Contract",
                            manifest_display,
                            (
                                f"Object schema `{node_path}` lists unknown keys in "
                                f"`required` absent from `properties`: {unknown!r}."
                            ),
                            "Align `required` strictly with keys defined in `properties`.",
                            strict=strict,
                        )
                    )

        if props is not None:
            for key, sub in reversed(list(props.items())):
                children.append((sub, f"{node_path}.properties.{key}"))

    is_array = "array" in types or "items" in node
    if is_array:
        items = node.get("items")
        if not isinstance(items, dict):
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL01",
                    "W1-Contract",
                    manifest_display,
                    f"Array schema `{node_path}` omits an `items` element schema.",
                    "Add a typed `items` schema object describing array elements.",
                    strict=strict,
                )
            )
        else:
            children.append((items, f"{node_path}.items"))

    for defs_key in ("$defs", "definitions"):
        defs_map = node.get(defs_key)
        if isinstance(defs_map, dict):
            for def_name, sub_def in reversed(list(defs_map.items())):
                if isinstance(sub_def, dict):
                    children.append((sub_def, f"{node_path}.{defs_key}.{def_name}"))

    for comb_key in ("anyOf", "oneOf", "allOf"):
        branches = node.get(comb_key)
        if isinstance(branches, list):
            for b_idx in range(len(branches) - 1, -1, -1):
                if isinstance(branches[b_idx], dict):
                    children.append((branches[b_idx], f"{node_path}.{comb_key}[{b_idx}]"))

    return findings, children


def _check_dsl01_tools(
    tools: Sequence[dict[str, Any]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates DSL01 iteratively across all manifest tool schemas."""
    findings: list[Finding] = []
    for idx, tool in enumerate(tools):
        raw_name = tool.get("name")
        tname = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else f"tools[{idx}]"
        if not isinstance(raw_name, str) or not raw_name.strip():
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL01",
                    "W1-Contract",
                    manifest_display,
                    f"Tool entry `tools[{idx}]` omits a non-empty `name`.",
                    "Assign a concise, unique verb-noun `name` string to every declared tool.",
                    strict=strict,
                )
            )

        params = tool.get("parameters")
        if params is None:
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL01",
                    "W1-Contract",
                    manifest_display,
                    f"Tool `{tname}` omits a `parameters` JSON Schema object.",
                    "Define `parameters` with `type: 'object'`, `additionalProperties: false`, `required`, and typed `properties`.",
                    strict=strict,
                )
            )
            continue

        stack: list[tuple[dict[str, Any], str, bool]] = [
            (params, f"{tname}.parameters", True)
        ]
        while stack:
            cur_node, cur_path, is_root = stack.pop()
            node_findings, children = _check_dsl01_node(
                cur_node, cur_path, is_root, manifest_display, strict=strict
            )
            findings.extend(node_findings)
            for child_node, child_path in children:
                stack.append((child_node, child_path, False))
    return findings


def _check_dsl05_tools(
    tools: Sequence[dict[str, Any]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates DSL05 tool/parameter descriptions and discriminator enum constraints."""
    findings: list[Finding] = []
    for idx, tool in enumerate(tools):
        raw_name = tool.get("name")
        tname = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else f"tools[{idx}]"

        if not _is_clear_description(tool.get("description")):
            findings.append(
                _make_finding(
                    "WARNING",
                    "DSL05",
                    "W1-Contract",
                    manifest_display,
                    (
                        f"Tool `{tname}` has a missing or terse `description` "
                        f"(requires >= {MIN_DESCRIPTION_CHARS} chars and >= {MIN_DESCRIPTION_WORDS} words)."
                    ),
                    "Write a clear multi-word `description` stating when and how the model should invoke this tool.",
                    strict=strict,
                )
            )

        params = tool.get("parameters")
        if not isinstance(params, dict):
            continue

        stack: list[tuple[dict[str, Any], str]] = [(params, f"{tname}.parameters")]
        while stack:
            cur_node, cur_path = stack.pop()
            props = cur_node.get("properties")
            if isinstance(props, dict):
                for prop_name, prop_schema in props.items():
                    if not isinstance(prop_schema, dict):
                        continue
                    prop_path = f"{cur_path}.properties.{prop_name}"
                    pdesc = prop_schema.get("description")
                    if not isinstance(pdesc, str) or not pdesc.strip():
                        findings.append(
                            _make_finding(
                                "WARNING",
                                "DSL05",
                                "W1-Contract",
                                manifest_display,
                                f"Parameter `{prop_path}` omits a non-empty `description`.",
                                f"Add a concise `description` explaining valid inputs and semantics for `{prop_name}`.",
                                strict=strict,
                            )
                        )

                    types, _ = _parse_schema_types(prop_schema)
                    has_enum = isinstance(prop_schema.get("enum"), list) and bool(
                        prop_schema["enum"]
                    )
                    has_const = "const" in prop_schema
                    if (
                        prop_name.strip().lower() in DISCRIMINATOR_PARAM_NAMES
                        and "string" in types
                        and not has_enum
                        and not has_const
                    ):
                        findings.append(
                            _make_finding(
                                "WARNING",
                                "DSL05",
                                "W1-Contract",
                                manifest_display,
                                (
                                    f"Discriminator parameter `{prop_path}` is typed as "
                                    "an unconstrained `string` without an explicit `enum`."
                                ),
                                (
                                    f"Add a non-empty `enum` array listing allowed values for `{prop_name}`, "
                                    "or split overloaded modes into single-purpose tools."
                                ),
                                strict=strict,
                            )
                        )

                for prop_name, prop_schema in reversed(list(props.items())):
                    if isinstance(prop_schema, dict):
                        stack.append((prop_schema, f"{cur_path}.properties.{prop_name}"))

            items = cur_node.get("items")
            if isinstance(items, dict):
                stack.append((items, f"{cur_path}.items"))
            for defs_key in ("$defs", "definitions"):
                defs_map = cur_node.get(defs_key)
                if isinstance(defs_map, dict):
                    for def_name, sub_def in reversed(list(defs_map.items())):
                        if isinstance(sub_def, dict):
                            stack.append((sub_def, f"{cur_path}.{defs_key}.{def_name}"))
            for comb_key in ("anyOf", "oneOf", "allOf"):
                branches = cur_node.get(comb_key)
                if isinstance(branches, list):
                    for b_idx in range(len(branches) - 1, -1, -1):
                        if isinstance(branches[b_idx], dict):
                            stack.append((branches[b_idx], f"{cur_path}.{comb_key}[{b_idx}]"))
    return findings


def _is_non_empty_eval_fixture(fixture_path: Path, rel_display: str) -> bool:
    """Validates `eval_fixture` readability, JSON validity (when `.json`), and non-emptiness."""
    try:
        raw_text = fixture_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise BoundaryUsageError(
            "SOURCE_UNREADABLE",
            f"Unable to read eval fixture `{rel_display}` as UTF-8: {err}",
            f"Ensure `{rel_display}` is a readable UTF-8 evaluation fixture.",
        ) from err

    if not raw_text.strip():
        return False

    if fixture_path.suffix.lower() == ".json":
        try:
            parsed = json.loads(raw_text, parse_constant=_reject_nonfinite_json)
        except (json.JSONDecodeError, ValueError, RecursionError) as err:
            raise BoundaryUsageError(
                "EVAL_FIXTURE_INVALID_JSON",
                f"Malformed JSON in eval fixture `{rel_display}`: {err}",
                f"Fix invalid JSON syntax or non-standard constants in `{rel_display}`.",
            ) from err
        if isinstance(parsed, list):
            return len(parsed) > 0
        if isinstance(parsed, dict):
            if not parsed:
                return False
            list_containers = [
                parsed[k]
                for k in ("cases", "examples", "tests", "evals")
                if isinstance(parsed.get(k), list)
            ]
            if list_containers:
                return any(len(items) > 0 for items in list_containers)
            return True
        return False

    return True


def _check_dsl03_and_dsl04_prompts(
    prompts: Sequence[dict[str, Any]],
    manifest_display: str,
    repo: Path,
    *,
    strict: bool,
) -> tuple[list[Finding], list[tuple[str, Path]]]:
    """Evaluates DSL03 and DSL04 across `prompts[]`, returning valid template paths."""
    findings: list[Finding] = []
    valid_templates: list[tuple[str, Path]] = []
    repo_resolved = repo.resolve()

    for idx, prompt in enumerate(prompts):
        raw_id = prompt.get("id")
        pid = raw_id.strip() if isinstance(raw_id, str) and raw_id.strip() else f"prompts[{idx}]"
        output_mode = str(prompt.get("output_mode", "")).strip().lower()

        # DSL03: deterministic output_validator bound to an existing in-repo file
        validator = prompt.get("output_validator")
        if not isinstance(validator, str) or not validator.strip():
            mode_note = " while declaring `output_mode: 'free_text'`" if output_mode == "free_text" else ""
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL03",
                    "W1-Contract",
                    manifest_display,
                    f"Prompt `{pid}` omits `output_validator`{mode_note}.",
                    "Bind `output_validator` to an existing repo-local deterministic schema, grammar, or AST validator file.",
                    strict=strict,
                )
            )
        else:
            _, err_kind = _resolve_repo_file(repo, validator)
            if err_kind == "escapes_repo":
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL03",
                        "W1-Contract",
                        manifest_display,
                        f"Prompt `{pid}` `output_validator` ({validator!r}) escapes the repository boundary.",
                        "Point `output_validator` to a regular file strictly inside the repository without `..` or external symlinks.",
                        strict=strict,
                    )
                )
            elif err_kind == "missing":
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL03",
                        "W1-Contract",
                        manifest_display,
                        f"Prompt `{pid}` `output_validator` ({validator!r}) does not exist inside the repository.",
                        "Create the deterministic validator module or fix the `output_validator` path in `llm_boundaries.json`.",
                        strict=strict,
                    )
                )

        # DSL04 (1): pinned SemVer version
        version = prompt.get("version")
        if not isinstance(version, str) or not _SEMVER_RE.match(version.strip()):
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL04",
                    "W5-AgentHarness",
                    manifest_display,
                    (
                        f"Prompt `{pid}` lacks a pinned semantic `version` "
                        f"(`X.Y.Z` or `vX.Y.Z`, got {version!r})."
                    ),
                    "Pin `version` to an explicit SemVer string such as `1.0.0` or `v1.0.0` instead of unpinned tags.",
                    strict=strict,
                )
            )

        # DSL04 (2): non-empty in-repo eval_fixture
        fixture = prompt.get("eval_fixture")
        if not isinstance(fixture, str) or not fixture.strip():
            findings.append(
                _make_finding(
                    "ERROR",
                    "DSL04",
                    "W5-AgentHarness",
                    manifest_display,
                    f"Prompt `{pid}` omits an `eval_fixture` evaluation suite.",
                    "Link `eval_fixture` to a non-empty in-repo evaluation dataset testing expected outputs and edge cases.",
                    strict=strict,
                )
            )
        else:
            resolved_fix, fix_err = _resolve_repo_file(repo, fixture)
            if fix_err == "escapes_repo":
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL04",
                        "W5-AgentHarness",
                        manifest_display,
                        f"Prompt `{pid}` `eval_fixture` ({fixture!r}) escapes the repository boundary.",
                        "Store `eval_fixture` inside the repository without `..` traversal or external symlinks.",
                        strict=strict,
                    )
                )
            elif fix_err == "missing" or resolved_fix is None:
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL04",
                        "W5-AgentHarness",
                        manifest_display,
                        f"Prompt `{pid}` `eval_fixture` ({fixture!r}) does not exist inside the repository.",
                        "Create the evaluation fixture file and populate it with representative prompt regression cases.",
                        strict=strict,
                    )
                )
            else:
                rel_fix = resolved_fix.relative_to(repo_resolved).as_posix()
                if not _is_non_empty_eval_fixture(resolved_fix, rel_fix):
                    findings.append(
                        _make_finding(
                            "ERROR",
                            "DSL04",
                            "W5-AgentHarness",
                            manifest_display,
                            f"Prompt `{pid}` `eval_fixture` (`{rel_fix}`) is empty.",
                            f"Populate `{rel_fix}` with at least one concrete input/expected evaluation case.",
                            strict=strict,
                        )
                    )

        # DSL04 (3): optional template_path must exist inside repo when specified
        if "template_path" in prompt and prompt["template_path"] is not None:
            tmpl = prompt["template_path"]
            if not isinstance(tmpl, str) or not tmpl.strip():
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL04",
                        "W5-AgentHarness",
                        manifest_display,
                        f"Prompt `{pid}` specifies an empty or non-string `template_path` ({tmpl!r}).",
                        "Set `template_path` to an existing repo-relative prompt template file or omit it for inline prompts.",
                        strict=strict,
                    )
                )
            else:
                resolved_tmpl, tmpl_err = _resolve_repo_file(repo, tmpl)
                if tmpl_err == "escapes_repo":
                    findings.append(
                        _make_finding(
                            "ERROR",
                            "DSL04",
                            "W5-AgentHarness",
                            manifest_display,
                            f"Prompt `{pid}` `template_path` ({tmpl!r}) escapes the repository boundary.",
                            "Store prompt templates strictly inside the repository without `..` or external symlinks.",
                            strict=strict,
                        )
                    )
                elif tmpl_err == "missing" or resolved_tmpl is None:
                    findings.append(
                        _make_finding(
                            "ERROR",
                            "DSL04",
                            "W5-AgentHarness",
                            manifest_display,
                            f"Prompt `{pid}` `template_path` ({tmpl!r}) does not exist inside the repository.",
                            "Create the prompt template file or fix `template_path` in `llm_boundaries.json`.",
                            strict=strict,
                        )
                    )
                else:
                    rel_tmpl = resolved_tmpl.relative_to(repo_resolved).as_posix()
                    valid_templates.append((rel_tmpl, resolved_tmpl))

    return findings, valid_templates


def _check_dsl06_text(
    text: str,
    rel_display: str,
    lineno: int,
    label: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Checks prompt prose for embedded business-rule branches or executable code/SQL."""
    if _ALLOW_PROMPT_RULES_RE.search(text):
        return []

    findings: list[Finding] = []
    rule_lines = sum(
        1 for line in text.splitlines() if _BUSINESS_RULE_LINE_RE.search(line)
    )
    if rule_lines >= BUSINESS_RULE_LINE_THRESHOLD:
        findings.append(
            _make_finding(
                "WARNING",
                "DSL06",
                "W4-SpecPolyglot",
                f"{rel_display}:{lineno}",
                (
                    f"Prompt `{label}` embeds {rule_lines} business-rule conditional/formula lines "
                    f"(threshold >= {BUSINESS_RULE_LINE_THRESHOLD})."
                ),
                (
                    "Move branching business rules and arithmetic into a deterministic semantic "
                    "model or DSL evaluator in host code, keeping prompt prose focused on intent "
                    "and grammar (or document `# dsl: allow-prompt-rules -- <reason>`)."
                ),
                strict=strict,
            )
        )

    has_def = bool(_EMBEDDED_DEF_RE.search(text))
    has_sql = bool(_EMBEDDED_SQL_RE.search(text))
    if has_def or has_sql:
        kind = "executable Python `def` function" if has_def else "raw SQL `SELECT ... FROM ... WHERE` query"
        if has_def and has_sql:
            kind = "executable Python `def` functions and raw SQL queries"
        findings.append(
            _make_finding(
                "WARNING",
                "DSL06",
                "W4-SpecPolyglot",
                f"{rel_display}:{lineno}",
                f"Prompt `{label}` embeds {kind} inside prompt prose.",
                (
                    "Extract executable domain functions and SQL queries out of prompt text into "
                    "host modules behind a typed tool or narrow DSL boundary."
                ),
                strict=strict,
            )
        )
    return findings


def _audit_template_files(
    valid_templates: Sequence[tuple[str, Path]],
    *,
    exempt_paths: Sequence[str],
    diff_line_map: dict[str, set[int]] | None,
    manifest_rel_repo: str | None,
    strict: bool,
) -> tuple[list[Finding], list[str]]:
    """Audits manifest-referenced `template_path` files for DSL06 with diff scoping."""
    findings: list[Finding] = []
    checked: list[str] = []
    seen: set[str] = set()
    manifest_touched = (
        diff_line_map is not None
        and manifest_rel_repo is not None
        and manifest_rel_repo in diff_line_map
    )

    for rel_tmpl, resolved_tmpl in valid_templates:
        if rel_tmpl in seen:
            continue
        seen.add(rel_tmpl)
        if _matches_any_glob(rel_tmpl, exempt_paths):
            continue
        if diff_line_map is not None:
            if rel_tmpl not in diff_line_map and not manifest_touched:
                continue

        try:
            text = resolved_tmpl.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as err:
            raise BoundaryUsageError(
                "SOURCE_UNREADABLE",
                f"Unable to read prompt template `{rel_tmpl}` as UTF-8: {err}",
                f"Ensure `{rel_tmpl}` is readable UTF-8 text.",
            ) from err

        checked.append(rel_tmpl)
        findings.extend(
            _check_dsl06_text(text, rel_tmpl, 1, rel_tmpl, strict=strict)
        )
    return findings, checked


def _discover_python_files(repo: Path) -> list[str]:
    """Walks `repo` returning sorted repo-relative POSIX paths of safe `.py` files."""
    repo_resolved = repo.resolve()
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(repo_resolved):
        base = Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if dname in SKIP_DIRS:
                continue
            cand_dir = base / dname
            if cand_dir.is_symlink():
                try:
                    res_dir = cand_dir.resolve(strict=True)
                except (OSError, RuntimeError):
                    continue
                if not res_dir.is_relative_to(repo_resolved):
                    continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            if not fname.endswith(".py"):
                continue
            cand = base / fname
            try:
                resolved = cand.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if not resolved.is_relative_to(repo_resolved) or not resolved.is_file():
                continue
            files.append(cand.relative_to(repo_resolved).as_posix())
    return sorted(files)


def _select_python_files(
    repo: Path,
    diff_line_map: dict[str, set[int]] | None,
) -> list[str]:
    """Selects repo-relative `.py` files to audit, skipping `SKIP_DIRS` consistently."""
    if diff_line_map is None:
        return _discover_python_files(repo)
    return sorted(
        path
        for path in diff_line_map
        if path.endswith(".py") and not _in_skip_dir(path)
    )


def _span_intersects(
    start_line: int,
    end_line: int | None,
    changed_lines: set[int] | None,
) -> bool:
    """Returns True when `changed_lines` is None or overlaps `[start_line, end_line]`."""
    if changed_lines is None:
        return True
    hi = end_line if (end_line is not None and end_line >= start_line) else start_line
    return any(start_line <= ln <= hi for ln in changed_lines)


@dataclasses.dataclass
class _ImportAliases:
    """Resolved module and function import aliases inside one Python module."""

    re_mods: set[str] = dataclasses.field(default_factory=lambda: {"re"})
    re_scrape_fns: set[str] = dataclasses.field(default_factory=set)
    re_compile_fns: set[str] = dataclasses.field(default_factory=set)
    re_sub_fns: set[str] = dataclasses.field(default_factory=set)
    re_split_fns: set[str] = dataclasses.field(default_factory=set)
    json_mods: set[str] = dataclasses.field(default_factory=lambda: {"json"})
    json_loads_fns: set[str] = dataclasses.field(default_factory=set)
    json_decoder_cls: set[str] = dataclasses.field(default_factory=lambda: {"JSONDecoder"})
    os_mods: set[str] = dataclasses.field(default_factory=lambda: {"os"})
    os_exec_fns: set[str] = dataclasses.field(default_factory=set)
    subprocess_mods: set[str] = dataclasses.field(default_factory=lambda: {"subprocess"})
    subprocess_fns: set[str] = dataclasses.field(default_factory=set)
    builtins_mods: set[str] = dataclasses.field(default_factory=lambda: {"builtins"})
    builtin_exec_fns: set[str] = dataclasses.field(default_factory=lambda: {"eval", "exec"})
    textwrap_mods: set[str] = dataclasses.field(default_factory=lambda: {"textwrap"})
    dedent_fns: set[str] = dataclasses.field(default_factory=set)


def _collect_import_aliases(tree: ast.AST) -> _ImportAliases:
    """Collects import aliases for re, json, os, subprocess, builtins, and textwrap."""
    aliases = _ImportAliases()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for entry in node.names:
                bound = entry.asname or entry.name.split(".")[0]
                if entry.name == "re":
                    aliases.re_mods.add(bound)
                elif entry.name == "json":
                    aliases.json_mods.add(bound)
                elif entry.name == "os":
                    aliases.os_mods.add(bound)
                elif entry.name == "subprocess":
                    aliases.subprocess_mods.add(bound)
                elif entry.name == "builtins":
                    aliases.builtins_mods.add(bound)
                elif entry.name == "textwrap":
                    aliases.textwrap_mods.add(bound)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            mod = node.module or ""
            for entry in node.names:
                local = entry.asname or entry.name
                if mod == "re":
                    if entry.name in REGEX_SCRAPE_METHODS:
                        aliases.re_scrape_fns.add(local)
                    elif entry.name == "compile":
                        aliases.re_compile_fns.add(local)
                    elif entry.name in ("sub", "subn"):
                        aliases.re_sub_fns.add(local)
                    elif entry.name == "split":
                        aliases.re_split_fns.add(local)
                    elif entry.name == "*":
                        aliases.re_scrape_fns.update(REGEX_SCRAPE_METHODS)
                        aliases.re_compile_fns.add("compile")
                        aliases.re_sub_fns.update({"sub", "subn"})
                        aliases.re_split_fns.add("split")
                elif mod in ("json", "json.decoder"):
                    if entry.name == "loads":
                        aliases.json_loads_fns.add(local)
                    elif entry.name == "JSONDecoder":
                        aliases.json_decoder_cls.add(local)
                    elif entry.name == "*":
                        aliases.json_loads_fns.add("loads")
                        aliases.json_decoder_cls.add("JSONDecoder")
                elif mod == "os":
                    if entry.name in ("system", "popen"):
                        aliases.os_exec_fns.add(local)
                    elif entry.name == "*":
                        aliases.os_exec_fns.update({"system", "popen"})
                elif mod == "subprocess":
                    if entry.name in SUBPROCESS_CALL_NAMES:
                        aliases.subprocess_fns.add(local)
                    elif entry.name == "*":
                        aliases.subprocess_fns.update(SUBPROCESS_CALL_NAMES)
                elif mod == "builtins":
                    if entry.name in ("eval", "exec"):
                        aliases.builtin_exec_fns.add(local)
                    elif entry.name == "*":
                        aliases.builtin_exec_fns.update({"eval", "exec"})
                elif mod == "textwrap":
                    if entry.name in ("dedent", "*"):
                        aliases.dedent_fns.add(
                            "dedent" if entry.name == "*" else local
                        )
    return aliases


def _dotted_attr_chain(node: ast.AST) -> list[str]:
    """Returns attribute name chain `[root, attr1, attr2, ...]` iteratively."""
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    parts.reverse()
    return parts


def _kwarg_node(call: ast.Call, key: str) -> ast.AST | None:
    """Returns keyword argument AST node matching `key`, or None."""
    for kw in call.keywords:
        if kw.arg == key:
            return kw.value
    return None


def _is_re_compile_call(node: ast.AST, aliases: _ImportAliases) -> bool:
    """Returns True when `node` is a `re.compile(...)` call."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr == "compile"
        and isinstance(func.value, ast.Name)
        and func.value.id in aliases.re_mods
    ):
        return True
    if isinstance(func, ast.Name) and func.id in aliases.re_compile_fns:
        return True
    return False


def _is_llm_call(node: ast.Call) -> bool:
    """Returns True when `node` matches a recognized LLM client invocation."""
    func = node.func
    if isinstance(func, ast.Name):
        return func.id.lower() in LLM_CALL_SIMPLE_NAMES
    if isinstance(func, ast.Attribute):
        attr_low = func.attr.lower()
        if attr_low in LLM_CALL_SIMPLE_NAMES:
            return True
        chain = [part.lower() for part in _dotted_attr_chain(func)]
        if len(chain) >= 2 and (chain[-2], chain[-1]) in LLM_CALL_SUFFIX_PAIRS:
            return True
    return False


def _is_json_decoder_ctor(node: ast.AST, aliases: _ImportAliases) -> bool:
    """Returns True when `node` constructs a `json.JSONDecoder(...)` instance."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr == "JSONDecoder"
        and isinstance(func.value, ast.Name)
        and func.value.id in aliases.json_mods
    ):
        return True
    if isinstance(func, ast.Name) and func.id in aliases.json_decoder_cls:
        return True
    return False


def _is_deterministic_validator_call(call: ast.Call) -> bool:
    """Returns True when `call` invokes a recognized deterministic validator/parser."""
    func = call.func
    name: str | None = None
    if isinstance(func, ast.Name):
        name = func.id
    elif isinstance(func, ast.Attribute):
        name = func.attr
    if not name:
        return False
    low = name.lower()
    if low in NON_VALIDATOR_PARSE_NAMES:
        return False
    return (
        low.startswith("validate")
        or low.startswith("parse_")
        or low in VALIDATOR_EXACT_NAMES
    )


def _collect_target_names(target: ast.AST) -> list[str]:
    """Extracts bound variable names from an assignment target iteratively."""
    names: list[str] = []
    stack: list[ast.AST] = [target]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            names.append(cur.id)
        elif isinstance(cur, (ast.Tuple, ast.List)):
            stack.extend(cur.elts)
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)
    return names


def _collect_attr_target_name(target: ast.AST) -> str | None:
    """Returns attribute name if `target` is `self.<attr>` or `cls.<attr>`."""
    if (
        isinstance(target, ast.Attribute)
        and isinstance(target.value, ast.Name)
        and target.value.id in ("self", "cls")
    ):
        return target.attr
    return None


def _tainted_call_subexprs(
    call: ast.Call,
    aliases: _ImportAliases,
    compiled_vars: set[str],
    compiled_attrs: set[str],
) -> list[ast.AST]:
    """Returns child AST expressions through which a call preserves LLM taint."""
    func = call.func
    targets: list[ast.AST] = []

    if isinstance(func, ast.Attribute):
        attr = func.attr
        if attr in STRING_PROPAGATION_METHODS:
            targets.append(func.value)
        elif attr == "join" and call.args:
            targets.append(call.args[0])
        elif (
            attr in ("sub", "subn")
            and isinstance(func.value, ast.Name)
            and func.value.id in aliases.re_mods
        ):
            src = call.args[2] if len(call.args) >= 3 else _kwarg_node(call, "string")
            if src is not None:
                targets.append(src)
        elif (
            attr == "split"
            and isinstance(func.value, ast.Name)
            and func.value.id in aliases.re_mods
        ):
            src = call.args[1] if len(call.args) >= 2 else _kwarg_node(call, "string")
            if src is not None:
                targets.append(src)
        elif attr in ("sub", "subn"):
            recv = func.value
            is_compiled = (
                _is_re_compile_call(recv, aliases)
                or (isinstance(recv, ast.Name) and recv.id in compiled_vars)
                or (isinstance(recv, ast.Attribute) and recv.attr in compiled_attrs)
            )
            if is_compiled:
                src = call.args[1] if len(call.args) >= 2 else _kwarg_node(call, "string")
                if src is not None:
                    targets.append(src)
        elif (
            attr == "dedent"
            and isinstance(func.value, ast.Name)
            and func.value.id in aliases.textwrap_mods
            and call.args
        ):
            targets.append(call.args[0])
        elif attr.lower().startswith(STRING_CLEANER_PREFIXES):
            targets.extend(call.args)
            targets.extend(kw.value for kw in call.keywords)
    elif isinstance(func, ast.Name):
        fname = func.id
        if fname in ("str", "bytes", "bytearray", "list", "tuple", "next") and call.args:
            targets.append(call.args[0])
        elif fname in aliases.re_sub_fns:
            src = call.args[2] if len(call.args) >= 3 else _kwarg_node(call, "string")
            if src is not None:
                targets.append(src)
        elif fname in aliases.re_split_fns:
            src = call.args[1] if len(call.args) >= 2 else _kwarg_node(call, "string")
            if src is not None:
                targets.append(src)
        elif fname in aliases.dedent_fns and call.args:
            targets.append(call.args[0])
        elif fname.lower().startswith(STRING_CLEANER_PREFIXES):
            targets.extend(call.args)
            targets.extend(kw.value for kw in call.keywords)
    return targets


def _expr_is_llm_tainted(
    expr: ast.AST,
    tainted_vars: set[str],
    tainted_attrs: set[str] | None = None,
    *,
    aliases: _ImportAliases | None = None,
    compiled_vars: set[str] | None = None,
    compiled_attrs: set[str] | None = None,
) -> bool:
    """Determines iteratively whether `expr` derives from an LLM output or call."""
    attrs = tainted_attrs or set()
    eff_aliases = aliases if aliases is not None else _ImportAliases()
    rx_vars = compiled_vars or set()
    rx_attrs = compiled_attrs or set()
    stack: list[ast.AST] = [expr]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            if cur.id in tainted_vars or cur.id.lower() in LLM_OUTPUT_VAR_NAMES:
                return True
        elif isinstance(cur, ast.Attribute):
            if (
                isinstance(cur.value, ast.Name)
                and cur.value.id in ("self", "cls")
                and cur.attr in attrs
            ):
                return True
            stack.append(cur.value)
        elif isinstance(cur, ast.Call):
            if _is_deterministic_validator_call(cur):
                continue
            if _is_llm_call(cur):
                return True
            stack.extend(
                _tainted_call_subexprs(cur, eff_aliases, rx_vars, rx_attrs)
            )
        elif isinstance(cur, (ast.Subscript, ast.Await, ast.Starred)):
            stack.append(cur.value)
        elif isinstance(cur, (ast.List, ast.Tuple)):
            stack.extend(cur.elts)
        elif isinstance(cur, ast.NamedExpr):
            stack.append(cur.value)
        elif isinstance(cur, ast.IfExp):
            stack.append(cur.body)
            stack.append(cur.orelse)
        elif isinstance(cur, ast.BoolOp):
            stack.extend(cur.values)
        elif isinstance(cur, ast.BinOp) and isinstance(cur.op, (ast.Add, ast.Mod)):
            stack.append(cur.left)
            stack.append(cur.right)
        elif isinstance(cur, ast.JoinedStr):
            for val in cur.values:
                if isinstance(val, ast.FormattedValue):
                    stack.append(val.value)
    return False


def _iter_scope_nodes(body: Sequence[ast.stmt]) -> list[ast.AST]:
    """Collects AST nodes within one scope iteratively, skipping nested defs/classes."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = list(reversed(body))
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        nodes.append(cur)
        children = list(ast.iter_child_nodes(cur))
        for child in reversed(children):
            stack.append(child)
    return nodes


def _collect_bound_ctor_names(
    nodes: Sequence[ast.AST],
    matcher: Any,
    aliases: _ImportAliases,
) -> tuple[set[str], set[str]]:
    """Collects variable names and `self.<attr>` names matching constructor `matcher`."""
    var_names: set[str] = set()
    attr_names: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Assign) and matcher(node.value, aliases):
            for target in node.targets:
                var_names.update(_collect_target_names(target))
                attr = _collect_attr_target_name(target)
                if attr:
                    attr_names.add(attr)
        elif (
            isinstance(node, ast.AnnAssign)
            and node.value is not None
            and matcher(node.value, aliases)
        ):
            var_names.update(_collect_target_names(node.target))
            attr = _collect_attr_target_name(node.target)
            if attr:
                attr_names.add(attr)
        elif isinstance(node, ast.NamedExpr) and matcher(node.value, aliases):
            var_names.update(_collect_target_names(node.target))
    return var_names, attr_names


def _collect_module_bound_ctors(
    tree: ast.Module,
    matcher: Any,
    aliases: _ImportAliases,
) -> tuple[set[str], set[str]]:
    """Collects module-level and class-level (all methods) bound variable/attribute names."""
    var_names: set[str] = set()
    attr_names: set[str] = set()
    top_nodes = _iter_scope_nodes(tree.body)
    v_top, a_top = _collect_bound_ctor_names(top_nodes, matcher, aliases)
    var_names.update(v_top)
    attr_names.update(a_top)

    stack: list[ast.AST] = list(tree.body)
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.ClassDef):
            cls_nodes = _iter_scope_nodes(cur.body)
            v_cls, a_cls = _collect_bound_ctor_names(cls_nodes, matcher, aliases)
            attr_names.update(v_cls)
            attr_names.update(a_cls)
            for item in cur.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    method_nodes = _iter_scope_nodes(item.body)
                    _, a_method = _collect_bound_ctor_names(
                        method_nodes, matcher, aliases
                    )
                    attr_names.update(a_method)
                elif isinstance(item, ast.ClassDef):
                    stack.append(item)
    return var_names, attr_names


def _propagate_taint(
    scope_nodes: Sequence[ast.AST],
    *,
    aliases: _ImportAliases,
    compiled_vars: set[str],
    compiled_attrs: set[str],
) -> tuple[set[str], set[str]]:
    """Computes intra-procedural LLM-tainted variable & self-attr names via fixed-point."""
    assignments: list[tuple[list[str], list[str], ast.AST]] = []
    for node in scope_nodes:
        if isinstance(node, ast.Assign):
            targets: list[str] = []
            attrs: list[str] = []
            for target in node.targets:
                targets.extend(_collect_target_names(target))
                attr = _collect_attr_target_name(target)
                if attr:
                    attrs.append(attr)
            if targets or attrs:
                assignments.append((targets, attrs, node.value))
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = _collect_target_names(node.target)
            attr = _collect_attr_target_name(node.target)
            attrs = [attr] if attr else []
            if targets or attrs:
                assignments.append((targets, attrs, node.value))
        elif isinstance(node, ast.NamedExpr):
            targets = _collect_target_names(node.target)
            if targets:
                assignments.append((targets, [], node.value))
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    targets = _collect_target_names(item.optional_vars)
                    if targets:
                        assignments.append((targets, [], item.context_expr))
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            targets = _collect_target_names(node.target)
            if targets:
                assignments.append((targets, [], node.iter))

    tainted_vars: set[str] = set()
    tainted_attrs: set[str] = set()
    max_iters = max(1, len(assignments) + 1)
    for _ in range(max_iters):
        changed = False
        for targets, attrs, rhs in assignments:
            if _expr_is_llm_tainted(
                rhs,
                tainted_vars,
                tainted_attrs,
                aliases=aliases,
                compiled_vars=compiled_vars,
                compiled_attrs=compiled_attrs,
            ):
                for name in targets:
                    if name not in tainted_vars:
                        tainted_vars.add(name)
                        changed = True
                for attr in attrs:
                    if attr not in tainted_attrs:
                        tainted_attrs.add(attr)
                        changed = True
        if not changed:
            break
    return tainted_vars, tainted_attrs


def _is_truthy_constant(node: ast.AST) -> bool:
    """Returns True when AST node evaluates statically to a truthy constant."""
    if isinstance(node, ast.Constant):
        return bool(node.value)
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.Not)
        and isinstance(node.operand, ast.Constant)
    ):
        return not bool(node.operand.value)
    return False


def _has_truthy_shell_kwarg(call: ast.Call) -> bool:
    """Returns True when `shell=` or unpacked `**{'shell': ...}` is statically truthy."""
    for kw in call.keywords:
        if kw.arg == "shell" and _is_truthy_constant(kw.value):
            return True
        if kw.arg is None and isinstance(kw.value, ast.Dict):
            for k_node, v_node in zip(kw.value.keys, kw.value.values):
                if (
                    isinstance(k_node, ast.Constant)
                    and k_node.value == "shell"
                    and _is_truthy_constant(v_node)
                ):
                    return True
    return False


def _extract_subprocess_cmd_args(call: ast.Call) -> list[ast.AST]:
    """Extracts command argument AST nodes from positional, `args=`, or `**{'args': ...}`."""
    cmd_args = list(call.args)
    args_kw = _kwarg_node(call, "args")
    if args_kw is not None:
        cmd_args.append(args_kw)
    for kw in call.keywords:
        if kw.arg is None and isinstance(kw.value, ast.Dict):
            for k_node, v_node in zip(kw.value.keys, kw.value.values):
                if isinstance(k_node, ast.Constant) and k_node.value == "args":
                    cmd_args.append(v_node)
    return cmd_args


def _is_unsafe_exec_call(
    call: ast.Call,
    aliases: _ImportAliases,
    tainted_vars: set[str],
    tainted_attrs: set[str],
    compiled_vars: set[str],
    compiled_attrs: set[str],
) -> str | None:
    """Returns sink label if `call` executes LLM-tainted output unsafely, else None."""
    func = call.func
    all_args = list(call.args) + [kw.value for kw in call.keywords]

    def _tainted(node: ast.AST) -> bool:
        return _expr_is_llm_tainted(
            node,
            tainted_vars,
            tainted_attrs,
            aliases=aliases,
            compiled_vars=compiled_vars,
            compiled_attrs=compiled_attrs,
        )

    # Builtin eval(...) / exec(...) (including `from builtins import eval as ev`)
    if isinstance(func, ast.Name) and func.id in aliases.builtin_exec_fns:
        if any(_tainted(arg) for arg in all_args):
            return f"{func.id}(...)"
    if (
        isinstance(func, ast.Attribute)
        and func.attr in ("eval", "exec")
        and isinstance(func.value, ast.Name)
        and func.value.id in aliases.builtins_mods
    ):
        if any(_tainted(arg) for arg in all_args):
            return f"builtins.{func.attr}(...)"

    # os.system(...) / os.popen(...)
    if (
        isinstance(func, ast.Attribute)
        and func.attr in ("system", "popen")
        and isinstance(func.value, ast.Name)
        and func.value.id in aliases.os_mods
    ):
        if any(_tainted(arg) for arg in all_args):
            return f"os.{func.attr}(...)"
    if isinstance(func, ast.Name) and func.id in aliases.os_exec_fns:
        if any(_tainted(arg) for arg in all_args):
            return f"{func.id}(...)"

    # subprocess.*(..., shell=True / shell=1 / **{"shell": True})
    is_subproc = (
        isinstance(func, ast.Attribute)
        and func.attr in SUBPROCESS_CALL_NAMES
        and isinstance(func.value, ast.Name)
        and func.value.id in aliases.subprocess_mods
    ) or (isinstance(func, ast.Name) and func.id in aliases.subprocess_fns)
    if is_subproc and _has_truthy_shell_kwarg(call):
        cmd_args = _extract_subprocess_cmd_args(call)
        if any(_tainted(arg) for arg in cmd_args):
            call_name = func.attr if isinstance(func, ast.Attribute) else func.id
            return f"subprocess.{call_name}(..., shell=True)"

    return None


def _is_regex_scrape_call(
    call: ast.Call,
    aliases: _ImportAliases,
    compiled_vars: set[str],
    compiled_attrs: set[str],
    tainted_vars: set[str],
    tainted_attrs: set[str],
) -> str | None:
    """Returns sink label if `call` scrapes LLM-tainted output with regex, else None."""
    func = call.func
    # Module-level re.search(pattern, string) or imported search(pattern, string)
    is_re_module_fn = (
        isinstance(func, ast.Attribute)
        and func.attr in REGEX_SCRAPE_METHODS
        and isinstance(func.value, ast.Name)
        and func.value.id in aliases.re_mods
    )
    is_re_direct_fn = isinstance(func, ast.Name) and func.id in aliases.re_scrape_fns
    if is_re_module_fn or is_re_direct_fn:
        target_node = call.args[1] if len(call.args) >= 2 else _kwarg_node(call, "string")
        if target_node is not None and _expr_is_llm_tainted(
            target_node,
            tainted_vars,
            tainted_attrs,
            aliases=aliases,
            compiled_vars=compiled_vars,
            compiled_attrs=compiled_attrs,
        ):
            fn_label = func.attr if isinstance(func, ast.Attribute) else func.id
            return f"re.{fn_label}(...)"
        return None

    # Compiled regex <rx>.search(string) / re.compile(...).search(string)
    if isinstance(func, ast.Attribute) and func.attr in REGEX_SCRAPE_METHODS:
        recv = func.value
        is_compiled = (
            _is_re_compile_call(recv, aliases)
            or (isinstance(recv, ast.Name) and recv.id in compiled_vars)
            or (isinstance(recv, ast.Attribute) and recv.attr in compiled_attrs)
        )
        if is_compiled:
            target_node = call.args[0] if call.args else _kwarg_node(call, "string")
            if target_node is not None and _expr_is_llm_tainted(
                target_node,
                tainted_vars,
                tainted_attrs,
                aliases=aliases,
                compiled_vars=compiled_vars,
                compiled_attrs=compiled_attrs,
            ):
                return f"<regex>.{func.attr}(...)"
    return None


def _is_json_loads_call(call: ast.Call, aliases: _ImportAliases) -> bool:
    """Returns True when `call` invokes `json.loads` (or an imported alias)."""
    func = call.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "loads"
        and isinstance(func.value, ast.Name)
        and func.value.id in aliases.json_mods
    ) or (isinstance(func, ast.Name) and func.id in aliases.json_loads_fns)


def _json_decode_sink_label(
    call: ast.Call,
    aliases: _ImportAliases,
    decoder_vars: set[str],
    decoder_attrs: set[str],
) -> str | None:
    """Returns sink label if `call` is `json.loads` or `JSONDecoder.decode`/`raw_decode`."""
    if _is_json_loads_call(call, aliases):
        return "json.loads(...)"
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr in ("decode", "raw_decode"):
        recv = func.value
        is_decoder = (
            _is_json_decoder_ctor(recv, aliases)
            or (isinstance(recv, ast.Name) and recv.id in decoder_vars)
            or (isinstance(recv, ast.Attribute) and recv.attr in decoder_attrs)
        )
        if is_decoder:
            return f"JSONDecoder.{func.attr}(...)"
    return None


def _json_decode_on_llm_label(
    call: ast.Call,
    aliases: _ImportAliases,
    decoder_vars: set[str],
    decoder_attrs: set[str],
    tainted_vars: set[str],
    tainted_attrs: set[str],
    compiled_vars: set[str],
    compiled_attrs: set[str],
) -> str | None:
    """Returns sink label when `call` JSON-decodes an LLM-tainted expression, else None."""
    label = _json_decode_sink_label(call, aliases, decoder_vars, decoder_attrs)
    if label is None:
        return None
    target_node = call.args[0] if call.args else _kwarg_node(call, "s")
    if target_node is not None and _expr_is_llm_tainted(
        target_node,
        tainted_vars,
        tainted_attrs,
        aliases=aliases,
        compiled_vars=compiled_vars,
        compiled_attrs=compiled_attrs,
    ):
        return label
    return None


def _audit_scope_dsl02(
    scope_nodes: Sequence[ast.AST],
    rel_posix_path: str,
    *,
    aliases: _ImportAliases,
    mod_regex_vars: set[str],
    mod_regex_attrs: set[str],
    mod_decoder_vars: set[str],
    mod_decoder_attrs: set[str],
    scope_span: tuple[int, int] | None,
    changed_lines: set[int] | None,
    strict: bool,
) -> list[Finding]:
    """Evaluates DSL02 across one function or module top-level scope."""
    local_rx_vars, local_rx_attrs = _collect_bound_ctor_names(
        scope_nodes, _is_re_compile_call, aliases
    )
    compiled_vars = mod_regex_vars | local_rx_vars
    compiled_attrs = mod_regex_attrs | local_rx_attrs

    local_dec_vars, local_dec_attrs = _collect_bound_ctor_names(
        scope_nodes, _is_json_decoder_ctor, aliases
    )
    decoder_vars = mod_decoder_vars | local_dec_vars
    decoder_attrs = mod_decoder_attrs | local_dec_attrs

    tainted_vars, tainted_attrs = _propagate_taint(
        scope_nodes,
        aliases=aliases,
        compiled_vars=compiled_vars,
        compiled_attrs=compiled_attrs,
    )

    calls = [node for node in scope_nodes if isinstance(node, ast.Call)]
    has_validator = any(
        _is_deterministic_validator_call(c)
        and _json_decode_sink_label(c, aliases, decoder_vars, decoder_attrs) is None
        for c in calls
    )

    findings: list[Finding] = []
    for call in sorted(calls, key=lambda c: (c.lineno, c.col_offset)):
        call_start = call.lineno
        call_end = getattr(call, "end_lineno", call.lineno)

        exec_sink = _is_unsafe_exec_call(
            call, aliases, tainted_vars, tainted_attrs, compiled_vars, compiled_attrs
        )
        if exec_sink is not None:
            if _span_intersects(call_start, call_end, changed_lines):
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL02",
                        "W5-AgentHarness",
                        f"{rel_posix_path}:{call_start}",
                        f"LLM output is passed directly to unsafe execution sink `{exec_sink}`.",
                        (
                            "Replace dynamic code/shell execution with a narrow structured DSL "
                            "or typed tool-dispatch table validated before host execution."
                        ),
                        strict=strict,
                    )
                )
            continue

        regex_sink = _is_regex_scrape_call(
            call, aliases, compiled_vars, compiled_attrs, tainted_vars, tainted_attrs
        )
        if regex_sink is not None:
            if _span_intersects(call_start, call_end, changed_lines):
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL02",
                        "W5-AgentHarness",
                        f"{rel_posix_path}:{call_start}",
                        f"LLM output is scraped via fragile regex `{regex_sink}`.",
                        (
                            "Replace regex scraping with structured JSON output or a narrow DSL "
                            "parsed and validated by a deterministic schema/AST validator."
                        ),
                        strict=strict,
                    )
                )
            continue

        json_sink = _json_decode_on_llm_label(
            call,
            aliases,
            decoder_vars,
            decoder_attrs,
            tainted_vars,
            tainted_attrs,
            compiled_vars,
            compiled_attrs,
        )
        if json_sink is not None and not has_validator:
            check_start = scope_span[0] if scope_span is not None else call_start
            check_end = scope_span[1] if scope_span is not None else call_end
            if _span_intersects(check_start, check_end, changed_lines):
                findings.append(
                    _make_finding(
                        "ERROR",
                        "DSL02",
                        "W5-AgentHarness",
                        f"{rel_posix_path}:{call_start}",
                        (
                            f"LLM output is parsed via `{json_sink}` without any deterministic "
                            "schema/DSL validation call in the enclosing scope."
                        ),
                        (
                            "Validate the parsed payload immediately using a deterministic validator "
                            "(`validate*`, `parse_*`, `model_validate`, `from_dict`, `check_schema`, "
                            "`TypeAdapter`, or `compile_dsl`)."
                        ),
                        strict=strict,
                    )
                )
    return findings


def _is_prompt_var_name(name: str) -> bool:
    """Returns True for canonical prompt constant/template variable names."""
    upper = name.strip().upper()
    return (
        upper == "SYSTEM_PROMPT"
        or upper == "PROMPT_TEMPLATE"
        or upper.endswith("_PROMPT")
        or upper.endswith("_PROMPT_TEMPLATE")
        or upper.startswith("PROMPT_TEMPLATE_")
    )


def _extract_prompt_string_iteratively(
    expr: ast.AST,
    aliases: _ImportAliases,
) -> str | None:
    """Extracts static prompt text iteratively across literals, f-strings, +, %, join, dedent, and chained methods."""
    parts: list[str] = []
    stack: list[ast.AST | str] = [expr]
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            parts.append(node)
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            parts.append(node.value)
        elif isinstance(node, ast.FormattedValue):
            parts.append("{expr}")
        elif isinstance(node, ast.JoinedStr):
            for val in reversed(node.values):
                stack.append(val)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            stack.append(node.right)
            stack.append(node.left)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            stack.append(node.left)
        elif isinstance(node, ast.Call):
            func = node.func
            is_dedent = (
                isinstance(func, ast.Attribute)
                and func.attr == "dedent"
                and isinstance(func.value, ast.Name)
                and func.value.id in aliases.textwrap_mods
            ) or (isinstance(func, ast.Name) and func.id in aliases.dedent_fns)
            if is_dedent and node.args:
                stack.append(node.args[0])
            elif (
                isinstance(func, ast.Attribute)
                and func.attr in PROMPT_STR_WRAPPER_METHODS
            ):
                stack.append(func.value)
            elif (
                isinstance(func, ast.Attribute)
                and func.attr == "join"
                and isinstance(func.value, ast.Constant)
                and isinstance(func.value.value, str)
                and len(node.args) == 1
                and isinstance(node.args[0], (ast.List, ast.Tuple))
            ):
                sep = func.value.value
                elts = node.args[0].elts
                for idx in range(len(elts) - 1, -1, -1):
                    stack.append(elts[idx])
                    if idx > 0:
                        stack.append(sep)
    return "".join(parts) if parts else None


def _statement_allows_prompt_rules(
    source_lines: Sequence[str],
    start_line: int,
    end_line: int,
) -> bool:
    """Checks for `# dsl: allow-prompt-rules -- <reason>` on or just above span."""
    total = len(source_lines)
    lo = max(1, start_line)
    hi = min(total, max(start_line, end_line))
    if any(_ALLOW_PROMPT_RULES_RE.search(source_lines[ln - 1]) for ln in range(lo, hi + 1)):
        return True
    if lo > 1:
        prev = source_lines[lo - 2]
        if prev.lstrip().startswith("#") and _ALLOW_PROMPT_RULES_RE.search(prev):
            return True
    return False


def _check_python_dsl06(
    tree: ast.Module,
    rel_posix_path: str,
    source_lines: Sequence[str],
    *,
    aliases: _ImportAliases,
    changed_lines: set[int] | None,
    strict: bool,
) -> list[Finding]:
    """Audits Python `*_PROMPT`/`SYSTEM_PROMPT`/`PROMPT_TEMPLATE` assignments for DSL06."""
    findings: list[Finding] = []
    stmts: list[ast.stmt] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            stmts.append(node)

    for stmt in sorted(stmts, key=lambda s: (s.lineno, s.col_offset)):
        stmt_start = stmt.lineno
        stmt_end = getattr(stmt, "end_lineno", stmt.lineno)
        if not _span_intersects(stmt_start, stmt_end, changed_lines):
            continue

        var_names: list[str] = []
        value_node: ast.AST | None = None
        if isinstance(stmt, ast.Assign):
            value_node = stmt.value
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    var_names.append(target.id)
                elif isinstance(target, ast.Attribute):
                    var_names.append(target.attr)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            value_node = stmt.value
            if isinstance(stmt.target, ast.Name):
                var_names.append(stmt.target.id)
            elif isinstance(stmt.target, ast.Attribute):
                var_names.append(stmt.target.attr)

        matched_names = [n for n in var_names if _is_prompt_var_name(n)]
        if not matched_names or value_node is None:
            continue

        if _statement_allows_prompt_rules(source_lines, stmt_start, stmt_end):
            continue

        prompt_text = _extract_prompt_string_iteratively(value_node, aliases)
        if not prompt_text:
            continue

        findings.extend(
            _check_dsl06_text(
                prompt_text,
                rel_posix_path,
                stmt_start,
                matched_names[0],
                strict=strict,
            )
        )
    return findings


def _audit_python_file(
    repo: Path,
    rel_posix_path: str,
    *,
    exempt_paths: Sequence[str],
    changed_lines: set[int] | None,
    strict: bool,
) -> list[Finding]:
    """Parses and audits one Python file for DSL02 and DSL06."""
    if _matches_any_glob(rel_posix_path, exempt_paths):
        return []

    full_path = repo / rel_posix_path
    try:
        raw_bytes = full_path.read_bytes()
        source = raw_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise BoundaryUsageError(
            "SOURCE_UNREADABLE",
            f"Unable to read Python source file `{rel_posix_path}`: {err}",
            "Ensure all audited Python source files are readable UTF-8 text.",
        ) from err
    if source.startswith("\ufeff"):
        source = source[1:]

    try:
        tree = ast.parse(source, filename=rel_posix_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        lineno = getattr(err, "lineno", None) or 1
        detail = getattr(err, "msg", str(err))
        raise BoundaryUsageError(
            "SYNTAX_ERROR",
            f"Python parse error in `{rel_posix_path}:{lineno}`: {detail}",
            f"Fix the Python syntax, encoding, or nesting error in `{rel_posix_path}` before re-running.",
        ) from err

    aliases = _collect_import_aliases(tree)
    mod_rx_vars, mod_rx_attrs = _collect_module_bound_ctors(
        tree, _is_re_compile_call, aliases
    )
    mod_dec_vars, mod_dec_attrs = _collect_module_bound_ctors(
        tree, _is_json_decoder_ctor, aliases
    )

    findings: list[Finding] = []
    # Module top-level scope for DSL02
    top_nodes = _iter_scope_nodes(tree.body)
    findings.extend(
        _audit_scope_dsl02(
            top_nodes,
            rel_posix_path,
            aliases=aliases,
            mod_regex_vars=mod_rx_vars,
            mod_regex_attrs=mod_rx_attrs,
            mod_decoder_vars=mod_dec_vars,
            mod_decoder_attrs=mod_dec_attrs,
            scope_span=None,
            changed_lines=changed_lines,
            strict=strict,
        )
    )

    # All function/method scopes in source order for DSL02
    functions = sorted(
        (
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ),
        key=lambda fn: (fn.lineno, fn.col_offset),
    )
    for fn in functions:
        fn_start = min([fn.lineno, *(d.lineno for d in fn.decorator_list)])
        fn_end = getattr(fn, "end_lineno", fn.lineno)
        fn_nodes = _iter_scope_nodes(fn.body)
        findings.extend(
            _audit_scope_dsl02(
                fn_nodes,
                rel_posix_path,
                aliases=aliases,
                mod_regex_vars=mod_rx_vars,
                mod_regex_attrs=mod_rx_attrs,
                mod_decoder_vars=mod_dec_vars,
                mod_decoder_attrs=mod_dec_attrs,
                scope_span=(fn_start, fn_end),
                changed_lines=changed_lines,
                strict=strict,
            )
        )

    findings.extend(
        _check_python_dsl06(
            tree,
            rel_posix_path,
            source.splitlines(),
            aliases=aliases,
            changed_lines=changed_lines,
            strict=strict,
        )
    )
    return findings


def run_audit(
    *,
    repo: Path,
    explicit_manifest: str | None,
    diff_only: bool,
    base_ref: str,
    changed_files_csv: str | None,
    strict: bool,
) -> dict[str, Any]:
    """Audits a repository and LLM boundary manifest and returns a structured report.

    Args:
        repo: The root directory of the repository to audit.
        explicit_manifest: Optional. The path to `llm_boundaries.json`.
            Defaults to `None`, which auto-discovers
            `<repo>/llm_boundaries.json` if present.
        diff_only: If true, scopes Python AST and template checks to
            git-changed and untracked files relative to `base_ref`. If false,
            audits all discovered files unless `changed_files_csv` is provided.
        base_ref: The git reference used as the diff baseline when `diff_only`
            is true.
        changed_files_csv: Optional. A comma-separated list of repo-relative
            file paths to audit instead of discovering files via git. Defaults
            to `None`.
        strict: If true, promotes `WARNING` findings to `ERROR`. If false,
            keeps `WARNING` findings non-blocking.

    Returns:
        A dictionary containing the audit summary fields (`tool`, `passed`,
        `error_count`, `warning_count`, `diff_only`, `checked_files`, and
        `findings`).

    Raises:
        BoundaryUsageError: If `repo` is not an existing directory, the
            manifest is missing or invalid, git diff discovery fails, or
            `changed_files_csv` contains invalid paths.
    """
    if not repo.is_dir():
        raise BoundaryUsageError(
            "REPO_NOT_FOUND",
            "Target `--repo` directory does not exist or is not a directory.",
            "Pass an existing directory path to `--repo`.",
        )

    manifest, manifest_display, manifest_rel_repo = _load_manifest(
        repo, explicit_manifest
    )
    diff_line_map = _resolve_diff_line_map(
        repo,
        diff_only=diff_only,
        base_ref=base_ref,
        changed_files_csv=changed_files_csv,
    )

    findings: list[Finding] = []
    checked_files: list[str] = []
    exempt_paths: list[str] = (
        list(manifest.get("exempt_paths", [])) if manifest is not None else []
    )
    valid_templates: list[tuple[str, Path]] = []

    if manifest is not None and manifest_display is not None:
        checked_files.append(manifest_display)
        tools = manifest.get("tools", [])
        prompts = manifest.get("prompts", [])
        findings.extend(_check_dsl01_tools(tools, manifest_display, strict=strict))
        prompt_findings, valid_templates = _check_dsl03_and_dsl04_prompts(
            prompts, manifest_display, repo, strict=strict
        )
        findings.extend(prompt_findings)
        findings.extend(_check_dsl05_tools(tools, manifest_display, strict=strict))

    tmpl_findings, tmpl_checked = _audit_template_files(
        valid_templates,
        exempt_paths=exempt_paths,
        diff_line_map=diff_line_map,
        manifest_rel_repo=manifest_rel_repo,
        strict=strict,
    )
    findings.extend(tmpl_findings)
    checked_set = set(checked_files)
    for rel_tmpl in tmpl_checked:
        if rel_tmpl not in checked_set:
            checked_files.append(rel_tmpl)
            checked_set.add(rel_tmpl)

    for rel_py in _select_python_files(repo, diff_line_map):
        if rel_py not in checked_set:
            checked_files.append(rel_py)
            checked_set.add(rel_py)
        changed = diff_line_map[rel_py] if diff_line_map is not None else None
        findings.extend(
            _audit_python_file(
                repo,
                rel_py,
                exempt_paths=exempt_paths,
                changed_lines=changed,
                strict=strict,
            )
        )

    error_count = sum(1 for item in findings if item.severity == "ERROR")
    warning_count = sum(1 for item in findings if item.severity == "WARNING")
    passed = error_count == 0

    return {
        "tool": TOOL_NAME,
        "passed": passed,
        "error_count": error_count,
        "warning_count": warning_count,
        "diff_only": bool(diff_only or changed_files_csv is not None),
        "checked_files": checked_files,
        "findings": [item.to_dict() for item in findings],
    }


def _render_text(report: dict[str, Any]) -> str:
    """Formats the audit report as concise human-readable text."""
    lines: list[str] = []
    for item in report["findings"]:
        lines.append(
            f"[{item['severity']}] {item['code']} ({item['wall']}) {item['path']}: "
            f"{item['message']}"
        )
        lines.append(f"  Action: {item['instruction']}")
    status = "PASSED" if report["passed"] else "FAILED"
    lines.append(
        f"{TOOL_NAME} {status}: files={len(report['checked_files'])} "
        f"errors={report['error_count']} warnings={report['warning_count']} "
        f"diff_only={report['diff_only']}"
    )
    return "\n".join(lines)


def _build_parser(raw_argv: Sequence[str]) -> JsonAwareArgumentParser:
    """Constructs the CLI argument parser with strict schema flags."""
    parser = JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description="Deterministic read-only auditor for LLM DSL and structured boundaries (DSL01-DSL06).",
        raw_argv=raw_argv,
    )
    parser.add_argument(
        "--repo",
        default=".",
        help="Target repository directory to audit (default: `.`).",
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="Path to `llm_boundaries.json` (auto-discovers `<repo>/llm_boundaries.json` when omitted).",
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help="Audit only changed/untracked Python files and touched templates relative to `--base-ref`.",
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for `--diff-only` (default: `HEAD`).",
    )
    parser.add_argument(
        "--changed-files",
        default=None,
        help="Comma-separated repo-relative paths to scope auditing without git.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the LLM boundary audit CLI and writes the formatted report.

    Args:
        argv: Optional. The command-line argument sequence to parse. Defaults
            to `None`, which reads `sys.argv[1:]`.

    Returns:
        The process exit code: `0` when the audit passes, `1` when error
        findings are reported, or `2` when a usage, manifest, git, or parse
        error occurs.

    Raises:
        SystemExit: If CLI argument parsing fails or `--help` is requested.
    """
    raw_argv = tuple(sys.argv[1:] if argv is None else argv)
    parser = _build_parser(raw_argv)
    args = parser.parse_args(raw_argv)
    as_json = bool(args.as_json)

    try:
        report = run_audit(
            repo=Path(args.repo).resolve(),
            explicit_manifest=args.manifest,
            diff_only=bool(args.diff_only),
            base_ref=str(args.base_ref),
            changed_files_csv=args.changed_files,
            strict=bool(args.strict),
        )
    except BoundaryUsageError as err:
        return _emit_exit2(err.code, err.message, err.instruction, as_json=as_json)

    if as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
