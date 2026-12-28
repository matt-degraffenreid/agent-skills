# Writing craft, structure, diagrams, and self-editing

This reference synthesizes core technical writing principles from public
engineering writing courses
([Technical Writing One and Two](https://developers.google.com/tech-writing/))
and the
[Google Developer Documentation Style Guide](https://developers.google.com/style/).

## Audience analysis and curse of knowledge

Good documentation bridges what the reader already knows and what the reader
needs to do next. Define the audience before drafting:

- **Identify roles and baselines:** List who the document serves (application
  developers, site reliability engineers, SDK contributors) and assume only the
  tools, languages, and concepts required for the task.
- **Defeat the curse of knowledge:** Experts skip intermediate mental steps and
  unexplained acronyms. State prerequisites explicitly, link to foundational
  concepts, and verify that every unfamiliar term is defined on first use.
- **Fit depth to intent:** Quickstarts prioritize fast time-to-first-success;
  concepts explain mental models; how-to guides solve bounded tasks; reference
  pages enumerate complete syntax and behavior.

## Words, terminology, acronyms, and pronouns

Consistent vocabulary lowers cognitive load and improves translation accuracy:

- **Define new terms once:** Explain unfamiliar domain terms on first mention,
  italicizing the term only when introducing a formal definition. Link to an
  existing glossary rather than duplicating definitions across pages.
- **Keep terminology exact:** Choose one term per concept and reuse it
  everywhere. Never cycle between synonyms (such as `config`, `configuration`,
  `settings`, and `manifest`) for the same artifact in one document.
- **Use acronyms selectively:** Introduce an acronym only when it is
  significantly shorter than the full phrase and appears repeatedly in the
  document. Spell out the full term followed by the acronym in parentheses on
  first use (do not bold the acronym). After defining it, use the acronym
  consistently rather than alternating between full and shortened forms.
- **Eliminate ambiguous pronouns:** Keep pronouns close to their nouns (within
  five words when practical). Never open a sentence with an unsupported `This`
  or `That` followed immediately by a verb (`This enables...`); add the
  concrete noun (`This flag enables...`).

## Active voice, clear sentences, and short sentences

Direct sentences help both native and non-native English readers parse technical
behavior rapidly:

- **Prefer active voice:** Place the actor performing the action in the subject
  position (`The compiler generates bytecode`, not `Bytecode is generated`). Use
  passive voice only when the actor is genuinely unknown, irrelevant, or
  deliberately de-emphasized (such as documenting an error raised by an
  unspecified upstream client).
- **Choose strong, specific verbs:** Replace weak verb-noun pairs (`make a
  modification to`, `perform an analysis of`, `is responsible for routing`) with
  precise verbs (`modify`, `analyze`, `routes`).
- **Cut expletive openers:** Rewrite `There is` and `There are` openers so the
  real subject leads the sentence (`A timeout parameter controls retries`, not
  `There is a timeout parameter that controls retries`).
- **Focus each sentence on one idea:** Keep sentences concise (target under 25
  words; split or convert to a list when a sentence passes 40–45 words or nests
  multiple clauses).
- **Put conditions before instructions:** State the context, prerequisite, or
  condition first so readers can skip non-applicable instructions (`If the
  cluster uses private networking, configure a NAT gateway`, not `Configure a
  NAT gateway if the cluster uses private networking`).
- **Eliminate filler phrases:** Replace wordy idioms with single words:
  `in order to` becomes `to`; `at this point in time` becomes `now` (or omit);
  `is able to` becomes `can`; `in the event that` becomes `if`; `prior to`
  becomes `before`; `subsequent to` becomes `after`.

## Paragraphs and progressive disclosure

Structure paragraphs so skimmers extract the architecture from opening sentences
alone:

- **Lead with the central point:** Make the first sentence state the paragraph's
  claim or topic. Keep every remaining sentence on that single topic.
- **Target 3–5 sentences per paragraph:** Walls of text exceeding seven
  sentences hide critical facts. Break dense explanations into shorter
  paragraphs, bulleted lists, or structured tables.
- **Answer What, Why, and How:** Technical explanations work best when they
  state what the reader is looking at, why it matters for their goal, and how to
  apply it.
- **Use progressive disclosure:** Introduce core concepts and the default path
  first. Defer advanced flags, edge-case configurations, and internal mechanics
  to later sections or linked reference pages.

## Document and large-document architecture

Every standalone document and multi-page documentation set needs clear
navigation boundaries:

- **Open with scope, non-scope, and prerequisites:** Tell readers in the opening
  paragraphs what the document covers, what it intentionally excludes (with
  links to companion docs), and what must already exist before they start.
- **Choose one long doc versus a doc set:** Keep closely coupled linear
  workflows in a single scannable page. Split into multiple short documents when
  sections serve different personas, represent independent lifecycle tasks, or
  exceed comfortable navigation length.
- **Outline before polishing:** Sketch headings and bullet summaries first (or
  draft freely and ruthlessly reorganize headings before editing prose).
- **Write task-focused headings:** Name headings after what the reader is doing
  (`Authenticate API requests`), not the internal tool name (`AuthManager`). Do
  not stack headings (`##` directly followed by `###`) without introductory text
  framing the subsections.
- **Link to next steps:** Close tutorials and guides with concrete follow-on
  tasks so readers know where to go once the primary workflow succeeds.

## Instructive illustrations and diagrams

Visuals clarify system topology and state transitions only when constrained to
one message per frame:

- **Write the caption first:** Draft the takeaway sentence before drawing the
  diagram. If the caption cannot state one clear point, the diagram tries to
  show too much.
- **Constrain visual density:** Limit each diagram to roughly one screen of
  meaningful components. Split complex architectures into a high-level overview
  plus focused subsystem diagrams rather than one cluttered schematic.
- **Guide reader focus:** Use visual cues (callouts, contrast, numbered flow
  arrows) and match label text verbatim to the surrounding prose and code.
- **Pair visuals with accessible text:** Provide concise, informative `alt` text
  describing the diagram's meaning rather than generic labels like `diagram` or
  `screenshot`. Never rely on color alone to distinguish states.

## Self-editing and AI-assisted revision

Treat the first draft as structural scaffolding, never the final deliverable:

- **Edit in passes:** Check technical accuracy and completeness first, then
  document structure and headings, then paragraph flow and sentence clarity, and
  finally mechanical style and formatting.
- **Read aloud to catch friction:** Spoken reading surfaces run-on sentences,
  missing transitions, choppy parallelism, and repetitive phrasing that visual
  skimming misses.
- **Prompt AI assistants with explicit constraints:** When using an AI tool to
  draft, revise, or summarize documentation, specify four inputs: the assistant's
  role, the target audience, the document type, and the concrete revision goal.
- **Ask for structural critique before copy-editing:** Prompt for logical gaps,
  missing prerequisites, ordering issues, and unclear transitions first; run
  sentence-level copy-editing second.
- **Verify every AI-generated claim:** Never accept generated flags, API
  signatures, error messages, or behavioral guarantees without verifying them
  against source code or live execution.
- **Preserve verified facts and literal code tokens during edits:** When editing
  existing documentation, never fabricate unverified technical specifics (such
  as cipher names, protocols, or undocumented SDK keyword arguments) to replace
  marketing superlatives—describe only verified facts present in the source or
  use neutral factual wording. Keep literal backticked identifiers (legacy code
  tokens, CLI commands, status codes) intact unless the underlying API actually
  changed, and keep targeted edits surgical without adding unrequested sections.
