"""Test the handler timeout: a stuck handler fails its job and does not block the worker."""

import asyncio

from sqlalchemy import text

from ingestion.jobs import queue
from ingestion.jobs.worker import run_worker

FAST_POLL = 0.02


async def test_handler_that_runs_too_long_fails_its_job_and_the_worker_moves_on(engine) -> None:
    stop = asyncio.Event()
    stuck_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/stuck")
    fine_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/fine")

    # The first job never finishes by itself; the second one stops the worker.
    async def handle(job: queue.Job) -> None:
        if job.url.endswith("stuck"):
            await asyncio.sleep(60)
        stop.set()

    await asyncio.wait_for(
        run_worker(
            engine, {"crawl": handle}, stop, poll_seconds=FAST_POLL, handler_timeout_seconds=0.1
        ),
        5,
    )

    async with engine.connect() as connection:
        rows = await connection.execute(text("select job_id, status, error from jobs"))
        found = {row[0]: (row[1], row[2]) for row in rows}
    assert found[stuck_id][0] == "failed"
    assert "TimeoutError" in found[stuck_id][1]
    assert found[fine_id][0] == "done"
