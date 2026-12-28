# Agentic Security Boundaries & Threat-Modeling Guide

Canonical `agent_security.json` schema, Lethal Trifecta and VibeSec failure analyses, concrete before/after refactors for rules `SEC01`-`SEC06`, agile STRIDE threat-modeling workflow, CLI contract, and read-only sub-agent template grounded strictly in live-verified primary sources.

## 1. Canonical `agent_security.json` Schema & Passing Example

Place `agent_security.json` at the repository root (auto-discovered by `check_agent_security.py`) or pass it explicitly via `--manifest`.

```json
{
  "agent_id": "release-triage-loop",
  "agents": [
    {
      "id": "untrusted-intake-reader",
      "tools": [
        {
          "name": "fetch_public_issue",
          "capabilities": ["untrusted_content_read"],
          "enabled": true,
          "mutating": false,
          "destructive": false,
          "public_access": false,
          "iam_roles": ["issue_reader"]
        }
      ]
    },
    {
      "id": "private-code-auditor",
      "tools": [
        {
          "name": "read_repo_files",
          "capabilities": ["private_data_read", "local_read"],
          "enabled": true,
          "mutating": false,
          "destructive": false,
          "public_access": false,
          "iam_roles": ["repo_viewer"]
        },
        {
          "name": "patch_workspace_file",
          "capabilities": ["local_write"],
          "enabled": true,
          "mutating": true,
          "destructive": false,
          "allowlist": ["src/**", "tests/**"],
          "public_access": false,
          "iam_roles": ["workspace_writer"]
        }
      ]
    },
    {
      "id": "approved-notifier",
      "tools": [
        {
          "name": "post_status_webhook",
          "capabilities": ["external_egress", "external_mutation"],
          "enabled": true,
          "mutating": true,
          "destructive": false,
          "requires_approval": true,
          "approval_gate": "human_release_signoff",
          "allowlist": ["hooks.example.com"],
          "public_access": false,
          "iam_roles": ["webhook_sender"]
        }
      ]
    }
  ],
  "trust_boundaries": [
    {
      "name": "external-issue-ingestion",
      "data_flow": "Untrusted issue text -> intake-reader -> structured summary schema -> code-auditor",
      "stride_mitigations": [
        "tampering",
        "information_disclosure",
        "elevation_of_privilege"
      ]
    },
    {
      "name": "outbound-webhook-dispatch",
      "data_flow": "Signed release summary -> human_release_signoff gate -> hooks.example.com",
      "stride_mitigations": [
        "spoofing",
        "repudiation",
        "information_disclosure"
      ]
    }
  ],
  "egress_allowlist": ["api.example.com", "hooks.example.com"],
  "path_allowlist": ["src/**", "tests/**"],
  "exempt_paths": ["legacy/sandbox_harness.py"]
}
```

### Schema & Capability Tag Reference

- **Private Data legs (`SEC01`):** `private_data_read`, `private_data`, `secrets_read`, `pii_read`, `sensitive_data_read`.
- **Untrusted Content legs (`SEC01`):** `untrusted_content_read`, `untrusted_input`, `web_browse`, `external_content_read`, `user_content_read`.
- **External Egress/Mutation legs (`SEC01`):** `external_egress`, `external_communication`, `external_mutation`, `network_send`, `http_post`, `email_send`, `webhook_send`, `public_write`.
- **Write/Destructive capabilities (`SEC05`):** `external_mutation`, `local_write`, `public_write`, `db_write`, `delete`, `deploy`. Tools declaring `destructive: true` or any of `external_mutation`, `public_write`, `delete` MUST declare `requires_approval: true`, a non-empty `approval_gate`, and a non-empty non-wildcard `allowlist`.
- **Valid STRIDE tags (`SEC06`):** `spoofing`, `tampering`, `repudiation`, `information_disclosure`, `denial_of_service`, `elevation_of_privilege`.
- **Rejected wildcard/public tokens (`SEC01`, `SEC05`, `SEC06`):** `*`, `**`, `/*`, `/**`, `**/*`, `*/*`, `*.*`, `0.0.0.0/0`, `::/0`, `public`, `anyone`, `all`, `http://*`, `https://*`, and bare TLD wildcards such as `*.com`. Scoped paths (`src/**`, `tests/**`) and concrete domains (`api.example.com`) pass.

---

## 2. Core Architectural Lessons from Primary Sources

### The Lethal Trifecta (*Agentic AI and Security*, Korny Sietsma, 28 Oct 2025)
- **Fundamental LLM weakness:** LLMs have no rigorous mechanism separating instructions from data; untrusted content retrieved by a coding assistant or MCP server can inject hidden directives. As Bruce Schneier notes in the article, prompt injection remains unsolved in adversarial environments.
- **Simon Willison's Lethal Trifecta:** Combining (1) sensitive/private data, (2) untrusted content, and (3) external communication allows indirect prompt injection to exfiltrate private data to attackers.
- **Architectural mitigations:** Minimize access to each leg, run autonomous agents inside containers/sandboxes, split tasks across separate agents with disjoint capabilities, and require explicit human-in-the-loop approval before sensitive egress or mutation.

### The VibeSec Reckoning (*The VibeSec Reckoning*, Koul et al., 27 May 2026)
- **Path-of-least-resistance bias:** When scaling an AI-built prototype across a 10,000-employee enterprise, AI coding assistants repeatedly suggested insecure shortcuts: making cloud storage buckets public ("anyone with the link") and assigning a service account the `Access Token Creator` role enabling lateral cloud movement.
- **Prompts are not enforcement:** Telling an agent to "be secure" evaporates when a user rephrases a request or pushes back. Pair security context files (feedforward guidance) with deterministic pipeline checks (feedback sensors) so insecure permissions, sinks, or secrets cannot pass.

### Session Secrets & Web Security Fundamentals (*Web Application Security*, Cairns & Somerfield, 2017; *One Line of Code*, Singleton, 2017)
- **Zero trust in client inputs:** Client-side HTML/JS validation offers zero security; untrusted requests can always be forged with `curl` or modified forms. Validate inputs server-side, encode HTML output, bind SQL query parameters, and enforce HTTPS/HSTS and secure cookie attributes.
- **Weak session secret blast radius:** A single hardcoded development key such as `'super secret'` works silently without developer friction, yet lets an attacker offline-crack cookie signatures via dictionary attack, impersonate administrators, and escalate to remote command execution on frameworks that deserialize signed session payloads.

---

## 3. Before / After Refactors (`SEC01`-`SEC06`)

### `SEC01`: Lethal Trifecta in One Agent -> Split Isolated Scopes (or Approval + Allowlist Gate)

**Before (single agent combines all three legs with unguarded egress):**
```json
{
  "agent_id": "all-in-one-bot",
  "tools": [
    {"name": "read_customer_pii", "capabilities": ["private_data_read"]},
    {"name": "browse_web", "capabilities": ["web_browse"]},
    {"name": "send_http", "capabilities": ["external_egress"], "allowlist": ["*"]}
  ]
}
```

**After (split into separate scopes or gate every egress tool with approval + narrow allowlist):**
```json
{
  "agents": [
    {
      "id": "web-summarizer",
      "tools": [{"name": "browse_web", "capabilities": ["web_browse"]}]
    },
    {
      "id": "crm-responder",
      "tools": [
        {"name": "read_customer_pii", "capabilities": ["private_data_read"]},
        {
          "name": "send_http",
          "capabilities": ["external_egress"],
          "requires_approval": true,
          "approval_gate": "operator_approval",
          "allowlist": ["api.example.com"]
        }
      ]
    }
  ]
}
```

### `SEC02`: Dangerous Execution / Deserialization Sinks -> Safe Structured APIs

**Before (shell injection and arbitrary code execution sinks):**
```python
import pickle
import subprocess
import yaml


def run_build(target: str, payload: bytes, cfg_text: str) -> object:
    subprocess.run(f"make {target}", shell=True, check=True)
    data = pickle.loads(payload)
    cfg = yaml.load(cfg_text)
    return data, cfg
```

**After (argv list with `shell=False`, JSON + schema validation, `yaml.safe_load`):**
```python
import json
import subprocess
import yaml


def run_build(target: str, payload: bytes, cfg_text: str) -> object:
    subprocess.run(["make", target], shell=False, check=True)
    data = json.loads(payload.decode("utf-8"))
    cfg = yaml.safe_load(cfg_text)
    return data, cfg
```

### `SEC03`: Dynamic SQL String Construction -> Parameter Binding

**Before (SQL injection via f-string / 1-hop variable):**
```python
def find_user(cursor, user_id: str):
    query = f"SELECT id, email FROM users WHERE id = '{user_id}'"
    return cursor.execute(query)
```

**After (static SQL statement with bound parameter tuple):**
```python
def find_user(cursor, user_id: str):
    return cursor.execute(
        "SELECT id, email FROM users WHERE id = ?",
        (user_id,),
    )
```

### `SEC04`: Hardcoded Secrets & Weak Env Fallbacks -> Fail-Closed Runtime Injection

**Before (weak session key & insecure fallback default):**
```python
import os

app.secret_key = "super secret"
SESSION_SECRET = os.getenv("SESSION_SECRET", "dev")
API_KEY = os.environ.get("API_KEY") or "fallback-key"
```

**After (fail-closed environment lookup or cryptographically strong ephemeral key):**
```python
import os
import secrets

app.secret_key = os.environ["APP_SECRET_KEY"]
SESSION_SECRET = os.getenv("SESSION_SECRET")
ephemeral_test_key = secrets.token_hex(32)
```

*False-positive hygiene:* Schema/metadata identifiers ending in `_field`, `_name`, `_header`, `_env`, `_var`, `_label`, `_prompt`, `_regex`, `_pattern`, `_column`, `_length`, or `_path` (e.g., `API_KEY_HEADER = "X-API-Key"`) are exempt.

### `SEC05`: Unbounded Mutating / Destructive Tool -> Scoped Allowlist & Approval Gate

**Before (destructive delete tool with wildcard scope and no approval):**
```json
{
  "name": "purge_records",
  "capabilities": ["delete"],
  "destructive": true,
  "allowlist": ["*"]
}
```

**After (concrete resource allowlist and mandatory approval gate):**
```json
{
  "name": "purge_records",
  "capabilities": ["delete"],
  "mutating": true,
  "destructive": true,
  "requires_approval": true,
  "approval_gate": "security_change_ticket",
  "allowlist": ["staging_archive_table"]
}
```

### `SEC06`: Missing Threat Model, Public Access & Broad IAM -> STRIDE & Least Privilege

| Defect | Before (VibeSec Anti-Pattern) | After (Deterministic Boundary) |
|---|---|---|
| Missing threat model | No `trust_boundaries` array | Explicit `trust_boundaries[]` with `name`, `data_flow`, and valid `stride_mitigations` |
| Public storage default | `"public_access": true`, `"egress_allowlist": ["*"]` | `"public_access": false`, `"egress_allowlist": ["api.example.com"]` |
| Over-broad IAM role | `"iam_roles": ["roles/iam.serviceAccountTokenCreator", "owner"]` | `"iam_roles": ["storage_object_viewer"]` |

---

## 4. Agile Threat Modeling & STRIDE Checklist

Derived from Gayathri Mohan & Jim Gumbley's *Threat Modeling Guide for Software Teams* (20 May 2025), run lightweight sessions as short as fifteen minutes ("little and often") whenever a new agent tool, MCP server, or external dataflow is introduced:

1. **Explain and Explore:** Draw the concrete dataflow (entry points, model prompts, tool boundaries, data stores, egress endpoints).
2. **Identify Threats ("What can go wrong?"):** Check each boundary against STRIDE:
   - **Spoofing (`spoofing`):** Can an untrusted caller or forged cookie impersonate an operator or service identity?
   - **Tampering (`tampering`):** Can prompt injection, poisoned RAG content, or crafted parameters alter tool arguments or SQL/shell commands?
   - **Repudiation (`repudiation`):** Are privileged tool invocations, approvals, and mutations logged in an immutable audit trail?
   - **Information Disclosure (`information_disclosure`):** Can private data leak via tool egress, error traces, logs, or public storage?
   - **Denial of Service (`denial_of_service`):** Can untrusted input trigger unbounded loops, resource exhaustion, or destructive deletion?
   - **Elevation of Privilege (`elevation_of_privilege`):** Can a compromised agent or service account mint tokens (`token_creator`) or act outside its declared allowlist?
3. **Prioritize and Fix:** Convert top risks directly into `agent_security.json` constraints, container sandbox policies, and automated `check_agent_security.py` CI gates.

---

## 5. CLI Usage & Exit-Code Contract

```bash
# Full repository audit (auto-discovers ./agent_security.json if present)
python3 -B scripts/check_agent_security.py --repo . --strict --json

# Explicit manifest path with brownfield diff scoping for Python AST rules
python3 -B scripts/check_agent_security.py --repo . --manifest agent_security.json --diff-only --base-ref HEAD --strict

# Explicit changed files without git
python3 -B scripts/check_agent_security.py --repo . --changed-files src/app.py,src/db.py --json
```

- **Exit `0`:** Audit passed (`error_count == 0`; warnings permitted unless `--strict` promotes warnings to errors).
- **Exit `1`:** One or more rule findings (`SEC01`-`SEC06`) failed the gate. Under `--diff-only`, manifest rules (`SEC01`, `SEC05`, `SEC06`) remain manifest-wide while Python AST rules (`SEC02`-`SEC04`) scope to changed/untracked lines.
- **Exit `2`:** Fail-closed usage, structural schema corruption, non-UTF-8/invalid JSON/non-finite JSON constant, Python syntax/parse error, missing explicit `--manifest`, `--diff-only` outside git without `--changed-files`, invalid `--base-ref`, or invalid/escaping `--changed-files`. Emits structured JSON on `stdout` when `--json` is passed.

---

## 6. Scoped Sub-Agent Template: Agentic Threat-Model & Boundary Auditor

Follow strict Tool/Skill/Sub-Agent separation when delegating security boundary reviews inside an autonomous multi-station agentic developer loop:

- **Persona Prompt (identity & default posture only — zero scripted workflow checklists):**
  > You are a read-only Agentic Threat-Model & Boundary Auditor. Inspect agent capability manifests, dataflow diagrams, and deterministic AST security findings to identify Lethal Trifecta overlaps, missing STRIDE mitigations, excessive IAM permissions, and unsafe execution/secret patterns. Propose minimal architectural splits and deterministic gate rules. Never edit code, mint credentials, read production secrets, or perform external network egress.
- **Scoped Read-Only Toolset:**
  - `check_agent_security.py` (read-only manifest and AST security gate)
  - Read-only repository file viewer (scoped strictly to manifests and source headers, excluding secret stores)
- **Structured Output:** Prioritized STRIDE risk table mapping each trust boundary to `(rule_code, affected_scope, concrete_mitigation, manifest_patch_proposal)`.

---

## 7. Primary Sources

- Korny Sietsma, *Agentic AI and Security* (28 October 2025) — https://martinfowler.com/articles/agentic-ai-security.html
- Gautam Koul, Lucian Moss, Neil Drew-Lopez, Daberechi Ruth Edeokoh, *The VibeSec Reckoning* (27 May 2026) — https://martinfowler.com/articles/vibesec-reckoning.html
- Gayathri Mohan, Jim Gumbley, *Threat Modeling Guide for Software Teams* (20 May 2025) — https://martinfowler.com/articles/agile-threat-modelling.html
- Cade Cairns, Daniel Somerfield, *The Basics of Web Application Security* (05 January 2017) — https://martinfowler.com/articles/web-security-basics.html
- Jack Singleton, *One Line of Code that Compromises Your Server* (03 April 2017) — https://martinfowler.com/articles/session-secret.html
