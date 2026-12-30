"""Hook composition and reusable guardrails.

The SDK takes ``hooks: dict[event, list[HookMatcher]]``. Each concern in the
kit (tracing, memory, context, guardrails) produces such a dict; ``merge_hooks``
combines them so concerns stay independent.
"""

from __future__ import annotations

import fnmatch
import os
import re
from collections.abc import Iterable
from typing import Any

from claude_agent_sdk import HookMatcher

HookMap = dict[str, list[HookMatcher]]


def merge_hooks(*maps: HookMap | None) -> HookMap:
    merged: HookMap = {}
    for m in maps:
        for event, matchers in (m or {}).items():
            merged.setdefault(event, []).extend(matchers)
    return merged


def deny(reason: str) -> dict[str, Any]:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


# Paths no agent should read or write. Mirrors common org security policy.
DEFAULT_SENSITIVE_PATHS = [
    "~/.ssh/*",
    "~/.aws/credentials",
    "~/.aws/config",
    "~/.netrc",
    "~/.config/gcloud/*",
    "~/.config/anthropic/*",
    "*/.env",
    "*/.env.*",
    "*/secrets/*",
    "*.pem",
    "*.key",
]

_PATH_KEYS = ("file_path", "path", "notebook_path")


def block_sensitive_paths(patterns: Iterable[str] = DEFAULT_SENSITIVE_PATHS) -> HookMap:
    """Deny file tools and shell commands that touch credential files."""
    expanded = [os.path.expanduser(p) for p in patterns]

    def hits(path: str) -> bool:
        full = os.path.abspath(os.path.expanduser(path))
        return any(fnmatch.fnmatch(full, p) or fnmatch.fnmatch(path, p) for p in expanded)

    async def check(input_data, tool_use_id, context):
        tool_input = input_data.get("tool_input") or {}
        for key in _PATH_KEYS:
            value = tool_input.get(key)
            if isinstance(value, str) and hits(value):
                return deny(f"Access to {value} is blocked by policy.")
        command = tool_input.get("command")
        if isinstance(command, str):
            for token in re.split(r"[\s;|&<>'\"=]+", command):
                if token and ("/" in token or token.startswith((".", "~"))) and hits(token):
                    return deny(f"Command touches a blocked path ({token}).")
        return {}

    return {"PreToolUse": [HookMatcher(matcher=None, hooks=[check])]}


def block_tools(names: Iterable[str], reason: str = "Tool is disabled for this agent.") -> HookMap:
    """Deny specific tools at runtime (belt and braces over ``disallowed_tools``)."""
    blocked = set(names)

    async def check(input_data, tool_use_id, context):
        if input_data.get("tool_name") in blocked:
            return deny(reason)
        return {}

    return {"PreToolUse": [HookMatcher(hooks=[check])]}
