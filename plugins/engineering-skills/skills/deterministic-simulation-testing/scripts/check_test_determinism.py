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
"""Audits Python tests and simulation modules for determinism invariants.

Enforces deterministic simulation and test-isolation rules DST01-DST06:
  DST01  Wall-clock time or blocking sleep coupling
  DST02  Unseeded global randomness (random.*, uuid4, os.urandom, secrets.*)
  DST03  Unisolated non-loopback network or external socket calls
  DST04  OS thread or process scheduling nondeterminism
  DST05  Missing explicit seed propagation or failure seed logging
  DST06  Shared mutable global state mutated across tests

Typical usage example:

    python3 -B scripts/check_test_determinism.py tests/ --strict --json
    python3 -B scripts/check_test_determinism.py sim/ --simulation-mode --json
    python3 -B scripts/check_test_determinism.py tests/ --diff-only --strict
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
from typing import NoReturn

TOOL_NAME = "check_test_determinism"

SKIP_DIRS: frozenset[str] = frozenset({
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
})

WALL_CLOCK_CALLS: frozenset[str] = frozenset({
    "time.sleep",
    "time.time",
    "time.monotonic",
    "time.perf_counter",
    "time.time_ns",
    "time.monotonic_ns",
    "time.perf_counter_ns",
    "time.process_time",
    "datetime.datetime.now",
    "datetime.datetime.utcnow",
    "datetime.datetime.today",
    "datetime.date.today",
})

GLOBAL_RANDOM_CALLS: frozenset[str] = frozenset({
    "random.random",
    "random.randint",
    "random.randrange",
    "random.choice",
    "random.choices",
    "random.sample",
    "random.shuffle",
    "random.uniform",
    "random.gauss",
    "random.normalvariate",
    "random.expovariate",
    "random.triangular",
    "random.getrandbits",
    "random.randbytes",
    "random.betavariate",
    "random.gammavariate",
    "random.lognormvariate",
    "random.paretovariate",
    "random.vonmisesvariate",
    "random.weibullvariate",
    "uuid.uuid4",
    "os.urandom",
    "secrets.token_bytes",
    "secrets.token_hex",
    "secrets.token_urlsafe",
    "secrets.choice",
    "secrets.randbelow",
    "secrets.randbits",
})

HTTP_CLIENT_METHODS: frozenset[str] = frozenset({
    "get",
    "post",
    "put",
    "delete",
    "patch",
    "head",
    "options",
    "request",
})

DIRECT_NETWORK_CALLS: frozenset[str] = frozenset(
    {f"requests.{m}" for m in HTTP_CLIENT_METHODS}
    | {f"httpx.{m}" for m in HTTP_CLIENT_METHODS}
    | {
        "urllib.request.urlopen",
        "socket.create_connection",
        "http.client.HTTPConnection",
        "http.client.HTTPSConnection",
    }
)

HTTP_SESSION_CTORS: frozenset[str] = frozenset({
    "requests.Session",
    "httpx.Client",
    "httpx.AsyncClient",
})

CONCURRENCY_CALLS: frozenset[str] = frozenset({
    "threading.Thread",
    "concurrent.futures.ThreadPoolExecutor",
    "concurrent.futures.ProcessPoolExecutor",
    "multiprocessing.Process",
})

SYNC_PRIMITIVE_CALLS: frozenset[str] = frozenset({
    "threading.Event",
    "threading.Barrier",
})

LOOPBACK_SERVER_IDENTIFIERS: frozenset[str] = frozenset({
    "HTTPServer",
    "ThreadingHTTPServer",
    "TCPServer",
    "ThreadingTCPServer",
    "WSGIServer",
    "serve_forever",
    "handle_request",
    "make_server",
})

MUTABLE_CONTAINER_CTORS: frozenset[str] = frozenset({
    "list",
    "dict",
    "set",
    "bytearray",
    "defaultdict",
    "collections.defaultdict",
    "deque",
    "collections.deque",
    "Counter",
    "collections.Counter",
    "OrderedDict",
    "collections.OrderedDict",
})

MUTATING_METHODS: frozenset[str] = frozenset({
    "append",
    "extend",
    "insert",
    "remove",
    "pop",
    "popitem",
    "clear",
    "sort",
    "reverse",
    "update",
    "setdefault",
    "add",
    "discard",
    "difference_update",
    "intersection_update",
    "symmetric_difference_update",
    "appendleft",
    "extendleft",
    "popleft",
    "rotate",
})

NONDETERMINISTIC_SEED_CALLS: frozenset[str] = frozenset(
    WALL_CLOCK_CALLS
    | GLOBAL_RANDOM_CALLS
    | {
        "os.getpid",
        "id",
    }
)

LOOPBACK_URL_PREFIX_RE = re.compile(
    r"^(?:https?|wss?)://(?:127\.0\.0\.1|localhost|\[::1\])(?::|/|\?|#|$)",
    re.IGNORECASE,
)

LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})

SIM_NAME_RE = re.compile(
    r"(?:^|[_./-])(?:sim|simulation|simulator|dst)(?:$|[_./-])",
    re.IGNORECASE,
)

FAULT_OR_SIM_FUNC_RE = re.compile(
    r"(?:^|[_-])(?:fault|sim|simulation|dst|chaos|fuzz|sweep|inject|partition|schedule)(?:$|[_-])",
    re.IGNORECASE,
)

DIFF_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents one determinism violation detected in a Python module.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, from `DST01` through `DST06`.
        wall: The verification category label for the finding.
        path: The portable relative POSIX path of the audited file.
        message: A human-readable description of the violation.
        instruction: A concrete remediation step for resolving the violation.
        span_start: The 1-based starting line number of the violating AST node.
        span_end: The 1-based ending line number of the violating AST node.
    """

    severity: str
    code: str
    wall: str
    path: str
    message: str
    instruction: str
    span_start: int
    span_end: int

    def to_dict(self) -> dict[str, str]:
        """Converts the finding to the shared CLI JSON report mapping.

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


class _RuntimeCliError(Exception):
    """Structured exit-2 runtime error."""

    def __init__(self, code: str, message: str, instruction: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.instruction = instruction


def _emit_error_payload(
    code: str,
    message: str,
    instruction: str,
    as_json: bool,
) -> None:
    """Writes a structured exit-2 error to stdout (JSON) or stderr (text)."""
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
        sys.stderr.write(f"ERROR [{code}]: {message}\n{instruction}\n")


class _JsonAwareArgumentParser(argparse.ArgumentParser):
    """ArgumentParser emitting JSON exit-2 errors whenever --json is present."""

    def error(self, message: str) -> NoReturn:
        wants_json = "--json" in sys.argv[1:]
        _emit_error_payload(
            code="CLI_USAGE_ERROR",
            message=message,
            instruction=(
                "Run with --help to inspect valid arguments and pass an "
                "existing Python file or directory."
            ),
            as_json=wants_json,
        )
        raise SystemExit(2)


def _attr_chain(node: ast.expr) -> list[str] | None:
    """Extracts a dotted identifier chain rooted at ast.Name, or None."""
    parts: list[str] = []
    cur: ast.expr = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return parts
    return None


def _collect_imports(stmts: Sequence[ast.stmt]) -> dict[str, str]:
    """Collects direct import aliases from a sequence of statements."""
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
                local_name = alias.asname or alias.name
                aliases[local_name] = f"{stmt.module}.{alias.name}"
    return aliases


def _collect_nested_imports(node: ast.AST) -> dict[str, str]:
    """Collects imports inside a function body (excluding nested defs/classes)."""
    aliases: dict[str, str] = {}
    stack: list[ast.AST] = list(reversed(getattr(node, "body", ())))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, (ast.Import, ast.ImportFrom)):
            aliases.update(_collect_imports([cur]))
            continue
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return aliases


def _collect_target_names(target: ast.expr, out: set[str]) -> None:
    """Collects bare ast.Name identifiers bound by an assignment target."""
    stack: list[ast.expr] = [target]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Name):
            out.add(cur.id)
        elif isinstance(cur, (ast.Tuple, ast.List)):
            stack.extend(reversed(cur.elts))
        elif isinstance(cur, ast.Starred):
            stack.append(cur.value)


def _analyze_function_scope(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[set[str], set[str], dict[str, ast.expr]]:
    """Returns (local_bindings, explicit_globals, local_exprs) for a function."""
    local_bindings: set[str] = set()
    explicit_globals: set[str] = set()
    local_exprs: dict[str, ast.expr] = {}

    args = func.args
    for arg in (
        *args.posonlyargs,
        *args.args,
        *args.kwonlyargs,
    ):
        local_bindings.add(arg.arg)
    if args.vararg:
        local_bindings.add(args.vararg.arg)
    if args.kwarg:
        local_bindings.add(args.kwarg.arg)

    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            local_bindings.add(cur.name)
            continue
        if isinstance(cur, ast.Global):
            explicit_globals.update(cur.names)
            continue
        if isinstance(cur, ast.Assign):
            for tgt in cur.targets:
                _collect_target_names(tgt, local_bindings)
                if isinstance(tgt, ast.Name):
                    local_exprs[tgt.id] = cur.value
        elif isinstance(cur, ast.AnnAssign):
            if cur.value is not None:
                _collect_target_names(cur.target, local_bindings)
                if isinstance(cur.target, ast.Name):
                    local_exprs[cur.target.id] = cur.value
        elif isinstance(cur, (ast.For, ast.AsyncFor)):
            _collect_target_names(cur.target, local_bindings)
        elif isinstance(cur, (ast.With, ast.AsyncWith)):
            for item in cur.items:
                if item.optional_vars is not None:
                    _collect_target_names(item.optional_vars, local_bindings)
                    if isinstance(item.optional_vars, ast.Name):
                        local_exprs[item.optional_vars.id] = item.context_expr
        elif isinstance(cur, ast.ExceptHandler):
            if cur.name:
                local_bindings.add(cur.name)
        elif isinstance(cur, ast.NamedExpr):
            local_bindings.add(cur.target.id)
            local_exprs[cur.target.id] = cur.value
        elif isinstance(cur, (ast.Import, ast.ImportFrom)):
            for name in _collect_imports([cur]):
                local_bindings.add(name)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))

    return local_bindings, explicit_globals, local_exprs


def _resolve_call_name(
    func_expr: ast.expr,
    aliases: dict[str, str],
    shadowed_imports: set[str],
) -> str | None:
    """Resolves a Call.func expression against active import aliases."""
    parts = _attr_chain(func_expr)
    if not parts:
        return None
    head = parts[0]
    if head in shadowed_imports:
        return None
    resolved_head = aliases.get(head)
    if resolved_head is None:
        return None
    return ".".join([resolved_head, *parts[1:]])


def _is_literal_zero(expr: ast.expr) -> bool:
    """Returns True only for numeric literal 0 or 0.0 (excluding bool)."""
    return (
        isinstance(expr, ast.Constant)
        and isinstance(expr.value, (int, float))
        and not isinstance(expr.value, bool)
        and expr.value == 0
    )


def _is_none_const(expr: ast.expr) -> bool:
    """Returns True if expr is the literal None."""
    return isinstance(expr, ast.Constant) and expr.value is None


def _leading_string_prefix(
    expr: ast.expr,
    local_exprs: dict[str, ast.expr],
    module_exprs: dict[str, ast.expr],
) -> str | None:
    """Extracts a leading constant string prefix from literals or f-strings."""
    cur: ast.expr | None = expr
    seen_vars: set[str] = set()
    while cur is not None:
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            return cur.value
        if isinstance(cur, ast.JoinedStr):
            if cur.values and isinstance(cur.values[0], ast.Constant):
                val = cur.values[0].value
                return val if isinstance(val, str) else None
            if cur.values and isinstance(cur.values[0], ast.FormattedValue):
                cur = cur.values[0].value
                continue
            return None
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, (ast.Add, ast.Mod)):
            cur = cur.left
            continue
        if (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Attribute)
            and cur.func.attr == "format"
        ):
            cur = cur.func.value
            continue
        if isinstance(cur, ast.Name):
            if cur.id in seen_vars or len(seen_vars) >= 8:
                return None
            seen_vars.add(cur.id)
            cur = local_exprs.get(cur.id) or module_exprs.get(cur.id)
            continue
        return None
    return None


def _is_loopback_host_expr(
    expr: ast.expr,
    local_exprs: dict[str, ast.expr],
    module_exprs: dict[str, ast.expr],
) -> bool:
    """Returns True if expr resolves statically to a loopback host literal."""
    cur: ast.expr | None = expr
    seen_vars: set[str] = set()
    while cur is not None:
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            return cur.value.strip().lower() in LOOPBACK_HOSTS
        if isinstance(cur, ast.Name):
            if cur.id in seen_vars or len(seen_vars) >= 8:
                return False
            seen_vars.add(cur.id)
            cur = local_exprs.get(cur.id) or module_exprs.get(cur.id)
            continue
        return False
    return False


def _is_loopback_network_call(
    resolved_name: str,
    call: ast.Call,
    aliases: dict[str, str],
    shadowed_imports: set[str],
    local_exprs: dict[str, ast.expr],
    module_exprs: dict[str, ast.expr],
) -> bool:
    """Checks whether a direct network call targets a loopback address."""
    kw_map = {kw.arg: kw.value for kw in call.keywords if kw.arg is not None}

    if resolved_name == "socket.create_connection":
        addr = kw_map.get("address") or (call.args[0] if call.args else None)
        if isinstance(addr, ast.Name):
            addr = local_exprs.get(addr.id) or module_exprs.get(addr.id)
        if isinstance(addr, (ast.Tuple, ast.List)) and addr.elts:
            return _is_loopback_host_expr(
                addr.elts[0], local_exprs, module_exprs
            )
        return False

    if resolved_name in (
        "http.client.HTTPConnection",
        "http.client.HTTPSConnection",
    ):
        host = kw_map.get("host") or (call.args[0] if call.args else None)
        if host is None:
            return False
        if _is_loopback_host_expr(host, local_exprs, module_exprs):
            return True
        prefix = _leading_string_prefix(host, local_exprs, module_exprs)
        return bool(
            prefix
            and re.match(
                r"^(?:127\.0\.0\.1|localhost|\[?::1\]?)(?::\d+)?$",
                prefix.strip(),
                re.IGNORECASE,
            )
        )

    url_expr: ast.expr | None = None
    if resolved_name.endswith(".request"):
        url_expr = kw_map.get("url") or (
            call.args[1] if len(call.args) >= 2 else None
        )
    else:
        url_expr = kw_map.get("url") or (call.args[0] if call.args else None)

    if url_expr is None:
        return False

    # Unwrap urllib.request.Request(url, ...)
    if isinstance(url_expr, ast.Call):
        inner = _resolve_call_name(url_expr.func, aliases, shadowed_imports)
        if inner == "urllib.request.Request":
            inner_kw = {
                kw.arg: kw.value
                for kw in url_expr.keywords
                if kw.arg is not None
            }
            url_expr = inner_kw.get("url") or (
                url_expr.args[0] if url_expr.args else None
            )
            if url_expr is None:
                return False

    prefix = _leading_string_prefix(url_expr, local_exprs, module_exprs)
    return bool(prefix and LOOPBACK_URL_PREFIX_RE.match(prefix))


def _is_mutable_container_expr(
    expr: ast.expr,
    aliases: dict[str, str],
) -> bool:
    """Returns True if expr constructs a mutable Python container."""
    if isinstance(
        expr,
        (
            ast.List,
            ast.Dict,
            ast.Set,
            ast.ListComp,
            ast.DictComp,
            ast.SetComp,
        ),
    ):
        return True
    if isinstance(expr, ast.Call):
        parts = _attr_chain(expr.func)
        if not parts:
            return False
        raw = ".".join(parts)
        if raw in MUTABLE_CONTAINER_CTORS:
            return True
        resolved_head = aliases.get(parts[0])
        if resolved_head:
            resolved = ".".join([resolved_head, *parts[1:]])
            return resolved in MUTABLE_CONTAINER_CTORS
    return False


def _subscript_root_name(node: ast.Subscript) -> str | None:
    """Returns root variable name for nested subscripts like CACHE['a']['b']."""
    cur: ast.expr = node.value
    while isinstance(cur, ast.Subscript):
        cur = cur.value
    return cur.id if isinstance(cur, ast.Name) else None


def _is_simulation_file(
    rel_path: str,
    context_dir_name: str | None = None,
) -> bool:
    """Returns True if filename or parent dir indicates a simulation module."""
    p = pathlib.PurePosixPath(rel_path)
    if SIM_NAME_RE.search(p.stem):
        return True
    sim_dirs = ("sim", "simulation", "simulator", "dst")
    if any(part.lower() in sim_dirs for part in p.parts[:-1]):
        return True
    return bool(context_dir_name and context_dir_name.lower() in sim_dirs)


def _node_contains_seed_reference(
    node: ast.AST,
    seed_vars: set[str],
    local_exprs: dict[str, ast.expr] | None = None,
) -> bool:
    """Checks if an AST node mentions 'seed' or references a seed variable."""
    pending: list[tuple[ast.AST, int]] = [(node, 0)]
    seen_vars: set[str] = set()
    while pending:
        cur_root, depth = pending.pop()
        for sub in ast.walk(cur_root):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                if "seed" in sub.value.lower():
                    return True
            elif isinstance(sub, ast.Name):
                if sub.id in seed_vars:
                    return True
                if (
                    local_exprs
                    and depth < 3
                    and sub.id in local_exprs
                    and sub.id not in seen_vars
                ):
                    seen_vars.add(sub.id)
                    pending.append((local_exprs[sub.id], depth + 1))
    return False


def _func_has_seed_repro_assertion(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    seed_vars: set[str],
    local_exprs: dict[str, ast.expr] | None = None,
) -> tuple[bool, bool]:
    """Returns (has_assertions, has_seed_in_failure_msg) for a function."""
    has_assertions = False
    has_seed_msg = False

    def has_seed_in_call_args(call: ast.Call) -> bool:
        return any(
            kw.arg == "seed"
            or _node_contains_seed_reference(kw.value, seed_vars, local_exprs)
            for kw in call.keywords
        ) or any(
            _node_contains_seed_reference(arg, seed_vars, local_exprs)
            for arg in call.args
        )

    stack: list[ast.AST] = list(reversed(func.body))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(cur, ast.Assert):
            has_assertions = True
            if cur.msg is not None and _node_contains_seed_reference(
                cur.msg, seed_vars, local_exprs
            ):
                has_seed_msg = True
        elif isinstance(cur, ast.Call):
            if isinstance(cur.func, ast.Attribute):
                attr = cur.func.attr
                if attr == "subTest":
                    if has_seed_in_call_args(cur):
                        has_seed_msg = True
                elif attr.startswith(("_assert", "assert")) or attr == "fail":
                    has_assertions = True
                    for kw in cur.keywords:
                        if kw.arg in ("msg", "seed") and (
                            kw.arg == "seed"
                            or _node_contains_seed_reference(
                                kw.value, seed_vars, local_exprs
                            )
                        ):
                            has_seed_msg = True
                    if attr == "fail" and cur.args:
                        if _node_contains_seed_reference(
                            cur.args[0], seed_vars, local_exprs
                        ):
                            has_seed_msg = True
                    elif attr.startswith("_assert"):
                        if has_seed_in_call_args(cur):
                            has_seed_msg = True
                    elif len(cur.args) >= 2 and attr in (
                        "assertTrue",
                        "assertFalse",
                        "assertIsNone",
                        "assertIsNotNone",
                    ):
                        if _node_contains_seed_reference(
                            cur.args[-1], seed_vars, local_exprs
                        ):
                            has_seed_msg = True
                    elif len(cur.args) >= 3 and attr in (
                        "assertEqual",
                        "assertNotEqual",
                        "assertIn",
                        "assertNotIn",
                        "assertGreater",
                        "assertGreaterEqual",
                        "assertLess",
                        "assertLessEqual",
                        "assertIs",
                        "assertIsNot",
                    ):
                        if _node_contains_seed_reference(
                            cur.args[-1], seed_vars, local_exprs
                        ):
                            has_seed_msg = True
                    elif not attr.startswith("assert") or attr.startswith(
                        "assert_"
                    ):
                        if has_seed_in_call_args(cur):
                            has_seed_msg = True
            elif isinstance(cur.func, ast.Name):
                fname = cur.func.id
                if fname.startswith(("assert_", "_assert")):
                    has_assertions = True
                    if has_seed_in_call_args(cur):
                        has_seed_msg = True
        elif isinstance(cur, ast.Raise) and cur.exc is not None:
            if isinstance(cur.exc, ast.Call):
                parts = _attr_chain(cur.exc.func)
                if parts and parts[-1] == "AssertionError":
                    has_assertions = True
                    if _node_contains_seed_reference(
                        cur.exc, seed_vars, local_exprs
                    ):
                        has_seed_msg = True
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))

    return has_assertions, has_seed_msg


def _has_synchronized_loopback_server(
    nodes: Sequence[ast.AST],
    aliases: dict[str, str],
    shadowed_imports: set[str],
    local_exprs: dict[str, ast.expr],
    module_exprs: dict[str, ast.expr],
) -> bool:
    """Checks for Event/Barrier + join() + loopback server in a test scope."""
    has_sync_primitive = False
    has_join = False
    has_server_context = False

    for root in nodes:
        for node in ast.walk(root):
            if isinstance(node, ast.Call):
                resolved = _resolve_call_name(
                    node.func, aliases, shadowed_imports
                )
                if resolved in SYNC_PRIMITIVE_CALLS:
                    has_sync_primitive = True
                parts = _attr_chain(node.func)
                if parts:
                    tail = parts[-1]
                    if tail in ("Event", "Barrier"):
                        has_sync_primitive = True
                    if tail == "join":
                        has_join = True
                    if tail in LOOPBACK_SERVER_IDENTIFIERS:
                        has_server_context = True
                    if any(p in LOOPBACK_SERVER_IDENTIFIERS for p in parts):
                        has_server_context = True
            elif isinstance(node, ast.Tuple) and len(node.elts) == 2:
                if _is_loopback_host_expr(
                    node.elts[0], local_exprs, module_exprs
                ):
                    has_server_context = True

    return has_sync_primitive and has_join and has_server_context


def _is_reproducible_seed_expr(
    expr: ast.expr,
    aliases: dict[str, str],
    shadowed_imports: set[str],
) -> bool:
    """Returns False if seed expression uses a nondeterministic call."""
    if _is_none_const(expr):
        return False
    for sub in ast.walk(expr):
        if isinstance(sub, ast.Call):
            resolved = _resolve_call_name(sub.func, aliases, shadowed_imports)
            if resolved in NONDETERMINISTIC_SEED_CALLS:
                return False
            parts = _attr_chain(sub.func)
            if parts and parts[-1] in ("id", "getpid", "urandom", "uuid4"):
                return False
    return True


def _iter_scope_nodes(root: ast.AST) -> list[ast.AST]:
    """Iterates AST nodes in a single lexical scope (stops at nested defs)."""
    collected: list[ast.AST] = []
    stack: list[ast.AST] = list(reversed(getattr(root, "body", ())))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        collected.append(cur)
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return collected


def _iter_nested_defs(
    stmts: Sequence[ast.stmt],
) -> list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
    """Finds direct child defs/classes inside a block, including control flow."""
    found: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef] = []
    stack: list[ast.AST] = list(reversed(stmts))
    while stack:
        cur = stack.pop()
        if isinstance(
            cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            found.append(cur)
            continue
        children = list(ast.iter_child_nodes(cur))
        stack.extend(reversed(children))
    return found


def _class_lifecycle_methods(
    cls: ast.ClassDef,
) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    """Returns setup/teardown lifecycle methods on a test class."""
    lifecycle = {
        "__init__",
        "setUp",
        "tearDown",
        "setUpClass",
        "tearDownClass",
        "asyncSetUp",
        "asyncTearDown",
    }
    return [
        stmt
        for stmt in cls.body
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef))
        and stmt.name in lifecycle
    ]


def _is_test_class(cls: ast.ClassDef) -> bool:
    """Returns True if cls is a unittest TestCase or Test* class."""
    if cls.name.startswith("Test"):
        return True
    for base in cls.bases:
        parts = _attr_chain(base)
        if parts and parts[-1].endswith("TestCase"):
            return True
    return False


def _collect_class_mutables(
    cls: ast.ClassDef,
    aliases: dict[str, str],
) -> set[str]:
    """Collects mutable containers declared directly on a class body."""
    mutables: set[str] = set()
    for stmt in cls.body:
        if isinstance(stmt, ast.Assign):
            if _is_mutable_container_expr(stmt.value, aliases):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        mutables.add(tgt.id)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            if isinstance(stmt.target, ast.Name) and _is_mutable_container_expr(
                stmt.value, aliases
            ):
                mutables.add(stmt.target.id)
    return mutables


def _collect_self_attr_shadows(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    cls_name: str,
) -> dict[str, int]:
    """Maps attr -> earliest line where self.<attr> is rebound to fresh state."""
    first_arg = func.args.args[0].arg if func.args.args else "self"
    shadows: dict[str, int] = {}
    for node in _iter_scope_nodes(func):
        targets: list[ast.expr] = []
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
            value = node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
            value = node.value
        if value is None:
            continue
        for tgt in targets:
            if (
                isinstance(tgt, ast.Attribute)
                and isinstance(tgt.value, ast.Name)
                and tgt.value.id == first_arg
            ):
                # Ignore no-op rebinding to the same class attribute alias.
                if (
                    isinstance(value, ast.Attribute)
                    and isinstance(value.value, ast.Name)
                    and value.value.id in (first_arg, "cls", cls_name)
                    and value.attr == tgt.attr
                ):
                    continue
                prev = shadows.get(tgt.attr)
                if prev is None or node.lineno < prev:
                    shadows[tgt.attr] = node.lineno
    return shadows


def _collect_setup_instance_shadows(cls: ast.ClassDef) -> set[str]:
    """Returns attributes freshly assigned on self in setUp/asyncSetUp/__init__."""
    shadows: set[str] = set()
    for stmt in cls.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
            stmt.name in ("__init__", "setUp", "asyncSetUp")
        ):
            shadows.update(_collect_self_attr_shadows(stmt, cls.name).keys())
    return shadows


def _subscript_root_attr(node: ast.Subscript) -> tuple[str, str] | None:
    """Returns (base_name, attr_name) for nested subscripts like self.X['k']."""
    cur: ast.expr = node.value
    while isinstance(cur, ast.Subscript):
        cur = cur.value
    if isinstance(cur, ast.Attribute) and isinstance(cur.value, ast.Name):
        return cur.value.id, cur.attr
    return None


def _is_classmethod(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Returns True if function carries a @classmethod decorator."""
    for dec in func.decorator_list:
        parts = _attr_chain(dec)
        if parts and parts[-1] == "classmethod":
            return True
    return False


def _audit_module(
    tree: ast.Module,
    rel_path: str,
    *,
    simulation_mode: bool,
    strict: bool,
    context_dir_name: str | None = None,
) -> list[Finding]:
    """Audits one parsed Python AST module for DST01-DST06 findings."""
    findings: list[Finding] = []
    is_sim_file = simulation_mode or _is_simulation_file(
        rel_path, context_dir_name=context_dir_name
    )

    module_aliases = _collect_imports(tree.body)
    module_mutables: set[str] = set()
    module_exprs: dict[str, ast.expr] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name):
                    module_exprs[tgt.id] = stmt.value
                    if _is_mutable_container_expr(stmt.value, module_aliases):
                        module_mutables.add(tgt.id)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            if isinstance(stmt.target, ast.Name):
                module_exprs[stmt.target.id] = stmt.value
                if _is_mutable_container_expr(stmt.value, module_aliases):
                    module_mutables.add(stmt.target.id)

    def add(
        *,
        severity: str,
        code: str,
        wall: str,
        lineno: int,
        span_start: int,
        span_end: int,
        message: str,
        instruction: str,
    ) -> None:
        eff_sev = "ERROR" if (strict and severity == "WARNING") else severity
        findings.append(
            Finding(
                severity=eff_sev,
                code=code,
                wall=wall,
                path=f"{rel_path}:{lineno}",
                message=message,
                instruction=instruction,
                span_start=span_start,
                span_end=max(span_start, span_end),
            )
        )

    def audit_calls_in_scope(
        scope_nodes: Sequence[ast.AST],
        aliases: dict[str, str],
        shadowed_imports: set[str],
        local_exprs: dict[str, ast.expr],
        enclosing_func: ast.FunctionDef | ast.AsyncFunctionDef | None,
        enclosing_class: ast.ClassDef | None,
    ) -> None:
        # Track variables holding HTTP sessions or Random instances in scope.
        http_session_vars: set[str] = set()
        random_instance_vars: set[str] = set()
        seeded_random_ctor_calls: list[ast.Call] = []
        seed_vars: set[str] = set()

        if enclosing_func is not None:
            for arg in (
                *enclosing_func.args.posonlyargs,
                *enclosing_func.args.args,
                *enclosing_func.args.kwonlyargs,
            ):
                if "seed" in arg.arg.lower():
                    seed_vars.add(arg.arg)

        for var_name, expr in local_exprs.items():
            if "seed" in var_name.lower():
                seed_vars.add(var_name)
            if isinstance(expr, ast.Call):
                resolved = _resolve_call_name(
                    expr.func, aliases, shadowed_imports
                )
                if resolved in HTTP_SESSION_CTORS:
                    http_session_vars.add(var_name)
                if resolved == "random.Random":
                    random_instance_vars.add(var_name)

        func_span_start = enclosing_func.lineno if enclosing_func else 1
        func_span_end = (
            (enclosing_func.end_lineno or enclosing_func.lineno)
            if enclosing_func
            else 1
        )

        # Pre-check synchronized loopback server eligibility once per scope.
        sync_loopback_ok: bool | None = None

        for node in scope_nodes:
            if not isinstance(node, ast.Call):
                continue
            call = node
            lineno = call.lineno
            end_lineno = call.end_lineno or lineno
            resolved = _resolve_call_name(call.func, aliases, shadowed_imports)

            # DST01: Wall-clock / blocking sleep coupling
            if resolved in WALL_CLOCK_CALLS:
                add(
                    severity="ERROR",
                    code="DST01",
                    wall="W3-MonolithLifecycle",
                    lineno=lineno,
                    span_start=lineno,
                    span_end=end_lineno,
                    message=(
                        f"Wall-clock or blocking sleep call `{resolved}()` "
                        "introduces timing nondeterminism."
                    ),
                    instruction=(
                        "Replace wall-clock time and sleeps with an injected "
                        "virtual tick Clock / step() loop or deterministic "
                        "event synchronization."
                    ),
                )
                continue

            if resolved == "asyncio.sleep":
                kw_map = {
                    kw.arg: kw.value
                    for kw in call.keywords
                    if kw.arg is not None
                }
                delay_arg = (
                    call.args[0] if call.args else kw_map.get("delay")
                )
                if delay_arg is None or not _is_literal_zero(delay_arg):
                    add(
                        severity="ERROR",
                        code="DST01",
                        wall="W3-MonolithLifecycle",
                        lineno=lineno,
                        span_start=lineno,
                        span_end=end_lineno,
                        message=(
                            "Non-zero or dynamic `asyncio.sleep(...)` "
                            "couples test progress to real elapsed time."
                        ),
                        instruction=(
                            "Replace non-zero asyncio.sleep delays with an "
                            "injected virtual tick Clock / step() loop or "
                            "use `asyncio.sleep(0)` only for zero-delay yield."
                        ),
                    )
                continue

            # DST02: Unseeded global randomness
            if resolved in GLOBAL_RANDOM_CALLS:
                add(
                    severity="ERROR",
                    code="DST02",
                    wall="W3-MonolithLifecycle",
                    lineno=lineno,
                    span_start=lineno,
                    span_end=end_lineno,
                    message=(
                        f"Global unseeded randomness call `{resolved}()` "
                        "breaks bit-for-bit replayability."
                    ),
                    instruction=(
                        "Inject a seeded random.Random(seed) instance and "
                        "avoid global RNG state."
                    ),
                )
                continue

            # DST03: Direct non-loopback network / external socket calls
            is_chained_session_call = (
                isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Call)
                and call.func.attr in HTTP_CLIENT_METHODS
                and _resolve_call_name(
                    call.func.value.func, aliases, shadowed_imports
                )
                in HTTP_SESSION_CTORS
            )
            is_session_http_call = (
                isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id in http_session_vars
                and call.func.attr in HTTP_CLIENT_METHODS
            ) or is_chained_session_call
            if resolved in DIRECT_NETWORK_CALLS or is_session_http_call:
                eff_name = (
                    resolved
                    if resolved in DIRECT_NETWORK_CALLS
                    else f"session.{call.func.attr}"  # type: ignore[union-attr]
                )
                if not _is_loopback_network_call(
                    eff_name,
                    call,
                    aliases,
                    shadowed_imports,
                    local_exprs,
                    module_exprs,
                ):
                    add(
                        severity="ERROR",
                        code="DST03",
                        wall="W5-AgentHarness",
                        lineno=lineno,
                        span_start=lineno,
                        span_end=end_lineno,
                        message=(
                            f"Direct non-loopback network call `{eff_name}()` "
                            "exposes tests to external network nondeterminism."
                        ),
                        instruction=(
                            "Route messages through an injectable simulated "
                            "network/transport boundary (or explicit hermetic "
                            "127.0.0.1:0 loopback test)."
                        ),
                    )
                continue

            # DST04: OS thread / process scheduling nondeterminism
            if resolved in CONCURRENCY_CALLS:
                if is_sim_file:
                    add(
                        severity="ERROR",
                        code="DST04",
                        wall="W3-MonolithLifecycle",
                        lineno=lineno,
                        span_start=lineno,
                        span_end=end_lineno,
                        message=(
                            f"OS concurrency primitive `{resolved}` is "
                            "forbidden in deterministic simulation mode."
                        ),
                        instruction=(
                            "Drive simulated actors/nodes from a "
                            "single-threaded tick loop so message "
                            "interleavings are bit-for-bit reproducible from "
                            "the seed."
                        ),
                    )
                    continue

                if resolved == "threading.Thread" and enclosing_func:
                    if sync_loopback_ok is None:
                        check_nodes: list[ast.AST] = [enclosing_func]
                        if enclosing_class is not None:
                            check_nodes.extend(
                                _class_lifecycle_methods(enclosing_class)
                            )
                        sync_loopback_ok = _has_synchronized_loopback_server(
                            check_nodes,
                            aliases,
                            shadowed_imports,
                            local_exprs,
                            module_exprs,
                        )
                    if not sync_loopback_ok:
                        add(
                            severity="ERROR",
                            code="DST04",
                            wall="W3-MonolithLifecycle",
                            lineno=lineno,
                            span_start=func_span_start,
                            span_end=func_span_end,
                            message=(
                                "Unsynchronized `threading.Thread` introduces "
                                "OS scheduler race nondeterminism."
                            ),
                            instruction=(
                                "Drive simulated actors/nodes from a "
                                "single-threaded tick loop, or synchronize "
                                "loopback server threads explicitly with "
                                "Event/Barrier plus join()."
                            ),
                        )
                else:
                    add(
                        severity="ERROR",
                        code="DST04",
                        wall="W3-MonolithLifecycle",
                        lineno=lineno,
                        span_start=(
                            func_span_start if enclosing_func else lineno
                        ),
                        span_end=(
                            func_span_end if enclosing_func else end_lineno
                        ),
                        message=(
                            f"OS concurrency primitive `{resolved}` introduces "
                            "scheduling nondeterminism."
                        ),
                        instruction=(
                            "Drive simulated actors/nodes from a "
                            "single-threaded tick loop so message "
                            "interleavings are bit-for-bit reproducible from "
                            "the seed."
                        ),
                    )
                continue

            # DST05: Missing explicit seed on Random(...) or seed(...)
            if resolved == "random.Random":
                kw_map = {
                    kw.arg: kw.value
                    for kw in call.keywords
                    if kw.arg is not None
                }
                seed_arg = (
                    call.args[0]
                    if call.args
                    else kw_map.get("x") or kw_map.get("a")
                )
                if seed_arg is None or not _is_reproducible_seed_expr(
                    seed_arg, aliases, shadowed_imports
                ):
                    add(
                        severity="ERROR",
                        code="DST05",
                        wall="W5-AgentHarness",
                        lineno=lineno,
                        span_start=lineno,
                        span_end=end_lineno,
                        message=(
                            "`random.Random(...)` instantiated without an "
                            "explicit deterministic seed."
                        ),
                        instruction=(
                            "Pass an explicit integer seed to "
                            "random.Random(seed) and include seed={seed} in "
                            "assertion failure messages."
                        ),
                    )
                else:
                    seeded_random_ctor_calls.append(call)
                    if isinstance(seed_arg, ast.Name):
                        seed_vars.add(seed_arg.id)
                continue

            is_random_instance_seed = (
                isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id in random_instance_vars
                and call.func.attr == "seed"
            )
            if resolved == "random.seed" or is_random_instance_seed:
                kw_map = {
                    kw.arg: kw.value
                    for kw in call.keywords
                    if kw.arg is not None
                }
                seed_arg = (
                    call.args[0] if call.args else kw_map.get("a")
                )
                if seed_arg is None or not _is_reproducible_seed_expr(
                    seed_arg, aliases, shadowed_imports
                ):
                    add(
                        severity="ERROR",
                        code="DST05",
                        wall="W5-AgentHarness",
                        lineno=lineno,
                        span_start=lineno,
                        span_end=end_lineno,
                        message=(
                            "`random.seed(...)` called without an explicit "
                            "deterministic seed."
                        ),
                        instruction=(
                            "Pass an explicit integer seed to "
                            "random.Random(seed) and include seed={seed} in "
                            "assertion failure messages."
                        ),
                    )
                continue

        # DST05 function-level check: any test_* or simulation/fault function
        # instantiating random.Random(seed) must propagate seed visibility in
        # assertion failure messages, subTest(seed=...), or assertion helpers.
        if enclosing_func is not None and seeded_random_ctor_calls:
            needs_seed_log = (
                enclosing_func.name.startswith("test_")
                or is_sim_file
                or bool(FAULT_OR_SIM_FUNC_RE.search(enclosing_func.name))
            )
            if needs_seed_log:
                has_assertions, has_seed_msg = _func_has_seed_repro_assertion(
                    enclosing_func, seed_vars, local_exprs
                )
                if has_assertions and not has_seed_msg:
                    first_call = seeded_random_ctor_calls[0]
                    add(
                        severity="ERROR",
                        code="DST05",
                        wall="W5-AgentHarness",
                        lineno=first_call.lineno,
                        span_start=func_span_start,
                        span_end=func_span_end,
                        message=(
                            f"Seeded test `{enclosing_func.name}` omits seed "
                            "context from assertion failure messages or "
                            "subTest(seed=...)."
                        ),
                        instruction=(
                            "Pass an explicit integer seed to "
                            "random.Random(seed) and include seed={seed} in "
                            "assertion failure messages (or subTest(seed=seed))."
                        ),
                    )

    class_mutables_by_name: dict[str, set[str]] = {}
    class_setup_shadows_by_name: dict[str, set[str]] = {}

    def audit_dst06_in_test_func(
        func: ast.FunctionDef | ast.AsyncFunctionDef,
        shadowed_names: set[str],
        explicit_globals: set[str],
        enclosing_class: ast.ClassDef | None,
        class_mutables: set[str],
        setup_instance_shadows: set[str],
    ) -> None:
        if not module_mutables and not class_mutables:
            return
        scope_nodes = _iter_scope_nodes(func)

        cls_name = enclosing_class.name if enclosing_class is not None else ""
        first_arg = func.args.args[0].arg if func.args.args else "self"
        is_cls_method = _is_classmethod(func)
        local_self_shadows = (
            _collect_self_attr_shadows(func, cls_name)
            if enclosing_class is not None and class_mutables
            else {}
        )

        def is_unshadowed_class_mutable(
            base: str, attr: str, lineno: int
        ) -> bool:
            if enclosing_class is None or attr not in class_mutables:
                return False
            if base == cls_name or base == "cls":
                return True
            if base == first_arg:
                if is_cls_method:
                    return True
                if attr in setup_instance_shadows:
                    return False
                rebind_line = local_self_shadows.get(attr)
                if rebind_line is not None and rebind_line < lineno:
                    return False
                return True
            return False

        for node in scope_nodes:
            if isinstance(node, ast.Call) and isinstance(
                node.func, ast.Attribute
            ):
                if node.func.attr not in MUTATING_METHODS:
                    continue
                if isinstance(node.func.value, ast.Name):
                    var = node.func.value.id
                    if var in module_mutables and var not in shadowed_names:
                        add(
                            severity="WARNING",
                            code="DST06",
                            wall="W3-MonolithLifecycle",
                            lineno=node.lineno,
                            span_start=node.lineno,
                            span_end=node.end_lineno or node.lineno,
                            message=(
                                f"Test `{func.name}` mutates module-level "
                                f"container `{var}.{node.func.attr}(...)`."
                            ),
                            instruction=(
                                "Instantiate fresh isolated state per "
                                "test/fixture (e.g., inside setUp() or a "
                                "factory helper) to guarantee order "
                                "independence."
                            ),
                        )
                elif isinstance(node.func.value, ast.Attribute) and isinstance(
                    node.func.value.value, ast.Name
                ):
                    base = node.func.value.value.id
                    attr = node.func.value.attr
                    if is_unshadowed_class_mutable(base, attr, node.lineno):
                        add(
                            severity="WARNING",
                            code="DST06",
                            wall="W3-MonolithLifecycle",
                            lineno=node.lineno,
                            span_start=node.lineno,
                            span_end=node.end_lineno or node.lineno,
                            message=(
                                f"Test `{func.name}` mutates class-level "
                                f"container `{base}.{attr}.{node.func.attr}(...)`."
                            ),
                            instruction=(
                                "Initialize fresh per-test instance state in "
                                "setUp() or a factory helper instead of "
                                "mutating shared TestCase class containers."
                            ),
                        )
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Subscript):
                        var = _subscript_root_name(tgt)
                        if (
                            var
                            and var in module_mutables
                            and var not in shadowed_names
                        ):
                            add(
                                severity="WARNING",
                                code="DST06",
                                wall="W3-MonolithLifecycle",
                                lineno=node.lineno,
                                span_start=node.lineno,
                                span_end=node.end_lineno or node.lineno,
                                message=(
                                    f"Test `{func.name}` mutates module-level "
                                    f"container `{var}[...]` via subscript."
                                ),
                                instruction=(
                                    "Instantiate fresh isolated state per "
                                    "test/fixture to guarantee order "
                                    "independence."
                                ),
                            )
                            continue
                        attr_root = _subscript_root_attr(tgt)
                        if attr_root and is_unshadowed_class_mutable(
                            attr_root[0], attr_root[1], node.lineno
                        ):
                            add(
                                severity="WARNING",
                                code="DST06",
                                wall="W3-MonolithLifecycle",
                                lineno=node.lineno,
                                span_start=node.lineno,
                                span_end=node.end_lineno or node.lineno,
                                message=(
                                    f"Test `{func.name}` mutates class-level "
                                    f"container `{attr_root[0]}.{attr_root[1]}[...]` "
                                    "via subscript."
                                ),
                                instruction=(
                                    "Initialize fresh per-test instance state "
                                    "in setUp() or a factory helper instead of "
                                    "mutating shared TestCase class containers."
                                ),
                            )
            elif isinstance(node, ast.AugAssign):
                if isinstance(node.target, ast.Subscript):
                    var = _subscript_root_name(node.target)
                    if (
                        var
                        and var in module_mutables
                        and var not in shadowed_names
                    ):
                        add(
                            severity="WARNING",
                            code="DST06",
                            wall="W3-MonolithLifecycle",
                            lineno=node.lineno,
                            span_start=node.lineno,
                            span_end=node.end_lineno or node.lineno,
                            message=(
                                f"Test `{func.name}` mutates module-level "
                                f"container `{var}[...]` in place."
                            ),
                            instruction=(
                                "Instantiate fresh isolated state per "
                                "test/fixture to guarantee order independence."
                            ),
                        )
                        continue
                    attr_root = _subscript_root_attr(node.target)
                    if attr_root and is_unshadowed_class_mutable(
                        attr_root[0], attr_root[1], node.lineno
                    ):
                        add(
                            severity="WARNING",
                            code="DST06",
                            wall="W3-MonolithLifecycle",
                            lineno=node.lineno,
                            span_start=node.lineno,
                            span_end=node.end_lineno or node.lineno,
                            message=(
                                f"Test `{func.name}` mutates class-level "
                                f"container `{attr_root[0]}.{attr_root[1]}[...]` "
                                "in place."
                            ),
                            instruction=(
                                "Initialize fresh per-test instance state in "
                                "setUp() or a factory helper instead of "
                                "mutating shared TestCase class containers."
                            ),
                        )
                elif (
                    isinstance(node.target, ast.Attribute)
                    and isinstance(node.target.value, ast.Name)
                    and is_unshadowed_class_mutable(
                        node.target.value.id, node.target.attr, node.lineno
                    )
                ):
                    add(
                        severity="WARNING",
                        code="DST06",
                        wall="W3-MonolithLifecycle",
                        lineno=node.lineno,
                        span_start=node.lineno,
                        span_end=node.end_lineno or node.lineno,
                        message=(
                            f"Test `{func.name}` mutates class-level "
                            f"container `{node.target.value.id}.{node.target.attr}` "
                            "in place."
                        ),
                        instruction=(
                            "Initialize fresh per-test instance state in "
                            "setUp() or a factory helper instead of mutating "
                            "shared TestCase class containers."
                        ),
                    )
                elif (
                    isinstance(node.target, ast.Name)
                    and node.target.id in module_mutables
                    and node.target.id in explicit_globals
                ):
                    add(
                        severity="WARNING",
                        code="DST06",
                        wall="W3-MonolithLifecycle",
                        lineno=node.lineno,
                        span_start=node.lineno,
                        span_end=node.end_lineno or node.lineno,
                        message=(
                            f"Test `{func.name}` mutates global container "
                            f"`{node.target.id}` in place."
                        ),
                        instruction=(
                            "Instantiate fresh isolated state per "
                            "test/fixture to guarantee order independence."
                        ),
                    )
            elif isinstance(node, ast.Delete):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Subscript):
                        var = _subscript_root_name(tgt)
                        if (
                            var
                            and var in module_mutables
                            and var not in shadowed_names
                        ):
                            add(
                                severity="WARNING",
                                code="DST06",
                                wall="W3-MonolithLifecycle",
                                lineno=node.lineno,
                                span_start=node.lineno,
                                span_end=node.end_lineno or node.lineno,
                                message=(
                                    f"Test `{func.name}` deletes from "
                                    f"module-level container `{var}[...]`."
                                ),
                                instruction=(
                                    "Instantiate fresh isolated state per "
                                    "test/fixture to guarantee order "
                                    "independence."
                                ),
                            )
                            continue
                        attr_root = _subscript_root_attr(tgt)
                        if attr_root and is_unshadowed_class_mutable(
                            attr_root[0], attr_root[1], node.lineno
                        ):
                            add(
                                severity="WARNING",
                                code="DST06",
                                wall="W3-MonolithLifecycle",
                                lineno=node.lineno,
                                span_start=node.lineno,
                                span_end=node.end_lineno or node.lineno,
                                message=(
                                    f"Test `{func.name}` deletes from "
                                    f"class-level container "
                                    f"`{attr_root[0]}.{attr_root[1]}[...]`."
                                ),
                                instruction=(
                                    "Initialize fresh per-test instance state "
                                    "in setUp() or a factory helper instead of "
                                    "mutating shared TestCase class containers."
                                ),
                            )

    def walk_blocks_iteratively(
        root_stmts: Sequence[ast.stmt],
        root_aliases: dict[str, str],
    ) -> None:
        worklist: list[
            tuple[
                Sequence[ast.stmt],
                dict[str, str],
                ast.ClassDef | None,
                set[str],
                set[str],
            ]
        ] = [(root_stmts, root_aliases, None, set(), set())]
        while worklist:
            (
                stmts,
                parent_aliases,
                enclosing_class,
                class_mutables,
                setup_instance_shadows,
            ) = worklist.pop()
            nested = _iter_nested_defs(stmts)
            child_frames: list[
                tuple[
                    Sequence[ast.stmt],
                    dict[str, str],
                    ast.ClassDef | None,
                    set[str],
                    set[str],
                ]
            ] = []
            for stmt in nested:
                if isinstance(stmt, ast.ClassDef):
                    cls_muts: set[str] = set()
                    cls_setup_shadows: set[str] = set()
                    if _is_test_class(stmt):
                        for base in stmt.bases:
                            parts = _attr_chain(base)
                            if parts and parts[-1] in class_mutables_by_name:
                                cls_muts.update(
                                    class_mutables_by_name[parts[-1]]
                                )
                                cls_setup_shadows.update(
                                    class_setup_shadows_by_name.get(
                                        parts[-1], set()
                                    )
                                )
                        cls_muts.update(
                            _collect_class_mutables(stmt, parent_aliases)
                        )
                        cls_setup_shadows.update(
                            _collect_setup_instance_shadows(stmt)
                        )
                        class_mutables_by_name[stmt.name] = cls_muts
                        class_setup_shadows_by_name[stmt.name] = (
                            cls_setup_shadows
                        )
                    child_frames.append(
                        (
                            stmt.body,
                            parent_aliases,
                            stmt,
                            cls_muts,
                            cls_setup_shadows,
                        )
                    )
                elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    local_bindings, explicit_globals, local_exprs = (
                        _analyze_function_scope(stmt)
                    )
                    local_imports = _collect_nested_imports(stmt)
                    merged_aliases = {**parent_aliases, **local_imports}
                    shadowed_names = local_bindings - explicit_globals
                    shadowed_imports = shadowed_names - set(
                        local_imports.keys()
                    )
                    scope_nodes = _iter_scope_nodes(stmt)
                    audit_calls_in_scope(
                        scope_nodes=scope_nodes,
                        aliases=merged_aliases,
                        shadowed_imports=shadowed_imports,
                        local_exprs=local_exprs,
                        enclosing_func=stmt,
                        enclosing_class=enclosing_class,
                    )
                    if stmt.name.startswith("test_"):
                        audit_dst06_in_test_func(
                            stmt,
                            shadowed_names,
                            explicit_globals,
                            enclosing_class,
                            class_mutables,
                            setup_instance_shadows,
                        )
                    child_frames.append(
                        (
                            stmt.body,
                            merged_aliases,
                            enclosing_class,
                            class_mutables,
                            setup_instance_shadows,
                        )
                    )
            worklist.extend(reversed(child_frames))

    # Audit top-level module statements (excluding nested defs/classes).
    top_nodes = _iter_scope_nodes(tree)
    audit_calls_in_scope(
        scope_nodes=top_nodes,
        aliases=module_aliases,
        shadowed_imports=set(),
        local_exprs=module_exprs,
        enclosing_func=None,
        enclosing_class=None,
    )
    walk_blocks_iteratively(tree.body, module_aliases)
    return findings


def _discover_python_files(target: pathlib.Path) -> list[pathlib.Path]:
    """Discovers Python source files under target path."""
    if target.is_file():
        return [target]
    files: list[pathlib.Path] = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = pathlib.Path(dirpath)
        for fname in sorted(filenames):
            if fname.endswith(".py"):
                files.append(base / fname)
    return files


def _run_git(cwd: pathlib.Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Runs a read-only git subprocess."""
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def _parse_unified_diff(
    diff_text: str,
    git_root: pathlib.Path,
) -> dict[pathlib.Path, set[int] | None]:
    """Parses git diff --unified=0 output into {abs_path: changed_lines | None}.

    Renamed/copied files (`rename to` / `copy to`) map to `None` so all lines
    are treated as changed (catching rules newly activated by the new filename).
    """
    changed: dict[pathlib.Path, set[int] | None] = {}
    cur_file: pathlib.Path | None = None
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            cur_file = None
        elif line.startswith("rename to "):
            rel = line[len("rename to "):]
            cur_file = (git_root / rel).resolve()
            changed[cur_file] = None
        elif line.startswith("copy to "):
            rel = line[len("copy to "):]
            cur_file = (git_root / rel).resolve()
            changed[cur_file] = None
        elif line.startswith("+++ "):
            # Git appends a literal trailing tab when the path contains spaces.
            raw_target = line[4:].split("\t", 1)[0]
            if raw_target == "/dev/null":
                cur_file = None
                continue
            if raw_target.startswith("b/"):
                raw_target = raw_target[2:]
            cur_file = (git_root / raw_target).resolve()
            if cur_file not in changed:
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
    """Merges parsed diff maps, preserving None (full-file) precedence."""
    for fp, lines in src.items():
        if lines is None:
            dest[fp] = None
        elif fp not in dest:
            dest[fp] = set(lines)
        else:
            existing = dest[fp]
            if isinstance(existing, set):
                existing.update(lines)


def _collect_git_diff_lines(
    target: pathlib.Path,
    base_ref: str,
) -> dict[pathlib.Path, set[int] | None]:
    """Collects changed lines from tracked git diff plus untracked files.

    Returns a mapping `{resolved_file_path: set_of_changed_lines | None}` where
    `None` means the entire file is considered changed (e.g., untracked or
    purely renamed file). Raises `_RuntimeCliError` if target is not inside a
    git repository or `base_ref` is invalid.
    """
    probe_dir = target if target.is_dir() else target.parent
    top_proc = _run_git(probe_dir, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0:
        raise _RuntimeCliError(
            code="NOT_A_GIT_REPO",
            message=f"`--diff-only` requires a git repository (not found for {target}).",
            instruction=(
                "Run inside a git repository, omit --diff-only, or supply "
                "--changed-files <csv> explicitly."
            ),
        )
    git_root = pathlib.Path(top_proc.stdout.strip()).resolve()

    ref_proc = _run_git(git_root, ["rev-parse", "--verify", f"{base_ref}^{{commit}}"])
    diff_map: dict[pathlib.Path, set[int] | None] = {}

    if ref_proc.returncode != 0:
        # Handle 0-commit repositories cleanly when default base_ref == HEAD.
        count_proc = _run_git(git_root, ["rev-list", "--all", "--count"])
        has_zero_commits = (
            base_ref == "HEAD"
            and count_proc.returncode == 0
            and count_proc.stdout.strip() == "0"
        )
        if not has_zero_commits:
            raise _RuntimeCliError(
                code="INVALID_BASE_REF",
                message=f"Git base ref {base_ref!r} could not be resolved.",
                instruction=(
                    "Pass an existing git commit/branch via --base-ref or "
                    "specify --changed-files explicitly."
                ),
            )
        for diff_args in (
            [
                "diff",
                "--cached",
                "--unified=0",
                "--no-color",
                "--no-ext-diff",
                "-M",
            ],
            ["diff", "--unified=0", "--no-color", "--no-ext-diff", "-M"],
        ):
            proc = _run_git(git_root, diff_args)
            if proc.returncode != 0:
                raise _RuntimeCliError(
                    code="GIT_DIFF_ERROR",
                    message=proc.stderr.strip() or "git diff failed.",
                    instruction="Verify repository git state and retry.",
                )
            _merge_diff_maps(
                diff_map, _parse_unified_diff(proc.stdout, git_root)
            )
    else:
        proc = _run_git(
            git_root,
            [
                "diff",
                "--unified=0",
                "--no-color",
                "--no-ext-diff",
                "-M",
                base_ref,
            ],
        )
        if proc.returncode != 0:
            raise _RuntimeCliError(
                code="GIT_DIFF_ERROR",
                message=proc.stderr.strip() or f"git diff {base_ref} failed.",
                instruction="Verify --base-ref and git repository status.",
            )
        _merge_diff_maps(diff_map, _parse_unified_diff(proc.stdout, git_root))

    untracked_proc = _run_git(
        git_root, ["ls-files", "--others", "--exclude-standard"]
    )
    if untracked_proc.returncode == 0:
        for rel in untracked_proc.stdout.splitlines():
            if not rel:
                continue
            fp = (git_root / rel).resolve()
            if fp.is_file():
                diff_map[fp] = None

    return diff_map


def _resolve_changed_files_csv(
    csv_value: str,
    target: pathlib.Path,
) -> dict[pathlib.Path, set[int] | None]:
    """Resolves explicit --changed-files CSV entries (fail-closed on bad paths)."""
    items = [raw.strip() for raw in csv_value.split(",") if raw.strip()]
    if not items:
        raise _RuntimeCliError(
            code="INVALID_CHANGED_FILES",
            message="`--changed-files` must specify at least one existing file path.",
            instruction=(
                "Pass one or more comma-separated file paths within the target "
                "path, or omit --changed-files."
            ),
        )

    base_dir = target if target.is_dir() else target.parent
    git_root: pathlib.Path | None = None
    top_proc = _run_git(base_dir, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode == 0 and top_proc.stdout.strip():
        git_root = pathlib.Path(top_proc.stdout.strip()).resolve()

    resolved: dict[pathlib.Path, set[int] | None] = {}
    for item in items:
        p = pathlib.Path(item)
        if p.is_absolute():
            candidates = [p.resolve()]
        else:
            candidates = [
                (base_dir / p).resolve(),
                (pathlib.Path.cwd() / p).resolve(),
            ]
            if git_root is not None:
                candidates.append((git_root / p).resolve())
        matched: pathlib.Path | None = None
        for cand in candidates:
            if cand.is_file():
                matched = cand
                break
        if matched is None:
            raise _RuntimeCliError(
                code="CHANGED_FILE_NOT_FOUND",
                message=f"Changed file path does not exist: {item}",
                instruction=(
                    "Ensure every path passed to --changed-files exists on "
                    "disk within the audited target."
                ),
            )
        in_scope = (
            matched == target
            if target.is_file()
            else matched.is_relative_to(target)
        )
        if not in_scope:
            raise _RuntimeCliError(
                code="CHANGED_FILE_OUTSIDE_TARGET",
                message=(
                    f"Changed file {item!r} resolves outside audited target "
                    f"scope."
                ),
                instruction=(
                    "Restrict --changed-files entries to files inside the "
                    "audited target path."
                ),
            )
        resolved[matched] = None
    return resolved


def _display_rel_path(fp: pathlib.Path, target: pathlib.Path) -> str:
    """Computes clean relative POSIX path without leaking host directories."""
    if target.is_file():
        return fp.name
    try:
        return fp.relative_to(target).as_posix()
    except ValueError:
        return fp.name


def _span_intersects_lines(
    span_start: int,
    span_end: int,
    changed_lines: set[int] | None,
) -> bool:
    """Returns True if [span_start, span_end] intersects changed_lines."""
    if changed_lines is None:
        return True
    if not changed_lines:
        return False
    return any(ln in changed_lines for ln in range(span_start, span_end + 1))


def _render_text(report: dict[str, object]) -> str:
    """Formats a concise human-readable report."""
    lines: list[str] = []
    findings = report["findings"]
    assert isinstance(findings, list)
    for item in findings:
        lines.append(
            f"[{item['severity']}] {item['code']} [{item['wall']}] "
            f"{item['path']}: {item['message']}"
        )
        lines.append(f"  Fix: {item['instruction']}")
    status = "PASSED" if report["passed"] else "FAILED"
    checked = report["checked_files"]
    assert isinstance(checked, list)
    lines.append(
        f"{TOOL_NAME} {status}: files={len(checked)} "
        f"errors={report['error_count']} warnings={report['warning_count']} "
        f"diff_only={report['diff_only']}"
    )
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parses CLI flags using a JSON-aware argument parser."""
    parser = _JsonAwareArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Read-only AST determinism gate for Python tests and simulation "
            "modules (DST01-DST06)."
        ),
    )
    parser.add_argument(
        "path",
        help="Python test/simulation file or directory to inspect.",
    )
    parser.add_argument(
        "--simulation-mode",
        action="store_true",
        help=(
            "Strictly enforce single-thread simulation (DST04) and seed "
            "repro logging (DST05) across all audited files."
        ),
    )
    parser.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Audit only changed files and findings whose AST spans intersect "
            "changed lines (tracked git diff + untracked files)."
        ),
    )
    parser.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only (default: HEAD).",
    )
    parser.add_argument(
        "--changed-files",
        help="Comma-separated changed file paths (bypasses git discovery).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (DST06) to ERROR.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )
    return parser.parse_args(argv)


def run_audit(args: argparse.Namespace) -> tuple[int, dict[str, object]]:
    """Audits target Python files for determinism invariants and builds a report.

    Args:
        args: A parsed CLI namespace containing `path`, `diff_only`,
            `base_ref`, `changed_files`, `simulation_mode`, and `strict`.

    Returns:
        A tuple of `(exit_code, report)` where `exit_code` is `0` when no
        error-level findings exist and `1` otherwise, and `report` is a JSON-
        serializable dictionary of audit results.

    Raises:
        _RuntimeCliError: If the target path does not exist, git diff or
            changed-file resolution fails, or a Python file cannot be read or
            parsed.
    """
    target = pathlib.Path(args.path).resolve()
    if not target.exists():
        raise _RuntimeCliError(
            code="PATH_NOT_FOUND",
            message=f"Target path does not exist: {args.path}",
            instruction=(
                "Pass an existing Python file or directory path to audit."
            ),
        )

    all_files = [fp.resolve() for fp in _discover_python_files(target)]

    diff_map: dict[pathlib.Path, set[int] | None] | None = None
    if args.diff_only:
        if args.changed_files is not None:
            diff_map = _resolve_changed_files_csv(args.changed_files, target)
        else:
            diff_map = _collect_git_diff_lines(target, args.base_ref)
        target_files = [fp for fp in all_files if fp in diff_map]
    elif args.changed_files is not None:
        diff_map = _resolve_changed_files_csv(args.changed_files, target)
        target_files = [fp for fp in all_files if fp in diff_map]
    else:
        target_files = all_files

    checked_files: list[str] = []
    all_findings: list[Finding] = []

    for fp in target_files:
        rel = _display_rel_path(fp, target)
        try:
            source = fp.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as err:
            raise _RuntimeCliError(
                code="UNREADABLE_PATH",
                message=f"Could not read {rel} as valid UTF-8: {err}",
                instruction="Ensure the target Python file is readable UTF-8.",
            ) from err
        try:
            tree = ast.parse(source, filename=rel)
        except (SyntaxError, ValueError, RecursionError) as err:
            raise _RuntimeCliError(
                code="SYNTAX_ERROR",
                message=f"Could not parse Python syntax in {rel}: {err}",
                instruction=(
                    "Fix the Python syntax error (or invalid null bytes) "
                    "before running the determinism gate."
                ),
            ) from err

        checked_files.append(rel)
        context_dir_name = (
            target.name if target.is_dir() else fp.parent.name
        )
        file_findings = _audit_module(
            tree,
            rel,
            simulation_mode=args.simulation_mode,
            strict=args.strict,
            context_dir_name=context_dir_name,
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

    error_count = sum(1 for f in all_findings if f.severity == "ERROR")
    warning_count = sum(1 for f in all_findings if f.severity == "WARNING")
    passed = error_count == 0
    report: dict[str, object] = {
        "tool": TOOL_NAME,
        "passed": passed,
        "error_count": error_count,
        "warning_count": warning_count,
        "diff_only": bool(args.diff_only),
        "checked_files": checked_files,
        "findings": [f.to_dict() for f in all_findings],
    }
    return (0 if passed else 1), report


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the test determinism CLI and prints the audit report.

    Args:
        argv: Optional. The sequence of CLI argument strings to parse.
            Defaults to `None`, which reads from `sys.argv[1:]`.

    Returns:
        The process exit code: `0` if all checks pass, `1` if any error-level
        finding is reported, or `2` if a runtime or CLI error occurs.

    Raises:
        SystemExit: If argument parsing fails or `--help` is requested.
    """
    args = _parse_args(argv)
    try:
        code, report = run_audit(args)
    except _RuntimeCliError as err:
        _emit_error_payload(err.code, err.message, err.instruction, args.as_json)
        return 2

    if args.as_json:
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    else:
        sys.stdout.write(_render_text(report) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
