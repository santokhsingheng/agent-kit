"""Long-term memory: facts an agent keeps across runs.

Two ways an agent uses memory:

* **Tools** (``memory_toolset``): ``remember``, ``recall`` and ``forget``, so
  the model decides what is worth keeping and looks things up on demand.
* **Automatic recall** (``recall_section``): a ``ContextBuilder`` dynamic
  section that attaches the most relevant memories to each user turn.

Memories are namespaced (per agent, per user, per tenant; you choose the key)
so one store can serve many agents without leakage.

``MemoryStore`` is a protocol. ``FileMemoryStore`` (JSONL on local disk) and
``InMemoryMemoryStore`` ship with the kit; back it with a database or vector
store in production by implementing the four methods.

Do not store customer data, PII or secrets in agent memory. Memories are
replayed into prompts.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from .tools import Toolset, error_result, json_result, text_result, tool


@dataclass
class MemoryRecord:
    """One saved memory."""

    id: str
    namespace: str
    text: str
    tags: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)


@runtime_checkable
class MemoryStore(Protocol):
    """Interface for memory backends. Implement these four methods to plug in
    a database or vector store."""

    async def save(self, namespace: str, text: str, tags: list[str] | None = None) -> MemoryRecord: ...
    async def search(self, namespace: str, query: str, limit: int = 5) -> list[MemoryRecord]: ...
    async def list(self, namespace: str, limit: int = 50) -> list[MemoryRecord]: ...
    async def delete(self, namespace: str, memory_id: str) -> bool: ...


_WORD = re.compile(r"[a-z0-9]+")


def _norm(word: str) -> str:
    # Cheap plural folding so "outages" matches "outage".
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _tokens(text: str) -> set[str]:
    return {_norm(w) for w in _WORD.findall(text.lower()) if len(w) > 2}


def rank(records: list[MemoryRecord], query: str, limit: int) -> list[MemoryRecord]:
    """Keyword-overlap ranking with recency as tie-break. Swap for embeddings
    in a custom store when recall quality matters."""
    q = _tokens(query)
    scored = []
    for r in records:
        overlap = len(q & (_tokens(r.text) | {t.lower() for t in r.tags}))
        if overlap or not q:
            scored.append((overlap, r.created_at, r))
    scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
    return [r for _, _, r in scored[:limit]]


class InMemoryMemoryStore:
    """Process-local memory for tests and prototypes."""

    def __init__(self) -> None:
        self._data: dict[str, list[MemoryRecord]] = {}

    async def save(self, namespace, text, tags=None):
        rec = MemoryRecord(uuid.uuid4().hex[:12], namespace, text.strip(), list(tags or []))
        self._data.setdefault(namespace, []).append(rec)
        return rec

    async def search(self, namespace, query, limit=5):
        return rank(self._data.get(namespace, []), query, limit)

    async def list(self, namespace, limit=50):
        return sorted(self._data.get(namespace, []), key=lambda r: r.created_at, reverse=True)[:limit]

    async def delete(self, namespace, memory_id):
        items = self._data.get(namespace, [])
        before = len(items)
        self._data[namespace] = [r for r in items if r.id != memory_id]
        return len(self._data[namespace]) < before


class FileMemoryStore:
    """One JSONL file per namespace under ``root``. Fine for local agents and
    single-process services; not for concurrent writers across processes."""

    def __init__(self, root: str | Path = ".agent_memory") -> None:
        self.root = Path(root)
        self._lock = asyncio.Lock()

    def _path(self, namespace: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", namespace) or "default"
        return self.root / f"{safe}.jsonl"

    def _read(self, namespace: str) -> list[MemoryRecord]:
        path = self._path(namespace)
        if not path.exists():
            return []
        out = []
        for line in path.read_text().splitlines():
            if line.strip():
                out.append(MemoryRecord(**json.loads(line)))
        return out

    def _write(self, namespace: str, records: list[MemoryRecord]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._path(namespace)
        tmp = path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(asdict(r)) + "\n" for r in records))
        tmp.replace(path)

    async def save(self, namespace, text, tags=None):
        async with self._lock:
            records = self._read(namespace)
            rec = MemoryRecord(uuid.uuid4().hex[:12], namespace, text.strip(), list(tags or []))
            records.append(rec)
            self._write(namespace, records)
            return rec

    async def search(self, namespace, query, limit=5):
        return rank(self._read(namespace), query, limit)

    async def list(self, namespace, limit=50):
        return sorted(self._read(namespace), key=lambda r: r.created_at, reverse=True)[:limit]

    async def delete(self, namespace, memory_id):
        async with self._lock:
            records = self._read(namespace)
            kept = [r for r in records if r.id != memory_id]
            if len(kept) == len(records):
                return False
            self._write(namespace, kept)
            return True


def memory_toolset(store: MemoryStore, namespace: str, server: str = "memory") -> Toolset:
    """The ``remember``, ``recall`` and ``forget`` tools over one namespace."""
    @tool(
        "remember",
        "Save a durable fact, preference or decision for future conversations. "
        "Save one self-contained fact per call. Never save secrets or personal data.",
        {"text": str, "tags": list[str]},
    )
    async def remember(args):
        text = (args.get("text") or "").strip()
        if not text:
            return error_result("text is required")
        rec = await store.save(namespace, text, args.get("tags") or [])
        return text_result(f"Saved memory {rec.id}.")

    @tool(
        "recall",
        "Search saved memories relevant to a query.",
        {"query": str, "limit": int},
    )
    async def recall(args):
        hits = await store.search(namespace, args.get("query", ""), int(args.get("limit") or 5))
        if not hits:
            return text_result("No matching memories.")
        return json_result([{"id": r.id, "text": r.text, "tags": r.tags} for r in hits])

    @tool("forget", "Delete a saved memory by id when it is wrong or outdated.", {"id": str})
    async def forget(args):
        ok = await store.delete(namespace, args.get("id", ""))
        return text_result("Deleted.") if ok else error_result("No memory with that id.")

    return Toolset(server, [remember, recall, forget])


def recall_section(store: MemoryStore, namespace: str, limit: int = 5):
    """A ``ContextBuilder`` dynamic section with memories relevant to the turn."""

    async def section(prompt: str) -> str | None:
        hits = await store.search(namespace, prompt, limit)
        if not hits:
            return None
        return "\n".join(f"- [{r.id}] {r.text}" for r in hits)

    return section
