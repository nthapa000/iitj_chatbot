"""Tests for the worker loop (PR 2.1.4): dispatch by stage, failures, graceful stop, heartbeat."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.shared.public import AppError, ErrorCode
from ingestion.jobs import queue
from ingestion.jobs.worker import run_worker

FAST_POLL = 0.02


# Read (status, error) of one job.
async def read_job(engine: AsyncEngine, job_id: int) -> tuple[str, str | None]:
    async with engine.connect() as connection:
        result = await connection.execute(
            text("select status, error from jobs where job_id = :id"), {"id": job_id}
        )
        return tuple(result.one())


# Wait until a condition on the database is true, or fail the test after a few seconds.
async def wait_for(condition, seconds: float = 5.0) -> None:
    async with asyncio.timeout(seconds):
        while not await condition():
            await asyncio.sleep(0.02)


# Each job goes to the handler of its stage and is then marked done.
async def test_worker_runs_each_job_with_the_handler_of_its_stage(engine) -> None:
    seen: list[tuple[str, str | None]] = []
    stop = asyncio.Event()

    # Record the job; stop the worker after the second one.
    async def handle(job: queue.Job) -> None:
        seen.append((job.stage, job.url or job.version_id))
        if len(seen) == 2:
            stop.set()

    crawl_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/a")
    parse_id = await queue.enqueue(engine, "parse", version_id="reg-pg@2026-07")

    await asyncio.wait_for(
        run_worker(engine, {"crawl": handle, "parse": handle}, stop, poll_seconds=FAST_POLL), 5
    )

    assert sorted(seen) == [("crawl", "https://iitj.ac.in/a"), ("parse", "reg-pg@2026-07")]
    assert (await read_job(engine, crawl_id))[0] == "done"
    assert (await read_job(engine, parse_id))[0] == "done"


# A stage with no handler fails its job with a clear error; the worker keeps running.
async def test_a_stage_without_a_handler_fails_the_job(engine) -> None:
    stop = asyncio.Event()
    job_id = await queue.enqueue(engine, "index", version_id="reg-pg@2026-07")
    worker = asyncio.create_task(run_worker(engine, {}, stop, poll_seconds=FAST_POLL))

    async def failed() -> bool:
        return (await read_job(engine, job_id))[0] == "failed"

    await wait_for(failed)
    stop.set()
    await worker

    assert "no handler for stage index" in (await read_job(engine, job_id))[1]


# A handler that raises fails only its own job, with personal data masked in the stored error.
async def test_a_failing_handler_fails_its_job_and_masks_the_error(engine) -> None:
    stop = asyncio.Event()
    bad_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/bad")
    good_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/good")

    # Fail the first job with a personal email in the message; finish the second and stop.
    async def handle(job: queue.Job) -> None:
        if job.url.endswith("bad"):
            raise ValueError("cannot read page of ravi@gmail.com")
        stop.set()

    await asyncio.wait_for(run_worker(engine, {"crawl": handle}, stop, poll_seconds=FAST_POLL), 5)

    status, error = await read_job(engine, bad_id)
    assert status == "failed"
    assert "ValueError" in error
    assert "ravi@gmail.com" not in error
    assert (await read_job(engine, good_id))[0] == "done"


# Stopping while a job runs: the job finishes and is marked done, the next job is not started.
async def test_stop_lets_the_current_job_finish_and_starts_no_new_one(engine) -> None:
    stop = asyncio.Event()
    started = asyncio.Event()
    release = asyncio.Event()
    first_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/first")
    second_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/second")

    # Hold the first job open until the test has asked the worker to stop.
    async def handle(job: queue.Job) -> None:
        started.set()
        await release.wait()

    worker = asyncio.create_task(
        run_worker(engine, {"crawl": handle}, stop, poll_seconds=FAST_POLL)
    )
    await started.wait()
    stop.set()
    release.set()
    await asyncio.wait_for(worker, 5)

    assert (await read_job(engine, first_id))[0] == "done"
    assert (await read_job(engine, second_id))[0] == "ready"


# While a job runs, the worker keeps touching updated_at (the heartbeat).
async def test_heartbeat_keeps_updated_at_fresh_while_a_job_runs(engine) -> None:
    stop = asyncio.Event()
    fresh: list[bool] = []
    job_id = await queue.enqueue(engine, "crawl", url="https://iitj.ac.in/slow")

    # Age the row, wait a few heartbeats, then look at how old updated_at is.
    async def handle(job: queue.Job) -> None:
        async with engine.begin() as connection:
            await connection.execute(
                text("update jobs set updated_at = now() - interval '1 hour' where job_id = :id"),
                {"id": job.job_id},
            )
        await asyncio.sleep(0.3)
        async with engine.connect() as connection:
            result = await connection.execute(
                text(
                    "select now() - updated_at < interval '1 minute' from jobs where job_id = :id"
                ),
                {"id": job.job_id},
            )
            fresh.append(result.scalar())
        stop.set()

    await asyncio.wait_for(
        run_worker(engine, {"crawl": handle}, stop, poll_seconds=FAST_POLL, heartbeat_seconds=0.05),
        5,
    )

    assert fresh == [True]
    assert (await read_job(engine, job_id))[0] == "done"


# Between jobs the worker does its housekeeping, once per interval, and survives its failure.
async def test_an_idle_worker_runs_its_housekeeping_once_per_interval(engine) -> None:
    calls: list[int] = []
    stop = asyncio.Event()

    async def housekeeping() -> None:
        calls.append(1)
        raise RuntimeError("database away")

    worker = asyncio.create_task(
        run_worker(engine, {}, stop, poll_seconds=FAST_POLL, on_idle=housekeeping, idle_every=60)
    )
    await asyncio.sleep(FAST_POLL * 10)
    stop.set()
    await asyncio.wait_for(worker, 5)

    assert calls == [1]


# A service that is down or out of quota must not be asked again and again without a pause.
async def test_the_worker_waits_after_the_model_service_failed(engine) -> None:
    for version_id in ("a", "b"):
        await queue.enqueue(engine, "index", version_id=version_id)
    stop, ran = asyncio.Event(), []

    async def handler(job: queue.Job) -> None:
        ran.append(job.version_id)
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, "down")

    worker = asyncio.create_task(
        run_worker(engine, {"index": handler}, stop, poll_seconds=FAST_POLL, outage_pause=60)
    )
    await asyncio.sleep(0.5)
    stop.set()
    await asyncio.wait_for(worker, timeout=5)

    assert ran == ["a"]
