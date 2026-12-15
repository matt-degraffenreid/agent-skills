# Engineering & SDD Skills

9 core software engineering skills covering Spec-Driven Design (SDD), execution kickoff, adversarial TDD/diff/artifact review, release gating, atomic Conventional Commits, and micro-lens codebase onboarding.

## Install

```bash
# Claude Code marketplace
/plugin install engineering-skills@agent-skills

# Cross-agent sync from repository root (preview then apply)
python3 -B scripts/sync_skills.py --target agents --domain engineering
python3 -B scripts/sync_skills.py --target agents --domain engineering --apply
```

## Included Skills

- [`spec-driven-design`](./skills/spec-driven-design/SKILL.md) — 10-section pre-code SDD specification schema, Blind-Critic rubric, and [`check_sdd_spec.py`](./skills/spec-driven-design/scripts/check_sdd_spec.py)
- [`sdd-execution-kickoff`](./skills/sdd-execution-kickoff/SKILL.md) — Pointer-first execution kickoff briefs and [`sdd_kickoff_tool.py`](./skills/sdd-execution-kickoff/scripts/sdd_kickoff_tool.py) (`KOF01`–`KOF13`)
- [`spec-and-slice`](./skills/spec-and-slice/SKILL.md) — Ambiguity triage, `CAP-n` traceability, archetypes, and disjoint DAG slicing
- [`adversarial-spec-to-tdd`](./skills/adversarial-spec-to-tdd/SKILL.md) — Spec interrogation, 5-block design lock, Red-before-Green TDD, and Functional Core / Imperative Shell
- [`adversarial-diff-review`](./skills/adversarial-diff-review/SKILL.md) — Read-only diff audit with 4 parallel lenses (`lenses/`) and severity-graded P0/P1 triage
- [`adversarial-artifact-review`](./skills/adversarial-artifact-review/SKILL.md) — Fact/Assumption/Opinion and anti-green-fake rubric for diffs, specs, and test suites
- [`release-evidence-gate`](./skills/release-evidence-gate/SKILL.md) — Whole-epic release gate across behavioral probes, parity, and rework attribution
- [`atomic-conventional-commits`](./skills/atomic-conventional-commits/SKILL.md) — Atomic commit slicing, Conventional Commits v1.0.0, and [`check_atomic_commit.py`](./skills/atomic-conventional-commits/scripts/check_atomic_commit.py)
- [`micro-lens-codebase-onboarding`](./skills/micro-lens-codebase-onboarding/SKILL.md) — 4-layer onboarding methodology grounded in live symbol execution traces
