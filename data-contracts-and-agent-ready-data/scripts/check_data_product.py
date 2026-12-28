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
"""Validates data contracts, schema evolution, and notebooks against DAT01-DAT06.

Enforces data product readiness for autonomous agents and analytics consumers:
  - DAT01: Complete data contract manifest (owner, SemVer, output_ports, schema).
  - DAT02: SLA bounds (freshness, completeness) and per-field sensitivity/PII.
  - DAT03: Backward-compatible schema evolution across contract versions.
  - DAT04: Production notebook anti-patterns, secrets, and execution order.
  - DAT05: Agent-ready semantic metadata (concrete types, descriptions, units).
  - DAT06: Executable in-repo data-product fitness check references.

Typical usage example:

    python3 -B check_data_product.py --repo . --strict --json
    python3 -B check_data_product.py --contract data_contract.json --json
    python3 -B check_data_product.py --baseline v1.json --candidate v2.json --json
    python3 -B check_data_product.py --scan-notebooks notebooks/ --diff-only --json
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
from pathlib import Path
import re
import shlex
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "check_data_product"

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

CONCRETE_TYPES: frozenset[str] = frozenset({
    "string",
    "integer",
    "number",
    "float",
    "decimal",
    "boolean",
    "date",
    "timestamp",
    "datetime",
    "uuid",
    "array",
})

OPAQUE_TYPES: frozenset[str] = frozenset({
    "any",
    "object",
    "variant",
    "json",
    "blob",
    "unknown",
})

RECOGNIZED_TYPES: frozenset[str] = CONCRETE_TYPES | OPAQUE_TYPES

VALID_SENSITIVITY: frozenset[str] = frozenset({
    "public",
    "internal",
    "confidential",
    "restricted",
})

PROD_PATH_SEGMENTS: frozenset[str] = frozenset({
    "prod",
    "production",
    "src",
    "pipelines",
    "jobs",
    "services",
    "dags",
    "app",
})

UNIT_REQUIRED_SUFFIXES: tuple[str, ...] = (
    "_amount",
    "_price",
    "_revenue",
    "_cost",
    "_fee",
    "_latency",
    "_duration",
    "_timeout",
    "_weight",
    "_size",
    "_rate",
    "_pct",
)

UNIT_REQUIRED_EXACT: frozenset[str] = frozenset(
    suffix[1:] for suffix in UNIT_REQUIRED_SUFFIXES
)

SENSITIVE_ASSIGN_NAMES: tuple[str, ...] = (
    "secret_key",
    "session_secret",
    "api_key",
    "api_secret",
    "auth_token",
    "access_token",
    "bearer_token",
    "private_key",
    "db_password",
    "password",
    "signing_key",
    "jwt_secret",
    "client_secret",
    "aws_secret_access_key",
)

METADATA_EXEMPT_SUFFIXES: tuple[str, ...] = (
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

_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_CRYPTIC_NAME_RE = re.compile(
    r"^(?:col|fld|f|c|attr|val|tmp|x|var)\d+$",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[A-Za-z0-9]+")
_NOTEBOOK_CMD_RE = re.compile(
    r"(?i)\b(?:papermill\b|jupyter\s+nbconvert\b.*--execute\b|jupyter\s+execute\b)"
)
_DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_FALLBACK_ASSIGN_RE = re.compile(
    r"(?i)\b([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(['\"])([^'\"\n]{4,})\2"
)
_MAGIC_ENV_EQ_RE = re.compile(
    r"^\s*%{1,2}(?:env|set_env)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$"
)
_MAGIC_ENV_WS_RE = re.compile(
    r"^\s*%{1,2}(?:env|set_env)\s+([A-Za-z_][A-Za-z0-9_]*)\s+([^\s#].*?)\s*$"
)
_SHELL_CELL_MAGIC_RE = re.compile(r"^\s*%%(?:bash|sh)\b", re.IGNORECASE)
_SHELL_ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def _j(*parts: str) -> str:
    """Joins fragments so secret regex patterns hold no literal tokens."""
    return "".join(parts)


def _build_secret_regexes() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Builds high-confidence credential prefix patterns without literal leaks."""
    specs: tuple[tuple[str, str, int], ...] = (
        ("cloud_api_key", _j("AI", "za", r"[0-9A-Za-z_-]{16,}"), 0),
        ("git_pat", _j("gh", r"[pousr]_", r"[0-9A-Za-z]{20,}"), 0),
        ("oauth_token", _j("ya", r"29\.", r"[0-9A-Za-z_-]{16,}"), 0),
        ("aws_access_key", _j("AK", "IA", r"[0-9A-Z]{16}"), 0),
        ("secret_api_token", _j(r"(?<![A-Za-z0-9_-])sk", "-", r"[A-Za-z0-9_-]{16,}"), 0),
        (
            "pem_private_key",
            _j("-----", "BEGIN ", r"[A-Z ]*", "PRIVATE KEY", "-----"),
            0,
        ),
    )
    return tuple((label, re.compile(pat, flags)) for label, pat, flags in specs)


SECRET_PREFIX_REGEXES: tuple[tuple[str, re.Pattern[str]], ...] = _build_secret_regexes()


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic data-product governance finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `DAT01` through `DAT06`.
        wall: The governance category or invariant wall associated with the
            finding.
        path: The portable relative POSIX path to the audited file.
        message: The human-readable description of the policy violation.
        instruction: The actionable remediation guidance for resolving the
            finding.
    """

    severity: str
    code: str
    wall: str
    path: str
    message: str
    instruction: str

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
    """Signals a fail-closed exit-2 operational, schema, or usage error.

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


def _emit_fatal_error(
    code: str,
    message: str,
    instruction: str,
    as_json: bool,
) -> int:
    """Emits a structured exit-2 error in JSON or plain text format."""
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
    """ArgumentParser emitting structured JSON on usage errors when --json is set."""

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
        code = _emit_fatal_error(
            code="CLI_USAGE_ERROR",
            message=message,
            instruction=(
                "Run `python3 -B check_data_product.py --help` to inspect "
                "supported flags and execution modes."
            ),
            as_json=as_json,
        )
        raise SystemExit(code)


def _normalize_rel_path(path_str: str) -> str:
    """Normalizes a relative path string to POSIX format without leading ./."""
    clean = path_str.replace("\\", "/").strip()
    while clean.startswith("./"):
        clean = clean[2:]
    return clean


def _display_path(path: Path, roots: Sequence[Path] = ()) -> str:
    """Formats a portable relative POSIX path without leaking host directories."""
    try:
        resolved = path.resolve()
    except OSError:
        return path.name
    candidates: list[Path] = []
    for root in roots:
        try:
            candidates.append(root.resolve())
        except OSError:
            continue
    candidates.append(Path.cwd().resolve())
    for root in candidates:
        try:
            rel = resolved.relative_to(root)
            rel_posix = rel.as_posix()
            if rel_posix and rel_posix != ".":
                return rel_posix
        except ValueError:
            continue
    return resolved.name


def _has_skipped_dir_part(rel_posix: str) -> bool:
    """Returns True if any parent directory component is in SKIP_DIRS."""
    parts = Path(_normalize_rel_path(rel_posix)).parts
    return any(part in SKIP_DIRS for part in parts[:-1])


def _is_finite_number(value: Any) -> bool:
    """Returns True if value is a finite int/float (explicitly rejecting bool)."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    return False


def _is_non_empty_str(value: Any) -> bool:
    """Returns True if value is a string containing non-whitespace characters."""
    return isinstance(value, str) and value.strip() != ""


def _parse_semver(raw: Any) -> tuple[int, int, int] | None:
    """Parses strict X.Y.Z semantic version string or returns None."""
    if not isinstance(raw, str):
        return None
    match = _SEMVER_RE.match(raw.strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def _enum_contains(enum_values: Sequence[Any], target: Any) -> bool:
    """Checks enum membership without conflating Python bool and int values."""
    for candidate in enum_values:
        if isinstance(candidate, bool) != isinstance(target, bool):
            continue
        if candidate == target:
            return True
    return False


def _reject_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _load_json_object(path: Path, label: str, err_code: str = "INVALID_JSON") -> dict[str, Any]:
    """Reads and parses a strict UTF-8 RFC-8259 JSON object file, failing closed."""
    try:
        raw_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            code="READ_ERROR",
            message=f"Unable to read UTF-8 {label} file `{path.name}`: {err}",
            instruction=(
                f"Ensure `{path.name}` is a readable UTF-8 encoded JSON file "
                f"and re-run the check."
            ),
        ) from err
    try:
        parsed = json.loads(raw_text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            code=err_code,
            message=f"Failed to parse strict JSON in {label} `{path.name}`: {err}",
            instruction=(
                f"Fix invalid JSON syntax, excessive nesting, or non-finite "
                f"constants in `{path.name}` and re-run."
            ),
        ) from err
    if not isinstance(parsed, dict):
        raise FatalCliError(
            code=err_code,
            message=f"Top-level JSON in {label} `{path.name}` must be an object.",
            instruction=f"Replace the top-level JSON value in `{path.name}` with an object.",
        )
    return parsed


def _validate_contract_structure(data: dict[str, Any], rel_path: str) -> None:
    """Validates container types of a data contract manifest, failing closed on corruption."""
    owner = data.get("owner")
    if owner is not None and not isinstance(owner, (str, dict)):
        raise FatalCliError(
            code="INVALID_CONTRACT_SCHEMA",
            message=f"`owner` in {rel_path} must be a string or object.",
            instruction="Set `owner` to a non-empty string or `{team, contact}` object.",
        )

    output_ports = data.get("output_ports")
    if output_ports is not None:
        if not isinstance(output_ports, list) or not all(
            isinstance(port, dict) for port in output_ports
        ):
            raise FatalCliError(
                code="INVALID_CONTRACT_SCHEMA",
                message=f"`output_ports` in {rel_path} must be a list of objects.",
                instruction="Define `output_ports` as a JSON array of port objects.",
            )

    sla = data.get("sla")
    if sla is not None and not isinstance(sla, dict):
        raise FatalCliError(
            code="INVALID_CONTRACT_SCHEMA",
            message=f"`sla` in {rel_path} must be a JSON object.",
            instruction="Define `sla` as a JSON object with freshness and completeness bounds.",
        )

    schema = data.get("schema")
    if schema is not None:
        if not isinstance(schema, dict):
            raise FatalCliError(
                code="INVALID_CONTRACT_SCHEMA",
                message=f"`schema` in {rel_path} must be a JSON object.",
                instruction="Define `schema` as a JSON object containing a `fields` array.",
            )
        fields = schema.get("fields")
        if fields is not None:
            if not isinstance(fields, list) or not all(
                isinstance(field, dict) for field in fields
            ):
                raise FatalCliError(
                    code="INVALID_CONTRACT_SCHEMA",
                    message=f"`schema.fields` in {rel_path} must be a list of objects.",
                    instruction="Define `schema.fields` as a JSON array of field objects.",
                )
            for idx, field in enumerate(fields):
                enum_val = field.get("enum")
                if enum_val is not None and not isinstance(enum_val, list):
                    raise FatalCliError(
                        code="INVALID_CONTRACT_SCHEMA",
                        message=(
                            f"`schema.fields[{idx}].enum` in {rel_path} "
                            f"must be a JSON array."
                        ),
                        instruction="Define field `enum` as a JSON array of allowed values.",
                    )
                props_val = field.get("properties")
                if props_val is not None and not isinstance(props_val, dict):
                    raise FatalCliError(
                        code="INVALID_CONTRACT_SCHEMA",
                        message=(
                            f"`schema.fields[{idx}].properties` in {rel_path} "
                            f"must be a JSON object."
                        ),
                        instruction=(
                            "Define nested `properties` as a JSON object mapping "
                            "sub-field names to schemas."
                        ),
                    )

    fitness_checks = data.get("fitness_checks")
    if fitness_checks is not None:
        if not isinstance(fitness_checks, list) or not all(
            isinstance(item, dict) for item in fitness_checks
        ):
            raise FatalCliError(
                code="INVALID_CONTRACT_SCHEMA",
                message=f"`fitness_checks` in {rel_path} must be a list of objects.",
                instruction="Define `fitness_checks` as a JSON array of check objects.",
            )

    pipelines = data.get("pipelines")
    if pipelines is not None:
        if not isinstance(pipelines, list) or not all(
            isinstance(item, dict) for item in pipelines
        ):
            raise FatalCliError(
                code="INVALID_CONTRACT_SCHEMA",
                message=f"`pipelines` in {rel_path} must be a list of objects.",
                instruction="Define `pipelines` as a JSON array of pipeline objects.",
            )


def _resolve_cli_file(
    raw: str,
    repo: Path | None,
    flag_name: str,
) -> Path:
    """Resolves a required CLI file argument, failing closed if missing or not a file."""
    candidate = Path(raw)
    if not candidate.is_absolute() and repo is not None:
        repo_candidate = repo / candidate
        if repo_candidate.exists():
            candidate = repo_candidate
    if not candidate.exists():
        raise FatalCliError(
            code="MISSING_PATH",
            message=f"{flag_name} path does not exist: {raw!r}.",
            instruction=f"Pass an existing file path to {flag_name}.",
        )
    if not candidate.is_file():
        raise FatalCliError(
            code="INVALID_PATH",
            message=f"{flag_name} path is not a regular file: {raw!r}.",
            instruction=f"Pass a JSON file path (not a directory) to {flag_name}.",
        )
    return candidate


def _resolve_cli_dir_or_notebook(
    raw: str,
    repo: Path | None,
    flag_name: str,
) -> Path:
    """Resolves --scan-notebooks to an existing directory or .ipynb file."""
    candidate = Path(raw)
    if not candidate.is_absolute() and repo is not None:
        repo_candidate = repo / candidate
        if repo_candidate.exists():
            candidate = repo_candidate
    if not candidate.exists():
        raise FatalCliError(
            code="MISSING_PATH",
            message=f"{flag_name} path does not exist: {raw!r}.",
            instruction=f"Pass an existing directory or `.ipynb` file to {flag_name}.",
        )
    if candidate.is_dir():
        return candidate
    if candidate.is_file() and candidate.suffix.lower() == ".ipynb":
        return candidate
    raise FatalCliError(
        code="INVALID_PATH",
        message=f"{flag_name} must be a directory or `.ipynb` file: {raw!r}.",
        instruction=f"Pass a directory or `.ipynb` file path to {flag_name}.",
    )


def _run_git(repo: Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Runs a read-only git command with quotepath disabled for non-ASCII safety."""
    try:
        return subprocess.run(
            ["git", "-C", str(repo), "-c", "core.quotepath=false", *args],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise FatalCliError(
            code="GIT_EXECUTION_ERROR",
            message=f"Failed to execute git command for --diff-only: {err}",
            instruction=(
                "Ensure `git` is installed and responsive, or pass "
                "`--changed-files <csv>` explicitly."
            ),
        ) from err


def _strip_git_path(raw: str) -> str:
    """Normalizes a git diff header path, stripping trailing tab on spaced names."""
    cleaned = raw.rstrip("\r\n")
    if cleaned.endswith("\t"):
        cleaned = cleaned[:-1]
    if len(cleaned) >= 2 and cleaned[0] == '"' and cleaned[-1] == '"':
        cleaned = cleaned[1:-1]
    return _normalize_rel_path(cleaned)


def _parse_unified_zero_diff(diff_text: str) -> set[str]:
    """Parses git diff output into a set of git-root-relative changed/renamed paths."""
    changed_paths: set[str] = set()
    for line in diff_text.splitlines():
        if line.startswith("rename to "):
            renamed = _strip_git_path(line[len("rename to ") :])
            if renamed:
                changed_paths.add(renamed)
            continue
        if line.startswith("+++ "):
            target = line[4:].rstrip("\r\n")
            if target.endswith("\t"):
                target = target[:-1]
            if target == "/dev/null":
                continue
            if target.startswith("b/"):
                target = target[2:]
            cleaned = _strip_git_path(target)
            if cleaned:
                changed_paths.add(cleaned)
    return changed_paths


def _collect_changed_paths(
    diff_root: Path,
    allowed_roots: Sequence[Path],
    diff_only: bool,
    base_ref: str,
    changed_files_csv: str | None,
) -> set[Path] | None:
    """Resolves changed file paths for --diff-only / --changed-files mode.

    Returns None when full scanning is active, or a set of resolved Path objects
    representing changed files inside allowed_roots (with SKIP_DIRS filtered out).
    """
    resolved_roots = [r.resolve() for r in allowed_roots]

    if changed_files_csv is not None:
        raw_entries = [
            entry.strip()
            for entry in changed_files_csv.split(",")
            if entry.strip()
        ]
        if not raw_entries:
            raise FatalCliError(
                code="INVALID_CHANGED_FILES",
                message="--changed-files must specify at least one file path.",
                instruction=(
                    "Pass one or more comma-separated existing file paths "
                    "contained within the target root to --changed-files."
                ),
            )
        selected: set[Path] = set()
        for entry in raw_entries:
            resolved: Path | None = None
            raw_path = Path(entry)
            if raw_path.is_absolute():
                try:
                    cand = raw_path.resolve(strict=True)
                except OSError as err:
                    raise FatalCliError(
                        code="INVALID_CHANGED_FILES",
                        message=f"--changed-files path does not exist: {entry!r} ({err}).",
                        instruction="Pass only existing files within the target root.",
                    ) from err
                resolved = cand
            else:
                norm_entry = _normalize_rel_path(entry)
                for root in resolved_roots:
                    try:
                        cand = (root / norm_entry).resolve(strict=True)
                    except OSError:
                        continue
                    resolved = cand
                    break
                if resolved is None:
                    raise FatalCliError(
                        code="INVALID_CHANGED_FILES",
                        message=f"--changed-files path does not exist: {entry!r}.",
                        instruction="Pass only existing files within the target root.",
                    )

            matched_root: Path | None = None
            for root in resolved_roots:
                if resolved.is_relative_to(root):
                    matched_root = root
                    break
            if matched_root is None:
                raise FatalCliError(
                    code="INVALID_CHANGED_FILES",
                    message=f"--changed-files path escapes target root: {entry!r}.",
                    instruction="Pass only file paths contained inside the target root.",
                )
            if not resolved.is_file():
                raise FatalCliError(
                    code="INVALID_CHANGED_FILES",
                    message=f"--changed-files path is not a regular file: {entry!r}.",
                    instruction="Pass regular file paths (not directories) to --changed-files.",
                )
            rel_posix = resolved.relative_to(matched_root).as_posix()
            if not _has_skipped_dir_part(rel_posix):
                selected.add(resolved)
        return selected

    if not diff_only:
        return None

    root_resolved = diff_root.resolve()
    probe = _run_git(root_resolved, ["rev-parse", "--is-inside-work-tree"])
    if probe.returncode != 0 or probe.stdout.strip().lower() != "true":
        raise FatalCliError(
            code="NOT_A_GIT_REPO",
            message=(
                f"--diff-only requires a git working tree (or explicit "
                f"--changed-files): {root_resolved.name}"
            ),
            instruction=(
                "Run inside a git repository or pass --changed-files <csv> "
                "to scope diff-only checks explicitly."
            ),
        )

    top_proc = _run_git(root_resolved, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0 or not top_proc.stdout.strip():
        raise FatalCliError(
            code="NOT_A_GIT_REPO",
            message="Unable to resolve git repository top-level directory.",
            instruction="Verify git repository metadata or pass --changed-files explicitly.",
        )
    git_root = Path(top_proc.stdout.strip()).resolve()

    diff_outputs: list[str] = []
    ref_check = _run_git(
        root_resolved,
        ["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"],
    )
    if ref_check.returncode == 0:
        diff_proc = _run_git(
            root_resolved,
            ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0", base_ref],
        )
        if diff_proc.returncode != 0:
            raise FatalCliError(
                code="GIT_DIFF_FAILED",
                message=diff_proc.stderr.strip() or f"git diff {base_ref} failed.",
                instruction="Verify --base-ref points to a valid commit in this repository.",
            )
        diff_outputs.append(diff_proc.stdout)
    elif base_ref == "HEAD":
        commits_probe = _run_git(root_resolved, ["rev-list", "-n", "1", "--all"])
        if commits_probe.returncode == 0 and not commits_probe.stdout.strip():
            cached_proc = _run_git(
                root_resolved,
                ["diff", "--cached", "-M", "--no-color", "--no-ext-diff", "--unified=0"],
            )
            unstaged_proc = _run_git(
                root_resolved,
                ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0"],
            )
            diff_outputs.append(cached_proc.stdout)
            diff_outputs.append(unstaged_proc.stdout)
        else:
            raise FatalCliError(
                code="INVALID_BASE_REF",
                message=f"Base ref {base_ref!r} could not be resolved.",
                instruction="Pass a valid commit/branch to --base-ref or create an initial commit.",
            )
    else:
        raise FatalCliError(
            code="INVALID_BASE_REF",
            message=f"Base ref {base_ref!r} does not exist in this repository.",
            instruction="Pass an existing commit, tag, or branch to --base-ref.",
        )

    git_rel_paths: set[str] = set()
    for diff_text in diff_outputs:
        git_rel_paths.update(_parse_unified_zero_diff(diff_text))

    untracked_proc = _run_git(
        root_resolved,
        ["ls-files", "--others", "--exclude-standard", "--full-name", "--", "."],
    )
    if untracked_proc.returncode == 0:
        for raw_line in untracked_proc.stdout.splitlines():
            cleaned = _strip_git_path(raw_line)
            if cleaned:
                git_rel_paths.add(cleaned)

    selected_paths: set[Path] = set()
    for git_rel in git_rel_paths:
        logical = git_root / git_rel
        try:
            resolved = logical.resolve(strict=True)
        except OSError:
            continue
        if not resolved.is_file():
            continue
        for root in resolved_roots:
            if resolved.is_relative_to(root):
                rel_posix = resolved.relative_to(root).as_posix()
                if not _has_skipped_dir_part(rel_posix):
                    selected_paths.add(resolved)
                break
    return selected_paths


def _is_in_root_dir(candidate: Path, root_resolved: Path) -> bool:
    """Returns True if candidate resolves inside root_resolved without breaking."""
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        return False
    return resolved.is_relative_to(root_resolved)


def _walk_notebooks(
    scan_target: Path,
    repo_root: Path | None = None,
) -> list[tuple[Path, str, Path]]:
    """Collects in-root .ipynb files as (resolved_path, logical_rel, logical_root).

    Skips SKIP_DIRS and broken/external symlinks escaping scan_target.
    """
    if scan_target.is_file():
        resolved = scan_target.resolve(strict=True)
        logical_parent = scan_target.parent.resolve()
        logical_file = logical_parent / scan_target.name
        if repo_root is not None and logical_file.is_relative_to(repo_root):
            logical_rel = logical_file.relative_to(repo_root).as_posix()
        else:
            logical_rel = scan_target.name
        return [(resolved, logical_rel, logical_parent)]

    root_resolved = scan_target.resolve()
    notebooks: list[tuple[Path, str, Path]] = []
    for dirpath, dirnames, filenames in os.walk(root_resolved):
        base = Path(dirpath)
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in SKIP_DIRS and _is_in_root_dir(base / d, root_resolved)
        )
        for fname in sorted(filenames):
            if not fname.lower().endswith(".ipynb"):
                continue
            candidate = base / fname
            try:
                resolved = candidate.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_relative_to(root_resolved):
                continue
            if not resolved.is_file():
                continue
            rel = candidate.relative_to(root_resolved).as_posix()
            notebooks.append((resolved, rel, root_resolved))
    return notebooks


def _check_dat01(
    contract: dict[str, Any],
    rel_path: str,
    add_finding: Any,
) -> None:
    """Enforces DAT01: complete data contract manifest."""
    owner = contract.get("owner")
    if owner is None:
        add_finding(
            severity="ERROR",
            code="DAT01",
            wall="W1-Contract",
            path=rel_path,
            message="Data contract is missing required `owner` metadata.",
            instruction=(
                "Add a non-empty `owner` string or `{team, contact}` object "
                "identifying the accountable domain team."
            ),
        )
    elif isinstance(owner, str):
        if not owner.strip():
            add_finding(
                severity="ERROR",
                code="DAT01",
                wall="W1-Contract",
                path=rel_path,
                message="Data contract `owner` string is empty.",
                instruction=(
                    "Set `owner` to a non-empty team identifier or "
                    "`{team, contact}` object."
                ),
            )
    elif isinstance(owner, dict):
        if not _is_non_empty_str(owner.get("team")) or not _is_non_empty_str(
            owner.get("contact")
        ):
            add_finding(
                severity="ERROR",
                code="DAT01",
                wall="W1-Contract",
                path=rel_path,
                message=(
                    "Data contract `owner` object must include non-empty "
                    "`team` and `contact` fields."
                ),
                instruction=(
                    "Populate both `owner.team` and `owner.contact` (for "
                    "example, `data-team@example.com`)."
                ),
            )

    if _parse_semver(contract.get("version")) is None:
        add_finding(
            severity="ERROR",
            code="DAT01",
            wall="W1-Contract",
            path=rel_path,
            message=(
                f"Data contract `version` ({contract.get('version')!r}) is "
                f"missing or not valid SemVer (X.Y.Z)."
            ),
            instruction=(
                "Set `version` to a strict semantic version string such as "
                "`1.0.0`."
            ),
        )

    output_ports = contract.get("output_ports")
    if not output_ports:
        add_finding(
            severity="ERROR",
            code="DAT01",
            wall="W1-Contract",
            path=rel_path,
            message="Data contract must declare at least one entry in `output_ports`.",
            instruction=(
                "Add at least one object with `name`, `type`, and `location` "
                "under `output_ports`."
            ),
        )
    else:
        for idx, port in enumerate(output_ports):
            missing_keys = [
                k for k in ("name", "type", "location") if not _is_non_empty_str(port.get(k))
            ]
            if missing_keys:
                add_finding(
                    severity="ERROR",
                    code="DAT01",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Output port `output_ports[{idx}]` is missing "
                        f"required non-empty field(s): {', '.join(missing_keys)}."
                    ),
                    instruction=(
                        "Populate non-empty `name`, `type`, and `location` on "
                        "every `output_ports` entry."
                    ),
                )

    schema = contract.get("schema")
    fields = schema.get("fields") if isinstance(schema, dict) else None
    if not fields:
        add_finding(
            severity="ERROR",
            code="DAT01",
            wall="W1-Contract",
            path=rel_path,
            message="Data contract must declare non-empty `schema.fields`.",
            instruction=(
                "Define `schema.fields` with each field's `name`, recognized "
                "`type`, and non-empty `description`."
            ),
        )
        return

    seen_names: set[str] = set()
    for idx, field in enumerate(fields):
        raw_name = field.get("name")
        label = raw_name.strip() if _is_non_empty_str(raw_name) else f"fields[{idx}]"
        if not _is_non_empty_str(raw_name):
            add_finding(
                severity="ERROR",
                code="DAT01",
                wall="W1-Contract",
                path=rel_path,
                message=f"Schema field `schema.fields[{idx}]` is missing a non-empty `name`.",
                instruction="Assign a unique non-empty string `name` to every schema field.",
            )
        else:
            if label in seen_names:
                add_finding(
                    severity="ERROR",
                    code="DAT01",
                    wall="W1-Contract",
                    path=rel_path,
                    message=f"Duplicate field name `{label}` in `schema.fields`.",
                    instruction=(
                        f"Remove or rename duplicate field `{label}` so every "
                        f"schema field name is unique."
                    ),
                )
            seen_names.add(label)

        raw_type = field.get("type")
        norm_type = raw_type.strip().lower() if isinstance(raw_type, str) else ""
        if norm_type not in RECOGNIZED_TYPES:
            add_finding(
                severity="ERROR",
                code="DAT01",
                wall="W1-Contract",
                path=rel_path,
                message=(
                    f"Schema field `{label}` has missing or unrecognized `type` "
                    f"({raw_type!r})."
                ),
                instruction=(
                    f"Set `{label}.type` to a recognized data type such as "
                    f"string, integer, number, decimal, boolean, timestamp, "
                    f"date, uuid, or array."
                ),
            )

        if not _is_non_empty_str(field.get("description")):
            add_finding(
                severity="ERROR",
                code="DAT01",
                wall="W1-Contract",
                path=rel_path,
                message=f"Schema field `{label}` is missing a non-empty `description`.",
                instruction=(
                    f"Add a clear multi-word semantic `description` explaining "
                    f"the business meaning of `{label}`."
                ),
            )

        if "required" in field and not isinstance(field["required"], bool):
            add_finding(
                severity="ERROR",
                code="DAT01",
                wall="W1-Contract",
                path=rel_path,
                message=(
                    f"Schema field `{label}` has non-boolean `required` value "
                    f"({field['required']!r})."
                ),
                instruction=f"Set `{label}.required` to boolean true or false.",
            )


def _check_dat02(
    contract: dict[str, Any],
    rel_path: str,
    add_finding: Any,
) -> None:
    """Enforces DAT02: SLA freshness/completeness bounds and field sensitivity/PII."""
    sla = contract.get("sla")
    if sla is None:
        add_finding(
            severity="ERROR",
            code="DAT02",
            wall="W1-Contract",
            path=rel_path,
            message="Data contract is missing required `sla` quality/freshness guarantees.",
            instruction=(
                "Add an `sla` object specifying positive `freshness_max_minutes` "
                "and `completeness_min_pct` in (0, 100]."
            ),
        )
    else:
        freshness = sla.get("freshness_max_minutes")
        if not _is_finite_number(freshness) or freshness <= 0:
            add_finding(
                severity="ERROR",
                code="DAT02",
                wall="W1-Contract",
                path=rel_path,
                message=(
                    f"SLA `freshness_max_minutes` ({freshness!r}) must be a "
                    f"finite number strictly greater than 0."
                ),
                instruction=(
                    "Set `sla.freshness_max_minutes` to a positive numeric SLA "
                    "bound (for example, `60`)."
                ),
            )
        completeness = sla.get("completeness_min_pct")
        if not _is_finite_number(completeness) or not (0 < completeness <= 100):
            add_finding(
                severity="ERROR",
                code="DAT02",
                wall="W1-Contract",
                path=rel_path,
                message=(
                    f"SLA `completeness_min_pct` ({completeness!r}) must be a "
                    f"finite number in the range (0, 100]."
                ),
                instruction=(
                    "Set `sla.completeness_min_pct` to a numeric percentage "
                    "between 0 (exclusive) and 100 (inclusive), e.g. `99.5`."
                ),
            )

    schema = contract.get("schema")
    fields = schema.get("fields") if isinstance(schema, dict) else None
    if not fields:
        return

    for idx, field in enumerate(fields):
        raw_name = field.get("name")
        label = raw_name.strip() if _is_non_empty_str(raw_name) else f"fields[{idx}]"

        raw_sens = field.get("sensitivity")
        norm_sens = raw_sens.strip().lower() if isinstance(raw_sens, str) else ""
        if norm_sens not in VALID_SENSITIVITY:
            add_finding(
                severity="ERROR",
                code="DAT02",
                wall="W1-Contract",
                path=rel_path,
                message=(
                    f"Field `{label}` has missing or invalid `sensitivity` "
                    f"({raw_sens!r}); expected one of "
                    f"{', '.join(sorted(VALID_SENSITIVITY))}."
                ),
                instruction=(
                    f"Classify `{label}.sensitivity` as one of public, "
                    f"internal, confidential, or restricted."
                ),
            )

        pii = field.get("pii")
        if not isinstance(pii, bool):
            add_finding(
                severity="ERROR",
                code="DAT02",
                wall="W1-Contract",
                path=rel_path,
                message=(
                    f"Field `{label}` must declare an explicit boolean `pii` "
                    f"flag, got {pii!r}."
                ),
                instruction=(
                    f"Set `{label}.pii` to boolean `true` or `false` to govern "
                    f"personal data handling."
                ),
            )


def _index_fields(contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Builds a name -> field_dict index from contract.schema.fields."""
    schema = contract.get("schema")
    if not isinstance(schema, dict):
        return {}
    fields = schema.get("fields")
    if not isinstance(fields, list):
        return {}
    indexed: dict[str, dict[str, Any]] = {}
    for field in fields:
        raw_name = field.get("name")
        if _is_non_empty_str(raw_name):
            indexed[raw_name.strip()] = field
    return indexed


def _is_compatible_type_evolution(base_type: str, cand_type: str) -> bool:
    """Returns True if evolving base_type -> cand_type is backward compatible."""
    if base_type == cand_type:
        return True
    return base_type == "integer" and cand_type == "number"


def _check_dat03(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    baseline_rel: str,
    candidate_rel: str,
    standalone_mode: bool,
    add_finding: Any,
) -> None:
    """Enforces DAT03: backward-compatible schema evolution without major bump."""
    base_ver = _parse_semver(baseline.get("version"))
    if base_ver is None:
        raise FatalCliError(
            code="INVALID_SEMVER",
            message=(
                f"Baseline contract `{baseline_rel}` has missing or invalid "
                f"SemVer version: {baseline.get('version')!r}."
            ),
            instruction=(
                "Set baseline contract `version` to a valid `X.Y.Z` semantic "
                "version before running evolution checks."
            ),
        )

    cand_ver = _parse_semver(candidate.get("version"))
    if cand_ver is None:
        if standalone_mode:
            raise FatalCliError(
                code="INVALID_SEMVER",
                message=(
                    f"Candidate contract `{candidate_rel}` has missing or "
                    f"invalid SemVer version: {candidate.get('version')!r}."
                ),
                instruction=(
                    "Set candidate contract `version` to a valid `X.Y.Z` "
                    "semantic version before running evolution checks."
                ),
            )
        is_major_bump = False
    else:
        is_major_bump = cand_ver[0] > base_ver[0]

    if is_major_bump:
        return

    base_fields = _index_fields(baseline)
    cand_fields = _index_fields(candidate)
    version_hint = (
        f"Restore backward compatibility or bump the major version above "
        f"{base_ver[0]}.x.y (e.g. `{base_ver[0] + 1}.0.0`) and coordinate "
        f"consumer migration."
    )

    for fname, bf in base_fields.items():
        if fname not in cand_fields:
            add_finding(
                severity="ERROR",
                code="DAT03",
                wall="W1-Contract",
                path=candidate_rel,
                message=(
                    f"Breaking change without major version bump: baseline "
                    f"field `{fname}` was removed or renamed."
                ),
                instruction=version_hint,
            )
            continue

        cf = cand_fields[fname]

        b_type = bf.get("type").strip().lower() if isinstance(bf.get("type"), str) else ""
        c_type = cf.get("type").strip().lower() if isinstance(cf.get("type"), str) else ""
        if b_type and not _is_compatible_type_evolution(b_type, c_type):
            add_finding(
                severity="ERROR",
                code="DAT03",
                wall="W1-Contract",
                path=candidate_rel,
                message=(
                    f"Breaking type change without major version bump on field "
                    f"`{fname}`: `{b_type}` -> `{c_type or '<missing>'}`."
                ),
                instruction=version_hint,
            )

        b_enum = bf.get("enum")
        c_enum = cf.get("enum")
        if b_enum is None and c_enum is not None:
            add_finding(
                severity="ERROR",
                code="DAT03",
                wall="W1-Contract",
                path=candidate_rel,
                message=(
                    f"Breaking enum narrowing without major version bump on "
                    f"field `{fname}`: added `enum` constraint on previously "
                    f"unconstrained field."
                ),
                instruction=version_hint,
            )
        elif b_enum is not None and c_enum is not None:
            dropped = [val for val in b_enum if not _enum_contains(c_enum, val)]
            if dropped:
                add_finding(
                    severity="ERROR",
                    code="DAT03",
                    wall="W1-Contract",
                    path=candidate_rel,
                    message=(
                        f"Breaking enum narrowing without major version bump "
                        f"on field `{fname}`: removed value(s) {dropped!r}."
                    ),
                    instruction=version_hint,
                )

        b_req = bf.get("required") is True
        c_req = cf.get("required") is True
        if b_req and not c_req:
            add_finding(
                severity="ERROR",
                code="DAT03",
                wall="W1-Contract",
                path=candidate_rel,
                message=(
                    f"Breaking nullability relaxation without major version "
                    f"bump on field `{fname}`: `required` flipped true -> false."
                ),
                instruction=version_hint,
            )
        elif not b_req and c_req:
            add_finding(
                severity="ERROR",
                code="DAT03",
                wall="W1-Contract",
                path=candidate_rel,
                message=(
                    f"Breaking producer/backfill requirement without major "
                    f"version bump on field `{fname}`: `required` flipped "
                    f"false -> true."
                ),
                instruction=version_hint,
            )

        b_unit = bf.get("unit").strip() if _is_non_empty_str(bf.get("unit")) else None
        c_unit = cf.get("unit").strip() if _is_non_empty_str(cf.get("unit")) else None
        if b_unit is not None and b_unit != c_unit:
            add_finding(
                severity="ERROR",
                code="DAT03",
                wall="W1-Contract",
                path=candidate_rel,
                message=(
                    f"Breaking semantic unit change without major version bump "
                    f"on field `{fname}`: `{b_unit}` -> `{c_unit}`."
                ),
                instruction=version_hint,
            )

    for fname, cf in cand_fields.items():
        if fname in base_fields:
            continue
        if cf.get("required") is True:
            has_default = "default" in cf and cf["default"] is not None
            if not has_default:
                add_finding(
                    severity="ERROR",
                    code="DAT03",
                    wall="W1-Contract",
                    path=candidate_rel,
                    message=(
                        f"Breaking schema addition without major version bump: "
                        f"new field `{fname}` is `required: true` with no "
                        f"non-null `default`."
                    ),
                    instruction=(
                        f"Make `{fname}` optional (`required: false`), supply "
                        f"a non-null `default`, or bump the major version."
                    ),
                )


def _check_dat04_pipelines(
    contract: dict[str, Any],
    rel_path: str,
    add_finding: Any,
) -> None:
    """Enforces DAT04 on contract pipelines[] entries referencing notebooks."""
    pipelines = contract.get("pipelines")
    if not pipelines:
        return
    for idx, pipe in enumerate(pipelines):
        pname = (
            pipe["name"].strip()
            if _is_non_empty_str(pipe.get("name"))
            else f"pipelines[{idx}]"
        )
        entrypoint = pipe.get("entrypoint")
        if isinstance(entrypoint, str) and entrypoint.strip().lower().endswith(".ipynb"):
            add_finding(
                severity="ERROR",
                code="DAT04",
                wall="W3-MonolithLifecycle",
                path=rel_path,
                message=(
                    f"Production pipeline `{pname}` uses computational notebook "
                    f"entrypoint `{entrypoint.strip()}`."
                ),
                instruction=(
                    "Extract domain logic from the notebook into modular, "
                    "tested Python modules and point `entrypoint` to a `.py` "
                    "module or package."
                ),
            )
        command = pipe.get("command")
        if isinstance(command, str) and _NOTEBOOK_CMD_RE.search(command):
            add_finding(
                severity="ERROR",
                code="DAT04",
                wall="W3-MonolithLifecycle",
                path=rel_path,
                message=(
                    f"Production pipeline `{pname}` executes notebooks directly "
                    f"via command `{command.strip()}`."
                ),
                instruction=(
                    "Replace papermill/nbconvert/jupyter execution with a "
                    "reproducible Python module entrypoint and unit tests."
                ),
            )


def _is_sensitive_identifier(name: str) -> bool:
    """Returns True if an identifier denotes a secret/credential (excluding metadata)."""
    low = name.strip().lower()
    if not low:
        return False
    if any(low.endswith(suffix) for suffix in METADATA_EXEMPT_SUFFIXES):
        return False
    for token in SENSITIVE_ASSIGN_NAMES:
        if low == token or low.endswith("_" + token):
            return True
    return False


def _is_env_lookup_call(node: ast.AST) -> bool:
    """Returns True if node is os.getenv(...) or os.environ.get(...)."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Name) and func.id == "getenv":
        return True
    if isinstance(func, ast.Attribute):
        if func.attr == "getenv":
            return True
        if func.attr == "get":
            val = func.value
            if isinstance(val, ast.Name) and val.id == "environ":
                return True
            if isinstance(val, ast.Attribute) and val.attr == "environ":
                return True
    return False


def _extract_env_lookup_key(node: ast.AST) -> str | None:
    """Returns the string literal env var key from os.getenv/os.environ.get."""
    if not _is_env_lookup_call(node) or not isinstance(node, ast.Call):
        return None
    if node.args and isinstance(node.args[0], ast.Constant) and isinstance(
        node.args[0].value, str
    ):
        return node.args[0].value
    for kw in node.keywords:
        if (
            kw.arg == "key"
            and isinstance(kw.value, ast.Constant)
            and isinstance(kw.value.value, str)
        ):
            return kw.value.value
    return None


def _eval_static_str(root: ast.AST, max_nodes: int = 512) -> str | None:
    """Iteratively evaluates static Python string expressions without recursion.

    Supports string literals, `+` string concatenation, static f-strings, and
    static `<sep>.join([...])` calls. Returns None if any operand is dynamic or
    if the expression exceeds `max_nodes` AST nodes.
    """
    results: dict[int, str | None] = {}
    stack: list[tuple[ast.AST, bool]] = [(root, False)]
    visited = 0

    while stack:
        node, expanded = stack.pop()
        nid = id(node)
        if not expanded:
            visited += 1
            if visited > max_nodes:
                return None
            if isinstance(node, ast.Constant):
                results[nid] = node.value if isinstance(node.value, str) else None
                continue
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
                stack.append((node, True))
                stack.append((node.right, False))
                stack.append((node.left, False))
                continue
            if isinstance(node, ast.JoinedStr):
                if any(
                    isinstance(p, ast.FormattedValue)
                    and (p.format_spec is not None or p.conversion != -1)
                    for p in node.values
                ):
                    results[nid] = None
                    continue
                stack.append((node, True))
                for part in reversed(node.values):
                    if isinstance(part, ast.FormattedValue):
                        stack.append((part.value, False))
                    else:
                        stack.append((part, False))
                continue
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "join"
                and len(node.args) == 1
                and not node.keywords
                and isinstance(node.args[0], (ast.List, ast.Tuple))
            ):
                stack.append((node, True))
                stack.append((node.func.value, False))
                for elt in reversed(node.args[0].elts):
                    stack.append((elt, False))
                continue
            results[nid] = None
            continue

        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left_val = results.get(id(node.left))
            right_val = results.get(id(node.right))
            if left_val is not None and right_val is not None:
                results[nid] = left_val + right_val
            else:
                results[nid] = None
        elif isinstance(node, ast.JoinedStr):
            pieces: list[str] = []
            ok = True
            for part in node.values:
                val = (
                    results.get(id(part.value))
                    if isinstance(part, ast.FormattedValue)
                    else results.get(id(part))
                )
                if val is None:
                    ok = False
                    break
                pieces.append(val)
            results[nid] = "".join(pieces) if ok else None
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            sep = results.get(id(node.func.value))
            seq_node = node.args[0]
            if sep is None or not isinstance(seq_node, (ast.List, ast.Tuple)):
                results[nid] = None
            else:
                items: list[str] = []
                ok = True
                for elt in seq_node.elts:
                    ev = results.get(id(elt))
                    if ev is None:
                        ok = False
                        break
                    items.append(ev)
                results[nid] = sep.join(items) if ok else None
        else:
            results[nid] = None

    return results.get(id(root))


def _has_insecure_env_fallback(node: ast.AST) -> str | None:
    """Returns sensitive env key name if node has an insecure fallback literal."""
    if _is_env_lookup_call(node) and isinstance(node, ast.Call):
        env_key = _extract_env_lookup_key(node)
        if env_key and _is_sensitive_identifier(env_key):
            if _has_hardcoded_secret_value(node):
                return env_key
    elif isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        for idx, val in enumerate(node.values[:-1]):
            env_key = _extract_env_lookup_key(val)
            if env_key and _is_sensitive_identifier(env_key):
                for rhs in node.values[idx + 1 :]:
                    static_rhs = _eval_static_str(rhs)
                    if static_rhs is not None and static_rhs.strip() != "":
                        return env_key
    return None


def _has_hardcoded_secret_value(node: ast.AST) -> bool:
    """Returns True if an AST value node holds a hardcoded secret or insecure fallback."""
    static_val = _eval_static_str(node)
    if static_val is not None:
        return len(static_val.strip()) >= 4

    if _is_env_lookup_call(node) and isinstance(node, ast.Call):
        default_node: ast.AST | None = None
        if len(node.args) >= 2:
            default_node = node.args[1]
        else:
            for kw in node.keywords:
                if kw.arg == "default":
                    default_node = kw.value
                    break
        if default_node is not None:
            static_default = _eval_static_str(default_node)
            if static_default is not None and static_default.strip() != "":
                return True
        return False

    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        if any(_is_env_lookup_call(val) for val in node.values[:-1]):
            for val in node.values[1:]:
                static_rhs = _eval_static_str(val)
                if static_rhs is not None and static_rhs.strip() != "":
                    return True
    return False


def _is_shell_literal_secret(raw_val: str) -> bool:
    """Returns True if a shell/magic value is a hardcoded literal (>= 4 chars)."""
    val = raw_val.strip()
    if not val:
        return False
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        val = val[1:-1].strip()
    else:
        comment_idx = val.find(" #")
        if comment_idx != -1:
            val = val[:comment_idx].strip()
    if len(val) < 4:
        return False
    if val.startswith(("$", "`")):
        return False
    return True


def _extract_shell_secret_var(shell_cmd: str) -> str | None:
    """Finds a sensitive env assignment with a hardcoded literal in a shell line."""
    stripped = shell_cmd.strip()
    if not stripped or stripped.startswith("#"):
        return None
    try:
        tokens = shlex.split(stripped, comments=True)
    except ValueError:
        tokens = stripped.split()
    for token in tokens:
        if token in ("export", "env", "set", "local", "declare", "readonly"):
            continue
        match = _SHELL_ASSIGN_RE.match(token)
        if not match:
            continue
        var_name, raw_val = match.group(1), match.group(2)
        if _is_sensitive_identifier(var_name) and _is_shell_literal_secret(raw_val):
            return var_name
    return None


def _scan_magic_and_shell_secrets(code_text: str) -> str | None:
    """Scans Jupyter %env/%set_env/!/%%bash/%%sh lines for hardcoded secrets."""
    lines = code_text.splitlines()
    if not lines:
        return None

    in_shell_cell = bool(_SHELL_CELL_MAGIC_RE.match(lines[0]))
    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        if not stripped:
            continue
        if in_shell_cell and idx > 0:
            hit = _extract_shell_secret_var(stripped)
            if hit is not None:
                return hit
            continue

        if stripped.startswith("%"):
            eq_match = _MAGIC_ENV_EQ_RE.match(stripped)
            if eq_match:
                var_name, raw_val = eq_match.group(1), eq_match.group(2)
                if _is_sensitive_identifier(var_name) and _is_shell_literal_secret(
                    raw_val
                ):
                    return var_name
                continue
            ws_match = _MAGIC_ENV_WS_RE.match(stripped)
            if ws_match:
                var_name, raw_val = ws_match.group(1), ws_match.group(2)
                if _is_sensitive_identifier(var_name) and _is_shell_literal_secret(
                    raw_val
                ):
                    return var_name
            continue

        if stripped.startswith("!"):
            shell_body = stripped.lstrip("!").strip()
            hit = _extract_shell_secret_var(shell_body)
            if hit is not None:
                return hit

    return None


def _extract_assign_target_name(target: ast.AST) -> str | None:
    """Extracts identifier/attribute/string-key name from an assignment target."""
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    if isinstance(target, ast.Subscript):
        slc = target.slice
        if isinstance(slc, ast.Constant) and isinstance(slc.value, str):
            return slc.value
    return None


def _sanitize_jupyter_source(code_text: str) -> str:
    """Replaces Jupyter line/cell magics with comments so Python AST can inspect code."""
    out_lines: list[str] = []
    for line in code_text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("%", "!")):
            out_lines.append("# magic")
        else:
            out_lines.append(line)
    return "\n".join(out_lines)


def _scan_code_cell_secrets(
    code_text: str,
    rel_path: str,
    cell_index: int,
    add_finding: Any,
) -> None:
    """Scans a notebook code cell for hardcoded credentials without literal leaks."""
    secret_instruction = (
        "Remove hardcoded credentials from the notebook, rotate any exposed "
        "secrets, and load credentials from environment variables or a secret "
        "manager at runtime."
    )
    reported = False

    for label, pattern in SECRET_PREFIX_REGEXES:
        if pattern.search(code_text):
            add_finding(
                severity="ERROR",
                code="DAT04",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:cell[{cell_index}]",
                message=(
                    f"Notebook code cell {cell_index} contains a hardcoded "
                    f"credential matching `{label}`."
                ),
                instruction=secret_instruction,
            )
            reported = True
            break

    if not reported:
        magic_var = _scan_magic_and_shell_secrets(code_text)
        if magic_var is not None:
            add_finding(
                severity="ERROR",
                code="DAT04",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:cell[{cell_index}]",
                message=(
                    f"Notebook code cell {cell_index} sets hardcoded secret "
                    f"for `{magic_var}` via Jupyter magic or shell command."
                ),
                instruction=secret_instruction,
            )
            reported = True

    sanitized = _sanitize_jupyter_source(code_text)
    try:
        tree = ast.parse(sanitized, filename=f"{rel_path}:cell[{cell_index}]")
    except RecursionError as err:
        raise FatalCliError(
            code="INVALID_NOTEBOOK",
            message=(
                f"Notebook `{rel_path}` cell {cell_index} exceeded maximum "
                f"AST nesting depth."
            ),
            instruction="Simplify deeply nested syntax in the notebook cell and re-run.",
        ) from err
    except (SyntaxError, ValueError):
        if not reported:
            for match in _FALLBACK_ASSIGN_RE.finditer(code_text):
                var_name = match.group(1)
                if _is_sensitive_identifier(var_name):
                    add_finding(
                        severity="ERROR",
                        code="DAT04",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:cell[{cell_index}]",
                        message=(
                            f"Notebook code cell {cell_index} assigns a "
                            f"hardcoded literal to sensitive variable `{var_name}`."
                        ),
                        instruction=secret_instruction,
                    )
                    break
        return

    if reported:
        return

    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.BinOp, ast.JoinedStr, ast.Call)):
            composed_str = _eval_static_str(node)
            if composed_str is not None:
                for label, pattern in SECRET_PREFIX_REGEXES:
                    if pattern.search(composed_str):
                        add_finding(
                            severity="ERROR",
                            code="DAT04",
                            wall="W3-MonolithLifecycle",
                            path=f"{rel_path}:cell[{cell_index}]",
                            message=(
                                f"Notebook code cell {cell_index} constructs a "
                                f"hardcoded credential matching `{label}`."
                            ),
                            instruction=secret_instruction,
                        )
                        return
        fallback_key = _has_insecure_env_fallback(node)
        if fallback_key is not None:
            add_finding(
                severity="ERROR",
                code="DAT04",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:cell[{cell_index}]",
                message=(
                    f"Notebook code cell {cell_index} provides an insecure "
                    f"hardcoded fallback for sensitive env var `{fallback_key}`."
                ),
                instruction=secret_instruction,
            )
            return
        if isinstance(node, ast.Assign):
            if _has_hardcoded_secret_value(node.value):
                for target in node.targets:
                    tname = _extract_assign_target_name(target)
                    if tname and _is_sensitive_identifier(tname):
                        add_finding(
                            severity="ERROR",
                            code="DAT04",
                            wall="W3-MonolithLifecycle",
                            path=f"{rel_path}:cell[{cell_index}]",
                            message=(
                                f"Notebook code cell {cell_index} assigns a "
                                f"hardcoded secret or insecure fallback to `{tname}`."
                            ),
                            instruction=secret_instruction,
                        )
                        return
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            tname = _extract_assign_target_name(node.target)
            if (
                tname
                and _is_sensitive_identifier(tname)
                and _has_hardcoded_secret_value(node.value)
            ):
                add_finding(
                    severity="ERROR",
                    code="DAT04",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_path}:cell[{cell_index}]",
                    message=(
                        f"Notebook code cell {cell_index} assigns a hardcoded "
                        f"secret or insecure fallback to `{tname}`."
                    ),
                    instruction=secret_instruction,
                )
                return
        elif isinstance(node, ast.Call):
            for kw in node.keywords:
                if (
                    kw.arg
                    and _is_sensitive_identifier(kw.arg)
                    and _has_hardcoded_secret_value(kw.value)
                ):
                    add_finding(
                        severity="ERROR",
                        code="DAT04",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:cell[{cell_index}]",
                        message=(
                            f"Notebook code cell {cell_index} passes a hardcoded "
                            f"secret to keyword argument `{kw.arg}`."
                        ),
                        instruction=secret_instruction,
                    )
                    return
        elif isinstance(node, ast.Dict):
            for key_node, val_node in zip(node.keys, node.values):
                if (
                    isinstance(key_node, ast.Constant)
                    and isinstance(key_node.value, str)
                    and _is_sensitive_identifier(key_node.value)
                    and _has_hardcoded_secret_value(val_node)
                ):
                    add_finding(
                        severity="ERROR",
                        code="DAT04",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:cell[{cell_index}]",
                        message=(
                            f"Notebook code cell {cell_index} embeds a "
                            f"hardcoded secret for dictionary key "
                            f"`{key_node.value}`."
                        ),
                        instruction=secret_instruction,
                    )
                    return
        children = list(ast.iter_child_nodes(node))
        for child in reversed(children):
            stack.append(child)


def _check_dat04_notebook_file(
    nb_path: Path,
    rel_path: str,
    logical_rel: str,
    scan_root: Path,
    check_scan_root_name: bool,
    add_finding: Any,
) -> None:
    """Enforces DAT04 on a single .ipynb file (prod path, secrets, execution order)."""
    rel_parts = (
        Path(_normalize_rel_path(rel_path)).parts[:-1]
        + Path(_normalize_rel_path(logical_rel)).parts[:-1]
    )
    prod_hits = [part for part in rel_parts if part.lower() in PROD_PATH_SEGMENTS]
    if (
        not prod_hits
        and check_scan_root_name
        and scan_root.name.lower() in PROD_PATH_SEGMENTS
    ):
        prod_hits = [scan_root.name]
    if prod_hits:
        add_finding(
            severity="ERROR",
            code="DAT04",
            wall="W3-MonolithLifecycle",
            path=rel_path,
            message=(
                f"Notebook `{rel_path}` resides inside production path "
                f"segment `{prod_hits[0]}`."
            ),
            instruction=(
                "Move exploratory notebooks under `notebooks/`, `experiments/`, "
                "or `research/`, and extract production logic into tested "
                "Python modules."
            ),
        )

    nb = _load_json_object(nb_path, "notebook", err_code="INVALID_NOTEBOOK")
    cells = nb.get("cells")
    if not isinstance(cells, list):
        raise FatalCliError(
            code="INVALID_NOTEBOOK",
            message=f"Notebook `{rel_path}` is missing a valid `cells` array.",
            instruction="Ensure the `.ipynb` file conforms to nbformat v4 with a `cells` list.",
        )

    code_counts: list[int | None] = []
    for idx, cell in enumerate(cells):
        if not isinstance(cell, dict):
            raise FatalCliError(
                code="INVALID_NOTEBOOK",
                message=f"Notebook `{rel_path}` cell {idx} must be a JSON object.",
                instruction="Repair malformed cell entries in the `.ipynb` file.",
            )
        cell_type = cell.get("cell_type")
        if not isinstance(cell_type, str):
            raise FatalCliError(
                code="INVALID_NOTEBOOK",
                message=f"Notebook `{rel_path}` cell {idx} is missing string `cell_type`.",
                instruction="Ensure every notebook cell declares a valid `cell_type` string.",
            )
        raw_source = cell.get("source", "")
        if isinstance(raw_source, str):
            source_text = raw_source
        elif isinstance(raw_source, list) and all(
            isinstance(chunk, str) for chunk in raw_source
        ):
            source_text = "".join(raw_source)
        else:
            raise FatalCliError(
                code="INVALID_NOTEBOOK",
                message=(
                    f"Notebook `{rel_path}` cell {idx} has invalid `source` "
                    f"(expected string or list of strings)."
                ),
                instruction="Fix cell `source` in the `.ipynb` file to be a string or string list.",
            )

        if cell_type != "code":
            continue

        exec_count = cell.get("execution_count")
        if exec_count is not None and (
            isinstance(exec_count, bool) or not isinstance(exec_count, int)
        ):
            raise FatalCliError(
                code="INVALID_NOTEBOOK",
                message=(
                    f"Notebook `{rel_path}` code cell {idx} has invalid "
                    f"`execution_count` ({exec_count!r}); expected integer or null."
                ),
                instruction="Set `execution_count` to an integer or null in the `.ipynb` file.",
            )
        code_counts.append(exec_count)
        _scan_code_cell_secrets(source_text, rel_path, idx, add_finding)

    seen_null = False
    prev_int: int | None = None
    order_defect: str | None = None
    for count in code_counts:
        if count is None:
            seen_null = True
            continue
        if seen_null:
            order_defect = (
                f"Notebook `{rel_path}` has unexecuted (`null`) code cell(s) "
                f"appearing before or interleaved with executed cells "
                f"({code_counts!r})."
            )
            break
        if count <= 0:
            order_defect = (
                f"Notebook `{rel_path}` has non-positive `execution_count` "
                f"{count} ({code_counts!r})."
            )
            break
        if prev_int is not None and count <= prev_int:
            order_defect = (
                f"Notebook `{rel_path}` has non-monotonic `execution_count` "
                f"sequence {code_counts!r} (out-of-order or repeated execution)."
            )
            break
        prev_int = count

    if order_defect is not None:
        add_finding(
            severity="ERROR",
            code="DAT04",
            wall="W3-MonolithLifecycle",
            path=rel_path,
            message=order_defect,
            instruction=(
                "Restart the kernel and run all cells top-to-bottom for "
                "strictly increasing execution counts, or clear all outputs "
                "before committing exploratory notebooks."
            ),
        )


def _check_dat05(
    contract: dict[str, Any],
    rel_path: str,
    add_finding: Any,
) -> None:
    """Enforces DAT05: agent-ready semantic metadata (WARNING; ERROR with --strict)."""
    schema = contract.get("schema")
    fields = schema.get("fields") if isinstance(schema, dict) else None
    if not fields:
        return

    for idx, field in enumerate(fields):
        raw_name = field.get("name")
        fname = raw_name.strip() if _is_non_empty_str(raw_name) else f"fields[{idx}]"
        fname_lower = fname.lower()

        raw_type = field.get("type")
        norm_type = raw_type.strip().lower() if isinstance(raw_type, str) else ""

        raw_desc = field.get("description")
        desc = raw_desc.strip() if isinstance(raw_desc, str) else ""
        words = _WORD_RE.findall(desc)

        # (a) Untyped opaque field lacking non-empty nested properties.
        if norm_type in OPAQUE_TYPES:
            props = field.get("properties")
            if not (isinstance(props, dict) and len(props) > 0):
                add_finding(
                    severity="WARNING",
                    code="DAT05",
                    wall="W5-AgentHarness",
                    path=rel_path,
                    message=(
                        f"Field `{fname}` uses opaque type `{norm_type}` "
                        f"without nested `properties` schema."
                    ),
                    instruction=(
                        f"Replace `{fname}.type` with a concrete primitive/"
                        f"array type or declare explicit nested `properties`."
                    ),
                )

        # (b) Terse/placeholder description (when non-empty; missing handled by DAT01).
        if desc and (len(desc) < 12 or len(words) < 3):
            add_finding(
                severity="WARNING",
                code="DAT05",
                wall="W5-AgentHarness",
                path=rel_path,
                message=(
                    f"Field `{fname}` has terse description {desc!r} "
                    f"(< 12 chars or < 3 words), leaving agents without "
                    f"semantic context."
                ),
                instruction=(
                    f"Expand `{fname}.description` to at least 12 characters "
                    f"and 3 words explaining business meaning and calculation."
                ),
            )

        # (c) Cryptic field name without rich description (>= 24 chars and >= 5 words).
        if _is_non_empty_str(raw_name):
            is_cryptic = bool(_CRYPTIC_NAME_RE.match(fname)) or (
                len(fname) <= 2 and fname_lower != "id"
            )
            if is_cryptic and not (len(desc) >= 24 and len(words) >= 5):
                add_finding(
                    severity="WARNING",
                    code="DAT05",
                    wall="W5-AgentHarness",
                    path=rel_path,
                    message=(
                        f"Field `{fname}` uses a cryptic identifier without a "
                        f"rich semantic description (>= 24 chars and >= 5 words)."
                    ),
                    instruction=(
                        f"Rename `{fname}` to a self-describing domain term or "
                        f"provide a rich business description (>= 24 chars, >= 5 words)."
                    ),
                )

            # (d) Quantitative/monetary/duration field missing non-empty unit.
            needs_unit = fname_lower in UNIT_REQUIRED_EXACT or any(
                fname_lower.endswith(suffix) for suffix in UNIT_REQUIRED_SUFFIXES
            )
            if needs_unit and not _is_non_empty_str(field.get("unit")):
                add_finding(
                    severity="WARNING",
                    code="DAT05",
                    wall="W5-AgentHarness",
                    path=rel_path,
                    message=(
                        f"Quantitative/monetary/duration field `{fname}` is "
                        f"missing an explicit non-empty `unit`."
                    ),
                    instruction=(
                        f"Declare `{fname}.unit` explicitly (e.g., `USD`, `cents`, "
                        f"`ms`, `seconds`, `kg`, or `percent`) so agents cannot "
                        f"misinterpret scale."
                    ),
                )


def _check_dat06(
    contract: dict[str, Any],
    rel_path: str,
    script_root: Path,
    add_finding: Any,
) -> None:
    """Enforces DAT06: executable data-product fitness check references."""
    checks = contract.get("fitness_checks")
    if not checks:
        add_finding(
            severity="ERROR",
            code="DAT06",
            wall="W5-AgentHarness",
            path=rel_path,
            message=(
                "Data contract is missing executable `fitness_checks` for "
                "automated data-product governance."
            ),
            instruction=(
                "Add at least one entry in `fitness_checks` referencing an "
                "in-repo `script` or runnable `command`."
            ),
        )
        return

    root_resolved = script_root.resolve()
    for idx, check in enumerate(checks):
        cid = (
            check["id"].strip()
            if _is_non_empty_str(check.get("id"))
            else f"fitness_checks[{idx}]"
        )
        raw_cmd = check.get("command")
        has_cmd = _is_non_empty_str(raw_cmd)

        raw_script = check.get("script")
        has_script_key = "script" in check and raw_script is not None
        script_str = raw_script.strip() if isinstance(raw_script, str) else ""

        if not has_cmd and not script_str:
            add_finding(
                severity="ERROR",
                code="DAT06",
                wall="W5-AgentHarness",
                path=rel_path,
                message=(
                    f"Fitness check `{cid}` declares neither a runnable "
                    f"`command` nor a valid in-repo `script`."
                ),
                instruction=(
                    f"Configure `{cid}` with an executable `command` or an "
                    f"existing in-repo `script` path."
                ),
            )
            continue

        if has_script_key and not isinstance(raw_script, str):
            add_finding(
                severity="ERROR",
                code="DAT06",
                wall="W5-AgentHarness",
                path=rel_path,
                message=f"Fitness check `{cid}` has non-string `script` value.",
                instruction=f"Set `{cid}.script` to a relative path inside the repository.",
            )
            continue

        if script_str:
            script_path = Path(script_str)
            if ".." in script_path.parts:
                add_finding(
                    severity="ERROR",
                    code="DAT06",
                    wall="W5-AgentHarness",
                    path=rel_path,
                    message=(
                        f"Fitness check `{cid}` script `{script_str}` uses "
                        f"parent-directory traversal (`..`) outside root."
                    ),
                    instruction=(
                        f"Replace `{cid}.script` with a clean relative path "
                        f"contained within the data product repository."
                    ),
                )
                continue

            candidate = (
                script_path
                if script_path.is_absolute()
                else (root_resolved / script_path)
            )
            try:
                resolved = candidate.resolve(strict=True)
            except OSError:
                add_finding(
                    severity="ERROR",
                    code="DAT06",
                    wall="W5-AgentHarness",
                    path=rel_path,
                    message=(
                        f"Fitness check `{cid}` script `{script_str}` does "
                        f"not exist."
                    ),
                    instruction=(
                        f"Create the executable fitness check script at "
                        f"`{script_str}` or update `{cid}.script` to an "
                        f"existing in-repo file."
                    ),
                )
                continue

            if not resolved.is_relative_to(root_resolved):
                add_finding(
                    severity="ERROR",
                    code="DAT06",
                    wall="W5-AgentHarness",
                    path=rel_path,
                    message=(
                        f"Fitness check `{cid}` script `{script_str}` resolves "
                        f"outside the repository root."
                    ),
                    instruction=(
                        f"Point `{cid}.script` to a regular file located "
                        f"strictly inside the repository without external symlinks."
                    ),
                )
                continue

            if not resolved.is_file():
                add_finding(
                    severity="ERROR",
                    code="DAT06",
                    wall="W5-AgentHarness",
                    path=rel_path,
                    message=(
                        f"Fitness check `{cid}` script `{script_str}` is not "
                        f"a regular file."
                    ),
                    instruction=f"Point `{cid}.script` to an executable script file.",
                )


def _build_parser() -> _JsonAwareArgumentParser:
    """Constructs the CLI argument parser for check_data_product."""
    parser = _JsonAwareArgumentParser(
        prog="check_data_product.py",
        description=(
            "Validate data contracts, schema evolution, fitness checks, and "
            "notebook hygiene for agent-ready data products (DAT01-DAT06)."
        ),
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="Repository root directory (defaults to `.` when no explicit target is given).",
    )
    parser.add_argument(
        "--contract",
        default=None,
        help="Path to a data_contract.json manifest (Contract Mode).",
    )
    parser.add_argument(
        "--baseline",
        default=None,
        help="Path to baseline data contract JSON for DAT03 evolution checks.",
    )
    parser.add_argument(
        "--candidate",
        default=None,
        help="Path to candidate data contract JSON for standalone DAT03 evolution checks.",
    )
    parser.add_argument(
        "--scan-notebooks",
        default=None,
        help="Directory (or single .ipynb file) to scan for DAT04 notebook checks.",
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help="Scope notebook scans to files changed in git relative to --base-ref.",
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only comparison (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        default=None,
        help="Comma-separated list of changed file paths to scope notebook scans.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (DAT05) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser


def _render_text(report: dict[str, Any]) -> str:
    """Renders a concise human-readable summary of findings."""
    lines: list[str] = []
    for item in report["findings"]:
        lines.append(
            f"[{item['severity']}] {item['code']} ({item['wall']}) "
            f"{item['path']}: {item['message']}"
        )
        lines.append(f"  -> {item['instruction']}")
    status = "PASSED" if report["passed"] else "FAILED"
    lines.append(
        f"{report['tool']} {status}: errors={report['error_count']} "
        f"warnings={report['warning_count']} checked={len(report['checked_files'])}"
    )
    return "\n".join(lines)


def _run_checks(args: argparse.Namespace) -> dict[str, Any]:
    """Executes the selected data-product verification modes and returns report."""
    has_explicit_repo = args.repo is not None
    has_contract = args.contract is not None
    has_baseline = args.baseline is not None
    has_candidate = args.candidate is not None
    has_scan_nb = args.scan_notebooks is not None

    # Validate mutually exclusive / incomplete evolution flag combinations first.
    if has_contract and has_candidate:
        raise FatalCliError(
            code="CONFLICTING_CONTRACT_FLAGS",
            message="Cannot pass `--contract` together with `--candidate`.",
            instruction=(
                "Use `--baseline <v1.json> --candidate <v2.json>` for "
                "standalone evolution checks, OR `--baseline <v1.json> "
                "--contract <v2.json>` to combine contract validation with "
                "evolution checks."
            ),
        )
    if (has_baseline and not has_candidate and not has_contract) or (
        has_candidate and not has_baseline
    ):
        raise FatalCliError(
            code="INCOMPLETE_EVOLUTION_PAIR",
            message=(
                "`--baseline` and `--candidate` must be paired (or pair "
                "`--baseline` with `--contract`)."
            ),
            instruction=(
                "Provide both `--baseline` and `--candidate` for standalone "
                "evolution checks, or provide `--baseline` with `--contract`."
            ),
        )

    repo_path: Path | None = None
    if has_explicit_repo:
        repo_candidate = Path(args.repo)
        if not repo_candidate.exists():
            raise FatalCliError(
                code="MISSING_PATH",
                message=f"--repo directory does not exist: {args.repo!r}.",
                instruction="Pass an existing repository directory path to --repo.",
            )
        if not repo_candidate.is_dir():
            raise FatalCliError(
                code="INVALID_PATH",
                message=f"--repo path is not a directory: {args.repo!r}.",
                instruction="Pass a directory path (not a file) to --repo.",
            )
        repo_path = repo_candidate.resolve()

    # Mode 1: Standalone Evolution Mode (--baseline + --candidate, no --contract, no --scan-notebooks).
    standalone_evolution = (
        has_baseline and has_candidate and not has_contract and not has_scan_nb
    )

    findings: list[Finding] = []
    checked_files: set[str] = set()

    def add_finding(
        *,
        severity: str,
        code: str,
        wall: str,
        path: str,
        message: str,
        instruction: str,
    ) -> None:
        eff_sev = "ERROR" if (args.strict and severity == "WARNING") else severity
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

    # Determine active roots for display paths, contract discovery, and notebook scans.
    implicit_default_repo = (
        not has_explicit_repo
        and not has_contract
        and not has_baseline
        and not has_candidate
        and not has_scan_nb
    )
    effective_repo = (
        repo_path
        if repo_path is not None
        else (Path(".").resolve() if implicit_default_repo else None)
    )

    contract_path: Path | None = None
    if has_contract:
        contract_path = _resolve_cli_file(args.contract, repo_path, "--contract")
    elif not has_candidate and effective_repo is not None:
        auto_contract = effective_repo / "data_contract.json"
        if auto_contract.exists() or auto_contract.is_symlink():
            try:
                resolved_auto = auto_contract.resolve(strict=True)
            except OSError as err:
                raise FatalCliError(
                    code="INVALID_MANIFEST",
                    message=(
                        f"Auto-discovered `data_contract.json` is a broken or "
                        f"unreadable symlink: {err}"
                    ),
                    instruction=(
                        "Replace the broken `data_contract.json` symlink with "
                        "a valid UTF-8 JSON contract inside the repository."
                    ),
                ) from err
            if not resolved_auto.is_relative_to(effective_repo):
                raise FatalCliError(
                    code="SYMLINK_ESCAPE",
                    message=(
                        "Auto-discovered `data_contract.json` symlink resolves "
                        "outside the repository root."
                    ),
                    instruction=(
                        "Keep `data_contract.json` strictly inside `--repo` "
                        "without external symlinks."
                    ),
                )
            if not resolved_auto.is_file():
                raise FatalCliError(
                    code="INVALID_MANIFEST",
                    message=(
                        "Auto-discovered `data_contract.json` is not a regular file."
                    ),
                    instruction=(
                        "Ensure `data_contract.json` at the repository root is "
                        "a regular UTF-8 JSON file."
                    ),
                )
            contract_path = resolved_auto

    scan_target: Path | None = None
    if has_scan_nb:
        scan_target = _resolve_cli_dir_or_notebook(
            args.scan_notebooks, repo_path, "--scan-notebooks"
        )
    elif not standalone_evolution and effective_repo is not None:
        scan_target = effective_repo

    display_roots: list[Path] = []
    if repo_path is not None:
        display_roots.append(repo_path)
    if scan_target is not None:
        display_roots.append(
            scan_target.resolve()
            if scan_target.is_dir()
            else scan_target.parent.resolve()
        )
    if contract_path is not None:
        display_roots.append(contract_path.parent.resolve())
    if effective_repo is not None and effective_repo not in display_roots:
        display_roots.append(effective_repo)

    # Diff scope validation (fail-closed outside git / on invalid --changed-files).
    diff_root: Path
    if scan_target is not None:
        diff_root = (
            scan_target.resolve()
            if scan_target.is_dir()
            else scan_target.parent.resolve()
        )
    elif effective_repo is not None:
        diff_root = effective_repo
    elif contract_path is not None:
        diff_root = contract_path.parent.resolve()
    else:
        diff_root = Path(".").resolve()

    allowed_diff_roots: list[Path] = [diff_root]
    if repo_path is not None and repo_path not in allowed_diff_roots:
        allowed_diff_roots.append(repo_path)

    changed_paths = _collect_changed_paths(
        diff_root=diff_root,
        allowed_roots=allowed_diff_roots,
        diff_only=bool(args.diff_only),
        base_ref=args.base_ref,
        changed_files_csv=args.changed_files,
    )

    # Standalone / Paired Evolution checks (DAT03 when --baseline + --candidate).
    if has_baseline and has_candidate:
        base_path = _resolve_cli_file(args.baseline, repo_path, "--baseline")
        cand_path = _resolve_cli_file(args.candidate, repo_path, "--candidate")
        base_rel = _display_path(base_path, display_roots)
        cand_rel = _display_path(cand_path, display_roots)
        base_data = _load_json_object(base_path, "baseline contract")
        cand_data = _load_json_object(cand_path, "candidate contract")
        _validate_contract_structure(base_data, base_rel)
        _validate_contract_structure(cand_data, cand_rel)
        checked_files.update({base_rel, cand_rel})
        _check_dat03(
            base_data,
            cand_data,
            baseline_rel=base_rel,
            candidate_rel=cand_rel,
            standalone_mode=True,
            add_finding=add_finding,
        )

    # Contract Mode (DAT01, DAT02, DAT04-pipelines, DAT05, DAT06, plus optional DAT03).
    if contract_path is not None:
        contract_rel = _display_path(contract_path, display_roots)
        contract_data = _load_json_object(contract_path, "data contract")
        _validate_contract_structure(contract_data, contract_rel)
        checked_files.add(contract_rel)

        script_root = (
            repo_path if has_explicit_repo and repo_path is not None else contract_path.parent.resolve()
        )
        _check_dat01(contract_data, contract_rel, add_finding)
        _check_dat02(contract_data, contract_rel, add_finding)
        if has_baseline:
            base_path = _resolve_cli_file(args.baseline, repo_path, "--baseline")
            base_rel = _display_path(base_path, display_roots)
            base_data = _load_json_object(base_path, "baseline contract")
            _validate_contract_structure(base_data, base_rel)
            checked_files.add(base_rel)
            _check_dat03(
                base_data,
                contract_data,
                baseline_rel=base_rel,
                candidate_rel=contract_rel,
                standalone_mode=False,
                add_finding=add_finding,
            )
        _check_dat04_pipelines(contract_data, contract_rel, add_finding)
        _check_dat05(contract_data, contract_rel, add_finding)
        _check_dat06(contract_data, contract_rel, script_root, add_finding)

    # Notebook Scan Mode (DAT04 on *.ipynb files, filtered when diff-scoped).
    if scan_target is not None:
        notebooks = _walk_notebooks(scan_target, repo_root=effective_repo)
        for nb_resolved, nb_rel, nb_root in notebooks:
            if changed_paths is not None and nb_resolved not in changed_paths:
                continue
            disp_rel = _display_path(nb_resolved, display_roots)
            checked_files.add(disp_rel)
            check_root_name = has_scan_nb and (
                effective_repo is None or nb_root.resolve() != effective_repo
            )
            _check_dat04_notebook_file(
                nb_resolved,
                disp_rel,
                nb_rel,
                nb_root,
                check_root_name,
                add_finding,
            )

    error_count = sum(1 for item in findings if item.severity == "ERROR")
    warning_count = sum(1 for item in findings if item.severity == "WARNING")
    return {
        "tool": TOOL_NAME,
        "passed": error_count == 0,
        "error_count": error_count,
        "warning_count": warning_count,
        "diff_only": bool(args.diff_only),
        "checked_files": sorted(checked_files),
        "findings": [item.to_dict() for item in findings],
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the data-product governance audit from command-line arguments.

    Args:
        argv: Optional. The command-line arguments to parse, excluding the
            program name. Defaults to None, which parses `sys.argv[1:]`.

    Returns:
        The process exit code: 0 when all checks pass, 1 when policy errors are
        found, or 2 when a fatal CLI, I/O, or schema error occurs.

    Raises:
        SystemExit: If command-line argument parsing fails or `--help` is
            requested.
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
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
