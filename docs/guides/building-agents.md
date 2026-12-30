# Building agents

An agent is an [`AgentSpec`](../reference/api/agent.md) (what it is) run by an [`Agent`](../reference/api/agent.md) with an [`AgentConfig`](configuration.md) (where it runs).

```python
from agent_kit import Agent, AgentSpec

spec = AgentSpec(
    name="ticket-triage",
    instructions=context,            # str or ContextBuilder
    toolsets=[triage_tools],
    output_schema=TRIAGE_SCHEMA,
)
agent = Agent(spec)
result = await agent.run("ACME-001: login returns 503 for everyone")
```

## The spec

| Field | Default | Purpose |
|---|---|---|
| `name` | required | Identifies the agent in traces, eval reports and the default memory namespace. |
| `instructions` | required | A string, or a [`ContextBuilder`](context.md) with static and dynamic sections. |
| `description` | `""` | A one-line summary for humans and registries. |
| `toolsets` | `[]` | Custom [tools](tools.md). Every tool in a toolset is pre-approved. |
| `builtin_tools` | `[]` | Claude Code tools the agent may use, such as `Read`, `Grep`, `Bash` or `WebFetch`. |
| `allowed_builtin` | `[]` | Which of `builtin_tools` run without a permission check. |
| `output_schema` | `None` | A JSON Schema; the run returns [structured output](#structured-output). |
| `memory` | `None` | A [`MemoryStore`](memory.md). Adds memory tools and per-turn recall. |
| `memory_namespace` | the name | Separates one agent's (or one user's) memories from another's. |
| `auto_recall` | `5` | Memories attached to each turn; `0` turns automatic recall off. |
| `subagents` | `{}` | SDK `AgentDefinition`s the agent can delegate to. |
| `hooks` | `[]` | Extra [hook maps](guardrails.md#writing-your-own-hooks). |
| `use_claude_code_prompt` | `False` | Append your instructions to Claude Code's system prompt instead of replacing it. Useful for coding agents. |
| `permission_mode` | `"dontAsk"` | Only pre-approved tools run. |
| `guardrails` | `True` | The [credential-path guardrail](guardrails.md#credential-path-guardrail). |
| `cwd` | `None` | Working directory for built-in file tools. |
| `record_content_in_traces` | `False` | Put prompts and tool content in spans. Keep it off where real data flows. |
| `extra_options` | `{}` | Any other `ClaudeAgentOptions` field, set as is. |

## Running

### One task

```python
result = await agent.run("Triage this ticket: ...")
```

Each `run()` is independent: a fresh session with its own trace. To continue an earlier run, pass its session ID:

```python
follow_up = await agent.run("Now draft a reply.", resume=result.session_id)
```

### A conversation

`session()` keeps one connection open across turns, so context carries over:

```python
async with agent.session() as chat:
    first = await chat.send("Summarise ticket 4411.")
    second = await chat.send("What should the priority be?")
    print(len(chat.history))   # 2
```

Each `send()` gets its own trace span. `chat.interrupt()` stops the turn in progress.

### Reading the result

```python
result.text               # final text
result.structured_output  # parsed JSON when output_schema is set
result.tool_calls         # [ToolCall(id, name, input, output, is_error)]
result.called("lookup_account")   # by short or full name
result.cost_usd, result.num_turns, result.duration_ms
result.input_tokens, result.output_tokens   # input includes cache reads and writes
result.session_id, result.is_error, result.errors
```

## Structured output

Give a JSON Schema and the run returns validated data in `result.structured_output`:

```python
TRIAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["billing", "outage", "bug", "how_to", "other"]},
        "priority": {"type": "string", "enum": ["p1", "p2", "p3"]},
        "summary": {"type": "string"},
    },
    "required": ["category", "priority", "summary"],
    "additionalProperties": False,
}

spec = AgentSpec(name="ticket-triage", instructions=..., output_schema=TRIAGE_SCHEMA)
result = await Agent(spec).run("...")
result.structured_output["priority"]    # "p1"
```

Prefer structured output whenever another program consumes the result. It also makes evals deterministic: grade fields with `field_equals` instead of matching text.

## Built-in Claude Code tools

Agents start with no built-in tools. Enable the ones a task needs, and pre-approve only the safe ones:

```python
AgentSpec(
    name="repo-explainer",
    instructions="You explain how this codebase works.",
    builtin_tools=["Read", "Grep", "Glob"],
    allowed_builtin=["Read", "Grep", "Glob"],
    cwd="/path/to/repo",
    use_claude_code_prompt=True,
)
```

Under `dontAsk`, a tool listed in `builtin_tools` but missing from `allowed_builtin` is denied when called. That's the right default for headless agents with nobody to approve a call.

## Subagents

`subagents` passes SDK `AgentDefinition`s through, so the agent can delegate focused work to them:

```python
from claude_agent_sdk import AgentDefinition

AgentSpec(
    name="researcher",
    instructions="...",
    subagents={
        "summariser": AgentDefinition(
            description="Summarises a long document.",
            prompt="Summarise the document in five bullets.",
            tools=[],
        ),
    },
)
```

!!! warning "Not yet verified"
    Delegation goes through one of the harness's built-in tools, which must also be in `builtin_tools` and `allowed_builtin`. Check the tool name against the [Agent SDK subagents docs](https://code.claude.com/docs/en/agent-sdk) for your SDK version before you rely on subagents.

## Escape hatch

Anything agent-kit doesn't model is still available. `extra_options` sets `ClaudeAgentOptions` fields directly, and `build_options()` shows exactly what the SDK will receive:

```python
spec = AgentSpec(..., extra_options={"include_partial_messages": True})
options = Agent(spec).build_options()
```
