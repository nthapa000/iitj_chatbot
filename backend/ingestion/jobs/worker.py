"""Worker loop: claim a job, run the handler of its stage, record the result, repeat.

Run it with `make worker`. On SIGTERM or Ctrl+C it finishes the job in hand and then exits.
"""

import asyncio
import contextlib
import logging
import signal
import time
from collections.abc import Awaitable, Callable
from functools import partial

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import DatabaseSettings, Settings
from app.shared.public import AppError, ErrorCode, configure_telemetry, mask, span
from ingestion.chunking.handler import chunk_handler_from_settings
from ingestion.clean.handler import clean_handler_from_settings
from ingestion.crawler.handler import crawl_handler_from_settings
from ingestion.indexing.handler import index_handler_from_settings
from ingestion.indexing.reconcile import reconcile
from ingestion.jobs import queue
from ingestion.parser.handler import parse_handler_from_settings

logger = logging.getLogger("askiitj.worker")

Handler = Callable[[queue.Job], Awaitable[None]]

# How long an idle worker waits before it asks the queue again.
POLL_SECONDS = 2.0
# How often a running job tells the queue it is alive.
HEARTBEAT_SECONDS = 30.0
# Longest error text stored on a failed job.
MAX_ERROR_CHARS = 500

# Longest a handler may run; a stuck job then fails and is retried instead of blocking the worker.
HANDLER_TIMEOUT_SECONDS = 1800.0
# How often an idle worker compares the corpus with the index.
HOUSEKEEPING_SECONDS = 3600.0
# Wait after a model service that is down or out of quota, so that it is not asked in a tight loop.
OUTAGE_PAUSE_SECONDS = 60.0


# Keep touching a running job until the worker cancels this task.
async def keep_alive(engine: AsyncEngine, job_id: int, every_seconds: float) -> None:
    while True:
        await asyncio.sleep(every_seconds)
        await queue.heartbeat(engine, job_id)


# Run one claimed job with its handler and record done or failed (error text is masked).
# Returns True when it failed because a model service did not answer.
async def process(
    engine: AsyncEngine,
    job: queue.Job,
    handlers: dict[str, Handler],
    heartbeat_seconds: float,
    handler_timeout_seconds: float,
) -> bool:
    handler = handlers.get(job.stage)
    if handler is None:
        await queue.fail(engine, job.job_id, f"no handler for stage {job.stage}")
        return False
    heartbeat = asyncio.create_task(keep_alive(engine, job.job_id, heartbeat_seconds))
    try:
        with span(f"job.{job.stage}", job_id=job.job_id):
            async with asyncio.timeout(handler_timeout_seconds):
                await handler(job)
    except Exception as error:
        message = mask(f"{type(error).__name__}: {error}")[:MAX_ERROR_CHARS]
        await queue.fail(engine, job.job_id, message)
        return isinstance(error, AppError) and error.code is ErrorCode.UPSTREAM_UNAVAILABLE
    else:
        await queue.complete(engine, job.job_id)
    finally:
        heartbeat.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat
    return False


# Sleep for the poll interval, but wake at once when the stop flag is set.
async def sleep_unless_stopped(stop: asyncio.Event, seconds: float) -> None:
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(stop.wait(), seconds)


# A failing housekeeping run is logged and tried again later; the worker goes on.
async def keep_house(task: Callable[[], Awaitable[None]]) -> None:
    try:
        await task()
    except Exception as error:
        logger.warning("housekeeping failed", extra={"error_type": type(error).__name__})


# Work through the queue until `stop` is set; a job already running is always finished first.
async def run_worker(
    engine: AsyncEngine,
    handlers: dict[str, Handler],
    stop: asyncio.Event,
    *,
    poll_seconds: float = POLL_SECONDS,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
    handler_timeout_seconds: float = HANDLER_TIMEOUT_SECONDS,
    on_idle: Callable[[], Awaitable[None]] | None = None,
    idle_every: float = HOUSEKEEPING_SECONDS,
    outage_pause: float = OUTAGE_PAUSE_SECONDS,
) -> None:
    due = 0.0  # the first idle moment runs the housekeeping
    while not stop.is_set():
        job = await queue.claim(engine)
        if job is None:
            if on_idle and time.monotonic() >= due:
                due = time.monotonic() + idle_every
                await keep_house(on_idle)
                continue
            await sleep_unless_stopped(stop, poll_seconds)
            continue
        if await process(engine, job, handlers, heartbeat_seconds, handler_timeout_seconds):
            await sleep_unless_stopped(stop, outage_pause)


# Start the worker against DATABASE_URL and turn SIGTERM and Ctrl+C into a stop request.
async def main() -> None:
    engine = create_async_engine(
        DatabaseSettings().database_url.get_secret_value(), pool_pre_ping=True
    )
    configure_telemetry()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signal_number, lambda *_: loop.call_soon_threadsafe(stop.set))
    try:
        settings = Settings()
        handlers = {
            "crawl": crawl_handler_from_settings(engine, settings),
            "parse": parse_handler_from_settings(engine, settings),
            "clean": clean_handler_from_settings(engine, settings),
            "chunk": chunk_handler_from_settings(engine, settings),
            "index": index_handler_from_settings(engine, settings),
        }
        await run_worker(engine, handlers, stop, on_idle=partial(reconcile, engine))
    finally:
        await engine.dispose()


# The selector loop is needed on Windows: async psycopg cannot use the default loop.
if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
