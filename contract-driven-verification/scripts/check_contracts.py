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
"""Verifies contract parity and audits Python test suites (CDC01-CDC06).

Validates test doubles and consumer contracts against provider JSON schemas,
and inspects Python test suites for intolerant readers, unowned I/O mocks,
interaction-only tests, and unbound external test doubles.

Typical usage example:

    python3 -B check_contracts.py verify-parity \\
        --provider contracts/provider.json \\
        --consumers contracts/consumers/ \\
        --doubles contracts/doubles/ \\
        --strict --json

    python3 -B check_contracts.py audit-tests tests/ --diff-only --strict --json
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

TOOL_NAME = "check_contracts"

SKIP_DIRS: frozenset[str] = frozenset({
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
})

VALID_JSON_TYPES: frozenset[str] = frozenset({
    "string",
    "integer",
    "number",
    "boolean",
    "array",
    "object",
    "null",
})

UNOWNED_IO_MODULES: frozenset[str] = frozenset({
    "requests",
    "httpx",
    "urllib",
    "http.client",
    "socket",
    "aiohttp",
    "grpc",
    "boto3",
    "redis",
    "websockets",
    "openai",
    "anthropic",
    "google.genai",
})

BOUNDARY_VAR_TOKENS: frozenset[str] = frozenset({
    "client",
    "session",
    "transport",
    "gateway",
    "api",
})

MAGIC_MOCK_NAMES: frozenset[str] = frozenset({
    "MagicMock",
    "AsyncMock",
    "NonCallableMagicMock",
    "unittest.mock.MagicMock",
    "unittest.mock.AsyncMock",
    "unittest.mock.NonCallableMagicMock",
    "mock.MagicMock",
    "mock.AsyncMock",
    "mock.NonCallableMagicMock",
})

MOCK_INTERACTION_ASSERTS: frozenset[str] = frozenset({
    "assert_called",
    "assert_called_once",
    "assert_called_with",
    "assert_called_once_with",
    "assert_any_call",
    "assert_has_calls",
    "assert_not_called",
    "assert_awaited",
    "assert_awaited_once",
    "assert_awaited_with",
    "assert_awaited_once_with",
    "assert_any_await",
    "assert_has_awaits",
    "assert_not_awaited",
})

EXTERNAL_PAYLOAD_TOKENS: frozenset[str] = frozenset({
    "resp",
    "response",
    "payload",
    "body",
    "data",
    "msg",
    "message",
    "event",
    "record",
    "result",
    "dto",
    "doc",
    "document",
    "json",
    "wire",
    "envelope",
    "reply",
    "api",
    "external",
    "provider",
    "raw",
    "parsed",
})

EXTERNAL_DOUBLE_TOKENS: frozenset[str] = frozenset({
    "client",
    "gateway",
    "adapter",
    "service",
    "api",
    "provider",
    "transport",
    "http",
    "rpc",
    "sdk",
    "store",
    "broker",
})

LOCAL_UTILITY_DOUBLE_TOKENS: frozenset[str] = frozenset({
    "clock",
    "timer",
    "time",
    "sleeper",
    "rng",
    "prng",
    "random",
    "uuid",
    "counter",
    "logger",
    "metric",
    "metrics",
    "idgen",
    "idgenerator",
})

OUTBOUND_IO_VERBS: frozenset[str] = frozenset({
    "request",
    "fetch",
    "post",
    "put",
    "patch",
    "delete",
    "send",
    "send_request",
    "publish",
    "dispatch",
    "invoke",
    "call_api",
    "charge",
    "refund",
    "submit",
    "query",
    "execute_rpc",
    "http_get",
    "http_post",
    "get_json",
    "post_json",
})

CONTRACT_BINDING_ATTRS: frozenset[str] = frozenset({
    "CONTRACT_SCHEMA",
    "CONTRACT_REF",
    "contract_schema",
    "contract_ref",
})

DOCSTRING_CONTRACT_RE = re.compile(
    r"(?i)(?:\b(?:contract_ref|contract_schema)\s*[:=]\s*\S+"
    r"|\bcontract\s*:\s*\S+"
    r"|\bcontracts?/[A-Za-z0-9_./-]+\.json\b"
    r"|\bschema\s*:\s*\S+\.json\b)"
)

TOLERANT_READER_PROBE_KEY = "__tolerant_reader_probe__"
TOLERANT_READER_PROBE_VALUE = "extra"

_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_TOKEN_SPLIT_RE = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)|[0-9]+")


@dataclasses.dataclass(frozen=True)
class Finding:
    """Represents one contract parity or test-audit violation.

    Attributes:
        severity: The finding severity level, such as `ERROR` or `WARNING`.
        code: The rule identifier, such as `CDC01` through `CDC06`.
        wall: The verification category label for the finding.
        path: The portable relative POSIX path of the audited file.
        message: A human-readable description of the violation.
        instruction: A concrete remediation step for resolving the violation.
        start_line: Optional. The 1-based starting line number of the
            violation, or `None` when not tied to a source span. Defaults to
            `None`.
        end_line: Optional. The 1-based ending line number of the violation,
            or `None` when not tied to a source span. Defaults to `None`.
    """

    severity: str
    code: str
    wall: str
    path: str
    message: str
    instruction: str
    start_line: int | None = None
    end_line: int | None = None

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


class FatalToolError(Exception):
    """Signals an unrecoverable CLI or input error that terminates with exit code 2.

    Attributes:
        code: A machine-readable error code describing the failure.
        message: A human-readable explanation of the error.
        instruction: A remediation action for correcting the input or command.
    """

    def __init__(self, code: str, message: str, instruction: str) -> None:
        """Creates a fatal tool error with structured remediation metadata.

        Args:
            code: A machine-readable error identifier.
            message: A human-readable description of the failure.
            instruction: A remediation instruction for the caller.
        """
        super().__init__(message)
        self.code = code
        self.message = message
        self.instruction = instruction


def _emit_fatal(
    code: str,
    message: str,
    instruction: str,
    as_json: bool,
) -> int:
    """Emits an exit-2 error payload as JSON (when requested) or stderr text."""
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
        code = _emit_fatal(
            "CLI_USAGE_ERROR",
            message,
            (
                "Run `python3 -B check_contracts.py --help` or "
                "`<subcommand> --help` to inspect required flags."
            ),
            as_json,
        )
        raise SystemExit(code)


def _split_tokens(identifier: str) -> set[str]:
    """Splits snake_case or CamelCase identifiers into lowercase tokens."""
    tokens: set[str] = set()
    for part in identifier.split("_"):
        if not part:
            continue
        found = _TOKEN_SPLIT_RE.findall(part)
        if found:
            tokens.update(tok.lower() for tok in found)
        else:
            tokens.add(part.lower())
    return tokens


def _display_path(path: Path, base: Path | None = None) -> str:
    """Formats a portable relative POSIX path without leaking host directories."""
    resolved = path.resolve()
    candidates = [base.resolve()] if base is not None else []
    candidates.append(Path.cwd().resolve())
    for root in candidates:
        try:
            rel = resolved.relative_to(root)
            return rel.as_posix() or resolved.name
        except ValueError:
            continue
    return resolved.name


def _matches_json_type(value: Any, expected_type: str) -> bool:
    """Validates a Python JSON value against a JSON Schema primitive type.

    Explicitly guards Python's `bool`-is-subclass-of-`int` trap so booleans
    are rejected for `integer` and `number`.
    """
    if expected_type == "boolean":
        return isinstance(value, bool)
    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected_type == "number":
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and (not isinstance(value, float) or math.isfinite(value))
        )
    if expected_type == "string":
        return isinstance(value, str)
    if expected_type == "array":
        return isinstance(value, list)
    if expected_type == "object":
        return isinstance(value, dict)
    if expected_type == "null":
        return value is None
    return False


def _json_type_name(value: Any) -> str:
    """Returns the JSON Schema type label for a Python value."""
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    if value is None:
        return "null"
    return type(value).__name__


def _enum_contains(enum_values: Sequence[Any], value: Any) -> bool:
    """Checks enum membership without conflating Python bool and int values."""
    for candidate in enum_values:
        if isinstance(candidate, bool) != isinstance(value, bool):
            continue
        if candidate == value:
            return True
    return False


def _normalize_schema_types(raw_type: Any, path_label: str) -> list[str]:
    """Normalizes a schema `type` field into a list of valid type names."""
    if raw_type is None:
        return []
    if isinstance(raw_type, str):
        types = [raw_type]
    elif isinstance(raw_type, list) and all(isinstance(t, str) for t in raw_type):
        types = list(raw_type)
    else:
        raise FatalToolError(
            "INVALID_SCHEMA",
            f"Invalid `type` declaration in {path_label}: {raw_type!r}.",
            "Use a JSON Schema type string or list of valid type strings.",
        )
    invalid = [t for t in types if t not in VALID_JSON_TYPES]
    if invalid:
        raise FatalToolError(
            "INVALID_SCHEMA",
            f"Unsupported JSON Schema type(s) {invalid} in {path_label}.",
            f"Use supported types: {', '.join(sorted(VALID_JSON_TYPES))}.",
        )
    return types


def _reject_json_constant(token: str) -> NoReturn:
    """Rejects non-RFC-8259 JSON constants (NaN, Infinity, -Infinity)."""
    raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")


def _validate_schema_structure(
    schema: Any,
    path_label: str,
    field_path: str = "$",
) -> dict[str, Any]:
    """Validates structural integrity of a provider/consumer JSON schema iteratively."""
    stack: list[tuple[Any, str]] = [(schema, field_path)]
    while stack:
        cur, cur_path = stack.pop()
        if not isinstance(cur, dict):
            raise FatalToolError(
                "INVALID_SCHEMA",
                f"Schema node at {path_label} ({cur_path}) must be a JSON object.",
                "Provide a valid JSON object schema with `properties`/`required`.",
            )
        if "type" in cur:
            _normalize_schema_types(cur["type"], f"{path_label}:{cur_path}")
        if "required" in cur:
            req = cur["required"]
            if not isinstance(req, list) or not all(isinstance(k, str) for k in req):
                raise FatalToolError(
                    "INVALID_SCHEMA",
                    f"`required` in {path_label} ({cur_path}) must be a list of strings.",
                    "Define `required` as a JSON array of required property names.",
                )
        if "additionalProperties" in cur and not isinstance(
            cur["additionalProperties"], bool
        ):
            raise FatalToolError(
                "INVALID_SCHEMA",
                f"`additionalProperties` in {path_label} ({cur_path}) must be boolean.",
                "Set `additionalProperties` to true or false.",
            )
        if "enum" in cur and not isinstance(cur["enum"], list):
            raise FatalToolError(
                "INVALID_SCHEMA",
                f"`enum` in {path_label} ({cur_path}) must be a JSON array.",
                "Define `enum` as a JSON list of allowed values.",
            )
        if "maxProperties" in cur:
            max_props = cur["maxProperties"]
            if not (isinstance(max_props, int) and not isinstance(max_props, bool)):
                raise FatalToolError(
                    "INVALID_SCHEMA",
                    f"`maxProperties` in {path_label} ({cur_path}) must be an integer.",
                    "Set `maxProperties` to a non-negative integer or remove it.",
                )
        if "items" in cur:
            stack.append((cur["items"], f"{cur_path}[]"))
        if "properties" in cur:
            props = cur["properties"]
            if not isinstance(props, dict):
                raise FatalToolError(
                    "INVALID_SCHEMA",
                    f"`properties` in {path_label} ({cur_path}) must be a JSON object.",
                    "Define `properties` as a mapping of field names to field schemas.",
                )
            for key, sub in reversed(list(props.items())):
                stack.append((sub, f"{cur_path}.{key}"))
    return schema


def _load_json_object(path: Path, label: str) -> dict[str, Any]:
    """Reads and parses a strict RFC-8259 JSON object file, failing closed on errors."""
    if not path.exists():
        raise FatalToolError(
            "MISSING_PATH",
            f"{label} path does not exist: {path}",
            f"Pass an existing file path for {label}.",
        )
    if not path.is_file():
        raise FatalToolError(
            "INVALID_PATH",
            f"{label} path is not a file: {path}",
            f"Pass a JSON file path for {label}.",
        )
    try:
        raw_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise FatalToolError(
            "READ_ERROR",
            f"Unable to decode {label} JSON at {path.name}: {err}",
            f"Ensure {path.name} is a readable UTF-8 JSON file.",
        ) from err
    try:
        parsed = json.loads(raw_text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as err:
        raise FatalToolError(
            "INVALID_JSON",
            f"Failed to parse {label} JSON at {path.name}: {err}",
            f"Fix invalid JSON syntax or non-finite constants in {path.name} and re-run.",
        ) from err
    if not isinstance(parsed, dict):
        raise FatalToolError(
            "INVALID_SCHEMA",
            f"Top-level JSON in {path.name} must be an object.",
            "Wrap contract or test-double content in a JSON object.",
        )
    return parsed


def _collect_json_files(target: Path, flag_name: str) -> tuple[list[Path], Path]:
    """Collects one JSON file or all JSON files within a directory."""
    if not target.exists():
        raise FatalToolError(
            "MISSING_PATH",
            f"{flag_name} path does not exist: {target}",
            f"Pass an existing JSON file or directory for {flag_name}.",
        )
    if target.is_file():
        return [target], target.parent
    if target.is_dir():
        files = sorted(
            p for p in target.rglob("*.json") if p.is_file()
        )
        if not files:
            raise FatalToolError(
                "EMPTY_TARGET_DIR",
                f"No JSON files found under {flag_name} directory: {target}",
                f"Add one or more `.json` files under {target} or pass a file path.",
            )
        return files, target
    raise FatalToolError(
        "INVALID_PATH",
        f"{flag_name} path is neither a file nor directory: {target}",
        f"Pass a readable file or directory for {flag_name}.",
    )


def _validate_double_against_provider(
    payload: Any,
    schema: dict[str, Any],
    *,
    double_name: str,
    rel_path: str,
    field_path: str,
    findings: list[Finding],
) -> None:
    """Validates a test-double payload iteratively against a provider schema (CDC01)."""
    instruction = (
        "Update the test double to match the verified provider schema and "
        "regenerate contract fixtures."
    )
    stack: list[tuple[Any, dict[str, Any], str]] = [(payload, schema, field_path)]

    while stack:
        cur_payload, cur_schema, cur_path = stack.pop()
        expected_types = _normalize_schema_types(cur_schema.get("type"), rel_path)
        if not expected_types and (
            "properties" in cur_schema or "required" in cur_schema
        ):
            expected_types = ["object"]

        if expected_types and not any(
            _matches_json_type(cur_payload, t) for t in expected_types
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDC01",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Double '{double_name}' field '{cur_path}' has type "
                        f"'{_json_type_name(cur_payload)}', expected "
                        f"{'/'.join(expected_types)}."
                    ),
                    instruction=instruction,
                )
            )
            continue

        if "enum" in cur_schema and not _enum_contains(
            cur_schema["enum"], cur_payload
        ):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDC01",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Double '{double_name}' field '{cur_path}' value "
                        f"{cur_payload!r} is not in provider enum "
                        f"{cur_schema['enum']!r}."
                    ),
                    instruction=instruction,
                )
            )

        if isinstance(cur_payload, dict):
            properties: dict[str, Any] = cur_schema.get("properties", {})
            required: list[str] = cur_schema.get("required", [])
            allow_extra = cur_schema.get("additionalProperties") is True

            for req_key in required:
                if req_key not in cur_payload:
                    sub_path = (
                        f"{cur_path}.{req_key}" if cur_path != "$" else req_key
                    )
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDC01",
                            wall="W1-Contract",
                            path=rel_path,
                            message=(
                                f"Double '{double_name}' omits provider-required "
                                f"field '{sub_path}'."
                            ),
                            instruction=instruction,
                        )
                    )

            if not allow_extra:
                for key in sorted(cur_payload.keys()):
                    if key not in properties:
                        sub_path = f"{cur_path}.{key}" if cur_path != "$" else key
                        findings.append(
                            Finding(
                                severity="ERROR",
                                code="CDC01",
                                wall="W1-Contract",
                                path=rel_path,
                                message=(
                                    f"Double '{double_name}' invents undocumented "
                                    f"field '{sub_path}' absent from provider schema."
                                ),
                                instruction=instruction,
                            )
                        )

            for key, val in reversed(list(cur_payload.items())):
                if key in properties:
                    sub_path = f"{cur_path}.{key}" if cur_path != "$" else key
                    stack.append((val, properties[key], sub_path))

        elif isinstance(cur_payload, list) and "items" in cur_schema:
            item_schema = cur_schema["items"]
            for idx in range(len(cur_payload) - 1, -1, -1):
                stack.append((cur_payload[idx], item_schema, f"{cur_path}[{idx}]"))


def _provider_types_satisfy_consumer(
    provider_types: Sequence[str],
    consumer_types: Sequence[str],
) -> bool:
    """Returns True if every type producible by provider is accepted by consumer."""
    if not consumer_types:
        return True
    if not provider_types:
        return False
    accepted: set[str] = set(consumer_types)
    if "number" in accepted:
        accepted.add("integer")
    return all(pt in accepted for pt in provider_types)


def _check_consumer_against_provider(
    consumer_schema: dict[str, Any],
    provider_schema: dict[str, Any],
    *,
    consumer_name: str,
    rel_path: str,
    field_path: str,
    findings: list[Finding],
) -> None:
    """Checks provider schema compatibility against consumer obligations iteratively (CDC02)."""
    instruction = (
        "Restore backward compatibility via Parallel Change "
        "(Expand-Migrate-Contract) or coordinate consumer contract migration "
        "before removing or narrowing the field."
    )
    stack: list[tuple[dict[str, Any], dict[str, Any], str]] = [
        (consumer_schema, provider_schema, field_path)
    ]

    while stack:
        cur_c, cur_p, cur_path = stack.pop()
        c_types = _normalize_schema_types(cur_c.get("type"), rel_path)
        p_types = _normalize_schema_types(cur_p.get("type"), rel_path)
        if c_types and not _provider_types_satisfy_consumer(p_types, c_types):
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDC02",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Provider schema type {'/'.join(p_types) or '<unspecified>'} "
                        f"for '{cur_path}' breaks consumer '{consumer_name}' "
                        f"expectation {'/'.join(c_types)}."
                    ),
                    instruction=instruction,
                )
            )

        if "enum" in cur_c:
            c_enum = cur_c["enum"]
            p_enum = cur_p.get("enum")
            if p_enum is None:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDC02",
                        wall="W1-Contract",
                        path=rel_path,
                        message=(
                            f"Provider schema removed enum constraint on '{cur_path}' "
                            f"expected by consumer '{consumer_name}' ({c_enum!r})."
                        ),
                        instruction=instruction,
                    )
                )
            else:
                missing = [v for v in c_enum if not _enum_contains(p_enum, v)]
                if missing:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDC02",
                            wall="W1-Contract",
                            path=rel_path,
                            message=(
                                f"Provider schema narrowed enum on '{cur_path}', "
                                f"dropping values {missing!r} expected by consumer "
                                f"'{consumer_name}'."
                            ),
                            instruction=instruction,
                        )
                    )

        c_props: dict[str, Any] = cur_c.get("properties", {})
        p_props: dict[str, Any] = cur_p.get("properties", {})
        c_req: list[str] = cur_c.get("required", [])
        p_req: set[str] = set(cur_p.get("required", []))
        missing_req: set[str] = set()

        for req_key in c_req:
            sub_path = f"{cur_path}.{req_key}" if cur_path != "$" else req_key
            if req_key not in p_props:
                missing_req.add(req_key)
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDC02",
                        wall="W1-Contract",
                        path=rel_path,
                        message=(
                            f"Provider schema removed or renamed field '{sub_path}' "
                            f"required by consumer '{consumer_name}'."
                        ),
                        instruction=instruction,
                    )
                )
            elif req_key not in p_req:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDC02",
                        wall="W1-Contract",
                        path=rel_path,
                        message=(
                            f"Provider schema made field '{sub_path}' optional, "
                            f"breaking consumer '{consumer_name}' requirement."
                        ),
                        instruction=instruction,
                    )
                )

        if "items" in cur_c:
            if "items" not in cur_p:
                findings.append(
                    Finding(
                        severity="ERROR",
                        code="CDC02",
                        wall="W1-Contract",
                        path=rel_path,
                        message=(
                            f"Provider schema removed array item schema for "
                            f"'{cur_path}[]' expected by consumer '{consumer_name}'."
                        ),
                        instruction=instruction,
                    )
                )
            else:
                stack.append((cur_c["items"], cur_p["items"], f"{cur_path}[]"))

        prop_children: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        for prop_key, c_sub in c_props.items():
            if prop_key in missing_req:
                continue
            sub_path = f"{cur_path}.{prop_key}" if cur_path != "$" else prop_key
            if prop_key not in p_props:
                if cur_p.get("additionalProperties") is not True:
                    findings.append(
                        Finding(
                            severity="ERROR",
                            code="CDC02",
                            wall="W1-Contract",
                            path=rel_path,
                            message=(
                                f"Provider schema removed or renamed expected field "
                                f"'{sub_path}' declared by consumer '{consumer_name}'."
                            ),
                            instruction=instruction,
                        )
                    )
                continue
            prop_children.append((c_sub, p_props[prop_key], sub_path))
        for item in reversed(prop_children):
            stack.append(item)


def _synthesize_sample_value(schema: dict[str, Any]) -> Any:
    """Synthesizes a minimal valid payload iteratively for additive probing."""
    root_holder: list[Any] = [None]
    stack: list[tuple[Any, Any, dict[str, Any]]] = [(root_holder, 0, schema)]

    while stack:
        container, slot, cur = stack.pop()
        if "enum" in cur and cur["enum"]:
            container[slot] = cur["enum"][0]
            continue
        raw_type = cur.get("type")
        if isinstance(raw_type, list) and raw_type:
            primary = raw_type[0]
        elif isinstance(raw_type, str):
            primary = raw_type
        elif "properties" in cur or "required" in cur:
            primary = "object"
        elif "items" in cur:
            primary = "array"
        else:
            primary = "string"

        if primary == "string":
            container[slot] = "sample"
        elif primary == "integer":
            container[slot] = 1
        elif primary == "number":
            container[slot] = 1.0
        elif primary == "boolean":
            container[slot] = True
        elif primary == "null":
            container[slot] = None
        elif primary == "array":
            item_schema = cur.get("items")
            if isinstance(item_schema, dict):
                arr: list[Any] = [None]
                container[slot] = arr
                stack.append((arr, 0, item_schema))
            else:
                container[slot] = []
        else:
            obj: dict[str, Any] = {}
            container[slot] = obj
            props = cur.get("properties", {})
            scheduled: set[str] = set()
            children: list[tuple[str, dict[str, Any]]] = []
            for req_key in cur.get("required", []):
                sub_schema = props.get(req_key, {"type": "string"})
                if isinstance(sub_schema, dict):
                    children.append((req_key, sub_schema))
                    scheduled.add(req_key)
            for prop_key, sub_schema in props.items():
                if prop_key not in scheduled and (
                    isinstance(sub_schema, dict)
                    and (
                        sub_schema.get("type") == "object"
                        or "properties" in sub_schema
                        or "items" in sub_schema
                    )
                ):
                    children.append((prop_key, sub_schema))
                    scheduled.add(prop_key)
            obj[TOLERANT_READER_PROBE_KEY] = TOLERANT_READER_PROBE_VALUE
            for key, sub_schema in reversed(children):
                stack.append((obj, key, sub_schema))

    return root_holder[0]


def _probe_consumer_tolerates_additives(
    payload: Any,
    schema: dict[str, Any],
    field_path: str = "$",
) -> list[tuple[str, str]]:
    """Validates an additive-field probe payload iteratively against consumer schema.

    Unlike provider double validation, consumer contracts default to
    `additionalProperties: true` (Postel's Law). Returns a list of
    `(field_path, reason)` failures whenever an additive field is rejected.
    """
    failures: list[tuple[str, str]] = []
    stack: list[tuple[Any, dict[str, Any], str]] = [(payload, schema, field_path)]

    while stack:
        cur_payload, cur_schema, cur_path = stack.pop()
        if isinstance(cur_payload, dict):
            props: dict[str, Any] = cur_schema.get("properties", {})
            if cur_schema.get("additionalProperties") is False:
                extra_keys = [k for k in cur_payload if k not in props]
                if extra_keys:
                    failures.append((
                        cur_path,
                        (
                            f"sets `additionalProperties: false` and rejected "
                            f"additive probe key '{TOLERANT_READER_PROBE_KEY}'"
                        ),
                    ))
            elif (
                "maxProperties" in cur_schema
                and len(cur_payload) > cur_schema["maxProperties"]
            ):
                failures.append((
                    cur_path,
                    (
                        f"sets `maxProperties: {cur_schema['maxProperties']}` and "
                        f"rejected additive probe key '{TOLERANT_READER_PROBE_KEY}'"
                    ),
                ))
            for key, val in reversed(list(cur_payload.items())):
                if key in props and isinstance(props[key], dict):
                    sub_path = f"{cur_path}.{key}" if cur_path != "$" else key
                    stack.append((val, props[key], sub_path))
        elif isinstance(cur_payload, list) and isinstance(
            cur_schema.get("items"), dict
        ):
            item_schema = cur_schema["items"]
            for idx in range(len(cur_payload) - 1, -1, -1):
                stack.append((cur_payload[idx], item_schema, f"{cur_path}[{idx}]"))
    return failures


def _check_consumer_tolerant_reader(
    consumer_schema: dict[str, Any],
    *,
    consumer_name: str,
    rel_path: str,
    findings: list[Finding],
) -> None:
    """Enforces Tolerant Reader on consumer contracts via schema + live probe (CDC03)."""
    instruction = (
        "Apply Postel's Law (Tolerant Reader): remove `additionalProperties: false` "
        "and closed key limits from consumer contracts so additive provider fields "
        "are ignored safely."
    )
    probed_payload = _synthesize_sample_value(consumer_schema)
    probe_failures = _probe_consumer_tolerates_additives(
        probed_payload, consumer_schema
    )
    seen_paths: set[str] = set()
    for field_path, reason in probe_failures:
        seen_paths.add(field_path)
        findings.append(
            Finding(
                severity="ERROR",
                code="CDC03",
                wall="W1-Contract",
                path=rel_path,
                message=(
                    f"Consumer '{consumer_name}' at '{field_path}' violates "
                    f"Tolerant Reader: {reason}."
                ),
                instruction=instruction,
            )
        )

    # Also catch any nested `additionalProperties: false` unreachable from empty arrays.
    walk_stack: list[tuple[dict[str, Any], str]] = [(consumer_schema, "$")]
    while walk_stack:
        cur_node, cur_path = walk_stack.pop()
        if cur_node.get("additionalProperties") is False and cur_path not in seen_paths:
            seen_paths.add(cur_path)
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDC03",
                    wall="W1-Contract",
                    path=rel_path,
                    message=(
                        f"Consumer '{consumer_name}' at '{cur_path}' sets "
                        "`additionalProperties: false`, violating Tolerant Reader."
                    ),
                    instruction=instruction,
                )
            )
        if isinstance(cur_node.get("items"), dict):
            walk_stack.append((cur_node["items"], f"{cur_path}[]"))
        for key, sub in reversed(list(cur_node.get("properties", {}).items())):
            if isinstance(sub, dict):
                sub_path = f"{cur_path}.{key}" if cur_path != "$" else key
                walk_stack.append((sub, sub_path))


def run_verify_parity(
    *,
    provider_path: Path,
    consumers_path: Path | None,
    doubles_path: Path | None,
    strict: bool,
) -> tuple[list[str], list[Finding]]:
    """Validates consumer contracts and test doubles against a provider schema.

    Evaluates rules CDC01 (test-double schema parity), CDC02 (provider
    compatibility with consumer obligations), and CDC03 (tolerant reader
    safety).

    Args:
        provider_path: The path to the provider JSON schema file.
        consumers_path: A path to a consumer contract JSON file or directory,
            or `None` to skip consumer checks.
        doubles_path: A path to a test-double JSON file or directory, or
            `None` to skip test-double checks.
        strict: If true, promotes `WARNING` findings to `ERROR`. If false,
            preserves original finding severities.

    Returns:
        A tuple of `(checked_files, findings)` where `checked_files` is a
        sorted list of audited relative file paths and `findings` is a list of
        `Finding` objects.

    Raises:
        FatalToolError: If neither `consumers_path` nor `doubles_path` is
            provided, or if any input path is missing, unreadable, invalid
            JSON, or has an invalid schema structure.
    """
    if consumers_path is None and doubles_path is None:
        raise FatalToolError(
            "MISSING_VERIFICATION_TARGET",
            "At least one of --consumers or --doubles must be provided.",
            (
                "Pass `--consumers <path>`, `--doubles <path>`, or both "
                "alongside `--provider <schema.json>`."
            ),
        )

    provider_rel = _display_path(provider_path)
    provider_schema = _validate_schema_structure(
        _load_json_object(provider_path, "--provider"),
        provider_rel,
    )

    checked_files: list[str] = [provider_rel]
    findings: list[Finding] = []

    if consumers_path is not None:
        consumer_files, consumer_base = _collect_json_files(
            consumers_path, "--consumers"
        )
        for cfile in consumer_files:
            rel = _display_path(cfile, consumer_base)
            checked_files.append(rel)
            contract = _validate_schema_structure(
                _load_json_object(cfile, "--consumers"),
                rel,
            )
            consumer_name = str(contract.get("consumer") or cfile.stem)
            _check_consumer_against_provider(
                contract,
                provider_schema,
                consumer_name=consumer_name,
                rel_path=rel,
                field_path="$",
                findings=findings,
            )
            _check_consumer_tolerant_reader(
                contract,
                consumer_name=consumer_name,
                rel_path=rel,
                findings=findings,
            )

    if doubles_path is not None:
        double_files, double_base = _collect_json_files(doubles_path, "--doubles")
        for dfile in double_files:
            rel = _display_path(dfile, double_base)
            checked_files.append(rel)
            raw_double = _load_json_object(dfile, "--doubles")
            provider_props = provider_schema.get("properties", {})
            is_envelope = "payload" in raw_double and (
                set(raw_double.keys()) <= {"name", "payload"}
                or "payload" not in provider_props
            )
            if is_envelope:
                double_name = str(raw_double.get("name") or dfile.stem)
                payload = raw_double["payload"]
            else:
                double_name = dfile.stem
                payload = raw_double
            _validate_double_against_provider(
                payload,
                provider_schema,
                double_name=double_name,
                rel_path=rel,
                field_path="$",
                findings=findings,
            )

    if strict:
        findings = [
            dataclasses.replace(f, severity="ERROR")
            if f.severity == "WARNING"
            else f
            for f in findings
        ]
    return sorted(set(checked_files)), findings


# ---------------------------------------------------------------------------
# AST Audit Engine (`audit-tests`: CDC03, CDC04, CDC05, CDC06)
# ---------------------------------------------------------------------------


def _attr_chain(node: ast.AST) -> str | None:
    """Extracts a dotted identifier string iteratively from Name/Attribute nodes."""
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        parts.reverse()
        return ".".join(parts)
    return None


def _collect_import_aliases(tree: ast.Module) -> dict[str, str]:
    """Maps imported names (module-level and local) to qualified module paths."""
    aliases: dict[str, str] = {}

    def _record(node: ast.AST, overwrite: bool) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".", 1)[0]
                target = alias.name if alias.asname else alias.name.split(".", 1)[0]
                if overwrite or local not in aliases:
                    aliases[local] = target
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                target = f"{mod}.{alias.name}" if mod else alias.name
                if overwrite or local not in aliases:
                    aliases[local] = target

    for stmt in tree.body:
        _record(stmt, overwrite=True)
    for node in ast.walk(tree):
        _record(node, overwrite=False)
    return aliases


def _resolve_dotted(dotted: str | None, aliases: dict[str, str]) -> str | None:
    """Resolves the leading name of a dotted reference via module import aliases."""
    if not dotted:
        return None
    parts = dotted.split(".")
    head = parts[0]
    if head in aliases:
        resolved_head = aliases[head]
        return ".".join([resolved_head, *parts[1:]]) if len(parts) > 1 else resolved_head
    return dotted


def _matches_unowned_io_module(dotted: str | None) -> str | None:
    """Returns matched unowned external SDK/transport module name, or None."""
    if not dotted:
        return None
    parts = dotted.split(".")
    for mod in UNOWNED_IO_MODULES:
        if "." in mod:
            if (
                dotted == mod
                or dotted.startswith(mod + ".")
                or dotted.endswith("." + mod)
                or f".{mod}." in dotted
            ):
                return mod
        else:
            if parts[0] == mod:
                return mod
            if len(parts) >= 2 and mod in parts[:-1]:
                return mod
    return None


def _is_magic_mock_call(node: ast.AST, aliases: dict[str, str]) -> bool:
    """Returns True if AST node invokes MagicMock or AsyncMock."""
    if not isinstance(node, ast.Call):
        return False
    raw = _attr_chain(node.func)
    resolved = _resolve_dotted(raw, aliases)
    return (raw in MAGIC_MOCK_NAMES) or (resolved in MAGIC_MOCK_NAMES)


def _is_boundary_name(name: str) -> bool:
    """Returns True if identifier tokens indicate an external boundary variable."""
    return bool(_split_tokens(name) & BOUNDARY_VAR_TOKENS)


def _extract_payload_keys_subject(node: ast.AST) -> str | None:
    """Returns external payload variable name when node computes its full key set.

    Matches `resp.keys()`, `set(resp.keys())`, `set(resp)`, `list(resp.keys())`,
    `sorted(resp.keys())`, `sorted(resp)`, and `resp.json().keys()`.
    """
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute) and node.func.attr == "keys" and not node.args:
            return _extract_payload_base_name(node.func.value)
        func_name = _attr_chain(node.func)
        if func_name in ("set", "frozenset", "list", "tuple", "sorted") and node.args:
            arg0 = node.args[0]
            if (
                isinstance(arg0, ast.Call)
                and isinstance(arg0.func, ast.Attribute)
                and arg0.func.attr == "keys"
                and not arg0.args
            ):
                return _extract_payload_base_name(arg0.func.value)
            return _extract_payload_base_name(arg0)
    return None


def _extract_payload_base_name(node: ast.AST) -> str | None:
    """Returns identifier name iteratively if node references an external payload."""
    cur: ast.AST = node
    fallback_call_attr: str | None = None
    while True:
        if isinstance(cur, ast.Name):
            if _split_tokens(cur.id) & EXTERNAL_PAYLOAD_TOKENS:
                return cur.id
            return fallback_call_attr
        if isinstance(cur, ast.Attribute):
            if _split_tokens(cur.attr) & EXTERNAL_PAYLOAD_TOKENS:
                return cur.attr
            cur = cur.value
            continue
        if (
            isinstance(cur, ast.Call)
            and isinstance(cur.func, ast.Attribute)
            and cur.func.attr in ("json", "model_dump", "dict", "to_dict")
        ):
            if fallback_call_attr is None:
                fallback_call_attr = cur.func.attr
            cur = cur.func.value
            continue
        return fallback_call_attr


def _is_key_collection_literal_or_expr(node: ast.AST) -> bool:
    """Returns True if node looks like an expected key collection in a comparison."""
    if isinstance(node, (ast.Set, ast.List, ast.Tuple, ast.Dict)):
        return True
    if isinstance(node, ast.Call):
        fname = _attr_chain(node.func)
        if fname in ("set", "frozenset", "list", "sorted"):
            return True
        if isinstance(node.func, ast.Attribute) and node.func.attr == "keys":
            return True
    if isinstance(node, (ast.Name, ast.Attribute)):
        name = node.id if isinstance(node, ast.Name) else node.attr
        return bool(
            _split_tokens(name)
            & {
                "keys",
                "fields",
                "expected",
                "allowed",
                "known",
                "permitted",
                "cols",
                "columns",
                "schema",
            }
        )
    return False


def _extract_extra_keys_diff_subject(node: ast.AST) -> str | None:
    """Returns payload subject when node computes unknown/extra keys via set diff.

    Matches ONLY directional extra-key checks (`payload_keys - ALLOWED_KEYS` or
    `set(payload.keys()).difference(ALLOWED_KEYS)`), never required-key checks
    (`REQUIRED_KEYS - set(payload.keys())`).
    """
    cur: ast.AST = node
    while isinstance(cur, ast.NamedExpr):
        cur = cur.value
    if isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Sub):
        left_subj = _extract_payload_keys_subject(cur.left)
        if left_subj and _is_key_collection_literal_or_expr(cur.right):
            return left_subj
    if (
        isinstance(cur, ast.Call)
        and isinstance(cur.func, ast.Attribute)
        and cur.func.attr == "difference"
        and cur.args
    ):
        left_subj = _extract_payload_keys_subject(cur.func.value)
        if left_subj and all(
            _is_key_collection_literal_or_expr(arg) for arg in cur.args
        ):
            return left_subj
    return None


def _is_empty_collection_or_zero(node: ast.AST) -> bool:
    """Returns True if node represents an empty set/sequence or zero count."""
    if isinstance(node, ast.Constant) and node.value in (0, False):
        return True
    if isinstance(node, (ast.Set, ast.List, ast.Tuple)) and not node.elts:
        return True
    if isinstance(node, ast.Call) and not node.args and not node.keywords:
        return _attr_chain(node.func) in ("set", "frozenset", "list", "tuple")
    return False


def _match_extra_keys_var_or_expr(
    node: ast.AST,
    extra_vars: dict[str, tuple[str, int, int]],
) -> tuple[str, int | None, int | None] | None:
    """Matches an extra-keys set-difference expression or variable iteratively."""
    cur: ast.AST = node
    while True:
        if isinstance(cur, ast.NamedExpr):
            cur = cur.value
            continue
        if isinstance(cur, ast.UnaryOp) and isinstance(cur.op, ast.Not):
            cur = cur.operand
            continue
        if (
            isinstance(cur, ast.Call)
            and _attr_chain(cur.func) in ("len", "bool", "any")
            and len(cur.args) == 1
        ):
            cur = cur.args[0]
            continue
        break
    direct = _extract_extra_keys_diff_subject(cur)
    if direct:
        ln = getattr(cur, "lineno", None)
        end_ln = getattr(cur, "end_lineno", ln)
        return direct, ln, end_ln
    if isinstance(cur, ast.Name) and cur.id in extra_vars:
        return extra_vars[cur.id]
    return None


def _match_extra_keys_guard_expr(
    node: ast.AST,
    extra_vars: dict[str, tuple[str, int, int]],
) -> tuple[str, int | None, int | None] | None:
    """Matches boolean/comparison tests guarding against non-empty extra keys iteratively."""
    stack: list[ast.AST] = [node]
    while stack:
        cur = stack.pop()
        direct = _match_extra_keys_var_or_expr(cur, extra_vars)
        if direct is not None:
            return direct
        if isinstance(cur, ast.BoolOp):
            for val in reversed(cur.values):
                stack.append(val)
        elif isinstance(cur, ast.Compare) and len(cur.ops) == 1:
            op = cur.ops[0]
            left, right = cur.left, cur.comparators[0]
            if isinstance(op, (ast.Eq, ast.NotEq, ast.Gt, ast.Lt, ast.GtE, ast.LtE)):
                left_hit = _match_extra_keys_var_or_expr(left, extra_vars)
                if left_hit is not None and _is_empty_collection_or_zero(right):
                    return left_hit
                right_hit = _match_extra_keys_var_or_expr(right, extra_vars)
                if right_hit is not None and _is_empty_collection_or_zero(left):
                    return right_hit
    return None


def _iter_scope_nodes(scope_body: Sequence[ast.AST]) -> Iterable[ast.AST]:
    """Iterates AST nodes in a scope body without descending into nested scopes."""
    stack: list[ast.AST] = list(scope_body)
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield cur
        stack.extend(ast.iter_child_nodes(cur))


def _audit_extra_keys_guards_in_scope(
    scope_body: Sequence[ast.AST],
    add_finding: Any,
) -> None:
    """Detects extra-key set-difference rejection guards within one lexical scope."""
    extra_vars: dict[str, tuple[str, int, int]] = {}
    nodes = list(_iter_scope_nodes(scope_body))

    for node in nodes:
        if isinstance(node, ast.Assign):
            subj = _extract_extra_keys_diff_subject(node.value)
            if subj:
                start_ln = getattr(node, "lineno", 1)
                end_ln = getattr(node, "end_lineno", start_ln) or start_ln
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        extra_vars[tgt.id] = (subj, start_ln, end_ln)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            subj = _extract_extra_keys_diff_subject(node.value)
            if subj and isinstance(node.target, ast.Name):
                start_ln = getattr(node, "lineno", 1)
                end_ln = getattr(node, "end_lineno", start_ln) or start_ln
                extra_vars[node.target.id] = (subj, start_ln, end_ln)
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            subj = _extract_extra_keys_diff_subject(node.value)
            if subj:
                start_ln = getattr(node, "lineno", 1)
                end_ln = getattr(node, "end_lineno", start_ln) or start_ln
                extra_vars[node.target.id] = (subj, start_ln, end_ln)

    for node in nodes:
        if isinstance(node, (ast.If, ast.IfExp, ast.Assert)):
            hit = _match_extra_keys_guard_expr(node.test, extra_vars)
            if hit is not None:
                subj, def_start, def_end = hit
                add_finding(
                    node,
                    f"Set-difference guard rejects unknown additive keys on "
                    f"external payload '{subj}', violating Tolerant Reader.",
                    span_start=def_start,
                    span_end=def_end,
                )
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr in ("assertFalse", "assertTrue") and node.args:
                hit = _match_extra_keys_guard_expr(node.args[0], extra_vars)
                if hit is not None:
                    subj, def_start, def_end = hit
                    add_finding(
                        node,
                        f"Set-difference guard via `{attr}` rejects unknown "
                        f"additive keys on external payload '{subj}'.",
                        span_start=def_start,
                        span_end=def_end,
                    )
            elif (
                attr in ("assertEqual", "assertNotEqual", "assertSetEqual", "assertCountEqual")
                and len(node.args) >= 2
            ):
                left, right = node.args[0], node.args[1]
                hit = None
                left_hit = _match_extra_keys_var_or_expr(left, extra_vars)
                if left_hit is not None and _is_empty_collection_or_zero(right):
                    hit = left_hit
                else:
                    right_hit = _match_extra_keys_var_or_expr(right, extra_vars)
                    if right_hit is not None and _is_empty_collection_or_zero(left):
                        hit = right_hit
                if hit is not None:
                    subj, def_start, def_end = hit
                    add_finding(
                        node,
                        f"Set-difference guard via `{attr}` rejects unknown "
                        f"additive keys on external payload '{subj}'.",
                        span_start=def_start,
                        span_end=def_end,
                    )


def _audit_intolerant_reader_ast(
    tree: ast.Module,
    rel_path: str,
    findings: list[Finding],
) -> None:
    """Detects closed external schema assertions in Python ASTs (CDC03)."""
    instruction = (
        "Apply Postel's Law (Tolerant Reader): extract only required fields or "
        "assert subset membership (`expected <= set(resp.keys())`) so additive "
        "provider fields do not break consumers."
    )
    reported_lines: set[int] = set()

    def _add(
        node: ast.AST,
        msg: str,
        *,
        span_start: int | None = None,
        span_end: int | None = None,
    ) -> None:
        lineno = getattr(node, "lineno", 1)
        end_line = getattr(node, "end_lineno", lineno) or lineno
        eff_start = min(lineno, span_start) if span_start is not None else lineno
        eff_end = max(end_line, span_end) if span_end is not None else end_line
        if lineno in reported_lines:
            return
        reported_lines.add(lineno)
        findings.append(
            Finding(
                severity="ERROR",
                code="CDC03",
                wall="W1-Contract",
                path=f"{rel_path}:{lineno}",
                message=msg,
                instruction=instruction,
                start_line=eff_start,
                end_line=eff_end,
            )
        )

    for node in ast.walk(tree):
        # 1. Dict literal `"additionalProperties": False` or `"extra": "forbid"`
        if isinstance(node, ast.Dict):
            for key_node, val_node in zip(node.keys, node.values):
                if not isinstance(key_node, ast.Constant) or not isinstance(
                    key_node.value, str
                ):
                    continue
                if (
                    key_node.value == "additionalProperties"
                    and isinstance(val_node, ast.Constant)
                    and val_node.value is False
                ):
                    _add(
                        key_node,
                        "Closed schema literal `'additionalProperties': False` "
                        "enforces an Intolerant Reader.",
                    )
                elif (
                    key_node.value == "extra"
                    and isinstance(val_node, ast.Constant)
                    and val_node.value == "forbid"
                ):
                    _add(
                        key_node,
                        "Closed schema config `'extra': 'forbid'` rejects "
                        "additive provider fields.",
                    )

        # 2. Keyword argument `extra="forbid"` or `extra=Extra.forbid`
        elif isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg != "extra":
                    continue
                if (
                    (isinstance(kw.value, ast.Constant) and kw.value.value == "forbid")
                    or (
                        isinstance(kw.value, ast.Attribute)
                        and kw.value.attr == "forbid"
                    )
                ):
                    _add(
                        node,
                        "Closed model configuration `extra='forbid'` rejects "
                        "additive provider fields.",
                    )

            # 3a. `self.assertEqual/assertNotEqual/assertSetEqual/assertCountEqual` on exact keys
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr
                in ("assertEqual", "assertNotEqual", "assertSetEqual", "assertCountEqual")
                and len(node.args) >= 2
            ):
                left, right = node.args[0], node.args[1]
                left_subj = _extract_payload_keys_subject(left)
                right_subj = _extract_payload_keys_subject(right)
                if left_subj and _is_key_collection_literal_or_expr(right):
                    _add(
                        node,
                        f"Exact key-set check on external payload '{left_subj}' "
                        f"via `{node.func.attr}` breaks on additive fields.",
                    )
                elif right_subj and _is_key_collection_literal_or_expr(left):
                    _add(
                        node,
                        f"Exact key-set check on external payload '{right_subj}' "
                        f"via `{node.func.attr}` breaks on additive fields.",
                    )

            # 3b. Closed subset check `set(payload.keys()).issubset(ALLOWED_KEYS)`
            elif (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "issubset"
                and len(node.args) == 1
            ):
                left_subj = _extract_payload_keys_subject(node.func.value)
                if left_subj and _is_key_collection_literal_or_expr(node.args[0]):
                    _add(
                        node,
                        f"Closed subset check `{left_subj}.issubset(...)` rejects "
                        "additive provider fields.",
                    )

        # 4. Assignment `extra = "forbid"` or `extra = Extra.forbid`
        elif isinstance(node, ast.Assign):
            is_forbid = (
                (isinstance(node.value, ast.Constant) and node.value.value == "forbid")
                or (
                    isinstance(node.value, ast.Attribute)
                    and node.value.attr == "forbid"
                )
            )
            if is_forbid:
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "extra":
                        _add(
                            node,
                            "Closed model configuration `extra = 'forbid'` rejects "
                            "additive provider fields.",
                        )

        # 5. Exact (`==` / `!=`) and closed-upper-bound (`payload <= ALLOWED`) comparisons
        elif isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            for op, left, right in zip(node.ops, operands, operands[1:]):
                left_subj = _extract_payload_keys_subject(left)
                right_subj = _extract_payload_keys_subject(right)
                if isinstance(op, (ast.Eq, ast.NotEq)):
                    if left_subj and _is_key_collection_literal_or_expr(right):
                        _add(
                            node,
                            f"Exact key-set comparison on external payload '{left_subj}' "
                            "breaks on additive provider fields.",
                        )
                    elif right_subj and _is_key_collection_literal_or_expr(left):
                        _add(
                            node,
                            f"Exact key-set comparison on external payload '{right_subj}' "
                            "breaks on additive provider fields.",
                        )
                elif isinstance(op, ast.LtE):
                    if left_subj and _is_key_collection_literal_or_expr(right):
                        _add(
                            node,
                            f"Closed key-set upper bound on external payload "
                            f"'{left_subj}' rejects additive provider fields.",
                        )
                elif isinstance(op, ast.GtE):
                    if right_subj and _is_key_collection_literal_or_expr(left):
                        _add(
                            node,
                            f"Closed key-set upper bound on external payload "
                            f"'{right_subj}' rejects additive provider fields.",
                        )

    # 6. Set-difference rejection guards (`set(payload.keys()) - ALLOWED_KEYS`)
    _audit_extra_keys_guards_in_scope(tree.body, _add)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _audit_extra_keys_guards_in_scope(node.body, _add)


def _collect_local_io_bindings(
    node: ast.AST,
    aliases: dict[str, str],
) -> dict[str, str]:
    """Tracks simple local variable assignments referencing unowned I/O modules."""
    bindings: dict[str, str] = {}
    for sub in ast.walk(node):
        if isinstance(sub, ast.Assign) and len(sub.targets) == 1:
            tgt = sub.targets[0]
            if not isinstance(tgt, ast.Name):
                continue
            val = sub.value
            if isinstance(val, ast.Call):
                resolved = _resolve_dotted(_attr_chain(val.func), aliases)
            else:
                resolved = _resolve_dotted(_attr_chain(val), aliases)
            if resolved and _matches_unowned_io_module(resolved):
                bindings[tgt.id] = resolved
    return bindings


def _audit_unowned_io_mocks(
    tree: ast.Module,
    aliases: dict[str, str],
    rel_path: str,
    findings: list[Finding],
) -> None:
    """Detects self-serving unowned I/O mocks and boundary MagicMocks (CDC04)."""
    instruction = (
        "Replace unowned third-party patches and boundary MagicMocks with a "
        "constructor-injected stateful fake validated by a contract parity test."
    )
    local_io_bindings = _collect_local_io_bindings(tree, aliases)
    combined_aliases = {**aliases, **local_io_bindings}
    reported: set[tuple[int, str]] = set()

    def _add(node: ast.AST, key: str, msg: str) -> None:
        lineno = getattr(node, "lineno", 1)
        end_line = getattr(node, "end_lineno", lineno) or lineno
        if (lineno, key) in reported:
            return
        reported.add((lineno, key))
        findings.append(
            Finding(
                severity="ERROR",
                code="CDC04",
                wall="W5-AgentHarness",
                path=f"{rel_path}:{lineno}",
                message=msg,
                instruction=instruction,
                start_line=lineno,
                end_line=end_line,
            )
        )

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            raw_func = _attr_chain(node.func)
            resolved_func = _resolve_dotted(raw_func, aliases)

            # A. `unittest.mock.patch("requests.post", ...)`
            if resolved_func in ("unittest.mock.patch", "mock.patch", "patch"):
                target_arg = node.args[0] if node.args else next(
                    (kw.value for kw in node.keywords if kw.arg == "target"),
                    None,
                )
                if isinstance(target_arg, ast.Constant) and isinstance(
                    target_arg.value, str
                ):
                    matched = _matches_unowned_io_module(target_arg.value)
                    if matched:
                        _add(
                            node,
                            f"patch:{target_arg.value}",
                            f"Unowned I/O mock patches external module '{matched}' "
                            f"via `{raw_func}({target_arg.value!r})`.",
                        )

            # B. `unittest.mock.patch.object(requests, "get", ...)`
            elif resolved_func in (
                "unittest.mock.patch.object",
                "mock.patch.object",
                "patch.object",
            ):
                target_arg = node.args[0] if node.args else next(
                    (kw.value for kw in node.keywords if kw.arg == "target"),
                    None,
                )
                if target_arg is not None:
                    resolved_target = _resolve_dotted(
                        _attr_chain(target_arg), combined_aliases
                    )
                    matched = _matches_unowned_io_module(resolved_target)
                    if matched:
                        _add(
                            node,
                            f"patch.object:{resolved_target}",
                            f"Unowned I/O mock patches external object '{resolved_target}' "
                            f"(module '{matched}') via `patch.object`.",
                        )

            # C. `monkeypatch.setattr(...)`
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "setattr":
                base_name = _attr_chain(node.func.value) or ""
                if (
                    base_name in ("monkeypatch", "mp")
                    or base_name.endswith(".monkeypatch")
                ):
                    target_arg = node.args[0] if node.args else next(
                        (kw.value for kw in node.keywords if kw.arg == "target"),
                        None,
                    )
                    if isinstance(target_arg, ast.Constant) and isinstance(
                        target_arg.value, str
                    ):
                        matched = _matches_unowned_io_module(target_arg.value)
                        if matched:
                            _add(
                                node,
                                f"monkeypatch:{target_arg.value}",
                                f"Unowned I/O mock patches external target "
                                f"'{target_arg.value}' (module '{matched}') via "
                                "`monkeypatch.setattr`.",
                            )
                    elif target_arg is not None:
                        resolved_target = _resolve_dotted(
                            _attr_chain(target_arg), combined_aliases
                        )
                        matched = _matches_unowned_io_module(resolved_target)
                        if matched:
                            _add(
                                node,
                                f"monkeypatch:{resolved_target}",
                                f"Unowned I/O mock patches external object "
                                f"'{resolved_target}' (module '{matched}') via "
                                "`monkeypatch.setattr`.",
                            )

            # D. `MagicMock()` passed as a boundary keyword arg (`client=MagicMock()`)
            for kw in node.keywords:
                if (
                    kw.arg
                    and _is_boundary_name(kw.arg)
                    and _is_magic_mock_call(kw.value, aliases)
                ):
                    _add(
                        kw.value,
                        f"kw:{kw.arg}",
                        f"Boundary argument `{kw.arg}=MagicMock()` creates an "
                        "unverified green-fake test double.",
                    )

        # E. `client = MagicMock()` / `self.gateway = MagicMock()`
        elif isinstance(node, ast.Assign) and _is_magic_mock_call(node.value, aliases):
            for tgt in node.targets:
                tgt_name = (
                    tgt.id
                    if isinstance(tgt, ast.Name)
                    else tgt.attr
                    if isinstance(tgt, ast.Attribute)
                    else None
                )
                if tgt_name and _is_boundary_name(tgt_name):
                    _add(
                        node,
                        f"assign:{tgt_name}",
                        f"Boundary variable `{tgt_name}` assigned `MagicMock()`, "
                        "bypassing contract-verified behavior.",
                    )

        elif (
            isinstance(node, ast.AnnAssign)
            and node.value is not None
            and _is_magic_mock_call(node.value, aliases)
        ):
            tgt = node.target
            tgt_name = (
                tgt.id
                if isinstance(tgt, ast.Name)
                else tgt.attr
                if isinstance(tgt, ast.Attribute)
                else None
            )
            if tgt_name and _is_boundary_name(tgt_name):
                _add(
                    node,
                    f"assign:{tgt_name}",
                    f"Boundary variable `{tgt_name}` assigned `MagicMock()`, "
                    "bypassing contract-verified behavior.",
                )


def _iter_function_body_nodes(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> Iterable[ast.AST]:
    """Walks nodes inside a function body without descending into nested defs."""
    stack: list[ast.AST] = list(func_node.body)
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield cur
        stack.extend(ast.iter_child_nodes(cur))


def _audit_interaction_only_tests(
    tree: ast.Module,
    aliases: dict[str, str],
    rel_path: str,
    findings: list[Finding],
) -> None:
    """Flags `test_*` functions asserting only mock interactions (CDC05)."""
    instruction = (
        "Switch to Classical state-based verification asserting observable "
        "return values, persisted state, or contract outputs."
    )
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.name.startswith("test_"):
            continue

        mock_asserts: list[str] = []
        has_state_assert = False

        for sub in _iter_function_body_nodes(node):
            if isinstance(sub, ast.Assert):
                has_state_assert = True
                continue
            if not isinstance(sub, ast.Call):
                continue

            if isinstance(sub.func, ast.Attribute):
                attr = sub.func.attr
                if attr in MOCK_INTERACTION_ASSERTS:
                    mock_asserts.append(attr)
                    continue
                if (
                    isinstance(sub.func.value, ast.Name)
                    and sub.func.value.id in ("self", "cls")
                    and attr.startswith("assert")
                ):
                    has_state_assert = True
                    continue

            resolved = _resolve_dotted(_attr_chain(sub.func), aliases)
            if resolved in ("pytest.raises", "pytest.warns"):
                has_state_assert = True

        if mock_asserts and not has_state_assert:
            end_line = node.end_lineno or node.lineno
            unique_calls = ", ".join(sorted(set(mock_asserts)))
            findings.append(
                Finding(
                    severity="ERROR",
                    code="CDC05",
                    wall="W5-AgentHarness",
                    path=f"{rel_path}:{node.lineno}",
                    message=(
                        f"Test `{node.name}` only asserts mock interactions "
                        f"({unique_calls}) with zero state, value, or exception "
                        "assertions."
                    ),
                    instruction=instruction,
                    start_line=node.lineno,
                    end_line=end_line,
                )
            )


def _is_double_class_name(name: str) -> bool:
    """Returns True for `Fake*`/`Stub*`, `_Fake*`/`_Stub*`, or `*Fake`/`*Stub`."""
    stripped = name.lstrip("_")
    if not stripped:
        return False
    if stripped.startswith(("Fake", "Stub")):
        return True
    return stripped.endswith(("Fake", "Stub")) and len(stripped) > 4


def _is_external_boundary_double(cls_node: ast.ClassDef) -> bool:
    """Returns True if a Fake/Stub test-double class models an external boundary."""
    if not _is_double_class_name(cls_node.name):
        return False

    name_tokens = _split_tokens(cls_node.name)
    base_tokens: set[str] = set()
    for base in cls_node.bases:
        chain = _attr_chain(base)
        if chain:
            for part in chain.split("."):
                base_tokens.update(_split_tokens(part))

    if (name_tokens | base_tokens) & EXTERNAL_DOUBLE_TOKENS:
        return True

    if name_tokens & LOCAL_UTILITY_DOUBLE_TOKENS:
        return False

    for stmt in cls_node.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            method_name = stmt.name.lower()
            if method_name in OUTBOUND_IO_VERBS:
                return True
            if _split_tokens(stmt.name) & {"http", "rpc", "api", "endpoint", "payload"}:
                return True
    return False


def _has_non_empty_binding_value(value_node: ast.AST | None) -> bool:
    """Returns True if a contract binding class attribute holds a non-empty value."""
    if value_node is None:
        return False
    if isinstance(value_node, ast.Constant):
        if isinstance(value_node.value, str):
            return bool(value_node.value.strip())
        return False
    if isinstance(value_node, ast.Call):
        fname = _attr_chain(value_node.func) or ""
        if fname.endswith("Path") and value_node.args:
            return any(
                isinstance(arg, ast.Constant)
                and isinstance(arg.value, str)
                and bool(arg.value.strip())
                for arg in value_node.args
            )
    if isinstance(value_node, ast.Dict) and value_node.keys:
        return True
    return False


def _has_contract_binding(cls_node: ast.ClassDef) -> bool:
    """Returns True if a double declares CONTRACT_SCHEMA/contract_ref or doc ref."""
    for stmt in cls_node.body:
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if (
                    isinstance(tgt, ast.Name)
                    and tgt.id in CONTRACT_BINDING_ATTRS
                    and _has_non_empty_binding_value(stmt.value)
                ):
                    return True
        elif isinstance(stmt, ast.AnnAssign):
            if (
                isinstance(stmt.target, ast.Name)
                and stmt.target.id in CONTRACT_BINDING_ATTRS
                and _has_non_empty_binding_value(stmt.value)
            ):
                return True

    docstring = ast.get_docstring(cls_node)
    if docstring and DOCSTRING_CONTRACT_RE.search(docstring):
        return True
    return False


def _audit_unbound_external_doubles(
    tree: ast.Module,
    rel_path: str,
    findings: list[Finding],
) -> None:
    """Flags external-boundary Fake*/Stub* doubles lacking contract bindings (CDC06)."""
    instruction = (
        "Bind the test double to a provider contract fixture (`CONTRACT_SCHEMA` "
        "or `contract_ref`) verified by `check_contracts.py verify-parity`."
    )
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if not _is_external_boundary_double(node):
            continue
        if not _has_contract_binding(node):
            end_line = node.end_lineno or node.lineno
            findings.append(
                Finding(
                    severity="WARNING",
                    code="CDC06",
                    wall="W1-Contract",
                    path=f"{rel_path}:{node.lineno}",
                    message=(
                        f"External test double `{node.name}` lacks a declared "
                        "contract binding (`CONTRACT_SCHEMA`, `contract_ref`, "
                        "or docstring contract reference)."
                    ),
                    instruction=instruction,
                    start_line=node.lineno,
                    end_line=end_line,
                )
            )


def _discover_python_files(target: Path) -> tuple[list[Path], Path]:
    """Collects Python files under `target`, skipping build/cache directories."""
    if not target.exists():
        raise FatalToolError(
            "MISSING_PATH",
            f"Target path does not exist: {target}",
            "Pass an existing Python test file or directory to `audit-tests`.",
        )
    if target.is_file():
        return [target.resolve()], target.resolve().parent
    if not target.is_dir():
        raise FatalToolError(
            "INVALID_PATH",
            f"Target path is neither a file nor directory: {target}",
            "Pass a readable Python file or directory to `audit-tests`.",
        )
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        base = Path(dirpath)
        for fname in sorted(filenames):
            if fname.endswith(".py"):
                files.append((base / fname).resolve())
    return files, target.resolve()


def _strip_git_path_token(raw: str) -> str:
    """Strips line endings and git's trailing tab delimiter without harming spaces."""
    cleaned = raw.rstrip("\r\n")
    if cleaned.endswith("\t"):
        cleaned = cleaned[:-1]
    return cleaned


def _parse_git_diff_lines(
    diff_text: str,
    git_root: Path,
) -> dict[Path, set[int] | None]:
    """Parses unified-0 git diff into `{resolved_path: changed_lines | None}`.

    `None` marks full-file coverage (e.g., pure `git mv` renames without hunks).
    """
    changed: dict[Path, set[int] | None] = {}
    current_path: Path | None = None
    for line in diff_text.splitlines():
        if line.startswith("rename to "):
            rel = _strip_git_path_token(line[len("rename to "):])
            if rel:
                renamed = (git_root / rel).resolve()
                changed[renamed] = None
            current_path = None
        elif line.startswith("+++ "):
            raw = _strip_git_path_token(line[4:])
            if raw == "/dev/null":
                current_path = None
            else:
                rel = raw[2:] if raw.startswith("b/") else raw
                current_path = (git_root / rel).resolve()
                if current_path not in changed:
                    changed[current_path] = set()
        elif current_path is not None and line.startswith("@@ "):
            existing = changed.get(current_path)
            if existing is None:
                continue
            match = _HUNK_RE.match(line)
            if not match:
                continue
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            if count == 0:
                existing.add(max(1, start))
            else:
                existing.update(range(start, start + count))
    return changed


def _collect_git_changed_map(
    target: Path,
    base_ref: str,
) -> dict[Path, set[int] | None]:
    """Collects tracked diff line ranges, renames, plus untracked files (None = all lines).

    Fails closed with `NOT_A_GIT_REPO` (exit 2) if `target` is outside git.
    """
    probe_dir = target if target.is_dir() else target.parent
    top = subprocess.run(
        [
            "git",
            "-C",
            str(probe_dir),
            "-c",
            "core.quotepath=false",
            "rev-parse",
            "--show-toplevel",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if top.returncode != 0 or not top.stdout.strip():
        raise FatalToolError(
            "NOT_A_GIT_REPO",
            f"`--diff-only` requires a git repository (not found for {target}).",
            "Run inside a git repository or pass `--changed-files <csv>` explicitly.",
        )
    git_root = Path(top.stdout.strip()).resolve()

    verify_ref = subprocess.run(
        ["git", "-C", str(git_root), "rev-parse", "--verify", "--quiet", base_ref],
        capture_output=True,
        text=True,
        check=False,
    )
    changed_map: dict[Path, set[int] | None] = {}

    if verify_ref.returncode == 0:
        diff_proc = subprocess.run(
            [
                "git",
                "-C",
                str(git_root),
                "-c",
                "core.quotepath=false",
                "diff",
                "--no-ext-diff",
                "--unified=0",
                base_ref,
            ],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
        if diff_proc.returncode != 0:
            raise FatalToolError(
                "GIT_DIFF_ERROR",
                diff_proc.stderr.strip()
                or f"Failed to run git diff against {base_ref!r}.",
                "Verify git repository health and `--base-ref`.",
            )
        changed_map.update(_parse_git_diff_lines(diff_proc.stdout, git_root))
    elif base_ref == "HEAD":
        # 0-commit repo: every staged/indexed file (including unstaged edits) is uncommitted.
        cached_ls = subprocess.run(
            [
                "git",
                "-C",
                str(git_root),
                "-c",
                "core.quotepath=false",
                "ls-files",
                "--cached",
            ],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
        if cached_ls.returncode != 0:
            raise FatalToolError(
                "GIT_DIFF_ERROR",
                cached_ls.stderr.strip() or "Failed to list staged files in 0-commit repo.",
                "Verify git repository health.",
            )
        for rel in cached_ls.stdout.splitlines():
            rel_clean = _strip_git_path_token(rel)
            if rel_clean:
                changed_map[(git_root / rel_clean).resolve()] = None
    else:
        raise FatalToolError(
            "INVALID_BASE_REF",
            f"Git base ref {base_ref!r} does not exist in {git_root}.",
            "Pass a valid commit/branch ref to `--base-ref`.",
        )

    untracked_proc = subprocess.run(
        [
            "git",
            "-C",
            str(git_root),
            "-c",
            "core.quotepath=false",
            "ls-files",
            "--others",
            "--exclude-standard",
        ],
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if untracked_proc.returncode == 0:
        for rel in untracked_proc.stdout.splitlines():
            rel_clean = _strip_git_path_token(rel)
            if rel_clean:
                changed_map[(git_root / rel_clean).resolve()] = None

    return changed_map


def _resolve_explicit_changed_files(
    csv_value: str,
    target: Path,
    base_dir: Path,
) -> dict[Path, set[int] | None]:
    """Resolves `--changed-files <csv>` fail-closed into a target-confined path map."""
    raw_items = [item.strip() for item in csv_value.split(",")]
    if not csv_value.strip() or any(not item for item in raw_items):
        raise FatalToolError(
            "INVALID_CHANGED_FILES",
            f"`--changed-files` must contain one or more non-empty file paths (got {csv_value!r}).",
            "Pass a comma-separated list of existing file paths inside the audited target.",
        )

    target_resolved = target.resolve()
    changed_map: dict[Path, set[int] | None] = {}

    for item in raw_items:
        p = Path(item)
        if p.is_absolute():
            candidate = p.resolve()
        else:
            base_cand = (base_dir / p).resolve()
            cwd_cand = (Path.cwd() / p).resolve()
            if base_cand.exists() and (
                (target_resolved.is_dir() and base_cand.is_relative_to(target_resolved))
                or base_cand == target_resolved
            ):
                candidate = base_cand
            elif cwd_cand.exists() and (
                (target_resolved.is_dir() and cwd_cand.is_relative_to(target_resolved))
                or cwd_cand == target_resolved
            ):
                candidate = cwd_cand
            elif base_cand.exists():
                candidate = base_cand
            elif cwd_cand.exists():
                candidate = cwd_cand
            else:
                candidate = cwd_cand

        if not candidate.exists() or not candidate.is_file():
            raise FatalToolError(
                "MISSING_CHANGED_FILE",
                f"Changed file does not exist or is not a file: {item!r}.",
                "Pass existing file paths to `--changed-files`.",
            )
        in_scope = (
            candidate.is_relative_to(target_resolved)
            if target_resolved.is_dir()
            else candidate == target_resolved
        )
        if not in_scope:
            raise FatalToolError(
                "CHANGED_FILE_OUT_OF_SCOPE",
                f"Changed file {item!r} resolves outside audited target {target}.",
                "Pass only paths inside the audited target file or directory.",
            )
        changed_map[candidate] = None

    return changed_map


def _finding_intersects_diff(
    finding: Finding,
    changed_lines: set[int] | None,
) -> bool:
    """Returns True if a finding's [start_line, end_line] span hits changed lines."""
    if changed_lines is None:
        return True
    if not changed_lines:
        return False
    start = finding.start_line or 1
    end = finding.end_line or start
    return any(start <= ln <= end for ln in changed_lines)


def run_audit_tests(
    *,
    target: Path,
    diff_only: bool,
    base_ref: str,
    changed_files_csv: str | None,
    strict: bool,
) -> tuple[list[str], list[Finding]]:
    """Audits Python test files for contract and test-double defects.

    Evaluates AST rules CDC03 (intolerant readers), CDC04 (unowned I/O mocks),
    CDC05 (interaction-only tests), and CDC06 (unbound external doubles).

    Args:
        target: The path to a Python test file or directory to audit.
        diff_only: If true, limits findings to files and lines modified
            relative to `base_ref` plus untracked files. If false, audits all
            discovered Python files unless `changed_files_csv` is provided.
        base_ref: The git revision used as the diff baseline when `diff_only`
            is true.
        changed_files_csv: A comma-separated list of changed file paths to
            audit without invoking git, or `None` to use `diff_only` or full
            discovery.
        strict: If true, promotes `WARNING` findings to `ERROR`. If false,
            preserves original finding severities.

    Returns:
        A tuple of `(checked_files, findings)` where `checked_files` is a list
        of audited relative file paths and `findings` is a list of `Finding`
        objects.

    Raises:
        FatalToolError: If `target` or explicit changed files are invalid, git
            diff resolution fails, or a Python file cannot be read or parsed.
    """
    py_files, base_dir = _discover_python_files(target)

    changed_map: dict[Path, set[int] | None] | None = None
    if changed_files_csv is not None:
        changed_map = _resolve_explicit_changed_files(
            changed_files_csv, target, base_dir
        )
        py_files = [fp for fp in py_files if fp in changed_map]
    elif diff_only:
        changed_map = _collect_git_changed_map(target, base_ref)
        py_files = [fp for fp in py_files if fp in changed_map]

    checked_files: list[str] = []
    findings: list[Finding] = []

    for py_file in py_files:
        rel_path = _display_path(py_file, base_dir)
        checked_files.append(rel_path)
        try:
            source = py_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as err:
            raise FatalToolError(
                "READ_ERROR",
                f"Unable to read {rel_path}: {err}",
                "Verify file permissions and UTF-8 encoding.",
            ) from err
        try:
            tree = ast.parse(source, filename=rel_path)
        except (SyntaxError, ValueError, RecursionError) as err:
            lineno = getattr(err, "lineno", None)
            loc = f"{rel_path}:{lineno}" if lineno is not None else rel_path
            detail = getattr(err, "msg", None) or str(err)
            raise FatalToolError(
                "SYNTAX_ERROR",
                f"Python parse error in {loc}: {detail}",
                f"Fix the syntax/encoding error in {rel_path} before running contract audits.",
            ) from err

        aliases = _collect_import_aliases(tree)
        file_findings: list[Finding] = []
        _audit_intolerant_reader_ast(tree, rel_path, file_findings)
        _audit_unowned_io_mocks(tree, aliases, rel_path, file_findings)
        _audit_interaction_only_tests(tree, aliases, rel_path, file_findings)
        _audit_unbound_external_doubles(tree, rel_path, file_findings)

        if changed_map is not None:
            file_lines = changed_map.get(py_file)
            file_findings = [
                f for f in file_findings if _finding_intersects_diff(f, file_lines)
            ]

        findings.extend(file_findings)

    if strict:
        findings = [
            dataclasses.replace(f, severity="ERROR")
            if f.severity == "WARNING"
            else f
            for f in findings
        ]
    return checked_files, findings


def _build_parser() -> _JsonAwareArgumentParser:
    """Constructs the CLI parser with `verify-parity` and `audit-tests` commands."""
    parser = _JsonAwareArgumentParser(
        prog=f"{TOOL_NAME}.py",
        description=(
            "Deterministic contract parity and anti-green-fake test verifier "
            "(CDC01-CDC06)."
        ),
    )
    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
        parser_class=_JsonAwareArgumentParser,
    )

    parity = subparsers.add_parser(
        "verify-parity",
        help=(
            "Verify test doubles and consumer contracts against a provider "
            "JSON schema (CDC01, CDC02, CDC03)."
        ),
    )
    parity.add_argument(
        "--provider",
        required=True,
        help="Path to the provider JSON schema file.",
    )
    parity.add_argument(
        "--consumers",
        default=None,
        help="Path to a consumer contract JSON file or directory of *.json files.",
    )
    parity.add_argument(
        "--doubles",
        default=None,
        help="Path to a test-double JSON file or directory of *.json files.",
    )
    parity.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings to ERROR.",
    )
    parity.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )

    audit = subparsers.add_parser(
        "audit-tests",
        help=(
            "AST-audit Python test suites for intolerant readers, unowned I/O "
            "mocks, interaction-only tests, and unbound doubles (CDC03-CDC06)."
        ),
    )
    audit.add_argument(
        "path",
        help="Path to a Python test file or directory.",
    )
    audit.add_argument(
        "--diff-only",
        action="store_true",
        help=(
            "Audit only files/lines modified relative to --base-ref (plus "
            "untracked files) or listed in --changed-files."
        ),
    )
    audit.add_argument(
        "--base-ref",
        default="HEAD",
        help="Git base ref for --diff-only (default: HEAD).",
    )
    audit.add_argument(
        "--changed-files",
        default=None,
        help="Comma-separated changed file paths for --diff-only without git.",
    )
    audit.add_argument(
        "--strict",
        action="store_true",
        help="Promote WARNING findings (CDC06) to ERROR.",
    )
    audit.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit structured JSON report to stdout.",
    )

    return parser


def _render_report(
    *,
    checked_files: list[str],
    findings: list[Finding],
    diff_only: bool,
    as_json: bool,
) -> int:
    """Renders structured JSON or readable text output and returns exit code."""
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
            "checked_files": checked_files,
            "findings": [f.to_dict() for f in findings],
        }
        sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    else:
        for f in findings:
            sys.stdout.write(
                f"[{f.severity}] {f.code} ({f.wall}) {f.path}: {f.message}\n"
            )
            sys.stdout.write(f"  Instruction: {f.instruction}\n")
        status = "PASSED" if passed else "FAILED"
        sys.stdout.write(
            f"{TOOL_NAME} {status}: files={len(checked_files)} "
            f"errors={error_count} warnings={warning_count} "
            f"diff_only={diff_only}\n"
        )
    return 0 if passed else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Runs the contract verification CLI and prints the audit report.

    Args:
        argv: Optional. The sequence of CLI argument strings to parse.
            Defaults to `None`, which reads from `sys.argv[1:]`.

    Returns:
        The process exit code: `0` if all checks pass, `1` if any error-level
        finding is reported, or `2` if a fatal CLI or input error occurs.

    Raises:
        SystemExit: If argument parsing fails or `--help` is requested.
    """
    parser = _build_parser()
    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "as_json", False))

    try:
        if args.command == "verify-parity":
            checked_files, findings = run_verify_parity(
                provider_path=Path(args.provider),
                consumers_path=Path(args.consumers) if args.consumers else None,
                doubles_path=Path(args.doubles) if args.doubles else None,
                strict=bool(args.strict),
            )
            diff_only = False
        elif args.command == "audit-tests":
            checked_files, findings = run_audit_tests(
                target=Path(args.path),
                diff_only=bool(args.diff_only),
                base_ref=str(args.base_ref),
                changed_files_csv=args.changed_files,
                strict=bool(args.strict),
            )
            diff_only = bool(args.diff_only or args.changed_files is not None)
        else:
            raise FatalToolError(
                "UNKNOWN_COMMAND",
                f"Unknown subcommand: {args.command!r}.",
                "Use `verify-parity` or `audit-tests`.",
            )
    except FatalToolError as err:
        return _emit_fatal(err.code, err.message, err.instruction, as_json)

    return _render_report(
        checked_files=checked_files,
        findings=findings,
        diff_only=diff_only,
        as_json=as_json,
    )


if __name__ == "__main__":
    raise SystemExit(main())
