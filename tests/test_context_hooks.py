import os

from agent_kit import ContextBuilder, block_sensitive_paths, block_tools, merge_hooks, truncate
from agent_kit.testing import additional_context, denial, run_hooks


def test_static_sections_render_in_order():
    ctx = ContextBuilder().add("Role", "A").add("Rules", "  B  ")
    assert ctx.system_prompt() == "# Role\n\nA\n\n# Rules\n\nB"


async def test_dynamic_sections_go_to_the_turn_not_the_system_prompt():
    async def today(prompt):
        return "2026-12-30"

    async def nothing(prompt):
        return None

    ctx = ContextBuilder().add("Role", "A").add_dynamic("Current date", today).add_dynamic("Empty", nothing)
    assert "2026" not in ctx.system_prompt()
    outs = await run_hooks(ctx.hooks(), "UserPromptSubmit", {"prompt": "hi"})
    assert additional_context(outs) == "<current_date>\n2026-12-30\n</current_date>"


def test_truncate_keeps_head_and_tail():
    text = "a" * 50 + "b" * 50
    out = truncate(text, max_chars=20)
    assert out.startswith("a" * 10) and out.endswith("b" * 10)
    assert "80 chars omitted" in out
    assert truncate("short", 20) == "short"


async def _pre(hooks, tool, tool_input):
    return denial(await run_hooks(hooks, "PreToolUse", {"tool_name": tool, "tool_input": tool_input, "tool_use_id": "t"}, tool_name=tool))


async def test_sensitive_paths_blocked():
    hooks = block_sensitive_paths()
    home = os.path.expanduser("~")
    assert await _pre(hooks, "Read", {"file_path": f"{home}/.ssh/id_rsa"})
    assert await _pre(hooks, "Read", {"file_path": "~/.aws/credentials"})
    assert await _pre(hooks, "Read", {"file_path": "/repo/app/.env"})
    assert await _pre(hooks, "Bash", {"command": "cat ~/.netrc | head"})
    assert await _pre(hooks, "Read", {"file_path": "/repo/README.md"}) is None
    assert await _pre(hooks, "Bash", {"command": "ls -la src/"}) is None


async def test_block_tools_and_merge():
    hooks = merge_hooks(block_tools(["Bash"]), block_sensitive_paths(), None)
    assert len(hooks["PreToolUse"]) == 2
    assert await _pre(hooks, "Bash", {"command": "echo hi"})
    assert await _pre(hooks, "Read", {"file_path": "/tmp/x"}) is None
