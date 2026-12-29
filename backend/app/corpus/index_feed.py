"""What the indexer needs from the corpus: a version's chunks and facts, and what is missing."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.index_choice import INDEXABLE, is_indexable

FACTS = """
    select cast(v.version_id as text) as version_id, d.doc_id, d.doc_type, d.authority,
           v.status, v.lang, d.title, v.published, v.applies_to
    from document_versions v join documents d on d.doc_id = v.doc_id
    where v.version_id = :version_id
"""
CHUNKS = """
    select chunk_id, kind, section_path, page, context_header, text
    from chunks where version_id = :version_id order by chunk_id
"""
# Per indexed version: its chunks, those the live build has not seen, and whether it was cut.
GAPS = f"""
    with chosen as ({INDEXABLE})
    select v.version_id, count(c.chunk_id) as chunks,
           count(c.chunk_id) filter (
               where c.index_version is distinct from cast(:live as text)
           ) as unindexed,
           coalesce(cast(v.stage_status -> 'chunk' ->> 'indexable' as boolean), false) as cut
    from chosen join document_versions v on v.version_id = chosen.version_id
    left join chunks c on c.version_id = v.version_id
    group by v.version_id
"""


# What is searched: the header says where the passage comes from.
def with_header(context_header: str | None, passage: str) -> str:
    return f"{context_header}\n{passage}" if context_header else passage


@dataclass(frozen=True)
class IndexChunk:
    """One passage as the indexer reads it."""

    chunk_id: UUID
    kind: str
    section_path: list[str] | None
    page: int | None
    context_header: str | None
    text: str

    @property
    def searched_text(self) -> str:
        return with_header(self.context_header, self.text)


@dataclass(frozen=True)
class IndexEntry:
    """A version that belongs in the index, with the facts search filters on."""

    version_id: str
    doc_id: str
    doc_type: str
    authority: int
    status: str
    lang: str | None
    title: str
    published: date | None
    applies_to: dict | None
    chunks: list[IndexChunk]


@dataclass(frozen=True)
class IndexGaps:
    """`indexable` is every version that belongs in the index; the others are work still to do."""

    indexable: set[str]
    chunked: set[str]
    to_chunk: set[str]
    to_index: set[str]


# The version and its chunks, or None when it does not belong in the index.
async def get_index_entry(engine: AsyncEngine, version_id: str) -> IndexEntry | None:
    if not await is_indexable(engine, version_id):
        return None
    keys = {"version_id": version_id}
    async with engine.connect() as connection:
        facts = (await connection.execute(text(FACTS), keys)).one()
        rows = await connection.execute(text(CHUNKS), keys)
        chunks = [IndexChunk(**row._mapping) for row in rows]
    return IndexEntry(**facts._mapping, chunks=chunks)


# The status of these versions; a version that does not exist is left out.
async def version_statuses(engine: AsyncEngine, version_ids: list[str]) -> dict[str, str]:
    query = text(
        "select version_id, status from document_versions "
        "where version_id = any(cast(:ids as text[]))"
    )
    async with engine.connect() as connection:
        return dict((await connection.execute(query, {"ids": version_ids})).all())


# The document and the indexed text of these chunks, for the reranker and the answer. The status is
# read here because the copy in the index can lag behind a retire.
async def get_passages(engine: AsyncEngine, chunk_ids: list[UUID]) -> dict[UUID, tuple[str, str]]:
    query = text(
        "select c.chunk_id, v.doc_id, c.context_header, c.text from chunks c "
        "join document_versions v on v.version_id = c.version_id "
        "where c.chunk_id = any(cast(:ids as uuid[])) and v.status = 'current'"
    )
    async with engine.connect() as connection:
        rows = await connection.execute(query, {"ids": chunk_ids})
        return {r.chunk_id: (r.doc_id, with_header(r.context_header, r.text)) for r in rows}


# The document id, title and text of these chunks, for people looking at search results.
async def get_previews(engine: AsyncEngine, chunk_ids: list[UUID]) -> dict[UUID, tuple]:
    query = text(
        "select c.chunk_id, d.doc_id, d.title, c.text from chunks c "
        "join document_versions v on v.version_id = c.version_id "
        "join documents d on d.doc_id = v.doc_id where c.chunk_id = any(cast(:ids as uuid[]))"
    )
    async with engine.connect() as connection:
        rows = await connection.execute(query, {"ids": chunk_ids})
        return {row.chunk_id: (row.doc_id, row.title, row.text) for row in rows}


# Remember that the index build has these chunks. A chunk cut anew starts without this mark.
async def mark_indexed(engine: AsyncEngine, chunk_ids: list[UUID], index_version: str) -> None:
    statement = text(
        "update chunks set index_version = :name where chunk_id = any(cast(:ids as uuid[]))"
    )
    async with engine.begin() as connection:
        await connection.execute(statement, {"name": index_version, "ids": chunk_ids})


# After a swap or a rollback no mark can be trusted: the next check compares every version.
async def forget_index_marks(engine: AsyncEngine) -> None:
    statement = text("update chunks set index_version = null where index_version is not null")
    async with engine.begin() as connection:
        await connection.execute(statement)


# Which versions still need their chunks or their points, compared with the live build.
async def index_gaps(engine: AsyncEngine, live: str | None) -> IndexGaps:
    async with engine.connect() as connection:
        rows = (await connection.execute(text(GAPS), {"live": live or ""})).all()
    return IndexGaps(
        indexable={row.version_id for row in rows},
        chunked={row.version_id for row in rows if row.chunks},
        to_chunk={row.version_id for row in rows if not row.chunks and not row.cut},
        to_index={row.version_id for row in rows if row.unindexed},
    )
