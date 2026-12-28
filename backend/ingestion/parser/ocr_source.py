"""Where the OCR output of a file comes from: the object store first, then the hosted API."""

import json

from sqlalchemy.ext.asyncio import AsyncEngine

from ingestion.objectstore import LocalObjectStore
from ingestion.parser.mineru_api import MineruApi, OcrUnavailableError, take_pages
from ingestion.parser.pdf_helper import PdfUnreadableError, read_pdf_facts

# The OCR engines whose stored output we read, best first: the bulk GPU run, then the hosted API.
API_ENGINE = "mineru-api-vlm"
OCR_ENGINES = ("mineru-3.4.5", API_ENGINE)
OFFICE_TYPES = {"doc", "docx", "ppt", "pptx"}
OFFICE_PAGES = 10  # an Office file does not say how many pages it has; count it as this many
MOSTLY_TEXT = 0.5  # with more than this share of text pages the API reads the text, not a picture
BUDGET_USED = "ocr_daily_budget_used"


class OcrSource:
    """Gives the OCR output of a file; asks the API at most once per file and within the budget."""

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
        pages, is_scan = need
        if not await take_pages(self._engine, pages, self._daily_pages):
            return None, BUDGET_USED
        try:
            output = await self._api.read(data, extension, is_scan)
        except OcrUnavailableError as error:
            return None, error.reason
        self._store.put_ocr(output, sha256, API_ENGINE)
        return json.loads(output), None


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
    # The OCR reads the legacy Hindi font as Latin gibberish; our own converter reads it.
    if facts.is_legacy_hindi:
        return None
    return facts.pages, facts.text_pages <= MOSTLY_TEXT * facts.pages
