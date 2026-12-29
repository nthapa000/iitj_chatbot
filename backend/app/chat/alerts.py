"""The alerts read from the message log (OPERATIONS section 4, DESIGN section 13)."""

from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.chat.spend import spend_by_day
from app.shared.public import Alert, now

WINDOW = timedelta(minutes=15)
SPIKE_WINDOW = timedelta(hours=1)
WEEK = timedelta(days=7)
MIN_ANSWERS = 10  # fewer answers than this prove nothing
SLOW_FIRST_MS = 2000
UNVERIFIED_SHARE = 0.03
MIN_UNVERIFIED = 2
SPIKE_TIMES = 2
MIN_NOT_FOUND = 5
SPEND_TIMES = 1.5
SPEND_FLOOR_USD = 0.10  # a day cheaper than this is never worth waking anyone for

# `prepare` is the time until the answer can start, so it is what a student waits for first.
COUNTS = """
    select count(*) as answers,
           count(*) filter (where status = 'could_not_verify') as unverified,
           count(*) filter (where status = 'not_found') as not_found,
           percentile_disc(0.95) within group (order by cast(latency_ms->>'prepare' as int))
               as first_p95
    from messages
    where role = 'assistant' and created_at >= :since and created_at < :until
"""


async def _counts(engine: AsyncEngine, until: datetime, length: timedelta):
    async with engine.connect() as connection:
        rows = await connection.execute(text(COUNTS), {"since": until - length, "until": until})
        return rows.one()


# Slow or unverified answers in the last quarter of an hour.
async def _recent_alerts(engine: AsyncEngine, at: datetime) -> list[Alert]:
    seen = await _counts(engine, at, WINDOW)
    if seen.answers < MIN_ANSWERS:
        return []
    found = []
    if (seen.first_p95 or 0) > SLOW_FIRST_MS:
        detail = f"p95 of the wait for the first words is {seen.first_p95} ms"
        found.append(Alert("slow_first_words", detail, "R1"))
    if seen.unverified >= MIN_UNVERIFIED and seen.unverified > UNVERIFIED_SHARE * seen.answers:
        detail = f"{seen.unverified} of {seen.answers} answers failed the check"
        found.append(Alert("verify_failures", detail, "R7"))
    return found


# "Not found" twice as often as in the same hour a week ago points at a broken index.
async def _spike_alerts(engine: AsyncEngine, at: datetime) -> list[Alert]:
    seen = await _counts(engine, at, SPIKE_WINDOW)
    before = await _counts(engine, at - WEEK, SPIKE_WINDOW)
    if min(seen.answers, before.answers) < MIN_ANSWERS or seen.not_found < MIN_NOT_FOUND:
        return []
    if seen.not_found / seen.answers < SPIKE_TIMES * before.not_found / before.answers:
        return []
    detail = f"{seen.not_found} of {seen.answers} answers found nothing"
    return [Alert("not_found_spike", detail, "R4")]


# Today against the average day of the week before.
async def _spend_alerts(engine: AsyncEngine, at: datetime) -> list[Alert]:
    days = await spend_by_day(engine, days=8)
    today_usd = sum(day.cost_usd for day in days if day.day == at.date())
    usual_usd = sum(day.cost_usd for day in days if day.day != at.date()) / 7
    if today_usd <= max(SPEND_TIMES * usual_usd, SPEND_FLOOR_USD):
        return []
    detail = f"today cost ${today_usd:.2f}, a usual day ${usual_usd:.2f}"
    return [Alert("spend", detail, "R8")]


async def answer_alerts(engine: AsyncEngine) -> list[Alert]:
    at = now()
    checks = (_recent_alerts, _spike_alerts, _spend_alerts)
    return [alert for check in checks for alert in await check(engine, at)]
