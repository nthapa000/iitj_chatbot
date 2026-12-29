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

# Hours before a job that died is queued again, so that an outage or a bad input is not hammered.
DEAD_WAIT_HOURS = 6


# Compare the corpus with the live build; safe to run at any time and any number of times.
async def reconcile(engine: AsyncEngine) -> None:
    live = await live_build(engine)
    gaps = await index_gaps(engine, live)
    built = await indexed_versions(engine, live) if live else set()
    # Points can leave while the chunks keep their mark, so what the build holds counts too.
    to_index = gaps.to_index | (gaps.chunked - built)
    wanted = [("chunk", version_id) for version_id in sorted(gaps.to_chunk)]
    wanted += [("index", version_id) for version_id in sorted(to_index)]
    waiting = await queue.recently_dead(engine, DEAD_WAIT_HOURS)
    for stage, version_id in wanted:
        if (stage, version_id) not in waiting:
            await queue.enqueue(engine, stage, version_id=version_id)
    stale = built - gaps.indexable
    if stale:
        await delete_versions(engine, sorted(stale))
    dropped = await drop_old_builds(engine)
    logger.info(
        "reconciled",
        extra={
            "to_chunk": len(gaps.to_chunk),
            "to_index": len(to_index),
            "removed": len(stale),
            "dropped_builds": len(dropped),
        },
    )
