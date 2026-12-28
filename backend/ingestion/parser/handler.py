"""The `parse` stage of the worker: one job turns one stored file into a document tree."""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.corpus.public import get_version_file, record_parse
from ingestion.crawler.pages import page_problem
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.html import parse_html
from ingestion.parser.mineru import skipped_text, tree_from_content_list
from ingestion.parser.mineru_api import MineruApi
from ingestion.parser.normalise import normalise_tree
from ingestion.parser.ocr_checks import check_against_pdf, finish_without_pdf_text
from ingestion.parser.ocr_source import OFFICE_TYPES, OcrSource
from ingestion.parser.pdf_helper import Line, PdfFacts, PdfUnreadableError, read_pdf_facts
from ingestion.parser.pdf_tree import parse_pdf_with_pymupdf
from ingestion.parser.tree import DocumentTree

logger = logging.getLogger("askiitj.parse")

# A PDF scoring this or less has half or fewer of its pages as text (0.7 * 0.5 = 0.35).
PDF_QUALITY_FLOOR = 0.35
# An OCR tree below this is not used (DESIGN section 13).
MIN_OCR_QUALITY = 0.8
OCR_TOO_LOW = "ocr_quality_too_low"


# What a file needs: a tree, or a reason why a person (or the next OCR pass) must look.
class NeedsReviewError(Exception):
    def __init__(self, reason: str, pages: int | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.pages = pages


# Parse an HTML page; login and error pages and empty pages are flagged, not indexed.
def _parse_html_file(data: bytes) -> DocumentTree:
    html = data.decode("utf-8", errors="replace")
    if page_problem(html):
        raise NeedsReviewError("error_page")
    tree = parse_html(html)
    if not tree.blocks:
        raise NeedsReviewError("empty_page")
    return tree


# Pick the tree of a PDF from what kind of PDF it is (ADR 0004, D-052).
def _parse_pdf_file(data: bytes, content: list[dict] | None) -> DocumentTree:
    try:
        facts = read_pdf_facts(data)
    except PdfUnreadableError as error:
        raise NeedsReviewError("unreadable_pdf") from error
    if not facts.has_text_layer:
        return _scan_tree(content, facts.pages, "scan_waits_for_ocr", list(facts.scanner_lines))
    tree = parse_pdf_with_pymupdf(data)
    # At the floor or below, half or more of the pages are scans this tree would miss (D-048).
    if tree.quality <= PDF_QUALITY_FLOOR:
        return _scan_tree(content, facts.pages, "mostly_scanned", list(facts.scanner_lines))
    # The OCR reads the legacy Hindi font as Latin gibberish; only our converter can read it.
    if not content or facts.is_legacy_hindi:
        return tree
    return _checked_tree(facts, content, tree)


# The OCR tree of a scan; without OCR output, or when it was read badly, a person must look.
def _scan_tree(
    content: list[dict] | None, pages: int, reason: str, scanner_lines: list[Line] | None = None
) -> DocumentTree:
    if not content:
        raise NeedsReviewError(reason, pages)
    tree = finish_without_pdf_text(tree_from_content_list(content, pages), scanner_lines)
    if tree.quality < MIN_OCR_QUALITY:
        raise NeedsReviewError(OCR_TOO_LOW, pages)
    return tree


# The OCR tree with every number checked, or the PDF's own text when the OCR lost too much.
def _checked_tree(facts: PdfFacts, content: list[dict], pdf_tree: DocumentTree) -> DocumentTree:
    tables = [block for block in pdf_tree.blocks if block.type == "table"]
    tree = check_against_pdf(
        tree_from_content_list(content, facts.pages),
        list(facts.lines),
        list(facts.hidden_lines),
        tables,
        skipped_text(content),
    )
    if tree.blocks and tree.quality >= MIN_OCR_QUALITY:
        return tree
    return pdf_tree.model_copy(update={"flags": [*pdf_tree.flags, OCR_TOO_LOW]})


# The OCR tree of an Office file, which only the MinerU API can read.
def _parse_office_file(content: list[dict] | None) -> DocumentTree:
    if not content:
        raise NeedsReviewError("waits_for_layout_ocr")
    pages = max(item["page_idx"] for item in content) + 1
    return _scan_tree(content, pages, "waits_for_layout_ocr")


# Pick the parser by file type.
def _parse_file(data: bytes, extension: str, content: list[dict] | None) -> DocumentTree:
    if extension == "html":
        return _parse_html_file(data)
    if extension == "pdf":
        return _parse_pdf_file(data, content)
    if extension in OFFICE_TYPES:
        return _parse_office_file(content)
    raise NeedsReviewError("waits_for_layout_ocr")


# Build the handler: read the raw file, parse, store the tree, record method, quality and status.
def make_parse_handler(
    engine: AsyncEngine,
    store: LocalObjectStore,
    api: MineruApi | None = None,
    daily_pages: int = 0,
) -> Callable[[queue.Job], Awaitable[None]]:
    ocr = OcrSource(engine, store, api, daily_pages)

    async def handle(job: queue.Job) -> None:
        version = await get_version_file(engine, job.version_id or "")
        if version is None:
            raise LookupError(f"no stored file for version {job.version_id}")
        extension = version.raw_uri.rsplit(".", 1)[-1]
        data = store.get(version.raw_uri)
        content, ocr_problem = await ocr.content_of(version.sha256, data, extension)
        # Kept in the status, so files the API could not read are found again.
        problem = {"ocr": ocr_problem} if ocr_problem else {}
        try:
            tree = normalise_tree(_parse_file(data, extension, content))
        except NeedsReviewError as review:
            stage = {"status": "needs_review", "reason": review.reason, **problem}
            await record_parse(engine, job.version_id, stage=stage, pages=review.pages)
            await queue.enqueue(engine, "clean", version_id=job.version_id)
            logger.info("parse needs review", extra={"version": job.version_id, **stage})
            return
        parsed_uri = store.put_parsed(
            tree.model_dump_json().encode("utf-8"), version.sha256, tree.method
        )
        stage = {"status": "done", "parsed_uri": parsed_uri, "flags": tree.flags, **problem}
        await record_parse(
            engine,
            job.version_id,
            stage=stage,
            method=tree.method,
            quality=tree.quality,
            pages=tree.pages,
        )
        await queue.enqueue(engine, "clean", version_id=job.version_id)

    return handle


# The handler for `make worker`: the local object store, and the MinerU API when it has a token.
def parse_handler_from_settings(engine: AsyncEngine, settings: Settings) -> Callable:
    store = LocalObjectStore(Path(settings.blob_local_dir))
    token = settings.mineru_api_token.get_secret_value()
    api = MineruApi(token) if token else None
    return make_parse_handler(engine, store, api, settings.mineru_daily_pages)
