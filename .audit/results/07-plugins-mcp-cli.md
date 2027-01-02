# Batch Evaluation Results: `07-plugins-mcp-cli`

- **Batch Name:** `07-plugins-mcp-cli`
- **Category:** `plugins-mcp-cli`
- **Total Projects Evaluated:** `18`
- **Verdict Breakdown:** `ADOPT: 4 | ABSORB: 5 | REJECT: 9`
- **Date (UTC):** `2026-12-31T21:30:00Z`

## Batch Summary Table

| Project | GitHub | Category | Verdict | Confidence | 1-line Rationale |
|---|---|---|---|---|---|
| MCP Servers | `modelcontextprotocol/servers` | `plugins-mcp-cli` | `ABSORB` | `High` | Absorb `src/filesystem/` TOCTOU FD-pinning, roots-scoping, and Windows ADS/device path-validation hardening into our security/scope gates; skip TS reference servers. |
| Context7 | `upstash/context7` | `plugins-mcp-cli` | `REJECT` | `High` | TypeScript SaaS docs-lookup MCP for third-party libraries; irrelevant to a zero-dependency stdlib Python + Markdown skill catalog. |
| chrome-devtools-mcp | `ChromeDevTools/chrome-devtools-mcp` | `plugins-mcp-cli` | `REJECT` | `High` | TypeScript/Node live Chrome DevTools debugging MCP; unrelated to our static Markdown + stdlib Python repo with no browser runtime. |
| aider | `Aider-AI/aider` | `plugins-mcp-cli` | `ABSORB` | `High` | Absorb `aider/repomap.py` tree-sitter tag graph + personalized PageRank + binary-search token-budget map fitting for `codebase-recon` and harness context budgeting. |
| Playwright MCP | `microsoft/playwright-mcp` | `plugins-mcp-cli` | `REJECT` | `High` | TypeScript/Node browser automation MCP; unrelated to our non-browser repo, and upstream itself recommends CLI+Skills over MCP for coding agents. |
| continue | `continuedev/continue` | `plugins-mcp-cli` | `REJECT` | `High` | Explicitly unmaintained and read-only multi-editor IDE extension suite in TypeScript; fails both maintenance and scope criteria. |
| github-mcp-server | `github/github-mcp-server` | `plugins-mcp-cli` | `ABSORB` | `High` | Absorb `pkg/ifc` Information Flow Control labels, `pkg/lockdown` contributor gating, and `pkg/tooldiscovery` weighted tool search into our security and tool-authoring skills. |
| MCP Python SDK | `modelcontextprotocol/python-sdk` | `plugins-mcp-cli` | `ADOPT` | `High` | MIT Python 3.11+ official MCP SDK with native `agentskills.io` Skills extension; adopt strictly as an optional standalone MCP bridge over our 27 stdlib gates and 47 skills. |
| MCP TypeScript SDK | `modelcontextprotocol/typescript-sdk` | `plugins-mcp-cli` | `REJECT` | `High` | Node/TS MCP SDK in the wrong language ecosystem for our zero-JS/TS Python 3.11+ repo and redundant with `modelcontextprotocol/python-sdk`. |
| MCP Inspector | `modelcontextprotocol/inspector` | `plugins-mcp-cli` | `ADOPT` | `Medium` | Standalone `npx --cli` deterministic protocol tester (Apache-2.0/MIT) for black-box CI/dev verification of an optional MCP bridge with zero repo runtime dependencies. |
| MCP Registry | `modelcontextprotocol/registry` | `plugins-mcp-cli` | `REJECT` | `High` | Go + PostgreSQL hosted MCP discovery server; out of scope for a portable skill/plugin repo that already ships multi-harness marketplace manifests. |
| Agent Governance Toolkit | `microsoft/agent-governance-toolkit` | `plugins-mcp-cli` | `ADOPT` | `High` | MIT multi-harness governance suite shipping native `hooks.json` plugins (Claude Code, Codex, Copilot, [redacted-ide]), YAML policy engine, and `agent-sandbox` closing §5 hook/sandbox gaps. |
| mcp-context-forge | `IBM/mcp-context-forge` | `plugins-mcp-cli` | `ABSORB` | `High` | Gateway suite is too heavy to adopt, but absorb its priority-banded MCP pre/post hook lifecycle and <1ms CPU vs. async-LLM guardrail tiers into `coding-agent-harness-engineering`. |
| cocoindex-code | `cocoindex-io/cocoindex-code` | `plugins-mcp-cli` | `ADOPT` | `High` | Apache-2.0 standalone embedded AST semantic code-search CLI + stdio MCP (`ccc mcp`) with `hooks.json`/`.mcp.json`/Claude/Grok/Gemini packaging closing §5 multi-language AST search gaps. |
| agent-vault | `Infisical/agent-vault` | `plugins-mcp-cli` | `ABSORB` | `High` | Standalone OSS binary is explicitly deprecated for new setups (ruling out ADOPT), but absorb its MITM host+path credential broker and default-deny SSRF/metadata `netguard` design. |
| puppeteer-real-browser-mcp | `withLinda/puppeteer-real-browser-mcp-server` | `plugins-mcp-cli` | `REJECT` | `High` | Small (27 stars) TypeScript anti-detection Chrome scraping MCP; unrelated web-scraping domain with no relevance to our repo gaps. |
| Better-OpenCodeMCP | `ajhcs/Better-OpenCodeMCP` | `plugins-mcp-cli` | `REJECT` | `High` | Disallowed `MIT License (Non-Commercial)` license plus vendor-specific TypeScript OpenCode CLI wrapper whose concurrency patterns we already cover. |
| agentlog | `RyanAlberts/agentlog` | `plugins-mcp-cli` | `REJECT` | `High` | 1-star naive full-prompt JSONL script requiring `anthropic`/`google-generativeai` SDKs; superseded by `mosan-core` and `architecture-decision-records-and-fitness`. |

---

## Detailed Per-Project Evaluations

### 1. MCP Servers (`modelcontextprotocol/servers`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Cross-platform filesystem containment and TOCTOU-resistant path validation from the reference filesystem server: (1) rejecting Windows NTFS Alternate Data Streams (`file.txt:stream`), reserved DOS/Win32 device names (`CON`, `NUL`, `COM1-9`, superscript variants), and trailing-dot/space path-aliasing tricks; (2) pinning opened directory descriptors (`pinned-directory.ts`) to defeat symlink/rename TOCTOU races during containment checks; (3) explicit read-only vs. writable directory partitioning (`read-only-directories.ts`), client-scoped dynamic `roots` (`roots-utils.ts`), and guarded deletion (`confirm-delete.ts`).
- **Where to Look:** `src/filesystem/path-validation.ts`, `src/filesystem/pinned-directory.ts`, `src/filesystem/roots-utils.ts`, `src/filesystem/read-only-directories.ts`, `src/filesystem/allowed-directories.ts`, `src/filesystem/confirm-delete.ts` (`https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem`).
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/scripts/check_agent_security.py` and `agentic-security-boundaries/references/agentic-security-and-threat-models.md` (hardening file/path sink validation beyond naive `os.path.realpath`), plus `orchestrator-working-memory-budget/scripts/check_orchestration_budget.py` (extending POSIX `write_scopes` validation with read-only mount separation and cross-platform path-aliasing edge cases).
- **License / Clean-Room Note:** `LICENSE` states dual **Apache-2.0 / MIT** transition (`NOASSERTION` in GitHub API because of transition preamble; CC-BY-4.0 for non-spec docs). Permissive and Apache-2.0-compatible; reimplement concepts in pure Python 3.11+ stdlib without introducing Node/TS code.

### 2. Context7 (`upstash/context7`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** TypeScript MCP server backed by Context7's hosted library-docs index (MIT); irrelevant to `agent-skills`, which uses pure Python 3.11+ stdlib and Markdown with zero third-party library dependencies (`.audit/repo-profile.md` §2, §5).

### 3. chrome-devtools-mcp (`ChromeDevTools/chrome-devtools-mcp`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** TypeScript/Node Puppeteer + Chrome DevTools MCP server (BSD-3-Clause) for live browser tracing and DOM/console debugging; outside the scope of a static Markdown + stdlib Python skill and gate catalog with no browser runtime (`.audit/repo-profile.md` §1–2, §5).

### 4. aider (`Aider-AI/aider`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Token-budgeted multi-language repository map construction in `RepoMap`: extracting definitions and references per file via tree-sitter queries (`get_tags_raw`) with SQLite/disk caching keyed by mtime/version, building a weighted symbol-reference `MultiDiGraph` ranked by personalized PageRank biased toward active/chat files (`get_ranked_tags`), and binary-searching the ranked tag list to fit an exact token budget (`get_ranked_tags_map`) rendered as compact elided AST context slices.
- **Where to Look:** `aider/repomap.py` (`RepoMap.get_tags_raw` L279, `RepoMap.get_ranked_tags` L365, `nx.MultiDiGraph` L470, `nx.pagerank` L525, `RepoMap.get_ranked_tags_map` L576; `https://github.com/Aider-AI/aider/blob/main/aider/repomap.py`).
- **Target Module/Layer in Our Repo:** `codebase-recon/SKILL.md` and `codebase-recon/references/recon-checklists.md` (codifying PageRank-ranked symbol maps and token-budgeted context slicing to close `.audit/repo-profile.md` §5 context-budget and multi-language symbol reconnaissance gaps), plus `coding-agent-harness-engineering/references/harness-taxonomy-and-examples.md` (feedforward repo-map affordance pattern).
- **License / Clean-Room Note:** Verified SPDX `Apache-2.0` (identical to `agent-skills`). Monolithic CLI itself is NOT adopted due to heavy runtime dependencies (`tree-sitter`, `grep-ast`, `networkx`, `diskcache`, `litellm`); absorb the ranking and token-budget fitting algorithm into prose specs and optional stdlib/Python AST tooling.

### 5. Playwright MCP (`microsoft/playwright-mcp`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** TypeScript/Node live-browser automation MCP (Apache-2.0) targeting web UI interaction via Playwright accessibility trees; unrelated to our non-browser Markdown/stdlib-Python repo (`.audit/repo-profile.md` §1–2), and its own README advises CLI+Skills over MCP for coding agents to avoid context bloat.

### 6. continue (`continuedev/continue`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Explicitly unmaintained and read-only (`README.md`: "no longer actively maintained and is read-only for all users") complex multi-editor IDE extension suite in TypeScript; fails maintenance and `.audit/repo-profile.md` §5 anti-bloat criteria.

### 7. github-mcp-server (`github/github-mcp-server`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Three concrete MCP security and tool-surface patterns directly addressing agentic threat modeling and tool-schema context bloat: (1) **Information Flow Control (IFC) output labeling** (`SecurityLabel{Integrity: trusted|untrusted, Confidentiality: public|private}`) annotating tool outputs so an egress engine can deterministically block Lethal Trifecta exfiltration; (2) **Lockdown mode** (`RepoAccessCache`) restricting untrusted external contributor content on public repos by verifying push-access membership and `trustedBotLogins`; (3) **Weighted dynamic tool discovery** (`SearchTools` scoring substring, exact-token, description, prefix, and parameter matches capped at `DefaultMaxSearchResults = 3`) plus `agent-plugin/plugin.json` (`agent-plugins.org/schemas/1.0.0`) reference packaging.
- **Where to Look:** `pkg/ifc/ifc.go`, `pkg/lockdown/lockdown.go`, `pkg/tooldiscovery/search.go`, `docs/policies-and-governance.md`, `agent-plugin/plugin.json` (`https://github.com/github/github-mcp-server`).
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/SKILL.md`, `agentic-security-boundaries/references/agentic-security-and-threat-models.md`, and `agentic-security-boundaries/scripts/check_agent_security.py` (adding IFC `Integrity`/`Confidentiality` taint labels and lockdown-mode checks to Lethal Trifecta rules), plus `agent-authoring/SKILL.md` (dynamic tool-discovery scoring over flat giant tool catalogs).
- **License / Clean-Room Note:** Verified SPDX `MIT` (Apache-2.0-compatible); clean-room transfer of Go architectural patterns into Markdown specs and pure-stdlib Python validators.

### 8. MCP Python SDK (`modelcontextprotocol/python-sdk`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Optional standalone Python MCP bridge server (invoked out-of-band via `uvx --with "mcp[skills]"` or an isolated optional `mcp-bridge/` package) wrapping our 27 stdlib CLI gates as typed MCP tools over stdio/Streamable HTTP and serving our 47 `SKILL.md` directories natively as `skill://` resources via the SDK's built-in `Skills` extension.
- **License & Stack Compatibility:** Verified SPDX `MIT` (Apache-2.0-compatible); requires Python `>=3.11`, matching `.audit/repo-profile.md` §2. Pulls runtime deps (`pydantic`, `anyio`, `httpx2`, `starlette`, `uvicorn`, plus `pyyaml` for `[skills]`), so it MUST remain strictly isolated outside the zero-dep core scripts and `scripts/validate_skills.py`.
- **What It Replaces or Adds in Our Repo:** Directly closes `.audit/repo-profile.md` §5's **"No Unified Tool/MCP Bridge"** gap: exposes all 27 deterministic static gates (`audit_harness.py`, `check_agent_security.py`, `check_sdd_spec.py`, etc.) through one standard MCP interface AND serves `agentskills.io`-compliant `SKILL.md` + `references/` files (`skill://<name>/...`) with built-in frontmatter/symlink validation and in-memory test client support.
- **Adoption Risk:** (1) Risk of contaminating our zero-dep stdlib core if imported directly by any gate or `scripts/*.py`—mitigate by keeping the bridge strictly optional/external and subprocess-invoking (or wrapping) stdlib gates; (2) `src/mcp/extensions/skills/` is explicitly marked **provisional/Beta** in v2.x (`docs/advanced/skills.md`) and may undergo minor breaking API changes.
- **Evidence Checked:** `pyproject.toml`, `README.md`, `docs/advanced/skills.md`, `src/mcp/extensions/skills/` (`_frontmatter.py`, `_verification.py`, `catalog.py`, `server.py`) at `https://github.com/modelcontextprotocol/python-sdk` (pushed `2026-12-23`, 25,352 stars).

### 9. MCP TypeScript SDK (`modelcontextprotocol/typescript-sdk`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Node.js/Bun/Deno TypeScript SDK (Apache-2.0/MIT transition) in the wrong language ecosystem—`agent-skills` has zero JS/TS or `package.json` (`.audit/repo-profile.md` §2)—and redundant with `modelcontextprotocol/python-sdk` for wrapping our Python 3.11+ stdlib gates.

### 10. MCP Inspector (`modelcontextprotocol/inspector`)
- **Verdict:** `ADOPT`
- **Confidence:** `Medium`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone external CLI (`npx @modelcontextprotocol/inspector --cli <server-cmd> --method tools/list|tools/call|resources/list`) and optional `mcpdo` daemon CLI for black-box developer testing and optional CI smoke checks against our MCP bridge server.
- **License & Stack Compatibility:** `LICENSE` states dual **Apache-2.0 / MIT** transition (`NOASSERTION` via GitHub API due to transition header); Apache-2.0-compatible as a standalone external dev/CI CLI. Runs via Node.js (`^22.23.4 || ^24.22.1 || >=26.12.1`) via `npx`, adding zero dependencies to our Python stdlib core.
- **What It Replaces or Adds in Our Repo:** Adds deterministic black-box MCP wire-protocol conformance testing (catching stdio framing, stdout pollution, JSON-RPC schema, and `tools/call` argument-parsing bugs that in-memory Python unit tests miss) once we ship an MCP bridge over the 27 gates (`.audit/repo-profile.md` §5).
- **Adoption Risk:** (1) Conditional value—only useful once an MCP bridge exists in `agent-skills`; (2) requires Node >=22 in any CI job running it (current `.github/workflows/ci.yml` is Python-only); (3) headless Linux without libsecret falls back to unencrypted `~/.mcp-inspector/secrets.json` (documented in `README.md`), so CI must avoid passing secrets or run in-memory/ephemeral mode.
- **Evidence Checked:** `LICENSE`, `README.md`, `clients/cli/README.md`, `clients/mcpdo/README.md` at `https://github.com/modelcontextprotocol/inspector` (pushed `2026-12-31`, 11,609 stars).

### 11. MCP Registry (`modelcontextprotocol/registry`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Hosted Go + PostgreSQL + `ko`/Docker server registry service (Apache-2.0/MIT transition, v0.1 freeze); `agent-skills` distributes portable Agent Plugins/skill bundles across existing marketplaces (`.audit/repo-profile.md` §1–2) and has no need to run a registry backend (publishing an optional MCP bridge later only needs a static `server.json`).

### 12. Agent Governance Toolkit (`microsoft/agent-governance-toolkit`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone companion host-hook plugins, CLI installers, and optional runtime policy/sandbox toolkit: native hook plugins for **Claude Code** (`agent-governance-claude-code`: `SessionStart`, `UserPromptSubmit`, `PreToolUse` + MCP `agt_policy_status`/`agt_policy_check_text`), **[redacted-ide] CLI** (`agent-governance-[redacted-ide]-cli`: `[redacted-ide]-extension.json`, `hooks/hooks.json`, `/agt:status`, `/agt:check`), **Codex CLI** (`agent-governance-codex-cli`), **Copilot CLI**, and **OpenCode**, backed by YAML policy rules (`policy-engine` / `agent-control-spec`) and Python `agent-governance-python/agent-sandbox/`.
- **License & Stack Compatibility:** Verified SPDX `MIT` at root `LICENSE` AND verified `MIT` in `policy-engine/LICENSE.acs` (100% Apache-2.0-compatible). Installs externally via plugin marketplaces (`/plugin marketplace add microsoft/agent-governance-toolkit`), `npm` (for JS hook installers), or `pip install agent-governance-toolkit` (Python 3.11+), adding zero runtime dependencies to `agent-skills`'s pure-stdlib Python core.
- **What It Replaces or Adds in Our Repo:** Directly closes TWO top gaps in `.audit/repo-profile.md` §5—**No Host Hooks** (provides production `hooks.json` fail-closed `PreToolUse`/`UserPromptSubmit` guards matching every harness we target: Claude Code, Codex, Copilot, [redacted-ide]) and **No Execution Sandbox** (`agent-sandbox` + deterministic YAML policy enforcement covering OWASP Agentic Top 10, moving `agentic-security-boundaries` from static checks to runtime enforcement).
- **Adoption Risk:** (1) Large, rapidly evolving polyglot monorepo undergoing v4→v5 migration onto upstream `agent-control-spec`/`agent-hooks` (`agent_os` deprecated per `README.md` and `BREAKING_CHANGES.md`); (2) host-hook plugins are Node.js (`.mjs`) while `agent-sandbox`/`agentmesh` are Python, requiring separate install paths; (3) `agent-governance-claude-code/README.md` notes experimental parity with Copilot CLI rather than guaranteed full parity.
- **Evidence Checked:** `LICENSE`, `policy-engine/LICENSE.acs`, `README.md`, `agent-governance-claude-code/README.md`, `agent-governance-claude-code/hooks/` (`hooks.json`, `pre-tool-use.mjs`, `session-start.mjs`, `user-prompt-submit.mjs`), `agent-governance-[redacted-ide]-cli/README.md`, `agent-governance-codex-cli/`, `agent-governance-python/agent-sandbox/` at `https://github.com/microsoft/agent-governance-toolkit` (pushed `2026-12-29`, 6,884 stars).

### 13. mcp-context-forge (`IBM/mcp-context-forge`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Priority-banded, two-tier MCP/agent guardrail middleware architecture from its `cpex` plugin framework: (1) explicit pre/post lifecycle hook taxonomy (`prompt_pre_fetch`/`post_fetch`, `tool_pre_invoke`/`post_invoke`, `resource_pre_fetch`/`post_fetch`, `agent_pre_invoke`/`post_invoke`); (2) latency-tiered separation between **Self-Contained deterministic CPU plugins** (<1ms: PII filter, argument normalizer, deny filter, encoded-exfil detection, output-length guard, code-safety linter) and **External Service LLM/HTTP plugins** (10–100ms); (3) declarative priority bands (`1-50` critical security, `51-100` validation, `101-200` transforms, `201+` observability) with `sequential` (fail-closed) vs. `transform` (audit-only) modes, `parallel_execution_within_band`, and per-plugin timeouts.
- **Where to Look:** `plugins/README.md`, `plugins/config.yaml`, `plugins/plugin_parity_config.yaml`, `plugins/code_safety_linter/`, `plugins/argument_normalizer/`, `plugins/circuit_breaker/` (`https://github.com/IBM/mcp-context-forge/tree/main/plugins`).
- **Target Module/Layer in Our Repo:** `coding-agent-harness-engineering/SKILL.md`, `coding-agent-harness-engineering/references/harness-taxonomy-and-examples.md`, and `coding-agent-harness-engineering/scripts/audit_harness.py` (refining our 2×2 Computational/Inferential × Feedforward/Feedback model with concrete priority bands, fail-closed vs. audit modes, and MCP pre/post hook points), plus any future `hooks.json`/MCP gate runner.
- **License / Clean-Room Note:** Verified SPDX `Apache-2.0` (identical to `agent-skills`). The full FastAPI/Redis/Kubernetes gateway server is NOT adopted (bloated enterprise control plane per `.audit/repo-profile.md` §5); absorb only the hook lifecycle and priority-band configuration design.

### 14. cocoindex-code (`cocoindex-io/cocoindex-code`)
- **Verdict:** `ADOPT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Integration Surface:** Standalone external CLI (`uv tool install 'cocoindex-code[full]'` or `pipx install`), stdio MCP server (`ccc mcp` exposing `search` with `refresh_index=true`), and drop-in multi-harness plugin bundle (`skills/ccc/`, `hooks/hooks.json`, `.mcp.json`, `.claude-plugin/marketplace.json`, `gemini-extension.json`, `server.json`).
- **License & Stack Compatibility:** Verified SPDX `Apache-2.0` (identical to `agent-skills`); Python `>=3.11` with embedded Rust `cocoindex` + `sqlite-vec` engine. Installed externally via `uv tool` / `pipx`, keeping `agent-skills`'s core 27 stdlib Python scripts 100% dependency-free.
- **What It Replaces or Adds in Our Repo:** Directly closes `.audit/repo-profile.md` §5's **multi-language AST/symbol tooling** gap by giving coding agents fast incremental tree-sitter/AST-chunked semantic code search across Python, TS, Go, Rust, etc., without re-reading entire files. Additionally, its `hooks/hooks.json` (`SessionStart` + `PostToolUse` on `Edit|Write|MultiEdit|search_replace` with `$CLAUDE_PROJECT_DIR` / `$GROK_WORKSPACE_ROOT` fallback) and `plugins/` skill-only vs. full-plugin split offer a concrete packaging reference for `scripts/generate_plugins.py` and `scripts/build_gemini_extension.py`.
- **Adoption Risk:** (1) Classifier is `Development Status :: 3 - Alpha` (`pyproject.toml`); (2) `[full]` local-embedding install downloads ~1 GB (`torch` + `sentence-transformers`), whereas the slim install requires an external embedding API key via LiteLLM; (3) runs a local background indexer daemon (`src/cocoindex_code/daemon.py`) that writes `.cocoindex_code/` index artifacts (needs `.gitignore` hygiene).
- **Evidence Checked:** `LICENSE`, `pyproject.toml`, `README.md`, `hooks/hooks.json`, `.mcp.json`, `src/cocoindex_code/` (`chunking.py`, `indexer.py`, `daemon.py`, `server.py`, `query.py`) at `https://github.com/cocoindex-io/cocoindex-code` (pushed `2026-12-23`, 3,030 stars).

### 15. agent-vault (`Infisical/agent-vault`)
- **Verdict:** `ABSORB`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Pattern / Mechanism:** Out-of-process zero-secret agent execution architecture via an `HTTPS_PROXY` MITM credential broker: (1) agent sandboxes never hold raw API keys or PATs—instead, the proxy matches outbound requests by `host + path` (`Service.MatcherPattern()`, e.g., `slack.com/api/*`) and injects auth headers/substitutions only on the wire out (`internal/broker/broker.go`, `internal/mitm/`); (2) default-deny SSRF/egress guard (`internal/netguard/netguard.go`) that blocks RFC-1918, loopback, link-local, IPv6 ULA, and CGN by default (`AllowPrivateFromEnv` defaults `false`), unconditionally blocks cloud metadata endpoints, and supports `unmatched_host_policy=deny` (HTTP 403) for strict egress allowlisting; (3) container network/loopback isolation (`internal/isolation/`).
- **Where to Look:** `README.md`, `internal/broker/broker.go`, `internal/netguard/netguard.go`, `internal/mitm/` (`proxy.go`, `connect.go`, `forward.go`), `internal/isolation/` (`docker.go`, `network.go`, `gateway.go`) (`https://github.com/Infisical/agent-vault`).
- **Target Module/Layer in Our Repo:** `agentic-security-boundaries/SKILL.md`, `agentic-security-boundaries/references/agentic-security-and-threat-models.md`, and `agentic-security-boundaries/scripts/check_agent_security.py` (documenting and statically auditing secret-less `HTTPS_PROXY` credential injection, `unmatched_host_policy=deny` egress firewalls, and unconditional cloud-metadata SSRF blocking), plus `coding-agent-harness-engineering/SKILL.md` (sandbox boundary patterns).
- **License / Clean-Room Note:** Root `LICENSE` is **MIT Expat** outside `ee/`, and live inspection confirmed **no `ee/` directory exists** in the repo. Rated `ABSORB` rather than `ADOPT` because `README.md` explicitly deprecates this standalone OSS binary: *"It is no longer recommended for new setups. If you are starting fresh, use Infisical Agent Vault instead"* (which moves credential brokering into the hosted/platform Infisical product).

### 16. puppeteer-real-browser-mcp (`withLinda/puppeteer-real-browser-mcp-server`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 1 (Fast Triage)`
- **Reason:** Small (27 stars) TypeScript anti-detection Chrome scraper (`rebrowser-puppeteer-core`, MIT) for single-session web automation and bot-evasion; unrelated to `agent-skills`'s static Markdown + stdlib Python catalog and `.audit/repo-profile.md` §5 gaps.

### 17. Better-OpenCodeMCP (`ajhcs/Better-OpenCodeMCP`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** Uses a non-OSI **`MIT License (Non-Commercial)`** (`LICENSE`: *"for non-commercial purposes only"*, violating `.audit/repo-profile.md` §4 Apache-2.0 compatibility) and is a tiny (9 stars) vendor-specific TypeScript wrapper for OpenCode CLI whose async pooling/crash-recovery ideas are already covered by `durable-agent-execution` and `orchestrator-working-memory-budget`.

### 18. agentlog (`RyanAlberts/agentlog`)
- **Verdict:** `REJECT`
- **Confidence:** `High`
- **Pass Reached:** `Pass 2 (Deep Check)`
- **Reason:** 1-star single-file Python prototype (`agentlog.py`, MIT) requiring third-party `anthropic`/`google-generativeai` SDKs (violating `.audit/repo-profile.md` §2 zero-dep stdlib core) and performing unindexed full-file prompt dumps of `decisions.jsonl`; its append-only decision-log and reflection goals are already superseded by `mosan-core` (append-only SiLA ledgers, redacted lesson recall) and `architecture-decision-records-and-fitness` (`check_adr_fitness.py`).
