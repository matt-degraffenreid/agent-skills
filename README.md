# Agent Skills

Production-tested, portable skills, deterministic validation scripts, and multi-stage software delivery rubrics for AI coding agents (**Claude Code**, **Gemini CLI**, **OpenAI Codex**, **Cursor**, and any `SKILL.md`-compatible agent).

> **Zero external dependencies:** Every bundled validation and sync script runs on pure Python 3.11+ standard library.

---

## Domain Bundles

| Bundle | Skills | Focus | Claude Code Plugin |
|---|---:|---|---|
| [`engineering/`](./engineering/README.md) | 9 | Spec-Driven Design (SDD), execution kickoff, adversarial TDD/diff/artifact review, release gating, atomic Conventional Commits, and onboarding | `engineering-skills@agent-skills` |
| [`agent-architecture/`](./agent-architecture/README.md) | 2 | Tools vs. Skills vs. Sub-Agents design boundaries and persistent cognitive memory/ledger patterns | `agent-architecture-skills@agent-skills` |
| [`autonomous-sdlc/`](./autonomous-sdlc/README.md) | 10 | Multi-stage autonomous SDLC assembly line: PM intake/PRD synthesis, codebase recon, system architecture, DAG slicing, Dev/QA stations, orchestrator invariants, spin watchdogs, UX/docs parity, postmortems | `autonomous-sdlc-skills@agent-skills` |
| [`product-and-craft/`](./product-and-craft/README.md) | 3 | Laws of UX / Material 3 accessibility, build-vs-buy technical evaluation, and developer documentation style and technical writing | `product-and-craft-skills@agent-skills` |
| **Total** | **24** | **4 domain plugins + 4 deterministic Python CLI gates** | — |

---

## Quick Start

### Claude Code (Plugin Marketplace)

Register this repository in Claude Code:

```bash
/plugin marketplace add matt-degraffenreid/agent-skills
/plugin install engineering-skills@agent-skills
/plugin install agent-architecture-skills@agent-skills
/plugin install autonomous-sdlc-skills@agent-skills
/plugin install product-and-craft-skills@agent-skills
```

Or test a domain bundle locally with Claude Code:

```bash
claude --plugin-dir ./engineering
```

### Gemini CLI, Codex, Cursor & Cross-Agent Sync

Use [`scripts/sync_skills.py`](./scripts/sync_skills.py) (defaults to safe `--dry-run`; pass `--apply` to install):

```bash
# Preview installation into ~/.agents/skills
python3 -B scripts/sync_skills.py --target agents

# Install engineering skills into Claude Code, Gemini CLI, Codex, or Cursor
python3 -B scripts/sync_skills.py --target claude --domain engineering --apply
python3 -B scripts/sync_skills.py --target gemini --domain all --mode symlink --apply
python3 -B scripts/sync_skills.py --target codex --apply
python3 -B scripts/sync_skills.py --target cursor --apply
```

---

## Role-Based Guides

- **Software Engineers:** Start with [`spec-driven-design`](./engineering/skills/spec-driven-design/SKILL.md) -> [`sdd-execution-kickoff`](./engineering/skills/sdd-execution-kickoff/SKILL.md) -> [`adversarial-spec-to-tdd`](./engineering/skills/adversarial-spec-to-tdd/SKILL.md) -> [`atomic-conventional-commits`](./engineering/skills/atomic-conventional-commits/SKILL.md).
- **Tech Leads & Reviewers:** Pair [`adversarial-diff-review`](./engineering/skills/adversarial-diff-review/SKILL.md), [`adversarial-artifact-review`](./engineering/skills/adversarial-artifact-review/SKILL.md), [`release-evidence-gate`](./engineering/skills/release-evidence-gate/SKILL.md), and [`micro-lens-codebase-onboarding`](./engineering/skills/micro-lens-codebase-onboarding/SKILL.md).
- **AI Agent Builders:** Use [`agent-authoring`](./agent-architecture/skills/agent-authoring/SKILL.md), [`mosan-core`](./agent-architecture/skills/mosan-core/SKILL.md), and the full [`autonomous-sdlc/`](./autonomous-sdlc/README.md) station suite.
- **Product, UX & Docs:** Use [`uxr-laws-of-ux`](./product-and-craft/skills/uxr-laws-of-ux/SKILL.md), [`competitive-and-tool-evaluation`](./product-and-craft/skills/competitive-and-tool-evaluation/SKILL.md), and [`developer-docs-style`](./product-and-craft/skills/developer-docs-style/SKILL.md).

---

## Full Skill Catalog

### `engineering/` (9 skills)

| Skill | Purpose | Bundled Tooling |
|---|---|---|
| [`spec-driven-design`](./engineering/skills/spec-driven-design/SKILL.md) | 10-section pre-code SDD specs, Blind-Critic rubric, wave/lane planning | [`check_sdd_spec.py`](./engineering/skills/spec-driven-design/scripts/check_sdd_spec.py) |
| [`sdd-execution-kickoff`](./engineering/skills/sdd-execution-kickoff/SKILL.md) | Converts signed-off SDDs into KOF01–KOF13-validated execution briefs | [`sdd_kickoff_tool.py`](./engineering/skills/sdd-execution-kickoff/scripts/sdd_kickoff_tool.py) |
| [`spec-and-slice`](./engineering/skills/spec-and-slice/SKILL.md) | Ambiguity triage, `CAP-n` traceability, archetypes, disjoint DAG slicing | `references/` |
| [`adversarial-spec-to-tdd`](./engineering/skills/adversarial-spec-to-tdd/SKILL.md) | Spec interrogation, 5-block design lock, Red-before-Green TDD, FC/IS | `references/` |
| [`adversarial-diff-review`](./engineering/skills/adversarial-diff-review/SKILL.md) | Read-only diff audit with 4 review lenses and P0/P1 severity triage | `lenses/` |
| [`adversarial-artifact-review`](./engineering/skills/adversarial-artifact-review/SKILL.md) | Fact/Assumption/Opinion + anti-green-fake grading for PRs, docs & tests | — |
| [`release-evidence-gate`](./engineering/skills/release-evidence-gate/SKILL.md) | Whole-epic release readiness gate across behavioral probes and parity | `references/` |
| [`atomic-conventional-commits`](./engineering/skills/atomic-conventional-commits/SKILL.md) | Single-purpose commit slicing and Conventional Commits v1.0.0 gate | [`check_atomic_commit.py`](./engineering/skills/atomic-conventional-commits/scripts/check_atomic_commit.py) |
| [`micro-lens-codebase-onboarding`](./engineering/skills/micro-lens-codebase-onboarding/SKILL.md) | 4-layer onboarding grounded in live symbol execution traces and invariant maps | — |

### `agent-architecture/` (2 skills)

| Skill | Purpose | Extras |
|---|---|---|
| [`agent-authoring`](./agent-architecture/skills/agent-authoring/SKILL.md) | Tool vs. Skill vs. Sub-Agent architecture and schema/prompt boundaries | `references/examples.md` |
| [`mosan-core`](./agent-architecture/skills/mosan-core/SKILL.md) | Cognitive memory, SiLA ledgers, OSGM graphs & Gate 2 anti-fake-green critics | — |

### `autonomous-sdlc/` (10 skills)

| Skill | Stage / Role | Extras |
|---|---|---|
| [`pm-bot`](./autonomous-sdlc/skills/pm-bot/SKILL.md) | Stage 1 PM intake triage, XY-problem elicitation & 9-section PRD synthesis | `references/` |
| [`codebase-recon`](./autonomous-sdlc/skills/codebase-recon/SKILL.md) | Stage 1.5 deterministic symbol/caller/monolith & worktree reconnaissance | `references/` |
| [`architect-bot`](./autonomous-sdlc/skills/architect-bot/SKILL.md) | Stage 2 decisive TDDs, two-way door reversibility, port & env parity | `references/` |
| [`po-sm-sharding`](./autonomous-sdlc/skills/po-sm-sharding/SKILL.md) | Stage 2.5 atomic `tickets.toml` DAG sharding, prefactoring & YAGNI trimming | `references/` |
| [`dev-station`](./autonomous-sdlc/skills/dev-station/SKILL.md) | Stage 3 TDD implementation, Functional Core/Imperative Shell & anti-vibe checks | `references/` |
| [`qa-station`](./autonomous-sdlc/skills/qa-station/SKILL.md) | Stage 3 read-only QA audit, fuzzing, DAMP assertions & `[P0|P1]` defect triage | — |
| [`factory-orchestrator`](./autonomous-sdlc/skills/factory-orchestrator/SKILL.md) | Serialized tick loop, warm-rework caps, quota routing & Priority-0 QA preemption | `references/` |
| [`spin-watchdog`](./autonomous-sdlc/skills/spin-watchdog/SKILL.md) | Transcript spin-loop detection, risk-tiered cliff budgets & 2-strike resets | `references/` |
| [`ux-and-docs`](./autonomous-sdlc/skills/ux-and-docs/SKILL.md) | Angular Material 3, a11y contrast, safe DOM/iframe bridges & 2-page runbooks | `uxr-laws-of-ux.md` |
| [`factory-postmortem-audit`](./autonomous-sdlc/skills/factory-postmortem-audit/SKILL.md) | Pipeline postmortem telemetry audit, bounce attribution & layer routing | — |

### `product-and-craft/` (3 skills)

| Skill | Purpose | Bundled Tooling |
|---|---|---|
| [`uxr-laws-of-ux`](./product-and-craft/skills/uxr-laws-of-ux/SKILL.md) | All 20 Laws of UX, 8 Interface Implementation Requirements, Material 3 & a11y audit | — |
| [`competitive-and-tool-evaluation`](./product-and-craft/skills/competitive-and-tool-evaluation/SKILL.md) | Build-vs-buy evaluation rubric (Core Thesis, Concrete Delta, ~75–80% Reuse Gravity) | — |
| [`developer-docs-style`](./product-and-craft/skills/developer-docs-style/SKILL.md) | Developer technical writing craft, inclusive/global word list, code/CLI/API style, and `--diff-only` gate | [`check_doc_style.py`](./product-and-craft/skills/developer-docs-style/scripts/check_doc_style.py) |

---

## Validation & Hygiene

Run the full repository validation suite (manifest checks, frontmatter validation, link checks, zero-leak scan, and embedded script probes):

```bash
python3 -B scripts/validate_skills.py --strict --run-scripts
```

See [CONTRIBUTING.md](./CONTRIBUTING.md) for authoring rules and [LICENSE](./LICENSE) (Apache-2.0).
