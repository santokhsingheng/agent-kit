# agent-kit

Shared building blocks for agents built on the [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk). A new agent is a spec plus a toolset. Context layering, memory, guardrails, tracing, evals and offline tests come with the kit.

```bash
agent-kit new billing-assistant     # scaffold: agent.py, tools.py, tests, evals
pytest billing_assistant            # offline, no model calls
agent-kit eval billing_assistant.agent:build_agent --cases billing_assistant/evals/cases.jsonl
```

## Documentation

The full docs live in [`docs/`](docs/index.md): getting started, a guide per pattern, the example walkthrough, and CLI, eval-format, environment and API reference. Preview them locally:

```bash
.venv/bin/pip install -e ".[docs]"
.venv/bin/mkdocs serve        # http://127.0.0.1:8000
```

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # add ,otel for the OTLP exporter
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

For Bedrock or Vertex, skip the Anthropic sign-in and set the provider (see [Configuration](#configuration)).

## The pieces

| Module | Pattern | What you get |
|---|---|---|
| `config` | **Where it runs** | `AgentConfig` holds the provider, model, effort, turn and budget caps, read from `AGENT_KIT_*` env vars. You can switch between the Anthropic API, Bedrock, Vertex and Foundry without changing code. |
| `agent` | **What it is** | `AgentSpec` holds instructions, toolsets, built-in tools, subagents, output schema, memory and hooks. `Agent.run()` does one task; `Agent.session()` holds a multi-turn conversation. |
| `context` | **Context management** | `ContextBuilder` keeps static sections in the system prompt, so it stays cacheable, and sends dynamic sections such as dates, retrieved docs and memories with each user turn. `truncate()` trims large tool output. |
| `memory` | **Long-term memory** | `MemoryStore` protocol (file and in-memory stores included) with namespacing. It gives the agent `remember`, `recall` and `forget` tools and attaches relevant memories to each turn. |
| `tools` | **Custom tools** | `Toolset` wraps SDK `@tool` functions in an in-process MCP server and auto-allows them. `call_tool()` calls a tool directly in unit tests. |
| `hooks` | **Guardrails** | `block_sensitive_paths()` (on by default) denies reads of `~/.ssh`, `~/.aws/credentials`, `.env` and similar. `block_tools()` blocks named tools, and `merge_hooks()` combines hooks from several modules. |
| `observability` | **Tracing and logs** | OpenTelemetry spans per run and per tool call, using `gen_ai.*` semantic conventions, with tokens, cost and turns recorded. Prompt content is off by default. Includes JSON logs carrying `trace_id`. |
| `evals` | **Behaviour evals** | JSONL cases; graders `contains`, `matches`, `tool_called`, `field_equals`, `max_cost`, `max_turns`, `llm_judge`; multiple trials, pass rate by tag, Markdown and JSON reports, a CI gate. |
| `testing` | **Offline tests** | `ScriptedRunner` replays scripted model turns and runs your real hooks along the way. `FakeClient` does the same for sessions. |

## Building an agent

```python
from agent_kit import Agent, AgentSpec, ContextBuilder, Toolset, tool, json_result

@tool("lookup_account", "Look up an account's plan and SLA", {"account_id": str})
async def lookup_account(args):
    return json_result(await accounts.get(args["account_id"]))

spec = AgentSpec(
    name="ticket-triage",
    instructions=ContextBuilder()
        .add("Role", "You triage support tickets.")
        .add("Priority rules", "- p1: enterprise outage ..."),
    toolsets=[Toolset("triage", [lookup_account])],
    output_schema={"type": "object", "properties": {...}, "required": [...]},
)

result = await Agent(spec).run("ACME-001: login returns 503 for everyone")
result.structured_output   # {"category": "outage", "priority": "p1", ...}
result.tool_calls, result.cost_usd, result.usage, result.session_id
```

`examples/ticket_triage/` is a complete example with tools, structured output, tests and evals.

### Defaults are locked down

| Setting | Default | Loosen with |
|---|---|---|
| Built-in Claude Code tools | none (`tools=[]`) | `builtin_tools=["Read", "Grep", ...]` |
| Permissions | `dontAsk`: only pre-approved tools run | `allowed_builtin=[...]`, `permission_mode=...` |
| Filesystem settings and hooks from `cwd` | not loaded (`setting_sources=[]`) | `extra_options={"setting_sources": ["project"]}` |
| Credential-path guardrail | on | `guardrails=False` |
| Prompt and tool content in traces | off | `record_content_in_traces=True` |
| System prompt | yours alone | `use_claude_code_prompt=True` appends yours to Claude Code's prompt |

## Configuration

| Variable | Default | Notes |
|---|---|---|
| `AGENT_KIT_PROVIDER` | `anthropic` | `anthropic`, `bedrock`, `vertex`, `foundry` |
| `AGENT_KIT_MODEL` | `claude-opus-5-6` | The Bedrock prefix (`global.anthropic.`) is added automatically. An ID that already has a prefix is used as is. |
| `AGENT_KIT_EFFORT` | `medium` | `low`, `medium`, `high`, `xhigh`, `max`. Tune it per agent against your evals. |
| `AGENT_KIT_MAX_TURNS` / `AGENT_KIT_MAX_BUDGET_USD` | `30` / unset | Hard caps per run |
| `AGENT_KIT_AWS_REGION` / `AGENT_KIT_AWS_PROFILE` | | Bedrock. Use an approved read-only profile, e.g. `lc-bedrock-llm-eng`. |
| `AGENT_KIT_GCP_PROJECT_ID` / `AGENT_KIT_GCP_REGION` | / `global` | Vertex |
| `AGENT_KIT_CLI_TELEMETRY` | `false` | Also turns on the Claude Code CLI's own OTel export (`OTEL_*` variables) |

Claude Opus 5.6 requires 30-day data retention. Under zero data retention, set `AGENT_KIT_MODEL=claude-opus-5-5`.

## Observability

```python
from agent_kit import setup_tracing, configure_logging
setup_tracing("ticket-triage", exporter="otlp")   # OTEL_EXPORTER_OTLP_ENDPOINT etc.
configure_logging()
```

```
invoke_agent ticket-triage    gen_ai.request.model, gen_ai.usage.*, agent_kit.cost_usd, num_turns
 ├─ execute_tool mcp__triage__lookup_account     outcome: ok | error | not_executed (denied)
 └─ events: compaction, subagent_start, subagent_stop
```

## Testing and evals

Testing happens in two layers.

1. **Offline tests** (`pytest`) check the wiring: tool logic, options, guardrails, memory injection and control flow. They are fast, deterministic and free, so run them on every commit.

   ```python
   runner = ScriptedRunner([
       tool_use("mcp__triage__lookup_account", {"account_id": "ACME-001"}, id="t1"),
       tool_result("t1", '{"plan": "enterprise"}'),
       final("done", structured={"priority": "p1", ...}),
   ])
   result = await build_agent(runner=runner).run("...")
   assert result.called("lookup_account")
   ```

2. **Evals** (`agent-kit eval`) check behaviour against the real model. Each case is a billed run, so run them on prompt or model changes and nightly. Use `--trials 3` to catch flaky behaviour, and `--min-pass-rate 0.9` to fail CI below that rate.

   ```jsonl
   {"id": "outage-enterprise", "tags": ["outage"], "prompt": "...",
    "expect": {"tool_called": ["lookup_account"], "output": {"priority": "p1"}, "max_turns": 6}}
   ```

   Prefer the deterministic checks (`output`, `tool_called`, `contains`). Use `judge` (an LLM rubric) only for qualities code can't check.

Live smoke tests are marked `@pytest.mark.live` and run only with `AGENT_KIT_LIVE=1`.

## Data rules

Agents built on the kit must follow the same rules as any other code. Don't put customer data, PII or secrets into prompts, memory, eval cases or test fixtures; use synthetic data. Keep `record_content_in_traces` off wherever real data flows.
