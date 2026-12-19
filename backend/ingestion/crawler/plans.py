"""Crawl plans: which sources a scheduled run crawls. A run only queues jobs (milliseconds)."""

from typing import Literal

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import enabled_sources
from ingestion.jobs import queue

Plan = Literal["notices", "pages", "full"]


# Queue one crawl job per source of the plan; the job url is "<plan>:<source_id>".
# The full plan covers every enabled source. Returns how many jobs were new (not already pending).
async def enqueue_plan(engine: AsyncEngine, plan: Plan) -> int:
    sources = await enabled_sources(engine)
    chosen = [source for source in sources if plan == "full" or source.crawl_plan == plan]
    queued = 0
    for source in chosen:
        job_id = await queue.enqueue(engine, "crawl", url=f"{plan}:{source.source_id}")
        queued += job_id is not None
    return queued
