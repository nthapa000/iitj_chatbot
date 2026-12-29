"""Record fetched files as documents and versions. Versions are never overwritten (G3, G4)."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.lists import forget_retired_lists
from app.corpus.sources import SourceEntry

NOT_FOUND_LIMIT = 2  # DATASET section 11: a page that returns 404 twice is retired


@dataclass
class FetchedFile:
    """One file the crawler downloaded, ready to be recorded."""

    url: str
    title: str
    doc_type: str
    sha256: str
    raw_uri: str
    published: date | None
    etag: str | None
    last_modified: str | None


@dataclass
class CrawlState:
    """What we know about a URL from the last crawl: used for the conditional GET."""

    doc_id: str
    version_id: str
    sha256: str
    etag: str | None
    last_modified: str | None
    raw_uri: str | None
    not_found: int  # how many 404s in a row since then


@dataclass
class NotFoundResult:
    """How many 404s in a row a URL has had, and whether that retired its document."""

    count: int
    retired: bool


@dataclass
class RecordResult:
    """Outcome of recording a file; `is_new` is false when this exact hash was already stored."""

    doc_id: str
    version_id: str
    is_new: bool


# Document ids come from the URL, so the same page is always the same document.
def document_id_for(url: str) -> str:
    return "doc_" + hashlib.sha256(url.encode()).hexdigest()[:16]


# Version ids come from the document and the file hash, so the same file is the same version.
def version_id_for(doc_id: str, sha256: str) -> str:
    return f"{doc_id}-{sha256[:12]}"


# Find the version this URL showed last, with its stored etag and Last-Modified.
async def get_crawl_state(engine: AsyncEngine, url: str) -> CrawlState | None:
    query = text(
        """
        select v.doc_id, v.version_id, v.sha256,
               v.stage_status -> 'crawl' ->> 'etag' as etag,
               v.stage_status -> 'crawl' ->> 'last_modified' as last_modified,
               v.raw_uri,
               coalesce((v.stage_status -> 'crawl' ->> 'not_found')::int, 0) as not_found
        from documents d join document_versions v on v.doc_id = d.doc_id
        where d.canonical_url = :url
        order by v.fetched_at desc, v.version_id desc
        limit 1
        """
    )
    async with engine.connect() as connection:
        row = (await connection.execute(query, {"url": url})).one_or_none()
    return None if row is None else CrawlState(*row)


# Save the document (once) and the version (once per hash); a repeat refreshes the etag, and brings
# back a version that only 404s had retired. One retired by hand stays retired.
async def record_fetch(engine: AsyncEngine, source: SourceEntry, file: FetchedFile) -> RecordResult:
    doc_id = document_id_for(file.url)
    version_id = version_id_for(doc_id, file.sha256)
    crawl_state = json.dumps({"crawl": {"etag": file.etag, "last_modified": file.last_modified}})
    async with engine.begin() as connection:
        await connection.execute(
            text(
                """
                insert into documents (doc_id, source_id, title, doc_type, authority,
                                       owner_office, canonical_url)
                values (:doc_id, :source_id, :title, :doc_type, :authority, :office, :url)
                on conflict (doc_id) do nothing
                """
            ),
            {
                "doc_id": doc_id,
                "source_id": source.source_id,
                "title": file.title,
                "doc_type": file.doc_type,
                "authority": source.authority_default,
                "office": source.office,
                "url": file.url,
            },
        )
        inserted = await connection.execute(
            text(
                """
                insert into document_versions (version_id, doc_id, sha256, raw_uri, source_url,
                                               published, stage_status, fetched_at)
                values (:version_id, :doc_id, :sha256, :raw_uri, :url, :published,
                        cast(:crawl_state as jsonb), now())
                on conflict (doc_id, sha256) do update
                    set stage_status = document_versions.stage_status || excluded.stage_status,
                        fetched_at = now(),
                        status = case
                            when document_versions.status = 'retired' and
                                 (document_versions.stage_status -> 'crawl' ->> 'not_found')::int
                                     >= :not_found_limit
                            then 'current' else document_versions.status end
                returning (xmax = 0) as is_new
                """
            ),
            {
                "version_id": version_id,
                "doc_id": doc_id,
                "sha256": file.sha256,
                "raw_uri": file.raw_uri,
                "url": file.url,
                "published": file.published,
                "crawl_state": crawl_state,
                "not_found_limit": NOT_FOUND_LIMIT,
            },
        )
    return RecordResult(doc_id, version_id, inserted.scalar_one())


# Count a 404 on the version seen last; the second in a row retires every version (no deletes).
async def record_not_found(engine: AsyncEngine, url: str) -> NotFoundResult:
    find_newest = text(
        """
        select v.doc_id,
               coalesce((v.stage_status -> 'crawl' ->> 'not_found')::int, 0) as seen
        from documents d join document_versions v on v.doc_id = d.doc_id
        where d.canonical_url = :url
        order by v.fetched_at desc, v.version_id desc
        limit 1
        """
    )
    save_count = text(
        """
        update document_versions
        set stage_status = stage_status || jsonb_build_object(
            'crawl', coalesce(stage_status -> 'crawl', '{}'::jsonb)
                     || jsonb_build_object('not_found', cast(:count as integer)))
        where doc_id = :doc_id and status <> 'retired'
        """
    )
    async with engine.begin() as connection:
        row = (await connection.execute(find_newest, {"url": url})).one_or_none()
        if row is None:
            return NotFoundResult(0, False)
        doc_id, seen = row
        count = seen + 1
        # On every version that is not retired yet: so we know later which ones the 404s retired.
        await connection.execute(save_count, {"count": count, "doc_id": doc_id})
        retired = count >= NOT_FOUND_LIMIT
        if retired:
            await connection.execute(
                text("update document_versions set status = 'retired' where doc_id = :doc_id"),
                {"doc_id": doc_id},
            )
            await forget_retired_lists(connection, doc_id)
    return NotFoundResult(count, retired)


@dataclass
class VersionFile:
    """Where the raw bytes of a version are kept, for the stages after the crawl."""

    sha256: str
    raw_uri: str


# Find the raw file of a version; None when the version or its file is unknown.
async def get_version_file(engine: AsyncEngine, version_id: str) -> VersionFile | None:
    async with engine.connect() as connection:
        row = (
            await connection.execute(
                text("select sha256, raw_uri from document_versions where version_id = :id"),
                {"id": version_id},
            )
        ).one_or_none()
    return VersionFile(row.sha256, row.raw_uri) if row and row.raw_uri else None


# Record the parse result: method, quality and pages (when known) and the parse stage status.
async def record_parse(
    engine: AsyncEngine,
    version_id: str,
    *,
    stage: dict,
    method: str | None = None,
    quality: float | None = None,
    pages: int | None = None,
) -> None:
    async with engine.begin() as connection:
        await connection.execute(
            text(
                """
                update document_versions
                set parse_method = :method, parse_quality = :quality, pages = :pages,
                    stage_status = stage_status
                        || jsonb_build_object('parse', cast(:stage as jsonb))
                where version_id = :id
                """
            ),
            {
                "id": version_id,
                "method": method,
                "quality": quality,
                "pages": pages,
                "stage": json.dumps(stage),
            },
        )
