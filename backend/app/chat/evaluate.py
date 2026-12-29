"""One question answered for the eval suite: the real pipeline, with nothing stored (PR 5.4)."""

from dataclasses import dataclass, field

from app.chat import pipeline
from app.memory.public import Memory, Turn
from app.retrieval.public import Cohort


@dataclass(frozen=True)
class Answered:
    """What a student would be shown, and what it has to be checked against."""

    status: str
    text: str
    verified: bool = False
    passages: list[str] = field(default_factory=list)  # in prompt order, as the model saw them
    dated: list[str] = field(default_factory=list)  # publication dates and what code knows
    cited: list[int] = field(default_factory=list)
    cost_usd: float = 0.0
    ms: int = 0
    model: str | None = None
    tokens: dict = field(default_factory=dict)
    outage: bool = False  # no model could write the answer
    degraded: bool = False  # the search ran without one of its parts


# Answer a question with the earlier (question, answer) pairs given here instead of a memory.
async def answer_once(question: str, turns: list[tuple[str, str]], cohort: Cohort) -> Answered:
    memory = Memory([Turn(*turn) for turn in turns], "")
    started = pipeline.time.monotonic()
    prepared = await pipeline.prepare(question, None, None, cohort, memory)
    reply = await pipeline.finish(prepared)
    sources = [pipeline.source_of(passage) for passage in prepared.passages]
    cited = [item.n for item in reply.citations]
    return Answered(
        reply.status,
        reply.text,
        reply.verified,
        [source.text for source in sources],
        [*(sources[n - 1].published for n in cited), prepared.given],
        cited,
        reply.cost_usd,
        pipeline.elapsed_ms(started),
        reply.model,
        reply.tokens,
        reply.status == "could_not_verify" and reply.model is None,
        prepared.degraded,
    )
