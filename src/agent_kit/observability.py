"""Observability: OpenTelemetry traces for every run and tool call.

Span tree per run::

    invoke_agent <agent>            (model, provider, tokens, cost, turns)
      ├─ execute_tool mcp__orders__lookup_order
      ├─ execute_tool Read
      └─ event: compaction / subagent_start / subagent_stop

Attributes follow the OpenTelemetry GenAI semantic conventions (``gen_ai.*``)
so any OTel backend (Datadog, Grafana Tempo, Honeycomb, ...) can chart them.
Prompt and tool content is **not** recorded unless ``record_content=True``,
because prompts can carry sensitive data.

Call ``setup_tracing()`` once at process start. Without it, the OTel API is a
no-op, so library code can trace unconditionally.

For the CLI's own internal telemetry (API latency, token metrics), set
``AgentConfig.cli_telemetry=True`` plus the standard ``OTEL_*`` variables.
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any, Literal

from claude_agent_sdk import HookMatcher
from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

if TYPE_CHECKING:
    from .config import AgentConfig
    from .result import AgentResult

TRACER_NAME = "agent_kit"
_MAX_CONTENT = 4_000


def setup_tracing(
    service_name: str = "agent-kit",
    exporter: Literal["console", "otlp", "none"] = "console",
):
    """Install a global TracerProvider. Needs the ``otel`` extra."""
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    if exporter == "console":
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    elif exporter == "otlp":
        # Endpoint and headers come from OTEL_EXPORTER_OTLP_* variables.
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return provider


class TraceContextFilter(logging.Filter):
    """Adds ``trace_id`` / ``span_id`` to log records so logs join traces."""

    def filter(self, record: logging.LogRecord) -> bool:
        ctx = trace.get_current_span().get_span_context()
        record.trace_id = f"{ctx.trace_id:032x}" if ctx.is_valid else "-"
        record.span_id = f"{ctx.span_id:016x}" if ctx.is_valid else "-"
        return True


def configure_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler()
    handler.addFilter(TraceContextFilter())
    handler.setFormatter(
        logging.Formatter(
            '{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s",'
            '"trace_id":"%(trace_id)s","span_id":"%(span_id)s","msg":%(message)r}'
        )
    )
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(level)


def _clip(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= _MAX_CONTENT else text[:_MAX_CONTENT] + "…"


class RunTracer:
    """Owns the spans for one agent. ``start`` / ``finish`` bracket each run
    (or each turn of a session); ``hooks()`` feeds tool spans from SDK hooks."""

    def __init__(
        self,
        agent_name: str,
        config: "AgentConfig",
        *,
        record_content: bool = False,
        tracer: trace.Tracer | None = None,
    ) -> None:
        self.agent_name = agent_name
        self.config = config
        self.record_content = record_content
        self.tracer = tracer or trace.get_tracer(TRACER_NAME)
        self.run_span: Span | None = None
        self._tool_spans: dict[str, Span] = {}

    # -- run lifecycle -----------------------------------------------------
    def start(self, prompt: str) -> Span:
        self.run_span = self.tracer.start_span(
            f"invoke_agent {self.agent_name}",
            kind=trace.SpanKind.CLIENT,
            attributes={
                "gen_ai.operation.name": "invoke_agent",
                "gen_ai.agent.name": self.agent_name,
                "gen_ai.provider.name": self.config.provider.value,
                "gen_ai.request.model": self.config.resolved_model(),
                "agent_kit.effort": self.config.effort,
            },
        )
        if self.record_content:
            self.run_span.set_attribute("agent_kit.prompt", _clip(prompt))
        return self.run_span

    def finish(self, result: "AgentResult") -> None:
        span = self.run_span
        if span is None:
            return
        self._close_dangling()
        attrs = {
            "gen_ai.usage.input_tokens": result.input_tokens,
            "gen_ai.usage.output_tokens": result.output_tokens,
            "agent_kit.cost_usd": result.cost_usd or 0.0,
            "agent_kit.num_turns": result.num_turns,
            "agent_kit.duration_ms": result.duration_ms,
            "agent_kit.tool_calls": len(result.tool_calls),
        }
        if result.session_id:
            attrs["gen_ai.conversation.id"] = result.session_id
        if result.stop_reason:
            attrs["gen_ai.response.finish_reasons"] = [result.stop_reason]
        span.set_attributes(attrs)
        if self.record_content:
            span.set_attribute("agent_kit.output", _clip(result.text))
        if result.is_error:
            span.set_status(Status(StatusCode.ERROR, "; ".join(result.errors)[:500] or "agent error"))
        else:
            span.set_status(Status(StatusCode.OK))
        span.end()
        self.run_span = None

    def fail(self, exc: BaseException) -> None:
        if self.run_span is None:
            return
        self._close_dangling()
        self.run_span.record_exception(exc)
        self.run_span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
        self.run_span.end()
        self.run_span = None

    def _close_dangling(self) -> None:
        # A tool whose PreToolUse fired but no Post* followed was denied by a
        # guardrail/permission check, or the run was interrupted.
        for span in self._tool_spans.values():
            span.set_attribute("agent_kit.tool.outcome", "not_executed")
            span.end()
        self._tool_spans.clear()

    # -- hooks -------------------------------------------------------------
    def hooks(self) -> dict[str, list[HookMatcher]]:
        async def pre_tool(input_data, tool_use_id, context):
            if self.run_span is None:
                return {}
            name = input_data.get("tool_name", "unknown")
            span = self.tracer.start_span(
                f"execute_tool {name}",
                context=trace.set_span_in_context(self.run_span),
                attributes={
                    "gen_ai.operation.name": "execute_tool",
                    "gen_ai.tool.name": name,
                    "gen_ai.tool.call.id": input_data.get("tool_use_id") or tool_use_id or "",
                },
            )
            if input_data.get("agent_type"):
                span.set_attribute("agent_kit.subagent", input_data["agent_type"])
            if self.record_content:
                span.set_attribute("gen_ai.tool.call.arguments", _clip(input_data.get("tool_input")))
            self._tool_spans[input_data.get("tool_use_id") or tool_use_id or name] = span
            return {}

        async def post_tool(input_data, tool_use_id, context):
            span = self._tool_spans.pop(input_data.get("tool_use_id") or tool_use_id or "", None)
            if span is None:
                return {}
            if self.record_content:
                span.set_attribute("gen_ai.tool.call.result", _clip(input_data.get("tool_response")))
            span.set_attribute("agent_kit.tool.outcome", "ok")
            span.set_status(Status(StatusCode.OK))
            span.end()
            return {}

        async def post_tool_failure(input_data, tool_use_id, context):
            span = self._tool_spans.pop(input_data.get("tool_use_id") or tool_use_id or "", None)
            if span is None:
                return {}
            span.set_attribute("agent_kit.tool.outcome", "error")
            span.set_status(Status(StatusCode.ERROR, _clip(input_data.get("error", ""))[:500]))
            span.end()
            return {}

        def event(name: str, *keys: str):
            async def record(input_data, tool_use_id, context):
                if self.run_span is not None:
                    attrs = {k: str(input_data.get(k)) for k in keys if input_data.get(k) is not None}
                    self.run_span.add_event(name, attrs)
                return {}

            return record

        return {
            "PreToolUse": [HookMatcher(hooks=[pre_tool])],
            "PostToolUse": [HookMatcher(hooks=[post_tool])],
            "PostToolUseFailure": [HookMatcher(hooks=[post_tool_failure])],
            "PreCompact": [HookMatcher(hooks=[event("compaction", "trigger")])],
            "SubagentStart": [HookMatcher(hooks=[event("subagent_start", "agent_type", "agent_id")])],
            "SubagentStop": [HookMatcher(hooks=[event("subagent_stop", "agent_type", "agent_id")])],
        }
