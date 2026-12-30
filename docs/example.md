# Example: ticket triage

[`examples/ticket_triage/`](https://github.com/santokhsingheng/agent-kit/tree/main/examples/ticket_triage) is a complete agent that classifies support tickets and sets their priority. It uses every layer of the kit, and it's the best template to copy from.

| File | Contents |
|---|---|
| [`agent.py`](https://github.com/santokhsingheng/agent-kit/blob/main/examples/ticket_triage/agent.py) | Context, spec, output schema, factories |
| [`tools.py`](https://github.com/santokhsingheng/agent-kit/blob/main/examples/ticket_triage/tools.py) | The `lookup_account` tool (synthetic data) |
| [`test_ticket_triage.py`](https://github.com/santokhsingheng/agent-kit/blob/main/examples/ticket_triage/test_ticket_triage.py) | Offline tests and one live smoke test |
| [`evals/cases.jsonl`](https://github.com/santokhsingheng/agent-kit/blob/main/examples/ticket_triage/evals/cases.jsonl) | Six behaviour evals |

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

```python
# examples/ticket_triage/agent.py (excerpt)
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["billing", "outage", "bug", "how_to", "other"]},
        "priority": {"type": "string", "enum": ["p1", "p2", "p3"]},
        "summary": {"type": "string"},
    },
    "required": ["category", "priority", "summary"],
    "additionalProperties": False,
}

context = (
    ContextBuilder()
    .add("Role", "You triage incoming support tickets for a SaaS product. ...")
    .add("Priority rules", """
- p1: service is down or data is at risk for an enterprise account.
- p2: a feature is broken with no workaround, or any outage on a non-enterprise plan.
- p3: questions, cosmetic issues, and requests.
When a ticket names an account ID, look it up before you set the priority.
""")
)

spec = AgentSpec(
    name="ticket-triage",
    instructions=context,
    toolsets=[triage_tools],
    output_schema=OUTPUT_SCHEMA,
)


def build_agent(config: AgentConfig | None = None, **kwargs) -> Agent:
    """Factory used by the app, the tests and `agent-kit eval`."""
    return Agent(spec, config or AgentConfig.from_env(max_turns=8), **kwargs)
```

## The tool

The tool returns `error_result` for unknown IDs, with a message telling the model what to do next.

```python
# examples/ticket_triage/tools.py (excerpt)
@tool(
    "lookup_account",
    "Look up a customer account's plan, SLA and open incident count by account ID.",
    {"account_id": str},
)
async def lookup_account(args):
    account = _ACCOUNTS.get(args.get("account_id", "").upper())
    if account is None:
        return error_result(f"No account {args.get('account_id')!r}. Ask the user for a valid ID.")
    return json_result(account)


triage_tools = Toolset("triage", [lookup_account])
```

## Offline tests

These cover the tool, the locked-down options, and the triage flow with a scripted model.

```python
# examples/ticket_triage/test_ticket_triage.py (excerpt)
async def test_options_are_locked_down():
    opts = build_agent(CONFIG).build_options()
    assert opts.tools == []  # no built-in Claude Code tools
    assert opts.allowed_tools == ["mcp__triage__lookup_account"]
    assert opts.permission_mode == "dontAsk"
    assert opts.setting_sources == []


async def test_triage_flow_with_scripted_model():
    runner = ScriptedRunner([
        tool_use("mcp__triage__lookup_account", {"account_id": "ACME-001"}, id="t1"),
        tool_result("t1", '{"plan": "enterprise"}'),
        final("done", structured={"category": "outage", "priority": "p1", "summary": "Login 503s"}),
    ])
    result = await build_agent(CONFIG, runner=runner).run("ACME-001 login is down")

    assert result.called("lookup_account")
    assert result.structured_output["priority"] == "p1"
```

```bash
pytest examples/ticket_triage
```

## Evals

Each case targets one rule:

| Case | Checks |
|---|---|
| `outage-enterprise`, `outage-starter` | The same symptom gets a different priority depending on the plan, and the account is looked up. |
| `billing-double-charge` | Billing issues are categorised correctly. |
| `how-to-export` | The agent doesn't call a tool it doesn't need. |
| `bug-no-workaround` | A broken feature with no workaround is `p2`. |
| `summary-quality` | An LLM judge checks the one thing code can't: that the summary flags a data exposure. |

```json
{"id": "outage-enterprise", "tags": ["outage", "lookup"], "prompt": "Account ACME-001: our whole team gets 503 errors on login since 9am. Nobody can work.", "expect": {"tool_called": ["lookup_account"], "output": {"category": "outage", "priority": "p1"}, "max_turns": 6}}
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
