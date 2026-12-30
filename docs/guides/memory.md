# Memory

Memory lets an agent keep facts, preferences and decisions **across runs**. agent-kit gives you a store interface, two implementations, tools for the model, and automatic recall.

## Turning it on

```python
from agent_kit import AgentSpec, FileMemoryStore

spec = AgentSpec(
    name="release-notes",
    instructions=context,
    memory=FileMemoryStore(".agent_memory"),
    memory_namespace="release-notes",   # default: the agent name
    auto_recall=5,                       # memories attached per turn; 0 disables
)
```

That one field gives the agent two things:

**Memory tools**

: `remember`, `recall` and `forget`, served as `mcp__memory__*` and pre-approved. The model decides what's worth keeping.

**Automatic recall**

: Before each turn, the store is searched with the user's message and the best matches are attached as a `<relevant_memories>` section. The model sees them without having to ask.

```mermaid
sequenceDiagram
    participant U as User
    participant H as UserPromptSubmit hook
    participant S as MemoryStore
    participant C as Claude
    U->>H: "Write notes for v1.5"
    H->>S: search(namespace, prompt)
    S-->>H: top 5 memories
    H->>C: prompt + <relevant_memories>
    C->>S: remember("Team prefers emoji-free notes")
    C-->>U: release notes
```

## Namespaces

Every record belongs to a namespace, and searches never cross namespaces. Choose the key by who should share memories:

| Namespace | Shares memories between |
|---|---|
| `"release-notes"` | All users of one agent |
| `f"release-notes:{team_id}"` | One team |
| `f"assistant:{user_id}"` | One user, across their sessions |

!!! danger "No customer data, PII or secrets in memory"
    Memories are replayed into prompts. The `remember` tool tells the model not to save secrets or personal data, but it's an instruction, not a filter. Choose namespaces and stores accordingly, and use a store with retention controls in production.

## Stores

| Store | Persistence | Use for |
|---|---|---|
| `InMemoryMemoryStore()` | Process lifetime | Tests, prototypes |
| `FileMemoryStore(root)` | One JSONL file per namespace | Local agents, single-process services |

`FileMemoryStore` writes atomically, but it isn't safe for several processes writing at once.

### Search quality

Both stores rank by keyword overlap, with plural folding and recency as a tie-break. That's enough for short factual memories. For semantic recall, implement a store backed by embeddings.

## Writing your own store

`MemoryStore` is a protocol with four async methods. Implement it over any database or vector store:

```python
from agent_kit import MemoryRecord, MemoryStore

class PgVectorMemoryStore:
    async def save(self, namespace: str, text: str, tags: list[str] | None = None) -> MemoryRecord: ...
    async def search(self, namespace: str, query: str, limit: int = 5) -> list[MemoryRecord]: ...
    async def list(self, namespace: str, limit: int = 50) -> list[MemoryRecord]: ...
    async def delete(self, namespace: str, memory_id: str) -> bool: ...

assert isinstance(PgVectorMemoryStore(), MemoryStore)   # runtime-checkable
```

## Memory versus sessions

| Need | Use |
|---|---|
| Continue *this* conversation | `agent.session()`, or `run(..., resume=session_id)` |
| Remember facts in *future* conversations | `memory=` |

Sessions carry the full transcript and are compacted when they grow. Memory carries a few distilled facts and stays small.
