import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from agent_kit import AgentConfig, AgentSpec, Toolset, text_result, tool


@pytest.fixture
def spans():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test")
    yield exporter, tracer
    exporter.clear()


@pytest.fixture
def config():
    return AgentConfig()


@tool("ping", "Ping", {"x": str})
async def ping(args):
    return text_result("pong " + args.get("x", ""))


@pytest.fixture
def spec():
    return AgentSpec(name="unit", instructions="You are a test agent.", toolsets=[Toolset("util", [ping])])


@pytest.fixture(autouse=True)
def _no_env(monkeypatch):
    for k in list(__import__("os").environ):
        if k.startswith("AGENT_KIT_"):
            monkeypatch.delenv(k, raising=False)
    trace.get_tracer_provider()
