"""Which stored versions belong in the index: every text once, the newest content of a page, and
the English page instead of its Hindi copy (D-059).

The choice is one query over a few stored facts. So it never gets out of date, and when a document
is retired, the next copy takes its place.
"""

import json
from dataclasses import asdict, dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.url_keys import english_key, url_key

FIND = """
    select d.doc_id, v.source_url, v.stage_status -> 'parse' ->> 'parsed_uri' as parsed_uri,
           v.sha256
    from document_versions v join documents d on d.doc_id = v.doc_id
    where v.version_id = :version_id
"""
SAVE_KEYS = """
    update documents set url_key = :url_key, translation_key = :translation_key
    where doc_id = :doc_id
"""
SAVE_FACTS = """
    update document_versions
    set text_sha256 = :text_sha256, skip_reason = :skip_reason,
        stage_status = stage_status || '{"clean": {"status": "done"}}'::jsonb
    where version_id = :version_id
"""
SAVE_VERSION_LABELS = """
    update document_versions
    set published = :published, closes_on = :closes_on, effective_from = :effective_from,
        applies_to = cast(:applies_to as jsonb)
    where version_id = :version_id
"""
# A document is described by its current version, whatever order the versions are cleaned in.
SAVE_DOCUMENT_LABELS = """
    update documents
    set title = :title, doc_type = :doc_type, authority = :authority, owner_office = :owner_office
    where doc_id = (select doc_id from document_versions
                    where version_id = :version_id and status = 'current')
"""
# Two versions of one page that are cleaned at the same moment take turns.
LOCK_PAGE = "select pg_advisory_xact_lock(hashtext(:url_key))"
# The text seen last is the current one. Versions without text take no part, so an error page never
# replaces content, and a retired version never comes back by itself.
SETTLE_STATUS = """
    with page as (
        select v.version_id, v.text_sha256, v.fetched_at
        from document_versions v join documents d on d.doc_id = v.doc_id
        where d.url_key = :url_key and v.status <> 'retired' and v.text_sha256 is not null
    ),
    newest as (select text_sha256 from page order by fetched_at desc, version_id limit 1),
    wanted as (
        select page.version_id,
               case when page.text_sha256 = newest.text_sha256 then 'current' else 'superseded' end
                   as status
        from page, newest
    )
    update document_versions v set status = wanted.status
    from wanted
    where v.version_id = wanted.version_id and v.status not in ('retired', wanted.status)
"""
# Of several copies we cite the newest upload on the main site ("/07-2025/" in the address), then
# the plainest address. Of one address it is the version stored first, so that a page whose bytes
# changed but not its text keeps its chunks.
CHOICE = """
    with gone as (
        -- the texts an admin retired: no later crawl or other address brings them back (FR12)
        select v.text_sha256
        from retire_overrides o join document_versions v
            on v.doc_id = o.doc_id and v.created_at <= o.created_at
        where o.action = 'retire' and v.text_sha256 is not null
    ),
    usable as (
        select v.version_id, v.text_sha256, v.source_url, v.created_at,
               d.url_key, d.translation_key
        from document_versions v join documents d on d.doc_id = v.doc_id
        where v.status = 'current' and v.text_sha256 is not null and v.skip_reason is null
            and v.text_sha256 not in (select text_sha256 from gone)
    )
    select distinct on (page.text_sha256) page.version_id
    from usable page
    where {only} not exists (
        select 1 from usable english where english.url_key = page.translation_key
    ) and not exists (
        -- the Hindi copy of a retired English page says the same, so it stays out too
        select 1 from documents e join document_versions ev on ev.doc_id = e.doc_id
        where e.url_key = page.translation_key
            and ev.text_sha256 in (select text_sha256 from gone)
    )
    order by page.text_sha256, page.url_key not like 'iitj.ac.in%',
             substring(page.source_url from '/[0-9]{2}-([0-9]{4})/') desc nulls last,
             substring(page.source_url from '/([0-9]{2})-[0-9]{4}/') desc nulls last,
             page.source_url like '%?%', page.source_url like '%//www.%',
             length(page.source_url), page.source_url, page.created_at, page.version_id
"""
SAME_TEXT = """page.text_sha256 =
    (select text_sha256 from document_versions where version_id = :version_id) and"""
INDEXABLE = CHOICE.replace("{only}", "")  # all versions that belong in the index
# The choice among some texts' copies. "not materialized" lets Postgres look at those copies only,
# instead of building the list of all versions first (75 ms a call, against 3 ms).
NARROW = CHOICE.replace("usable as (", "usable as not materialized (")
INDEXABLE_COPIES = NARROW.replace("{only}", SAME_TEXT)
# The texts a rule of the register points at, by file or by page. Every search of a student asks.
RULE_TEXTS = """page.text_sha256 in (
    select v.text_sha256 from document_versions v join rules r on v.sha256 = r.sha256
    union
    select v.text_sha256 from document_versions v
        join documents d on d.doc_id = v.doc_id join rules r on d.url_key = r.page) and"""
INDEXABLE_RULES = NARROW.replace("{only}", RULE_TEXTS)


@dataclass(frozen=True)
class ParsedVersion:
    """A version as the clean stage needs it; `parsed_uri` is None when it has no document tree."""

    doc_id: str
    source_url: str
    parsed_uri: str | None
    sha256: str


@dataclass(frozen=True)
class Labels:
    """What a document is, who publishes it and when it counts (DESIGN section 7.3)."""

    title: str
    doc_type: str
    authority: int
    owner_office: str | None = None
    published: date | None = None
    closes_on: date | None = None
    effective_from: date | None = None
    applies_to: dict | None = None  # DESIGN section 7.2; None means everyone


# Find the document tree and the address of a version.
async def get_parsed_version(engine: AsyncEngine, version_id: str) -> ParsedVersion | None:
    async with engine.connect() as connection:
        row = (await connection.execute(text(FIND), {"version_id": version_id})).one_or_none()
    return None if row is None else ParsedVersion(*row)


# Store what the clean stage found out, and decide which version of the page is the current one.
async def record_clean(
    engine: AsyncEngine,
    version_id: str,
    *,
    text_sha256: str | None,
    skip_reason: str | None,
    labels: Labels | None = None,
) -> None:
    version = await get_parsed_version(engine, version_id)
    if version is None:
        raise LookupError(f"unknown version {version_id}")
    keys = {
        "doc_id": version.doc_id,
        "url_key": url_key(version.source_url),
        "translation_key": english_key(version.source_url),
    }
    facts = {"version_id": version_id, "text_sha256": text_sha256, "skip_reason": skip_reason}
    async with engine.begin() as connection:
        await connection.execute(text(LOCK_PAGE), keys)
        await connection.execute(text(SAVE_KEYS), keys)
        await connection.execute(text(SAVE_FACTS), facts)
        await connection.execute(text(SETTLE_STATUS), keys)
        if labels:
            values = asdict(labels) | {"version_id": version_id}
            values["applies_to"] = json.dumps(labels.applies_to) if labels.applies_to else None
            await connection.execute(text(SAVE_VERSION_LABELS), values)
            await connection.execute(text(SAVE_DOCUMENT_LABELS), values)


# The ids of all versions that belong in the index.
async def indexable_versions(engine: AsyncEngine) -> set[str]:
    async with engine.connect() as connection:
        return set((await connection.execute(text(INDEXABLE))).scalars())


# The same choice for one version: only the copies of its text have to be compared.
async def is_indexable(engine: AsyncEngine, version_id: str) -> bool:
    async with engine.connect() as connection:
        query = text(INDEXABLE_COPIES)
        chosen = (await connection.execute(query, {"version_id": version_id})).scalars()
        return version_id in set(chosen)
