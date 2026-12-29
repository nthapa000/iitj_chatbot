"""The two plain searches over the live build: nearest vectors and keywords.

Fusion, cohort filters and boosts arrive with PR 4.1.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.retrieval.builds import open_builds
from app.retrieval.points import halfvec
from app.retrieval.sparse import idf, query_terms, sparsevec

LIVE = "(select index_version from index_versions where status = 'live')"
DENSE = f"""
    select chunk_id, version_id, 1 - (dense <=> cast(:vector as halfvec)) as score
    from index_points where index_version = {LIVE}
    order by dense <=> cast(:vector as halfvec) limit :limit
"""
# How many points the live build has, and how many of them hold each term of the question.
TOTAL = f"select count(*) from index_points where index_version = {LIVE}"
HOLDING = f"""
    select term, (select count(*) from index_points
                  where index_version = {LIVE} and terms @> array[term]) as holding
    from unnest(cast(:terms as integer[])) as term
"""
SPARSE = f"""
    select chunk_id, version_id, -(sparse <#> cast(:weights as sparsevec)) as score
    from index_points where index_version = {LIVE} and terms && cast(:terms as integer[])
    order by sparse <#> cast(:weights as sparsevec), chunk_id limit :limit
"""
# Keep reading the vector index until enough points of the live build are found.
TUNE = ("set local hnsw.ef_search = 100", "set local hnsw.iterative_scan = strict_order")


@dataclass(frozen=True)
class Hit:
    """One found chunk; a higher score is a better match."""

    chunk_id: UUID
    version_id: str
    score: float


# The points nearest to the question's vector, which must come from the model of the live build.
async def search_dense(
    engine: AsyncEngine, vector: list[float], embed_model: str, limit: int
) -> list[Hit]:
    async with engine.begin() as connection:
        live = (await open_builds(connection)).get("live")
        if live and live[1] != embed_model:
            raise ValueError(f"the index was built with {live[1]}, not {embed_model}")
        for setting in TUNE:
            await connection.execute(text(setting))
        values = {"vector": halfvec(vector), "limit": limit}
        rows = await connection.execute(text(DENSE), values)
        return [Hit(*row) for row in rows]


# The IDF weight of every term of the question that the index holds at all.
async def term_weights(connection: AsyncConnection, terms: list[int]) -> dict[int, float]:
    total = (await connection.execute(text(TOTAL))).scalar_one()
    rows = await connection.execute(text(HOLDING), {"terms": terms})
    return {term: idf(total, holding) for term, holding in rows if holding}


# The points that share words with the question, the rare words counting most.
async def search_sparse(engine: AsyncEngine, question: str, limit: int) -> list[Hit]:
    terms = query_terms(question)
    if not terms:
        return []
    async with engine.connect() as connection:
        weights = await term_weights(connection, terms)
        if not weights:
            return []
        values = {"weights": sparsevec(weights), "terms": list(weights), "limit": limit}
        rows = await connection.execute(text(SPARSE), values)
        return [Hit(*row) for row in rows]
