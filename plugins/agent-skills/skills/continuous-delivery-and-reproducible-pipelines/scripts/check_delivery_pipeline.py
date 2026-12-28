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
"""Audits delivery pipelines, containers, dependencies, and ML releases (CDP01-CDP06).

Enforces continuous delivery, reproducible build, immutable server, deployment
pipeline, and CD4ML governance rules:
  CDP01  Non-reproducible floating base image or unpinned CI action
  CDP02  Unpinned dependency specifier or lockless pip install
  CDP03  Imperative snowflake or mutable server install command
  CDP04  Missing staged deployment pipeline gates, cycles, or rebuild-per-env
  CDP05  Unversioned CD4ML release manifest or failing evaluation gate
  CDP06  Missing rollback/deployment strategy or stale branch policy

Typical usage example:

    python3 -B check_delivery_pipeline.py . --strict --json
    python3 -B check_delivery_pipeline.py . --pipeline pipeline.json --ml-release ml_release.json --json
    python3 -B check_delivery_pipeline.py . --diff-only --base-ref HEAD --strict --json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from collections.abc import Sequence
import dataclasses
import json
import math
import os
import pathlib
import re
import shlex
import subprocess
import tomllib
from typing import Any, NoReturn

TOOL_NAME = "check_delivery_pipeline"
DEFAULT_PIPELINE_NAME = "pipeline.json"
DEFAULT_ML_RELEASE_NAME = "ml_release.json"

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

LOCKFILE_EXACT_NAMES: frozenset[str] = frozenset({
    "poetry.lock",
    "uv.lock",
    "pdm.lock",
    "Pipfile.lock",
    "requirements.lock",
})

VALID_DEPLOY_STRATEGIES: frozenset[str] = frozenset({
    "blue_green",
    "canary",
    "rolling",
})

FLOATING_VERSION_TOKENS: frozenset[str] = frozenset({
    "",
    "latest",
    "dev",
    "none",
    "null",
    "unversioned",
    "unknown",
    "tbd",
    "todo",
    "head",
    "main",
    "master",
})

PIP_VALUE_FLAGS: frozenset[str] = frozenset({
    "-i",
    "--index-url",
    "--extra-index-url",
    "-f",
    "--find-links",
    "-c",
    "--constraint",
    "-t",
    "--target",
    "--cache-dir",
    "--platform",
    "--python-version",
    "--implementation",
    "--abi",
    "--prefix",
    "--root",
    "--src",
    "--log",
    "--proxy",
    "--cert",
    "--client-cert",
    "--retries",
    "--timeout",
    "--exists-action",
    "--trusted-host",
    "--config-settings",
    "--global-option",
    "--install-option",
    "--no-binary",
    "--only-binary",
    "--report",
})

BUILD_KIND_TOKENS: frozenset[str] = frozenset({
    "build",
    "compile",
    "package",
    "bundle",
})

TEST_KIND_TOKENS: frozenset[str] = frozenset({
    "test",
    "tests",
    "verify",
    "verification",
    "qa",
    "acceptance",
    "integration",
    "unit",
})

DEPLOY_KIND_TOKENS: frozenset[str] = frozenset({
    "deploy",
    "deployment",
    "release",
    "rollout",
    "promote",
})

DEPLOY_SCRIPT_DIR_SEGMENTS: frozenset[str] = frozenset({
    "deploy",
    "deployment",
    "deployments",
    "ci",
    "cd",
    "ops",
    "release",
    "releases",
    "infra",
})

SHELL_SCRIPT_EXTENSIONS: tuple[str, ...] = (".sh", ".bash")

GITLAB_RESERVED_TOP_KEYS: frozenset[str] = frozenset({
    "stages",
    "variables",
    "default",
    "include",
    "workflow",
    "image",
    "services",
    "before_script",
    "after_script",
    "cache",
    "spec",
})

SHA256_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
CHECKSUM_64HEX_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")
ACTION_SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
TOKEN_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\b)|\d+")
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
PIP_BIN_RE = re.compile(r"^(?:.*/)?pip(?:\d+(?:\.\d+)*)?$")
PYTHON_BIN_RE = re.compile(r"^(?:.*/)?python(?:\d+(?:\.\d+)*)?$")
PIPE_TO_SHELL_RE = re.compile(
    r"\b(?:curl|wget)\b[^;\n]*\|\s*"
    r"(?:(?:/[A-Za-z0-9_.-]+)*/)?(?:sudo(?:\s+-\S+)*\s+)?"
    r"(?:(?:/[A-Za-z0-9_.-]+)*/)?(?:env(?:\s+-\S+)*\s+)?"
    r"(?:(?:/[A-Za-z0-9_.-]+)*/)?(?:ba|z|a|da|k)?sh\b",
    re.IGNORECASE,
)
MUTABLE_PKG_UPGRADE_RE = re.compile(
    r"\b(?:apt(?:-get)?\s+(?:-\S+\s+)*(?:dist-|full-)?upgrade"
    r"|apk\s+(?:-\S+\s+)*upgrade"
    r"|yum\s+(?:-\S+\s+)*(?:update|upgrade)"
    r"|dnf\s+(?:-\S+\s+)*(?:upgrade|update))\b",
    re.IGNORECASE,
)
SSH_MUTATE_BODY_RE = re.compile(
    r"\b(?:apt(?:-get)?|apk\s+(?:-\S+\s+)*(?:add|upgrade)"
    r"|pip(?:\d+(?:\.\d+)*)?\s+install|git\s+pull)\b",
    re.IGNORECASE,
)
DOCKER_BUILD_RE = re.compile(
    r"\b(?:docker(?:\s+buildx)?|podman)\s+build\b|\bbuildah\s+bud\b",
    re.IGNORECASE,
)
YAML_USES_LINE_RE = re.compile(r"^(\s*(?:-\s*)?)uses\s*:\s*(.*)$")
YAML_KEY_LINE_RE = re.compile(r"^(\s*)([A-Za-z0-9_.-]+)\s*:\s*(.*)$")
YAML_LIST_ITEM_RE = re.compile(r"^(\s*)-\s+(.*)$")
REQ_VERSION_OP_RE = re.compile(r"(===|==|!=|<=|>=|~=|<(?!>)|>|@)")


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
    """Represents a single deterministic delivery-pipeline audit finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `CDP01` through `CDP06`.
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
class LogicalLine:
    """Represents a logical source line joined across backslash continuations.

    Attributes:
        text: The joined logical line text.
        start_line: The 1-based starting physical line number.
        end_line: The 1-based ending physical line number.
    """

    text: str
    start_line: int
    end_line: int


@dataclasses.dataclass(frozen=True)
class CommandChunk:
    """Represents a single shell command snippet with its source line span.

    Attributes:
        text: The shell command text.
        start_line: The 1-based starting line number in the source file.
        end_line: The 1-based ending line number in the source file.
    """

    text: str
    start_line: int
    end_line: int


@dataclasses.dataclass
class WorkflowJob:
    """Holds parsed CI workflow job metadata and shell commands.

    Attributes:
        job_id: The workflow job identifier key.
        name: The display name of the job.
        stage: The pipeline stage name assigned to the job.
        start_line: The 1-based starting line number of the job definition.
        end_line: The 1-based ending line number of the job definition.
        needs: A list of upstream job IDs required before this job runs.
        needs_explicit: True if the job explicitly declares a `needs` field;
            false otherwise.
        commands: A list of shell command chunks executed by the job.
    """

    job_id: str
    name: str
    stage: str
    start_line: int
    end_line: int
    needs: list[str]
    needs_explicit: bool
    commands: list[CommandChunk]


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
                "flags and pass an existing target path."
            ),
            as_json,
        )
        raise SystemExit(code)


def _reject_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _is_strict_number(val: Any) -> bool:
    """Returns True for finite int/float values while excluding bool."""
    return (
        isinstance(val, (int, float))
        and not isinstance(val, bool)
        and math.isfinite(val)
    )


def _split_ident_tokens(name: str) -> tuple[str, ...]:
    """Splits a snake_case, kebab-case, or CamelCase identifier into tokens."""
    return tuple(tok.lower() for tok in TOKEN_SPLIT_RE.findall(name))


def _check_symlink_escape(
    raw_path: pathlib.Path,
    audited_root: pathlib.Path,
    label: str,
    lexical_root: pathlib.Path | None = None,
) -> pathlib.Path:
    """Resolves raw_path and fails closed with SYMLINK_ESCAPE if escaping."""
    root_res = audited_root.resolve()
    lexical_abs = pathlib.Path(os.path.abspath(str(raw_path)))

    symlink_involved = raw_path.is_symlink()
    if not symlink_involved:
        # Check intermediate symlinks below resolved root or symlinked root alias.
        anchor_roots: list[pathlib.Path] = [root_res]
        if lexical_root is not None:
            lex_root_abs = pathlib.Path(os.path.abspath(str(lexical_root)))
            if lex_root_abs not in anchor_roots:
                anchor_roots.append(lex_root_abs)
        for anchor in anchor_roots:
            try:
                rel_lex = lexical_abs.relative_to(anchor)
            except ValueError:
                continue
            cur = anchor
            for part in rel_lex.parts:
                cur = cur / part
                if cur.is_symlink():
                    symlink_involved = True
                    break
            if symlink_involved:
                break

    if not symlink_involved:
        # Catch symlinked root aliases even when raw_path uses a different alias
        # spelling (e.g. `alias_repo/evil_dir/file` where `alias_repo -> real`).
        parts = lexical_abs.parts
        if parts:
            cur = pathlib.Path(parts[0])
            for part in parts[1:]:
                cur = cur / part
                if cur.is_symlink():
                    try:
                        cur_res = cur.resolve(strict=False)
                        parent_res = cur.parent.resolve(strict=False)
                    except OSError:
                        symlink_involved = True
                        break
                    if cur == lexical_abs or (
                        cur_res != root_res
                        and parent_res.is_relative_to(root_res)
                    ):
                        symlink_involved = True
                        break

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
            f"{label} symlink resolves outside the audited root.",
            f"Keep {label} strictly inside the audited repository root.",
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


def _display_path_for(fp: pathlib.Path, target: pathlib.Path) -> str:
    """Computes a portable relative POSIX path without leaking host paths."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
        parent_res = target_res.parent
        if resolved.is_relative_to(parent_res):
            return resolved.relative_to(parent_res).as_posix()
    elif resolved.is_relative_to(target_res):
        return resolved.relative_to(target_res).as_posix()
    return resolved.name


def _read_utf8_text(fp: pathlib.Path, display_path: str) -> str:
    """Reads a regular file as BOM-safe UTF-8, failing closed with exit 2."""
    if not fp.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"Expected a regular file at {display_path}.",
            f"Ensure {display_path} is a regular readable UTF-8 file.",
        )
    try:
        raw_bytes = fp.read_bytes()
        text = raw_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to read {display_path} as valid UTF-8: {err}",
            f"Ensure {display_path} is readable UTF-8 encoded text.",
        ) from err
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


def _load_json_object(
    fp: pathlib.Path,
    display_path: str,
    label: str,
) -> dict[str, Any]:
    """Loads and validates a strict RFC-8259 JSON object (exit 2 on error)."""
    raw_text = _read_utf8_text(fp, display_path)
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
            f"{label} ({display_path}) root must be a JSON object.",
            f"Define {display_path} as a valid JSON object.",
        )
    return parsed


def _load_toml(fp: pathlib.Path, display_path: str) -> tuple[dict[str, Any], list[str]]:
    """Loads a TOML file via stdlib tomllib, failing closed on syntax errors."""
    raw_text = _read_utf8_text(fp, display_path)
    try:
        parsed = tomllib.loads(raw_text)
    except (tomllib.TOMLDecodeError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "INVALID_TOML",
            f"Invalid TOML syntax in {display_path}: {err}",
            f"Fix the TOML syntax error in {display_path} before re-running.",
        ) from err
    return parsed, raw_text.splitlines()


def _validate_base_ref_arg(base_ref: str) -> None:
    """Rejects empty, whitespace, or leading-dash --base-ref values."""
    if (
        not base_ref
        or not base_ref.strip()
        or base_ref.startswith("-")
        or base_ref.strip().startswith("-")
        or any(ch.isspace() for ch in base_ref)
    ):
        raise FatalCliError(
            "INVALID_BASE_REF",
            f"Invalid `--base-ref` value {base_ref!r}.",
            (
                "Pass a valid git commit, tag, or branch name not starting "
                "with `-` to --base-ref."
            ),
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
) -> dict[pathlib.Path, set[int] | None]:
    """Parses `git diff -M --unified=0` into resolved path -> changed line set."""
    changed: dict[pathlib.Path, set[int] | None] = {}
    cur_file: pathlib.Path | None = None
    pending_full_file = False

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            cur_file = None
            pending_full_file = False
        elif line.startswith(("rename to ", "copy to ")):
            target_rel = _unquote_git_path(line.split(" ", 2)[2].strip())
            if target_rel:
                cur_file = (git_root / target_rel).resolve()
                changed[cur_file] = None
                pending_full_file = True
        elif line.startswith("+++ "):
            raw_target = _unquote_git_path(line[4:].split("\t", 1)[0])
            if raw_target == "/dev/null":
                cur_file = None
                continue
            if raw_target.startswith("b/"):
                raw_target = raw_target[2:]
            cur_file = (git_root / raw_target).resolve()
            if pending_full_file:
                changed[cur_file] = None
            elif cur_file not in changed:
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
    _validate_base_ref_arg(base_ref)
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
                ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0", "--"],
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
                    "--",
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
                rel = _unquote_git_path(raw_rel)
                if not rel:
                    continue
                fp = (groot / rel).resolve()
                if fp.is_file():
                    combined[fp] = None

    return combined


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


# ---------------------------------------------------------------------------
# File Classification & Discovery
# ---------------------------------------------------------------------------


def _is_dockerfile(fp: pathlib.Path) -> bool:
    """Returns True for Dockerfile, Dockerfile.*, or *.Dockerfile."""
    name = fp.name
    lower = name.lower()
    if lower == ".dockerignore":
        return False
    return (
        lower == "dockerfile"
        or lower.startswith("dockerfile.")
        or lower.endswith(".dockerfile")
    )


def _is_ci_yaml(fp: pathlib.Path, root: pathlib.Path) -> bool:
    """Returns True for .github/workflows/*.yml|yaml, .gitlab-ci.yml, ci/*.yml|yaml."""
    name = fp.name
    lower = name.lower()
    if not lower.endswith((".yml", ".yaml")):
        return False
    if lower in (".gitlab-ci.yml", ".gitlab-ci.yaml"):
        return True
    if root.is_file():
        return True
    try:
        rel_parts = fp.resolve().relative_to(root.resolve()).parts
    except ValueError:
        rel_parts = fp.parts
    lower_parts = tuple(part.lower() for part in rel_parts[:-1])
    if len(lower_parts) >= 2 and lower_parts[-2:] == (".github", "workflows"):
        return True
    if lower_parts and lower_parts[-1] == "ci":
        return True
    return False


def _is_requirements_txt(fp: pathlib.Path) -> bool:
    """Returns True for requirements*.txt dependency files."""
    lower = fp.name.lower()
    return lower.startswith("requirements") and lower.endswith(".txt")


def _is_deploy_shell_script(fp: pathlib.Path, root: pathlib.Path) -> bool:
    """Returns True for deploy/release/ops/infra/ci shell scripts (.sh/.bash)."""
    lower = fp.name.lower()
    if not lower.endswith(SHELL_SCRIPT_EXTENSIONS):
        return False
    if root.is_file():
        return True
    if "deploy" in lower or "release" in lower:
        return True
    try:
        rel_parts = fp.resolve().relative_to(root.resolve()).parts
    except ValueError:
        rel_parts = fp.parts
    lower_parts = tuple(part.lower() for part in rel_parts[:-1])
    return any(part in DEPLOY_SCRIPT_DIR_SEGMENTS for part in lower_parts)


@dataclasses.dataclass
class DiscoveredTargets:
    """Groups discovered pipeline, dependency, container, and shell targets.

    Attributes:
        dockerfiles: A list of resolved Dockerfile paths.
        ci_yamls: A list of resolved CI workflow YAML file paths.
        requirements_files: A list of resolved Python requirements file paths.
        pyproject_files: A list of resolved `pyproject.toml` file paths.
        deploy_scripts: A list of resolved deployment shell script paths.
    """

    dockerfiles: list[pathlib.Path]
    ci_yamls: list[pathlib.Path]
    requirements_files: list[pathlib.Path]
    pyproject_files: list[pathlib.Path]
    deploy_scripts: list[pathlib.Path]


def _discover_targets(root: pathlib.Path) -> DiscoveredTargets:
    """Walks root safely (no escaping symlinks, skips SKIP_DIRS)."""
    discovered = DiscoveredTargets([], [], [], [], [])
    root_res = root.resolve()

    if root_res.is_file():
        if _is_dockerfile(root_res):
            discovered.dockerfiles.append(root_res)
        elif root_res.name.lower().endswith((".yml", ".yaml")):
            discovered.ci_yamls.append(root_res)
        elif _is_requirements_txt(root_res):
            discovered.requirements_files.append(root_res)
        elif root_res.name == "pyproject.toml":
            discovered.pyproject_files.append(root_res)
        elif root_res.name.lower().endswith(SHELL_SCRIPT_EXTENSIONS):
            discovered.deploy_scripts.append(root_res)
        return discovered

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
                    res_dir = cand_dir.resolve(strict=True)
                except OSError:
                    continue
                if not res_dir.is_relative_to(root_res):
                    continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            cand = base / fname
            try:
                resolved = cand.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_file() or not resolved.is_relative_to(root_res):
                continue
            if resolved in seen:
                continue
            seen.add(resolved)
            if _is_dockerfile(resolved):
                discovered.dockerfiles.append(resolved)
            elif _is_ci_yaml(resolved, root_res):
                discovered.ci_yamls.append(resolved)
            elif _is_requirements_txt(resolved):
                discovered.requirements_files.append(resolved)
            elif resolved.name == "pyproject.toml":
                discovered.pyproject_files.append(resolved)
            elif _is_deploy_shell_script(resolved, root_res):
                discovered.deploy_scripts.append(resolved)

    return discovered


def _directory_has_lockfile(directory: pathlib.Path, audited_root: pathlib.Path) -> bool:
    """Returns True if directory or audited_root contains a Python lockfile."""
    root_res = audited_root.resolve()
    dirs_to_check = [directory.resolve()]
    if root_res.is_dir() and root_res not in dirs_to_check:
        dirs_to_check.append(root_res)

    for folder in dirs_to_check:
        if not folder.is_dir():
            continue
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink():
                try:
                    resolved = entry.resolve(strict=True)
                except OSError:
                    continue
                if not resolved.is_relative_to(root_res):
                    continue
            else:
                resolved = entry
            if not resolved.is_file():
                continue
            if entry.name in LOCKFILE_EXACT_NAMES or _is_requirements_txt(entry):
                return True
    return False


# ---------------------------------------------------------------------------
# Line Continuation & Shell Command Helpers
# ---------------------------------------------------------------------------


def _join_backslash_continuations(
    lines: Sequence[str],
    skip_embedded_comments: bool = False,
) -> list[LogicalLine]:
    """Joins trailing `\\` continuations while tracking exact line spans."""
    result: list[LogicalLine] = []
    idx = 0
    total = len(lines)
    while idx < total:
        raw = lines[idx]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        start_ln = idx + 1
        end_ln = start_ln
        parts: list[str] = []
        cur = raw
        while True:
            rstripped = cur.rstrip()
            if rstripped.endswith("\\") and not rstripped.endswith("\\\\"):
                parts.append(rstripped[:-1])
                idx += 1
                if idx >= total:
                    break
                while skip_embedded_comments and idx < total:
                    nxt_strip = lines[idx].strip()
                    if nxt_strip.startswith("#"):
                        idx += 1
                        continue
                    break
                if idx >= total:
                    break
                cur = lines[idx]
                end_ln = idx + 1
            else:
                parts.append(cur)
                idx += 1
                break
        joined = " ".join(part.strip() for part in parts if part.strip())
        if joined:
            result.append(LogicalLine(joined, start_line=start_ln, end_line=end_ln))
    return result


def _strip_shell_inline_comment(cmd: str) -> str:
    """Strips an unquoted `# ...` shell comment from a command string."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(cmd):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and not in_single:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or cmd[idx - 1].isspace():
                return cmd[:idx].rstrip()
    return cmd


def _split_shell_segments(
    cmd: str,
    split_pipes: bool = False,
) -> list[str]:
    """Splits compound shell commands on `&&`, `||`, `;` (and optionally `|`)."""
    segments: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    escaped = False
    idx = 0
    length = len(cmd)

    while idx < length:
        ch = cmd[idx]
        if escaped:
            buf.append(ch)
            escaped = False
            idx += 1
            continue
        if ch == "\\" and not in_single:
            buf.append(ch)
            escaped = True
            idx += 1
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
            idx += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
            idx += 1
            continue
        if not in_single and not in_double:
            if ch == "#" and (not buf or buf[-1].isspace()):
                break
            if ch in (";", "\n"):
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                idx += 1
                continue
            if ch == "&" and idx + 1 < length and cmd[idx + 1] == "&":
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf = []
                idx += 2
                continue
            if ch == "|":
                if idx + 1 < length and cmd[idx + 1] == "|":
                    seg = "".join(buf).strip()
                    if seg:
                        segments.append(seg)
                    buf = []
                    idx += 2
                    continue
                if split_pipes:
                    seg = "".join(buf).strip()
                    if seg:
                        segments.append(seg)
                    buf = []
                    idx += 1
                    continue
        buf.append(ch)
        idx += 1

    tail = "".join(buf).strip()
    if tail:
        segments.append(tail)
    return segments


def _safe_shlex_split(segment: str) -> list[str]:
    """Tokenizes a shell segment with shlex and graceful fallback."""
    try:
        return shlex.split(segment, comments=True, posix=True)
    except ValueError:
        cleaned = _strip_shell_inline_comment(segment)
        return [tok.strip("\"'") for tok in cleaned.split() if tok.strip("\"'")]


def _is_pinned_requirement_spec(raw_spec: str) -> bool:
    """Returns True if a Python package spec uses an exact non-wildcard `==` pin."""
    spec = raw_spec.split(";", 1)[0].strip()
    if not spec:
        return True
    # Remove trailing pip options like --hash=...
    tokens = spec.split()
    kept: list[str] = []
    for tok in tokens:
        if tok.startswith("--"):
            break
        kept.append(tok)
    spec = " ".join(kept).strip()
    if not spec:
        return True
    # Local editable/path installs are exempt.
    if spec in (".", "..") or spec.startswith(("./", "../", "/", ".[")):
        return True
    if spec.endswith((".whl", ".tar.gz", ".zip")):
        return True
    if "==" not in spec:
        return False
    pkg_part, _, ver_part = spec.partition("==")
    if not pkg_part.strip():
        return False
    # Reject arbitrary equality wildcards or floating `==2.*`.
    ver_clean = ver_part.lstrip("=").strip()
    if not ver_clean or "*" in ver_clean:
        return False
    # Reject compound unpinned specifiers if version contains another range op.
    if any(op in ver_clean for op in (",", ">", "<", "~=", "!=")):
        return False
    return True


def _audit_pip_install_in_command(
    chunk: CommandChunk,
    display_path: str,
) -> list[Finding]:
    """Audits a shell command chunk for lockless/unpinned `pip install` (CDP02)."""
    findings: list[Finding] = []
    for seg in _split_shell_segments(chunk.text, split_pipes=True):
        tokens = _safe_shlex_split(seg)
        if not tokens:
            continue

        # Strip leading env assignments, sudo, env wrappers.
        pos = 0
        while pos < len(tokens):
            tok = tokens[pos]
            if ENV_ASSIGN_RE.match(tok):
                pos += 1
                continue
            if tok in ("sudo", "env", "command"):
                pos += 1
                while pos < len(tokens) and tokens[pos].startswith("-"):
                    pos += 1
                continue
            break

        if pos >= len(tokens):
            continue

        install_idx: int | None = None
        first = tokens[pos]
        if PIP_BIN_RE.match(first):
            # Look for `install` subcommand skipping leading pip options.
            scan = pos + 1
            while scan < len(tokens) and tokens[scan].startswith("-"):
                flag = tokens[scan]
                scan += 1
                if flag in PIP_VALUE_FLAGS and scan < len(tokens):
                    scan += 1
            if scan < len(tokens) and tokens[scan] == "install":
                install_idx = scan
        elif PYTHON_BIN_RE.match(first):
            # Look for `-m pip install`.
            scan = pos + 1
            while scan < len(tokens):
                if tokens[scan] == "-m" and scan + 1 < len(tokens):
                    if tokens[scan + 1] == "pip":
                        sub = scan + 2
                        while sub < len(tokens) and tokens[sub].startswith("-"):
                            flag = tokens[sub]
                            sub += 1
                            if flag in PIP_VALUE_FLAGS and sub < len(tokens):
                                sub += 1
                        if sub < len(tokens) and tokens[sub] == "install":
                            install_idx = sub
                    break
                if tokens[scan].startswith("-"):
                    scan += 1
                    continue
                break
        elif first == "uv" and pos + 2 < len(tokens):
            if tokens[pos + 1] == "pip" and tokens[pos + 2] == "install":
                install_idx = pos + 2

        if install_idx is None:
            continue

        args = tokens[install_idx + 1 :]
        has_require_hashes = False
        unpinned_pkgs: list[str] = []

        idx = 0
        while idx < len(args):
            arg = args[idx]
            if arg == "--":
                for rem in args[idx + 1 :]:
                    if not _is_pinned_requirement_spec(rem):
                        unpinned_pkgs.append(rem)
                break
            if arg == "--require-hashes":
                has_require_hashes = True
                idx += 1
                continue
            if arg in ("-r", "--requirement"):
                idx += 2
                continue
            if arg.startswith("--requirement="):
                idx += 1
                continue
            if arg.startswith("-r") and len(arg) > 2:
                idx += 1
                continue
            if (
                arg.startswith("-")
                and not arg.startswith("--")
                and len(arg) > 2
                and arg.endswith("r")
                and set(arg[1:-1]).issubset(set("Uqv"))
            ):
                idx += 2
                continue
            if arg in ("-e", "--editable"):
                if idx + 1 < len(args):
                    target_pkg = args[idx + 1]
                    if not (
                        target_pkg in (".", "..")
                        or target_pkg.startswith(("./", "../", "/", ".["))
                    ):
                        if not _is_pinned_requirement_spec(target_pkg):
                            unpinned_pkgs.append(target_pkg)
                idx += 2
                continue
            if arg.startswith("--editable="):
                target_pkg = arg.split("=", 1)[1]
                if not (
                    target_pkg in (".", "..")
                    or target_pkg.startswith(("./", "../", "/", ".["))
                ):
                    if not _is_pinned_requirement_spec(target_pkg):
                        unpinned_pkgs.append(target_pkg)
                idx += 1
                continue
            if arg in PIP_VALUE_FLAGS:
                idx += 2
                continue
            if arg.startswith("-") and "=" in arg:
                idx += 1
                continue
            if arg.startswith("-"):
                idx += 1
                continue

            if not _is_pinned_requirement_spec(arg):
                unpinned_pkgs.append(arg)
            idx += 1

        if unpinned_pkgs and not has_require_hashes:
            shown = ", ".join(repr(p) for p in unpinned_pkgs[:4])
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP02",
                    wall="W2-Parity",
                    path=f"{display_path}:{chunk.start_line}",
                    message=(
                        f"Lockless or unpinned `pip install` of {shown} lacks "
                        "exact `==` version pins or a locked requirements file."
                    ),
                    instruction=(
                        "Pin every package with an exact `==<version>` (or "
                        "install from a hash-verified lockfile via `pip "
                        "install --require-hashes -r requirements.txt`)."
                    ),
                    span_start=chunk.start_line,
                    span_end=chunk.end_line,
                )
            )
    return findings


def _audit_snowflake_command(
    chunk: CommandChunk,
    display_path: str,
) -> list[Finding]:
    """Audits a shell command chunk for imperative snowflake patterns (CDP03)."""
    findings: list[Finding] = []
    for seg in _split_shell_segments(chunk.text, split_pipes=False):
        cleaned = _strip_shell_inline_comment(seg).strip()
        if not cleaned:
            continue

        if PIPE_TO_SHELL_RE.search(cleaned):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP03",
                    wall="W3-MonolithLifecycle",
                    path=f"{display_path}:{chunk.start_line}",
                    message=(
                        "Imperative remote script execution (`curl`/`wget` piped "
                        "directly to shell) undermines reproducible, immutable builds."
                    ),
                    instruction=(
                        "Download a versioned artifact to disk, verify its "
                        "SHA-256 checksum (`sha256sum -c`), or bake a verified "
                        "package into an immutable base image."
                    ),
                    span_start=chunk.start_line,
                    span_end=chunk.end_line,
                )
            )
            continue

        if MUTABLE_PKG_UPGRADE_RE.search(cleaned):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP03",
                    wall="W3-MonolithLifecycle",
                    path=f"{display_path}:{chunk.start_line}",
                    message=(
                        "Mutable full-system package upgrade (`apt-get upgrade` "
                        "/ `apk upgrade` / `yum update` / `dnf upgrade`) "
                        "introduces drift across builds."
                    ),
                    instruction=(
                        "Replace floating OS upgrades with a refreshed immutable "
                        "base image pinned by digest or version-pinned installs "
                        "(`apt-get install -y --no-install-recommends pkg=ver` or "
                        "`apk add --no-cache pkg=ver`)."
                    ),
                    span_start=chunk.start_line,
                    span_end=chunk.end_line,
                )
            )
            continue

        tokens = _safe_shlex_split(cleaned)
        pos = 0
        while pos < len(tokens) and (
            ENV_ASSIGN_RE.match(tokens[pos]) or tokens[pos] in ("sudo", "env")
        ):
            pos += 1
            if pos > 0 and tokens[pos - 1] in ("sudo", "env"):
                while pos < len(tokens) and tokens[pos].startswith("-"):
                    pos += 1
        if pos < len(tokens) and tokens[pos] == "ssh":
            remote_body = " ".join(tokens[pos + 1 :])
            if SSH_MUTATE_BODY_RE.search(remote_body):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP03",
                        wall="W3-MonolithLifecycle",
                        path=f"{display_path}:{chunk.start_line}",
                        message=(
                            "Imperative SSH mutation (`ssh ... apt-get/pip "
                            "install/git pull`) creates fragile snowflake servers."
                        ),
                        instruction=(
                            "Eliminate in-place SSH server patching; build an "
                            "immutable image/artifact once and replace instances "
                            "via blue-green, canary, or rolling promotion."
                        ),
                        span_start=chunk.start_line,
                        span_end=chunk.end_line,
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# Dockerfile Auditor (CDP01, CDP02, CDP03)
# ---------------------------------------------------------------------------


def _extract_dockerfile_run_command(rest: str) -> str:
    """Extracts shell text from a Dockerfile RUN instruction (shell or JSON)."""
    s = rest.strip()
    # Strip BuildKit RUN flags such as --mount=..., --network=..., --security=...
    while s.startswith("--"):
        parts = s.split(None, 1)
        if len(parts) < 2:
            return ""
        s = parts[1].strip()
    if s.startswith("["):
        try:
            arr = json.loads(s)
            if isinstance(arr, list) and all(isinstance(x, str) for x in arr):
                if len(arr) >= 3 and arr[0] in ("sh", "/bin/sh", "bash", "/bin/bash") and arr[1] in ("-c", "-lc"):
                    return arr[2]
                return " ".join(shlex.quote(x) for x in arr)
        except json.JSONDecodeError:
            pass
    return s


def _audit_dockerfile(fp: pathlib.Path, display_path: str) -> list[Finding]:
    """Audits a Dockerfile for CDP01 (FROM pinning), CDP02 (pip), CDP03 (snowflake)."""
    text = _read_utf8_text(fp, display_path)
    lines = text.splitlines()
    logical_lines = _join_backslash_continuations(lines, skip_embedded_comments=True)

    findings: list[Finding] = []
    stage_aliases: set[str] = set()

    for ll in logical_lines:
        stripped = ll.text.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(None, 1)
        if not parts:
            continue
        instr = parts[0].upper()
        rest = parts[1].strip() if len(parts) > 1 else ""

        if instr == "FROM":
            tokens = rest.split()
            idx = 0
            while idx < len(tokens) and tokens[idx].startswith("--"):
                if "=" in tokens[idx]:
                    idx += 1
                else:
                    idx += 2
            if idx >= len(tokens):
                continue
            image = tokens[idx]
            img_lower = image.lower()
            is_prior_stage = img_lower in stage_aliases
            if (
                idx + 2 < len(tokens)
                and tokens[idx + 1].upper() == "AS"
                and tokens[idx + 2]
            ):
                stage_aliases.add(tokens[idx + 2].lower())

            if img_lower == "scratch" or is_prior_stage:
                continue

            if "@" in image:
                _, digest = image.split("@", 1)
                if SHA256_DIGEST_RE.match(digest):
                    continue
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP01",
                        wall="W2-Parity",
                        path=f"{display_path}:{ll.start_line}",
                        message=(
                            f"Dockerfile base image {image!r} has an invalid "
                            "or truncated digest (expected `@sha256:<64hex>`)."
                        ),
                        instruction=(
                            "Pin the base image to an explicit version tag "
                            "(e.g., `python:3.11.9-slim`) or a full 64-hex "
                            "`@sha256:...` content digest."
                        ),
                        span_start=ll.start_line,
                        span_end=ll.end_line,
                    )
                )
                continue

            last_slash = image.rfind("/")
            colon_idx = image.find(":", last_slash + 1)
            if colon_idx == -1:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP01",
                        wall="W2-Parity",
                        path=f"{display_path}:{ll.start_line}",
                        message=(
                            f"Dockerfile base image {image!r} is untagged "
                            "(implicitly floating `:latest`)."
                        ),
                        instruction=(
                            f"Pin `{image}` to an explicit immutable version "
                            "tag or `@sha256:<64hex>` digest."
                        ),
                        span_start=ll.start_line,
                        span_end=ll.end_line,
                    )
                )
            else:
                tag = image[colon_idx + 1 :].strip()
                if not tag or tag.lower() == "latest":
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDP01",
                            wall="W2-Parity",
                            path=f"{display_path}:{ll.start_line}",
                            message=(
                                f"Dockerfile base image {image!r} uses floating "
                                "`:latest` tag, breaking build reproducibility."
                            ),
                            instruction=(
                                "Replace `:latest` with an explicit version tag "
                                "(e.g., `3.11.9-slim`) or `@sha256:<64hex>` digest."
                            ),
                            span_start=ll.start_line,
                            span_end=ll.end_line,
                        )
                    )

        elif instr == "RUN":
            cmd_text = _extract_dockerfile_run_command(rest)
            if cmd_text:
                chunk = CommandChunk(cmd_text, ll.start_line, ll.end_line)
                findings.extend(_audit_pip_install_in_command(chunk, display_path))
                findings.extend(_audit_snowflake_command(chunk, display_path))

    return findings


# ---------------------------------------------------------------------------
# Requirements & pyproject.toml Auditors (CDP02)
# ---------------------------------------------------------------------------


def _strip_req_comment(line: str) -> str:
    """Strips comment text from a requirements.txt line preserving URL #egg."""
    stripped = line.lstrip()
    if stripped.startswith("#"):
        return ""
    return re.sub(r"\s+#.*$", "", line).strip()


def _audit_requirements_file(fp: pathlib.Path, display_path: str) -> list[Finding]:
    """Audits requirements*.txt for unpinned dependencies (CDP02)."""
    text = _read_utf8_text(fp, display_path)
    logical_lines = _join_backslash_continuations(text.splitlines())
    findings: list[Finding] = []

    for ll in logical_lines:
        cleaned = _strip_req_comment(ll.text)
        if not cleaned:
            continue
        # Ignore pip option directives (-r, -c, --index-url, --extra-index-url, etc.).
        if cleaned.startswith("-"):
            if cleaned.startswith(("-e ", "--editable ", "--editable=")):
                target = (
                    cleaned.split("=", 1)[1].strip()
                    if cleaned.startswith("--editable=")
                    else cleaned.split(None, 1)[1].strip()
                )
                if target in (".", "..") or target.startswith(("./", "../", "/", ".[")):
                    continue
                if not _is_pinned_requirement_spec(target):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDP02",
                            wall="W2-Parity",
                            path=f"{display_path}:{ll.start_line}",
                            message=(
                                f"Unpinned editable dependency {target!r} in "
                                f"{display_path} breaks reproducible builds."
                            ),
                            instruction=(
                                "Pin dependencies with exact `==<version>` "
                                "specifiers (or use a hash-locked lockfile)."
                            ),
                            span_start=ll.start_line,
                            span_end=ll.end_line,
                        )
                    )
            continue

        if not _is_pinned_requirement_spec(cleaned):
            spec_display = cleaned.split(";", 1)[0].strip()
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP02",
                    wall="W2-Parity",
                    path=f"{display_path}:{ll.start_line}",
                    message=(
                        f"Dependency {spec_display!r} in {display_path} lacks "
                        "an exact `==` version pin."
                    ),
                    instruction=(
                        f"Pin `{spec_display}` to an exact version using "
                        "`package==X.Y.Z` (and optionally `--hash=sha256:...`)."
                    ),
                    span_start=ll.start_line,
                    span_end=ll.end_line,
                )
            )
    return findings


def _consume_toml_string(
    text: str,
    start: int,
    line_no: int,
) -> tuple[str, int, int, int]:
    """Consumes a TOML basic/literal/multiline string returning (raw, next_idx, start_ln, end_ln)."""
    quote = text[start]
    length = len(text)
    is_multi = text[start : start + 3] == quote * 3
    idx = start + (3 if is_multi else 1)
    cur_line = line_no

    if is_multi:
        while idx < length:
            ch = text[idx]
            if quote == '"' and ch == "\\" and idx + 1 < length:
                if text[idx + 1] == "\n":
                    cur_line += 1
                idx += 2
                continue
            if text[idx : idx + 3] == quote * 3:
                end_idx = idx + 3
                # TOML allows 1 or 2 extra quotes at the end of a multiline string.
                while end_idx < length and text[end_idx] == quote and end_idx < idx + 5:
                    end_idx += 1
                return text[start:end_idx], end_idx, line_no, cur_line
            if ch == "\n":
                cur_line += 1
            idx += 1
        return text[start:length], length, line_no, cur_line

    while idx < length:
        ch = text[idx]
        if quote == '"' and ch == "\\" and idx + 1 < length:
            if text[idx + 1] == "\n":
                cur_line += 1
            idx += 2
            continue
        if ch == quote:
            return text[start : idx + 1], idx + 1, line_no, cur_line
        if ch == "\n":
            return text[start:idx], idx, line_no, cur_line
        idx += 1
    return text[start:length], length, line_no, cur_line


def _normalize_toml_key_path(raw_key: str) -> str:
    """Normalizes a TOML dotted key/header path (stripping whitespace & quotes)."""
    parts: list[str] = []
    idx = 0
    length = len(raw_key)
    while idx < length:
        while idx < length and raw_key[idx] in " \t.":
            idx += 1
        if idx >= length:
            break
        if raw_key[idx] in ('"', "'"):
            raw_lit, idx, _, _ = _consume_toml_string(raw_key, idx, 1)
            try:
                val = tomllib.loads(f"k = {raw_lit}")["k"]
                parts.append(str(val))
            except (tomllib.TOMLDecodeError, ValueError):
                parts.append(raw_lit.strip("\"'"))
        else:
            start = idx
            while idx < length and raw_key[idx] not in " \t.":
                idx += 1
            parts.append(raw_key[start:idx])
    return ".".join(parts)


def _locate_project_dependency_lines(
    raw_lines: Sequence[str],
) -> list[tuple[str, int, int]]:
    """Section- and comment-aware locator for `[project] dependencies = [...]`."""
    text = "\n".join(raw_lines)
    length = len(text)
    idx = 0
    line_no = 1
    current_table = ""
    brace_depth = 0
    bracket_depth = 0
    at_line_start = True
    found: list[tuple[str, int, int]] = []

    while idx < length:
        ch = text[idx]
        if ch == "\n":
            line_no += 1
            at_line_start = True
            idx += 1
            continue
        if ch in (" ", "\t", "\r"):
            idx += 1
            continue
        if ch == "#":
            nl = text.find("\n", idx)
            if nl == -1:
                break
            idx = nl + 1
            line_no += 1
            at_line_start = True
            continue
        if ch in ('"', "'") and not (at_line_start and brace_depth == 0 and bracket_depth == 0):
            _, idx, _, line_no = _consume_toml_string(text, idx, line_no)
            at_line_start = False
            continue

        # Table header `[table]` or `[[table]]` only at start of line, depth 0.
        if at_line_start and ch == "[" and brace_depth == 0 and bracket_depth == 0:
            is_array_table = text[idx : idx + 2] == "[["
            scan = idx + (2 if is_array_table else 1)
            header_buf: list[str] = []
            while scan < length and text[scan] != "\n":
                if text[scan] in ('"', "'"):
                    lit, scan, _, _ = _consume_toml_string(text, scan, line_no)
                    header_buf.append(lit)
                    continue
                if text[scan] == "#":
                    break
                if is_array_table and text[scan : scan + 2] == "]]":
                    scan += 2
                    break
                if not is_array_table and text[scan] == "]":
                    scan += 1
                    break
                header_buf.append(text[scan])
                scan += 1
            current_table = _normalize_toml_key_path("".join(header_buf))
            at_line_start = False
            idx = scan
            continue

        # Statement `key = value` only at start of line, depth 0.
        if at_line_start and brace_depth == 0 and bracket_depth == 0:
            key_start = idx
            scan = idx
            eq_pos = -1
            while scan < length and text[scan] != "\n":
                c = text[scan]
                if c in ('"', "'"):
                    _, scan, _, _ = _consume_toml_string(text, scan, line_no)
                    continue
                if c == "#":
                    break
                if c == "=":
                    eq_pos = scan
                    break
                scan += 1

            at_line_start = False
            if eq_pos != -1:
                key_path = _normalize_toml_key_path(text[key_start:eq_pos])
                is_proj_deps = (
                    (current_table == "project" and key_path == "dependencies")
                    or (current_table == "" and key_path == "project.dependencies")
                )
                idx = eq_pos + 1
                if is_proj_deps:
                    # Advance to `[` opening the dependencies array.
                    while idx < length and text[idx] in " \t\r":
                        idx += 1
                    if idx < length and text[idx] == "[":
                        arr_depth = 1
                        idx += 1
                        while idx < length and arr_depth > 0:
                            ac = text[idx]
                            if ac == "\n":
                                line_no += 1
                                idx += 1
                            elif ac == "#":
                                nl = text.find("\n", idx)
                                if nl == -1:
                                    idx = length
                                    break
                                idx = nl + 1
                                line_no += 1
                            elif ac in ('"', "'"):
                                raw_lit, idx, s_ln, e_ln = _consume_toml_string(
                                    text, idx, line_no
                                )
                                line_no = e_ln
                                if arr_depth == 1:
                                    try:
                                        decoded = tomllib.loads(f"v = {raw_lit}")["v"]
                                    except (tomllib.TOMLDecodeError, ValueError):
                                        decoded = raw_lit.strip("\"'")
                                    if isinstance(decoded, str):
                                        found.append((decoded, s_ln, e_ln))
                            elif ac == "[":
                                arr_depth += 1
                                idx += 1
                            elif ac == "]":
                                arr_depth -= 1
                                idx += 1
                            else:
                                idx += 1
                continue

        at_line_start = False
        if ch in ('"', "'"):
            _, idx, _, line_no = _consume_toml_string(text, idx, line_no)
            continue
        if ch == "{":
            brace_depth += 1
        elif ch == "}":
            brace_depth = max(0, brace_depth - 1)
        elif ch == "[":
            bracket_depth += 1
        elif ch == "]":
            bracket_depth = max(0, bracket_depth - 1)
        idx += 1

    return found


def _audit_pyproject_toml(
    fp: pathlib.Path,
    display_path: str,
    audited_root: pathlib.Path,
) -> list[Finding]:
    """Audits pyproject.toml (tomllib) for bare/wildcard deps when lockless."""
    data, raw_lines = _load_toml(fp, display_path)
    if _directory_has_lockfile(fp.parent, audited_root):
        return []

    project = data.get("project")
    if not isinstance(project, dict):
        return []
    deps = project.get("dependencies")
    if not isinstance(deps, list):
        return []

    located = _locate_project_dependency_lines(raw_lines)
    used_indices: set[int] = set()

    def _next_dep_span(target_dep: str) -> tuple[int, int]:
        for pos, (val, s_ln, e_ln) in enumerate(located):
            if pos not in used_indices and val == target_dep:
                used_indices.add(pos)
                return s_ln, e_ln
        return 1, 1

    findings: list[Finding] = []
    for dep in deps:
        if not isinstance(dep, str):
            continue
        start_ln, end_ln = _next_dep_span(dep)
        spec = dep.split(";", 1)[0].strip()
        if not spec:
            continue
        has_op = bool(REQ_VERSION_OP_RE.search(spec))
        has_wildcard = "*" in spec
        if (not has_op) or has_wildcard:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP02",
                    wall="W2-Parity",
                    path=f"{display_path}:{start_ln}",
                    message=(
                        f"Unconstrained dependency {dep!r} in {display_path} "
                        "with no sibling lockfile breaks reproducible builds."
                    ),
                    instruction=(
                        "Add a committed lockfile (`uv.lock`, `poetry.lock`, "
                        "`pdm.lock`, or pinned `requirements.txt`) or replace "
                        "bare/wildcard specifiers with pinned versions."
                    ),
                    span_start=start_ln,
                    span_end=end_ln,
                )
            )
    return findings


# ---------------------------------------------------------------------------
# Deploy Shell Script Auditor (CDP02, CDP03)
# ---------------------------------------------------------------------------


def _audit_shell_script(fp: pathlib.Path, display_path: str) -> list[Finding]:
    """Audits deploy shell scripts for CDP02 (pip) and CDP03 (snowflake)."""
    text = _read_utf8_text(fp, display_path)
    logical_lines = _join_backslash_continuations(text.splitlines())
    findings: list[Finding] = []
    for ll in logical_lines:
        chunk = CommandChunk(ll.text, ll.start_line, ll.end_line)
        findings.extend(_audit_pip_install_in_command(chunk, display_path))
        findings.extend(_audit_snowflake_command(chunk, display_path))
    return findings


# ---------------------------------------------------------------------------
# Pure-Stdlib CI YAML Subset Parser & Auditor (CDP01, CDP02, CDP03, CDP04)
# ---------------------------------------------------------------------------


def _strip_yaml_scalar(raw: str) -> str:
    """Extracts a YAML scalar string while stripping trailing unquoted `# ...`."""
    s = raw.strip()
    if not s:
        return ""
    if s[0] == '"':
        buf: list[str] = []
        escaped = False
        for ch in s[1:]:
            if escaped:
                buf.append(ch)
                escaped = False
                continue
            if ch == "\\":
                escaped = True
                continue
            if ch == '"':
                break
            buf.append(ch)
        return "".join(buf).strip()
    if s[0] == "'":
        idx = 1
        buf = []
        while idx < len(s):
            if s[idx] == "'":
                if idx + 1 < len(s) and s[idx + 1] == "'":
                    buf.append("'")
                    idx += 2
                    continue
                break
            buf.append(s[idx])
            idx += 1
        return "".join(buf).strip()
    # Unquoted scalar: strip `# ...` preceded by whitespace (or at start).
    if s.startswith("#"):
        return ""
    return re.sub(r"\s+#.*$", "", s).strip()


def _parse_yaml_flow_list(raw: str) -> list[str]:
    """Parses a YAML flow list `[a, "b", 'c']` into scalar strings."""
    cleaned = re.sub(r"\s+#.*$", "", raw.strip())
    if not cleaned.startswith("["):
        return []
    close = cleaned.rfind("]")
    inner = cleaned[1:close] if close != -1 else cleaned[1:]
    items: list[str] = []
    for part in inner.split(","):
        val = _strip_yaml_scalar(part)
        if val:
            items.append(val)
    return items


def _line_indent(line: str) -> int:
    """Counts leading space characters (expanding tabs to 2 spaces)."""
    expanded = line.expandtabs(2)
    return len(expanded) - len(expanded.lstrip(" "))


def _is_yaml_block_scalar_header(val: str) -> bool:
    """Returns True if val starts a YAML block scalar (`|`, `>`, `|-`, etc.)."""
    cleaned = re.sub(r"\s+#.*$", "", val.strip())
    return bool(re.fullmatch(r"[|>][+-]?\d*|[|>]\d*[+-]?", cleaned))


def _consume_yaml_block_scalar(
    lines: Sequence[str],
    header_idx: int,
    parent_indent: int,
) -> tuple[list[tuple[int, str]], int]:
    """Consumes an indented YAML block scalar returning [(1-based line, text)]."""
    collected: list[tuple[int, str]] = []
    idx = header_idx + 1
    total = len(lines)
    block_indent: int | None = None

    while idx < total:
        raw = lines[idx]
        if not raw.strip():
            idx += 1
            continue
        ind = _line_indent(raw)
        if ind <= parent_indent:
            break
        if block_indent is None:
            block_indent = ind
        elif ind < block_indent:
            break
        collected.append((idx + 1, raw[block_indent:] if len(raw) >= block_indent else raw.strip()))
        idx += 1
    return collected, idx


def _chunks_from_block_lines(
    block_lines: Sequence[tuple[int, str]],
) -> list[CommandChunk]:
    """Joins `\\` continuations inside a YAML run block preserving exact line spans."""
    chunks: list[CommandChunk] = []
    idx = 0
    total = len(block_lines)
    while idx < total:
        ln, txt = block_lines[idx]
        stripped = txt.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        start_ln = ln
        end_ln = ln
        parts: list[str] = []
        cur = txt
        while True:
            rstripped = cur.rstrip()
            if rstripped.endswith("\\") and not rstripped.endswith("\\\\"):
                parts.append(rstripped[:-1].strip())
                idx += 1
                if idx >= total:
                    break
                end_ln, cur = block_lines[idx]
            else:
                parts.append(cur.strip())
                idx += 1
                break
        joined = " ".join(p for p in parts if p)
        if joined:
            chunks.append(CommandChunk(joined, start_ln, end_ln))
    return chunks


def _extract_yaml_run_commands(
    lines: Sequence[str],
    start_idx: int,
    end_idx: int,
) -> list[CommandChunk]:
    """Extracts `run:` and GitLab `script:` commands within a YAML line range."""
    chunks: list[CommandChunk] = []
    idx = start_idx
    while idx < end_idx:
        raw = lines[idx]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue

        # Handle `- run: ...` or `run: ...`
        run_match = re.match(r"^(\s*(?:-\s*)?)run\s*:\s*(.*)$", raw)
        if run_match:
            key_indent = len(run_match.group(1).expandtabs(2))
            val = run_match.group(2).strip()
            if _is_yaml_block_scalar_header(val):
                block_lines, next_idx = _consume_yaml_block_scalar(
                    lines[:end_idx], idx, key_indent
                )
                chunks.extend(_chunks_from_block_lines(block_lines))
                idx = next_idx
                continue
            scalar = _strip_yaml_scalar(val)
            if scalar:
                chunks.append(CommandChunk(scalar, idx + 1, idx + 1))
            idx += 1
            continue

        # Handle GitLab `script:` / `before_script:` / `after_script:` lists
        script_match = re.match(
            r"^(\s*)(?:before_|after_)?script\s*:\s*(.*)$", raw
        )
        if script_match:
            parent_indent = _line_indent(raw)
            val = script_match.group(2).strip()
            if val.startswith("["):
                for item in _parse_yaml_flow_list(val):
                    chunks.append(CommandChunk(item, idx + 1, idx + 1))
                idx += 1
                continue
            if val and not val.startswith("#"):
                scalar = _strip_yaml_scalar(val)
                if scalar:
                    chunks.append(CommandChunk(scalar, idx + 1, idx + 1))
                idx += 1
                continue
            idx += 1
            while idx < end_idx:
                item_raw = lines[idx]
                item_strip = item_raw.strip()
                if not item_strip or item_strip.startswith("#"):
                    idx += 1
                    continue
                if _line_indent(item_raw) <= parent_indent:
                    break
                list_m = YAML_LIST_ITEM_RE.match(item_raw)
                if list_m:
                    item_val = list_m.group(2).strip()
                    if _is_yaml_block_scalar_header(item_val):
                        block_lines, next_idx = _consume_yaml_block_scalar(
                            lines[:end_idx], idx, _line_indent(item_raw)
                        )
                        chunks.extend(_chunks_from_block_lines(block_lines))
                        idx = next_idx
                        continue
                    scalar = _strip_yaml_scalar(item_val)
                    if scalar:
                        chunks.append(CommandChunk(scalar, idx + 1, idx + 1))
                idx += 1
            continue

        idx += 1
    return chunks


def _parse_yaml_needs_block(
    lines: Sequence[str],
    idx: int,
    end_idx: int,
    parent_indent: int,
    raw_val: str,
) -> tuple[list[str], int]:
    """Parses YAML `needs:` in scalar, flow-list, or block-list forms."""
    val = raw_val.strip()
    if val.startswith("["):
        buf = val
        next_idx = idx + 1
        while "]" not in buf and next_idx < end_idx:
            buf += " " + lines[next_idx].strip()
            next_idx += 1
        return _parse_yaml_flow_list(buf), next_idx

    scalar = _strip_yaml_scalar(val)
    if scalar:
        return [scalar], idx + 1

    items: list[str] = []
    cur = idx + 1
    while cur < end_idx:
        raw = lines[cur]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            cur += 1
            continue
        if _line_indent(raw) <= parent_indent:
            break
        list_m = YAML_LIST_ITEM_RE.match(raw)
        if list_m:
            entry = list_m.group(2).strip()
            # GitLab object form `- job: build`
            job_m = re.match(r"^job\s*:\s*(.*)$", entry)
            if job_m:
                item_val = _strip_yaml_scalar(job_m.group(1))
            else:
                item_val = _strip_yaml_scalar(entry)
            if item_val:
                items.append(item_val)
        cur += 1
    return items, cur


def _parse_github_actions_jobs(lines: Sequence[str]) -> list[WorkflowJob]:
    """Parses top-level `jobs:` definitions from a GitHub Actions workflow."""
    total = len(lines)
    jobs_start: int | None = None
    jobs_end = total
    for idx, raw in enumerate(lines):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if _line_indent(raw) == 0:
            if jobs_start is not None:
                jobs_end = idx
                break
            m = YAML_KEY_LINE_RE.match(raw)
            if m and m.group(2) == "jobs":
                jobs_start = idx + 1

    if jobs_start is None:
        return []

    # Determine job-key indentation from first non-comment child under `jobs:`.
    job_indent: int | None = None
    for idx in range(jobs_start, jobs_end):
        raw = lines[idx]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        ind = _line_indent(raw)
        if ind > 0:
            job_indent = ind
            break
    if job_indent is None:
        return []

    # Locate each job block slice.
    job_slices: list[tuple[str, int, int]] = []
    idx = jobs_start
    while idx < jobs_end:
        raw = lines[idx]
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and _line_indent(raw) == job_indent:
            m = YAML_KEY_LINE_RE.match(raw)
            if m:
                job_id = m.group(2)
                start_i = idx
                end_i = idx + 1
                while end_i < jobs_end:
                    nxt = lines[end_i]
                    nxt_strip = nxt.strip()
                    if (
                        nxt_strip
                        and not nxt_strip.startswith("#")
                        and _line_indent(nxt) <= job_indent
                    ):
                        break
                    end_i += 1
                job_slices.append((job_id, start_i, end_i))
                idx = end_i
                continue
        idx += 1

    jobs: list[WorkflowJob] = []
    for job_id, start_i, end_i in job_slices:
        job_name = job_id
        needs: list[str] = []
        needs_explicit = False

        # Determine property indent inside this job.
        prop_indent: int | None = None
        for scan in range(start_i + 1, end_i):
            sraw = lines[scan]
            sstrip = sraw.strip()
            if sstrip and not sstrip.startswith("#"):
                ind = _line_indent(sraw)
                if ind > job_indent:
                    prop_indent = ind
                    break

        if prop_indent is not None:
            scan = start_i + 1
            while scan < end_i:
                sraw = lines[scan]
                sstrip = sraw.strip()
                if not sstrip or sstrip.startswith("#"):
                    scan += 1
                    continue
                if _line_indent(sraw) == prop_indent:
                    km = YAML_KEY_LINE_RE.match(sraw)
                    if km:
                        kname = km.group(2)
                        kval = km.group(3)
                        if kname == "name":
                            parsed_name = _strip_yaml_scalar(kval)
                            if parsed_name:
                                job_name = parsed_name
                        elif kname == "needs":
                            needs_explicit = True
                            parsed_needs, scan = _parse_yaml_needs_block(
                                lines, scan, end_i, prop_indent, kval
                            )
                            needs.extend(parsed_needs)
                            continue
                scan += 1

        commands = _extract_yaml_run_commands(lines, start_i + 1, end_i)
        jobs.append(
            WorkflowJob(
                job_id=job_id,
                name=job_name,
                stage="",
                start_line=start_i + 1,
                end_line=end_i,
                needs=needs,
                needs_explicit=needs_explicit,
                commands=commands,
            )
        )
    return jobs


def _parse_gitlab_ci_jobs(lines: Sequence[str]) -> tuple[list[str], list[WorkflowJob]]:
    """Parses top-level stages and jobs from a `.gitlab-ci.yml` file."""
    total = len(lines)
    stages: list[str] = []
    job_slices: list[tuple[str, int, int]] = []

    idx = 0
    while idx < total:
        raw = lines[idx]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or _line_indent(raw) != 0:
            idx += 1
            continue
        km = YAML_KEY_LINE_RE.match(raw)
        if not km:
            idx += 1
            continue
        key = km.group(2)
        val = km.group(3)
        end_i = idx + 1
        while end_i < total:
            nxt = lines[end_i]
            nxt_strip = nxt.strip()
            if nxt_strip and not nxt_strip.startswith("#") and _line_indent(nxt) == 0:
                break
            end_i += 1
        if key == "stages":
            parsed_stages, _ = _parse_yaml_needs_block(lines, idx, end_i, 0, val)
            stages.extend(parsed_stages)
        elif key not in GITLAB_RESERVED_TOP_KEYS and not key.startswith("."):
            job_slices.append((key, idx, end_i))
        idx = end_i

    jobs: list[WorkflowJob] = []
    for job_id, start_i, end_i in job_slices:
        stage = ""
        needs: list[str] = []
        needs_explicit = False
        prop_indent: int | None = None
        for scan in range(start_i + 1, end_i):
            sraw = lines[scan]
            sstrip = sraw.strip()
            if sstrip and not sstrip.startswith("#") and _line_indent(sraw) > 0:
                prop_indent = _line_indent(sraw)
                break
        if prop_indent is not None:
            scan = start_i + 1
            while scan < end_i:
                sraw = lines[scan]
                sstrip = sraw.strip()
                if not sstrip or sstrip.startswith("#"):
                    scan += 1
                    continue
                if _line_indent(sraw) == prop_indent:
                    km = YAML_KEY_LINE_RE.match(sraw)
                    if km:
                        kname = km.group(2)
                        kval = km.group(3)
                        if kname == "stage":
                            stage = _strip_yaml_scalar(kval)
                        elif kname in ("needs", "dependencies"):
                            needs_explicit = True
                            parsed_needs, scan = _parse_yaml_needs_block(
                                lines, scan, end_i, prop_indent, kval
                            )
                            needs.extend(parsed_needs)
                            continue
                scan += 1
        commands = _extract_yaml_run_commands(lines, start_i + 1, end_i)
        jobs.append(
            WorkflowJob(
                job_id=job_id,
                name=job_id,
                stage=stage,
                start_line=start_i + 1,
                end_line=end_i,
                needs=needs,
                needs_explicit=needs_explicit,
                commands=commands,
            )
        )

    # For GitLab CI jobs without explicit `needs:`, derive implicit stage deps
    # from the nearest non-empty preceding stage (skipping empty stages).
    if stages:
        stage_order = {name: i for i, name in enumerate(stages)}
        jobs_by_stage: dict[str, list[str]] = {}
        for job in jobs:
            st = job.stage or "test"
            jobs_by_stage.setdefault(st, []).append(job.job_id)
        for job in jobs:
            if not job.needs_explicit:
                st = job.stage or "test"
                order = stage_order.get(st, -1)
                if order > 0:
                    for prev_idx in range(order - 1, -1, -1):
                        prev_jobs = jobs_by_stage.get(stages[prev_idx], [])
                        if prev_jobs:
                            job.needs = list(prev_jobs)
                            break
    return stages, jobs


def _classify_node_kinds(name: str, explicit_kind: str = "") -> set[str]:
    """Classifies a pipeline stage or CI job into {'build', 'test', 'deploy'}."""
    kinds: set[str] = set()
    if explicit_kind:
        ek_tokens = set(_split_ident_tokens(explicit_kind))
        if ek_tokens & BUILD_KIND_TOKENS:
            kinds.add("build")
        if ek_tokens & TEST_KIND_TOKENS:
            kinds.add("test")
        if ek_tokens & DEPLOY_KIND_TOKENS:
            kinds.add("deploy")
        if kinds:
            return kinds
    tokens = set(_split_ident_tokens(name))
    if tokens & BUILD_KIND_TOKENS:
        kinds.add("build")
    if tokens & TEST_KIND_TOKENS:
        kinds.add("test")
    if tokens & DEPLOY_KIND_TOKENS:
        kinds.add("deploy")
    return kinds


def _detect_graph_cycles(
    nodes: Sequence[str],
    deps_map: dict[str, list[str]],
) -> list[list[str]]:
    """Cycle-safe 3-color DFS returning unique dependency cycles."""
    color: dict[str, int] = {n: 0 for n in nodes}
    stack: list[str] = []
    stack_pos: dict[str, int] = {}
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def _dfs(node: str) -> None:
        color[node] = 1
        stack_pos[node] = len(stack)
        stack.append(node)
        for dep in deps_map.get(node, ()):
            if dep not in color:
                continue
            if color[dep] == 1:
                cycle_nodes = stack[stack_pos[dep] :] + [dep]
                core = cycle_nodes[:-1]
                # Canonicalize rotation to avoid duplicate cycle reports.
                min_i = min(range(len(core)), key=lambda i: core[i])
                sig = tuple(core[min_i:] + core[:min_i])
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(cycle_nodes)
            elif color[dep] == 0:
                _dfs(dep)
        stack.pop()
        stack_pos.pop(node, None)
        color[node] = 2

    for node in nodes:
        if color[node] == 0:
            _dfs(node)
    return cycles


def _transitive_ancestors(
    start: str,
    deps_map: dict[str, list[str]],
) -> set[str]:
    """Computes transitive dependencies of start safely even if cycles exist."""
    visited: set[str] = set()
    queue = list(deps_map.get(start, ()))
    while queue:
        cur = queue.pop()
        if cur in visited or cur == start:
            continue
        visited.add(cur)
        for nxt in deps_map.get(cur, ()):
            if nxt not in visited:
                queue.append(nxt)
    return visited


def _audit_yaml_uses_cdp01(
    lines: Sequence[str],
    display_path: str,
) -> list[Finding]:
    """Audits all CI YAML `uses:` references for commit-SHA pinning (CDP01)."""
    findings: list[Finding] = []
    idx = 0
    total = len(lines)
    while idx < total:
        raw = lines[idx]
        line_no = idx + 1
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue

        # Skip YAML block scalar bodies (`run: |` and list-item `- |` / `- >`).
        block_key_m = re.match(r"^(\s*(?:-\s*)?)[A-Za-z0-9_.-]+\s*:\s*(.*)$", raw)
        if block_key_m and _is_yaml_block_scalar_header(block_key_m.group(2)):
            parent_ind = len(block_key_m.group(1).expandtabs(2))
            _, idx = _consume_yaml_block_scalar(lines, idx, parent_ind)
            continue

        list_block_m = YAML_LIST_ITEM_RE.match(raw)
        if list_block_m and _is_yaml_block_scalar_header(list_block_m.group(2)):
            _, idx = _consume_yaml_block_scalar(lines, idx, _line_indent(raw))
            continue

        match = YAML_USES_LINE_RE.match(raw)
        idx += 1
        if not match:
            continue
        ref_val = _strip_yaml_scalar(match.group(2))
        if not ref_val:
            continue
        # Local actions/workflows are exempt.
        if ref_val.startswith(("./", "../")):
            continue
        # Docker actions must be digest-pinned.
        if ref_val.startswith("docker://"):
            if "@" in ref_val and SHA256_DIGEST_RE.match(ref_val.rsplit("@", 1)[1]):
                continue
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP01",
                    wall="W2-Parity",
                    path=f"{display_path}:{line_no}",
                    message=(
                        f"CI Docker action `{ref_val}` is not pinned to a "
                        "`@sha256:<64hex>` content digest."
                    ),
                    instruction=(
                        "Pin the `docker://` action reference to an immutable "
                        "`@sha256:<64hex>` digest."
                    ),
                    span_start=line_no,
                    span_end=line_no,
                )
            )
            continue

        if "@" not in ref_val:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP01",
                    wall="W2-Parity",
                    path=f"{display_path}:{line_no}",
                    message=(
                        f"CI action `{ref_val}` omits an immutable 40-character "
                        "commit SHA pin."
                    ),
                    instruction=(
                        f"Pin `{ref_val}` to a full 40-character hex commit "
                        "SHA (`owner/action@<40-hex-sha> # vX.Y.Z`)."
                    ),
                    span_start=line_no,
                    span_end=line_no,
                )
            )
            continue

        action_name, ref_tag = ref_val.rsplit("@", 1)
        if not ACTION_SHA40_RE.match(ref_tag):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP01",
                    wall="W2-Parity",
                    path=f"{display_path}:{line_no}",
                    message=(
                        f"CI action `{action_name}@{ref_tag}` uses a mutable "
                        "tag or branch ref instead of a 40-character commit SHA."
                    ),
                    instruction=(
                        f"Pin `{action_name}` to its immutable 40-character hex "
                        f"commit SHA (e.g., `{action_name}@<40-hex-sha> # {ref_tag}`)."
                    ),
                    span_start=line_no,
                    span_end=line_no,
                )
            )
    return findings


def _audit_ci_yaml_file(fp: pathlib.Path, display_path: str) -> list[Finding]:
    """Audits a CI workflow YAML file for CDP01, CDP02, CDP03, and CDP04."""
    text = _read_utf8_text(fp, display_path)
    lines = text.splitlines()
    findings: list[Finding] = []

    # CDP01: action & reusable workflow pinning across all `uses:` lines.
    findings.extend(_audit_yaml_uses_cdp01(lines, display_path))

    # Parse workflow jobs (GitLab CI or GitHub Actions).
    is_gitlab = fp.name.lower() in (".gitlab-ci.yml", ".gitlab-ci.yaml")
    if is_gitlab:
        _, jobs = _parse_gitlab_ci_jobs(lines)
    else:
        jobs = _parse_github_actions_jobs(lines)

    # Extract run/script commands (fallback to full file if no jobs block).
    if jobs:
        for job in jobs:
            for chunk in job.commands:
                findings.extend(_audit_pip_install_in_command(chunk, display_path))
                findings.extend(_audit_snowflake_command(chunk, display_path))
    else:
        for chunk in _extract_yaml_run_commands(lines, 0, len(lines)):
            findings.extend(_audit_pip_install_in_command(chunk, display_path))
            findings.extend(_audit_snowflake_command(chunk, display_path))

    if not jobs:
        return findings

    # CDP04: workflow DAG cycle checks, deploy gate checks, rebuild-in-deploy.
    job_by_id = {j.job_id: j for j in jobs}
    deps_map = {j.job_id: list(j.needs) for j in jobs}
    kinds_map = {
        j.job_id: _classify_node_kinds(f"{j.job_id} {j.name}", j.stage)
        for j in jobs
    }

    for cycle in _detect_graph_cycles([j.job_id for j in jobs], deps_map):
        first_job = job_by_id[cycle[0]]
        chain = " -> ".join(cycle)
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP04",
                wall="W2-Parity",
                path=f"{display_path}:{first_job.start_line}",
                message=(
                    f"CI workflow contains a circular job dependency cycle: "
                    f"{chain}."
                ),
                instruction=(
                    "Break the circular `needs` dependency so the deployment "
                    "pipeline forms an acyclic build -> test -> deploy DAG."
                ),
                span_start=first_job.start_line,
                span_end=first_job.end_line,
            )
        )

    for job in jobs:
        if "deploy" not in kinds_map[job.job_id]:
            continue

        # Check unknown dependencies referenced by deploy job.
        unknown_deps = [d for d in job.needs if d not in job_by_id]
        if unknown_deps:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP04",
                    wall="W2-Parity",
                    path=f"{display_path}:{job.start_line}",
                    message=(
                        f"Deploy job `{job.job_id}` depends on undefined job(s) "
                        f"{', '.join(repr(u) for u in unknown_deps)}."
                    ),
                    instruction=(
                        "Fix `needs` on the deploy job to reference existing "
                        "build and automated test verification jobs."
                    ),
                    span_start=job.start_line,
                    span_end=job.end_line,
                )
            )

        ancestors = _transitive_ancestors(job.job_id, deps_map)
        ancestor_kinds: set[str] = set()
        for anc in ancestors:
            if anc in kinds_map:
                ancestor_kinds.update(kinds_map[anc])

        missing_gates: list[str] = []
        if "build" not in ancestor_kinds:
            missing_gates.append("build")
        if "test" not in ancestor_kinds:
            missing_gates.append("test/verify")
        if missing_gates:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP04",
                    wall="W2-Parity",
                    path=f"{display_path}:{job.start_line}",
                    message=(
                        f"Deploy job `{job.job_id}` lacks transitive pipeline "
                        f"gate dependency on {' and '.join(missing_gates)}."
                    ),
                    instruction=(
                        f"Add `needs` gating `{job.job_id}` behind both a build "
                        "job and an automated test/verification job."
                    ),
                    span_start=job.start_line,
                    span_end=job.end_line,
                )
            )

        # Check for rebuilding container artifacts inside deploy job.
        for chunk in job.commands:
            if DOCKER_BUILD_RE.search(chunk.text):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP04",
                        wall="W2-Parity",
                        path=f"{display_path}:{chunk.start_line}",
                        message=(
                            f"Deploy job `{job.job_id}` rebuilds an artifact "
                            "(`docker build`) instead of promoting the tested binary."
                        ),
                        instruction=(
                            "Build and tag the immutable artifact once in the "
                            "build stage, verify it in test, and promote that "
                            "exact artifact digest during deployment."
                        ),
                        span_start=chunk.start_line,
                        span_end=chunk.end_line,
                    )
                )

    return findings


# ---------------------------------------------------------------------------
# Manifest Auditors: pipeline.json (CDP04, CDP05, CDP06) & ml_release.json (CDP05)
# ---------------------------------------------------------------------------


def _audit_cd4ml_object(
    data: dict[str, Any],
    display_path: str,
    prefix: str = "",
) -> list[Finding]:
    """Audits a CD4ML release manifest object for CDP05 compliance."""
    findings: list[Finding] = []
    label = f"{prefix}." if prefix else ""

    # 1. code_commit: 7-40 hex SHA
    code_commit = data.get("code_commit")
    if not isinstance(code_commit, str) or not COMMIT_SHA_RE.match(code_commit.strip()):
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP05",
                wall="W1-Contract",
                path=display_path,
                message=(
                    f"CD4ML manifest missing valid `{label}code_commit` "
                    f"(got {code_commit!r}; expected 7-40 hex git commit SHA)."
                ),
                instruction=(
                    "Record the exact 7-40 character hex git commit SHA in "
                    "`code_commit` for reproducible model provenance."
                ),
            )
        )

    # 2. dataset_version / dataset_hash: at least one present, neither floating/empty
    has_ds_ver = "dataset_version" in data
    has_ds_hash = "dataset_hash" in data
    if not has_ds_ver and not has_ds_hash:
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP05",
                wall="W1-Contract",
                path=display_path,
                message=(
                    f"CD4ML manifest is missing both `{label}dataset_version` "
                    f"and `{label}dataset_hash`."
                ),
                instruction=(
                    "Pin the training dataset with a non-floating "
                    "`dataset_version` and/or content `dataset_hash`."
                ),
            )
        )
    else:
        for field_name in ("dataset_version", "dataset_hash"):
            if field_name not in data:
                continue
            val = data[field_name]
            if (
                not isinstance(val, str)
                or val.strip().lower() in FLOATING_VERSION_TOKENS
            ):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP05",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"CD4ML field `{label}{field_name}` has empty or "
                            f"floating value {val!r}."
                        ),
                        instruction=(
                            f"Set `{field_name}` to an immutable version tag "
                            "or cryptographic content hash (never `latest`/`dev`)."
                        ),
                    )
                )

    # 3. model_checksum: sha256:<64hex> or <64hex>
    model_checksum = data.get("model_checksum")
    if (
        not isinstance(model_checksum, str)
        or not CHECKSUM_64HEX_RE.match(model_checksum.strip())
    ):
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP05",
                wall="W1-Contract",
                path=display_path,
                message=(
                    f"CD4ML manifest missing valid `{label}model_checksum` "
                    f"(got {model_checksum!r}; expected `sha256:<64hex>` or `<64hex>`)."
                ),
                instruction=(
                    "Compute and record the SHA-256 digest of the serialized "
                    "model artifact in `model_checksum`."
                ),
            )
        )

    # 4. evaluation_gate: passed==true, non-empty metrics & thresholds, bounds met
    gate = data.get("evaluation_gate")
    if not isinstance(gate, dict):
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP05",
                wall="W1-Contract",
                path=display_path,
                message=(
                    f"CD4ML manifest is missing a structured `{label}evaluation_gate` object."
                ),
                instruction=(
                    "Add an `evaluation_gate` object with `passed: true`, "
                    "measured `metrics`, and explicit `thresholds`."
                ),
            )
        )
        return findings

    if gate.get("passed") is not True:
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP05",
                wall="W1-Contract",
                path=display_path,
                message=(
                    f"CD4ML `{label}evaluation_gate.passed` is not `true` "
                    f"(got {gate.get('passed')!r})."
                ),
                instruction=(
                    "Block model promotion until automated evaluation passes "
                    "all quality thresholds and records `passed: true`."
                ),
            )
        )

    metrics = gate.get("metrics")
    thresholds = gate.get("thresholds")
    if not isinstance(metrics, dict) or not metrics:
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP05",
                wall="W1-Contract",
                path=display_path,
                message=(
                    f"CD4ML `{label}evaluation_gate.metrics` must be a non-empty "
                    "JSON object of measured evaluation scores."
                ),
                instruction=(
                    "Record measured numeric validation metrics (e.g., `f1`, "
                    "`rmse`) under `evaluation_gate.metrics`."
                ),
            )
        )
    if not isinstance(thresholds, dict) or not thresholds:
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP05",
                wall="W1-Contract",
                path=display_path,
                message=(
                    f"CD4ML `{label}evaluation_gate.thresholds` must be a "
                    "non-empty JSON object defining promotion criteria."
                ),
                instruction=(
                    "Define explicit numeric minimum thresholds or "
                    "`{\"min\"/\"max\"}` bounds under `evaluation_gate.thresholds`."
                ),
            )
        )

    if isinstance(metrics, dict) and isinstance(thresholds, dict) and metrics and thresholds:
        for mname, thresh in thresholds.items():
            if mname not in metrics:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP05",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"CD4ML evaluation metric `{mname}` declared in "
                            "`thresholds` is missing from `metrics`."
                        ),
                        instruction=(
                            f"Measure and record `{mname}` under "
                            "`evaluation_gate.metrics` before promoting the model."
                        ),
                    )
                )
                continue

            actual = metrics[mname]
            if not _is_strict_number(actual):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP05",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"CD4ML metric `{mname}` must be a finite number "
                            f"(got {actual!r})."
                        ),
                        instruction=(
                            f"Record a finite numeric score for `{mname}` in "
                            "`evaluation_gate.metrics`."
                        ),
                    )
                )
                continue

            if _is_strict_number(thresh):
                if actual < thresh:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDP05",
                            wall="W1-Contract",
                            path=display_path,
                            message=(
                                f"CD4ML metric `{mname}`={actual} falls below "
                                f"required minimum threshold {thresh}."
                            ),
                            instruction=(
                                f"Retrain or tune the model until `{mname}` "
                                f"meets or exceeds {thresh} before release."
                            ),
                        )
                    )
            elif isinstance(thresh, dict):
                has_min = "min" in thresh
                has_max = "max" in thresh
                min_val = thresh.get("min")
                max_val = thresh.get("max")
                valid_bounds = (has_min or has_max) and (
                    (not has_min or _is_strict_number(min_val))
                    and (not has_max or _is_strict_number(max_val))
                    and (not (has_min and has_max) or min_val <= max_val)
                )
                if not valid_bounds:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDP05",
                            wall="W1-Contract",
                            path=display_path,
                            message=(
                                f"CD4ML threshold object for `{mname}` has "
                                f"invalid `min`/`max` bounds: {thresh!r}."
                            ),
                            instruction=(
                                f"Specify valid finite numeric `min` and/or "
                                f"`max` bounds (with `min <= max`) for `{mname}`."
                            ),
                        )
                    )
                    continue
                if has_min and actual < min_val:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDP05",
                            wall="W1-Contract",
                            path=display_path,
                            message=(
                                f"CD4ML metric `{mname}`={actual} falls below "
                                f"minimum bound {min_val}."
                            ),
                            instruction=(
                                f"Improve `{mname}` to at least {min_val} "
                                "before releasing this model artifact."
                            ),
                        )
                    )
                if has_max and actual > max_val:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDP05",
                            wall="W1-Contract",
                            path=display_path,
                            message=(
                                f"CD4ML metric `{mname}`={actual} exceeds "
                                f"maximum allowed bound {max_val}."
                            ),
                            instruction=(
                                f"Reduce `{mname}` to at most {max_val} "
                                "before releasing this model artifact."
                            ),
                        )
                    )
            else:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP05",
                        wall="W1-Contract",
                        path=display_path,
                        message=(
                            f"CD4ML threshold for `{mname}` must be a finite "
                            f"number or `{{\"min\"/\"max\"}}` object (got {thresh!r})."
                        ),
                        instruction=(
                            f"Set `evaluation_gate.thresholds.{mname}` to a "
                            "numeric minimum or a `{\"min\"/\"max\"}` bound object."
                        ),
                    )
                )

    return findings


def _audit_pipeline_manifest(
    data: dict[str, Any],
    display_path: str,
) -> list[Finding]:
    """Audits pipeline.json for CDP04, embedded CDP05, and CDP06."""
    findings: list[Finding] = []

    # Validate structural top-level types (fail-closed exit 2 on schema corruption).
    if "build_per_environment" in data and not isinstance(
        data["build_per_environment"], bool
    ):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Field `build_per_environment` in {display_path} must be a boolean.",
            "Set `build_per_environment` to `false` (or `true`) in pipeline.json.",
        )

    if "artifact_strategy" in data and not isinstance(data["artifact_strategy"], str):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Field `artifact_strategy` in {display_path} must be a string.",
            "Set `artifact_strategy` to `\"build_once_promote\"` in pipeline.json.",
        )

    # CDP04: artifact strategy / build_per_environment
    if data.get("build_per_environment") is True:
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP04",
                wall="W2-Parity",
                path=display_path,
                message=(
                    "Pipeline sets `build_per_environment: true`, violating "
                    "build-once-deploy-many artifact promotion."
                ),
                instruction=(
                    "Set `build_per_environment: false` and `artifact_strategy: "
                    "\"build_once_promote\"` so the tested artifact is promoted unchanged."
                ),
            )
        )

    art_strategy = data.get("artifact_strategy")
    if isinstance(art_strategy, str) and art_strategy.strip().lower() in (
        "rebuild_per_environment",
        "build_per_environment",
        "rebuild_per_env",
    ):
        findings.append(
            Finding(
                severity="ERROR",
                code="CDP04",
                wall="W2-Parity",
                path=display_path,
                message=(
                    f"Pipeline `artifact_strategy` is {art_strategy!r}, "
                    "rebuilding artifacts per environment instead of promoting once."
                ),
                instruction=(
                    "Use `\"build_once_promote\"` so identical immutable "
                    "artifacts progress through every deployment stage."
                ),
            )
        )

    # Stages validation & CDP04 / CDP06 checks
    raw_stages = data.get("stages")
    if raw_stages is not None:
        if not isinstance(raw_stages, list):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Field `stages` in {display_path} must be a JSON array.",
                "Define `stages` as an array of stage objects in pipeline.json.",
            )

        stage_entries: list[dict[str, Any]] = []
        stage_by_name: dict[str, dict[str, Any]] = {}
        deps_map: dict[str, list[str]] = {}
        kinds_map: dict[str, set[str]] = {}
        stage_names: list[str] = []

        for idx, item in enumerate(raw_stages):
            if not isinstance(item, dict):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Entry `stages[{idx}]` in {display_path} must be a JSON object.",
                    "Represent every stage in `stages` as a JSON object.",
                )
            raw_name = item.get("name")
            if not isinstance(raw_name, str) or not raw_name.strip():
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Entry `stages[{idx}]` in {display_path} lacks a non-empty string `name`.",
                    "Assign a unique non-empty `name` string to every pipeline stage.",
                )
            sname = raw_name.strip()
            if sname in stage_by_name:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP04",
                        wall="W2-Parity",
                        path=display_path,
                        message=f"Duplicate stage name {sname!r} in pipeline.json.",
                        instruction=(
                            f"Give every stage in `stages` a unique `name` "
                            f"(duplicate: {sname!r})."
                        ),
                    )
                )
                continue

            raw_deps = item.get("depends_on", item.get("needs", []))
            if isinstance(raw_deps, str):
                deps = [raw_deps.strip()] if raw_deps.strip() else []
            elif isinstance(raw_deps, list) and all(isinstance(d, str) for d in raw_deps):
                deps = [d.strip() for d in raw_deps if d.strip()]
            else:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Stage {sname!r} field `depends_on` must be a list of strings.",
                    "Set `depends_on` to a JSON array of upstream stage names.",
                )

            if "rebuilds_artifact" in item and not isinstance(
                item["rebuilds_artifact"], bool
            ):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Stage {sname!r} field `rebuilds_artifact` must be a boolean.",
                    "Set `rebuilds_artifact` to a boolean value.",
                )

            raw_kind = item.get("kind", "")
            if raw_kind is not None and not isinstance(raw_kind, str):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Stage {sname!r} field `kind` must be a string.",
                    "Set `kind` to `'build'`, `'test'`, or `'deploy'`.",
                )

            stage_entries.append(item)
            stage_by_name[sname] = item
            stage_names.append(sname)
            deps_map[sname] = deps
            kinds_map[sname] = _classify_node_kinds(sname, raw_kind or "")

            if item.get("rebuilds_artifact") is True:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP04",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"Stage {sname!r} sets `rebuilds_artifact: true`, "
                            "violating build-once-deploy-many."
                        ),
                        instruction=(
                            f"Remove artifact rebuilding from {sname!r} and "
                            "promote the immutable artifact built in the build stage."
                        ),
                    )
                )

            # Inspect optional stage commands for docker build inside deploy stage.
            if "deploy" in kinds_map[sname]:
                raw_cmds = item.get("commands", item.get("run"))
                cmd_texts: list[str] = []
                if isinstance(raw_cmds, str):
                    cmd_texts.append(raw_cmds)
                elif isinstance(raw_cmds, list):
                    cmd_texts.extend(c for c in raw_cmds if isinstance(c, str))
                for ctext in cmd_texts:
                    if DOCKER_BUILD_RE.search(ctext):
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="CDP04",
                                wall="W2-Parity",
                                path=display_path,
                                message=(
                                    f"Deploy stage {sname!r} rebuilds an artifact "
                                    "(`docker build`) instead of promoting once."
                                ),
                                instruction=(
                                    "Move image building to the build stage and "
                                    "deploy the verified artifact digest."
                                ),
                            )
                        )

        # Cycle detection across stages (cycle-safe DFS).
        for cycle in _detect_graph_cycles(stage_names, deps_map):
            chain = " -> ".join(cycle)
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDP04",
                    wall="W2-Parity",
                    path=display_path,
                    message=(
                        f"Pipeline stages contain a dependency cycle: {chain}."
                    ),
                    instruction=(
                        "Remove circular `depends_on` references so stages form "
                        "an acyclic build -> test -> deploy pipeline."
                    ),
                )
            )

        # Verify each deploy stage's transitive gates (CDP04) and rollout safety (CDP06).
        for sname in stage_names:
            stage = stage_by_name[sname]
            if "deploy" not in kinds_map[sname]:
                continue

            unknown = [d for d in deps_map[sname] if d not in stage_by_name]
            if unknown:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP04",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"Deploy stage {sname!r} depends on undefined "
                            f"stage(s): {', '.join(repr(u) for u in unknown)}."
                        ),
                        instruction=(
                            f"Update `depends_on` for {sname!r} to reference "
                            "valid build and automated test stages."
                        ),
                    )
                )

            ancestors = _transitive_ancestors(sname, deps_map)
            anc_kinds: set[str] = set()
            for anc in ancestors:
                if anc in kinds_map:
                    anc_kinds.update(kinds_map[anc])

            missing_gates: list[str] = []
            if "build" not in anc_kinds:
                missing_gates.append("build")
            if "test" not in anc_kinds:
                missing_gates.append("test/verify")
            if missing_gates:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDP04",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"Deploy stage {sname!r} lacks transitive dependency "
                            f"on {' and '.join(missing_gates)} stage(s)."
                        ),
                        instruction=(
                            f"Gate deploy stage {sname!r} behind build and "
                            "automated test stages via `depends_on`."
                        ),
                    )
                )

            # CDP06: deployment_strategy, health_check, rollback_enabled
            raw_strat = stage.get("deployment_strategy")
            if (
                not isinstance(raw_strat, str)
                or raw_strat.strip().lower() not in VALID_DEPLOY_STRATEGIES
            ):
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="CDP06",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"Deploy stage {sname!r} missing valid "
                            f"`deployment_strategy` (got {raw_strat!r}; expected "
                            "`blue_green`, `canary`, or `rolling`)."
                        ),
                        instruction=(
                            f"Declare `deployment_strategy` as `\"blue_green\"`, "
                            f"`\"canary\"`, or `\"rolling\"` on stage {sname!r}."
                        ),
                    )
                )

            raw_hc = stage.get("health_check")
            hc_valid = (
                isinstance(raw_hc, str) and bool(raw_hc.strip())
            ) or (
                isinstance(raw_hc, dict)
                and bool(raw_hc)
                and any(
                    isinstance(v, str) and bool(v.strip())
                    for v in raw_hc.values()
                )
            )
            if not hc_valid:
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="CDP06",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"Deploy stage {sname!r} is missing a non-empty "
                            "`health_check` verification endpoint or probe."
                        ),
                        instruction=(
                            f"Configure a non-empty `health_check` (e.g., "
                            f"`\"/healthz\"`) on deploy stage {sname!r}."
                        ),
                    )
                )

            if stage.get("rollback_enabled") is not True:
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="CDP06",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"Deploy stage {sname!r} does not enable automated "
                            "rollback (`rollback_enabled: true`)."
                        ),
                        instruction=(
                            f"Set `rollback_enabled: true` on deploy stage "
                            f"{sname!r} to guarantee rapid recovery on cut-over failure."
                        ),
                    )
                )

    # Embedded CD4ML block inside pipeline.json (CDP05)
    if "cd4ml" in data and data["cd4ml"] is not None:
        if not isinstance(data["cd4ml"], dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Field `cd4ml` in {display_path} must be a JSON object.",
                "Define `cd4ml` as a JSON object with code, dataset, checksum, and evaluation_gate.",
            )
        findings.extend(_audit_cd4ml_object(data["cd4ml"], display_path, prefix="cd4ml"))

    # Branching policy checks (CDP06 + exit-2 fail-closed numeric validation)
    if "branching_policy" in data and data["branching_policy"] is not None:
        bp = data["branching_policy"]
        if not isinstance(bp, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Field `branching_policy` in {display_path} must be a JSON object.",
                "Define `branching_policy` as a JSON object in pipeline.json.",
            )

        # Fail-closed validation of numeric/boolean branching policy fields.
        for num_field in ("max_branch_age_days", "integration_frequency_hours"):
            if num_field in bp:
                val = bp[num_field]
                if not _is_strict_number(val) or val <= 0:
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        (
                            f"Field `branching_policy.{num_field}` in "
                            f"{display_path} must be a positive number (got {val!r})."
                        ),
                        (
                            f"Set `branching_policy.{num_field}` to a positive "
                            "non-boolean number."
                        ),
                    )

        if "long_lived_feature_branches" in bp and not isinstance(
            bp["long_lived_feature_branches"], bool
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Field `branching_policy.long_lived_feature_branches` in "
                    f"{display_path} must be a boolean."
                ),
                "Set `long_lived_feature_branches` to `false` (or `true`).",
            )

        raw_model = bp.get("model")
        if isinstance(raw_model, str):
            norm_model = raw_model.strip().lower().replace("-", "").replace("_", "")
            if norm_model == "gitflow":
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="CDP06",
                        wall="W2-Parity",
                        path=display_path,
                        message=(
                            f"Branching policy declares `{raw_model}` model, "
                            "which encourages long-lived integration branches."
                        ),
                        instruction=(
                            "Adopt `trunk_based` (or `ship_show_ask`) "
                            "integration with daily merges to mainline."
                        ),
                    )
                )

        if bp.get("long_lived_feature_branches") is True:
            findings.append(
                Finding(
                    severity="WARNING",
                    code="CDP06",
                    wall="W2-Parity",
                    path=display_path,
                    message=(
                        "Branching policy permits `long_lived_feature_branches: true`, "
                        "creating merge debt and delayed feedback."
                    ),
                    instruction=(
                        "Set `long_lived_feature_branches: false` and isolate "
                        "work-in-progress via feature toggles or Keystone Interfaces."
                    ),
                )
            )

        if "max_branch_age_days" in bp and bp["max_branch_age_days"] > 3:
            findings.append(
                Finding(
                    severity="WARNING",
                    code="CDP06",
                    wall="W2-Parity",
                    path=display_path,
                    message=(
                        f"Branching policy `max_branch_age_days` is "
                        f"{bp['max_branch_age_days']} (exceeds 3-day CI ceiling)."
                    ),
                    instruction=(
                        "Lower `max_branch_age_days` to `<= 3` days to keep "
                        "branches short-lived and frequently integrated."
                    ),
                )
            )

        if (
            "integration_frequency_hours" in bp
            and bp["integration_frequency_hours"] > 24
        ):
            findings.append(
                Finding(
                    severity="WARNING",
                    code="CDP06",
                    wall="W2-Parity",
                    path=display_path,
                    message=(
                        f"Branching policy `integration_frequency_hours` is "
                        f"{bp['integration_frequency_hours']} (exceeds 24-hour "
                        "daily Continuous Integration ceiling)."
                    ),
                    instruction=(
                        "Lower `integration_frequency_hours` to `<= 24` hours "
                        "so every developer integrates to mainline at least daily."
                    ),
                )
            )

    return findings


# ---------------------------------------------------------------------------
# Report Rendering, CLI Parsing & Orchestration
# ---------------------------------------------------------------------------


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


KNOWN_CLI_FLAGS: frozenset[str] = frozenset({
    "-h",
    "--help",
    "--pipeline",
    "--ml-release",
    "--diff-only",
    "--base-ref",
    "--changed-files",
    "--strict",
    "--json",
})


def _prevalidate_base_ref_argv(raw_argv: Sequence[str]) -> None:
    """Rejects space-separated leading-dash `--base-ref <val>` before argparse."""
    as_json = "--json" in raw_argv
    idx = 0
    total = len(raw_argv)
    while idx < total:
        tok = raw_argv[idx]
        if tok == "--":
            break
        if tok == "--base-ref":
            if idx + 1 < total:
                val = raw_argv[idx + 1]
                if val.startswith("-") and val not in KNOWN_CLI_FLAGS:
                    code = _emit_fatal(
                        "INVALID_BASE_REF",
                        f"Invalid `--base-ref` value {val!r}.",
                        (
                            "Pass a valid git commit, tag, or branch name not "
                            "starting with `-` to --base-ref."
                        ),
                        as_json,
                    )
                    raise SystemExit(code)
            idx += 2
            continue
        idx += 1


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parses CLI options using the JSON-aware argument parser."""
    raw_argv = list(argv) if argv is not None else sys.argv[1:]
    _prevalidate_base_ref_argv(raw_argv)
    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Read-only pipeline and manifest gate for continuous delivery "
            "and reproducible pipelines (CDP01-CDP06)."
        ),
    )
    parser.add_argument(
        "path",
        help=(
            "Repository root, directory, or pipeline/Dockerfile/YAML/manifest "
            "file to audit."
        ),
    )
    parser.add_argument(
        "--pipeline",
        help=(
            "Optional path to pipeline.json (auto-discovered at "
            "<path>/pipeline.json when omitted)."
        ),
    )
    parser.add_argument(
        "--ml-release",
        dest="ml_release",
        help=(
            "Optional path to ml_release.json (auto-discovered at "
            "<path>/ml_release.json when omitted)."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope Dockerfile, CI YAML, dependency, and shell checks to "
            "changed files/lines while keeping pipeline.json and "
            "ml_release.json checks manifest-wide."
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
        help="Promote WARNING findings (CDP06) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(raw_argv)


def _finding_sort_key(finding: Finding) -> tuple[str, int, str, str]:
    """Deterministic sort key: (file_path, span_start or 0, code, message)."""
    file_part = finding.path.split(":", 1)[0]
    return (file_part, finding.span_start or 0, finding.code, finding.message)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits the target path against all CDP01-CDP06 rules.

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
        RecursionError: If deeply nested JSON or TOML input exceeds the parser
            recursion limit.
    """
    _validate_base_ref_arg(args.base_ref)

    target_raw = pathlib.Path(args.path)
    if not target_raw.exists():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing repository root, directory, or pipeline file.",
        )
    target = target_raw.resolve()
    if not (target.is_dir() or target.is_file()):
        raise FatalCliError(
            "INVALID_PATH",
            f"Target path is neither a regular file nor a directory: {args.path}",
            f"Pass a regular file or directory path to {TOOL_NAME}.",
        )

    audited_root = target if target.is_dir() else target.parent
    lexical_root = (
        target_raw if target_raw.is_dir() else target_raw.parent
    )

    # Resolve explicit or auto-discovered pipeline.json and ml_release.json.
    pipeline_path: pathlib.Path | None = None
    pipeline_disp = ""
    ml_path: pathlib.Path | None = None
    ml_disp = ""

    if args.pipeline is not None:
        cand = _resolve_cli_secondary_path(
            args.pipeline, (lexical_root, audited_root)
        )
        pipeline_path = _check_symlink_escape(
            cand, audited_root, "--pipeline", lexical_root=lexical_root
        )
        pipeline_disp = _display_path_for(pipeline_path, target)
    elif target.is_dir():
        auto_p = target / DEFAULT_PIPELINE_NAME
        if auto_p.exists() or auto_p.is_symlink():
            pipeline_path = _check_symlink_escape(
                auto_p, audited_root, DEFAULT_PIPELINE_NAME, lexical_root=lexical_root
            )
            pipeline_disp = DEFAULT_PIPELINE_NAME
    elif target.is_file() and target.name == DEFAULT_PIPELINE_NAME:
        pipeline_path = target
        pipeline_disp = target.name

    if args.ml_release is not None:
        cand = _resolve_cli_secondary_path(
            args.ml_release, (lexical_root, audited_root)
        )
        ml_path = _check_symlink_escape(
            cand, audited_root, "--ml-release", lexical_root=lexical_root
        )
        ml_disp = _display_path_for(ml_path, target)
    elif target.is_dir():
        auto_ml = target / DEFAULT_ML_RELEASE_NAME
        if auto_ml.exists() or auto_ml.is_symlink():
            ml_path = _check_symlink_escape(
                auto_ml, audited_root, DEFAULT_ML_RELEASE_NAME, lexical_root=lexical_root
            )
            ml_disp = DEFAULT_ML_RELEASE_NAME
    elif target.is_file() and target.name == DEFAULT_ML_RELEASE_NAME:
        ml_path = target
        ml_disp = target.name

    # If target is a single JSON file not named pipeline.json/ml_release.json,
    # load it strictly and classify by schema keys.
    single_json_data: dict[str, Any] | None = None
    if (
        target.is_file()
        and target.suffix.lower() == ".json"
        and pipeline_path != target
        and ml_path != target
    ):
        single_json_data = _load_json_object(target, target.name, "JSON manifest")
        if any(
            k in single_json_data
            for k in ("model_name", "code_commit", "model_checksum", "evaluation_gate")
        ):
            ml_path = target
            ml_disp = target.name
        else:
            pipeline_path = target
            pipeline_disp = target.name

    # Load JSON manifests early (fail-closed exit 2 on invalid JSON/schema).
    pipeline_data: dict[str, Any] | None = None
    if pipeline_path is not None:
        pipeline_data = (
            single_json_data
            if single_json_data is not None and pipeline_path == target
            else _load_json_object(pipeline_path, pipeline_disp, "Pipeline manifest")
        )

    ml_data: dict[str, Any] | None = None
    if ml_path is not None:
        ml_data = (
            single_json_data
            if single_json_data is not None and ml_path == target
            else _load_json_object(ml_path, ml_disp, "CD4ML release manifest")
        )

    # Collect diff map if --diff-only or --changed-files is active.
    audited_roots: list[pathlib.Path] = [target]
    diff_active = bool(args.diff_only or args.changed_files is not None)
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_files: set[str] = set()
    all_findings: list[Finding] = []

    # 1. Manifest-wide checks (remain active under --diff-only).
    if pipeline_data is not None:
        checked_files.add(pipeline_disp)
        all_findings.extend(_audit_pipeline_manifest(pipeline_data, pipeline_disp))

    if ml_data is not None:
        checked_files.add(ml_disp)
        all_findings.extend(_audit_cd4ml_object(ml_data, ml_disp))

    # 2. Scanned file checks (scoped to changed files & line spans under --diff-only).
    discovered = _discover_targets(target)

    def _run_scoped(
        files: Sequence[pathlib.Path],
        auditor: Any,
    ) -> None:
        for fp in files:
            if diff_map is not None and fp not in diff_map:
                continue
            rel = _display_path_for(fp, target)
            checked_files.add(rel)
            file_findings: list[Finding] = auditor(fp, rel)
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

    _run_scoped(discovered.dockerfiles, _audit_dockerfile)
    _run_scoped(discovered.ci_yamls, _audit_ci_yaml_file)
    _run_scoped(discovered.requirements_files, _audit_requirements_file)
    _run_scoped(
        discovered.pyproject_files,
        lambda fp, rel: _audit_pyproject_toml(fp, rel, audited_root),
    )
    _run_scoped(discovered.deploy_scripts, _audit_shell_script)

    # Promote WARNING findings to ERROR when --strict is enabled.
    final_findings: list[Finding] = []
    for f in all_findings:
        if args.strict and f.severity == "WARNING":
            final_findings.append(dataclasses.replace(f, severity="ERROR"))
        else:
            final_findings.append(f)

    final_findings.sort(key=_finding_sort_key)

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
        return _emit_fatal(err.code, err.message, err.instruction, args.as_json)
    except RecursionError as err:
        return _emit_fatal(
            "PARSE_LIMIT_EXCEEDED",
            f"Input exceeded maximum nesting depth during analysis: {err}",
            "Simplify deeply nested pipeline or manifest structures and retry.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
