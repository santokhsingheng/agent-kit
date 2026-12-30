"""The agent: an ``AgentSpec`` (what it is) + ``AgentConfig`` (where it runs).

    spec = AgentSpec(
        name="ticket-triage",
        instructions=ContextBuilder().add("Role", "You triage support tickets."),
        toolsets=[orders_tools],
        output_schema=TRIAGE_SCHEMA,
    )
    agent = Agent(spec)                       # AgentConfig.from_env()
    result = await agent.run("Customer says ...")

Safe defaults, which a spec can loosen explicitly:

* No built-in Claude Code tools (``builtin_tools=[]``). Add ``Read``, ``Grep``,
  ``Bash``, ``WebFetch`` and so on as the agent needs them.
* ``permission_mode="dontAsk"``: a tool runs only if pre-approved. Toolset
  tools and ``allowed_builtin`` are pre-approved; everything else is denied.
* No filesystem settings (``setting_sources=[]``), so a repo's
  ``.claude/settings.json`` hooks cannot run inside your agent.
* The credential-path guardrail (``hooks.block_sensitive_paths``) is on.
"""

from __future__ import annotations

import copy
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, Message

from .config import AgentConfig
from .context import ContextBuilder
from .hooks import HookMap, block_sensitive_paths, merge_hooks
from .memory import MemoryStore, memory_toolset, recall_section
from .observability import RunTracer
from .result import AgentResult
from .tools import Toolset


class Runner(Protocol):
    """Anything with the shape of ``claude_agent_sdk.query``."""

    def __call__(self, *, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]: ...


def _sdk_query(*, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
    from claude_agent_sdk import query

    return query(prompt=prompt, options=options)


@dataclass
class AgentSpec:
    """What an agent is: instructions, tools, output shape, memory and hooks.

    Every field except ``name`` and ``instructions`` has a locked-down default.
    See the Building agents guide for a description of each field.
    """

    name: str
    instructions: str | ContextBuilder
    description: str = ""
    toolsets: list[Toolset] = field(default_factory=list)
    builtin_tools: list[str] = field(default_factory=list)
    allowed_builtin: list[str] = field(default_factory=list)
    subagents: dict[str, AgentDefinition] = field(default_factory=dict)
    hooks: list[HookMap] = field(default_factory=list)
    output_schema: dict[str, Any] | None = None

    memory: MemoryStore | None = None
    memory_namespace: str | None = None  # default: the agent name
    auto_recall: int = 5  # memories attached per turn; 0 disables

    use_claude_code_prompt: bool = False  # append to Claude Code's prompt instead of replacing it
    permission_mode: str = "dontAsk"
    guardrails: bool = True
    cwd: str | Path | None = None
    record_content_in_traces: bool = False
    extra_options: dict[str, Any] = field(default_factory=dict)


class Agent:
    """Runs an ``AgentSpec`` with an ``AgentConfig`` on the Claude Agent SDK.

    Args:
        spec: What the agent is.
        config: Where it runs. Defaults to ``AgentConfig.from_env()``.
        runner: Replaces ``claude_agent_sdk.query``; tests pass a ``ScriptedRunner``.
        client_factory: Builds the client for ``session()``; tests pass ``FakeClient.factory(...)``.
        tracer: An OpenTelemetry tracer. Defaults to the global provider's.
    """

    def __init__(
        self,
        spec: AgentSpec,
        config: AgentConfig | None = None,
        *,
        runner: Runner | None = None,
        client_factory: Callable[[ClaudeAgentOptions], Any] | None = None,
        tracer: Any = None,
    ) -> None:
        self.spec = spec
        self.config = config or AgentConfig.from_env()
        self._runner = runner or _sdk_query
        self._client_factory = client_factory
        self._tracer = tracer  # an opentelemetry Tracer; default: the global provider's

    @property
    def name(self) -> str:
        return self.spec.name

    # -- options -------------------------------------------------------------
    def _context(self) -> ContextBuilder | None:
        s = self.spec
        ctx = copy.copy(s.instructions) if isinstance(s.instructions, ContextBuilder) else None
        if s.memory is not None and s.auto_recall > 0:
            ctx = ctx or ContextBuilder()
            ctx.dynamic_sections = [
                *ctx.dynamic_sections,
                ("Relevant memories", recall_section(s.memory, self._namespace, s.auto_recall)),
            ]
        return ctx

    @property
    def _namespace(self) -> str:
        return self.spec.memory_namespace or self.spec.name

    def _toolsets(self) -> list[Toolset]:
        sets = list(self.spec.toolsets)
        if self.spec.memory is not None:
            sets.append(memory_toolset(self.spec.memory, self._namespace))
        return sets

    def build_options(
        self,
        *,
        extra_hooks: HookMap | None = None,
        resume: str | None = None,
    ) -> ClaudeAgentOptions:
        """The exact ``ClaudeAgentOptions`` the SDK receives for a run."""
        s, c = self.spec, self.config
        ctx = self._context()
        base_prompt = s.instructions if isinstance(s.instructions, str) else ctx.system_prompt()
        system_prompt: Any = (
            {"type": "preset", "preset": "claude_code", "append": base_prompt}
            if s.use_claude_code_prompt
            else base_prompt
        )

        toolsets = self._toolsets()
        mcp_servers = {t.server: t.server_config() for t in toolsets}
        allowed = [n for t in toolsets for n in t.tool_names] + list(s.allowed_builtin)

        hooks = merge_hooks(
            block_sensitive_paths() if s.guardrails else None,
            *s.hooks,
            ctx.hooks() if ctx else None,
            extra_hooks,
        )

        options = ClaudeAgentOptions(
            system_prompt=system_prompt,
            tools=list(s.builtin_tools),
            allowed_tools=allowed,
            mcp_servers=mcp_servers,
            agents=s.subagents or None,
            hooks=hooks or None,
            permission_mode=s.permission_mode,
            setting_sources=[],
            model=c.resolved_model(),
            fallback_model=c.resolved_model(c.fallback_model) if c.fallback_model else None,
            effort=c.effort,
            max_turns=c.max_turns,
            max_budget_usd=c.max_budget_usd,
            env=c.provider_env(),
            cwd=s.cwd,
            resume=resume,
            output_format=(
                {"type": "json_schema", "schema": s.output_schema} if s.output_schema else None
            ),
        )
        for key, value in s.extra_options.items():
            setattr(options, key, value)
        return options

    def _run_tracer(self) -> RunTracer:
        return RunTracer(
            self.name, self.config, record_content=self.spec.record_content_in_traces, tracer=self._tracer
        )

    # -- one-shot ------------------------------------------------------------
    async def run(self, prompt: str, *, resume: str | None = None) -> AgentResult:
        """Run one task to completion. Each call is independent unless
        ``resume`` names an earlier ``result.session_id``."""
        tracer = self._run_tracer()
        tracer.start(prompt)
        options = self.build_options(extra_hooks=tracer.hooks(), resume=resume)
        messages: list[Message] = []
        try:
            async for msg in self._runner(prompt=prompt, options=options):
                messages.append(msg)
        except BaseException as exc:
            tracer.fail(exc)
            raise
        result = AgentResult.from_messages(messages)
        tracer.finish(result)
        return result

    # -- multi-turn ----------------------------------------------------------
    @asynccontextmanager
    async def session(self, *, resume: str | None = None):
        """A conversation that keeps context between turns.

            async with agent.session() as chat:
                r1 = await chat.send("...")
                r2 = await chat.send("and then?")
        """
        tracer = self._run_tracer()
        options = self.build_options(extra_hooks=tracer.hooks(), resume=resume)
        if self._client_factory is not None:
            client = self._client_factory(options)
        else:
            from claude_agent_sdk import ClaudeSDKClient

            client = ClaudeSDKClient(options=options)
        await client.connect()
        try:
            yield AgentSession(client, tracer)
        finally:
            await client.disconnect()


class AgentSession:
    """A multi-turn conversation, opened with ``Agent.session()``.

    Each ``send()`` is one turn with its own trace span. ``history`` holds
    every turn's result.
    """

    def __init__(self, client: Any, tracer: RunTracer) -> None:
        self._client = client
        self._tracer = tracer
        self.history: list[AgentResult] = []

    async def send(self, prompt: str) -> AgentResult:
        """Send one user turn and wait for the agent's full response."""
        self._tracer.start(prompt)
        messages: list[Message] = []
        try:
            await self._client.query(prompt)
            async for msg in self._client.receive_response():
                messages.append(msg)
        except BaseException as exc:
            self._tracer.fail(exc)
            raise
        result = AgentResult.from_messages(messages)
        self._tracer.finish(result)
        self.history.append(result)
        return result

    async def interrupt(self) -> None:
        await self._client.interrupt()
