"""Search for a student: meaning and keywords joined, inside the rules they follow (C9)."""

import asyncio
import logging
from dataclasses import dataclass, replace

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import resolve_rules
from app.llm_gateway.public import embed
from app.retrieval.filters import Cohort, student_filter
from app.retrieval.fusion import boost, rrf
from app.retrieval.search import Hit, search_dense, search_sparse
from app.shared.public import AppError, ErrorCode, today

# DESIGN section 13.
TOP_EACH = 50
TOP_FUSED = 30

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Found:
    """The passages for the reranker, best first, and the two lists they came from."""

    hits: list[Hit]
    dense: list[Hit]
    sparse: list[Hit]
    degraded: bool = False  # meaning search could not run, so these are keyword results only


# The documents of the regulation and amendments a student follows, or None when we cannot tell.
# This is part of the search so that no caller can leave it out.
async def rule_versions(engine: AsyncEngine, cohort: Cohort | None) -> list[str] | None:
    if cohort is None or not cohort.program or not cohort.joined:
        return None
    rules = await resolve_rules(engine, cohort.program, cohort.joined, today())
    followed = [rules.base, *rules.amendments, *rules.upcoming]
    return [rule.version_id for rule in followed if rule and rule.version_id]


# What may answer this student, as the condition the two plain searches take.
async def student_where(engine: AsyncEngine, cohort: Cohort | None) -> tuple[str, dict]:
    return student_filter(cohort, await rule_versions(engine, cohort))


# Meaning search, or None when the embedding service cannot answer.
async def by_meaning(
    engine: AsyncEngine, question: str, embed_model: str, where: tuple[str, dict]
) -> list[Hit] | None:
    try:
        (vector,) = await embed([question])
    except AppError as error:
        if error.code != ErrorCode.UPSTREAM_UNAVAILABLE:
            raise
        log.warning("embedding unavailable: searching by keywords only")
        return None
    return await search_dense(engine, vector, embed_model, TOP_EACH, where)


# Join the two lists by rank, add the boosts and keep the best.
def fuse(dense: list[Hit], sparse: list[Hit], limit: int) -> list[Hit]:
    hits = {hit.chunk_id: hit for hit in dense + sparse}
    scores = rrf([[hit.chunk_id for hit in dense], [hit.chunk_id for hit in sparse]])
    fused = [replace(hits[chunk_id], score=score) for chunk_id, score in scores.items()]
    return boost(fused, today())[:limit]


# The best passages this student may be answered from. An empty list means NOT_FOUND.
async def search(
    engine: AsyncEngine,
    question: str,
    cohort: Cohort | None,
    embed_model: str,
    limit: int = TOP_FUSED,
) -> Found:
    where = await student_where(engine, cohort)
    dense, sparse = await asyncio.gather(
        by_meaning(engine, question, embed_model, where),
        search_sparse(engine, question, TOP_EACH, where),
    )
    return Found(fuse(dense or [], sparse, limit), dense or [], sparse, degraded=dense is None)
