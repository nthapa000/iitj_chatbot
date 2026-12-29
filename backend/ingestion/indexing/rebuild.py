"""Blue-green rebuild of the index: fill a new build, check it, swap it in, keep the old one."""

import logging

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import forget_index_marks, index_gaps
from app.retrieval.public import (
    indexed_versions,
    live_build,
    live_model,
    roll_back,
    start_build,
    swap_builds,
    writable_builds,
)
from ingestion.indexing.handler import index_one

logger = logging.getLogger("askiitj.rebuild")

# The model name of the fake provider, which a shell without the EMBED_* settings gets.
FAKE_MODEL = "fake-embed"


# Nothing that can be searched now may be missing from the build that takes over.
async def check_build(engine: AsyncEngine, name: str, live: str | None) -> None:
    built = await indexed_versions(engine, name)
    if not built:
        raise ValueError(f"nothing was indexed into {name}; the live index stays")
    searchable = await indexed_versions(engine, live) if live else set()
    missing = searchable & (await index_gaps(engine, name)).indexable - built
    if missing:
        raise ValueError(f"{name} lacks {len(missing)} versions of the live index; not swapped")


# Build a new index from the chunks and swap it in; run again after a failure to go on.
# Before there is any index, the first build is the live one and is filled directly.
async def rebuild(engine: AsyncEngine, embed_model: str) -> str:
    if embed_model == FAKE_MODEL and await live_model(engine) not in (None, FAKE_MODEL):
        raise ValueError("the live index holds real vectors: set the EMBED_* settings first")
    if await live_build(engine) is None:
        name = (await writable_builds(engine, embed_model))[0]
    else:
        name = await start_build(engine, embed_model)
    versions = sorted((await index_gaps(engine, name)).indexable)
    for number, version_id in enumerate(versions, start=1):
        await index_one(engine, version_id, embed_model)
        if number % 200 == 0:
            logger.info("rebuilding", extra={"done": number, "of": len(versions)})
    live = await live_build(engine)
    await check_build(engine, name, None if live == name else live)
    if live != name:
        await swap_builds(engine)
        # A worker on the old model may have marked chunks this build never saw.
        await forget_index_marks(engine)
    return name


# Go back to the build before the last swap; the next housekeeping run re-checks every chunk.
async def undo(engine: AsyncEngine, embed_model: str) -> str:
    name = await roll_back(engine, embed_model)
    await forget_index_marks(engine)
    return name
