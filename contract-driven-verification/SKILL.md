---
name: contract-driven-verification
description: >-
  Portable testing and integration guidelines plus a deterministic verifier for
  eradicating self-serving test mocks ("Green Fakes") using Contract Tests,
  Consumer-Driven Contracts, Tolerant Readers (Postel's Law), and Classical
  state-based verification. Use when testing external service integrations,
  evolving provider/consumer API schemas, authoring or auditing test doubles,
  or reviewing test suites for mock coupling. Do not use for end-to-end load
  benchmarking or UI visual regression testing.
---

# Contract-Driven Verification

Eliminate **"Green Fakes"**—unit tests that stay green against invented mocks while real service contracts drift—by pairing four foundational integration disciplines (*Contract Test*, *Consumer-Driven Contracts*, *Tolerant Reader*, and *Mocks Aren't Stubs*) with a deterministic verification harness.

Read [references/contract-schema-and-patterns.md](references/contract-schema-and-patterns.md) for JSON contract schemas and Before/After patterns, and run [scripts/check_contracts.py](scripts/check_contracts.py) to enforce parity and test-suite invariants.

## 1. Core Verification Principles

### Classical State Verification Over Mockist Interaction Coupling
- **Prefer stateful fakes over interaction mocks (`CDC04`, `CDC05`):** Mockist tests assert *how* a unit calls collaborators (`assert_called_once`), coupling tests to internal implementation details while proving nothing about observable state. Assert return values, persisted state, or contract outputs instead.
- **Never mock what you do not own (`CDC04`):** Patching unowned external HTTP/RPC/socket/SDK modules (`requests`, `httpx`, `urllib`, `http.client`, `socket`, `grpc`, `boto3`, vendor SDKs) or assigning `MagicMock()` to external boundaries invents unverified behavior. Wrap external dependencies behind an owned narrow port and inject a stateful fake.

### Contract Tests for Test Doubles
- **Keep fast doubles honest (`CDC01`, `CDC06`):** Fast unit suites should run against local stateful fakes or stubs so builds stay deterministic and decoupled from slow networks. Bind every external-boundary test double to a verified provider schema (`CONTRACT_SCHEMA` or `contract_ref`) and verify payload parity on provider cadence.
- **Strict provider schemas (`CDC01`):** Provider schemas remain closed by default (`additionalProperties: false` or omitted) when checking doubles, preventing test doubles from inventing undocumented keys or using wrong primitive types (including boolean-vs-integer drift).
- **Exempt local deterministic utilities (`CDC06`):** Pure in-memory helpers such as `FakeClock`, `_FakeClock`, `ClockFake`, `StubRng`, or `SeededRngStub` do not represent external service contracts and stay exempt from schema-binding checks, whereas external-boundary doubles (`Fake*`, `_Fake*`, `*Fake`, `Stub*`, `_Stub*`, `*Stub`) require an explicit contract binding.

### Consumer-Driven Contracts ("Just Enough Validation")
- **Publish minimal consumer obligations (`CDC02`):** Each consumer declares only the fields, types, and enum values it actually depends on. Providers verify all active consumer contracts before removing, renaming, narrowing, or making required fields optional.
- **Evolve via additive changes:** When a breaking provider change is unavoidable, use Parallel Change (expand with the new field, migrate consumers, then contract) rather than breaking live consumer contracts.

### Tolerant Reader (Postel's Law)
- **Be conservative in what you send, liberal in what you accept (`CDC03`):** Consumers must extract only the fields they need and ignore unknown additive fields. Never bind consumer validation to closed schemas (`additionalProperties: false`, `extra="forbid"`, exact key equality/inequality `set(payload.keys()) == / != {...}`, or extra-key rejection guards like `set(payload.keys()) - ALLOWED_KEYS`). Required-field checks (`REQUIRED_KEYS - set(payload.keys())`, `REQUIRED_KEYS <= set(payload.keys())`, or `REQUIRED_KEYS.issubset(payload.keys())`) remain safe.
- **Schema asymmetry:** Provider schemas stay strict when auditing test doubles (`CDC01`), while consumer contracts default to `additionalProperties: true` and must pass a live additive-field probe (`CDC03`).

## 2. Verification Workflow

1. **Maintain explicit contract artifacts:** Store the provider schema, per-consumer minimal obligation schemas, and double fixture payloads as versioned JSON files.
2. **Enforce parity deterministically (`W1-Contract`):**
   ```bash
   python3 -B scripts/check_contracts.py verify-parity \
     --provider contracts/provider.json \
     --consumers contracts/consumers/ \
     --doubles contracts/doubles/ \
     --strict --json
   ```
3. **Audit test suites and consumer readers (`W5-AgentHarness` / `W1-Contract`):** Run `audit-tests` across **both** test directories (`CDC03`–`CDC06`) **and** consumer parser/reader modules when verifying `CDC03` Tolerant Reader compliance:
   ```bash
   python3 -B scripts/check_contracts.py audit-tests tests/ --diff-only --strict --json
   python3 -B scripts/check_contracts.py audit-tests src/consumers/ --diff-only --strict --json
   ```
4. **Respond to contract breaks constructively:** A parity failure signals either a stale test double to regenerate or an uncoordinated provider breaking change requiring cross-team alignment before merge.

## 3. Scoped Sub-Agent Boundary (Conceptual)

When delegating contract reviews to a specialist sub-agent, restrict it to a read-only **Contract Compatibility Critic** persona:
- **Scope & tools:** Read provider diffs, immutable consumer contracts, and parity/AST reports only.
- **Hard boundary:** Never grant write permission to weaken or delete existing consumer contracts to make a breaking provider change pass.

## 4. Rule-to-Enforcement Ledger

| Rule | Wall | Enforcer | Verified-Red? |
|---|---|---|---|
| `CDC01` Test-double drift from provider schema (missing/extra/type/enum) | `W1-Contract` | [scripts/check_contracts.py](scripts/check_contracts.py) | YES |
| `CDC02` Provider breaking change against consumer obligations | `W1-Contract` | [scripts/check_contracts.py](scripts/check_contracts.py) | YES |
| `CDC03` Intolerant Reader (`additionalProperties: false`, `extra="forbid"`, exact keys) | `W1-Contract` | [scripts/check_contracts.py](scripts/check_contracts.py) | YES |
| `CDC04` Self-serving unowned I/O mock (`patch`/`monkeypatch`/`MagicMock`) | `W5-AgentHarness` | [scripts/check_contracts.py](scripts/check_contracts.py) | YES |
| `CDC05` Mockist interaction-only test (zero state/value/exception assertion) | `W5-AgentHarness` | [scripts/check_contracts.py](scripts/check_contracts.py) | YES |
| `CDC06` Unbound external test double missing contract reference | `W1-Contract` | [scripts/check_contracts.py](scripts/check_contracts.py) | YES |
| Contract test cadence & cross-team break resolution | `W1-Contract` | Prose (Section 1–2) | — |
| Narrow owned port design & stateful fake realism | `W5-AgentHarness` | Prose (Section 1) | — |
