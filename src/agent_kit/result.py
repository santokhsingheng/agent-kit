"""A run's outcome, distilled from the SDK message stream."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    Message,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)


@dataclass
class ToolCall:
    """One tool call in a run, joined with its result."""

    id: str
    name: str
    input: dict[str, Any]
    output: Any = None
    is_error: bool = False


@dataclass
class AgentResult:
    """What evals, tests and traces need from one run."""

    text: str
    tool_calls: list[ToolCall]
    messages: list[Message]
    session_id: str | None = None
    is_error: bool = False
    stop_reason: str | None = None
    num_turns: int = 0
    duration_ms: int = 0
    cost_usd: float | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    structured_output: Any = None
    errors: list[str] = field(default_factory=list)

    @property
    def tool_names(self) -> list[str]:
        return [c.name for c in self.tool_calls]

    def called(self, tool_name: str) -> bool:
        """True if a tool was called. Matches the full ``mcp__server__tool``
        name or just its last segment."""
        return any(n == tool_name or n.split("__")[-1] == tool_name for n in self.tool_names)

    @property
    def input_tokens(self) -> int:
        u = self.usage
        return int(
            u.get("input_tokens", 0)
            + u.get("cache_read_input_tokens", 0)
            + u.get("cache_creation_input_tokens", 0)
        )

    @property
    def output_tokens(self) -> int:
        return int(self.usage.get("output_tokens", 0))

    @classmethod
    def from_messages(cls, messages: list[Message]) -> "AgentResult":
        calls: dict[str, ToolCall] = {}
        texts: list[str] = []
        final: ResultMessage | None = None

        for msg in messages:
            if isinstance(msg, AssistantMessage):
                # Sub-agent chatter carries a parent_tool_use_id; keep only the
                # top-level agent's words in ``text``.
                for block in msg.content:
                    if isinstance(block, TextBlock) and msg.parent_tool_use_id is None:
                        texts.append(block.text)
                    elif isinstance(block, ToolUseBlock):
                        calls[block.id] = ToolCall(block.id, block.name, dict(block.input))
            elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                for block in msg.content:
                    if isinstance(block, ToolResultBlock) and block.tool_use_id in calls:
                        call = calls[block.tool_use_id]
                        call.output = block.content
                        call.is_error = bool(block.is_error)
            elif isinstance(msg, ResultMessage):
                final = msg

        if final is None:
            return cls(
                text="\n".join(texts),
                tool_calls=list(calls.values()),
                messages=messages,
                is_error=True,
                errors=["stream ended without a ResultMessage"],
            )

        return cls(
            # Prefer the CLI's own final result text; fall back to the last
            # assistant text when it is absent (e.g. error subtypes).
            text=final.result if final.result is not None else (texts[-1] if texts else ""),
            tool_calls=list(calls.values()),
            messages=messages,
            session_id=final.session_id,
            is_error=final.is_error,
            stop_reason=final.stop_reason,
            num_turns=final.num_turns,
            duration_ms=final.duration_ms,
            cost_usd=final.total_cost_usd,
            usage=dict(final.usage or {}),
            structured_output=final.structured_output,
            errors=list(final.errors or []),
        )
