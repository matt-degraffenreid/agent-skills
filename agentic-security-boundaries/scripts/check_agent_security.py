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
"""Audits agentic systems and tool manifests against deterministic security boundary rules.

Inspects agent security manifests (`agent_security.json`) and Python source
files against six security boundary rules (`SEC01`-`SEC06`):

  - SEC01: Lethal Trifecta agent scope lacking approval and allowlist boundary.
  - SEC02: Dangerous execution or deserialization sinks on Python AST.
  - SEC03: Unparameterized dynamic SQL string construction on execution sinks.
  - SEC04: Hardcoded secrets, weak session keys, insecure env fallbacks, or
    high-confidence credential prefixes.
  - SEC05: Mutating or destructive tool missing narrow allowlist or approval
    gate.
  - SEC06: Missing STRIDE trust boundaries, wildcard egress or path scopes,
    public access, or over-broad IAM roles.

Typical usage:

    python3 -B scripts/check_agent_security.py --repo . --strict --json
    python3 -B scripts/check_agent_security.py --repo . --diff-only --strict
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

TOOL_NAME = "check_agent_security"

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

PRIVATE_DATA_CAPS: frozenset[str] = frozenset({
    "private_data_read",
    "private_data",
    "secrets_read",
    "pii_read",
    "sensitive_data_read",
})

UNTRUSTED_CONTENT_CAPS: frozenset[str] = frozenset({
    "untrusted_content_read",
    "untrusted_input",
    "web_browse",
    "external_content_read",
    "user_content_read",
})

EXTERNAL_EGRESS_CAPS: frozenset[str] = frozenset({
    "external_egress",
    "external_communication",
    "external_mutation",
    "network_send",
    "http_post",
    "email_send",
    "webhook_send",
    "public_write",
})

WRITE_DESTRUCTIVE_CAPS: frozenset[str] = frozenset({
    "external_mutation",
    "local_write",
    "public_write",
    "db_write",
    "delete",
    "deploy",
})

APPROVAL_REQUIRED_CAPS: frozenset[str] = frozenset({
    "external_mutation",
    "public_write",
    "delete",
})

VALID_STRIDE_CATEGORIES: frozenset[str] = frozenset({
    "spoofing",
    "tampering",
    "repudiation",
    "information_disclosure",
    "denial_of_service",
    "elevation_of_privilege",
})

WILDCARD_OR_PUBLIC_TOKENS: frozenset[str] = frozenset({
    "*",
    "**",
    "/*",
    "/**",
    "**/*",
    "*/*",
    "*.*",
    "0.0.0.0/0",
    "::/0",
    "public",
    "anyone",
    "all",
    "http://*",
    "https://*",
})

_BARE_TLD_WILDCARD_RE = re.compile(
    r"^(?:[a-z0-9+*.-]+://)?\*\.[a-z0-9-]+(?::\d+)?(?:/.*)?$"
)
_URL_SCHEME_RE = re.compile(r"^([a-z0-9+*.-]+)://(.*)$")

OVERBROAD_IAM_TOKENS: frozenset[str] = frozenset({
    "owner",
    "editor",
    "admin",
    "administrator",
    "token_creator",
    "tokencreator",
    "serviceaccounttokencreator",
    "*",
})

SUBPROCESS_SINKS: frozenset[str] = frozenset({
    "run",
    "Popen",
    "call",
    "check_call",
    "check_output",
})

_STAR_IMPORT_SYMBOLS: dict[str, tuple[str, ...]] = {
    "subprocess": ("run", "Popen", "call", "check_call", "check_output"),
    "os": ("system", "popen", "getenv", "environ"),
    "pickle": ("load", "loads"),
    "_pickle": ("load", "loads"),
    "cPickle": ("load", "loads"),
    "marshal": ("load", "loads"),
    "yaml": ("load", "unsafe_load", "SafeLoader", "CSafeLoader", "BaseLoader", "CBaseLoader"),
    "builtins": ("eval", "exec"),
}

SQL_EXEC_METHODS: frozenset[str] = frozenset({
    "execute",
    "executemany",
    "executescript",
    "raw",
})

SAFE_YAML_LOADERS: frozenset[str] = frozenset({
    "SafeLoader",
    "CSafeLoader",
    "BaseLoader",
    "CBaseLoader",
})

SENSITIVE_SECRET_NAMES: frozenset[str] = frozenset({
    "secret_key",
    "session_secret",
    "api_key",
    "auth_token",
    "access_token",
    "private_key",
    "db_password",
    "password",
    "signing_key",
    "jwt_secret",
    "client_secret",
})

EXEMPT_SECRET_SUFFIXES: tuple[str, ...] = (
    "_field",
    "_name",
    "_header",
    "_env",
    "_var",
    "_label",
    "_prompt",
    "_regex",
    "_pattern",
    "_column",
    "_length",
    "_path",
)

_SQL_CLAUSE_RE = re.compile(
    r"(?i)^\s*(?:SELECT\b|INSERT\s+INTO\b|UPDATE\s+\S+\s+SET\b|"
    r"DELETE\s+FROM\b|DROP\s+(?:TABLE|DATABASE|INDEX|VIEW|SCHEMA)\b|"
    r"ALTER\s+(?:TABLE|DATABASE|INDEX|VIEW|SCHEMA)\b|"
    r"CREATE\s+(?:TABLE|DATABASE|INDEX|VIEW|SCHEMA)\b|"
    r"WITH\s+[A-Za-z_][A-Za-z0-9_]*\s+AS\s*\()"
)

_ALLOW_SINK_RE = re.compile(r"#\s*sec:\s*allow-sink\s*--\s*\S+")
_DIFF_FILE_RE = re.compile(r"^\+\+\+ b/(.+?)\t?$")
_DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_RENAME_TO_PREFIX = "rename to "
_MIN_HARDCODED_SECRET_LEN = 4


def _j(*parts: str) -> str:
    """Joins string fragments so source contains zero literal secret prefixes."""
    return "".join(parts)


def _build_credential_patterns() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Builds high-confidence credential prefix detectors without literal tokens."""
    aws_prefix = _j("AK", "IA")
    gh_prefix = _j("gh", "[pousr]_")
    oauth_prefix = _j("ya", "29", r"\.")
    gkey_prefix = _j("AI", "za")
    sk_prefix = _j("s", "k-")
    pem_pattern = (
        _j("-----BE", "GIN ")
        + r"[A-Z ]*"
        + _j("PRI", "VATE KEY-----")
    )
    return (
        ("AWS access key", re.compile(r"(?<![A-Za-z0-9])" + aws_prefix + r"[0-9A-Z]{16}\b")),
        ("PEM private key", re.compile(pem_pattern)),
        ("GitHub token", re.compile(r"(?<![A-Za-z0-9_])" + gh_prefix + r"[0-9A-Za-z]{16,}")),
        ("OAuth access token", re.compile(r"(?<![A-Za-z0-9_])" + oauth_prefix + r"[0-9A-Za-z_-]{16,}")),
        ("Cloud API key", re.compile(r"(?<![A-Za-z0-9_])" + gkey_prefix + r"[0-9A-Za-z_-]{16,}")),
        ("Secret API token", re.compile(r"(?<![A-Za-z0-9_-])" + sk_prefix + r"[A-Za-z0-9_-]{16,}")),
    )


CREDENTIAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = _build_credential_patterns()


class SecurityUsageError(Exception):
    """Represents a structured CLI, schema, git, or parse error with exit code 2.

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
    """Represents a single deterministic security boundary violation.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `SEC01` through `SEC06`.
        wall: The security boundary category associated with the rule.
        path: The repo-relative file path and optional line location.
        message: The description of the detected security violation.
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
    """Creates a Finding, promoting WARNING to ERROR when `--strict` is set."""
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

    def __init__(self, *args: Any, raw_argv: Sequence[str] = (), **kwargs: Any) -> None:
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
    norm = _normalize_posix(rel_posix_path)
    return any(_compile_glob(pat).match(norm) for pat in patterns)


def _in_skip_dir(rel_posix_path: str) -> bool:
    """Returns True when any parent directory segment belongs to `SKIP_DIRS`."""
    return any(part in SKIP_DIRS for part in Path(rel_posix_path).parts[:-1])


def _run_git(repo: Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Executes a read-only git command inside `repo` with unescaped UTF-8 paths."""
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=false", *args],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def _count_file_lines(file_path: Path) -> int:
    """Counts lines using raw bytes so UTF-8 validation stays in the parser step."""
    try:
        return max(1, len(file_path.read_bytes().splitlines()))
    except OSError:
        return 1


def _strip_git_path(raw: str) -> str:
    """Normalizes a git diff/ls-files path, stripping trailing tab or outer quotes."""
    cleaned = raw.rstrip("\r\n")
    if cleaned.endswith("\t"):
        cleaned = cleaned[:-1]
    if len(cleaned) >= 2 and cleaned[0] == '"' and cleaned[-1] == '"':
        cleaned = cleaned[1:-1]
    return _normalize_posix(cleaned)


def _parse_unified_zero_diff(diff_text: str) -> tuple[dict[str, set[int]], set[str]]:
    """Extracts changed 1-based line numbers and renamed destination paths."""
    changed: dict[str, set[int]] = {}
    renamed: set[str] = set()
    current_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith(_RENAME_TO_PREFIX):
            dest = _strip_git_path(line[len(_RENAME_TO_PREFIX) :])
            if dest:
                renamed.add(dest)
            continue
        if line.startswith("+++ "):
            match = _DIFF_FILE_RE.match(line)
            current_file = _strip_git_path(match.group(1)) if match else None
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


def _portable_path_label(raw: str) -> str:
    """Returns a host-path-free display label for CLI error messages."""
    path = Path(raw)
    if path.is_absolute():
        return path.name or "<path>"
    return raw


def _resolve_git_root(repo: Path) -> Path:
    """Verifies `repo` is inside a git working tree and returns its root path."""
    inside = _run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip().lower() != "true":
        raise SecurityUsageError(
            "NOT_A_GIT_REPO",
            "`--diff-only` requires a git repository under `--repo`.",
            "Run inside a git repository or pass `--changed-files <csv>` explicitly.",
        )
    top_proc = _run_git(repo, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0 or not top_proc.stdout.strip():
        raise SecurityUsageError(
            "GIT_TOPLEVEL_ERROR",
            "Failed to resolve git repository root for `--repo`.",
            "Verify git repository integrity or pass `--changed-files <csv>`.",
        )
    return Path(top_proc.stdout.strip()).resolve()


def _fetch_git_diff_outputs(repo: Path, base_ref: str) -> tuple[list[str], bool]:
    """Returns unified=0 diff texts and whether 0-commit fallback was triggered."""
    ref_check = _run_git(repo, ["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"])
    if ref_check.returncode == 0:
        proc = _run_git(
            repo,
            ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0", base_ref],
        )
        if proc.returncode != 0:
            raise SecurityUsageError(
                "GIT_DIFF_FAILED",
                proc.stderr.strip() or f"git diff against {base_ref!r} failed.",
                "Verify `--base-ref` points to a valid commit or ref.",
            )
        return [proc.stdout], False

    if base_ref != "HEAD":
        raise SecurityUsageError(
            "INVALID_BASE_REF",
            f"Git base ref {base_ref!r} does not exist.",
            "Pass an existing git ref to `--base-ref` (e.g., `HEAD` or `main`).",
        )

    commits_probe = _run_git(repo, ["rev-list", "-n", "1", "--all"])
    if commits_probe.returncode == 0 and not commits_probe.stdout.strip():
        outputs: list[str] = []
        for extra in (["--cached"], []):
            proc = _run_git(
                repo,
                ["diff", "-M", "--no-color", "--no-ext-diff", *extra, "--unified=0"],
            )
            if proc.returncode == 0:
                outputs.append(proc.stdout)
        return outputs, True

    raise SecurityUsageError(
        "INVALID_BASE_REF",
        f"Git base ref {base_ref!r} could not be resolved.",
        "Pass an existing commit or branch to `--base-ref`.",
    )


def _map_git_path_to_repo(
    git_root: Path,
    repo_resolved: Path,
    git_rel_str: str,
) -> tuple[str, Path] | None:
    """Maps a git-root-relative path to an in-repo file, skipping external symlinks."""
    candidate = git_root / git_rel_str
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        return None
    if not resolved.is_file() or not resolved.is_relative_to(repo_resolved):
        return None
    try:
        rel_to_repo = candidate.relative_to(repo_resolved).as_posix()
    except ValueError:
        rel_to_repo = resolved.relative_to(repo_resolved).as_posix()
    return _normalize_posix(rel_to_repo), candidate


def _collect_git_diff_lines(repo: Path, base_ref: str) -> dict[str, set[int]]:
    """Collects changed lines from tracked diff, renames, and untracked files."""
    git_root = _resolve_git_root(repo)
    repo_resolved = repo.resolve()

    diff_outputs, is_zero_commit = _fetch_git_diff_outputs(repo_resolved, base_ref)
    repo_changed: dict[str, set[int]] = {}
    for diff_text in diff_outputs:
        parsed_lines, parsed_renamed = _parse_unified_zero_diff(diff_text)
        for git_rel, lines in parsed_lines.items():
            mapped = _map_git_path_to_repo(git_root, repo_resolved, git_rel)
            if mapped is None:
                continue
            rel_repo, full_path = mapped
            if is_zero_commit:
                all_lines = set(range(1, _count_file_lines(full_path) + 1))
                repo_changed.setdefault(rel_repo, set()).update(all_lines)
            else:
                repo_changed.setdefault(rel_repo, set()).update(lines or {1})
        for git_rel in parsed_renamed:
            mapped = _map_git_path_to_repo(git_root, repo_resolved, git_rel)
            if mapped is None:
                continue
            rel_repo, full_path = mapped
            all_lines = set(range(1, _count_file_lines(full_path) + 1))
            repo_changed.setdefault(rel_repo, set()).update(all_lines)

    untracked_proc = _run_git(
        repo_resolved,
        ["ls-files", "--others", "--exclude-standard", "--full-name", "--", "."],
    )
    if untracked_proc.returncode != 0:
        raise SecurityUsageError(
            "GIT_LS_FILES_FAILED",
            untracked_proc.stderr.strip() or "Failed to list untracked files.",
            "Verify git repository state or pass `--changed-files <csv>`.",
        )

    for raw in untracked_proc.stdout.splitlines():
        git_rel = _strip_git_path(raw)
        if not git_rel:
            continue
        mapped = _map_git_path_to_repo(git_root, repo_resolved, git_rel)
        if mapped is None:
            continue
        rel_repo, full_path = mapped
        all_lines = set(range(1, _count_file_lines(full_path) + 1))
        repo_changed.setdefault(rel_repo, set()).update(all_lines)

    return repo_changed


def _collect_explicit_changed_files(
    repo: Path,
    changed_files_csv: str,
) -> dict[str, set[int]]:
    """Normalizes `--changed-files` CSV entries to repo-relative line sets (fail-closed)."""
    tokens = [raw.strip() for raw in changed_files_csv.split(",") if raw.strip()]
    if not tokens:
        raise SecurityUsageError(
            "INVALID_CHANGED_FILES",
            "`--changed-files` must specify at least one non-empty file path.",
            "Provide one or more comma-separated repo-relative paths, or omit `--changed-files`.",
        )

    repo_resolved = repo.resolve()
    result: dict[str, set[int]] = {}
    for token in tokens:
        label = _portable_path_label(token)
        candidate = Path(token)
        if not candidate.is_absolute():
            candidate = repo_resolved / _normalize_posix(token)
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as err:
            raise SecurityUsageError(
                "CHANGED_FILE_NOT_FOUND",
                f"Changed file {label!r} does not exist inside `--repo`.",
                "Verify every path passed to `--changed-files` exists inside `--repo`.",
            ) from err
        if not resolved.is_relative_to(repo_resolved):
            raise SecurityUsageError(
                "CHANGED_FILE_OUTSIDE_REPO",
                f"Changed file {label!r} resolves outside `--repo`.",
                "Provide repo-relative paths strictly inside `--repo` to `--changed-files`.",
            )
        if not resolved.is_file():
            raise SecurityUsageError(
                "INVALID_CHANGED_FILES",
                f"Changed file {label!r} is not a regular file.",
                "Pass file paths (not directories) to `--changed-files`.",
            )
        rel_repo = resolved.relative_to(repo_resolved).as_posix()
        result[rel_repo] = set(range(1, _count_file_lines(resolved) + 1))
    return result


def _reject_nonfinite_json(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (`NaN`, `Infinity`, `-Infinity`)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _validate_str_list(value: Any, field_path: str) -> None:
    """Validates that `value` is a JSON array of strings."""
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise SecurityUsageError(
            "MANIFEST_INVALID_SCHEMA",
            f"`{field_path}` must be a JSON array of strings.",
            f"Update `{field_path}` in `agent_security.json` to an array of strings.",
        )


def _validate_tool_entry(tool: Any, field_path: str) -> None:
    """Validates structural types of one tool object in `agent_security.json`."""
    if not isinstance(tool, dict):
        raise SecurityUsageError(
            "MANIFEST_INVALID_SCHEMA",
            f"`{field_path}` must be a JSON object.",
            "Declare every tool entry as a JSON object with `name` and `capabilities`.",
        )
    for str_key in ("name", "approval_gate"):
        if str_key in tool and tool[str_key] is not None and not isinstance(tool[str_key], str):
            raise SecurityUsageError(
                "MANIFEST_INVALID_SCHEMA",
                f"`{field_path}.{str_key}` must be a string.",
                f"Set `{field_path}.{str_key}` to a string value.",
            )
    for bool_key in ("enabled", "mutating", "destructive", "requires_approval", "public_access"):
        if bool_key in tool and not isinstance(tool[bool_key], bool):
            raise SecurityUsageError(
                "MANIFEST_INVALID_SCHEMA",
                f"`{field_path}.{bool_key}` must be a boolean.",
                f"Set `{field_path}.{bool_key}` to `true` or `false`.",
            )
    for list_key in ("capabilities", "allowlist", "iam_roles"):
        if list_key in tool and tool[list_key] is not None:
            _validate_str_list(tool[list_key], f"{field_path}.{list_key}")


def _validate_manifest_schema(data: dict[str, Any]) -> None:
    """Validates structural container types in `agent_security.json` (fail-closed)."""
    if "agent_id" in data and data["agent_id"] is not None and not isinstance(data["agent_id"], str):
        raise SecurityUsageError(
            "MANIFEST_INVALID_SCHEMA",
            "`agent_id` must be a string.",
            "Set `agent_id` to a non-empty identifier string.",
        )
    for list_key in ("exempt_paths", "egress_allowlist", "path_allowlist"):
        if list_key in data and data[list_key] is not None:
            _validate_str_list(data[list_key], list_key)

    if "tools" in data:
        if not isinstance(data["tools"], list):
            raise SecurityUsageError(
                "MANIFEST_INVALID_SCHEMA",
                "`tools` must be a JSON array of tool objects.",
                "Set `tools` to a list of tool objects in `agent_security.json`.",
            )
        for idx, tool in enumerate(data["tools"]):
            _validate_tool_entry(tool, f"tools[{idx}]")

    if "agents" in data:
        if not isinstance(data["agents"], list):
            raise SecurityUsageError(
                "MANIFEST_INVALID_SCHEMA",
                "`agents` must be a JSON array of agent scope objects.",
                "Set `agents` to a list of `{id, tools}` objects in `agent_security.json`.",
            )
        for aidx, agent in enumerate(data["agents"]):
            if not isinstance(agent, dict):
                raise SecurityUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`agents[{aidx}]` must be a JSON object.",
                    "Declare each entry in `agents[]` as an object with `id` and `tools`.",
                )
            if "id" in agent and agent["id"] is not None and not isinstance(agent["id"], str):
                raise SecurityUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`agents[{aidx}].id` must be a string.",
                    "Set each agent's `id` to a string identifier.",
                )
            if "tools" in agent:
                if not isinstance(agent["tools"], list):
                    raise SecurityUsageError(
                        "MANIFEST_INVALID_SCHEMA",
                        f"`agents[{aidx}].tools` must be a JSON array of tool objects.",
                        "Declare each agent's `tools` as a JSON array of tool objects.",
                    )
                for tidx, tool in enumerate(agent["tools"]):
                    _validate_tool_entry(tool, f"agents[{aidx}].tools[{tidx}]")

    if "trust_boundaries" in data and data["trust_boundaries"] is not None:
        if not isinstance(data["trust_boundaries"], list):
            raise SecurityUsageError(
                "MANIFEST_INVALID_SCHEMA",
                "`trust_boundaries` must be a JSON array of trust-boundary objects.",
                "Set `trust_boundaries` to a JSON array of `{name, data_flow, stride_mitigations}` objects.",
            )
        for bidx, boundary in enumerate(data["trust_boundaries"]):
            if not isinstance(boundary, dict):
                raise SecurityUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`trust_boundaries[{bidx}]` must be a JSON object.",
                    "Declare each trust boundary as a JSON object.",
                )
            for str_key in ("name", "data_flow"):
                if (
                    str_key in boundary
                    and boundary[str_key] is not None
                    and not isinstance(boundary[str_key], str)
                ):
                    raise SecurityUsageError(
                        "MANIFEST_INVALID_SCHEMA",
                        f"`trust_boundaries[{bidx}].{str_key}` must be a string.",
                        f"Set `trust_boundaries[{bidx}].{str_key}` to a descriptive string.",
                    )
            if "stride_mitigations" in boundary and boundary["stride_mitigations"] is not None:
                _validate_str_list(
                    boundary["stride_mitigations"],
                    f"trust_boundaries[{bidx}].stride_mitigations",
                )


def _resolve_manifest_path(repo: Path, explicit_manifest: str | None) -> Path | None:
    """Resolves explicit (repo-first for relative paths) or auto-discovered manifest."""
    repo_resolved = repo.resolve()
    if explicit_manifest is None:
        candidate = repo_resolved / "agent_security.json"
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            return None
        if not resolved.is_file() or not resolved.is_relative_to(repo_resolved):
            return None
        return resolved

    label = _portable_path_label(explicit_manifest)
    mpath = Path(explicit_manifest)
    candidates: list[Path] = [mpath] if mpath.is_absolute() else [repo_resolved / mpath, mpath]

    saw_unreadable = False
    for cand in candidates:
        try:
            resolved = cand.resolve(strict=True)
        except FileNotFoundError:
            continue
        except OSError:
            saw_unreadable = True
            continue
        if resolved.is_file():
            return resolved

    if saw_unreadable:
        raise SecurityUsageError(
            "MANIFEST_UNREADABLE",
            f"Unable to resolve security manifest {label!r}.",
            "Verify `--manifest` points to a readable regular JSON file without symlink loops.",
        )
    raise SecurityUsageError(
        "MANIFEST_NOT_FOUND",
        f"Security manifest not found or not a regular file: {label!r}",
        "Create `agent_security.json` or pass an existing file to `--manifest`.",
    )


def _load_manifest(
    repo: Path,
    explicit_manifest: str | None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Loads explicit or auto-discovered `agent_security.json` with strict validation."""
    resolved = _resolve_manifest_path(repo, explicit_manifest)
    if resolved is None:
        return None, None

    try:
        raw_text = resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError as err:
        raise SecurityUsageError(
            "MANIFEST_UNREADABLE",
            f"Manifest {resolved.name} is not valid UTF-8: {err}",
            "Ensure `agent_security.json` is readable UTF-8 text.",
        ) from err
    except OSError as err:
        detail = err.strerror or type(err).__name__
        raise SecurityUsageError(
            "MANIFEST_UNREADABLE",
            f"Unable to read manifest {resolved.name}: {detail}",
            "Ensure `agent_security.json` is readable UTF-8 text.",
        ) from err

    try:
        data = json.loads(raw_text, parse_constant=_reject_nonfinite_json)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise SecurityUsageError(
            "MANIFEST_INVALID_JSON",
            f"Malformed JSON in security manifest {resolved.name}: {err}",
            "Fix JSON syntax errors or non-standard constants in `agent_security.json`.",
        ) from err

    if not isinstance(data, dict):
        raise SecurityUsageError(
            "MANIFEST_INVALID_SCHEMA",
            "Security manifest root must be a JSON object.",
            "Wrap security configuration fields inside a top-level JSON object `{...}`.",
        )

    _validate_manifest_schema(data)
    try:
        rel_display = resolved.relative_to(repo.resolve()).as_posix()
    except ValueError:
        rel_display = resolved.name
    return data, rel_display


def _is_wildcard_segment(seg: str) -> bool:
    """Returns True when a single POSIX path segment matches arbitrary names."""
    return seg in {"*", "**", "*.*"} or (bool(seg) and set(seg) <= {"*", "?"})


def _is_wildcard_or_public(entry: str) -> bool:
    """Returns True if an allowlist/scope entry is empty, public, root-wide, or wildcard."""
    cleaned = entry.strip().lower()
    if not cleaned:
        return True
    if cleaned in WILDCARD_OR_PUBLIC_TOKENS:
        return True

    url_match = _URL_SCHEME_RE.match(cleaned)
    if url_match:
        scheme, remainder = url_match.group(1), url_match.group(2)
        if "*" in scheme:
            return True
        host_part = remainder.split("/", 1)[0]
        if host_part.startswith("["):
            host = host_part.split("]", 1)[0].lstrip("[")
        else:
            host = host_part.rsplit(":", 1)[0]
        if not host or host in {"*", "**", "*.*", "0.0.0.0", "::", "0.0.0.0/0", "::/0"}:
            return True
        if _BARE_TLD_WILDCARD_RE.match(host) or _is_wildcard_segment(host):
            return True
        return False

    if _BARE_TLD_WILDCARD_RE.match(cleaned):
        return True

    norm = cleaned.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    norm = norm.strip("/")
    if not norm or norm == "." or norm in WILDCARD_OR_PUBLIC_TOKENS:
        return True

    segments = [seg for seg in norm.split("/") if seg and seg != "."]
    if not segments:
        return True
    if all(_is_wildcard_segment(seg) for seg in segments):
        return True
    return False


def _has_valid_scoped_allowlist(allowlist: Any) -> bool:
    """Returns True when `allowlist` is a non-empty list with zero wildcard/public items."""
    if not isinstance(allowlist, list) or not allowlist:
        return False
    return all(isinstance(item, str) and not _is_wildcard_or_public(item) for item in allowlist)


def _has_approval_gate(tool: dict[str, Any]) -> bool:
    """Returns True when a tool requires approval and names a non-empty approval gate."""
    gate = tool.get("approval_gate")
    return (
        tool.get("requires_approval") is True
        and isinstance(gate, str)
        and bool(gate.strip())
    )


def _normalized_caps(tool: dict[str, Any]) -> set[str]:
    """Returns lowercase capability strings declared on a tool."""
    raw = tool.get("capabilities") or []
    return {cap.strip().lower() for cap in raw if isinstance(cap, str) and cap.strip()}


def _is_overbroad_iam_role(role: str) -> bool:
    """Returns True when an IAM role grants wildcard, admin, owner, editor, or token creation."""
    raw = role.strip()
    if not raw or "*" in raw:
        return True
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", spaced)
    low = spaced.lower()
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", low) if tok]
    if any(tok in OVERBROAD_IAM_TOKENS for tok in tokens):
        return True
    joined = "_".join(tokens)
    if "token_creator" in joined or "tokencreator" in low:
        return True
    return False


def _iter_agent_scopes(manifest: dict[str, Any]) -> list[tuple[str, list[dict[str, Any]]]]:
    """Extracts merged `(scope_id, tools_list)` pairs across top-level `tools` and `agents[]`."""
    merged: dict[str, list[dict[str, Any]]] = {}
    display_ids: dict[str, str] = {}

    def _add_scope(raw_id: str, tools: Sequence[dict[str, Any]]) -> None:
        clean_id = raw_id.strip() or "default"
        key = clean_id.lower()
        if key not in merged:
            merged[key] = []
            display_ids[key] = clean_id
        merged[key].extend(tools)

    if "tools" in manifest:
        scope_id = str(manifest.get("agent_id") or "default").strip() or "default"
        _add_scope(scope_id, manifest["tools"])
    for idx, agent in enumerate(manifest.get("agents", [])):
        aid = str(agent.get("id") or f"agents[{idx}]").strip() or f"agents[{idx}]"
        _add_scope(aid, agent.get("tools", []))

    return [(display_ids[key], tools) for key, tools in merged.items()]


def _check_sec01_trifecta(
    scopes: Sequence[tuple[str, list[dict[str, Any]]]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates SEC01 Lethal Trifecta across each agent scope."""
    findings: list[Finding] = []
    for scope_id, tools in scopes:
        enabled_tools = [t for t in tools if t.get("enabled", True) is not False]
        has_private = False
        has_untrusted = False
        egress_tools: list[dict[str, Any]] = []

        for tool in enabled_tools:
            caps = _normalized_caps(tool)
            if caps & PRIVATE_DATA_CAPS:
                has_private = True
            if caps & UNTRUSTED_CONTENT_CAPS:
                has_untrusted = True
            if caps & EXTERNAL_EGRESS_CAPS:
                egress_tools.append(tool)

        if not (has_private and has_untrusted and egress_tools):
            continue

        unguarded: list[str] = []
        for tool in egress_tools:
            if not (_has_approval_gate(tool) and _has_valid_scoped_allowlist(tool.get("allowlist"))):
                unguarded.append(str(tool.get("name") or "<unnamed-tool>"))

        if unguarded:
            tool_list = ", ".join(unguarded)
            findings.append(
                _make_finding(
                    "ERROR",
                    "SEC01",
                    "W5-AgentHarness",
                    manifest_display,
                    (
                        f"Lethal Trifecta detected in agent scope `{scope_id}`: combines "
                        "private data, untrusted content, and unguarded external egress/mutation "
                        f"tool(s) ({tool_list})."
                    ),
                    (
                        "Break the Lethal Trifecta by splitting private-data reading, untrusted "
                        "content ingestion, and external egress into isolated agents, or enforce "
                        "`requires_approval: true`, a non-empty `approval_gate`, and a concrete "
                        "non-wildcard `allowlist` on every external egress/mutation tool."
                    ),
                    strict=strict,
                )
            )
    return findings


def _check_sec05_mutating_tools(
    scopes: Sequence[tuple[str, list[dict[str, Any]]]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates SEC05 allowlist and approval gate requirements for write/destructive tools."""
    findings: list[Finding] = []
    for scope_id, tools in scopes:
        for idx, tool in enumerate(tools):
            if tool.get("enabled", True) is False:
                continue
            tname = str(tool.get("name") or f"tools[{idx}]")
            caps = _normalized_caps(tool)
            is_destructive = (
                tool.get("destructive") is True
                or bool(caps & APPROVAL_REQUIRED_CAPS)
            )
            is_mutating = (
                tool.get("mutating") is True
                or is_destructive
                or bool(caps & WRITE_DESTRUCTIVE_CAPS)
            )
            if not is_mutating:
                continue

            missing: list[str] = []
            if not _has_valid_scoped_allowlist(tool.get("allowlist")):
                missing.append("a non-empty non-wildcard `allowlist`")
            if is_destructive and not _has_approval_gate(tool):
                missing.append("`requires_approval: true` with a non-empty `approval_gate`")

            if missing:
                missing_text = " and ".join(missing)
                findings.append(
                    _make_finding(
                        "ERROR",
                        "SEC05",
                        "W5-AgentHarness",
                        manifest_display,
                        (
                            f"Mutating/destructive tool `{tname}` in scope `{scope_id}` "
                            f"is missing {missing_text}."
                        ),
                        (
                            f"Restrict `{tname}` with a narrow non-wildcard `allowlist` "
                            "and require explicit human/policy approval (`requires_approval: true` "
                            "and non-empty `approval_gate`) for destructive or external mutations."
                        ),
                        strict=strict,
                    )
                )
    return findings


def _check_sec06_boundaries(
    manifest: dict[str, Any],
    scopes: Sequence[tuple[str, list[dict[str, Any]]]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates SEC06 threat-model boundaries, allowlist hygiene, public access, and IAM."""
    findings: list[Finding] = []
    boundaries = manifest.get("trust_boundaries")
    if not boundaries:
        findings.append(
            _make_finding(
                "WARNING",
                "SEC06",
                "W2-Parity",
                manifest_display,
                "Manifest omits `trust_boundaries` threat-model declarations.",
                (
                    "Add at least one `trust_boundaries` entry documenting `name`, "
                    "`data_flow`, and valid STRIDE `stride_mitigations`."
                ),
                strict=strict,
            )
        )
    else:
        for idx, entry in enumerate(boundaries):
            bname = (entry.get("name") or "").strip() if isinstance(entry.get("name"), str) else ""
            flow = (
                (entry.get("data_flow") or "").strip()
                if isinstance(entry.get("data_flow"), str)
                else ""
            )
            mitigations = entry.get("stride_mitigations")
            invalid_stride = (
                not isinstance(mitigations, list)
                or not mitigations
                or any(
                    not isinstance(m, str) or m.strip().lower() not in VALID_STRIDE_CATEGORIES
                    for m in mitigations
                )
            )
            if not bname or not flow or invalid_stride:
                findings.append(
                    _make_finding(
                        "WARNING",
                        "SEC06",
                        "W2-Parity",
                        manifest_display,
                        (
                            f"Trust boundary `trust_boundaries[{idx}]` is incomplete or contains "
                            "invalid STRIDE categories."
                        ),
                        (
                            "Provide non-empty `name`, `data_flow`, and `stride_mitigations` "
                            "using valid STRIDE tags (`spoofing`, `tampering`, `repudiation`, "
                            "`information_disclosure`, `denial_of_service`, `elevation_of_privilege`)."
                        ),
                        strict=strict,
                    )
                )

    for scope_key in ("egress_allowlist", "path_allowlist"):
        items = manifest.get(scope_key)
        if not items:
            continue
        bad_entries = [entry for entry in items if _is_wildcard_or_public(entry)]
        if bad_entries:
            findings.append(
                _make_finding(
                    "WARNING",
                    "SEC06",
                    "W2-Parity",
                    manifest_display,
                    f"`{scope_key}` contains overly permissive wildcard/public entries: {bad_entries}.",
                    (
                        f"Replace wildcard or public entries in `{scope_key}` with concrete "
                        "hostnames or scoped directory globs (e.g., `api.example.com`, `src/**`)."
                    ),
                    strict=strict,
                )
            )

    for scope_id, tools in scopes:
        for idx, tool in enumerate(tools):
            tname = str(tool.get("name") or f"tools[{idx}]")
            if tool.get("public_access") is True:
                findings.append(
                    _make_finding(
                        "WARNING",
                        "SEC06",
                        "W2-Parity",
                        manifest_display,
                        f"Tool `{tname}` in scope `{scope_id}` enables `public_access: true`.",
                        (
                            f"Set `public_access: false` on `{tname}` and enforce authenticated, "
                            "least-privilege access controls instead of public/anyone-with-link exposure."
                        ),
                        strict=strict,
                    )
                )
            roles = tool.get("iam_roles") or []
            bad_roles = [r for r in roles if _is_overbroad_iam_role(r)]
            if bad_roles:
                findings.append(
                    _make_finding(
                        "WARNING",
                        "SEC06",
                        "W2-Parity",
                        manifest_display,
                        (
                            f"Tool `{tname}` in scope `{scope_id}` requests over-broad IAM "
                            f"role(s): {bad_roles}."
                        ),
                        (
                            f"Replace broad IAM roles on `{tname}` with narrow least-privilege "
                            "roles scoped only to the specific resource and action required."
                        ),
                        strict=strict,
                    )
                )
    return findings


def _audit_manifest(
    manifest: dict[str, Any],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates SEC01, SEC05, and SEC06 against `agent_security.json`."""
    scopes = _iter_agent_scopes(manifest)
    findings = _check_sec01_trifecta(scopes, manifest_display, strict=strict)
    findings.extend(_check_sec05_mutating_tools(scopes, manifest_display, strict=strict))
    findings.extend(_check_sec06_boundaries(manifest, scopes, manifest_display, strict=strict))
    return findings


def _discover_python_files(repo: Path) -> list[str]:
    """Walks `repo` returning sorted in-repo `.py` paths, skipping broken/external symlinks."""
    repo_resolved = repo.resolve()
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(repo_resolved):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = Path(dirpath)
        for fname in sorted(filenames):
            if not fname.endswith(".py"):
                continue
            candidate = base / fname
            try:
                resolved = candidate.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_file() or not resolved.is_relative_to(repo_resolved):
                continue
            files.append(candidate.relative_to(repo_resolved).as_posix())
    return sorted(files)


def _select_python_files(
    repo: Path,
    diff_line_map: dict[str, set[int]] | None,
) -> list[str]:
    """Selects repo-relative `.py` files to audit, enforcing `SKIP_DIRS` consistently."""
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


def _iter_ast_nodes_iterative(root: ast.AST) -> list[ast.AST]:
    """Traverses an AST iteratively (RecursionError-safe) in preorder."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = [root]
    while stack:
        current = stack.pop()
        nodes.append(current)
        children = list(ast.iter_child_nodes(current))
        for child in reversed(children):
            stack.append(child)
    return nodes


@dataclasses.dataclass
class _ImportMap:
    """Tracks imported module aliases and direct symbol imports for AST analysis."""

    module_aliases: dict[str, str] = dataclasses.field(default_factory=dict)
    symbol_aliases: dict[str, tuple[str, str]] = dataclasses.field(default_factory=dict)


def _collect_imports(nodes: Sequence[ast.AST]) -> _ImportMap:
    """Extracts module and symbol import aliases (including star imports) from AST nodes."""
    imap = _ImportMap()
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    imap.module_aliases[alias.asname] = alias.name
                else:
                    top = alias.name.split(".", 1)[0]
                    imap.module_aliases[top] = top
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            mod = node.module
            for alias in node.names:
                if alias.name == "*":
                    for star_sym in _STAR_IMPORT_SYMBOLS.get(mod, ()):
                        imap.symbol_aliases[star_sym] = (mod, star_sym)
                    continue
                local = alias.asname or alias.name
                imap.symbol_aliases[local] = (mod, alias.name)
    return imap


def _resolve_call_target(func: ast.AST, imap: _ImportMap) -> tuple[str | None, str | None]:
    """Resolves a call target to `(canonical_module, symbol_name)` when statically known."""
    if isinstance(func, ast.Name):
        if func.id in imap.symbol_aliases:
            return imap.symbol_aliases[func.id]
        return None, func.id

    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name):
            base = func.value.id
            if base in imap.module_aliases:
                return imap.module_aliases[base], func.attr
            if base in imap.symbol_aliases:
                mod, sym = imap.symbol_aliases[base]
                return f"{mod}.{sym}", func.attr
        elif (
            isinstance(func.value, ast.Attribute)
            and isinstance(func.value.value, ast.Name)
            and func.value.value.id in imap.module_aliases
        ):
            mod = imap.module_aliases[func.value.value.id]
            return f"{mod}.{func.value.attr}", func.attr
    return None, None


def _kwarg_node(call: ast.Call, key: str) -> ast.AST | None:
    """Returns keyword argument value AST node matching `key` (including `**dict` unpacking)."""
    for kw in call.keywords:
        if kw.arg == key:
            return kw.value
    for kw in reversed(call.keywords):
        if kw.arg is not None:
            continue
        if isinstance(kw.value, ast.Dict):
            for k_node, v_node in zip(reversed(kw.value.keys), reversed(kw.value.values)):
                if isinstance(k_node, ast.Constant) and k_node.value == key:
                    return v_node
        elif (
            isinstance(kw.value, ast.Call)
            and isinstance(kw.value.func, ast.Name)
            and kw.value.func.id == "dict"
        ):
            for sub_kw in reversed(kw.value.keywords):
                if sub_kw.arg == key:
                    return sub_kw.value
    return None


def _has_allow_sink_comment(
    node: ast.AST,
    source_lines: Sequence[str],
) -> bool:
    """Returns True when the node's source span contains `# sec: allow-sink -- <reason>`."""
    start = max(1, getattr(node, "lineno", 1))
    end = max(start, getattr(node, "end_lineno", start) or start)
    for ln in range(start, min(end, len(source_lines)) + 1):
        if _ALLOW_SINK_RE.search(source_lines[ln - 1]):
            return True
    return False


def _is_safe_yaml_loader_node(node: ast.AST | None, imap: _ImportMap) -> bool:
    """Returns True when `node` references yaml's SafeLoader/CSafeLoader/BaseLoader."""
    if node is None:
        return False
    if isinstance(node, ast.Name):
        if node.id in imap.symbol_aliases:
            mod, sym = imap.symbol_aliases[node.id]
            return mod == "yaml" and sym in SAFE_YAML_LOADERS
        return node.id in SAFE_YAML_LOADERS
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        mod = imap.module_aliases.get(node.value.id, node.value.id)
        return mod == "yaml" and node.attr in SAFE_YAML_LOADERS
    return False


def _classify_dangerous_sink(call: ast.Call, imap: _ImportMap) -> tuple[str, str] | None:
    """Classifies SEC02 dangerous sink calls, returning `(sink_desc, remediation)` or None."""
    mod, sym = _resolve_call_target(call.func, imap)

    if mod == "subprocess" and sym in SUBPROCESS_SINKS:
        shell_node = _kwarg_node(call, "shell")
        if isinstance(shell_node, ast.Constant) and bool(shell_node.value):
            return (
                f"`subprocess.{sym}(..., shell=True)`",
                "Pass an argument list with `shell=False` instead of invoking a shell string.",
            )
        return None

    if (mod is None or mod == "builtins") and sym in ("eval", "exec"):
        # Avoid false positives on arbitrary non-builtin method calls like `cursor.exec(...)`.
        if isinstance(call.func, ast.Name) or mod == "builtins":
            return (
                f"builtin `{sym}(...)`",
                f"Remove `{sym}(...)` and replace with an explicit parser, dispatch table, or `ast.literal_eval`.",
            )
        return None

    if mod == "os" and sym in ("system", "popen"):
        return (
            f"`os.{sym}(...)`",
            f"Replace `os.{sym}(...)` with `subprocess.run([...], shell=False, check=True)` using an argv list.",
        )

    if mod in ("pickle", "_pickle", "cPickle") and sym in ("load", "loads"):
        return (
            f"`{mod}.{sym}(...)`",
            "Replace unsafe pickle deserialization with structured JSON (`json.loads`) and schema validation.",
        )

    if mod == "marshal" and sym in ("load", "loads"):
        return (
            f"`marshal.{sym}(...)`",
            "Replace `marshal` deserialization on untrusted payloads with validated JSON.",
        )

    if mod == "yaml" and sym in ("load", "unsafe_load"):
        if sym == "unsafe_load":
            return (
                "`yaml.unsafe_load(...)`",
                "Replace `yaml.unsafe_load(...)` with `yaml.safe_load(...)` or `yaml.load(..., Loader=yaml.SafeLoader)`.",
            )
        loader_node = _kwarg_node(call, "Loader")
        if loader_node is None and len(call.args) >= 2:
            loader_node = call.args[1]
        if not _is_safe_yaml_loader_node(loader_node, imap):
            return (
                "`yaml.load(...)` without a safe Loader",
                "Use `yaml.safe_load(...)` or pass `Loader=yaml.SafeLoader` explicitly.",
            )
    return None


def _check_sec02_sinks(
    nodes: Sequence[ast.AST],
    imap: _ImportMap,
    rel_posix_path: str,
    source_lines: Sequence[str],
    changed_lines: set[int] | None,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates SEC02 dangerous execution and deserialization sinks."""
    findings: list[Finding] = []
    for node in nodes:
        if not isinstance(node, ast.Call):
            continue
        end_ln = getattr(node, "end_lineno", node.lineno)
        if not _span_intersects(node.lineno, end_ln, changed_lines):
            continue
        sink = _classify_dangerous_sink(node, imap)
        if sink is None:
            continue
        if _has_allow_sink_comment(node, source_lines):
            continue
        sink_desc, remediation = sink
        findings.append(
            _make_finding(
                "ERROR",
                "SEC02",
                "W5-AgentHarness",
                f"{rel_posix_path}:{node.lineno}",
                f"Dangerous execution/deserialization sink {sink_desc} detected.",
                remediation,
                strict=strict,
            )
        )
    return findings


def _analyze_dynamic_sql_expr(
    expr: ast.AST,
    local_strings: dict[str, tuple[bool, str, int, int]] | None = None,
) -> tuple[bool, str, list[tuple[int, int]]]:
    """Returns `(is_dynamic, reconstructed_text, ref_spans)` iteratively for a string expr."""
    bindings = local_strings or {}
    parts: list[str] = []
    ref_spans: list[tuple[int, int]] = []
    has_dynamic = False
    stack: list[ast.AST] = [expr]

    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            parts.append(cur.value)
        elif isinstance(cur, ast.Name):
            if cur.id in bindings:
                v_dyn, v_txt, v_start, v_end = bindings[cur.id]
                has_dynamic = has_dynamic or v_dyn
                parts.append(v_txt)
                ref_spans.append((v_start, v_end))
            elif cur is not expr:
                has_dynamic = True
                parts.append("__EXPR__")
            else:
                return False, "", []
        elif isinstance(cur, ast.JoinedStr):
            for value in reversed(cur.values):
                stack.append(value)
        elif isinstance(cur, ast.FormattedValue):
            has_dynamic = True
            if isinstance(cur.value, ast.Name) and cur.value.id in bindings:
                _, v_txt, v_start, v_end = bindings[cur.value.id]
                parts.append(v_txt)
                ref_spans.append((v_start, v_end))
            else:
                parts.append("__EXPR__")
        elif isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            stack.append(cur.right)
            stack.append(cur.left)
        elif isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Mod):
            has_dynamic = True
            stack.append(cur.left)
        elif (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Attribute)
            and cur.func.attr == "format"
        ):
            has_dynamic = True
            stack.append(cur.func.value)
        elif cur is not expr:
            has_dynamic = True
            parts.append("__EXPR__")
        else:
            return False, "", []

    return has_dynamic, "".join(parts), ref_spans


def _iter_scope_blocks(tree: ast.Module) -> list[Sequence[ast.stmt]]:
    """Collects statement lists for module and every function/async function iteratively."""
    scopes: list[Sequence[ast.stmt]] = [tree.body]
    stack: list[ast.AST] = list(reversed(tree.body))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scopes.append(node.body)
        for child in reversed(list(ast.iter_child_nodes(node))):
            stack.append(child)
    return scopes


def _iter_statements_in_scope(stmts: Sequence[ast.stmt]) -> list[ast.stmt]:
    """Flattens statements inside one scope without crossing nested defs/classes."""
    ordered: list[ast.stmt] = []
    stack: list[ast.stmt] = list(reversed(stmts))
    while stack:
        stmt = stack.pop()
        ordered.append(stmt)
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        child_stmts: list[ast.stmt] = []
        for field in ("body", "orelse", "finalbody"):
            sub = getattr(stmt, field, None)
            if isinstance(sub, list):
                child_stmts.extend(s for s in sub if isinstance(s, ast.stmt))
        if isinstance(stmt, ast.Try):
            for handler in stmt.handlers:
                child_stmts.extend(handler.body)
        if hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar):
            for handler in stmt.handlers:
                child_stmts.extend(handler.body)
        if isinstance(stmt, ast.Match):
            for case in stmt.cases:
                child_stmts.extend(case.body)
        for child in reversed(child_stmts):
            stack.append(child)
    return ordered


def _iter_calls_without_nested_defs(node: ast.AST) -> list[ast.Call]:
    """Iteratively collects Call nodes within `node` without crossing nested defs."""
    calls: list[ast.Call] = []
    stack: list[ast.AST] = [node]
    while stack:
        cur = stack.pop()
        if cur is not node and isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(cur, ast.Call):
            calls.append(cur)
        for child in reversed(list(ast.iter_child_nodes(cur))):
            stack.append(child)
    return calls


def _extract_sql_arg(call: ast.Call) -> ast.AST | None:
    """Returns positional arg 0 or `sql`/`query` kwarg for an execution sink call."""
    arg: ast.AST | None = None
    if call.args:
        arg = call.args[0]
    else:
        for kw_name in ("sql", "query"):
            node = _kwarg_node(call, kw_name)
            if node is not None:
                arg = node
                break
    # Unwrap single-argument SQLAlchemy-style `text(...)` wrapper when present.
    if (
        isinstance(arg, ast.Call)
        and arg.args
        and (
            (isinstance(arg.func, ast.Name) and arg.func.id == "text")
            or (isinstance(arg.func, ast.Attribute) and arg.func.attr == "text")
        )
    ):
        return arg.args[0]
    return arg


def _check_sec03_sql_injection(
    tree: ast.Module,
    rel_posix_path: str,
    changed_lines: set[int] | None,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates SEC03 dynamic SQL injection across direct and 1-hop variable queries."""
    findings: list[Finding] = []
    seen_calls: set[tuple[int, int]] = set()

    for scope_body in _iter_scope_blocks(tree):
        # Map local variable name -> (is_dynamic, reconstructed_text, span_start, span_end)
        local_strings: dict[str, tuple[bool, str, int, int]] = {}
        for stmt in _iter_statements_in_scope(scope_body):
            stmt_start = getattr(stmt, "lineno", 1)
            stmt_end = getattr(stmt, "end_lineno", stmt_start) or stmt_start

            # Record direct assignments before inspecting calls in subsequent statements,
            # while still checking calls inside RHS of this statement first.
            for call in _iter_calls_without_nested_defs(stmt):
                if not (
                    isinstance(call.func, ast.Attribute)
                    and call.func.attr in SQL_EXEC_METHODS
                ):
                    continue
                call_key = (call.lineno, call.col_offset)
                if call_key in seen_calls:
                    continue
                sql_arg = _extract_sql_arg(call)
                if sql_arg is None:
                    continue

                call_end = getattr(call, "end_lineno", call.lineno) or call.lineno
                is_dynamic, sql_text, ref_spans = _analyze_dynamic_sql_expr(
                    sql_arg, local_strings
                )

                if not is_dynamic or not _SQL_CLAUSE_RE.match(sql_text):
                    continue

                touched = _span_intersects(call.lineno, call_end, changed_lines) or any(
                    _span_intersects(v_start, v_end, changed_lines)
                    for v_start, v_end in ref_spans
                )
                if not touched:
                    continue

                seen_calls.add(call_key)
                findings.append(
                    _make_finding(
                        "ERROR",
                        "SEC03",
                        "W1-Contract",
                        f"{rel_posix_path}:{call.lineno}",
                        (
                            f"Dynamic SQL string passed to `.{call.func.attr}(...)` "
                            "without parameter binding."
                        ),
                        (
                            "Replace string interpolation/concatenation with a static SQL "
                            "statement and parameterized query placeholders (e.g., `?` or `%s` "
                            "with a bound parameter tuple)."
                        ),
                        strict=strict,
                    )
                )

            if isinstance(stmt, ast.Assign):
                is_dyn, txt, ref_spans = _analyze_dynamic_sql_expr(stmt.value, local_strings)
                span_lo = min([stmt_start, *(s for s, _ in ref_spans)])
                span_hi = max([stmt_end, *(e for _, e in ref_spans)])
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        if is_dyn or txt:
                            local_strings[target.id] = (is_dyn, txt, span_lo, span_hi)
                        else:
                            local_strings.pop(target.id, None)
            elif (
                isinstance(stmt, ast.AnnAssign)
                and isinstance(stmt.target, ast.Name)
                and stmt.value is not None
            ):
                vname = stmt.target.id
                is_dyn, txt, ref_spans = _analyze_dynamic_sql_expr(stmt.value, local_strings)
                span_lo = min([stmt_start, *(s for s, _ in ref_spans)])
                span_hi = max([stmt_end, *(e for _, e in ref_spans)])
                if is_dyn or txt:
                    local_strings[vname] = (is_dyn, txt, span_lo, span_hi)
                else:
                    local_strings.pop(vname, None)
            elif (
                isinstance(stmt, ast.AugAssign)
                and isinstance(stmt.op, ast.Add)
                and isinstance(stmt.target, ast.Name)
            ):
                vname = stmt.target.id
                prev = local_strings.get(vname)
                if prev is not None:
                    rhs_dyn, rhs_txt, ref_spans = _analyze_dynamic_sql_expr(
                        stmt.value, local_strings
                    )
                    if not rhs_txt and not rhs_dyn:
                        rhs_dyn = True
                        rhs_txt = "__EXPR__"
                    span_lo = min([prev[2], *(s for s, _ in ref_spans)])
                    span_hi = max([stmt_end, *(e for _, e in ref_spans)])
                    local_strings[vname] = (
                        prev[0] or rhs_dyn,
                        prev[1] + rhs_txt,
                        span_lo,
                        span_hi,
                    )
    return findings


def _is_sensitive_secret_identifier(name: str) -> bool:
    """Returns True when an identifier/key denotes a secret and not metadata."""
    low = name.strip().lower()
    if not low:
        return False
    if any(low.endswith(suffix) for suffix in EXEMPT_SECRET_SUFFIXES):
        return False
    if low in SENSITIVE_SECRET_NAMES:
        return True
    return any(low.endswith(f"_{tok}") for tok in SENSITIVE_SECRET_NAMES)


def _extract_static_secret_literal(expr: ast.AST | None) -> str | bytes | None:
    """Iteratively evaluates constant str/bytes, static `+` concat, and constant f-strings."""
    if expr is None:
        return None
    if isinstance(expr, ast.Constant) and isinstance(expr.value, (str, bytes)):
        return expr.value
    str_parts: list[str] = []
    bytes_parts: list[bytes] = []
    kind: str | None = None
    stack: list[ast.AST] = [expr]

    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            if kind == "bytes":
                return None
            kind = "str"
            str_parts.append(cur.value)
        elif isinstance(cur, ast.Constant) and isinstance(cur.value, bytes):
            if kind == "str":
                return None
            kind = "bytes"
            bytes_parts.append(cur.value)
        elif isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            stack.append(cur.right)
            stack.append(cur.left)
        elif isinstance(cur, ast.JoinedStr):
            if kind == "bytes":
                return None
            kind = "str"
            for val in reversed(cur.values):
                if isinstance(val, ast.Constant) and isinstance(val.value, str):
                    stack.append(val)
                else:
                    return None
        else:
            return None

    if kind == "str":
        return "".join(str_parts)
    if kind == "bytes":
        return b"".join(bytes_parts)
    return None


def _extract_nonempty_str_literal(node: ast.AST | None) -> str | None:
    """Returns non-empty static string value from a literal/concat/constant f-string."""
    lit = _extract_static_secret_literal(node)
    if isinstance(lit, str) and lit.strip():
        return lit
    return None


def _is_env_lookup_call(node: ast.AST, imap: _ImportMap) -> tuple[bool, ast.AST | None, str | None]:
    """Checks `os.getenv`, `os.environ.get`, and `os.environ.setdefault` calls."""
    if not isinstance(node, ast.Call):
        return False, None, None
    mod, sym = _resolve_call_target(node.func, imap)
    is_getenv = mod == "os" and sym == "getenv"
    is_environ_lookup = mod == "os.environ" and sym in ("get", "setdefault")
    if not (is_getenv or is_environ_lookup):
        return False, None, None

    env_key_node = node.args[0] if node.args else _kwarg_node(node, "key")
    env_key = _extract_nonempty_str_literal(env_key_node)
    default_node = node.args[1] if len(node.args) >= 2 else _kwarg_node(node, "default")
    return True, default_node, env_key


def _detect_insecure_env_fallback(expr: ast.AST, imap: _ImportMap) -> str | None:
    """Detects `os.getenv(k, 'dev')`, `os.environ.get(k, default='dev')`, or `... or 'dev'`."""
    matched, default_node, _ = _is_env_lookup_call(expr, imap)
    if matched:
        default_lit = _extract_nonempty_str_literal(default_node)
        if default_lit is not None:
            return "insecure environment fallback default"
        return None

    if isinstance(expr, ast.BoolOp) and isinstance(expr.op, ast.Or):
        has_env = False
        for operand in expr.values:
            op_matched, op_default, _ = _is_env_lookup_call(operand, imap)
            if op_matched:
                has_env = True
                if _extract_nonempty_str_literal(op_default) is not None:
                    return "insecure environment fallback default"
            elif has_env and _extract_nonempty_str_literal(operand) is not None:
                return "insecure `or` fallback literal on environment lookup"
    return None


def _extract_target_secret_name(target: ast.AST) -> str | None:
    """Extracts identifier/attribute/dict-subscript name from an assignment target."""
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    if isinstance(target, ast.Subscript):
        sl = target.slice
        if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
            return sl.value
    return None


def _iter_assignment_pairs(
    target: ast.AST,
    value: ast.AST,
) -> Iterable[tuple[ast.AST, ast.AST]]:
    """Yields `(lhs, rhs)` pairs, unwrapping equal-length tuple/list unpacking."""
    if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)):
        if len(target.elts) == len(value.elts):
            for lhs, rhs in zip(target.elts, value.elts):
                yield lhs, rhs
            return
    yield target, value


def _check_secret_value(
    name: str,
    value: ast.AST,
    lineno: int,
    end_lineno: int,
    imap: _ImportMap,
    rel_posix_path: str,
    changed_lines: set[int] | None,
    *,
    strict: bool,
) -> Finding | None:
    """Evaluates whether `value` assigned to sensitive `name` triggers SEC04."""
    if not _is_sensitive_secret_identifier(name):
        return None
    if not _span_intersects(lineno, end_lineno, changed_lines):
        return None

    fallback_reason = _detect_insecure_env_fallback(value, imap)
    if fallback_reason is not None:
        return _make_finding(
            "ERROR",
            "SEC04",
            "W5-AgentHarness",
            f"{rel_posix_path}:{lineno}",
            f"Sensitive key `{name}` uses an {fallback_reason}.",
            (
                "Load secrets from `os.environ[...]` or `os.getenv(...)` without a "
                "hardcoded fallback string, and fail fast if unset."
            ),
            strict=strict,
        )

    static_val = _extract_static_secret_literal(value)
    if isinstance(static_val, str) and len(static_val) >= _MIN_HARDCODED_SECRET_LEN and static_val.strip():
        return _make_finding(
            "ERROR",
            "SEC04",
            "W5-AgentHarness",
            f"{rel_posix_path}:{lineno}",
            f"Sensitive key `{name}` is assigned a hardcoded string literal.",
            (
                "Remove the hardcoded secret from source code and load a strong key "
                "from environment/secret-manager configuration (or `secrets.token_hex(32)` "
                "for ephemeral test keys)."
            ),
            strict=strict,
        )
    if isinstance(static_val, bytes) and len(static_val) >= _MIN_HARDCODED_SECRET_LEN and static_val.strip():
        return _make_finding(
            "ERROR",
            "SEC04",
            "W5-AgentHarness",
            f"{rel_posix_path}:{lineno}",
            f"Sensitive key `{name}` is assigned a hardcoded bytes literal.",
            (
                "Remove the hardcoded byte secret from source code and inject it from "
                "a secret store or runtime environment variable."
            ),
            strict=strict,
        )
    return None


def _check_sec04_secrets(
    nodes: Sequence[ast.AST],
    imap: _ImportMap,
    rel_posix_path: str,
    changed_lines: set[int] | None,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates SEC04 hardcoded secrets, insecure env fallbacks, and credential prefixes."""
    findings: list[Finding] = []
    reported_keys: set[tuple[int, str]] = set()
    reported_fallback_lines: set[int] = set()

    def _add(finding: Finding | None, dedup_tag: str, *, is_fallback: bool = False) -> None:
        if finding is None:
            return
        line_str = finding.path.rsplit(":", 1)[-1]
        lineno = int(line_str) if line_str.isdigit() else 0
        key = (lineno, dedup_tag)
        if is_fallback and lineno in reported_fallback_lines:
            return
        if key not in reported_keys:
            reported_keys.add(key)
            if is_fallback:
                reported_fallback_lines.add(lineno)
            findings.append(finding)

    for node in nodes:
        if isinstance(node, ast.Assign):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            for target in node.targets:
                for lhs, rhs in _iter_assignment_pairs(target, node.value):
                    tname = _extract_target_secret_name(lhs)
                    if tname is not None:
                        is_fb = _detect_insecure_env_fallback(rhs, imap) is not None
                        _add(
                            _check_secret_value(
                                tname,
                                rhs,
                                node.lineno,
                                end_ln,
                                imap,
                                rel_posix_path,
                                changed_lines,
                                strict=strict,
                            ),
                            f"secret:{tname.lower()}",
                            is_fallback=is_fb,
                        )
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            tname = _extract_target_secret_name(node.target)
            if tname is not None:
                is_fb = _detect_insecure_env_fallback(node.value, imap) is not None
                _add(
                    _check_secret_value(
                        tname,
                        node.value,
                        node.lineno,
                        end_ln,
                        imap,
                        rel_posix_path,
                        changed_lines,
                        strict=strict,
                    ),
                    f"secret:{tname.lower()}",
                    is_fallback=is_fb,
                )
        elif isinstance(node, ast.Dict):
            for key_node, val_node in zip(node.keys, node.values):
                if isinstance(key_node, ast.Constant) and isinstance(key_node.value, str):
                    kname = key_node.value
                    end_ln = getattr(val_node, "end_lineno", key_node.lineno) or key_node.lineno
                    is_fb = _detect_insecure_env_fallback(val_node, imap) is not None
                    _add(
                        _check_secret_value(
                            kname,
                            val_node,
                            key_node.lineno,
                            end_ln,
                            imap,
                            rel_posix_path,
                            changed_lines,
                            strict=strict,
                        ),
                        f"secret:{kname.lower()}",
                        is_fallback=is_fb,
                    )
        elif isinstance(node, ast.Call):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            for kw in node.keywords:
                if kw.arg is not None:
                    is_fb = _detect_insecure_env_fallback(kw.value, imap) is not None
                    _add(
                        _check_secret_value(
                            kw.arg,
                            kw.value,
                            kw.lineno,
                            getattr(kw, "end_lineno", kw.lineno) or kw.lineno,
                            imap,
                            rel_posix_path,
                            changed_lines,
                            strict=strict,
                        ),
                        f"secret:{kw.arg.lower()}",
                        is_fallback=is_fb,
                    )
            matched, default_node, env_key = _is_env_lookup_call(node, imap)
            if (
                matched
                and env_key is not None
                and _is_sensitive_secret_identifier(env_key)
                and _extract_nonempty_str_literal(default_node) is not None
                and _span_intersects(node.lineno, end_ln, changed_lines)
            ):
                _add(
                    _make_finding(
                        "ERROR",
                        "SEC04",
                        "W5-AgentHarness",
                        f"{rel_posix_path}:{node.lineno}",
                        f"Environment lookup for sensitive key `{env_key}` provides an insecure default literal.",
                        (
                            "Remove the hardcoded fallback string from `os.getenv` / "
                            "`os.environ.get` and fail closed when the secret is unset."
                        ),
                        strict=strict,
                    ),
                    f"secret:{env_key.lower()}",
                    is_fallback=True,
                )
        elif isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            if not _span_intersects(node.lineno, end_ln, changed_lines):
                continue
            sensitive_env: str | None = None
            for operand in node.values:
                matched, _, env_key = _is_env_lookup_call(operand, imap)
                if matched and env_key is not None and _is_sensitive_secret_identifier(env_key):
                    sensitive_env = env_key
                elif sensitive_env is not None and _extract_nonempty_str_literal(operand) is not None:
                    _add(
                        _make_finding(
                            "ERROR",
                            "SEC04",
                            "W5-AgentHarness",
                            f"{rel_posix_path}:{node.lineno}",
                            f"Environment lookup for sensitive key `{sensitive_env}` falls back via `or` to a hardcoded literal.",
                            (
                                "Remove the `or` fallback literal and require the secret to be "
                                "provided explicitly at runtime."
                            ),
                            strict=strict,
                        ),
                        f"secret:{sensitive_env.lower()}",
                        is_fallback=True,
                    )
                    break
        elif isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            if not _span_intersects(node.lineno, end_ln, changed_lines):
                continue
            text_val = (
                node.value
                if isinstance(node.value, str)
                else node.value.decode("utf-8", errors="ignore")
            )
            for label, pattern in CREDENTIAL_PATTERNS:
                if pattern.search(text_val):
                    _add(
                        _make_finding(
                            "ERROR",
                            "SEC04",
                            "W5-AgentHarness",
                            f"{rel_posix_path}:{node.lineno}",
                            f"High-confidence hardcoded credential literal ({label}) detected.",
                            (
                                "Revoke and rotate any exposed credential, delete the literal "
                                "from source code, and inject secrets exclusively at runtime."
                            ),
                            strict=strict,
                        ),
                        f"cred:{label}",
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
    """Parses and audits one Python file for SEC02, SEC03, and SEC04."""
    if _matches_any_glob(rel_posix_path, exempt_paths):
        return []

    full_path = repo / rel_posix_path
    try:
        raw_bytes = full_path.read_bytes()
        # Validate strict UTF-8 first, then strip optional PEP-263 UTF-8 BOM.
        raw_bytes.decode("utf-8")
        source = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        raise SecurityUsageError(
            "SOURCE_UNREADABLE",
            f"Python source file {rel_posix_path} is not valid UTF-8: {err}",
            "Ensure all audited Python files are readable UTF-8 text.",
        ) from err
    except OSError as err:
        detail = err.strerror or type(err).__name__
        raise SecurityUsageError(
            "SOURCE_UNREADABLE",
            f"Unable to read UTF-8 Python source file {rel_posix_path}: {detail}",
            "Ensure all audited Python files are readable UTF-8 text.",
        ) from err

    try:
        tree = ast.parse(source, filename=rel_posix_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        lineno = getattr(err, "lineno", None) or 1
        detail = getattr(err, "msg", str(err))
        raise SecurityUsageError(
            "SYNTAX_ERROR",
            f"Python parse error in {rel_posix_path}:{lineno}: {detail}",
            f"Fix the Python syntax or encoding error in `{rel_posix_path}` before re-running.",
        ) from err

    nodes = _iter_ast_nodes_iterative(tree)
    imap = _collect_imports(nodes)
    source_lines = source.splitlines()

    findings = _check_sec02_sinks(
        nodes, imap, rel_posix_path, source_lines, changed_lines, strict=strict
    )
    findings.extend(
        _check_sec03_sql_injection(tree, rel_posix_path, changed_lines, strict=strict)
    )
    findings.extend(
        _check_sec04_secrets(nodes, imap, rel_posix_path, changed_lines, strict=strict)
    )
    return findings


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


def run_audit(
    *,
    repo: Path,
    explicit_manifest: str | None,
    diff_only: bool,
    base_ref: str,
    changed_files_csv: str | None,
    strict: bool,
) -> dict[str, Any]:
    """Audits a repository and security manifest and returns a structured report.

    Args:
        repo: The root directory of the repository to audit.
        explicit_manifest: Optional. The path to `agent_security.json`.
            Defaults to `None`, which auto-discovers
            `<repo>/agent_security.json` if present.
        diff_only: If true, scopes Python AST checks (`SEC02`-`SEC04`) to
            git-changed and untracked lines relative to `base_ref`. If false,
            audits all discovered Python files unless `changed_files_csv` is
            provided.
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
        SecurityUsageError: If `repo` is not an existing directory, the
            manifest is missing or invalid, git diff discovery fails, or
            `changed_files_csv` contains invalid paths.
    """
    if not repo.is_dir():
        raise SecurityUsageError(
            "REPO_NOT_FOUND",
            "Target `--repo` directory does not exist or is not a directory.",
            "Pass an existing directory path to `--repo`.",
        )

    manifest, manifest_display = _load_manifest(repo, explicit_manifest)
    diff_line_map = _resolve_diff_line_map(
        repo,
        diff_only=diff_only,
        base_ref=base_ref,
        changed_files_csv=changed_files_csv,
    )

    findings: list[Finding] = []
    checked_files: list[str] = []
    if manifest is not None and manifest_display is not None:
        checked_files.append(manifest_display)
        findings.extend(_audit_manifest(manifest, manifest_display, strict=strict))

    exempt_paths = list(manifest.get("exempt_paths") or []) if manifest else []
    for rel_py in _select_python_files(repo, diff_line_map):
        checked_files.append(rel_py)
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
    """Formats the security audit report as concise human-readable text."""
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
        description=(
            "Deterministic read-only security boundary gate for agent manifests "
            "and Python repositories (SEC01-SEC06)."
        ),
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
        help="Path to `agent_security.json` (auto-discovers `<repo>/agent_security.json` when omitted).",
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help="Scope Python AST rules (SEC02-SEC04) to changed/untracked lines relative to `--base-ref`.",
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for `--diff-only` (default: `HEAD`).",
    )
    parser.add_argument(
        "--changed-files",
        default=None,
        help="Comma-separated repo-relative paths to scope AST auditing without git.",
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
    """Runs the security boundary audit CLI and writes the formatted report.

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
        try:
            resolved_repo = Path(args.repo).resolve()
        except OSError as err:
            raise SecurityUsageError(
                "REPO_UNREADABLE",
                f"Unable to resolve `--repo` path: {err.strerror or type(err).__name__}",
                "Pass a valid, accessible directory path to `--repo`.",
            ) from err
        report = run_audit(
            repo=resolved_repo,
            explicit_manifest=args.manifest,
            diff_only=bool(args.diff_only),
            base_ref=str(args.base_ref),
            changed_files_csv=args.changed_files,
            strict=bool(args.strict),
        )
    except SecurityUsageError as err:
        return _emit_exit2(err.code, err.message, err.instruction, as_json=as_json)

    if as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
