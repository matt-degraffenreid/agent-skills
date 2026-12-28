---
name: agent-authoring
description: >-
  Decides whether a new or refactored AI agent capability belongs in a Tool,
  Skill, or Sub-Agent, and reviews agent architectures for schema strictness,
  tool-agnostic skills, and narrow sub-agent scope. Use when designing,
  authoring, reviewing, or refactoring multi-agent systems, ADK or MCP tools,
  skills, system prompts, or sub-agent boundaries. Do not use for host-IDE
  plugin packaging or filesystem layout conventions.
---

# Agent Authoring: Tools vs. Skills vs. Sub-Agents

Authoring and review guide grounded in Google ADK and agent architecture principles (Tools vs. Skills vs. Sub-Agents). Place every capability, constraint, and behavioral guideline in the right architectural layer to avoid attention dilution and brittle prompts.

For concrete Do vs. Don't Python/ADK examples, read [references/examples.md](references/examples.md) on demand.

## 1. Layer Routing Decision Matrix

| Need | Build / Change | Core Principle |
|---|---|---|
| Execute code, query data, or perform a specific action | **Tool** | **Prefer Tools over Skills:** Do not write a skill teaching manual steps when a single tool can do the work ("buy the dishwasher, don't handwash"). |
| Add a business rule or operational constraint tied to an existing capability | **Tool (Update)** | **The manual travels with the tool:** Put constraints in the tool's typed schema, parameter descriptions, or docstring—never in the parent system prompt or a separate policy skill. |
| Define how an agent should reason, synthesize, format, or behave across contexts | **Skill** | **Keep it tool-agnostic and portable:** Never couple a skill to specific tool names, arguments, or call sequences. |
| Handle a complex or ambiguous domain workflow without distracting the parent agent | **Sub-Agent** | **Avoid attention dilution:** Keep scope narrow, toolsets minimal, and system instructions restricted to persona and default posture. |

## 2. Layer Design Rules

### Tools ("The Doers")
- **Enforce inputs with strict schemas:** Use typed enums, Pydantic models, and constrained parameters instead of prose instructions begging the LLM to format strings correctly.
- **Handle errors inside the tool:** Catch predictable failures and return structured, instructional error payloads (e.g., `{"error": "USER_NOT_FOUND", "instruction": "Ask the user for their exact email address."}`) instead of encoding error-recovery branches in system prompts.
- **Co-locate business rules with the tool:** Document operational guardrails (such as eligibility cutoffs or escalation boundaries) directly in tool docstrings and parameter `Field(description=...)` metadata.

### Skills ("The Guidelines")
- **Stay optional and tool-agnostic:** Express reusable reasoning, formatting, or synthesis rules independently of how data is fetched or mutated.
- **Do not use skills for deterministic orchestration:** If a skill just lists `1. call tool A, 2. call tool B, 3. call tool C`, replace it with a single orchestrating Tool.
- **Keep skills modular and portable:** Rely on dynamic skill loading rather than hardcoding situational workflows into sub-agent personas.

### Sub-Agents ("The Specialists")
- **System instructions define persona only:** State core identity and default behavioral posture (e.g., cautious security-first reviewer). Never embed conditional troubleshooting guides or "constant skills" that burn context on unrelated turns.
- **Equip only domain-essential tools:** Strip unrelated general-purpose tools (such as web search or arbitrary code execution) from narrow specialists.
- **Encapsulate ambiguity:** Frame sub-agents to accept high-level natural handoffs and independently gather missing information via their own scoped tools.

## 3. Authoring & Review Workflow

When designing a new capability or auditing an existing agent setup:

1. **Classify each requirement** using the Decision Matrix above (`Action` → Tool, `Capability Constraint` → Tool schema/docstring, `Reasoning/Format Guideline` → Skill, `Focused Domain Workflow` → Sub-Agent).
2. **Audit for anti-patterns:**
   - Stringly-typed tool parameters validated only in prose docstrings.
   - Error-code handling (`if tool returns 404...`) living in system prompts instead of tool responses.
   - Tool-specific business policies duplicated in system prompts or "policy skills."
   - Skills hardcoding tool names/arguments or scripting multi-step tool calls.
   - Sub-agent system prompts stuffed with conditional workflows or bloated tool lists.
3. **Propose concrete refactors** showing the target layer, strict schema/error payload, or stripped persona prompt (load [references/examples.md](references/examples.md) if code examples help).
4. **Verify single source of truth:** Confirm no operational constraint is duplicated across a tool docstring, a skill, and a system prompt.
