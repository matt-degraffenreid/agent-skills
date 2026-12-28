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
"""Audits ADRs, tech-radar policies, fitness checks, and DIP boundaries (ADR01-ADR06).

Enforces evolutionary architecture and ADR governance rules:
  ADR01  Malformed or incomplete ADR filename, numbering, status, or core sections
  ADR02  Broken, self-referencing, or one-way Supersedes / Superseded-by link
  ADR03  Immutable Accepted ADR deleted or Decision body modified in git diff
  ADR04  Retired technology (Default/Trial/Retire) reintroduced in deps/imports
  ADR05  Unbacked Accepted ADR fitness_check / Fitness Function path claim
  ADR06  Inverted Dependency (DIP) violation in high-level domain modules

Typical usage example:

    python3 -B check_adr_fitness.py . --strict --json
    python3 -B check_adr_fitness.py . --adr-dir docs/adr --radar tech_radar.json --json
    python3 -B check_adr_fitness.py . --diff-only --base-ref HEAD --strict --json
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
import tomllib
from typing import Any, NoReturn

TOOL_NAME = "check_adr_fitness"
DEFAULT_RADAR_NAME = "tech_radar.json"
DEFAULT_POLICY_NAMES: tuple[str, ...] = (
    "adr_policy.json",
    "fitness_policy.json",
)
AUTO_ADR_DIRS: tuple[str, ...] = (
    "docs/adr",
    "docs/adrs",
    "adr",
    "adrs",
    "doc/adr",
)
EXEMPT_ADR_FILENAMES: frozenset[str] = frozenset({
    "readme.md",
    "index.md",
    "template.md",
})
DEFAULT_HIGH_LEVEL_PATHS: tuple[str, ...] = (
    "domain",
    "core",
    "use_cases",
    "application",
)
DEFAULT_FORBIDDEN_CONCRETE_IMPORTS: tuple[str, ...] = (
    "adapters",
    "infra",
    "infrastructure",
    "persistence",
    "db",
)
DEFAULT_ALLOWED_PORTS: tuple[str, ...] = (
    "ports",
    "interfaces",
    "protocols",
)
DEFAULT_COMPOSITION_ROOT_DIRS: frozenset[str] = frozenset({
    "wiring",
    "bootstrap",
    "composition",
})
DEFAULT_COMPOSITION_ROOT_FILES: frozenset[str] = frozenset({
    "factory.py",
    "main.py",
    "di.py",
})
VALID_RADAR_RINGS: frozenset[str] = frozenset({
    "default",
    "trial",
    "retire",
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

ADR_FILENAME_RE = re.compile(r"^(\d{4})-[a-z0-9][a-z0-9-]*\.md$")
ADR_CANDIDATE_NAME_RE = re.compile(r"^(?:\d+-|adr[-_])", re.IGNORECASE)
FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
TABLE_SEP_CELL_RE = re.compile(r"^:?-{2,}:?$")
MD_BULLET_PREFIX_RE = re.compile(r"^\s*[-*+]\s+")
MD_WRAPPED_KV_COLON_RE = re.compile(
    r"^(?P<open>\*\*|__|[*_`])"
    r"(?P<key>[A-Za-z][A-Za-z0-9 _-]{0,30}?)"
    r"(?:(?P=open)\s*:\s*|:\s*(?P=open)\s*)"
    r"(?P<val>.*)$"
)
MD_PLAIN_KV_COLON_RE = re.compile(
    r"^(?P<key>[A-Za-z][A-Za-z0-9 _-]{0,30}?)\s*:\s*(?P<val>.*)$"
)
MD_COLONLESS_LINK_RE = re.compile(
    r"^(?:(?P<open>\*\*|__|[*_`]))?"
    r"(?P<key>superseded\s+by|supersedes)"
    r"(?(open)(?P=open))\s+(?P<val>.+)$",
    re.IGNORECASE,
)
LEADING_EMPH_SUPERSEDED_RE = re.compile(
    r"^(?P<open>\*\*|__|[*_`])(superseded)(?P=open)(?=\s+by\b)",
    re.IGNORECASE,
)
TOML_TABLE_HEADER_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")
STATUS_PROPOSED_RE = re.compile(r"^proposed$", re.IGNORECASE)
STATUS_ACCEPTED_RE = re.compile(r"^accepted$", re.IGNORECASE)
STATUS_DEPRECATED_RE = re.compile(r"^deprecated$", re.IGNORECASE)
STATUS_SUPERSEDED_RE = re.compile(
    r"^superseded(?:\s+by(?:\s*:\s*|\s+)(.+))?$",
    re.IGNORECASE,
)
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
ADR_PREFIX_NUM_RE = re.compile(r"\badr[-_\s]?(\d{4})\b", re.IGNORECASE)
BARE_FOUR_DIGIT_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(\d{4})(?!-\d{2}-\d{2}\b)(?!\d)"
)
LINK_HREF_NUM_RE = re.compile(r"(?:^|/)(\d{4})-[a-z0-9][a-z0-9-]*\.md$", re.IGNORECASE)
PEP503_RE = re.compile(r"[-_.]+")
SEGMENT_NORM_RE = re.compile(r"[-_]+")
REQ_PKG_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
WIN_ABS_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
TRAILING_LINE_RE = re.compile(r":\d+$")
PLACEHOLDER_TOKEN_RE = re.compile(
    r"\b(?:tbd|todo|none|n/a|pending|wip|unimplemented)\b",
    re.IGNORECASE,
)
PATH_EXT_RE = re.compile(
    r"^[A-Za-z0-9_./-]+\.(?:py|sh|bash|js|ts|tsx|jsx|go|rb|rs|sql|json|ya?ml|toml|txt|md|cfg|ini|xml)$",
    re.IGNORECASE,
)
URL_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://|^mailto:", re.IGNORECASE)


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
    """Represents a single deterministic ADR, fitness, or DIP audit finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `ADR01` through `ADR06`.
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
class ParsedAdr:
    """Holds the parsed structure of a single ADR Markdown file.

    Attributes:
        status: The normalized ADR status value, or None if missing or invalid.
        raw_status: The raw status text extracted from the document, or None if
            absent.
        status_line: The 1-based line number of the status declaration, or None
            if absent.
        sections: A mapping of normalized section headings to `(line_number,
            body_text)` tuples.
        superseded_by: A tuple of normalized four-digit ADR IDs referenced as
            superseding this record.
        superseded_by_invalid: A tuple of `(line_number, raw_reference)` pairs
            for malformed `Superseded-by` links.
        supersedes: A tuple of normalized four-digit ADR IDs superseded by this
            record.
        supersedes_invalid: A tuple of `(line_number, raw_reference)` pairs for
            malformed `Supersedes` links.
        fitness_claims: A tuple of `(line_number, claim_text)` pairs extracted
            from fitness-check metadata or sections.
    """

    status: str | None
    raw_status: str | None
    status_line: int | None
    sections: dict[str, tuple[int, str]]
    superseded_by: tuple[str, ...]
    superseded_by_invalid: tuple[tuple[int | None, str], ...]
    supersedes: tuple[str, ...]
    supersedes_invalid: tuple[tuple[int | None, str], ...]
    fitness_claims: tuple[tuple[int | None, str], ...]


@dataclasses.dataclass(frozen=True)
class AdrRecord:
    """Associates a parsed ADR document with its file metadata.

    Attributes:
        path: The resolved filesystem path to the ADR Markdown file.
        display_path: The portable relative POSIX path shown in reports.
        filename: The base filename of the ADR Markdown file.
        adr_id: The four-digit ADR sequence number parsed from the filename, or
            None if the filename does not match the expected pattern.
        parsed: The parsed ADR structure for the file.
    """

    path: pathlib.Path
    display_path: str
    filename: str
    adr_id: str | None
    parsed: ParsedAdr


@dataclasses.dataclass(frozen=True)
class TechRadar:
    """Stores loaded `tech_radar.json` retirement rules.

    Attributes:
        path: The resolved filesystem path to the tech-radar file.
        display_path: The portable relative POSIX path shown in reports.
        retired_packages: A frozenset of PEP 503-normalized retired package
            names.
        retired_imports: A tuple of normalized dotted import segment tuples for
            retired technologies.
        retired_labels: A mapping from normalized package or import keys to
            their human-readable technology names.
    """

    path: pathlib.Path
    display_path: str
    retired_packages: frozenset[str]
    retired_imports: tuple[tuple[str, ...], ...]
    retired_labels: dict[str, str]


@dataclasses.dataclass(frozen=True)
class DipRule:
    """Defines a single Dependency Inversion Principle boundary rule.

    Attributes:
        high_level_paths: A tuple of path prefixes or globs identifying
            high-level domain modules.
        forbidden_concrete_imports: A tuple of concrete module prefixes
            forbidden inside high-level modules.
        allowed_ports: A tuple of abstract port or protocol module prefixes
            permitted inside high-level modules.
        exempt_paths: A tuple of path prefixes or globs exempt from this rule.
    """

    high_level_paths: tuple[str, ...]
    forbidden_concrete_imports: tuple[str, ...]
    allowed_ports: tuple[str, ...]
    exempt_paths: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class AdrPolicy:
    """Stores loaded `adr_policy.json` or default DIP policy settings.

    Attributes:
        path: The resolved filesystem path to the policy file, or None when
            using built-in defaults.
        display_path: The portable relative POSIX path shown in reports, or
            None when using built-in defaults.
        dip_rules: A tuple of DIP boundary rules to enforce.
        composition_roots: A tuple of path prefixes or globs identifying
            composition-root modules exempt from DIP checks.
    """

    path: pathlib.Path | None
    display_path: str | None
    dip_rules: tuple[DipRule, ...]
    composition_roots: tuple[str, ...]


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


def _normalize_pep503(name: str) -> str:
    """Normalizes a Python distribution name per PEP 503."""
    return PEP503_RE.sub("-", name.strip()).lower()


def _normalize_import_segments(raw: str) -> tuple[str, ...]:
    """Normalizes a dotted import or package name into segment tuples."""
    cleaned = raw.strip().replace("\\", "/").strip("/")
    if cleaned.endswith(".py"):
        cleaned = cleaned[:-3]
    cleaned = cleaned.replace("/", ".")
    parts = [SEGMENT_NORM_RE.sub("-", p).lower() for p in cleaned.split(".") if p]
    return tuple(parts)


def _normalize_posix(path_str: str) -> str:
    """Normalizes a relative path string to clean POSIX form."""
    clean = path_str.strip().replace("\\", "/")
    while clean.startswith("./"):
        clean = clean[2:]
    return clean.rstrip("/")


def _tokenize_glob(pattern: str) -> list[tuple[str, Any]]:
    """Tokenizes a normalized POSIX glob while collapsing redundant wildcards."""
    tokens: list[tuple[str, Any]] = []
    idx = 0
    length = len(pattern)
    while idx < length:
        ch = pattern[idx]
        if ch == "*":
            if idx + 1 < length and pattern[idx + 1] == "*":
                if idx + 2 < length and pattern[idx + 2] == "/":
                    if not tokens or tokens[-1] != ("**/", None):
                        tokens.append(("**/", None))
                    idx += 3
                    continue
                if not tokens or tokens[-1] != ("**", None):
                    tokens.append(("**", None))
                idx += 2
                continue
            if not tokens or tokens[-1] != ("*", None):
                tokens.append(("*", None))
            idx += 1
        elif ch == "?":
            tokens.append(("?", None))
            idx += 1
        elif ch == "[":
            close = pattern.find("]", idx + 1)
            if close == -1:
                tokens.append(("lit", ch))
                idx += 1
            else:
                body = pattern[idx + 1 : close]
                negated = body.startswith(("!", "^"))
                if negated:
                    body = body[1:]
                chars: set[str] = set()
                pos = 0
                while pos < len(body):
                    if pos + 2 < len(body) and body[pos + 1] == "-":
                        lo, hi = ord(body[pos]), ord(body[pos + 2])
                        if lo <= hi:
                            for code in range(lo, hi + 1):
                                chars.add(chr(code))
                        pos += 3
                    else:
                        chars.add(body[pos])
                        pos += 1
                tokens.append(("class", (negated, frozenset(chars))))
                idx = close + 1
        else:
            tokens.append(("lit", ch))
            idx += 1
    return tokens


def _glob_match(path: str, pattern: str) -> bool:
    """Polynomial O(N*M) DP POSIX glob matcher (immune to ReDoS backtracking)."""
    norm_pat = _normalize_posix(pattern)
    if not norm_pat:
        return path == ""
    tokens = _tokenize_glob(norm_pat)
    n = len(path)
    dp = [False] * (n + 1)
    dp[0] = True

    for kind, arg in tokens:
        nxt = [False] * (n + 1)
        if kind == "lit":
            for j in range(n):
                if dp[j] and path[j] == arg:
                    nxt[j + 1] = True
        elif kind == "?":
            for j in range(n):
                if dp[j] and path[j] != "/":
                    nxt[j + 1] = True
        elif kind == "class":
            negated, chars = arg
            for j in range(n):
                if dp[j] and path[j] != "/":
                    in_set = path[j] in chars
                    if (not in_set) if negated else in_set:
                        nxt[j + 1] = True
        elif kind == "*":
            for j in range(n + 1):
                if dp[j]:
                    nxt[j] = True
                if j < n and nxt[j] and path[j] != "/":
                    nxt[j + 1] = True
        elif kind == "**":
            seen = False
            for j in range(n + 1):
                if dp[j]:
                    seen = True
                if seen:
                    nxt[j] = True
        elif kind == "**/":
            seen = False
            for j in range(n + 1):
                if dp[j]:
                    nxt[j] = True
                    seen = True
                if seen and j > 0 and path[j - 1] == "/":
                    nxt[j] = True
        dp = nxt
        if not any(dp):
            return False
    return dp[n]


def _matches_path_rules(rel_posix: str, rules: Sequence[str]) -> bool:
    """Matches rel_posix against directory prefixes or POSIX glob rules."""
    norm = _normalize_posix(rel_posix)
    if not norm:
        return False
    for raw_rule in rules:
        rule = _normalize_posix(raw_rule)
        if not rule:
            continue
        if any(ch in rule for ch in ("*", "?", "[")):
            if _glob_match(norm, rule):
                return True
        else:
            if norm == rule or norm.startswith(f"{rule}/"):
                return True
    return False


def _read_utf8_bom_safe(fp: pathlib.Path, display_path: str) -> str:
    """Reads a file as UTF-8 stripping optional leading BOM, exit 2 on error."""
    try:
        raw_bytes = fp.read_bytes()
        text = raw_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read {display_path} as valid UTF-8: {err}",
            f"Ensure {display_path} is a readable UTF-8 encoded text file.",
        ) from err
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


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


def _check_symlink_escape(
    raw_path: pathlib.Path,
    audited_root: pathlib.Path,
    label: str,
    *,
    raw_root_abs: pathlib.Path | None = None,
) -> pathlib.Path:
    """Resolves raw_path and fails closed with SYMLINK_ESCAPE if a symlink escapes."""
    root_res = audited_root.resolve()
    lexical_abs = pathlib.Path(os.path.abspath(str(raw_path)))

    bases: list[pathlib.Path] = [root_res]
    if raw_root_abs is not None:
        raw_base = pathlib.Path(os.path.abspath(str(raw_root_abs)))
        if raw_base != root_res:
            bases.append(raw_base)

    within_audited_lexical = any(
        lexical_abs.is_relative_to(base) for base in bases
    )
    symlink_involved = raw_path.is_symlink()
    if not symlink_involved:
        for base in bases:
            try:
                rel_lex = lexical_abs.relative_to(base)
            except ValueError:
                continue
            cur = base
            for part in rel_lex.parts:
                cur = cur / part
                if cur.is_symlink():
                    symlink_involved = True
                    break
            if symlink_involved:
                break

    if symlink_involved or within_audited_lexical:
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

    if (symlink_involved or within_audited_lexical) and not resolved.is_relative_to(
        root_res
    ):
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


def _display_path_for(
    fp: pathlib.Path,
    target: pathlib.Path,
    secondary_roots: Sequence[pathlib.Path] = (),
) -> str:
    """Computes a portable relative POSIX path without leaking host paths."""
    resolved = fp.resolve(strict=False)
    target_res = target.resolve(strict=False)
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
    elif resolved.is_relative_to(target_res):
        return resolved.relative_to(target_res).as_posix()

    for sec in secondary_roots:
        sec_res = sec.resolve(strict=False)
        if sec_res.is_file():
            if resolved == sec_res:
                return resolved.name
        elif resolved.is_relative_to(sec_res):
            return f"{sec_res.name}/{resolved.relative_to(sec_res).as_posix()}"

    return resolved.name


def _discover_files(
    root: pathlib.Path,
    predicate: Any,
) -> list[pathlib.Path]:
    """Discovers regular files matching predicate skipping SKIP_DIRS/escaping links."""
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
            try:
                resolved = cand.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_file():
                continue
            if not resolved.is_relative_to(root_res):
                continue
            if predicate(resolved) and resolved not in seen:
                seen.add(resolved)
                found.append(resolved)
    return found


def _load_json_object(
    fp: pathlib.Path,
    display_path: str,
    label: str,
) -> dict[str, Any]:
    """Loads a strict RFC-8259 JSON object file (fail-closed exit 2)."""
    if not fp.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"{label} path is not a regular file: {display_path}",
            f"Pass a regular JSON file path for {label}.",
        )
    raw_text = _read_utf8_bom_safe(fp, display_path)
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
            f"{label} {display_path} root must be a JSON object.",
            f"Define {display_path} as a top-level JSON object.",
        )
    return parsed


def _load_tech_radar(
    radar_path: pathlib.Path,
    display_path: str,
) -> TechRadar:
    """Loads and validates tech_radar.json (ring-keyed or technologies list)."""
    parsed = _load_json_object(radar_path, display_path, "tech_radar.json")

    recognized_keys = VALID_RADAR_RINGS | {"technologies"}
    if not any(key in parsed for key in recognized_keys):
        raise FatalCliError(
            "INVALID_MANIFEST",
            (
                f"Tech radar {display_path} must define at least one of "
                "`default`, `trial`, `retire`, or `technologies`."
            ),
            (
                "Structure tech_radar.json with ring arrays (`default`/`trial`/`retire`) "
                "or a `technologies` array of `{name, ring}` objects."
            ),
        )

    retired_packages: set[str] = set()
    retired_imports_set: set[tuple[str, ...]] = set()
    retired_labels: dict[str, str] = {}

    def _register_retired(
        label: str,
        packages: Sequence[str],
        imports: Sequence[str],
    ) -> None:
        for pkg in packages:
            norm_pkg = _normalize_pep503(pkg)
            if norm_pkg:
                retired_packages.add(norm_pkg)
                retired_labels.setdefault(norm_pkg, label)
            seg = _normalize_import_segments(pkg)
            if seg:
                retired_imports_set.add(seg)
                retired_labels.setdefault(".".join(seg), label)
        for imp in imports:
            seg = _normalize_import_segments(imp)
            if seg:
                retired_imports_set.add(seg)
                retired_labels.setdefault(".".join(seg), label)

    for ring in ("default", "trial", "retire"):
        if ring not in parsed:
            continue
        entries = parsed[ring]
        if not isinstance(entries, list):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Tech radar {display_path} field `{ring}` must be a JSON list.",
                f"Set `{ring}` in {display_path} to a list of package names or objects.",
            )
        for idx, item in enumerate(entries):
            if isinstance(item, str):
                name = item.strip()
                if not name:
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        f"Tech radar {display_path} `{ring}[{idx}]` must be non-empty.",
                        f"Remove blank strings from `{ring}` in {display_path}.",
                    )
                if ring == "retire":
                    _register_retired(name, (name,), ())
            elif isinstance(item, dict):
                raw_name = item.get("name")
                if not isinstance(raw_name, str) or not raw_name.strip():
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        f"Tech radar {display_path} `{ring}[{idx}].name` must be a non-empty string.",
                        f"Provide a string `name` on every object inside `{ring}`.",
                    )
                name = raw_name.strip()
                pkgs = _validate_optional_str_list(
                    item, "packages", f"{display_path} `{ring}[{idx}]`"
                )
                imps = _validate_optional_str_list(
                    item, "imports", f"{display_path} `{ring}[{idx}]`"
                )
                if ring == "retire":
                    eff_pkgs = pkgs if pkgs else (name,)
                    _register_retired(name, eff_pkgs, imps)
            else:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Tech radar {display_path} `{ring}[{idx}]` must be a "
                        f"string or object (got {type(item).__name__})."
                    ),
                    f"Use strings or `{{name, packages, imports}}` objects in `{ring}`.",
                )

    if "technologies" in parsed:
        techs = parsed["technologies"]
        if not isinstance(techs, list):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Tech radar {display_path} field `technologies` must be a JSON list.",
                "Define `technologies` as a list of `{name, ring}` objects.",
            )
        for idx, entry in enumerate(techs):
            if not isinstance(entry, dict):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Tech radar {display_path} `technologies[{idx}]` must be "
                        f"a JSON object (got {type(entry).__name__})."
                    ),
                    "Represent every item in `technologies` as a JSON object.",
                )
            raw_name = entry.get("name")
            if not isinstance(raw_name, str) or not raw_name.strip():
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Tech radar {display_path} `technologies[{idx}].name` must be a non-empty string.",
                    "Provide a non-empty string `name` on each technology entry.",
                )
            raw_ring = entry.get("ring")
            if (
                not isinstance(raw_ring, str)
                or raw_ring.strip().lower() not in VALID_RADAR_RINGS
            ):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Tech radar {display_path} `technologies[{idx}].ring` must be "
                        "one of 'default', 'trial', or 'retire'."
                    ),
                    "Set `ring` to 'default', 'trial', or 'retire' for every technology.",
                )
            name = raw_name.strip()
            ring_val = raw_ring.strip().lower()
            pkgs = _validate_optional_str_list(
                entry, "packages", f"{display_path} `technologies[{idx}]`"
            )
            imps = _validate_optional_str_list(
                entry, "imports", f"{display_path} `technologies[{idx}]`"
            )
            if ring_val == "retire":
                if pkgs:
                    eff_pkgs = pkgs
                elif " " not in name:
                    eff_pkgs = (name,)
                else:
                    eff_pkgs = ()
                _register_retired(name, eff_pkgs, imps)

    return TechRadar(
        path=radar_path.resolve(),
        display_path=display_path,
        retired_packages=frozenset(retired_packages),
        retired_imports=tuple(sorted(retired_imports_set)),
        retired_labels=retired_labels,
    )


def _validate_optional_str_list(
    obj: dict[str, Any],
    key: str,
    context: str,
) -> tuple[str, ...]:
    """Validates an optional list-of-non-empty-strings field in a JSON object."""
    if key not in obj:
        return ()
    val = obj[key]
    if not isinstance(val, list) or not all(
        isinstance(item, str) and item.strip() for item in val
    ):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"{context} field `{key}` must be a list of non-empty strings.",
            f"Set `{key}` to a JSON array of non-empty strings.",
        )
    return tuple(item.strip() for item in val)


def _load_adr_policy(
    policy_path: pathlib.Path,
    display_path: str,
) -> AdrPolicy:
    """Loads and validates adr_policy.json / fitness_policy.json."""
    parsed = _load_json_object(policy_path, display_path, "adr_policy.json")

    if "dip_rules" not in parsed or not isinstance(parsed["dip_rules"], list):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Policy {display_path} must define a `dip_rules` list.",
            (
                "Add `\"dip_rules\": [{\"high_level_paths\": [...], "
                "\"forbidden_concrete_imports\": [...]}]` to the policy file."
            ),
        )

    top_comp_roots = _validate_optional_str_list(
        parsed, "composition_roots", f"Policy {display_path}"
    ) + _validate_optional_str_list(
        parsed, "exempt_paths", f"Policy {display_path}"
    )

    rules: list[DipRule] = []
    for idx, entry in enumerate(parsed["dip_rules"]):
        if not isinstance(entry, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Policy {display_path} `dip_rules[{idx}]` must be a JSON "
                    f"object (got {type(entry).__name__})."
                ),
                "Define every entry in `dip_rules` as a JSON object.",
            )
        ctx = f"Policy {display_path} `dip_rules[{idx}]`"
        if "high_level_paths" not in entry:
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"{ctx} is missing required field `high_level_paths`.",
                "Add `high_level_paths` as a list of relative directory or glob paths.",
            )
        high_level = _validate_optional_str_list(entry, "high_level_paths", ctx)
        if "forbidden_concrete_imports" not in entry:
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"{ctx} is missing required field `forbidden_concrete_imports`.",
                "Add `forbidden_concrete_imports` as a list of concrete module/path prefixes.",
            )
        forbidden = _validate_optional_str_list(
            entry, "forbidden_concrete_imports", ctx
        )
        if "allowed_ports" in entry:
            allowed = _validate_optional_str_list(entry, "allowed_ports", ctx)
        else:
            allowed = DEFAULT_ALLOWED_PORTS
        exempt = _validate_optional_str_list(
            entry, "composition_roots", ctx
        ) + _validate_optional_str_list(entry, "exempt_paths", ctx)
        rules.append(
            DipRule(
                high_level_paths=high_level,
                forbidden_concrete_imports=forbidden,
                allowed_ports=allowed,
                exempt_paths=exempt,
            )
        )

    return AdrPolicy(
        path=policy_path.resolve(),
        display_path=display_path,
        dip_rules=tuple(rules),
        composition_roots=top_comp_roots,
    )


def _default_adr_policy() -> AdrPolicy:
    """Returns default DIP policy used when adr_policy.json is absent."""
    return AdrPolicy(
        path=None,
        display_path=None,
        dip_rules=(
            DipRule(
                high_level_paths=DEFAULT_HIGH_LEVEL_PATHS,
                forbidden_concrete_imports=DEFAULT_FORBIDDEN_CONCRETE_IMPORTS,
                allowed_ports=DEFAULT_ALLOWED_PORTS,
                exempt_paths=(),
            ),
        ),
        composition_roots=(),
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


def _validate_base_ref_syntax(base_ref: str) -> str:
    """Rejects empty, whitespace-only, or leading-dash --base-ref values."""
    if not base_ref or not base_ref.strip() or base_ref.strip().startswith("-"):
        raise FatalCliError(
            "INVALID_BASE_REF",
            f"Invalid `--base-ref` value {base_ref!r}; must not be empty or start with '-'.",
            "Pass a valid git commit, tag, or branch ref (for example, HEAD or main) to --base-ref.",
        )
    if base_ref != base_ref.strip():
        raise FatalCliError(
            "INVALID_BASE_REF",
            f"Invalid `--base-ref` value {base_ref!r}; leading or trailing whitespace is not allowed.",
            "Pass a clean git ref name without surrounding whitespace to --base-ref.",
        )
    return base_ref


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
                cur_file = (git_root / target_rel).resolve(strict=False)
                changed[cur_file] = None
                pending_full_file = True
        elif line.startswith("+++ "):
            raw_target = _unquote_git_path(line[4:].split("\t", 1)[0])
            if raw_target == "/dev/null":
                cur_file = None
                continue
            if raw_target.startswith("b/"):
                raw_target = raw_target[2:]
            cur_file = (git_root / raw_target).resolve(strict=False)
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


def _parse_name_status_z(
    raw_output: str,
) -> list[tuple[str, str, str | None]]:
    """Parses `git diff -M --name-status -z` into (status, old_rel, new_rel)."""
    tokens = raw_output.split("\0")
    entries: list[tuple[str, str, str | None]] = []
    idx = 0
    while idx < len(tokens):
        status = tokens[idx]
        if not status:
            idx += 1
            continue
        code = status[0]
        if code in ("R", "C"):
            if idx + 2 >= len(tokens):
                break
            old_rel = tokens[idx + 1]
            new_rel = tokens[idx + 2]
            entries.append((code, old_rel, new_rel))
            idx += 3
        else:
            if idx + 1 >= len(tokens):
                break
            path_rel = tokens[idx + 1]
            entries.append((code, path_rel, None if code == "D" else path_rel))
            idx += 2
    return entries


@dataclasses.dataclass(frozen=True)
class GitDiffBundle:
    """Holds collected git diff line spans and name-status records.

    Attributes:
        diff_map: A mapping from resolved file paths to sets of changed 1-based
            line numbers, or None when the entire file is in scope.
        base_commit_roots: A tuple of `(git_root, status_entries)` pairs where
            each status entry is `(status_code, old_path, new_path)`.
    """

    diff_map: dict[pathlib.Path, set[int] | None]
    base_commit_roots: tuple[tuple[pathlib.Path, tuple[tuple[str, str, str | None], ...]], ...]


def _collect_git_diff_for_roots(
    roots: Sequence[pathlib.Path],
    base_ref: str,
) -> GitDiffBundle:
    """Collects tracked+untracked diff maps and name-status entries (fail-closed)."""
    _validate_base_ref_syntax(base_ref)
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
    base_commit_records: list[
        tuple[pathlib.Path, tuple[tuple[str, str, str | None], ...]]
    ] = []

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

            ns_proc = _run_git(
                groot,
                ["diff", "-M", "--name-status", "-z", base_ref, "--"],
            )
            if ns_proc.returncode != 0:
                raise FatalCliError(
                    "GIT_DIFF_ERROR",
                    ns_proc.stderr.strip() or f"git diff --name-status {base_ref} failed.",
                    "Verify --base-ref and git repository status.",
                )
            base_commit_records.append(
                (groot, tuple(_parse_name_status_z(ns_proc.stdout)))
            )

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
                fp = (groot / rel).resolve(strict=False)
                if fp.is_file():
                    combined[fp] = None

    return GitDiffBundle(
        diff_map=combined,
        base_commit_roots=tuple(base_commit_records),
    )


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
# ADR Markdown Parsing & Rules ADR01, ADR02, ADR03, ADR05
# ---------------------------------------------------------------------------


def _strip_md_inline_wrappers(text: str) -> str:
    """Strips outer bold/italic/backtick markers and trailing sentence dot."""
    cleaned = text.strip()
    while len(cleaned) >= 2 and (
        (cleaned.startswith("**") and cleaned.endswith("**"))
        or (cleaned.startswith("__") and cleaned.endswith("__"))
    ):
        cleaned = cleaned[2:-2].strip()
    while len(cleaned) >= 2 and (
        (cleaned.startswith("*") and cleaned.endswith("*"))
        or (cleaned.startswith("_") and cleaned.endswith("_"))
        or (cleaned.startswith("`") and cleaned.endswith("`"))
    ):
        cleaned = cleaned[1:-1].strip()
    return cleaned.rstrip(".").strip()


def _extract_adr_refs(raw_text: str) -> list[str]:
    """Extracts 4-digit ADR numeric IDs from plain text or Markdown links."""
    refs: list[str] = []
    seen: set[str] = set()

    def _add(num: str) -> None:
        if num not in seen:
            seen.add(num)
            refs.append(num)

    # First parse Markdown links [ADR-0002](0002-new.md).
    remaining = raw_text
    for match in MD_LINK_RE.finditer(raw_text):
        label, href = match.group(1), match.group(2)
        href_clean = href.split("#", 1)[0].strip("<>")
        found_in_link = False
        for m in ADR_PREFIX_NUM_RE.finditer(label):
            _add(m.group(1))
            found_in_link = True
        if not found_in_link:
            href_m = LINK_HREF_NUM_RE.search(href_clean)
            if href_m:
                _add(href_m.group(1))
                found_in_link = True
        if not found_in_link:
            for m in BARE_FOUR_DIGIT_RE.finditer(label):
                _add(m.group(1))
    remaining = MD_LINK_RE.sub(" ", remaining)

    for m in ADR_PREFIX_NUM_RE.finditer(remaining):
        _add(m.group(1))
    remaining = ADR_PREFIX_NUM_RE.sub(" ", remaining)

    if not refs:
        for m in BARE_FOUR_DIGIT_RE.finditer(remaining):
            _add(m.group(1))

    return refs


def _normalize_section_key(heading_text: str) -> str | None:
    """Maps a Markdown heading title to a canonical ADR section key."""
    norm = re.sub(r"^\d+\.\s*", "", heading_text.strip()).strip().lower()
    norm = re.sub(r"\s+", " ", norm)
    if norm == "status":
        return "status"
    if norm == "context" or norm.startswith("context and "):
        return "context"
    if norm == "decision" or norm == "decision outcome":
        return "decision"
    if norm == "consequences":
        return "consequences"
    if norm in (
        "fitness function",
        "fitness functions",
        "fitness check",
        "fitness checks",
    ):
        return "fitness"
    return None


def _normalize_meta_key(raw_key: str) -> str | None:
    """Maps a raw Markdown/table/frontmatter metadata key to a canonical key."""
    cleaned = _strip_md_inline_wrappers(raw_key).rstrip(":").strip().lower()
    cleaned = re.sub(r"[\s_-]+", "_", cleaned)
    if cleaned == "status":
        return "status"
    if cleaned == "superseded_by":
        return "superseded_by"
    if cleaned == "supersedes":
        return "supersedes"
    if cleaned in (
        "fitness_check",
        "fitness_checks",
        "fitness_function",
        "fitness_functions",
    ):
        return "fitness"
    return None


def _parse_md_metadata_line(
    line_text: str,
) -> tuple[str, str, bool] | None:
    """Parses MADR bold/plain/bullet/2-col table metadata -> (key, val, explicit_sep)."""
    stripped = line_text.strip()
    if not stripped:
        return None

    # 1. Two-column Markdown metadata table row: | **Status** | Accepted |
    if stripped.startswith("|") and stripped.endswith("|") and len(stripped) >= 3:
        cells = [c.strip() for c in stripped[1:-1].split("|")]
        if len(cells) == 2 and not all(
            TABLE_SEP_CELL_RE.match(c) for c in cells if c
        ):
            canon = _normalize_meta_key(cells[0])
            if canon is not None:
                return canon, cells[1].strip(), True
        return None

    # 2. Optional list bullet prefix (`- `, `* `, `+ `) without breaking `**Key**`.
    body = MD_BULLET_PREFIX_RE.sub("", stripped).strip()
    if not body:
        return None

    # 3. Wrapped emphasis key with colon inside or outside wrappers:
    #    `**Status:** Accepted`, `**Status**: Accepted`, `__Status:__ Accepted`.
    m_wrap = MD_WRAPPED_KV_COLON_RE.match(body)
    if m_wrap:
        canon = _normalize_meta_key(m_wrap.group("key"))
        if canon is not None:
            return canon, m_wrap.group("val").strip(), True

    # 4. Plain `Key: value` metadata line.
    m_plain = MD_PLAIN_KV_COLON_RE.match(body)
    if m_plain:
        canon = _normalize_meta_key(m_plain.group("key"))
        if canon is not None:
            return canon, m_plain.group("val").strip(), True

    # 5. Colon-less `Superseded by ADR-NNNN` / `Supersedes ADR-NNNN` (incl. bold key).
    m_nolink = MD_COLONLESS_LINK_RE.match(body)
    if m_nolink:
        canon = _normalize_meta_key(m_nolink.group("key"))
        if canon is not None:
            return canon, m_nolink.group("val").strip(), False

    return None


def _parse_status_value(
    raw_value: str,
) -> tuple[str | None, str | None]:
    """Parses ADR Status value -> (canonical_status, inline_superseded_by_rhs)."""
    cleaned = _strip_md_inline_wrappers(raw_value)
    cleaned = LEADING_EMPH_SUPERSEDED_RE.sub(r"\2", cleaned)
    if not cleaned:
        return None, None
    if STATUS_PROPOSED_RE.match(cleaned):
        return "Proposed", None
    if STATUS_ACCEPTED_RE.match(cleaned):
        return "Accepted", None
    if STATUS_DEPRECATED_RE.match(cleaned):
        return "Deprecated", None
    sup_match = STATUS_SUPERSEDED_RE.match(cleaned)
    if sup_match:
        return "Superseded", sup_match.group(1)
    return None, None


def _parse_adr_text(text: str) -> ParsedAdr:
    """Parses ADR Markdown (fenced-code-block safe) into structured metadata."""
    lines = text.splitlines()
    start_idx = 0

    # Optional YAML frontmatter at very top of file.
    fm_lines: list[tuple[int, str]] = []
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                fm_lines = [(i + 1, lines[i]) for i in range(1, idx)]
                start_idx = idx + 1
                break

    status: str | None = None
    raw_status: str | None = None
    status_line: int | None = None
    superseded_by: list[str] = []
    superseded_by_invalid: list[tuple[int | None, str]] = []
    supersedes: list[str] = []
    supersedes_invalid: list[tuple[int | None, str]] = []
    fitness_claims: list[tuple[int | None, str]] = []

    def _add_unique(target_list: list[str], items: Sequence[str]) -> None:
        for item in items:
            if item not in target_list:
                target_list.append(item)

    def _add_invalid(
        target_list: list[tuple[int | None, str]],
        line_no: int | None,
        raw_val: str,
    ) -> None:
        entry = (line_no, raw_val)
        if entry not in target_list:
            target_list.append(entry)

    def _inspect_meta_line(
        line_no: int,
        line_text: str,
        *,
        in_preamble_or_status: bool,
    ) -> None:
        nonlocal status, raw_status, status_line
        parsed_kv = _parse_md_metadata_line(line_text)
        if parsed_kv is None:
            return
        meta_key, meta_val, explicit_sep = parsed_kv

        if meta_key == "status":
            if not in_preamble_or_status or status is not None or not meta_val:
                return
            raw_status = meta_val
            status_line = line_no
            parsed_st, inline_rhs = _parse_status_value(meta_val)
            status = parsed_st
            if inline_rhs is not None:
                refs = _extract_adr_refs(inline_rhs)
                if refs:
                    _add_unique(superseded_by, refs)
                else:
                    _add_invalid(
                        superseded_by_invalid, line_no, inline_rhs.strip()
                    )
            return

        if meta_key == "superseded_by":
            if not explicit_sep and not in_preamble_or_status:
                return
            if not meta_val:
                return
            refs = _extract_adr_refs(meta_val)
            if refs:
                _add_unique(superseded_by, refs)
            else:
                _add_invalid(superseded_by_invalid, line_no, meta_val)
            return

        if meta_key == "supersedes":
            if not explicit_sep and not in_preamble_or_status:
                return
            if not meta_val:
                return
            refs = _extract_adr_refs(meta_val)
            if refs:
                _add_unique(supersedes, refs)
            else:
                _add_invalid(supersedes_invalid, line_no, meta_val)
            return

        if meta_key == "fitness":
            fitness_claims.append((line_no, meta_val))

    # Inspect optional frontmatter metadata.
    for ln, fline in fm_lines:
        _inspect_meta_line(ln, fline, in_preamble_or_status=True)

    # Scan body outside fenced code blocks to find headings & metadata lines.
    headings: list[tuple[int, int, str]] = []  # (line_idx_0based, level, title)
    in_fence = False
    fence_char = ""
    fence_len = 0
    current_section_key: str | None = None
    seen_sub_heading = False

    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        fence_m = FENCE_RE.match(line)
        if fence_m:
            marker = fence_m.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
                fence_char = ""
                fence_len = 0
            continue
        if in_fence:
            continue

        h_m = HEADING_RE.match(line)
        if h_m:
            h_level = len(h_m.group(1))
            h_title = h_m.group(2).strip()
            headings.append((idx, h_level, h_title))
            if h_level >= 2:
                seen_sub_heading = True
                current_section_key = _normalize_section_key(h_title)
            continue

        in_meta_zone = (not seen_sub_heading) or (current_section_key == "status")
        _inspect_meta_line(idx + 1, line, in_preamble_or_status=in_meta_zone)

    # Slice canonical sections respecting Markdown heading nesting levels.
    sections: dict[str, tuple[int, str]] = {}
    for pos, (h_idx, h_level, h_title) in enumerate(headings):
        key = _normalize_section_key(h_title)
        if key is None or key in sections:
            continue
        end_idx = len(lines)
        for next_idx, next_level, _ in headings[pos + 1 :]:
            if next_level <= h_level:
                end_idx = next_idx
                break
        body = "\n".join(lines[h_idx + 1 : end_idx])
        sections[key] = (h_idx + 1, body)

    # Parse `## Status` section if Status metadata line wasn't found yet.
    if "status" in sections and status is None:
        sec_line, sec_body = sections["status"]
        clean_body = HTML_COMMENT_RE.sub("", sec_body)
        in_f = False
        f_ch = ""
        f_ln = 0
        for offset, bline in enumerate(clean_body.splitlines(), start=1):
            fm = FENCE_RE.match(bline)
            if fm:
                mk = fm.group(1)
                if not in_f:
                    in_f, f_ch, f_ln = True, mk[0], len(mk)
                elif mk[0] == f_ch and len(mk) >= f_ln:
                    in_f, f_ch, f_ln = False, "", 0
                continue
            if in_f:
                continue
            stripped = bline.strip()
            if not stripped:
                continue
            if stripped.startswith("|") and stripped.endswith("|"):
                continue
            cleaned_bullet = MD_BULLET_PREFIX_RE.sub("", stripped).strip()
            if not cleaned_bullet:
                continue
            cand_st, inline_rhs = _parse_status_value(cleaned_bullet)
            if cand_st is not None:
                status = cand_st
                raw_status = cleaned_bullet
                status_line = sec_line + offset
                if inline_rhs is not None:
                    refs = _extract_adr_refs(inline_rhs)
                    if refs:
                        _add_unique(superseded_by, refs)
                    else:
                        _add_invalid(
                            superseded_by_invalid,
                            sec_line + offset,
                            inline_rhs.strip(),
                        )
                break
            parsed_kv = _parse_md_metadata_line(cleaned_bullet)
            if raw_status is None and parsed_kv is None:
                raw_status = cleaned_bullet
                status_line = sec_line + offset

    if "fitness" in sections:
        fit_line, fit_body = sections["fitness"]
        fitness_claims.append((fit_line, fit_body))

    return ParsedAdr(
        status=status,
        raw_status=raw_status,
        status_line=status_line,
        sections=sections,
        superseded_by=tuple(superseded_by),
        superseded_by_invalid=tuple(superseded_by_invalid),
        supersedes=tuple(supersedes),
        supersedes_invalid=tuple(supersedes_invalid),
        fitness_claims=tuple(fitness_claims),
    )


def _normalize_decision_body(body: str) -> str:
    """Normalizes a ## Decision section body for ADR03 immutability comparison."""
    without_comments = HTML_COMMENT_RE.sub("", body)
    return re.sub(r"\s+", " ", without_comments.strip())


def _section_has_content(body: str) -> bool:
    """Returns True if a Markdown section body has non-comment content."""
    return bool(HTML_COMMENT_RE.sub("", body).strip())


def _looks_like_adr_file(fp: pathlib.Path) -> bool:
    """Heuristic used ONLY when auto-discovering root-level ADR Markdown files."""
    if fp.name.lower() in EXEMPT_ADR_FILENAMES:
        return False
    if ADR_FILENAME_RE.match(fp.name) or ADR_CANDIDATE_NAME_RE.match(fp.name):
        return True
    try:
        snippet = fp.read_bytes()[:4096].decode("utf-8", errors="ignore")
    except OSError:
        return False
    parsed = _parse_adr_text(snippet)
    return (
        parsed.status is not None
        or "decision" in parsed.sections
        or "context" in parsed.sections
        or "consequences" in parsed.sections
    )


def _discover_adr_dir(
    target: pathlib.Path,
    audited_root: pathlib.Path,
    explicit_adr_dir: str | None,
    *,
    raw_root_abs: pathlib.Path | None = None,
) -> tuple[pathlib.Path | None, list[pathlib.Path]]:
    """Resolves the ADR directory and lists ADR Markdown files inside it."""
    if explicit_adr_dir is not None:
        cand = _resolve_cli_secondary_path(explicit_adr_dir, (audited_root,))
        resolved = _check_symlink_escape(
            cand, audited_root, "--adr-dir", raw_root_abs=raw_root_abs
        )
        if not resolved.is_dir():
            raise FatalCliError(
                "INVALID_PATH",
                f"`--adr-dir` path must be a directory: {explicit_adr_dir}",
                "Pass an existing ADR directory path to --adr-dir.",
            )
        return resolved, _list_adr_md_files(resolved, audited_root)

    if target.is_file():
        if target.suffix.lower() == ".md":
            return target.parent, [target]
        return None, []

    for rel_cand in AUTO_ADR_DIRS:
        cand = target / rel_cand
        if cand.exists() or cand.is_symlink():
            resolved = _check_symlink_escape(
                cand, audited_root, rel_cand, raw_root_abs=raw_root_abs
            )
            if resolved.is_dir():
                return resolved, _list_adr_md_files(resolved, audited_root)

    direct_mds = _list_adr_md_files(target, audited_root)
    if direct_mds and (
        target.name.lower() in ("adr", "adrs")
        or any(_looks_like_adr_file(fp) for fp in direct_mds)
    ):
        return target, direct_mds

    return None, []


def _list_adr_md_files(
    adr_dir: pathlib.Path,
    audited_root: pathlib.Path,
) -> list[pathlib.Path]:
    """Lists direct non-exempt .md files inside adr_dir safely."""
    root_res = audited_root.resolve()
    dir_res = adr_dir.resolve()
    files: list[pathlib.Path] = []
    try:
        entries = sorted(dir_res.iterdir(), key=lambda p: p.name)
    except OSError as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not list ADR directory {adr_dir.name}: {err}",
            "Verify read permissions on the ADR directory.",
        ) from err
    for entry in entries:
        if entry.suffix.lower() != ".md":
            continue
        if entry.name.lower() in EXEMPT_ADR_FILENAMES:
            continue
        if entry.is_symlink():
            try:
                resolved = entry.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_relative_to(root_res):
                continue
        else:
            try:
                resolved = entry.resolve(strict=True)
            except OSError:
                continue
        if resolved.is_file():
            files.append(resolved)
    return files


def _audit_adr01_and_adr02(
    records: Sequence[AdrRecord],
) -> list[Finding]:
    """Audits ADR01 (filename, numbering, status, sections) and ADR02 (links)."""
    findings: list[Finding] = []
    by_id: dict[str, list[AdrRecord]] = {}

    for rec in records:
        fname_m = ADR_FILENAME_RE.match(rec.filename)
        if not fname_m:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="ADR01",
                    wall="W1-Contract",
                    path=rec.display_path,
                    message=(
                        f"ADR filename {rec.filename!r} does not match required "
                        "4-digit kebab-case pattern `NNNN-slug.md`."
                    ),
                    instruction=(
                        f"Rename {rec.filename!r} to a lowercase 4-digit monotonic "
                        "slug such as `0001-short-decision-title.md`."
                    ),
                )
            )
        elif rec.adr_id == "0000":
            findings.append(
                Finding(
                    severity="ERROR",
                    code="ADR01",
                    wall="W1-Contract",
                    path=rec.display_path,
                    message=(
                        f"ADR filename {rec.filename!r} uses non-positive prefix `0000`."
                    ),
                    instruction=(
                        "Renumber this ADR starting from `0001` using a positive "
                        "monotonic 4-digit integer prefix."
                    ),
                )
            )
        elif rec.adr_id is not None:
            by_id.setdefault(rec.adr_id, []).append(rec)

        parsed = rec.parsed
        if parsed.status is None:
            detail = (
                f"invalid Status {parsed.raw_status!r}"
                if parsed.raw_status is not None
                else "missing Status declaration"
            )
            loc = (
                f"{rec.display_path}:{parsed.status_line}"
                if parsed.status_line
                else rec.display_path
            )
            findings.append(
                Finding(
                    severity="ERROR",
                    code="ADR01",
                    wall="W1-Contract",
                    path=loc,
                    message=(
                        f"ADR {rec.filename!r} has {detail}; expected one of "
                        "Proposed, Accepted, Deprecated, or Superseded [by ADR-NNNN]."
                    ),
                    instruction=(
                        "Declare `Status: Proposed`, `Status: Accepted`, "
                        "`Status: Deprecated`, or `Status: Superseded by ADR-NNNN`."
                    ),
                    span_start=parsed.status_line,
                    span_end=parsed.status_line,
                )
            )

        for req_key, label in (
            ("context", "Context"),
            ("decision", "Decision"),
            ("consequences", "Consequences"),
        ):
            if req_key not in parsed.sections:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR01",
                        wall="W1-Contract",
                        path=rec.display_path,
                        message=f"ADR {rec.filename!r} is missing required `## {label}` section.",
                        instruction=(
                            f"Add a non-empty `## {label}` section documenting "
                            f"the {label.lower()} for this architectural decision."
                        ),
                    )
                )
            else:
                sec_line, sec_body = parsed.sections[req_key]
                if not _section_has_content(sec_body):
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="ADR01",
                            wall="W1-Contract",
                            path=f"{rec.display_path}:{sec_line}",
                            message=f"ADR {rec.filename!r} has an empty `## {label}` section.",
                            instruction=(
                                f"Populate `## {label}` with concise decision "
                                "rationale instead of leaving it blank."
                            ),
                            span_start=sec_line,
                            span_end=sec_line,
                        )
                    )

    # Duplicate ADR numbers (ADR01).
    for adr_id, group in sorted(by_id.items()):
        if len(group) > 1:
            first_name = group[0].filename
            for dup in group[1:]:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR01",
                        wall="W1-Contract",
                        path=dup.display_path,
                        message=(
                            f"Duplicate ADR sequence number `{adr_id}` on "
                            f"{dup.filename!r} (already used by {first_name!r})."
                        ),
                        instruction=(
                            f"Assign {dup.filename!r} the next unused monotonic "
                            "4-digit ADR sequence number."
                        ),
                    )
                )

    # Cross-file reciprocal Supersedes / Superseded-by checks (ADR02).
    for rec in records:
        parsed = rec.parsed
        if parsed.status == "Superseded":
            if not parsed.superseded_by and not parsed.superseded_by_invalid:
                loc = (
                    f"{rec.display_path}:{parsed.status_line}"
                    if parsed.status_line
                    else rec.display_path
                )
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR02",
                        wall="W2-Parity",
                        path=loc,
                        message=(
                            f"Superseded ADR {rec.filename!r} lacks a "
                            "`Superseded by ADR-NNNN` reference."
                        ),
                        instruction=(
                            "Add `Superseded by ADR-NNNN` linking to the "
                            "replacement ADR and add a reciprocal `Supersedes:` link."
                        ),
                        span_start=parsed.status_line,
                        span_end=parsed.status_line,
                    )
                )

        for inv_line, inv_raw in parsed.superseded_by_invalid:
            loc = (
                f"{rec.display_path}:{inv_line}"
                if inv_line
                else rec.display_path
            )
            findings.append(
                Finding(
                    severity="ERROR",
                    code="ADR02",
                    wall="W2-Parity",
                    path=loc,
                    message=(
                        f"ADR {rec.filename!r} has invalid `Superseded by` "
                        f"reference {inv_raw!r}; expected a 4-digit `ADR-NNNN` target."
                    ),
                    instruction=(
                        "Replace the invalid `Superseded by` reference with an "
                        "existing `ADR-NNNN` identifier or Markdown link."
                    ),
                    span_start=inv_line,
                    span_end=inv_line,
                )
            )

        for target_id in parsed.superseded_by:
            if rec.adr_id is not None and target_id == rec.adr_id:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR02",
                        wall="W2-Parity",
                        path=rec.display_path,
                        message=(
                            f"ADR-{rec.adr_id} cannot supersede itself "
                            f"(`Superseded by ADR-{target_id}`)."
                        ),
                        instruction=(
                            "Create a new ADR with the next sequence number and "
                            "link `Superseded by` to that replacement ADR."
                        ),
                    )
                )
                continue
            if target_id == "0000" or target_id not in by_id:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR02",
                        wall="W2-Parity",
                        path=rec.display_path,
                        message=(
                            f"ADR {rec.filename!r} references missing superseding "
                            f"target `ADR-{target_id}`."
                        ),
                        instruction=(
                            f"Create ADR-{target_id} or update `Superseded by` "
                            "to point to an existing ADR in the ADR directory."
                        ),
                    )
                )
                continue
            targets = by_id[target_id]
            if rec.adr_id is not None and not any(
                rec.adr_id in t.parsed.supersedes for t in targets
            ):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR02",
                        wall="W2-Parity",
                        path=rec.display_path,
                        message=(
                            f"One-way supersedes link: ADR-{rec.adr_id} declares "
                            f"`Superseded by ADR-{target_id}`, but ADR-{target_id} "
                            f"lacks reciprocal `Supersedes: ADR-{rec.adr_id}`."
                        ),
                        instruction=(
                            f"Add `Supersedes: ADR-{rec.adr_id}` to ADR-{target_id} "
                            "so the decision lineage is bidirectionally traceable."
                        ),
                    )
                )

        for inv_line, inv_raw in parsed.supersedes_invalid:
            loc = (
                f"{rec.display_path}:{inv_line}"
                if inv_line
                else rec.display_path
            )
            findings.append(
                Finding(
                    severity="ERROR",
                    code="ADR02",
                    wall="W2-Parity",
                    path=loc,
                    message=(
                        f"ADR {rec.filename!r} has invalid `Supersedes` "
                        f"reference {inv_raw!r}; expected a 4-digit `ADR-NNNN` target."
                    ),
                    instruction=(
                        "Replace the invalid `Supersedes` reference with an "
                        "existing `ADR-NNNN` identifier or Markdown link."
                    ),
                    span_start=inv_line,
                    span_end=inv_line,
                )
            )

        for old_id in parsed.supersedes:
            if rec.adr_id is not None and old_id == rec.adr_id:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR02",
                        wall="W2-Parity",
                        path=rec.display_path,
                        message=(
                            f"ADR-{rec.adr_id} cannot declare `Supersedes: "
                            f"ADR-{old_id}` pointing to itself."
                        ),
                        instruction=(
                            "Point `Supersedes:` to the earlier ADR being "
                            "replaced or remove the self-reference."
                        ),
                    )
                )
                continue
            if old_id == "0000" or old_id not in by_id:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR02",
                        wall="W2-Parity",
                        path=rec.display_path,
                        message=(
                            f"ADR {rec.filename!r} declares `Supersedes: "
                            f"ADR-{old_id}`, which does not exist."
                        ),
                        instruction=(
                            f"Fix `Supersedes:` to reference an existing ADR "
                            f"number or restore missing ADR-{old_id}."
                        ),
                    )
                )
                continue
            old_targets = by_id[old_id]
            if not any(t.parsed.status == "Superseded" for t in old_targets):
                actual = old_targets[0].parsed.status or "missing"
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR02",
                        wall="W2-Parity",
                        path=rec.display_path,
                        message=(
                            f"ADR {rec.filename!r} declares `Supersedes: ADR-{old_id}`, "
                            f"but ADR-{old_id} has Status {actual!r} instead of 'Superseded'."
                        ),
                        instruction=(
                            f"Update ADR-{old_id} Status to `Superseded by "
                            f"ADR-{rec.adr_id or 'NNNN'}` without editing its Decision body."
                        ),
                    )
                )
            elif rec.adr_id is not None and not any(
                rec.adr_id in t.parsed.superseded_by for t in old_targets
            ):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR02",
                        wall="W2-Parity",
                        path=rec.display_path,
                        message=(
                            f"One-way supersedes link: ADR-{rec.adr_id} declares "
                            f"`Supersedes: ADR-{old_id}`, but ADR-{old_id} lacks "
                            f"reciprocal `Superseded by: ADR-{rec.adr_id}`."
                        ),
                        instruction=(
                            f"Add `Superseded by: ADR-{rec.adr_id}` to ADR-{old_id} "
                            "to complete the bidirectional supersedes chain."
                        ),
                    )
                )

    # Directed cycle detection (3-color DFS) over superseded_by and supersedes graphs.
    superseded_by_graph: dict[str, list[str]] = {}
    supersedes_graph: dict[str, list[str]] = {}
    for adr_id, group in sorted(by_id.items()):
        sb_edges: list[str] = []
        sup_edges: list[str] = []
        for rec in group:
            for tgt in rec.parsed.superseded_by:
                if tgt != adr_id and tgt in by_id and tgt not in sb_edges:
                    sb_edges.append(tgt)
            for old in rec.parsed.supersedes:
                if old != adr_id and old in by_id and old not in sup_edges:
                    sup_edges.append(old)
        superseded_by_graph[adr_id] = sorted(sb_edges)
        supersedes_graph[adr_id] = sorted(sup_edges)

    reported_cycle_sets: set[frozenset[str]] = set()
    for graph_label, graph in (
        ("Superseded by", superseded_by_graph),
        ("Supersedes", supersedes_graph),
    ):
        color: dict[str, int] = {node: 0 for node in graph}
        stack: list[str] = []
        stack_pos: dict[str, int] = {}

        def _dfs(u: str) -> None:
            color[u] = 1
            stack_pos[u] = len(stack)
            stack.append(u)
            for v in graph.get(u, ()):
                v_color = color.get(v, 0)
                if v_color == 1:
                    cyc = stack[stack_pos[v] :]
                    cyc_set = frozenset(cyc)
                    if len(cyc) >= 2 and cyc_set not in reported_cycle_sets:
                        reported_cycle_sets.add(cyc_set)
                        min_node = min(cyc)
                        rot_idx = cyc.index(min_node)
                        ordered = cyc[rot_idx:] + cyc[:rot_idx]
                        chain = " -> ".join(f"ADR-{n}" for n in (*ordered, ordered[0]))
                        anchor_rec = by_id[min_node][0]
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="ADR02",
                                wall="W2-Parity",
                                path=anchor_rec.display_path,
                                message=(
                                    f"Cyclic ADR `{graph_label}` chain detected: "
                                    f"{chain}."
                                ),
                                instruction=(
                                    "Break the superseding cycle so ADR lineage forms "
                                    "a DAG ending at a single active Accepted ADR."
                                ),
                            )
                        )
                elif v_color == 0:
                    _dfs(v)
            stack.pop()
            del stack_pos[u]
            color[u] = 2

        for start_node in sorted(graph):
            if color[start_node] == 0:
                _dfs(start_node)

    return findings


def _audit_adr03_git_immutability(
    git_bundle: GitDiffBundle,
    base_ref: str,
    adr_dir: pathlib.Path | None,
    target: pathlib.Path,
    audited_root: pathlib.Path,
    raw_root_abs: pathlib.Path,
    checked_files: set[str],
) -> list[Finding]:
    """Audits ADR03: Accepted ADR deleted, moved, downgraded, or Decision modified."""
    target_res = target.resolve(strict=False)
    allowed_parents: set[pathlib.Path] = set()
    secondary_roots: list[pathlib.Path] = []
    if adr_dir is not None:
        adr_dir_res = adr_dir.resolve(strict=False)
        allowed_parents.add(adr_dir_res)
        secondary_roots.append(adr_dir_res)
    elif target_res.is_dir():
        allowed_parents.add(target_res)
        for rel_cand in AUTO_ADR_DIRS:
            allowed_parents.add((target_res / rel_cand).resolve(strict=False))
    else:
        return []

    findings: list[Finding] = []

    for groot, entries in git_bundle.base_commit_roots:
        for code, old_rel, new_rel in entries:
            if code not in ("M", "D", "R", "T"):
                continue
            # Use lexical path for historical `<base_ref>:<old_rel>` so a
            # working-tree typechange symlink on `old_rel` cannot redirect
            # suffix/parent checks outside `allowed_parents`.
            old_lex = pathlib.Path(os.path.abspath(str(groot / old_rel)))
            if old_lex.suffix.lower() != ".md":
                continue
            if old_lex.name.lower() in EXEMPT_ADR_FILENAMES:
                continue
            old_parent_res = old_lex.parent.resolve(strict=False)
            if target_res.is_file():
                new_lex_check = (
                    pathlib.Path(os.path.abspath(str(groot / new_rel)))
                    if new_rel is not None
                    else None
                )
                if old_lex != target_res and new_lex_check != target_res:
                    continue
            elif (
                old_lex.parent not in allowed_parents
                and old_parent_res not in allowed_parents
            ):
                continue

            show_proc = _run_git(groot, ["show", f"{base_ref}:{old_rel}"])
            if show_proc.returncode != 0:
                continue
            old_text = show_proc.stdout
            if old_text.startswith("\ufeff"):
                old_text = old_text[1:]
            old_parsed = _parse_adr_text(old_text)
            if old_parsed.status != "Accepted":
                continue

            if old_lex.is_relative_to(target_res):
                old_disp = old_lex.relative_to(target_res).as_posix()
            else:
                old_disp = _display_path_for(old_lex, target, secondary_roots)
            if code == "D" or new_rel is None:
                checked_files.add(old_disp)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR03",
                        wall="W2-Parity",
                        path=old_disp,
                        message=(
                            f"Immutable Accepted ADR {old_lex.name!r} was deleted "
                            f"relative to {base_ref!r}."
                        ),
                        instruction=(
                            f"Restore {old_lex.name!r}, change only its Status to "
                            "`Superseded by ADR-NNNN`, and add a new superseding ADR."
                        ),
                    )
                )
                continue

            raw_new = groot / new_rel
            lexical_new_disp = _normalize_posix(new_rel) or raw_new.name
            if not raw_new.exists() and not raw_new.is_symlink():
                checked_files.add(old_disp)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR03",
                        wall="W2-Parity",
                        path=old_disp,
                        message=(
                            f"Immutable Accepted ADR {old_lex.name!r} was removed "
                            f"relative to {base_ref!r}."
                        ),
                        instruction=(
                            f"Restore {old_lex.name!r}, mark it `Superseded by ADR-NNNN`, "
                            "and record the new decision in a separate ADR file."
                        ),
                    )
                )
                continue

            new_abs = _check_symlink_escape(
                raw_new,
                audited_root,
                lexical_new_disp,
                raw_root_abs=raw_root_abs,
            )
            new_disp = _display_path_for(new_abs, target, secondary_roots)
            if not new_abs.is_file():
                checked_files.add(old_disp)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR03",
                        wall="W2-Parity",
                        path=old_disp,
                        message=(
                            f"Immutable Accepted ADR {old_lex.name!r} was replaced "
                            f"by a non-file entry relative to {base_ref!r}."
                        ),
                        instruction=(
                            f"Restore {old_lex.name!r} as a regular Markdown file "
                            "and supersede it via a new ADR instead of removing it."
                        ),
                    )
                )
                continue

            if not target_res.is_file() and new_abs.parent not in allowed_parents:
                checked_files.add(old_disp)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR03",
                        wall="W2-Parity",
                        path=old_disp,
                        message=(
                            f"Immutable Accepted ADR {old_lex.name!r} was moved "
                            f"outside the ADR directory to {new_disp!r} relative to "
                            f"{base_ref!r}."
                        ),
                        instruction=(
                            f"Move {old_lex.name!r} back into the ADR directory, "
                            "update only its Status to `Superseded by ADR-NNNN`, "
                            "and add a new superseding ADR."
                        ),
                    )
                )
                continue

            new_text = _read_utf8_bom_safe(new_abs, new_disp)
            new_parsed = _parse_adr_text(new_text)
            if new_parsed.status not in ("Accepted", "Superseded", "Deprecated"):
                st_line = new_parsed.status_line
                loc = f"{new_disp}:{st_line}" if st_line else new_disp
                actual_st = new_parsed.status or new_parsed.raw_status or "missing"
                checked_files.add(new_disp)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR03",
                        wall="W2-Parity",
                        path=loc,
                        message=(
                            f"Immutable Accepted ADR {new_abs.name!r} regressed "
                            f"from Status 'Accepted' to {actual_st!r} relative to "
                            f"{base_ref!r}."
                        ),
                        instruction=(
                            "Do not downgrade an Accepted ADR to Proposed or remove "
                            "its Status; transition only to `Superseded by ADR-NNNN` "
                            "or `Deprecated` with an unchanged `## Decision`."
                        ),
                        span_start=st_line,
                        span_end=st_line,
                    )
                )

            old_dec = (
                _normalize_decision_body(old_parsed.sections["decision"][1])
                if "decision" in old_parsed.sections
                else ""
            )
            new_dec = (
                _normalize_decision_body(new_parsed.sections["decision"][1])
                if "decision" in new_parsed.sections
                else ""
            )
            if old_dec != new_dec:
                dec_line = (
                    new_parsed.sections["decision"][0]
                    if "decision" in new_parsed.sections
                    else None
                )
                loc = f"{new_disp}:{dec_line}" if dec_line else new_disp
                checked_files.add(new_disp)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR03",
                        wall="W2-Parity",
                        path=loc,
                        message=(
                            f"Immutable Accepted ADR {new_abs.name!r} had its "
                            f"`## Decision` body modified relative to {base_ref!r}."
                        ),
                        instruction=(
                            "Revert the edit to the Accepted ADR's `## Decision` "
                            "section, update only its Status to `Superseded by ADR-NNNN`, "
                            "and create a new ADR for the revised decision."
                        ),
                        span_start=dec_line,
                        span_end=dec_line,
                    )
                )

    return findings


def _clean_fitness_path_token(raw: str) -> str:
    """Strips outer wrappers and trailing punctuation while preserving ./ and ../."""
    cleaned = raw.strip()
    while len(cleaned) >= 2 and (
        (cleaned.startswith("**") and cleaned.endswith("**"))
        or (cleaned.startswith("__") and cleaned.endswith("__"))
    ):
        cleaned = cleaned[2:-2].strip()
    while len(cleaned) >= 2 and (
        (cleaned.startswith("*") and cleaned.endswith("*"))
        or (cleaned.startswith("_") and cleaned.endswith("_"))
        or (cleaned.startswith("`") and cleaned.endswith("`"))
    ):
        cleaned = cleaned[1:-1].strip()
    cleaned = cleaned.strip("\"',;()[]<>").rstrip(",;")
    while (
        cleaned.endswith(".")
        and cleaned not in (".", "..")
        and not cleaned.endswith(("/.", "/..", "\\.", "\\.."))
    ):
        cleaned = cleaned[:-1]
    return cleaned.strip()


_PROSE_SLASH_TOKENS: frozenset[str] = frozenset({
    "ci/cd",
    "and/or",
    "n/a",
    "true/false",
    "read/write",
    "on/off",
    "yes/no",
    "pass/fail",
})


def _matches_path_ext(posix_tok: str) -> bool:
    """Returns True if posix_tok has a recognized script/test/doc file extension."""
    if PATH_EXT_RE.match(posix_tok):
        return True
    if WIN_ABS_PATH_RE.match(posix_tok) and PATH_EXT_RE.match(posix_tok[2:]):
        return True
    return False


def _extract_command_path_tokens(raw_cmd: str) -> list[str]:
    """Extracts script/file paths from a multi-token CLI fitness command."""
    script_tokens: list[str] = []
    fallback_tokens: list[str] = []
    for tok in raw_cmd.split():
        cleaned = _clean_fitness_path_token(tok)
        if not cleaned:
            continue
        t_posix = cleaned.replace("\\", "/")
        if (
            not t_posix
            or t_posix.startswith("-")
            or URL_SCHEME_RE.match(t_posix)
            or PLACEHOLDER_TOKEN_RE.fullmatch(t_posix)
            or t_posix.lower() in _PROSE_SLASH_TOKENS
        ):
            continue
        if _matches_path_ext(t_posix):
            script_tokens.append(t_posix)
        elif t_posix not in (".", "..") and (
            t_posix.startswith(("./", "../", "/"))
            or WIN_ABS_PATH_RE.match(t_posix)
            or "/" in t_posix
        ):
            fallback_tokens.append(t_posix)
    return script_tokens if script_tokens else fallback_tokens


def _extract_fitness_path_candidates(
    claim_text: str,
    is_meta_line: bool,
) -> tuple[list[str], bool]:
    """Extracts local path candidates and placeholder flag from a fitness claim."""
    cleaned = HTML_COMMENT_RE.sub("", claim_text).strip()
    if not cleaned:
        return [], True

    candidates: list[str] = []
    seen: set[str] = set()

    def _add(raw_p: str) -> None:
        p = raw_p.strip().strip("\"'").strip("<>").split("#", 1)[0].strip()
        if not p or URL_SCHEME_RE.match(p):
            return
        p_posix = p.replace("\\", "/")
        if p_posix not in seen:
            seen.add(p_posix)
            candidates.append(p_posix)

    # 1. Markdown links [label](target).
    for m in MD_LINK_RE.finditer(cleaned):
        _add(m.group(2))
    text_no_links = MD_LINK_RE.sub(" ", cleaned)

    # 2. Backticked paths or commands containing script/test paths.
    for m in BACKTICK_RE.finditer(text_no_links):
        inner = m.group(1).strip()
        if not inner:
            continue
        if " " not in inner and not inner.startswith("-"):
            _add(inner)
        else:
            for cand in _extract_command_path_tokens(inner):
                _add(cand)
    text_rest = BACKTICK_RE.sub(" ", text_no_links)

    # 3. Plain paths on metadata line or inside section body.
    if is_meta_line and not candidates:
        parts = [p.strip() for p in text_rest.split(",") if p.strip()]
        for part in parts:
            stripped_part = _clean_fitness_path_token(part)
            if not stripped_part:
                continue
            if PLACEHOLDER_TOKEN_RE.fullmatch(stripped_part):
                continue
            if " " not in stripped_part:
                _add(stripped_part)
            else:
                for cand in _extract_command_path_tokens(stripped_part):
                    _add(cand)
    elif not is_meta_line:
        for line in text_rest.splitlines():
            s = re.sub(r"^\s*[-*]\s+", "", line).strip()
            if not s:
                continue
            raw_tokens = s.split()
            single_token = len(raw_tokens) == 1
            for tok in raw_tokens:
                t = _clean_fitness_path_token(tok)
                if not t:
                    continue
                t_posix = t.replace("\\", "/")
                if not t_posix or t_posix.startswith("-") or URL_SCHEME_RE.match(t_posix):
                    continue
                if t_posix.lower() in _PROSE_SLASH_TOKENS or PLACEHOLDER_TOKEN_RE.fullmatch(
                    t_posix
                ):
                    continue
                if (
                    t_posix.startswith(("./", "../", "/"))
                    or (single_token and t_posix in (".", ".."))
                    or WIN_ABS_PATH_RE.match(t_posix)
                    or _matches_path_ext(t_posix)
                    or (single_token and "/" in t_posix)
                ):
                    _add(t_posix)

    has_placeholder = bool(PLACEHOLDER_TOKEN_RE.search(cleaned))
    return candidates, has_placeholder


def _validate_fitness_path(
    raw_path: str,
    adr_file: pathlib.Path,
    repo_root: pathlib.Path,
) -> str | None:
    """Validates a fitness check path; returns None if valid, else error reason."""
    repo_res = repo_root.resolve()
    adr_dir_res = adr_file.parent.resolve()
    posix_raw = raw_path.strip().replace("\\", "/")
    if not posix_raw:
        return "fitness check path is empty"
    if posix_raw.startswith("/") or WIN_ABS_PATH_RE.match(posix_raw):
        return f"fitness check path {raw_path!r} escapes repository root (absolute path)"

    def _check_candidate(cand: pathlib.Path) -> tuple[pathlib.Path | None, str | None]:
        non_strict = cand.resolve(strict=False)
        if not non_strict.is_relative_to(repo_res):
            return None, f"fitness check path {raw_path!r} escapes repository root"
        if not cand.exists() and not cand.is_symlink():
            return None, None
        try:
            resolved = cand.resolve(strict=True)
        except OSError:
            return None, f"fitness check path {raw_path!r} is a broken symlink or unreadable"
        if not resolved.is_relative_to(repo_res):
            return None, f"fitness check path {raw_path!r} escapes repository root via symlink"
        return resolved, None

    chosen: pathlib.Path | None = None
    if posix_raw.startswith(("./", "../")) or posix_raw in (".", ".."):
        chosen, err = _check_candidate(adr_dir_res / posix_raw)
        if err is not None:
            return err
        if chosen is None:
            return f"fitness check path {raw_path!r} does not exist"
    else:
        chosen, err = _check_candidate(repo_res / posix_raw)
        if err is not None:
            return err
        if chosen is None:
            chosen, err2 = _check_candidate(adr_dir_res / posix_raw)
            if err2 is not None:
                return err2
        if chosen is None:
            return f"fitness check path {raw_path!r} does not exist"

    if chosen.is_dir() or not chosen.is_file():
        return f"fitness check path {raw_path!r} is a directory rather than a regular file"

    try:
        content = chosen.read_bytes()
    except OSError as err:
        return f"fitness check path {raw_path!r} could not be read ({err})"
    if not content.strip():
        return f"fitness check file {raw_path!r} is empty (0 non-whitespace bytes)"

    return None


def _audit_adr05_fitness_claims(
    records: Sequence[AdrRecord],
    repo_root: pathlib.Path,
) -> list[Finding]:
    """Audits ADR05: Accepted ADR fitness_check / Fitness Function backing."""
    findings: list[Finding] = []
    for rec in records:
        if rec.parsed.status != "Accepted":
            continue
        if not rec.parsed.fitness_claims:
            continue

        valid_count = 0
        placeholder_claims: list[int | None] = []

        for claim_line, claim_text in rec.parsed.fitness_claims:
            is_meta = (
                "fitness" not in rec.parsed.sections
                or rec.parsed.sections["fitness"][0] != claim_line
            )
            candidates, has_placeholder = _extract_fitness_path_candidates(
                claim_text, is_meta_line=is_meta
            )
            if not candidates:
                if is_meta or has_placeholder or not claim_text.strip():
                    placeholder_claims.append(claim_line)
                continue

            for cand in candidates:
                reason = _validate_fitness_path(cand, rec.path, repo_root)
                if reason is None:
                    valid_count += 1
                else:
                    loc = (
                        f"{rec.display_path}:{claim_line}"
                        if claim_line
                        else rec.display_path
                    )
                    findings.append(
                        Finding(
                            severity="WARNING",
                            code="ADR05",
                            wall="W5-AgentHarness",
                            path=loc,
                            message=(
                                f"Unbacked architectural fitness claim in Accepted "
                                f"ADR {rec.filename!r}: {reason}."
                            ),
                            instruction=(
                                f"Point `fitness_check` to an existing, non-empty "
                                "executable script or test strictly inside the repo."
                            ),
                            span_start=claim_line,
                            span_end=claim_line,
                        )
                    )

        if valid_count == 0 and placeholder_claims:
            first_line = placeholder_claims[0]
            loc = (
                f"{rec.display_path}:{first_line}"
                if first_line
                else rec.display_path
            )
            findings.append(
                Finding(
                    severity="WARNING",
                    code="ADR05",
                    wall="W5-AgentHarness",
                    path=loc,
                    message=(
                        f"Accepted ADR {rec.filename!r} declares a placeholder or "
                        "empty fitness claim with zero valid check paths."
                    ),
                    instruction=(
                        "Replace `TBD`/`TODO`/`none` with the relative path to a "
                        "real, non-empty automated fitness script or test file."
                    ),
                    span_start=first_line,
                    span_end=first_line,
                )
            )

    return findings


# ---------------------------------------------------------------------------
# Dependency & Import Rules: ADR04 (Tech Radar) & ADR06 (DIP)
# ---------------------------------------------------------------------------


def _parse_req_pkg_name(raw_spec: str) -> str | None:
    """Extracts PEP-503-normalized package name from a requirement specifier."""
    match = REQ_PKG_RE.match(raw_spec)
    if not match:
        return None
    return _normalize_pep503(match.group(1))


def _audit_adr04_requirements(
    req_path: pathlib.Path,
    display_path: str,
    radar: TechRadar,
    changed_lines: set[int] | None,
) -> list[Finding]:
    """Audits requirements*.txt lines against retired packages in tech_radar.json."""
    text = _read_utf8_bom_safe(req_path, display_path)
    raw_lines = text.splitlines()
    findings: list[Finding] = []

    logical_start: int | None = None
    buf = ""
    for line_no, raw_line in enumerate(raw_lines, start=1):
        stripped_comment = raw_line.split("#", 1)[0]
        if logical_start is None:
            if not stripped_comment.strip():
                continue
            logical_start = line_no
        if stripped_comment.rstrip().endswith("\\"):
            buf += stripped_comment.rstrip()[:-1] + " "
            continue
        buf += stripped_comment
        logical_end = line_no
        entry = buf.strip()
        start_ln = logical_start
        buf = ""
        logical_start = None

        if not entry or entry.startswith("-"):
            continue
        norm_pkg = _parse_req_pkg_name(entry)
        if norm_pkg is None or norm_pkg not in radar.retired_packages:
            continue
        if not _span_intersects_lines(start_ln, logical_end, changed_lines):
            continue
        label = radar.retired_labels.get(norm_pkg, norm_pkg)
        findings.append(
            Finding(
                severity="ERROR",
                code="ADR04",
                wall="W2-Parity",
                path=f"{display_path}:{start_ln}",
                message=(
                    f"Retired technology {label!r} (package `{norm_pkg}`) "
                    f"declared in {display_path}."
                ),
                instruction=(
                    f"Remove retired package `{norm_pkg}` from {display_path} "
                    "and migrate to an approved `default` or `trial` alternative."
                ),
                span_start=start_ln,
                span_end=logical_end,
            )
        )

    if buf.strip() and logical_start is not None:
        entry = buf.strip()
        if not entry.startswith("-"):
            norm_pkg = _parse_req_pkg_name(entry)
            if norm_pkg and norm_pkg in radar.retired_packages:
                if _span_intersects_lines(logical_start, len(raw_lines), changed_lines):
                    label = radar.retired_labels.get(norm_pkg, norm_pkg)
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="ADR04",
                            wall="W2-Parity",
                            path=f"{display_path}:{logical_start}",
                            message=(
                                f"Retired technology {label!r} (package `{norm_pkg}`) "
                                f"declared in {display_path}."
                            ),
                            instruction=(
                                f"Remove retired package `{norm_pkg}` from {display_path} "
                                "and migrate to an approved `default` or `trial` alternative."
                            ),
                            span_start=logical_start,
                            span_end=len(raw_lines),
                        )
                    )
    return findings


def _find_toml_dep_line(
    lines: Sequence[str],
    raw_spec: str,
    section_prefix: str = "",
) -> int | None:
    """Locates the 1-based line number of a dependency string in pyproject.toml."""
    needle = raw_spec.strip()
    pkg_m = REQ_PKG_RE.match(needle)
    pkg_pat = (
        re.compile(rf"['\"]\s*{re.escape(pkg_m.group(1))}\b", re.IGNORECASE)
        if pkg_m
        else None
    )

    def _search(restrict_section: bool) -> int | None:
        current_table = ""
        pkg_fallback: int | None = None
        for idx, line in enumerate(lines, start=1):
            hdr_m = TOML_TABLE_HEADER_RE.match(line)
            if hdr_m:
                current_table = hdr_m.group(1).strip().strip("\"'")
                continue
            if restrict_section and section_prefix:
                if (
                    current_table != section_prefix
                    and not current_table.startswith(f"{section_prefix}.")
                ):
                    continue
            code_part = line.split("#", 1)[0]
            if needle and needle in code_part:
                return idx
            if pkg_fallback is None and pkg_pat is not None and pkg_pat.search(code_part):
                pkg_fallback = idx
        return pkg_fallback

    if section_prefix:
        in_sec = _search(restrict_section=True)
        if in_sec is not None:
            return in_sec
    return _search(restrict_section=False)


def _audit_adr04_pyproject(
    toml_path: pathlib.Path,
    display_path: str,
    radar: TechRadar | None,
    changed_lines: set[int] | None,
) -> list[Finding]:
    """Parses pyproject.toml via tomllib (exit 2 on syntax error) & checks ADR04."""
    text = _read_utf8_bom_safe(toml_path, display_path)
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError) as err:
        raise FatalCliError(
            "INVALID_TOML",
            f"Invalid TOML syntax in {display_path}: {err}",
            f"Fix TOML syntax errors in {display_path} before re-running.",
        ) from err

    if radar is None or not radar.retired_packages:
        return []

    raw_lines = text.splitlines()
    specs: list[tuple[str, str]] = []  # (section_prefix, raw_spec)

    project = data.get("project")
    if isinstance(project, dict):
        deps = project.get("dependencies")
        if isinstance(deps, list):
            specs.extend(("project", s) for s in deps if isinstance(s, str))
        opt_deps = project.get("optional-dependencies")
        if isinstance(opt_deps, dict):
            for group_list in opt_deps.values():
                if isinstance(group_list, list):
                    specs.extend(
                        ("project.optional-dependencies", s)
                        for s in group_list
                        if isinstance(s, str)
                    )

    build_system = data.get("build-system")
    if isinstance(build_system, dict):
        build_reqs = build_system.get("requires")
        if isinstance(build_reqs, list):
            specs.extend(
                ("build-system", s) for s in build_reqs if isinstance(s, str)
            )

    dep_groups = data.get("dependency-groups")
    if isinstance(dep_groups, dict):
        for group_list in dep_groups.values():
            if isinstance(group_list, list):
                # PEP 735 lists may mix requirement strings and `{include-group = "..."}` dicts.
                specs.extend(
                    ("dependency-groups", s)
                    for s in group_list
                    if isinstance(s, str)
                )

    findings: list[Finding] = []
    seen_hits: set[tuple[str, int | None]] = set()
    for section_prefix, spec in specs:
        norm_pkg = _parse_req_pkg_name(spec)
        if norm_pkg is None or norm_pkg not in radar.retired_packages:
            continue
        line_no = _find_toml_dep_line(raw_lines, spec, section_prefix)
        if not _span_intersects_lines(line_no, line_no, changed_lines):
            continue
        key = (norm_pkg, line_no)
        if key in seen_hits:
            continue
        seen_hits.add(key)
        label = radar.retired_labels.get(norm_pkg, norm_pkg)
        loc = f"{display_path}:{line_no}" if line_no else display_path
        findings.append(
            Finding(
                severity="ERROR",
                code="ADR04",
                wall="W2-Parity",
                path=loc,
                message=(
                    f"Retired technology {label!r} (package `{norm_pkg}`) "
                    f"declared in {display_path}."
                ),
                instruction=(
                    f"Remove retired package `{norm_pkg}` from {display_path} "
                    "and migrate to an approved `default` or `trial` alternative."
                ),
                span_start=line_no,
                span_end=line_no,
            )
        )
    return findings


def _import_matches_retired(
    imported_segs: tuple[str, ...],
    retired_segs: tuple[str, ...],
) -> bool:
    """Returns True if normalized imported module segments match a retired target."""
    if not imported_segs or not retired_segs:
        return False
    if len(retired_segs) > len(imported_segs):
        return False
    return imported_segs[: len(retired_segs)] == retired_segs


def _parse_python_file(
    fp: pathlib.Path,
    display_path: str,
) -> ast.Module:
    """Reads and parses a Python file as UTF-8 (BOM-safe), exit 2 on failure."""
    source = _read_utf8_bom_safe(fp, display_path)
    try:
        return ast.parse(source, filename=display_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "SYNTAX_ERROR",
            f"Could not parse Python syntax in {display_path}: {err}",
            f"Fix syntax errors or null bytes in {display_path} before re-running.",
        ) from err


def _iter_ast_nodes(tree: ast.AST) -> list[ast.AST]:
    """Iterative pre-order traversal of AST nodes (immune to deep recursion)."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = [tree]
    while stack:
        cur = stack.pop()
        nodes.append(cur)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return nodes


def _audit_adr04_python(
    tree: ast.Module,
    display_path: str,
    radar: TechRadar,
) -> list[Finding]:
    """Audits Python import statements against retired technologies (ADR04)."""
    if not radar.retired_imports:
        return []
    findings: list[Finding] = []
    seen_hits: set[tuple[int, str]] = set()

    for node in _iter_ast_nodes(tree):
        if isinstance(node, ast.Import):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            for alias in node.names:
                imp_segs = _normalize_import_segments(alias.name)
                for ret_segs in radar.retired_imports:
                    if _import_matches_retired(imp_segs, ret_segs):
                        ret_key = ".".join(ret_segs)
                        if (node.lineno, ret_key) in seen_hits:
                            break
                        seen_hits.add((node.lineno, ret_key))
                        label = radar.retired_labels.get(ret_key, ret_key)
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="ADR04",
                                wall="W2-Parity",
                                path=f"{display_path}:{node.lineno}",
                                message=(
                                    f"Retired technology {label!r} imported via "
                                    f"`import {alias.name}`."
                                ),
                                instruction=(
                                    f"Remove import of retired module `{alias.name}` "
                                    "and replace it with an approved `default` or "
                                    "`trial` dependency from tech_radar.json."
                                ),
                                span_start=node.lineno,
                                span_end=end_ln,
                            )
                        )
                        break
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0 or not node.module:
                continue
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            candidates: list[tuple[str, tuple[str, ...]]] = [
                (node.module, _normalize_import_segments(node.module))
            ]
            for alias in node.names:
                if alias.name != "*":
                    full = f"{node.module}.{alias.name}"
                    candidates.append((full, _normalize_import_segments(full)))
            for raw_mod, imp_segs in candidates:
                matched = False
                for ret_segs in radar.retired_imports:
                    if _import_matches_retired(imp_segs, ret_segs):
                        ret_key = ".".join(ret_segs)
                        if (node.lineno, ret_key) not in seen_hits:
                            seen_hits.add((node.lineno, ret_key))
                            label = radar.retired_labels.get(ret_key, ret_key)
                            findings.append(
                                Finding(
                                    severity="ERROR",
                                    code="ADR04",
                                    wall="W2-Parity",
                                    path=f"{display_path}:{node.lineno}",
                                    message=(
                                        f"Retired technology {label!r} imported "
                                        f"from `{raw_mod}`."
                                    ),
                                    instruction=(
                                        f"Remove import from retired module `{raw_mod}` "
                                        "and migrate to an approved `default` or "
                                        "`trial` alternative from tech_radar.json."
                                    ),
                                    span_start=node.lineno,
                                    span_end=end_ln,
                                )
                            )
                        matched = True
                        break
                if matched:
                    break

    return findings


def _is_composition_root(
    rel_posix: str,
    extra_roots: Sequence[str],
) -> bool:
    """Returns True if rel_posix is an exempt DI composition root."""
    norm = _normalize_posix(rel_posix)
    if not norm:
        return False
    parts = norm.split("/")
    filename = parts[-1].lower()
    if filename in DEFAULT_COMPOSITION_ROOT_FILES:
        return True
    if any(seg.lower() in DEFAULT_COMPOSITION_ROOT_DIRS for seg in parts[:-1]):
        return True
    if extra_roots and _matches_path_rules(norm, extra_roots):
        return True
    stripped = norm[4:] if norm.startswith("src/") else norm
    if extra_roots and stripped != norm and _matches_path_rules(stripped, extra_roots):
        return True
    return False


def _matches_high_level_paths(
    rel_posix: str,
    high_level_paths: Sequence[str],
) -> bool:
    """Matches a Python file path against DIP high_level_paths (src/-aware)."""
    norm = _normalize_posix(rel_posix)
    if not norm:
        return False
    if _matches_path_rules(norm, high_level_paths):
        return True
    if norm.startswith("src/") and _matches_path_rules(norm[4:], high_level_paths):
        return True
    dir_parts = norm.split("/")[:-1]
    for raw_rule in high_level_paths:
        rule = _normalize_posix(raw_rule)
        if not rule or "/" in rule or any(ch in rule for ch in ("*", "?", "[")):
            continue
        if rule in dir_parts:
            return True
    return False


def _resolve_import_module_parts(
    rel_posix: str,
    node: ast.Import | ast.ImportFrom,
) -> list[tuple[str, tuple[str, ...], tuple[str, ...]]]:
    """Resolves AST imports into (display, module_parts, full_parts) triples.

    `module_parts` contains only module/package segments (excluding leaf symbol
    names on `from pkg.mod import symbol`, while including the imported module on
    `import pkg` and `from .. import submod`). `full_parts` includes the leaf
    alias for explicit multi-segment matching (for example `from adapters import
    postgres` matching `adapters.postgres`).
    """
    norm_rel = _normalize_posix(rel_posix)
    file_parts = norm_rel.split("/")
    if file_parts and file_parts[-1].endswith(".py"):
        file_parts[-1] = file_parts[-1][:-3]
    pkg_parts = file_parts[:-1]

    resolved: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            parts = tuple(p for p in alias.name.split(".") if p)
            if parts:
                resolved.append((alias.name, parts, parts))
    else:
        if node.level == 0:
            base_parts = tuple(p for p in (node.module or "").split(".") if p)
            if not base_parts:
                return []
            if any(alias.name == "*" for alias in node.names):
                resolved.append((".".join(base_parts), base_parts, base_parts))
            else:
                for alias in node.names:
                    full = base_parts + (alias.name,)
                    resolved.append((".".join(full), base_parts, full))
        else:
            up = node.level - 1
            if up > len(pkg_parts):
                anchor: list[str] = []
            elif up == 0:
                anchor = list(pkg_parts)
            else:
                anchor = list(pkg_parts[:-up])
            mod_tail = [p for p in (node.module or "").split(".") if p]
            base_parts = tuple(anchor + mod_tail)
            if any(alias.name == "*" for alias in node.names):
                if base_parts:
                    resolved.append((".".join(base_parts), base_parts, base_parts))
            elif not mod_tail:
                # `from . import submod` / `from .. import adapters`: alias IS a module.
                for alias in node.names:
                    full = base_parts + (alias.name,)
                    if full:
                        resolved.append((".".join(full), full, full))
            else:
                for alias in node.names:
                    full = base_parts + (alias.name,)
                    if full:
                        resolved.append((".".join(full), base_parts, full))
    return resolved


def _is_multi_segment_or_glob_dip_pattern(raw_pattern: str) -> bool:
    """Returns True if raw_pattern is an explicit multi-segment path or glob."""
    norm_pat = _normalize_posix(raw_pattern)
    if norm_pat.startswith("src/"):
        norm_pat = norm_pat[4:]
    elif norm_pat.startswith("src."):
        norm_pat = norm_pat[4:]
    if norm_pat.endswith(".py"):
        norm_pat = norm_pat[:-3]
    if any(ch in norm_pat for ch in ("*", "?", "[")):
        return True
    pat_parts = [p for p in norm_pat.replace("/", ".").split(".") if p]
    return len(pat_parts) >= 2


def _dip_pattern_match_index(
    mod_parts: tuple[str, ...],
    full_parts: tuple[str, ...],
    raw_pattern: str,
) -> int | None:
    """Returns earliest segment index where raw_pattern matches, or None.

    Coordinates are normalized by stripping an optional leading `src` segment
    so single-segment `allowed_ports` and `forbidden_concrete_imports` indices
    are directly comparable. Single-segment patterns match module/package
    segments (`mod_parts`) only so leaf imported symbols cannot trigger false
    positives (`from domain.constants import db`) or bypasses (`from
    adapters.network import ports`). Multi-segment/glob patterns check both
    `mod_parts` and `full_parts`.
    """
    norm_pat = _normalize_posix(raw_pattern)
    if not norm_pat:
        return None
    if norm_pat.startswith("src/"):
        norm_pat = norm_pat[4:]
    elif norm_pat.startswith("src."):
        norm_pat = norm_pat[4:]
    if norm_pat.endswith(".py"):
        norm_pat = norm_pat[:-3]

    mod_norm = (
        mod_parts[1:]
        if mod_parts and mod_parts[0].lower() == "src"
        else mod_parts
    )
    full_norm = (
        full_parts[1:]
        if full_parts and full_parts[0].lower() == "src"
        else full_parts
    )

    if any(ch in norm_pat for ch in ("*", "?", "[")):
        glob_pat = norm_pat.replace(".", "/")
        for parts in (mod_parts, mod_norm, full_parts, full_norm):
            if _glob_match("/".join(parts), glob_pat):
                return 0
        return None

    pat_parts = tuple(
        p.lower() for p in norm_pat.replace("/", ".").split(".") if p
    )
    if not pat_parts:
        return None

    targets = (mod_norm,) if len(pat_parts) == 1 else (mod_norm, full_norm)
    for cand in targets:
        if not cand or len(pat_parts) > len(cand):
            continue
        low_cand = tuple(p.lower() for p in cand)
        if len(pat_parts) == 1:
            for idx, seg in enumerate(low_cand):
                if seg == pat_parts[0]:
                    return idx
        else:
            max_start = len(low_cand) - len(pat_parts)
            for idx in range(max_start + 1):
                if low_cand[idx : idx + len(pat_parts)] == pat_parts:
                    return idx
    return None


def _dip_match_path_for_file(
    py_fp: pathlib.Path,
    display_path: str,
    target: pathlib.Path,
    target_raw: pathlib.Path,
    policy: AdrPolicy,
) -> str:
    """Computes a relative-style path for DIP classification on single-file targets."""
    if not target.is_file():
        return display_path
    if policy.path is not None:
        pol_root = policy.path.parent.resolve()
        if py_fp.resolve().is_relative_to(pol_root):
            return py_fp.resolve().relative_to(pol_root).as_posix()
    if not target_raw.is_absolute():
        norm_raw = _normalize_posix(target_raw.as_posix())
        if norm_raw:
            return norm_raw
    parts = [p for p in target_raw.parts if p not in ("/", "\\", "")]
    if len(parts) > 3:
        parts = parts[-3:]
    return "/".join(parts) if parts else display_path


def _audit_adr06_python(
    tree: ast.Module,
    display_path: str,
    match_path: str,
    policy: AdrPolicy,
) -> list[Finding]:
    """Audits Python AST imports in high-level modules for DIP violations (ADR06)."""
    if _is_composition_root(match_path, policy.composition_roots):
        return []

    matching_rules = [
        rule
        for rule in policy.dip_rules
        if _matches_high_level_paths(match_path, rule.high_level_paths)
        and not _is_composition_root(match_path, rule.exempt_paths)
    ]
    if not matching_rules:
        return []

    findings: list[Finding] = []
    seen_hits: set[tuple[int, str]] = set()

    for node in _iter_ast_nodes(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
        resolved_imports = _resolve_import_module_parts(match_path, node)
        for mod_label, mod_parts, full_parts in resolved_imports:
            for rule in matching_rules:
                explicit_allowed = any(
                    _is_multi_segment_or_glob_dip_pattern(allowed)
                    and _dip_pattern_match_index(mod_parts, full_parts, allowed)
                    is not None
                    for allowed in rule.allowed_ports
                )
                if explicit_allowed:
                    continue

                matched_forbidden: str | None = None
                best_forb_idx: int | None = None
                for forb in rule.forbidden_concrete_imports:
                    idx = _dip_pattern_match_index(mod_parts, full_parts, forb)
                    if idx is not None and (
                        best_forb_idx is None or idx < best_forb_idx
                    ):
                        best_forb_idx = idx
                        matched_forbidden = forb
                if matched_forbidden is None or best_forb_idx is None:
                    continue

                # Single-segment allowed_ports (e.g. `ports`, `protocols`,
                # `interfaces`) exempt canonical port modules when the port
                # package segment precedes any forbidden concrete segment
                # (`ports.db`, `domain.ports.db`), but do not exempt concrete
                # adapter subpackages (`adapters.ports`).
                port_indices = [
                    idx
                    for allowed in rule.allowed_ports
                    if not _is_multi_segment_or_glob_dip_pattern(allowed)
                    for idx in (
                        _dip_pattern_match_index(mod_parts, full_parts, allowed),
                    )
                    if idx is not None
                ]
                if port_indices and min(port_indices) < best_forb_idx:
                    continue

                hit_key = (node.lineno, matched_forbidden)
                if hit_key in seen_hits:
                    continue
                seen_hits.add(hit_key)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="ADR06",
                        wall="W3-MonolithLifecycle",
                        path=f"{display_path}:{node.lineno}",
                        message=(
                            f"DIP violation: high-level module `{display_path}` "
                            f"directly imports concrete dependency `{mod_label}` "
                            f"(forbidden pattern `{matched_forbidden}`)."
                        ),
                        instruction=(
                            "Depend on an abstract Protocol/port interface under "
                            "`ports/` or `protocols/` and inject the concrete "
                            "adapter from a composition root (`wiring/` or `main.py`)."
                        ),
                        span_start=node.lineno,
                        span_end=end_ln,
                    )
                )
                break

    return findings


# ---------------------------------------------------------------------------
# Rendering, Argument Parsing & Main Execution
# ---------------------------------------------------------------------------


def _finding_sort_key(finding: Finding) -> tuple[str, int, str, str]:
    """Deterministic sort key: (file_path, span_start or 0, code, message)."""
    file_part = TRAILING_LINE_RE.sub("", finding.path)
    return (file_part, finding.span_start or 0, finding.code, finding.message)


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


_KNOWN_CLI_FLAGS: frozenset[str] = frozenset({
    "-h",
    "--help",
    "--adr-dir",
    "--radar",
    "--policy",
    "--diff-only",
    "--base-ref",
    "--changed-files",
    "--strict",
    "--json",
})


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parses CLI options using the JSON-aware argument parser."""
    raw_argv = list(argv) if argv is not None else sys.argv[1:]
    as_json = "--json" in raw_argv
    for idx, tok in enumerate(raw_argv):
        if tok == "--base-ref" and idx + 1 < len(raw_argv):
            nxt = raw_argv[idx + 1]
            if nxt.startswith("-") and nxt.split("=", 1)[0] not in _KNOWN_CLI_FLAGS:
                code = _emit_fatal(
                    "INVALID_BASE_REF",
                    f"Invalid `--base-ref` value {nxt!r}; must not start with '-'.",
                    (
                        "Pass a valid git commit, tag, or branch ref "
                        "(for example, HEAD or main) to --base-ref."
                    ),
                    as_json,
                )
                raise SystemExit(code)

    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Read-only gate for Architecture Decision Records, Tech Radar "
            "compliance, fitness-function backing, and DIP boundaries "
            "(ADR01-ADR06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Repository root, ADR directory, source directory, or file to audit.",
    )
    parser.add_argument(
        "--adr-dir",
        help=(
            "Optional ADR Markdown directory (auto-discovers docs/adr, "
            "docs/adrs, adr, adrs, or direct ADR files when omitted)."
        ),
    )
    parser.add_argument(
        "--radar",
        help=(
            "Optional path to tech_radar.json (auto-discovered at "
            "<path>/tech_radar.json when omitted)."
        ),
    )
    parser.add_argument(
        "--policy",
        help=(
            "Optional path to adr_policy.json (auto-discovered at "
            "<path>/adr_policy.json or fitness_policy.json when omitted)."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope ADR04/ADR06 to changed files/lines and run ADR03 git "
            "immutability checks while keeping ADR01/ADR02/ADR05 directory-wide."
        ),
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only and ADR03 (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        help="Comma-separated changed file paths strictly within <path>.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (ADR05) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits the target path against all ADR01-ADR06 rules.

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
    _validate_base_ref_syntax(args.base_ref)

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
            f"Pass a regular file or directory path to {TOOL_NAME}.",
        )

    audited_root = target if target.is_dir() else target.parent
    raw_root_abs = pathlib.Path(
        os.path.abspath(str(target_raw if target.is_dir() else target_raw.parent))
    )

    # 1. Resolve optional tech_radar.json.
    radar: TechRadar | None = None
    if args.radar is not None:
        radar_cand = _resolve_cli_secondary_path(args.radar, (audited_root,))
        radar_res = _check_symlink_escape(
            radar_cand, audited_root, "--radar", raw_root_abs=raw_root_abs
        )
        radar_disp = _display_path_for(radar_res, target)
        radar = _load_tech_radar(radar_res, radar_disp)
    elif target.is_file() and target.name == DEFAULT_RADAR_NAME:
        radar = _load_tech_radar(target, target.name)
    elif target.is_dir():
        auto_radar = target / DEFAULT_RADAR_NAME
        if auto_radar.exists() or auto_radar.is_symlink():
            radar_res = _check_symlink_escape(
                auto_radar,
                audited_root,
                DEFAULT_RADAR_NAME,
                raw_root_abs=raw_root_abs,
            )
            radar = _load_tech_radar(radar_res, DEFAULT_RADAR_NAME)

    # 2. Resolve optional adr_policy.json / fitness_policy.json.
    policy: AdrPolicy
    if args.policy is not None:
        policy_cand = _resolve_cli_secondary_path(args.policy, (audited_root,))
        policy_res = _check_symlink_escape(
            policy_cand, audited_root, "--policy", raw_root_abs=raw_root_abs
        )
        policy_disp = _display_path_for(policy_res, target)
        policy = _load_adr_policy(policy_res, policy_disp)
    elif target.is_file() and target.name in DEFAULT_POLICY_NAMES:
        policy = _load_adr_policy(target, target.name)
    elif target.is_dir():
        loaded_policy: AdrPolicy | None = None
        for pname in DEFAULT_POLICY_NAMES:
            auto_pol = target / pname
            if auto_pol.exists() or auto_pol.is_symlink():
                pol_res = _check_symlink_escape(
                    auto_pol, audited_root, pname, raw_root_abs=raw_root_abs
                )
                loaded_policy = _load_adr_policy(pol_res, pname)
                break
        policy = loaded_policy if loaded_policy is not None else _default_adr_policy()
    else:
        policy = _default_adr_policy()

    # 3. Resolve ADR directory and ADR Markdown files.
    adr_dir, adr_files = _discover_adr_dir(
        target, audited_root, args.adr_dir, raw_root_abs=raw_root_abs
    )
    secondary_roots: list[pathlib.Path] = []
    if adr_dir is not None and adr_dir != target:
        secondary_roots.append(adr_dir)

    # 4. Resolve diff-only / changed-files scoping.
    audited_roots: list[pathlib.Path] = [target]
    diff_active = bool(args.diff_only or args.changed_files is not None)
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    git_bundle: GitDiffBundle | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        git_bundle = _collect_git_diff_for_roots(audited_roots, args.base_ref)
        diff_map = git_bundle.diff_map

    checked_files: set[str] = set()
    all_findings: list[Finding] = []

    if radar is not None:
        checked_files.add(radar.display_path)
    if policy.display_path is not None:
        checked_files.add(policy.display_path)

    # 5. ADR-directory-wide rules: ADR01, ADR02, ADR05.
    adr_records: list[AdrRecord] = []
    for adr_fp in adr_files:
        disp = _display_path_for(adr_fp, target, secondary_roots)
        checked_files.add(disp)
        text = _read_utf8_bom_safe(adr_fp, disp)
        parsed = _parse_adr_text(text)
        fname_m = ADR_FILENAME_RE.match(adr_fp.name)
        adr_id = fname_m.group(1) if fname_m else None
        adr_records.append(
            AdrRecord(
                path=adr_fp,
                display_path=disp,
                filename=adr_fp.name,
                adr_id=adr_id,
                parsed=parsed,
            )
        )

    if adr_records:
        all_findings.extend(_audit_adr01_and_adr02(adr_records))
        all_findings.extend(_audit_adr05_fitness_claims(adr_records, audited_root))

    # 6. ADR03 git immutability check (strictly gated on --diff-only without --changed-files).
    if git_bundle is not None:
        all_findings.extend(
            _audit_adr03_git_immutability(
                git_bundle,
                args.base_ref,
                adr_dir,
                target,
                audited_root,
                raw_root_abs,
                checked_files,
            )
        )

    # 7. Dependency files: pyproject.toml (always parsed fail-closed) & requirements*.txt (ADR04).
    toml_files = _discover_files(target, lambda p: p.name == "pyproject.toml")
    for toml_fp in toml_files:
        if diff_map is not None and toml_fp not in diff_map:
            continue
        disp = _display_path_for(toml_fp, target)
        checked_files.add(disp)
        changed_lines = diff_map.get(toml_fp) if diff_map is not None else None
        all_findings.extend(
            _audit_adr04_pyproject(toml_fp, disp, radar, changed_lines)
        )

    if radar is not None and radar.retired_packages:
        req_files = _discover_files(
            target,
            lambda p: p.name.startswith("requirements") and p.name.endswith(".txt"),
        )
        for req_fp in req_files:
            if diff_map is not None and req_fp not in diff_map:
                continue
            disp = _display_path_for(req_fp, target)
            checked_files.add(disp)
            changed_lines = diff_map.get(req_fp) if diff_map is not None else None
            all_findings.extend(
                _audit_adr04_requirements(req_fp, disp, radar, changed_lines)
            )

    # 8. Python AST rules: ADR04 (imports) & ADR06 (DIP) on non-test .py files.
    py_files = _discover_files(target, lambda p: p.suffix == ".py")
    for py_fp in py_files:
        if _is_test_py_file(py_fp, target if target.is_dir() else None):
            continue
        if diff_map is not None and py_fp not in diff_map:
            continue
        disp = _display_path_for(py_fp, target)
        checked_files.add(disp)
        tree = _parse_python_file(py_fp, disp)

        file_findings: list[Finding] = []
        if radar is not None:
            file_findings.extend(_audit_adr04_python(tree, disp, radar))
        dip_match_path = _dip_match_path_for_file(
            py_fp, disp, target, target_raw, policy
        )
        file_findings.extend(
            _audit_adr06_python(tree, disp, dip_match_path, policy)
        )

        if diff_map is not None:
            changed_lines = diff_map.get(py_fp)
            file_findings = [
                f
                for f in file_findings
                if _span_intersects_lines(f.span_start, f.span_end, changed_lines)
            ]
        all_findings.extend(file_findings)

    # 9. Apply --strict promotion and deterministic sorting.
    final_findings: list[Finding] = []
    for finding in all_findings:
        if args.strict and finding.severity == "WARNING":
            final_findings.append(dataclasses.replace(finding, severity="ERROR"))
        else:
            final_findings.append(finding)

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
            "Simplify deeply nested Python expressions or JSON structures and retry.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
