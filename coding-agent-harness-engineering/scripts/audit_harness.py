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
"""Audits coding-agent harness configurations and repositories against fitness rules.

Inspects harness manifests (`harness.json`) and Python repositories against six
structural and architectural fitness rules (`HRN01`-`HRN06`):

  - HRN01: Feedforward-only structural rule missing a computational sensor.
  - HRN02: Non-actionable sensor diagnostic lacking agent self-correction text.
  - HRN03: Architectural dependency fitness violation (`layer_rules`).
  - HRN04: Missing left-shifted fast computational sensor (<= 10 seconds).
  - HRN05: Inferential sensor substituting for a deterministic check.
  - HRN06: Ambient affordance, file length, or McCabe complexity drift.

Typical usage:

    python3 -B scripts/audit_harness.py --repo . --strict --json
    python3 -B scripts/audit_harness.py --repo . --diff-only --strict
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
from collections.abc import Iterable, Sequence
import dataclasses
import json
import math
import os
from pathlib import Path
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "audit_harness"

DETERMINISTIC_CATEGORIES: frozenset[str] = frozenset({
    "syntax",
    "types",
    "imports",
    "schema",
    "formatting",
    "secrets",
})

LEFT_SHIFT_STAGES: frozenset[str] = frozenset({
    "inner_loop",
    "pre_commit",
})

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

DEFAULT_MAX_FILE_LINES = 500
DEFAULT_MAX_COMPLEXITY = 12
FAST_SENSOR_MAX_SECONDS = 10
MIN_INSTRUCTION_CHARS = 12
MIN_INSTRUCTION_WORDS = 3

_ALLOW_COMPLEXITY_RE = re.compile(r"#\s*harness:\s*allow-complexity\b")
_DIFF_FILE_RE = re.compile(r"^\+\+\+ b/(.+?)\t?$")
_DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_RENAME_TO_PREFIX = "rename to "


class HarnessUsageError(Exception):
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
    """Represents a single deterministic harness finding with remediation guidance.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `HRN01` through `HRN06`.
        wall: The harness fitness category associated with the rule.
        path: The repo-relative file path and optional line location.
        message: The description of the detected harness violation.
        instruction: The actionable self-correction guidance for the finding.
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


def _is_strict_int(value: Any) -> bool:
    """Returns True for plain integers, excluding booleans."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> bool:
    """Returns True for finite ints/floats, excluding booleans and NaN/Inf."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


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
        if norm[idx:idx + 4] == "/**/":
            parts.append("/(?:[^/]+/)*")
            idx += 4
        elif norm[idx:idx + 3] == "/**" and idx + 3 == length:
            parts.append("(?:/.*)")
            idx += 3
        elif norm[idx:idx + 3] == "**/":
            parts.append("(?:[^/]+/)*")
            idx += 3
        elif norm[idx:idx + 2] == "**":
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


def _glob_match(rel_posix_path: str, pattern: str) -> bool:
    """Returns True when `rel_posix_path` matches a POSIX glob pattern."""
    return bool(_compile_glob(pattern).match(_normalize_posix(rel_posix_path)))


def _matches_any_glob(rel_posix_path: str, patterns: Sequence[str]) -> bool:
    """Returns True if `rel_posix_path` matches any glob in `patterns`."""
    return any(_glob_match(rel_posix_path, pat) for pat in patterns)


def _matches_forbidden_import(imported_module: str, forbidden: str) -> bool:
    """Matches imports strictly on dot-separated module boundaries."""
    clean_mod = imported_module.strip(".")
    clean_forbid = forbidden.strip(".")
    if not clean_mod or not clean_forbid:
        return False
    return clean_mod == clean_forbid or clean_mod.startswith(clean_forbid + ".")


def _run_git(repo: Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Executes a read-only git command inside `repo`."""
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
            dest = line[len(_RENAME_TO_PREFIX):].rstrip("\t")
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
        line_count = len(file_path.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return {1}
    return set(range(1, max(1, line_count) + 1))


def _resolve_git_root(repo: Path) -> Path:
    """Verifies `repo` is inside a git work tree and returns its root path."""
    inside = _run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        raise HarnessUsageError(
            "NOT_A_GIT_REPO",
            f"`--diff-only` requires a git repository (not found at {repo}).",
            "Run inside a git repository or pass `--changed-files <csv>` explicitly.",
        )
    top_proc = _run_git(repo, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0:
        raise HarnessUsageError(
            "GIT_TOPLEVEL_ERROR",
            f"Failed to resolve git repository root for {repo}.",
            "Verify git repository integrity or pass `--changed-files <csv>`.",
        )
    return Path(top_proc.stdout.strip()).resolve()


def _fetch_git_diff_outputs(repo: Path, base_ref: str) -> list[str]:
    """Returns unified=0 git diff texts (with rename detection), handling 0-commit repos."""
    ref_check = _run_git(repo, ["rev-parse", "--verify", "--quiet", base_ref])
    if ref_check.returncode == 0:
        proc = _run_git(
            repo,
            ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0", base_ref],
        )
        if proc.returncode != 0:
            raise HarnessUsageError(
                "GIT_DIFF_FAILED",
                proc.stderr.strip() or f"git diff against {base_ref!r} failed.",
                "Verify `--base-ref` points to a valid commit or ref.",
            )
        return [proc.stdout]

    if base_ref != "HEAD":
        raise HarnessUsageError(
            "INVALID_BASE_REF",
            f"Git base ref {base_ref!r} does not exist.",
            "Pass an existing git ref to `--base-ref` (e.g., `HEAD` or `main`).",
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
    """Maps a git-root-relative path to a repo-relative POSIX path if extant."""
    full_path = (git_root / git_rel_str).resolve()
    if not full_path.is_file():
        return None
    try:
        rel_to_repo = full_path.relative_to(repo_resolved).as_posix()
    except ValueError:
        return None
    return rel_to_repo, full_path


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
            repo_changed.setdefault(mapped[0], set()).update(_all_line_numbers(mapped[1]))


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
        raise HarnessUsageError(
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
        raise HarnessUsageError(
            "INVALID_CHANGED_FILES",
            "`--changed-files` must specify at least one non-empty file path.",
            "Provide one or more comma-separated repo-relative paths, or omit `--changed-files`.",
        )

    repo_resolved = repo.resolve()
    result: dict[str, set[int]] = {}
    for token in tokens:
        candidate = Path(token)
        full_path = (
            candidate.resolve()
            if candidate.is_absolute()
            else (repo_resolved / candidate).resolve()
        )
        try:
            rel_repo = full_path.relative_to(repo_resolved).as_posix()
        except ValueError as err:
            raise HarnessUsageError(
                "CHANGED_FILE_OUTSIDE_REPO",
                f"Changed file {token!r} resolves outside `--repo` ({repo_resolved}).",
                "Provide repo-relative paths inside `--repo` to `--changed-files`.",
            ) from err
        if not full_path.is_file():
            raise HarnessUsageError(
                "CHANGED_FILE_NOT_FOUND",
                f"Changed file {token!r} does not exist under {repo_resolved}.",
                "Verify every path passed to `--changed-files` exists.",
            )
        result[rel_repo] = _all_line_numbers(full_path)
    return result


def _validate_sensor_entries(sensors: Sequence[dict[str, Any]]) -> None:
    """Validates optional typed fields on manifest `sensors[]` items."""
    for idx, sensor in enumerate(sensors):
        if "timeout_seconds" in sensor and sensor["timeout_seconds"] is not None:
            tval = sensor["timeout_seconds"]
            if not _is_strict_number(tval) or float(tval) < 0:
                raise HarnessUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`sensors[{idx}].timeout_seconds` must be a non-negative number (got {tval!r}).",
                    "Set `timeout_seconds` to a number >= 0 in `harness.json`.",
                )


def _validate_layer_rule_entries(layer_rules: Sequence[dict[str, Any]]) -> None:
    """Validates required string/list fields on manifest `layer_rules[]` items."""
    for idx, rule in enumerate(layer_rules):
        from_glob = rule.get("from_glob")
        forbid = rule.get("forbid_imports")
        if not isinstance(from_glob, str) or not from_glob.strip():
            raise HarnessUsageError(
                "MANIFEST_INVALID_SCHEMA",
                f"`layer_rules[{idx}].from_glob` must be a non-empty string.",
                "Provide a valid POSIX glob string in `from_glob` (e.g., `domain/**`).",
            )
        valid_forbid = (
            isinstance(forbid, list)
            and bool(forbid)
            and all(isinstance(m, str) and m.strip() for m in forbid)
        )
        if not valid_forbid:
            raise HarnessUsageError(
                "MANIFEST_INVALID_SCHEMA",
                f"`layer_rules[{idx}].forbid_imports` must be a non-empty array of strings.",
                "List forbidden module prefixes as strings in `forbid_imports`.",
            )


def _validate_manifest_schema(data: dict[str, Any]) -> None:
    """Validates top-level and nested structural types in `harness.json`."""
    for list_key in ("guides", "sensors", "layer_rules"):
        if list_key in data:
            val = data[list_key]
            if not isinstance(val, list) or not all(isinstance(x, dict) for x in val):
                raise HarnessUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`{list_key}` must be a JSON array of objects.",
                    f"Set `{list_key}` to a list of object definitions in `harness.json`.",
                )

    if "exempt_paths" in data:
        exempt = data["exempt_paths"]
        if not isinstance(exempt, list) or not all(isinstance(x, str) for x in exempt):
            raise HarnessUsageError(
                "MANIFEST_INVALID_SCHEMA",
                "`exempt_paths` must be a JSON array of glob strings.",
                "Set `exempt_paths` to a list of repo-relative path globs.",
            )

    for int_key in ("max_file_lines", "max_complexity"):
        if int_key in data:
            val = data[int_key]
            if not _is_strict_int(val) or val <= 0:
                raise HarnessUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`{int_key}` must be a positive integer (got {val!r}).",
                    f"Configure `{int_key}` as an integer > 0 in `harness.json`.",
                )

    _validate_sensor_entries(data.get("sensors", []))
    _validate_layer_rule_entries(data.get("layer_rules", []))


def _resolve_manifest_path(repo: Path, explicit_manifest: str | None) -> Path | None:
    """Resolves explicit or auto-discovered `<repo>/harness.json`."""
    if explicit_manifest is None:
        default_path = (repo / "harness.json").resolve()
        return default_path if default_path.is_file() else None

    mpath = Path(explicit_manifest)
    if mpath.is_absolute():
        resolved = mpath.resolve()
    elif mpath.is_file():
        resolved = mpath.resolve()
    else:
        resolved = (repo / mpath).resolve()

    if not resolved.is_file():
        raise HarnessUsageError(
            "MANIFEST_NOT_FOUND",
            f"Harness manifest not found: {explicit_manifest}",
            "Create `harness.json` or pass a valid path to `--manifest`.",
        )
    return resolved


def _reject_nonfinite_json(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (`NaN`, `Infinity`, `-Infinity`)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _load_manifest(
    repo: Path,
    explicit_manifest: str | None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Loads explicit or auto-discovered `harness.json` with strict validation."""
    resolved = _resolve_manifest_path(repo, explicit_manifest)
    if resolved is None:
        return None, None

    try:
        raw_text = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise HarnessUsageError(
            "MANIFEST_UNREADABLE",
            f"Unable to read manifest {resolved}: {err}",
            "Ensure the harness manifest is readable UTF-8 JSON.",
        ) from err

    try:
        data = json.loads(raw_text, parse_constant=_reject_nonfinite_json)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise HarnessUsageError(
            "MANIFEST_INVALID_JSON",
            f"Malformed JSON in harness manifest {resolved}: {err}",
            "Fix JSON syntax errors or non-standard constants in the harness manifest and re-run.",
        ) from err

    if not isinstance(data, dict):
        raise HarnessUsageError(
            "MANIFEST_INVALID_SCHEMA",
            "Harness manifest root must be a JSON object.",
            "Wrap harness configuration fields inside a top-level JSON object `{...}`.",
        )

    _validate_manifest_schema(data)
    try:
        rel_display = resolved.relative_to(repo.resolve()).as_posix()
    except ValueError:
        rel_display = resolved.name
    return data, rel_display


def _script_exists_in_repo(script_rel: str, repo: Path) -> bool:
    """Returns True when `script_rel` resolves to an existing file inside `repo`."""
    repo_resolved = repo.resolve()
    candidate = (repo_resolved / script_rel.strip()).resolve()
    try:
        candidate.relative_to(repo_resolved)
    except ValueError:
        return False
    return candidate.is_file()


def _sensor_runner_issue(sensor: dict[str, Any], repo: Path) -> str | None:
    """Returns `'missing_script'`, `'hollow_sensor'`, or None when runner is valid."""
    script = sensor.get("script")
    has_valid_script = False
    if script is not None:
        if not isinstance(script, str):
            return "missing_script"
        if script.strip():
            if not _script_exists_in_repo(script, repo):
                return "missing_script"
            has_valid_script = True

    cmd = sensor.get("command")
    has_cmd = isinstance(cmd, str) and bool(cmd.strip())
    if not has_cmd and not has_valid_script:
        return "hollow_sensor"
    return None


def _is_actionable_instruction(value: Any) -> bool:
    """Returns True when diagnostic guidance has >= 12 chars and >= 3 words."""
    if not isinstance(value, str):
        return False
    cleaned = value.strip()
    if len(cleaned) < MIN_INSTRUCTION_CHARS:
        return False
    words = [tok for tok in cleaned.split() if any(ch.isalnum() for ch in tok)]
    return len(words) >= MIN_INSTRUCTION_WORDS


def _check_hrn01_guides(
    guides: Sequence[dict[str, Any]],
    sensors_by_id: dict[str, dict[str, Any]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates HRN01 for feedforward-only deterministic guides lacking valid sensors."""
    findings: list[Finding] = []
    for idx, guide in enumerate(guides):
        gid = str(guide.get("id") or f"guides[{idx}]")
        enf_type = str(guide.get("enforcement_type", "")).strip().lower()
        category = str(guide.get("category", "")).strip().lower()
        if enf_type != "computational" and category not in DETERMINISTIC_CATEGORIES:
            continue

        sensor_id = guide.get("sensor_id")
        sid_clean = sensor_id.strip() if isinstance(sensor_id, str) else ""
        matched = sensors_by_id.get(sid_clean) if sid_clean else None
        if matched is None:
            msg = (
                f"Feedforward guide `{gid}` requires deterministic enforcement "
                f"but references no matching sensor_id ({sensor_id!r})."
            )
            instr = (
                "Add a computational sensor entry in `sensors[]` with a valid "
                "`command` or existing repo-local `script`, link it via `sensor_id`, "
                "or reclassify purely semantic guidance as `inferential`."
            )
        elif str(matched.get("kind", "")).strip().lower() != "computational":
            msg = (
                f"Feedforward guide `{gid}` links to sensor `{sid_clean}` "
                f"with non-computational kind ({matched.get('kind')!r})."
            )
            instr = (
                "Back deterministic structural guides with a `kind: 'computational'` "
                "sensor executing a `command` or existing repo-local `script`."
            )
        else:
            continue

        findings.append(
            _make_finding(
                "ERROR", "HRN01", "W5-AgentHarness", manifest_display, msg, instr, strict=strict
            )
        )
    return findings


def _check_hrn01_sensors(
    sensors: Sequence[dict[str, Any]],
    manifest_display: str,
    repo: Path,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates HRN01 for sensors with broken `script` paths or hollow runners."""
    findings: list[Finding] = []
    for idx, sensor in enumerate(sensors):
        sid = str(sensor.get("id") or f"sensors[{idx}]")
        issue = _sensor_runner_issue(sensor, repo)
        if issue == "missing_script":
            findings.append(
                _make_finding(
                    "ERROR",
                    "HRN01",
                    "W5-AgentHarness",
                    manifest_display,
                    (
                        f"Sensor `{sid}` declares `script` ({sensor.get('script')!r}) "
                        "which does not exist inside the repository."
                    ),
                    (
                        "Create the declared repo-local `script` file (with Red->Green tests) "
                        "or fix the `script` path so the sensor actually executes."
                    ),
                    strict=strict,
                )
            )
        elif issue == "hollow_sensor":
            findings.append(
                _make_finding(
                    "ERROR",
                    "HRN01",
                    "W5-AgentHarness",
                    manifest_display,
                    (
                        f"Sensor `{sid}` is hollow: it declares neither a non-empty "
                        "`command` nor an existing repo-local `script`."
                    ),
                    (
                        "Configure a non-empty `command` string or an existing repo-local "
                        "`script` file on the sensor so it can execute deterministically."
                    ),
                    strict=strict,
                )
            )
    return findings


def _check_hrn02_and_hrn05_sensors(
    sensors: Sequence[dict[str, Any]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates HRN02 (actionable instructions) and HRN05 (no inferential substitution)."""
    findings: list[Finding] = []
    for idx, sensor in enumerate(sensors):
        sid = str(sensor.get("id") or f"sensors[{idx}]")
        has_actionable = any(
            _is_actionable_instruction(sensor.get(key))
            for key in ("instruction", "remediation")
        )
        if not has_actionable:
            findings.append(
                _make_finding(
                    "ERROR",
                    "HRN02",
                    "W5-AgentHarness",
                    manifest_display,
                    (
                        f"Sensor `{sid}` omits an actionable `instruction` (or `remediation`) "
                        f"with at least {MIN_INSTRUCTION_CHARS} characters and "
                        f"{MIN_INSTRUCTION_WORDS} words."
                    ),
                    (
                        "Write concrete self-correction guidance in `instruction` naming "
                        "what invariant failed and the exact next remediation step for the agent."
                    ),
                    strict=strict,
                )
            )

        kind = str(sensor.get("kind", "")).strip().lower()
        category = str(sensor.get("category", "")).strip().lower()
        if category in DETERMINISTIC_CATEGORIES and kind == "inferential":
            findings.append(
                _make_finding(
                    "ERROR",
                    "HRN05",
                    "W5-AgentHarness",
                    manifest_display,
                    f"Sensor `{sid}` uses `kind: 'inferential'` for deterministic category `{category}`.",
                    (
                        "Replace the probabilistic LLM check with a deterministic "
                        f"computational CPU tool (`kind: 'computational'`) for `{category}` verification."
                    ),
                    strict=strict,
                )
            )
    return findings


def _is_fast_left_shift_sensor(sensor: dict[str, Any], repo: Path) -> bool:
    """Returns True when sensor is runnable, computational, left-shifted, and <= 10s."""
    kind = str(sensor.get("kind", "")).strip().lower()
    stage = str(sensor.get("stage", "")).strip().lower()
    timeout = sensor.get("timeout_seconds")
    return (
        kind == "computational"
        and stage in LEFT_SHIFT_STAGES
        and _is_strict_number(timeout)
        and 0 <= float(timeout) <= FAST_SENSOR_MAX_SECONDS
        and _sensor_runner_issue(sensor, repo) is None
    )


def _audit_manifest_rules(
    manifest: dict[str, Any],
    manifest_display: str,
    repo: Path,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates HRN01, HRN02, HRN04, and HRN05 against `harness.json`."""
    sensors = manifest.get("sensors", [])
    sensors_by_id = {
        sensor["id"].strip(): sensor
        for sensor in sensors
        if isinstance(sensor.get("id"), str) and sensor["id"].strip()
    }

    findings = _check_hrn01_guides(
        manifest.get("guides", []), sensors_by_id, manifest_display, strict=strict
    )
    findings.extend(_check_hrn01_sensors(sensors, manifest_display, repo, strict=strict))
    findings.extend(_check_hrn02_and_hrn05_sensors(sensors, manifest_display, strict=strict))

    if "sensors" in manifest and not any(_is_fast_left_shift_sensor(s, repo) for s in sensors):
        findings.append(
            _make_finding(
                "ERROR",
                "HRN04",
                "W5-AgentHarness",
                manifest_display,
                (
                    "Manifest defines `sensors[]` with zero runnable fast computational sensors "
                    "(`kind == 'computational'`, `stage` in `inner_loop|pre_commit`, "
                    f"`timeout_seconds <= {FAST_SENSOR_MAX_SECONDS}`, valid `command`/`script`)."
                ),
                (
                    "Shift at least one runnable deterministic computational sensor "
                    f"(`timeout_seconds <= {FAST_SENSOR_MAX_SECONDS}`) into "
                    "`inner_loop` or `pre_commit` so defects are caught before integration."
                ),
                strict=strict,
            )
        )
    return findings


def _discover_python_files(repo: Path) -> list[str]:
    """Walks `repo` returning sorted repo-relative POSIX paths of `.py` files."""
    repo_resolved = repo.resolve()
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(repo_resolved):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = Path(dirpath)
        for fname in sorted(filenames):
            if fname.endswith(".py"):
                files.append((base / fname).relative_to(repo_resolved).as_posix())
    return sorted(files)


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


def _resolve_relative_import_base(rel_posix_path: str, level: int, module: str | None) -> str:
    """Resolves a relative `ImportFrom` base module path from package directories."""
    pkg_parts = list(Path(rel_posix_path).parent.parts)
    if pkg_parts == ["."]:
        pkg_parts = []
    up_levels = max(0, level - 1)
    base_parts = [] if up_levels >= len(pkg_parts) else pkg_parts[: len(pkg_parts) - up_levels]
    if module:
        base_parts.extend(p for p in module.split(".") if p)
    return ".".join(base_parts)


def _extract_import_targets(node: ast.AST, rel_posix_path: str) -> list[str]:
    """Resolves module target strings for `ast.Import` and `ast.ImportFrom`."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names if alias.name]

    if not isinstance(node, ast.ImportFrom):
        return []

    base = (
        (node.module or "")
        if node.level == 0
        else _resolve_relative_import_base(rel_posix_path, node.level, node.module)
    )
    targets: list[str] = [base] if base else []
    for alias in node.names:
        if alias.name and alias.name != "*":
            targets.append(f"{base}.{alias.name}" if base else alias.name)
    return targets


def _compute_mccabe_complexity(fn_node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Computes McCabe complexity iteratively for one function without nested defs."""
    branch_types = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.ExceptHandler,
        ast.With,
        ast.AsyncWith,
        ast.IfExp,
        ast.Assert,
    )
    complexity = 1
    stack: list[ast.AST] = list(ast.iter_child_nodes(fn_node))
    while stack:
        child = stack.pop()
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(child, branch_types):
            complexity += 1
        elif isinstance(child, ast.comprehension):
            complexity += len(child.ifs)
        elif isinstance(child, ast.BoolOp):
            complexity += max(0, len(child.values) - 1)
        stack.extend(ast.iter_child_nodes(child))
    return complexity


def _iter_functions(tree: ast.AST) -> Iterable[ast.FunctionDef | ast.AsyncFunctionDef]:
    """Yields all FunctionDef and AsyncFunctionDef nodes in source order."""
    fns = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    return sorted(fns, key=lambda fn: (fn.lineno, fn.col_offset))


def _check_rule_against_import(
    rel_posix_path: str,
    lineno: int,
    targets: Sequence[str],
    rule: dict[str, Any],
    *,
    strict: bool,
) -> list[Finding]:
    """Checks one `layer_rules` entry against extracted import targets."""
    findings: list[Finding] = []
    rule_instr = rule.get("instruction")
    reported: set[str] = set()
    for target in targets:
        for forbidden in rule["forbid_imports"]:
            if forbidden in reported or not _matches_forbidden_import(target, forbidden):
                continue
            reported.add(forbidden)
            default_instr = (
                f"Remove forbidden import `{target}` from `{rel_posix_path}` "
                f"(matched layer rule `{rule['from_glob']}` -> forbid `{forbidden}`) "
                "and invert the dependency through a typed port/interface in the inner layer."
            )
            instruction = (
                rule_instr.strip()
                if isinstance(rule_instr, str) and rule_instr.strip()
                else default_instr
            )
            findings.append(
                _make_finding(
                    "ERROR",
                    "HRN03",
                    "W2-Parity",
                    f"{rel_posix_path}:{lineno}",
                    (
                        f"Layer boundary violation: `{rel_posix_path}` matches "
                        f"`{rule['from_glob']}` and imports forbidden module `{target}` "
                        f"(blocked prefix `{forbidden}`)."
                    ),
                    instruction,
                    strict=strict,
                )
            )
    return findings


def _record_importlib_from(node: ast.ImportFrom, fn_aliases: set[str]) -> None:
    """Records `from importlib import import_module` aliases from one AST node."""
    if node.level != 0 or node.module != "importlib":
        return
    for alias in node.names:
        if alias.name == "import_module":
            fn_aliases.add(alias.asname or "import_module")
        elif alias.name == "*":
            fn_aliases.add("import_module")


def _collect_importlib_aliases(tree: ast.AST) -> tuple[set[str], set[str]]:
    """Collects local aliases for `importlib` and `importlib.import_module`."""
    mod_aliases: set[str] = set()
    fn_aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mod_aliases.update(
                alias.asname or "importlib"
                for alias in node.names
                if alias.name == "importlib"
            )
        elif isinstance(node, ast.ImportFrom):
            _record_importlib_from(node, fn_aliases)
    return mod_aliases, fn_aliases


def _string_literal_arg(node: ast.AST | None) -> str | None:
    """Returns string constant value when `node` is a literal str, else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _resolve_dynamic_import_name(name: str, package: str | None) -> str:
    """Resolves a string-literal module name (including relative `package=`) for HRN03."""
    if not name.startswith("."):
        return name
    dots = len(name) - len(name.lstrip("."))
    tail = name[dots:]
    if not package:
        return tail
    pkg_parts = [part for part in package.split(".") if part]
    up_levels = max(0, dots - 1)
    base_parts = [] if up_levels >= len(pkg_parts) else pkg_parts[: len(pkg_parts) - up_levels]
    if tail:
        base_parts.extend(part for part in tail.split(".") if part)
    return ".".join(base_parts)


def _kwarg_node(call: ast.Call, key: str) -> ast.AST | None:
    """Returns keyword argument value AST node matching `key`, or None."""
    for kw in call.keywords:
        if kw.arg == key:
            return kw.value
    return None


def _is_dynamic_import_call(
    call: ast.Call,
    mod_aliases: set[str],
    fn_aliases: set[str],
) -> tuple[bool, bool]:
    """Returns `(matched, supports_package_arg)` for dynamic import call sites."""
    func = call.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr == "import_module"
        and isinstance(func.value, ast.Name)
        and func.value.id in mod_aliases
    ):
        return True, True
    if isinstance(func, ast.Name):
        if func.id in fn_aliases:
            return True, True
        if func.id == "__import__":
            return True, False
    return False, False


def _extract_dynamic_import_targets(
    call: ast.Call,
    mod_aliases: set[str],
    fn_aliases: set[str],
) -> list[str]:
    """Extracts string-literal module targets from `import_module(...)` / `__import__(...)`."""
    matched, supports_pkg = _is_dynamic_import_call(call, mod_aliases, fn_aliases)
    if not matched:
        return []
    name_node = call.args[0] if call.args else _kwarg_node(call, "name")
    raw_name = _string_literal_arg(name_node)
    if not raw_name:
        return []
    pkg_node = None
    if supports_pkg:
        pkg_node = call.args[1] if len(call.args) >= 2 else _kwarg_node(call, "package")
    target = _resolve_dynamic_import_name(raw_name, _string_literal_arg(pkg_node))
    return [target] if target else []


def _collect_import_events(
    tree: ast.AST,
    rel_posix_path: str,
) -> list[tuple[ast.AST, list[str]]]:
    """Collects static and dynamic string-literal import nodes in source order."""
    mod_aliases, fn_aliases = _collect_importlib_aliases(tree)
    events: list[tuple[ast.AST, list[str]]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            events.append((node, _extract_import_targets(node, rel_posix_path)))
        elif isinstance(node, ast.Call):
            dyn_targets = _extract_dynamic_import_targets(node, mod_aliases, fn_aliases)
            if dyn_targets:
                events.append((node, dyn_targets))
    return sorted(events, key=lambda pair: (pair[0].lineno, pair[0].col_offset))


def _check_hrn03_imports(
    tree: ast.AST,
    rel_posix_path: str,
    layer_rules: Sequence[dict[str, Any]],
    changed_lines: set[int] | None,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates HRN03 architectural import boundaries for one parsed file."""
    matching_rules = [r for r in layer_rules if _glob_match(rel_posix_path, r["from_glob"])]
    if not matching_rules:
        return []

    findings: list[Finding] = []
    for node, targets in _collect_import_events(tree, rel_posix_path):
        if not _span_intersects(node.lineno, getattr(node, "end_lineno", node.lineno), changed_lines):
            continue
        for rule in matching_rules:
            findings.extend(
                _check_rule_against_import(
                    rel_posix_path, node.lineno, targets, rule, strict=strict
                )
            )
    return findings


def _check_hrn06_affordances(
    tree: ast.AST,
    rel_posix_path: str,
    source_lines: Sequence[str],
    *,
    exempt_paths: Sequence[str],
    max_file_lines: int,
    max_complexity: int,
    changed_lines: set[int] | None,
    strict: bool,
) -> list[Finding]:
    """Evaluates HRN06 file-length and per-function McCabe complexity ceilings."""
    if _matches_any_glob(rel_posix_path, exempt_paths):
        return []

    findings: list[Finding] = []
    total_lines = len(source_lines)
    if total_lines > max_file_lines and _span_intersects(1, total_lines, changed_lines):
        findings.append(
            _make_finding(
                "WARNING",
                "HRN06",
                "W3-MonolithLifecycle",
                f"{rel_posix_path}:1",
                f"File `{rel_posix_path}` has {total_lines} lines, exceeding `max_file_lines={max_file_lines}`.",
                (
                    "Pre-factor this monolith file into smaller, cohesive modules "
                    f"(<= {max_file_lines} lines) so coding agents retain clear navigability."
                ),
                strict=strict,
            )
        )

    for fn in _iter_functions(tree):
        fn_start = min([fn.lineno, *(d.lineno for d in fn.decorator_list)])
        fn_end = getattr(fn, "end_lineno", fn.lineno)
        if not _span_intersects(fn_start, fn_end, changed_lines):
            continue
        def_line = source_lines[fn.lineno - 1] if 1 <= fn.lineno <= total_lines else ""
        if _ALLOW_COMPLEXITY_RE.search(def_line):
            continue
        complexity = _compute_mccabe_complexity(fn)
        if complexity > max_complexity:
            findings.append(
                _make_finding(
                    "WARNING",
                    "HRN06",
                    "W3-MonolithLifecycle",
                    f"{rel_posix_path}:{fn.lineno}",
                    f"Function `{fn.name}` has McCabe complexity {complexity}, exceeding `max_complexity={max_complexity}`.",
                    (
                        f"Extract branch-heavy logic from `{fn.name}` into focused pure helpers "
                        f"(target complexity <= {max_complexity}), or document an explicit "
                        "`# harness: allow-complexity` exemption on the `def` line only if justified."
                    ),
                    strict=strict,
                )
            )
    return findings


def _audit_python_file(
    repo: Path,
    rel_posix_path: str,
    *,
    layer_rules: Sequence[dict[str, Any]],
    exempt_paths: Sequence[str],
    max_file_lines: int,
    max_complexity: int,
    changed_lines: set[int] | None,
    strict: bool,
) -> list[Finding]:
    """Parses and audits one Python file for HRN03 and HRN06."""
    full_path = repo / rel_posix_path
    try:
        source = full_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise HarnessUsageError(
            "SOURCE_UNREADABLE",
            f"Unable to read Python source file {rel_posix_path}: {err}",
            "Ensure all audited source files are readable UTF-8 text.",
        ) from err

    try:
        tree = ast.parse(source, filename=rel_posix_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        lineno = getattr(err, "lineno", None) or 1
        detail = getattr(err, "msg", str(err))
        raise HarnessUsageError(
            "SYNTAX_ERROR",
            f"Python parse error in {rel_posix_path}:{lineno}: {detail}",
            f"Fix the Python syntax or encoding error in `{rel_posix_path}` before re-running.",
        ) from err

    findings = _check_hrn03_imports(
        tree, rel_posix_path, layer_rules, changed_lines, strict=strict
    )
    findings.extend(
        _check_hrn06_affordances(
            tree,
            rel_posix_path,
            source.splitlines(),
            exempt_paths=exempt_paths,
            max_file_lines=max_file_lines,
            max_complexity=max_complexity,
            changed_lines=changed_lines,
            strict=strict,
        )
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


@dataclasses.dataclass(frozen=True)
class _AuditSettings:
    """Normalized structural thresholds and rules loaded from `harness.json`."""

    layer_rules: list[dict[str, Any]]
    exempt_paths: list[str]
    max_file_lines: int
    max_complexity: int


def _extract_audit_settings(manifest: dict[str, Any] | None) -> _AuditSettings:
    """Extracts structural AST audit settings from an optional manifest."""
    if not manifest:
        return _AuditSettings(
            layer_rules=[],
            exempt_paths=[],
            max_file_lines=DEFAULT_MAX_FILE_LINES,
            max_complexity=DEFAULT_MAX_COMPLEXITY,
        )
    return _AuditSettings(
        layer_rules=list(manifest.get("layer_rules", [])),
        exempt_paths=list(manifest.get("exempt_paths", [])),
        max_file_lines=int(manifest.get("max_file_lines", DEFAULT_MAX_FILE_LINES)),
        max_complexity=int(manifest.get("max_complexity", DEFAULT_MAX_COMPLEXITY)),
    )


def _in_skip_dir(rel_posix_path: str) -> bool:
    """Returns True when any parent directory segment belongs to `SKIP_DIRS`."""
    return any(part in SKIP_DIRS for part in Path(rel_posix_path).parts[:-1])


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


def run_audit(
    *,
    repo: Path,
    explicit_manifest: str | None,
    diff_only: bool,
    base_ref: str,
    changed_files_csv: str | None,
    strict: bool,
) -> dict[str, Any]:
    """Audits a repository and harness manifest and returns a structured report.

    Args:
        repo: The root directory of the repository to audit.
        explicit_manifest: Optional. The path to `harness.json`. Defaults to
            `None`, which auto-discovers `<repo>/harness.json` if present.
        diff_only: If true, scopes Python AST checks to git-changed and
            untracked files relative to `base_ref`. If false, audits all
            discovered Python files unless `changed_files_csv` is provided.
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
        HarnessUsageError: If `repo` is not an existing directory, the manifest
            is missing or invalid, git diff discovery fails, or
            `changed_files_csv` contains invalid paths.
    """
    if not repo.is_dir():
        raise HarnessUsageError(
            "REPO_NOT_FOUND",
            f"Repository directory does not exist: {repo}",
            "Pass an existing directory path to `--repo`.",
        )

    manifest, manifest_display = _load_manifest(repo, explicit_manifest)
    diff_line_map = _resolve_diff_line_map(
        repo, diff_only=diff_only, base_ref=base_ref, changed_files_csv=changed_files_csv
    )

    findings: list[Finding] = []
    checked_files: list[str] = []
    if manifest is not None and manifest_display is not None:
        checked_files.append(manifest_display)
        findings.extend(_audit_manifest_rules(manifest, manifest_display, repo, strict=strict))

    settings = _extract_audit_settings(manifest)
    for rel_py in _select_python_files(repo, diff_line_map):
        checked_files.append(rel_py)
        changed = diff_line_map[rel_py] if diff_line_map is not None else None
        findings.extend(
            _audit_python_file(
                repo,
                rel_py,
                layer_rules=settings.layer_rules,
                exempt_paths=settings.exempt_paths,
                max_file_lines=settings.max_file_lines,
                max_complexity=settings.max_complexity,
                changed_lines=changed,
                strict=strict,
            )
        )

    error_count = sum(1 for item in findings if item.severity == "ERROR")
    warning_count = sum(1 for item in findings if item.severity == "WARNING")
    passed = error_count == 0 and (not strict or warning_count == 0)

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
        description="Deterministic read-only auditor for coding-agent harnesses (HRN01-HRN06).",
        raw_argv=raw_argv,
    )
    parser.add_argument("--repo", default=".", help="Target repository directory to audit (default: `.`).")
    parser.add_argument(
        "--manifest",
        default=None,
        help="Path to `harness.json` (auto-discovers `<repo>/harness.json` when omitted).",
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help="Audit only changed/untracked Python files and overlapping spans relative to `--base-ref`.",
    )
    parser.add_argument("--base-ref", default="HEAD", help="Git base ref for `--diff-only` (default: `HEAD`).")
    parser.add_argument(
        "--changed-files",
        default=None,
        help="Comma-separated repo-relative paths to scope auditing without git.",
    )
    parser.add_argument("--strict", action="store_true", help="Promote WARNING findings to ERROR.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON report.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the harness audit CLI and writes the formatted report.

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
    except HarnessUsageError as err:
        return _emit_exit2(err.code, err.message, err.instruction, as_json=as_json)

    if as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
