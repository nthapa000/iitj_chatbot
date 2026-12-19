"""Tests for the Postgres job queue (PR 2.1.2): dedup, claim, retry, dead, no double work."""

import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from ingestion.jobs import queue


# Read one job row as a dict, for assertions on status, attempts and error.
async def read_job(engine: AsyncEngine, job_id: int) -> dict:
    async with engine.connect() as connection:
        result = await connection.execute(
            text("select status, attempts, error, run_after > now() as waiting from jobs "
                 "where job_id = :job_id"),
            {"job_id": job_id},
        )  # fmt: skip
        return dict(result.one()._mapping)


# Make a failed job claimable again by moving its run_after into the past.
async def make_due(engine: AsyncEngine, job_id: int) -> None:
    async with engine.begin() as connection:
        await connection.execute(
            text("update jobs set run_after = now() - interval '1 second' where job_id = :id"),
            {"id": job_id},
        )


# A new job is stored as ready with no attempts.
async def test_enqueue_stores_a_ready_job(engine) -> None:
    job_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a")

    job = await read_job(engine, job_id)
    assert (job["status"], job["attempts"]) == ("ready", 0)


# The same stage and target twice while the first is pending is one job, not two.
async def test_enqueue_ignores_a_duplicate_of_a_pending_job(engine) -> None:
    first = await queue.enqueue(engine, "parse", version_id="reg-pg@2026-07")
    second = await queue.enqueue(engine, "parse", version_id="reg-pg@2026-07")

    assert first is not None
    assert second is None


# A different stage or a different target is a different job.
async def test_enqueue_allows_other_stages_and_other_targets(engine) -> None:
    ids = [
        await queue.enqueue(engine, "parse", version_id="reg-pg@2026-07"),
        await queue.enqueue(engine, "clean", version_id="reg-pg@2026-07"),
        await queue.enqueue(engine, "parse", version_id="reg-pg@2026-08"),
    ]

    assert None not in ids
    assert len(set(ids)) == 3


# A job needs a version or a url to work on.
async def test_enqueue_without_a_target_is_refused(engine) -> None:
    with pytest.raises(ValueError):
        await queue.enqueue(engine, "crawl")


# Claiming marks the job running and counts the attempt; an empty queue gives None.
async def test_claim_marks_the_job_running_and_counts_the_attempt(engine) -> None:
    job_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a")

    job = await queue.claim(engine)

    assert job.job_id == job_id
    assert (job.stage, job.url, job.attempts) == ("crawl", "https://iitj.ac.in/a", 1)
    assert (await read_job(engine, job_id))["status"] == "running"
    assert await queue.claim(engine) is None


# Higher priority goes first; equal priority goes in the order it was queued.
async def test_claim_takes_higher_priority_first_then_the_oldest(engine) -> None:
    old = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/old")
    urgent = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/urgent", priority=5)
    new = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/new")

    claimed = [(await queue.claim(engine)).job_id for _ in range(3)]

    assert claimed == [urgent, old, new]


# A completed job is done, and the same work can be queued again later.
async def test_complete_marks_done_and_allows_a_new_job_for_the_same_work(engine) -> None:
    job_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a")
    await queue.claim(engine)

    await queue.complete(engine, job_id)

    assert (await read_job(engine, job_id))["status"] == "done"
    assert await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a") is not None


# A failure keeps the error, waits before the retry, and is claimable again once due.
async def test_fail_schedules_a_retry_with_backoff(engine) -> None:
    job_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a")
    await queue.claim(engine)

    await queue.fail(engine, job_id, "timeout")

    job = await read_job(engine, job_id)
    assert (job["status"], job["error"], job["waiting"]) == ("failed", "timeout", True)
    assert await queue.claim(engine) is None
    await make_due(engine, job_id)
    assert (await queue.claim(engine)).attempts == 2


# A job still waiting for its retry blocks a duplicate, so retries never double up.
async def test_a_job_waiting_for_retry_blocks_a_duplicate(engine) -> None:
    job_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a")
    await queue.claim(engine)
    await queue.fail(engine, job_id, "timeout")

    assert await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a") is None


# After the third failed attempt the job is dead and is never claimed again.
async def test_a_job_that_fails_three_times_is_dead(engine) -> None:
    job_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a")

    for _ in range(queue.MAX_ATTEMPTS):
        await make_due(engine, job_id)
        assert (await queue.claim(engine)).job_id == job_id
        await queue.fail(engine, job_id, "boom")

    assert (await read_job(engine, job_id))["status"] == "dead"
    await make_due(engine, job_id)
    assert await queue.claim(engine) is None


# The heartbeat of a running job moves updated_at forward.
async def test_heartbeat_touches_a_running_job(engine) -> None:
    job_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a")
    await queue.claim(engine)
    async with engine.begin() as connection:
        await connection.execute(
            text("update jobs set updated_at = now() - interval '1 hour' where job_id = :id"),
            {"id": job_id},
        )

    await queue.heartbeat(engine, job_id)

    async with engine.connect() as connection:
        age = await connection.execute(
            text("select now() - updated_at < interval '1 minute' from jobs where job_id = :id"),
            {"id": job_id},
        )
        assert age.scalar() is True


# Three workers drain 50 jobs and every job is done exactly once (run five times in a row).
@pytest.mark.parametrize("run", range(5))
async def test_three_workers_finish_each_of_fifty_jobs_exactly_once(engine, run) -> None:
    job_ids = [
        await queue.enqueue(engine, "crawl", url=f"https://iitj.ac.in/page-{number}")
        for number in range(50)
    ]
    finished: list[int] = []

    # One worker: claim, let the others run, record the job, complete it.
    async def worker() -> None:
        while (job := await queue.claim(engine)) is not None:
            await asyncio.sleep(0)
            finished.append(job.job_id)
            await queue.complete(engine, job.job_id)

    await asyncio.gather(worker(), worker(), worker())

    assert sorted(finished) == sorted(job_ids)
    async with engine.connect() as connection:
        rows = await connection.execute(text("select distinct status, attempts from jobs"))
        assert [tuple(row) for row in rows] == [("done", 1)]
