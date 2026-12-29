"""The `index` stage of the worker: one job brings the index up to date for one version.

Only text no build has a vector for is embedded, so running a job again or rebuilding costs nothing.
"""

import logging
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.corpus.public import IndexChunk, IndexEntry, get_index_entry, mark_indexed
from app.llm_gateway.public import embed
from app.retrieval.public import (
    Point,
    VersionFacts,
    delete_versions,
    input_sha,
    point_hashes,
    stored_vectors,
    writable_builds,
    write_points,
)
from ingestion.jobs import queue

logger = logging.getLogger("askiitj.index")


# The facts of a version as the index stores them (DESIGN section 7.2 gives `applies_to`).
def facts_of(entry: IndexEntry) -> VersionFacts:
    applies = entry.applies_to or {}
    return VersionFacts(
        version_id=entry.version_id,
        doc_id=entry.doc_id,
        doc_type=entry.doc_type,
        authority=entry.authority,
        status=entry.status,
        lang=entry.lang,
        title=entry.title,
        published=entry.published,
        programs=applies.get("programs") or None,
        mode=applies.get("mode") or None,
        enrolled_from=applies.get("enrolled_from"),
        enrolled_to=applies.get("enrolled_to"),
    )


# For each build, the chunks it has no vector for yet (new or changed text).
async def missing_chunks(engine: AsyncEngine, builds: list[str], entry: IndexEntry) -> dict:
    missing = {}
    for build in builds:
        known = await point_hashes(engine, build, entry.version_id)
        missing[build] = {
            c.chunk_id for c in entry.chunks if known.get(c.chunk_id) != input_sha(c.searched_text)
        }
    return missing


# A vector for every chunk some build lacks: copied if stored, else made now.
async def vectors_for(
    engine: AsyncEngine, model: str, chunks: list[IndexChunk]
) -> tuple[dict, int]:
    wanted = {c.chunk_id: input_sha(c.searched_text) for c in chunks}
    dense = await stored_vectors(engine, model, wanted)
    fresh = [c for c in chunks if c.chunk_id not in dense]
    vectors = await embed([c.searched_text for c in fresh]) if fresh else []
    dense |= {c.chunk_id: vector for c, vector in zip(fresh, vectors, strict=True)}
    return dense, len(fresh)


# Write the points of one version into every build; returns the number of new vectors.
async def write_entry(engine: AsyncEngine, builds: list[str], entry: IndexEntry, model: str) -> int:
    missing = await missing_chunks(engine, builds, entry)
    needed = set().union(*missing.values())
    wanted = [c for c in entry.chunks if c.chunk_id in needed]
    dense, embedded = await vectors_for(engine, model, wanted)
    for build in builds:
        points = [
            Point(
                c.chunk_id,
                c.kind,
                c.section_path,
                c.page,
                c.searched_text,
                dense[c.chunk_id] if c.chunk_id in missing[build] else None,
            )
            for c in entry.chunks
        ]
        await write_points(engine, build, facts_of(entry), points)
    return embedded


# Bring the index up to date for one version: add, change or remove its points.
async def index_one(engine: AsyncEngine, version_id: str, embed_model: str) -> int:
    entry = await get_index_entry(engine, version_id)
    if entry is None:
        await delete_versions(engine, [version_id])
        return 0
    builds = await writable_builds(engine, embed_model)
    embedded = await write_entry(engine, builds, entry, embed_model)
    # Retired while we were working? The kill switch may not have seen our points.
    if await get_index_entry(engine, version_id) is None:
        await delete_versions(engine, [version_id])
        return embedded
    await mark_indexed(engine, [c.chunk_id for c in entry.chunks], builds[0])
    return embedded


# Build the handler of the `index` stage.
def make_index_handler(
    engine: AsyncEngine, embed_model: str
) -> Callable[[queue.Job], Awaitable[None]]:
    async def handle(job: queue.Job) -> None:
        embedded = await index_one(engine, job.version_id or "", embed_model)
        logger.info("indexed", extra={"version": job.version_id, "embedded": embedded})

    return handle


# The handler configured from the app settings (what `make worker` registers).
def index_handler_from_settings(engine: AsyncEngine, settings: Settings):
    return make_index_handler(engine, settings.embed_model)
