"""What answers cost, and what the day will cost if it goes on like this (PR 7.2.4)."""

from datetime import datetime

from test_answers_end_to_end import engine  # noqa: F401

from app.chat import log as message_log
from app.chat.log import Exchange
from app.chat.spend import forecast_usd, spend_by_day
from app.shared.public import today


def exchange(number: int, model: str | None, cost: float) -> Exchange:
    known = (f"c_{number}", f"ans_{number}", "fees", "fees", "answer", "rule", "en", "answered")
    return Exchange(*known, cohort={}, model=model, cost_usd=cost)


async def test_a_days_answers_and_their_cost_are_added_up(engine) -> None:  # noqa: F811
    await message_log.write(engine, exchange(1, "model-a", 0.002))
    await message_log.write(engine, exchange(2, "model-a", 0.004))
    await message_log.write(engine, exchange(3, None, 0.0))  # a greeting: nothing was written

    (day,) = await spend_by_day(engine, days=7)

    assert (day.day, day.answers, day.written) == (today(), 3, 2)
    assert round(day.cost_usd, 6) == 0.006 and round(day.per_written_usd, 6) == 0.003


def test_the_forecast_keeps_the_pace_of_the_day_so_far() -> None:
    assert forecast_usd(0.25, datetime(2026, 12, 30, 6, 0)) == 1.0
    # Just after midnight one question says little: a whole hour is assumed to have passed.
    assert forecast_usd(0.01, datetime(2026, 12, 30, 0, 1)) == 0.24
