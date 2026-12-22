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
from ingestion.parser.normalise import normalise_tree
from ingestion.parser.pdf_helper import PdfUnreadableError, read_pdf_facts
from ingestion.parser.pdf_tree import parse_pdf_with_pymupdf
from ingestion.parser.tree import DocumentTree

logger = logging.getLogger("askiitj.parse")

# A PDF scoring this or less has half or fewer of its pages as text (0.7 * 0.5 = 0.35).
PDF_QUALITY_FLOOR = 0.35


# What a file needs: a tree, or a reason why a person (or the OCR pass of PR 2.3b) must look.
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


# Parse a PDF with a text layer; a scan has none and waits for OCR.
def _parse_pdf_file(data: bytes) -> DocumentTree:
    try:
        facts = read_pdf_facts(data)
    except PdfUnreadableError as error:
        raise NeedsReviewError("unreadable_pdf") from error
    if not facts.has_text_layer:
        raise NeedsReviewError("scan_waits_for_ocr", facts.pages)
    tree = parse_pdf_with_pymupdf(data)
    # At the floor or below, half or more of the pages are scans this tree would miss (D-048).
    if tree.quality <= PDF_QUALITY_FLOOR:
        raise NeedsReviewError("mostly_scanned", tree.pages)
    return tree


# Pick the parser by file type; Word and other files wait for the layout model (PR 2.3b).
def _parse_file(data: bytes, extension: str) -> DocumentTree:
    if extension == "html":
        return _parse_html_file(data)
    if extension == "pdf":
        return _parse_pdf_file(data)
    raise NeedsReviewError("waits_for_layout_ocr")


# Build the handler: read the raw file, parse, store the tree, record method, quality and status.
def make_parse_handler(
    engine: AsyncEngine, store: LocalObjectStore
) -> Callable[[queue.Job], Awaitable[None]]:
    async def handle(job: queue.Job) -> None:
        version = await get_version_file(engine, job.version_id or "")
        if version is None:
            raise LookupError(f"no stored file for version {job.version_id}")
        extension = version.raw_uri.rsplit(".", 1)[-1]
        try:
            tree = normalise_tree(_parse_file(store.get(version.raw_uri), extension))
        except NeedsReviewError as review:
            stage = {"status": "needs_review", "reason": review.reason}
            await record_parse(engine, job.version_id, stage=stage, pages=review.pages)
            logger.info("parse needs review", extra={"version": job.version_id, **stage})
            return
        parsed_uri = store.put_parsed(
            tree.model_dump_json().encode("utf-8"), version.sha256, tree.method
        )
        stage = {"status": "done", "parsed_uri": parsed_uri, "flags": tree.flags}
        await record_parse(
            engine,
            job.version_id,
            stage=stage,
            method=tree.method,
            quality=tree.quality,
            pages=tree.pages,
        )

    return handle


# The handler for `make worker`: the local object store from the app settings.
def parse_handler_from_settings(engine: AsyncEngine, settings: Settings) -> Callable:
    return make_parse_handler(engine, LocalObjectStore(Path(settings.blob_local_dir)))
