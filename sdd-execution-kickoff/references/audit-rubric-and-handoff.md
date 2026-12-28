# Pre-Handoff 5-Wall Self-Audit Rubric & Handoff Guide

Run this lightweight audit on every drafted kickoff brief before presenting it to the user or launching autonomous execution. Refine immediately if the brief scores `< 8/10` or fails any mechanical `KOF01–KOF13` gate.

## 1. Five-Wall Self-Audit Rubric (`2` Points per Wall, Max `10/10`)

| Wall | Check Questions | Fail Condition (Refine Immediately) |
|---|---|---|
| **1. `W1-Contract` (Intent & Scope)** | Does the brief explicitly declare `LIVE_EXECUTION_AUTHORIZED` (overriding SDD pre-code hold), exact `Wave Scope`, `Autonomy Policy`, and `0` unresolved `OPEN`/`TBD`/`NON_GO` items? | Any chat-output verb (`output code blocks`, `provide snippets`, `generate prompts`), inherited `Execution Held` banner, or unresolved suite blocker. |
| **2. `W2-Parity` (SSoT, Conciseness & Env)** | Are `Target Repository` + `SDD Suite Source` workspace-relative, complete, and pointer-first (`<= 550` chars/bullet, `<= 100` lines)? Are live `Baseline Branch`/`HEAD` SHA, SHA-drift reconciliation, named pre-existing dirty files, `Target Environment`, `Out-of-Scope`, and `ExternalFallbackPolicy` (+ `Pending Manual Verification`) explicit? | Missing SDD filenames, wall-of-text spec duplication, unreconciled baseline SHA drift, unnamed dirty files, or silent cloud/CI/soak dependencies. |
| **3. `W3-MonolithLifecycle` (Isolation & Cutover)** | For parallel/multi-wave runs, are disjoint write lanes and shared hot-file serialization rules enforced? Are BOTH post-cutover deletion/absence checks AND zero-leftover-reference checks plus clean-tree/worktree exit criteria explicit? | Multi-wave brief missing hot-file serialization, missing worktree cleanup, or omitting deletion/zero-reference checks for retired paths. |
| **4. `W4-SpecPolyglot` (VCS, Gates & Docs)** | Are target branch, a SINGLE non-contradictory `VcsMutationPolicy`, per-wave Sync Gates + Final Release Gate + independent final review, and `Docs / ADR / AGENTS.md Disposition` unambiguous? | Conflicting VCS policies (e.g., `LOCAL_ATOMIC_COMMITS_NO_PUSH` paired with non-negated remote submit commands), missing Sync/Independent gates, or ambiguous docs ownership. |
| **5. `W5-AgentHarness` (Portability & Hygiene)** | Zero model names, zero external-LLM meta-chatter, zero hardcoded internal agent tool names, zero personal home or conversation-brain UUID pointer paths, clean leading handoff preamble, and zero secret or `--public-repo` leaks? | Any model name, meta-intro prose, internal tool name, `/home/<user>/` or conversation-brain UUID pointer path, trailing/malformed skip flag, or leaked internal link. |

## 2. Portable Handoff & Teamwork Preamble Convention

The kickoff brief itself is **harness-agnostic** and works unchanged in any autonomous execution environment:

- **Standalone Execution / Copy-Paste Handoff:** Deliver the validated Markdown brief starting directly at `# Execution Kickoff Brief — ...` with zero conversational wrapper above or below.
- **Teamwork Handoff (When Pairing With `/teamwork`):**
  - **100% Locked SDD Suite (`ready_for_live_execution == true`):** Prepend the exact canonical Line 1 preamble immediately above the brief title:
    ```text
    /teamwork [SKIP-INTERVIEW]
    ```
  - **Suite With Unresolved Human Decisions (`ready_for_live_execution == false`):** Omit `[SKIP-INTERVIEW]` (start Line 1 with `/teamwork` only) OR resolve the decisions with the user first before finalizing the brief.
  - **Never** place `/teamwork` or `[SKIP-INTERVIEW]` at the bottom of the brief, and **never** use non-canonical variants (`no-interview`, `[No-interview]`, `[NO-INTERVIEW]`).
- **Sibling Skill Boundaries (Do Not Duplicate):**
  - Pre-code specification authoring & Blind-Critic spec validation belong to `spec-driven-design`.
  - Commit slicing and Conventional Commits formatting belong to `atomic-conventional-commits`.
  - Internal orchestration routing mechanics belong to the host orchestration runtime, not the kickoff brief.
