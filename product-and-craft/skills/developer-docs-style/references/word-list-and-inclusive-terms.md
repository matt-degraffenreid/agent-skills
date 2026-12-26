# Word list, inclusive terms, tone, and UI language

This reference provides portable, vendor-neutral terminology and tone standards
derived from the public
[Google Developer Documentation Style Guide](https://developers.google.com/style/).

## Voice, tone, person, and tense

Keep developer prose conversational, direct, respectful, and verifiable:

- **Tone:** Sound like a knowledgeable peer helping a developer finish a task.
  Stay friendly without being slangy, sarcastic, overly formal, or apologetic.
  Skip filler pleasantries such as `please` in routine imperative steps (save
  `please` for moments where you ask for patience or report an inconvenience).
- **Second person (`you`):** Address the reader directly (`Run the command`,
  `You can configure timeouts`). Avoid first-person plural (`we`, `our`, `let's`)
  for instructions because it blurs who performs the step. Reserve `we` only when
  explicitly speaking for the project or maintainer team (`We recommend...`).
- **Present tense:** Describe current product behavior in present tense
  (`The server returns HTTP 200`, not `The server will return HTTP 200`). Use
  future tense (`will`) strictly when an action genuinely happens later
  (`The nightly job will archive the snapshot`).
- **Standard contractions:** Everyday contractions (`don't`, `isn't`, `you're`,
  `can't`) sound natural and readable. Avoid ambiguous or awkward contractions
  (`shouldn't've`, `it'll`, or `product's` as a contraction for `product is`).

## Modal verbs and precision

Choose modal verbs deliberately so obligation levels stay unambiguous:

| Modal verb | Meaning | Guidance |
|---|---|---|
| `must` | Mandatory requirement | Use for hard technical or specification requirements. |
| `should` | Strong recommendation | Use for best practices with legitimate exceptions. |
| `can` | Capability or permission | Prefer over `may` when describing what the reader or system can do. |
| `might` | Possibility | Prefer over `may` for uncertain outcomes (`Latency might increase`). |
| `may` | Avoid when ambiguous | Readers confuse permission with possibility; choose `can` or `might`. |

## Inclusive and respectful terminology

Write bias-free technical prose that welcomes all readers and uses precise
engineering terms instead of harmful or imprecise metaphors.

| Avoid in prose | Preferred replacement | Rationale |
|---|---|---|
| `whitelist` / `blacklist` | `allowlist` / `denylist` (or `blocklist`) | Precise, non-racial terminology. |
| `master` / `slave` | `primary` / `replica`, `main` / `secondary`, `controller` / `worker` | Accurate architecture terms (preserve exact literal tokens only inside inline code when referencing unchangeable legacy APIs). |
| `sanity check` | `quick check`, `coherence check`, `validation check`, `smoke test` | Avoids ableist language. |
| `dummy` (value/data) | `placeholder`, `sample`, `synthetic`, `stub` | Avoids ableist language and clarifies intent. |
| `cripple`, `handicap`, `blind to`, `deaf to` | `degrade`, `limit`, `unaware of`, `ignore` | Avoids ableist metaphors. |
| `crazy`, `insane`, `lame` | `unexpected`, `extreme`, `limited`, `ineffective` | Objective engineering wording. |
| `man-hours`, `manpower`, `mankind` | `person-hours`, `staffing`, `workforce`, `humanity` | Gender-neutral terminology. |
| `he/she`, `his/her`, `s/he`, `guys` | Singular `they`/`their`, `you`, `everyone`, `team` | Gender-inclusive pronouns and group nouns. |
| `kill`, `abort`, `hang`, `nuke` | `stop`, `end`, `cancel`, `terminate`, `become unresponsive`, `delete` | Avoids violent metaphors in prose (keep literal command names like `` `kill` `` in code font). |
| `grandfathered` | `legacy`, `exempt` | Avoids historically exclusionary metaphor. |
| `native` (when meaning built-in) | `built-in`, `preinstalled`, `first-party` | Clearer meaning and avoids overloaded cultural usage. |

## Global-ready and translation-friendly language

Assume readers speak English as an additional language or read machine-translated
versions of your documentation:

- **Avoid Latin abbreviations:** Replace `e.g.` with `for example`, `i.e.` with
  `that is`, `etc.` with `and so on` (or omit after `such as`), `vs.` with
  `versus`, `aka` with `also known as`, and `vice versa` with an explicit
  restatement.
- **Avoid idioms, metaphors, and humor:** Phrases like `out of the box`, `ballpark`,
  `silver bullet`, `low-hanging fruit`, `under the hood`, and `gotcha` confuse
  translators and non-native readers. State the literal technical behavior.
- **Disambiguate overloaded connectors:**
  - Use `while` strictly for simultaneous time (`While the job runs...`); use
    `although` or `whereas` for contrast.
  - Use `since` strictly for elapsed time (`Since version 2.0...`); use
    `because` for causality.
  - Avoid `as` for causality (`because` is clearer) and avoid ambiguous `using`
    clauses (`by using` or rewrite with an active verb).
  - Avoid `once` to mean `after` (`After the build finishes`, not `Once the
    build finishes`).
- **Break up noun stacks:** Long chains of four or more nouns (`default user
  session token refresh timeout setting`) are hard to parse and translate.
  Insert prepositions (`default timeout setting for refreshing user session
  tokens`).
- **Keep optional `that` and `which` clear:** Include `that` after verbs when
  omitting it causes a garden-path parse (`Verify that the certificate matches`).
  Use `that` for restrictive clauses (no comma) and `, which` for nonrestrictive
  clauses (preceded by a comma).

## Timelessness, objectivity, and verifiable claims

Documentation must remain credible months after publication:

- **Write timelessly:** Omit temporal markers in reference and product guides—
  avoid `currently`, `as of this writing`, `now`, `new`, `latest`, `soon`,
  `does not yet`, `at present`, `presently`, and `in the future`. Document how
  the system works right now; attach explicit version numbers or ISO dates only
  in changelogs and release notes.
- **Avoid condescending qualifiers:** Cut `simply`, `easily`, `quickly`,
  `obviously`, `of course`, `clearly`, `straightforward`, `trivial`,
  `effortlessly`, `carefully`, `properly`, and `just` before action verbs (`just
  click`). What feels routine to the author often blocks a new reader.
- **Avoid excessive or unverifiable claims:** Do not promise `100% secure`,
  `completely secure`, `bulletproof`, `foolproof`, `best-in-class`, or
  unqualified `guaranteed`. Describe concrete controls (`encrypts payloads at
  rest with AES-256`, `helps prevent credential replay`) and cite benchmarks
  for any performance comparison.
- **Avoid anthropomorphism:** Software components do not `think`, `want`, `know`,
  or `decide`. Describe deterministic mechanisms (`detects`, `evaluates`,
  `requires`, `selects`).

## High-frequency word list

Use consistent spelling and usage for recurring technical terms:

| Avoid or review | Preferred form | Notes |
|---|---|---|
| `and/or` | `A, B, or both` | Removes slash ambiguity. |
| `utilize`, `leverage` (verb) | `use` | Shorter and clearer. |
| `login` (verb) / `log in` (noun) | `sign in` (verb), `sign-in` (adjective) | Prefer `sign in` over `log in` for user sessions. |
| `setup` (verb) / `set up` (noun) | `set up` (verb), `setup` (noun/adjective) | Keep verb and noun forms distinct. |
| `plugin` versus `plug-in` | `plugin` (one word, noun/adjective) | Match modern developer convention consistently. |
| `filename`, `codebase`, `metadata` | One word | Standard technical compounds. |
| `command line` versus `command-line` | `command line` (noun), `command-line` (adjective) | Hyphenate only as a modifier before a noun. |
| `open source` (noun/adj) | `open source` (noun), `open-source` (adjective) | Apply strictly to source code and documentation, not arbitrary models or datasets. |
| `email`, `website`, `URL` | Lowercase `email`, `website`; uppercase `URL` | Never hyphenate `e-mail`. |
| `okay` | `OK` | Standard uppercase form. |
| `via` | `through`, `by using`, `over` | Clearer English preposition. |
| `desire`, `wish` | `want` | Direct conversational verb. |

## UI elements and interaction verbs

Focus on the user's goal first (`Refresh the page`) and name specific UI labels
only when needed to guide the user through a screen:

- **Format UI labels in bold:** Use `**Save**` in Markdown or `<b>Save</b>` in
  HTML—never wrap UI labels in quotation marks (`"Save"`) or semantic
  `<strong>` tags. Match the exact capitalization shown in the interface.
- **Use accurate interaction verbs:**

| Action target | Preferred verb | Avoid |
|---|---|---|
| Buttons, tabs, links, icons | `click` (desktop) or `select` (device-agnostic) | `click on`, `hit`, `press` (for buttons), `push` |
| Checkboxes, radio buttons, menu items | `select` / `clear` | `check` / `uncheck`, `tick` |
| Toggle switches | `turn on` / `turn off` | `enable` / `disable` (for physical UI toggles) |
| Text fields | `enter` (generic) or `type` (keyboard-specific) | `type in`, `key in`, `fill out` (a single field) |
| Keyboard keys | `press` (`Press Enter`) | `hit`, `click`, `strike` |
| Menus and navigation paths | `Go to **Settings > Security**` | `Navigate to the "Settings" menu and click on...` |
