"""The `crawl` stage of the worker: one job crawls one source ("<plan>:<source_id>")."""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import get_args

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.corpus.public import (
    Exclusions,
    SourceEntry,
    enabled_sources,
    load_exclusions,
    mark_crawled,
)
from ingestion.crawler.client import build_client
from ingestion.crawler.fetcher import PoliteFetcher
from ingestion.crawler.frontier import (
    DEFAULT_MAX_DEPTH,
    DEFAULT_MAX_URLS,
    FOLLOWED_OUTCOMES,
    CrawlReport,
    crawl_source,
)
from ingestion.crawler.plans import Plan
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore

BYTES_PER_MB = 1024 * 1024
EXCLUSIONS_FILE = Path(__file__).resolve().parents[3] / "data" / "sources" / "exclusions.yaml"
logger = logging.getLogger("askiitj.crawl")


# The user agent names the bot and, when we have one, a contact the site owners can write to.
def crawler_user_agent(name: str, contact: str) -> str:
    return f"{name} (+{contact})" if contact else name


# Crawl one source with a fresh polite client; record it as crawled if any page was read.
async def crawl_one_source(
    engine: AsyncEngine,
    store: LocalObjectStore,
    exclusions: Exclusions,
    source: SourceEntry,
    *,
    user_agent: str,
    min_interval_seconds: float,
    max_bytes: int,
    use_sitemap: bool = False,
    max_urls: int = DEFAULT_MAX_URLS,
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> CrawlReport:
    async with build_client() as client:
        fetcher = PoliteFetcher(
            client,
            user_agent=user_agent,
            min_interval_seconds=min_interval_seconds,
            max_bytes=max_bytes,
        )
        report = await crawl_source(
            engine,
            fetcher,
            store,
            source,
            exclusions,
            max_urls=max_urls,
            max_depth=max_depth,
            use_sitemap=use_sitemap,
        )
    # A site that is down or blocks us must go stale, so that the alert names it.
    if any(report.counts[outcome.value] for outcome in FOLLOWED_OUTCOMES):
        await mark_crawled(engine, source.source_id)
    return report


# Build the handler the worker runs for crawl jobs.
def make_crawl_handler(
    engine: AsyncEngine,
    store: LocalObjectStore,
    exclusions: Exclusions,
    *,
    user_agent: str,
    min_interval_seconds: float,
    max_bytes: int,
) -> Callable[[queue.Job], Awaitable[None]]:
    # Crawl the source named in the job; the full plan also reads the sitemap.
    async def handle(job: queue.Job) -> None:
        plan, _, source_id = (job.url or "").partition(":")
        if plan not in get_args(Plan):
            raise ValueError(f"crawl job url must be plan:source_id, got {job.url!r}")
        sources = {source.source_id: source for source in await enabled_sources(engine)}
        if source_id not in sources:
            raise LookupError(f"no enabled source {source_id}")
        report = await crawl_one_source(
            engine,
            store,
            exclusions,
            sources[source_id],
            user_agent=user_agent,
            min_interval_seconds=min_interval_seconds,
            max_bytes=max_bytes,
            use_sitemap=plan == "full",
        )
        logger.info(
            "crawl finished",
            extra={"plan": plan, "source": source_id, "counts": dict(report.counts)},
        )
        for failure in report.failures:
            logger.warning("crawl failure", extra={"source": source_id, "detail": failure})

    return handle


# The handler configured from the app settings (what `make worker` registers).
def crawl_handler_from_settings(engine: AsyncEngine, settings: Settings):
    return make_crawl_handler(
        engine,
        LocalObjectStore(Path(settings.blob_local_dir)),
        load_exclusions(EXCLUSIONS_FILE),
        user_agent=crawler_user_agent(settings.crawler_user_agent, settings.crawler_contact),
        min_interval_seconds=1 / settings.crawler_rate_per_sec,
        max_bytes=settings.crawler_max_file_mb * BYTES_PER_MB,
    )
