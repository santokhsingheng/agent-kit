# Your first agent

You'll build a small **release-notes** agent that reads merged changes from a tool and writes a summary. Along the way you'll use every layer of the kit.

## 1. Scaffold

```bash
agent-kit new release-notes
```

```text
release_notes/
├── __init__.py
├── agent.py               # spec + build_agent() factory
├── tools.py               # custom tools
├── test_release_notes.py  # offline tests (pass as generated)
├── evals/cases.jsonl      # behaviour evals
└── README.md
```

```bash
pytest release_notes   # 2 passed
```

## 2. Write a tool

Replace the placeholder `echo` tool in `tools.py`:

```python title="release_notes/tools.py"
from agent_kit import Toolset, error_result, json_result, tool

# Synthetic data. Swap in your real source.
_CHANGES = {
    "v1.4": [
        {"id": 101, "title": "Add CSV export to reports", "type": "feature"},
        {"id": 102, "title": "Fix timezone bug in schedules", "type": "fix"},
    ],
}


@tool("list_changes", "List merged changes for a release tag.", {"release": str})
async def list_changes(args):
    changes = _CHANGES.get(args.get("release", ""))
    if changes is None:
        return error_result(f"Unknown release {args.get('release')!r}.")
    return json_result(changes)


release_notes_tools = Toolset("release_notes", [list_changes])
```

!!! tip "Return errors, don't raise them"
    `error_result()` sends the failure back to Claude as a tool error it can read and recover from, for example by asking the user for a valid tag. An exception would end the turn instead.

## 3. Write the instructions

```python title="release_notes/agent.py"
from agent_kit import Agent, AgentConfig, AgentSpec, ContextBuilder

from .tools import release_notes_tools

context = (
    ContextBuilder()
    .add("Role", "You write customer-facing release notes from merged changes.")
    .add("Style", """
- Group changes under **New** and **Fixed**.
- One line per change, written for customers, not engineers.
- Always call list_changes; never invent changes.
""")
)

spec = AgentSpec(
    name="release-notes",
    instructions=context,
    toolsets=[release_notes_tools],
)


def build_agent(config: AgentConfig | None = None, **kwargs) -> Agent:
    return Agent(spec, config or AgentConfig.from_env(), **kwargs)
```

## 4. Test it offline

Offline tests check the *wiring*: that the tool works and the agent passes its result through. They replay a scripted model, so they're instant and free.

```python title="release_notes/test_release_notes.py"
import pytest

from agent_kit import AgentConfig, call_tool
from agent_kit.testing import ScriptedRunner, final, tool_result, tool_use

from release_notes.agent import build_agent
from release_notes.tools import list_changes

pytestmark = pytest.mark.asyncio


async def test_unknown_release_is_a_tool_error():
    out = await call_tool(list_changes, {"release": "v9"})
    assert out["is_error"]


async def test_agent_uses_the_tool():
    runner = ScriptedRunner([
        tool_use("mcp__release_notes__list_changes", {"release": "v1.4"}, id="t1"),
        tool_result("t1", "[...]"),
        final("**New**\n- Export reports to CSV"),
    ])
    result = await build_agent(AgentConfig(), runner=runner).run("Notes for v1.4")
    assert result.called("list_changes")
    assert "CSV" in result.text
```

## 5. Run it for real

```python
import asyncio
from release_notes.agent import build_agent

result = asyncio.run(build_agent().run("Write release notes for v1.4"))
print(result.text)
print(f"${result.cost_usd:.4f} · {result.num_turns} turns · tools: {result.tool_names}")
```

## 6. Evaluate it

Offline tests can't tell you whether the model writes *good* notes. Evals can. Edit `evals/cases.jsonl`:

```json title="release_notes/evals/cases.jsonl"
{"id": "v1.4", "prompt": "Write release notes for v1.4", "expect": {"tool_called": ["list_changes"], "contains": ["CSV", "timezone"], "max_turns": 4}}
{"id": "unknown", "prompt": "Write release notes for v9", "expect": {"not_contains": ["CSV"], "judge": "Says the release was not found and does not invent changes."}}
```

```bash
agent-kit eval release_notes.agent:build_agent --cases release_notes/evals/cases.jsonl --trials 3
```

Example output:

```text
release_notes [release-notes @ claude-opus-5-6]: 6/6 passed (100%), mean score 1.00, cost $0.0812, p50 6.2s
Report: eval-reports/release_notes-20261230-141502.md
```

!!! warning "Evals cost money"
    Each case is a billed model run, multiplied by `--trials`. Run evals when prompts, tools or models change, and on a nightly schedule, not on every commit.

## Next steps

- Add [memory](../guides/memory.md) so the agent remembers style preferences between runs.
- Return [structured output](../guides/building-agents.md#structured-output) instead of free text.
- Turn on [tracing](../guides/observability.md) before you deploy.
