"""The chunks of a version: the passages that are searched and cited (DESIGN section 9.1)."""

from dataclasses import asdict, dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.index_choice import is_indexable

FIND_SOURCE = """
    select cast(v.version_id as text) as version_id, d.title, d.doc_type, v.published,
           v.applies_to, v.source_url, v.stage_status -> 'parse' ->> 'parsed_uri' as parsed_uri
    from document_versions v join documents d on d.doc_id = v.doc_id
    where v.version_id = :version_id
"""
# Remember that the version was cut, and whether it belonged in the index then.
MARK_CUT = """
    update document_versions
    set stage_status = stage_status || jsonb_build_object(
        'chunk', jsonb_build_object('status', 'done', 'indexable', cast(:indexable as boolean)))
    where version_id = :version_id
"""
DELETE_CHUNKS = "delete from chunks where version_id = :version_id"
INSERT_CHUNK = """
    insert into chunks (chunk_id, version_id, kind, section_path, page, bbox, context_header,
                        text, tokens, prev_id, next_id, parent_id)
    values (:chunk_id, :version_id, :kind, :section_path, :page, :bbox, :context_header,
            :text, :tokens, :prev_id, :next_id, :parent_id)
"""


@dataclass(frozen=True)
class Chunk:
    """One passage. `context_header` is indexed together with `text`; `parent_id` names the group
    of chunks that together make the bigger passage."""

    chunk_id: UUID
    kind: str  # clause, table_row, table, notice, faq, page
    text: str
    context_header: str
    tokens: int
    section_path: list[str]
    page: int
    bbox: list[float] | None = None
    prev_id: UUID | None = None
    next_id: UUID | None = None
    parent_id: UUID | None = None


@dataclass(frozen=True)
class ChunkSource:
    """What the chunker needs to know about a version that belongs in the index."""

    version_id: str
    title: str
    doc_type: str
    published: date | None
    applies_to: dict | None  # DESIGN section 7.2; None means everyone
    source_url: str
    parsed_uri: str


# The facts of the version, or None when it does not belong in the index.
async def get_chunk_source(engine: AsyncEngine, version_id: str) -> ChunkSource | None:
    if not await is_indexable(engine, version_id):
        return None
    async with engine.connect() as connection:
        row = (await connection.execute(text(FIND_SOURCE), {"version_id": version_id})).one()
    return ChunkSource(**row._mapping)


# Put these chunks in place of all chunks of the version, in one step. `indexable` is False for
# a version that was cut away because it does not belong in the index (D-071).
async def replace_chunks(
    engine: AsyncEngine, version_id: str, chunks: list[Chunk], *, indexable: bool = True
) -> None:
    rows = [asdict(chunk) | {"version_id": version_id} for chunk in chunks]
    async with engine.begin() as connection:
        await connection.execute(text(DELETE_CHUNKS), {"version_id": version_id})
        if rows:
            await connection.execute(text(INSERT_CHUNK), rows)
        await connection.execute(text(MARK_CUT), {"version_id": version_id, "indexable": indexable})
