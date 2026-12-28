"""The `parse` stage of the worker: one job turns one stored file into a document tree."""

import json
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.corpus.public import VersionFile, get_version_file, record_parse
from ingestion.crawler.pages import page_problem
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.html import parse_html
from ingestion.parser.mineru import skipped_text, tree_from_content_list
from ingestion.parser.normalise import normalise_tree
from ingestion.parser.ocr_checks import check_against_pdf, finish_without_pdf_text
from ingestion.parser.pdf_helper import PdfFacts, PdfUnreadableError, read_pdf_facts
from ingestion.parser.pdf_tree import parse_pdf_with_pymupdf
from ingestion.parser.tree import DocumentTree

logger = logging.getLogger("askiitj.parse")

# A PDF scoring this or less has half or fewer of its pages as text (0.7 * 0.5 = 0.35).
PDF_QUALITY_FLOOR = 0.35
# An OCR tree below this is not used (DESIGN section 13).
MIN_OCR_QUALITY = 0.8
OCR_TOO_LOW = "ocr_quality_too_low"
# The OCR engines whose stored output we read, best first.
OCR_ENGINES = ("mineru-3.4.5",)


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
        return _scan_tree(facts, content, "scan_waits_for_ocr")
    tree = parse_pdf_with_pymupdf(data)
    # At the floor or below, half or more of the pages are scans this tree would miss (D-048).
    if tree.quality <= PDF_QUALITY_FLOOR:
        return _scan_tree(facts, content, "mostly_scanned")
    # The OCR reads the legacy Hindi font as Latin gibberish; only our converter can read it.
    if not content or facts.is_legacy_hindi:
        return tree
    return _checked_tree(facts, content, tree)


# The OCR tree of a scan; without OCR output, or when it was read badly, a person must look.
def _scan_tree(facts: PdfFacts, content: list[dict] | None, reason: str) -> DocumentTree:
    if not content:
        raise NeedsReviewError(reason, facts.pages)
    ocr_tree = tree_from_content_list(content, facts.pages)
    tree = finish_without_pdf_text(ocr_tree, list(facts.scanner_lines))
    if tree.quality < MIN_OCR_QUALITY:
        raise NeedsReviewError(OCR_TOO_LOW, facts.pages)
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


# The stored OCR output of a file from the best engine that has read it, or None.
def _stored_ocr(store: LocalObjectStore, sha256: str) -> list[dict] | None:
    for engine_name in OCR_ENGINES:
        key = f"ocr/{sha256}.{engine_name}.json"
        if store.exists(key):
            return json.loads(store.get(key))
    return None


# Pick the parser by file type; Word and other files wait for the MinerU API (PR 2.3c).
def _parse_file(store: LocalObjectStore, version: VersionFile) -> DocumentTree:
    extension = version.raw_uri.rsplit(".", 1)[-1]
    if extension == "html":
        return _parse_html_file(store.get(version.raw_uri))
    if extension == "pdf":
        return _parse_pdf_file(store.get(version.raw_uri), _stored_ocr(store, version.sha256))
    raise NeedsReviewError("waits_for_layout_ocr")


# Build the handler: read the raw file, parse, store the tree, record method, quality and status.
def make_parse_handler(
    engine: AsyncEngine, store: LocalObjectStore
) -> Callable[[queue.Job], Awaitable[None]]:
    async def handle(job: queue.Job) -> None:
        version = await get_version_file(engine, job.version_id or "")
        if version is None:
            raise LookupError(f"no stored file for version {job.version_id}")
        try:
            tree = normalise_tree(_parse_file(store, version))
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
