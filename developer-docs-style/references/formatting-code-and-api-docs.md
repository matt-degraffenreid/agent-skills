# Formatting, headings, code samples, CLI, and API comments

This reference covers structural formatting, Markdown and HTML hygiene, code
presentation, example values, and API reference docstrings based on the public
[Google Developer Documentation Style Guide](https://developers.google.com/style/).

## Headings and document hierarchy

Headings double as the table of contents and screen-reader landmarks:

- **Use sentence case:** Capitalize only the first word, proper nouns, and
  acronyms (`Configure OAuth tokens`, not `Configure OAuth Tokens`).
- **Phrase by content type:** Start task-based headings with a bare infinitive
  verb (`Create a cluster`, not `Creating a cluster`). Use a non-`-ing` noun
  phrase for conceptual headings (`Authentication architecture`, not
  `Understanding authentication`). Standard noun gerunds with no better
  alternative (`Billing`, `Pricing`, `Logging`, `Troubleshooting`) are
  acceptable.
- **Mark optional sections at the start:** Prefix optional headings with
  `Optional:` (`Optional: Configure custom headers`), not a trailing `(optional)`.
- **Keep strict heading hierarchy:** Use exactly one `H1` (`#`) per page, never
  skip heading levels (`##` directly to `####`), never end headings with periods
  or colons, and spell out `and` instead of `&` (except proper names like `Q&A`).
- **Add intro text before subsections:** Avoid stacking `## Section` directly
  above `### Subsection` without a brief framing sentence between them.

## Lists, procedures, and tables

Match the container to the dimensionality of the information:

- **Choose list versus table:** Use numbered lists for ordered sequences or
  procedures, bulleted lists for unordered sets, description lists for
  term-definition pairs, and tables when each item has three or more attributes.
  Never use a single-column table or a multi-column layout table.
- **Introduce every list and table:** Place a complete introductory sentence
  before a list or table (ending with a colon when immediately preceding the
  list, or a period when another paragraph intervenes). Never introduce a
  procedure with a sentence fragment (`To deploy the app:` is incomplete; write
  `To deploy the app, follow these steps:`).
- **Avoid single-item lists:** Do not render a bulleted or numbered list with
  only one item. The sole exception is a single-step procedure introduced by a
  procedural lead-in sentence (or write it as a regular sentence).
- **Keep list items parallel:** Start all items in a list with the same
  grammatical form (for example, all imperative verbs in numbered steps, or all
  noun phrases in a feature list).
- **Punctuate lists consistently:** End items with periods if they are complete
  sentences or complete the lead-in sentence. Omit periods on short fragments
  unless mixed with complete sentences in the same list.
- **Keep table cells concise and avoid single-row tables:** Limit cells to 1–2
  short sentences, and avoid placing tables in the middle of a numbered
  procedure. Convert a single-row table into regular prose or a description list
  unless matching a uniform multi-page reference schema.

## Notices and callouts

Readers often skip boxed notices, so use them sparingly:

- **Pick the right severity:**
  - **Note:** Helpful but non-essential aside. Skipping it will not cause
    failure. Never put prerequisites or cross-references inside a note.
  - **Caution:** Advises extra verification before running a step that can cause
    unintended side effects.
  - **Warning:** Prevents irreversible data loss, financial impact, or security
    exposure.
- **Never stack consecutive notices:** Combine or fold information back into
  regular prose rather than stacking two notices in a row.

## Links, cross-references, and accessibility

Write links and formatting so keyboard and screen-reader users navigate without
guessing:

- **Use descriptive link text:** State the destination's topic (for example,
  `Read the [authentication guide](https://example.com/docs/auth)`). Never use
  vague labels (`click here`, `this page`, `learn more`, `read more`, `here`) or
  raw URLs as visible link text.
- **Follow accessibility essentials:** Provide concise, meaningful `alt` text on
  every informative image (use empty `alt=""` only for decorative images). Do not
  convey meaning solely through color, direction (`above`, `below`, `left`,
  `right`), or visual shape.
- **Use semantic HTML and clean Markdown:**
  - Use straight ASCII quotes (`'` and `"`) instead of curly/smart quotes.
  - Use `**bold**` for bold in Markdown (avoid `__bold__`).
  - Use `<b>` (or `**`) for visual bolding of UI elements and `<i>` for
    non-emphasis italics; reserve `<strong>` and `<em>` for genuine semantic
    importance or vocal emphasis.
  - Never use `<u>` (resembles a hyperlink) or repeated `<br>` tags for spacing.
  - Avoid exclamation marks, `and/or`, literal ellipses (`...`) in prose, and
    double spaces after periods. Use serial (Oxford) commas in series of three
    or more items.

## Code in text, sample code, and command-line syntax

Keep code elements visually distinct and copy-paste reliable:

- **Format code entities in code font:** Put symbols, filenames, paths, flags,
  HTTP methods, environment variables, JSON keys, and literal string values in
  backticks (`` ` ``) or `<code>`.
- **Never inflect code identifiers:** Do not attach plural `s`, possessive `'s`,
  or verb suffixes (`-ing`, `-ed`) directly onto backticked identifiers or turn
  commands into verbs. Write `` `Intent` objects `` (not `` `Intent`s ``),
  `` `POST` request `` (not `` `POST`ing ``), and `connect by using SSH` (not
  `ssh into`).
- **Tag every fenced code block:** Specify an explicit language identifier
  (`bash`, `python`, `json`, `yaml`, `text`) on opening fences so syntax
  highlighting and accessibility tools render accurately.
- **Write accurate, runnable sample code:**
  - Test every sample so it compiles and runs cleanly. Follow each language's
    standard style guide and indentation.
  - Explain **why** non-obvious steps exist in comments rather than narrating
    basic syntax.
  - Omit `...` ellipsis placeholders inside runnable code blocks (they cause
    syntax errors when copied). Show minimal complete examples instead.
  - Pair good examples with concise **anti-examples** (clearly labeled as
    incorrect) when demonstrating security boundaries or subtle pitfalls.
  - Ramp complexity progressively in tutorials—from minimal hello-world to
    production-ready error handling.
- **Make CLI blocks click-to-copy:** Keep commands runnable verbatim with clear
  placeholders. Omit BNF syntax characters (`[]`, `{}`, `|`, `...`) from
  click-to-copy command blocks (reserve BNF strictly for reference syntax
  summaries). Break lines past 80 characters with `\` and indent continuation
  lines by four spaces. Omit leading `$` prompts unless the block mixes command
  input and terminal output.

## Placeholders, example data, dates, and units

Use standardized, safe placeholder and example conventions:

- **Format placeholders clearly:** Use descriptive `UPPER_SNAKE_CASE` names
  (`PROJECT_ID`, `BUCKET_NAME`, `API_TOKEN`). Never prefix placeholders with
  `YOUR_` or `MY_`, never use meaningless metasyntactic names (`foo`, `bar`, <!-- doc-style: disable-line DOC08 -->
  `baz`, `qux`), and avoid `xxx` except where standard (such as HTTP `4xx`/`5xx`). <!-- doc-style: disable-line DOC08 -->
  In inline Markdown, format placeholders as *`PLACEHOLDER_NAME`*; in HTML, use
  `<var>PLACEHOLDER_NAME</var>` (with uppercase placeholder text). Always define
  placeholders immediately after the block (`Replace BUCKET_NAME with...`).
- **Use IANA / RFC-reserved example values:**
  - **Domains and emails (RFC 2606):** Use `example.com`, `example.org`,
    `example.net`, `.example`, `.test`, or `.invalid` (such as
    `alex@example.com` or `support@example.net`). Never use real personal emails
    or live company domains.
  - **IP addresses (RFC 5737 / RFC 3849):** Use `192.0.2.0/24`,
    `198.51.100.0/24`, `203.0.113.0/24`, or `2001:db8::/32`.
  - **Phone numbers:** Use fictional `555-0100` through `555-0199` numbers.
  - **Example names:** Use diverse, gender-neutral names (`Alex`, `Dana`, `Kai`,
    `Priya`, `Sasha`, `Yuri`) with single-letter surnames (`Dana A.`) when needed.
- **Format dates, times, and numbers unambiguously:** Use ISO 8601 (`2026-10-15`)
  or spelled-out month names (`October 15, 2026`)—never numeric `MM/DD/YY` or
  `DD/MM/YY`. Specify time zones (`UTC`). Spell out whole numbers zero through
  nine in prose; use digits for 10 and above, measurements, and code values.
  Insert a space between a number and its unit (`10 GB`, `250 ms`), except `%`
  (`99.9%`).

## API reference comments and docstrings

Write source doc comments for both summary indexes and full reference pages:

- **Classes, interfaces, and structs:** State the type's purpose in the first
  sentence with information not obvious from its name alone. Do not repeat the
  class name, do not write `This class...`, and never put a period before the
  end of the first sentence (for example, avoid abbreviations with periods that
  truncate generated short summaries). Include a concise 5–20 line usage snippet
  at the top of each type reference.
- **Methods and functions (third-person indicative present):** Open with a
  present-tense verb ending in `-s`:
  - Action and return: `Adds a record to the index and returns its ID.`
  - Non-boolean getter: `Gets the current retry budget.`
  - Boolean getter: `Checks whether the connection pool is drained.`
  - Mutator / void: `Sets...`, `Updates...`, `Deletes...`, `Registers...`,
    `Creates...`.
  - Callback: `Called by the runtime when...`.
- **Parameters:** Capitalize the first word and end with a period. Begin
  non-boolean parameters with `The` or `A` (`The maximum number of retries.`).
  For action booleans, describe both states (`If true, validates TLS
  certificates. If false, skips validation.`). For state booleans, use the
  pattern `True if <condition>; false otherwise.` without backticks or quotes
  around `true` or `false`. Document defaults with italic `*Default:*` (Markdown)
  or `<i>Default:</i>` (HTML) formatting.
- **Return values and exceptions:** Start non-boolean returns with `The` and
  boolean returns with `True if <condition>; false otherwise.`. Start exception
  clauses with `If` (when the doc generator adds `Throws`) or `Thrown when`.
- **Deprecations:** Put the replacement in the first sentence (`Deprecated. Use
  RetryPolicy instead.`), followed by version context and migration guidance.
