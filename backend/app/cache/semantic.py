"""Answers kept by the meaning of their question, in the `semcache` table (C13, p60)."""

import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

# An entry lives as long as the Redis ones.
FRESH = "created_at > now() - interval '24 hours'"
SAVE = """
    insert into semcache (key, scope, vector, entities, payload)
    values (:key, :scope, cast(:vector as halfvec), cast(:entities as text[]),
            cast(:payload as jsonb))
    on conflict (key) do update set vector = excluded.vector, entities = excluded.entities,
        payload = excluded.payload, created_at = now()
"""
PRUNE = f"delete from semcache where not ({FRESH})"
# The scope holds few rows, so the nearest one is found without a vector index.
FIND = f"""
    select payload from semcache
    where scope = :scope and entities = cast(:entities as text[]) and {FRESH}
      and 1 - (vector <=> cast(:vector as halfvec)) >= :threshold
    order by vector <=> cast(:vector as halfvec) limit 1
"""


def _written(vector: list[float]) -> str:
    return "[" + ",".join(map(str, vector)) + "]"


async def save_similar(
    engine: AsyncEngine,
    key: str,
    vector: list[float],
    payload: dict,
    *,
    scope: str,
    entities: list[str],
) -> None:
    values = {"key": key, "scope": scope, "vector": _written(vector), "entities": entities}
    async with engine.begin() as connection:
        await connection.execute(text(PRUNE))
        stored = json.dumps(payload, ensure_ascii=False)
        await connection.execute(text(SAVE), values | {"payload": stored})


# The answer to the nearest question of the same scope with the same entities, or None.
async def find_similar(
    engine: AsyncEngine, vector: list[float], threshold: float, *, scope: str, entities: list[str]
) -> dict | None:
    values = {"scope": scope, "entities": entities, "vector": _written(vector)}
    async with engine.connect() as connection:
        found = await connection.execute(text(FIND), values | {"threshold": threshold})
        return found.scalar_one_or_none()
