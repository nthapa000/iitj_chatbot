"""Run the search of a logged answer again, to see what has changed since (G7)."""

from dataclasses import dataclass

from app.chat import log as message_log
from app.chat import pipeline
from app.retrieval.public import Cohort, live_build


@dataclass(frozen=True)
class Replayed:
    """A logged answer beside what the same search finds now."""

    question: str
    answer: str
    status: str
    index_then: str | None
    index_now: str | None
    then: list[str]  # chunk ids, in passage order
    now: list[str]


# None for an answer id that was never logged.
async def replay(answer_id: str) -> Replayed | None:
    engine = pipeline.get_engine()
    stored = await message_log.read(engine, answer_id)
    if stored is None:
        return None
    row, chunks = stored
    now = []
    # A greeting or a clarifying question was never searched; "nothing found" was.
    if chunks or row["status"] == "not_found":
        passages, _, _ = await pipeline.find_passages(row["question"], Cohort(**row["cohort_used"]))
        now = [str(passage.chunk_id) for passage in passages]
    return Replayed(
        row["question"],
        row["answer"],
        row["status"],
        row["index_version"],
        await live_build(engine),
        chunks,
        now,
    )
