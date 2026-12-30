# Reference

| Page | Covers |
|---|---|
| [CLI](cli.md) | `agent-kit new` and `agent-kit eval`: every flag. |
| [Eval case format](eval-cases.md) | The JSONL schema for eval cases and every `expect` key. |
| [Environment variables](environment.md) | Every `AGENT_KIT_*` variable and the harness variables they set. |
| [API](api/agent.md) | Generated from the source docstrings: every public class and function. Readable on the built site only (see below). |

## Public API at a glance

Everything below can be imported from the top-level package, as in `from agent_kit import Agent, AgentSpec`.

| Area | Names | Source |
|---|---|---|
| Agents | `Agent`, `AgentSpec`, `AgentSession`, `AgentResult`, `ToolCall` | [`agent.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/agent.py), [`result.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/result.py) |
| Configuration | `AgentConfig`, `Provider` | [`config.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/config.py) |
| Tools | `Toolset`, `tool`, `text_result`, `json_result`, `error_result`, `call_tool` | [`tools.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/tools.py) |
| Context | `ContextBuilder`, `truncate` | [`context.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/context.py) |
| Memory | `MemoryStore`, `MemoryRecord`, `InMemoryMemoryStore`, `FileMemoryStore` | [`memory.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/memory.py) |
| Hooks | `merge_hooks`, `block_sensitive_paths`, `block_tools`, `deny` | [`hooks.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/hooks.py) |
| Observability | `setup_tracing`, `configure_logging`, `RunTracer` | [`observability.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/observability.py) |
| Evals | `EvalSuite`, `EvalCase`, `EvalReport`, `Grade`, `load_cases` | [`evals.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/evals.py) |
| Testing | `ScriptedRunner`, `FakeClient`, `say`, `tool_use`, `tool_result`, `final`, `run_hooks` | [`testing.py`](https://github.com/santokhsingheng/agent-kit/blob/main/src/agent_kit/testing.py) |

The graders live in `agent_kit.evals` and the test helpers in `agent_kit.testing`.

> **Note:** The API pages are generated from docstrings when the site is built, so on GitHub they show only a placeholder. Read the source files linked above, or build the site locally with `mkdocs serve`.
