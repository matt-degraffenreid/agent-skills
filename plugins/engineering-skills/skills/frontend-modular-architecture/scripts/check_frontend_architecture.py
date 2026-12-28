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
"""Audits frontend modules, styles, tokens, and MFE boundaries (FMA01-FMA06).

Enforces modular frontend architecture, design-token, and micro-frontend rules:
  FMA01  Network-in-presentation leak (fetch/axios in UI presentation files)
  FMA02  Request-waterfall anti-pattern (sequential independent awaits / loops)
  FMA03  Design Token bypass (hardcoded CSS/inline values or undefined var())
  FMA04  Segregated DOM / Presentation-Domain Separation breach in domain code
  FMA05  Monolithic UI component missing Headless Component hook extraction
  FMA06  Micro Frontend boundary violation or shared global mutable state

Typical usage example:

    python3 -B check_frontend_architecture.py . --strict --json
    python3 -B check_frontend_architecture.py src/ --tokens design-tokens.json \
        --boundaries mfe_boundaries.json --diff-only --base-ref HEAD --json
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
from collections.abc import Sequence
import dataclasses
import json
import os
import pathlib
import posixpath
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "check_frontend_architecture"
DEFAULT_TOKENS_NAME = "design-tokens.json"
DEFAULT_BOUNDARIES_NAME = "mfe_boundaries.json"
DEFAULT_MAX_COMPONENT_HOOKS = 4
DEFAULT_MAX_COMPONENT_LINES = 150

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

JS_TS_EXTS: frozenset[str] = frozenset({".ts", ".tsx", ".js", ".jsx"})
JSX_EXTS: frozenset[str] = frozenset({".tsx", ".jsx"})
STYLE_EXTS: frozenset[str] = frozenset({".css", ".scss"})
FRONTEND_EXTS: frozenset[str] = JS_TS_EXTS | STYLE_EXTS
STRIPPABLE_MODULE_EXTS: tuple[str, ...] = (
    ".tsx",
    ".ts",
    ".jsx",
    ".js",
    ".mjs",
    ".cjs",
)

PRESENTATION_DIRS: frozenset[str] = frozenset({
    "components",
    "views",
    "pages",
    "ui",
})

NETWORK_EXEMPT_DIRS: frozenset[str] = frozenset({
    "services",
    "api",
    "clients",
    "repositories",
})

DOMAIN_DIRS: frozenset[str] = frozenset({
    "domain",
    "models",
    "model",
    "logic",
    "state",
    "store",
    "services",
})

DOM_EXEMPT_DIRS: frozenset[str] = frozenset({
    "components",
    "views",
    "pages",
    "ui",
    "dom",
    "adapters",
    "browser",
})

SINGLE_FILE_DIR_HINTS: frozenset[str] = (
    PRESENTATION_DIRS
    | NETWORK_EXEMPT_DIRS
    | DOMAIN_DIRS
    | DOM_EXEMPT_DIRS
    | frozenset({"hooks"})
)

JS_STRING_PREFIX_KEYWORDS: frozenset[str] = frozenset({
    "return",
    "case",
    "throw",
    "typeof",
    "void",
    "delete",
    "in",
    "of",
    "await",
    "yield",
    "else",
    "import",
    "from",
    "export",
    "as",
    "default",
    "extends",
})

JS_REGEX_PREFIX_KEYWORDS: frozenset[str] = frozenset({
    "return",
    "case",
    "throw",
    "typeof",
    "void",
    "delete",
    "in",
    "of",
    "await",
    "yield",
    "new",
    "else",
    "do",
})

JS_REGEX_PREFIX_CHARS: frozenset[str] = frozenset(
    "([{:;,=!?&|^~+-*%"
)

JS_KEYWORDS_NOT_VARS: frozenset[str] = frozenset({
    "await",
    "async",
    "break",
    "case",
    "catch",
    "class",
    "const",
    "continue",
    "default",
    "delete",
    "do",
    "else",
    "export",
    "extends",
    "false",
    "finally",
    "for",
    "from",
    "function",
    "if",
    "import",
    "in",
    "instanceof",
    "let",
    "new",
    "null",
    "of",
    "return",
    "static",
    "super",
    "switch",
    "this",
    "throw",
    "true",
    "try",
    "typeof",
    "undefined",
    "var",
    "void",
    "while",
    "with",
    "yield",
})

CSS_SPACING_AND_FONT_PROPS: frozenset[str] = frozenset({
    "padding",
    "padding-top",
    "padding-right",
    "padding-bottom",
    "padding-left",
    "padding-inline",
    "padding-inline-start",
    "padding-inline-end",
    "padding-block",
    "padding-block-start",
    "padding-block-end",
    "margin",
    "margin-top",
    "margin-right",
    "margin-bottom",
    "margin-left",
    "margin-inline",
    "margin-inline-start",
    "margin-inline-end",
    "margin-block",
    "margin-block-start",
    "margin-block-end",
    "gap",
    "row-gap",
    "column-gap",
    "grid-gap",
    "grid-row-gap",
    "grid-column-gap",
    "font-size",
})

JSX_SPACING_AND_FONT_PROPS: frozenset[str] = (
    CSS_SPACING_AND_FONT_PROPS
    | frozenset({
        "paddingTop",
        "paddingRight",
        "paddingBottom",
        "paddingLeft",
        "paddingInline",
        "paddingInlineStart",
        "paddingInlineEnd",
        "paddingBlock",
        "paddingBlockStart",
        "paddingBlockEnd",
        "marginTop",
        "marginRight",
        "marginBottom",
        "marginLeft",
        "marginInline",
        "marginInlineStart",
        "marginInlineEnd",
        "marginBlock",
        "marginBlockStart",
        "marginBlockEnd",
        "rowGap",
        "columnGap",
        "gridGap",
        "gridRowGap",
        "gridColumnGap",
        "fontSize",
    })
)

SKIPPED_TEST_FILE_RE = re.compile(
    r"\.(?:test|spec|stories)\.[^.]+$", re.IGNORECASE
)
PRESENTATION_STEM_RE = re.compile(
    r"(?:View|Page|Component|Card|Modal|Panel)$"
)
PRESENTATION_KEBAB_STEM_RE = re.compile(
    r"[-_](?:view|page|component|card|modal|panel)$", re.IGNORECASE
)
HOOK_FILE_STEM_RE = re.compile(r"^use(?:[A-Z0-9_]|$)")
QUERY_HOOK_STEM_RE = re.compile(r"^use[A-Za-z0-9_]*Query$")
TOKEN_STYLESHEET_STEM_RE = re.compile(r"(?:tokens|variables)", re.IGNORECASE)
DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
WIN_ABS_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")

_OPT_DOT = r"\s*(?:\?\.|\.)\s*"
_DOC_MEMBER = (
    r"(?:querySelector(?:All)?|getElementById"
    r"|getElementsBy[A-Za-z]+|createElement|body|cookie)"
)
_WIN_MEMBER = r"(?:location|history|localStorage|sessionStorage|alert)"

# FMA01: direct fetch/axios calls in presentation modules (callee head;
# optional balanced TS generics + `(` verified linearly by helper).
FMA01_NETWORK_HEAD_RE = re.compile(
    r"(?<![.\w$])(?:"
    rf"(?:window|globalThis){_OPT_DOT}fetch"
    r"|fetch"
    rf"|axios(?:{_OPT_DOT}(?!isAxiosError\b|isCancel\b)[A-Za-z_$][A-Za-z0-9_$]*)?"
    r")\b"
)

# FMA02: await network/fetch calls, Promise.all, loops, async/useEffect headers.
FMA02_AWAIT_NET_HEAD_RE = re.compile(
    r"\bawait\s+(?:"
    rf"(?:window|globalThis){_OPT_DOT}fetch"
    r"|fetch(?:[A-Z][A-Za-z0-9_$]*)?"
    rf"|axios(?:{_OPT_DOT}(?!isAxiosError\b|isCancel\b)[A-Za-z_$][A-Za-z0-9_$]*)?"
    rf"|(?:api|client){_OPT_DOT}[A-Za-z_$][A-Za-z0-9_$]*"
    r")\b"
)
FMA02_PROMISE_CONCURRENT_RE = re.compile(
    r"\bawait\s+Promise\s*\.\s*(?:all|allSettled|race|any)\s*\("
)
FMA02_LOOP_HEADER_RE = re.compile(
    r"(?:^|[;{}()\s])(?:for(?:\s+await)?\s*\(|while\s*\(|do\b)"
)
FMA02_LOOP_KW_RE = re.compile(r"\b(?:for(?:\s+await)?|while)\s*\(")
FMA02_ASYNC_HEADER_RE = re.compile(r"\basync\b")
FMA02_USE_EFFECT_HEADER_RE = re.compile(r"\buse(?:Layout)?Effect\s*\(")
FMA02_FUNC_BOUNDARY_RE = re.compile(r"(?:\bfunction\b|=>)")
IDENT_RE = re.compile(r"\b[A-Za-z_$][A-Za-z0-9_$]*\b")

# FMA03: CSS / inline-style token checks.
CSS_CUSTOM_PROP_DECL_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:")
CSS_VAR_REF_RE = re.compile(r"\bvar\s*\(\s*(--[A-Za-z0-9_-]+)")
CSS_HEX_COLOR_RE = re.compile(
    r"(?<![A-Za-z0-9_-])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![A-Za-z0-9_-])"
)
CSS_FUNC_COLOR_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:rgba?|hsla?)\s*\(", re.IGNORECASE
)
CSS_PX_LITERAL_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])(-?\d+(?:\.\d+)?)px(?![A-Za-z0-9_-])",
    re.IGNORECASE,
)
CSS_URL_CALL_RE = re.compile(r"\burl\s*\([^)]*\)", re.IGNORECASE)
CSS_QUOTED_STR_RE = re.compile(r"""(['"])(?:\\.|(?!\1)[^\\\n])*\1""")
CSS_ROOT_SELECTOR_RE = re.compile(r"(?:^|[,\s]):root(?:\s|$|,|:|\[|\.)")
JSX_STYLE_OPEN_RE = re.compile(r"\bstyle\s*=\s*\{\s*\{")
JSX_NUMERIC_LITERAL_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*$")
JS_QUOTED_STR_RE = re.compile(r"""(['"`])((?:\\.|(?!\1)[^\\])*)\1""")

# FMA04: Direct DOM / browser global access in pure domain modules
# (supports `.` and optional chaining `?.`, including globalThis.document/window).
FMA04_DOM_ACCESS_RE = re.compile(
    r"(?<![.\w$])(?:"
    rf"document{_OPT_DOT}{_DOC_MEMBER}"
    rf"|(?:window|globalThis){_OPT_DOT}(?:"
    rf"document(?:{_OPT_DOT}{_DOC_MEMBER})?"
    rf"|window(?:{_OPT_DOT}{_WIN_MEMBER})?"
    rf"|{_WIN_MEMBER}"
    r")"
    r")\b"
    rf"|{_OPT_DOT}(?:innerHTML|outerHTML)\b"
)

# FMA05: Real JSX markup (including fragments `</>`) & raw React state/effect hooks.
FMA05_JSX_CLOSING_TAG_RE = re.compile(r"</(?:[A-Za-z][A-Za-z0-9_.-]*)?\s*>")
FMA05_JSX_SELF_CLOSING_RE = re.compile(
    r"(?<![A-Za-z0-9_.$])<[A-Za-z][A-Za-z0-9_.]*(?:\s+(?:[^<>=]|=(?!>)|=>)*)?/>"
)
FMA05_RAW_HOOK_HEAD_RE = re.compile(
    r"(?<![.\w$])(?:React\s*\.\s*)?"
    r"(?:useState|useEffect|useReducer|useMemo|useCallback|useRef)\b"
)

# FMA06: Shared global mutable state writes on window / globalThis
# (supports dot, bracket, globalThis.window, and strict-TS `(window as ...)`.).
FMA06_GLOBAL_WRITE_RE = re.compile(
    r"(?:"
    r"(?<![.\w$])(?:window|globalThis)(?:\s*\.\s*(?:window|globalThis))?"
    r"|\(\s*(?:window|globalThis)\s+as\s+[^)\n]+\)"
    r")\s*"
    r"(?:\.\s*([A-Za-z_$][A-Za-z0-9_$]*)|\[\s*[^\]\n]+\s*\])\s*"
    r"(?:=(?!=)|[+\-*/%&|^]=|\?\?=|\|\|=|&&=)"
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
    """Represents a single deterministic frontend architecture audit finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `FMA01` through `FMA06`.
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
class DesignTokenConfig:
    """Stores a loaded `design-tokens.json` configuration.

    Attributes:
        path: The resolved filesystem path to the design-tokens file.
        display_path: The portable relative POSIX path shown in reports.
        known_tokens: A frozenset of declared CSS custom property names.
    """

    path: pathlib.Path
    display_path: str
    known_tokens: frozenset[str]


@dataclasses.dataclass(frozen=True)
class MfeEntry:
    """Defines a single micro-frontend boundary declaration.

    Attributes:
        name: The micro-frontend name.
        path: The normalized relative root path of the micro-frontend.
        public_entries: A tuple of normalized relative paths exposed as public
            entry points.
    """

    name: str
    path: str
    public_entries: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class MfeBoundariesConfig:
    """Stores a loaded `mfe_boundaries.json` configuration.

    Attributes:
        path: The resolved filesystem path to the boundaries manifest.
        display_path: The portable relative POSIX path shown in reports.
        micro_frontends: A tuple of declared micro-frontend boundary entries.
        shared_packages: A tuple of package names or path rules shared across
            micro-frontends.
    """

    path: pathlib.Path
    display_path: str
    micro_frontends: tuple[MfeEntry, ...]
    shared_packages: tuple[str, ...]


@dataclasses.dataclass
class _BraceBlock:
    """Lightweight brace block node for JS/TS waterfall analysis."""

    start_idx: int
    end_idx: int
    header: str
    is_loop: bool
    is_async_or_effect: bool
    is_func_boundary: bool
    children: list[_BraceBlock] = dataclasses.field(default_factory=list)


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


def _has_skip_dir_component(parts: Sequence[str]) -> bool:
    """Returns True if any directory segment is in SKIP_DIRS."""
    return any(part in SKIP_DIRS for part in parts[:-1])


def _is_skipped_frontend_file(
    fp: pathlib.Path,
    root: pathlib.Path | None = None,
) -> bool:
    """Returns True if fp is a test, spec, story, or inside __tests__/."""
    if SKIPPED_TEST_FILE_RE.search(fp.name):
        return True
    if root is not None and root.is_dir():
        root_res = root.resolve()
        fp_res = fp.resolve()
        if fp_res.is_relative_to(root_res):
            rel_dirs = fp_res.relative_to(root_res).parts[:-1]
            if any(part.lower() == "__tests__" for part in rel_dirs):
                return True
    elif fp.parent.name.lower() == "__tests__":
        return True
    return False


def _has_symlink_below_common_prefix(
    target_abs: pathlib.Path,
    base_abs: pathlib.Path,
) -> bool:
    """Returns True if any path segment of target_abs below its common prefix
    with base_abs is a symlink (handles symlinked root aliases safely)."""
    t_parts = target_abs.parts
    b_parts = base_abs.parts
    common_len = 0
    for tp, bp in zip(t_parts, b_parts):
        if tp == bp:
            common_len += 1
        else:
            break
    if common_len == 0 or common_len >= len(t_parts):
        return False
    cur = pathlib.Path(*t_parts[:common_len])
    for part in t_parts[common_len:]:
        cur = cur / part
        if cur.is_symlink():
            return True
    return False


def _check_symlink_escape(
    raw_path: pathlib.Path,
    audited_root: pathlib.Path,
    label: str,
    raw_audited_root: pathlib.Path | None = None,
) -> pathlib.Path:
    """Resolves raw_path and fails closed with SYMLINK_ESCAPE if escaping."""
    root_res = audited_root.resolve()
    lexical_abs = pathlib.Path(os.path.abspath(str(raw_path)))

    symlink_involved = raw_path.is_symlink()
    if not symlink_involved:
        candidate_bases: list[pathlib.Path] = [root_res]
        if raw_audited_root is not None:
            raw_root_abs = pathlib.Path(os.path.abspath(str(raw_audited_root)))
            if raw_root_abs != root_res:
                candidate_bases.append(raw_root_abs)
        for base in candidate_bases:
            if _has_symlink_below_common_prefix(lexical_abs, base):
                symlink_involved = True
                break
            # Also resolve lexical path via root_res when lexical_abs lies under
            # a symlinked root alias (`alias_repo/evil_dir/file`).
            try:
                rel_lex = lexical_abs.relative_to(base)
            except ValueError:
                rel_lex = None
            if rel_lex is not None:
                cur = root_res
                for part in rel_lex.parts:
                    cur = cur / part
                    if cur.is_symlink():
                        symlink_involved = True
                        break
                if symlink_involved:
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


def _display_path_for(fp: pathlib.Path, target: pathlib.Path) -> str:
    """Computes a portable relative POSIX path without leaking host paths."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
    elif resolved.is_relative_to(target_res):
        return resolved.relative_to(target_res).as_posix()
    return resolved.name


def _read_utf8_bom_safe(fp: pathlib.Path, display_path: str) -> str:
    """Reads a UTF-8 file stripping any leading BOM, exit 2 on failure."""
    try:
        raw_bytes = fp.read_bytes()
        text = raw_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read {display_path} as valid UTF-8: {err}",
            f"Ensure {display_path} is readable UTF-8 text.",
        ) from err
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


def _discover_frontend_files(root: pathlib.Path) -> list[pathlib.Path]:
    """Discovers frontend source/style files skipping SKIP_DIRS and escapes."""
    root_res = root.resolve()
    if root_res.is_file():
        return [root_res] if root_res.suffix.lower() in FRONTEND_EXTS else []

    found: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for dirpath, dirnames, filenames in os.walk(root_res, followlinks=False):
        base = pathlib.Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if dname in SKIP_DIRS or dname.lower() == "__tests__":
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
            if cand.suffix.lower() not in FRONTEND_EXTS:
                continue
            if SKIPPED_TEST_FILE_RE.search(fname):
                continue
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


def _collect_nested_w3c_tokens(
    node: dict[str, Any],
    prefix: tuple[str, ...],
    out: set[str],
    display_path: str,
) -> None:
    """Iteratively flattens W3C Design Tokens groups into --kebab-case names."""
    stack: list[tuple[dict[str, Any], tuple[str, ...]]] = [(node, prefix)]
    while stack:
        cur, segs = stack.pop()
        if "$value" in cur:
            val = cur["$value"]
            if val is None or isinstance(val, bool):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Design token {'.'.join(segs)!r} in {display_path} "
                        "has invalid `$value`."
                    ),
                    "Set `$value` to a valid token value in design-tokens.json.",
                )
            if segs:
                clean_segs = [s.lstrip("-") for s in segs if s.lstrip("-")]
                if clean_segs:
                    out.add("--" + "-".join(clean_segs))
            continue

        for raw_key, child in cur.items():
            if not isinstance(raw_key, str) or raw_key.startswith("$"):
                continue
            key = raw_key.strip()
            if not key:
                continue
            if isinstance(child, dict):
                stack.append((child, segs + (key,)))
            elif isinstance(child, (str, int, float)) and not isinstance(
                child, bool
            ):
                if not segs and key.startswith("--"):
                    out.add(key)
                else:
                    clean_segs = [
                        s.lstrip("-")
                        for s in (segs + (key,))
                        if s.lstrip("-")
                    ]
                    if clean_segs:
                        out.add("--" + "-".join(clean_segs))
            else:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Design token entry {raw_key!r} in {display_path} "
                        f"has unsupported type {type(child).__name__}."
                    ),
                    (
                        "Define design-tokens.json entries as flat string/number "
                        "values or nested W3C `$value` token objects."
                    ),
                )


def _load_design_tokens(
    tokens_path: pathlib.Path,
    display_path: str,
) -> DesignTokenConfig:
    """Loads and validates design-tokens.json (flat and/or W3C nested)."""
    if not tokens_path.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"Design tokens path is not a regular file: {display_path}",
            "Pass a regular design-tokens.json file path to --tokens.",
        )
    raw_text = _read_utf8_bom_safe(tokens_path, display_path)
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
            f"Design tokens file {display_path} root must be a JSON object.",
            (
                "Define design-tokens.json as a JSON object with a `tokens` "
                "map or nested W3C Design Token groups."
            ),
        )

    known: set[str] = set()

    if "tokens" in parsed:
        raw_tokens = parsed["tokens"]
        if not isinstance(raw_tokens, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Field `tokens` in {display_path} must be a JSON object.",
                "Set `tokens` to a JSON object mapping `--token-name` to values.",
            )
        for raw_key, raw_val in raw_tokens.items():
            if not isinstance(raw_key, str) or not raw_key.strip():
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Empty token key in `tokens` of {display_path}.",
                    "Use non-empty CSS custom property names under `tokens`.",
                )
            key = raw_key.strip()
            if isinstance(raw_val, dict):
                _collect_nested_w3c_tokens(
                    raw_val, (key,), known, display_path
                )
            elif isinstance(raw_val, (str, int, float)) and not isinstance(
                raw_val, bool
            ):
                norm_key = key if key.startswith("--") else f"--{key.lstrip('-')}"
                known.add(norm_key)
            else:
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    (
                        f"Token {key!r} in {display_path} has invalid value "
                        f"type {type(raw_val).__name__}."
                    ),
                    "Map every token to a string, number, or W3C `$value` object.",
                )

    other_root = {
        k: v for k, v in parsed.items() if k != "tokens" and not k.startswith("$")
    }
    if other_root:
        _collect_nested_w3c_tokens(other_root, (), known, display_path)

    return DesignTokenConfig(
        path=tokens_path.resolve(),
        display_path=display_path,
        known_tokens=frozenset(known),
    )


def _validate_relative_manifest_path(
    raw: Any,
    field_name: str,
    display_path: str,
) -> str:
    """Validates a repo-relative path field inside mfe_boundaries.json."""
    if not isinstance(raw, str) or not raw.strip():
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Field `{field_name}` in {display_path} must be a non-empty string.",
            f"Set `{field_name}` to a relative POSIX path inside the repository.",
        )
    posix_raw = raw.strip().replace("\\", "/")
    pure = pathlib.PurePosixPath(posix_raw)
    if pure.is_absolute() or WIN_ABS_PATH_RE.match(posix_raw) or ".." in pure.parts:
        raise FatalCliError(
            "INVALID_MANIFEST",
            (
                f"Field `{field_name}` ({raw!r}) in {display_path} must be a "
                "relative path without `..` traversal."
            ),
            f"Use a clean repo-relative path for `{field_name}`.",
        )
    norm = _normalize_posix(posix_raw)
    if not norm:
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Field `{field_name}` in {display_path} resolved to an empty path.",
            f"Provide a non-empty relative directory or file path for `{field_name}`.",
        )
    return norm


def _load_mfe_boundaries(
    boundaries_path: pathlib.Path,
    display_path: str,
) -> MfeBoundariesConfig:
    """Loads and validates mfe_boundaries.json (fail-closed exit 2)."""
    if not boundaries_path.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"MFE boundaries path is not a regular file: {display_path}",
            "Pass a regular mfe_boundaries.json file path to --boundaries.",
        )
    raw_text = _read_utf8_bom_safe(boundaries_path, display_path)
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
            f"Boundaries file {display_path} root must be a JSON object.",
            "Define mfe_boundaries.json with a `micro_frontends` object.",
        )

    raw_mfes = parsed.get("micro_frontends")
    if not isinstance(raw_mfes, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Boundaries file {display_path} must define a `micro_frontends` object.",
            "Add `\"micro_frontends\": {\"<name>\": {\"path\": \"...\"}}`.",
        )

    entries: list[MfeEntry] = []
    for raw_name, raw_cfg in raw_mfes.items():
        if not isinstance(raw_name, str) or not raw_name.strip():
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Micro-frontend key in {display_path} must be a non-empty string.",
                "Use non-empty micro-frontend names in `micro_frontends`.",
            )
        if not isinstance(raw_cfg, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Micro-frontend entry {raw_name!r} in {display_path} "
                    "must be a JSON object."
                ),
                "Define each micro-frontend entry with `path` and optional `public_entry`.",
            )
        mfe_name = raw_name.strip()
        mfe_path = _validate_relative_manifest_path(
            raw_cfg.get("path"), f"micro_frontends.{mfe_name}.path", display_path
        )

        pub_entries: list[str] = []
        if "public_entry" in raw_cfg and raw_cfg["public_entry"] is not None:
            raw_pub = _validate_relative_manifest_path(
                raw_cfg["public_entry"],
                f"micro_frontends.{mfe_name}.public_entry",
                display_path,
            )
            if raw_pub == mfe_path or raw_pub.startswith(f"{mfe_path}/"):
                pub_entries.append(raw_pub)
            else:
                pub_entries.append(f"{mfe_path}/{raw_pub}")
                pub_entries.append(raw_pub)

        entries.append(
            MfeEntry(
                name=mfe_name,
                path=mfe_path,
                public_entries=tuple(pub_entries),
            )
        )

    shared_packages: list[str] = []
    if "shared_packages" in parsed:
        raw_shared = parsed["shared_packages"]
        if not isinstance(raw_shared, list) or not all(
            isinstance(item, str) for item in raw_shared
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Field `shared_packages` in {display_path} must be a list of strings.",
                "Set `shared_packages` to a JSON array of package or path strings.",
            )
        shared_packages = [item.strip() for item in raw_shared if item.strip()]

    # Sort longest path first so nested MFE paths resolve deterministically.
    entries.sort(key=lambda e: (-len(e.path), e.name))
    return MfeBoundariesConfig(
        path=boundaries_path.resolve(),
        display_path=display_path,
        micro_frontends=tuple(entries),
        shared_packages=tuple(shared_packages),
    )


def _run_git(
    cwd: pathlib.Path,
    args: Sequence[str],
) -> subprocess.CompletedProcess[str]:
    """Runs git safely via argv list with UTF-8 replacement decoding."""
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
    """Parses `git diff -M --unified=0` into resolved path -> changed lines."""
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


def _validate_base_ref(base_ref: str) -> str:
    """Validates --base-ref to reject empty/whitespace/leading-`-` refs."""
    if not base_ref or not base_ref.strip() or base_ref.lstrip().startswith("-"):
        raise FatalCliError(
            "INVALID_BASE_REF",
            f"Invalid git base ref {base_ref!r}; must not be empty or start with `-`.",
            "Pass a valid git commit, tag, or branch name to --base-ref.",
        )
    if base_ref != base_ref.strip():
        raise FatalCliError(
            "INVALID_BASE_REF",
            f"Invalid git base ref {base_ref!r}; leading/trailing whitespace is not allowed.",
            "Pass a clean git commit, tag, or branch name to --base-ref.",
        )
    return base_ref


def _collect_git_diff_for_roots(
    roots: Sequence[pathlib.Path],
    base_ref: str,
) -> dict[pathlib.Path, set[int] | None]:
    """Collects tracked+untracked diff maps for audited roots (fail-closed)."""
    clean_ref = _validate_base_ref(base_ref)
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
            groot,
            ["rev-parse", "--verify", "--quiet", f"{clean_ref}^{{commit}}"],
        )
        if ref_proc.returncode != 0:
            rev_list = _run_git(groot, ["rev-list", "-n", "1", "--all"])
            is_zero_commit = (
                clean_ref == "HEAD"
                and rev_list.returncode == 0
                and not rev_list.stdout.strip()
            )
            if not is_zero_commit:
                raise FatalCliError(
                    "INVALID_BASE_REF",
                    f"Git base ref {clean_ref!r} could not be resolved.",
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
                    clean_ref,
                    "--",
                ],
            )
            if proc.returncode != 0:
                raise FatalCliError(
                    "GIT_DIFF_ERROR",
                    proc.stderr.strip() or f"git diff {clean_ref} failed.",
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
    """Resolves --changed-files CSV strictly within the audited roots."""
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
# String/Template-Aware Character State-Machine Comment Strippers & Lexers
# ---------------------------------------------------------------------------


def _prev_non_ws_context(out: list[str]) -> tuple[str, str, str]:
    """Returns (prev_non_ws_char, prev_char_before_it, prev_identifier)."""
    idx = len(out) - 1
    while idx >= 0 and out[idx] in " \t\r\n":
        idx -= 1
    if idx < 0:
        return "", "", ""
    ch = out[idx]
    prev2 = out[idx - 1] if idx > 0 else ""
    if ch.isalnum() or ch in "_$":
        end = idx + 1
        while idx >= 0 and (out[idx].isalnum() or out[idx] in "_$"):
            idx -= 1
        return ch, prev2, "".join(out[idx + 1 : end])
    return ch, prev2, ""


def _is_jsx_text_context(out: list[str]) -> bool:
    """Returns True if current position in JSX lies inside JSX text (`>` ... `<`/`{`)."""
    idx = len(out) - 1
    limit = max(0, idx - 500)
    while idx >= limit:
        ch = out[idx]
        if ch == ">":
            # Exclude JS arrow `=>` and `->`; JSX tag closings `>` / `/>` return True.
            if idx > 0 and out[idx - 1] in ("=", "-"):
                return False
            return True
        if ch in ("<", "{", "}", ";"):
            return False
        idx -= 1
    return False


def _is_url_scheme_before_slashes(source: str, idx: int) -> bool:
    """Returns True if `//` at `idx` is part of a URL scheme (`https://...`)."""
    if idx < 2 or source[idx - 1] != ":":
        return False
    prev = source[idx - 2]
    if not (prev.isalnum() or prev in "+.-"):
        return False
    if idx + 2 >= len(source) or source[idx + 2].isspace():
        return False
    return True


def _lex_js_strip_and_mask(source: str, is_jsx: bool = False) -> tuple[str, str]:
    """Strips JS/TS comments while preserving strings, templates, and newlines.

    Returns `(stripped, masked)`:
      - `stripped`: `//...` and `/*...*/` comments replaced with spaces (1:1 `\n`
        preserved); string/template/regex contents intact (never strips `//`
        inside `"https://..."`, template literals, or JSX URL text).
      - `masked`: same as `stripped`, except interior characters of `'...'`,
        `"..."`, and static text parts of template literals (outside `${...}`)
        are replaced with spaces (1:1 `\n` preserved) to avoid false matches
        on code snippets inside string literals.
    """
    n = len(source)
    stripped: list[str] = []
    masked: list[str] = []
    idx = 0

    # Stack of brace depths for active `${ ... }` interpolations inside `` `...` ``.
    template_brace_stack: list[int] = []
    in_template_text = False

    while idx < n:
        ch = source[idx]

        if in_template_text:
            if ch == "\\" and idx + 1 < n:
                nxt = source[idx + 1]
                stripped.append(ch)
                stripped.append(nxt)
                masked.append(" ")
                masked.append("\n" if nxt == "\n" else " ")
                idx += 2
                continue
            if ch == "`":
                stripped.append(ch)
                masked.append(ch)
                in_template_text = False
                idx += 1
                continue
            if ch == "$" and idx + 1 < n and source[idx + 1] == "{":
                stripped.append("$")
                stripped.append("{")
                masked.append("$")
                masked.append("{")
                template_brace_stack.append(0)
                in_template_text = False
                idx += 2
                continue
            stripped.append(ch)
            masked.append("\n" if ch == "\n" else " ")
            idx += 1
            continue

        # Code mode: line comment `// ...` (preserve `scheme://` inside JSX text)
        if ch == "/" and idx + 1 < n and source[idx + 1] == "/":
            if (
                is_jsx
                and _is_url_scheme_before_slashes(source, idx)
                and _is_jsx_text_context(stripped)
            ):
                stripped.append("/")
                stripped.append("/")
                masked.append("/")
                masked.append("/")
                idx += 2
                continue
            stripped.append(" ")
            stripped.append(" ")
            masked.append(" ")
            masked.append(" ")
            idx += 2
            while idx < n and source[idx] != "\n":
                stripped.append(" ")
                masked.append(" ")
                idx += 1
            continue

        # Code mode: block comment `/* ... */` (guard JSX text globs like `<code>src/*</code>`)
        if ch == "/" and idx + 1 < n and source[idx + 1] == "*":
            if is_jsx:
                close_pos = source.find("*/", idx + 2)
                jsx_close_pos = source.find("</", idx + 2)
                prev_ch_c, _, _ = _prev_non_ws_context(stripped)
                unclosed_in_jsx = close_pos == -1 or (
                    prev_ch_c != "{"
                    and jsx_close_pos != -1
                    and jsx_close_pos < close_pos
                    and _is_jsx_text_context(stripped)
                )
                if unclosed_in_jsx:
                    stripped.append("/")
                    stripped.append("*")
                    masked.append("/")
                    masked.append("*")
                    idx += 2
                    continue
            stripped.append(" ")
            stripped.append(" ")
            masked.append(" ")
            masked.append(" ")
            idx += 2
            while idx < n:
                if source[idx] == "*" and idx + 1 < n and source[idx + 1] == "/":
                    stripped.append(" ")
                    stripped.append(" ")
                    masked.append(" ")
                    masked.append(" ")
                    idx += 2
                    break
                repl = "\n" if source[idx] == "\n" else " "
                stripped.append(repl)
                masked.append(repl)
                idx += 1
            continue

        # Code mode: single- or double-quoted string literal
        if ch in ("'", '"'):
            # Guard against JSX prose apostrophes like `<p>Don't click</p>`.
            is_jsx_apostrophe = False
            if ch == "'" and idx > 0 and (
                source[idx - 1].isalnum() or source[idx - 1] == "_"
            ):
                _, _, prev_ident = _prev_non_ws_context(stripped)
                if prev_ident not in JS_STRING_PREFIX_KEYWORDS:
                    is_jsx_apostrophe = True

            if is_jsx_apostrophe:
                stripped.append(ch)
                masked.append(ch)
                idx += 1
                continue

            quote = ch
            stripped.append(quote)
            masked.append(quote)
            idx += 1
            while idx < n:
                cur = source[idx]
                if cur == "\\" and idx + 1 < n:
                    nxt = source[idx + 1]
                    stripped.append(cur)
                    stripped.append(nxt)
                    masked.append(" ")
                    masked.append("\n" if nxt == "\n" else " ")
                    idx += 2
                    continue
                if cur == quote:
                    stripped.append(cur)
                    masked.append(cur)
                    idx += 1
                    break
                if cur == "\n":
                    # Single/double-quoted JS strings cannot span unescaped \n.
                    stripped.append("\n")
                    masked.append("\n")
                    idx += 1
                    break
                stripped.append(cur)
                masked.append(" ")
                idx += 1
            continue

        # Code mode: template literal opening backtick
        if ch == "`":
            stripped.append(ch)
            masked.append(ch)
            in_template_text = True
            idx += 1
            continue

        # Code mode: possible regex literal `/.../` (avoid JSX `</tag>` and bare `>`).
        if ch == "/":
            prev_ch, prev2_ch, prev_ident = _prev_non_ws_context(stripped)
            is_arrow_before = prev_ch == ">" and prev2_ch == "="
            can_start_regex = (
                prev_ch == ""
                or prev_ch in JS_REGEX_PREFIX_CHARS
                or is_arrow_before
                or prev_ident in JS_REGEX_PREFIX_KEYWORDS
            )
            if can_start_regex and not (idx > 0 and source[idx - 1] == "<"):
                scan = idx + 1
                in_char_class = False
                found_end = -1
                while scan < n:
                    sc = source[scan]
                    if sc == "\n":
                        break
                    if sc == "\\" and scan + 1 < n and source[scan + 1] != "\n":
                        scan += 2
                        continue
                    if sc == "[":
                        in_char_class = True
                    elif sc == "]":
                        in_char_class = False
                    elif sc == "/" and not in_char_class:
                        found_end = scan
                        break
                    scan += 1
                if found_end != -1:
                    stripped.append("/")
                    masked.append("/")
                    for r_idx in range(idx + 1, found_end):
                        stripped.append(source[r_idx])
                        masked.append(" ")
                    stripped.append("/")
                    masked.append("/")
                    idx = found_end + 1
                    continue

        # Track brace balance for template `${ ... }` expressions
        if template_brace_stack:
            if ch == "{":
                template_brace_stack[-1] += 1
            elif ch == "}":
                if template_brace_stack[-1] == 0:
                    template_brace_stack.pop()
                    stripped.append(ch)
                    masked.append(ch)
                    in_template_text = True
                    idx += 1
                    continue
                template_brace_stack[-1] -= 1

        stripped.append(ch)
        masked.append(ch)
        idx += 1

    return "".join(stripped), "".join(masked)


def _strip_css_comments(source: str) -> str:
    """Strips CSS/SCSS comments while preserving strings, url(...), and `\n`."""
    n = len(source)
    out: list[str] = []
    idx = 0

    while idx < n:
        ch = source[idx]

        # String literal '...' or "..."
        if ch in ("'", '"'):
            quote = ch
            out.append(quote)
            idx += 1
            while idx < n:
                cur = source[idx]
                if cur == "\\" and idx + 1 < n:
                    out.append(cur)
                    out.append(source[idx + 1])
                    idx += 2
                    continue
                out.append(cur)
                idx += 1
                if cur == quote or cur == "\n":
                    break
            continue

        # Protect CSS `url(...)` (both quoted and unquoted `url(https://...)`)
        if (
            ch in ("u", "U")
            and source[idx : idx + 4].lower() == "url("
            and (idx == 0 or not (source[idx - 1].isalnum() or source[idx - 1] in "_-"))
        ):
            out.append(source[idx : idx + 4])
            idx += 4
            while idx < n:
                cur = source[idx]
                if cur in ("'", '"'):
                    q = cur
                    out.append(q)
                    idx += 1
                    while idx < n:
                        sc = source[idx]
                        if sc == "\\" and idx + 1 < n:
                            out.append(sc)
                            out.append(source[idx + 1])
                            idx += 2
                            continue
                        out.append(sc)
                        idx += 1
                        if sc == q or sc == "\n":
                            break
                    continue
                out.append(cur)
                idx += 1
                if cur == ")":
                    break
            continue

        # Block comment /* ... */
        if ch == "/" and idx + 1 < n and source[idx + 1] == "*":
            out.append(" ")
            out.append(" ")
            idx += 2
            while idx < n:
                if source[idx] == "*" and idx + 1 < n and source[idx + 1] == "/":
                    out.append(" ")
                    out.append(" ")
                    idx += 2
                    break
                out.append("\n" if source[idx] == "\n" else " ")
                idx += 1
            continue

        # SCSS / line comment // ...
        if ch == "/" and idx + 1 < n and source[idx + 1] == "/":
            out.append(" ")
            out.append(" ")
            idx += 2
            while idx < n and source[idx] != "\n":
                out.append(" ")
                idx += 1
            continue

        out.append(ch)
        idx += 1

    return "".join(out)


def _line_no_at(text: str, offset: int) -> int:
    """Computes 1-based line number for character offset."""
    return text.count("\n", 0, offset) + 1


# ---------------------------------------------------------------------------
# Path Classification Helpers
# ---------------------------------------------------------------------------


def _effective_dir_parts(
    fp: pathlib.Path,
    rel_posix: str,
    target: pathlib.Path,
) -> tuple[str, ...]:
    """Returns lowercase directory segments for architectural classification."""
    norm = _normalize_posix(rel_posix)
    parts = [p.lower() for p in norm.split("/")[:-1] if p]
    if target.is_file():
        # Include immediate parent architectural hint when auditing a single file.
        ancestors: list[str] = []
        cur = fp.parent
        for _ in range(3):
            name_low = cur.name.lower()
            if name_low in SINGLE_FILE_DIR_HINTS:
                ancestors.append(name_low)
            if cur.parent == cur:
                break
            cur = cur.parent
        ancestors.reverse()
        return tuple(ancestors)
    return tuple(parts)


def _is_presentation_file_for_fma01(
    fp: pathlib.Path,
    rel_posix: str,
    target: pathlib.Path,
) -> bool:
    """Returns True if file is a UI presentation module subject to FMA01."""
    dirs = _effective_dir_parts(fp, rel_posix, target)
    stem = fp.stem

    # Exemption precedence: hooks/use*, use*Query, services/, api/, clients/, repositories/.
    if any(d in NETWORK_EXEMPT_DIRS for d in dirs):
        return False
    if "hooks" in dirs and HOOK_FILE_STEM_RE.match(stem):
        return False
    if QUERY_HOOK_STEM_RE.match(stem):
        return False

    if any(d in PRESENTATION_DIRS for d in dirs):
        return True
    if fp.suffix.lower() in JSX_EXTS:
        if PRESENTATION_STEM_RE.search(stem) or PRESENTATION_KEBAB_STEM_RE.search(
            stem
        ):
            return True
    return False


def _is_domain_file_for_fma04(
    fp: pathlib.Path,
    rel_posix: str,
    target: pathlib.Path,
) -> bool:
    """Returns True if file is a pure domain/logic module subject to FMA04."""
    dirs = _effective_dir_parts(fp, rel_posix, target)
    if any(d in DOM_EXEMPT_DIRS for d in dirs):
        return False
    return any(d in DOMAIN_DIRS for d in dirs)


# ---------------------------------------------------------------------------
# Rule Auditors (FMA01 - FMA06)
# ---------------------------------------------------------------------------


def _match_optional_ts_generics_and_lparen(text: str, pos: int) -> int | None:
    """Linearly scans optional balanced TS `<...>` type arguments followed by `(`.

    Tracks nested `<`/`>`, `{`/`}`, `(`/`)`, `[`/`]` while skipping `=>` arrow
    tokens so inline object/function types (`axios.get<{ id: string }>(...)`,
    `useCallback<() => void>(...)`) always match in O(N) time.
    """
    n = len(text)
    i = pos
    while i < n and text[i].isspace():
        i += 1
    if i >= n:
        return None
    if text[i] == "(":
        return i
    if text[i] != "<":
        return None

    limit = min(n, i + 2048)
    angle_depth = 0
    brace_depth = 0
    while i < limit:
        if text[i : i + 2] == "=>":
            i += 2
            continue
        ch = text[i]
        if ch == "<":
            angle_depth += 1
        elif ch == ">":
            angle_depth -= 1
            if angle_depth == 0:
                i += 1
                break
        elif ch == "{":
            brace_depth += 1
        elif ch == "}":
            if brace_depth == 0:
                return None
            brace_depth -= 1
        elif ch == ";" and brace_depth == 0:
            return None
        i += 1

    if angle_depth != 0:
        return None
    while i < n and text[i].isspace():
        i += 1
    if i < n and text[i] == "(":
        return i
    return None


def _find_first_await_net_call(text: str) -> re.Match[str] | None:
    """Returns first `await <network-call>(...)` match (with optional TS generics)."""
    for match in FMA02_AWAIT_NET_HEAD_RE.finditer(text):
        if _match_optional_ts_generics_and_lparen(text, match.end()) is not None:
            return match
    return None


def _find_braceless_loop_awaits(masked_js: str) -> list[int]:
    """Linear O(N) scanner for braceless `for (...)/while (...) await <net>(...)`."""
    offsets: list[int] = []
    n = len(masked_js)
    for match in FMA02_LOOP_KW_RE.finditer(masked_js):
        # Scan linearly past balanced loop header `(...)`.
        i = match.end() - 1  # points at opening `(`
        paren_depth = 0
        while i < n:
            ch = masked_js[i]
            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth -= 1
                if paren_depth == 0:
                    i += 1
                    break
            i += 1
        if paren_depth != 0:
            continue

        while i < n and masked_js[i].isspace():
            i += 1
        if i >= n or masked_js[i] == "{":
            continue

        # Extract the single braceless body statement up to `;` or `\n` at depth 0.
        body_start = i
        p_depth = 0
        b_depth = 0
        sq_depth = 0
        while i < n:
            ch = masked_js[i]
            if ch == "(":
                p_depth += 1
            elif ch == ")" and p_depth > 0:
                p_depth -= 1
            elif ch == "{":
                b_depth += 1
            elif ch == "}" and b_depth > 0:
                b_depth -= 1
            elif ch == "[":
                sq_depth += 1
            elif ch == "]" and sq_depth > 0:
                sq_depth -= 1
            elif p_depth == 0 and b_depth == 0 and sq_depth == 0 and ch in (";", "\n", "}"):
                break
            i += 1
        body = masked_js[body_start:i]
        if FMA02_PROMISE_CONCURRENT_RE.search(body):
            continue
        net_m = _find_first_await_net_call(body)
        if net_m is not None:
            offsets.append(body_start + net_m.start())
    return offsets


def _audit_fma01(
    masked_js: str,
    rel_posix: str,
) -> list[Finding]:
    """FMA01: Detects direct fetch/axios network calls in presentation files."""
    findings: list[Finding] = []
    seen_lines: set[int] = set()
    for match in FMA01_NETWORK_HEAD_RE.finditer(masked_js):
        if _match_optional_ts_generics_and_lparen(masked_js, match.end()) is None:
            continue
        line_no = _line_no_at(masked_js, match.start())
        if line_no in seen_lines:
            continue
        seen_lines.add(line_no)
        call_text = re.sub(r"\s+", "", match.group(0))
        findings.append(
            Finding(
                severity="ERROR",
                code="FMA01",
                wall="W3-MonolithLifecycle",
                path=f"{rel_posix}:{line_no}",
                message=(
                    f"Presentation module calls `{call_text}(...)` directly "
                    "instead of delegating through a data hook or network client."
                ),
                instruction=(
                    "Extract this network call into a dedicated client under "
                    "`services/`/`api/` or a data-fetching hook under `hooks/use*` "
                    "and pass typed data props to the view."
                ),
                span_start=line_no,
                span_end=line_no,
            )
        )
    return findings


def _parse_js_brace_tree(masked_js: str) -> _BraceBlock:
    """Builds a brace-block tree over masked JS/TS code."""
    root = _BraceBlock(
        start_idx=0,
        end_idx=len(masked_js),
        header="",
        is_loop=False,
        is_async_or_effect=False,
        is_func_boundary=False,
    )
    stack: list[_BraceBlock] = [root]
    n = len(masked_js)
    idx = 0
    while idx < n:
        ch = masked_js[idx]
        if ch == "{":
            # Look backward up to 240 chars stopping at previous `;`, `{`, or `}`.
            win_start = max(stack[-1].start_idx + (1 if len(stack) > 1 else 0), idx - 240)
            seg_start = idx - 1
            paren_depth = 0
            while seg_start >= win_start:
                sc = masked_js[seg_start]
                if sc == ")":
                    paren_depth += 1
                elif sc == "(":
                    if paren_depth > 0:
                        paren_depth -= 1
                    else:
                        # Check for `useEffect(() => {` outer call.
                        pre_window = masked_js[max(0, seg_start - 32) : seg_start + 1]
                        if FMA02_USE_EFFECT_HEADER_RE.search(pre_window):
                            seg_start = max(0, seg_start - 32)
                            break
                        break
                elif paren_depth == 0 and sc in ";{}":
                    seg_start += 1
                    break
                seg_start -= 1
            header = masked_js[max(0, seg_start) : idx]
            # Check for `async` or `useEffect(` in header or immediate prefix.
            is_loop = bool(FMA02_LOOP_HEADER_RE.search(header))
            is_func = bool(FMA02_FUNC_BOUNDARY_RE.search(header)) or bool(
                re.search(r"\basync\s+[A-Za-z_$][A-Za-z0-9_$]*\s*\(", header)
            )
            is_async_here = bool(
                FMA02_ASYNC_HEADER_RE.search(header)
                or FMA02_USE_EFFECT_HEADER_RE.search(header)
            )
            parent = stack[-1]
            # Inherit async/useEffect context unless entering a new sync function.
            if is_async_here:
                effective_async = True
            elif is_func:
                effective_async = False
            else:
                effective_async = parent.is_async_or_effect

            node = _BraceBlock(
                start_idx=idx,
                end_idx=n,
                header=header,
                is_loop=is_loop,
                is_async_or_effect=effective_async,
                is_func_boundary=is_func,
            )
            parent.children.append(node)
            stack.append(node)
        elif ch == "}":
            if len(stack) > 1:
                finished = stack.pop()
                finished.end_idx = idx + 1
        idx += 1
    return root


def _extract_top_level_statements(
    masked_js: str,
    block: _BraceBlock,
) -> list[tuple[str, int]]:
    """Splits a brace block into top-level statements (skipping child blocks).

    Returns list of `(statement_text, start_offset_in_file)`. Character offsets
    inside each returned `statement_text` remain 1:1 aligned with `masked_js`.
    """
    inner_start = block.start_idx + (
        1
        if block.start_idx > 0
        or (block.start_idx < len(masked_js) and masked_js[block.start_idx] == "{")
        else 0
    )
    inner_end = block.end_idx - (
        1
        if block.end_idx > inner_start and masked_js[block.end_idx - 1] == "}"
        else 0
    )

    children = block.children
    child_idx = 0

    stmts: list[tuple[str, int]] = []
    cur_chars: list[str] = []
    cur_start: int | None = None
    paren_depth = 0
    bracket_depth = 0
    idx = inner_start

    def _flush() -> None:
        nonlocal cur_chars, cur_start
        if cur_start is not None:
            raw = "".join(cur_chars)
            stripped_tail = raw.rstrip()
            if stripped_tail:
                stmts.append((stripped_tail, cur_start))
        cur_chars = []
        cur_start = None

    while idx < inner_end:
        if child_idx < len(children) and idx == children[child_idx].start_idx:
            child = children[child_idx]
            c_start, c_end = child.start_idx, child.end_idx
            child_idx += 1
            ahead = masked_js[c_end : min(inner_end, c_end + 80)]
            is_destructuring_lhs = bool(
                re.match(r"^\s*(?::[^=;\n]+)?=(?!=)", ahead)
            )
            is_template_interp = c_start > 0 and masked_js[c_start - 1] == "$"
            cur_tail = "".join(cur_chars).rstrip()
            is_expr_value_obj = (
                not child.is_func_boundary
                and not child.is_loop
                and (
                    (bool(cur_tail) and cur_tail[-1] in ("=", ",", "?", "|", "&", "<"))
                    or (
                        bool(cur_tail)
                        and cur_tail[-1] == ":"
                        and ("?" in cur_tail or "=" in cur_tail)
                    )
                    or bool(re.match(r"^\s*>", ahead))
                    or bool(re.search(r"\b(?:return|yield|throw)\s*$", cur_tail))
                )
            )
            is_object_arg = (
                (paren_depth > 0 or bracket_depth > 0)
                and not child.is_func_boundary
                and not child.is_loop
            )
            if (
                is_destructuring_lhs
                or is_template_interp
                or is_expr_value_obj
                or is_object_arg
            ):
                if cur_start is None:
                    cur_start = c_start
                cur_chars.append(masked_js[c_start:c_end])
            else:
                if cur_start is not None:
                    # Keep 1:1 offset & newline alignment for masked block body.
                    cur_chars.append(
                        "".join(
                            "\n" if c == "\n" else " "
                            for c in masked_js[c_start:c_end]
                        )
                    )
                if paren_depth == 0 and bracket_depth == 0:
                    _flush()
            idx = c_end
            continue

        ch = masked_js[idx]
        if ch == "(":
            paren_depth += 1
        elif ch == ")" and paren_depth > 0:
            paren_depth -= 1
        elif ch == "[":
            bracket_depth += 1
        elif ch == "]" and bracket_depth > 0:
            bracket_depth -= 1

        if ch == ";" and paren_depth == 0 and bracket_depth == 0:
            _flush()
            idx += 1
            continue

        # Also split statements at newline when not inside parens/brackets and
        # next non-ws line clearly starts a new statement.
        if ch == "\n" and paren_depth == 0 and bracket_depth == 0:
            cur_text = "".join(cur_chars).rstrip()
            if cur_text and cur_text[-1] not in (
                ",",
                "=",
                "+",
                "-",
                "*",
                "/",
                "&",
                "|",
                "?",
                ":",
                ".",
            ):
                look = idx + 1
                while look < inner_end and masked_js[look] in " \t\r":
                    look += 1
                if re.match(
                    r"(?:const|let|var|await|return|if|for|while|try|throw)\b",
                    masked_js[look : look + 16],
                ):
                    _flush()
                    idx += 1
                    continue

        if cur_start is None and not ch.isspace():
            cur_start = idx
        if cur_start is not None:
            cur_chars.append(ch)
        idx += 1

    _flush()
    return stmts


def _extract_bound_identifiers(stmt: str) -> tuple[set[str], str]:
    """Extracts LHS bound variable names and RHS text from an assignment/decl."""
    # Find top-level `=` (not `==`, `===`, `!=`, `<=`, `>=`, `=>`).
    paren = 0
    bracket = 0
    brace = 0
    eq_pos = -1
    i = 0
    n = len(stmt)
    while i < n:
        ch = stmt[i]
        if ch == "(":
            paren += 1
        elif ch == ")" and paren > 0:
            paren -= 1
        elif ch == "[":
            bracket += 1
        elif ch == "]" and bracket > 0:
            bracket -= 1
        elif ch == "{":
            brace += 1
        elif ch == "}" and brace > 0:
            brace -= 1
        elif ch == "=" and paren == 0 and bracket == 0 and brace == 0:
            prev_ch = stmt[i - 1] if i > 0 else ""
            next_ch = stmt[i + 1] if i + 1 < n else ""
            if prev_ch not in ("!", "=", "<", ">") and next_ch not in ("=", ">"):
                eq_pos = i
                break
        i += 1

    if eq_pos == -1:
        return set(), stmt

    lhs = stmt[:eq_pos].strip()
    rhs = stmt[eq_pos + 1 :].strip()

    # Strip leading `const`/`let`/`var`
    lhs = re.sub(r"^(?:export\s+)?(?:const|let|var)\s+", "", lhs).strip()

    # Strip trailing TypeScript type annotation `: SomeType` outside braces/brackets.
    colon_pos = -1
    b_depth = 0
    sq_depth = 0
    for idx_c, ch in enumerate(lhs):
        if ch == "{":
            b_depth += 1
        elif ch == "}":
            b_depth = max(0, b_depth - 1)
        elif ch == "[":
            sq_depth += 1
        elif ch == "]":
            sq_depth = max(0, sq_depth - 1)
        elif ch == ":" and b_depth == 0 and sq_depth == 0:
            colon_pos = idx_c
            break
    if colon_pos != -1:
        lhs = lhs[:colon_pos].strip()

    bound: set[str] = set()
    if lhs.startswith("{") and lhs.endswith("}"):
        # Shallow/nested object destructuring: `{ id, accountId: acct = "x", ...rest }`
        inner = lhs[1:-1]
        for part in inner.split(","):
            piece = part.strip()
            if not piece:
                continue
            # Strip default initializer `= ...`
            piece = piece.split("=", 1)[0].strip()
            # If aliased `key: alias`, take rightmost binding identifier(s).
            if ":" in piece:
                piece = piece.split(":", 1)[1].strip()
            piece = piece.lstrip(".")
            for tok in IDENT_RE.findall(piece):
                if tok not in JS_KEYWORDS_NOT_VARS:
                    bound.add(tok)
    elif lhs.startswith("[") and lhs.endswith("]"):
        inner = lhs[1:-1]
        for part in inner.split(","):
            piece = part.split("=", 1)[0].strip().lstrip(".")
            for tok in IDENT_RE.findall(piece):
                if tok not in JS_KEYWORDS_NOT_VARS:
                    bound.add(tok)
    else:
        # Simple identifier `user` or `this.user`
        if re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", lhs):
            if lhs not in JS_KEYWORDS_NOT_VARS:
                bound.add(lhs)

    return bound, rhs


def _audit_fma02(
    masked_js: str,
    rel_posix: str,
) -> list[Finding]:
    """FMA02: Detects sequential independent await waterfalls and loop awaits."""
    findings: list[Finding] = []
    seen_lines: set[int] = set()
    tree = _parse_js_brace_tree(masked_js)

    # Check braceless single-statement loops: `for (...) await fetch(...)`
    for offset in _find_braceless_loop_awaits(masked_js):
        line_no = _line_no_at(masked_js, offset)
        if line_no not in seen_lines:
            seen_lines.add(line_no)
            findings.append(
                Finding(
                    severity="WARNING",
                    code="FMA02",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_posix}:{line_no}",
                    message=(
                        "Loop body performs a sequential `await` network call "
                        "per iteration, creating an N+1 request waterfall."
                    ),
                    instruction=(
                        "Batch the requests or collect Promises and execute them "
                        "concurrently with `await Promise.all(...)`."
                    ),
                    span_start=line_no,
                    span_end=line_no,
                )
            )

    # Iterative traversal of brace blocks: (block, inside_loop)
    stack: list[tuple[_BraceBlock, bool]] = [(tree, False)]
    while stack:
        block, in_loop = stack.pop()
        effective_loop = block.is_loop or (in_loop and not block.is_func_boundary)

        stmts = _extract_top_level_statements(masked_js, block)

        # (b) Check direct `await <network>` inside any `for`/`while` loop body.
        if effective_loop:
            for stmt_text, stmt_offset in stmts:
                if FMA02_PROMISE_CONCURRENT_RE.search(stmt_text):
                    continue
                net_m = _find_first_await_net_call(stmt_text)
                if net_m:
                    line_no = _line_no_at(masked_js, stmt_offset + net_m.start())
                    if line_no not in seen_lines:
                        seen_lines.add(line_no)
                        findings.append(
                            Finding(
                                severity="WARNING",
                                code="FMA02",
                                wall="W3-MonolithLifecycle",
                                path=f"{rel_posix}:{line_no}",
                                message=(
                                    "Loop body awaits a network request on each "
                                    "iteration, creating a sequential request waterfall."
                                ),
                                instruction=(
                                    "Replace the sequential loop await with a "
                                    "batched endpoint or `await Promise.all(items.map(...))`."
                                ),
                                span_start=line_no,
                                span_end=line_no,
                            )
                        )

        # (a) Check sequential independent awaits within the SAME brace block.
        if block.is_async_or_effect:
            tainted_vars: set[str] = set()
            prior_net_lines: list[int] = []
            for stmt_text, stmt_offset in stmts:
                bound_vars, rhs = _extract_bound_identifiers(stmt_text)
                if FMA02_PROMISE_CONCURRENT_RE.search(stmt_text):
                    tainted_vars.update(bound_vars)
                    continue

                net_m = _find_first_await_net_call(stmt_text)
                if net_m:
                    line_no = _line_no_at(masked_js, stmt_offset + net_m.start())
                    # Identifiers referenced in RHS after `await`
                    rhs_idents = set(IDENT_RE.findall(rhs))
                    depends_on_prior = bool(rhs_idents & tainted_vars)
                    if prior_net_lines and not depends_on_prior:
                        if line_no not in seen_lines:
                            seen_lines.add(line_no)
                            findings.append(
                                Finding(
                                    severity="WARNING",
                                    code="FMA02",
                                    wall="W3-MonolithLifecycle",
                                    path=f"{rel_posix}:{line_no}",
                                    message=(
                                        "Sequential independent `await` network "
                                        f"call (following line {prior_net_lines[-1]}) "
                                        "creates an avoidable request waterfall."
                                    ),
                                    instruction=(
                                        "Issue independent remote fetches in "
                                        "parallel with `await Promise.all([...])` "
                                        "or prefetch earlier in the render lifecycle."
                                    ),
                                    span_start=line_no,
                                    span_end=line_no,
                                )
                            )
                    prior_net_lines.append(line_no)
                    tainted_vars.update(bound_vars)
                elif bound_vars and tainted_vars:
                    # Propagate dependencies across `.json()` parsing / locals.
                    rhs_idents = set(IDENT_RE.findall(rhs))
                    if rhs_idents & tainted_vars:
                        tainted_vars.update(bound_vars)

        for child in reversed(block.children):
            stack.append((child, effective_loop))

    return findings


def _check_style_value_tokens(
    prop_name: str,
    val_text: str,
    line_no: int,
    rel_posix: str,
    tokens_cfg: DesignTokenConfig | None,
    local_tokens: frozenset[str],
    is_jsx_inline: bool,
) -> list[Finding]:
    """Checks a single CSS declaration or JSX inline style value for FMA03."""
    findings: list[Finding] = []
    # Strip url(...) before scanning colors/px so `url(icon.svg#abc)` never fires.
    val_no_urls = CSS_URL_CALL_RE.sub(" ", val_text)
    # In CSS declarations (e.g. `content: "Order #123456"`), mask quoted strings
    # before color checks so string text is not mistaken for hex/rgb colors.
    val_for_colors = (
        val_no_urls if is_jsx_inline else CSS_QUOTED_STR_RE.sub(" ", val_no_urls)
    )

    # 1. Undefined var(--token) when design-tokens.json is loaded.
    if tokens_cfg is not None:
        reported_vars: set[str] = set()
        for var_m in CSS_VAR_REF_RE.finditer(val_text):
            tok = var_m.group(1)
            if tok in reported_vars:
                continue
            if tok not in tokens_cfg.known_tokens and tok not in local_tokens:
                reported_vars.add(tok)
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="FMA03",
                        wall="W2-Parity",
                        path=f"{rel_posix}:{line_no}",
                        message=(
                            f"Undefined design token `var({tok})` is absent from "
                            f"{tokens_cfg.display_path} and not declared locally."
                        ),
                        instruction=(
                            f"Replace `var({tok})` with a registered token from "
                            f"{tokens_cfg.display_path} or add `{tok}` to the token registry."
                        ),
                        span_start=line_no,
                        span_end=line_no,
                    )
                )

    # 2. Hardcoded hex or functional color literals.
    hex_m = CSS_HEX_COLOR_RE.search(val_for_colors)
    func_m = CSS_FUNC_COLOR_RE.search(val_for_colors)
    if hex_m or func_m:
        sample = hex_m.group(0) if hex_m else func_m.group(0).rstrip("(").strip() + "(...)"
        surface = "JSX inline style" if is_jsx_inline else f"CSS property `{prop_name}`"
        findings.append(
            Finding(
                severity="WARNING",
                code="FMA03",
                wall="W2-Parity",
                path=f"{rel_posix}:{line_no}",
                message=(
                    f"Hardcoded color literal `{sample}` in {surface} bypasses "
                    "design tokens."
                ),
                instruction=(
                    "Replace the raw color literal with a semantic design token "
                    "custom property such as `var(--color-...)`."
                ),
                span_start=line_no,
                span_end=line_no,
            )
        )

    # 3. Hardcoded pixel spacing / font-size values (N > 1).
    prop_check = prop_name if is_jsx_inline else prop_name.lower()
    allowed_props = (
        JSX_SPACING_AND_FONT_PROPS if is_jsx_inline else CSS_SPACING_AND_FONT_PROPS
    )
    if prop_check in allowed_props:
        bad_px: str | None = None
        for px_m in CSS_PX_LITERAL_RE.finditer(val_no_urls):
            if abs(float(px_m.group(1))) > 1.0:
                bad_px = px_m.group(0)
                break
        if bad_px is None and is_jsx_inline:
            num_m = JSX_NUMERIC_LITERAL_RE.match(val_text)
            if num_m and abs(float(num_m.group(1))) > 1.0:
                bad_px = f"{num_m.group(1)}px"
        if bad_px is not None:
            surface = (
                f"JSX inline style `{prop_name}`"
                if is_jsx_inline
                else f"CSS property `{prop_name}`"
            )
            findings.append(
                Finding(
                    severity="WARNING",
                    code="FMA03",
                    wall="W2-Parity",
                    path=f"{rel_posix}:{line_no}",
                    message=(
                        f"Hardcoded pixel value `{bad_px}` in {surface} bypasses "
                        "spacing/typography design tokens."
                    ),
                    instruction=(
                        "Replace raw pixel spacing or font-size literals with a "
                        "design token custom property such as `var(--space-...)`."
                    ),
                    span_start=line_no,
                    span_end=line_no,
                )
            )

    return findings


def _audit_fma03_css(
    stripped_css: str,
    fp: pathlib.Path,
    rel_posix: str,
    tokens_cfg: DesignTokenConfig | None,
) -> list[Finding]:
    """FMA03 (CSS/SCSS): Declaration-value-only token audit when tokens exist."""
    if tokens_cfg is None:
        return []
    if TOKEN_STYLESHEET_STEM_RE.search(fp.stem):
        return []

    local_tokens = frozenset(CSS_CUSTOM_PROP_DECL_RE.findall(stripped_css))
    findings: list[Finding] = []

    # Stack of booleans indicating whether each enclosing block is `:root`.
    root_stack: list[bool] = []
    n = len(stripped_css)
    idx = 0
    seg_start = 0
    paren_depth = 0
    in_quote: str | None = None

    def _process_declaration(raw_decl: str, decl_start: int) -> None:
        if not root_stack or any(root_stack):
            return
        # Find first top-level `:` separating property from value.
        p_depth = 0
        q_char: str | None = None
        colon_idx = -1
        k = 0
        decl_len = len(raw_decl)
        while k < decl_len:
            ch_k = raw_decl[k]
            if q_char is not None:
                if ch_k == "\\" and k + 1 < decl_len:
                    k += 2
                    continue
                if ch_k == q_char or ch_k == "\n":
                    q_char = None
                k += 1
                continue
            if ch_k in ("'", '"'):
                q_char = ch_k
            elif ch_k == "(":
                p_depth += 1
            elif ch_k == ")" and p_depth > 0:
                p_depth -= 1
            elif ch_k == ":" and p_depth == 0:
                colon_idx = k
                break
            k += 1
        if colon_idx == -1:
            return
        prop = raw_decl[:colon_idx].strip()
        if not prop or not re.fullmatch(r"[A-Za-z_-][A-Za-z0-9_-]*", prop):
            return
        val = raw_decl[colon_idx + 1 :].strip()
        if not val:
            return
        # Compute accurate line number at the start of the property/value.
        lead_ws = len(raw_decl) - len(raw_decl.lstrip())
        line_no = _line_no_at(stripped_css, decl_start + lead_ws)
        findings.extend(
            _check_style_value_tokens(
                prop_name=prop,
                val_text=val,
                line_no=line_no,
                rel_posix=rel_posix,
                tokens_cfg=tokens_cfg,
                local_tokens=local_tokens,
                is_jsx_inline=False,
            )
        )

    while idx < n:
        ch = stripped_css[idx]
        if in_quote is not None:
            if ch == "\\" and idx + 1 < n:
                idx += 2
                continue
            if ch == in_quote or ch == "\n":
                in_quote = None
            idx += 1
            continue

        if ch in ("'", '"'):
            in_quote = ch
            idx += 1
            continue
        if ch == "(":
            paren_depth += 1
            idx += 1
            continue
        if ch == ")" and paren_depth > 0:
            paren_depth -= 1
            idx += 1
            continue

        if paren_depth == 0:
            if ch == "{":
                header = stripped_css[seg_start:idx].strip()
                is_root_block = bool(CSS_ROOT_SELECTOR_RE.search(header))
                root_stack.append(is_root_block)
                seg_start = idx + 1
            elif ch == ";":
                _process_declaration(stripped_css[seg_start:idx], seg_start)
                seg_start = idx + 1
            elif ch == "}":
                _process_declaration(stripped_css[seg_start:idx], seg_start)
                if root_stack:
                    root_stack.pop()
                seg_start = idx + 1
        idx += 1

    return findings


def _audit_fma03_jsx_inline(
    stripped_js: str,
    masked_js: str,
    rel_posix: str,
    tokens_cfg: DesignTokenConfig | None,
) -> list[Finding]:
    """FMA03 (JSX): Audits inline `style={{ ... }}` literals unconditionally."""
    findings: list[Finding] = []
    n = len(stripped_js)
    pos = 0
    while True:
        match = JSX_STYLE_OPEN_RE.search(stripped_js, pos)
        if not match:
            break
        if match.start() < len(masked_js) and masked_js[match.start()] == " ":
            pos = match.end()
            continue
        # Inner object starts right after the second `{`.
        obj_start = match.end()
        brace_depth = 1
        idx = obj_start
        in_quote: str | None = None
        while idx < n and brace_depth > 0:
            ch = stripped_js[idx]
            if in_quote is not None:
                if ch == "\\" and idx + 1 < n:
                    idx += 2
                    continue
                if ch == in_quote or (in_quote != "`" and ch == "\n"):
                    in_quote = None
                idx += 1
                continue
            if ch in ("'", '"', "`"):
                in_quote = ch
            elif ch == "{":
                brace_depth += 1
            elif ch == "}":
                brace_depth -= 1
                if brace_depth == 0:
                    break
            idx += 1

        obj_end = idx
        pos = obj_end + 1
        obj_body = stripped_js[obj_start:obj_end]

        # Split object body by top-level commas (properly skipping `\"` escapes).
        entry_start = 0
        p_depth = 0
        b_depth = 0
        sq_depth = 0
        q_char: str | None = None
        entries: list[tuple[str, int]] = []
        k = 0
        body_len = len(obj_body)
        while k < body_len:
            ch_k = obj_body[k]
            if q_char is not None:
                if ch_k == "\\" and k + 1 < body_len:
                    k += 2
                    continue
                if ch_k == q_char or (q_char != "`" and ch_k == "\n"):
                    q_char = None
                k += 1
                continue
            if ch_k in ("'", '"', "`"):
                q_char = ch_k
            elif ch_k == "(":
                p_depth += 1
            elif ch_k == ")" and p_depth > 0:
                p_depth -= 1
            elif ch_k == "{":
                b_depth += 1
            elif ch_k == "}" and b_depth > 0:
                b_depth -= 1
            elif ch_k == "[":
                sq_depth += 1
            elif ch_k == "]" and sq_depth > 0:
                sq_depth -= 1
            elif ch_k == "," and p_depth == 0 and b_depth == 0 and sq_depth == 0:
                entries.append((obj_body[entry_start:k], obj_start + entry_start))
                entry_start = k + 1
            k += 1
        if entry_start < len(obj_body):
            entries.append((obj_body[entry_start:], obj_start + entry_start))

        for raw_entry, abs_offset in entries:
            stripped_entry = raw_entry.strip()
            if not stripped_entry or ":" not in stripped_entry:
                continue
            colon_i = stripped_entry.find(":")
            raw_prop = stripped_entry[:colon_i].strip().strip("'\"")
            raw_val = stripped_entry[colon_i + 1 :].strip()
            if not raw_prop or not raw_val:
                continue
            lead_ws = len(raw_entry) - len(raw_entry.lstrip())
            line_no = _line_no_at(stripped_js, abs_offset + lead_ws)

            # Extract quoted string contents if string literal, or inspect numeric literal.
            str_chunks = [m.group(2) for m in JS_QUOTED_STR_RE.finditer(raw_val)]
            eval_val = " ".join(str_chunks) if str_chunks else raw_val
            findings.extend(
                _check_style_value_tokens(
                    prop_name=raw_prop,
                    val_text=eval_val,
                    line_no=line_no,
                    rel_posix=rel_posix,
                    tokens_cfg=tokens_cfg,
                    local_tokens=frozenset(),
                    is_jsx_inline=True,
                )
            )

    return findings


def _audit_fma04(
    masked_js: str,
    rel_posix: str,
) -> list[Finding]:
    """FMA04: Detects direct DOM / browser global access in pure domain files."""
    findings: list[Finding] = []
    seen_lines: set[int] = set()
    for match in FMA04_DOM_ACCESS_RE.finditer(masked_js):
        line_no = _line_no_at(masked_js, match.start())
        if line_no in seen_lines:
            continue
        seen_lines.add(line_no)
        sym = re.sub(r"\s+", "", match.group(0))
        findings.append(
            Finding(
                severity="ERROR",
                code="FMA04",
                wall="W1-Contract",
                path=f"{rel_posix}:{line_no}",
                message=(
                    f"Domain/logic module accesses DOM/browser API `{sym}` directly, "
                    "violating Presentation-Domain Separation / Segregated DOM."
                ),
                instruction=(
                    "Isolate DOM and browser API access inside a dedicated "
                    "adapter under `dom/` or `adapters/` and pass plain data "
                    "into the domain module."
                ),
                span_start=line_no,
                span_end=line_no,
            )
        )
    return findings


def _audit_fma05(
    masked_js: str,
    line_count: int,
    rel_posix: str,
    max_component_hooks: int,
    max_component_lines: int,
) -> list[Finding]:
    """FMA05: Detects monolithic JSX components needing Headless Component extraction."""
    has_jsx = bool(
        FMA05_JSX_CLOSING_TAG_RE.search(masked_js)
        or FMA05_JSX_SELF_CLOSING_RE.search(masked_js)
    )
    if not has_jsx:
        return []

    hook_lines = [
        _line_no_at(masked_js, m.start())
        for m in FMA05_RAW_HOOK_HEAD_RE.finditer(masked_js)
        if _match_optional_ts_generics_and_lparen(masked_js, m.end()) is not None
    ]
    hook_count = len(hook_lines)
    too_many_hooks = hook_count > max_component_hooks
    too_long_with_hooks = line_count > max_component_lines and hook_count >= 2
    if not (too_many_hooks or too_long_with_hooks):
        return []

    reasons: list[str] = []
    if too_many_hooks:
        reasons.append(
            f"{hook_count} raw React hooks (limit {max_component_hooks})"
        )
    if too_long_with_hooks:
        reasons.append(
            f"{line_count} lines with {hook_count} raw hooks "
            f"(limit {max_component_lines} lines)"
        )

    first_line = hook_lines[0] if hook_lines else 1
    end_line = line_count if too_long_with_hooks else hook_lines[-1]
    return [
        Finding(
            severity="WARNING",
            code="FMA05",
            wall="W3-MonolithLifecycle",
            path=f"{rel_posix}:{first_line}",
            message=(
                f"Monolithic JSX component mixes markup with {' and '.join(reasons)}."
            ),
            instruction=(
                "Extract state and effect orchestration into a reusable Headless "
                "Component custom hook under `hooks/use*.ts` and keep the JSX "
                "component focused on rendering."
            ),
            span_start=first_line,
            span_end=end_line,
        )
    ]


def _extract_js_imports(
    stripped_js: str,
    masked_js: str,
) -> list[tuple[str, int]]:
    """Extracts JS/TS import/export-from/dynamic-import/require specifiers."""
    results: list[tuple[str, int]] = []
    patterns = (
        # Static `import ... from 'spec'`
        re.compile(
            r"\bimport\s+(?:type\s+)?"
            r"(?:[A-Za-z_$][A-Za-z0-9_$]*(?:\s*,\s*(?:\*\s+as\s+[A-Za-z_$][A-Za-z0-9_$]*|\{[^}]*\}))?"
            r"|\*\s+as\s+[A-Za-z_$][A-Za-z0-9_$]*"
            r"|\{[^}]*\})\s*from\s*(['\"])([^'\"\n]+)\1"
        ),
        # Re-export `export ... from 'spec'`
        re.compile(
            r"\bexport\s+(?:type\s+)?"
            r"(?:\*(?:\s+as\s+[A-Za-z_$][A-Za-z0-9_$]*)?|\{[^}]*\})"
            r"\s*from\s*(['\"])([^'\"\n]+)\1"
        ),
        # Side-effect `import 'spec'`
        re.compile(r"(?<![.\w$])import\s*(['\"])([^'\"\n]+)\1"),
        # Dynamic `import('spec')`
        re.compile(r"(?<![.\w$])import\s*\(\s*(['\"])([^'\"\n]+)\1\s*,?\s*\)"),
        # CommonJS `require('spec')`
        re.compile(r"(?<![.\w$])require\s*\(\s*(['\"])([^'\"\n]+)\1\s*,?\s*\)"),
    )

    seen: set[tuple[str, int]] = set()
    for pat in patterns:
        for match in pat.finditer(stripped_js):
            # Confirm keyword itself is in code mode (not masked inside a string).
            kw_pos = match.start()
            while kw_pos < match.end() and stripped_js[kw_pos].isspace():
                kw_pos += 1
            if kw_pos < len(masked_js) and masked_js[kw_pos] == " ":
                continue
            spec = match.group(2).strip()
            if not spec:
                continue
            line_no = _line_no_at(stripped_js, match.start())
            key = (spec, line_no)
            if key not in seen:
                seen.add(key)
                results.append(key)
    return results


def _strip_module_ext(norm_path: str) -> str:
    """Strips standard JS/TS extension from a normalized POSIX path."""
    lower = norm_path.lower()
    for ext in STRIPPABLE_MODULE_EXTS:
        if lower.endswith(ext):
            return norm_path[: -len(ext)]
    return norm_path


def _is_shared_specifier(
    spec: str,
    resolved_rel: str | None,
    shared_packages: Sequence[str],
) -> bool:
    """Returns True if import specifier or resolved path is declared shared."""
    for pkg in shared_packages:
        norm_pkg = _normalize_posix(pkg)
        if not norm_pkg:
            continue
        if spec == pkg or spec.startswith(f"{pkg}/"):
            return True
        if resolved_rel is not None and _matches_path_rules(
            resolved_rel, (norm_pkg,)
        ):
            return True
    return False


def _matches_public_entry(
    resolved_target: str,
    public_entries: Sequence[str],
) -> bool:
    """Returns True if resolved_target matches a declared MFE public_entry."""
    norm_target = _strip_module_ext(_normalize_posix(resolved_target))
    if norm_target.endswith("/index"):
        target_alts = {norm_target, norm_target[: -len("/index")]}
    else:
        target_alts = {norm_target, f"{norm_target}/index"}

    for pub in public_entries:
        norm_pub = _strip_module_ext(_normalize_posix(pub))
        if norm_pub in target_alts:
            return True
        if norm_pub.endswith("/index") and norm_pub[: -len("/index")] in target_alts:
            return True
    return False


def _owner_mfe_for_path(
    rel_posix: str,
    boundaries: MfeBoundariesConfig,
) -> MfeEntry | None:
    """Returns the owning MfeEntry (longest matching prefix) for rel_posix."""
    norm = _normalize_posix(rel_posix)
    for entry in boundaries.micro_frontends:
        if norm == entry.path or norm.startswith(f"{entry.path}/"):
            return entry
    return None


def _resolve_target_mfe(
    spec: str,
    cur_rel_posix: str,
    boundaries: MfeBoundariesConfig,
) -> tuple[MfeEntry | None, str | None]:
    """Resolves an import specifier to `(target_mfe, normalized_target_path)`."""
    if spec.startswith("."):
        cur_dir = posixpath.dirname(_normalize_posix(cur_rel_posix))
        joined = posixpath.normpath(posixpath.join(cur_dir, spec))
        resolved = _normalize_posix(joined)
        if _is_shared_specifier(spec, resolved, boundaries.shared_packages):
            return None, resolved
        return _owner_mfe_for_path(resolved, boundaries), resolved

    if _is_shared_specifier(spec, None, boundaries.shared_packages):
        return None, None

    norm_spec = _normalize_posix(spec)
    # Direct repo-relative path import matching another MFE's path
    owner = _owner_mfe_for_path(norm_spec, boundaries)
    if owner is not None:
        return owner, norm_spec

    # Workspace package / alias import matching `@scope/<mfe>` or `<mfe>/...`
    stripped_scope = norm_spec
    if stripped_scope.startswith("@") and "/" in stripped_scope:
        stripped_scope = stripped_scope.split("/", 1)[1]
    elif stripped_scope.startswith("~/"):
        stripped_scope = stripped_scope[2:]

    for entry in boundaries.micro_frontends:
        if stripped_scope == entry.name:
            return entry, entry.path
        if stripped_scope.startswith(f"{entry.name}/"):
            sub = stripped_scope[len(entry.name) + 1 :]
            return entry, f"{entry.path}/{sub}"
        if stripped_scope == entry.path or stripped_scope.startswith(f"{entry.path}/"):
            return entry, stripped_scope
    return None, None


def _audit_fma06(
    stripped_js: str,
    masked_js: str,
    rel_posix: str,
    boundaries: MfeBoundariesConfig | None,
) -> list[Finding]:
    """FMA06: Detects cross-MFE boundary violations and window/globalThis writes."""
    findings: list[Finding] = []

    # (a) Cross-MFE boundary import checks (when mfe_boundaries.json is loaded).
    if boundaries is not None:
        source_mfe = _owner_mfe_for_path(rel_posix, boundaries)
        if source_mfe is not None:
            for spec, line_no in _extract_js_imports(stripped_js, masked_js):
                target_mfe, resolved_target = _resolve_target_mfe(
                    spec, rel_posix, boundaries
                )
                if target_mfe is None or target_mfe.name == source_mfe.name:
                    continue
                if (
                    resolved_target is not None
                    and target_mfe.public_entries
                    and _matches_public_entry(
                        resolved_target, target_mfe.public_entries
                    )
                ):
                    continue
                pub_hint = (
                    f" via `{target_mfe.public_entries[0]}`"
                    if target_mfe.public_entries
                    else ""
                )
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="FMA06",
                        wall="W1-Contract",
                        path=f"{rel_posix}:{line_no}",
                        message=(
                            f"Micro frontend `{source_mfe.name}` imports `{spec}` "
                            f"from `{target_mfe.name}` bypassing its declared "
                            "boundary."
                        ),
                        instruction=(
                            f"Remove the direct import from `{target_mfe.name}`; "
                            f"import only from declared `shared_packages`{pub_hint} "
                            "or communicate via CustomEvents/URL routing."
                        ),
                        span_start=line_no,
                        span_end=line_no,
                    )
                )

    # (b) Shared global mutable state writes (`window.<key> = ...` / `globalThis.<key> = ...`).
    seen_write_lines: set[int] = set()
    for match in FMA06_GLOBAL_WRITE_RE.finditer(masked_js):
        line_no = _line_no_at(masked_js, match.start())
        if line_no in seen_write_lines:
            continue
        seen_write_lines.add(line_no)
        # Slice matched snippet from comment-stripped (unmasked) source using
        # 1:1 character offsets so bracket string keys like `window["__MFE_CART__"]`
        # stay intact in diagnostics.
        raw_snippet = stripped_js[match.start() : match.end()]
        target_expr = re.sub(r"\s+", " ", raw_snippet).strip()
        findings.append(
            Finding(
                severity="ERROR",
                code="FMA06",
                wall="W1-Contract",
                path=f"{rel_posix}:{line_no}",
                message=(
                    f"Direct global mutable state write `{target_expr}` couples "
                    "frontend modules through shared browser globals."
                ),
                instruction=(
                    "Replace global `window`/`globalThis` state writes with "
                    "explicit props, module-scoped state, URL routing, or "
                    "`window.dispatchEvent(new CustomEvent(...))`."
                ),
                span_start=line_no,
                span_end=line_no,
            )
        )

    return findings


# ---------------------------------------------------------------------------
# CLI Orchestration & Reporting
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


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parses CLI options using the JSON-aware argument parser."""
    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Read-only static architecture gate for modular frontend code "
            "(FMA01-FMA06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Repository root, source directory, or frontend file to audit.",
    )
    parser.add_argument(
        "--tokens",
        help=(
            "Optional path to design-tokens.json (auto-discovered at "
            "<path>/design-tokens.json when omitted)."
        ),
    )
    parser.add_argument(
        "--boundaries",
        help=(
            "Optional path to mfe_boundaries.json (auto-discovered at "
            "<path>/mfe_boundaries.json when omitted)."
        ),
    )
    parser.add_argument(
        "--max-component-hooks",
        type=int,
        default=DEFAULT_MAX_COMPONENT_HOOKS,
        help=(
            "Maximum raw React hooks allowed in a JSX component before FMA05 "
            f"(default: {DEFAULT_MAX_COMPONENT_HOOKS})."
        ),
    )
    parser.add_argument(
        "--max-component-lines",
        type=int,
        default=DEFAULT_MAX_COMPONENT_LINES,
        help=(
            "Maximum lines allowed in a JSX component with >=2 raw hooks before "
            f"FMA05 (default: {DEFAULT_MAX_COMPONENT_LINES})."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope source/style findings (FMA01-FMA06) to changed files/lines "
            "while keeping manifest schema validation active."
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
        help="Promote WARNING findings (FMA02, FMA03, FMA05) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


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


def _precheck_base_ref_argv(raw_argv: Sequence[str]) -> None:
    """Rejects invalid or leading-`-` `--base-ref` values before argparse."""
    idx = 0
    n = len(raw_argv)
    while idx < n:
        tok = raw_argv[idx]
        if tok == "--":
            break
        if tok == "--base-ref":
            if idx + 1 < n:
                nxt = raw_argv[idx + 1]
                if nxt not in ("-h", "--help"):
                    _validate_base_ref(nxt)
            idx += 2
            continue
        if tok.startswith("--base-ref="):
            _validate_base_ref(tok.split("=", 1)[1])
        idx += 1


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits the target path against all FMA01-FMA06 rules.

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
        RecursionError: If deeply nested frontend code or JSON tokens exceed
            the parser recursion limit.
    """
    _validate_base_ref(args.base_ref)
    if args.max_component_hooks <= 0:
        raise FatalCliError(
            "INVALID_ARGUMENT",
            (
                "`--max-component-hooks` must be a positive integer "
                f"(got {args.max_component_hooks})."
            ),
            "Pass an integer >= 1 to --max-component-hooks.",
        )
    if args.max_component_lines <= 0:
        raise FatalCliError(
            "INVALID_ARGUMENT",
            (
                "`--max-component-lines` must be a positive integer "
                f"(got {args.max_component_lines})."
            ),
            "Pass an integer >= 1 to --max-component-lines.",
        )

    target_raw = pathlib.Path(args.path)
    if not target_raw.exists():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing repository root, directory, or frontend file.",
        )
    target = target_raw.resolve()
    if not (target.is_dir() or target.is_file()):
        raise FatalCliError(
            "INVALID_PATH",
            f"Target path is neither a regular file nor a directory: {args.path}",
            "Pass a regular file or directory path to check_frontend_architecture.",
        )

    audited_root = target if target.is_dir() else target.parent
    raw_audited_root = target_raw if target.is_dir() else target_raw.parent

    # Load explicit or auto-discovered design-tokens.json.
    tokens_cfg: DesignTokenConfig | None = None
    if args.tokens is not None:
        tok_cand = _resolve_cli_secondary_path(
            args.tokens, (audited_root, raw_audited_root)
        )
        tok_res = _check_symlink_escape(
            tok_cand, audited_root, "--tokens", raw_audited_root
        )
        tok_disp = _display_path_for(tok_res, target)
        tokens_cfg = _load_design_tokens(tok_res, tok_disp)
    elif target.is_dir():
        auto_tok = target / DEFAULT_TOKENS_NAME
        if auto_tok.exists() or auto_tok.is_symlink():
            tok_res = _check_symlink_escape(
                auto_tok, audited_root, DEFAULT_TOKENS_NAME, raw_audited_root
            )
            tokens_cfg = _load_design_tokens(tok_res, DEFAULT_TOKENS_NAME)

    # Load explicit or auto-discovered mfe_boundaries.json.
    boundaries_cfg: MfeBoundariesConfig | None = None
    if args.boundaries is not None:
        bnd_cand = _resolve_cli_secondary_path(
            args.boundaries, (audited_root, raw_audited_root)
        )
        bnd_res = _check_symlink_escape(
            bnd_cand, audited_root, "--boundaries", raw_audited_root
        )
        bnd_disp = _display_path_for(bnd_res, target)
        boundaries_cfg = _load_mfe_boundaries(bnd_res, bnd_disp)
    elif target.is_dir():
        auto_bnd = target / DEFAULT_BOUNDARIES_NAME
        if auto_bnd.exists() or auto_bnd.is_symlink():
            bnd_res = _check_symlink_escape(
                auto_bnd, audited_root, DEFAULT_BOUNDARIES_NAME, raw_audited_root
            )
            boundaries_cfg = _load_mfe_boundaries(
                bnd_res, DEFAULT_BOUNDARIES_NAME
            )

    audited_roots: list[pathlib.Path] = [target]
    diff_active = bool(args.diff_only or args.changed_files is not None)
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_files: set[str] = set()
    if tokens_cfg is not None:
        checked_files.add(tokens_cfg.display_path)
    if boundaries_cfg is not None:
        checked_files.add(boundaries_cfg.display_path)

    all_findings: list[Finding] = []
    discovered = _discover_frontend_files(target)

    for fp in discovered:
        if target.is_dir() and fp.is_relative_to(target):
            if _has_skip_dir_component(fp.relative_to(target).parts):
                continue
        if _is_skipped_frontend_file(fp, target if target.is_dir() else None):
            continue
        if diff_map is not None and fp not in diff_map:
            continue

        rel = _display_path_for(fp, target)
        checked_files.add(rel)
        source = _read_utf8_bom_safe(fp, rel)
        ext = fp.suffix.lower()
        file_findings: list[Finding] = []

        if ext in STYLE_EXTS:
            stripped_css = _strip_css_comments(source)
            file_findings.extend(
                _audit_fma03_css(stripped_css, fp, rel, tokens_cfg)
            )
        elif ext in JS_TS_EXTS:
            stripped_js, masked_js = _lex_js_strip_and_mask(
                source, is_jsx=(ext in JSX_EXTS)
            )
            if _is_presentation_file_for_fma01(fp, rel, target):
                file_findings.extend(_audit_fma01(masked_js, rel))
            file_findings.extend(_audit_fma02(masked_js, rel))
            file_findings.extend(
                _audit_fma03_jsx_inline(stripped_js, masked_js, rel, tokens_cfg)
            )
            if _is_domain_file_for_fma04(fp, rel, target):
                file_findings.extend(_audit_fma04(masked_js, rel))
            if ext in JSX_EXTS:
                line_count = len(source.splitlines())
                file_findings.extend(
                    _audit_fma05(
                        masked_js,
                        line_count,
                        rel,
                        args.max_component_hooks,
                        args.max_component_lines,
                    )
                )
            file_findings.extend(
                _audit_fma06(stripped_js, masked_js, rel, boundaries_cfg)
            )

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

    # Promote WARNING findings to ERROR when --strict is enabled.
    final_findings: list[Finding] = []
    for f in all_findings:
        if args.strict and f.severity == "WARNING":
            final_findings.append(dataclasses.replace(f, severity="ERROR"))
        else:
            final_findings.append(f)

    # Deterministic ordering: (file_path, span_start or 0, code, message).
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
    raw_argv = list(argv) if argv is not None else sys.argv[1:]
    pre_json = "--json" in raw_argv
    try:
        _precheck_base_ref_argv(raw_argv)
    except FatalCliError as err:
        return _emit_fatal(err.code, err.message, err.instruction, pre_json)

    args = _parse_args(raw_argv)
    try:
        code, report = run_audit(args)
    except FatalCliError as err:
        return _emit_fatal(err.code, err.message, err.instruction, args.as_json)
    except RecursionError as err:
        return _emit_fatal(
            "PARSE_LIMIT_EXCEEDED",
            f"Input exceeded maximum nesting depth during analysis: {err}",
            "Simplify deeply nested frontend blocks or JSON tokens and retry.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
