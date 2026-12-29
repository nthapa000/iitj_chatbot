"""The rerank stage (C10): 30 candidates in, at most 6 passages out, or none, which is NOT_FOUND."""

import logging
from dataclasses import dataclass, replace

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.corpus.public import get_passages
from app.llm_gateway.public import rerank as score_passages
from app.retrieval.search import Hit
from app.shared.public import AppError, ErrorCode

log = logging.getLogger("askiitj.retrieval")


@dataclass(frozen=True)
class Ranked:
    """One passage for the answer: what was scored and what the reranker made of it."""

    hit: Hit
    doc_id: str
    text: str  # the header and the passage, as indexed
    score: float | None = None  # None when the reranker could not run


@dataclass(frozen=True)
class Reranked:
    """The passages, best first. None at all means NOT_FOUND."""

    passages: list[Ranked]
    degraded: bool = False  # the reranker could not run: this is the fused order, unchecked


# Each hit with its document and text. A chunk cut anew since it was indexed is left out.
async def candidates(engine: AsyncEngine, hits: list[Hit]) -> list[Ranked]:
    found = await get_passages(engine, [hit.chunk_id for hit in hits]) if hits else {}
    return [Ranked(hit, *found[hit.chunk_id]) for hit in hits if hit.chunk_id in found]


# The candidates best first by the reranker's score, or None when it cannot answer.
async def by_score(question: str, items: list[Ranked]) -> list[Ranked] | None:
    try:
        scores = await score_passages(question, [item.text for item in items])
    except AppError as error:
        if error.code != ErrorCode.UPSTREAM_UNAVAILABLE:
            raise
        return None
    scored = [replace(item, score=score) for item, score in zip(items, scores, strict=True)]
    return sorted(scored, key=lambda item: -item.score)


# The first `top_n`, with no more than `max_per_doc` from one document.
def diverse(items: list[Ranked], top_n: int, max_per_doc: int) -> list[Ranked]:
    taken: dict[str, int] = {}
    kept = []
    for item in items:
        if taken.get(item.doc_id, 0) < max_per_doc:
            taken[item.doc_id] = taken.get(item.doc_id, 0) + 1
            kept.append(item)
    return kept[:top_n]


# Note that nothing answered, without the student's words (the message log will hold the question).
def log_content_gap(items: list[Ranked]) -> None:
    best = items[0].score if items else None
    log.info("content gap", extra={"candidates": len(items), "best_score": best})


# Keep the best passages for a question. A weak best passage means there is no answer here.
async def rerank(
    engine: AsyncEngine, question: str, hits: list[Hit], settings: Settings
) -> Reranked:
    items = await candidates(engine, hits)
    scored = await by_score(question, items) if items else []
    degraded = scored is None
    ranked = items if degraded else scored
    too_weak = not degraded and ranked and ranked[0].score < settings.rerank_min_score
    if not ranked or too_weak:
        log_content_gap(ranked)
        return Reranked([], degraded)
    passages = diverse(ranked, settings.rerank_top_n, settings.rerank_max_per_doc)
    return Reranked(passages, degraded)
