"""Offline tests for the example agent: tools, wiring, control flow.
Model quality is covered by evals/cases.jsonl, not here."""

import json
import os

import pytest

from agent_kit import AgentConfig, call_tool
from agent_kit.testing import ScriptedRunner, final, tool_result, tool_use

from examples.ticket_triage.agent import build_agent
from examples.ticket_triage.tools import lookup_account

CONFIG = AgentConfig(model="claude-opus-5-6")


async def test_lookup_account_known_and_unknown():
    ok = await call_tool(lookup_account, {"account_id": "acme-001"})
    assert json.loads(ok["content"][0]["text"])["plan"] == "enterprise"

    missing = await call_tool(lookup_account, {"account_id": "nope"})
    assert missing["is_error"] is True


async def test_options_are_locked_down():
    opts = build_agent(CONFIG).build_options()
    assert opts.tools == []  # no built-in Claude Code tools
    assert opts.allowed_tools == ["mcp__triage__lookup_account"]
    assert opts.permission_mode == "dontAsk"
    assert opts.setting_sources == []
    assert opts.output_format["type"] == "json_schema"
    assert "Priority rules" in opts.system_prompt


async def test_triage_flow_with_scripted_model():
    runner = ScriptedRunner([
        tool_use("mcp__triage__lookup_account", {"account_id": "ACME-001"}, id="t1"),
        tool_result("t1", '{"plan": "enterprise"}'),
        final("done", structured={"category": "outage", "priority": "p1", "summary": "Login 503s"}),
    ])
    result = await build_agent(CONFIG, runner=runner).run("ACME-001 login is down")

    assert result.called("lookup_account")
    assert result.structured_output["priority"] == "p1"
    assert not result.is_error


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("AGENT_KIT_LIVE") != "1", reason="set AGENT_KIT_LIVE=1 to call the model")
async def test_live_smoke():
    result = await build_agent().run("How do I export my reports to CSV?")
    assert result.structured_output["category"] == "how_to"
