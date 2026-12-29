"""The numbers on published lists, kept as hashes for an exact-match lookup (D-096, ADR 0006)."""

import hashlib
import re
from dataclasses import asdict, dataclass
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

# Some lists glue the number of their row to the front of an application number.
ROW_NUMBER_IN_FRONT = re.compile(r"\d{1,2}(202\d{10})")
MAX_LISTS = 5  # one number is rarely on more

DELETE_ROWS = "delete from list_rows where version_id = :version_id"
INSERT_ROW = """
    insert into list_rows (version_id, key_hash, page, status, verified)
    values (:version_id, :key_hash, :page, :status, :verified)
    on conflict do nothing
"""
# Every retired version loses its rows, whatever took it out of use.
DELETE_RETIRED = """
    delete from list_rows r using document_versions v
    where v.version_id = r.version_id and v.status = 'retired' and v.doc_id = :doc_id
"""
ANY_ROW = "select exists (select 1 from list_rows)"
FIND = """
    select d.title, r.page, v.published, v.source_url as url, r.status, r.verified
    from list_rows r
    join document_versions v on v.version_id = r.version_id
    join documents d on d.doc_id = v.doc_id
    where r.key_hash = :key_hash and v.status = 'current' and v.skip_reason is null
    order by v.published desc nulls last, d.title
    limit :count
"""


@dataclass(frozen=True)
class ListRow:
    """One number on one list: never the number itself, never a name."""

    key_hash: str
    page: int
    status: str | None
    verified: bool  # False when the list may have been read wrongly


@dataclass(frozen=True)
class Listing:
    """One published list that holds the number asked about."""

    title: str
    page: int
    published: date | None
    url: str
    status: str | None
    verified: bool


# Spaces, dashes and case do not tell two numbers apart.
def number_key(number: str) -> str:
    plain = re.sub(r"[^A-Z0-9]", "", number.upper())
    glued = ROW_NUMBER_IN_FRONT.fullmatch(plain)
    return hashlib.sha256((glued.group(1) if glued else plain).encode()).hexdigest()


# Put these rows in place of all rows of the version, in one step.
async def replace_list_rows(engine: AsyncEngine, version_id: str, rows: list[ListRow]) -> None:
    values = [asdict(row) | {"version_id": version_id} for row in rows]
    async with engine.begin() as connection:
        await connection.execute(text(DELETE_ROWS), {"version_id": version_id})
        if values:
            await connection.execute(text(INSERT_ROW), values)


# Called in the transaction that retires a document.
async def forget_retired_lists(connection: AsyncConnection, doc_id: str) -> None:
    await connection.execute(text(DELETE_RETIRED), {"doc_id": doc_id})


# False while nothing was ever loaded: then "not found" would mean nothing.
async def lists_loaded(engine: AsyncEngine) -> bool:
    async with engine.connect() as connection:
        return (await connection.execute(text(ANY_ROW))).scalar_one()


# The lists on the site that hold exactly this number.
async def find_listed(engine: AsyncEngine, key_hash: str) -> list[Listing]:
    async with engine.connect() as connection:
        values = {"key_hash": key_hash, "count": MAX_LISTS}
        rows = (await connection.execute(text(FIND), values)).mappings().all()
    return [Listing(**row) for row in rows]
