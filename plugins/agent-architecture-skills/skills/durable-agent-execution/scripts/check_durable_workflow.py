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
"""Audits durable agent workflows and Write-Ahead Logs against replay safety rules.

Enforces rules `DUR01`-`DUR06` across replayable Python workflow modules and
append-only JSONL Write-Ahead Logs using the Python 3.11+ standard library.

Typical usage:

    python3 -B check_durable_workflow.py audit-code path/to/workflows --strict
    python3 -B check_durable_workflow.py audit-code . --diff-only --json
    python3 -B check_durable_workflow.py verify-wal path/to/execution.wal.jsonl --json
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
from pathlib import Path
import re
import subprocess
from typing import Any, NoReturn

TOOL_NAME = "check_durable_workflow"

SKIP_DIRS: frozenset[str] = frozenset({
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
})

VALID_WAL_STATUSES: frozenset[str] = frozenset({
    "STARTED",
    "COMPLETED",
    "FAILED",
    "COMPENSATION_SCHEDULED",
    "COMPENSATED",
})

STEP_DECORATOR_LEAVES: frozenset[str] = frozenset({
    "step",
    "activity",
    "durable_step",
    "durable_activity",
    "activity_defn",
    "step_defn",
})

STEP_DECORATOR_BASES: frozenset[str] = frozenset({
    "step",
    "activity",
    "durable_step",
    "durable_activity",
})

WORKFLOW_DECORATOR_LEAVES: frozenset[str] = frozenset({
    "workflow",
    "durable_workflow",
    "workflow_defn",
    "workflow_run",
})

WORKFLOW_DECORATOR_BASES: frozenset[str] = frozenset({
    "workflow",
    "durable_workflow",
})

STEP_RUNNER_CALLS: frozenset[str] = frozenset({
    "execute_step",
    "execute_activity",
    "execute_local_activity",
    "run_step",
    "run_activity",
})

IDEMPOTENCY_KEY_ARGS: frozenset[str] = frozenset({
    "step_id",
    "activity_id",
    "idempotency_key",
})

NONDETERMINISTIC_EXACT_CALLS: frozenset[str] = frozenset({
    "time.time",
    "time.monotonic",
    "time.monotonic_ns",
    "time.time_ns",
    "time.perf_counter",
    "time.perf_counter_ns",
    "datetime.datetime.now",
    "datetime.datetime.utcnow",
    "datetime.now",
    "datetime.utcnow",
    "datetime.date.today",
    "date.today",
    "uuid.uuid4",
    "uuid.uuid1",
    "os.urandom",
})

NONDETERMINISTIC_PREFIXES: tuple[str, ...] = (
    "random.",
    "secrets.",
)

EXTERNAL_IO_EXACT_CALLS: frozenset[str] = frozenset({
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
    "os.system",
    "os.popen",
    "aiohttp.ClientSession",
})

EXTERNAL_IO_PREFIXES: tuple[str, ...] = (
    "requests.",
    "httpx.",
    "urllib.request.",
    "http.client.",
    "socket.",
)

WAL_SCOPE_KEYWORDS: tuple[str, ...] = (
    "wal",
    "ledger",
    "journal",
    "checkpoint",
    "snapshot",
    "commit_log",
    "state_store",
    "persist",
)

WORKFLOW_NAME_KEYWORDS: tuple[str, ...] = (
    "workflow",
    "orchestrat",
    "agent_loop",
)

BOUND_VAR_KEYWORDS: tuple[str, ...] = (
    "attempt",
    "retry",
    "retries",
    "max",
    "limit",
    "budget",
    "deadline",
    "timeout",
    "elapsed",
    "remaining",
    "turn",
    "count",
    "step",
    "cap",
    "quota",
    "tick",
    "iter",
)

HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")

TRY_NODES: tuple[type[ast.stmt], ...] = (
    (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
)


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents a single deterministic durable-workflow rule violation.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `DUR01` through `DUR06`.
        wall: The durability boundary category associated with the rule.
        path: The file path and 1-based line location of the violation.
        message: The description of the detected durability violation.
        instruction: The actionable remediation guidance for the finding.
        span_start: The 1-based starting line number of the affected span.
        span_end: The 1-based ending line number of the affected span.
        extra_lines: The tuple of additional 1-based trigger line numbers used
            for diff-scoped matching.
    """

    severity: str
    code: str
    wall: str
    path: str
    message: str
    instruction: str
    span_start: int = 1
    span_end: int = 1
    extra_lines: tuple[int, ...] = ()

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


class JsonAwareArgumentParser(argparse.ArgumentParser):
    """Parses CLI arguments and emits structured JSON errors when `--json` is set."""

    def __init__(
        self,
        *args: Any,
        raw_argv: Sequence[str] | None = None,
        **kwargs: Any,
    ) -> None:
        """Creates an argument parser aware of the `--json` output flag.

        Args:
            *args: The positional arguments forwarded to
                `argparse.ArgumentParser`.
            raw_argv: Optional. The raw CLI argument sequence inspected for
                `--json` before full parsing completes. Defaults to `None`,
                which reads `sys.argv[1:]`.
            **kwargs: The keyword arguments forwarded to
                `argparse.ArgumentParser`.
        """
        self._raw_argv: tuple[str, ...] = tuple(
            sys.argv[1:] if raw_argv is None else raw_argv
        )
        super().__init__(*args, **kwargs)

    def error(self, message: str) -> NoReturn:
        """Emits a structured CLI usage error and exits with status code 2.

        Args:
            message: The argument parsing error message.

        Raises:
            SystemExit: Always raised with status code 2 after writing the
                error payload.
        """
        if "--json" in self._raw_argv:
            payload = {
                "tool": TOOL_NAME,
                "passed": False,
                "error": "INVALID_ARGUMENTS",
                "message": message,
                "instruction": (
                    "Run `check_durable_workflow.py --help` and supply a valid "
                    "subcommand (`audit-code` or `verify-wal`) with supported flags."
                ),
            }
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        else:
            sys.stderr.write(f"ERROR [INVALID_ARGUMENTS]: {message}\n")
        raise SystemExit(2)


def _emit_runtime_error(
    code: str,
    message: str,
    instruction: str,
    as_json: bool,
) -> int:
    """Emits a fail-closed exit-2 error in JSON or text form."""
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
        sys.stderr.write(
            f"ERROR [{code}]: {message}\nInstruction: {instruction}\n"
        )
    return 2


def _make_finding(
    *,
    severity: str,
    strict: bool,
    code: str,
    wall: str,
    path: str,
    message: str,
    instruction: str,
    span_start: int = 1,
    span_end: int = 1,
    extra_lines: tuple[int, ...] = (),
) -> Finding:
    """Constructs a Finding, promoting WARNING to ERROR under `--strict`."""
    eff_sev = "ERROR" if (strict and severity == "WARNING") else severity
    return Finding(
        severity=eff_sev,
        code=code,
        wall=wall,
        path=path,
        message=message,
        instruction=instruction,
        span_start=span_start,
        span_end=max(span_start, span_end),
        extra_lines=extra_lines,
    )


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


def _collect_imports(nodes: Sequence[ast.stmt]) -> dict[str, str]:
    """Builds alias -> fully-qualified target map from Import/ImportFrom nodes.

    Iteratively traverses conditional and compound blocks (`if`, `try`,
    `try/except*`, `with`, `for`, `while`, `match`) without descending into
    nested function or class definitions.
    """
    aliases: dict[str, str] = {}
    stack: list[ast.stmt] = list(reversed(nodes))
    while stack:
        stmt = stack.pop()
        if isinstance(
            stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                bound = alias.asname or alias.name.split(".", 1)[0]
                if alias.asname:
                    aliases[bound] = alias.name
                else:
                    aliases[bound] = bound
        elif isinstance(stmt, ast.ImportFrom):
            mod = stmt.module or ""
            for alias in stmt.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                aliases[bound] = f"{mod}.{alias.name}" if mod else alias.name
        else:
            child_blocks = _child_stmt_blocks(stmt)
            for block in reversed(child_blocks):
                for child in reversed(block):
                    stack.append(child)
    return aliases


def _resolve_call_target(
    func_node: ast.expr,
    aliases: dict[str, str],
) -> str | None:
    """Resolves a Call's callable expression through active import aliases."""
    parts = _extract_attr_chain(func_node)
    if not parts:
        return None
    head = parts[0]
    tail = parts[1:]
    resolved_head = aliases.get(head, head)
    if tail:
        return f"{resolved_head}.{'.'.join(tail)}"
    return resolved_head


def _is_nondeterministic_target(target: str | None) -> bool:
    """Returns True if resolved callable target produces nondeterministic values."""
    if not target:
        return False
    if target in NONDETERMINISTIC_EXACT_CALLS:
        return True
    return any(target.startswith(prefix) for prefix in NONDETERMINISTIC_PREFIXES)


def _is_external_io_target(target: str | None) -> bool:
    """Returns True if resolved callable target performs outbound external I/O."""
    if not target:
        return False
    if target in EXTERNAL_IO_EXACT_CALLS:
        return True
    return any(target.startswith(prefix) for prefix in EXTERNAL_IO_PREFIXES)


def _decorator_parts(decorator: ast.expr) -> list[str]:
    """Returns dotted name parts for a decorator (unwrapping call syntax)."""
    expr = decorator.func if isinstance(decorator, ast.Call) else decorator
    return _extract_attr_chain(expr) or []


def _has_step_decorator(decorators: Sequence[ast.expr]) -> bool:
    """Returns True if decorators mark an exempt `@step`/`@activity` function."""
    for dec in decorators:
        parts = _decorator_parts(dec)
        if not parts:
            continue
        lower = [p.lower() for p in parts]
        if lower[-1] in STEP_DECORATOR_LEAVES:
            return True
        if len(lower) >= 2 and lower[-2] in STEP_DECORATOR_BASES:
            return True
    return False


def _has_workflow_decorator(decorators: Sequence[ast.expr]) -> bool:
    """Returns True if decorators mark a replayable durable workflow."""
    for dec in decorators:
        parts = _decorator_parts(dec)
        if not parts:
            continue
        lower = [p.lower() for p in parts]
        if lower[-1] in WORKFLOW_DECORATOR_LEAVES:
            return True
        if len(lower) >= 2 and lower[-2] in WORKFLOW_DECORATOR_BASES:
            return True
    return False


def _name_has_any(name: str, keywords: Sequence[str]) -> bool:
    """Case-insensitive substring check against a keyword tuple."""
    low = name.lower()
    return any(kw in low for kw in keywords)


def _subtree_contains_step_runner(node: ast.AST) -> bool:
    """Checks whether a function body invokes a step/activity runner."""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            parts = _extract_attr_chain(sub.func)
            if parts and parts[-1] in STEP_RUNNER_CALLS:
                return True
    return False


def _expr_contains_nondeterminism(
    expr: ast.AST,
    aliases: dict[str, str],
    tainted_vars: set[str],
) -> str | None:
    """Returns offending nondeterministic call or tainted var inside `expr`."""
    for sub in ast.walk(expr):
        if isinstance(sub, ast.Call):
            target = _resolve_call_target(sub.func, aliases)
            if _is_nondeterministic_target(target):
                return target
        elif isinstance(sub, ast.Name) and sub.id in tainted_vars:
            return sub.id
    return None


def _iter_loop_body_stmts(
    stmts: Sequence[ast.stmt],
) -> list[ast.stmt]:
    """Iteratively collects loop-body statements without crossing defs/nested loops."""
    collected: list[ast.stmt] = []
    stack: list[ast.stmt] = list(reversed(stmts))
    while stack:
        stmt = stack.pop()
        collected.append(stmt)
        if isinstance(
            stmt,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef,
                ast.For,
                ast.AsyncFor,
                ast.While,
            ),
        ):
            continue
        child_blocks = _child_stmt_blocks(stmt)
        for block in reversed(child_blocks):
            for child in reversed(block):
                stack.append(child)
    return collected


def _stmt_exits_outer_loop(
    stmts: Sequence[ast.stmt],
    *,
    allow_break: bool = True,
) -> bool:
    """Iteratively checks if statements contain a break/return/raise exiting the loop."""
    stack: list[tuple[ast.stmt, bool]] = [
        (stmt, allow_break) for stmt in reversed(stmts)
    ]
    while stack:
        stmt, can_break = stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(stmt, (ast.Return, ast.Raise)):
            return True
        if can_break and isinstance(stmt, ast.Break):
            return True
        if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            # `break` inside a nested loop does not exit the outer `while True`.
            for child in reversed(stmt.orelse):
                stack.append((child, can_break))
            for child in reversed(stmt.body):
                stack.append((child, False))
        else:
            for block in reversed(_child_stmt_blocks(stmt)):
                for child in reversed(block):
                    stack.append((child, can_break))
    return False


def _find_updated_counters(stmts: Sequence[ast.stmt]) -> set[str]:
    """Finds variables incremented or decremented inside a loop body."""
    counters: set[str] = set()
    for stmt in stmts:
        if isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
            if isinstance(stmt.op, (ast.Add, ast.Sub)):
                counters.add(stmt.target.id)
        elif isinstance(stmt, ast.Assign):
            if (
                len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and isinstance(stmt.value, ast.BinOp)
                and isinstance(stmt.value.op, (ast.Add, ast.Sub))
            ):
                target_name = stmt.targets[0].id
                names_in_val = {
                    n.id for n in ast.walk(stmt.value) if isinstance(n, ast.Name)
                }
                if target_name in names_in_val:
                    counters.add(target_name)
    return counters


def _test_is_finite_bound_guard(
    test: ast.expr,
    counters: set[str],
) -> bool:
    """Returns True if an `if` condition checks a finite counter or deadline."""
    referenced_names: set[str] = set()
    for sub in ast.walk(test):
        if isinstance(sub, ast.Name):
            referenced_names.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            referenced_names.add(sub.attr)

    has_compare = any(isinstance(sub, ast.Compare) for sub in ast.walk(test))
    if has_compare and (referenced_names & counters):
        return True
    if has_compare and any(
        _name_has_any(n, BOUND_VAR_KEYWORDS) for n in referenced_names
    ):
        return True
    # Also accept explicit budget/deadline predicate calls like `deadline_exceeded()`.
    for sub in ast.walk(test):
        if isinstance(sub, ast.Call):
            parts = _extract_attr_chain(sub.func)
            if parts and _name_has_any(
                parts[-1], ("deadline", "timeout", "exhausted", "expired", "budget")
            ):
                return True
    return False


def _is_bounded_while_true(node: ast.While) -> bool:
    """Determines whether a `while True:` loop has a finite counter/deadline exit."""
    body_stmts = _iter_loop_body_stmts(node.body)
    counters = _find_updated_counters(body_stmts)
    for stmt in body_stmts:
        if isinstance(stmt, ast.If):
            exits = _stmt_exits_outer_loop(stmt.body) or _stmt_exits_outer_loop(
                stmt.orelse
            )
            if exits and _test_is_finite_bound_guard(stmt.test, counters):
                return True
    return False


def _is_while_true(node: ast.While) -> bool:
    """Checks whether `while` test is constant True or 1."""
    if isinstance(node.test, ast.Constant):
        return node.test.value is True or node.test.value == 1
    return False


def _open_write_mode(call: ast.Call, is_path_method: bool) -> str | None:
    """Extracts the string mode from `open(...)` or `Path.open(...)` if writable."""
    mode_expr: ast.expr | None = None
    pos_idx = 0 if is_path_method else 1
    if len(call.args) > pos_idx:
        mode_expr = call.args[pos_idx]
    else:
        for kw in call.keywords:
            if kw.arg == "mode":
                mode_expr = kw.value
                break
    if isinstance(mode_expr, ast.Constant) and isinstance(mode_expr.value, str):
        mode = mode_expr.value
        if any(ch in mode for ch in ("w", "a", "x", "+")):
            return mode
    return None


def _expr_hints_wal_path(expr: ast.AST) -> bool:
    """Checks if a path expression references a WAL/checkpoint/journal file."""
    for sub in ast.walk(expr):
        if isinstance(sub, ast.Name) and _name_has_any(sub.id, WAL_SCOPE_KEYWORDS):
            return True
        if isinstance(sub, ast.Attribute) and _name_has_any(
            sub.attr, WAL_SCOPE_KEYWORDS
        ):
            return True
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            low = sub.value.lower()
            if low.endswith(".jsonl") or _name_has_any(low, WAL_SCOPE_KEYWORDS):
                return True
    return False


def _iter_block_calls(stmts: Sequence[ast.stmt]) -> list[ast.Call]:
    """Iteratively collects Call nodes without descending into nested defs/classes."""
    calls: list[ast.Call] = []
    stack: list[ast.stmt] = list(reversed(stmts))
    while stack:
        stmt = stack.pop()
        if isinstance(
            stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        for node in _iter_exprs_in_stmt(stmt):
            if isinstance(node, ast.Call):
                calls.append(node)
        for child_block in reversed(_child_stmt_blocks(stmt)):
            for child in reversed(child_block):
                stack.append(child)
    return calls


def _fsync_matches_handle(call: ast.Call, handle_name: str | None) -> bool:
    """Checks if an `os.fsync(...)` call can apply to `handle_name`."""
    if handle_name is None or not call.args:
        return True
    arg0 = call.args[0]
    if (
        isinstance(arg0, ast.Call)
        and isinstance(arg0.func, ast.Attribute)
        and arg0.func.attr == "fileno"
        and isinstance(arg0.func.value, ast.Name)
    ):
        return arg0.func.value.id == handle_name
    return True


def _block_has_flush_and_fsync(
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    *,
    handle_name: str | None = None,
) -> bool:
    """Checks whether statements call both `.flush()` and `os.fsync(...)`."""
    has_flush = False
    has_fsync = False
    for call in _iter_block_calls(stmts):
        if isinstance(call.func, ast.Attribute) and call.func.attr == "flush":
            if handle_name is None or (
                isinstance(call.func.value, ast.Name)
                and call.func.value.id == handle_name
            ):
                has_flush = True
        target = _resolve_call_target(call.func, aliases)
        if target == "os.fsync" and _fsync_matches_handle(call, handle_name):
            has_fsync = True
    return has_flush and has_fsync


def _var_matches_expr(var_name: str, expr: ast.expr) -> bool:
    """Checks if `expr` is `var_name` or `str(var_name)` / `os.fspath(var_name)`."""
    if isinstance(expr, ast.Name) and expr.id == var_name:
        return True
    if (
        isinstance(expr, ast.Call)
        and len(expr.args) == 1
        and isinstance(expr.args[0], ast.Name)
        and expr.args[0].id == var_name
    ):
        return True
    return False


def _write_call_has_atomic_replace(
    write_call: ast.Call,
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
) -> bool:
    """Checks whether `tmp.write_text/bytes(...)` is committed via `os.replace`."""
    if not isinstance(write_call.func, ast.Attribute):
        return False
    target_obj = write_call.func.value
    if not isinstance(target_obj, ast.Name):
        # Chained `path.write_text(...)` directly on an inline expression cannot
        # be passed to `os.replace(tmp, dst)`.
        return False
    var_name = target_obj.id
    for call in _iter_block_calls(stmts):
        resolved = _resolve_call_target(call.func, aliases)
        if resolved == "os.replace" and len(call.args) >= 2:
            if _var_matches_expr(var_name, call.args[0]):
                return True
        if (
            isinstance(call.func, ast.Attribute)
            and call.func.attr == "replace"
            and isinstance(call.func.value, ast.Name)
            and call.func.value.id == var_name
            and len(call.args) == 1
        ):
            return True
    return False


def _is_constant_string_expr(expr: ast.expr) -> bool:
    """Iteratively checks if `expr` evaluates to a compile-time constant string."""
    stack: list[ast.expr] = [expr]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Constant) and isinstance(cur.value, str):
            continue
        if isinstance(cur, ast.JoinedStr):
            stack.extend(cur.values)
            continue
        if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Add):
            stack.append(cur.left)
            stack.append(cur.right)
            continue
        return False
    return True


def _audit_block_rules(
    *,
    stmts: Sequence[ast.stmt],
    aliases: dict[str, str],
    rel_path: str,
    strict: bool,
    in_workflow: bool,
    in_dur05_scope: bool,
    in_wal_scope: bool,
    enclosing_span: tuple[int, int],
    findings: list[Finding],
    extra_trigger_lines: tuple[int, ...] = (),
) -> None:
    """Runs DUR01, DUR02, DUR03, DUR05, and DUR06 inside a function/module body."""
    local_aliases = dict(aliases)
    local_aliases.update(_collect_imports(stmts))

    # Track intra-block variable taint from nondeterministic calls and constant
    # string assignments for DUR03.
    tainted_vars: set[str] = set()
    const_str_vars: set[str] = set()

    def _clear_target_vars(target: ast.AST) -> None:
        for sub in ast.walk(target):
            if isinstance(sub, ast.Name):
                const_str_vars.discard(sub.id)
                tainted_vars.discard(sub.id)

    stack: list[tuple[ast.stmt, bool]] = [
        (top_stmt, False) for top_stmt in reversed(stmts)
    ]
    while stack:
        stmt, in_loop = stack.pop()
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue

        if isinstance(stmt, (ast.For, ast.AsyncFor)):
            _clear_target_vars(stmt.target)

        if isinstance(stmt, ast.Assign):
            bad = _expr_contains_nondeterminism(
                stmt.value, local_aliases, tainted_vars
            )
            is_const_str = _is_constant_string_expr(stmt.value)
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name):
                    if bad:
                        tainted_vars.add(tgt.id)
                    else:
                        tainted_vars.discard(tgt.id)
                    if is_const_str:
                        const_str_vars.add(tgt.id)
                    else:
                        const_str_vars.discard(tgt.id)
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            bad = _expr_contains_nondeterminism(
                stmt.value, local_aliases, tainted_vars
            )
            is_const_str = _is_constant_string_expr(stmt.value)
            if isinstance(stmt.target, ast.Name):
                if bad:
                    tainted_vars.add(stmt.target.id)
                else:
                    tainted_vars.discard(stmt.target.id)
                if is_const_str:
                    const_str_vars.add(stmt.target.id)
                else:
                    const_str_vars.discard(stmt.target.id)

        if in_dur05_scope and isinstance(stmt, ast.While) and _is_while_true(stmt):
            if not _is_bounded_while_true(stmt):
                end_ln = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
                findings.append(
                    _make_finding(
                        severity="ERROR",
                        strict=strict,
                        code="DUR05",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:{stmt.lineno}",
                        message=(
                            "Unbounded `while True:` retry/polling loop lacks a "
                            "guarded exit tied to a finite attempt counter or deadline."
                        ),
                        instruction=(
                            "Bound the loop with an explicit maximum attempt count "
                            "or deterministic deadline check that breaks or raises."
                        ),
                        span_start=stmt.lineno,
                        span_end=end_ln,
                    )
                )

        # Map `with open(...) as fh:` context calls to their own `with` body.
        with_open_scopes: dict[
            int, tuple[Sequence[ast.stmt], str | None, tuple[int, int]]
        ] = {}
        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            with_end = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
            for item in stmt.items:
                opt_name = (
                    item.optional_vars.id
                    if isinstance(item.optional_vars, ast.Name)
                    else None
                )
                with_open_scopes[id(item.context_expr)] = (
                    stmt.body,
                    opt_name,
                    (stmt.lineno, with_end),
                )

        # Inspect direct expressions on this statement (not nested defs).
        for sub in _iter_exprs_in_stmt(stmt):
            if not isinstance(sub, ast.Call):
                continue
            call_line = sub.lineno
            call_end = getattr(sub, "end_lineno", call_line) or call_line
            resolved = _resolve_call_target(sub.func, local_aliases)
            parts = _extract_attr_chain(sub.func)
            leaf = parts[-1] if parts else ""

            if in_workflow and _is_nondeterministic_target(resolved):
                findings.append(
                    _make_finding(
                        severity="ERROR",
                        strict=strict,
                        code="DUR01",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:{call_line}",
                        message=(
                            f"Nondeterministic call `{resolved}()` inside "
                            "replayable workflow breaks deterministic WAL replay."
                        ),
                        instruction=(
                            "Move nondeterministic generation inside a recorded "
                            "`@step`/`@activity` or use the workflow runtime's "
                            "deterministic clock/ID API."
                        ),
                        span_start=call_line,
                        span_end=call_end,
                        extra_lines=extra_trigger_lines,
                    )
                )

            if in_workflow and _is_external_io_target(resolved):
                findings.append(
                    _make_finding(
                        severity="ERROR",
                        strict=strict,
                        code="DUR02",
                        wall="W3-MonolithLifecycle",
                        path=f"{rel_path}:{call_line}",
                        message=(
                            f"Direct external I/O call `{resolved}()` inside "
                            "replayable workflow bypasses durable step logging."
                        ),
                        instruction=(
                            "Isolate outbound network/process I/O inside a "
                            "`@step`/`@activity` and invoke it through a logged "
                            "step runner (`execute_step`/`execute_activity`)."
                        ),
                        span_start=call_line,
                        span_end=call_end,
                        extra_lines=extra_trigger_lines,
                    )
                )

            if leaf in STEP_RUNNER_CALLS:
                _check_step_idempotency_key(
                    call=sub,
                    leaf=leaf,
                    aliases=local_aliases,
                    tainted_vars=tainted_vars,
                    const_str_vars=const_str_vars,
                    in_loop=in_loop,
                    rel_path=rel_path,
                    strict=strict,
                    findings=findings,
                )

            # DUR06: Non-atomic WAL persistence (scoped per `with open(...)` handle).
            is_builtin_open = resolved == "open" or (
                isinstance(sub.func, ast.Name) and sub.func.id == "open"
            )
            is_path_open = (
                isinstance(sub.func, ast.Attribute) and sub.func.attr == "open"
            )
            if is_builtin_open or is_path_open:
                mode = _open_write_mode(sub, is_path_method=is_path_open)
                if mode is not None:
                    path_arg = (
                        sub.func.value
                        if (is_path_open and isinstance(sub.func, ast.Attribute))
                        else (sub.args[0] if sub.args else None)
                    )
                    wal_hit = in_wal_scope or (
                        path_arg is not None and _expr_hints_wal_path(path_arg)
                    )
                    if wal_hit:
                        if id(sub) in with_open_scopes:
                            scope_body, handle_name, dur06_span = (
                                with_open_scopes[id(sub)]
                            )
                            is_durable = _block_has_flush_and_fsync(
                                scope_body,
                                local_aliases,
                                handle_name=handle_name,
                            )
                        elif (
                            isinstance(stmt, ast.Assign)
                            and stmt.value is sub
                            and len(stmt.targets) == 1
                            and isinstance(stmt.targets[0], ast.Name)
                        ):
                            dur06_span = enclosing_span
                            is_durable = _block_has_flush_and_fsync(
                                stmts,
                                local_aliases,
                                handle_name=stmt.targets[0].id,
                            )
                        elif (
                            isinstance(stmt, ast.AnnAssign)
                            and stmt.value is sub
                            and isinstance(stmt.target, ast.Name)
                        ):
                            dur06_span = enclosing_span
                            is_durable = _block_has_flush_and_fsync(
                                stmts,
                                local_aliases,
                                handle_name=stmt.target.id,
                            )
                        else:
                            dur06_span = (call_line, call_end)
                            is_durable = False

                        if not is_durable:
                            findings.append(
                                _make_finding(
                                    severity="WARNING",
                                    strict=strict,
                                    code="DUR06",
                                    wall="W3-MonolithLifecycle",
                                    path=f"{rel_path}:{call_line}",
                                    message=(
                                        f"WAL/checkpoint persistence via `open(..., "
                                        f"{mode!r})` lacks `flush()` + `os.fsync()`."
                                    ),
                                    instruction=(
                                        "Call `fh.flush()` followed by "
                                        "`os.fsync(fh.fileno())` after writing WAL "
                                        "records to prevent torn writes on crash."
                                    ),
                                    span_start=dur06_span[0],
                                    span_end=dur06_span[1],
                                )
                            )

            if (
                isinstance(sub.func, ast.Attribute)
                and sub.func.attr in ("write_text", "write_bytes")
            ):
                wal_hit = in_wal_scope or _expr_hints_wal_path(sub.func.value)
                if wal_hit and not _write_call_has_atomic_replace(
                    sub, stmts, local_aliases
                ):
                    findings.append(
                        _make_finding(
                            severity="WARNING",
                            strict=strict,
                            code="DUR06",
                            wall="W3-MonolithLifecycle",
                            path=f"{rel_path}:{call_line}",
                            message=(
                                f"Direct `{sub.func.attr}()` on WAL/checkpoint "
                                "file is non-atomic without temp file + `os.replace()`."
                            ),
                            instruction=(
                                "Write snapshots to a sibling temp file (with "
                                "`flush()` + `os.fsync()`) and commit via "
                                "`os.replace(tmp_path, target_path)`."
                            ),
                            span_start=enclosing_span[0],
                            span_end=enclosing_span[1],
                        )
                    )

        # Push child statement blocks onto explicit stack (marking loop bodies `in_loop=True`).
        if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            for child in reversed(stmt.orelse):
                stack.append((child, in_loop))
            for child in reversed(stmt.body):
                stack.append((child, True))
        else:
            for child_block in reversed(_child_stmt_blocks(stmt)):
                for child in reversed(child_block):
                    stack.append((child, in_loop))


def _child_stmt_blocks(stmt: ast.stmt) -> list[Sequence[ast.stmt]]:
    """Returns immediate child statement lists for compound statements."""
    if isinstance(stmt, (ast.If, ast.While, ast.For, ast.AsyncFor)):
        return [stmt.body, stmt.orelse]
    if isinstance(stmt, (ast.With, ast.AsyncWith)):
        return [stmt.body]
    if isinstance(stmt, TRY_NODES):
        return [
            stmt.body,
            *(h.body for h in stmt.handlers),
            stmt.orelse,
            stmt.finalbody,
        ]
    if isinstance(stmt, ast.Match):
        return [c.body for c in stmt.cases]
    return []


def _walk_expr_skipping_step_lambdas(root: ast.AST) -> list[ast.AST]:
    """Walks an expression skipping Lambda bodies passed directly to step runners."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = [root]
    step_wrappers = STEP_RUNNER_CALLS | {"step"}
    while stack:
        cur = stack.pop()
        nodes.append(cur)
        if isinstance(cur, ast.Call):
            parts = _extract_attr_chain(cur.func)
            is_step_wrapper = bool(parts and parts[-1] in step_wrappers)
            stack.append(cur.func)
            for arg in cur.args:
                if is_step_wrapper and isinstance(arg, ast.Lambda):
                    continue
                stack.append(arg)
            for kw in cur.keywords:
                if (
                    is_step_wrapper
                    and kw.arg not in IDEMPOTENCY_KEY_ARGS
                    and isinstance(kw.value, ast.Lambda)
                ):
                    continue
                stack.append(kw.value)
        else:
            for child in ast.iter_child_nodes(cur):
                stack.append(child)
    return nodes


def _iter_exprs_in_stmt(stmt: ast.stmt) -> list[ast.AST]:
    """Iterates expression nodes directly attached to `stmt` (not child stmts)."""
    roots: list[ast.AST] = []
    if isinstance(stmt, ast.Expr):
        roots.append(stmt.value)
    elif isinstance(stmt, ast.Assign):
        roots.extend(stmt.targets)
        roots.append(stmt.value)
    elif isinstance(stmt, ast.AnnAssign):
        roots.append(stmt.target)
        if stmt.value is not None:
            roots.append(stmt.value)
    elif isinstance(stmt, ast.AugAssign):
        roots.append(stmt.target)
        roots.append(stmt.value)
    elif isinstance(stmt, ast.Return) and stmt.value is not None:
        roots.append(stmt.value)
    elif isinstance(stmt, ast.Raise):
        if stmt.exc is not None:
            roots.append(stmt.exc)
        if stmt.cause is not None:
            roots.append(stmt.cause)
    elif isinstance(stmt, ast.Assert):
        roots.append(stmt.test)
        if stmt.msg is not None:
            roots.append(stmt.msg)
    elif isinstance(stmt, (ast.If, ast.While)):
        roots.append(stmt.test)
    elif isinstance(stmt, (ast.For, ast.AsyncFor)):
        roots.append(stmt.iter)
    elif isinstance(stmt, (ast.With, ast.AsyncWith)):
        for item in stmt.items:
            roots.append(item.context_expr)
    elif isinstance(stmt, ast.Match):
        roots.append(stmt.subject)
    elif isinstance(stmt, ast.Delete):
        roots.extend(stmt.targets)

    nodes: list[ast.AST] = []
    for root in roots:
        nodes.extend(_walk_expr_skipping_step_lambdas(root))
    return nodes


def _check_step_idempotency_key(
    *,
    call: ast.Call,
    leaf: str,
    aliases: dict[str, str],
    tainted_vars: set[str],
    const_str_vars: set[str],
    in_loop: bool,
    rel_path: str,
    strict: bool,
    findings: list[Finding],
) -> None:
    """Enforces DUR03 on step/activity execution calls."""
    call_line = call.lineno
    call_end = getattr(call, "end_lineno", call_line) or call_line
    key_kw: ast.keyword | None = None
    for kw in call.keywords:
        if kw.arg in IDEMPOTENCY_KEY_ARGS:
            key_kw = kw
            break

    if key_kw is None:
        findings.append(
            _make_finding(
                severity="ERROR",
                strict=strict,
                code="DUR03",
                wall="W1-Contract",
                path=f"{rel_path}:{call_line}",
                message=(
                    f"Step call `{leaf}(...)` is missing a deterministic "
                    "`step_id`, `activity_id`, or `idempotency_key` keyword."
                ),
                instruction=(
                    "Pass a deterministic key derived from workflow ID plus "
                    "logical turn/step name (e.g., `step_id=f'place-order-{turn}'`)."
                ),
                span_start=call_line,
                span_end=call_end,
            )
        )
        return

    val = key_kw.value
    if isinstance(val, ast.Constant) and (
        val.value is None
        or (isinstance(val.value, str) and not val.value.strip())
    ):
        findings.append(
            _make_finding(
                severity="ERROR",
                strict=strict,
                code="DUR03",
                wall="W1-Contract",
                path=f"{rel_path}:{call_line}",
                message=(
                    f"Step call `{leaf}(...)` passes an empty or None "
                    f"`{key_kw.arg}` value."
                ),
                instruction=(
                    "Supply a non-empty deterministic key derived from workflow "
                    "identity and logical step/turn index."
                ),
                span_start=call_line,
                span_end=call_end,
            )
        )
        return

    if in_loop and (
        _is_constant_string_expr(val)
        or (isinstance(val, ast.Name) and val.id in const_str_vars)
    ):
        findings.append(
            _make_finding(
                severity="ERROR",
                strict=strict,
                code="DUR03",
                wall="W1-Contract",
                path=f"{rel_path}:{call_line}",
                message=(
                    f"Step call `{leaf}(...)` inside a loop uses a constant "
                    f"`{key_kw.arg}` literal, causing replay key collisions "
                    "across iterations."
                ),
                instruction=(
                    "Scope the deterministic key to the loop iteration or item "
                    "(e.g., `step_id=f'poll-{attempt}'` or "
                    "`idempotency_key=f'{workflow_id}:item:{idx}'`)."
                ),
                span_start=call_line,
                span_end=call_end,
            )
        )
        return

    bad = _expr_contains_nondeterminism(val, aliases, tainted_vars)
    if bad is not None:
        findings.append(
            _make_finding(
                severity="ERROR",
                strict=strict,
                code="DUR03",
                wall="W1-Contract",
                path=f"{rel_path}:{call_line}",
                message=(
                    f"Step call `{leaf}(...)` derives `{key_kw.arg}` from "
                    f"nondeterministic source `{bad}`."
                ),
                instruction=(
                    "Derive `step_id`/`idempotency_key` deterministically from "
                    "workflow state and turn index so retries and replays reuse "
                    "the exact same key."
                ),
                span_start=call_line,
                span_end=call_end,
            )
        )


_FnKey = tuple[str | None, str]


@dataclasses.dataclass(frozen=True)
class _IndexedFn:
    """Indexed module-level function or class method for call-graph tracing."""

    key: _FnKey
    node: ast.FunctionDef | ast.AsyncFunctionDef
    is_exempt_step: bool
    is_wal_helper: bool
    is_seed_workflow: bool


def _build_workflow_helper_closure(
    tree: ast.Module,
) -> tuple[set[_FnKey], dict[_FnKey, tuple[int, ...]], bool]:
    """Traces direct same-module helper calls reachable from workflow seeds."""
    fn_index: dict[_FnKey, _IndexedFn] = {}

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            is_step = _has_step_decorator(stmt.decorator_list)
            is_wf_dec = _has_workflow_decorator(stmt.decorator_list)
            is_wal = (not is_wf_dec) and _name_has_any(
                stmt.name, WAL_SCOPE_KEYWORDS
            )
            is_seed = (not is_step) and (
                is_wf_dec
                or _name_has_any(stmt.name, WORKFLOW_NAME_KEYWORDS)
                or _subtree_contains_step_runner(stmt)
            )
            key: _FnKey = (None, stmt.name)
            fn_index[key] = _IndexedFn(
                key=key,
                node=stmt,
                is_exempt_step=is_step,
                is_wal_helper=is_wal,
                is_seed_workflow=is_seed,
            )
        elif isinstance(stmt, ast.ClassDef):
            cls_step = _has_step_decorator(stmt.decorator_list)
            cls_wf = _has_workflow_decorator(
                stmt.decorator_list
            ) or _name_has_any(stmt.name, WORKFLOW_NAME_KEYWORDS)
            cls_wal = _name_has_any(stmt.name, WAL_SCOPE_KEYWORDS)
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    is_step = cls_step or _has_step_decorator(
                        item.decorator_list
                    )
                    is_wf_dec = _has_workflow_decorator(item.decorator_list)
                    is_wal = (not is_wf_dec) and (
                        cls_wal or _name_has_any(item.name, WAL_SCOPE_KEYWORDS)
                    )
                    is_seed = (not is_step) and (
                        cls_wf
                        or is_wf_dec
                        or _name_has_any(item.name, WORKFLOW_NAME_KEYWORDS)
                        or _subtree_contains_step_runner(item)
                    )
                    mkey: _FnKey = (stmt.name, item.name)
                    fn_index[mkey] = _IndexedFn(
                        key=mkey,
                        node=item,
                        is_exempt_step=is_step,
                        is_wal_helper=is_wal,
                        is_seed_workflow=is_seed,
                    )

    seed_keys = [k for k, info in fn_index.items() if info.is_seed_workflow]
    if not seed_keys:
        return set(), {}, False

    direct_calls: dict[_FnKey, list[tuple[_FnKey, int]]] = {}
    for key, info in fn_index.items():
        enclosing_cls = key[0]
        edges: list[tuple[_FnKey, int]] = []
        for call in _iter_block_calls(info.node.body):
            callee_key: _FnKey | None = None
            if isinstance(call.func, ast.Name):
                cand: _FnKey = (None, call.func.id)
                if cand in fn_index:
                    callee_key = cand
            elif isinstance(call.func, ast.Attribute) and isinstance(
                call.func.value, ast.Name
            ):
                base_name = call.func.value.id
                attr_name = call.func.attr
                if (
                    base_name in ("self", "cls")
                    and enclosing_cls is not None
                    and (enclosing_cls, attr_name) in fn_index
                ):
                    callee_key = (enclosing_cls, attr_name)
                elif (base_name, attr_name) in fn_index:
                    callee_key = (base_name, attr_name)
            if callee_key is not None:
                edges.append((callee_key, call.lineno))
        direct_calls[key] = edges

    reachable: set[_FnKey] = set(seed_keys)
    callsites: dict[_FnKey, set[int]] = {}
    queue: list[_FnKey] = list(seed_keys)
    while queue:
        cur = queue.pop(0)
        for callee_key, call_ln in direct_calls.get(cur, ()):
            callee_info = fn_index[callee_key]
            if callee_info.is_exempt_step or callee_info.is_wal_helper:
                continue
            callsites.setdefault(callee_key, set()).add(call_ln)
            if callee_key not in reachable:
                reachable.add(callee_key)
                queue.append(callee_key)

    callsite_tuples = {k: tuple(sorted(v)) for k, v in callsites.items()}
    return reachable, callsite_tuples, True


def audit_python_file(
    *,
    file_path: Path,
    rel_path: str,
    explicit_single_file: bool,
    strict: bool,
    changed_lines: set[int] | None,
) -> list[Finding]:
    """Audits one Python module against rules `DUR01`, `DUR02`, `DUR03`, `DUR05`, and `DUR06`.

    Args:
        file_path: The filesystem path to the Python source file to parse.
        rel_path: The display-relative path reported in emitted findings.
        explicit_single_file: If true, treats non-WAL functions as workflow
            scope when no explicit workflow decorators or markers are present.
            If false, restricts fallback workflow scope to workflow-named
            files.
        strict: If true, promotes `WARNING` findings to `ERROR`. If false,
            keeps `WARNING` findings non-blocking.
        changed_lines: Optional. A set of 1-based changed line numbers used to
            filter findings to touched spans. Defaults to `None`, which returns
            all findings in the file.

    Returns:
        A list of `Finding` objects detected in the module. Returns an empty
        list when no rule violations are found.

    Raises:
        OSError: If `file_path` cannot be opened or read.
        UnicodeDecodeError: If `file_path` does not contain valid UTF-8 text.
        SyntaxError: If the Python source in `file_path` cannot be parsed.
        RecursionError: If the Python AST exceeds the parser recursion limit.
    """
    source = file_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=rel_path)

    module_aliases = _collect_imports(tree.body)
    file_is_workflow_named = _name_has_any(
        file_path.stem, ("workflow", "orchestrat", "durable")
    )
    file_is_wal_named = _name_has_any(file_path.stem, WAL_SCOPE_KEYWORDS)
    reachable_workflow_fns, helper_callsites, has_seed_workflows = (
        _build_workflow_helper_closure(tree)
    )
    file_is_wal_only = file_is_wal_named and not has_seed_workflows

    findings: list[Finding] = []
    total_lines = max(1, len(source.splitlines()))

    # Audit top-level statements (skipping nested defs/classes).
    _audit_block_rules(
        stmts=tree.body,
        aliases=module_aliases,
        rel_path=rel_path,
        strict=strict,
        in_workflow=False,
        in_dur05_scope=False,
        in_wal_scope=file_is_wal_named,
        enclosing_span=(1, total_lines),
        findings=findings,
    )

    def visit_scope(
        body: Sequence[ast.stmt],
        aliases: dict[str, str],
        *,
        enclosing_class_name: str | None = None,
        enclosing_class_workflow: bool = False,
        enclosing_class_step: bool = False,
        enclosing_class_wal: bool = False,
        in_nested_fn: bool = False,
    ) -> None:
        scope_aliases = dict(aliases)
        scope_aliases.update(_collect_imports(body))
        for stmt in body:
            if isinstance(stmt, ast.ClassDef):
                cls_step = enclosing_class_step or _has_step_decorator(
                    stmt.decorator_list
                )
                cls_workflow = (
                    enclosing_class_workflow
                    or _has_workflow_decorator(stmt.decorator_list)
                    or _name_has_any(stmt.name, WORKFLOW_NAME_KEYWORDS)
                )
                cls_wal = enclosing_class_wal or _name_has_any(
                    stmt.name, WAL_SCOPE_KEYWORDS
                )
                visit_scope(
                    stmt.body,
                    scope_aliases,
                    enclosing_class_name=(
                        stmt.name if not in_nested_fn else None
                    ),
                    enclosing_class_workflow=cls_workflow,
                    enclosing_class_step=cls_step,
                    enclosing_class_wal=cls_wal,
                    in_nested_fn=in_nested_fn,
                )
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_end = getattr(stmt, "end_lineno", stmt.lineno) or stmt.lineno
                is_exempt_step = enclosing_class_step or _has_step_decorator(
                    stmt.decorator_list
                )
                fn_key: _FnKey | None = (
                    (enclosing_class_name, stmt.name)
                    if not in_nested_fn
                    else None
                )
                fn_is_workflow_explicit = (
                    enclosing_class_workflow
                    or _has_workflow_decorator(stmt.decorator_list)
                    or _name_has_any(stmt.name, WORKFLOW_NAME_KEYWORDS)
                    or _subtree_contains_step_runner(stmt)
                    or (fn_key is not None and fn_key in reachable_workflow_fns)
                )
                fn_is_wal = (
                    file_is_wal_named
                    or enclosing_class_wal
                    or _name_has_any(stmt.name, WAL_SCOPE_KEYWORDS)
                )
                fallback_workflow = (
                    not has_seed_workflows
                    and (explicit_single_file or file_is_workflow_named)
                    and not file_is_wal_only
                    and not _name_has_any(stmt.name, WAL_SCOPE_KEYWORDS)
                )
                in_workflow = (not is_exempt_step) and (
                    fn_is_workflow_explicit or fallback_workflow
                )
                in_dur05_scope = in_workflow or is_exempt_step
                # Include function header/decorator lines so deleting `@step` or
                # adding `@workflow` triggers DUR01/DUR02 under `--diff-only`.
                first_header_ln = min(
                    [stmt.lineno, *(d.lineno for d in stmt.decorator_list)]
                )
                header_lines = tuple(range(first_header_ln, stmt.lineno + 1))
                callsite_lines = (
                    helper_callsites.get(fn_key, ())
                    if fn_key is not None
                    else ()
                )
                extra_lines = tuple(sorted(set(header_lines) | set(callsite_lines)))
                _audit_block_rules(
                    stmts=stmt.body,
                    aliases=scope_aliases,
                    rel_path=rel_path,
                    strict=strict,
                    in_workflow=in_workflow,
                    in_dur05_scope=in_dur05_scope,
                    in_wal_scope=fn_is_wal,
                    enclosing_span=(stmt.lineno, fn_end),
                    findings=findings,
                    extra_trigger_lines=extra_lines,
                )
                # Visit nested functions/classes inside this function.
                visit_scope(
                    stmt.body,
                    scope_aliases,
                    enclosing_class_name=None,
                    enclosing_class_workflow=in_workflow,
                    enclosing_class_step=is_exempt_step,
                    enclosing_class_wal=fn_is_wal,
                    in_nested_fn=True,
                )

    visit_scope(tree.body, module_aliases)

    if changed_lines is not None:
        findings = [
            f
            for f in findings
            if any(
                ln in changed_lines
                for ln in range(f.span_start, f.span_end + 1)
            )
            or any(ln in changed_lines for ln in f.extra_lines)
        ]

    return findings


def _run_git(cwd: Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Executes a read-only git command without invoking a shell."""
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def _parse_unified_zero_diff(
    diff_text: str,
    git_root: Path,
) -> dict[Path, set[int] | None]:
    """Parses `git diff --unified=0` output into `{resolved_path: changed_lines|None}`."""
    changed: dict[Path, set[int] | None] = {}
    current_path: Path | None = None
    for line in diff_text.splitlines():
        if line.startswith("rename to "):
            renamed_rel = line[len("rename to "):].rstrip("\t")
            renamed_abs = (git_root / renamed_rel).resolve()
            # Full-file audit on pure/modified renames (e.g. `git mv util.py workflow.py`).
            changed[renamed_abs] = None
            current_path = renamed_abs
            continue
        if line.startswith("+++ "):
            raw_target = line[4:].rstrip("\t")
            if raw_target == "/dev/null":
                current_path = None
                continue
            if raw_target.startswith("b/"):
                raw_target = raw_target[2:]
            current_path = (git_root / raw_target).resolve()
            if current_path not in changed:
                changed[current_path] = set()
            continue
        if current_path is None:
            continue
        match = HUNK_RE.match(line)
        if not match:
            continue
        existing = changed.get(current_path)
        if existing is None:
            continue
        start = int(match.group(1))
        count = int(match.group(2)) if match.group(2) is not None else 1
        if count > 0:
            existing.update(range(start, start + count))
        else:
            existing.add(max(1, start))
            existing.add(start + 1)
    return changed


def _merge_changed_maps(
    target_map: dict[Path, set[int] | None],
    incoming: dict[Path, set[int] | None],
) -> None:
    """Merges incoming diff line map into `target_map` (`None` wins as full-file)."""
    for path, line_set in incoming.items():
        if path not in target_map:
            target_map[path] = None if line_set is None else set(line_set)
            continue
        existing = target_map[path]
        if existing is None or line_set is None:
            target_map[path] = None
        else:
            existing.update(line_set)


def _collect_git_diff_changes(
    base_dir: Path,
    base_ref: str,
) -> tuple[dict[Path, set[int] | None] | None, tuple[str, str, str] | None]:
    """Collects tracked diff lines + untracked files under git fail-closed."""
    top_proc = _run_git(base_dir, ["rev-parse", "--show-toplevel"])
    if top_proc.returncode != 0:
        return None, (
            "NOT_A_GIT_REPO",
            f"`{base_dir}` is not inside a git repository.",
            (
                "Run inside a git worktree, omit `--diff-only`, or pass "
                "explicit `--changed-files <csv>`."
            ),
        )
    git_root = Path(top_proc.stdout.strip()).resolve()

    verify_proc = _run_git(
        git_root, ["rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}"]
    )
    changed_map: dict[Path, set[int] | None] = {}

    if verify_proc.returncode == 0:
        diff_proc = _run_git(
            git_root,
            ["diff", "--unified=0", "--no-color", "--no-ext-diff", "-M", base_ref],
        )
        if diff_proc.returncode != 0:
            return None, (
                "GIT_DIFF_FAILED",
                diff_proc.stderr.strip() or f"git diff {base_ref} failed.",
                "Verify `--base-ref` points to a valid commit or branch.",
            )
        _merge_changed_maps(
            changed_map, _parse_unified_zero_diff(diff_proc.stdout, git_root)
        )
    elif base_ref == "HEAD":
        # 0-commit repository: fall back cleanly to staged + unstaged diffs.
        for diff_args in (
            ["diff", "--cached", "--unified=0", "--no-color", "--no-ext-diff", "-M"],
            ["diff", "--unified=0", "--no-color", "--no-ext-diff", "-M"],
        ):
            proc = _run_git(git_root, diff_args)
            if proc.returncode == 0:
                _merge_changed_maps(
                    changed_map, _parse_unified_zero_diff(proc.stdout, git_root)
                )
    else:
        return None, (
            "INVALID_BASE_REF",
            f"Base ref `{base_ref}` does not resolve to a valid git commit.",
            "Pass an existing git ref via `--base-ref` (e.g., `HEAD` or `main`).",
        )

    # Always union untracked files so newly created buggy modules never slip past.
    untracked_proc = _run_git(
        git_root, ["ls-files", "--others", "--exclude-standard", "-z"]
    )
    if untracked_proc.returncode == 0 and untracked_proc.stdout:
        for rel_entry in untracked_proc.stdout.split("\0"):
            if not rel_entry:
                continue
            untracked_abs = (git_root / rel_entry).resolve()
            if untracked_abs.is_file():
                changed_map[untracked_abs] = None

    return changed_map, None


def _discover_python_files(target: Path) -> list[Path]:
    """Discovers Python source files under a file or directory target."""
    if target.is_file():
        return [target]
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = Path(dirpath)
        for fname in sorted(filenames):
            if fname.endswith(".py"):
                files.append((base / fname).resolve())
    return files


def _resolve_changed_files_arg(
    csv_value: str,
    target: Path,
    base_dir: Path,
) -> tuple[set[Path] | None, tuple[str, str, str] | None]:
    """Strictly validates and resolves comma-separated `--changed-files` paths."""
    tokens = [raw.strip() for raw in csv_value.split(",") if raw.strip()]
    if not tokens:
        return None, (
            "INVALID_CHANGED_FILES",
            "`--changed-files` was supplied with no non-empty file paths.",
            "Pass one or more existing file paths separated by commas, or omit `--changed-files`.",
        )

    resolved: set[Path] = set()
    for item in tokens:
        candidate = Path(item)
        if candidate.is_absolute():
            path_obj = candidate.resolve()
        else:
            under_base = (base_dir / candidate).resolve()
            if under_base.exists():
                path_obj = under_base
            else:
                path_obj = candidate.resolve()

        if not path_obj.exists() or not path_obj.is_file():
            return None, (
                "CHANGED_FILE_NOT_FOUND",
                f"`--changed-files` entry does not exist or is not a file: {item!r}.",
                "Verify every path listed in `--changed-files` exists under the target path.",
            )

        in_scope = (
            path_obj == target
            if target.is_file()
            else path_obj.is_relative_to(target)
        )
        if not in_scope:
            return None, (
                "CHANGED_FILE_OUT_OF_SCOPE",
                f"`--changed-files` entry `{item}` resolves outside target `{target}`.",
                "List only files contained within the `audit-code` target path.",
            )
        resolved.add(path_obj)

    return resolved, None


def _display_rel_path(path: Path, base_dir: Path) -> str:
    """Formats a file path relative to `base_dir` when contained, else name."""
    try:
        return path.relative_to(base_dir).as_posix()
    except ValueError:
        return path.name


def run_audit_code(args: argparse.Namespace) -> int:
    """Runs the `audit-code` subcommand and writes the formatted audit report.

    Args:
        args: The parsed CLI arguments namespace for `audit-code`, containing
            `path`, `diff_only`, `base_ref`, `changed_files`, `strict`, and
            `as_json`.

    Returns:
        The process exit code: `0` when the audit passes, `1` when error
        findings are reported, or `2` when a path, git, parse, or read error
        occurs.
    """
    target = Path(args.path).resolve()
    if not target.exists():
        return _emit_runtime_error(
            "PATH_NOT_FOUND",
            f"Target path does not exist: {args.path}",
            "Provide an existing Python file or directory path to `audit-code`.",
            args.as_json,
        )

    explicit_single_file = target.is_file()
    base_dir = target.parent if explicit_single_file else target
    candidate_files = _discover_python_files(target)

    changed_map: dict[Path, set[int] | None] | None = None
    if args.changed_files is not None:
        listed, err = _resolve_changed_files_arg(
            args.changed_files, target, base_dir
        )
        if err is not None:
            return _emit_runtime_error(err[0], err[1], err[2], args.as_json)
        assert listed is not None
        changed_map = {p: None for p in listed}
        audit_targets = [
            p for p in sorted(listed) if explicit_single_file or p.suffix == ".py"
        ]
    elif args.diff_only:
        changed_map, err = _collect_git_diff_changes(base_dir, args.base_ref)
        if err is not None:
            return _emit_runtime_error(err[0], err[1], err[2], args.as_json)
        assert changed_map is not None
        audit_targets = [f for f in candidate_files if f in changed_map]
    else:
        audit_targets = candidate_files

    all_findings: list[Finding] = []
    checked_files: list[str] = []

    for py_file in audit_targets:
        rel_path = _display_rel_path(py_file, base_dir)
        checked_files.append(rel_path)
        changed_lines = (
            changed_map.get(py_file) if changed_map is not None else None
        )
        try:
            file_findings = audit_python_file(
                file_path=py_file,
                rel_path=rel_path,
                explicit_single_file=explicit_single_file,
                strict=args.strict,
                changed_lines=changed_lines,
            )
        except SyntaxError as exc:
            return _emit_runtime_error(
                "SYNTAX_ERROR",
                f"Failed to parse `{rel_path}:{exc.lineno}`: {exc.msg}",
                "Fix the Python syntax error before running durable workflow checks.",
                args.as_json,
            )
        except RecursionError:
            return _emit_runtime_error(
                "AST_DEPTH_EXCEEDED",
                f"AST nesting depth exceeded Python parser limit in `{rel_path}`.",
                "Refactor excessively nested expressions before auditing.",
                args.as_json,
            )
        except (OSError, UnicodeDecodeError) as exc:
            return _emit_runtime_error(
                "FILE_UNREADABLE",
                f"Unable to decode or read `{rel_path}` as UTF-8: {exc}",
                "Ensure the target source file is readable valid UTF-8 text.",
                args.as_json,
            )
        all_findings.extend(file_findings)

    return _emit_report(
        findings=all_findings,
        checked_files=checked_files,
        diff_only=bool(args.diff_only or args.changed_files is not None),
        as_json=args.as_json,
    )


@dataclasses.dataclass
class _StepReplayState:
    """Tracks deterministic replay and Saga compensation state for one step."""

    seen_started: bool = False
    completed_seq: int | None = None
    completed_lineno: int | None = None
    completed_output_hash: str | None = None
    completed_input_hash: str | None = None
    last_status: str | None = None
    last_lineno: int = 1
    requires_compensation: bool = False
    compensated: bool = False


def _reject_nonstandard_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (`NaN`, `Infinity`, `-Infinity`)."""
    raise ValueError(f"Non-standard JSON constant `{token}`")


def verify_wal_file(
    *,
    wal_path: Path,
    display_path: str,
    strict: bool,
) -> list[Finding]:
    """Replays and validates an append-only JSONL Write-Ahead Log file.

    Args:
        wal_path: The filesystem path to the JSONL Write-Ahead Log file.
        display_path: The path string included in emitted finding locations.
        strict: If true, promotes `WARNING` findings to `ERROR`. If false,
            keeps `WARNING` findings non-blocking.

    Returns:
        A list of `Finding` objects for `DUR04` and `DUR05` violations found
        during replay. Returns an empty list when the log is valid.

    Raises:
        OSError: If `wal_path` cannot be opened or read.
    """
    raw_bytes = wal_path.read_bytes()
    findings: list[Finding] = []
    max_seq: int | None = None
    steps: dict[tuple[str, str], _StepReplayState] = {}
    # workflow_id -> ordered list of seen step_ids
    workflow_steps: dict[str, list[str]] = {}

    def add_dur04(lineno: int, message: str, instruction: str) -> None:
        findings.append(
            _make_finding(
                severity="ERROR",
                strict=strict,
                code="DUR04",
                wall="W1-Contract",
                path=f"{display_path}:{lineno}",
                message=message,
                instruction=instruction,
                span_start=lineno,
                span_end=lineno,
            )
        )

    for lineno, raw_line_bytes in enumerate(raw_bytes.splitlines(), 1):
        if not raw_line_bytes.strip():
            continue
        try:
            raw_line = raw_line_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            add_dur04(
                lineno,
                f"Corrupted non-UTF-8 WAL bytes (torn write): {exc}.",
                (
                    "Truncate or repair the torn WAL tail record and enforce "
                    "`flush()` + `os.fsync()` on every append."
                ),
            )
            continue

        try:
            record: Any = json.loads(
                raw_line, parse_constant=_reject_nonstandard_json_constant
            )
        except (json.JSONDecodeError, ValueError) as exc:
            detail = exc.msg if isinstance(exc, json.JSONDecodeError) else str(exc)
            add_dur04(
                lineno,
                f"Malformed or truncated JSONL WAL record: {detail}.",
                (
                    "Repair or truncate the torn/invalid WAL entry before replay "
                    "and commit RFC-8259 JSON records with `flush()` + `os.fsync()`."
                ),
            )
            continue

        if not isinstance(record, dict):
            add_dur04(
                lineno,
                "WAL record must be a JSON object.",
                "Serialize every WAL entry as a flat JSON object with required fields.",
            )
            continue

        # Validate `seq` (int, not bool, strictly monotonic).
        seq = record.get("seq")
        seq_valid = isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0
        if not seq_valid:
            add_dur04(
                lineno,
                f"Invalid or missing integer `seq` field: {seq!r}.",
                "Assign a strictly increasing non-negative integer `seq` to every WAL entry.",
            )
        else:
            if max_seq is not None and seq <= max_seq:
                add_dur04(
                    lineno,
                    f"Non-monotonic WAL sequence `seq={seq}` after `seq={max_seq}`.",
                    "Write WAL records strictly append-only with monotonically increasing `seq`.",
                )
            else:
                max_seq = seq

        workflow_id = record.get("workflow_id")
        step_id = record.get("step_id")
        status = record.get("status")
        input_hash = record.get("input_hash")

        record_ok = True
        if not isinstance(workflow_id, str) or not workflow_id.strip():
            add_dur04(
                lineno,
                "Missing or empty string `workflow_id`.",
                "Include a non-empty `workflow_id` on every WAL record.",
            )
            record_ok = False
        if not isinstance(step_id, str) or not step_id.strip():
            add_dur04(
                lineno,
                "Missing or empty string `step_id`.",
                "Include a deterministic non-empty `step_id` on every WAL record.",
            )
            record_ok = False
        if not isinstance(status, str) or status not in VALID_WAL_STATUSES:
            add_dur04(
                lineno,
                (
                    f"Invalid WAL `status`: {status!r}. Expected one of "
                    f"{sorted(VALID_WAL_STATUSES)}."
                ),
                "Emit only canonical WAL statuses (`STARTED`, `COMPLETED`, `FAILED`, `COMPENSATION_SCHEDULED`, `COMPENSATED`).",
            )
            record_ok = False
        if not isinstance(input_hash, str) or not input_hash.strip():
            add_dur04(
                lineno,
                "Missing or empty string `input_hash`.",
                "Record a deterministic `input_hash` for every WAL entry.",
            )
            record_ok = False

        atomic_val = record.get("atomic", False)
        if "atomic" in record and not isinstance(atomic_val, bool):
            add_dur04(
                lineno,
                f"Field `atomic` must be boolean, got {type(atomic_val).__name__}.",
                "Set `\"atomic\": true` (boolean) only for explicit single-entry commits.",
            )
            record_ok = False

        req_comp_val = record.get("requires_compensation", False)
        if "requires_compensation" in record and not isinstance(
            req_comp_val, bool
        ):
            add_dur04(
                lineno,
                (
                    "Field `requires_compensation` must be boolean, got "
                    f"{type(req_comp_val).__name__}."
                ),
                "Set `\"requires_compensation\": true|false` using a JSON boolean.",
            )
            record_ok = False

        output_hash = record.get("output_hash")
        if status == "COMPLETED" and (
            not isinstance(output_hash, str) or not output_hash.strip()
        ):
            add_dur04(
                lineno,
                "Record with `status='COMPLETED'` is missing non-empty `output_hash`.",
                "Persist a deterministic `output_hash` before advancing past a completed step.",
            )
            record_ok = False

        if not record_ok:
            continue

        assert isinstance(workflow_id, str)
        assert isinstance(step_id, str)
        assert isinstance(status, str)
        assert isinstance(input_hash, str)

        key = (workflow_id, step_id)
        if key not in steps:
            steps[key] = _StepReplayState()
            workflow_steps.setdefault(workflow_id, []).append(step_id)
        st = steps[key]
        if req_comp_val:
            st.requires_compensation = True

        if status == "STARTED":
            if st.completed_output_hash is not None:
                add_dur04(
                    lineno,
                    (
                        f"Illegal transition `COMPLETED -> STARTED` for "
                        f"({workflow_id!r}, {step_id!r})."
                    ),
                    (
                        "Return the recorded WAL output on replay instead of "
                        "re-starting an already-completed step."
                    ),
                )
                continue
            st.seen_started = True
        elif status == "FAILED":
            if st.completed_output_hash is not None:
                add_dur04(
                    lineno,
                    (
                        f"Illegal transition `COMPLETED -> FAILED` for "
                        f"({workflow_id!r}, {step_id!r}): committed steps are immutable."
                    ),
                    (
                        "Never transition an already-`COMPLETED` step to `FAILED`; "
                        "record failure under the failing step ID and schedule "
                        "Saga compensation (`COMPENSATION_SCHEDULED` -> `COMPENSATED`)."
                    ),
                )
                continue
        elif status == "COMPLETED":
            assert isinstance(output_hash, str)
            if st.completed_output_hash is not None:
                if output_hash != st.completed_output_hash:
                    add_dur04(
                        lineno,
                        (
                            f"Replay conflict for ({workflow_id!r}, {step_id!r}): "
                            f"duplicate `COMPLETED` has mismatched `output_hash` "
                            f"({output_hash!r} != {st.completed_output_hash!r})."
                        ),
                        (
                            "Enforce append-only replay deduplication and return "
                            "the original cached output without diverging."
                        ),
                    )
                elif input_hash != st.completed_input_hash:
                    add_dur04(
                        lineno,
                        (
                            f"Replay conflict for ({workflow_id!r}, {step_id!r}): "
                            f"duplicate `COMPLETED` has mismatched `input_hash`."
                        ),
                        "Keep step inputs deterministic across replays.",
                    )
            else:
                if st.last_status == "FAILED" and atomic_val is not True:
                    add_dur04(
                        lineno,
                        (
                            f"Illegal transition `FAILED -> COMPLETED` for "
                            f"({workflow_id!r}, {step_id!r}) without a retry "
                            "`STARTED` record or `\"atomic\": true`."
                        ),
                        (
                            "Log an explicit retry `STARTED` record before "
                            "re-attempting a failed step, or mark a single-entry "
                            "atomic retry commit with `\"atomic\": true`."
                        ),
                    )
                elif not st.seen_started and atomic_val is not True:
                    add_dur04(
                        lineno,
                        (
                            f"Illegal transition for ({workflow_id!r}, {step_id!r}): "
                            "`COMPLETED` without prior `STARTED` and without "
                            "`\"atomic\": true`."
                        ),
                        (
                            "Log `STARTED` before executing the external call, or "
                            "mark explicit single-entry commits with `\"atomic\": true`."
                        ),
                    )
                st.completed_seq = seq if seq_valid else lineno
                st.completed_lineno = lineno
                st.completed_output_hash = output_hash
                st.completed_input_hash = input_hash
        elif status in ("COMPENSATED", "COMPENSATION_SCHEDULED"):
            st.compensated = True

        st.last_status = status
        st.last_lineno = lineno

    # DUR05: Check Saga compensation on workflows with a terminal FAILED step.
    for workflow_id, step_ids in workflow_steps.items():
        failed_states = [
            (sid, steps[(workflow_id, sid)])
            for sid in step_ids
            if steps[(workflow_id, sid)].last_status == "FAILED"
        ]
        if not failed_states:
            continue
        failed_lineno = max(st.last_lineno for _, st in failed_states)
        for sid in step_ids:
            st = steps[(workflow_id, sid)]
            if (
                st.completed_output_hash is not None
                and st.completed_lineno is not None
                and st.completed_lineno < failed_lineno
                and st.requires_compensation
                and not st.compensated
            ):
                findings.append(
                    _make_finding(
                        severity="ERROR",
                        strict=strict,
                        code="DUR05",
                        wall="W3-MonolithLifecycle",
                        path=f"{display_path}:{failed_lineno}",
                        message=(
                            f"Uncompensated Saga step `{sid}` in failed workflow "
                            f"`{workflow_id}`: committed with "
                            "`requires_compensation=true` but lacks `COMPENSATED` "
                            "or `COMPENSATION_SCHEDULED`."
                        ),
                        instruction=(
                            "Schedule and record a compensating Saga transaction "
                            "(`COMPENSATION_SCHEDULED` -> `COMPENSATED`) for "
                            f"step `{sid}` when workflow `{workflow_id}` fails."
                        ),
                        span_start=failed_lineno,
                        span_end=failed_lineno,
                    )
                )

    return findings


def run_verify_wal(args: argparse.Namespace) -> int:
    """Runs the `verify-wal` subcommand and writes the formatted replay report.

    Args:
        args: The parsed CLI arguments namespace for `verify-wal`, containing
            `wal_path`, `strict`, and `as_json`.

    Returns:
        The process exit code: `0` when WAL verification passes, `1` when error
        findings are reported, or `2` when the WAL file cannot be read.
    """
    wal_path = Path(args.wal_path).resolve()
    if not wal_path.exists() or not wal_path.is_file():
        return _emit_runtime_error(
            "WAL_UNREADABLE",
            f"WAL file does not exist or is not a regular file: {args.wal_path}",
            "Provide an existing, readable JSONL Write-Ahead Log file path.",
            args.as_json,
        )

    display_path = args.wal_path
    try:
        findings = verify_wal_file(
            wal_path=wal_path,
            display_path=display_path,
            strict=args.strict,
        )
    except OSError as exc:
        return _emit_runtime_error(
            "WAL_UNREADABLE",
            f"Unable to read WAL file `{display_path}`: {exc}",
            "Verify WAL file permissions and storage availability.",
            args.as_json,
        )

    return _emit_report(
        findings=findings,
        checked_files=[display_path],
        diff_only=False,
        as_json=args.as_json,
    )


def _emit_report(
    *,
    findings: Sequence[Finding],
    checked_files: Sequence[str],
    diff_only: bool,
    as_json: bool,
) -> int:
    """Renders text or JSON output and returns exit code 0 or 1."""
    error_count = sum(1 for f in findings if f.severity == "ERROR")
    warning_count = sum(1 for f in findings if f.severity == "WARNING")
    passed = error_count == 0

    if as_json:
        payload = {
            "tool": TOOL_NAME,
            "passed": passed,
            "error_count": error_count,
            "warning_count": warning_count,
            "diff_only": diff_only,
            "checked_files": list(checked_files),
            "findings": [f.to_dict() for f in findings],
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    else:
        for f in findings:
            sys.stdout.write(
                f"[{f.severity}] {f.code} [{f.wall}] {f.path}: {f.message}\n"
                f"  Instruction: {f.instruction}\n"
            )
        status = "PASSED" if passed else "FAILED"
        sys.stdout.write(
            f"{TOOL_NAME} {status}: files={len(checked_files)} "
            f"errors={error_count} warnings={warning_count}\n"
        )
    return 0 if passed else 1


def _build_parser(
    raw_argv: Sequence[str] | None = None,
) -> JsonAwareArgumentParser:
    """Constructs the CLI parser with `audit-code` and `verify-wal` subcommands."""
    parser = JsonAwareArgumentParser(
        prog=TOOL_NAME,
        raw_argv=raw_argv,
        description=(
            "Deterministic AST and Write-Ahead Log verifier for durable "
            "long-horizon agent workflows (DUR01-DUR06)."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    audit_p = subparsers.add_parser(
        "audit-code",
        raw_argv=raw_argv,
        help="AST-audit Python workflow and WAL persistence modules.",
    )
    audit_p.add_argument(
        "path",
        help="Python file or directory to audit.",
    )
    audit_p.add_argument(
        "--diff-only",
        action="store_true",
        help="Audit only git-changed lines and untracked files (fail-closed outside git).",
    )
    audit_p.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for `--diff-only` (default: HEAD).",
    )
    audit_p.add_argument(
        "--changed-files",
        default=None,
        help="Comma-separated list of changed files to audit.",
    )
    audit_p.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (e.g., DUR06) to ERROR.",
    )
    audit_p.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output to stdout.",
    )

    wal_p = subparsers.add_parser(
        "verify-wal",
        raw_argv=raw_argv,
        help="Deterministically replay and verify a JSONL Write-Ahead Log file.",
    )
    wal_p.add_argument(
        "wal_path",
        help="Path to the append-only JSONL Write-Ahead Log file.",
    )
    wal_p.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings to ERROR.",
    )
    wal_p.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON output to stdout.",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the durable-workflow and WAL verification CLI.

    Args:
        argv: Optional. The command-line argument sequence to parse. Defaults
            to `None`, which reads `sys.argv[1:]`.

    Returns:
        The process exit code: `0` when verification passes, `1` when error
        findings are reported, or `2` when a usage, path, git, parse, or read
        error occurs.

    Raises:
        SystemExit: If CLI argument parsing fails or `--help` is requested.
    """
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    parser = _build_parser(effective_argv)
    args = parser.parse_args(effective_argv)
    if args.command == "audit-code":
        return run_audit_code(args)
    if args.command == "verify-wal":
        return run_verify_wal(args)
    return _emit_runtime_error(
        "UNKNOWN_COMMAND",
        f"Unsupported subcommand: {args.command!r}",
        "Use `audit-code` or `verify-wal`.",
        bool(getattr(args, "as_json", False)),
    )


if __name__ == "__main__":
    raise SystemExit(main())
