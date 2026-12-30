# Guides

Each guide covers one pattern: what it solves, how to use it, and the defaults it ships with.

| Guide | Covers |
|---|---|
| [Configuration & providers](configuration.md) | Provider, model and effort selection; turn and budget caps. |
| [Building agents](building-agents.md) | `AgentSpec` fields, structured output, multi-turn sessions, subagents. |
| [Tools](tools.md) | Custom tools with `@tool` and `Toolset`; error handling; large outputs. |
| [Context management](context.md) | Static versus dynamic context, prompt caching, trimming tool output. |
| [Memory](memory.md) | Namespaced long-term memory, memory tools, automatic recall, custom stores. |
| [Guardrails & security](guardrails.md) | Locked-down defaults, hooks, the credential-path guardrail, data rules. |
| [Observability](observability.md) | OpenTelemetry traces, span attributes, trace-aware logging. |
| [Testing](testing.md) | Offline tests with `ScriptedRunner`, hook testing, session tests. |
| [Evals](evals.md) | Eval cases, graders, trials, reports, and gating CI on pass rate. |
