import pytest

from agent_kit import FileMemoryStore, InMemoryMemoryStore, call_tool
from agent_kit.memory import memory_toolset, recall_section


@pytest.fixture(params=["memory", "file"])
def store(request, tmp_path):
    return InMemoryMemoryStore() if request.param == "memory" else FileMemoryStore(tmp_path / "mem")


async def test_save_search_delete(store):
    a = await store.save("ns", "Customer prefers weekly summary emails", ["prefs"])
    await store.save("ns", "Deploys are frozen during quarter close")
    await store.save("other", "weekly summary for another agent")

    hits = await store.search("ns", "what summary cadence does the customer want?")
    assert hits[0].id == a.id
    assert all(h.namespace == "ns" for h in hits)
    assert len(await store.list("ns")) == 2

    assert await store.delete("ns", a.id) is True
    assert await store.delete("ns", a.id) is False
    assert len(await store.list("ns")) == 1


async def test_file_store_persists(tmp_path):
    await FileMemoryStore(tmp_path).save("agent/one", "persist me")
    again = FileMemoryStore(tmp_path)
    assert [r.text for r in await again.list("agent/one")] == ["persist me"]


async def test_memory_tools_round_trip():
    store = InMemoryMemoryStore()
    ts = memory_toolset(store, "ns")
    remember, recall, forget = ts.tools
    assert ts.tool_names == ["mcp__memory__remember", "mcp__memory__recall", "mcp__memory__forget"]

    assert (await call_tool(remember, {"text": ""}))["is_error"]
    await call_tool(remember, {"text": "Billing questions go to finance-ops", "tags": ["routing"]})
    out = await call_tool(recall, {"query": "who handles billing?"})
    assert "finance-ops" in out["content"][0]["text"]

    rec = (await store.list("ns"))[0]
    assert "Deleted" in (await call_tool(forget, {"id": rec.id}))["content"][0]["text"]


async def test_recall_section():
    store = InMemoryMemoryStore()
    await store.save("ns", "Escalate outages to the on-call SRE")
    section = recall_section(store, "ns")
    assert "on-call" in await section("there is an outage")
    assert await section("zzz qqq") is None
