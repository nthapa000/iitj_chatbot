"""Every alert that is firing now: the answers, the queue and the crawl (PR 8.2.1)."""

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from app.chat.public import answer_alerts
from app.corpus.public import crawl_times
from app.shared.public import Alert, now
from ingestion.jobs import queue

# Longer than two runs can be apart; the hourly repeat limit stops the same news twice.
DEAD_WINDOW = timedelta(hours=1)
# How long after its last crawl a source counts as stale: notices are due every 15 minutes,
# pages every day, the full crawl every week.
STALE_AFTER = {
    "notices": timedelta(hours=1),
    "pages": timedelta(hours=48),
    "full": timedelta(days=14),
}


async def _job_alerts(engine: AsyncEngine) -> list[Alert]:
    dead = await queue.count_dead_since(engine, now() - DEAD_WINDOW)
    return [Alert("dead_jobs", f"{dead} jobs gave up", "R5")] if dead else []


# The sources whose pages matter most or change most often. One never crawled is left out.
async def _crawl_alerts(engine: AsyncEngine) -> list[Alert]:
    found = []
    for source in await crawl_times(engine):
        if source.authority != 1 and source.plan != "notices":
            continue
        age = now() - source.last_crawl_at
        if age > STALE_AFTER[source.plan]:
            detail = f"not crawled for {int(age.total_seconds() // 60)} minutes"
            found.append(Alert(f"stale_source:{source.source_id}", detail, "R5"))
    return found


async def firing_alerts(engine: AsyncEngine) -> list[Alert]:
    return [
        *await answer_alerts(engine),
        *await _job_alerts(engine),
        *await _crawl_alerts(engine),
    ]
