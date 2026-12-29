"""POST /internal/alerts: what the scheduler checks every few minutes (PR 8.2.1)."""

import pytest
from sqlalchemy import text
from test_schedule_route import SECRET, client  # noqa: F401

from ingestion.jobs import queue

HEADERS = {"Authorization": f"Bearer {SECRET}"}


# Answers that other tests logged would raise alerts of their own.
@pytest.fixture(autouse=True)
async def empty_log(engine) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("truncate conversations, messages cascade"))


async def test_the_route_is_only_for_the_scheduler(client) -> None:  # noqa: F811
    response = await client.post("/internal/alerts")

    assert response.status_code == 401


async def test_a_quiet_system_raises_nothing(client) -> None:  # noqa: F811
    response = await client.post("/internal/alerts", headers=HEADERS)

    assert (response.status_code, response.json()) == (200, {"firing": [], "told": []})


async def test_dead_jobs_and_a_source_nobody_crawled_lately_are_named(client, engine) -> None:  # noqa: F811
    await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/office-of-academics/en/x")
    async with engine.begin() as connection:
        await connection.execute(text("update jobs set status = 'dead', updated_at = now()"))
        old = "update sources set last_crawl_at = now() - interval '2 hours'"
        await connection.execute(text(old))

    response = await client.post("/internal/alerts", headers=HEADERS)

    assert response.json()["firing"] == ["dead_jobs", "stale_source:news"]
