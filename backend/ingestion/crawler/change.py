"""Crawl one URL: conditional GET, then sha256, then a new version and a parse job (flow F1)."""

import hashlib
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import (
    FetchedFile,
    SourceEntry,
    get_crawl_state,
    record_fetch,
    record_not_found,
)
from ingestion.crawler.fetcher import (
    FetchFailedError,
    FetchRefusedError,
    FetchResult,
    PoliteFetcher,
)
from ingestion.crawler.pages import PageProblem, page_problem
from ingestion.crawler.url_info import decode_url
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore

# File extension kept in the object store, by content type.
EXTENSIONS = {
    "text/html": "html",
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
}
NOT_FOUND_STATUS = 404


class CrawlOutcome(StrEnum):
    """What happened to one URL."""

    UNCHANGED_304 = "unchanged_304"
    UNCHANGED_HASH = "unchanged_hash"
    NEW_VERSION = "new_version"
    NOT_FOUND = "not_found"
    SKIPPED_LOGIN = "skipped_login"


@dataclass
class CrawlResult:
    """The outcome of crawling one URL, with the stored version when there is one."""

    url: str
    outcome: CrawlOutcome
    version_id: str | None = None
    raw_uri: str | None = None
    retired: bool = False


# Fetch one URL; store and version it only if the content changed; queue a parse job if new.
async def crawl_url(
    engine: AsyncEngine,
    fetcher: PoliteFetcher,
    store: LocalObjectStore,
    source: SourceEntry,
    url: str,
) -> CrawlResult:
    state = await get_crawl_state(engine, url)
    # After a 404 we ask for the whole file, so that a return is recorded like a new visit.
    known = state if state and not state.not_found else None
    result = await fetcher.fetch(
        url,
        etag=known.etag if known else None,
        last_modified=known.last_modified if known else None,
    )
    if result.status == 304 and state:
        return CrawlResult(url, CrawlOutcome.UNCHANGED_304, state.version_id, state.raw_uri)
    if result.status == NOT_FOUND_STATUS:
        return await _not_found(engine, url)
    if result.status != 200:
        raise FetchFailedError(f"{url} answered {result.status}")
    stored = await _store_new_content(engine, store, source, result)
    # An older or missing file came back: the clean stage settles again which version is current.
    came_back = state and (state.not_found or stored.version_id != state.version_id)
    if came_back and stored.outcome is CrawlOutcome.UNCHANGED_HASH:
        await queue.enqueue(engine, "clean", version_id=stored.version_id)
    return stored


# Count a missing page; the second one in a row retires its document.
async def _not_found(engine: AsyncEngine, url: str) -> CrawlResult:
    missing = await record_not_found(engine, url)
    return CrawlResult(url, CrawlOutcome.NOT_FOUND, retired=missing.retired)


# Check, store and record a downloaded file; a new hash also queues the parse job.
async def _store_new_content(
    engine: AsyncEngine, store: LocalObjectStore, source: SourceEntry, result: FetchResult
) -> CrawlResult:
    kind = result.content_type.split(";")[0].strip().lower()
    if kind not in EXTENSIONS:
        raise FetchRefusedError(f"{result.url} has an unsupported content type: {kind}")
    if kind == "text/html":
        problem = page_problem(result.body.decode("utf-8", errors="replace"))
        if problem is PageProblem.SOFT_404:
            return await _not_found(engine, result.url)
        if problem is PageProblem.LOGIN:
            return CrawlResult(result.url, CrawlOutcome.SKIPPED_LOGIN)
    raw_uri = store.put(result.body, EXTENSIONS[kind])
    info = decode_url(result.url)
    recorded = await record_fetch(
        engine,
        source,
        FetchedFile(
            url=result.url,
            title=info.slug.replace("_", " "),
            doc_type="office_page" if kind == "text/html" else "notice",
            sha256=hashlib.sha256(result.body).hexdigest(),
            raw_uri=raw_uri,
            published=None,  # the clean stage reads it; the upload month is often a year late
            etag=result.etag,
            last_modified=result.last_modified,
        ),
    )
    if not recorded.is_new:
        return CrawlResult(result.url, CrawlOutcome.UNCHANGED_HASH, recorded.version_id, raw_uri)
    await queue.enqueue(engine, "parse", version_id=recorded.version_id)
    return CrawlResult(result.url, CrawlOutcome.NEW_VERSION, recorded.version_id, raw_uri)
