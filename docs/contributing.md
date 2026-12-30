# Contributing

## Development setup

```bash
git clone https://github.com/santokhsingheng/agent-kit
cd agent-kit
python3 -m venv .venv
.venv/bin/pip install -e ".[dev,docs]"
.venv/bin/pytest
```

## Project layout

```text
src/agent_kit/
├── agent.py           # AgentSpec, Agent, AgentSession
├── config.py          # AgentConfig, providers
├── result.py          # AgentResult, ToolCall
├── tools.py           # Toolset, result helpers
├── context.py         # ContextBuilder, truncate
├── memory.py          # MemoryStore, stores, memory tools, recall
├── hooks.py           # merge_hooks, guardrails
├── observability.py   # RunTracer, setup_tracing, logging
├── evals.py           # EvalSuite, graders, reports
├── testing.py         # ScriptedRunner, FakeClient, builders
└── cli.py             # agent-kit new / eval
examples/ticket_triage/  # reference agent
tests/                   # offline test suite
docs/                    # this site
```

## Principles

- **Locked down by default.** New capabilities start off and are enabled explicitly in the spec.
- **One concern per module.** Each concern contributes its own hook map, and `merge_hooks()` combines them.
- **Offline first.** Every feature needs an offline test through `ScriptedRunner`. Live tests are marked `live` and skipped by default.
- **Thin over the SDK.** Wrap `claude-agent-sdk`, don't re-implement it. Anything the kit doesn't model stays reachable through `extra_options`.
- **No real data.** Fixtures, eval cases and examples use synthetic data only.

## Before opening a pull request

- [ ] `pytest` passes
- [ ] New public functions have docstrings, since they render in the [API reference](reference/api/agent.md)
- [ ] Docs updated for user-facing changes; `mkdocs build --strict` passes
- [ ] An entry added to the [changelog](changelog.md)

## Documentation

```bash
.venv/bin/mkdocs serve     # live preview at http://127.0.0.1:8000
.venv/bin/mkdocs build --strict
```

Pages are Markdown under `docs/`. API pages are generated from docstrings with mkdocstrings. The example page includes the real source files, so it updates when the example does.
