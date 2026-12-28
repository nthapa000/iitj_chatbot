"""Tests for crawl_url: a 304 or an unchanged hash costs nothing, a new hash queues a parse job."""

import httpx
import pytest
import respx
from sqlalchemy import text

from app.corpus.public import SourceEntry, upsert_sources
from ingestion.crawler.change import CrawlOutcome, crawl_url
from ingestion.crawler.fetcher import PoliteFetcher
from ingestion.objectstore import LocalObjectStore

URL = "https://iitj.ac.in/academics/en/regulations"
PDF_URL = "https://iitj.ac.in/PageImages/Gallery/03-2025/Circular-639069505324012724.pdf"
HTML = {"content-type": "text/html; charset=utf-8", "etag": '"e1"'}
SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["regulations"],
    authority_default=2,
)


@pytest.fixture
async def setup(engine, tmp_path):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
        await connection.execute(text("truncate jobs restart identity"))
    await upsert_sources(engine, [SOURCE])

    async def no_sleep(_: float) -> None:
        return None

    async with httpx.AsyncClient() as client:
        fetcher = PoliteFetcher(
            client,
            user_agent="AskIITJ-bot",
            min_interval_seconds=0,
            max_bytes=10_000,
            sleep=no_sleep,
        )
        yield engine, fetcher, LocalObjectStore(tmp_path)


async def scalar(engine, sql: str):
    async with engine.connect() as connection:
        return (await connection.execute(text(sql))).scalar_one()


@respx.mock
async def test_new_file_is_stored_versioned_and_a_parse_job_is_queued(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    respx.get(URL).respond(200, headers=HTML, content=b"<html><title>Regs</title></html>")
    result = await crawl_url(engine, fetcher, store, SOURCE, URL)
    assert result.outcome is CrawlOutcome.NEW_VERSION
    assert store.exists(result.raw_uri)
    assert await scalar(engine, "select count(*) from document_versions") == 1
    assert await scalar(engine, "select stage from jobs") == "parse"
    assert await scalar(engine, "select version_id from jobs") == result.version_id


@respx.mock
async def test_second_crawl_sends_the_etag_and_a_304_changes_nothing(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    route = respx.get(URL)
    route.side_effect = [
        httpx.Response(200, headers=HTML, content=b"<html>a</html>"),
        httpx.Response(304),
    ]
    await crawl_url(engine, fetcher, store, SOURCE, URL)
    second = await crawl_url(engine, fetcher, store, SOURCE, URL)
    assert second.outcome is CrawlOutcome.UNCHANGED_304
    assert route.calls.last.request.headers["if-none-match"] == '"e1"'
    assert await scalar(engine, "select count(*) from document_versions") == 1
    assert await scalar(engine, "select count(*) from jobs") == 1


# The site can put an older file back; it must become the current version again.
@respx.mock
async def test_an_older_file_that_comes_back_is_cleaned_again(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    pages = [b"<html>a</html>", b"<html>b</html>", b"<html>a</html>"]
    respx.get(URL).side_effect = [httpx.Response(200, headers=HTML, content=p) for p in pages]
    results = [await crawl_url(engine, fetcher, store, SOURCE, URL) for _ in pages]
    assert results[2].version_id == results[0].version_id
    clean = "select version_id from jobs where stage = 'clean'"
    assert await scalar(engine, clean) == results[0].version_id


def pdf(content: bytes) -> httpx.Response:
    headers = {"content-type": "application/pdf", "etag": f'"{content.decode()}"'}
    return httpx.Response(200, headers=headers, content=content)


# Files A, B, A: the next request must ask about A, or a 304 for B would leave A in the index.
@respx.mock
async def test_the_etag_belongs_to_the_file_that_was_seen_last(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    route = respx.get(PDF_URL)
    route.side_effect = [pdf(b"A"), pdf(b"B"), pdf(b"A"), httpx.Response(304)]
    results = [await crawl_url(engine, fetcher, store, SOURCE, PDF_URL) for _ in range(4)]
    assert route.calls.last.request.headers["if-none-match"] == '"A"'
    assert results[3].version_id == results[0].version_id


# A short outage may answer 404 twice; the same file must be searchable again afterwards.
@respx.mock
async def test_a_file_that_returns_after_two_404s_is_current_again(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    route = respx.get(PDF_URL)
    route.side_effect = [pdf(b"A"), httpx.Response(404), httpx.Response(404), pdf(b"A")]
    for _ in range(4):
        await crawl_url(engine, fetcher, store, SOURCE, PDF_URL)
    # Without the etag the site sends the whole file, so we know that it is really back.
    assert "if-none-match" not in route.calls.last.request.headers
    assert await scalar(engine, "select status from document_versions") == "current"
    assert await scalar(engine, "select count(*) from jobs where stage = 'clean'") == 1


# "4" is a 404, "H" is a retirement by hand. Two 404s retire every version of the document.
@respx.mock
@pytest.mark.parametrize(
    ("steps", "status_of_a"),
    [("AB44A", "current"), ("AB44BA", "current"), ("AHA", "retired"), ("AH44A", "retired")]
    + [("A4H4A", "retired")],
)
async def test_only_a_file_retired_by_404s_comes_back(setup, steps, status_of_a):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    route = respx.get(PDF_URL)
    for step in steps:
        if step == "H":
            async with engine.begin() as connection:
                await connection.execute(text("update document_versions set status = 'retired'"))
            continue
        route.side_effect = [httpx.Response(404) if step == "4" else pdf(step.encode())]
        result = await crawl_url(engine, fetcher, store, SOURCE, PDF_URL)
    query = f"select status from document_versions where version_id = '{result.version_id}'"
    assert await scalar(engine, query) == status_of_a


@respx.mock
async def test_same_bytes_with_no_etag_is_unchanged_and_queues_no_second_job(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    respx.get(URL).respond(200, headers={"content-type": "text/html"}, content=b"<html>a</html>")
    await crawl_url(engine, fetcher, store, SOURCE, URL)
    second = await crawl_url(engine, fetcher, store, SOURCE, URL)
    assert second.outcome is CrawlOutcome.UNCHANGED_HASH
    assert await scalar(engine, "select count(*) from document_versions") == 1
    assert await scalar(engine, "select count(*) from jobs") == 1


@respx.mock
async def test_changed_bytes_make_a_new_version_and_keep_the_old(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    route = respx.get(URL)
    route.side_effect = [
        httpx.Response(200, headers=HTML, content=b"<html>a</html>"),
        httpx.Response(200, headers=HTML, content=b"<html>b</html>"),
    ]
    await crawl_url(engine, fetcher, store, SOURCE, URL)
    second = await crawl_url(engine, fetcher, store, SOURCE, URL)
    assert second.outcome is CrawlOutcome.NEW_VERSION
    assert await scalar(engine, "select count(*) from document_versions") == 2
    assert await scalar(engine, "select count(*) from jobs where stage = 'parse'") == 2


@respx.mock
async def test_gallery_pdf_uses_its_slug_as_title_and_upload_month_as_published(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    respx.get(PDF_URL).respond(200, headers={"content-type": "application/pdf"}, content=b"%PDF-1")
    await crawl_url(engine, fetcher, store, SOURCE, PDF_URL)
    assert await scalar(engine, "select title from documents") == "Circular"
    assert str(await scalar(engine, "select published from document_versions")) == "2025-03-01"


@respx.mock
async def test_404_is_reported_and_stores_nothing(setup):
    engine, fetcher, store = setup
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    respx.get(URL).respond(404, headers={"content-type": "text/html"}, content=b"gone")
    result = await crawl_url(engine, fetcher, store, SOURCE, URL)
    assert result.outcome is CrawlOutcome.NOT_FOUND
    assert await scalar(engine, "select count(*) from document_versions") == 0
