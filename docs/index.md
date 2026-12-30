# agent-kit

**Shared building blocks for agents built on the Claude Agent SDK.** You write the instructions and the tools. Context, memory, guardrails, tracing, evals and tests are already in place.

[Get started](getting-started/index.md) · [Guides](guides/index.md) · [Example](example.md) · [Reference](reference/index.md)

---

## Why agent-kit

Every new agent ends up solving the same problems: which provider and model it runs on, what goes into the context window, what it remembers, what it may touch, how you see what it did, and how you know it still works after a prompt change. agent-kit solves them once, in one tested library, so a new agent starts from working defaults.

| Pattern | What you get |
|---|---|
| [**Configuration**](guides/configuration.md) | One config object for the provider, model, effort and caps. Switch between the Anthropic API, Amazon Bedrock, Vertex AI and Foundry with an environment variable. |
| [**Context management**](guides/context.md) | The system prompt stays static so prompt caching works. Per-turn material (dates, retrieved documents, memories) travels with the user message. |
| [**Memory**](guides/memory.md) | A pluggable, namespaced store with `remember`, `recall` and `forget` tools and automatic recall on each turn. |
| [**Guardrails**](guides/guardrails.md) | Locked down by default: no built-in tools, only pre-approved tools run, repo settings aren't loaded, and credential paths are blocked. |
| [**Observability**](guides/observability.md) | OpenTelemetry spans for every run and tool call, with tokens, cost and turns recorded in the GenAI semantic conventions. |
| [**Testing**](guides/testing.md) and [**evals**](guides/evals.md) | Offline tests replay scripted model turns through your real hooks. Evals measure real behaviour with pass rates, trials and a CI gate. |

## Thirty seconds to a new agent

**1. Scaffold**

```bash
agent-kit new billing-assistant
pytest billing_assistant          # offline, passes as generated
```

**2. Define**

```python
# billing_assistant/agent.py
from agent_kit import Agent, AgentSpec, ContextBuilder, Toolset, tool, json_result

@tool("lookup_invoice", "Fetch an invoice by ID", {"invoice_id": str})
async def lookup_invoice(args):
    return json_result(await invoices.get(args["invoice_id"]))

spec = AgentSpec(
    name="billing-assistant",
    instructions=ContextBuilder()
        .add("Role", "You answer billing questions for support staff.")
        .add("Rules", "- Always look up the invoice before answering."),
    toolsets=[Toolset("billing", [lookup_invoice])],
)
```

**3. Run**

```python
result = await Agent(spec).run("Why was invoice INV-1042 charged twice?")
print(result.text, result.cost_usd, result.tool_names)
```

**4. Evaluate**

```bash
agent-kit eval billing_assistant.agent:build_agent \
  --cases billing_assistant/evals/cases.jsonl --trials 3 --min-pass-rate 0.9
```

## How it fits together

```mermaid
flowchart LR
    subgraph you["Your agent"]
        spec["AgentSpec<br/>instructions · tools · schema"]
    end
    subgraph kit["agent-kit"]
        cfg["AgentConfig<br/>provider · model · caps"]
        ctx["ContextBuilder"]
        mem["MemoryStore"]
        hooks["Guardrail hooks"]
        trace["RunTracer"]
    end
    subgraph sdk["Claude Agent SDK"]
        cli["Claude Code harness"]
    end
    spec --> agent(["Agent"])
    cfg --> agent
    ctx --> agent
    mem --> agent
    hooks --> agent
    trace --> agent
    agent -- ClaudeAgentOptions --> cli
    cli -- messages --> result(["AgentResult"])
    result --> evals["Evals & tests"]
```

`Agent` turns a spec and a config into `ClaudeAgentOptions` and drives the SDK. It hands every run back as an `AgentResult`, which is what tests, evals and traces read.

> **Built on the Claude Agent SDK**
>
> agent-kit wraps [`claude-agent-sdk`](https://code.claude.com/docs/en/agent-sdk), which runs the Claude Code harness as a library. You still have the SDK underneath: pass any `ClaudeAgentOptions` field through `AgentSpec.extra_options`.
