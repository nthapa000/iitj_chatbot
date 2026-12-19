"""Crawl one URL: conditional GET, then sha256, then a new version and a parse job (flow F1)."""

import hashlib
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import FetchedFile, SourceEntry, get_crawl_state, record_fetch
from ingestion.crawler.fetcher import FetchFailedError, PoliteFetcher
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


@dataclass
class CrawlResult:
    """The outcome of crawling one URL, with the stored version when there is one."""

    url: str
    outcome: CrawlOutcome
    version_id: str | None = None
    raw_uri: str | None = None


# Fetch one URL; store and version it only if the content changed; queue a parse job if new.
async def crawl_url(
    engine: AsyncEngine,
    fetcher: PoliteFetcher,
    store: LocalObjectStore,
    source: SourceEntry,
    url: str,
) -> CrawlResult:
    state = await get_crawl_state(engine, url)
    result = await fetcher.fetch(
        url,
        etag=state.etag if state else None,
        last_modified=state.last_modified if state else None,
    )
    if result.status == 304:
        return CrawlResult(url, CrawlOutcome.UNCHANGED_304, state.version_id if state else None)
    if result.status == NOT_FOUND_STATUS:
        return CrawlResult(url, CrawlOutcome.NOT_FOUND)
    if result.status != 200:
        raise FetchFailedError(f"{url} answered {result.status}")

    kind = result.content_type.split(";")[0].strip().lower()
    extension = EXTENSIONS[kind]
    raw_uri = store.put(result.body, extension)
    info = decode_url(url)
    recorded = await record_fetch(
        engine,
        source,
        FetchedFile(
            url=url,
            title=info.slug.replace("_", " "),
            doc_type="office_page" if extension == "html" else "notice",
            sha256=hashlib.sha256(result.body).hexdigest(),
            raw_uri=raw_uri,
            published=info.uploaded,
            etag=result.etag,
            last_modified=result.last_modified,
        ),
    )
    if not recorded.is_new:
        return CrawlResult(url, CrawlOutcome.UNCHANGED_HASH, recorded.version_id, raw_uri)
    await queue.enqueue(engine, "parse", version_id=recorded.version_id)
    return CrawlResult(url, CrawlOutcome.NEW_VERSION, recorded.version_id, raw_uri)
