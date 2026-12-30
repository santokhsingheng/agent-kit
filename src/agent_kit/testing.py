"""Offline testing: run agents against scripted model behaviour.

``ScriptedRunner`` stands in for ``claude_agent_sdk.query``. It replays a
script of SDK messages and fires the agent's real hooks (``UserPromptSubmit``,
``PreToolUse``, ``PostToolUse``, ``PostToolUseFailure``, ``Stop``) along the
way, so guardrails, memory injection and tracing are all exercised without a
network call or an API key.

    runner = ScriptedRunner([
        tool_use("mcp__orders__lookup_order", {"order_id": "A1"}, id="t1"),
        tool_result("t1", '{"status": "shipped"}'),
        final("Your order shipped."),
    ])
    agent = Agent(spec, config, runner=runner)
    result = await agent.run("where is order A1?")
    assert result.called("lookup_order")

Use it to test wiring and control flow. Use evals (``agent_kit.evals``) to
test model behaviour.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    Message,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

TEST_MODEL = "test-model"
_ids = itertools.count(1)


# -- message builders --------------------------------------------------------
def say(text: str, *, model: str = TEST_MODEL) -> AssistantMessage:
    """An assistant text message."""
    return AssistantMessage(content=[TextBlock(text=text)], model=model)


def tool_use(name: str, input: dict[str, Any] | None = None, *, id: str | None = None) -> AssistantMessage:
    """An assistant message that calls one tool."""
    return AssistantMessage(
        content=[ToolUseBlock(id=id or f"toolu_{next(_ids)}", name=name, input=input or {})],
        model=TEST_MODEL,
    )


def tool_result(tool_use_id: str, content: Any = "ok", *, is_error: bool = False) -> UserMessage:
    """The result of the tool call with ``tool_use_id``."""
    return UserMessage(content=[ToolResultBlock(tool_use_id=tool_use_id, content=content, is_error=is_error)])


def final(
    text: str = "",
    *,
    cost_usd: float = 0.0,
    turns: int = 1,
    usage: dict[str, Any] | None = None,
    structured: Any = None,
    is_error: bool = False,
    session_id: str = "test-session",
) -> ResultMessage:
    """The closing ``ResultMessage`` of a run."""
    return ResultMessage(
        subtype="error_during_execution" if is_error else "success",
        duration_ms=10,
        duration_api_ms=8,
        is_error=is_error,
        num_turns=turns,
        session_id=session_id,
        stop_reason="end_turn",
        total_cost_usd=cost_usd,
        usage=usage or {"input_tokens": 100, "output_tokens": 20},
        result=text,
        structured_output=structured,
        errors=["scripted error"] if is_error else None,
    )


# -- hook execution ----------------------------------------------------------
def _matches(matcher: str | None, tool_name: str | None) -> bool:
    if matcher in (None, "", "*") or tool_name is None:
        return True
    return re.fullmatch(matcher, tool_name) is not None


async def run_hooks(
    hooks: dict | None,
    event: str,
    payload: dict[str, Any],
    *,
    tool_name: str | None = None,
) -> list[dict[str, Any]]:
    """Call every callback registered for ``event``, as the CLI would."""
    base = {"session_id": "test-session", "transcript_path": "", "cwd": ".", "hook_event_name": event}
    data = {**base, **payload}
    outputs = []
    for matcher in (hooks or {}).get(event, []):
        if not _matches(matcher.matcher, tool_name):
            continue
        for cb in matcher.hooks:
            outputs.append(await cb(data, payload.get("tool_use_id"), {"signal": None}) or {})
    return outputs


def denial(outputs: list[dict[str, Any]]) -> str | None:
    """The reason if any hook output denies or blocks the call, else None."""
    for out in outputs:
        spec = out.get("hookSpecificOutput") or {}
        if spec.get("permissionDecision") == "deny":
            return spec.get("permissionDecisionReason") or "denied by hook"
        if out.get("decision") == "block":
            return out.get("reason") or "blocked by hook"
    return None


def additional_context(outputs: list[dict[str, Any]]) -> str:
    """All ``additionalContext`` text from hook outputs, joined."""
    return "\n".join(
        (o.get("hookSpecificOutput") or {}).get("additionalContext", "") for o in outputs
    ).strip()


# -- runner ------------------------------------------------------------------
Script = list[Message] | Callable[[str], list[Message]]


@dataclass
class RunnerCall:
    """What ``ScriptedRunner`` saw for one run."""

    prompt: str
    options: ClaudeAgentOptions
    injected_context: str = ""
    denied: dict[str, str] | None = None


class ScriptedRunner:
    """Replays scripts in order. Pass one script to reuse it for every call
    (handy for evals); pass several to script successive calls."""

    def __init__(self, *scripts: Script, fire_hooks: bool = True) -> None:
        if not scripts:
            raise ValueError("ScriptedRunner needs at least one script")
        self.scripts = list(scripts)
        self.fire_hooks = fire_hooks
        self.calls: list[RunnerCall] = []

    def _script_for(self, prompt: str) -> list[Message]:
        if len(self.scripts) == 1:
            script = self.scripts[0]
        else:
            idx = len(self.calls) - 1
            if idx >= len(self.scripts):
                raise AssertionError(f"ScriptedRunner ran out of scripts at call {idx + 1}")
            script = self.scripts[idx]
        return script(prompt) if callable(script) else list(script)

    async def __call__(self, *, prompt: str, options: ClaudeAgentOptions):
        call = RunnerCall(prompt, options, denied={})
        self.calls.append(call)
        hooks = options.hooks if self.fire_hooks else None

        outs = await run_hooks(hooks, "UserPromptSubmit", {"prompt": prompt})
        call.injected_context = additional_context(outs)

        pending: dict[str, ToolUseBlock] = {}
        for msg in self._script_for(prompt):
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, ToolUseBlock):
                        pending[block.id] = block
                        outs = await run_hooks(
                            hooks,
                            "PreToolUse",
                            {"tool_name": block.name, "tool_input": block.input, "tool_use_id": block.id},
                            tool_name=block.name,
                        )
                        reason = denial(outs)
                        if reason:
                            call.denied[block.id] = reason
                yield msg
            elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                new_content = []
                for block in msg.content:
                    if isinstance(block, ToolResultBlock) and block.tool_use_id in pending:
                        use = pending.pop(block.tool_use_id)
                        if block.tool_use_id in call.denied:
                            block = ToolResultBlock(
                                tool_use_id=block.tool_use_id,
                                content=call.denied[block.tool_use_id],
                                is_error=True,
                            )
                        else:
                            event = "PostToolUseFailure" if block.is_error else "PostToolUse"
                            payload = {
                                "tool_name": use.name,
                                "tool_input": use.input,
                                "tool_use_id": use.id,
                            }
                            if block.is_error:
                                payload["error"] = str(block.content)
                            else:
                                payload["tool_response"] = block.content
                            await run_hooks(hooks, event, payload, tool_name=use.name)
                    new_content.append(block)
                yield UserMessage(content=new_content, parent_tool_use_id=msg.parent_tool_use_id)
            elif isinstance(msg, ResultMessage):
                await run_hooks(hooks, "Stop", {"stop_hook_active": False})
                yield msg
            else:
                yield msg


class FakeClient:
    """Stands in for ``ClaudeSDKClient`` in ``Agent.session()`` tests:
    ``Agent(spec, client_factory=FakeClient.factory(runner))``."""

    def __init__(self, runner: ScriptedRunner, options: ClaudeAgentOptions) -> None:
        self.runner = runner
        self.options = options
        self._prompt: str | None = None
        self.connected = False

    @classmethod
    def factory(cls, runner: ScriptedRunner):
        return lambda options: cls(runner, options)

    async def connect(self) -> None:
        self.connected = True

    async def disconnect(self) -> None:
        self.connected = False

    async def query(self, prompt: str) -> None:
        self._prompt = prompt

    async def receive_response(self):
        async for msg in self.runner(prompt=self._prompt or "", options=self.options):
            yield msg

    async def interrupt(self) -> None:
        pass
