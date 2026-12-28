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
from ingestion.parser.mineru_api import OcrUnavailableError
from ingestion.parser.ocr_source import OCR_ENGINES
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


@pytest.mark.parametrize("data", [PAGE, b"<html></html>"])
async def test_every_parse_queues_one_clean_job_also_without_a_tree(setup, data):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, data, "html")
    for _ in range(2):
        await handler(job(version_id))
    async with engine.connect() as connection:
        rows = await connection.execute(text("select stage, version_id from jobs"))
        assert [tuple(row) for row in rows] == [("clean", version_id)]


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


# One MinerU block; the box covers the upper part of the page, where the test PDFs have their text.
def mineru_block(text_value: str, page: int = 1, **fields) -> dict:
    box = [50, 50, 950, 300]
    return {"type": "text", "text": text_value, "page_idx": page - 1, "bbox": box, **fields}


# Store a PDF with its MinerU output, parse it, and return the version row and the stored tree.
async def parsed_with_ocr(setup, data: bytes, content: list[dict]):
    engine, store, handler = setup
    version_id = await stored_version(engine, store, data, "pdf")
    sha256 = store.put(data, "pdf").removeprefix("raw/").split(".")[0]
    store.put_ocr(json.dumps(content).encode(), sha256, OCR_ENGINES[0])
    await handler(job(version_id))
    row = await version_row(engine, version_id)
    uri = row[3].get("parsed_uri")
    return row, json.loads(store.get(uri)) if uri else None


FEE_PDF = [("Fee Structure", 18, BLACK), ("Tuition is Rs 1,25,000.", 11, BLACK)]


async def test_a_text_pdf_with_ocr_output_uses_the_checked_mineru_tree(setup):
    content = [
        mineru_block("Fee Structure", text_level=1),
        mineru_block("Tuition is Rs 1,25,000."),
    ]
    row, tree = await parsed_with_ocr(setup, build_pdf([FEE_PDF]), content)
    assert (row[0], row[1], row[3]["status"]) == ("mineru", 1.0, "done")
    assert [block["type"] for block in tree["blocks"]] == ["heading", "para"]


async def test_a_misread_amount_never_reaches_the_stored_tree(setup):
    content = [mineru_block("Tuition is Rs 1,26,000.")]
    row, tree = await parsed_with_ocr(setup, build_pdf([FEE_PDF]), content)
    stored = " ".join(block["text"] for block in tree["blocks"])
    assert "1,25,000" in stored and "1,26,000" not in stored
    assert row[3]["flags"] == ["replaced_by_pdf_text:1"]


async def test_ocr_that_lost_most_numbers_falls_back_to_the_pdf_text(setup):
    page = [("Fees 100 200 300 400", 11, BLACK), ("More fees 500 600 700 800", 11, BLACK)]
    row, tree = await parsed_with_ocr(setup, build_pdf([page]), [mineru_block("Fees 100")])
    assert (row[0], row[3]["status"]) == ("pymupdf", "done")
    assert row[3]["flags"] == ["ocr_quality_too_low"]
    assert "800" in " ".join(block["text"] for block in tree["blocks"])


async def test_empty_ocr_output_of_a_text_pdf_falls_back_to_the_pdf_text(setup):
    row, _ = await parsed_with_ocr(setup, build_pdf([FEE_PDF]), [])
    assert (row[0], row[3]["status"]) == ("pymupdf", "done")


async def test_a_scan_with_ocr_output_is_parsed_and_marked_ocr_only(setup):
    content = [mineru_block("Notice of fees", 1), mineru_block("Last date 30.10.2026", 2)]
    row, tree = await parsed_with_ocr(setup, build_scan_pdf(2), content)
    assert (row[0], row[1], row[2]) == ("mineru", 0.9, 2)
    assert row[3]["flags"] == ["ocr_only"]
    assert [block["page"] for block in tree["blocks"]] == [1, 2]


async def test_a_mostly_scanned_pdf_with_ocr_output_keeps_every_page(setup):
    content = [mineru_block(f"Page {page}", page) for page in (1, 2, 3, 4)]
    row, tree = await parsed_with_ocr(setup, mixed_pdf(1, 3), content)
    assert (row[0], row[3]["status"]) == ("mineru", "done")
    assert {block["page"] for block in tree["blocks"]} == {1, 2, 3, 4}


async def test_a_scan_with_unread_pages_goes_to_review(setup):
    row, tree = await parsed_with_ocr(setup, build_scan_pdf(4), [mineru_block("Page 1", 1)])
    assert (row[0], row[2], tree) == (None, 4, None)
    assert row[3] == {"status": "needs_review", "reason": "ocr_quality_too_low"}


async def test_a_legacy_hindi_pdf_ignores_the_ocr_output(setup, monkeypatch):
    # MinerU reads Kruti Dev letters as Latin gibberish, so only our converter can be used.
    monkeypatch.setattr("ingestion.parser.pdf_helper.is_legacy_font", lambda font: True)
    row, _ = await parsed_with_ocr(setup, build_pdf([FEE_PDF]), [mineru_block("izos'k")])
    assert row[0] == "pymupdf"
    assert any(flag.startswith("legacy_hindi_converted") for flag in row[3]["flags"])


# Stands in for the MinerU API: gives the content list, or fails with the reason.
class FakeOcrApi:
    def __init__(self, content: list[dict] | None = None, reason: str = "") -> None:
        self.content, self.reason, self.calls = content, reason, []

    async def send(self, data: bytes, extension: str, is_scan: bool) -> str:
        self.calls.append((extension, is_scan))
        if self.content is None:
            raise OcrUnavailableError(self.reason)
        return "batch-1"

    async def fetch(self, batch_id: str) -> bytes:
        return json.dumps(self.content).encode()


# Parse a new file with the API switched on; `times` runs the same job again.
async def parsed_with_api(setup, data, extension, api, budget=100, times=1):
    engine, store, _ = setup
    async with engine.begin() as connection:
        await connection.execute(text("truncate ocr_requests"))
    version_id = await stored_version(engine, store, data, extension)
    handler = make_parse_handler(engine, store, api, budget)
    for _ in range(times):
        await handler(job(version_id))
    return await version_row(engine, version_id)


async def test_a_new_scan_is_read_by_the_api_once(setup):
    api = FakeOcrApi([mineru_block("Notice", 1), mineru_block("Last date", 2)])
    row = await parsed_with_api(setup, build_scan_pdf(2), "pdf", api, times=2)
    assert (row[0], row[2], row[3]["status"]) == ("mineru", 2, "done")
    assert api.calls == [("pdf", True)]


async def test_a_new_word_file_is_read_by_the_api(setup):
    content = [{"type": "text", "text": "Leave form", "page_idx": 1}]
    row = await parsed_with_api(setup, b"PK docx", "docx", FakeOcrApi(content))
    assert (row[0], row[2]) == (None, 2)
    content.append({"type": "text", "text": "Page one", "page_idx": 0})
    row = await parsed_with_api(setup, b"PK docx two", "docx", FakeOcrApi(content))
    assert (row[0], row[2], row[3]["status"]) == ("mineru", 2, "done")


async def test_a_text_pdf_still_gets_a_tree_when_the_api_is_down(setup):
    api = FakeOcrApi(reason="ocr_api_down")
    row = await parsed_with_api(setup, build_pdf([FEE_PDF]), "pdf", api)
    assert (row[0], row[3]["status"], row[3]["ocr"]) == ("pymupdf", "done", "ocr_api_down")


async def test_a_scan_waits_when_the_token_is_expired(setup):
    api = FakeOcrApi(reason="ocr_token_rejected")
    row = await parsed_with_api(setup, build_scan_pdf(1), "pdf", api)
    expected = {"status": "needs_review", "reason": "scan_waits_for_ocr"}
    assert row[3] == {**expected, "ocr": "ocr_token_rejected"}


async def test_nothing_is_sent_when_the_daily_budget_is_used_up(setup):
    api = FakeOcrApi([mineru_block("Notice")])
    row = await parsed_with_api(setup, build_scan_pdf(3), "pdf", api, budget=2)
    assert api.calls == []
    assert row[3]["ocr"] == "ocr_daily_budget_used"


async def test_a_legacy_hindi_or_damaged_pdf_is_not_sent_to_the_api(setup, monkeypatch):
    api = FakeOcrApi([mineru_block("izos'k")])
    await parsed_with_api(setup, b"not a pdf", "pdf", api)
    monkeypatch.setattr("ingestion.parser.pdf_helper.is_legacy_font", lambda font: True)
    await parsed_with_api(setup, build_pdf([FEE_PDF]), "pdf", api)
    assert api.calls == []
