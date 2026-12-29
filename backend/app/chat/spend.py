"""What answers cost, from the message log, and what today will cost at this pace (PR 7.2.4)."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.shared.public import now

# The cost is that of the call that wrote the answer; rewrites count against the budget as well.
BY_DAY = """
    select cast(created_at at time zone 'Asia/Kolkata' as date) as day, count(*) as answers,
           count(model) as written, coalesce(sum(cost_usd), 0) as cost
    from messages
    where role = 'assistant' and created_at >= :since
    group by 1 order by 1
"""
DAY_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class Day:
    """One day in Asia/Kolkata."""

    day: date
    answers: int
    written: int  # answers a model wrote
    cost_usd: float

    @property
    def per_written_usd(self) -> float:
        return self.cost_usd / self.written if self.written else 0.0


# The last `days` days, today included, oldest first.
async def spend_by_day(engine: AsyncEngine, days: int) -> list[Day]:
    first = now().date() - timedelta(days=days - 1)
    since = datetime.combine(first, time(), now().tzinfo)
    async with engine.connect() as connection:
        rows = await connection.execute(text(BY_DAY), {"since": since})
        return [Day(row.day, row.answers, row.written, float(row.cost)) for row in rows]


# Today's cost if the rest of the day goes on like the part gone by. Questions do not come evenly,
# so it is a rough guide; at least an hour is taken as gone.
def forecast_usd(spent_usd: float, at: datetime) -> float:
    gone = at.hour * 3600 + at.minute * 60 + at.second
    return spent_usd * DAY_SECONDS / max(gone, 3600)
