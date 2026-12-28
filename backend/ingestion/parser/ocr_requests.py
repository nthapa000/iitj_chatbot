"""Which files were sent to the hosted OCR API today: each one once, and within the page budget."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.shared.public import today

# What the caller has to do with a file.
SEND, RESUME, WAIT, OVER_BUDGET = "send", "resume", "wait", "over_budget"

# Two workers that ask at the same moment take turns, so neither the file nor the budget goes twice.
ONE_AT_A_TIME = "select pg_advisory_xact_lock(hashtext('ocr_requests'))"
SENT_TODAY = "select batch_id from ocr_requests where sha256 = :sha256 and day = :day"
PAGES_TODAY = "select coalesce(sum(pages), 0) from ocr_requests where day = :day"
CLAIM = """
    insert into ocr_requests (sha256, day, pages) values (:sha256, :day, :pages)
    on conflict (sha256) do update
    set day = excluded.day, pages = excluded.pages, batch_id = null
"""
SAVE_BATCH = "update ocr_requests set batch_id = :batch_id where sha256 = :sha256"
RELEASE = "delete from ocr_requests where sha256 = :sha256"


# Decide what to do with a file, and count its pages when it may be sent. A file sent today is
# resumed with its batch id, or waits while another worker is still sending it.
async def claim(
    engine: AsyncEngine, sha256: str, pages: int, budget: int
) -> tuple[str, str | None]:
    values = {"sha256": sha256, "day": today(), "pages": pages}
    async with engine.begin() as connection:
        await connection.execute(text(ONE_AT_A_TIME))
        sent = (await connection.execute(text(SENT_TODAY), values)).one_or_none()
        if sent is not None:
            return (RESUME, sent.batch_id) if sent.batch_id else (WAIT, None)
        used = (await connection.execute(text(PAGES_TODAY), values)).scalar_one()
        if used + pages > budget:
            return OVER_BUDGET, None
        await connection.execute(text(CLAIM), values)
        return SEND, None


# Remember the request, so that a retry waits for this result instead of sending the file again.
async def save_batch(engine: AsyncEngine, sha256: str, batch_id: str) -> None:
    async with engine.begin() as connection:
        await connection.execute(text(SAVE_BATCH), {"sha256": sha256, "batch_id": batch_id})


# The file could not be sent: give its pages back.
async def release(engine: AsyncEngine, sha256: str) -> None:
    async with engine.begin() as connection:
        await connection.execute(text(RELEASE), {"sha256": sha256})
