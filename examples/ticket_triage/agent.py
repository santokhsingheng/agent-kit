"""Example agent: classify a support ticket and set its priority.

Shows the full pattern: layered context, a custom toolset, structured output,
memory, and a factory the eval CLI can import.

    agent-kit eval examples.ticket_triage:build_agent \
        --cases examples/ticket_triage/evals/cases.jsonl
"""

from agent_kit import Agent, AgentConfig, AgentSpec, ContextBuilder, InMemoryMemoryStore

from .tools import triage_tools

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["billing", "outage", "bug", "how_to", "other"]},
        "priority": {"type": "string", "enum": ["p1", "p2", "p3"]},
        "summary": {"type": "string"},
    },
    "required": ["category", "priority", "summary"],
    "additionalProperties": False,
}

context = (
    ContextBuilder()
    .add(
        "Role",
        "You triage incoming support tickets for a SaaS product. Classify each ticket "
        "and assign a priority. You do not reply to the customer.",
    )
    .add(
        "Priority rules",
        """
- p1: service is down or data is at risk for an enterprise account.
- p2: a feature is broken with no workaround, or any outage on a non-enterprise plan.
- p3: questions, cosmetic issues, and requests.
When a ticket names an account ID, look it up before you set the priority.
""",
    )
)

spec = AgentSpec(
    name="ticket-triage",
    description="Classifies support tickets and sets priority.",
    instructions=context,
    toolsets=[triage_tools],
    output_schema=OUTPUT_SCHEMA,
)


def build_agent(config: AgentConfig | None = None, **kwargs) -> Agent:
    """Factory used by the app, the tests and ``agent-kit eval``."""
    return Agent(spec, config or AgentConfig.from_env(max_turns=8), **kwargs)


def build_agent_with_memory(store=None, **kwargs) -> Agent:
    from dataclasses import replace

    return Agent(replace(spec, memory=store or InMemoryMemoryStore()), **kwargs)
