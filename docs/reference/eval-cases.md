# Eval case format

Eval cases are stored as **JSONL**: one JSON object per line. Blank lines and lines starting with `//` are ignored.

```json
{"id": "outage-enterprise", "tags": ["outage"], "prompt": "...", "expect": {"tool_called": ["lookup_account"], "output": {"priority": "p1"}}, "metadata": {"source": "synthetic"}}
```

## Case fields

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string | no (defaults to `case-<line>`) | A unique, readable ID shown in reports. |
| `prompt` | string | **yes** | The task sent to `agent.run()`. |
| `tags` | string[] | no | Groups cases for `--tag` filtering and per-tag pass rates. |
| `expect` | object | no | Expectations, each turned into a grader (below). |
| `metadata` | object | no | Free-form data, available to custom graders as `case.metadata`. |

## `expect` keys

Each case also gets a `no_error` grader automatically.

| Key | Type | Grader | Passes when |
|---|---|---|---|
| `contains` | string or string[] | `contains` | Every string appears in the final text (case-insensitive) |
| `not_contains` | string or string[] | `not_contains` | No string appears |
| `regex` | string | `matches` | The pattern matches the text (case-insensitive, dot matches newlines) |
| `tool_called` | string or string[] | `tool_called` | Every tool was called (short or full name) |
| `tool_not_called` | string or string[] | `tool_not_called` | No listed tool was called |
| `output` | object | `field_equals` | Each key equals the structured-output value. Dotted keys (`"customer.tier"`) reach nested fields. |
| `max_cost_usd` | number | `max_cost` | Run cost is at or under the limit |
| `max_turns` | integer | `max_turns` | Turn count is at or under the limit |
| `judge` | string | `llm_judge` | A judge model says the response meets this rubric |

## Scoring

- A grader scores 1.0 when it passes and 0.0 when it fails. The exception is `field_equals`, which gives partial credit: the fraction of fields that match.
- A case's score is the mean of its grader scores. A case **passes** only when every grader passes.
- A report's pass rate counts every case × trial.

## Example file

```json
// Ticket triage: one behaviour per case
{"id": "outage-enterprise", "tags": ["outage"], "prompt": "Account ACME-001: our whole team gets 503 errors on login.", "expect": {"tool_called": ["lookup_account"], "output": {"category": "outage", "priority": "p1"}, "max_turns": 6}}
{"id": "how-to-export", "tags": ["how_to"], "prompt": "How do I export my reports to CSV?", "expect": {"output": {"category": "how_to", "priority": "p3"}, "tool_not_called": "lookup_account"}}
{"id": "summary-quality", "tags": ["judge"], "prompt": "Account ACME-001: invoices page shows another company's invoices!", "expect": {"output": {"priority": "p1"}, "judge": "The summary flags a cross-customer data exposure."}}
```

!!! danger "Synthetic data only"
    Never put customer data, PII or production records in eval cases. Write synthetic cases with the same *shape* as real traffic.
