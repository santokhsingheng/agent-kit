# Context management

What reaches the model's context window, and in what order, drives quality, cost and latency. `ContextBuilder` encodes two rules.

## Rule 1: stable first, volatile last

Prompt caching matches the **prefix** of a request. Any change to the system prompt, even a timestamp, invalidates the cache for everything after it. So:

- **Static sections** (role, rules, domain knowledge) go in the system prompt and never change between runs.
- **Dynamic sections** (today's date, the user's account, retrieved documents, memories) are computed per turn and delivered **with the user message** through a `UserPromptSubmit` hook.

```mermaid
flowchart LR
    subgraph cached["Cached prefix: identical every run"]
        A["# Role"] --> B["# Rules"] --> C["# Domain knowledge"]
    end
    subgraph turn["Per turn"]
        D["current_date section"] --> E["relevant_memories section"] --> F["User message"]
    end
    cached --> turn
```

```python
from datetime import date
from agent_kit import ContextBuilder

async def today(prompt: str) -> str:
    return date.today().isoformat()

async def account_facts(prompt: str) -> str | None:
    account_id = extract_account_id(prompt)
    return format_account(await accounts.get(account_id)) if account_id else None

context = (
    ContextBuilder()
    .add("Role", "You triage support tickets for a SaaS product.")
    .add("Priority rules", PRIORITY_RULES)          # static
    .add_dynamic("Current date", today)             # per turn
    .add_dynamic("Account facts", account_facts)    # per turn; None adds nothing
)
```

Static sections render as Markdown headings. Dynamic sections render as XML-style tags, so the model can tell injected context from what the user typed:

```text
<current_date>
2026-12-30
</current_date>
```

## Rule 2: budget large tool output

One oversized tool result can crowd everything else out of the window. Two tools help:

### Large tool output

For tools that can return a lot, such as search results or file contents, set `maxResultSizeChars` in the tool's annotations. Larger results are saved to a file and Claude sees a preview it can read further on demand:

```python
from claude_agent_sdk import ToolAnnotations

@tool("fetch_log", "Fetch a job's log.", {"job_id": str},
      annotations=ToolAnnotations(readOnlyHint=True, maxResultSizeChars=40_000))
```

### `truncate()`

For text your tool builds itself, `truncate()` keeps the head and tail and marks the cut so the model knows something is missing:

```python
from agent_kit import truncate

return text_result(truncate(log_text, max_chars=20_000))
```

```text
...first 10,000 chars...

[... output truncated: 83412 chars omitted ...]

...last 10,000 chars...
```

## Long conversations

The Claude Code harness compacts long conversations automatically by summarising earlier turns. agent-kit records each compaction as a `compaction` event on the run's trace span (see [Observability](observability.md)), so you can see when it happens and tune instructions or tools if it happens often.

## Checklist

- [x] Nothing time- or user-specific in static sections
- [x] Dynamic sections return `None` when they have nothing to add
- [x] Tools return only the fields the model needs
- [x] Large-output tools set `maxResultSizeChars` or use `truncate()`
- [x] Instructions say what to do, briefly; long reference material is fetched with a tool when needed
