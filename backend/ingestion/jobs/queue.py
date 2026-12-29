"""Postgres job queue: enqueue with a dedup key, claim with SKIP LOCKED, retry, then dead.

All times come from the database (`now()`), so every worker agrees on what is due.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncEngine

from ingestion.jobs.tables import jobs

# A job that fails this many times is dead and waits for a human (DESIGN section 9.1).
MAX_ATTEMPTS = 3
# First retry waits this long; each further failure doubles it.
BACKOFF_BASE_SECONDS = 30
# Statuses that a worker may claim.
CLAIMABLE = ("ready", "failed")


@dataclass(frozen=True)
class Job:
    """A claimed job: what to do (stage) and to what (version or url)."""

    job_id: int
    stage: str
    version_id: str | None
    url: str | None
    attempts: int


# Add a job unless the same stage and target is already pending; return its id or None.
async def enqueue(
    engine: AsyncEngine,
    stage: str,
    *,
    version_id: str | None = None,
    url: str | None = None,
    priority: int = 0,
) -> int | None:
    if version_id is None and url is None:
        raise ValueError("a job needs a version_id or a url")
    statement = (
        pg_insert(jobs)
        .values(stage=stage, version_id=version_id, url=url, priority=priority)
        .on_conflict_do_nothing()
        .returning(jobs.c.job_id)
    )
    async with engine.begin() as connection:
        return (await connection.execute(statement)).scalar_one_or_none()


# Take the next due job in one statement; SKIP LOCKED makes two workers never pick the same row.
async def claim(engine: AsyncEngine) -> Job | None:
    next_due = (
        select(jobs.c.job_id)
        .where(jobs.c.status.in_(CLAIMABLE), jobs.c.run_after <= func.now())
        .order_by(jobs.c.priority.desc(), jobs.c.run_after, jobs.c.job_id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    statement = (
        update(jobs)
        .where(jobs.c.job_id == next_due)
        .values(status="running", attempts=jobs.c.attempts + 1, updated_at=func.now())
        .returning(jobs.c.job_id, jobs.c.stage, jobs.c.version_id, jobs.c.url, jobs.c.attempts)
    )
    async with engine.begin() as connection:
        row = (await connection.execute(statement)).one_or_none()
    return None if row is None else Job(*row)


# Mark a running job done.
async def complete(engine: AsyncEngine, job_id: int) -> None:
    statement = (
        update(jobs)
        .where(jobs.c.job_id == job_id, jobs.c.status == "running")
        .values(status="done", error=None, updated_at=func.now())
    )
    async with engine.begin() as connection:
        await connection.execute(statement)


# Record a failure: retry after a growing delay, or mark the job dead after MAX_ATTEMPTS.
async def fail(engine: AsyncEngine, job_id: int, error: str) -> None:
    out_of_attempts = jobs.c.attempts >= MAX_ATTEMPTS
    backoff_seconds = BACKOFF_BASE_SECONDS * func.power(2, jobs.c.attempts - 1)
    statement = (
        update(jobs)
        .where(jobs.c.job_id == job_id, jobs.c.status == "running")
        .values(
            status=case((out_of_attempts, "dead"), else_="failed"),
            run_after=case(
                (out_of_attempts, jobs.c.run_after),
                else_=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, backoff_seconds),
            ),
            error=error,
            updated_at=func.now(),
        )
    )
    async with engine.begin() as connection:
        await connection.execute(statement)


# Tell the queue a running job is still alive.
async def heartbeat(engine: AsyncEngine, job_id: int) -> None:
    statement = (
        update(jobs)
        .where(jobs.c.job_id == job_id, jobs.c.status == "running")
        .values(updated_at=func.now())
    )
    async with engine.begin() as connection:
        await connection.execute(statement)


# The jobs that died within these hours, as (stage, version_id).
async def recently_dead(engine: AsyncEngine, hours: int) -> set[tuple[str, str]]:
    since = func.now() - func.make_interval(0, 0, 0, 0, hours)
    statement = select(jobs.c.stage, jobs.c.version_id).where(
        jobs.c.status == "dead", jobs.c.updated_at > since
    )
    async with engine.connect() as connection:
        return {(row.stage, row.version_id) for row in await connection.execute(statement)}


# How many jobs have given up since then.
async def count_dead_since(engine: AsyncEngine, since: datetime) -> int:
    statement = select(func.count()).where(jobs.c.status == "dead", jobs.c.updated_at > since)
    async with engine.connect() as connection:
        return (await connection.execute(statement)).scalar_one()
