"""The safety net of the index (D-071): queue what a missed job left undone, drop what left.

The normal path is clean, chunk, index. A version can still be missed: a second copy of a text
becomes the chosen one, a job was refused because one was already running, or it died.
"""

import logging

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import index_gaps
from app.retrieval.public import delete_versions, drop_old_builds, indexed_versions, live_build
from ingestion.jobs import queue

logger = logging.getLogger("askiitj.reconcile")


# Compare the corpus with the live build; safe to run at any time and any number of times.
async def reconcile(engine: AsyncEngine) -> None:
    live = await live_build(engine)
    gaps = await index_gaps(engine, live)
    for version_id in sorted(gaps.to_chunk):
        await queue.enqueue(engine, "chunk", version_id=version_id)
    for version_id in sorted(gaps.to_index):
        await queue.enqueue(engine, "index", version_id=version_id)
    stale = await indexed_versions(engine, live) - gaps.indexable if live else set()
    if stale:
        await delete_versions(engine, sorted(stale))
    dropped = await drop_old_builds(engine)
    logger.info(
        "reconciled",
        extra={
            "to_chunk": len(gaps.to_chunk),
            "to_index": len(gaps.to_index),
            "removed": len(stale),
            "dropped_builds": len(dropped),
        },
    )
