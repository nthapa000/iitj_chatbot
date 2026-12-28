"""Tests for asking the hosted API: once a day per file, within the budget, usable output."""

import asyncio
import json

import pytest
from pdf_builders import BLACK, build_pdf, build_scan_pdf
from sqlalchemy import text

from ingestion.objectstore import LocalObjectStore
from ingestion.parser import ocr_requests
from ingestion.parser.mineru_api import OcrUnavailableError
from ingestion.parser.ocr_source import OcrSource

SCAN = build_scan_pdf(2)
SHA = "a" * 64


def block(words: str = "Notice", page: int = 0, **extra) -> dict:
    return {"type": "text", "text": words, "page_idx": page, "bbox": [100, 100, 900, 200], **extra}


# Stands in for the MinerU API and counts what it is asked.
class FakeOcrApi:
    def __init__(self, content=None, send_error: str = "", fetch_error: str = "") -> None:
        self.content = [block()] if content is None else content
        self.send_error, self.fetch_error = send_error, fetch_error
        self.sent, self.fetched = 0, []

    async def send(self, data: bytes, extension: str, is_scan: bool) -> str:
        await asyncio.sleep(0)
        if self.send_error:
            raise OcrUnavailableError(self.send_error)
        self.sent += 1
        return f"batch-{self.sent}"

    async def fetch(self, batch_id: str) -> bytes:
        self.fetched.append(batch_id)
        if self.fetch_error:
            raise OcrUnavailableError(self.fetch_error)
        return json.dumps(self.content).encode()


@pytest.fixture
async def source_of(engine, tmp_path, monkeypatch):
    monkeypatch.setattr("ingestion.parser.ocr_source.WAIT_SECONDS", 0.05)
    async with engine.begin() as connection:
        await connection.execute(text("truncate ocr_requests"))
    store = LocalObjectStore(tmp_path)
    return lambda api, budget=100: OcrSource(engine, store, api, budget)


async def pages_used(engine) -> int:
    async with engine.connect() as connection:
        query = text("select coalesce(sum(pages), 0) from ocr_requests")
        return (await connection.execute(query)).scalar_one()


async def test_a_file_is_sent_once_and_then_read_from_the_store(source_of):
    api = FakeOcrApi()
    for _ in range(2):
        assert await source_of(api).content_of(SHA, SCAN, "pdf") == ([block()], None)
    assert (api.sent, len(api.fetched)) == (1, 1)


# The same file at two addresses can be with two workers at once.
async def test_two_workers_never_send_the_same_file_twice(engine, source_of):
    api = FakeOcrApi()
    results = await asyncio.gather(*(source_of(api).content_of(SHA, SCAN, "pdf") for _ in range(4)))
    assert (api.sent, await pages_used(engine)) == (1, 2)
    assert results == [([block()], None)] * 4


# A worker that died while sending: nobody knows whether the file arrived, so it is not sent again.
async def test_waiting_for_another_worker_ends(engine, source_of):
    source_of(None)
    await ocr_requests.claim(engine, SHA, 2, budget=100)
    api = FakeOcrApi()
    assert await source_of(api).content_of(SHA, SCAN, "pdf") == (None, "ocr_in_progress")
    assert api.sent == 0


async def test_a_retry_waits_for_the_file_already_sent_instead_of_sending_it_again(source_of):
    slow = FakeOcrApi(fetch_error="ocr_api_down")
    assert await source_of(slow).content_of(SHA, SCAN, "pdf") == (None, "ocr_api_down")
    healthy = FakeOcrApi()
    content, _ = await source_of(healthy).content_of(SHA, SCAN, "pdf")
    assert (content, healthy.sent, healthy.fetched) == ([block()], 0, ["batch-1"])


async def test_pages_that_were_never_sent_are_given_back(engine, source_of):
    rejected = FakeOcrApi(send_error="ocr_token_rejected")
    assert await source_of(rejected).content_of(SHA, SCAN, "pdf") == (None, "ocr_token_rejected")
    assert await pages_used(engine) == 0


# With a broken API every file could hold the worker for 15 minutes.
@pytest.mark.parametrize("reason", ["ocr_api_down", "ocr_token_rejected", "ocr_over_quota"])
async def test_after_a_failure_of_the_api_it_is_left_alone_for_a_while(source_of, reason):
    api = FakeOcrApi(fetch_error=reason)
    source = source_of(api)
    for number in range(3):
        assert await source.content_of(f"{number}" * 64, SCAN, "pdf") == (None, reason)
    assert api.sent == 1


async def test_one_unreadable_file_does_not_stop_the_next_one(source_of):
    api = FakeOcrApi(fetch_error="ocr_failed")
    source = source_of(api)
    for number in range(2):
        await source.content_of(f"{number}" * 64, SCAN, "pdf")
    assert api.sent == 2


UNUSABLE = [
    [],
    [block(bbox=[1, 2])],
    [block(bbox=["a", "b", "c", "d"])],
    [block(text_level="1")],
    [{"type": "header", "text": None, "page_idx": 0}],
    [{"type": "list", "list_items": [{"a": 1}], "page_idx": 0}],
    [block("\ud800")],
    [block(page=7)],
    [block(page=-3)],
    ["no block"],
]


# The store never changes an output, so a bad one would break the file for ever.
@pytest.mark.parametrize("content", UNUSABLE)
async def test_output_that_the_importer_cannot_use_is_not_stored(source_of, content):
    api = FakeOcrApi([block(), *content] if content else [])
    assert await source_of(api).content_of(SHA, SCAN, "pdf") == (None, "ocr_failed")
    healthy = FakeOcrApi()
    assert await source_of(healthy).content_of(SHA, SCAN, "pdf") == ([block()], None)


async def test_a_mostly_scanned_pdf_with_a_page_in_the_old_hindi_font_is_sent(
    source_of, monkeypatch
):
    monkeypatch.setattr("ingestion.parser.pdf_helper.is_legacy_font", lambda font: True)
    cover = [("Kruti Dev cover letter of the office", 11, BLACK)]
    api = FakeOcrApi()
    await source_of(api).content_of(SHA, build_pdf([cover, [], [], []]), "pdf")
    assert api.sent == 1
    await source_of(api).content_of("b" * 64, build_pdf([cover]), "pdf")
    assert api.sent == 1


async def test_the_daily_budget_is_never_passed_by_workers_that_ask_together(engine, source_of):
    source_of(None)
    claims = [ocr_requests.claim(engine, f"{n:064}", 30, budget=100) for n in range(8)]
    states = [state for state, _ in await asyncio.gather(*claims)]
    assert sorted(states) == ["over_budget"] * 5 + ["send"] * 3
    assert await pages_used(engine) == 90


async def test_a_file_that_got_nowhere_yesterday_may_be_sent_again(engine, source_of):
    api = FakeOcrApi(fetch_error="ocr_failed")
    await source_of(api).content_of(SHA, SCAN, "pdf")
    async with engine.begin() as connection:
        await connection.execute(text("update ocr_requests set day = day - 1"))
    await source_of(api).content_of(SHA, SCAN, "pdf")
    assert api.sent == 2
