"""Tests for the parse stage: route by file type, store the tree, record it, stay idempotent."""

import json

import pymupdf
import pytest
from sqlalchemy import text

from app.corpus.public import FetchedFile, SourceEntry, record_fetch, upsert_sources
from ingestion.crawler.pages import LOGIN_MARKER
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.handler import make_parse_handler
from tests.ingestion.parser.pdf_builders import BLACK, build_pdf, build_scan_pdf

SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["x"],
    authority_default=2,
)
PAGE = b"<html><body><h1>Fees</h1><p>Tuition is due in July.</p></body></html>"


@pytest.fixture
async def setup(engine, tmp_path):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
    await upsert_sources(engine, [SOURCE])
    store = LocalObjectStore(tmp_path)
    return engine, store, make_parse_handler(engine, store)


# Store the bytes like the crawler does and return the version id the parse job would carry.
async def stored_version(engine, store, data: bytes, extension: str) -> str:
    key = store.put(data, extension)
    file = FetchedFile(
        url=f"https://iitj.ac.in/academics/en/file.{extension}",
        title="A file",
        doc_type="office_page",
        sha256=key.removeprefix("raw/").split(".")[0],
        raw_uri=key,
        published=None,
        etag=None,
        last_modified=None,
    )
    return (await record_fetch(engine, SOURCE, file)).version_id


def job(version_id: str) -> queue.Job:
    return queue.Job(job_id=1, stage="parse", version_id=version_id, url=None, attempts=1)


async def version_row(engine, version_id: str):
    async with engine.connect() as connection:
        row = await connection.execute(
            text(
                "select parse_method, parse_quality, pages, stage_status -> 'parse' "
                "from document_versions where version_id = :id"
            ),
            {"id": version_id},
        )
        return row.one()


async def test_an_html_page_is_parsed_and_its_tree_is_stored(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, PAGE, "html")
    await handler(job(version_id))
    method, quality, pages, status = await version_row(engine, version_id)
    assert (method, quality, pages) == ("html", 1.0, 1)
    assert status["status"] == "done"
    tree = json.loads((store.root / status["parsed_uri"]).read_text(encoding="utf-8"))
    assert [block["type"] for block in tree["blocks"]] == ["heading", "para"]


async def test_a_text_pdf_is_parsed_with_pymupdf_at_lower_quality(setup):
    engine, store, handler = setup
    data = build_pdf([[("Fee Structure", 18, BLACK), ("Tuition is Rs 1,25,000.", 11, BLACK)]])
    version_id = await stored_version(engine, store, data, "pdf")
    await handler(job(version_id))
    method, quality, pages, status = await version_row(engine, version_id)
    assert (method, pages, status["status"]) == ("pymupdf", 1, "done")
    assert 0 < quality <= 0.7


async def test_a_scanned_pdf_waits_for_ocr_and_stores_no_tree(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, build_scan_pdf(2), "pdf")
    await handler(job(version_id))
    method, _, pages, status = await version_row(engine, version_id)
    assert (method, pages) == (None, 2)
    assert status == {"status": "needs_review", "reason": "scan_waits_for_ocr"}


# A PDF with `text_pages` pages of text followed by `scan_pages` image-only pages.
def mixed_pdf(text_pages: int, scan_pages: int) -> bytes:
    page = [("Fee Structure", 18, BLACK), ("Tuition is Rs 1,25,000.", 11, BLACK)]
    document = pymupdf.open(stream=build_pdf([page] * text_pages), filetype="pdf")
    document.insert_pdf(pymupdf.open(stream=build_scan_pdf(scan_pages), filetype="pdf"))
    return document.tobytes()


async def test_a_mostly_scanned_pdf_waits_for_ocr_instead_of_losing_pages(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, mixed_pdf(1, 3), "pdf")
    await handler(job(version_id))
    method, _, pages, status = await version_row(engine, version_id)
    assert (method, pages) == (None, 4)
    assert status == {"status": "needs_review", "reason": "mostly_scanned"}


async def test_a_pdf_with_half_its_pages_scanned_waits_for_ocr(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, mixed_pdf(1, 1), "pdf")
    await handler(job(version_id))
    _, _, _, status = await version_row(engine, version_id)
    assert status == {"status": "needs_review", "reason": "mostly_scanned"}


async def test_a_mostly_text_pdf_with_one_scanned_page_is_still_parsed(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, mixed_pdf(3, 1), "pdf")
    await handler(job(version_id))
    method, quality, _, status = await version_row(engine, version_id)
    assert (method, status["status"]) == ("pymupdf", "done")
    assert quality > 0.35


async def test_a_damaged_pdf_is_flagged_unreadable_not_retried(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, b"not a pdf at all", "pdf")
    await handler(job(version_id))
    *_, status = await version_row(engine, version_id)
    assert status == {"status": "needs_review", "reason": "unreadable_pdf"}


async def test_a_word_file_waits_for_the_layout_model(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, b"PK fake docx", "docx")
    await handler(job(version_id))
    *_, status = await version_row(engine, version_id)
    assert status == {"status": "needs_review", "reason": "waits_for_layout_ocr"}


async def test_a_login_or_error_page_is_flagged_error_page(setup):
    engine, store, handler = setup
    page = f"<html><body><span>{LOGIN_MARKER}</span></body></html>".encode()
    version_id = await stored_version(engine, store, page, "html")
    await handler(job(version_id))
    *_, status = await version_row(engine, version_id)
    assert status == {"status": "needs_review", "reason": "error_page"}


async def test_an_html_page_without_text_is_flagged_empty(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, b"<html><body></body></html>", "html")
    await handler(job(version_id))
    *_, status = await version_row(engine, version_id)
    assert status == {"status": "needs_review", "reason": "empty_page"}


async def test_parsing_twice_changes_nothing(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, PAGE, "html")
    await handler(job(version_id))
    first = await version_row(engine, version_id)
    files = sorted(path.name for path in (store.root / "parsed").iterdir())
    await handler(job(version_id))
    assert await version_row(engine, version_id) == first
    assert sorted(path.name for path in (store.root / "parsed").iterdir()) == files


async def test_parsing_keeps_the_crawl_state_of_the_version(setup):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, PAGE, "html")
    await handler(job(version_id))
    async with engine.connect() as connection:
        status = (
            await connection.execute(
                text("select stage_status from document_versions where version_id = :id"),
                {"id": version_id},
            )
        ).scalar_one()
    assert set(status) == {"crawl", "parse"}


async def test_an_unknown_version_raises_so_the_queue_retries(setup):
    _, _, handler = setup
    with pytest.raises(LookupError):
        await handler(job("no-such-version"))
