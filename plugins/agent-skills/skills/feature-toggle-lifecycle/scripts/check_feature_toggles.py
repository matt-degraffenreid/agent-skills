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
"""Audits Python ASTs and toggle manifests for feature-toggle lifecycle (FTG01-FTG06).

Enforces feature-toggle lifecycle and governance rules:
  FTG01  Expired, missing-owner, duplicate, or invalid-status toggle entry.
  FTG02  Unregistered or retired feature flag key referenced in source code.
  FTG03  Scattered raw env/SDK/global flag reads inside domain logic modules.
  FTG04  Combinatorial nested feature-flag conditionals or >=3-flag `if` test.
  FTG05  Active release/experiment toggle missing dual-state (ON+OFF) tests.
  FTG06  Misclassified long-lived toggle, inverted dates, or unsafe default.

Typical usage example:

    python3 -B check_feature_toggles.py . --today 2026-07-01 --strict --json
    python3 -B check_feature_toggles.py . --manifest toggles.json --diff-only --json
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

TOOL_NAME = "check_feature_toggles"
DEFAULT_MANIFEST_NAME = "toggles.json"
MAX_TRANSIENT_LIFETIME_DAYS = 180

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

VALID_CATEGORIES: frozenset[str] = frozenset({
    "release",
    "experiment",
    "ops",
    "permission",
})

TRANSIENT_CATEGORIES: frozenset[str] = frozenset({
    "release",
    "experiment",
})

VALID_STATUSES: frozenset[str] = frozenset({
    "active",
    "permanent",
    "retired",
})

FLAG_EVAL_FUNCS: frozenset[str] = frozenset({
    "is_enabled",
    "is_feature_enabled",
    "feature_enabled",
    "get_flag",
    "flag_enabled",
    "bool_variation",
    "variation",
    "check_flag",
})

FLAG_KEY_KWARGS: frozenset[str] = frozenset({
    "key",
    "flag",
    "flag_key",
    "name",
    "toggle",
})

FLAG_PLURAL_RECEIVER_TOKENS: frozenset[str] = frozenset({
    "flags",
    "toggles",
})

FLAG_SINGULAR_RECEIVER_TOKENS: frozenset[str] = frozenset({
    "flag",
    "toggle",
})

FLAG_MAPPING_SUFFIX_TOKENS: frozenset[str] = frozenset({
    "map",
    "dict",
    "state",
    "states",
    "value",
    "values",
    "store",
    "registry",
    "config",
    "configs",
    "override",
    "overrides",
    "table",
    "cache",
})

FLAG_RECEIVER_EXACT_NAMES: frozenset[str] = frozenset({
    "features",
    "feature_state",
    "feature_states",
    "feature_config",
    "feature_configs",
    "feature_map",
})

GLOBAL_FLAG_DICT_NAMES: frozenset[str] = frozenset({
    "FLAGS",
    "FEATURE_FLAGS",
    "TOGGLES",
    "FEATURE_TOGGLES",
    "GLOBAL_FLAGS",
    "APP_FLAGS",
    "FLAG_CONFIG",
    "TOGGLE_CONFIG",
})

DEFAULT_DOMAIN_DIRS: frozenset[str] = frozenset({
    "domain",
    "core",
    "model",
    "models",
    "entities",
    "use_cases",
    "services",
})

ROUTER_EXEMPT_TOKENS: frozenset[str] = frozenset({
    "router",
    "routers",
    "toggle",
    "toggles",
    "flag",
    "flags",
    "config",
    "configs",
    "configuration",
    "wiring",
    "composition",
    "factory",
    "factories",
    "bootstrap",
    "cli",
    "main",
})

FLAG_SDK_PREFIXES: tuple[str, ...] = (
    "ldclient",
    "launchdarkly",
    "unleash",
    "flagsmith",
    "splitio",
    "statsig",
)

STANDARD_PARENT_HINTS: frozenset[str] = frozenset({
    "src",
    "app",
    "pkg",
    "lib",
    "packages",
    "domain",
    "core",
    "model",
    "models",
    "entities",
    "use_cases",
    "services",
    "routers",
    "router",
    "toggles",
    "flags",
    "config",
    "wiring",
    "composition",
    "factory",
    "bootstrap",
    "cli",
})

STRICT_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ENV_FLAG_KEY_RE = re.compile(r"^(?:FEATURE|FLAG|TOGGLE)_[A-Za-z0-9_]+$", re.IGNORECASE)
FLAG_IDENT_RE = re.compile(r"^(?:FEATURE|FLAG|TOGGLE)_[A-Za-z0-9_]+$", re.IGNORECASE)
DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
ELIF_LINE_RE = re.compile(r"^\s*elif\b")
TOKEN_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\b)|\d+")
WIN_ABS_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")


class FatalCliError(Exception):
    """Signals a fail-closed exit-2 operational, manifest, or git error.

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


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic feature-toggle audit finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `FTG01` through `FTG06`.
        wall: The toggle-governance category associated with the finding.
        path: The portable relative POSIX path to the audited file.
        message: The human-readable description of the policy violation.
        instruction: The actionable remediation guidance for resolving the
            finding.
        span_start: Optional. The 1-based starting line number of the finding
            in the source file. Defaults to None.
        span_end: Optional. The 1-based ending line number of the finding in
            the source file. Defaults to None.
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
        """Converts the finding to the six-key JSON report dictionary.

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
class ToggleManifest:
    """Holds a structurally validated `toggles.json` manifest.

    Attributes:
        path: The resolved filesystem path to the manifest file.
        display_path: The portable relative POSIX display path to the manifest.
        toggles: The toggle definition dictionaries declared in the manifest.
        router_paths: The configured relative path prefixes or globs exempted
            as toggle router modules.
        domain_paths: The configured relative path prefixes or globs treated as
            domain logic modules.
    """

    path: pathlib.Path
    display_path: str
    toggles: tuple[dict[str, Any], ...]
    router_paths: tuple[str, ...]
    domain_paths: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class ToggleRegistryIndex:
    """Indexes registered and retired toggle keys from `toggles.json`.

    Attributes:
        known_keys: The set of all non-empty toggle keys declared in the
            manifest.
        retired_keys: The subset of declared toggle keys whose status is
            `retired`.
    """

    known_keys: frozenset[str]
    retired_keys: frozenset[str]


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


def _parse_strict_iso_date(raw: Any) -> datetime.date | None:
    """Parses strict YYYY-MM-DD calendar date, returning None if invalid."""
    if not isinstance(raw, str):
        return None
    if not STRICT_ISO_DATE_RE.match(raw):
        return None
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        return None


def _split_ident_tokens(name: str) -> tuple[str, ...]:
    """Splits a snake_case, kebab-case, or CamelCase identifier into tokens."""
    return tuple(tok.lower() for tok in TOKEN_SPLIT_RE.findall(name))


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
) -> pathlib.Path:
    """Resolves raw_path and fails closed with SYMLINK_ESCAPE if a symlink escapes."""
    root_res = audited_root.resolve()
    lexical_abs = pathlib.Path(os.path.abspath(str(raw_path)))

    symlink_involved = raw_path.is_symlink()
    if not symlink_involved:
        try:
            rel_lex = lexical_abs.relative_to(root_res)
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


def _display_path_for(
    fp: pathlib.Path,
    target: pathlib.Path,
    secondary_roots: Sequence[pathlib.Path] = (),
) -> str:
    """Computes a portable relative POSIX path without leaking host paths."""
    resolved = fp.resolve()
    target_res = target.resolve()
    if target_res.is_file():
        if resolved == target_res:
            return resolved.name
    elif resolved.is_relative_to(target_res):
        return resolved.relative_to(target_res).as_posix()

    for sec in secondary_roots:
        sec_res = sec.resolve()
        if sec_res.is_file():
            if resolved == sec_res:
                return resolved.name
        elif resolved.is_relative_to(sec_res):
            return f"{sec_res.name}/{resolved.relative_to(sec_res).as_posix()}"

    return resolved.name


def _discover_py_files(root: pathlib.Path) -> list[pathlib.Path]:
    """Discovers .py files under root skipping SKIP_DIRS and escaping symlinks."""
    root_res = root.resolve()
    if root_res.is_file():
        return [root_res] if root_res.suffix == ".py" else []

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
            if not fname.endswith(".py"):
                continue
            cand = base / fname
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


def _parse_python_file(
    fp: pathlib.Path,
    rel_path: str,
) -> tuple[ast.Module, list[str]]:
    """Reads and parses a Python file as UTF-8 (BOM-safe), exit 2 on failure."""
    try:
        raw_bytes = fp.read_bytes()
        source = raw_bytes.decode("utf-8")
        if source.startswith("\ufeff"):
            source = source[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Could not read {rel_path} as valid UTF-8: {err}",
            f"Ensure {rel_path} is readable UTF-8 source code.",
        ) from err
    try:
        tree = ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError, RecursionError) as err:
        raise FatalCliError(
            "SYNTAX_ERROR",
            f"Could not parse Python syntax in {rel_path}: {err}",
            f"Fix syntax errors or null bytes in {rel_path} before re-running.",
        ) from err
    return tree, source.splitlines()


def _load_manifest(
    manifest_path: pathlib.Path,
    display_path: str,
) -> ToggleManifest:
    """Loads and structurally validates toggles.json (fail-closed exit 2)."""
    if not manifest_path.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"Manifest path is not a regular file: {display_path}",
            "Pass a regular toggles.json file path to --manifest.",
        )
    try:
        raw_text = manifest_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to read manifest {display_path} as UTF-8: {err}",
            f"Ensure {display_path} is a readable UTF-8 JSON file.",
        ) from err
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
            f"Manifest {display_path} root must be a JSON object.",
            "Define toggles.json as a JSON object with a `toggles` array.",
        )

    if "toggles" not in parsed or not isinstance(parsed["toggles"], list):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} must define a top-level `toggles` list.",
            "Add `\"toggles\": [...]` containing toggle entry objects.",
        )

    toggles_list: list[dict[str, Any]] = []
    for idx, entry in enumerate(parsed["toggles"]):
        if not isinstance(entry, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                (
                    f"Manifest {display_path} entry `toggles[{idx}]` must be "
                    f"a JSON object (got {type(entry).__name__})."
                ),
                "Represent every toggle entry in `toggles` as a JSON object.",
            )
        toggles_list.append(entry)

    router_paths: list[str] = []
    if "router_paths" in parsed:
        raw_rp = parsed["router_paths"]
        if not isinstance(raw_rp, list) or not all(
            isinstance(item, str) for item in raw_rp
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} field `router_paths` must be a list of strings.",
                "Set `router_paths` to a JSON array of relative path strings or globs.",
            )
        router_paths = [p for p in raw_rp if p.strip()]

    domain_paths: list[str] = []
    if "domain_paths" in parsed:
        raw_dp = parsed["domain_paths"]
        if not isinstance(raw_dp, list) or not all(
            isinstance(item, str) for item in raw_dp
        ):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} field `domain_paths` must be a list of strings.",
                "Set `domain_paths` to a JSON array of relative path strings or globs.",
            )
        domain_paths = [p for p in raw_dp if p.strip()]

    return ToggleManifest(
        path=manifest_path.resolve(),
        display_path=display_path,
        toggles=tuple(toggles_list),
        router_paths=tuple(router_paths),
        domain_paths=tuple(domain_paths),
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
                ],
                ["diff", "-M", "--no-color", "--no-ext-diff", "--unified=0"],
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


def _resolve_in_repo_path(
    raw_path: str,
    repo_root: pathlib.Path,
) -> tuple[pathlib.Path | None, str | None]:
    """Resolves a manifest-referenced file strictly inside repo_root."""
    cleaned = raw_path.strip()
    if not cleaned:
        return None, "path is empty"
    posix_raw = cleaned.replace("\\", "/")
    pure = pathlib.PurePosixPath(posix_raw)
    if pure.is_absolute() or WIN_ABS_PATH_RE.match(posix_raw):
        return None, f"path {raw_path!r} escapes repository root (absolute path)"
    if ".." in pure.parts:
        return None, f"path {raw_path!r} contains `..` traversal escaping repository root"

    repo_res = repo_root.resolve()
    cand = repo_res / _normalize_posix(posix_raw)
    try:
        resolved = cand.resolve(strict=True)
    except OSError:
        non_strict = cand.resolve(strict=False)
        if not non_strict.is_relative_to(repo_res):
            return None, f"path {raw_path!r} escapes repository root via symlink"
        return None, f"file {raw_path!r} does not exist"
    if not resolved.is_relative_to(repo_res):
        return None, f"path {raw_path!r} escapes repository root via symlink"
    if not resolved.is_file():
        return None, f"path {raw_path!r} is not a regular file"
    return resolved, None


def _audit_manifest_ftg01_ftg06(
    manifest: ToggleManifest,
    today: datetime.date,
) -> tuple[list[Finding], ToggleRegistryIndex]:
    """Audits FTG01 (expiry/ownership/status) and FTG06 (category/default safety)."""
    findings: list[Finding] = []
    known_keys: set[str] = set()
    retired_keys: set[str] = set()
    seen_keys: set[str] = set()
    mpath = manifest.display_path

    for idx, entry in enumerate(manifest.toggles):
        raw_key = entry.get("key")
        key: str | None = None
        if not isinstance(raw_key, str) or not raw_key.strip():
            findings.append(
                Finding(
                    severity="ERROR",
                    code="FTG01",
                    wall="W2-Parity",
                    path=mpath,
                    message=f"Entry toggles[{idx}] is missing a non-empty string `key`.",
                    instruction=(
                        "Add a unique non-empty string `key` to every toggle entry "
                        "in toggles.json."
                    ),
                )
            )
        else:
            key = raw_key.strip()
            if key in seen_keys:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="FTG01",
                        wall="W2-Parity",
                        path=mpath,
                        message=f"Duplicate toggle key {key!r} found in toggles.json.",
                        instruction=(
                            f"Remove or consolidate the duplicate entry for {key!r} "
                            "so every toggle key is declared once."
                        ),
                    )
                )
            seen_keys.add(key)
            known_keys.add(key)

        label = f"toggle {key!r}" if key is not None else f"toggles[{idx}]"

        # Status validation (default "active" when omitted).
        if "status" in entry:
            raw_status = entry["status"]
            if not isinstance(raw_status, str) or raw_status not in VALID_STATUSES:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="FTG01",
                        wall="W2-Parity",
                        path=mpath,
                        message=(
                            f"{label} has invalid `status` {raw_status!r} "
                            "(expected 'active', 'permanent', or 'retired')."
                        ),
                        instruction=(
                            "Set `status` to one of 'active', 'permanent', or "
                            "'retired' in toggles.json."
                        ),
                    )
                )
                status = "invalid"
            else:
                status = raw_status
        else:
            status = "active"

        if key is not None and status == "retired":
            retired_keys.add(key)

        # Owner validation.
        raw_owner = entry.get("owner")
        if not isinstance(raw_owner, str) or not raw_owner.strip():
            findings.append(
                Finding(
                    severity="ERROR",
                    code="FTG01",
                    wall="W2-Parity",
                    path=mpath,
                    message=f"{label} is missing a non-empty `owner`.",
                    instruction=(
                        "Assign an accountable team or owner identifier in "
                        "`owner` for every toggle entry."
                    ),
                )
            )

        # Category validation (FTG06).
        raw_cat = entry.get("category")
        category: str | None = None
        if not isinstance(raw_cat, str) or raw_cat not in VALID_CATEGORIES:
            findings.append(
                Finding(
                    severity="ERROR",
                    code="FTG06",
                    wall="W2-Parity",
                    path=mpath,
                    message=(
                        f"{label} has missing or invalid `category` {raw_cat!r} "
                        "(expected 'release', 'experiment', 'ops', or 'permission')."
                    ),
                    instruction=(
                        "Classify every toggle under one of the four categories: "
                        "'release', 'experiment', 'ops', or 'permission'."
                    ),
                )
            )
        else:
            category = raw_cat

        # Optional created_on strict YYYY-MM-DD check.
        created_date: datetime.date | None = None
        if "created_on" in entry and entry["created_on"] is not None:
            created_date = _parse_strict_iso_date(entry["created_on"])
            if created_date is None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="FTG01",
                        wall="W2-Parity",
                        path=mpath,
                        message=(
                            f"{label} has malformed `created_on` "
                            f"{entry['created_on']!r}; expected strict YYYY-MM-DD."
                        ),
                        instruction=(
                            "Format `created_on` as a valid calendar date in "
                            "YYYY-MM-DD format."
                        ),
                    )
                )

        # expires_on strict YYYY-MM-DD & staleness check (FTG01).
        expires_date: datetime.date | None = None
        has_expires = "expires_on" in entry and entry["expires_on"] is not None
        if status != "retired":
            if has_expires:
                expires_date = _parse_strict_iso_date(entry["expires_on"])
                if expires_date is None:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="FTG01",
                            wall="W2-Parity",
                            path=mpath,
                            message=(
                                f"{label} has malformed `expires_on` "
                                f"{entry['expires_on']!r}; expected strict YYYY-MM-DD."
                            ),
                            instruction=(
                                "Set `expires_on` to a valid calendar date in "
                                "strict YYYY-MM-DD format."
                            ),
                        )
                    )
                elif expires_date < today:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="FTG01",
                            wall="W2-Parity",
                            path=mpath,
                            message=(
                                f"{label} expired on {expires_date.isoformat()} "
                                f"(past --today {today.isoformat()})."
                            ),
                            instruction=(
                                f"Remove stale toggle points for {label} and mark "
                                "it 'retired', or review and renew its expiry."
                            ),
                        )
                    )
            elif category in TRANSIENT_CATEGORIES:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="FTG01",
                        wall="W2-Parity",
                        path=mpath,
                        message=(
                            f"{label} ({category}) is missing required `expires_on` "
                            "YYYY-MM-DD expiration date."
                        ),
                        instruction=(
                            "Set an explicit `expires_on` date (YYYY-MM-DD) within "
                            "180 days on all non-retired release and experiment toggles."
                        ),
                    )
                )
        elif has_expires:
            expires_date = _parse_strict_iso_date(entry["expires_on"])

        # FTG06: Inverted dates (expires_on < created_on).
        if (
            created_date is not None
            and expires_date is not None
            and expires_date < created_date
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="FTG06",
                    wall="W2-Parity",
                    path=mpath,
                    message=(
                        f"{label} has inverted dates: `expires_on` "
                        f"({expires_date.isoformat()}) precedes `created_on` "
                        f"({created_date.isoformat()})."
                    ),
                    instruction=(
                        "Fix `created_on` and `expires_on` so `expires_on` is on "
                        "or after `created_on`."
                    ),
                )
            )

        # FTG06: Permanent / long-lived toggle misclassified as release/experiment.
        raw_permanent = entry.get("permanent")
        if raw_permanent is not None and not isinstance(raw_permanent, bool):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="FTG06",
                    wall="W2-Parity",
                    path=mpath,
                    message=(
                        f"{label} has non-boolean `permanent` value "
                        f"{raw_permanent!r}."
                    ),
                    instruction="Set `permanent` to a strict JSON boolean (true or false).",
                )
            )

        if category in TRANSIENT_CATEGORIES:
            misclassified_reason: str | None = None
            if status == "permanent":
                misclassified_reason = "`status` is 'permanent'"
            elif raw_permanent is True:
                misclassified_reason = "`permanent` is true"
            elif status != "retired" and expires_date is not None:
                if created_date is not None:
                    lifetime = (expires_date - created_date).days
                    if lifetime > MAX_TRANSIENT_LIFETIME_DAYS:
                        misclassified_reason = (
                            f"lifetime ({lifetime} days) exceeds "
                            f"{MAX_TRANSIENT_LIFETIME_DAYS} days"
                        )
                else:
                    horizon = (expires_date - today).days
                    if horizon > MAX_TRANSIENT_LIFETIME_DAYS:
                        misclassified_reason = (
                            f"expiry horizon ({horizon} days) exceeds "
                            f"{MAX_TRANSIENT_LIFETIME_DAYS} days"
                        )
            if misclassified_reason is not None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="FTG06",
                        wall="W2-Parity",
                        path=mpath,
                        message=(
                            f"{label} is classified as transient `{category}` "
                            f"but {misclassified_reason}."
                        ),
                        instruction=(
                            "Shorten the release/experiment expiry to <=180 days "
                            "or reclassify long-lived controls as 'ops' or 'permission'."
                        ),
                    )
                )

        # FTG06: default_value must exist and be strict bool.
        has_default = "default_value" in entry
        raw_default = entry.get("default_value")
        if not has_default or not isinstance(raw_default, bool):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="FTG06",
                    wall="W2-Parity",
                    path=mpath,
                    message=(
                        f"{label} is missing a strict boolean `default_value` "
                        f"(got {raw_default!r})."
                    ),
                    instruction=(
                        "Declare explicit boolean `default_value` (false for safe "
                        "legacy fallback) on every toggle entry."
                    ),
                )
            )

        raw_rollback_safe = entry.get("rollback_safe")
        if raw_rollback_safe is not None and not isinstance(raw_rollback_safe, bool):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="FTG06",
                    wall="W2-Parity",
                    path=mpath,
                    message=(
                        f"{label} has non-boolean `rollback_safe` value "
                        f"{raw_rollback_safe!r}."
                    ),
                    instruction=(
                        "Set `rollback_safe` to a strict JSON boolean (true or false)."
                    ),
                )
            )
        elif (
            category in TRANSIENT_CATEGORIES
            and status == "active"
            and raw_default is True
            and raw_rollback_safe is not True
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="FTG06",
                    wall="W2-Parity",
                    path=mpath,
                    message=(
                        f"Active {category} {label} sets `default_value: true` "
                        "without explicit `rollback_safe: true`."
                    ),
                    instruction=(
                        "Default active release/experiment toggles to `false` "
                        "(legacy path) or attest safe fallback with `\"rollback_safe\": true`."
                    ),
                )
            )

    return findings, ToggleRegistryIndex(
        known_keys=frozenset(known_keys),
        retired_keys=frozenset(retired_keys),
    )


def _extract_str_literal(node: ast.expr | None) -> str | None:
    """Extracts a static string literal (including constant `+` chains) iteratively."""
    if node is None:
        return None
    parts: list[str] = []
    stack: list[ast.expr] = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            parts.append(cur.value)
        elif isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            stack.append(cur.right)
            stack.append(cur.left)
        else:
            return None
    return "".join(parts)


def _attr_chain(expr: ast.expr) -> list[str] | None:
    """Returns dotted name parts for Name/Attribute chains, else None."""
    parts: list[str] = []
    cur: ast.expr = expr
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return parts
    return None


def _collect_imports_from_stmts(stmts: Sequence[ast.stmt]) -> dict[str, str]:
    """Maps imported names in statements to qualified module/symbol names."""
    aliases: dict[str, str] = {}
    for stmt in stmts:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if alias.asname:
                    aliases[alias.asname] = alias.name
                else:
                    top = alias.name.split(".", 1)[0]
                    aliases[top] = top
        elif isinstance(stmt, ast.ImportFrom):
            if stmt.level != 0 or not stmt.module:
                continue
            for alias in stmt.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                aliases[local] = f"{stmt.module}.{alias.name}"
    return aliases


def _collect_module_imports(tree: ast.Module) -> dict[str, str]:
    """Maps local imported names to their fully qualified module/symbol names."""
    return _collect_imports_from_stmts(tree.body)


def _collect_scope_local_imports(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> dict[str, str]:
    """Collects lazy imports inside a function body without entering nested defs."""
    aliases: dict[str, str] = {}
    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, (ast.Import, ast.ImportFrom)):
            aliases.update(_collect_imports_from_stmts([cur]))
            continue
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return aliases


def _resolve_dotted(expr: ast.expr, aliases: dict[str, str]) -> str | None:
    """Resolves a Name/Attribute chain against module import aliases."""
    parts = _attr_chain(expr)
    if not parts:
        return None
    head = parts[0]
    mapped = aliases.get(head)
    if mapped is None:
        return ".".join(parts)
    return ".".join([mapped, *parts[1:]])


def _is_flag_receiver(expr: ast.expr) -> bool:
    """Returns True if expr refers to a flag/toggle/feature mapping receiver."""
    name: str | None = None
    if isinstance(expr, ast.Name):
        name = expr.id
    elif isinstance(expr, ast.Attribute):
        name = expr.attr
    if not name:
        return False
    lowered = name.lstrip("_").lower()
    if lowered in FLAG_RECEIVER_EXACT_NAMES:
        return True
    tokens = _split_ident_tokens(name)
    if any(tok in FLAG_PLURAL_RECEIVER_TOKENS for tok in tokens):
        return True
    return any(tok in FLAG_SINGULAR_RECEIVER_TOKENS for tok in tokens) and any(
        tok in FLAG_MAPPING_SUFFIX_TOKENS for tok in tokens
    )


def _extract_flag_call_key(call: ast.Call) -> tuple[bool, str | None]:
    """Detects flag-eval calls and extracts static string key if present.

    Returns (is_flag_eval_call, static_key_or_none).
    """
    func_name: str | None = None
    if isinstance(call.func, ast.Name):
        func_name = call.func.id
    elif isinstance(call.func, ast.Attribute):
        func_name = call.func.attr

    if func_name in FLAG_EVAL_FUNCS:
        for kw in call.keywords:
            if kw.arg in FLAG_KEY_KWARGS:
                return True, _extract_str_literal(kw.value)
        if call.args:
            return True, _extract_str_literal(call.args[0])
        return True, None

    if (
        isinstance(call.func, ast.Attribute)
        and call.func.attr == "get"
        and _is_flag_receiver(call.func.value)
    ):
        for kw in call.keywords:
            if kw.arg == "key":
                return True, _extract_str_literal(kw.value)
        if call.args:
            return True, _extract_str_literal(call.args[0])
        return True, None

    return False, None


def _unwrap_keys_call(expr: ast.expr) -> ast.expr:
    """Unwraps zero-argument `.keys()` calls for membership target checks."""
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Attribute)
        and expr.func.attr == "keys"
        and not expr.args
        and not expr.keywords
    ):
        return expr.func.value
    return expr


def _iter_membership_pairs(
    node: ast.Compare,
) -> list[tuple[ast.expr, ast.expr]]:
    """Returns (lhs, unwrapped_rhs) pairs for `in` / `not in` comparisons."""
    pairs: list[tuple[ast.expr, ast.expr]] = []
    prev = node.left
    for op, comp in zip(node.ops, node.comparators):
        if isinstance(op, (ast.In, ast.NotIn)):
            pairs.append((prev, _unwrap_keys_call(comp)))
        prev = comp
    return pairs


def _extract_raw_env_flag_keys(
    node: ast.AST,
    aliases: dict[str, str],
) -> list[str]:
    """Returns env var names if node is a raw os.environ/os.getenv flag read."""
    if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
        resolved = _resolve_dotted(node.value, aliases)
        if resolved == "os.environ":
            key = _extract_str_literal(node.slice)
            if key and ENV_FLAG_KEY_RE.match(key):
                return [key]
    elif isinstance(node, ast.Call):
        resolved = _resolve_dotted(node.func, aliases)
        if resolved in ("os.getenv", "os.environ.get"):
            key: str | None = None
            for kw in node.keywords:
                if kw.arg == "key":
                    key = _extract_str_literal(kw.value)
                    break
            if key is None and node.args:
                key = _extract_str_literal(node.args[0])
            if key and ENV_FLAG_KEY_RE.match(key):
                return [key]
    elif isinstance(node, ast.Compare):
        found: list[str] = []
        for lhs, rhs_base in _iter_membership_pairs(node):
            if _resolve_dotted(rhs_base, aliases) == "os.environ":
                key = _extract_str_literal(lhs)
                if key and ENV_FLAG_KEY_RE.match(key):
                    found.append(key)
        return found
    return []


def _extract_raw_env_flag_key(
    node: ast.AST,
    aliases: dict[str, str],
) -> str | None:
    """Returns first env var name if node is a raw os.environ/os.getenv flag read."""
    keys = _extract_raw_env_flag_keys(node, aliases)
    return keys[0] if keys else None


def _audit_ftg02_module(
    tree: ast.Module,
    rel_path: str,
    registry: ToggleRegistryIndex,
) -> list[Finding]:
    """Audits FTG02: unregistered or retired flag keys referenced in Python AST."""
    findings: list[Finding] = []
    seen_hits: set[tuple[int, str]] = set()

    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        keys: list[str] = []
        if isinstance(node, ast.Call):
            is_flag_call, extracted = _extract_flag_call_key(node)
            if is_flag_call and extracted is not None:
                keys.append(extracted)
        elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
            if _is_flag_receiver(node.value):
                extracted = _extract_str_literal(node.slice)
                if extracted is not None:
                    keys.append(extracted)
        elif isinstance(node, ast.Compare):
            for lhs, rhs_base in _iter_membership_pairs(node):
                if _is_flag_receiver(rhs_base):
                    extracted = _extract_str_literal(lhs)
                    if extracted is not None:
                        keys.append(extracted)

        for key in keys:
            lineno = getattr(node, "lineno", 1)
            end_lineno = getattr(node, "end_lineno", lineno) or lineno
            hit_sig = (lineno, key)
            if hit_sig not in seen_hits:
                if key not in registry.known_keys:
                    seen_hits.add(hit_sig)
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="FTG02",
                            wall="W1-Contract",
                            path=f"{rel_path}:{lineno}",
                            message=(
                                f"Unregistered feature flag key {key!r} is "
                                "referenced in code but absent from toggles.json."
                            ),
                            instruction=(
                                f"Register {key!r} with category, owner, expiry, "
                                "and default_value in toggles.json, or remove the stale reference."
                            ),
                            span_start=lineno,
                            span_end=end_lineno,
                        )
                    )
                elif key in registry.retired_keys:
                    seen_hits.add(hit_sig)
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="FTG02",
                            wall="W1-Contract",
                            path=f"{rel_path}:{lineno}",
                            message=(
                                f"Retired feature flag key {key!r} is still "
                                "referenced in production code."
                            ),
                            instruction=(
                                f"Remove the dead toggle point for retired flag "
                                f"{key!r} and inline the winning codepath."
                            ),
                            span_start=lineno,
                            span_end=end_lineno,
                        )
                    )

        children = list(ast.iter_child_nodes(node))
        stack.extend(reversed(children))

    return findings


def _classification_parts_for_file(
    fp: pathlib.Path,
    target_raw: pathlib.Path,
    target_resolved: pathlib.Path,
    manifest: ToggleManifest | None,
) -> tuple[str, tuple[str, ...]]:
    """Returns (posix_path_for_glob, scoped_dir_segments) for FTG03 classification."""
    fp_res = fp.resolve()
    # When a manifest sits above target (e.g. `src/ --manifest toggles.json` or
    # `src/domain/calc.py --manifest toggles.json`), anchor classification at
    # manifest.path.parent so manifest domain_paths/router_paths preserve `src/`.
    if manifest is not None:
        mroot = manifest.path.parent.resolve()
        if fp_res.is_relative_to(mroot):
            rel = fp_res.relative_to(mroot)
            return rel.as_posix(), rel.parts[:-1]

    if target_resolved.is_dir() and fp_res.is_relative_to(target_resolved):
        rel = fp_res.relative_to(target_resolved)
        return rel.as_posix(), rel.parts[:-1]

    if not target_raw.is_absolute() and len(target_raw.parts) > 1:
        cleaned_parts = tuple(
            p for p in target_raw.parts if p not in (".", "")
        )
        if cleaned_parts:
            return "/".join(cleaned_parts), cleaned_parts[:-1]

    # Absolute single-file target without manifest ancestor: walk up while parent
    # segments look like project source dirs (max 3 levels) to avoid temp-dir noise.
    parent_segs: list[str] = []
    cur = fp_res.parent
    for depth in range(3):
        name = cur.name
        if not name:
            break
        lower = name.lower()
        if depth == 0:
            if lower in ("tmp", "temp", "var", "home", "users"):
                break
            parent_segs.append(name)
        elif lower in STANDARD_PARENT_HINTS:
            parent_segs.append(name)
        else:
            break
        if cur.parent == cur:
            break
        cur = cur.parent
    parent_segs.reverse()
    posix_hint = "/".join([*parent_segs, fp_res.name]) if parent_segs else fp_res.name
    return posix_hint, tuple(parent_segs)


def _is_domain_module_for_ftg03(
    fp: pathlib.Path,
    target_raw: pathlib.Path,
    target_resolved: pathlib.Path,
    manifest: ToggleManifest | None,
) -> bool:
    """Classifies whether fp is a domain logic module subject to FTG03."""
    posix_hint, dir_segs = _classification_parts_for_file(
        fp, target_raw, target_resolved, manifest
    )
    if manifest is not None and manifest.router_paths:
        if _matches_path_rules(posix_hint, manifest.router_paths):
            return False

    # Exclude router/toggle/flag/config/wiring/composition/factory/bootstrap/cli/main
    # using token splitting so "main" never falsely matches "domain".
    stem_tokens = _split_ident_tokens(fp.stem)
    if any(tok in ROUTER_EXEMPT_TOKENS for tok in stem_tokens):
        return False
    for seg in dir_segs:
        seg_tokens = _split_ident_tokens(seg)
        if any(tok in ROUTER_EXEMPT_TOKENS for tok in seg_tokens):
            return False

    if manifest is not None and manifest.domain_paths:
        if _matches_path_rules(posix_hint, manifest.domain_paths):
            return True

    return any(seg.lower() in DEFAULT_DOMAIN_DIRS for seg in dir_segs)


def _is_flag_sdk_module(mod_name: str) -> bool:
    """Returns True if mod_name belongs to a direct feature-flag vendor SDK."""
    top = mod_name.split(".", 1)[0].lower()
    return any(top == pref or top.startswith(pref) for pref in FLAG_SDK_PREFIXES)


def _collect_func_param_names(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> set[str]:
    """Collects parameter names declared on a function/method signature."""
    params: set[str] = set()
    args = func.args
    for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs):
        params.add(arg.arg)
    if args.vararg:
        params.add(args.vararg.arg)
    if args.kwarg:
        params.add(args.kwarg.arg)
    return params


def _audit_ftg03_module(
    tree: ast.Module,
    rel_path: str,
    aliases: dict[str, str],
) -> list[Finding]:
    """Audits FTG03: raw env/SDK/global flag reads inside domain logic modules."""
    findings: list[Finding] = []
    seen_lines: set[tuple[int, str]] = set()

    def record(lineno: int, end_lineno: int, kind: str, msg: str, instr: str) -> None:
        sig = (lineno, kind)
        if sig in seen_lines:
            return
        seen_lines.add(sig)
        findings.append(
            Finding(
                severity="WARNING",
                code="FTG03",
                wall="W3-MonolithLifecycle",
                path=f"{rel_path}:{lineno}",
                message=msg,
                instruction=instr,
                span_start=lineno,
                span_end=end_lineno,
            )
        )

    def check_global_flag_receiver(
        expr: ast.expr,
        shadowed_params: frozenset[str],
    ) -> str | None:
        if isinstance(expr, ast.Name):
            if expr.id in GLOBAL_FLAG_DICT_NAMES and expr.id not in shadowed_params:
                return expr.id
        elif isinstance(expr, ast.Attribute):
            if expr.attr in GLOBAL_FLAG_DICT_NAMES:
                parts = _attr_chain(expr)
                if parts and parts[0] not in ("self", "cls") and parts[0] not in shadowed_params:
                    return ".".join(parts)
        return None

    # Iterative walk carrying shadowed function parameters and active import aliases.
    stack: list[tuple[ast.AST, frozenset[str], dict[str, str]]] = [
        (tree, frozenset(), dict(aliases))
    ]
    while stack:
        node, shadowed, cur_aliases = stack.pop()

        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_flag_sdk_module(alias.name):
                    lineno = node.lineno
                    end_lineno = node.end_lineno or lineno
                    record(
                        lineno,
                        end_lineno,
                        f"sdk:{alias.name}",
                        (
                            f"Domain module directly imports feature-flag SDK "
                            f"`{alias.name}` instead of using a Toggle Router seam."
                        ),
                        (
                            "Move feature-flag SDK imports into a dedicated Toggle "
                            "Router or factory and inject decisions or strategies."
                        ),
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.module and _is_flag_sdk_module(node.module):
                lineno = node.lineno
                end_lineno = node.end_lineno or lineno
                record(
                    lineno,
                    end_lineno,
                    f"sdk:{node.module}",
                    (
                        f"Domain module directly imports from feature-flag SDK "
                        f"`{node.module}` instead of using a Toggle Router seam."
                    ),
                    (
                        "Isolate flag SDK dependencies inside a Toggle Router "
                        "module and pass domain decisions or strategies via DI."
                    ),
                )
        else:
            env_keys = _extract_raw_env_flag_keys(node, cur_aliases)
            if env_keys:
                lineno = getattr(node, "lineno", 1)
                end_lineno = getattr(node, "end_lineno", lineno) or lineno
                for env_key in env_keys:
                    record(
                        lineno,
                        end_lineno,
                        f"env:{env_key}",
                        (
                            f"Domain module reads raw feature flag env var "
                            f"{env_key!r} directly."
                        ),
                        (
                            "Centralize environment flag reads in a Toggle Router "
                            "and inject a decision object or Strategy into domain logic."
                        ),
                    )
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
                gname = check_global_flag_receiver(node.value, shadowed)
                if gname is not None:
                    lineno = node.lineno
                    end_lineno = node.end_lineno or lineno
                    record(
                        lineno,
                        end_lineno,
                        f"global:{gname}",
                        (
                            f"Domain module directly reads module-global flag "
                            f"mapping `{gname}[...]`."
                        ),
                        (
                            "Replace direct global flag lookups with a Toggle "
                            "Router boundary or injected Strategy/decision config."
                        ),
                    )
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get"
            ):
                gname = check_global_flag_receiver(node.func.value, shadowed)
                if gname is not None:
                    lineno = node.lineno
                    end_lineno = node.end_lineno or lineno
                    record(
                        lineno,
                        end_lineno,
                        f"global:{gname}",
                        (
                            f"Domain module directly reads module-global flag "
                            f"mapping `{gname}.get(...)`."
                        ),
                        (
                            "Replace direct global flag lookups with a Toggle "
                            "Router boundary or injected Strategy/decision config."
                        ),
                    )
            elif isinstance(node, ast.Compare):
                for _lhs, rhs_base in _iter_membership_pairs(node):
                    gname = check_global_flag_receiver(rhs_base, shadowed)
                    if gname is not None:
                        lineno = node.lineno
                        end_lineno = node.end_lineno or lineno
                        record(
                            lineno,
                            end_lineno,
                            f"global:{gname}",
                            (
                                f"Domain module directly checks membership on "
                                f"module-global flag mapping `{gname}`."
                            ),
                            (
                                "Replace direct global flag lookups with a Toggle "
                                "Router boundary or injected Strategy/decision config."
                            ),
                        )

        next_shadowed = shadowed
        next_aliases = cur_aliases
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            next_shadowed = shadowed | frozenset(_collect_func_param_names(node))
            local_imp = _collect_scope_local_imports(node)
            if local_imp:
                next_aliases = {**cur_aliases, **local_imp}

        children = list(ast.iter_child_nodes(node))
        for child in reversed(children):
            stack.append((child, next_shadowed, next_aliases))

    return findings


def _iterative_ast_fingerprint(node: ast.AST) -> str:
    """Produces a deterministic structural AST fingerprint iteratively."""
    parts: list[str] = []
    stack: list[tuple[str, Any]] = [("val", node)]
    while stack:
        kind, item = stack.pop()
        if kind == "tok":
            parts.append(item)
        elif isinstance(item, ast.AST):
            parts.append(type(item).__name__)
            parts.append("(")
            stack.append(("tok", ")"))
            fields = item._fields
            for idx in range(len(fields) - 1, -1, -1):
                fname = fields[idx]
                stack.append(("val", getattr(item, fname)))
                stack.append(("tok", f"{fname}="))
                if idx > 0:
                    stack.append(("tok", ","))
        elif isinstance(item, list):
            parts.append("[")
            stack.append(("tok", "]"))
            for idx in range(len(item) - 1, -1, -1):
                stack.append(("val", item[idx]))
                if idx > 0:
                    stack.append(("tok", ","))
        else:
            parts.append(repr(item))
    return "".join(parts)


def _extract_flag_reads_in_expr(
    expr: ast.expr,
    flag_locals: dict[str, frozenset[str]],
    aliases: dict[str, str],
) -> set[str]:
    """Extracts canonical IDs for distinct feature-flag reads in an expression."""
    reads: set[str] = set()
    stack: list[ast.AST] = [expr]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Call):
            env_key = _extract_raw_env_flag_key(node, aliases)
            if env_key is not None:
                reads.add(f"env:{env_key.lower()}")
                continue
            is_flag_call, extracted = _extract_flag_call_key(node)
            if is_flag_call:
                if extracted is not None:
                    reads.add(f"flag:{extracted}")
                else:
                    reads.add(f"call:{_iterative_ast_fingerprint(node)}")
                continue
        elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
            env_key = _extract_raw_env_flag_key(node, aliases)
            if env_key is not None:
                reads.add(f"env:{env_key.lower()}")
                continue
            if _is_flag_receiver(node.value):
                extracted = _extract_str_literal(node.slice)
                if extracted is not None:
                    reads.add(f"flag:{extracted}")
                else:
                    reads.add(f"sub:{_iterative_ast_fingerprint(node)}")
                continue
        elif isinstance(node, ast.Compare):
            # Recognize `"FEATURE_*" in os.environ` and `"k" in flags` while
            # avoiding double-counting uppercase receivers (e.g. FEATURE_FLAGS)
            # as a second `ident:` read.
            operands = [node.left, *node.comparators]
            consumed_idx: set[int] = set()
            for idx, (op, comp) in enumerate(zip(node.ops, node.comparators)):
                if not isinstance(op, (ast.In, ast.NotIn)):
                    continue
                lhs = operands[idx]
                rhs_base = _unwrap_keys_call(comp)
                if _resolve_dotted(rhs_base, aliases) == "os.environ":
                    env_key = _extract_str_literal(lhs)
                    if env_key and ENV_FLAG_KEY_RE.match(env_key):
                        reads.add(f"env:{env_key.lower()}")
                        consumed_idx.add(idx)
                        consumed_idx.add(idx + 1)
                elif _is_flag_receiver(rhs_base):
                    extracted = _extract_str_literal(lhs)
                    if extracted is not None:
                        reads.add(f"flag:{extracted}")
                    else:
                        reads.add(
                            "in:"
                            f"{_iterative_ast_fingerprint(lhs)}:"
                            f"{_iterative_ast_fingerprint(rhs_base)}"
                        )
                    consumed_idx.add(idx)
                    consumed_idx.add(idx + 1)
            for idx in range(len(operands) - 1, -1, -1):
                if idx not in consumed_idx:
                    stack.append(operands[idx])
            continue
        elif isinstance(node, ast.Name):
            if node.id in flag_locals:
                reads.update(flag_locals[node.id])
                continue
            if FLAG_IDENT_RE.match(node.id):
                reads.add(f"ident:{node.id.lower()}")
                continue
        elif isinstance(node, ast.Attribute):
            if FLAG_IDENT_RE.match(node.attr):
                reads.add(f"ident:{node.attr.lower()}")
                continue

        children = list(ast.iter_child_nodes(node))
        stack.extend(reversed(children))

    return reads


def _is_elif_node(node: ast.If, source_lines: Sequence[str]) -> bool:
    """Returns True if an ast.If in orelse corresponds to `elif`, not `else: if`."""
    idx = node.lineno - 1
    if 0 <= idx < len(source_lines):
        return bool(ELIF_LINE_RE.match(source_lines[idx]))
    return False


def _clear_target_flag_locals(
    target: ast.expr,
    flag_locals: dict[str, frozenset[str]],
) -> None:
    """Clears any tracked flag bindings for bare names bound by target."""
    stack: list[ast.expr] = [target]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            flag_locals.pop(cur.id, None)
        elif isinstance(cur, (ast.Tuple, ast.List)):
            stack.extend(reversed(cur.elts))
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)


def _bind_assign_target_flags(
    target: ast.expr,
    value: ast.expr,
    prev_locals: dict[str, frozenset[str]],
    flag_locals: dict[str, frozenset[str]],
    aliases: dict[str, str],
) -> None:
    """Binds RHS flag reads onto scalar or unpacked Tuple/List targets iteratively."""
    work: list[tuple[ast.expr, ast.expr]] = [(target, value)]
    while work:
        cur_t, cur_v = work.pop()
        if isinstance(cur_t, ast.Name):
            reads = _extract_flag_reads_in_expr(cur_v, prev_locals, aliases)
            if reads:
                flag_locals[cur_t.id] = frozenset(reads)
            else:
                flag_locals.pop(cur_t.id, None)
            continue

        if isinstance(cur_t, (ast.Tuple, ast.List)) and isinstance(
            cur_v, (ast.Tuple, ast.List)
        ):
            if any(isinstance(v, ast.Starred) for v in cur_v.elts):
                _clear_target_flag_locals(cur_t, flag_locals)
                continue
            star_indices = [
                i for i, t in enumerate(cur_t.elts) if isinstance(t, ast.Starred)
            ]
            if not star_indices:
                if len(cur_t.elts) == len(cur_v.elts):
                    for t_elt, v_elt in reversed(
                        list(zip(cur_t.elts, cur_v.elts))
                    ):
                        work.append((t_elt, v_elt))
                    continue
            elif (
                len(star_indices) == 1
                and len(cur_v.elts) >= len(cur_t.elts) - 1
            ):
                star_idx = star_indices[0]
                suffix_len = len(cur_t.elts) - star_idx - 1
                mid_end = len(cur_v.elts) - suffix_len
                star_target = cur_t.elts[star_idx]
                assert isinstance(star_target, ast.Starred)
                if isinstance(star_target.value, ast.Name):
                    mid_reads: set[str] = set()
                    for v_elt in cur_v.elts[star_idx:mid_end]:
                        mid_reads.update(
                            _extract_flag_reads_in_expr(
                                v_elt, prev_locals, aliases
                            )
                        )
                    if mid_reads:
                        flag_locals[star_target.value.id] = frozenset(mid_reads)
                    else:
                        flag_locals.pop(star_target.value.id, None)
                else:
                    _clear_target_flag_locals(star_target, flag_locals)
                for offset in range(suffix_len - 1, -1, -1):
                    work.append((
                        cur_t.elts[star_idx + 1 + offset],
                        cur_v.elts[mid_end + offset],
                    ))
                for i in range(star_idx - 1, -1, -1):
                    work.append((cur_t.elts[i], cur_v.elts[i]))
                continue

        _clear_target_flag_locals(cur_t, flag_locals)


def _audit_ftg04_block(
    stmts: Sequence[ast.stmt],
    source_lines: Sequence[str],
    aliases: dict[str, str],
    rel_path: str,
    flag_depth: int,
    flag_locals: dict[str, frozenset[str]],
    findings: list[Finding],
) -> None:
    """Iteratively walks statement blocks tracking flag locals and nested flag ifs."""
    # Explicit stack frame: (stmts, next_idx, cur_aliases, cur_depth, cur_locals)
    stack: list[
        tuple[
            Sequence[ast.stmt],
            int,
            dict[str, str],
            int,
            dict[str, frozenset[str]],
        ]
    ] = [(stmts, 0, aliases, flag_depth, flag_locals)]

    while stack:
        cur_stmts, idx, cur_aliases, cur_depth, cur_locals = stack.pop()
        while idx < len(cur_stmts):
            stmt = cur_stmts[idx]
            idx += 1

            if isinstance(
                stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                # Reset flag nesting depth and local flag bindings on nested scopes.
                scope_aliases = cur_aliases
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    local_imp = _collect_scope_local_imports(stmt)
                    if local_imp:
                        scope_aliases = {**cur_aliases, **local_imp}
                if idx < len(cur_stmts):
                    stack.append(
                        (cur_stmts, idx, cur_aliases, cur_depth, cur_locals)
                    )
                stack.append((stmt.body, 0, scope_aliases, 0, {}))
                break

            if isinstance(stmt, ast.Assign):
                prev_locals = dict(cur_locals)
                for target in stmt.targets:
                    _bind_assign_target_flags(
                        target, stmt.value, prev_locals, cur_locals, cur_aliases
                    )
                continue

            if isinstance(stmt, ast.AnnAssign):
                if stmt.value is not None:
                    prev_locals = dict(cur_locals)
                    _bind_assign_target_flags(
                        stmt.target,
                        stmt.value,
                        prev_locals,
                        cur_locals,
                        cur_aliases,
                    )
                continue

            if isinstance(stmt, ast.If):
                reads = _extract_flag_reads_in_expr(
                    stmt.test, cur_locals, cur_aliases
                )
                lineno = stmt.lineno
                end_lineno = stmt.end_lineno or lineno

                if len(reads) >= 3:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="FTG04",
                            wall="W3-MonolithLifecycle",
                            path=f"{rel_path}:{lineno}",
                            message=(
                                f"Conditional combines {len(reads)} distinct "
                                "feature flags in one `if` test, inflating the "
                                "test matrix."
                            ),
                            instruction=(
                                "Collapse multi-flag logic into a single "
                                "domain-semantic Toggle Router decision method "
                                "or Strategy selection."
                            ),
                            span_start=lineno,
                            span_end=end_lineno,
                        )
                    )
                elif reads and cur_depth >= 1:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="FTG04",
                            wall="W3-MonolithLifecycle",
                            path=f"{rel_path}:{lineno}",
                            message=(
                                "Nested feature-flag conditional (depth >= 2) "
                                "creates combinatorial toggle coupling."
                            ),
                            instruction=(
                                "Flatten nested flag branches using a Toggle "
                                "Router decision method or Strategy/factory "
                                "composition seam."
                            ),
                            span_start=lineno,
                            span_end=end_lineno,
                        )
                    )

                next_depth = cur_depth + 1 if reads else cur_depth
                if idx < len(cur_stmts):
                    stack.append(
                        (cur_stmts, idx, cur_aliases, cur_depth, cur_locals)
                    )
                if stmt.orelse:
                    if (
                        len(stmt.orelse) == 1
                        and isinstance(stmt.orelse[0], ast.If)
                        and _is_elif_node(stmt.orelse[0], source_lines)
                    ):
                        # Exempt elif chains as mutually exclusive sibling branches.
                        stack.append((
                            stmt.orelse,
                            0,
                            cur_aliases,
                            cur_depth,
                            dict(cur_locals),
                        ))
                    else:
                        # Explicit else: block inherits outer flag depth.
                        stack.append((
                            stmt.orelse,
                            0,
                            cur_aliases,
                            next_depth,
                            dict(cur_locals),
                        ))
                stack.append((
                    stmt.body,
                    0,
                    cur_aliases,
                    next_depth,
                    dict(cur_locals),
                ))
                break

            # Preserve flag_depth across control-flow wrappers.
            child_blocks: list[Sequence[ast.stmt]] = []
            if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                child_blocks.append(stmt.body)
                if stmt.orelse:
                    child_blocks.append(stmt.orelse)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                child_blocks.append(stmt.body)
            elif isinstance(stmt, ast.Try) or (
                hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar)
            ):
                child_blocks.append(stmt.body)
                for handler in stmt.handlers:
                    child_blocks.append(handler.body)
                if stmt.orelse:
                    child_blocks.append(stmt.orelse)
                if stmt.finalbody:
                    child_blocks.append(stmt.finalbody)
            elif hasattr(ast, "Match") and isinstance(stmt, ast.Match):
                for case in stmt.cases:
                    child_blocks.append(case.body)

            if child_blocks:
                if idx < len(cur_stmts):
                    stack.append(
                        (cur_stmts, idx, cur_aliases, cur_depth, cur_locals)
                    )
                for blk in reversed(child_blocks):
                    stack.append((
                        blk,
                        0,
                        cur_aliases,
                        cur_depth,
                        dict(cur_locals),
                    ))
                break


def _audit_ftg04_module(
    tree: ast.Module,
    source_lines: Sequence[str],
    rel_path: str,
    aliases: dict[str, str],
) -> list[Finding]:
    """Audits FTG04: combinatorial nested or >=3-flag conditionals."""
    findings: list[Finding] = []
    _audit_ftg04_block(
        tree.body,
        source_lines,
        aliases,
        rel_path,
        flag_depth=0,
        flag_locals={},
        findings=findings,
    )
    return findings


def _verify_dual_state_test_ref(
    raw_ref: str,
    repo_root: pathlib.Path,
    ast_cache: dict[pathlib.Path, ast.Module],
) -> str | None:
    """Validates `file.py`, `file.py::func`, or `file.py::Class::method` ref.

    Returns None when valid, or an error description string on failure.
    """
    parts = raw_ref.split("::")
    if len(parts) > 3 or any(not p.strip() for p in parts):
        return f"malformed test reference {raw_ref!r}"

    file_part = parts[0].strip()
    resolved, err = _resolve_in_repo_path(file_part, repo_root)
    if err is not None or resolved is None:
        return err or f"invalid test path {file_part!r}"
    if resolved.suffix != ".py":
        return f"test reference {file_part!r} must point to a Python (.py) file"

    if resolved not in ast_cache:
        tree, _ = _parse_python_file(resolved, file_part)
        ast_cache[resolved] = tree
    tree = ast_cache[resolved]

    if len(parts) == 1:
        return None

    if len(parts) == 2:
        sym = parts[1].strip()
        for node in tree.body:
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == sym
            ):
                return None
        return f"test function {sym!r} not found in {file_part!r}"

    cls_name = parts[1].strip()
    meth_name = parts[2].strip()
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == cls_name:
            for item in node.body:
                if (
                    isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and item.name == meth_name
                ):
                    return None
            return f"method {meth_name!r} not found on class {cls_name!r} in {file_part!r}"
    return f"class {cls_name!r} not found in {file_part!r}"


def _extract_const_str_or_ref(
    node: ast.expr | None,
    const_strs: dict[str, str],
) -> str | None:
    """Extracts a literal string or 1-hop constant string identifier."""
    lit = _extract_str_literal(node)
    if lit is not None:
        return lit
    if isinstance(node, ast.Name) and node.id in const_strs:
        return const_strs[node.id]
    return None


def _extract_bool_states(
    node: ast.expr | None,
    dual_bool_vars: frozenset[str],
) -> set[bool]:
    """Returns {True}, {False}, {True, False}, or empty set iteratively."""
    flip = False
    cur = node
    while isinstance(cur, ast.UnaryOp) and isinstance(cur.op, ast.Not):
        flip = not flip
        cur = cur.operand
    if cur is None:
        return set()
    base: set[bool] = set()
    if isinstance(cur, ast.Constant) and isinstance(cur.value, bool):
        base = {cur.value}
    elif isinstance(cur, ast.Name) and cur.id in dual_bool_vars:
        base = {True, False}
    return {(not v) if flip else v for v in base}


def _container_has_both_bools(node: ast.expr) -> bool:
    """Returns True if node is a literal tuple/list/set containing True and False."""
    if not isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return False
    seen: set[bool] = set()
    for elt in node.elts:
        if isinstance(elt, ast.Constant) and isinstance(elt.value, bool):
            seen.add(elt.value)
    return True in seen and False in seen


def _collect_const_bindings(
    stmts: Sequence[ast.stmt],
    base_strs: dict[str, str],
    base_seqs: dict[str, ast.expr],
) -> tuple[dict[str, str], dict[str, ast.expr]]:
    """Collects 1-hop constant string and sequence literal bindings in a block."""
    cstrs = dict(base_strs)
    cseqs = dict(base_seqs)
    for stmt in stmts:
        targets: list[ast.expr] = []
        val: ast.expr | None = None
        if isinstance(stmt, ast.Assign):
            targets = list(stmt.targets)
            val = stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets = [stmt.target]
            val = stmt.value
        if val is None:
            continue
        lit = _extract_str_literal(val)
        if lit is not None:
            for tgt in targets:
                if isinstance(tgt, ast.Name):
                    cstrs[tgt.id] = lit
                    cseqs.pop(tgt.id, None)
        elif isinstance(val, (ast.List, ast.Tuple, ast.Set)):
            for tgt in targets:
                if isinstance(tgt, ast.Name):
                    cseqs[tgt.id] = val
                    cstrs.pop(tgt.id, None)
    return cstrs, cseqs


def _resolve_seq_node(
    node: ast.expr,
    const_seqs: dict[str, ast.expr],
) -> ast.expr:
    """Resolves a 1-hop sequence variable (or self.ATTR) to its literal AST node."""
    if isinstance(node, ast.Name) and node.id in const_seqs:
        return const_seqs[node.id]
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id in ("self", "cls")
        and node.attr in const_seqs
    ):
        return const_seqs[node.attr]
    return node


def _extract_parametrize_info(
    decorators: Sequence[ast.expr],
    const_strs: dict[str, str],
    const_seqs: dict[str, ast.expr],
) -> tuple[set[str], dict[str, set[bool]]]:
    """Extracts dual-bool parameter names and direct (key, bool) table pairs."""
    dual_vars: set[str] = set()
    direct_pairs: dict[str, set[bool]] = {}

    for dec in decorators:
        if not isinstance(dec, ast.Call):
            continue
        func_name: str | None = None
        if isinstance(dec.func, ast.Name):
            func_name = dec.func.id
        elif isinstance(dec.func, ast.Attribute):
            func_name = dec.func.attr
        if func_name != "parametrize":
            continue
        if len(dec.args) < 2:
            continue

        # Parse parameter names from arg 0 (str or tuple/list of str).
        argnames_node = dec.args[0]
        argnames: list[str] = []
        if isinstance(argnames_node, ast.Constant) and isinstance(
            argnames_node.value, str
        ):
            argnames = [
                n.strip() for n in argnames_node.value.split(",") if n.strip()
            ]
        elif isinstance(argnames_node, (ast.Tuple, ast.List)):
            for elt in argnames_node.elts:
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                    argnames.append(elt.value.strip())

        argvalues = _resolve_seq_node(dec.args[1], const_seqs)
        if len(argnames) == 1:
            if _container_has_both_bools(argvalues):
                dual_vars.add(argnames[0])
            continue

        if not isinstance(argvalues, (ast.List, ast.Tuple)):
            continue

        # Multi-column parametrize table: track bool columns and (key, bool) rows.
        col_bools: list[set[bool]] = [set() for _ in argnames]
        for row in argvalues.elts:
            if not isinstance(row, (ast.Tuple, ast.List)):
                continue
            row_strs: list[str] = []
            row_bools: list[bool] = []
            for idx, cell in enumerate(row.elts):
                if idx < len(col_bools) and isinstance(
                    cell, ast.Constant
                ) and isinstance(cell.value, bool):
                    col_bools[idx].add(cell.value)
                    row_bools.append(cell.value)
                else:
                    sval = _extract_const_str_or_ref(cell, const_strs)
                    if sval is not None:
                        row_strs.append(sval)
            for s in row_strs:
                for b in row_bools:
                    direct_pairs.setdefault(s, set()).add(b)

        for name, bset in zip(argnames, col_bools):
            if True in bset and False in bset:
                dual_vars.add(name)

    return dual_vars, direct_pairs


def _collect_node_str_and_name_refs(
    node: ast.AST,
    const_strs: dict[str, str],
) -> tuple[set[str], set[str]]:
    """Collects literal/const string values and ast.Name ids inside node."""
    strs: set[str] = set()
    names: set[str] = set()
    stack: list[ast.AST] = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            strs.add(cur.value)
        elif isinstance(cur, ast.Name):
            names.add(cur.id)
            if cur.id in const_strs:
                strs.add(const_strs[cur.id])
        stack.extend(ast.iter_child_nodes(cur))
    return strs, names


def _extract_for_table_context(
    target: ast.expr,
    iter_expr: ast.expr,
    const_strs: dict[str, str],
    const_seqs: dict[str, ast.expr],
) -> tuple[set[str], tuple[dict[str, str | bool], ...]]:
    """Extracts dual-bool loop vars and per-row table bindings from ast.For."""
    # Unwrap `enumerate(cases)` when paired with `(idx, row_target)`.
    eff_target = target
    eff_iter = iter_expr
    if (
        isinstance(iter_expr, ast.Call)
        and isinstance(iter_expr.func, ast.Name)
        and iter_expr.func.id == "enumerate"
        and iter_expr.args
        and isinstance(target, (ast.Tuple, ast.List))
        and len(target.elts) == 2
    ):
        eff_target = target.elts[1]
        eff_iter = iter_expr.args[0]

    seq_node = _resolve_seq_node(eff_iter, const_seqs)
    if isinstance(eff_target, ast.Name):
        if _container_has_both_bools(seq_node):
            return {eff_target.id}, ()
        return set(), ()

    if not isinstance(eff_target, (ast.Tuple, ast.List)):
        return set(), ()
    if not isinstance(seq_node, (ast.List, ast.Tuple)):
        return set(), ()

    target_names: list[str | None] = [
        elt.id if isinstance(elt, ast.Name) else None for elt in eff_target.elts
    ]
    col_bools: dict[str, set[bool]] = {}
    rows: list[dict[str, str | bool]] = []
    for row in seq_node.elts:
        resolved_row = _resolve_seq_node(row, const_seqs)
        if not isinstance(resolved_row, (ast.Tuple, ast.List)):
            continue
        row_map: dict[str, str | bool] = {}
        for tname, cell in zip(target_names, resolved_row.elts):
            if tname is None:
                continue
            if isinstance(cell, ast.Constant) and isinstance(cell.value, bool):
                col_bools.setdefault(tname, set()).add(cell.value)
                row_map[tname] = cell.value
            else:
                sval = _extract_const_str_or_ref(cell, const_strs)
                if sval is not None:
                    row_map[tname] = sval
        if row_map:
            rows.append(row_map)

    dual_vars = {
        tname
        for tname, bset in col_bools.items()
        if True in bset and False in bset
    }
    return dual_vars, tuple(rows)


def _eval_row_bool(
    node: ast.expr | None,
    row: dict[str, str | bool],
) -> bool | None:
    """Evaluates a boolean literal or row-bound variable iteratively."""
    flip = False
    cur = node
    while isinstance(cur, ast.UnaryOp) and isinstance(cur.op, ast.Not):
        flip = not flip
        cur = cur.operand
    if cur is None:
        return None
    val: bool | None = None
    if isinstance(cur, ast.Constant) and isinstance(cur.value, bool):
        val = cur.value
    elif isinstance(cur, ast.Name):
        raw_val = row.get(cur.id)
        if isinstance(raw_val, bool):
            val = raw_val
    if val is None:
        return None
    return (not val) if flip else val


def _collect_dual_state_coverage_from_tree(
    tree: ast.Module,
    coverage: dict[str, set[bool]],
) -> None:
    """Extracts direct (toggle_key -> {True/False}) pairings from a test AST."""
    module_const_strs, module_const_seqs = _collect_const_bindings(
        tree.body, {}, {}
    )

    def add_states(key: str, states: set[bool]) -> None:
        if states:
            coverage.setdefault(key, set()).update(states)

    def pair_key_and_val(
        k_node: ast.expr | None,
        v_node: ast.expr | None,
        cstrs: dict[str, str],
        dvars: frozenset[str],
        trows: tuple[dict[str, str | bool], ...],
    ) -> None:
        k_val = _extract_const_str_or_ref(k_node, cstrs)
        if k_val is not None:
            add_states(k_val, _extract_bool_states(v_node, dvars))
            return
        if isinstance(k_node, ast.Name) and trows:
            for row in trows:
                rk = row.get(k_node.id)
                if not isinstance(rk, str):
                    continue
                rb = _eval_row_bool(v_node, row)
                if rb is not None:
                    add_states(rk, {rb})
                else:
                    add_states(rk, _extract_bool_states(v_node, dvars))

    def scan_expr_and_stmts(
        node: ast.AST,
        const_strs: dict[str, str],
        const_seqs: dict[str, ast.expr],
        dual_bool_vars: frozenset[str],
        table_rows: tuple[dict[str, str | bool], ...],
    ) -> None:
        stack: list[
            tuple[
                ast.AST,
                dict[str, str],
                dict[str, ast.expr],
                frozenset[str],
                tuple[dict[str, str | bool], ...],
            ]
        ] = [(node, const_strs, const_seqs, dual_bool_vars, table_rows)]
        while stack:
            cur, cstrs, cseqs, dvars, trows = stack.pop()

            if isinstance(cur, ast.ClassDef):
                cls_cstrs, cls_cseqs = _collect_const_bindings(
                    cur.body, cstrs, cseqs
                )
                for child in reversed(cur.body):
                    stack.append((child, cls_cstrs, cls_cseqs, dvars, trows))
                continue

            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_cstrs, fn_cseqs = _collect_const_bindings(
                    cur.body, cstrs, cseqs
                )
                p_dual, p_pairs = _extract_parametrize_info(
                    cur.decorator_list, fn_cstrs, fn_cseqs
                )
                for k, bset in p_pairs.items():
                    add_states(k, bset)
                next_dvars = dvars | frozenset(p_dual)
                for child in reversed(cur.body):
                    stack.append((child, fn_cstrs, fn_cseqs, next_dvars, trows))
                continue

            if isinstance(cur, ast.For):
                for_dual, for_rows = _extract_for_table_context(
                    cur.target, cur.iter, cstrs, cseqs
                )
                next_dvars = dvars | frozenset(for_dual)
                next_trows = for_rows if for_rows else trows
                for child in reversed(cur.orelse):
                    stack.append((child, cstrs, cseqs, dvars, trows))
                for child in reversed(cur.body):
                    stack.append((child, cstrs, cseqs, next_dvars, next_trows))
                continue

            if (
                isinstance(cur, ast.If)
                and isinstance(cur.test, ast.Name)
                and cur.test.id in dvars
                and cur.body
                and cur.orelse
            ):
                body_strs, body_names = _collect_node_str_and_name_refs(
                    ast.Module(body=cur.body, type_ignores=[]), cstrs
                )
                else_strs, else_names = _collect_node_str_and_name_refs(
                    ast.Module(body=cur.orelse, type_ignores=[]), cstrs
                )
                for shared_key in body_strs & else_strs:
                    add_states(shared_key, {True, False})
                if trows:
                    for shared_var in body_names & else_names:
                        for row in trows:
                            rk = row.get(shared_var)
                            rb = row.get(cur.test.id)
                            if isinstance(rk, str) and isinstance(rb, bool):
                                add_states(rk, {rb})

            if isinstance(cur, ast.Dict):
                for k_node, v_node in zip(cur.keys, cur.values):
                    pair_key_and_val(k_node, v_node, cstrs, dvars, trows)
            elif isinstance(cur, ast.Assign):
                for tgt in cur.targets:
                    if isinstance(tgt, ast.Subscript):
                        pair_key_and_val(tgt.slice, cur.value, cstrs, dvars, trows)
            elif isinstance(cur, ast.Call):
                arg_nodes: list[ast.expr] = [
                    *cur.args,
                    *(kw.value for kw in cur.keywords),
                ]
                call_strs: set[str] = set()
                call_states: set[bool] = set()
                call_name_nodes: list[ast.Name] = []
                for arg in arg_nodes:
                    sval = _extract_const_str_or_ref(arg, cstrs)
                    if sval is not None:
                        call_strs.add(sval)
                    call_states.update(_extract_bool_states(arg, dvars))
                    if isinstance(arg, ast.Name):
                        call_name_nodes.append(arg)
                if call_strs and call_states:
                    for s in call_strs:
                        add_states(s, call_states)
                if trows and call_name_nodes:
                    for k_node in call_name_nodes:
                        for v_node in arg_nodes:
                            if v_node is not k_node:
                                pair_key_and_val(
                                    k_node, v_node, cstrs, dvars, trows
                                )
            elif isinstance(cur, ast.Compare) and len(cur.comparators) == 1:
                if isinstance(cur.ops[0], (ast.Is, ast.Eq)):
                    left_states = _extract_bool_states(cur.left, dvars)
                    right_states = _extract_bool_states(cur.comparators[0], dvars)
                    if isinstance(cur.left, ast.Call):
                        cstrs_l, cnames_l = _collect_node_str_and_name_refs(
                            cur.left, cstrs
                        )
                        if right_states:
                            for s in cstrs_l:
                                add_states(s, right_states)
                        if trows:
                            for cname in cnames_l:
                                for row in trows:
                                    rk = row.get(cname)
                                    rb = _eval_row_bool(cur.comparators[0], row)
                                    if isinstance(rk, str) and rb is not None:
                                        add_states(rk, {rb})
                    elif isinstance(cur.comparators[0], ast.Call):
                        cstrs_r, cnames_r = _collect_node_str_and_name_refs(
                            cur.comparators[0], cstrs
                        )
                        if left_states:
                            for s in cstrs_r:
                                add_states(s, left_states)
                        if trows:
                            for cname in cnames_r:
                                for row in trows:
                                    rk = row.get(cname)
                                    rb = _eval_row_bool(cur.left, row)
                                    if isinstance(rk, str) and rb is not None:
                                        add_states(rk, {rb})

            children = list(ast.iter_child_nodes(cur))
            for child in reversed(children):
                stack.append((child, cstrs, cseqs, dvars, trows))

    scan_expr_and_stmts(
        tree, module_const_strs, module_const_seqs, frozenset(), ()
    )


def _discover_test_files(
    target: pathlib.Path,
    tests_dir: pathlib.Path | None,
) -> list[pathlib.Path]:
    """Discovers test Python files from --tests or <path>/tests + test_*.py."""
    if tests_dir is not None:
        return [
            fp
            for fp in _discover_py_files(tests_dir)
            if fp.name != "__init__.py"
        ]

    if target.is_file():
        return [target] if _is_test_py_file(target) else []

    found: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    for fp in _discover_py_files(target):
        if _is_test_py_file(fp, target):
            if fp not in seen:
                seen.add(fp)
                found.append(fp)
    return found


def _audit_ftg05_manifest(
    manifest: ToggleManifest,
    repo_root: pathlib.Path,
    test_files: Sequence[pathlib.Path],
    target: pathlib.Path,
    tests_dir: pathlib.Path | None,
) -> list[Finding]:
    """Audits FTG05: active release/experiment toggles require dual-state tests."""
    findings: list[Finding] = []
    mpath = manifest.display_path
    ast_cache: dict[pathlib.Path, ast.Module] = {}
    fallback_coverage: dict[str, set[bool]] | None = None

    def get_fallback_coverage() -> dict[str, set[bool]]:
        nonlocal fallback_coverage
        if fallback_coverage is not None:
            return fallback_coverage
        cov: dict[str, set[bool]] = {}
        sec = (tests_dir,) if tests_dir is not None else ()
        for tfp in test_files:
            if tfp not in ast_cache:
                rel = _display_path_for(tfp, target, sec)
                tree, _ = _parse_python_file(tfp, rel)
                ast_cache[tfp] = tree
            _collect_dual_state_coverage_from_tree(ast_cache[tfp], cov)
        fallback_coverage = cov
        return cov

    for entry in manifest.toggles:
        raw_key = entry.get("key")
        if not isinstance(raw_key, str) or not raw_key.strip():
            continue
        key = raw_key.strip()
        category = entry.get("category")
        status = entry.get("status", "active")
        if category not in TRANSIENT_CATEGORIES or status != "active":
            continue

        if "dual_state_tests" in entry and entry["dual_state_tests"] is not None:
            raw_refs = entry["dual_state_tests"]
            if not isinstance(raw_refs, list) or not all(
                isinstance(r, str) and r.strip() for r in raw_refs
            ):
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="FTG05",
                        wall="W5-AgentHarness",
                        path=mpath,
                        message=(
                            f"Active {category} toggle {key!r} has malformed "
                            "`dual_state_tests` (expected list of non-empty test refs)."
                        ),
                        instruction=(
                            "Set `dual_state_tests` to repo-relative test references "
                            "(`file.py`, `file.py::test_fn`, or `file.py::Class::method`)."
                        ),
                    )
                )
                continue
            if raw_refs:
                errors: list[str] = []
                for ref in raw_refs:
                    err = _verify_dual_state_test_ref(
                        ref.strip(), repo_root, ast_cache
                    )
                    if err is not None:
                        errors.append(f"{ref!r}: {err}")
                if errors:
                    findings.append(
                        Finding(
                            severity="WARNING",
                            code="FTG05",
                            wall="W5-AgentHarness",
                            path=mpath,
                            message=(
                                f"Active {category} toggle {key!r} has invalid "
                                f"`dual_state_tests` entries ({'; '.join(errors)})."
                            ),
                            instruction=(
                                "Point every `dual_state_tests` entry to an existing "
                                "in-repo test file/function/method covering ON and OFF states."
                            ),
                        )
                    )
                continue

        # Fallback: require direct pairing of key with BOTH True and False in tests.
        cov = get_fallback_coverage()
        states = cov.get(key, set())
        if not (True in states and False in states):
            missing = [
                lbl
                for val, lbl in ((True, "True/ON"), (False, "False/OFF"))
                if val not in states
            ]
            findings.append(
                Finding(
                    severity="WARNING",
                    code="FTG05",
                    wall="W5-AgentHarness",
                    path=mpath,
                    message=(
                        f"Active {category} toggle {key!r} lacks dual-state "
                        f"(ON + OFF) test coverage (missing: {', '.join(missing)})."
                    ),
                    instruction=(
                        f"Add tests exercising {key!r} with both True and False "
                        "states or declare verified `dual_state_tests` entries."
                    ),
                )
            )

    return findings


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
            "Read-only AST and manifest gate for feature toggle lifecycle "
            "(FTG01-FTG06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Repository root, source directory, or Python file to audit.",
    )
    parser.add_argument(
        "--manifest",
        help=(
            "Optional path to toggles.json (auto-discovered at "
            "<path>/toggles.json when omitted)."
        ),
    )
    parser.add_argument(
        "--today",
        help=(
            "Deterministic reference date in strict YYYY-MM-DD format for "
            "FTG01 expiry checks (default: today)."
        ),
    )
    parser.add_argument(
        "--tests",
        "--tests-dir",
        dest="tests",
        metavar="DIR",
        help=(
            "Optional test directory for FTG05 dual-state verification "
            "(auto-discovers <path>/tests and test_*.py/*_test.py when omitted)."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope AST rules (FTG02-FTG04) to changed files/lines while "
            "keeping manifest rules (FTG01, FTG05, FTG06) active."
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
        help="Promote WARNING findings (FTG03, FTG05) to ERROR.",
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
    """Resolves a relative CLI path preferring audited/manifest roots over CWD."""
    cand = pathlib.Path(raw_arg)
    if not cand.is_absolute():
        for root in candidate_roots:
            if not root.is_dir():
                continue
            alt = root / cand
            if alt.exists() or alt.is_symlink():
                return alt
    return cand


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits feature-toggle manifests and Python modules against FTG01-FTG06.

    Args:
        args: The parsed command-line options namespace specifying the target
            path, optional manifest and test paths, reference date, diff scope,
            and strictness flags.

    Returns:
        A tuple of `(exit_code, report)` where `exit_code` is 0 when no errors
        are found or 1 otherwise, and `report` is the structured audit summary
        dictionary.

    Raises:
        FatalCliError: If the target path, manifest, test directory, reference
            date, git diff state, or Python source file is missing, unreadable,
            or invalid.
        RecursionError: If a Python source file exceeds the AST parser nesting
            limit.
    """
    if args.today is not None:
        today = _parse_strict_iso_date(args.today)
        if today is None:
            raise FatalCliError(
                "INVALID_DATE",
                f"Invalid `--today` date {args.today!r}; expected strict YYYY-MM-DD.",
                "Pass a valid calendar date formatted strictly as YYYY-MM-DD to --today.",
            )
    else:
        today = datetime.date.today()

    target_raw = pathlib.Path(args.path)
    if not target_raw.exists():
        raise FatalCliError(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Pass an existing repository root, directory, or source file.",
        )
    target = target_raw.resolve()
    if not (target.is_dir() or target.is_file()):
        raise FatalCliError(
            "INVALID_PATH",
            f"Target path is neither a regular file nor a directory: {args.path}",
            "Pass a regular file or directory path to check_feature_toggles.",
        )

    audited_root = target if target.is_dir() else target.parent

    # Resolve explicit or auto-discovered toggles.json manifest.
    manifest: ToggleManifest | None = None
    if args.manifest is not None:
        manifest_cand = _resolve_cli_secondary_path(
            args.manifest, (audited_root,)
        )
        manifest_res = _check_symlink_escape(
            manifest_cand, audited_root, "--manifest"
        )
        manifest_disp = _display_path_for(manifest_res, target)
        manifest = _load_manifest(manifest_res, manifest_disp)
    elif target.is_file() and target.suffix == ".json":
        manifest = _load_manifest(target, target.name)
    elif target.is_dir():
        auto_manifest = target / DEFAULT_MANIFEST_NAME
        if auto_manifest.exists() or auto_manifest.is_symlink():
            manifest_res = _check_symlink_escape(
                auto_manifest, audited_root, DEFAULT_MANIFEST_NAME
            )
            manifest = _load_manifest(manifest_res, DEFAULT_MANIFEST_NAME)

    # Anchor repo_root at manifest.path.parent whenever auditing a subdirectory
    # or single file inside the manifest's root (preserving symlink confinement).
    repo_root_for_tests = audited_root
    if manifest is not None:
        manifest_root = manifest.path.parent.resolve()
        if target.is_file() or audited_root.is_relative_to(manifest_root):
            repo_root_for_tests = manifest_root

    # Resolve optional --tests directory.
    tests_dir: pathlib.Path | None = None
    if args.tests is not None:
        search_roots = (
            (audited_root, repo_root_for_tests)
            if repo_root_for_tests != audited_root
            else (audited_root,)
        )
        tests_cand = _resolve_cli_secondary_path(args.tests, search_roots)
        tests_res = _check_symlink_escape(
            tests_cand, repo_root_for_tests, "--tests"
        )
        if not tests_res.is_dir():
            raise FatalCliError(
                "INVALID_PATH",
                f"`--tests` path must be a directory: {args.tests}",
                "Pass an existing test directory path to --tests.",
            )
        tests_dir = tests_res

    audited_roots: list[pathlib.Path] = [target]
    diff_active = bool(args.diff_only or args.changed_files is not None)
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_files: set[str] = set()
    all_findings: list[Finding] = []
    registry: ToggleRegistryIndex | None = None

    # 1. Manifest-wide rules: FTG01, FTG06, FTG05.
    if manifest is not None:
        checked_files.add(manifest.display_path)
        m_findings, registry = _audit_manifest_ftg01_ftg06(manifest, today)
        all_findings.extend(m_findings)

        discover_root = repo_root_for_tests if target.is_file() else target
        discovered_tests = _discover_test_files(discover_root, tests_dir)
        all_findings.extend(
            _audit_ftg05_manifest(
                manifest,
                repo_root_for_tests,
                discovered_tests,
                repo_root_for_tests,
                tests_dir,
            )
        )

    # 2. Source-code AST rules: FTG02, FTG03, FTG04 (non-test .py files).
    all_py_files = _discover_py_files(target)
    prod_py_files: list[pathlib.Path] = []
    for fp in all_py_files:
        if target.is_dir() and fp.is_relative_to(target):
            if _has_skip_dir_component(fp.relative_to(target).parts):
                continue
        if _is_test_py_file(fp, target if target.is_dir() else None):
            continue
        if tests_dir is not None and fp.is_relative_to(tests_dir):
            continue
        prod_py_files.append(fp)

    for fp in prod_py_files:
        if diff_map is not None and fp not in diff_map:
            continue
        rel = _display_path_for(fp, target)
        checked_files.add(rel)
        tree, source_lines = _parse_python_file(fp, rel)
        aliases = _collect_module_imports(tree)

        file_findings: list[Finding] = []
        if registry is not None:
            file_findings.extend(_audit_ftg02_module(tree, rel, registry))
        if _is_domain_module_for_ftg03(fp, target_raw, target, manifest):
            file_findings.extend(_audit_ftg03_module(tree, rel, aliases))
        file_findings.extend(
            _audit_ftg04_module(tree, source_lines, rel, aliases)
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
    """Runs the feature-toggle lifecycle audit from command-line arguments.

    Args:
        argv: Optional. The command-line arguments to parse, excluding the
            program name. Defaults to None, which parses `sys.argv[1:]`.

    Returns:
        The process exit code: 0 when all checks pass, 1 when policy errors are
        found, or 2 when a fatal CLI, I/O, or parsing error occurs.

    Raises:
        SystemExit: If command-line argument parsing fails or `--help` is
            requested.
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
            "Simplify deeply nested Python expressions or control flow and retry.",
            args.as_json,
        )

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
