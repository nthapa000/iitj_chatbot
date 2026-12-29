"""A passage, a memory that records and a reader of the event stream, for the chat tests."""

import asyncio
import json
from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from app.corpus.public import Context, RuleSet
from app.memory.public import Memory

PASSAGE = Context(
    UUID(int=1),
    "PG Regulations",
    "6.3 Attendance",
    14,
    date(2023, 2, 20),
    "https://iitj.ac.in/r.pdf",
    "A student needs 75% attendance.",
    frozenset({UUID(int=1)}),
)


class Remembered:
    """Stands in for the Redis memory and records what the chat stores."""

    def __init__(self) -> None:
        self.stored: list[tuple] = []
        self.summarised: list[bool] = []  # whether each exchange might renew the summary
        self.turns: list = []
        self.exchanges: list = []
        self.owners: dict[str, str] = {}
        self.broken = False  # the log cannot be asked whose a conversation is

    async def load(self, conversation_id: str) -> Memory:
        return Memory(self.turns, "")

    async def append(
        self, conversation_id: str, question: str, answer: str, may_summarise: bool = True
    ) -> None:
        self.summarised.append(may_summarise)
        self.stored.append((question, answer))

    async def keep_summary(self, conversation_id: str, summary: str) -> None:
        return None

    async def recent_turns(self, conversation_id: str) -> list:
        return []

    async def record_exchange(self, exchange) -> None:
        self.exchanges.append(exchange)

    async def owner_of(self, engine, conversation_id: str) -> str | None:
        if self.broken:
            raise OSError("database unreachable")
        return self.owners.get(conversation_id)


# Read one streamed response and split it into (event name, parsed data) pairs.
def read_events(client: TestClient, body: dict) -> tuple[list[tuple[str, dict]], object]:
    with client.stream("POST", "/v1/chat", json=body) as response:
        text = "".join(response.iter_text())
    events = []
    for block in filter(None, text.split("\n\n")):
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events, response


class Index:
    """What the cache asks of the index and the corpus: its state and the passages that remain."""

    def __init__(self) -> None:
        self.state: str | None = "v1.1"
        self.gone = False
        self.rules: RuleSet | None = None
        self.stalled = False

    async def live_state(self, engine) -> str | None:
        return self.state

    async def rules_for(self, engine, cohort) -> RuleSet | None:
        return self.rules

    async def get_contexts(self, engine, ids, max_tokens):
        if self.stalled:
            await asyncio.sleep(5)
        return [] if self.gone else [PASSAGE]
