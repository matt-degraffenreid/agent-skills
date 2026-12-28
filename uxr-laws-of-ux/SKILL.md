---
name: uxr-laws-of-ux
description: >-
  Portable UX Research (UXR) and Laws of UX design and audit guidelines. Covers
  all 20 Laws of UX (Hick's Law, Fitts's Law, Jakob's Law, Doherty Threshold,
  Tesler's Law, Goal-Gradient Effect, Postel's Law, Peak-End Rule, and more),
  the 8 Interface Implementation Requirements, Atomic Design structure, and
  Material Design 3 / accessibility craft principles. Use when designing,
  critiquing, or refining UI layouts, flows, dashboards, forms, or CLIs. Do not
  use for backend architecture or code-only static analysis.
---

# UXR & Laws of UX Craft Guidelines

Portable, tool-agnostic guidelines for designing, evaluating, and refining user interfaces across web apps, dashboards, forms, onboarding flows, settings, and developer CLIs.

Goal: minimize cognitive load, reduce effort, prevent mistakes, and guide users cleanly to task completion.

## 1. The 20 Laws of UX

1. **Reduce Choices per Screen (Hick's Law):** Give each screen one clear purpose; remove low-priority options; split complex decisions into progressive steps; recommend a safe default when choices compete.
2. **Make Targets Large (Fitts's Law):** Give interactive controls generous hit targets and spacing; never rely on tiny unpadded icons as the sole click/tap target.
3. **Follow Familiar Patterns (Jakob's Law):** Honor established navigation, search, settings, and keyboard conventions; only invent a new pattern when it yields a decisive usability win.
4. **Group Related Information (Law of Proximity):** Use whitespace to bind related labels, values, and actions and separate unrelated sections before reaching for heavy borders.
5. **Break Content Into Chunks (Miller's Law):** Partition dense forms and information into small, scannable groups with concise headings; never force users to memorize values across screens.
6. **Respond Within 400 Milliseconds (Doherty Threshold):** Acknowledge every user action immediately with loading, optimistic, or streaming feedback so users never wonder if input registered.
7. **Highlight the Primary Action (Von Restorff Effect):** Use one dominant call to action per section; keep secondary and destructive actions visually quieter and distinctly styled.
8. **Place Key Actions Nearby (Fitts's Law — Spatial Locality):** Position controls directly beside the content they act on and keep form submission close to the final input.
9. **Put Essentials First (Serial Position Effect):** Place critical status and actions at the start and end of lists, tables, and navigation bars; relegate lower-priority details to the middle.
10. **End Flows Memorably (Peak-End Rule):** Provide a clear completion state confirming what succeeded, concrete output references, and what happens next; never end on a blank or ambiguous state.
11. **Show Visible Progress (Zeigarnik Effect):** Display completed vs. remaining steps and preserve work across interruptions in multi-step flows.
12. **Simplify Complex Interfaces (Law of Prägnanz):** Prefer clean visual hierarchy and recognizable shapes over decorative clutter so the screen communicates at a glance.
13. **Use Sensible Defaults (Hick's Law — Defaulting):** Preselect the safest, most common option using known context without creating hidden commitments; keep every default easy to override.
14. **Prevent Errors Proactively (Postel's Law — Prevention):** Accept reasonable input variations, explain constraints upfront, disable impossible states, and gate destructive actions behind explicit confirmation or dry-run previews.
15. **Make Errors Recoverable (Postel's Law — Recovery):** Preserve user input on failure, explain what broke in plain language, state the exact recovery action, and offer retry/undo where safe.
16. **Maintain Pattern Consistency (Law of Similarity):** Give equivalent actions consistent colors, labels, icons, spacing, and states; reuse shared design-system components before creating custom variants.
17. **Connect Related Elements Visually (Law of Uniform Connectedness):** Use subtle containers, elevation, or alignment deliberately to tie controls to the data they govern—not as decorative noise.
18. **Reduce Task Completion Time (Parkinson's Law):** Eliminate redundant steps, prefill known context, and expose keyboard shortcuts for frequent actions.
19. **Reveal Complexity Gradually (Tesler's Law):** Surface essential controls first and tuck advanced diagnostics, raw IDs, and rare flags behind progressive disclosure.
20. **Make Completion Feel Closer (Goal-Gradient Effect):** Break long workflows into visible milestones (`Step 2 of 4`) and highlight progress already earned.

## 2. Eight Interface Implementation Requirements

1. Identify the user's primary goal before laying out controls.
2. Design the shortest clear path to that goal.
3. Make the next action visually obvious and keyboard-accessible.
4. Remove anything that distracts from task completion.
5. Provide immediate feedback (`< 400 ms`) after every interaction.
6. Prevent invalid states and accidental destructive actions before submission.
7. Preserve user work whenever an operation fails.
8. Confirm clearly when the goal completes with verifiable outcomes.

When laws appear to conflict, prioritize **clarity, accessibility, user control, and task completion** over mechanical adherence.

## 3. Atomic Design & Material Design 3 Craft

- **Component Hierarchy:** Compose from small single-purpose primitives (`atoms` -> `molecules` -> `organisms` -> `templates` -> `pages`) so visual consistency and spacing tokens hold across views.
- **Design Tokens & Surfaces:** Use semantic surface, typography, spacing, and state-layer tokens rather than hardcoded hex values; verify contrast (`>= 4.5:1` body text, `>= 3:1` UI controls) in both Light and Dark themes.
- **Accessibility Baseline:** Maintain logical heading order, visible focus rings, complete keyboard navigation, ARIA labels on icon-only controls, and `prefers-reduced-motion` respect.

## 4. Compact UXR Audit Checklist

- [ ] **Primary Goal Clear:** Purpose obvious within 3 seconds of opening.
- [ ] **Single Dominant CTA:** Primary action isolated; secondary/destructive actions demoted.
- [ ] **Immediate Feedback:** Loading/progress/success states visible `< 400 ms`; no silent dead clicks.
- [ ] **Progressive Disclosure:** Raw IDs, debug payloads, and advanced options tucked cleanly away.
- [ ] **Error Prevention & Preservation:** Destructive actions gated; failed submits never wipe user inputs.
- [ ] **Accessible & Consistent:** Keyboard-navigable, Light/Dark contrast verified, design tokens honored.
