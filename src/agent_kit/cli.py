"""``agent-kit`` command line.

    agent-kit new billing-assistant            # scaffold a new agent package
    agent-kit eval pkg.module:build_agent --cases evals/cases.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import keyword
import sys
from pathlib import Path

_AGENT = '''"""{title} agent."""

from agent_kit import Agent, AgentConfig, AgentSpec, ContextBuilder

from .tools import {pkg}_tools

context = (
    ContextBuilder()
    .add("Role", "TODO: one paragraph on who this agent is and what it is for.")
    .add("Rules", """
- TODO: the few rules that matter most.
""")
)

spec = AgentSpec(
    name="{name}",
    description="TODO",
    instructions=context,
    toolsets=[{pkg}_tools],
    # builtin_tools=["Read", "Grep"],      # Claude Code tools the agent may use
    # allowed_builtin=["Read", "Grep"],    # ...without a permission check
    # output_schema={{...}},               # JSON schema for structured output
    # memory=FileMemoryStore(),            # long-term memory + recall
)


def build_agent(config: AgentConfig | None = None, **kwargs) -> Agent:
    return Agent(spec, config or AgentConfig.from_env(), **kwargs)
'''

_TOOLS = '''"""Tools for the {title} agent."""

from agent_kit import Toolset, error_result, json_result, tool


@tool("echo", "TODO: replace with a real tool. Echoes its input.", {{"text": str}})
async def echo(args):
    text = args.get("text", "")
    if not text:
        return error_result("text is required")
    return json_result({{"echo": text}})


{pkg}_tools = Toolset("{pkg}", [echo])
'''

_TEST = '''"""Offline tests for the {title} agent."""

import pytest

from agent_kit import AgentConfig, call_tool
from agent_kit.testing import ScriptedRunner, final, tool_result, tool_use

from {module}.agent import build_agent
from {module}.tools import echo

CONFIG = AgentConfig()
pytestmark = pytest.mark.asyncio


async def test_echo_tool():
    out = await call_tool(echo, {{"text": "hi"}})
    assert "hi" in out["content"][0]["text"]


async def test_agent_calls_tool():
    runner = ScriptedRunner([
        tool_use("mcp__{pkg}__echo", {{"text": "hi"}}, id="t1"),
        tool_result("t1", "hi"),
        final("done"),
    ])
    result = await build_agent(CONFIG, runner=runner).run("say hi")
    assert result.called("echo")
    assert result.text == "done"
'''

_CASES = '''{{"id": "smoke", "tags": ["smoke"], "prompt": "TODO: a realistic task", "expect": {{"contains": ["TODO"], "max_turns": 5}}}}
'''

_README = '''# {title} agent

Built on [agent-kit](../README.md).

- `agent.py`: spec (context, tools, output) and `build_agent()` factory
- `tools.py`: custom tools
- `test_{pkg}.py`: offline tests (no model calls)
- `evals/cases.jsonl`: model-behaviour evals

```bash
pytest {path}
agent-kit eval {module}.agent:build_agent --cases {path}/evals/cases.jsonl
```
'''


def _scaffold(name: str, parent: Path) -> Path:
    pkg = name.replace("-", "_").lower()
    if not pkg.isidentifier() or keyword.iskeyword(pkg):
        raise SystemExit(f"{name!r} does not make a valid Python package name")
    root = parent / pkg
    if root.exists():
        raise SystemExit(f"{root} already exists")
    module = ".".join(root.relative_to(Path.cwd()).parts) if root.is_relative_to(Path.cwd()) else pkg
    vals = {"name": name, "pkg": pkg, "title": name.replace("-", " ").title(), "module": module, "path": root}
    (root / "evals").mkdir(parents=True)
    files = {
        "__init__.py": "",
        "agent.py": _AGENT,
        "tools.py": _TOOLS,
        f"test_{pkg}.py": _TEST,
        "evals/cases.jsonl": _CASES,
        "README.md": _README,
    }
    for rel, template in files.items():
        (root / rel).write_text(template.format(**vals))
    return root


def _load_factory(target: str):
    if ":" not in target:
        raise SystemExit("target must look like package.module:factory")
    mod_name, attr = target.split(":", 1)
    sys.path.insert(0, str(Path.cwd()))
    obj = getattr(importlib.import_module(mod_name), attr)
    return obj() if callable(obj) else obj


async def _eval(args) -> int:
    from .evals import EvalSuite, load_cases
    from .observability import setup_tracing

    if args.trace:
        setup_tracing("agent-kit-eval", exporter=args.trace)
    agent = _load_factory(args.target)
    cases = load_cases(args.cases)
    suite = EvalSuite(args.name or Path(args.cases).parent.parent.name or "eval", cases)
    if args.tag:
        suite = suite.filter(args.tag)
    print(f"Running {len(suite.cases)} case(s) x {args.trials} trial(s) on {agent.config.resolved_model()} "
          "- each case is a billed model run.", file=sys.stderr)
    report = await suite.run(agent, concurrency=args.concurrency, trials=args.trials)
    path = report.save(args.out)
    print(report.summary())
    print(f"Report: {path}")
    if args.min_pass_rate is not None and report.pass_rate < args.min_pass_rate:
        print(f"FAIL: pass rate below {args.min_pass_rate:.0%}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="agent-kit")
    sub = p.add_subparsers(dest="cmd", required=True)

    new = sub.add_parser("new", help="scaffold a new agent package")
    new.add_argument("name")
    new.add_argument("--dir", default=".", help="parent directory (default: .)")

    ev = sub.add_parser("eval", help="run an eval suite against an agent")
    ev.add_argument("target", help="package.module:factory returning an Agent")
    ev.add_argument("--cases", required=True)
    ev.add_argument("--name")
    ev.add_argument("--tag")
    ev.add_argument("--concurrency", type=int, default=4)
    ev.add_argument("--trials", type=int, default=1)
    ev.add_argument("--out", default="eval-reports")
    ev.add_argument("--min-pass-rate", type=float)
    ev.add_argument("--trace", choices=["console", "otlp"])

    args = p.parse_args(argv)
    if args.cmd == "new":
        root = _scaffold(args.name, Path(args.dir).resolve())
        print(f"Created {root}\nNext: edit agent.py and tools.py, then `pytest {root}`")
        return 0
    return asyncio.run(_eval(args))


if __name__ == "__main__":
    raise SystemExit(main())
