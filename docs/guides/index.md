# Guides

Each guide covers one pattern: what it solves, how to use it, and the defaults it ships with.

<div class="grid cards" markdown>

-   :material-cog-outline: **[Configuration & providers](configuration.md)**

    Provider, model and effort selection; turn and budget caps.

-   :material-robot-outline: **[Building agents](building-agents.md)**

    `AgentSpec` fields, structured output, multi-turn sessions, subagents.

-   :material-tools: **[Tools](tools.md)**

    Custom tools with `@tool` and `Toolset`; error handling; large outputs.

-   :material-layers-outline: **[Context management](context.md)**

    Static versus dynamic context, prompt caching, trimming tool output.

-   :material-brain: **[Memory](memory.md)**

    Namespaced long-term memory, memory tools, automatic recall, custom stores.

-   :material-shield-lock-outline: **[Guardrails & security](guardrails.md)**

    Locked-down defaults, hooks, the credential-path guardrail, data rules.

-   :material-chart-timeline-variant: **[Observability](observability.md)**

    OpenTelemetry traces, span attributes, trace-aware logging.

-   :material-test-tube: **[Testing](testing.md)**

    Offline tests with `ScriptedRunner`, hook testing, session tests.

-   :material-check-decagram-outline: **[Evals](evals.md)**

    Eval cases, graders, trials, reports, and gating CI on pass rate.

</div>
