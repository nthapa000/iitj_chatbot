"""Tests for crawl_source: walk from the seeds, follow links, skip bad pages, retire 404s."""

from pathlib import Path

import httpx
import pytest
import respx
from sqlalchemy import text

from app.corpus.public import SourceEntry, load_exclusions, upsert_sources
from ingestion.crawler.fetcher import PoliteFetcher
from ingestion.crawler.frontier import crawl_source
from ingestion.objectstore import LocalObjectStore

DATA = Path(__file__).resolve().parents[4] / "data"
EXCLUSIONS = load_exclusions(DATA / "sources" / "exclusions.yaml")
ERROR_PAGE = (DATA / "fixtures" / "iitj" / "error_page.html").read_bytes()
BASE = "https://iitj.ac.in/office-of-academics/en/"
SEED = BASE + "Academic-Regulations"
CHILD = BASE + "ug-registration-guidelines"
PDF = "https://iitj.ac.in/PageImages/Gallery/03-2025/Regulations-639069505324012724.pdf"
HTML = {"content-type": "text/html; charset=utf-8"}
PDF_HEADERS = {"content-type": "application/pdf"}
SOURCE = SourceEntry(
    source_id="academics",
    base_url=BASE,
    office="academics",
    crawl_plan="pages",
    seeds=["Academic-Regulations"],
    authority_default=1,
)


# A small HTML page whose only content is links.
def page(*hrefs: str) -> bytes:
    links = "".join(f'<a href="{href}">x</a>' for href in hrefs)
    return f"<html><title>Page</title><body>{links}</body></html>".encode()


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


async def run(setup, **options):
    engine, fetcher, store = setup
    return await crawl_source(engine, fetcher, store, SOURCE, EXCLUSIONS, **options)


async def scalar(engine, sql: str):
    async with engine.connect() as connection:
        return (await connection.execute(text(sql))).scalar_one()


def allow_robots_and_missing_sitemap():
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    respx.get("https://iitj.ac.in/sitemap.xml").respond(404)


@respx.mock
async def test_crawl_follows_links_from_the_seed_to_pages_and_pdfs(setup):
    allow_robots_and_missing_sitemap()
    respx.get(SEED).respond(200, headers=HTML, content=page("ug-registration-guidelines", PDF))
    respx.get(CHILD).respond(200, headers=HTML, content=page())
    respx.get(PDF).respond(200, headers=PDF_HEADERS, content=b"%PDF-1")
    report = await run(setup)
    assert report.counts["new_version"] == 3
    assert await scalar(setup[0], "select count(*) from document_versions") == 3
    assert await scalar(setup[0], "select count(*) from jobs where stage = 'parse'") == 3


@respx.mock
async def test_links_to_excluded_or_foreign_urls_are_never_requested(setup):
    allow_robots_and_missing_sitemap()
    tender = "https://iitj.ac.in/office-of-stores-purchase/en/tender-details"
    other = "https://www.facebook.com/IITJOfficial/"
    respx.get(SEED).respond(200, headers=HTML, content=page(tender, other))
    await run(setup)
    requested = {str(call.request.url) for call in respx.calls}
    assert tender not in requested
    assert other not in requested


@respx.mock
async def test_second_crawl_costs_one_304_per_page_and_still_reaches_the_children(setup):
    allow_robots_and_missing_sitemap()
    seed = respx.get(SEED)
    seed.side_effect = [
        httpx.Response(
            200, headers={**HTML, "etag": '"s"'}, content=page("ug-registration-guidelines")
        ),
        httpx.Response(304),
    ]
    child = respx.get(CHILD)
    child.side_effect = [
        httpx.Response(200, headers={**HTML, "etag": '"c"'}, content=page()),
        httpx.Response(304),
    ]
    await run(setup)
    second = await run(setup)
    assert second.counts["unchanged_304"] == 2
    assert second.counts["new_version"] == 0
    assert await scalar(setup[0], "select count(*) from jobs") == 2


@respx.mock
async def test_page_with_the_login_marker_is_skipped_and_not_stored(setup):
    allow_robots_and_missing_sitemap()
    marker = b"<html>###147852369$$$_RedirectToLoginPage_%%%963258741!!!</html>"
    respx.get(SEED).respond(200, headers=HTML, content=marker)
    report = await run(setup)
    assert report.counts["skipped_login"] == 1
    assert await scalar(setup[0], "select count(*) from document_versions") == 0


@respx.mock
async def test_soft_404_page_counts_as_not_found_and_is_not_stored(setup):
    allow_robots_and_missing_sitemap()
    respx.get(SEED).respond(200, headers=HTML, content=ERROR_PAGE)
    report = await run(setup)
    assert report.counts["not_found"] == 1
    assert await scalar(setup[0], "select count(*) from document_versions") == 0


@respx.mock
async def test_a_page_that_is_gone_on_two_crawls_is_retired(setup):
    allow_robots_and_missing_sitemap()
    seed = respx.get(SEED)
    seed.side_effect = [
        httpx.Response(200, headers=HTML, content=b"<html>real</html>"),
        httpx.Response(404, headers=HTML, content=b"gone"),
        httpx.Response(200, headers=HTML, content=ERROR_PAGE),
    ]
    await run(setup)
    first = await run(setup)
    assert first.retired == []
    second = await run(setup)
    assert second.retired == [SEED]
    assert await scalar(setup[0], "select status from document_versions") == "retired"


@respx.mock
async def test_max_urls_stops_the_crawl(setup):
    allow_robots_and_missing_sitemap()
    respx.get(SEED).respond(200, headers=HTML, content=page("ug-registration-guidelines", PDF))
    respx.get(CHILD).respond(200, headers=HTML, content=page())
    pdf = respx.get(PDF).respond(200, headers=PDF_HEADERS, content=b"%PDF-1")
    report = await run(setup, max_urls=2)
    assert sum(report.counts.values()) == 2
    assert not pdf.called


@respx.mock
async def test_max_depth_zero_visits_only_the_seeds(setup):
    allow_robots_and_missing_sitemap()
    respx.get(SEED).respond(200, headers=HTML, content=page("ug-registration-guidelines"))
    child = respx.get(CHILD).respond(200, headers=HTML, content=page())
    await run(setup, max_depth=0)
    assert not child.called


@respx.mock
async def test_a_failing_url_is_reported_and_the_crawl_goes_on(setup):
    allow_robots_and_missing_sitemap()
    respx.get(SEED).respond(200, headers=HTML, content=page("ug-registration-guidelines", PDF))
    respx.get(CHILD).respond(503)
    respx.get(PDF).respond(200, headers=PDF_HEADERS, content=b"%PDF-1")
    report = await run(setup)
    assert report.counts["new_version"] == 2
    assert len(report.failures) == 1
    assert CHILD in report.failures[0]


@respx.mock
async def test_refused_url_is_reported_not_raised(setup):
    allow_robots_and_missing_sitemap()
    respx.get(SEED).respond(200, headers=HTML, content=page(PDF))
    respx.get(PDF).respond(200, headers={"content-type": "image/png"}, content=b"png")
    report = await run(setup)
    assert report.counts["refused"] == 1


@respx.mock
async def test_sitemap_urls_under_the_base_url_are_crawled_when_asked(setup):
    respx.get("https://iitj.ac.in/robots.txt").respond(404)
    sitemap = (DATA / "fixtures" / "iitj" / "sitemap_excerpt.xml").read_bytes()
    respx.get("https://iitj.ac.in/sitemap.xml").respond(
        200, headers={"content-type": "text/xml"}, content=sitemap
    )
    respx.get(SEED).respond(200, headers=HTML, content=page())
    academics = respx.get(BASE + "academics").respond(200, headers=HTML, content=page())
    fees = respx.get("https://iitj.ac.in/Office-Of-Academics/en/Fee-Structure").respond(
        200, headers=HTML, content=page()
    )
    other = respx.get("https://iitj.ac.in/main/en/iitj").respond(200, headers=HTML, content=page())
    await run(setup, use_sitemap=True)
    assert academics.called
    assert fees.called
    assert not other.called
