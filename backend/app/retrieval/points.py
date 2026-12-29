"""The points of the index: one per chunk and build, written a version at a time."""

import hashlib
from dataclasses import asdict, dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.retrieval.sparse import passage_weights, sparsevec

FACTS = (
    "doc_id", "doc_type", "authority", "status", "lang", "programs", "mode", "enrolled_from",
    "enrolled_to", "published", "title", "kind", "section_path", "page",
)  # fmt: skip
COLUMNS = ("index_version", "chunk_id", "version_id", "input_sha", "dense", "sparse", "terms")
CASTS = {"dense": "cast(:dense as halfvec)", "sparse": "cast(:sparse as sparsevec)"}
UPSERT = (
    f"insert into index_points ({', '.join(COLUMNS + FACTS)}) "
    f"values ({', '.join(CASTS.get(name, ':' + name) for name in COLUMNS + FACTS)}) "
    "on conflict (index_version, chunk_id) do update set "
    + ", ".join(f"{name} = excluded.{name}" for name in COLUMNS[2:] + FACTS)
)
# A chunk whose text did not change keeps its vectors and only learns the new facts.
REFRESH = (
    "update index_points set "
    + ", ".join(f"{name} = :{name}" for name in FACTS)
    + " where index_version = :index_version and chunk_id = :chunk_id and ("
    # a row whose facts are the same is left alone: every rewrite takes room on the free plan
    + " or ".join(f"{name} is distinct from :{name}" for name in FACTS)
    + ")"
)
DELETE_VANISHED = """
    delete from index_points
    where index_version = :index_version and version_id = :version_id
      and chunk_id <> all(cast(:chunk_ids as uuid[]))
"""


@dataclass(frozen=True)
class VersionFacts:
    """What search filters on, the same for every chunk of a version (DESIGN section 9.2)."""

    version_id: str
    doc_id: str
    doc_type: str
    authority: int
    status: str
    lang: str | None
    title: str
    published: date | None = None
    programs: list[str] | None = None
    mode: list[str] | None = None
    enrolled_from: int | None = None
    enrolled_to: int | None = None


@dataclass(frozen=True)
class Point:
    """One chunk to index. `text` is what is searched; without `dense` the stored vectors stay."""

    chunk_id: UUID
    kind: str
    section_path: list[str] | None
    page: int | None
    text: str
    dense: list[float] | None = None


# The fingerprint of an indexed text: the same text needs no new vector.
def input_sha(passage: str) -> str:
    return hashlib.sha1(passage.encode(), usedforsecurity=False).hexdigest()


# The text form pgvector reads a dense vector from.
def halfvec(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.6g}" for value in vector) + "]"


# The bound values of one point.
def row_of(index_version: str, facts: VersionFacts, point: Point) -> dict:
    row = asdict(facts) | {
        "index_version": index_version,
        "chunk_id": point.chunk_id,
        "kind": point.kind,
        "section_path": point.section_path,
        "page": point.page,
    }
    if point.dense is not None:
        weights = passage_weights(point.text)
        row |= {"input_sha": input_sha(point.text), "dense": halfvec(point.dense)}
        row |= {"sparse": sparsevec(weights), "terms": list(weights)}
    return row


# Every change of the points gives the index a new state, so that nothing cached survives it.
BUMP_REVISION = "update index_versions set revision = revision + 1"


# Make the points of one version in one build exactly these, in one step.
async def write_points(
    engine: AsyncEngine, index_version: str, facts: VersionFacts, points: list[Point]
) -> None:
    fresh = [row_of(index_version, facts, p) for p in points if p.dense is not None]
    same = [row_of(index_version, facts, p) for p in points if p.dense is None]
    keys = {"index_version": index_version, "version_id": facts.version_id}
    async with engine.begin() as connection:
        await connection.execute(text("select pg_advisory_xact_lock(hashtext(:version_id))"), keys)
        ids = {"chunk_ids": [point.chunk_id for point in points]}
        await connection.execute(text(DELETE_VANISHED), keys | ids)
        if fresh:
            await connection.execute(text(UPSERT), fresh)
        if same:
            await connection.execute(text(REFRESH), same)
        await connection.execute(text(BUMP_REVISION))


# The fingerprint of every point a version has in a build.
async def point_hashes(engine: AsyncEngine, index_version: str, version_id: str) -> dict[UUID, str]:
    query = text(
        "select chunk_id, input_sha from index_points "
        "where index_version = :index_version and version_id = :version_id"
    )
    keys = {"index_version": index_version, "version_id": version_id}
    async with engine.connect() as connection:
        return dict((await connection.execute(query, keys)).all())


# The vectors some build of the same model already has for these unchanged texts, by chunk id.
async def stored_vectors(
    engine: AsyncEngine, embed_model: str, wanted: dict[UUID, str]
) -> dict[UUID, list[float]]:
    query = text(
        "select p.chunk_id, p.input_sha, cast(p.dense as real[]) as dense from index_points p "
        "join index_versions v on v.index_version = p.index_version "
        "where v.embed_model = :model and p.chunk_id = any(cast(:ids as uuid[]))"
    )
    values = {"model": embed_model, "ids": list(wanted)}
    async with engine.connect() as connection:
        rows = await connection.execute(query, values)
        return {
            row.chunk_id: list(row.dense) for row in rows if wanted[row.chunk_id] == row.input_sha
        }


# Remove these versions from every build; returns the number of points removed.
async def delete_versions(engine: AsyncEngine, version_ids: list[str]) -> int:
    statement = text("delete from index_points where version_id = any(:version_ids)")
    async with engine.begin() as connection:
        values = {"version_ids": list(version_ids)}
        removed = (await connection.execute(statement, values)).rowcount
        if removed:
            await connection.execute(text(BUMP_REVISION))
    return removed


# The versions that have points in a build.
async def indexed_versions(engine: AsyncEngine, index_version: str) -> set[str]:
    query = text("select distinct version_id from index_points where index_version = :name")
    async with engine.connect() as connection:
        return set((await connection.execute(query, {"name": index_version})).scalars())
