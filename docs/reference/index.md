# Reference

<div class="grid cards" markdown>

-   :material-console: **[CLI](cli.md)**

    `agent-kit new` and `agent-kit eval`: every flag.

-   :material-file-code-outline: **[Eval case format](eval-cases.md)**

    The JSONL schema for eval cases and every `expect` key.

-   :material-variable: **[Environment variables](environment.md)**

    Every `AGENT_KIT_*` variable and the harness variables they set.

-   :material-api: **[API](api/agent.md)**

    Generated from the source docstrings: every public class and function.

</div>

## Public API at a glance

Everything below can be imported from the top-level package, as in `from agent_kit import Agent, AgentSpec`.

| Area | Names |
|---|---|
| Agents | `Agent`, `AgentSpec`, `AgentSession`, `AgentResult`, `ToolCall` |
| Configuration | `AgentConfig`, `Provider` |
| Tools | `Toolset`, `tool`, `text_result`, `json_result`, `error_result`, `call_tool` |
| Context | `ContextBuilder`, `truncate` |
| Memory | `MemoryStore`, `MemoryRecord`, `InMemoryMemoryStore`, `FileMemoryStore` |
| Hooks | `merge_hooks`, `block_sensitive_paths`, `block_tools`, `deny` |
| Observability | `setup_tracing`, `configure_logging`, `RunTracer` |
| Evals | `EvalSuite`, `EvalCase`, `EvalReport`, `Grade`, `load_cases` |

The graders live in `agent_kit.evals` and the test helpers in `agent_kit.testing`.
