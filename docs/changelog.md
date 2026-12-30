# Changelog

All notable changes to agent-kit are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [semantic versioning](https://semver.org/).

## [Unreleased]

### Added

- Documentation site (MkDocs Material) with guides, an example walkthrough, and CLI, eval-format, environment and API reference pages.

## [0.1.0] - 2026-12-30

### Added

- `AgentConfig`: configuration for the Anthropic API, Amazon Bedrock, Vertex AI and Foundry, from `AGENT_KIT_*` variables.
- `AgentSpec` and `Agent`: locked-down defaults, one-shot `run()`, multi-turn `session()`, structured output, subagent passthrough.
- `ContextBuilder`: static, cacheable system prompts with per-turn dynamic sections; `truncate()`.
- Memory: the `MemoryStore` protocol, `InMemoryMemoryStore`, `FileMemoryStore`, the remember, recall and forget tools, and automatic recall.
- Hooks: `merge_hooks()`, the `block_sensitive_paths()` guardrail and `block_tools()`.
- Observability: OpenTelemetry run and tool spans using the GenAI conventions, `setup_tracing()`, trace-aware JSON logging.
- Evals: JSONL cases, deterministic graders and an LLM judge, trials, per-tag pass rates, Markdown and JSON reports.
- Testing: `ScriptedRunner` and `FakeClient`, which fire real hooks offline.
- CLI: `agent-kit new` and `agent-kit eval`.
- The `examples/ticket_triage` reference agent.
