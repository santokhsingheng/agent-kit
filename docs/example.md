# Example: ticket triage

`examples/ticket_triage/` is a complete agent that classifies support tickets and sets their priority. It uses every layer of the kit, and it's the best template to copy from.

```text
examples/ticket_triage/
├── agent.py               # context, spec, output schema, factories
├── tools.py               # lookup_account tool (synthetic data)
├── test_ticket_triage.py  # offline tests + one live smoke test
└── evals/cases.jsonl      # six behaviour evals
```

## What it does

```mermaid
sequenceDiagram
    participant U as Caller
    participant A as ticket-triage
    participant T as lookup_account
    U->>A: "Account ACME-001: login returns 503 for everyone"
    A->>T: lookup_account(ACME-001)
    T-->>A: {plan: enterprise, sla_hours: 4}
    A-->>U: {category: outage, priority: p1, summary: "..."}
```

The priority rules depend on the customer's plan, so the agent has to look the account up before deciding. That makes it a good test of tool use, structured output and instruction-following together.

## The agent

The context has two static sections, so the system prompt is identical on every run and caches well. The output schema constrains the answer to known categories and priorities.

```python title="examples/ticket_triage/agent.py"
--8<-- "examples/ticket_triage/agent.py"
```

## The tool

The tool returns `error_result` for unknown IDs, with a message telling the model what to do next.

```python title="examples/ticket_triage/tools.py"
--8<-- "examples/ticket_triage/tools.py"
```

## Offline tests

These cover the tool, the locked-down options, and the triage flow with a scripted model.

```python title="examples/ticket_triage/test_ticket_triage.py"
--8<-- "examples/ticket_triage/test_ticket_triage.py"
```

```bash
pytest examples/ticket_triage
```

## Evals

Each case targets one rule. The `outage-*` pair checks that the same symptom gets a different priority depending on the plan. `how-to-export` checks that the agent doesn't call a tool it doesn't need. `summary-quality` uses an LLM judge for the one thing code can't check.

```json title="examples/ticket_triage/evals/cases.jsonl"
--8<-- "examples/ticket_triage/evals/cases.jsonl"
```

```bash
agent-kit eval examples.ticket_triage:build_agent \
  --cases examples/ticket_triage/evals/cases.jsonl --trials 3
```

## Make it yours

1. `agent-kit new <name>` for a fresh package, or copy this directory.
2. Replace the synthetic `_ACCOUNTS` lookup with a call to your real service.
3. Rewrite the **Role** and **Priority rules** sections for your domain.
4. Change `OUTPUT_SCHEMA` to the fields your downstream system needs.
5. Write ten or more eval cases from real ticket *shapes* (with synthetic data), then tune the instructions until they pass across three trials.
