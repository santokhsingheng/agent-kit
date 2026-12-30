# Observability

Every run produces an OpenTelemetry trace: one span for the run and one child span per tool call. Attributes follow the [OpenTelemetry GenAI semantic conventions](https://opentelemetry.io/docs/specs/semconv/gen-ai/), so any OTel backend can chart tokens, cost and latency per agent.

## Turning it on

Call `setup_tracing()` once at process start:

```python
from agent_kit import setup_tracing, configure_logging

setup_tracing("ticket-triage", exporter="console")   # or "otlp"
configure_logging()                                    # JSON logs with trace_id
```

| Exporter | Sends to | Configure with |
|---|---|---|
| `console` | stdout | nothing; good for local debugging |
| `otlp` | any OTLP/HTTP collector (Datadog, Grafana Tempo, Honeycomb, Jaeger and others) | `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_HEADERS` |
| `none` | nowhere | installs a provider without an exporter, so you can add your own processors |

`setup_tracing()` needs the `otel` extra (`pip install "agent-kit[otel]"`). If you never call it, the OpenTelemetry API is a no-op, so library code traces unconditionally at no cost.

## The span tree

```text
invoke_agent ticket-triage                         2.41s  OK
├─ execute_tool mcp__triage__lookup_account        0.03s  outcome=ok
├─ execute_tool Read                               ----   outcome=not_executed
└─ events: compaction · subagent_start · subagent_stop
```

### Run span: `invoke_agent <name>`

| Attribute | Example |
|---|---|
| `gen_ai.operation.name` | `invoke_agent` |
| `gen_ai.agent.name` | `ticket-triage` |
| `gen_ai.provider.name` | `bedrock` |
| `gen_ai.request.model` | `global.anthropic.claude-opus-5-6` |
| `gen_ai.usage.input_tokens` | `18234` (cache reads and writes included) |
| `gen_ai.usage.output_tokens` | `412` |
| `gen_ai.conversation.id` | session ID |
| `gen_ai.response.finish_reasons` | `["end_turn"]` |
| `agent_kit.effort` | `medium` |
| `agent_kit.cost_usd` | `0.0391` |
| `agent_kit.num_turns` | `3` |
| `agent_kit.duration_ms` | `2410` |
| `agent_kit.tool_calls` | `2` |

The span status is `ERROR` when the run fails or hits a cap. Exceptions are recorded on the span and re-raised.

### Tool span: `execute_tool <tool>`

| Attribute | Values |
|---|---|
| `gen_ai.tool.name` | full tool name |
| `gen_ai.tool.call.id` | tool use ID |
| `agent_kit.tool.outcome` | `ok`, `error` or `not_executed` (denied by a guardrail or permission check, or interrupted) |
| `agent_kit.subagent` | the subagent type, when a subagent made the call |

### Events on the run span

| Event | When |
|---|---|
| `compaction` | The harness summarised earlier context (`trigger`: `auto` or `manual`) |
| `subagent_start` / `subagent_stop` | A subagent began or finished |

## Content capture

Prompts, outputs, tool arguments and tool results are **not** recorded by default. To debug in a safe environment, opt in per agent:

```python
AgentSpec(..., record_content_in_traces=True)
```

This adds `agent_kit.prompt`, `agent_kit.output`, `gen_ai.tool.call.arguments` and `gen_ai.tool.call.result`, each capped at 4,000 characters.

> **Important:** Never turn content capture on where real customer data flows.

## Logs that join traces

`configure_logging()` installs a JSON formatter whose `TraceContextFilter` adds the current `trace_id` and `span_id` to every record, so a log line links straight to its trace:

```json
{"ts":"2026-12-30 14:15:02,118","level":"INFO","logger":"triage","trace_id":"4bf92f3577b34da6a3ce929d0e0e4736","span_id":"00f067aa0ba902b7","msg":"ticket routed"}
```

Add `TraceContextFilter` to your own handlers if you already have a logging setup.

## Harness telemetry

The Claude Code harness has its own OpenTelemetry export, with API request latency and token metrics from inside the harness. Turn it on alongside agent-kit's spans:

```bash
export AGENT_KIT_CLI_TELEMETRY=true
export OTEL_METRICS_EXPORTER=otlp
export OTEL_EXPORTER_OTLP_ENDPOINT=https://collector.example.internal
```

## What to alert on

| Signal | Query |
|---|---|
| Cost spikes | `sum(agent_kit.cost_usd)` by `gen_ai.agent.name`, per hour |
| Runaway runs | `agent_kit.num_turns` close to `max_turns` |
| Broken tools | rate of `agent_kit.tool.outcome = error` by `gen_ai.tool.name` |
| Guardrail hits | count of `agent_kit.tool.outcome = not_executed` |
| Context pressure | count of `compaction` events per run |
