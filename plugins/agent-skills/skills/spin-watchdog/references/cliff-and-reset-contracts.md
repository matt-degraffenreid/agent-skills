# Cliff Guard, Grace Window & Clean-Reset Contracts

Reference specification for [spin-watchdog](../SKILL.md).

## 1. Risk-Tier Inference Matrix (`infer_task_cliff_risk`)
| Condition | Inferred Risk | Default Call Budget |
| :--- | :---: | :---: |
| Explicit ticket risk in `high`, `critical`, `p0`, `p1` | `high` | `100` |
| Explicit ticket risk in `medium`, `moderate`, `p2` | `medium` | `75` |
| Explicit ticket risk in `low`, `trivial`, `p3` | `low` | `45` |
| Has `api_contracts`, `>=2` `depends_on`, `>=4` `allowed_paths`, or infra path match | `high` | `100` |
| `>=2` `allowed_paths` or `1` `depends_on` | `medium` | `75` |
| Otherwise | `low` | `45` |

## 2. Transcript Inspection State Table
| Last Step / Sequence | Condition | Watchdog Action |
| :--- | :--- | :--- |
| `status == "ERROR"`, `type == "GENERIC"` | `(now - created_at) < tool_error_grace_seconds` (`90s`) | Allow (mid-turn retry grace) |
| `status == "ERROR"`, `type == "GENERIC"` | `(now - created_at) >= tool_error_grace_seconds` or missing `created_at` | Abort with truncated error content (`[:200]`) |
| `status == "ERROR"`, `type != "GENERIC"` | Any timestamp | Abort immediately with truncated error content |
| `>= 3` consecutive `ERROR` steps | Identical `content` | Abort: `Spin loop detected: N consecutive identical error steps` |
| `>= 3` consecutive tool-call steps | Identical `json.dumps(tool_calls, sort_keys=True)` | Abort: `Spin loop detected: N consecutive identical tool calls` |

## 3. Hook Telemetry & Stop-Hook Handshake
- Hook telemetry file: `.factory/hook_telemetry/<safe_conversation_id>.json`
- Required keys: `recent_cmds`, `edit_hashes`, `tool_call_count`, `cliff_guard_triggered`.
- When `tool_call_count > cliff_limit`: set `cliff_guard_triggered = true`, deny the tool call with `format_cliff_guard_reason(..., for_hook=True)`, and let `evaluate_stop` return `{"decision": "stop"}`.
- On next tick, ledger reconciliation reads `cliff_guard_triggered` / transcript call count, terminates the run tree (`terminate_run_tree` with `cancel_run` fallback), records a `cliff_guard` event, and escalates/rolls back task state.

## 4. 2-Strike Reset & Attack-the-Premise Validation
- `detect_two_strike_same_class`: requires `>= 2` consecutive review rejections with identical non-empty `classify_fix_required_class(reason)` AND non-disjoint production file stems (when both reasons name production files).
- `should_hard_reset_worktree(changed_lines, max_reset_lines=500)`: returns `True` iff `changed_lines <= 500`.
- `validate_attack_the_premise_card(text)`: passes iff both `Failed Assumption:` (`>= 10` chars, `<= 2` sentences) and `Read-Only Probe:` (`>= 8` chars) are present.
