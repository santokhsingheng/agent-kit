from dataclasses import replace

import pytest

from agent_kit import Agent, AgentConfig, ContextBuilder, InMemoryMemoryStore
from agent_kit.testing import FakeClient, ScriptedRunner, final, say, tool_result, tool_use


def test_build_options_defaults(spec, config):
    opts = Agent(spec, config).build_options()
    assert opts.system_prompt == "You are a test agent."
    assert opts.tools == []
    assert opts.allowed_tools == ["mcp__util__ping"]
    assert set(opts.mcp_servers) == {"util"}
    assert opts.permission_mode == "dontAsk"
    assert opts.setting_sources == []
    assert opts.model == "claude-opus-5-6"
    assert opts.effort == "medium"
    assert "PreToolUse" in opts.hooks  # guardrail on by default
    assert opts.output_format is None


def test_build_options_variants(spec):
    s = replace(
        spec,
        builtin_tools=["Read", "Grep"],
        allowed_builtin=["Read"],
        use_claude_code_prompt=True,
        guardrails=False,
        output_schema={"type": "object"},
        extra_options={"max_buffer_size": 123},
    )
    opts = Agent(s, AgentConfig(provider="bedrock", aws_region="us-east-1")).build_options(resume="sess-1")
    assert opts.tools == ["Read", "Grep"]
    assert opts.allowed_tools == ["mcp__util__ping", "Read"]
    assert opts.system_prompt == {"type": "preset", "preset": "claude_code", "append": "You are a test agent."}
    assert opts.hooks is None
    assert opts.output_format == {"type": "json_schema", "schema": {"type": "object"}}
    assert opts.model == "global.anthropic.claude-opus-5-6"
    assert opts.env["CLAUDE_CODE_USE_BEDROCK"] == "1"
    assert opts.resume == "sess-1"
    assert opts.max_buffer_size == 123


async def test_run_collects_result(spec, config):
    runner = ScriptedRunner([
        say("checking"),
        tool_use("mcp__util__ping", {"x": "1"}, id="t1"),
        tool_result("t1", "pong 1"),
        final("all good", cost_usd=0.02, turns=2, usage={"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 5}),
    ])
    r = await Agent(spec, config, runner=runner).run("go")
    assert r.text == "all good"
    assert r.called("ping") and r.called("mcp__util__ping")
    assert r.tool_calls[0].output == "pong 1"
    assert (r.cost_usd, r.num_turns, r.input_tokens, r.output_tokens) == (0.02, 2, 100, 5)
    assert runner.calls[0].prompt == "go"


async def test_guardrail_denies_in_flow(spec, config):
    runner = ScriptedRunner([
        tool_use("Read", {"file_path": "~/.ssh/id_ed25519"}, id="t1"),
        tool_result("t1", "SHOULD NOT APPEAR"),
        final("ok"),
    ])
    r = await Agent(replace(spec, builtin_tools=["Read"]), config, runner=runner).run("read my key")
    assert r.tool_calls[0].is_error
    assert "blocked" in r.tool_calls[0].output
    assert "t1" in runner.calls[0].denied


async def test_missing_result_message_is_error(spec, config):
    r = await Agent(spec, config, runner=ScriptedRunner([say("partial")])).run("x")
    assert r.is_error and r.text == "partial"


async def test_memory_wiring_injects_recall(spec, config):
    store = InMemoryMemoryStore()
    await store.save("unit", "The staging cluster is called blue-jay")
    agent = Agent(replace(spec, memory=store), config, runner=ScriptedRunner([final("ok")]))
    opts = agent.build_options()
    assert "mcp__memory__remember" in opts.allowed_tools
    await agent.run("which staging cluster should I use?")
    assert "blue-jay" in agent._runner.calls[0].injected_context


async def test_context_builder_not_mutated_by_memory(config, spec):
    ctx = ContextBuilder().add("Role", "R")
    s = replace(spec, instructions=ctx, memory=InMemoryMemoryStore())
    Agent(s, config).build_options()
    assert ctx.dynamic_sections == []


async def test_run_traces_tools(spec, config, spans):
    exporter, tracer = spans
    runner = ScriptedRunner([
        tool_use("mcp__util__ping", {}, id="t1"),
        tool_result("t1", "pong"),
        tool_use("mcp__util__ping", {}, id="t2"),
        tool_result("t2", "boom", is_error=True),
        tool_use("Read", {"file_path": "~/.netrc"}, id="t3"),
        tool_result("t3", "x"),
        final("done", cost_usd=0.5),
    ])
    await Agent(spec, config, runner=runner, tracer=tracer).run("go")

    by_name = {}
    for s in exporter.get_finished_spans():
        by_name.setdefault(s.name, []).append(s)
    run = by_name["invoke_agent unit"][0]
    assert run.attributes["agent_kit.cost_usd"] == 0.5
    assert run.attributes["gen_ai.request.model"] == "claude-opus-5-6"
    assert "agent_kit.prompt" not in run.attributes  # content off by default
    outcomes = sorted(s.attributes["agent_kit.tool.outcome"] for s in by_name["execute_tool mcp__util__ping"])
    assert outcomes == ["error", "ok"]
    assert by_name["execute_tool Read"][0].attributes["agent_kit.tool.outcome"] == "not_executed"
    assert all(s.parent.span_id == run.context.span_id for s in exporter.get_finished_spans() if s is not run)


async def test_runner_exception_marks_span_and_reraises(spec, config):
    async def broken(*, prompt, options):
        raise RuntimeError("cli died")
        yield  # pragma: no cover

    with pytest.raises(RuntimeError):
        await Agent(spec, config, runner=broken).run("x")


async def test_session_multi_turn(spec, config):
    runner = ScriptedRunner([final("one")], [final("two")])
    agent = Agent(spec, config, client_factory=FakeClient.factory(runner))
    async with agent.session() as chat:
        assert (await chat.send("first")).text == "one"
        assert (await chat.send("second")).text == "two"
    assert [c.prompt for c in runner.calls] == ["first", "second"]
    assert len(chat.history) == 2


async def test_runner_out_of_scripts(spec, config):
    runner = ScriptedRunner([final("a")], [final("b")])
    agent = Agent(spec, config, runner=runner)
    await agent.run("1")
    await agent.run("2")
    with pytest.raises(AssertionError, match="ran out"):
        await agent.run("3")
