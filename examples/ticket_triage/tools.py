"""Tools for the triage agent. The data is synthetic; swap in a real client."""

from agent_kit import Toolset, error_result, json_result, tool

# Synthetic fixtures only. Never put real customer data in code.
_ACCOUNTS = {
    "ACME-001": {"plan": "enterprise", "open_incidents": 1, "sla_hours": 4},
    "ACME-002": {"plan": "starter", "open_incidents": 0, "sla_hours": 48},
}


@tool(
    "lookup_account",
    "Look up a customer account's plan, SLA and open incident count by account ID.",
    {"account_id": str},
)
async def lookup_account(args):
    account = _ACCOUNTS.get(args.get("account_id", "").upper())
    if account is None:
        return error_result(f"No account {args.get('account_id')!r}. Ask the user for a valid ID.")
    return json_result(account)


triage_tools = Toolset("triage", [lookup_account])
