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
"""Audits Python codebases and manifests for DDD domain boundaries (DDD01-DDD06).

Enforces Domain-Driven Design bounded-context invariants:
  DDD01  Cross-Bounded-Context internal import bypassing public_facades
  DDD02  Mutable Value Object (unfrozen dataclass, setters, mutable containers)
  DDD03  Leaked mutable collection (Encapsulated Collection breach)
  DDD04  Anemic Domain Model (data-only entity or mutating procedural service)
  DDD05  Cross-Aggregate-Root nested collection mutation or internal entity leak
  DDD06  Ubiquitous Language glossary drift or incomplete glossary definitions

Typical usage example:

    python3 -B check_domain_boundaries.py . --strict --json
    python3 -B check_domain_boundaries.py . --context-map context_map.json \\
        --glossary glossary.json --diff-only --base-ref HEAD --strict --json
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
from typing import Any, NoReturn
import unicodedata

TOOL_NAME = "check_domain_boundaries"
DEFAULT_CONTEXT_MAP_NAME = "context_map.json"
DEFAULT_GLOSSARY_NAME = "glossary.json"
DEFAULT_ANEMIC_MIN_FIELDS = 3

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

VO_EXACT_NAMES: frozenset[str] = frozenset({
    "Money",
    "Email",
    "Address",
    "Currency",
    "DateRange",
    "Quantity",
    "Percentage",
    "Coordinates",
})

VO_SKIP_BASES: frozenset[str] = frozenset({
    "Enum",
    "IntEnum",
    "StrEnum",
    "Flag",
    "IntFlag",
    "Exception",
    "BaseException",
    "Protocol",
})

MUTABLE_CONTAINER_TYPES: frozenset[str] = frozenset({
    "list",
    "dict",
    "set",
    "bytearray",
    "List",
    "Dict",
    "Set",
    "MutableSequence",
    "MutableMapping",
    "MutableSet",
    "defaultdict",
    "OrderedDict",
    "Counter",
    "deque",
})

IMMUTABLE_WRAPPER_NAMES: frozenset[str] = frozenset({
    "tuple",
    "frozenset",
    "MappingProxyType",
    "bytes",
})

CLASS_METADATA_ATTRS: frozenset[str] = frozenset({
    "__slots__",
    "__match_args__",
    "__annotations__",
    "__all__",
    "__doc__",
    "__module__",
    "__qualname__",
})

MUTATING_COLLECTION_METHODS: frozenset[str] = frozenset({
    "append",
    "extend",
    "insert",
    "remove",
    "pop",
    "clear",
    "update",
    "add",
    "discard",
    "setdefault",
    "popitem",
})

COLLECTION_SPECIFIC_MUTATING_METHODS: frozenset[str] = frozenset({
    "append",
    "extend",
    "setdefault",
    "popitem",
    "discard",
})

AUG_OP_SYMBOLS: dict[type[ast.operator], str] = {
    ast.Add: "+=",
    ast.Sub: "-=",
    ast.Mult: "*=",
    ast.MatMult: "@=",
    ast.Div: "/=",
    ast.FloorDiv: "//=",
    ast.Mod: "%=",
    ast.Pow: "**=",
    ast.LShift: "<<=",
    ast.RShift: ">>=",
    ast.BitOr: "|=",
    ast.BitXor: "^=",
    ast.BitAnd: "&=",
}

FRAMEWORK_ROOT_NAMES: frozenset[str] = frozenset({
    "sys",
    "os",
    "logging",
    "app",
    "req",
    "request",
    "response",
    "resp",
    "session",
    "ctx",
    "context",
    "config",
    "settings",
    "environ",
    "env",
    "headers",
    "cookies",
    "logger",
    "log",
    "metrics",
    "router",
    "client",
    "cursor",
    "conn",
    "connection",
    "db",
    "engine",
    "parser",
    "argparse",
    "io",
    "json",
    "re",
    "pathlib",
    "subprocess",
    "threading",
    "asyncio",
    "unittest",
    "pytest",
    "mock",
})

DEFAULT_DOMAIN_DIRS: frozenset[str] = frozenset({
    "domain",
    "domains",
    "model",
    "models",
    "entity",
    "entities",
    "aggregate",
    "aggregates",
})

DEFAULT_DOMAIN_STEMS: frozenset[str] = frozenset({
    "domain",
    "model",
    "models",
    "entity",
    "entities",
    "aggregate",
    "aggregates",
})

NON_DOMAIN_DIRS: frozenset[str] = frozenset({
    "service",
    "services",
    "handler",
    "handlers",
    "controller",
    "controllers",
    "api",
    "apis",
    "view",
    "views",
    "adapter",
    "adapters",
    "infra",
    "infrastructure",
    "repository",
    "repositories",
    "schema",
    "schemas",
    "dto",
    "dtos",
    "cli",
    "wiring",
    "bootstrap",
    "config",
    "configs",
})

ANEMIC_EXEMPT_BASES: frozenset[str] = frozenset({
    "NamedTuple",
    "TypedDict",
    "Enum",
    "IntEnum",
    "StrEnum",
    "Flag",
    "IntFlag",
    "Protocol",
    "ABC",
    "Exception",
    "BaseException",
    "ValueObject",
})

ANEMIC_EXEMPT_SUFFIXES: tuple[str, ...] = (
    "DTO",
    "Dto",
    "Request",
    "Response",
    "Schema",
    "Config",
    "Options",
    "Params",
    "Event",
    "Command",
    "Query",
    "Result",
    "Report",
    "Summary",
    "VO",
    "ValueObject",
    "Service",
    "Manager",
    "Processor",
    "Repository",
    "Repo",
    "Store",
    "Client",
    "Adapter",
    "Gateway",
    "Controller",
    "Handler",
    "Router",
    "Factory",
    "Builder",
    "Serializer",
    "Mapper",
    "Error",
    "Exception",
)

PROCEDURAL_SERVICE_SUFFIXES: tuple[str, ...] = (
    "Service",
    "Manager",
    "Processor",
)

TRIVIAL_SERIALIZATION_METHODS: frozenset[str] = frozenset({
    "to_dict",
    "from_dict",
    "as_dict",
    "to_json",
    "from_json",
    "serialize",
    "deserialize",
    "model_dump",
})

ALLOW_ANEMIC_RE = re.compile(r"#\s*ddd:\s*allow-anemic\s*--\s*\S+", re.IGNORECASE)
DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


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
    """Represents a single deterministic domain-boundary audit finding.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `DDD01` through `DDD06`.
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
class AggregateSpec:
    """Defines a declared aggregate boundary inside a bounded context.

    Attributes:
        context_name: The name of the owning bounded context.
        name: The aggregate name.
        root: The class name of the aggregate root.
        internal_entities: A frozenset of internal entity class names encapsulated
            by the aggregate.
        internal_modules: A tuple of path or module rules matching internal
            aggregate modules.
    """

    context_name: str
    name: str
    root: str
    internal_entities: frozenset[str]
    internal_modules: tuple[str, ...]


@dataclasses.dataclass(frozen=True)
class BoundedContextSpec:
    """Defines a declared bounded context from `context_map.json`.

    Attributes:
        name: The bounded context name.
        paths: A tuple of path or module rules belonging to the context.
        public_facades: A tuple of path or module rules exposed as public
            entry points for other contexts.
        aggregates: A tuple of aggregate boundary specifications within the
            context.
    """

    name: str
    paths: tuple[str, ...]
    public_facades: tuple[str, ...]
    aggregates: tuple[AggregateSpec, ...]


@dataclasses.dataclass(frozen=True)
class ContextMapManifest:
    """Stores a loaded and validated `context_map.json` configuration.

    Attributes:
        path: The resolved filesystem path to the context-map file.
        display_path: The portable relative POSIX path shown in reports.
        contexts: A tuple of declared bounded contexts.
        shared_kernel: A tuple of path or module rules shared across contexts.
        domain_paths: A tuple of path or module rules identifying domain-model
            modules.
        value_object_paths: A tuple of path or module rules identifying value
            object modules.
        anemic_min_fields: The minimum field threshold for anemic model checks,
            or None if not configured in the manifest.
    """

    path: pathlib.Path
    display_path: str
    contexts: tuple[BoundedContextSpec, ...]
    shared_kernel: tuple[str, ...]
    domain_paths: tuple[str, ...]
    value_object_paths: tuple[str, ...]
    anemic_min_fields: int | None


@dataclasses.dataclass(frozen=True)
class GlossaryManifest:
    """Stores a loaded and validated `glossary.json` configuration.

    Attributes:
        path: The resolved filesystem path to the glossary file.
        display_path: The portable relative POSIX path shown in reports.
        context: The bounded context name this glossary applies to, or None if
            global.
        has_terms_key: True if the manifest defines a top-level `terms` key;
            false otherwise.
        terms: A mapping of canonical glossary term names to their definitions.
        banned_synonyms: A tuple of `(raw_synonym, normalized_tokens,
            canonical_term)` entries for deprecated or banned synonyms.
    """

    path: pathlib.Path
    display_path: str
    context: str | None
    has_terms_key: bool
    terms: dict[str, Any]
    banned_synonyms: tuple[tuple[str, tuple[str, ...], str], ...]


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


def _split_ident_tokens(name: str) -> tuple[str, ...]:
    """Splits Unicode CamelCase, ACRONYMWord, UPPER_SNAKE, kebab-case, and digits."""
    normalized = unicodedata.normalize("NFC", name)
    tokens: list[str] = []
    buf: list[str] = []
    length = len(normalized)

    def flush() -> None:
        if buf:
            tokens.append("".join(buf).lower())
            buf.clear()

    for idx, ch in enumerate(normalized):
        if not (ch.isalpha() or ch.isdigit()):
            flush()
            continue
        if not buf:
            buf.append(ch)
            continue
        prev = buf[-1]
        if ch.isdigit() != prev.isdigit():
            flush()
            buf.append(ch)
        elif ch.isdigit():
            buf.append(ch)
        elif prev.islower() and ch.isupper():
            flush()
            buf.append(ch)
        elif (
            prev.isupper()
            and ch.isupper()
            and idx + 1 < length
            and normalized[idx + 1].islower()
        ):
            flush()
            buf.append(ch)
        else:
            buf.append(ch)

    flush()
    return tuple(tokens)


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


def _file_path_to_dotted_variants(rel_posix: str) -> tuple[str, ...]:
    """Converts a repo-relative POSIX .py path into canonical dotted modules."""
    norm = _normalize_posix(rel_posix)
    if norm.endswith(".py"):
        norm = norm[:-3]
    if norm.endswith("/__init__"):
        norm = norm[: -len("/__init__")]
    elif norm == "__init__":
        norm = ""
    if not norm:
        return ()
    dotted = norm.replace("/", ".")
    variants = [dotted]
    if dotted.startswith("src.") and len(dotted) > 4:
        variants.append(dotted[4:])
    return tuple(variants)


def _module_to_path_candidates(dotted_mod: str) -> tuple[str, ...]:
    """Expands a dotted Python module name to candidate repo-relative paths."""
    clean = dotted_mod.strip().strip(".")
    if not clean:
        return ()
    bases: list[str] = [clean.replace(".", "/")]
    if clean.startswith("src.") and len(clean) > 4:
        bases.append(clean[4:].replace(".", "/"))
    else:
        bases.append("src/" + clean.replace(".", "/"))
    cands: list[str] = []
    seen: set[str] = set()
    for base in bases:
        for item in (f"{base}.py", f"{base}/__init__.py", base):
            if item not in seen:
                seen.add(item)
                cands.append(item)
    return tuple(cands)


def _module_to_dotted_variants(dotted_mod: str) -> tuple[str, ...]:
    """Returns canonical dotted variants with and without optional `src.`."""
    clean = dotted_mod.strip().strip(".")
    if not clean:
        return ()
    if clean.startswith("src.") and len(clean) > 4:
        return (clean, clean[4:])
    return (clean, f"src.{clean}")


def _is_path_style_rule(rule: str) -> bool:
    """Returns True if a manifest rule uses path/glob syntax instead of dotted."""
    return (
        "/" in rule
        or "\\" in rule
        or rule.endswith(".py")
        or any(ch in rule for ch in ("*", "?", "["))
    )


def _file_matches_rule(rel_posix: str, rule: str) -> bool:
    """Matches a concrete repo-relative file path against a path or module rule."""
    clean_rule = rule.strip()
    if not clean_rule:
        return False
    norm_file = _normalize_posix(rel_posix)
    if _is_path_style_rule(clean_rule):
        if _matches_path_rules(norm_file, (clean_rule,)):
            return True
        if norm_file.startswith("src/") and not _normalize_posix(
            clean_rule
        ).startswith("src/"):
            if _matches_path_rules(norm_file[4:], (clean_rule,)):
                return True
        return False

    # Dotted module or bare folder name rule.
    if _matches_path_rules(norm_file, (clean_rule,)):
        return True
    file_mods = _file_path_to_dotted_variants(norm_file)
    rule_mods = _module_to_dotted_variants(clean_rule)
    for fm in file_mods:
        for rm in rule_mods:
            if fm == rm or fm.startswith(f"{rm}."):
                return True
    return False


def _file_matches_rules(rel_posix: str, rules: Sequence[str]) -> bool:
    """Returns True if rel_posix matches any path or dotted module rule."""
    return any(_file_matches_rule(rel_posix, rule) for rule in rules)


def _module_matches_rule(dotted_mod: str, rule: str) -> bool:
    """Matches an imported dotted module name against a path or dotted rule."""
    clean_rule = rule.strip()
    if not clean_rule or not dotted_mod.strip():
        return False
    if _is_path_style_rule(clean_rule):
        for cand in _module_to_path_candidates(dotted_mod):
            if _matches_path_rules(cand, (clean_rule,)):
                return True
        return False

    mod_variants = _module_to_dotted_variants(dotted_mod)
    rule_variants = _module_to_dotted_variants(clean_rule)
    for mv in mod_variants:
        for rv in rule_variants:
            if mv == rv or mv.startswith(f"{rv}."):
                return True
    return False


def _module_matches_rules(dotted_mod: str, rules: Sequence[str]) -> bool:
    """Returns True if dotted_mod matches any path or dotted module rule."""
    return any(_module_matches_rule(dotted_mod, rule) for rule in rules)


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
    """Resolves raw_path and fails closed with SYMLINK_ESCAPE if escaping."""
    root_res = audited_root.resolve()

    symlink_involved = raw_path.is_symlink()
    if not symlink_involved:
        # Walk un-collapsed path segments to find the audited root anchor even
        # when the root itself was passed through a symlinked directory alias
        # (e.g. `alias_repo -> real_repo` containing `evil_dir -> outside_dir`).
        raw_parts = (
            raw_path.parts
            if raw_path.is_absolute()
            else (*pathlib.Path.cwd().parts, *raw_path.parts)
        )
        prefixes: list[pathlib.Path] = []
        cur: pathlib.Path | None = None
        anchor_idx: int | None = None
        for idx, part in enumerate(raw_parts):
            cur = pathlib.Path(part) if cur is None else cur / part
            prefixes.append(cur)
            if cur.resolve(strict=False) == root_res:
                anchor_idx = idx
        if anchor_idx is not None:
            for cand_prefix in prefixes[anchor_idx + 1 :]:
                if cand_prefix.is_symlink():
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
            return resolved.relative_to(sec_res).as_posix()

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


def _load_json_object(
    file_path: pathlib.Path,
    display_path: str,
    label: str,
) -> dict[str, Any]:
    """Reads and parses a UTF-8 BOM-safe strict RFC-8259 JSON object."""
    if not file_path.is_file():
        raise FatalCliError(
            "INVALID_PATH",
            f"{label} path is not a regular file: {display_path}",
            f"Pass a regular JSON file path for {label}.",
        )
    try:
        raw_text = file_path.read_bytes().decode("utf-8")
        if raw_text.startswith("\ufeff"):
            raw_text = raw_text[1:]
    except (OSError, UnicodeDecodeError) as err:
        raise FatalCliError(
            "READ_ERROR",
            f"Unable to read {label} {display_path} as UTF-8: {err}",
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
            f"{label} {display_path} root must be a JSON object.",
            f"Define {display_path} as a top-level JSON object.",
        )
    return parsed


def _require_str_list(
    obj: dict[str, Any],
    key: str,
    display_path: str,
    required: bool = False,
) -> tuple[str, ...]:
    """Validates an optional or required list[str] manifest field."""
    if key not in obj or obj[key] is None:
        if required:
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} is missing required `{key}` list.",
                f"Add `{key}` as a JSON array of non-empty strings in {display_path}.",
            )
        return ()
    raw = obj[key]
    if not isinstance(raw, list) or not all(
        isinstance(item, str) and item.strip() for item in raw
    ):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} field `{key}` must be a list of non-empty strings.",
            f"Set `{key}` to a JSON array of non-empty path or module strings.",
        )
    return tuple(item.strip() for item in raw)


def _load_context_map(
    manifest_path: pathlib.Path,
    display_path: str,
) -> ContextMapManifest:
    """Loads and structurally validates context_map.json (fail-closed exit 2)."""
    parsed = _load_json_object(manifest_path, display_path, "context_map.json")
    raw_contexts = parsed.get("contexts")
    if not isinstance(raw_contexts, dict):
        raise FatalCliError(
            "INVALID_MANIFEST",
            f"Manifest {display_path} must define a top-level `contexts` object.",
            "Define `contexts` mapping each bounded context name to its paths and facades.",
        )

    contexts: list[BoundedContextSpec] = []
    for ctx_name, ctx_cfg in raw_contexts.items():
        if not isinstance(ctx_name, str) or not ctx_name.strip():
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} contains an empty bounded context name.",
                "Use non-empty names for every context key in `contexts`.",
            )
        if not isinstance(ctx_cfg, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Context {ctx_name!r} in {display_path} must be a JSON object.",
                f"Define `contexts.{ctx_name}` as an object with `paths` and `public_facades`.",
            )
        paths = _require_str_list(ctx_cfg, "paths", display_path, required=True)
        facades = _require_str_list(
            ctx_cfg, "public_facades", display_path, required=False
        )

        aggregates: list[AggregateSpec] = []
        raw_aggs = ctx_cfg.get("aggregates")
        if raw_aggs is not None:
            if not isinstance(raw_aggs, dict):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"`contexts.{ctx_name}.aggregates` in {display_path} must be a JSON object.",
                    "Map each aggregate name to an object defining `root` and internal boundaries.",
                )
            for agg_name, agg_cfg in raw_aggs.items():
                if not isinstance(agg_name, str) or not agg_name.strip():
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        f"Empty aggregate name under `contexts.{ctx_name}` in {display_path}.",
                        "Provide a non-empty name for every aggregate entry.",
                    )
                if not isinstance(agg_cfg, dict):
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        f"Aggregate {agg_name!r} in {display_path} must be a JSON object.",
                        f"Define aggregate {agg_name!r} with a string `root` module path.",
                    )
                raw_root = agg_cfg.get("root")
                if not isinstance(raw_root, str) or not raw_root.strip():
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        f"Aggregate {agg_name!r} in {display_path} must define a non-empty `root` path.",
                        f"Set `root` on aggregate {agg_name!r} to its Aggregate Root module path.",
                    )
                internal_entities = frozenset(
                    _require_str_list(
                        agg_cfg, "internal_entities", display_path, required=False
                    )
                )
                internal_modules = _require_str_list(
                    agg_cfg, "internal_modules", display_path, required=False
                )
                aggregates.append(
                    AggregateSpec(
                        context_name=ctx_name.strip(),
                        name=agg_name.strip(),
                        root=raw_root.strip(),
                        internal_entities=internal_entities,
                        internal_modules=internal_modules,
                    )
                )

        contexts.append(
            BoundedContextSpec(
                name=ctx_name.strip(),
                paths=paths,
                public_facades=facades,
                aggregates=tuple(aggregates),
            )
        )

    shared_kernel = _require_str_list(parsed, "shared_kernel", display_path)
    domain_paths = _require_str_list(parsed, "domain_paths", display_path)
    value_object_paths = _require_str_list(
        parsed, "value_object_paths", display_path
    )

    anemic_min: int | None = None
    if "anemic_min_fields" in parsed and parsed["anemic_min_fields"] is not None:
        raw_min = parsed["anemic_min_fields"]
        if isinstance(raw_min, bool) or not isinstance(raw_min, int) or raw_min <= 0:
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Manifest {display_path} field `anemic_min_fields` must be a positive integer.",
                "Set `anemic_min_fields` to an integer >= 1 (for example, 3).",
            )
        anemic_min = raw_min

    return ContextMapManifest(
        path=manifest_path.resolve(),
        display_path=display_path,
        contexts=tuple(contexts),
        shared_kernel=shared_kernel,
        domain_paths=domain_paths,
        value_object_paths=value_object_paths,
        anemic_min_fields=anemic_min,
    )


def _load_glossary(
    glossary_path: pathlib.Path,
    display_path: str,
) -> GlossaryManifest:
    """Loads and structurally validates glossary.json (fail-closed exit 2)."""
    parsed = _load_json_object(glossary_path, display_path, "glossary.json")

    context: str | None = None
    if "context" in parsed and parsed["context"] is not None:
        if not isinstance(parsed["context"], str) or not parsed["context"].strip():
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Glossary {display_path} field `context` must be a non-empty string.",
                "Set `context` to a bounded context name or omit it.",
            )
        context = parsed["context"].strip()

    has_terms_key = "terms" in parsed and parsed["terms"] is not None
    terms: dict[str, Any] = {}
    if has_terms_key:
        raw_terms = parsed["terms"]
        if not isinstance(raw_terms, dict):
            raise FatalCliError(
                "INVALID_MANIFEST",
                f"Glossary {display_path} field `terms` must be a JSON object.",
                "Define `terms` as a JSON object mapping canonical terms to definitions.",
            )
        terms = dict(raw_terms)

    merged_synonyms: dict[str, str] = {}
    for syn_field in ("deprecated_synonyms", "banned_synonyms"):
        if syn_field in parsed and parsed[syn_field] is not None:
            raw_syn = parsed[syn_field]
            if not isinstance(raw_syn, dict):
                raise FatalCliError(
                    "INVALID_MANIFEST",
                    f"Glossary {display_path} field `{syn_field}` must be a JSON object.",
                    f"Define `{syn_field}` as a mapping from banned synonym to canonical term.",
                )
            for k, v in raw_syn.items():
                if not isinstance(k, str) or not k.strip():
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        f"Glossary {display_path} `{syn_field}` contains an empty synonym key.",
                        "Use non-empty strings for every banned synonym key.",
                    )
                if not isinstance(v, str) or not v.strip():
                    raise FatalCliError(
                        "INVALID_MANIFEST",
                        f"Glossary {display_path} `{syn_field}` entry {k!r} must map to a non-empty canonical term.",
                        f"Map banned synonym {k!r} to its canonical ubiquitous-language term.",
                    )
                merged_synonyms[k.strip()] = v.strip()

    compiled_synonyms: list[tuple[str, tuple[str, ...], str]] = []
    for syn_key, canonical in sorted(merged_synonyms.items()):
        tokens = _split_ident_tokens(syn_key)
        if tokens:
            compiled_synonyms.append((syn_key, tokens, canonical))

    return GlossaryManifest(
        path=glossary_path.resolve(),
        display_path=display_path,
        context=context,
        has_terms_key=has_terms_key,
        terms=terms,
        banned_synonyms=tuple(compiled_synonyms),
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


def _validate_base_ref(base_ref: str) -> str:
    """Validates --base-ref to block empty values and git option injection."""
    cleaned = base_ref.strip()
    if not cleaned or cleaned.startswith("-"):
        raise FatalCliError(
            "INVALID_BASE_REF",
            f"Invalid `--base-ref` value {base_ref!r}; must not be empty or start with '-'.",
            "Pass a valid git commit, tag, or branch name to --base-ref.",
        )
    return cleaned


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
# AST Helper Utilities
# ---------------------------------------------------------------------------


def _iter_scope_nodes(
    stmts: Sequence[ast.stmt],
    skip_nested_defs: bool = True,
) -> list[ast.AST]:
    """Iteratively collects AST nodes in stmts, optionally skipping nested defs."""
    result: list[ast.AST] = []
    stack: list[ast.AST] = list(reversed(stmts))
    while stack:
        node = stack.pop()
        result.append(node)
        if skip_nested_defs and isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            continue
        children = list(ast.iter_child_nodes(node))
        for child in reversed(children):
            stack.append(child)
    return result


def _iter_all_nodes(root: ast.AST) -> list[ast.AST]:
    """Iteratively traverses all AST nodes under root without recursion limits."""
    result: list[ast.AST] = []
    stack: list[ast.AST] = [root]
    while stack:
        node = stack.pop()
        result.append(node)
        children = list(ast.iter_child_nodes(node))
        for child in reversed(children):
            stack.append(child)
    return result


def _last_name_of_expr(expr: ast.expr) -> str | None:
    """Returns the leaf identifier of a Name, Attribute, or Subscript expr."""
    cur: ast.expr = expr
    while isinstance(cur, ast.Subscript):
        cur = cur.value
    if isinstance(cur, ast.Name):
        return cur.id
    if isinstance(cur, ast.Attribute):
        return cur.attr
    return None


def _get_base_names(cls_node: ast.ClassDef) -> set[str]:
    """Returns leaf names of all base classes of cls_node."""
    names: set[str] = set()
    for base in cls_node.bases:
        leaf = _last_name_of_expr(base)
        if leaf:
            names.add(leaf)
    return names


def _get_dataclass_decorator(cls_node: ast.ClassDef) -> tuple[ast.expr | None, bool]:
    """Returns (decorator_node, is_frozen) if cls_node has @dataclass."""
    for dec in cls_node.decorator_list:
        if isinstance(dec, ast.Name) and dec.id == "dataclass":
            return dec, False
        if isinstance(dec, ast.Attribute) and dec.attr == "dataclass":
            return dec, False
        if isinstance(dec, ast.Call):
            fn = dec.func
            is_dc = (isinstance(fn, ast.Name) and fn.id == "dataclass") or (
                isinstance(fn, ast.Attribute) and fn.attr == "dataclass"
            )
            if is_dc:
                frozen = False
                for kw in dec.keywords:
                    if (
                        kw.arg == "frozen"
                        and isinstance(kw.value, ast.Constant)
                        and kw.value.value is True
                    ):
                        frozen = True
                return dec, frozen
    return None, False


def _is_mutable_type_annotation(
    ann: ast.expr | None,
    *,
    deep: bool = False,
) -> bool:
    """Returns True if a type annotation denotes a mutable container type.

    When ``deep=True``, recursively inspects type arguments inside immutable
    generic wrappers such as ``tuple[list[int], ...]``, ``frozenset[set[str]]``,
    ``Optional[dict[str, str]]``, ``Union[str, list[str]]``, and ``|`` unions.
    """
    if ann is None:
        return False
    shallow_wrappers = frozenset(
        {"Optional", "Union", "Annotated", "ClassVar", "Final"}
    )
    skip_wrappers = frozenset({"Literal", "Type", "type", "Callable"})
    seen_forward: set[str] = set()
    stack: list[ast.expr] = [ann]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            if cur.id in MUTABLE_CONTAINER_TYPES:
                return True
        elif isinstance(cur, ast.Attribute):
            if cur.attr in MUTABLE_CONTAINER_TYPES:
                return True
        elif isinstance(cur, ast.Subscript):
            outer = _last_name_of_expr(cur.value)
            if outer in MUTABLE_CONTAINER_TYPES:
                return True
            if outer in skip_wrappers:
                continue
            if outer == "Annotated":
                if isinstance(cur.slice, ast.Tuple) and cur.slice.elts:
                    stack.append(cur.slice.elts[0])
                else:
                    stack.append(cur.slice)
                continue
            if deep or outer in shallow_wrappers:
                if isinstance(cur.slice, ast.Tuple):
                    stack.extend(cur.slice.elts)
                else:
                    stack.append(cur.slice)
        elif isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.BitOr):
            stack.append(cur.left)
            stack.append(cur.right)
        elif isinstance(cur, ast.Tuple):
            if deep:
                stack.extend(cur.elts)
        elif isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            text = cur.value.strip()
            if not text or text in seen_forward or len(seen_forward) >= 32:
                continue
            seen_forward.add(text)
            try:
                parsed_expr = ast.parse(text, mode="eval").body
            except (SyntaxError, ValueError, RecursionError):
                continue
            stack.append(parsed_expr)
    return False


def _is_immutable_wrapper_call(expr: ast.expr | None) -> bool:
    """Returns True if expr constructs an immutable wrapper (tuple/frozenset/etc.)."""
    if isinstance(expr, ast.Tuple):
        return not any(_is_mutable_container_value(el) for el in expr.elts)
    if isinstance(expr, ast.Call):
        leaf = _last_name_of_expr(expr.func)
        if leaf in IMMUTABLE_WRAPPER_NAMES:
            return True
    return False


def _is_mutable_container_value(expr: ast.expr | None) -> bool:
    """Returns True if expr instantiates a mutable list, dict, or set."""
    if expr is None:
        return False
    if isinstance(
        expr,
        (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp),
    ):
        return True
    if isinstance(expr, ast.Tuple):
        return any(_is_mutable_container_value(el) for el in expr.elts)
    if isinstance(expr, ast.Call):
        leaf = _last_name_of_expr(expr.func)
        if leaf in MUTABLE_CONTAINER_TYPES:
            return True
        if leaf == "field":
            for kw in expr.keywords:
                if kw.arg == "default_factory":
                    factory_name = _last_name_of_expr(kw.value)
                    if factory_name in MUTABLE_CONTAINER_TYPES:
                        return True
                elif kw.arg == "default":
                    if _is_mutable_container_value(kw.value):
                        return True
    return False


def _extract_attr_chain(expr: ast.expr) -> tuple[str | None, list[str]]:
    """Extracts (root_name, [attr1, attr2, ...]) from an Attribute chain."""
    attrs: list[str] = []
    cur: ast.expr = expr
    while isinstance(cur, ast.Attribute):
        attrs.append(cur.attr)
        cur = cur.value
    attrs.reverse()
    if isinstance(cur, ast.Name):
        return cur.id, attrs
    return None, attrs


def _has_allow_comment(
    node: ast.AST,
    source_lines: Sequence[str],
    pattern: re.Pattern[str],
) -> bool:
    """Checks node's header, decorator lines, and preceding comment line."""
    lineno = getattr(node, "lineno", None)
    if not isinstance(lineno, int) or lineno < 1:
        return False
    check_lines: set[int] = {lineno}
    if lineno > 1:
        check_lines.add(lineno - 1)
    decorators = getattr(node, "decorator_list", ())
    for dec in decorators:
        dline = getattr(dec, "lineno", None)
        if isinstance(dline, int) and dline >= 1:
            check_lines.add(dline)
            if dline > 1:
                check_lines.add(dline - 1)
    for ln in check_lines:
        if 1 <= ln <= len(source_lines):
            if pattern.search(source_lines[ln - 1]):
                return True
    return False


def _resolve_import_from_package(
    rel_posix: str,
    level: int,
    module: str | None,
) -> str | None:
    """Resolves relative or absolute `from ... import` base module name.

    Returns ``""`` when a relative import ascends exactly to the repository root
    with ``module is None`` (e.g. ``from .. import context_b`` in
    ``context_a/mod.py``), and ``None`` only when ascending past the root.
    """
    if level == 0:
        return module
    norm = _normalize_posix(rel_posix)
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return None
    pkg_parts = parts[:-1]
    ascend = level - 1
    if ascend > len(pkg_parts):
        return None
    base_parts = pkg_parts[: len(pkg_parts) - ascend]
    if module:
        base_parts = [*base_parts, *module.split(".")]
    return ".".join(base_parts)


# ---------------------------------------------------------------------------
# Rule Audits: DDD01 - DDD06
# ---------------------------------------------------------------------------


def _find_context_for_file(
    rel_posix: str,
    context_map: ContextMapManifest,
) -> BoundedContextSpec | None:
    """Finds the owning BoundedContextSpec for rel_posix, if any."""
    if _file_matches_rules(rel_posix, context_map.shared_kernel):
        return None
    for ctx in context_map.contexts:
        if _file_matches_rules(rel_posix, ctx.paths):
            return ctx
    return None


def _audit_ddd01_imports(
    tree: ast.Module,
    rel_posix: str,
    context_map: ContextMapManifest,
) -> list[Finding]:
    """Audits DDD01: cross-Bounded-Context internal imports."""
    findings: list[Finding] = []
    src_ctx = _find_context_for_file(rel_posix, context_map)
    if src_ctx is None:
        return findings

    def check_import_target(
        base_mod: str | None,
        alias_name: str | None,
        lineno: int,
        end_lineno: int,
    ) -> None:
        if base_mod is None:
            return
        if base_mod == "":
            if not alias_name or alias_name == "*":
                return
            full_mod = alias_name
        else:
            full_mod = (
                f"{base_mod}.{alias_name}"
                if alias_name and alias_name != "*"
                else base_mod
            )

        # Shared Kernel is explicitly shared across bounded contexts.
        if _module_matches_rules(
            base_mod, context_map.shared_kernel
        ) or _module_matches_rules(full_mod, context_map.shared_kernel):
            return

        # Same-context import passes.
        if _module_matches_rules(base_mod, src_ctx.paths) or _module_matches_rules(
            full_mod, src_ctx.paths
        ):
            return

        for target_ctx in context_map.contexts:
            if target_ctx.name == src_ctx.name:
                continue
            matches_base = _module_matches_rules(base_mod, target_ctx.paths)
            matches_full = _module_matches_rules(full_mod, target_ctx.paths)
            if not (matches_base or matches_full):
                continue

            # Allow declared public_facades / ACL modules of target context.
            if target_ctx.public_facades and (
                _module_matches_rules(base_mod, target_ctx.public_facades)
                or _module_matches_rules(full_mod, target_ctx.public_facades)
            ):
                return

            imported_desc = full_mod if matches_full else base_mod
            facades_hint = (
                ", ".join(target_ctx.public_facades)
                if target_ctx.public_facades
                else f"a declared public facade in contexts.{target_ctx.name}.public_facades"
            )
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DDD01",
                    wall="W1-Contract",
                    path=f"{rel_posix}:{lineno}",
                    message=(
                        f"Bounded context {src_ctx.name!r} imports internal module "
                        f"{imported_desc!r} from context {target_ctx.name!r}, "
                        "bypassing its public_facades boundary."
                    ),
                    instruction=(
                        f"Route cross-context calls from {src_ctx.name!r} to "
                        f"{target_ctx.name!r} through {facades_hint} or an "
                        "Anti-Corruption Layer adapter."
                    ),
                    span_start=lineno,
                    span_end=end_lineno,
                )
            )
            return

    for node in _iter_all_nodes(tree):
        if isinstance(node, ast.Import):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            for alias in node.names:
                check_import_target(alias.name, None, node.lineno, end_ln)
        elif isinstance(node, ast.ImportFrom):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            resolved_base = _resolve_import_from_package(
                rel_posix, node.level, node.module
            )
            if resolved_base is None:
                continue
            for alias in node.names:
                check_import_target(
                    resolved_base, alias.name, node.lineno, end_ln
                )

    return findings


def _is_value_object_module(
    rel_posix: str,
    context_map: ContextMapManifest | None,
) -> bool:
    """Returns True if rel_posix is a designated Value Object module."""
    norm = _normalize_posix(rel_posix)
    if context_map is not None and _file_matches_rules(
        norm, context_map.value_object_paths
    ):
        return True
    parts = [p.lower() for p in norm.split("/") if p]
    if not parts:
        return False
    fname = parts[-1]
    stem = fname[:-3] if fname.endswith(".py") else fname
    if fname == "values.py" or "value_object" in stem:
        return True
    if any("value_object" in seg for seg in parts[:-1]):
        return True
    return False


def _is_value_object_class(
    cls_node: ast.ClassDef,
    in_vo_module: bool,
) -> bool:
    """Returns True if cls_node should be governed as a DDD Value Object."""
    bases = _get_base_names(cls_node)
    if bases & VO_SKIP_BASES:
        return False
    name = cls_node.name
    if name in VO_EXACT_NAMES:
        return True
    if name.endswith(("VO", "ValueObject")):
        return True
    if any(b.endswith("ValueObject") for b in bases):
        return True
    if in_vo_module:
        return True
    return False


def _has_raising_setattr(cls_node: ast.ClassDef) -> bool:
    """Returns True if cls_node overrides __setattr__ to raise immutability error."""
    for stmt in cls_node.body:
        if isinstance(stmt, ast.FunctionDef) and stmt.name == "__setattr__":
            for sub in _iter_scope_nodes(stmt.body, skip_nested_defs=True):
                if isinstance(sub, ast.Raise) and sub.exc is not None:
                    exc_name = None
                    if isinstance(sub.exc, ast.Call):
                        exc_name = _last_name_of_expr(sub.exc.func)
                    else:
                        exc_name = _last_name_of_expr(sub.exc)
                    if exc_name in (
                        "AttributeError",
                        "FrozenInstanceError",
                        "TypeError",
                    ):
                        return True
    return False


def _audit_ddd02_value_objects(
    tree: ast.Module,
    rel_posix: str,
    context_map: ContextMapManifest | None,
) -> list[Finding]:
    """Audits DDD02: mutable Value Objects."""
    findings: list[Finding] = []
    in_vo_module = _is_value_object_module(rel_posix, context_map)

    for node in _iter_all_nodes(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if not _is_value_object_class(node, in_vo_module):
            continue

        # (a) @dataclass without frozen=True (unless custom __setattr__ freezes it).
        dc_dec, is_frozen = _get_dataclass_decorator(node)
        if dc_dec is not None and not is_frozen and not _has_raising_setattr(node):
            dec_ln = getattr(dc_dec, "lineno", node.lineno) or node.lineno
            findings.append(
                Finding(
                    severity="ERROR",
                    code="DDD02",
                    wall="W1-Contract",
                    path=f"{rel_posix}:{node.lineno}",
                    message=(
                        f"Value Object {node.name!r} uses @dataclass without "
                        "`frozen=True`, allowing aliasing mutations."
                    ),
                    instruction=(
                        f"Mark {node.name!r} as `@dataclass(frozen=True)` and "
                        "return new instances instead of mutating fields in place."
                    ),
                    span_start=min(dec_ln, node.lineno),
                    span_end=node.lineno,
                )
            )

        # (b) @prop.setter, set_* methods, or self.<attr> mutation outside __init__.
        init_methods = frozenset(
            {"__init__", "__post_init__", "__new__", "__setstate__", "__setattr__"}
        )
        for stmt in node.body:
            if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            fn_end = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno

            has_setter_dec = any(
                isinstance(d, ast.Attribute) and d.attr in ("setter", "deleter")
                for d in stmt.decorator_list
            )
            if has_setter_dec or stmt.name.startswith("set_"):
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DDD02",
                        wall="W1-Contract",
                        path=f"{rel_posix}:{stmt.lineno}",
                        message=(
                            f"Value Object {node.name!r} exposes mutating setter "
                            f"{stmt.name!r}, violating value immutability."
                        ),
                        instruction=(
                            f"Remove setter {stmt.name!r} from Value Object "
                            f"{node.name!r} and provide a pure factory/wither "
                            "method returning a new instance."
                        ),
                        span_start=stmt.lineno,
                        span_end=fn_end,
                    )
                )
                continue

            if stmt.name in init_methods:
                continue

            # Check self.<attr> mutations inside non-init methods.
            mutated_line: int | None = None
            mutated_end: int | None = None
            mutated_attr: str | None = None
            for sub in _iter_scope_nodes(stmt.body, skip_nested_defs=True):
                if isinstance(sub, ast.Assign):
                    for tgt in sub.targets:
                        if isinstance(tgt, ast.Attribute) and isinstance(
                            tgt.value, ast.Name
                        ) and tgt.value.id == "self":
                            mutated_line = sub.lineno
                            mutated_end = getattr(sub, "end_lineno", sub.lineno)
                            mutated_attr = tgt.attr
                            break
                        if isinstance(tgt, ast.Subscript):
                            root, attrs = _extract_attr_chain(tgt.value)
                            if root == "self" and attrs:
                                mutated_line = sub.lineno
                                mutated_end = getattr(
                                    sub, "end_lineno", sub.lineno
                                )
                                mutated_attr = attrs[0]
                                break
                elif isinstance(sub, (ast.AugAssign, ast.AnnAssign)):
                    tgt = sub.target
                    if isinstance(tgt, ast.Attribute) and isinstance(
                        tgt.value, ast.Name
                    ) and tgt.value.id == "self":
                        mutated_line = sub.lineno
                        mutated_end = getattr(sub, "end_lineno", sub.lineno)
                        mutated_attr = tgt.attr
                    elif isinstance(tgt, ast.Subscript):
                        root, attrs = _extract_attr_chain(tgt.value)
                        if root == "self" and attrs:
                            mutated_line = sub.lineno
                            mutated_end = getattr(sub, "end_lineno", sub.lineno)
                            mutated_attr = attrs[0]
                elif isinstance(sub, ast.Delete):
                    for tgt in sub.targets:
                        if isinstance(tgt, ast.Attribute) and isinstance(
                            tgt.value, ast.Name
                        ) and tgt.value.id == "self":
                            mutated_line = sub.lineno
                            mutated_end = getattr(sub, "end_lineno", sub.lineno)
                            mutated_attr = tgt.attr
                            break
                        if isinstance(tgt, ast.Subscript):
                            root, attrs = _extract_attr_chain(tgt.value)
                            if root == "self" and attrs:
                                mutated_line = sub.lineno
                                mutated_end = getattr(
                                    sub, "end_lineno", sub.lineno
                                )
                                mutated_attr = attrs[0]
                                break
                elif isinstance(sub, ast.Call) and isinstance(
                    sub.func, ast.Attribute
                ):
                    if sub.func.attr in MUTATING_COLLECTION_METHODS:
                        root, attrs = _extract_attr_chain(sub.func.value)
                        if root == "self" and attrs:
                            mutated_line = sub.lineno
                            mutated_end = getattr(sub, "end_lineno", sub.lineno)
                            mutated_attr = attrs[0]
                    elif sub.func.attr in ("__setattr__", "__delattr__") and sub.args:
                        is_self_target = (
                            isinstance(sub.args[0], ast.Name)
                            and sub.args[0].id == "self"
                        )
                        is_super_call = (
                            isinstance(sub.func.value, ast.Call)
                            and _last_name_of_expr(sub.func.value.func) == "super"
                        )
                        if is_self_target or is_super_call:
                            mutated_line = sub.lineno
                            mutated_end = getattr(sub, "end_lineno", sub.lineno)
                            attr_arg_idx = 0 if is_super_call else 1
                            if (
                                len(sub.args) > attr_arg_idx
                                and isinstance(sub.args[attr_arg_idx], ast.Constant)
                                and isinstance(sub.args[attr_arg_idx].value, str)
                            ):
                                mutated_attr = sub.args[attr_arg_idx].value
                            else:
                                mutated_attr = "<attr>"
                elif (
                    isinstance(sub, ast.Call)
                    and isinstance(sub.func, ast.Name)
                    and sub.func.id in ("setattr", "delattr")
                    and sub.args
                    and isinstance(sub.args[0], ast.Name)
                    and sub.args[0].id == "self"
                ):
                    mutated_line = sub.lineno
                    mutated_end = getattr(sub, "end_lineno", sub.lineno)
                    if (
                        len(sub.args) > 1
                        and isinstance(sub.args[1], ast.Constant)
                        and isinstance(sub.args[1].value, str)
                    ):
                        mutated_attr = sub.args[1].value
                    else:
                        mutated_attr = "<attr>"
                if mutated_line is not None:
                    break

            if mutated_line is not None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DDD02",
                        wall="W1-Contract",
                        path=f"{rel_posix}:{mutated_line}",
                        message=(
                            f"Value Object {node.name!r} mutates `self.{mutated_attr}` "
                            f"inside method {stmt.name!r}."
                        ),
                        instruction=(
                            f"Make {node.name}.{stmt.name} side-effect-free by "
                            f"returning a new {node.name} instead of mutating state."
                        ),
                        span_start=mutated_line,
                        span_end=mutated_end or mutated_line,
                    )
                )

        # (c) Mutable container fields or mutable class-body container attributes.
        flagged_fields: set[str] = set()
        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(
                stmt.target, ast.Name
            ):
                attr_name = stmt.target.id
                if attr_name in CLASS_METADATA_ATTRS:
                    continue
                ann_is_mutable = _is_mutable_type_annotation(
                    stmt.annotation, deep=True
                )
                val_is_mutable = (
                    not _is_immutable_wrapper_call(stmt.value)
                    and _is_mutable_container_value(stmt.value)
                )
                if ann_is_mutable or val_is_mutable:
                    flagged_fields.add(attr_name)
                    end_ln = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="DDD02",
                            wall="W1-Contract",
                            path=f"{rel_posix}:{stmt.lineno}",
                            message=(
                                f"Value Object {node.name!r} defines mutable "
                                f"container attribute {attr_name!r}."
                            ),
                            instruction=(
                                f"Replace mutable container {attr_name!r} on "
                                f"{node.name!r} with deeply immutable `tuple`, "
                                "`frozenset`, or `MappingProxyType` types."
                            ),
                            span_start=stmt.lineno,
                            span_end=end_ln,
                        )
                    )
            elif isinstance(stmt, ast.Assign):
                if _is_immutable_wrapper_call(stmt.value):
                    continue
                if not _is_mutable_container_value(stmt.value):
                    continue
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        attr_name = tgt.id
                        if (
                            attr_name in CLASS_METADATA_ATTRS
                            or attr_name in flagged_fields
                        ):
                            continue
                        flagged_fields.add(attr_name)
                        end_ln = (
                            getattr(stmt, "end_lineno", stmt.lineno)
                            or stmt.lineno
                        )
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="DDD02",
                                wall="W1-Contract",
                                path=f"{rel_posix}:{stmt.lineno}",
                                message=(
                                    f"Value Object {node.name!r} defines mutable "
                                    f"class attribute {attr_name!r}."
                                ),
                                instruction=(
                                    f"Replace mutable class attribute {attr_name!r} "
                                    f"on {node.name!r} with `tuple`, `frozenset`, "
                                    "or `MappingProxyType`."
                                ),
                                span_start=stmt.lineno,
                                span_end=end_ln,
                            )
                        )
            elif isinstance(stmt, ast.FunctionDef) and stmt.name in (
                "__init__",
                "__post_init__",
            ):
                param_mut: dict[str, bool] = {}
                for arg in (
                    *stmt.args.posonlyargs,
                    *stmt.args.args,
                    *stmt.args.kwonlyargs,
                ):
                    if arg.arg != "self":
                        param_mut[arg.arg] = _is_mutable_type_annotation(
                            arg.annotation, deep=True
                        )
                for sub in _iter_scope_nodes(stmt.body, skip_nested_defs=True):
                    attr_name = None
                    is_mut = False
                    if (
                        isinstance(sub, ast.AnnAssign)
                        and isinstance(sub.target, ast.Attribute)
                        and isinstance(sub.target.value, ast.Name)
                        and sub.target.value.id == "self"
                    ):
                        attr_name = sub.target.attr
                        is_mut = _is_mutable_type_annotation(
                            sub.annotation, deep=True
                        ) or (
                            not _is_immutable_wrapper_call(sub.value)
                            and _is_mutable_container_value(sub.value)
                        )
                    elif isinstance(sub, ast.Assign):
                        for tgt in sub.targets:
                            if (
                                isinstance(tgt, ast.Attribute)
                                and isinstance(tgt.value, ast.Name)
                                and tgt.value.id == "self"
                            ):
                                attr_name = tgt.attr
                                if not _is_immutable_wrapper_call(sub.value):
                                    if _is_mutable_container_value(sub.value):
                                        is_mut = True
                                    elif isinstance(
                                        sub.value, ast.Name
                                    ) and param_mut.get(sub.value.id, False):
                                        is_mut = True
                                break
                    if (
                        is_mut
                        and attr_name
                        and attr_name not in flagged_fields
                        and attr_name not in CLASS_METADATA_ATTRS
                    ):
                        flagged_fields.add(attr_name)
                        end_ln = (
                            getattr(sub, "end_lineno", sub.lineno)
                            or sub.lineno
                        )
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="DDD02",
                                wall="W1-Contract",
                                path=f"{rel_posix}:{sub.lineno}",
                                message=(
                                    f"Value Object {node.name!r} stores mutable "
                                    f"container attribute `self.{attr_name}`."
                                ),
                                instruction=(
                                    f"Convert `self.{attr_name}` on {node.name!r} "
                                    "to `tuple`, `frozenset`, or `MappingProxyType`."
                                ),
                                span_start=sub.lineno,
                                span_end=end_ln,
                            )
                        )

    return findings


def _is_dynamic_or_unconstrained_annotation(ann: ast.expr | None) -> bool:
    """Returns True if ann is None or contains Any/object."""
    if ann is None:
        return True
    stack: list[ast.expr] = [ann]
    seen_forward: set[str] = set()
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            if cur.id in ("Any", "object"):
                return True
        elif isinstance(cur, ast.Attribute):
            if cur.attr in ("Any", "object"):
                return True
        elif isinstance(cur, ast.Subscript):
            outer = _last_name_of_expr(cur.value)
            if outer == "Annotated":
                if isinstance(cur.slice, ast.Tuple) and cur.slice.elts:
                    stack.append(cur.slice.elts[0])
                else:
                    stack.append(cur.slice)
            elif outer in ("Optional", "Union", "ClassVar", "Final"):
                if isinstance(cur.slice, ast.Tuple):
                    stack.extend(cur.slice.elts)
                else:
                    stack.append(cur.slice)
        elif isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.BitOr):
            stack.append(cur.left)
            stack.append(cur.right)
        elif isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            text = cur.value.strip()
            if not text or text in seen_forward or len(seen_forward) >= 16:
                continue
            seen_forward.add(text)
            try:
                stack.append(ast.parse(text, mode="eval").body)
            except (SyntaxError, ValueError, RecursionError):
                continue
    return False


def _is_explicit_non_mutable_annotation(ann: ast.expr | None) -> bool:
    """Returns True if ann explicitly types a non-container/non-mutable object."""
    if ann is None:
        return False
    if _is_mutable_type_annotation(ann):
        return False
    return not _is_dynamic_or_unconstrained_annotation(ann)


def _collect_mutable_collection_attrs(cls_node: ast.ClassDef) -> set[str]:
    """Identifies attributes on cls_node backed by mutable list/dict/set."""
    mutable_attrs: set[str] = set()
    immutable_attrs: set[str] = set()
    non_collection_attrs: set[str] = set()

    for stmt in cls_node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            name = stmt.target.id
            if name in CLASS_METADATA_ATTRS:
                continue
            if _is_immutable_wrapper_call(stmt.value):
                immutable_attrs.add(name)
            elif _is_mutable_type_annotation(
                stmt.annotation
            ) or _is_mutable_container_value(stmt.value):
                mutable_attrs.add(name)
            elif _is_explicit_non_mutable_annotation(stmt.annotation):
                non_collection_attrs.add(name)
        elif isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name):
                    name = tgt.id
                    if name in CLASS_METADATA_ATTRS:
                        continue
                    if _is_immutable_wrapper_call(stmt.value):
                        immutable_attrs.add(name)
                    elif _is_mutable_container_value(stmt.value):
                        mutable_attrs.add(name)
        elif isinstance(stmt, ast.FunctionDef) and stmt.name in (
            "__init__",
            "__post_init__",
        ):
            param_mut: dict[str, bool] = {}
            param_non_coll: dict[str, bool] = {}
            for arg in (
                *stmt.args.posonlyargs,
                *stmt.args.args,
                *stmt.args.kwonlyargs,
            ):
                if arg.arg != "self":
                    param_mut[arg.arg] = _is_mutable_type_annotation(
                        arg.annotation
                    )
                    param_non_coll[arg.arg] = _is_explicit_non_mutable_annotation(
                        arg.annotation
                    )
            for sub in _iter_scope_nodes(stmt.body, skip_nested_defs=True):
                if (
                    isinstance(sub, ast.AnnAssign)
                    and isinstance(sub.target, ast.Attribute)
                    and isinstance(sub.target.value, ast.Name)
                    and sub.target.value.id == "self"
                ):
                    aname = sub.target.attr
                    if _is_immutable_wrapper_call(sub.value):
                        immutable_attrs.add(aname)
                    elif _is_mutable_type_annotation(
                        sub.annotation
                    ) or _is_mutable_container_value(sub.value):
                        mutable_attrs.add(aname)
                    elif _is_explicit_non_mutable_annotation(sub.annotation):
                        non_collection_attrs.add(aname)
                elif isinstance(sub, ast.Assign):
                    for tgt in sub.targets:
                        if (
                            isinstance(tgt, ast.Attribute)
                            and isinstance(tgt.value, ast.Name)
                            and tgt.value.id == "self"
                        ):
                            aname = tgt.attr
                            if _is_immutable_wrapper_call(sub.value):
                                immutable_attrs.add(aname)
                            elif _is_mutable_container_value(sub.value):
                                mutable_attrs.add(aname)
                            elif isinstance(sub.value, ast.Name):
                                if param_mut.get(sub.value.id, False):
                                    mutable_attrs.add(aname)
                                elif param_non_coll.get(sub.value.id, False):
                                    non_collection_attrs.add(aname)

    # Second pass: infer unannotated collection attributes from collection-specific
    # mutating methods or subscript writes, skipping explicitly non-collection attrs.
    for stmt in cls_node.body:
        if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if stmt.name in ("__init__", "__post_init__"):
            continue
        for sub in _iter_scope_nodes(stmt.body, skip_nested_defs=True):
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                if sub.func.attr in COLLECTION_SPECIFIC_MUTATING_METHODS:
                    root, attrs = _extract_attr_chain(sub.func.value)
                    if (
                        root == "self"
                        and len(attrs) == 1
                        and attrs[0] not in non_collection_attrs
                        and attrs[0] not in immutable_attrs
                    ):
                        mutable_attrs.add(attrs[0])
            elif isinstance(sub, ast.Assign):
                for tgt in sub.targets:
                    if isinstance(tgt, ast.Subscript):
                        root, attrs = _extract_attr_chain(tgt.value)
                        if (
                            root == "self"
                            and len(attrs) == 1
                            and attrs[0] not in non_collection_attrs
                            and attrs[0] not in immutable_attrs
                        ):
                            mutable_attrs.add(attrs[0])

    return mutable_attrs - immutable_attrs - non_collection_attrs


def _resolve_leaked_collection_expr(
    expr: ast.expr | None,
    aliases: dict[str, str],
    mutable_attrs: set[str],
) -> str | None:
    """Resolves expr to a leaked `self.<attr>` name via direct, alias, or container."""
    if expr is None:
        return None
    if (
        isinstance(expr, ast.Attribute)
        and isinstance(expr.value, ast.Name)
        and expr.value.id == "self"
    ):
        return expr.attr if expr.attr in mutable_attrs else None
    if isinstance(expr, ast.Name):
        return aliases.get(expr.id)
    if isinstance(expr, ast.NamedExpr):
        leaked = _resolve_leaked_collection_expr(
            expr.value, aliases, mutable_attrs
        )
        if isinstance(expr.target, ast.Name):
            if leaked is not None:
                aliases[expr.target.id] = leaked
            else:
                aliases.pop(expr.target.id, None)
        return leaked
    if isinstance(expr, ast.BoolOp) and isinstance(expr.op, ast.Or):
        for val in expr.values:
            found = _resolve_leaked_collection_expr(val, aliases, mutable_attrs)
            if found is not None:
                return found
        return None
    if isinstance(expr, ast.IfExp):
        body_leak = _resolve_leaked_collection_expr(
            expr.body, aliases, mutable_attrs
        )
        if body_leak is not None:
            return body_leak
        return _resolve_leaked_collection_expr(
            expr.orelse, aliases, mutable_attrs
        )
    if isinstance(expr, (ast.Tuple, ast.List)):
        for elt in expr.elts:
            # Starred unpacking (`[*self._items]`, `(*self._items,)`) creates a
            # shallow copy rather than exposing the underlying mutable reference.
            if isinstance(elt, ast.Starred):
                continue
            found = _resolve_leaked_collection_expr(elt, aliases, mutable_attrs)
            if found is not None:
                return found
        return None
    if isinstance(expr, ast.Dict):
        for k_node, v_node in zip(expr.keys, expr.values):
            # Dict unpacking (`{**self._map}`) creates a shallow copy.
            if k_node is None:
                continue
            found = _resolve_leaked_collection_expr(
                v_node, aliases, mutable_attrs
            )
            if found is not None:
                return found
        return None
    return None


def _clear_target_aliases(target: ast.expr, aliases: dict[str, str]) -> None:
    """Clears all variable names bound inside an unpacking target."""
    if isinstance(target, ast.Name):
        aliases.pop(target.id, None)
    elif isinstance(target, ast.Starred):
        _clear_target_aliases(target.value, aliases)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            _clear_target_aliases(elt, aliases)


def _bind_target_aliases(
    target: ast.expr,
    value: ast.expr,
    prev_aliases: dict[str, str],
    aliases: dict[str, str],
    mutable_attrs: set[str],
) -> None:
    """Binds direct or positional tuple/list unpacking aliases accurately."""
    if isinstance(target, ast.Name):
        leaked = _resolve_leaked_collection_expr(
            value, prev_aliases, mutable_attrs
        )
        if leaked is not None:
            aliases[target.id] = leaked
        else:
            aliases.pop(target.id, None)
    elif isinstance(target, (ast.Tuple, ast.List)):
        if (
            isinstance(value, (ast.Tuple, ast.List))
            and not any(isinstance(e, ast.Starred) for e in target.elts)
            and not any(isinstance(e, ast.Starred) for e in value.elts)
            and len(target.elts) == len(value.elts)
        ):
            for t_elt, v_elt in zip(target.elts, value.elts):
                _bind_target_aliases(
                    t_elt, v_elt, prev_aliases, aliases, mutable_attrs
                )
        else:
            _clear_target_aliases(target, aliases)


def _stmts_always_exit(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True if stmts unconditionally terminate control flow."""
    for s in stmts:
        if isinstance(s, (ast.Return, ast.Raise)):
            return True
        if isinstance(s, ast.If) and s.orelse:
            if _stmts_always_exit(s.body) and _stmts_always_exit(s.orelse):
                return True
    return False


def _merge_alias_envs(
    envs: Sequence[dict[str, str]],
) -> dict[str, str]:
    """Merges post-branch alias environments conservatively (may-alias union)."""
    merged: dict[str, str] = {}
    for env in envs:
        for var, attr in env.items():
            if var not in merged:
                merged[var] = attr
    return merged


def _find_leaked_collection_return(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    mutable_attrs: set[str],
) -> tuple[ast.AST, str] | None:
    """Walks a getter body tracking intra-method aliases, returns, and yields."""
    for s in stmts:
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(s, ast.Return):
            leaked = _resolve_leaked_collection_expr(
                s.value, aliases, mutable_attrs
            )
            if leaked is not None:
                return s, leaked
            return None
        if isinstance(s, ast.Expr):
            # Flag `yield self._items` while preserving safe `yield from self._items`.
            if isinstance(s.value, ast.Yield):
                leaked = _resolve_leaked_collection_expr(
                    s.value.value, aliases, mutable_attrs
                )
                if leaked is not None:
                    return s.value, leaked
        elif isinstance(s, ast.Assign):
            if isinstance(s.value, ast.Yield):
                leaked = _resolve_leaked_collection_expr(
                    s.value.value, aliases, mutable_attrs
                )
                if leaked is not None:
                    return s.value, leaked
                for tgt in s.targets:
                    _clear_target_aliases(tgt, aliases)
                continue
            prev_aliases = dict(aliases)
            for tgt in s.targets:
                _bind_target_aliases(
                    tgt, s.value, prev_aliases, aliases, mutable_attrs
                )
        elif isinstance(s, ast.AnnAssign):
            if s.value is not None:
                if isinstance(s.value, ast.Yield):
                    leaked = _resolve_leaked_collection_expr(
                        s.value.value, aliases, mutable_attrs
                    )
                    if leaked is not None:
                        return s.value, leaked
                    _clear_target_aliases(s.target, aliases)
                    continue
                if isinstance(s.target, ast.Name):
                    leaked = _resolve_leaked_collection_expr(
                        s.value, aliases, mutable_attrs
                    )
                    if leaked is not None:
                        aliases[s.target.id] = leaked
                    else:
                        aliases.pop(s.target.id, None)
        elif isinstance(s, ast.Delete):
            for tgt in s.targets:
                if isinstance(tgt, ast.Name):
                    aliases.pop(tgt.id, None)
        elif isinstance(s, ast.If):
            _resolve_leaked_collection_expr(s.test, aliases, mutable_attrs)
            body_env = dict(aliases)
            hit = _find_leaked_collection_return(
                s.body, body_env, mutable_attrs
            )
            if hit is not None:
                return hit
            else_env = dict(aliases)
            hit = _find_leaked_collection_return(
                s.orelse, else_env, mutable_attrs
            )
            if hit is not None:
                return hit
            body_exits = _stmts_always_exit(s.body)
            else_exits = _stmts_always_exit(s.orelse)
            if body_exits and not else_exits:
                aliases.clear()
                aliases.update(else_env)
            elif else_exits and not body_exits:
                aliases.clear()
                aliases.update(body_env)
            else:
                merged = _merge_alias_envs((body_env, else_env))
                aliases.clear()
                aliases.update(merged)
        elif isinstance(s, (ast.For, ast.AsyncFor, ast.While)):
            body_env = dict(aliases)
            hit = _find_leaked_collection_return(
                s.body, body_env, mutable_attrs
            )
            if hit is not None:
                return hit
            else_env = dict(aliases)
            hit = _find_leaked_collection_return(
                s.orelse, else_env, mutable_attrs
            )
            if hit is not None:
                return hit
            merged = _merge_alias_envs((aliases, body_env, else_env))
            aliases.clear()
            aliases.update(merged)
        elif isinstance(s, (ast.With, ast.AsyncWith)):
            for item in s.items:
                leaked = _resolve_leaked_collection_expr(
                    item.context_expr, aliases, mutable_attrs
                )
                if isinstance(item.optional_vars, ast.Name):
                    if leaked is not None:
                        aliases[item.optional_vars.id] = leaked
                    else:
                        aliases.pop(item.optional_vars.id, None)
            hit = _find_leaked_collection_return(s.body, aliases, mutable_attrs)
            if hit is not None:
                return hit
        elif isinstance(s, (ast.Try, ast.TryStar)):
            pre = dict(aliases)
            try_env = dict(pre)
            hit = _find_leaked_collection_return(s.body, try_env, mutable_attrs)
            if hit is not None:
                return hit
            branch_envs: list[dict[str, str]] = []
            if not _stmts_always_exit(s.body):
                else_env = dict(try_env)
                hit = _find_leaked_collection_return(
                    s.orelse, else_env, mutable_attrs
                )
                if hit is not None:
                    return hit
                if not _stmts_always_exit(s.orelse):
                    branch_envs.append(else_env)
            for handler in s.handlers:
                h_env = dict(pre)
                hit = _find_leaked_collection_return(
                    handler.body, h_env, mutable_attrs
                )
                if hit is not None:
                    return hit
                if not _stmts_always_exit(handler.body):
                    branch_envs.append(h_env)
            if branch_envs:
                merged = _merge_alias_envs(branch_envs)
                aliases.clear()
                aliases.update(merged)
            if s.finalbody:
                hit = _find_leaked_collection_return(
                    s.finalbody, aliases, mutable_attrs
                )
                if hit is not None:
                    return hit
        elif isinstance(s, ast.Match):
            pre = dict(aliases)
            branch_envs = []
            for case in s.cases:
                c_env = dict(pre)
                hit = _find_leaked_collection_return(
                    case.body, c_env, mutable_attrs
                )
                if hit is not None:
                    return hit
                if not _stmts_always_exit(case.body):
                    branch_envs.append(c_env)
            if branch_envs:
                merged = _merge_alias_envs(branch_envs)
                aliases.clear()
                aliases.update(merged)
    return None


def _audit_ddd03_encapsulated_collections(
    tree: ast.Module,
    rel_posix: str,
) -> list[Finding]:
    """Audits DDD03: getters/properties leaking internal mutable collections."""
    findings: list[Finding] = []

    for node in _iter_all_nodes(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        mutable_attrs = _collect_mutable_collection_attrs(node)
        if not mutable_attrs:
            continue

        for stmt in node.body:
            if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if stmt.name.startswith("_"):
                continue

            is_property = any(
                (isinstance(d, ast.Name) and d.id in ("property", "cached_property"))
                or (
                    isinstance(d, ast.Attribute)
                    and d.attr in ("property", "cached_property")
                )
                for d in stmt.decorator_list
            )
            is_getter_method = stmt.name.startswith("get_") or (
                len(stmt.args.args) <= 1
                and len(stmt.args.posonlyargs) == 0
                and len(stmt.args.kwonlyargs) == 0
            )
            if not (is_property or is_getter_method):
                continue

            hit = _find_leaked_collection_return(stmt.body, {}, mutable_attrs)
            if hit is not None:
                hit_node, leaked_attr = hit
                hit_ln = getattr(hit_node, "lineno", stmt.lineno) or stmt.lineno
                end_ln = getattr(hit_node, "end_lineno", hit_ln) or hit_ln
                verb = "yields" if isinstance(hit_node, ast.Yield) else "returns"
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="DDD03",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_posix}:{hit_ln}",
                        message=(
                            f"{node.name}.{stmt.name} {verb} mutable "
                            f"collection `self.{leaked_attr}` without copying "
                            "or immutable wrapping, breaching Encapsulated Collection."
                        ),
                        instruction=(
                            f"Return a read-only view or defensive copy such as "
                            f"`tuple(self.{leaked_attr})`, "
                            f"`frozenset(self.{leaked_attr})`, "
                            f"`MappingProxyType(self.{leaked_attr})`, or "
                            f"`self.{leaked_attr}.copy()`."
                        ),
                        span_start=hit_ln,
                        span_end=end_ln,
                    )
                )

    return findings


def _is_domain_module_for_ddd04(
    rel_posix: str,
    target_raw: pathlib.Path,
    context_map: ContextMapManifest | None,
) -> bool:
    """Returns True if rel_posix is a domain entity module for DDD04(a)."""
    norm = _normalize_posix(rel_posix)
    if context_map is not None:
        if context_map.domain_paths and _file_matches_rules(
            norm, context_map.domain_paths
        ):
            return True
        for ctx in context_map.contexts:
            for agg in ctx.aggregates:
                if _file_matches_rule(norm, agg.root) or _file_matches_rules(
                    norm, agg.internal_modules
                ):
                    return True

    parts = [p.lower() for p in norm.split("/") if p]
    dir_parts = parts[:-1]
    stem = parts[-1][:-3] if parts and parts[-1].endswith(".py") else (
        parts[-1] if parts else ""
    )
    if any(seg in DEFAULT_DOMAIN_DIRS for seg in dir_parts):
        return True
    if stem in DEFAULT_DOMAIN_STEMS:
        return True

    # Support single-file CLI invocation like `check_domain_boundaries.py domain/order.py`.
    raw_parts = [p.lower() for p in target_raw.parts[:-1]]
    if any(seg in DEFAULT_DOMAIN_DIRS for seg in raw_parts):
        return True

    # Context-mapped non-service/non-adapter modules also qualify as domain modules.
    if context_map is not None:
        ctx = _find_context_for_file(norm, context_map)
        if ctx is not None and not any(seg in NON_DOMAIN_DIRS for seg in dir_parts):
            return True

    return False


def _is_trivial_body_getter(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True if method body is only a trivial return of `self.<attr>`."""
    effective = [
        s
        for s in stmts
        if not (
            isinstance(s, ast.Expr)
            and isinstance(s.value, ast.Constant)
            and isinstance(s.value.value, str)
        )
    ]
    if len(effective) != 1:
        return False
    only = effective[0]
    if isinstance(only, ast.Pass):
        return True
    if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant):
        if only.value.value is Ellipsis:
            return True
    if not isinstance(only, ast.Return) or only.value is None:
        return False
    val = only.value
    if (
        isinstance(val, ast.Attribute)
        and isinstance(val.value, ast.Name)
        and val.value.id == "self"
    ):
        return True
    # Defensive copy getter like `return tuple(self._items)` or `return self._items.copy()`.
    if isinstance(val, ast.Call):
        if (
            isinstance(val.func, ast.Attribute)
            and val.func.attr == "copy"
            and not val.args
            and isinstance(val.func.value, ast.Attribute)
            and isinstance(val.func.value.value, ast.Name)
            and val.func.value.value.id == "self"
        ):
            return True
        fn_leaf = _last_name_of_expr(val.func)
        if (
            fn_leaf
            in ("tuple", "frozenset", "list", "dict", "set", "MappingProxyType", "copy", "deepcopy")
            and len(val.args) == 1
            and isinstance(val.args[0], ast.Attribute)
            and isinstance(val.args[0].value, ast.Name)
            and val.args[0].value.id == "self"
        ):
            return True
    if (
        isinstance(val, ast.Subscript)
        and isinstance(val.slice, ast.Slice)
        and isinstance(val.value, ast.Attribute)
        and isinstance(val.value.value, ast.Name)
        and val.value.value.id == "self"
    ):
        return True
    return False


def _is_trivial_body_setter(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True if method body only assigns `self.<attr> = <param>`."""
    effective = [
        s
        for s in stmts
        if not (
            isinstance(s, ast.Expr)
            and isinstance(s.value, ast.Constant)
            and isinstance(s.value.value, str)
        )
    ]
    if len(effective) == 2 and isinstance(effective[1], ast.Return):
        if effective[1].value is None or (
            isinstance(effective[1].value, ast.Constant)
            and effective[1].value.value is None
        ):
            effective = [effective[0]]
    if len(effective) != 1:
        return False
    only = effective[0]
    if isinstance(only, ast.Assign) and len(only.targets) == 1:
        tgt = only.targets[0]
        if (
            isinstance(tgt, ast.Attribute)
            and isinstance(tgt.value, ast.Name)
            and tgt.value.id == "self"
            and isinstance(only.value, ast.Name)
        ):
            return True
    return False


def _is_stub_body(stmts: Sequence[ast.stmt]) -> bool:
    """Returns True if method body is empty/stub (`pass` or `...`)."""
    effective = [
        s
        for s in stmts
        if not (
            isinstance(s, ast.Expr)
            and isinstance(s.value, ast.Constant)
            and isinstance(s.value.value, str)
        )
    ]
    if not effective:
        return True
    if len(effective) == 1:
        only = effective[0]
        if isinstance(only, ast.Pass):
            return True
        if (
            isinstance(only, ast.Expr)
            and isinstance(only.value, ast.Constant)
            and only.value.value is Ellipsis
        ):
            return True
    return False


def _count_entity_fields(cls_node: ast.ClassDef) -> set[str]:
    """Counts distinct data fields declared on cls_node or in __init__."""
    fields: set[str] = set()
    for stmt in cls_node.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            fname = stmt.target.id
            if fname in CLASS_METADATA_ATTRS or fname.startswith("__"):
                continue
            outer = _last_name_of_expr(stmt.annotation)
            if outer == "ClassVar":
                continue
            fields.add(fname)
        elif isinstance(stmt, ast.FunctionDef) and stmt.name == "__init__":
            for sub in _iter_scope_nodes(stmt.body, skip_nested_defs=True):
                if isinstance(sub, ast.Assign):
                    for tgt in sub.targets:
                        if (
                            isinstance(tgt, ast.Attribute)
                            and isinstance(tgt.value, ast.Name)
                            and tgt.value.id == "self"
                            and not tgt.attr.startswith("__")
                        ):
                            fields.add(tgt.attr)
                elif (
                    isinstance(sub, ast.AnnAssign)
                    and isinstance(sub.target, ast.Attribute)
                    and isinstance(sub.target.value, ast.Name)
                    and sub.target.value.id == "self"
                    and not sub.target.attr.startswith("__")
                ):
                    fields.add(sub.target.attr)
    return fields


def _count_domain_behavior_methods(cls_node: ast.ClassDef) -> int:
    """Counts non-trivial domain behavior methods on cls_node."""
    count = 0
    for stmt in cls_node.body:
        if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        name = stmt.name
        if name.startswith("__") and name.endswith("__"):
            continue
        if name in TRIVIAL_SERIALIZATION_METHODS:
            continue
        if _is_stub_body(stmt.body):
            continue

        is_setter_dec = any(
            isinstance(d, ast.Attribute) and d.attr in ("setter", "deleter")
            for d in stmt.decorator_list
        )
        if is_setter_dec:
            continue

        is_prop = any(
            (isinstance(d, ast.Name) and d.id in ("property", "cached_property"))
            or (
                isinstance(d, ast.Attribute)
                and d.attr in ("property", "cached_property")
            )
            for d in stmt.decorator_list
        )
        if is_prop and _is_trivial_body_getter(stmt.body):
            continue
        if name.startswith("get_") and _is_trivial_body_getter(stmt.body):
            continue
        if name.startswith("set_") and _is_trivial_body_setter(stmt.body):
            continue

        count += 1
    return count


def _audit_ddd04_anemic_model(
    tree: ast.Module,
    source_lines: Sequence[str],
    rel_posix: str,
    target_raw: pathlib.Path,
    context_map: ContextMapManifest | None,
    anemic_min_fields: int,
) -> list[Finding]:
    """Audits DDD04: data-only domain entities and mutating procedural services."""
    findings: list[Finding] = []
    in_domain_module = _is_domain_module_for_ddd04(
        rel_posix, target_raw, context_map
    )
    in_vo_module = _is_value_object_module(rel_posix, context_map)

    declared_entity_names: set[str] = set()
    if context_map is not None:
        for ctx in context_map.contexts:
            for agg in ctx.aggregates:
                declared_entity_names.add(agg.name)
                declared_entity_names.update(agg.internal_entities)

    for node in _iter_all_nodes(tree):
        if not isinstance(node, ast.ClassDef):
            continue

        # (b) Procedural *Service / *Manager / *Processor directly mutating >=2
        # attributes on a passed entity parameter.
        if node.name.endswith(PROCEDURAL_SERVICE_SUFFIXES):
            for stmt in node.body:
                if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if stmt.name.startswith("__") and stmt.name.endswith("__"):
                    continue
                if _has_allow_comment(stmt, source_lines, ALLOW_ANEMIC_RE):
                    continue
                if _has_allow_comment(node, source_lines, ALLOW_ANEMIC_RE):
                    continue

                param_names = {
                    arg.arg
                    for arg in (
                        *stmt.args.posonlyargs,
                        *stmt.args.args,
                        *stmt.args.kwonlyargs,
                    )
                    if arg.arg not in ("self", "cls")
                    and arg.arg not in FRAMEWORK_ROOT_NAMES
                }
                if not param_names:
                    continue

                mutated_attrs: dict[str, set[str]] = {}
                mutated_lines: dict[str, list[int]] = {}
                for sub in _iter_scope_nodes(stmt.body, skip_nested_defs=True):
                    targets: list[ast.expr] = []
                    if isinstance(sub, ast.Assign):
                        targets.extend(sub.targets)
                    elif isinstance(sub, (ast.AugAssign, ast.AnnAssign)):
                        targets.append(sub.target)
                    for tgt in targets:
                        if (
                            isinstance(tgt, ast.Attribute)
                            and isinstance(tgt.value, ast.Name)
                            and tgt.value.id in param_names
                        ):
                            pname = tgt.value.id
                            mutated_attrs.setdefault(pname, set()).add(tgt.attr)
                            mutated_lines.setdefault(pname, []).append(sub.lineno)

                for pname, attrs in sorted(mutated_attrs.items()):
                    if len(attrs) >= 2:
                        lines = mutated_lines[pname]
                        span_s = min(lines)
                        span_e = max(lines)
                        attr_list = ", ".join(sorted(attrs))
                        findings.append(
                            Finding(
                                severity="WARNING",
                                code="DDD04",
                                wall="W3-MonolithLifecycle",
                                path=f"{rel_posix}:{stmt.lineno}",
                                message=(
                                    f"Procedural service method {node.name}.{stmt.name} "
                                    f"directly mutates {len(attrs)} attributes on "
                                    f"parameter {pname!r} ({attr_list}), indicating "
                                    "an Anemic Domain Model."
                                ),
                                instruction=(
                                    f"Move domain state transitions ({attr_list}) into "
                                    f"a behavior method on {pname!r} and keep "
                                    f"{node.name} as a thin coordinating service layer."
                                ),
                                span_start=min(stmt.lineno, span_s),
                                span_end=max(stmt.lineno, span_e),
                            )
                        )
            continue

        # (a) Non-exempt domain entity class with >= anemic_min_fields and 0 behaviors.
        is_declared_entity = node.name in declared_entity_names
        if not (in_domain_module or is_declared_entity):
            continue
        if _has_allow_comment(node, source_lines, ALLOW_ANEMIC_RE):
            continue
        if _is_value_object_class(node, in_vo_module):
            continue

        _, is_frozen_dc = _get_dataclass_decorator(node)
        if is_frozen_dc:
            continue

        bases = _get_base_names(node)
        if bases & ANEMIC_EXEMPT_BASES:
            continue
        if node.name.endswith(ANEMIC_EXEMPT_SUFFIXES):
            continue

        fields = _count_entity_fields(node)
        if len(fields) < anemic_min_fields:
            continue

        behavior_count = _count_domain_behavior_methods(node)
        if behavior_count == 0:
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DDD04",
                    wall="W3-MonolithLifecycle",
                    path=f"{rel_posix}:{node.lineno}",
                    message=(
                        f"Domain entity {node.name!r} defines {len(fields)} data "
                        f"fields (>= {anemic_min_fields}) with 0 non-trivial "
                        "domain behavior methods (Anemic Domain Model)."
                    ),
                    instruction=(
                        f"Move domain invariants, calculations, or state transitions "
                        f"onto {node.name!r}, make it an immutable Value Object, "
                        "or mark intentional read models with `# ddd: allow-anemic -- <reason>`."
                    ),
                    span_start=node.lineno,
                    span_end=end_ln,
                )
            )

    return findings


def _audit_ddd05_aggregate_boundaries(
    tree: ast.Module,
    rel_posix: str,
    context_map: ContextMapManifest | None,
) -> list[Finding]:
    """Audits DDD05: cross-aggregate nested collection mutations & internal leaks."""
    findings: list[Finding] = []

    all_aggregates: list[AggregateSpec] = []
    owning_aggregates: list[AggregateSpec] = []
    other_aggregate_token_seqs: list[tuple[str, ...]] = []
    if context_map is not None:
        for ctx in context_map.contexts:
            for agg in ctx.aggregates:
                all_aggregates.append(agg)
                if _file_matches_rule(rel_posix, agg.root):
                    owning_aggregates.append(agg)
        owning_names = {agg.name for agg in owning_aggregates}
        for agg in all_aggregates:
            if agg.name not in owning_names:
                toks = _split_ident_tokens(agg.name)
                if toks:
                    other_aggregate_token_seqs.append(toks)

    # Collect top-level imported module names to avoid flagging `sys.path.append`.
    imported_module_roots: set[str] = set()
    for node in _iter_all_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".", 1)[0]
                imported_module_roots.add(bound)

    # (b) Importing an aggregate's declared internal_entities or internal_modules
    # outside that aggregate's root file.
    if context_map is not None and all_aggregates:
        emitted_import_hits: set[tuple[int, str]] = set()
        ctx_by_name = {ctx.name: ctx for ctx in context_map.contexts}

        def check_agg_import(
            base_mod: str | None,
            alias_name: str | None,
            lineno: int,
            end_lineno: int,
        ) -> None:
            if base_mod is None:
                return
            if base_mod == "":
                if not alias_name or alias_name == "*":
                    return
                full_mod = alias_name
            else:
                full_mod = (
                    f"{base_mod}.{alias_name}"
                    if alias_name and alias_name != "*"
                    else base_mod
                )
            for agg in all_aggregates:
                if _file_matches_rule(rel_posix, agg.root):
                    continue
                hit_key_mod = (lineno, f"{agg.name}:{full_mod}")
                if agg.internal_modules and (
                    _module_matches_rules(base_mod, agg.internal_modules)
                    or _module_matches_rules(full_mod, agg.internal_modules)
                ):
                    if hit_key_mod not in emitted_import_hits:
                        emitted_import_hits.add(hit_key_mod)
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="DDD05",
                                wall="W1-Contract",
                                path=f"{rel_posix}:{lineno}",
                                message=(
                                    f"External module imports internal aggregate "
                                    f"module {full_mod!r} of aggregate {agg.name!r} "
                                    f"outside root {agg.root!r}."
                                ),
                                instruction=(
                                    f"Interact with aggregate {agg.name!r} strictly "
                                    f"through its Aggregate Root ({agg.root}) "
                                    "instead of importing internal modules."
                                ),
                                span_start=lineno,
                                span_end=end_lineno,
                            )
                        )
                    continue

                if alias_name and alias_name in agg.internal_entities:
                    owner_ctx = ctx_by_name.get(agg.context_name)
                    belongs_to_agg = _module_matches_rule(
                        base_mod, agg.root
                    ) or (
                        owner_ctx is not None
                        and _module_matches_rules(base_mod, owner_ctx.paths)
                    )
                    if belongs_to_agg:
                        hit_key_ent = (lineno, f"{agg.name}:{alias_name}")
                        if hit_key_ent not in emitted_import_hits:
                            emitted_import_hits.add(hit_key_ent)
                            findings.append(
                                Finding(
                                    severity="ERROR",
                                    code="DDD05",
                                    wall="W1-Contract",
                                    path=f"{rel_posix}:{lineno}",
                                    message=(
                                        f"External module imports internal child "
                                        f"entity {alias_name!r} of aggregate "
                                        f"{agg.name!r} outside root {agg.root!r}."
                                    ),
                                    instruction=(
                                        f"Keep child entity {alias_name!r} "
                                        f"encapsulated behind Aggregate Root "
                                        f"{agg.name!r} ({agg.root}) and invoke root methods."
                                    ),
                                    span_start=lineno,
                                    span_end=end_lineno,
                                )
                            )

        for node in _iter_all_nodes(tree):
            if isinstance(node, ast.Import):
                end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
                for alias in node.names:
                    check_agg_import(alias.name, None, node.lineno, end_ln)
            elif isinstance(node, ast.ImportFrom):
                end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
                resolved_base = _resolve_import_from_package(
                    rel_posix, node.level, node.module
                )
                if resolved_base is None:
                    continue
                for alias in node.names:
                    check_agg_import(
                        resolved_base, alias.name, node.lineno, end_ln
                    )

    # (a) External nested collection mutation (`order.line_items.append(...)`,
    # `self.order.line_items.append(...)`, `order.line_items[k] = v`,
    # `del order.line_items[k]`).
    def is_exempt_chain(root_name: str | None, attrs: list[str]) -> bool:
        if not attrs:
            return True
        if root_name is None:
            return False
        if root_name in imported_module_roots or root_name in FRAMEWORK_ROOT_NAMES:
            return True
        if root_name in ("self", "cls"):
            if len(attrs) == 1:
                return True
            if attrs[0].lstrip("_") in FRAMEWORK_ROOT_NAMES:
                return True
            return False
        # Mutations inside an Aggregate Root's own module targeting its own state pass.
        if owning_aggregates:
            root_tokens = _split_ident_tokens(root_name)
            if not any(
                _tokens_contain_subsequence(root_tokens, seq)
                for seq in other_aggregate_token_seqs
            ):
                return True
        return False

    emitted_mut_lines: set[tuple[int, str]] = set()

    def report_nested_mutation(
        target_expr: ast.expr,
        op_desc: str,
        lineno: int,
        end_lineno: int,
    ) -> None:
        root_name, attrs = _extract_attr_chain(target_expr)
        if is_exempt_chain(root_name, attrs):
            return
        chain_str = (
            f"{root_name}.{'.'.join(attrs)}"
            if root_name is not None
            else ".".join(attrs)
        )
        key = (lineno, chain_str)
        if key in emitted_mut_lines:
            return
        emitted_mut_lines.add(key)
        findings.append(
            Finding(
                severity="ERROR",
                code="DDD05",
                wall="W1-Contract",
                path=f"{rel_posix}:{lineno}",
                message=(
                    f"Direct cross-aggregate collection mutation `{chain_str}{op_desc}` "
                    "bypasses Aggregate Root invariant enforcement."
                ),
                instruction=(
                    f"Replace `{chain_str}{op_desc}` with a domain command method "
                    "on the owning Aggregate Root (for example, `order.add_line_item(...)`)."
                ),
                span_start=lineno,
                span_end=end_lineno,
            )
        )

    for node in _iter_all_nodes(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in MUTATING_COLLECTION_METHODS and isinstance(
                node.func.value, ast.Attribute
            ):
                end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
                report_nested_mutation(
                    node.func.value,
                    f".{node.func.attr}(...)",
                    node.lineno,
                    end_ln,
                )
        elif isinstance(node, ast.Assign):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            for tgt in node.targets:
                if isinstance(tgt, ast.Subscript) and isinstance(
                    tgt.value, ast.Attribute
                ):
                    report_nested_mutation(
                        tgt.value, "[...] = ...", node.lineno, end_ln
                    )
        elif isinstance(node, ast.AugAssign):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            op_sym = AUG_OP_SYMBOLS.get(type(node.op), "?=")
            if isinstance(node.target, ast.Subscript) and isinstance(
                node.target.value, ast.Attribute
            ):
                report_nested_mutation(
                    node.target.value, f"[...] {op_sym} ...", node.lineno, end_ln
                )
            elif isinstance(node.target, ast.Attribute) and (
                _is_mutable_container_value(node.value)
            ):
                report_nested_mutation(
                    node.target, f" {op_sym} ...", node.lineno, end_ln
                )
        elif isinstance(node, ast.Delete):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            for tgt in node.targets:
                if isinstance(tgt, ast.Subscript) and isinstance(
                    tgt.value, ast.Attribute
                ):
                    report_nested_mutation(
                        tgt.value, "[...] (del)", node.lineno, end_ln
                    )

    return findings


def _tokens_contain_subsequence(
    haystack: tuple[str, ...],
    needle: tuple[str, ...],
) -> bool:
    """Returns True if needle appears as a contiguous token slice in haystack."""
    n = len(needle)
    if n == 0 or n > len(haystack):
        return False
    for idx in range(len(haystack) - n + 1):
        if haystack[idx : idx + n] == needle:
            return True
    return False


def _audit_ddd06_glossary_manifest(glossary: GlossaryManifest) -> list[Finding]:
    """Audits DDD06(a): glossary.json missing or empty term definitions."""
    findings: list[Finding] = []
    if not glossary.has_terms_key or not glossary.terms:
        findings.append(
            Finding(
                severity="WARNING",
                code="DDD06",
                wall="W2-Parity",
                path=glossary.display_path,
                message=(
                    "Glossary is missing term definitions (`terms` is missing "
                    "or empty)."
                ),
                instruction=(
                    f"Populate `terms` in {glossary.display_path} with concise, "
                    "domain-expert-reviewed definitions for ubiquitous-language concepts."
                ),
            )
        )
        return findings

    for term, definition in sorted(glossary.terms.items()):
        if (
            not isinstance(term, str)
            or not term.strip()
            or not isinstance(definition, str)
            or not definition.strip()
        ):
            findings.append(
                Finding(
                    severity="WARNING",
                    code="DDD06",
                    wall="W2-Parity",
                    path=glossary.display_path,
                    message=(
                        f"Glossary term {term!r} is missing a non-empty definition."
                    ),
                    instruction=(
                        f"Add a concise ubiquitous-language definition for "
                        f"{term!r} in {glossary.display_path}."
                    ),
                )
            )
    return findings


def _audit_ddd06_module_identifiers(
    tree: ast.Module,
    rel_posix: str,
    glossary: GlossaryManifest,
    context_map: ContextMapManifest | None,
) -> list[Finding]:
    """Audits DDD06(b): banned/deprecated glossary synonyms in code identifiers."""
    findings: list[Finding] = []
    if not glossary.banned_synonyms:
        return findings

    # If glossary is scoped to a context present in context_map, limit to that context.
    if glossary.context is not None and context_map is not None:
        scoped_ctx = next(
            (c for c in context_map.contexts if c.name == glossary.context),
            None,
        )
        if scoped_ctx is not None and not _file_matches_rules(
            rel_posix, scoped_ctx.paths
        ):
            return findings

    emitted: set[tuple[int, str, str]] = set()

    def check_identifier(
        ident: str,
        kind: str,
        lineno: int,
        end_lineno: int,
    ) -> None:
        if not ident or (ident.startswith("__") and ident.endswith("__")):
            return
        ident_tokens = _split_ident_tokens(ident)
        if not ident_tokens:
            return
        for syn_key, syn_tokens, canonical in glossary.banned_synonyms:
            if _tokens_contain_subsequence(ident_tokens, syn_tokens):
                dedup = (lineno, ident, syn_key)
                if dedup in emitted:
                    continue
                emitted.add(dedup)
                findings.append(
                    Finding(
                        severity="WARNING",
                        code="DDD06",
                        wall="W2-Parity",
                        path=f"{rel_posix}:{lineno}",
                        message=(
                            f"{kind} {ident!r} uses banned glossary synonym "
                            f"{syn_key!r} (canonical term: {canonical!r})."
                        ),
                        instruction=(
                            f"Rename {ident!r} to use canonical ubiquitous-language "
                            f"term {canonical!r} defined in {glossary.display_path}."
                        ),
                        span_start=lineno,
                        span_end=end_lineno,
                    )
                )

    for node in _iter_all_nodes(tree):
        if isinstance(node, ast.ClassDef):
            check_identifier(node.name, "Class", node.lineno, node.lineno)
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(
                    stmt.target, ast.Name
                ):
                    end_ln = (
                        getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
                    )
                    check_identifier(
                        stmt.target.id, "Field", stmt.lineno, end_ln
                    )
                elif isinstance(stmt, ast.FunctionDef) and stmt.name == "__init__":
                    typed_params = {
                        arg.arg
                        for arg in (
                            *stmt.args.posonlyargs,
                            *stmt.args.args,
                            *stmt.args.kwonlyargs,
                        )
                        if arg.arg != "self" and arg.annotation is not None
                    }
                    for sub in _iter_scope_nodes(stmt.body, skip_nested_defs=True):
                        if (
                            isinstance(sub, ast.AnnAssign)
                            and isinstance(sub.target, ast.Attribute)
                            and isinstance(sub.target.value, ast.Name)
                            and sub.target.value.id == "self"
                        ):
                            end_ln = (
                                getattr(sub, "end_lineno", sub.lineno)
                                or sub.lineno
                            )
                            check_identifier(
                                sub.target.attr, "Field", sub.lineno, end_ln
                            )
                        elif isinstance(sub, ast.Assign):
                            for tgt in sub.targets:
                                if (
                                    isinstance(tgt, ast.Attribute)
                                    and isinstance(tgt.value, ast.Name)
                                    and tgt.value.id == "self"
                                    and isinstance(sub.value, ast.Name)
                                    and sub.value.id in typed_params
                                ):
                                    end_ln = (
                                        getattr(sub, "end_lineno", sub.lineno)
                                        or sub.lineno
                                    )
                                    check_identifier(
                                        tgt.attr, "Field", sub.lineno, end_ln
                                    )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            check_identifier(node.name, "Function", node.lineno, node.lineno)

    return findings


# ---------------------------------------------------------------------------
# Rendering, CLI Parsing & Orchestration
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
            "Read-only AST and manifest gate for DDD bounded contexts and "
            "domain modeling invariants (DDD01-DDD06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Repository root, source directory, or Python/JSON file to audit.",
    )
    parser.add_argument(
        "--context-map",
        help=(
            "Optional path to context_map.json (auto-discovered at "
            "<path>/context_map.json when omitted)."
        ),
    )
    parser.add_argument(
        "--glossary",
        help=(
            "Optional path to glossary.json (auto-discovered at "
            "<path>/glossary.json when omitted)."
        ),
    )
    parser.add_argument(
        "--anemic-min-fields",
        type=int,
        default=None,
        help=(
            "Minimum data fields before a behavior-free domain entity triggers "
            f"DDD04 (positive integer, default: {DEFAULT_ANEMIC_MIN_FIELDS})."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Scope Python AST checks (DDD01-DDD06) to changed files/lines "
            "while keeping glossary.json completeness checks active."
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
        help="Promote WARNING findings (DDD04, DDD06) to ERROR.",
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


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Audits the target path against all DDD01-DDD06 rules.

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
    if args.anemic_min_fields is not None and args.anemic_min_fields <= 0:
        raise FatalCliError(
            "INVALID_ARGUMENT",
            f"`--anemic-min-fields` must be a positive integer (got {args.anemic_min_fields}).",
            "Pass an integer >= 1 to --anemic-min-fields (for example, 3).",
        )

    _validate_base_ref(args.base_ref)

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
            "Pass a regular file or directory path to check_domain_boundaries.",
        )

    audited_root = target if target.is_dir() else target.parent

    # Resolve explicit or auto-discovered context_map.json and glossary.json.
    context_map: ContextMapManifest | None = None
    glossary: GlossaryManifest | None = None
    if args.context_map is not None:
        cm_cand = _resolve_cli_secondary_path(args.context_map, (audited_root,))
        cm_res = _check_symlink_escape(cm_cand, audited_root, "--context-map")
        cm_disp = _display_path_for(cm_res, target)
        context_map = _load_context_map(cm_res, cm_disp)
    elif target.is_dir():
        auto_cm = target / DEFAULT_CONTEXT_MAP_NAME
        if auto_cm.exists() or auto_cm.is_symlink():
            cm_res = _check_symlink_escape(
                auto_cm, audited_root, DEFAULT_CONTEXT_MAP_NAME
            )
            context_map = _load_context_map(cm_res, DEFAULT_CONTEXT_MAP_NAME)
    elif target.is_file() and target.suffix == ".json":
        if target.name == DEFAULT_GLOSSARY_NAME:
            glossary = _load_glossary(target, target.name)
        elif target.name == DEFAULT_CONTEXT_MAP_NAME:
            context_map = _load_context_map(target, target.name)
        else:
            probe_obj = _load_json_object(target, target.name, target.name)
            if "contexts" in probe_obj:
                context_map = _load_context_map(target, target.name)
            elif (
                "terms" in probe_obj
                or "banned_synonyms" in probe_obj
                or "deprecated_synonyms" in probe_obj
                or "glossary" in target.name.lower()
            ):
                glossary = _load_glossary(target, target.name)
            else:
                context_map = _load_context_map(target, target.name)

    # Resolve explicit or auto-discovered glossary.json.
    if args.glossary is not None:
        gl_cand = _resolve_cli_secondary_path(args.glossary, (audited_root,))
        gl_res = _check_symlink_escape(gl_cand, audited_root, "--glossary")
        gl_disp = _display_path_for(gl_res, target)
        glossary = _load_glossary(gl_res, gl_disp)
    elif target.is_dir():
        auto_gl = target / DEFAULT_GLOSSARY_NAME
        if auto_gl.exists() or auto_gl.is_symlink():
            gl_res = _check_symlink_escape(
                auto_gl, audited_root, DEFAULT_GLOSSARY_NAME
            )
            glossary = _load_glossary(gl_res, DEFAULT_GLOSSARY_NAME)

    # Effective threshold for DDD04.
    anemic_min_fields = (
        args.anemic_min_fields
        if args.anemic_min_fields is not None
        else (
            context_map.anemic_min_fields
            if context_map is not None and context_map.anemic_min_fields is not None
            else DEFAULT_ANEMIC_MIN_FIELDS
        )
    )

    # Anchor path display root for context_map path matching if auditing a subdir.
    path_anchor = target
    if context_map is not None:
        cm_root = context_map.path.parent.resolve()
        if target.is_file() or audited_root.is_relative_to(cm_root):
            path_anchor = cm_root

    audited_roots: list[pathlib.Path] = [target]
    diff_active = bool(args.diff_only or args.changed_files is not None)
    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, audited_roots)
    elif args.diff_only:
        diff_map = _collect_git_diff_for_roots(audited_roots, args.base_ref)

    checked_files: set[str] = set()
    all_findings: list[Finding] = []

    if context_map is not None:
        checked_files.add(context_map.display_path)

    # Manifest-wide glossary completeness check (DDD06a, stays active in --diff-only).
    if glossary is not None:
        checked_files.add(glossary.display_path)
        all_findings.extend(_audit_ddd06_glossary_manifest(glossary))

    # Source-code AST rules (DDD01-DDD06) on non-test .py files.
    all_py_files = _discover_py_files(target)
    prod_py_files: list[pathlib.Path] = []
    for fp in all_py_files:
        if target.is_dir() and fp.is_relative_to(target):
            if _has_skip_dir_component(fp.relative_to(target).parts):
                continue
        if _is_test_py_file(fp, target if target.is_dir() else None):
            continue
        prod_py_files.append(fp)

    for fp in prod_py_files:
        if diff_map is not None and fp not in diff_map:
            continue
        rel_display = _display_path_for(fp, target)
        rel_match = _display_path_for(fp, path_anchor, (target,))
        checked_files.add(rel_display)
        tree, source_lines = _parse_python_file(fp, rel_display)

        file_findings: list[Finding] = []
        if context_map is not None:
            file_findings.extend(_audit_ddd01_imports(tree, rel_match, context_map))
        file_findings.extend(
            _audit_ddd02_value_objects(tree, rel_match, context_map)
        )
        file_findings.extend(_audit_ddd03_encapsulated_collections(tree, rel_match))
        file_findings.extend(
            _audit_ddd04_anemic_model(
                tree,
                source_lines,
                rel_match,
                target_raw,
                context_map,
                anemic_min_fields,
            )
        )
        file_findings.extend(
            _audit_ddd05_aggregate_boundaries(tree, rel_match, context_map)
        )
        if glossary is not None:
            file_findings.extend(
                _audit_ddd06_module_identifiers(
                    tree, rel_match, glossary, context_map
                )
            )

        # Normalize displayed path to rel_display when target is a subdirectory.
        if rel_display != rel_match:
            normalized_findings: list[Finding] = []
            for f in file_findings:
                if f.path.startswith(f"{rel_match}:"):
                    suffix = f.path[len(rel_match) :]
                    normalized_findings.append(
                        dataclasses.replace(f, path=f"{rel_display}{suffix}")
                    )
                elif f.path == rel_match:
                    normalized_findings.append(
                        dataclasses.replace(f, path=rel_display)
                    )
                else:
                    normalized_findings.append(f)
            file_findings = normalized_findings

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

    final_findings.sort(
        key=lambda f: (
            f.path.split(":", 1)[0],
            f.span_start if f.span_start is not None else 0,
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
