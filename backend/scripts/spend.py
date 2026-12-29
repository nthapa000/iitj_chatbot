"""What answers cost over the last week, and what today is heading for: `make spend`."""

import argparse
import asyncio
import selectors
import sys

from app.chat.public import forecast_usd, spend_by_day
from app.config import Settings
from app.llm_gateway.public import spent_today
from app.shared.public import get_engine, now


async def main(days: int) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print("day         answers  written  answer cost USD  per written answer")
    for day in await spend_by_day(get_engine(), days):
        row = f"{day.day}  {day.answers:7}  {day.written:7}  {day.cost_usd:15.4f}"
        print(f"{row}  {day.per_written_usd:18.6f}")
    spent, budget = await spent_today(), Settings().llm_daily_budget_usd
    heading = forecast_usd(spent, now())
    print(f"\ntoday: {spent:.4f} USD of {budget:.2f} spent; at this pace {heading:.4f} by midnight")
    if heading > budget:
        print("the budget will run out before midnight: answers then become search-only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    # psycopg needs the selector loop on Windows.
    loop = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())  # noqa: E731
    asyncio.run(main(parser.parse_args().days), loop_factory=loop)
