# Agent Authoring Examples (Tools, Skills, and Sub-Agents)

Concrete Do vs. Don't patterns for structuring Tools, Skills, and Sub-Agents cleanly (illustrated with Google ADK / Pydantic).

---

## 1. Tools: Strict Schemas Over Prose Constraints

Use typed `Enum` / schema constraints rather than asking the LLM in docstrings to pick from magic strings.

**Do:**

```python
from enum import Enum
from google_adk import tool


class DeploymentCluster(str, Enum):
    PROD_US_EAST = "prod-us-east-1a"
    PROD_EU_WEST = "prod-eu-west-2b"
    STAGING = "staging-global-01"


@tool
def restart_routing_service(cluster: DeploymentCluster) -> str:
    """Restarts the core routing service in the specified cluster."""
    # Implementation here
    pass
```

**Don't:**

```python
@tool
def restart_routing_service(cluster_name: str) -> str:
    """Restarts the service. cluster_name MUST be exactly 'prod-us-east-1a', 'prod-eu-west-2b', or 'staging-global-01'."""
    # Implementation here
    pass
```

---

## 2. Tools: Graceful, Instructional Error Handling

Return structured, actionable recovery guidance from the tool instead of putting error-code branches in the agent's `system_instruction`.

**Do:**

```python
@tool
def lookup_user(name: str) -> dict:
    """Looks up a user ID by name."""
    user = db.find(name)
    if not user:
        return {
            "error": "USER_NOT_FOUND",
            "instruction": "Ask the user for their exact email address.",
        }
    return {"user_id": user.id}
```

**Don't:**

```python
# Inside an Agent's system_instruction:
"If the lookup_user tool returns a 404 error, assume you need to ask the user for their email."
```

---

## 3. Tools: Co-Locate Business Rules ("The Manual Travels With the Tool")

Keep tool-specific operational rules in parameter descriptions and docstrings—not in the parent system prompt or a separate policy skill.

**Do:**

```python
from pydantic import BaseModel, Field


class RefundInput(BaseModel):
    transaction_id: str = Field(
        description=(
            "The internal transaction UUID. Note: Do not use this tool for "
            "transactions older than 30 days; route those to human support instead."
        )
    )
```

**Don't:** Putting the 30-day refund routing rule in the main agent's core system prompt or creating a generic "Refund Policy Skill."

---

## 4. Skills: Keep Skills Optional and Tool-Agnostic

Skills govern reasoning, synthesis, and formatting across contexts without naming or calling specific tools.

**Do:**

```python
from google_adk import Skill

meeting_synthesis_skill = Skill(
    name="meeting_synthesis",
    description=(
        "When summarizing meetings, group the output by Project Name. "
        "Keep bullet points under 15 words."
    ),
)
```

**Don't:**

```python
# Skill bound to specific tool names and arguments
bad_skill = Skill(
    name="meeting_synthesis",
    description="First call get_calendar_events(max_results=10), then format the output.",
)
```

---

## 5. Skills vs. Tools: Prefer Tools Over Procedural Skills

Do not write a skill explaining manual tool sequences when a single tool can orchestrate the workflow deterministically.

**Do:**

```python
# Buy the dishwasher: a single tool handles orchestration
agent = Agent(tools=[orchestrate_user_onboarding])
```

**Don't:**

```python
# Handwashing the dish: a skill listing manual tool calls step-by-step
onboarding_skill = Skill(
    description=(
        "To onboard: 1. call create_account. "
        "2. call generate_auth_token. 3. call send_welcome_email."
    )
)
```

---

## 6. Sub-Agents: Persona-Only System Instructions

Keep sub-agent system prompts focused on identity and default posture; avoid embedding conditional troubleshooting guides ("constant skills").

**Do (Define Default Behavior):**

```python
code_reviewer = Agent(
    system_instruction=(
        "You are a strict Code Review Specialist. You default to a highly "
        "cautious approach, frequently rejecting PRs that lack unit tests, "
        "and you always prioritize security over speed."
    )
)
```

**Don't (Embed Conditional Workflows):**

```python
code_reviewer = Agent(
    system_instruction=(
        "You are a Code Review Specialist. If you ever encounter a SQL database "
        "connection error, you must always consult `database_troubleshooting_guide.md` step-by-step."
    )
    # Wastes attention on unrelated reviews (e.g., CSS); use a dynamic skill or tool instead.
)
```

---

## 7. Sub-Agents: Keep Scope and Tooling Narrow

Equip each specialist only with the tools required for its domain, and frame it to resolve high-level natural handoffs autonomously.

**Do:**

```python
scheduling_agent = Agent(tools=[get_calendar, book_meeting, send_email])
```

**Don't:**

```python
# Over-broad toolset dilutes focus
scheduling_agent = Agent(tools=[get_calendar, book_meeting, web_search, run_python_code])
```
