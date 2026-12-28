"""Where the OCR output of a file comes from: the object store first, then the hosted API."""

import asyncio
import json
import time

from sqlalchemy.ext.asyncio import AsyncEngine

from ingestion.objectstore import LocalObjectStore
from ingestion.parser import ocr_requests
from ingestion.parser.mineru import skipped_text, tree_from_content_list
from ingestion.parser.mineru_api import (
    API_DOWN,
    FAILED,
    OVER_QUOTA,
    TOKEN_REJECTED,
    MineruApi,
    OcrUnavailableError,
)
from ingestion.parser.pdf_helper import PdfUnreadableError, read_pdf_facts

# The OCR engines whose stored output we read, best first: the bulk GPU run, then the hosted API.
API_ENGINE = "mineru-api-vlm"
OCR_ENGINES = ("mineru-3.4.5", API_ENGINE)
OFFICE_TYPES = {"doc", "docx", "ppt", "pptx"}
OFFICE_PAGES = 10  # an Office file does not say how many pages it has; count it as this many
MOSTLY_TEXT = 0.5  # with more than this share of text pages the API reads the text, not a picture
BUDGET_USED, IN_PROGRESS = "ocr_daily_budget_used", "ocr_in_progress"
# These are problems of the API, not of one file: leave it alone for a while (DESIGN section 13).
API_PROBLEMS = {API_DOWN, OVER_QUOTA, TOKEN_REJECTED}
PAUSE_SECONDS = 1800.0
# How long to wait for another worker that is just sending the same file: 2 minutes.
WAIT_SECONDS, WAIT_TRIES = 5.0, 24
BOX_NUMBERS = 4  # left, top, right, bottom


class OcrSource:
    """Gives the OCR output of a file; sends each file at most once a day, within the budget."""

    def __init__(
        self,
        engine: AsyncEngine,
        store: LocalObjectStore,
        api: MineruApi | None = None,
        daily_pages: int = 0,
    ) -> None:
        self._engine = engine
        self._store = store
        self._api = api
        self._daily_pages = daily_pages
        self._paused_until = 0.0
        self._pause_reason = ""

    # The content list of the file, or None and the reason why the API could not give one.
    async def content_of(
        self, sha256: str, data: bytes, extension: str
    ) -> tuple[list[dict] | None, str | None]:
        for engine_name in OCR_ENGINES:
            key = f"ocr/{sha256}.{engine_name}.json"
            if self._store.exists(key):
                return json.loads(self._store.get(key)), None
        need = _ocr_need(data, extension) if self._api else None
        if need is None:
            return None, None
        if time.monotonic() < self._paused_until:
            return None, self._pause_reason
        pages, is_scan = need
        try:
            batch_id = await self._request(sha256, data, extension, pages, is_scan)
            output = await self._api.fetch(batch_id)
        except OcrUnavailableError as error:
            self._pause_after(error.reason)
            return None, error.reason
        # The store never changes an output, so one we cannot read must not get in.
        if not _is_usable(output, pages if extension == "pdf" else None):
            return None, FAILED
        # Another worker may have stored it first; everyone uses the stored one.
        return json.loads(self._store.get(self._store.put_ocr(output, sha256, API_ENGINE))), None

    # Send the file, unless that was done today already; returns the id of the request.
    async def _request(
        self, sha256: str, data: bytes, extension: str, pages: int, is_scan: bool
    ) -> str:
        for _ in range(WAIT_TRIES):
            state, batch_id = await ocr_requests.claim(
                self._engine, sha256, pages, self._daily_pages
            )
            if state != ocr_requests.WAIT:
                break
            await asyncio.sleep(WAIT_SECONDS)
        if state == ocr_requests.RESUME:
            return batch_id
        if state != ocr_requests.SEND:
            is_over = state == ocr_requests.OVER_BUDGET
            raise OcrUnavailableError(BUDGET_USED if is_over else IN_PROGRESS)
        try:
            batch_id = await self._api.send(data, extension, is_scan)
        except OcrUnavailableError:
            await ocr_requests.release(self._engine, sha256)
            raise
        await ocr_requests.save_batch(self._engine, sha256, batch_id)
        return batch_id

    # With a broken API every file would hold the worker for up to 15 minutes.
    def _pause_after(self, reason: str) -> None:
        if reason in API_PROBLEMS:
            self._paused_until = time.monotonic() + PAUSE_SECONDS
            self._pause_reason = reason


# True when the importer can turn the output into a tree that can be stored. `pages` is None for an
# Office file, which does not say how many pages it has.
def _is_usable(output: bytes, pages: int | None) -> bool:
    try:
        content = json.loads(output)
        page_numbers = [item["page_idx"] for item in content]
        last_page = max(page_numbers)
        if min(page_numbers) < 0 or (pages is not None and last_page >= pages):
            return False
        tree = tree_from_content_list(content, pages or last_page + 1)
        tree.model_dump_json()
        skipped_text(content)
        return all(len(block.bbox) == BOX_NUMBERS for block in tree.blocks if block.bbox)
    # It comes from outside, so it can be wrong in any way.
    except Exception:
        return False


# How many pages the API would read and whether they are scans; None when it cannot help.
def _ocr_need(data: bytes, extension: str) -> tuple[int, bool] | None:
    if extension in OFFICE_TYPES:
        return OFFICE_PAGES, False
    if extension != "pdf":
        return None
    try:
        facts = read_pdf_facts(data)
    except PdfUnreadableError:
        return None
    is_scan = facts.text_pages <= MOSTLY_TEXT * facts.pages
    # The OCR reads the legacy Hindi font as Latin gibberish; our own converter reads it. A mostly
    # scanned PDF is sent all the same, because its other pages have no text at all.
    if facts.is_legacy_hindi and not is_scan:
        return None
    return facts.pages, is_scan
