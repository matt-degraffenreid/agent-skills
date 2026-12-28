---
name: agentic-security-boundaries
description: >-
  Designs and audits deterministic security boundaries for autonomous AI agents
  and web/API services using Lethal Trifecta isolation, deterministic VibeSec
  gates over prompts, agile STRIDE dataflow threat modeling, parameterized SQL,
  and strong session/secret hygiene. Use when scoping agent tool permissions,
  hardening MCP or autonomous multi-station agentic developer loop boundaries,
  reviewing AI-generated code for injection/secret flaws, or running incremental
  threat models. Do not use for general coding-agent harness layout, prompt DSL
  schema design, or cloud IAM infrastructure provisioning.
---

# Agentic Security Boundaries

LLMs cannot rigorously separate instructions from untrusted data: anything an agent reads can behave as an instruction. Relying on prompts to "be secure" fails under adversarial input or user pushback. Enforce security through **architectural isolation** and **deterministic computational gates** around every autonomous agent and service boundary.

Read [references/agentic-security-and-threat-models.md](references/agentic-security-and-threat-models.md) for canonical `agent_security.json` schemas, Lethal Trifecta and VibeSec case studies, before/after refactors (`SEC01`-`SEC06`), and the STRIDE checklist. Run [scripts/check_agent_security.py](scripts/check_agent_security.py) to verify agent manifests and Python sources deterministically.

## 1. Break the Lethal Trifecta & Isolate Agency

An agent hits the **Lethal Trifecta** (`SEC01`) whenever one execution scope combines all three legs:
1. **Access to private or sensitive data** (source secrets, PII, internal records).
2. **Exposure to untrusted content** (web pages, user input, third-party documents, MCP payloads).
3. **External communication or state mutation** (webhooks, HTTP egress, email, public writes, deletes).

Break the trifecta structurally instead of trusting prompt guardrails:
- **Split tasks across isolated agents:** Separate untrusted-content ingestion from private-data readers and outbound writers so no single context holds all three capabilities.
- **Sandbox execution and gate egress (`SEC01`, `SEC05`):** Run coding agents inside isolated containers, require a narrow non-wildcard `allowlist` on every mutating or destructive tool, and mandate human/policy confirmation (`requires_approval: true` plus `approval_gate`) before external egress, public writes, or deletions.

## 2. Deterministic Security Gates Over Prompts (The VibeSec Reckoning)

AI builders optimize for the path of least resistance—often proposing public storage buckets, wildcard permissions, over-broad service-account roles (such as token-creator privileges), weak session keys, or raw string-concatenated queries. Treat security context files as feedforward guidance only, and enforce hard invariants deterministically:

- **Ban dangerous execution and deserialization sinks (`SEC02`):** Reject `subprocess(..., shell=True)`, builtin `eval`/`exec`, `os.system`/`os.popen`, `pickle`/`marshal` loads, and unsafe `yaml.load` without `SafeLoader`. Permit rare reviewed exceptions only with `# sec: allow-sink -- <reason>`.
- **Bind database query parameters (`SEC03`):** Never construct SQL statements with f-strings, `+`, `%`, or `.format(...)`. Pass static SQL templates with bound parameter tuples.
- **Eliminate weak secrets and fallback defaults (`SEC04`):** One weak session key (e.g., `"super secret"`) enables cookie forgery and full server compromise. Reject hardcoded secrets, non-empty `os.getenv(..., "dev")` fallbacks, and embedded credential prefixes; load high-entropy keys from runtime configuration and fail closed when absent.
- **Reject public defaults and least-privilege drift (`SEC06`):** Disallow `public_access: true`, wildcard egress/path scopes, and broad IAM roles (`owner`, `editor`, `admin`, `token_creator`, `*`).

## 3. Continuous Dataflow Threat Modeling ("Little and Often")

Practice lightweight, incremental threat modeling on every new tool, MCP integration, or dataflow:
1. **Map the dataflow:** Trace where untrusted input enters, crosses trust boundaries, touches stores/models, and exits.
2. **Pivot from "how it works" to "what can go wrong?":** Walk **STRIDE** (*Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, Elevation of Privilege*) on each boundary and record concrete mitigations in `trust_boundaries` (`SEC06`).
3. **Apply web security fundamentals at every boundary:** Validate untrusted inputs server-side, encode outputs for their target context, enforce HTTPS/TLS with secure cookie flags, and rotate compromised keys immediately.

## 4. Scoped Sub-Agent Boundary (Agentic Threat-Model & Boundary Auditor)

When delegating periodic security boundary reviews to a specialist sub-agent, restrict its system prompt strictly to a read-only **Agentic Threat-Model & Boundary Auditor** persona. Equip it solely with manifest inspection and read-only AST/dataflow audit tools (`check_agent_security.py`), granting zero code-write, token-minting, secret-reading, or external-egress capabilities.

## 5. Verification & Rule-to-Enforcement Ledger

Run the read-only deterministic gate across full repositories or brownfield diffs:

```bash
python3 -B scripts/check_agent_security.py --repo . --strict --json
python3 -B scripts/check_agent_security.py --repo . --diff-only --strict
```

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `SEC01` Lethal Trifecta isolation or approval + allowlist gate on external egress/mutation | `W5-AgentHarness` | [scripts/check_agent_security.py](scripts/check_agent_security.py) | YES |
| `SEC02` Ban dangerous execution & deserialization sinks (`shell=True`, `eval`, `exec`, `pickle`, unsafe `yaml`) | `W5-AgentHarness` | [scripts/check_agent_security.py](scripts/check_agent_security.py) | YES |
| `SEC03` Ban dynamic unparameterized SQL construction on `.execute`/`.raw` sinks | `W1-Contract` | [scripts/check_agent_security.py](scripts/check_agent_security.py) | YES |
| `SEC04` Ban hardcoded secrets, weak session keys, insecure env fallbacks & credential prefixes | `W5-AgentHarness` | [scripts/check_agent_security.py](scripts/check_agent_security.py) | YES |
| `SEC05` Require scoped non-wildcard `allowlist` & approval gates on mutating/destructive tools | `W5-AgentHarness` | [scripts/check_agent_security.py](scripts/check_agent_security.py) | YES |
| `SEC06` Require STRIDE `trust_boundaries`, scoped allowlists, non-public access & least-privilege IAM | `W2-Parity` | [scripts/check_agent_security.py](scripts/check_agent_security.py) | YES |
| Container sandboxing, runtime egress firewalls & key-rotation incident response | `W5-AgentHarness` | Prose (Sections 1, 3) | — |
| Deep business-logic abuse scenarios, novel prompt-injection chains & residual risk sign-off | `W2-Parity` | Prose (Sections 1-4) | — |
