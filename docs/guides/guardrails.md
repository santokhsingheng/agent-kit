# Guardrails & security

agent-kit agents are **locked down by default**. Each permission an agent needs is added explicitly in its spec, where reviewers can see it.

## Defaults

| Control | Default | Why | Loosen with |
|---|---|---|---|
| Built-in tools | none (`tools=[]`) | No shell, file or web access unless asked for | `builtin_tools=[...]` |
| Permissions | `dontAsk` | Headless agents have nobody to approve a call, so anything not pre-approved is denied | `allowed_builtin=[...]` |
| Filesystem settings | not loaded (`setting_sources=[]`) | A repo's `.claude/settings.json` can define hooks that run commands; an agent pointed at an untrusted directory must not pick them up | `extra_options={"setting_sources": ["project"]}` |
| Credential-path guardrail | on | Blocks reads of keys and secrets even if a file tool is enabled | `guardrails=False` |
| Content in traces | off | Prompts and tool results can contain sensitive data | `record_content_in_traces=True` |

## Credential-path guardrail

`block_sensitive_paths()` is a `PreToolUse` hook that denies any tool call whose `file_path`, `path` or `notebook_path`, or any path-like token in a shell `command`, matches a sensitive pattern:

```text
~/.ssh/*            ~/.aws/credentials    ~/.aws/config     ~/.netrc
~/.config/gcloud/*  ~/.config/anthropic/* */.env            */.env.*
*/secrets/*         *.pem                 *.key
```

A denied call never runs. Claude receives the reason as a tool error, and the trace marks the tool span `not_executed`.

Pass your own patterns to extend the list:

```python
from agent_kit import block_sensitive_paths
from agent_kit.hooks import DEFAULT_SENSITIVE_PATHS

spec = AgentSpec(
    ...,
    guardrails=False,   # replace the default with a custom list
    hooks=[block_sensitive_paths([*DEFAULT_SENSITIVE_PATHS, "*/customer_exports/*"])],
)
```

!!! warning "Defence in depth, not a sandbox"
    Pattern matching on tool inputs catches the obvious cases. A determined shell command can still get around it, for example by building a path at runtime. If an agent has `Bash`, also run it with OS-level isolation (a container, or the SDK's `sandbox` option) and least-privilege credentials.

## Blocking tools

`block_tools()` denies named tools at runtime, on top of `disallowed_tools`:

```python
from agent_kit import block_tools

AgentSpec(..., hooks=[block_tools(["Bash", "WebFetch"], reason="Not allowed in prod.")])
```

## Writing your own hooks

A hook map is `dict[event, list[HookMatcher]]`. Each concern returns its own map, and `merge_hooks()` combines them, so guardrails, tracing, memory and context stay independent:

```python
from claude_agent_sdk import HookMatcher
from agent_kit import deny

async def no_prod_writes(input_data, tool_use_id, context):
    if input_data["tool_name"] == "mcp__db__execute" and "prod" in input_data["tool_input"].get("dsn", ""):
        return deny("Writes to production databases are not allowed.")
    return {}

spec = AgentSpec(..., hooks=[{"PreToolUse": [HookMatcher(matcher="mcp__db__.*", hooks=[no_prod_writes])]}])
```

`matcher` is a regular expression on the tool name; `None` matches every tool. Return `{}` to allow, or `deny(reason)` to block.

Hooks run in this order: the guardrail, then `spec.hooks`, then context injection, then tracing.

!!! tip "Test hooks offline"
    `ScriptedRunner` fires your real hooks, and `agent_kit.testing.run_hooks()` calls them directly. See [Testing hooks](testing.md#testing-hooks).

## Data rules

Agents built on the kit follow the same rules as any other code:

- Never put customer data, PII, account numbers or secrets in prompts, instructions, memory, eval cases or test fixtures. Use synthetic data.
- Never use production data for development or evals.
- Keep `record_content_in_traces` off wherever real data flows.
- Read credentials through provider chains (AWS profiles, ADC, `ant auth login`), never from files the agent can open.
- Use read-only cloud roles for agent workloads unless a write is the agent's purpose and has been reviewed.

Report anything suspicious to your security team.
