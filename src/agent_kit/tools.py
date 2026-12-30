"""Custom tools: a thin layer over the SDK's ``@tool`` + in-process MCP server.

A ``Toolset`` bundles tools under one MCP server name and knows the
``mcp__<server>__<tool>`` names Claude sees, so agents can allow-list them
without string juggling.

    @tool("lookup_order", "Look up an order by ID", {"order_id": str})
    async def lookup_order(args):
        return text_result(json.dumps(await orders.get(args["order_id"])))

    orders_tools = Toolset("orders", [lookup_order])
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from claude_agent_sdk import SdkMcpTool, create_sdk_mcp_server, tool

__all__ = ["Toolset", "tool", "text_result", "json_result", "error_result", "call_tool"]


def text_result(text: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}]}


def json_result(data: Any) -> dict[str, Any]:
    return text_result(json.dumps(data, default=str, indent=2))


def error_result(message: str) -> dict[str, Any]:
    """A tool failure Claude can read and recover from (``is_error``)."""
    return {"content": [{"type": "text", "text": message}], "is_error": True}


async def call_tool(t: SdkMcpTool[Any], args: dict[str, Any]) -> dict[str, Any]:
    """Invoke a tool handler directly. Use in unit tests."""
    return await t.handler(args)


@dataclass
class Toolset:
    server: str
    tools: list[SdkMcpTool[Any]] = field(default_factory=list)
    version: str = "1.0.0"

    @property
    def tool_names(self) -> list[str]:
        """Fully qualified names, as used in ``allowed_tools`` and hooks."""
        return [f"mcp__{self.server}__{t.name}" for t in self.tools]

    def server_config(self):
        return create_sdk_mcp_server(name=self.server, version=self.version, tools=self.tools)
