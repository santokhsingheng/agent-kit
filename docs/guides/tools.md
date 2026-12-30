# Tools

Custom tools are Python async functions that run **in your process**. agent-kit uses the SDK's `@tool` decorator and in-process MCP servers, adding a `Toolset` that handles naming and pre-approval.

## Defining a tool

```python
from agent_kit import Toolset, tool, json_result, error_result, text_result

@tool(
    "lookup_account",                                     # name Claude sees
    "Look up a customer account's plan, SLA and open incident count by account ID.",
    {"account_id": str},                                  # input schema
)
async def lookup_account(args):
    account = await accounts.get(args["account_id"])
    if account is None:
        return error_result(f"No account {args['account_id']!r}. Ask for a valid ID.")
    return json_result(account)

triage_tools = Toolset("triage", [lookup_account])
```

The input schema can be:

- a dict of names to types: `{"account_id": str, "limit": int}`
- a `TypedDict` class, with `Annotated[str, "description"]` for field descriptions
- a full JSON Schema dict

## Return helpers

| Helper | Returns | Use for |
|---|---|---|
| `text_result(text)` | one text block | Plain answers |
| `json_result(data)` | pretty-printed JSON | Records, lists, API responses |
| `error_result(message)` | a text block with `is_error: True` | Failures Claude should see and recover from |

!!! tip "Write errors for the model"
    An error message is an instruction to the model. *"No account 'X'. Ask the user for a valid ID"* leads to a better next step than *"KeyError"*.

## Naming and approval

Claude sees each tool as `mcp__<server>__<tool>`. `Toolset.tool_names` gives those full names, and `Agent` pre-approves all of them:

```python
triage_tools.tool_names     # ["mcp__triage__lookup_account"]
```

Results, evals and tests accept either form: `result.called("lookup_account")` and `result.called("mcp__triage__lookup_account")` are equivalent.

## Writing good tools

- **Descriptions are prompts.** Say when to use the tool, what it returns and what it doesn't do.
- **Prefer a few capable tools** to many narrow ones. Each tool definition costs context on every turn.
- **Validate inputs** and return `error_result` for bad ones instead of raising.
- **Keep results small.** Return the fields the model needs, not whole records.
- **Mark read-only tools** with annotations so the harness and reviewers know they're safe:

    ```python
    from claude_agent_sdk import ToolAnnotations

    @tool("search_docs", "Search the product docs.", {"query": str},
          annotations=ToolAnnotations(readOnlyHint=True, maxResultSizeChars=50_000))
    async def search_docs(args): ...
    ```

    `maxResultSizeChars` sets how large a result can be before the harness saves it to a file and shows Claude a preview. See [Context management](context.md#large-tool-output).

## Testing tools

Tools are plain async functions, so test them directly with `call_tool`, without a model:

```python
from agent_kit import call_tool

async def test_unknown_account():
    out = await call_tool(lookup_account, {"account_id": "nope"})
    assert out["is_error"]
```
