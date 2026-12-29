"""A found passage as the answer reads it: small to big, with what a citation shows (p41, p55)."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncEngine

FOUND = """
    select c.chunk_id, c.parent_id, c.kind, c.page, c.section_path, c.context_header, c.text,
           d.title, v.published, v.source_url
    from chunks c
    join document_versions v on v.version_id = c.version_id
    join documents d on d.doc_id = v.doc_id
    where c.chunk_id = any(cast(:ids as uuid[])) and v.status = 'current'
"""
# The bigger passages: each parent and the chunks named after it.
GROUPS = """
    select chunk_id, parent_id, kind, next_id, text, tokens from chunks
    where chunk_id = any(cast(:ids as uuid[])) or parent_id = any(cast(:ids as uuid[]))
"""


@dataclass(frozen=True)
class Context:
    """One passage for the answer. `covers` names the chunks its text holds."""

    chunk_id: UUID
    title: str
    section: str | None
    page: int
    published: date | None
    url: str
    text: str
    covers: frozenset[UUID]


# A table row is read with the first piece of its table; a clause with the others under its
# heading, in order.
def group_of(found: RowMapping, members: dict[UUID, RowMapping]) -> list[RowMapping]:
    parent = members.get(found["parent_id"])
    if parent is None:
        return []
    if found["kind"] == "table_row":
        return [parent]
    group, current = [], parent
    while current is not None and current["parent_id"] == found["parent_id"]:
        group.append(current)
        current = members.get(current["next_id"])
    # A chunk left out of the index leaves a gap; what lies beyond it is read on its own.
    reached = any(member["chunk_id"] == found["chunk_id"] for member in group)
    return group if reached else []


# The words of a passage with its group. A long table is cut into pieces and a row's parent is the
# first of them, so the row itself always goes in.
def words_of(found: RowMapping, group: list[RowMapping]) -> str:
    words = [member["text"] for member in group] or [found["text"]]
    if group and found["kind"] == "table_row":
        words = [found["text"], *words]
    header = found["context_header"]
    return "\n".join([header, *words] if header else words)


# The passage with its group when that fits the budget, else on its own. A table already sent is
# not sent again.
def build(
    found: RowMapping, members: dict[UUID, RowMapping], max_tokens: int, sent: set[UUID]
) -> Context:
    seen_table = found["kind"] == "table_row" and found["parent_id"] in sent
    group = [] if seen_table else group_of(found, members)
    if sum(member["tokens"] or 0 for member in group) > max_tokens:
        group = []
    covers = {found["chunk_id"], *(member["chunk_id"] for member in group)}
    return Context(
        found["chunk_id"],
        found["title"],
        " > ".join(found["section_path"] or []) or None,
        found["page"] or 1,
        found["published"],
        found["source_url"] or "",
        words_of(found, group),
        frozenset(covers),
    )


# The passages of these chunks that may still be shown, in the order asked. A chunk whose words an
# earlier passage holds is left out.
async def get_contexts(
    engine: AsyncEngine, chunk_ids: list[UUID], max_tokens: int
) -> list[Context]:
    async with engine.connect() as connection:
        rows = (await connection.execute(text(FOUND), {"ids": chunk_ids})).mappings()
        found = {row["chunk_id"]: row for row in rows}
        parents = [row["parent_id"] for row in found.values() if row["parent_id"]]
        rows = await connection.execute(text(GROUPS), {"ids": parents})
        members = {row["chunk_id"]: row for row in rows.mappings()}
    passages, sent = [], set()
    for chunk_id in chunk_ids:
        if chunk_id in found and chunk_id not in sent:
            passages.append(build(found[chunk_id], members, max_tokens, sent))
            sent |= passages[-1].covers
    return passages


# The stored chunk a citation names, unless its document was retired.
CITED = """
    select d.title, c.section_path, c.page, c.bbox, v.published, v.source_url, c.text
    from chunks c
    join document_versions v on v.version_id = c.version_id
    join documents d on d.doc_id = v.doc_id
    where c.chunk_id = :id and v.status <> 'retired'
"""


# What a student sees when a citation is opened; None when there is nothing to show.
async def get_cited_chunk(engine: AsyncEngine, chunk_id: UUID) -> dict | None:
    async with engine.connect() as connection:
        row = (await connection.execute(text(CITED), {"id": chunk_id})).mappings().first()
    if row is None:
        return None
    return {
        "title": row["title"],
        "section": " > ".join(row["section_path"] or []) or None,
        "page": row["page"] or 1,
        "bbox": row["bbox"],
        "published": row["published"],
        "official_url": row["source_url"] or "",
        "text": row["text"],
    }
