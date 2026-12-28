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
"""Audits orchestration manifests and Python modules against working-memory rules.

Inspects orchestration DAG manifests (`orchestration.json`) and Python
orchestrator modules against six structural and working-memory rules
(`ORC01`-`ORC06`):

  - ORC01: Overlapping concurrent `write_scopes` or concurrent
    `repo_wide_git_ops`.
  - ORC02: Missing or non-positive worker or dispatch execution budgets.
  - ORC03: Unbounded fan-out, invalid or cyclic DAG waves, or unguarded
    recursion.
  - ORC04: Raw transcript or stdout polling, or uncompacted dumps into parent
    state.
  - ORC05: Missing handoff schema or artifact contract, or missing summary size
    cap.
  - ORC06: Inline bulk repository file ingestion inside orchestrator loops.

Typical usage:

    python3 -B scripts/check_orchestration_budget.py --repo . --strict --json
    python3 -B scripts/check_orchestration_budget.py --repo . --diff-only --strict
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import ast
from collections import deque
from collections.abc import Iterable, Sequence
import dataclasses
import json
import math
import os
from pathlib import Path
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "check_orchestration_budget"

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

DISPATCH_CALL_NAMES: frozenset[str] = frozenset({
    "invoke_subagent",
    "spawn_worker",
    "run_subagent",
    "delegate_task",
    "dispatch_agent",
    "launch_worker",
})

BUDGET_OBJ_KWARGS: frozenset[str] = frozenset({"budget", "config"})
TIMEOUT_KWARGS: frozenset[str] = frozenset({"timeout", "timeout_seconds"})
CAP_KWARGS: frozenset[str] = frozenset({"max_turns", "max_tokens"})
ALL_BUDGET_KWARGS: frozenset[str] = (
    BUDGET_OBJ_KWARGS | TIMEOUT_KWARGS | CAP_KWARGS
)

BANNED_RETURN_MODES: frozenset[str] = frozenset({
    "raw_transcript",
    "full_log",
    "raw_stdout",
    "jsonl_transcript",
})

ORCH_ROLE_KEYWORDS: tuple[str, ...] = (
    "orchestrat",
    "coordinator",
    "supervisor",
    "planner",
)

ORCH_STATE_KEYWORDS: tuple[str, ...] = (
    "messages",
    "history",
    "prompt",
    "context",
    "state",
)

ORC06_SINK_KEYWORDS: tuple[str, ...] = (
    "prompt",
    "context",
    "messages",
    "corpus",
)

RAW_SOURCE_TOKENS: frozenset[str] = frozenset({
    "transcript",
    "raw_output",
    "stdout",
    "stderr",
    "full_log",
    "jsonl",
    "raw_transcript",
    "raw_stdout",
    "jsonl_transcript",
    "full_transcript",
})

METADATA_SAFE_SUFFIXES: tuple[str, ...] = (
    "_path",
    "_file",
    "_url",
    "_uri",
    "_id",
    "_ref",
    "_pointer",
    "_summary",
    "_len",
    "_length",
    "_bytes",
    "_size",
    "_count",
    "_hash",
    "_digest",
)

SCALAR_INSPECTION_BUILTINS: frozenset[str] = frozenset({
    "len",
    "bool",
    "type",
    "isinstance",
    "hash",
})

COMPACTOR_PREFIXES: tuple[str, ...] = (
    "summarize",
    "compact",
    "truncate",
)

COMPACTOR_EXACT_NAMES: frozenset[str] = frozenset({
    "extract_handoff",
    "parse_handoff",
})

CONCURRENCY_BOUND_TOKENS: frozenset[str] = frozenset({
    "semaphore",
    "boundedsemaphore",
    "sem",
    "limit",
    "limiter",
    "limited",
    "batch",
    "batches",
    "batched",
    "chunk",
    "chunks",
    "chunked",
    "concurrency",
    "capped",
    "bounded",
    "window",
})

UNBOUNDED_NEGATIVE_TOKENS: frozenset[str] = frozenset({
    "unlimited",
    "unbounded",
    "nolimit",
})

EXECUTOR_POOL_CLASSES: frozenset[str] = frozenset({
    "threadpoolexecutor",
    "processpoolexecutor",
})

SEMAPHORE_CLASSES: frozenset[str] = frozenset({
    "semaphore",
    "boundedsemaphore",
})

NON_WRAPPER_STDLIB_ROOTS: frozenset[str] = frozenset({
    "subprocess",
    "asyncio",
    "os",
    "sys",
    "re",
    "json",
    "pathlib",
    "logging",
    "unittest",
    "pytest",
    "shutil",
    "threading",
    "multiprocessing",
    "concurrent",
    "functools",
    "itertools",
})

CONCURRENCY_CALL_KWARGS: frozenset[str] = frozenset({
    "max_workers",
    "max_parallel",
    "concurrency",
    "semaphore",
    "limit",
    "batch_size",
})

_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")

STATE_MUTATING_METHODS: frozenset[str] = frozenset({
    "append",
    "extend",
    "insert",
    "update",
    "setdefault",
})

BULK_TRAVERSAL_TARGETS: frozenset[str] = frozenset({
    "os.walk",
    "os.listdir",
    "glob.glob",
    "glob.iglob",
})

BULK_TRAVERSAL_METHODS: frozenset[str] = frozenset({"rglob", "glob"})

CONTENT_READ_METHODS: frozenset[str] = frozenset({
    "read_text",
    "read_bytes",
    "open",
})

_DIFF_FILE_RE = re.compile(r"^\+\+\+ b/(.+?)\t?$")
_DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_RENAME_TO_PREFIX = "rename to "
_MULTI_STAR_RE = re.compile(r"\*+")

TRY_NODES: tuple[type[ast.stmt], ...] = (
    (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
)


class OrchestrationUsageError(Exception):
    """Represents a structured CLI, manifest, git, or parse error with exit code 2.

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
    """Represents a single deterministic orchestration finding with remediation guidance.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `ORC01` through `ORC06`.
        wall: The orchestration boundary category associated with the rule.
        path: The repo-relative file path and optional line location.
        message: The description of the detected orchestration violation.
        instruction: The actionable remediation guidance for the finding.
        span_start: The 1-based starting line number of the affected span.
        span_end: The 1-based ending line number of the affected span.
    """

    severity: str
    code: str
    wall: str
    path: str
    message: str
    instruction: str
    span_start: int = 1
    span_end: int = 1

    def to_dict(self) -> dict[str, str]:
        """Converts the finding into the shared CLI JSON report dictionary.

        Returns:
            A dictionary containing the public report fields (`severity`,
            `code`, `wall`, `path`, `message`, and `instruction`).
        """
        return {
            "severity": self.severity,
            "code": self.code,
            "wall": self.wall,
            "path": self.path,
            "message": self.message,
            "instruction": self.instruction,
        }


def _make_finding(
    severity: str,
    code: str,
    wall: str,
    path: str,
    message: str,
    instruction: str,
    *,
    strict: bool,
    span_start: int = 1,
    span_end: int | None = None,
) -> Finding:
    """Builds a Finding promoting WARNING to ERROR when `--strict` is active."""
    eff_sev = "ERROR" if (strict and severity == "WARNING") else severity
    hi = span_end if (span_end is not None and span_end >= span_start) else span_start
    return Finding(
        severity=eff_sev,
        code=code,
        wall=wall,
        path=path,
        message=message,
        instruction=instruction,
        span_start=span_start,
        span_end=hi,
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
        self,
        *args: Any,
        raw_argv: Sequence[str] = (),
        **kwargs: Any,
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
    """Returns True when `rel_posix_path` matches any glob in `patterns`."""
    norm_path = _normalize_posix(rel_posix_path)
    return any(bool(_compile_glob(pat).match(norm_path)) for pat in patterns)


_SLASH_ORD = ord("/")
_CharClass = tuple[bool, tuple[tuple[int, int], ...]]
_SLASH_CLASS: _CharClass = (False, ((_SLASH_ORD, _SLASH_ORD),))
_NON_SLASH_CLASS: _CharClass = (True, ((_SLASH_ORD, _SLASH_ORD),))
_ANY_CHAR_CLASS: _CharClass = (True, ())


def _merge_intervals(
    intervals: Sequence[tuple[int, int]],
) -> tuple[tuple[int, int], ...]:
    """Sorts and merges overlapping or adjacent inclusive code-point intervals."""
    if not intervals:
        return ()
    ordered = sorted(intervals)
    merged: list[list[int]] = [[ordered[0][0], ordered[0][1]]]
    for lo, hi in ordered[1:]:
        if lo <= merged[-1][1] + 1:
            if hi > merged[-1][1]:
                merged[-1][1] = hi
        else:
            merged.append([lo, hi])
    return tuple((pair[0], pair[1]) for pair in merged)


def _subtract_codepoint(
    intervals: Sequence[tuple[int, int]],
    codepoint: int,
) -> tuple[tuple[int, int], ...]:
    """Removes a single code point from merged inclusive intervals."""
    out: list[tuple[int, int]] = []
    for lo, hi in intervals:
        if codepoint < lo or codepoint > hi:
            out.append((lo, hi))
        else:
            if lo < codepoint:
                out.append((lo, codepoint - 1))
            if codepoint < hi:
                out.append((codepoint + 1, hi))
    return tuple(out)


def _char_classes_overlap(c1: _CharClass, c2: _CharClass) -> bool:
    """Returns True iff a common code point satisfies both character classes."""
    neg1, iv1 = c1
    neg2, iv2 = c2
    if not neg1 and not neg2:
        i = 0
        j = 0
        while i < len(iv1) and j < len(iv2):
            a0, a1 = iv1[i]
            b0, b1 = iv2[j]
            if max(a0, b0) <= min(a1, b1):
                return True
            if a1 < b1:
                i += 1
            else:
                j += 1
        return False
    if not neg1 and neg2:
        return any(
            not any(b0 <= a0 and a1 <= b1 for b0, b1 in iv2)
            for a0, a1 in iv1
        )
    if neg1 and not neg2:
        return any(
            not any(a0 <= b0 and b1 <= a1 for a0, a1 in iv1)
            for b0, b1 in iv2
        )
    combined = _merge_intervals((*iv1, *iv2))
    return not (
        len(combined) == 1
        and combined[0][0] <= 1
        and combined[0][1] >= 0x10FFFF
    )


def _parse_bracket_class(
    pattern: str,
    start_idx: int,
) -> tuple[_CharClass, int] | None:
    """Parses a POSIX `[...]` character class (never matching `/`), or None if unclosed."""
    length = len(pattern)
    idx = start_idx + 1
    if idx >= length:
        return None
    negated = False
    if pattern[idx] in ("!", "^"):
        negated = True
        idx += 1

    raw_intervals: list[tuple[int, int]] = []
    first = True
    while idx < length:
        ch = pattern[idx]
        if ch == "]" and not first:
            merged = _merge_intervals(raw_intervals)
            if negated:
                excluded = _merge_intervals((*merged, (_SLASH_ORD, _SLASH_ORD)))
                return (True, excluded), idx + 1
            included = _subtract_codepoint(merged, _SLASH_ORD)
            return (False, included), idx + 1
        first = False
        if (
            idx + 2 < length
            and pattern[idx + 1] == "-"
            and pattern[idx + 2] != "]"
        ):
            lo = ord(ch)
            hi = ord(pattern[idx + 2])
            if lo <= hi:
                raw_intervals.append((lo, hi))
            idx += 3
        else:
            code = ord(ch)
            raw_intervals.append((code, code))
            idx += 1
    return None


def _normalize_glob_pattern(pattern: str) -> str:
    """Normalizes POSIX glob separators, `.`/`..` segments, and trailing slashes."""
    raw = pattern.strip().replace("\\", "/")
    if not raw:
        return ""
    trailing_slash = raw.endswith("/")
    stripped = raw.lstrip("/")
    if not stripped:
        return "**"
    raw_parts = [part for part in stripped.split("/") if part]
    parts: list[str] = []
    for seg in raw_parts:
        if seg == ".":
            continue
        if seg == "..":
            if parts and parts[-1] not in ("..", "**"):
                parts.pop()
            elif not parts or parts[-1] == "..":
                parts.append("..")
            continue
        if len(seg) >= 2 and set(seg) == {"*"}:
            seg = "**"
        if seg == "**" and parts and parts[-1] == "**":
            continue
        parts.append(seg)

    if not parts:
        return "**" if (raw in (".", "./") or trailing_slash) else ""
    if trailing_slash and parts[-1] != "**":
        parts.append("**")
    return "/".join(parts)


def _build_glob_nfa(
    norm_pat: str,
) -> tuple[int, int, list[list[int]], list[list[tuple[_CharClass, int]]]]:
    """Compiles a normalized POSIX glob into a compact character-class NFA."""
    eps: list[list[int]] = []
    trans: list[list[tuple[_CharClass, int]]] = []

    def _new_state() -> int:
        sid = len(eps)
        eps.append([])
        trans.append([])
        return sid

    start = _new_state()
    if norm_pat == "**":
        trans[start].append((_ANY_CHAR_CLASS, start))
        return start, start, eps, trans

    cur = start
    idx = 0
    length = len(norm_pat)
    while idx < length:
        if norm_pat[idx : idx + 4] == "/**/":
            after_slash = _new_state()
            trans[cur].append((_SLASH_CLASS, after_slash))
            seg_mid = _new_state()
            trans[after_slash].append((_NON_SLASH_CLASS, seg_mid))
            trans[seg_mid].append((_NON_SLASH_CLASS, seg_mid))
            trans[seg_mid].append((_SLASH_CLASS, after_slash))
            cur = after_slash
            idx += 4
        elif norm_pat[idx : idx + 3] == "/**" and idx + 3 == length:
            s_slash = _new_state()
            s_seg = _new_state()
            trans[cur].append((_SLASH_CLASS, s_slash))
            trans[s_slash].append((_NON_SLASH_CLASS, s_seg))
            trans[s_seg].append((_NON_SLASH_CLASS, s_seg))
            eps[s_seg].append(cur)
            idx += 3
        elif idx == 0 and norm_pat[idx : idx + 3] == "**/":
            seg_mid = _new_state()
            trans[cur].append((_NON_SLASH_CLASS, seg_mid))
            trans[seg_mid].append((_NON_SLASH_CLASS, seg_mid))
            trans[seg_mid].append((_SLASH_CLASS, cur))
            idx += 3
        elif norm_pat[idx : idx + 2] == "**":
            while idx < length and norm_pat[idx] == "*":
                idx += 1
            trans[cur].append((_ANY_CHAR_CLASS, cur))
        elif norm_pat[idx] == "*":
            trans[cur].append((_NON_SLASH_CLASS, cur))
            idx += 1
        elif norm_pat[idx] == "?":
            nxt = _new_state()
            trans[cur].append((_NON_SLASH_CLASS, nxt))
            cur = nxt
            idx += 1
        elif norm_pat[idx] == "[":
            parsed = _parse_bracket_class(norm_pat, idx)
            if parsed is not None:
                cclass, next_idx = parsed
                nxt = _new_state()
                trans[cur].append((cclass, nxt))
                cur = nxt
                idx = next_idx
            else:
                nxt = _new_state()
                code = ord("[")
                trans[cur].append(((False, ((code, code),)), nxt))
                cur = nxt
                idx += 1
        else:
            nxt = _new_state()
            code = ord(norm_pat[idx])
            trans[cur].append(((False, ((code, code),)), nxt))
            cur = nxt
            idx += 1
    return start, cur, eps, trans


def _compute_eps_closures(eps: Sequence[Sequence[int]]) -> list[frozenset[int]]:
    """Iteratively computes epsilon-closures for every NFA state."""
    closures: list[frozenset[int]] = []
    for state in range(len(eps)):
        seen: set[int] = {state}
        stack: list[int] = [state]
        while stack:
            cur = stack.pop()
            for nxt in eps[cur]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        closures.append(frozenset(seen))
    return closures


def _globs_overlap(pat_a: str, pat_b: str) -> bool:
    """Iterative product-NFA intersection over normalized POSIX globs."""
    norm_a = _normalize_glob_pattern(pat_a)
    norm_b = _normalize_glob_pattern(pat_b)
    if not norm_a or not norm_b:
        return False

    s1, acc1, eps1, trans1 = _build_glob_nfa(norm_a)
    s2, acc2, eps2, trans2 = _build_glob_nfa(norm_b)
    clos1 = _compute_eps_closures(eps1)
    clos2 = _compute_eps_closures(eps2)

    visited: set[tuple[int, int]] = set()
    queue: deque[tuple[int, int]] = deque()
    for u in clos1[s1]:
        for v in clos2[s2]:
            pair = (u, v)
            if u == acc1 and v == acc2:
                return True
            if pair not in visited:
                visited.add(pair)
                queue.append(pair)

    while queue:
        u, v = queue.popleft()
        for c1, u_next in trans1[u]:
            for c2, v_next in trans2[v]:
                if not _char_classes_overlap(c1, c2):
                    continue
                for u2 in clos1[u_next]:
                    for v2 in clos2[v_next]:
                        if u2 == acc1 and v2 == acc2:
                            return True
                        nxt_pair = (u2, v2)
                        if nxt_pair not in visited:
                            visited.add(nxt_pair)
                            queue.append(nxt_pair)
    return False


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
        text = file_path.read_text(encoding="utf-8", errors="replace")
        line_count = len(text.splitlines())
    except OSError:
        return {1}
    return set(range(1, max(1, line_count) + 1))


def _resolve_git_root(repo: Path) -> Path:
    """Verifies `repo` is inside a git work tree and returns its root path."""
    inside = _run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        raise OrchestrationUsageError(
            "NOT_A_GIT_REPO",
            "`--diff-only` requires a git working tree.",
            "Run inside a git repository or pass `--changed-files <csv>` explicitly.",
        )
    top_proc = _run_git(repo, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0:
        raise OrchestrationUsageError(
            "GIT_TOPLEVEL_ERROR",
            "Failed to resolve git repository root.",
            "Verify git repository integrity or pass `--changed-files <csv>`.",
        )
    return Path(top_proc.stdout.strip()).resolve()


def _fetch_git_diff_outputs(repo: Path, base_ref: str) -> list[str]:
    """Returns unified=0 git diff texts (with rename detection), handling 0-commit repos."""
    ref_check = _run_git(repo, ["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"])
    if ref_check.returncode == 0:
        proc = _run_git(
            repo,
            ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0", base_ref],
        )
        if proc.returncode != 0:
            raise OrchestrationUsageError(
                "GIT_DIFF_FAILED",
                proc.stderr.strip() or f"git diff against {base_ref!r} failed.",
                "Verify `--base-ref` points to a valid commit or ref.",
            )
        return [proc.stdout]

    if base_ref != "HEAD":
        raise OrchestrationUsageError(
            "INVALID_BASE_REF",
            f"Git base ref {base_ref!r} does not exist.",
            "Pass an existing git ref to `--base-ref` (e.g., `HEAD` or `main`).",
        )

    has_commits = _run_git(repo, ["rev-list", "-n", "1", "--all"])
    if has_commits.returncode == 0 and has_commits.stdout.strip():
        raise OrchestrationUsageError(
            "INVALID_BASE_REF",
            "Git ref `HEAD` does not resolve to a valid commit.",
            "Pass an existing git ref to `--base-ref` or repair `HEAD`.",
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
    """Maps a git-root-relative path to a repo-relative POSIX path without symlink escape."""
    raw_path = git_root / git_rel_str
    try:
        full_path = raw_path.resolve(strict=True)
    except OSError:
        return None
    if not full_path.is_file():
        return None
    if not full_path.is_relative_to(repo_resolved):
        return None
    return full_path.relative_to(repo_resolved).as_posix(), full_path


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
        raise OrchestrationUsageError(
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
        raise OrchestrationUsageError(
            "INVALID_CHANGED_FILES",
            "`--changed-files` must specify at least one non-empty file path.",
            "Provide one or more comma-separated repo-relative paths, or omit `--changed-files`.",
        )

    repo_resolved = repo.resolve()
    result: dict[str, set[int]] = {}
    for token in tokens:
        candidate = Path(token)
        raw_path = candidate if candidate.is_absolute() else (repo_resolved / candidate)
        try:
            full_path = raw_path.resolve(strict=True)
        except OSError as err:
            raise OrchestrationUsageError(
                "CHANGED_FILE_NOT_FOUND",
                f"Changed file {token!r} does not exist under target repository.",
                "Verify every path passed to `--changed-files` exists and is readable.",
            ) from err
        if not full_path.is_relative_to(repo_resolved):
            raise OrchestrationUsageError(
                "CHANGED_FILE_OUTSIDE_REPO",
                f"Changed file {token!r} resolves outside `--repo`.",
                "Provide repo-relative file paths strictly inside `--repo` to `--changed-files`.",
            )
        if not full_path.is_file():
            raise OrchestrationUsageError(
                "CHANGED_FILE_NOT_A_FILE",
                f"Changed path {token!r} is not a regular file.",
                "Pass file paths rather than directory paths to `--changed-files`.",
            )
        rel_repo = full_path.relative_to(repo_resolved).as_posix()
        result[rel_repo] = _all_line_numbers(full_path)
    return result


def _reject_nonfinite_json(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (`NaN`, `Infinity`, `-Infinity`)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _resolve_manifest_path(repo: Path, explicit_manifest: str | None) -> Path | None:
    """Resolves explicit or auto-discovered `<repo>/orchestration.json`."""
    if explicit_manifest is None:
        default_path = repo / "orchestration.json"
        if not default_path.exists():
            return None
        try:
            resolved_default = default_path.resolve(strict=True)
        except OSError:
            return None
        if not resolved_default.is_relative_to(repo.resolve()) or not resolved_default.is_file():
            raise OrchestrationUsageError(
                "MANIFEST_UNREADABLE",
                "Auto-discovered `orchestration.json` escapes repository or is not a file.",
                "Replace `orchestration.json` with a readable in-repo JSON file.",
            )
        return resolved_default

    mpath = Path(explicit_manifest)
    if mpath.is_absolute():
        candidate = mpath
    else:
        repo_candidate = repo / mpath
        if repo_candidate.is_file():
            candidate = repo_candidate
        elif mpath.is_file():
            candidate = mpath
        else:
            candidate = repo_candidate

    try:
        resolved = candidate.resolve(strict=True)
    except OSError as err:
        raise OrchestrationUsageError(
            "MANIFEST_NOT_FOUND",
            f"Orchestration manifest not found: {explicit_manifest}",
            "Create `orchestration.json` or pass an existing file path to `--manifest`.",
        ) from err

    if not resolved.is_file():
        raise OrchestrationUsageError(
            "MANIFEST_NOT_FOUND",
            f"Orchestration manifest path is not a file: {explicit_manifest}",
            "Pass a JSON file path (not a directory) to `--manifest`.",
        )
    return resolved


def _validate_worker_container_types(worker: dict[str, Any], idx: int) -> None:
    """Validates structural container/flag types on a single worker object."""
    for str_key in ("id", "parallel_group", "return_mode", "handoff_artifact"):
        if str_key in worker and worker[str_key] is not None:
            if not isinstance(worker[str_key], str):
                raise OrchestrationUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`workers[{idx}].{str_key}` must be a string.",
                    f"Fix `{str_key}` in `orchestration.json` to be a JSON string.",
                )

    for bool_key in ("read_only", "repo_wide_git_ops", "poll_full_transcript"):
        if bool_key in worker and not isinstance(worker[bool_key], bool):
            raise OrchestrationUsageError(
                "MANIFEST_INVALID_SCHEMA",
                f"`workers[{idx}].{bool_key}` must be a JSON boolean.",
                f"Set `{bool_key}` to `true` or `false` in `orchestration.json`.",
            )

    if "wave" in worker and worker["wave"] is not None:
        if not _is_strict_int(worker["wave"]):
            raise OrchestrationUsageError(
                "MANIFEST_INVALID_SCHEMA",
                f"`workers[{idx}].wave` must be an integer.",
                "Set `wave` to a plain integer (e.g., `0`, `1`) in `orchestration.json`.",
            )

    for list_key in ("write_scopes", "depends_on"):
        if list_key in worker:
            val = worker[list_key]
            if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                raise OrchestrationUsageError(
                    "MANIFEST_INVALID_SCHEMA",
                    f"`workers[{idx}].{list_key}` must be a JSON array of strings.",
                    f"Set `{list_key}` to an array of strings in `orchestration.json`.",
                )

    if "handoff_schema" in worker and worker["handoff_schema"] is not None:
        if not isinstance(worker["handoff_schema"], dict):
            raise OrchestrationUsageError(
                "MANIFEST_INVALID_SCHEMA",
                f"`workers[{idx}].handoff_schema` must be a JSON object.",
                "Set `handoff_schema` to a JSON object with `required` and a summary cap.",
            )


def _validate_manifest_schema(data: dict[str, Any]) -> None:
    """Validates top-level and worker structural container types (exit 2 on corruption)."""
    if "workers" in data:
        workers = data["workers"]
        if not isinstance(workers, list) or not all(isinstance(w, dict) for w in workers):
            raise OrchestrationUsageError(
                "MANIFEST_INVALID_SCHEMA",
                "`workers` must be a JSON array of worker objects.",
                "Define `workers` as a JSON list of objects in `orchestration.json`.",
            )
        for idx, worker in enumerate(workers):
            _validate_worker_container_types(worker, idx)

    if "exempt_paths" in data:
        exempt = data["exempt_paths"]
        if not isinstance(exempt, list) or not all(isinstance(x, str) for x in exempt):
            raise OrchestrationUsageError(
                "MANIFEST_INVALID_SCHEMA",
                "`exempt_paths` must be a JSON array of glob strings.",
                "Set `exempt_paths` to a list of repo-relative path globs.",
            )


def _load_manifest(
    repo: Path,
    explicit_manifest: str | None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Loads explicit or auto-discovered `orchestration.json` with strict validation."""
    resolved = _resolve_manifest_path(repo, explicit_manifest)
    if resolved is None:
        return None, None

    try:
        raw_text = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise OrchestrationUsageError(
            "MANIFEST_UNREADABLE",
            f"Unable to read orchestration manifest: {err}",
            "Ensure the orchestration manifest is readable UTF-8 JSON.",
        ) from err

    try:
        data = json.loads(raw_text, parse_constant=_reject_nonfinite_json)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise OrchestrationUsageError(
            "MANIFEST_INVALID_JSON",
            f"Malformed JSON in orchestration manifest: {err}",
            "Fix JSON syntax errors or non-standard constants in `orchestration.json`.",
        ) from err

    if not isinstance(data, dict):
        raise OrchestrationUsageError(
            "MANIFEST_INVALID_SCHEMA",
            "Orchestration manifest root must be a JSON object.",
            "Wrap orchestration settings inside a top-level JSON object `{...}`.",
        )

    _validate_manifest_schema(data)
    try:
        rel_display = resolved.relative_to(repo.resolve()).as_posix()
    except ValueError:
        rel_display = resolved.name
    return data, rel_display


def _worker_id(worker: dict[str, Any], idx: int) -> str:
    """Returns canonical display ID for a worker manifest entry."""
    raw = worker.get("id")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return f"workers[{idx}]"


def _worker_wave(worker: dict[str, Any]) -> int:
    """Returns integer execution wave (defaults to 0 when omitted or None)."""
    raw = worker.get("wave")
    return int(raw) if _is_strict_int(raw) else 0


def _compute_ancestors(
    worker_ids: Sequence[str],
    deps_map: dict[str, set[str]],
) -> dict[str, set[str]]:
    """Iteratively computes transitive `depends_on` ancestors for every worker."""
    ancestors: dict[str, set[str]] = {}
    for wid in worker_ids:
        visited: set[str] = set()
        stack: list[str] = list(deps_map.get(wid, ()))
        while stack:
            cur = stack.pop()
            if cur in visited or cur not in deps_map:
                continue
            visited.add(cur)
            stack.extend(deps_map.get(cur, ()))
        ancestors[wid] = visited
    return ancestors


def _workers_are_concurrent(
    wid_a: str,
    wid_b: str,
    waves: dict[str, int],
    ancestors: dict[str, set[str]],
) -> bool:
    """Returns True when two distinct workers can run concurrently."""
    if wid_a == wid_b:
        return False
    if waves[wid_a] != waves[wid_b]:
        return False
    a_before_b = wid_a in ancestors.get(wid_b, ())
    b_before_a = wid_b in ancestors.get(wid_a, ())
    if a_before_b != b_before_a:
        return False
    return True


def _check_manifest_orc01(
    workers: Sequence[dict[str, Any]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Checks ORC01: overlapping concurrent `write_scopes` and `repo_wide_git_ops`."""
    findings: list[Finding] = []
    entries: list[tuple[str, dict[str, Any]]] = [
        (_worker_id(w, idx), w) for idx, w in enumerate(workers)
    ]
    all_ids = [wid for wid, _ in entries]
    id_set = set(all_ids)
    waves = {wid: _worker_wave(w) for wid, w in entries}
    deps_map: dict[str, set[str]] = {}
    for wid, w in entries:
        deps_map[wid] = {
            dep.strip()
            for dep in w.get("depends_on", [])
            if dep.strip() in id_set
        }
    ancestors = _compute_ancestors(all_ids, deps_map)

    for idx_a in range(len(entries)):
        wid_a, w_a = entries[idx_a]
        read_only_a = bool(w_a.get("read_only", False))
        scopes_a = [s for s in w_a.get("write_scopes", []) if s.strip()]
        for idx_b in range(idx_a + 1, len(entries)):
            wid_b, w_b = entries[idx_b]
            if not _workers_are_concurrent(wid_a, wid_b, waves, ancestors):
                continue
            read_only_b = bool(w_b.get("read_only", False))
            scopes_b = [s for s in w_b.get("write_scopes", []) if s.strip()]
            if read_only_a or read_only_b or not scopes_a or not scopes_b:
                continue
            overlaps = [
                (ga, gb)
                for ga in scopes_a
                for gb in scopes_b
                if _globs_overlap(ga, gb)
            ]
            if overlaps:
                pair_desc = ", ".join(f"`{ga}` vs `{gb}`" for ga, gb in overlaps[:3])
                findings.append(
                    _make_finding(
                        "ERROR",
                        "ORC01",
                        "W2-Parity",
                        manifest_display,
                        (
                            f"Concurrent workers `{wid_a}` and `{wid_b}` (wave {waves[wid_a]}) "
                            f"have overlapping `write_scopes`: {pair_desc}."
                        ),
                        (
                            "Split `write_scopes` into disjoint POSIX globs, mark one worker "
                            "`read_only: true`, or serialize them with distinct `wave` values "
                            "or a `depends_on` edge."
                        ),
                        strict=strict,
                    )
                )

    for wid, worker in entries:
        if worker.get("repo_wide_git_ops") is not True:
            continue
        peers = [
            other_id
            for other_id, _ in entries
            if _workers_are_concurrent(wid, other_id, waves, ancestors)
        ]
        if peers:
            peer_list = ", ".join(f"`{p}`" for p in peers[:4])
            findings.append(
                _make_finding(
                    "ERROR",
                    "ORC01",
                    "W2-Parity",
                    manifest_display,
                    (
                        f"Worker `{wid}` enables `repo_wide_git_ops: true` while running "
                        f"concurrently with {peer_list}."
                    ),
                    (
                        "Set `repo_wide_git_ops: false` on concurrent workers or isolate "
                        "repository-wide git operations into an exclusive serialized wave."
                    ),
                    strict=strict,
                )
            )
    return findings


def _check_manifest_orc02(
    manifest: dict[str, Any],
    workers: Sequence[dict[str, Any]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Checks ORC02: positive execution budgets on manifest & every worker."""
    findings: list[Finding] = []
    if (
        "max_orchestrator_context_tokens" in manifest
        and manifest["max_orchestrator_context_tokens"] is not None
    ):
        ctx_cap = manifest["max_orchestrator_context_tokens"]
        if not (_is_strict_int(ctx_cap) and ctx_cap > 0):
            findings.append(
                _make_finding(
                    "ERROR",
                    "ORC02",
                    "W3-MonolithLifecycle",
                    manifest_display,
                    (
                        "Manifest `max_orchestrator_context_tokens` must be a positive integer "
                        f"(got {ctx_cap!r})."
                    ),
                    (
                        "Set `max_orchestrator_context_tokens` to a positive integer token ceiling "
                        "such as `32000`."
                    ),
                    strict=strict,
                )
            )

    for idx, worker in enumerate(workers):
        wid = _worker_id(worker, idx)
        bad_fields: list[str] = []
        max_turns = worker.get("max_turns")
        if not (_is_strict_int(max_turns) and max_turns > 0):
            bad_fields.append(f"`max_turns` ({max_turns!r})")
        max_tokens = worker.get("max_tokens")
        if not (_is_strict_int(max_tokens) and max_tokens > 0):
            bad_fields.append(f"`max_tokens` ({max_tokens!r})")
        timeout_s = worker.get("timeout_seconds")
        if not (_is_strict_number(timeout_s) and float(timeout_s) > 0):
            bad_fields.append(f"`timeout_seconds` ({timeout_s!r})")
        if bad_fields:
            findings.append(
                _make_finding(
                    "ERROR",
                    "ORC02",
                    "W3-MonolithLifecycle",
                    manifest_display,
                    f"Worker `{wid}` has missing or non-positive budget fields: {', '.join(bad_fields)}.",
                    (
                        "Declare positive integer `max_turns` and `max_tokens` plus a positive "
                        "finite `timeout_seconds` on every worker in `orchestration.json`."
                    ),
                    strict=strict,
                )
            )
    return findings


def _check_manifest_orc03(
    manifest: dict[str, Any],
    workers: Sequence[dict[str, Any]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Checks ORC03: concurrency/depth caps, Kahn DAG acyclicity, wave order, peak concurrency."""
    findings: list[Finding] = []
    max_parallel = manifest.get("max_parallel_workers")
    has_valid_parallel = _is_strict_int(max_parallel) and max_parallel > 0
    if not has_valid_parallel:
        findings.append(
            _make_finding(
                "ERROR",
                "ORC03",
                "W3-MonolithLifecycle",
                manifest_display,
                f"Manifest `max_parallel_workers` is missing or non-positive ({max_parallel!r}).",
                "Set `max_parallel_workers` to a positive integer ceiling in `orchestration.json`.",
                strict=strict,
            )
        )

    max_depth = manifest.get("max_delegation_depth")
    if not (_is_strict_int(max_depth) and max_depth > 0):
        findings.append(
            _make_finding(
                "ERROR",
                "ORC03",
                "W3-MonolithLifecycle",
                manifest_display,
                f"Manifest `max_delegation_depth` is missing or non-positive ({max_depth!r}).",
                "Set `max_delegation_depth` to a positive integer ceiling in `orchestration.json`.",
                strict=strict,
            )
        )

    workers_by_id: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []
    for idx, worker in enumerate(workers):
        wid = _worker_id(worker, idx)
        if wid in workers_by_id:
            findings.append(
                _make_finding(
                    "ERROR",
                    "ORC03",
                    "W3-MonolithLifecycle",
                    manifest_display,
                    f"Duplicate worker id `{wid}` breaks deterministic DAG dependency resolution.",
                    "Assign a unique `id` string to every entry in `workers[]`.",
                    strict=strict,
                )
            )
            continue
        workers_by_id[wid] = worker
        ordered_ids.append(wid)

    adj: dict[str, list[str]] = {wid: [] for wid in ordered_ids}
    in_degree: dict[str, int] = {wid: 0 for wid in ordered_ids}
    valid_deps: dict[str, set[str]] = {wid: set() for wid in ordered_ids}

    for wid in ordered_ids:
        worker = workers_by_id[wid]
        w_wave = _worker_wave(worker)
        seen_deps: set[str] = set()
        for raw_dep in worker.get("depends_on", []):
            dep = raw_dep.strip()
            if dep in seen_deps:
                continue
            seen_deps.add(dep)
            if not dep or dep not in workers_by_id:
                findings.append(
                    _make_finding(
                        "ERROR",
                        "ORC03",
                        "W3-MonolithLifecycle",
                        manifest_display,
                        f"Worker `{wid}` declares dangling `depends_on` reference `{raw_dep}`.",
                        "Reference only defined worker IDs in `depends_on` or add the missing worker.",
                        strict=strict,
                    )
                )
                continue
            dep_wave = _worker_wave(workers_by_id[dep])
            if dep_wave > w_wave:
                findings.append(
                    _make_finding(
                        "ERROR",
                        "ORC03",
                        "W3-MonolithLifecycle",
                        manifest_display,
                        (
                            f"Worker `{wid}` (wave {w_wave}) depends on `{dep}` in a strictly "
                            f"higher wave ({dep_wave})."
                        ),
                        (
                            "Ensure every `depends_on` target executes in an equal or earlier `wave` "
                            "than its dependent worker."
                        ),
                        strict=strict,
                    )
                )
            valid_deps[wid].add(dep)
            adj[dep].append(wid)
            in_degree[wid] += 1

    # Kahn's topological sort and deterministic dep_level calculation.
    queue: deque[str] = deque(wid for wid in ordered_ids if in_degree[wid] == 0)
    dep_level: dict[str, int] = {wid: 0 for wid in ordered_ids}
    topo_order: list[str] = []

    while queue:
        cur = queue.popleft()
        topo_order.append(cur)
        for nxt in adj[cur]:
            dep_level[nxt] = max(dep_level[nxt], dep_level[cur] + 1)
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(topo_order) < len(ordered_ids):
        cyclic = sorted(set(ordered_ids) - set(topo_order))
        findings.append(
            _make_finding(
                "ERROR",
                "ORC03",
                "W3-MonolithLifecycle",
                manifest_display,
                f"Cyclic `depends_on` dependency detected across workers: {', '.join(cyclic)}.",
                "Break the dependency cycle so `workers[]` forms a strict directed acyclic graph (DAG).",
                strict=strict,
            )
        )

    if has_valid_parallel and topo_order:
        buckets: dict[tuple[int, int], list[str]] = {}
        for wid in topo_order:
            key = (_worker_wave(workers_by_id[wid]), dep_level[wid])
            buckets.setdefault(key, []).append(wid)
        peak_key, peak_workers = max(buckets.items(), key=lambda kv: len(kv[1]))
        peak_concurrency = len(peak_workers)
        if peak_concurrency > int(max_parallel):
            findings.append(
                _make_finding(
                    "ERROR",
                    "ORC03",
                    "W3-MonolithLifecycle",
                    manifest_display,
                    (
                        f"Peak concurrency {peak_concurrency} at (wave={peak_key[0]}, "
                        f"dep_level={peak_key[1]}) across workers {peak_workers} exceeds "
                        f"`max_parallel_workers={max_parallel}`."
                    ),
                    (
                        "Serialize excess workers into a subsequent `wave`, add `depends_on` edges, "
                        "or raise `max_parallel_workers` to match verified working-memory capacity."
                    ),
                    strict=strict,
                )
            )
    return findings


def _check_manifest_orc04(
    workers: Sequence[dict[str, Any]],
    manifest_display: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Checks ORC04: banned raw transcript return modes and full-transcript polling."""
    findings: list[Finding] = []
    for idx, worker in enumerate(workers):
        wid = _worker_id(worker, idx)
        ret_mode = worker.get("return_mode")
        if isinstance(ret_mode, str) and ret_mode.strip().lower() in BANNED_RETURN_MODES:
            findings.append(
                _make_finding(
                    "ERROR",
                    "ORC04",
                    "W5-AgentHarness",
                    manifest_display,
                    f"Worker `{wid}` uses banned `return_mode: {ret_mode!r}` that floods orchestrator context.",
                    (
                        "Switch `return_mode` to `structured_summary` or `artifact_pointer` and keep "
                        "raw transcripts out of the parent thread."
                    ),
                    strict=strict,
                )
            )
        if worker.get("poll_full_transcript") is True:
            findings.append(
                _make_finding(
                    "ERROR",
                    "ORC04",
                    "W5-AgentHarness",
                    manifest_display,
                    f"Worker `{wid}` enables `poll_full_transcript: true`, importing raw traces on status checks.",
                    (
                        "Set `poll_full_transcript: false` and poll compact status/handoff summaries "
                        "instead of full JSONL transcripts."
                    ),
                    strict=strict,
                )
            )
    return findings


def _is_valid_handoff_artifact(artifact: Any, repo: Path) -> bool:
    """Validates non-empty `handoff_artifact` staying strictly inside `repo`."""
    if not isinstance(artifact, str) or not artifact.strip():
        return False
    norm = artifact.strip().replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if ".." in parts:
        return False
    if Path(artifact.strip()).is_absolute():
        return False
    repo_resolved = repo.resolve()
    candidate = repo_resolved / norm
    if candidate.is_symlink() and not candidate.exists():
        return False
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError):
        return False
    if not resolved.is_relative_to(repo_resolved):
        return False
    return True


def _check_manifest_orc05(
    workers: Sequence[dict[str, Any]],
    manifest_display: str,
    repo: Path,
    *,
    strict: bool,
) -> list[Finding]:
    """Checks ORC05: explicit handoff schema/artifact contract and positive summary cap."""
    findings: list[Finding] = []
    for idx, worker in enumerate(workers):
        wid = _worker_id(worker, idx)
        h_schema = worker.get("handoff_schema")
        h_artifact = worker.get("handoff_artifact")

        has_valid_schema = (
            isinstance(h_schema, dict)
            and isinstance(h_schema.get("required"), list)
            and bool(h_schema["required"])
            and all(isinstance(f, str) and bool(f.strip()) for f in h_schema["required"])
        )
        has_valid_artifact = _is_valid_handoff_artifact(h_artifact, repo)

        cap_entries: list[tuple[str, Any]] = []
        for cap_key in ("max_summary_chars", "max_summary_tokens"):
            if cap_key in worker and worker[cap_key] is not None:
                cap_entries.append((cap_key, worker[cap_key]))
            if isinstance(h_schema, dict) and cap_key in h_schema and h_schema[cap_key] is not None:
                cap_entries.append((f"handoff_schema.{cap_key}", h_schema[cap_key]))

        invalid_caps = [
            f"`{name}` ({val!r})"
            for name, val in cap_entries
            if not (_is_strict_int(val) and val > 0)
        ]
        has_positive_cap = any(
            _is_strict_int(val) and val > 0 for _, val in cap_entries
        )

        problems: list[str] = []
        if not (has_valid_schema or has_valid_artifact):
            problems.append(
                "missing valid `handoff_schema` (non-empty `required` strings) and `handoff_artifact`"
            )
        if invalid_caps:
            problems.append(f"non-positive summary cap(s): {', '.join(invalid_caps)}")
        elif not has_positive_cap:
            problems.append("missing positive `max_summary_chars` or `max_summary_tokens`")

        if problems:
            findings.append(
                _make_finding(
                    "ERROR",
                    "ORC05",
                    "W1-Contract",
                    manifest_display,
                    f"Worker `{wid}` handoff contract incomplete: {'; '.join(problems)}.",
                    (
                        "Declare either a `handoff_schema` with non-empty `required` fields or a "
                        "repo-local `handoff_artifact`, plus a positive `max_summary_chars` or "
                        "`max_summary_tokens` cap."
                    ),
                    strict=strict,
                )
            )
    return findings


def _audit_manifest_rules(
    manifest: dict[str, Any],
    manifest_display: str,
    repo: Path,
    *,
    strict: bool,
) -> list[Finding]:
    """Evaluates ORC01-ORC05 against `orchestration.json`."""
    workers = manifest.get("workers", [])
    findings: list[Finding] = []
    findings.extend(_check_manifest_orc01(workers, manifest_display, strict=strict))
    findings.extend(_check_manifest_orc02(manifest, workers, manifest_display, strict=strict))
    findings.extend(_check_manifest_orc03(manifest, workers, manifest_display, strict=strict))
    findings.extend(_check_manifest_orc04(workers, manifest_display, strict=strict))
    findings.extend(_check_manifest_orc05(workers, manifest_display, repo, strict=strict))
    return findings


def _child_stmt_blocks(stmt: ast.stmt) -> list[Sequence[ast.stmt]]:
    """Returns direct child statement lists for compound statements."""
    blocks: list[Sequence[ast.stmt]] = []
    if isinstance(stmt, (ast.If, ast.For, ast.AsyncFor, ast.While)):
        blocks.append(stmt.body)
        if stmt.orelse:
            blocks.append(stmt.orelse)
    elif isinstance(stmt, (ast.With, ast.AsyncWith)):
        blocks.append(stmt.body)
    elif isinstance(stmt, TRY_NODES):
        blocks.append(stmt.body)
        for handler in stmt.handlers:
            blocks.append(handler.body)
        if stmt.orelse:
            blocks.append(stmt.orelse)
        if stmt.finalbody:
            blocks.append(stmt.finalbody)
    elif hasattr(ast, "Match") and isinstance(stmt, ast.Match):
        for case in stmt.cases:
            blocks.append(case.body)
    return blocks


def _iter_expr_nodes(root: ast.AST) -> list[ast.AST]:
    """Iteratively collects AST nodes inside an expression without recursion."""
    collected: list[ast.AST] = []
    stack: list[ast.AST] = [root]
    while stack:
        node = stack.pop()
        collected.append(node)
        children = list(ast.iter_child_nodes(node))
        for child in reversed(children):
            stack.append(child)
    return collected


def _stmt_header_exprs(stmt: ast.stmt) -> list[ast.AST]:
    """Returns direct expression subtrees owned by `stmt` (excluding child stmt blocks)."""
    exprs: list[ast.AST] = []
    if isinstance(stmt, ast.Expr):
        exprs.append(stmt.value)
    elif isinstance(stmt, ast.Assign):
        exprs.extend(stmt.targets)
        exprs.append(stmt.value)
    elif isinstance(stmt, ast.AugAssign):
        exprs.extend([stmt.target, stmt.value])
    elif isinstance(stmt, ast.AnnAssign):
        exprs.append(stmt.target)
        if stmt.value is not None:
            exprs.append(stmt.value)
    elif isinstance(stmt, ast.Return) and stmt.value is not None:
        exprs.append(stmt.value)
    elif isinstance(stmt, ast.Raise):
        if stmt.exc is not None:
            exprs.append(stmt.exc)
        if stmt.cause is not None:
            exprs.append(stmt.cause)
    elif isinstance(stmt, ast.Assert):
        exprs.append(stmt.test)
        if stmt.msg is not None:
            exprs.append(stmt.msg)
    elif isinstance(stmt, ast.If):
        exprs.append(stmt.test)
    elif isinstance(stmt, (ast.For, ast.AsyncFor)):
        exprs.extend([stmt.target, stmt.iter])
    elif isinstance(stmt, ast.While):
        exprs.append(stmt.test)
    elif isinstance(stmt, (ast.With, ast.AsyncWith)):
        for item in stmt.items:
            exprs.append(item.context_expr)
            if item.optional_vars is not None:
                exprs.append(item.optional_vars)
    elif isinstance(stmt, ast.Delete):
        exprs.extend(stmt.targets)
    elif hasattr(ast, "Match") and isinstance(stmt, ast.Match):
        exprs.append(stmt.subject)
    return exprs


def _iter_scope_stmts(stmts: Sequence[ast.stmt]) -> list[ast.stmt]:
    """Iteratively collects statements in a scope without entering nested defs/classes."""
    out: list[ast.stmt] = []
    stack: list[ast.stmt] = list(reversed(stmts))
    while stack:
        stmt = stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        out.append(stmt)
        for block in reversed(_child_stmt_blocks(stmt)):
            for child in reversed(block):
                stack.append(child)
    return out


def _iter_scope_calls(stmts: Sequence[ast.stmt]) -> list[ast.Call]:
    """Iteratively collects `ast.Call` nodes in `stmts` without entering nested defs/classes."""
    calls: list[ast.Call] = []
    for stmt in _iter_scope_stmts(stmts):
        for expr in _stmt_header_exprs(stmt):
            for node in _iter_expr_nodes(expr):
                if isinstance(node, ast.Call):
                    calls.append(node)
    return calls


def _extract_attr_chain(node: ast.AST) -> list[str] | None:
    """Extracts dotted identifier parts from Name/Attribute chains."""
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return parts
    return None


def _collect_imports(stmts: Sequence[ast.stmt]) -> dict[str, str]:
    """Iteratively collects import alias -> target mappings in `stmts`."""
    aliases: dict[str, str] = {}
    for stmt in _iter_scope_stmts(stmts):
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                bound = alias.asname or alias.name.split(".", 1)[0]
                aliases[bound] = alias.name if alias.asname else bound
        elif isinstance(stmt, ast.ImportFrom):
            mod = stmt.module or ""
            for alias in stmt.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                aliases[bound] = f"{mod}.{alias.name}" if mod else alias.name
    return aliases


def _resolve_call_target(func: ast.expr, aliases: dict[str, str]) -> str | None:
    """Resolves a callable expression through import aliases."""
    parts = _extract_attr_chain(func)
    if not parts:
        return None
    head = aliases.get(parts[0], parts[0])
    if len(parts) > 1:
        return f"{head}.{'.'.join(parts[1:])}"
    return head


def _call_leaf_name(func: ast.expr, aliases: dict[str, str]) -> str | None:
    """Returns final attribute/function identifier of a Call target."""
    resolved = _resolve_call_target(func, aliases)
    if resolved:
        return resolved.rsplit(".", 1)[-1]
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


@dataclasses.dataclass(frozen=True)
class _WrapperRegistry:
    """Scoped registry of local dispatch wrappers (module funcs vs class methods)."""

    module_funcs: frozenset[str] = frozenset()
    method_names: frozenset[str] = frozenset()


def _split_identifier_tokens(name: str) -> set[str]:
    """Splits camelCase and snake_case identifiers into lowercase tokens."""
    expanded = _CAMEL_BOUNDARY_RE.sub(r"\1_\2", name)
    return {tok for tok in _TOKEN_SPLIT_RE.split(expanded.lower()) if tok}


def _is_concurrency_bound_name(name: str) -> bool:
    """Token-boundary check for concurrency-bound identifiers (rejects `unlimited_*`)."""
    tokens = _split_identifier_tokens(name)
    if not tokens or (tokens & UNBOUNDED_NEGATIVE_TOKENS):
        return False
    if tokens & CONCURRENCY_BOUND_TOKENS:
        return True
    if "max" in tokens and bool(
        tokens & {"worker", "workers", "parallel", "concurrency", "concurrent", "tasks", "fanout"}
    ):
        return True
    return False


def _is_dispatch_expr(
    expr: ast.expr,
    aliases: dict[str, str],
    wrappers: _WrapperRegistry = _WrapperRegistry(),
) -> str | None:
    """Returns dispatch target name if `expr` references a subagent dispatcher or scoped wrapper."""
    leaf = _call_leaf_name(expr, aliases)
    if leaf is not None and leaf in DISPATCH_CALL_NAMES:
        return leaf

    if isinstance(expr, ast.Name):
        if expr.id in wrappers.module_funcs and expr.id not in aliases:
            return expr.id
        return None

    if isinstance(expr, ast.Attribute) and expr.attr in wrappers.method_names:
        parts = _extract_attr_chain(expr.value)
        if parts:
            root = parts[0]
            if root in aliases or root in NON_WRAPPER_STDLIB_ROOTS:
                return None
        return expr.attr
    return None


def _extract_dispatch_invocation(
    call: ast.Call,
    aliases: dict[str, str],
    wrappers: _WrapperRegistry = _WrapperRegistry(),
) -> tuple[str, list[ast.keyword]] | None:
    """Extracts `(target_name, effective_keywords)` for direct or `executor.submit` dispatches."""
    direct = _is_dispatch_expr(call.func, aliases, wrappers)
    if direct is not None:
        return direct, list(call.keywords)

    if (
        isinstance(call.func, ast.Attribute)
        and call.func.attr == "submit"
        and call.args
    ):
        first_arg = call.args[0]
        target = _is_dispatch_expr(first_arg, aliases, wrappers)
        if target is not None:
            return target, list(call.keywords)
        if isinstance(first_arg, ast.Call):
            partial_target = _resolve_call_target(first_arg.func, aliases)
            if (
                partial_target in {"functools.partial", "partial"}
                and first_arg.args
            ):
                inner = _is_dispatch_expr(first_arg.args[0], aliases, wrappers)
                if inner is not None:
                    merged_kws = [*first_arg.keywords, *call.keywords]
                    return inner, merged_kws
    return None


def _is_dispatch_call(
    call: ast.Call,
    aliases: dict[str, str],
    wrappers: _WrapperRegistry = _WrapperRegistry(),
) -> bool:
    """Returns True when `call` directly or indirectly (`pool.submit`) dispatches a subagent."""
    return _extract_dispatch_invocation(call, aliases, wrappers) is not None


def _name_has_any(name: str, keywords: Sequence[str]) -> bool:
    """Case-insensitive substring check against a keyword sequence."""
    low = name.lower()
    return any(kw in low for kw in keywords)


def _is_orchestrator_decorator(decorators: Sequence[ast.expr]) -> bool:
    """Returns True if any decorator names an orchestrator/coordinator/supervisor/planner."""
    for dec in decorators:
        expr = dec.func if isinstance(dec, ast.Call) else dec
        parts = _extract_attr_chain(expr)
        if parts and any(_name_has_any(p, ORCH_ROLE_KEYWORDS) for p in parts):
            return True
    return False


def _eval_numeric_literal(
    expr: ast.expr,
    aliases: dict[str, str] | None = None,
) -> tuple[bool, Any]:
    """Iteratively evaluates constants, unary `+`/`-` chains, `float('inf')`, and `math.inf`."""
    cur: ast.expr = expr
    sign = 1
    saw_unary = False
    while isinstance(cur, ast.UnaryOp) and isinstance(cur.op, (ast.USub, ast.UAdd)):
        saw_unary = True
        if isinstance(cur.op, ast.USub):
            sign = -sign
        cur = cur.operand

    if isinstance(cur, ast.Constant):
        val = cur.value
        if isinstance(val, bool):
            return True, val
        if isinstance(val, (int, float)):
            return True, (val * sign if saw_unary else val)
        return (False, None) if saw_unary else (True, val)

    if (
        isinstance(cur, ast.Call)
        and isinstance(cur.func, ast.Name)
        and cur.func.id == "float"
        and len(cur.args) == 1
        and isinstance(cur.args[0], ast.Constant)
        and isinstance(cur.args[0].value, str)
    ):
        try:
            parsed = float(cur.args[0].value)
            return True, (parsed * sign if saw_unary else parsed)
        except ValueError:
            return False, None

    target = _resolve_call_target(cur, aliases or {})
    if target in {"math.inf", "cmath.inf"}:
        return True, (math.inf * sign if saw_unary else math.inf)
    if target in {"math.nan", "cmath.nan"}:
        return True, math.nan
    return False, None


def _is_valid_positive_bound_expr(
    expr: ast.expr,
    aliases: dict[str, str],
) -> bool:
    """Returns True unless `expr` is a literal None, bool, non-int, non-finite, or <= 0."""
    is_lit, val = _eval_numeric_literal(expr, aliases)
    if not is_lit:
        return True
    return isinstance(val, int) and not isinstance(val, bool) and val > 0


def _is_bounded_slice(slice_node: ast.AST, aliases: dict[str, str]) -> bool:
    """Returns True for `[:N]` slices with non-None, non-negative, finite upper bound."""
    if not isinstance(slice_node, ast.Slice) or slice_node.upper is None:
        return False
    is_lit, val = _eval_numeric_literal(slice_node.upper, aliases)
    if not is_lit:
        return True
    return isinstance(val, int) and not isinstance(val, bool) and val >= 0


def _invalid_budget_kwarg_reason(
    key: str,
    expr: ast.expr,
    aliases: dict[str, str],
) -> str | None:
    """Returns a defect reason when a budget kwarg is literal None, bool, non-finite, or <= 0."""
    is_lit, val = _eval_numeric_literal(expr, aliases)
    if not is_lit:
        return None
    if val is None:
        return f"`{key}=None`"
    if isinstance(val, bool):
        return f"`{key}={val!r}` (boolean is not a valid budget)"
    if key in (TIMEOUT_KWARGS | CAP_KWARGS):
        if isinstance(val, (int, float)):
            if not math.isfinite(val) or val <= 0:
                return f"`{key}={val!r}` (must be finite and > 0)"
            if key in CAP_KWARGS and isinstance(val, float):
                return f"`{key}={val!r}` (must be a positive integer)"
        else:
            return f"`{key}={val!r}` (non-numeric budget literal)"
    elif key in BUDGET_OBJ_KWARGS:
        if isinstance(val, (int, float)) and (not math.isfinite(val) or val <= 0):
            return f"`{key}={val!r}`"
        if isinstance(val, str) and not val.strip():
            return f"`{key}={val!r}`"
    return None


def _keywords_have_complete_budget(
    keywords: Sequence[ast.keyword],
    aliases: dict[str, str],
) -> tuple[bool, list[str]]:
    """Checks whether dispatch keywords carry valid budget args and no invalid literals."""
    kw_map: dict[str, ast.expr] = {
        kw.arg: kw.value for kw in keywords if kw.arg is not None
    }
    bad_reasons: list[str] = []
    valid_keys: set[str] = set()
    for key in ALL_BUDGET_KWARGS:
        if key not in kw_map:
            continue
        reason = _invalid_budget_kwarg_reason(key, kw_map[key], aliases)
        if reason is not None:
            bad_reasons.append(reason)
        else:
            valid_keys.add(key)

    has_obj = bool(valid_keys & BUDGET_OBJ_KWARGS)
    has_timeout = bool(valid_keys & TIMEOUT_KWARGS)
    has_cap = bool(valid_keys & CAP_KWARGS)
    has_coverage = has_obj or (has_timeout and has_cap)
    return (has_coverage and not bad_reasons), bad_reasons


def _keywords_forward_fn_kwargs(
    keywords: Sequence[ast.keyword],
    kwarg_param_name: str | None,
) -> bool:
    """Returns True when `keywords` unpacks the enclosing function's `**kwargs`."""
    if not kwarg_param_name:
        return False
    return any(
        kw.arg is None
        and isinstance(kw.value, ast.Name)
        and kw.value.id == kwarg_param_name
        for kw in keywords
    )


def _fn_invalid_default_params(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: dict[str, str],
) -> set[str]:
    """Returns parameter names whose defaults are literal None, bool, non-finite, or <= 0."""
    invalid_params: set[str] = set()
    pos_args = [*fn.args.posonlyargs, *fn.args.args]
    pos_defaults = list(fn.args.defaults)
    offset = len(pos_args) - len(pos_defaults)
    for idx, default_expr in enumerate(pos_defaults):
        param_name = pos_args[offset + idx].arg
        is_lit, val = _eval_numeric_literal(default_expr, aliases)
        if is_lit and (
            val is None
            or isinstance(val, bool)
            or (isinstance(val, (int, float)) and (not math.isfinite(val) or val <= 0))
        ):
            invalid_params.add(param_name)

    for arg_node, default_expr in zip(fn.args.kwonlyargs, fn.args.kw_defaults):
        if default_expr is None:
            continue
        is_lit, val = _eval_numeric_literal(default_expr, aliases)
        if is_lit and (
            val is None
            or isinstance(val, bool)
            or (isinstance(val, (int, float)) and (not math.isfinite(val) or val <= 0))
        ):
            invalid_params.add(arg_node.arg)
    return invalid_params


def _reassigned_names_in_scope(stmts: Sequence[ast.stmt]) -> set[str]:
    """Collects local variable names assigned inside `stmts` (excluding nested defs)."""
    assigned: set[str] = set()
    for stmt in _iter_scope_stmts(stmts):
        targets: list[ast.AST] = []
        if isinstance(stmt, ast.Assign):
            targets.extend(stmt.targets)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets.append(stmt.target)
        elif isinstance(stmt, ast.AugAssign):
            targets.append(stmt.target)
        for tgt in targets:
            for node in _iter_expr_nodes(tgt):
                if isinstance(node, ast.Name):
                    assigned.add(node.id)
    return assigned


def _dispatch_uses_unbounded_default_params(
    keywords: Sequence[ast.keyword],
    unguarded_bad_params: set[str],
    aliases: dict[str, str],
) -> bool:
    """Returns True if replacing default-None/invalid params leaves dispatch unbounded."""
    if not unguarded_bad_params:
        return False
    substituted: list[ast.keyword] = []
    used_any = False
    for kw in keywords:
        if (
            kw.arg in ALL_BUDGET_KWARGS
            and isinstance(kw.value, ast.Name)
            and kw.value.id in unguarded_bad_params
        ):
            used_any = True
            substituted.append(ast.keyword(arg=kw.arg, value=ast.Constant(value=None)))
        else:
            substituted.append(kw)
    if not used_any:
        return False
    complete, _ = _keywords_have_complete_budget(substituted, aliases)
    return not complete


def _find_forwarding_wrappers(
    tree: ast.Module,
    module_aliases: dict[str, str],
) -> _WrapperRegistry:
    """Finds module functions & class methods forwarding unbounded budgets to dispatchers."""
    module_funcs: set[str] = set()
    method_names: set[str] = set()
    for fn, is_method, _ in _iter_function_scopes(tree):
        fn_aliases = dict(module_aliases)
        fn_aliases.update(_collect_imports(fn.body))
        kw_param = fn.args.kwarg.arg if fn.args.kwarg else None
        bad_defaults = _fn_invalid_default_params(fn, fn_aliases)
        unguarded_defaults = bad_defaults - _reassigned_names_in_scope(fn.body)

        is_wrapper = False
        for call in _iter_scope_calls(fn.body):
            inv = _extract_dispatch_invocation(call, fn_aliases)
            if inv is None:
                continue
            _, eff_kws = inv
            complete, _ = _keywords_have_complete_budget(eff_kws, fn_aliases)
            if (not complete and _keywords_forward_fn_kwargs(eff_kws, kw_param)) or (
                _dispatch_uses_unbounded_default_params(eff_kws, unguarded_defaults, fn_aliases)
            ):
                is_wrapper = True
                break
        if is_wrapper:
            if is_method:
                method_names.add(fn.name)
            else:
                module_funcs.add(fn.name)
    return _WrapperRegistry(
        module_funcs=frozenset(module_funcs),
        method_names=frozenset(method_names),
    )


def _check_orc02_calls_in_scope(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    rel_path: str,
    *,
    kwarg_param_name: str | None,
    wrappers: _WrapperRegistry,
    strict: bool,
) -> list[Finding]:
    """Checks ORC02 on direct and `executor.submit` subagent dispatch calls."""
    findings: list[Finding] = []
    for call in _iter_scope_calls(stmts):
        inv = _extract_dispatch_invocation(call, aliases, wrappers)
        if inv is None:
            continue
        target, eff_kws = inv
        complete, bad_reasons = _keywords_have_complete_budget(eff_kws, aliases)
        if complete:
            continue
        if not bad_reasons and _keywords_forward_fn_kwargs(eff_kws, kwarg_param_name):
            continue
        if bad_reasons:
            msg = (
                f"Subagent dispatch `{target}(...)` supplies invalid budget argument(s): "
                f"{', '.join(bad_reasons)}."
            )
        else:
            msg = (
                f"Subagent dispatch `{target}(...)` omits execution budget caps "
                "(requires non-None `budget`/`config` or both timeout and `max_turns`/`max_tokens`)."
            )
        findings.append(
            _make_finding(
                "ERROR",
                "ORC02",
                "W3-MonolithLifecycle",
                f"{rel_path}:{call.lineno}",
                msg,
                (
                    "Pass a non-None `budget`/`config` object or explicit positive `timeout_seconds` "
                    "(or `timeout`) together with positive `max_turns` or `max_tokens`."
                ),
                strict=strict,
                span_start=call.lineno,
                span_end=getattr(call, "end_lineno", call.lineno),
            )
        )
    return findings


def _executor_or_semaphore_bound_status(
    call: ast.Call,
    aliases: dict[str, str],
) -> bool | None:
    """Returns True/False for `*PoolExecutor`/`Semaphore` boundedness, or None if unrelated."""
    leaf = _call_leaf_name(call.func, aliases)
    if not leaf:
        return None
    low = leaf.lower()
    if low in EXECUTOR_POOL_CLASSES:
        mw_expr: ast.expr | None = call.args[0] if call.args else None
        for kw in call.keywords:
            if kw.arg == "max_workers":
                mw_expr = kw.value
                break
        if mw_expr is None:
            return False
        return _is_valid_positive_bound_expr(mw_expr, aliases)
    if low in SEMAPHORE_CLASSES:
        val_expr: ast.expr | None = call.args[0] if call.args else None
        for kw in call.keywords:
            if kw.arg == "value":
                val_expr = kw.value
                break
        if val_expr is None:
            # Python Semaphore() defaults to 1.
            return True
        return _is_valid_positive_bound_expr(val_expr, aliases)
    return None


def _expr_has_concurrency_bound(
    expr: ast.AST,
    bounded_vars: set[str],
    unbounded_vars: set[str],
    aliases: dict[str, str],
) -> bool:
    """Returns True when an expression encodes a valid semaphore, pool, slice, or limit."""
    for node in _iter_expr_nodes(expr):
        if isinstance(node, ast.Subscript) and _is_bounded_slice(node.slice, aliases):
            return True
        if isinstance(node, ast.Call):
            status = _executor_or_semaphore_bound_status(node, aliases)
            if status is not None:
                if status:
                    return True
                continue
            parts = _extract_attr_chain(node.func)
            leaf = parts[-1].lower() if parts else ""
            if leaf in {"islice", "batched"} or _is_concurrency_bound_name(leaf):
                return True
            if any(
                kw.arg
                and _is_concurrency_bound_name(kw.arg)
                and _is_valid_positive_bound_expr(kw.value, aliases)
                for kw in node.keywords
            ):
                return True
        if isinstance(node, ast.Name):
            if node.id in unbounded_vars:
                continue
            if node.id in bounded_vars or _is_concurrency_bound_name(node.id):
                return True
        if isinstance(node, ast.Attribute):
            if _is_concurrency_bound_name(node.attr):
                return True
    return False


def _collect_concurrency_vars(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
) -> tuple[set[str], set[str]]:
    """Collects `(bounded_vars, unbounded_vars)` initialized in `stmts`."""
    bounded: set[str] = set()
    unbounded: set[str] = set()
    for stmt in _iter_scope_stmts(stmts):
        value: ast.expr | None = None
        targets: list[ast.expr] = []
        if isinstance(stmt, ast.Assign):
            value = stmt.value
            targets = list(stmt.targets)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            value = stmt.value
            targets = [stmt.target]
        if value is None:
            continue
        explicit_status = (
            _executor_or_semaphore_bound_status(value, aliases)
            if isinstance(value, ast.Call)
            else None
        )
        if explicit_status is False:
            for tgt in targets:
                if isinstance(tgt, ast.Name):
                    unbounded.add(tgt.id)
                    bounded.discard(tgt.id)
        elif explicit_status is True or _expr_has_concurrency_bound(
            value, bounded, unbounded, aliases
        ):
            for tgt in targets:
                if isinstance(tgt, ast.Name):
                    bounded.add(tgt.id)
                    unbounded.discard(tgt.id)
    return bounded, unbounded


def _is_ctx_bound_identifier(name: str) -> bool:
    """Returns True when a `with` context variable names a concurrency limiter."""
    tokens = _split_identifier_tokens(name)
    if tokens & UNBOUNDED_NEGATIVE_TOKENS:
        return False
    return bool(tokens & {"sem", "semaphore", "boundedsemaphore", "limiter", "pool", "executor"})


def _with_items_have_bound(
    items: Sequence[ast.withitem],
    bounded_vars: set[str],
    unbounded_vars: set[str],
    aliases: dict[str, str],
) -> bool:
    """Returns True when any `with`/`async with` context manager validly bounds concurrency."""
    for item in items:
        ctx = item.context_expr
        if isinstance(ctx, ast.Call):
            status = _executor_or_semaphore_bound_status(ctx, aliases)
            if status is True:
                return True
            if status is False:
                # Bare `ThreadPoolExecutor()` / `max_workers=None`: never trust `as pool`.
                continue
        if isinstance(ctx, ast.Name) and ctx.id in unbounded_vars:
            continue
        if _expr_has_concurrency_bound(ctx, bounded_vars, unbounded_vars, aliases):
            return True
        ctx_parts = _extract_attr_chain(ctx)
        if ctx_parts and any(_is_ctx_bound_identifier(part) for part in ctx_parts):
            return True
        if (
            not isinstance(ctx, ast.Call)
            and isinstance(item.optional_vars, ast.Name)
            and _is_ctx_bound_identifier(item.optional_vars.id)
        ):
            return True
    return False


def _loop_body_has_concurrency_bound(
    loop_stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    bounded_vars: set[str],
    unbounded_vars: set[str],
    wrappers: _WrapperRegistry,
) -> bool:
    """Returns True when statements inside a loop enforce a concurrency bound."""
    for stmt in _iter_scope_stmts(loop_stmts):
        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            if _with_items_have_bound(stmt.items, bounded_vars, unbounded_vars, aliases):
                return True
        elif isinstance(stmt, ast.If):
            if any(isinstance(n, ast.Compare) for n in _iter_expr_nodes(stmt.test)):
                if _expr_has_concurrency_bound(stmt.test, bounded_vars, unbounded_vars, aliases):
                    return True
        for expr in _stmt_header_exprs(stmt):
            for node in _iter_expr_nodes(expr):
                if not isinstance(node, ast.Call):
                    continue
                if (
                    isinstance(node.func, ast.Attribute)
                    and node.func.attr == "acquire"
                    and _expr_has_concurrency_bound(
                        node.func.value, bounded_vars, unbounded_vars, aliases
                    )
                ):
                    return True
                inv = _extract_dispatch_invocation(node, aliases, wrappers)
                if inv is not None:
                    _, eff_kws = inv
                    if any(
                        kw.arg in CONCURRENCY_CALL_KWARGS
                        and _is_valid_positive_bound_expr(kw.value, aliases)
                        for kw in eff_kws
                    ):
                        return True
    return False


def _check_orc03_fanout_in_scope(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    rel_path: str,
    *,
    bounded_vars: set[str],
    unbounded_vars: set[str],
    wrappers: _WrapperRegistry,
    strict: bool,
) -> list[Finding]:
    """Checks ORC03 on unbounded `for`/`while` loops and comprehensions calling dispatch."""
    findings: list[Finding] = []
    stack: list[tuple[ast.stmt, bool]] = [
        (stmt, False) for stmt in reversed(stmts)
    ]
    while stack:
        stmt, enclosing_bounded = stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue

        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            is_bounded = enclosing_bounded or _with_items_have_bound(
                stmt.items, bounded_vars, unbounded_vars, aliases
            )
            for child in reversed(stmt.body):
                stack.append((child, is_bounded))
            continue

        if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            loop_calls = _iter_scope_calls(stmt.body)
            has_dispatch = any(
                _is_dispatch_call(c, aliases, wrappers) for c in loop_calls
            )
            if has_dispatch:
                header_expr = (
                    stmt.iter if isinstance(stmt, (ast.For, ast.AsyncFor)) else stmt.test
                )
                header_bounded = _expr_has_concurrency_bound(
                    header_expr, bounded_vars, unbounded_vars, aliases
                )
                body_bounded = _loop_body_has_concurrency_bound(
                    stmt.body, aliases, bounded_vars, unbounded_vars, wrappers
                )
                if not (enclosing_bounded or header_bounded or body_bounded):
                    findings.append(
                        _make_finding(
                            "ERROR",
                            "ORC03",
                            "W3-MonolithLifecycle",
                            f"{rel_path}:{stmt.lineno}",
                            "Fan-out loop dispatches subagents without an explicit concurrency bound.",
                            (
                                "Bound concurrent fan-out with a `Semaphore`, a `ThreadPoolExecutor` "
                                "with positive `max_workers`, `max_parallel` batching, or a `[:N]` slice."
                            ),
                            strict=strict,
                            span_start=stmt.lineno,
                            span_end=getattr(stmt, "end_lineno", stmt.lineno),
                        )
                    )
            for block in reversed(_child_stmt_blocks(stmt)):
                for child in reversed(block):
                    stack.append((child, enclosing_bounded))
            continue

        # Check list/set/generator comprehensions in non-loop statements.
        for expr in _stmt_header_exprs(stmt):
            for node in _iter_expr_nodes(expr):
                if not isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
                    continue
                comp_calls = [
                    n for n in _iter_expr_nodes(node.elt) if isinstance(n, ast.Call)
                ]
                dispatch_invs = [
                    inv
                    for c in comp_calls
                    if (inv := _extract_dispatch_invocation(c, aliases, wrappers)) is not None
                ]
                if not dispatch_invs:
                    continue
                gen_bounded = any(
                    _expr_has_concurrency_bound(g.iter, bounded_vars, unbounded_vars, aliases)
                    for g in node.generators
                )
                call_bounded = any(
                    kw.arg in CONCURRENCY_CALL_KWARGS
                    and _is_valid_positive_bound_expr(kw.value, aliases)
                    for _, eff_kws in dispatch_invs
                    for kw in eff_kws
                )
                if not (enclosing_bounded or gen_bounded or call_bounded):
                    findings.append(
                        _make_finding(
                            "ERROR",
                            "ORC03",
                            "W3-MonolithLifecycle",
                            f"{rel_path}:{node.lineno}",
                            "Comprehension dispatches subagents without a concurrency or slice bound.",
                            (
                                "Slice the iterable (`[:max_parallel]`), batch items, or guard "
                                "dispatch with a `Semaphore` / positive `max_workers` executor."
                            ),
                            strict=strict,
                            span_start=node.lineno,
                            span_end=getattr(node, "end_lineno", node.lineno),
                        )
                    )

        for block in reversed(_child_stmt_blocks(stmt)):
            for child in reversed(block):
                stack.append((child, enclosing_bounded))
    return findings


def _is_self_recursive_call(call: ast.Call, fn_name: str, is_method: bool) -> bool:
    """Returns True when `call` recursively invokes `fn_name`."""
    if isinstance(call.func, ast.Name) and call.func.id == fn_name:
        return True
    if (
        is_method
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == fn_name
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id in {"self", "cls"}
    ):
        return True
    return False


def _expr_has_depth_compare(expr: ast.AST) -> bool:
    """Returns True when `expr` contains a comparison involving `depth`."""
    for node in _iter_expr_nodes(expr):
        if not isinstance(node, ast.Compare):
            continue
        for sub in _iter_expr_nodes(node):
            if isinstance(sub, ast.Name) and "depth" in sub.id.lower():
                return True
            if isinstance(sub, ast.Attribute) and "depth" in sub.attr.lower():
                return True
    return False


def _block_has_exit(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True when a statement block contains a `return` or `raise`."""
    return any(isinstance(s, (ast.Return, ast.Raise)) for s in _iter_scope_stmts(stmts))


def _block_has_recursive_call(
    stmts: Sequence[ast.stmt],
    fn_name: str,
    is_method: bool,
) -> bool:
    """Returns True when a statement block invokes `fn_name` recursively."""
    return any(
        _is_self_recursive_call(c, fn_name, is_method)
        for c in _iter_scope_calls(stmts)
    )


def _check_orc03_recursion(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: dict[str, str],
    rel_path: str,
    *,
    is_method: bool,
    wrappers: _WrapperRegistry,
    strict: bool,
) -> list[Finding]:
    """Checks ORC03 on recursive subagent dispatch functions lacking a depth guard."""
    calls = _iter_scope_calls(fn.body)
    has_dispatch = (
        fn.name in DISPATCH_CALL_NAMES
        or any(_is_dispatch_call(c, aliases, wrappers) for c in calls)
    )
    if not has_dispatch:
        return []
    has_self_call = any(_is_self_recursive_call(c, fn.name, is_method) for c in calls)
    if not has_self_call:
        return []

    has_depth_guard = False
    for stmt in _iter_scope_stmts(fn.body):
        if isinstance(stmt, ast.Assert) and _expr_has_depth_compare(stmt.test):
            has_depth_guard = True
            break
        if isinstance(stmt, ast.If) and _expr_has_depth_compare(stmt.test):
            exits = _block_has_exit(stmt.body) or _block_has_exit(stmt.orelse)
            guards_call = _block_has_recursive_call(
                stmt.body, fn.name, is_method
            ) or _block_has_recursive_call(stmt.orelse, fn.name, is_method)
            if exits or guards_call:
                has_depth_guard = True
                break

    if has_depth_guard:
        return []

    fn_start = min([fn.lineno, *(d.lineno for d in fn.decorator_list)])
    fn_end = getattr(fn, "end_lineno", fn.lineno)
    return [
        _make_finding(
            "ERROR",
            "ORC03",
            "W3-MonolithLifecycle",
            f"{rel_path}:{fn.lineno}",
            f"Recursive subagent dispatch function `{fn.name}` lacks a `depth`/`max_depth` comparison guard.",
            (
                f"Add an explicit `if depth >= max_depth: return` (or raise) guard before "
                f"recursing in `{fn.name}` so delegation depth stays bounded."
            ),
            strict=strict,
            span_start=fn_start,
            span_end=fn_end,
        )
    ]


def _is_compactor_call(call: ast.Call, aliases: dict[str, str]) -> bool:
    """Returns True when `call` summarizes, compacts, truncates, or parses a handoff."""
    leaf = _call_leaf_name(call.func, aliases)
    if not leaf:
        return False
    low = leaf.lower()
    return low in COMPACTOR_EXACT_NAMES or low.startswith(COMPACTOR_PREFIXES)


def _is_scalar_inspection_call(call: ast.Call, aliases: dict[str, str]) -> bool:
    """Returns True for compact metadata/scalar builtins (`len`, `bool`, `hash`, etc.)."""
    target = _resolve_call_target(call.func, aliases)
    if not target:
        return False
    if target in SCALAR_INSPECTION_BUILTINS:
        return True
    if target.startswith("builtins."):
        return target.split(".", 1)[1] in SCALAR_INSPECTION_BUILTINS
    return False


def _is_raw_identifier(name: str) -> bool:
    """Returns True for raw transcript/stdout names, exempting pointers & metadata."""
    low = name.strip().lower()
    if not low or low.endswith(METADATA_SAFE_SUFFIXES):
        return False
    if low in RAW_SOURCE_TOKENS:
        return True
    return any(
        low.endswith("_" + tok) or low.startswith(tok + "_")
        for tok in ("transcript", "raw_output", "stdout", "stderr", "full_log", "jsonl")
    )


def _target_matches_keywords(target: ast.AST, keywords: Sequence[str]) -> str | None:
    """Returns matching target name when an assignment/receiver hits a sink keyword."""
    cur: ast.AST = target
    while isinstance(cur, ast.Subscript):
        cur = cur.value
    parts = _extract_attr_chain(cur)
    if not parts:
        return None
    for part in reversed(parts):
        if _name_has_any(part, keywords):
            return ".".join(parts)
    return None


def _find_unsanitized_raw_source(
    expr: ast.AST,
    aliases: dict[str, str],
    raw_tainted: set[str],
    sanitized: set[str],
) -> str | None:
    """Iteratively finds an unsanitized raw transcript/stdout reference in `expr`."""
    stack: list[ast.AST] = [expr]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Call):
            if _is_compactor_call(node, aliases) or _is_scalar_inspection_call(
                node, aliases
            ):
                continue
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "get"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and _is_raw_identifier(node.args[0].value)
            ):
                return node.args[0].value
            stack.extend(node.args)
            stack.extend(kw.value for kw in node.keywords)
            stack.append(node.func)
            continue
        if isinstance(node, ast.Subscript):
            if _is_bounded_slice(node.slice, aliases):
                continue
            if (
                isinstance(node.slice, ast.Constant)
                and isinstance(node.slice.value, str)
                and _is_raw_identifier(node.slice.value)
            ):
                return node.slice.value
            stack.append(node.value)
            stack.append(node.slice)
            continue
        if isinstance(node, ast.Name):
            if node.id in sanitized:
                continue
            if node.id in raw_tainted or _is_raw_identifier(node.id):
                return node.id
            continue
        if isinstance(node, ast.Attribute):
            if _is_raw_identifier(node.attr):
                return node.attr
            stack.append(node.value)
            continue
        stack.extend(ast.iter_child_nodes(node))
    return None


def _expr_is_sanitized(
    expr: ast.AST,
    aliases: dict[str, str],
    sanitized: set[str],
) -> bool:
    """Returns True when `expr` is produced by a compactor, scalar builtin, or bounded slice."""
    if isinstance(expr, ast.Call) and (
        _is_compactor_call(expr, aliases) or _is_scalar_inspection_call(expr, aliases)
    ):
        return True
    if isinstance(expr, ast.Subscript) and _is_bounded_slice(expr.slice, aliases):
        return True
    if isinstance(expr, ast.Name) and expr.id in sanitized:
        return True
    return False


def _iter_assignment_pairs(
    target: ast.AST,
    value: ast.AST,
) -> list[tuple[ast.AST, ast.AST]]:
    """Iteratively pairs tuple/list destructuring targets with RHS expressions."""
    pairs: list[tuple[ast.AST, ast.AST]] = []
    stack: list[tuple[ast.AST, ast.AST]] = [(target, value)]
    while stack:
        cur_t, cur_v = stack.pop()
        if isinstance(cur_t, (ast.Tuple, ast.List)):
            has_starred = any(isinstance(e, ast.Starred) for e in cur_t.elts)
            if (
                not has_starred
                and isinstance(cur_v, (ast.Tuple, ast.List))
                and not any(isinstance(e, ast.Starred) for e in cur_v.elts)
                and len(cur_t.elts) == len(cur_v.elts)
            ):
                for t_elt, v_elt in reversed(list(zip(cur_t.elts, cur_v.elts))):
                    stack.append((t_elt, v_elt))
            else:
                for t_elt in reversed(cur_t.elts):
                    unwrapped = t_elt.value if isinstance(t_elt, ast.Starred) else t_elt
                    stack.append((unwrapped, cur_v))
        else:
            pairs.append((cur_t, cur_v))
    return pairs


def _check_orc04_in_scope(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    rel_path: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Checks ORC04: raw transcript/stdout appended directly to orchestrator state."""
    findings: list[Finding] = []
    raw_tainted: set[str] = set()
    sanitized: set[str] = set()

    for stmt in _iter_scope_stmts(stmts):
        sink_checks: list[tuple[str, ast.AST]] = []

        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                for leaf_tgt, leaf_val in _iter_assignment_pairs(tgt, stmt.value):
                    raw_hit = _find_unsanitized_raw_source(
                        leaf_val, aliases, raw_tainted, sanitized
                    )
                    is_clean = _expr_is_sanitized(leaf_val, aliases, sanitized)
                    matched_sink = _target_matches_keywords(
                        leaf_tgt, ORCH_STATE_KEYWORDS
                    )
                    if matched_sink is not None and raw_hit is not None:
                        sink_checks.append((matched_sink, leaf_val))
                    if isinstance(leaf_tgt, ast.Name):
                        if raw_hit is not None:
                            raw_tainted.add(leaf_tgt.id)
                            sanitized.discard(leaf_tgt.id)
                        elif is_clean:
                            sanitized.add(leaf_tgt.id)
                            raw_tainted.discard(leaf_tgt.id)
                        else:
                            raw_tainted.discard(leaf_tgt.id)
                            sanitized.discard(leaf_tgt.id)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            for leaf_tgt, leaf_val in _iter_assignment_pairs(stmt.target, stmt.value):
                raw_hit = _find_unsanitized_raw_source(
                    leaf_val, aliases, raw_tainted, sanitized
                )
                is_clean = _expr_is_sanitized(leaf_val, aliases, sanitized)
                matched_sink = _target_matches_keywords(leaf_tgt, ORCH_STATE_KEYWORDS)
                if matched_sink is not None and raw_hit is not None:
                    sink_checks.append((matched_sink, leaf_val))
                if isinstance(leaf_tgt, ast.Name):
                    if raw_hit is not None:
                        raw_tainted.add(leaf_tgt.id)
                        sanitized.discard(leaf_tgt.id)
                    elif is_clean:
                        sanitized.add(leaf_tgt.id)
                        raw_tainted.discard(leaf_tgt.id)
                    else:
                        raw_tainted.discard(leaf_tgt.id)
                        sanitized.discard(leaf_tgt.id)
        elif isinstance(stmt, ast.AugAssign):
            matched_sink = _target_matches_keywords(stmt.target, ORCH_STATE_KEYWORDS)
            if matched_sink is not None:
                sink_checks.append((matched_sink, stmt.value))
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            if (
                isinstance(call.func, ast.Attribute)
                and call.func.attr in STATE_MUTATING_METHODS
            ):
                matched_sink = _target_matches_keywords(
                    call.func.value, ORCH_STATE_KEYWORDS
                )
                if matched_sink is not None:
                    for expr in (*call.args, *(kw.value for kw in call.keywords)):
                        sink_checks.append((matched_sink, expr))

        for sink_name, expr in sink_checks:
            offender = _find_unsanitized_raw_source(
                expr, aliases, raw_tainted, sanitized
            )
            if offender is not None:
                findings.append(
                    _make_finding(
                        "ERROR",
                        "ORC04",
                        "W5-AgentHarness",
                        f"{rel_path}:{stmt.lineno}",
                        (
                            f"Raw output `{offender}` is appended directly into orchestrator "
                            f"state `{sink_name}` without compaction or handoff extraction."
                        ),
                        (
                            "Compact or parse the worker result with `extract_handoff(...)`, "
                            "`summarize_*`, `compact_*`, or a bounded slice `[:N]` before "
                            "adding it to orchestrator context, and log raw output out-of-band."
                        ),
                        strict=strict,
                        span_start=stmt.lineno,
                        span_end=getattr(stmt, "end_lineno", stmt.lineno),
                    )
                )
                break
    return findings


def _expr_has_bulk_traversal(
    expr: ast.AST,
    aliases: dict[str, str],
    bulk_vars: set[str],
) -> bool:
    """Returns True when `expr` invokes `os.walk`/`rglob`/`glob`/`listdir` or references one."""
    for node in _iter_expr_nodes(expr):
        if isinstance(node, ast.Name) and node.id in bulk_vars:
            return True
        if isinstance(node, ast.Call):
            target = _resolve_call_target(node.func, aliases)
            if target in BULK_TRAVERSAL_TARGETS:
                return True
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr in BULK_TRAVERSAL_METHODS
            ):
                return True
    return False


def _expr_has_content_read(expr: ast.AST, aliases: dict[str, str]) -> bool:
    """Returns True when `expr` reads file contents via `read_text`/`read_bytes`/`open`."""
    for node in _iter_expr_nodes(expr):
        if not isinstance(node, ast.Call):
            continue
        target = _resolve_call_target(node.func, aliases)
        if target in {"open", "io.open", "builtins.open"}:
            return True
        if isinstance(node.func, ast.Attribute) and node.func.attr in CONTENT_READ_METHODS:
            return True
    return False


def _target_root_var_name(target: ast.AST) -> str | None:
    """Returns the root local variable name of an assignment/mutation target."""
    cur: ast.AST = target
    while isinstance(cur, ast.Subscript):
        cur = cur.value
    if isinstance(cur, ast.Name):
        return cur.id
    return None


def _block_bulk_read_targets(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
) -> tuple[str | None, set[str]]:
    """Returns `(direct_sink_hit, accumulated_buffer_vars)` if `stmts` reads file contents."""
    has_read = False
    sink_hit: str | None = None
    accum_vars: set[str] = set()
    for stmt in _iter_scope_stmts(stmts):
        for expr in _stmt_header_exprs(stmt):
            if _expr_has_content_read(expr, aliases):
                has_read = True
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                hit = _target_matches_keywords(tgt, ORC06_SINK_KEYWORDS)
                if hit is not None:
                    sink_hit = hit
                elif isinstance(tgt, (ast.Name, ast.Subscript)):
                    root = _target_root_var_name(tgt)
                    if root is not None:
                        accum_vars.add(root)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            hit = _target_matches_keywords(stmt.target, ORC06_SINK_KEYWORDS)
            if hit is not None:
                sink_hit = hit
            elif isinstance(stmt.target, (ast.Name, ast.Subscript)):
                root = _target_root_var_name(stmt.target)
                if root is not None:
                    accum_vars.add(root)
        elif isinstance(stmt, ast.AugAssign):
            hit = _target_matches_keywords(stmt.target, ORC06_SINK_KEYWORDS)
            if hit is not None:
                sink_hit = hit
            else:
                root = _target_root_var_name(stmt.target)
                if root is not None:
                    accum_vars.add(root)
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            if (
                isinstance(call.func, ast.Attribute)
                and call.func.attr in STATE_MUTATING_METHODS
            ):
                hit = _target_matches_keywords(call.func.value, ORC06_SINK_KEYWORDS)
                if hit is not None:
                    sink_hit = hit
                else:
                    root = _target_root_var_name(call.func.value)
                    if root is not None:
                        accum_vars.add(root)
    if not has_read:
        return None, set()
    return sink_hit, accum_vars


def _expr_references_bulk_content(
    expr: ast.AST,
    aliases: dict[str, str],
    bulk_content_vars: set[str],
) -> str | None:
    """Iteratively finds an uncompacted reference to a bulk-read buffer in `expr`."""
    if not bulk_content_vars:
        return None
    stack: list[ast.AST] = [expr]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Call):
            if _is_compactor_call(node, aliases) or _is_scalar_inspection_call(
                node, aliases
            ):
                continue
            stack.extend(node.args)
            stack.extend(kw.value for kw in node.keywords)
            stack.append(node.func)
            continue
        if isinstance(node, ast.Subscript) and _is_bounded_slice(node.slice, aliases):
            continue
        if isinstance(node, ast.Name) and node.id in bulk_content_vars:
            return node.id
        stack.extend(ast.iter_child_nodes(node))
    return None


def _expr_comprehension_bulk_read(
    expr: ast.AST,
    aliases: dict[str, str],
    bulk_vars: set[str],
) -> bool:
    """Returns True when `expr` contains a comprehension reading bulk-traversed files."""
    for node in _iter_expr_nodes(expr):
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            elt_read = _expr_has_content_read(node.elt, aliases)
            bulk_gen = any(
                _expr_has_bulk_traversal(g.iter, aliases, bulk_vars)
                for g in node.generators
            )
            if elt_read and bulk_gen:
                return True
        elif isinstance(node, ast.DictComp):
            val_read = _expr_has_content_read(node.value, aliases) or _expr_has_content_read(
                node.key, aliases
            )
            bulk_gen = any(
                _expr_has_bulk_traversal(g.iter, aliases, bulk_vars)
                for g in node.generators
            )
            if val_read and bulk_gen:
                return True
    return False


def _check_orc06_in_scope(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    rel_path: str,
    *,
    strict: bool,
) -> list[Finding]:
    """Checks ORC06: inline bulk file traversal reading contents into orchestrator context."""
    findings: list[Finding] = []
    bulk_vars: set[str] = set()
    bulk_content_vars: set[str] = set()
    stack: list[ast.stmt] = list(reversed(stmts))

    while stack:
        stmt = stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue

        if isinstance(stmt, (ast.For, ast.AsyncFor)):
            if _expr_has_bulk_traversal(stmt.iter, aliases, bulk_vars):
                sink, accum_vars = _block_bulk_read_targets(stmt.body, aliases)
                if sink is not None:
                    findings.append(
                        _make_finding(
                            "WARNING",
                            "ORC06",
                            "W5-AgentHarness",
                            f"{rel_path}:{stmt.lineno}",
                            (
                                f"Orchestrator loop performs bulk file traversal and reads file "
                                f"contents directly into `{sink}`."
                            ),
                            (
                                "Delegate repository scanning to a scoped worker or deterministic "
                                "CLI indexer and pass only compact summaries or pointers into the "
                                "orchestrator context."
                            ),
                            strict=strict,
                            span_start=stmt.lineno,
                            span_end=getattr(stmt, "end_lineno", stmt.lineno),
                        )
                    )
                    continue
                if accum_vars:
                    bulk_content_vars.update(accum_vars)
                    continue
            for block in reversed(_child_stmt_blocks(stmt)):
                for child in reversed(block):
                    stack.append(child)
            continue

        if isinstance(stmt, ast.While):
            if _expr_has_bulk_traversal(stmt.test, aliases, bulk_vars) or any(
                _expr_has_bulk_traversal(e, aliases, bulk_vars)
                for inner in _iter_scope_stmts(stmt.body)
                for e in _stmt_header_exprs(inner)
            ):
                sink, accum_vars = _block_bulk_read_targets(stmt.body, aliases)
                if sink is not None:
                    findings.append(
                        _make_finding(
                            "WARNING",
                            "ORC06",
                            "W5-AgentHarness",
                            f"{rel_path}:{stmt.lineno}",
                            (
                                f"Orchestrator `while` loop reads bulk-traversed files directly "
                                f"into `{sink}`."
                            ),
                            (
                                "Delegate bulk file ingestion to a scoped worker or deterministic "
                                "tool so the orchestrator preserves working memory."
                            ),
                            strict=strict,
                            span_start=stmt.lineno,
                            span_end=getattr(stmt, "end_lineno", stmt.lineno),
                        )
                    )
                    continue
                if accum_vars:
                    bulk_content_vars.update(accum_vars)
                    continue

        sink_target: str | None = None
        rhs_list: list[ast.AST] = []
        if isinstance(stmt, ast.Assign):
            is_bulk_comp = _expr_comprehension_bulk_read(
                stmt.value, aliases, bulk_vars
            )
            if _expr_has_bulk_traversal(stmt.value, aliases, bulk_vars):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        bulk_vars.add(tgt.id)
            for tgt in stmt.targets:
                hit = _target_matches_keywords(tgt, ORC06_SINK_KEYWORDS)
                if hit is not None:
                    sink_target = hit
                    rhs_list = [stmt.value]
                elif is_bulk_comp and isinstance(tgt, ast.Name):
                    bulk_content_vars.add(tgt.id)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            is_bulk_comp = _expr_comprehension_bulk_read(
                stmt.value, aliases, bulk_vars
            )
            if _expr_has_bulk_traversal(stmt.value, aliases, bulk_vars):
                if isinstance(stmt.target, ast.Name):
                    bulk_vars.add(stmt.target.id)
            hit = _target_matches_keywords(stmt.target, ORC06_SINK_KEYWORDS)
            if hit is not None:
                sink_target = hit
                rhs_list = [stmt.value]
            elif is_bulk_comp and isinstance(stmt.target, ast.Name):
                bulk_content_vars.add(stmt.target.id)
        elif isinstance(stmt, ast.AugAssign):
            hit = _target_matches_keywords(stmt.target, ORC06_SINK_KEYWORDS)
            if hit is not None:
                sink_target = hit
                rhs_list = [stmt.value]
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            call = stmt.value
            if (
                isinstance(call.func, ast.Attribute)
                and call.func.attr in STATE_MUTATING_METHODS
            ):
                hit = _target_matches_keywords(call.func.value, ORC06_SINK_KEYWORDS)
                if hit is not None:
                    sink_target = hit
                    rhs_list = [*call.args, *(kw.value for kw in call.keywords)]

        if sink_target is not None:
            comp_hit = any(
                _expr_comprehension_bulk_read(expr, aliases, bulk_vars)
                for expr in rhs_list
            )
            buf_hit = next(
                (
                    buf_name
                    for expr in rhs_list
                    if (
                        buf_name := _expr_references_bulk_content(
                            expr, aliases, bulk_content_vars
                        )
                    )
                    is not None
                ),
                None,
            )
            if comp_hit or buf_hit is not None:
                detail = (
                    f"Orchestrator ingests bulk-read buffer `{buf_hit}` directly into `{sink_target}`."
                    if buf_hit is not None
                    else (
                        f"Orchestrator comprehension bulk-reads repository files directly "
                        f"into `{sink_target}`."
                    )
                )
                findings.append(
                    _make_finding(
                        "WARNING",
                        "ORC06",
                        "W5-AgentHarness",
                        f"{rel_path}:{stmt.lineno}",
                        detail,
                        (
                            "Offload bulk file reading to a scoped worker or deterministic CLI tool "
                            "and ingest only compact structured outputs into orchestrator state."
                        ),
                        strict=strict,
                        span_start=stmt.lineno,
                        span_end=getattr(stmt, "end_lineno", stmt.lineno),
                    )
                )

        for block in reversed(_child_stmt_blocks(stmt)):
            for child in reversed(block):
                stack.append(child)
    return findings


def _span_intersects(
    start_line: int,
    end_line: int,
    changed_lines: set[int] | None,
) -> bool:
    """Returns True when `changed_lines` is None or overlaps `[start_line, end_line]`."""
    if changed_lines is None:
        return True
    hi = max(start_line, end_line)
    return any(start_line <= ln <= hi for ln in changed_lines)


def _iter_function_scopes(
    tree: ast.Module,
) -> list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, bool, bool]]:
    """Iteratively collects `(fn_node, is_method, class_is_orchestrator)` tuples."""
    result: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, bool, bool]] = []
    # Stack items: (node, inside_class, class_is_orch)
    stack: list[tuple[ast.AST, bool, bool]] = [(tree, False, False)]
    while stack:
        node, in_class, class_is_orch = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result.append((node, in_class, class_is_orch))
            for child in reversed(node.body):
                stack.append((child, False, False))
        elif isinstance(node, ast.ClassDef):
            is_orch_cls = (
                class_is_orch
                or _name_has_any(node.name, ORCH_ROLE_KEYWORDS)
                or _is_orchestrator_decorator(node.decorator_list)
            )
            for child in reversed(node.body):
                stack.append((child, True, is_orch_cls))
        elif isinstance(node, ast.Module):
            for child in reversed(node.body):
                stack.append((child, False, False))
        elif isinstance(node, ast.stmt):
            for block in reversed(_child_stmt_blocks(node)):
                for child in reversed(block):
                    stack.append((child, in_class, class_is_orch))
    result.sort(key=lambda item: (item[0].lineno, item[0].col_offset))
    return result


def _read_python_source(full_path: Path, rel_posix_path: str) -> str:
    """Reads strict UTF-8 Python source, cleanly stripping an optional UTF-8 BOM."""
    try:
        raw_bytes = full_path.read_bytes()
        text = raw_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise OrchestrationUsageError(
            "SOURCE_UNREADABLE",
            f"Unable to read Python source file {rel_posix_path}: {err}",
            "Ensure all audited source files are readable UTF-8 text.",
        ) from err
    return text.removeprefix("\ufeff")


def _audit_python_file(
    repo: Path,
    rel_posix_path: str,
    *,
    exempt_paths: Sequence[str],
    changed_lines: set[int] | None,
    strict: bool,
) -> list[Finding]:
    """Parses and audits one Python file for AST rules ORC02, ORC03, ORC04, and ORC06."""
    if _matches_any_glob(rel_posix_path, exempt_paths):
        return []

    full_path = repo / rel_posix_path
    source = _read_python_source(full_path, rel_posix_path)

    try:
        tree = ast.parse(source, filename=rel_posix_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        lineno = getattr(err, "lineno", None) or 1
        detail = getattr(err, "msg", str(err))
        raise OrchestrationUsageError(
            "SYNTAX_ERROR",
            f"Python parse error in {rel_posix_path}:{lineno}: {detail}",
            f"Fix the Python syntax or encoding error in `{rel_posix_path}` before re-running.",
        ) from err

    module_aliases = _collect_imports(tree.body)
    module_bounded_vars, module_unbounded_vars = _collect_concurrency_vars(
        tree.body, module_aliases
    )
    wrappers = _find_forwarding_wrappers(tree, module_aliases)
    file_is_orch = _name_has_any(Path(rel_posix_path).stem, ORCH_ROLE_KEYWORDS)

    raw_findings: list[Finding] = []

    # Module-level scope checks.
    raw_findings.extend(
        _check_orc02_calls_in_scope(
            tree.body,
            module_aliases,
            rel_posix_path,
            kwarg_param_name=None,
            wrappers=wrappers,
            strict=strict,
        )
    )
    raw_findings.extend(
        _check_orc03_fanout_in_scope(
            tree.body,
            module_aliases,
            rel_posix_path,
            bounded_vars=module_bounded_vars,
            unbounded_vars=module_unbounded_vars,
            wrappers=wrappers,
            strict=strict,
        )
    )
    mod_has_dispatch = any(
        _is_dispatch_call(c, module_aliases, wrappers)
        for c in _iter_scope_calls(tree.body)
    )
    if file_is_orch or mod_has_dispatch:
        raw_findings.extend(
            _check_orc04_in_scope(tree.body, module_aliases, rel_posix_path, strict=strict)
        )
    if file_is_orch:
        raw_findings.extend(
            _check_orc06_in_scope(tree.body, module_aliases, rel_posix_path, strict=strict)
        )

    # Function/method scopes.
    for fn, is_method, class_is_orch in _iter_function_scopes(tree):
        fn_aliases = dict(module_aliases)
        fn_aliases.update(_collect_imports(fn.body))
        local_bounded, local_unbounded = _collect_concurrency_vars(fn.body, fn_aliases)
        fn_bounded = (set(module_bounded_vars) - local_unbounded) | local_bounded
        fn_unbounded = (set(module_unbounded_vars) - local_bounded) | local_unbounded
        for arg in (
            *fn.args.posonlyargs,
            *fn.args.args,
            *fn.args.kwonlyargs,
        ):
            if _is_concurrency_bound_name(arg.arg):
                fn_bounded.add(arg.arg)
        kw_param = fn.args.kwarg.arg if fn.args.kwarg else None

        raw_findings.extend(
            _check_orc02_calls_in_scope(
                fn.body,
                fn_aliases,
                rel_posix_path,
                kwarg_param_name=kw_param,
                wrappers=wrappers,
                strict=strict,
            )
        )
        raw_findings.extend(
            _check_orc03_fanout_in_scope(
                fn.body,
                fn_aliases,
                rel_posix_path,
                bounded_vars=fn_bounded,
                unbounded_vars=fn_unbounded,
                wrappers=wrappers,
                strict=strict,
            )
        )
        raw_findings.extend(
            _check_orc03_recursion(
                fn,
                fn_aliases,
                rel_posix_path,
                is_method=is_method,
                wrappers=wrappers,
                strict=strict,
            )
        )

        fn_is_orch_role = (
            file_is_orch
            or class_is_orch
            or _name_has_any(fn.name, ORCH_ROLE_KEYWORDS)
            or _is_orchestrator_decorator(fn.decorator_list)
        )
        fn_has_dispatch = any(
            _is_dispatch_call(c, fn_aliases, wrappers)
            for c in _iter_scope_calls(fn.body)
        )
        if fn_is_orch_role or fn_has_dispatch:
            raw_findings.extend(
                _check_orc04_in_scope(fn.body, fn_aliases, rel_posix_path, strict=strict)
            )
        if fn_is_orch_role:
            raw_findings.extend(
                _check_orc06_in_scope(fn.body, fn_aliases, rel_posix_path, strict=strict)
            )

    return [
        f
        for f in raw_findings
        if _span_intersects(f.span_start, f.span_end, changed_lines)
    ]


def _in_skip_dir(rel_posix_path: str) -> bool:
    """Returns True when any parent directory segment belongs to `SKIP_DIRS`."""
    return any(part in SKIP_DIRS for part in Path(rel_posix_path).parts[:-1])


def _discover_python_files(repo: Path) -> list[str]:
    """Walks `repo` returning sorted repo-relative `.py` paths with symlink safety."""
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
    """Selects repo-relative `.py` files to audit, skipping `SKIP_DIRS` consistently."""
    if diff_line_map is None:
        return _discover_python_files(repo)
    return sorted(
        path
        for path in diff_line_map
        if path.endswith(".py") and not _in_skip_dir(path)
    )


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
    """Audits a repository and orchestration manifest and returns a structured report.

    Args:
        repo: The root directory of the repository to audit.
        explicit_manifest: Optional. The path to `orchestration.json`. Defaults
            to `None`, which auto-discovers `<repo>/orchestration.json` if
            present.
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
        OrchestrationUsageError: If `repo` is not an existing directory, the
            manifest is missing or invalid, git diff discovery fails, or
            `changed_files_csv` contains invalid paths.
    """
    if not repo.is_dir():
        raise OrchestrationUsageError(
            "REPO_NOT_FOUND",
            "Target repository directory does not exist.",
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
        findings.extend(
            _audit_manifest_rules(manifest, manifest_display, repo, strict=strict)
        )

    exempt_paths = list(manifest.get("exempt_paths", [])) if manifest else []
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
        description=(
            "Deterministic read-only auditor for orchestrator working-memory "
            "budgets and multi-agent topologies (ORC01-ORC06)."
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
        help="Path to `orchestration.json` (auto-discovers `<repo>/orchestration.json` when omitted).",
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help="Audit only changed/untracked Python files and overlapping spans relative to `--base-ref`.",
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
    """Runs the orchestration budget audit CLI and writes the formatted report.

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
    except OrchestrationUsageError as err:
        return _emit_exit2(err.code, err.message, err.instruction, as_json=as_json)

    if as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
