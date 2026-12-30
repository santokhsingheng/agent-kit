import json

from agent_kit import Agent, AgentSpec, EvalCase, EvalSuite, load_cases
from agent_kit.evals import JUDGE_SCHEMA, contains, field_equals, llm_judge, max_cost, tool_called
from agent_kit.testing import ScriptedRunner, final, tool_result, tool_use


def _agent(spec, config, *scripts):
    return Agent(spec, config, runner=ScriptedRunner(*scripts))


async def test_suite_pass_fail_and_report(spec, config, tmp_path):
    agent = _agent(spec, config, lambda p: [
        tool_use("mcp__util__ping", {}, id="t"),
        tool_result("t", "pong"),
        final(f"answer to {p}", cost_usd=0.01, structured={"category": "billing", "meta": {"tier": "gold"}}),
    ])
    suite = EvalSuite("unit", [
        EvalCase("ok", "refund", [contains("REFUND"), tool_called("ping"), max_cost(0.05)], tags=["a"]),
        EvalCase("fields", "x", [field_equals({"category": "billing", "meta.tier": "gold"})], tags=["a"]),
        EvalCase("bad", "y", [contains("nope"), field_equals({"category": "outage"})], tags=["b"]),
    ])
    report = await suite.run(agent, concurrency=2, trials=2)

    assert len(report.results) == 6
    assert report.pass_rate == 4 / 6
    assert report.by_tag() == {"a": 1.0, "b": 0.0}
    assert round(report.total_cost_usd, 4) == 0.06
    bad = report.failures()[0]
    assert "missing" in bad.grades[0].detail and "outage" in bad.grades[1].detail

    md = report.save(tmp_path)
    assert "❌" in md.read_text()
    assert json.loads(md.with_suffix(".json").read_text())["pass_rate"] == report.pass_rate

    try:
        report.assert_pass_rate(0.9)
    except AssertionError as e:
        assert "bad#1" in str(e)
    else:
        raise AssertionError("expected failure")


async def test_crashing_run_is_a_failed_case(spec, config):
    async def broken(*, prompt, options):
        raise RuntimeError("boom")
        yield  # pragma: no cover

    report = await EvalSuite("s", [EvalCase("c", "p", [])]).run(Agent(spec, config, runner=broken))
    assert not report.results[0].passed
    assert "boom" in report.results[0].error


async def test_load_cases(tmp_path):
    f = tmp_path / "cases.jsonl"
    f.write_text(
        '// comment\n'
        '{"id": "a", "prompt": "p", "tags": ["t"], "expect": {"contains": "x", "tool_called": ["y"], '
        '"output": {"k": 1}, "max_cost_usd": 0.1, "max_turns": 3, "regex": "x+", "not_contains": ["z"], '
        '"tool_not_called": "w", "judge": "be nice"}}\n\n'
    )
    [case] = load_cases(f)
    assert case.id == "a" and case.tags == ["t"]
    assert len(case.graders) == 10  # no_error + 9 expectations


async def test_example_cases_parse():
    cases = load_cases("examples/ticket_triage/evals/cases.jsonl")
    assert len(cases) >= 5


async def test_llm_judge_uses_structured_verdict(spec, config):
    judge = Agent(
        AgentSpec(name="judge", instructions="j", output_schema=JUDGE_SCHEMA),
        config,
        runner=ScriptedRunner([final("", structured={"reasoning": "fine", "score": 0.8, "passed": True})]),
    )
    agent = _agent(spec, config, [final("hello")])
    report = await EvalSuite("j", [EvalCase("c", "greet", [llm_judge("greets", judge=judge)])]).run(agent)
    grade = report.results[0].grades[0]
    assert grade.passed and grade.score == 0.8 and grade.detail == "fine"
    assert "<rubric>\ngreets\n</rubric>" in judge._runner.calls[0].prompt
