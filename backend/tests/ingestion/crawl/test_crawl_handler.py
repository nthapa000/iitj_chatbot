"""Tests for the crawl job handler: it runs one source's crawl and records that it did."""

from pathlib import Path

import pytest
import respx
from sqlalchemy import text

from app.corpus.public import SourceEntry, load_exclusions, upsert_sources
from ingestion.crawler.handler import crawler_user_agent, make_crawl_handler
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore

DATA = Path(__file__).resolve().parents[4] / "data"
BASE = "https://iitj.ac.in/office-of-academics/en/"
HTML = {"content-type": "text/html; charset=utf-8"}
SITEMAP = (DATA / "fixtures" / "iitj" / "sitemap_excerpt.xml").read_bytes()
SOURCE = SourceEntry(
    source_id="academics",
    base_url=BASE,
    office="academics",
    crawl_plan="pages",
    seeds=["Academic-Regulations"],
    authority_default=1,
)


@pytest.fixture
async def handler(engine, tmp_path):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
    await upsert_sources(engine, [SOURCE])
    return make_crawl_handler(
        engine,
        LocalObjectStore(tmp_path),
        load_exclusions(DATA / "sources" / "exclusions.yaml"),
        user_agent="AskIITJ-bot",
        min_interval_seconds=0,
        max_bytes=10_000,
    )


def job(url: str) -> queue.Job:
    return queue.Job(job_id=1, stage="crawl", version_id=None, url=url, attempts=1)


async def scalar(engine, sql: str):
    async with engine.connect() as connection:
        return (await connection.execute(text(sql))).scalar_one()


@respx.mock
async def test_handler_crawls_the_source_of_the_job_and_marks_it_crawled(handler, engine):
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    respx.get(BASE + "Academic-Regulations").respond(200, headers=HTML, content=b"<html>a</html>")
    await handler(job("pages:academics"))
    assert await scalar(engine, "select count(*) from document_versions") == 1
    assert await scalar(engine, "select last_crawl_at is not null from sources") is True


@respx.mock
async def test_a_crawl_that_read_nothing_does_not_count_as_crawled(handler, engine):
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    respx.get(BASE + "Academic-Regulations").respond(503)
    await handler(job("pages:academics"))
    assert await scalar(engine, "select last_crawl_at is null from sources") is True


@respx.mock
async def test_only_the_full_plan_reads_the_sitemap(handler):
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    sitemap = respx.get("https://iitj.ac.in/sitemap.xml").respond(
        200, headers={"content-type": "text/xml"}, content=SITEMAP
    )
    respx.get(BASE + "Academic-Regulations").respond(200, headers=HTML, content=b"<html>a</html>")
    respx.get(BASE + "academics").respond(200, headers=HTML, content=b"<html>b</html>")
    respx.get("https://iitj.ac.in/Office-Of-Academics/en/Fee-Structure").respond(
        200, headers=HTML, content=b"<html>c</html>"
    )
    await handler(job("pages:academics"))
    assert not sitemap.called
    await handler(job("full:academics"))
    assert sitemap.called


async def test_unknown_source_fails_the_job(handler):
    with pytest.raises(LookupError, match="nosuch"):
        await handler(job("pages:nosuch"))


async def test_job_without_a_plan_and_source_fails(handler):
    with pytest.raises(ValueError, match="plan:source_id"):
        await handler(job("https://iitj.ac.in/x"))


def test_user_agent_is_the_bot_name_alone_or_with_the_contact():
    assert crawler_user_agent("AskIITJ-bot", "") == "AskIITJ-bot"
    assert crawler_user_agent("AskIITJ-bot", "crawl@example.org") == (
        "AskIITJ-bot (+crawl@example.org)"
    )
