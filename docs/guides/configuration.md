# Configuration & providers

`AgentConfig` decides **where an agent runs**: the provider, model, effort level and safety caps. It's deliberately separate from the spec, so the same agent code runs everywhere and only the environment changes.

## Loading configuration

```python
from agent_kit import AgentConfig

config = AgentConfig.from_env()                 # read AGENT_KIT_* variables
config = AgentConfig.from_env(max_turns=8)      # ...then apply code overrides
config = AgentConfig(provider="bedrock", aws_region="us-west-2")   # explicit
```

`Agent(spec)` with no config calls `AgentConfig.from_env()` for you.

Precedence, highest first:

1. Keyword overrides passed to `from_env()`
2. `AGENT_KIT_*` environment variables
3. Field defaults

!!! tip "Put agent-specific defaults in the factory"
    A `build_agent()` factory that calls `AgentConfig.from_env(max_turns=8)` gives the agent sensible caps and still lets the environment change the provider and model.

## Providers

The Claude Agent SDK runs the Claude Code harness, which picks its provider from environment variables. `AgentConfig.provider_env()` produces exactly those variables and passes them to the harness through `ClaudeAgentOptions.env`. Nothing is written to disk.

| Provider | `provider=` | Variables set for the harness | Credentials from |
|---|---|---|---|
| Anthropic API | `anthropic` | none | `ant auth login` or `ANTHROPIC_API_KEY` |
| Amazon Bedrock | `bedrock` | `CLAUDE_CODE_USE_BEDROCK=1`, `AWS_REGION`, `AWS_PROFILE` | The AWS credential chain |
| Google Vertex AI | `vertex` | `CLAUDE_CODE_USE_VERTEX=1`, `ANTHROPIC_VERTEX_PROJECT_ID`, `CLOUD_ML_REGION` | GCP Application Default Credentials |
| Microsoft Foundry | `foundry` | `CLAUDE_CODE_USE_FOUNDRY=1` | Foundry configuration |

### Model IDs per platform

Write the model as its first-party ID. `resolved_model()` adds the platform prefix where one is needed:

| Provider | `model="claude-opus-5-6"` resolves to |
|---|---|
| Anthropic, Vertex, Foundry | `claude-opus-5-6` |
| Bedrock | `global.anthropic.claude-opus-5-6` |

An ID that already carries a prefix, such as `us.anthropic.claude-opus-5-6`, is used as is. That's how you pin a Bedrock inference profile to one region.

## Model and effort

| Field | Default | Guidance |
|---|---|---|
| `model` | `claude-opus-5-6` | Change it only for a measured reason, such as an eval showing a cheaper model holds quality. |
| `fallback_model` | unset | Used if the primary model is unavailable. |
| `effort` | `medium` | `low`, `medium`, `high`, `xhigh` or `max`. Higher effort means more thinking and more tokens. Coding and long agentic tasks benefit from `high`; classification and routing often do well at `low`. Tune it per agent with [evals](evals.md). |

!!! info "Data retention"
    Claude Opus 5.6 requires 30-day data retention. Under zero data retention, use `claude-opus-5-5`.

## Caps

| Field | Default | Effect |
|---|---|---|
| `max_turns` | `30` | Stops a run after this many agent turns. |
| `max_budget_usd` | unset | Stops a run once its cost passes this amount. |

Set both for agents that run unattended. When a cap stops a run, check `result.is_error` and `result.errors` for the reason.

## Extra environment

`extra_env` adds variables to the harness environment. Use it for harness settings agent-kit doesn't model yet, never for secrets:

```python
AgentConfig(extra_env={"OTEL_SERVICE_NAME": "ticket-triage"})
```

See the full list in [Environment variables](../reference/environment.md).
