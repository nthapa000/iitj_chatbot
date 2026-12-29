"""Small helpers of the indexing tests."""

from uuid import UUID, uuid4

from sqlalchemy import text

from app.corpus.public import Chunk


def chunk(words: str, chunk_id: UUID | None = None) -> Chunk:
    return Chunk(chunk_id or uuid4(), "clause", words, "Fees.", 3, ["Fees"], 1)


# Run one statement on the test database and return its rows.
async def rows(engine, statement: str) -> list[tuple]:
    async with engine.begin() as connection:
        result = await connection.execute(text(statement))
        return [tuple(row) for row in result] if result.returns_rows else []
