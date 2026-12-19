"""Tests for crawl plans: one crawl job per source of the plan, never twice while pending."""

import pytest
from sqlalchemy import text

from app.corpus.public import SourceEntry, upsert_sources
from ingestion.crawler.plans import enqueue_plan


# A source entry with the given id and plan.
def entry(source_id: str, plan: str, enabled: bool = True) -> SourceEntry:
    return SourceEntry(
        source_id=source_id,
        base_url="https://iitj.ac.in/office-of-academics/en/",
        office="academics",
        crawl_plan=plan,
        seeds=["academics"],
        authority_default=1,
        enabled=enabled,
    )


@pytest.fixture
async def seeded(engine):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
    await upsert_sources(
        engine,
        [
            entry("news", "notices"),
            entry("site", "pages"),
            entry("people", "pages"),
            entry("off", "pages", enabled=False),
        ],
    )
    return engine


async def crawl_urls(engine) -> list[str]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("select url from jobs where stage = 'crawl' order by url")
        )
        return [row[0] for row in rows]


async def test_notices_plan_queues_only_notice_sources(seeded):
    assert await enqueue_plan(seeded, "notices") == 1
    assert await crawl_urls(seeded) == ["notices:news"]


async def test_pages_plan_queues_enabled_page_sources_only(seeded):
    assert await enqueue_plan(seeded, "pages") == 2
    assert await crawl_urls(seeded) == ["pages:people", "pages:site"]


async def test_full_plan_queues_every_enabled_source(seeded):
    assert await enqueue_plan(seeded, "full") == 3
    assert await crawl_urls(seeded) == ["full:news", "full:people", "full:site"]


async def test_calling_a_plan_twice_while_jobs_are_pending_adds_nothing(seeded):
    await enqueue_plan(seeded, "pages")
    assert await enqueue_plan(seeded, "pages") == 0
    assert len(await crawl_urls(seeded)) == 2
