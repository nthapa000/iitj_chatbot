"""The service's numbers come from the message log, one query a panel (PR 8.1.2)."""

from test_answers_end_to_end import engine  # noqa: F401
from test_spend import exchange

from app.chat import log as message_log
from app.chat.metrics import PANELS, read_panel


async def test_every_panel_of_the_dashboards_reads_the_log(engine) -> None:  # noqa: F811
    await message_log.write(engine, exchange(1, "model-a", 0.002))
    await message_log.write(engine, exchange(2, None, 0.0))

    panels = {name: await read_panel(engine, name, days=7) for name in PANELS}

    assert sum(row["answers"] for row in panels["traffic"]) == 2
    assert [(row["status"], row["answers"]) for row in panels["statuses"]] == [("answered", 2)]
    assert panels["cache"][0]["answered_from_cache"] == 0
    assert {row["model"] for row in panels["tokens"]} == {"model-a"}
    assert [row["level"] for row in panels["levels"]] == [0]
