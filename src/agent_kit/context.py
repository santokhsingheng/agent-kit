"""Context management: what goes into the model's window, and in what order.

Two rules drive the design:

1. **Stable first, volatile last.** Prompt caching is a prefix match, so the
   system prompt is assembled from *static* sections (role, rules, domain
   knowledge) that never change between runs. Anything per-run (date, user,
   retrieved memories) goes in *dynamic* sections, which are delivered with
   the user turn through a ``UserPromptSubmit`` hook instead of the system
   prompt. Same agent, same cache prefix, every run.

2. **Budget large tool output.** Tools that can return a lot should say so
   with ``ToolAnnotations(maxResultSizeChars=...)``; the CLI then spills big
   results to a file with a preview. ``truncate`` is for tools that build
   their own text.

Long conversations are compacted automatically by the Claude Code harness; the
``PreCompact`` hook (see ``observability``) records when that happens.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

DynamicSection = Callable[[str], Awaitable[str | None]]
"""Called with the user's prompt; returns text to add for this turn, or None."""


@dataclass
class ContextBuilder:
    static_sections: list[tuple[str, str]] = field(default_factory=list)
    dynamic_sections: list[tuple[str, DynamicSection]] = field(default_factory=list)

    def add(self, title: str, body: str) -> "ContextBuilder":
        """A static section of the system prompt."""
        self.static_sections.append((title, body.strip()))
        return self

    def add_dynamic(self, title: str, fn: DynamicSection) -> "ContextBuilder":
        """A per-turn section, computed from the prompt and sent with the turn."""
        self.dynamic_sections.append((title, fn))
        return self

    def system_prompt(self) -> str:
        return "\n\n".join(f"# {title}\n\n{body}" for title, body in self.static_sections)

    async def turn_context(self, prompt: str) -> str:
        parts = []
        for title, fn in self.dynamic_sections:
            text = await fn(prompt)
            if text:
                parts.append(f"<{_tag(title)}>\n{text.strip()}\n</{_tag(title)}>")
        return "\n\n".join(parts)

    def hooks(self) -> dict:
        """``UserPromptSubmit`` hook that attaches the dynamic sections."""
        if not self.dynamic_sections:
            return {}
        from claude_agent_sdk import HookMatcher

        async def inject(input_data, tool_use_id, context):
            extra = await self.turn_context(input_data.get("prompt", ""))
            if not extra:
                return {}
            return {
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit",
                    "additionalContext": extra,
                }
            }

        return {"UserPromptSubmit": [HookMatcher(hooks=[inject])]}


def truncate(text: str, max_chars: int = 20_000, note: str = "output truncated") -> str:
    """Keep the head and tail of long text, with a marker Claude can see."""
    if len(text) <= max_chars:
        return text
    half = max_chars // 2
    dropped = len(text) - max_chars
    return f"{text[:half]}\n\n[... {note}: {dropped} chars omitted ...]\n\n{text[-half:]}"


def _tag(title: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in title.lower()).strip("_") or "context"
