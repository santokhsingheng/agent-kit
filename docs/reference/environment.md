# Environment variables

## agent-kit variables

`AgentConfig.from_env()` reads these. Values passed to `from_env(...)` in code take precedence.

| Variable | Field | Default | Values |
|---|---|---|---|
| `AGENT_KIT_PROVIDER` | `provider` | `anthropic` | `anthropic`, `bedrock`, `vertex`, `foundry` |
| `AGENT_KIT_MODEL` | `model` | `claude-opus-5-6` | A first-party model ID, or a platform-prefixed one |
| `AGENT_KIT_FALLBACK_MODEL` | `fallback_model` | unset | Model ID |
| `AGENT_KIT_EFFORT` | `effort` | `medium` | `low`, `medium`, `high`, `xhigh`, `max` |
| `AGENT_KIT_MAX_TURNS` | `max_turns` | `30` | Integer |
| `AGENT_KIT_MAX_BUDGET_USD` | `max_budget_usd` | unset | Number |
| `AGENT_KIT_AWS_REGION` | `aws_region` | unset | Such as `us-west-2` (Bedrock) |
| `AGENT_KIT_AWS_PROFILE` | `aws_profile` | unset | An AWS profile name (Bedrock) |
| `AGENT_KIT_GCP_PROJECT_ID` | `gcp_project_id` | unset | GCP project (Vertex) |
| `AGENT_KIT_GCP_REGION` | `gcp_region` | `global` | `global`, `us`, `eu` or a region (Vertex) |
| `AGENT_KIT_CLI_TELEMETRY` | `cli_telemetry` | `false` | `true` / `false` |
| `AGENT_KIT_LIVE` | — | unset | `1` runs tests marked `live` (billed) |

## Harness variables agent-kit sets

`AgentConfig.provider_env()` passes these to the Claude Code harness through `ClaudeAgentOptions.env`. They affect only the harness process, never your own.

| Variable | Set when |
|---|---|
| `CLAUDE_CODE_USE_BEDROCK=1` | `provider=bedrock` |
| `AWS_REGION`, `AWS_PROFILE` | Bedrock, if configured |
| `CLAUDE_CODE_USE_VERTEX=1` | `provider=vertex` |
| `ANTHROPIC_VERTEX_PROJECT_ID`, `CLOUD_ML_REGION` | Vertex, if configured |
| `CLAUDE_CODE_USE_FOUNDRY=1` | `provider=foundry` |
| `CLAUDE_CODE_ENABLE_TELEMETRY=1` | `cli_telemetry=true` |

## Standard variables agent-kit respects

| Variable | Used by |
|---|---|
| `ANTHROPIC_API_KEY` | The Anthropic API provider. `ant auth login` is the alternative. |
| `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_HEADERS` | `setup_tracing(exporter="otlp")` and harness telemetry |
| `OTEL_METRICS_EXPORTER`, `OTEL_LOGS_EXPORTER` | Harness telemetry |

!!! tip
    Keep secrets out of `AgentConfig.extra_env` and out of committed `.env` files. Use your provider's credential chain or your platform's secret store.
