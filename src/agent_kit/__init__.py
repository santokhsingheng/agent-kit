"""agent-kit: shared building blocks for Claude Agent SDK agents."""

from .agent import Agent, AgentSession, AgentSpec
from .config import AgentConfig, Provider
from .context import ContextBuilder, truncate
from .evals import EvalCase, EvalReport, EvalSuite, Grade, load_cases
from .hooks import block_sensitive_paths, block_tools, deny, merge_hooks
from .memory import FileMemoryStore, InMemoryMemoryStore, MemoryRecord, MemoryStore
from .observability import RunTracer, configure_logging, setup_tracing
from .result import AgentResult, ToolCall
from .tools import Toolset, call_tool, error_result, json_result, text_result, tool

__version__ = "0.1.0"

__all__ = [
    "Agent",
    "AgentConfig",
    "AgentResult",
    "AgentSession",
    "AgentSpec",
    "ContextBuilder",
    "EvalCase",
    "EvalReport",
    "EvalSuite",
    "FileMemoryStore",
    "Grade",
    "InMemoryMemoryStore",
    "MemoryRecord",
    "MemoryStore",
    "Provider",
    "RunTracer",
    "ToolCall",
    "Toolset",
    "block_sensitive_paths",
    "block_tools",
    "call_tool",
    "configure_logging",
    "deny",
    "error_result",
    "json_result",
    "load_cases",
    "merge_hooks",
    "setup_tracing",
    "text_result",
    "tool",
    "truncate",
]
