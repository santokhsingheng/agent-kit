# Testing

Agent quality is checked in two layers. This page covers the first; [Evals](evals.md) covers the second.

| | Offline tests | Evals |
|---|---|---|
| Checks | Wiring: tools, options, hooks, control flow | Behaviour: does the model do the right thing? |
| Model | Scripted (`ScriptedRunner`) | Real |
| Speed and cost | Milliseconds, free | Seconds per case, billed |
| Run | Every commit | On prompt, tool or model changes, and nightly |

## `ScriptedRunner`

`ScriptedRunner` replaces `claude_agent_sdk.query`. It replays a script of SDK messages, and along the way it **fires your agent's real hooks**: `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure` and `Stop`. So guardrails, memory recall, context injection and tracing are all exercised, with no network and no credentials.

```python
from agent_kit.testing import ScriptedRunner, say, tool_use, tool_result, final

runner = ScriptedRunner([
    say("Let me look that up."),
    tool_use("mcp__triage__lookup_account", {"account_id": "ACME-001"}, id="t1"),
    tool_result("t1", '{"plan": "enterprise"}'),
    final("done", structured={"category": "outage", "priority": "p1", "summary": "..."}),
])

agent = build_agent(AgentConfig(), runner=runner)
result = await agent.run("ACME-001 login is down")

assert result.called("lookup_account")
assert result.structured_output["priority"] == "p1"
```

### Message builders

| Builder | Produces |
|---|---|
| `say(text)` | An assistant text message |
| `tool_use(name, input, id=)` | An assistant tool call |
| `tool_result(id, content, is_error=)` | The tool's result |
| `final(text, cost_usd=, turns=, usage=, structured=, is_error=)` | The run's closing `ResultMessage` |

### Scripts

| Pass | Behaviour |
|---|---|
| One script | Reused for every call. Handy for eval-suite tests. |
| Several scripts | Used in order, one per call. Running out raises `AssertionError`. |
| A callable `prompt -> messages` | Builds the script from the prompt. |

### What the runner records

`runner.calls` holds one `RunnerCall` per run:

```python
call = runner.calls[0]
call.prompt             # the prompt sent
call.options            # the full ClaudeAgentOptions the SDK would receive
call.injected_context   # what UserPromptSubmit hooks added (memories, dynamic sections)
call.denied             # {tool_use_id: reason} for calls a hook blocked
```

## Recipes

### Test a tool

```python
from agent_kit import call_tool

async def test_lookup_rejects_unknown_ids():
    out = await call_tool(lookup_account, {"account_id": "nope"})
    assert out["is_error"]
```

### Test the agent's configuration

```python
def test_options_are_locked_down():
    opts = build_agent(AgentConfig()).build_options()
    assert opts.tools == []
    assert opts.allowed_tools == ["mcp__triage__lookup_account"]
    assert opts.permission_mode == "dontAsk"
```

### Test a guardrail end to end

```python
async def test_reading_keys_is_blocked():
    runner = ScriptedRunner([
        tool_use("Read", {"file_path": "~/.ssh/id_ed25519"}, id="t1"),
        tool_result("t1", "SHOULD NOT APPEAR"),
        final("ok"),
    ])
    result = await Agent(replace(spec, builtin_tools=["Read"]), AgentConfig(), runner=runner).run("x")
    assert result.tool_calls[0].is_error
    assert "t1" in runner.calls[0].denied
```

The runner swaps a denied call's scripted result for the guardrail's reason, just as the real harness would.

### Test memory recall

```python
async def test_recall_reaches_the_turn():
    store = InMemoryMemoryStore()
    await store.save("unit", "The staging cluster is called blue-jay")
    runner = ScriptedRunner([final("ok")])
    await Agent(replace(spec, memory=store), AgentConfig(), runner=runner).run("which staging cluster?")
    assert "blue-jay" in runner.calls[0].injected_context
```

### Testing hooks

Call hooks directly with `run_hooks()`, and read results with `denial()` and `additional_context()`:

```python
from agent_kit.testing import run_hooks, denial

outs = await run_hooks(spec_hooks, "PreToolUse",
                       {"tool_name": "Bash", "tool_input": {"command": "cat ~/.netrc"}, "tool_use_id": "t"},
                       tool_name="Bash")
assert denial(outs)
```

### Test a multi-turn session

```python
from agent_kit.testing import FakeClient

async def test_conversation():
    runner = ScriptedRunner([final("one")], [final("two")])
    agent = Agent(spec, AgentConfig(), client_factory=FakeClient.factory(runner))
    async with agent.session() as chat:
        assert (await chat.send("first")).text == "one"
        assert (await chat.send("second")).text == "two"
```

### Test traces

Pass a tracer backed by an in-memory exporter:

```python
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

exporter = InMemorySpanExporter()
provider = TracerProvider()
provider.add_span_processor(SimpleSpanProcessor(exporter))

await Agent(spec, AgentConfig(), runner=runner, tracer=provider.get_tracer("test")).run("go")
names = [s.name for s in exporter.get_finished_spans()]
```

## Live smoke tests

Keep one or two real calls per agent, marked and skipped by default:

```python
@pytest.mark.live
@pytest.mark.skipif(os.environ.get("AGENT_KIT_LIVE") != "1", reason="set AGENT_KIT_LIVE=1")
async def test_live_smoke():
    result = await build_agent().run("How do I export reports to CSV?")
    assert result.structured_output["category"] == "how_to"
```

```bash
AGENT_KIT_LIVE=1 pytest -m live
```

## What not to test offline

A scripted model always does what the script says. Don't assert on prompt wording or on the model's choices in offline tests; those belong in [evals](evals.md).
