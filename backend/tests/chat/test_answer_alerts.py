"""The alerts that are read from the message log (OPERATIONS section 4, PR 8.2.1)."""

from sqlalchemy import text
from test_answers_end_to_end import engine  # noqa: F401
from test_spend import exchange

from app.chat import log as message_log
from app.chat.alerts import answer_alerts


# Write answers with these values; `days_ago` moves them back in time.
async def answers(log, count: int, first: int = 0, days_ago: int = 0, **values) -> None:
    for number in range(first, first + count):
        written = exchange(number, values.get("model"), values.get("cost", 0.0))
        object.__setattr__(written, "status", values.get("status", "answered"))
        object.__setattr__(written, "latency_ms", {"prepare": values.get("first_ms", 200)})
        await message_log.write(log, written)
    if days_ago:
        moved = "update messages set created_at = created_at - make_interval(days => :days)"
        where = " where conversation_id in (select conversation_id from messages"
        where += " where created_at > now() - interval '1 hour')"
        async with log.begin() as connection:
            await connection.execute(text(moved + where), {"days": days_ago})


def names(alerts) -> list[str]:
    return [alert.name for alert in alerts]


async def test_a_quiet_log_raises_nothing(engine) -> None:  # noqa: F811
    assert await answer_alerts(engine) == []
    await answers(engine, 12)
    assert await answer_alerts(engine) == []


async def test_slow_first_words_raise_an_alert(engine) -> None:  # noqa: F811
    await answers(engine, 12, first_ms=2500)

    assert names(await answer_alerts(engine)) == ["slow_first_words"]


async def test_too_few_answers_prove_nothing(engine) -> None:  # noqa: F811
    await answers(engine, 3, first_ms=2500, status="could_not_verify")

    assert await answer_alerts(engine) == []


async def test_answers_that_fail_the_check_raise_an_alert(engine) -> None:  # noqa: F811
    await answers(engine, 18)
    await answers(engine, 2, first=18, status="could_not_verify")

    (alert,) = await answer_alerts(engine)

    assert (alert.name, alert.runbook) == ("verify_failures", "R7")


async def test_not_found_twice_as_often_as_a_week_ago_raises_an_alert(engine) -> None:  # noqa: F811
    await answers(engine, 8, days_ago=7)
    await answers(engine, 2, first=8, days_ago=7, status="not_found")
    await answers(engine, 5, first=10)
    await answers(engine, 5, first=15, status="not_found")

    assert names(await answer_alerts(engine)) == ["not_found_spike"]


async def test_a_day_that_costs_far_more_than_usual_raises_an_alert(engine) -> None:  # noqa: F811
    await answers(engine, 7, days_ago=2, model="model-a", cost=0.05)
    await answers(engine, 4, first=7, model="model-a", cost=0.05)

    assert names(await answer_alerts(engine)) == ["spend"]
