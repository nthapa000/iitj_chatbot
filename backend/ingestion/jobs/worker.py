"""Worker loop: claim a job, run the handler of its stage, record the result, repeat.

Run it with `make worker`. On SIGTERM or Ctrl+C it finishes the job in hand and then exits.
"""

import asyncio
import contextlib
import signal
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import DatabaseSettings, Settings
from app.shared.public import mask
from ingestion.chunking.handler import chunk_handler_from_settings
from ingestion.clean.handler import clean_handler_from_settings
from ingestion.crawler.handler import crawl_handler_from_settings
from ingestion.jobs import queue
from ingestion.parser.handler import parse_handler_from_settings

Handler = Callable[[queue.Job], Awaitable[None]]

# How long an idle worker waits before it asks the queue again.
POLL_SECONDS = 2.0
# How often a running job tells the queue it is alive.
HEARTBEAT_SECONDS = 30.0
# Longest error text stored on a failed job.
MAX_ERROR_CHARS = 500

# Longest a handler may run; a stuck job then fails and is retried instead of blocking the worker.
HANDLER_TIMEOUT_SECONDS = 1800.0


# Keep touching a running job until the worker cancels this task.
async def keep_alive(engine: AsyncEngine, job_id: int, every_seconds: float) -> None:
    while True:
        await asyncio.sleep(every_seconds)
        await queue.heartbeat(engine, job_id)


# Run one claimed job with its handler and record done or failed (error text is masked).
async def process(
    engine: AsyncEngine,
    job: queue.Job,
    handlers: dict[str, Handler],
    heartbeat_seconds: float,
    handler_timeout_seconds: float,
) -> None:
    handler = handlers.get(job.stage)
    if handler is None:
        await queue.fail(engine, job.job_id, f"no handler for stage {job.stage}")
        return
    heartbeat = asyncio.create_task(keep_alive(engine, job.job_id, heartbeat_seconds))
    try:
        async with asyncio.timeout(handler_timeout_seconds):
            await handler(job)
    except Exception as error:
        message = mask(f"{type(error).__name__}: {error}")[:MAX_ERROR_CHARS]
        await queue.fail(engine, job.job_id, message)
    else:
        await queue.complete(engine, job.job_id)
    finally:
        heartbeat.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat


# Sleep for the poll interval, but wake at once when the stop flag is set.
async def sleep_unless_stopped(stop: asyncio.Event, seconds: float) -> None:
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(stop.wait(), seconds)


# Work through the queue until `stop` is set; a job already running is always finished first.
async def run_worker(
    engine: AsyncEngine,
    handlers: dict[str, Handler],
    stop: asyncio.Event,
    *,
    poll_seconds: float = POLL_SECONDS,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
    handler_timeout_seconds: float = HANDLER_TIMEOUT_SECONDS,
) -> None:
    while not stop.is_set():
        job = await queue.claim(engine)
        if job is None:
            await sleep_unless_stopped(stop, poll_seconds)
            continue
        await process(engine, job, handlers, heartbeat_seconds, handler_timeout_seconds)


# Start the worker against DATABASE_URL and turn SIGTERM and Ctrl+C into a stop request.
async def main() -> None:
    engine = create_async_engine(
        DatabaseSettings().database_url.get_secret_value(), pool_pre_ping=True
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signal_number, lambda *_: loop.call_soon_threadsafe(stop.set))
    try:
        # PR 2.6 adds index.
        settings = Settings()
        handlers = {
            "crawl": crawl_handler_from_settings(engine, settings),
            "parse": parse_handler_from_settings(engine, settings),
            "clean": clean_handler_from_settings(engine, settings),
            "chunk": chunk_handler_from_settings(engine, settings),
        }
        await run_worker(engine, handlers, stop)
    finally:
        await engine.dispose()


# The selector loop is needed on Windows: async psycopg cannot use the default loop.
if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
