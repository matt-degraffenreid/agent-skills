# Contract-Driven Verification — Schemas, Patterns & CLI Reference

Concrete JSON contract schemas, Before/After anti-green-fake patterns (`CDC01`–`CDC06`), contract-test cadence guidelines, and CLI invocation details grounded in *Contract Test* (Fowler, 2011), *Consumer-Driven Contracts* (Robinson, 2006), *Tolerant Reader* (Fowler, 2011), and *Mocks Aren't Stubs* (Fowler, 2007).

---

## 1. Canonical JSON Contract & Test-Double Schemas

`check_contracts.py verify-parity` enforces a strict asymmetry between **provider schemas** and **consumer contracts**:
- **Provider schemas** are strict when verifying test doubles (`CDC01`): undocumented fields are rejected unless `"additionalProperties": true` is declared explicitly.
- **Consumer contracts** are tolerant (`CDC03`): `"additionalProperties"` defaults to `true`, `"additionalProperties": false` is forbidden, and every consumer contract is probed with an injected additive field (`"__tolerant_reader_probe__": "extra"`).
- **Strict JSON typing:** Booleans (`true`/`false`) are never accepted as `integer` or `number` (nor equated with `1`/`0` in `enum` checks).

### Provider Schema (`contracts/provider.json`)

```json
{
  "type": "object",
  "required": ["order_id", "amount_cents", "status"],
  "properties": {
    "order_id": {"type": "string"},
    "amount_cents": {"type": "integer"},
    "discount_rate": {"type": "number"},
    "settled": {"type": "boolean"},
    "status": {"type": "string", "enum": ["pending", "paid", "refunded"]},
    "contact_email": {"type": "string"},
    "line_items": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["sku", "qty"],
        "properties": {
          "sku": {"type": "string"},
          "qty": {"type": "integer"}
        },
        "additionalProperties": false
      }
    }
  },
  "additionalProperties": false
}
```

### Consumer Contract (`contracts/consumers/invoicing.json`)

Declare **only** the minimal obligations required by that consumer ("just enough validation"). Omit `additionalProperties` or leave it `true` so additive provider fields never break the reader:

```json
{
  "consumer": "invoicing-service",
  "required": ["order_id", "amount_cents", "status"],
  "properties": {
    "order_id": {"type": "string"},
    "amount_cents": {"type": "integer"},
    "status": {"type": "string", "enum": ["pending", "paid"]}
  }
}
```

### Test-Double Fixture (`contracts/doubles/paid_order_double.json`)

Use the `{"name": "...", "payload": {...}}` envelope (or a bare JSON object payload, which uses the filename stem as the double identifier):

```json
{
  "name": "paid-order-fixture",
  "payload": {
    "order_id": "ord-1001",
    "amount_cents": 4200,
    "status": "paid",
    "settled": true,
    "contact_email": "billing@example.com"
  }
}
```

---

## 2. Before / After Patterns (`CDC01`–`CDC06`)

### `CDC01` — Test-Double Drift from Provider Schema

**Before (Red — double invents `currency_code` and passes boolean `true` for integer `amount_cents`):**
```json
{
  "name": "drifted-order",
  "payload": {
    "order_id": "ord-1001",
    "amount_cents": true,
    "status": "paid",
    "currency_code": "USD"
  }
}
```

**After (Green — matches verified provider schema types and keys):**
```json
{
  "name": "verified-order",
  "payload": {
    "order_id": "ord-1001",
    "amount_cents": 4200,
    "status": "paid"
  }
}
```

### `CDC02` — Provider Breaking Change Against Consumer Obligations

**Before (Red — provider renames `amount_cents` to `total_cents` or narrows `status` enum to `["pending"]`):**
- Consumer `invoicing-service` breaks because `amount_cents` is absent and `"paid"` was removed from `status`.

**After (Green — additive Parallel Change):**
- Keep `amount_cents` required alongside additive `total_cents`, keep `"paid"` in `status.enum`, migrate all consumers, and remove `amount_cents` only after zero active consumer contracts require it.

### `CDC03` — Intolerant Reader vs. Tolerant Reader

**Before (Red — rejects additive provider fields in JSON schema, tests, or consumer parsers):**
```python
# Closed schema config, exact key equality/inequality, or extra-key set-diff guards break on additive fields.
schema = {"type": "object", "additionalProperties": False}
if set(payload.keys()) != EXPECTED_KEYS:
    raise ValueError("unexpected keys")
extra = set(payload.keys()) - ALLOWED_KEYS
if extra:
    raise ValueError(f"unknown keys: {extra}")
```

**After (Green — Postel's Law: validate required subset only and ignore unknown keys):**
```python
def parse_order(payload: dict[str, object]) -> tuple[str, str]:
    missing = REQUIRED_KEYS - set(payload.keys())
    if missing:
        raise ValueError(f"missing required keys: {missing}")
    return str(payload["order_id"]), str(payload["status"])

assert REQUIRED_KEYS <= set(payload.keys())
assert REQUIRED_KEYS.issubset(payload.keys())
```

### `CDC04` — Self-Serving Unowned I/O Mock ("Green Fake")

**Before (Red — patches third-party/stdlib transport modules like `requests`, `http.client`, `socket`, or assigns `MagicMock()` to a boundary):**
```python
from unittest.mock import MagicMock, patch

@patch("requests.post")
def test_charge_order(mock_post):
    mock_post.return_value = MagicMock(status_code=200)
    gateway = MagicMock()
    ...
```

**After (Green — constructor-injected stateful fake behind an owned port):**
```python
class FakeBillingGateway:
    CONTRACT_SCHEMA = "contracts/provider.json"

    def __init__(self) -> None:
        self.charges: list[dict[str, object]] = []

    def charge(self, order_id: str, amount_cents: int) -> dict[str, object]:
        record = {"order_id": order_id, "amount_cents": amount_cents, "status": "paid"}
        self.charges.append(record)
        return record
```

### `CDC05` — Mockist Interaction-Only Test vs. Classical State Verification

**Before (Red — only checks call choreography; proves zero state correctness):**
```python
def test_submit_order_calls_gateway():
    service.submit("ord-1001", 4200)
    gateway_mock.charge.assert_called_once_with("ord-1001", 4200)
```

**After (Green — Classical state assertion on return value and fake state):**
```python
def test_submit_order_records_paid_state():
    fake_gateway = FakeBillingGateway()
    service = CheckoutService(gateway=fake_gateway)
    receipt = service.submit("ord-1001", 4200)
    assert receipt["status"] == "paid"
    assert len(fake_gateway.charges) == 1
```

### `CDC06` — Unbound External Test Double vs. Local Utility Exemption

**Before (Warning / Error under `--strict` — external double lacks contract link; applies to `Fake*`, `_Fake*`, `*Fake`, `Stub*`, `_Stub*`, and `*Stub`):**
```python
class _FakePaymentClient:
    def charge(self, order_id: str) -> dict[str, object]:
        return {"order_id": order_id, "status": "paid"}
```

**After (Green — bound via `CONTRACT_SCHEMA` / `contract_ref` / docstring, while local helpers stay exempt):**
```python
class CatalogClientStub:
    CONTRACT_SCHEMA = "contracts/provider.json"

    def fetch(self, order_id: str) -> dict[str, object]:
        return {"order_id": order_id, "amount_cents": 4200, "status": "paid"}

class ClockFake:  # Local deterministic utility — exempt from CDC06
    def __init__(self, now_ms: int = 0) -> None:
        self.now_ms = now_ms
```

---

## 3. Contract Test Cadence & Failure Handling

- **Inner loop (every change):** Run fast unit tests against contract-bound stateful doubles plus `audit-tests --diff-only --strict` across both test directories and consumer parser/reader modules.
- **Provider rhythm (CI / scheduled):** Run `verify-parity` whenever a provider schema updates or on a daily cadence against upstream provider schemas.
- **When parity fails:** Treat it as drift discovery—either synchronize your doubles and adapter code to the new contract or coordinate with the provider owner to restore compatibility before release.

---

## 4. CLI Reference (`scripts/check_contracts.py`)

| Subcommand | Required Flags | Optional Flags | Rules Checked |
|---|---|---|---|
| `verify-parity` | `--provider <schema.json>` + at least one of `--consumers` / `--doubles` | `--strict`, `--json` | `CDC01`, `CDC02`, `CDC03` |
| `audit-tests` | `<path>` (Python file or dir) | `--diff-only`, `--base-ref <ref>`, `--changed-files <csv>`, `--strict`, `--json` | `CDC03`, `CDC04`, `CDC05`, `CDC06` |

### Exit Codes
- `0` — All checks passed (`error_count == 0`, and `warning_count == 0` under `--strict`).
- `1` — One or more `ERROR` findings (or `WARNING` findings promoted by `--strict`).
- `2` — Fail-closed usage/input error: missing required target (e.g., both `--consumers` and `--doubles` omitted), invalid JSON/schema, missing file, Python syntax error, or `--diff-only` invoked outside a git repository without `--changed-files`. When `--json` is present, exit-2 errors emit structured JSON to `stdout`.
