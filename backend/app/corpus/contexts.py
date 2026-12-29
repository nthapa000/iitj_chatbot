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


# A table row is read as its whole table; a clause with the others under its heading, in order.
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
    return group


# The passage with its group when that fits the budget, else on its own.
def build(found: RowMapping, members: dict[UUID, RowMapping], max_tokens: int) -> Context:
    group = group_of(found, members)
    if sum(member["tokens"] or 0 for member in group) > max_tokens:
        group = []
    words = "\n".join(member["text"] for member in group) if group else found["text"]
    header = found["context_header"]
    covers = {found["chunk_id"], *(member["chunk_id"] for member in group)}
    return Context(
        found["chunk_id"],
        found["title"],
        " > ".join(found["section_path"] or []) or None,
        found["page"] or 1,
        found["published"],
        found["source_url"] or "",
        f"{header}\n{words}" if header else words,
        frozenset(covers),
    )


# The passages of these chunks that may still be shown, keyed by the chunk asked for.
async def get_contexts(
    engine: AsyncEngine, chunk_ids: list[UUID], max_tokens: int
) -> dict[UUID, Context]:
    async with engine.connect() as connection:
        found = (await connection.execute(text(FOUND), {"ids": chunk_ids})).mappings().all()
        parents = [row["parent_id"] for row in found if row["parent_id"]]
        rows = await connection.execute(text(GROUPS), {"ids": parents})
        members = {row["chunk_id"]: row for row in rows.mappings()}
    return {row["chunk_id"]: build(row, members, max_tokens) for row in found}
