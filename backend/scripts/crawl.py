"""Queue a crawl plan (`make crawl plan=notices`), or crawl one source now with a URL cap.

make crawl plan=notices|pages|full     queue the jobs; `make worker` then runs them
python scripts/crawl.py --source academics|all --max-urls 50 [--max-depth 2] [--sitemap]
                                        crawl one source (or all) right now
"""

import argparse
import asyncio
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import DatabaseSettings, Settings
from app.corpus.public import enabled_sources, load_exclusions
from ingestion.crawler.handler import (
    BYTES_PER_MB,
    EXCLUSIONS_FILE,
    crawl_one_source,
    crawler_user_agent,
)
from ingestion.crawler.plans import enqueue_plan
from ingestion.objectstore import LocalObjectStore


# Queue the plan, or crawl one source directly and print what happened.
async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", choices=["notices", "pages", "full"])
    parser.add_argument("--source")
    parser.add_argument("--max-urls", type=int, default=50)
    parser.add_argument("--max-depth", type=int, default=2)
    parser.add_argument("--sitemap", action="store_true", help="also read the site sitemap")
    args = parser.parse_args()
    if bool(args.plan) == bool(args.source):
        parser.error("give exactly one of --plan or --source")
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    try:
        if args.plan:
            print(f"queued {await enqueue_plan(engine, args.plan)} crawl job(s) for {args.plan}")
            return
        settings = Settings()
        sources = {source.source_id: source for source in await enabled_sources(engine)}
        chosen = list(sources.values()) if args.source == "all" else [sources[args.source]]
        for source in chosen:
            report = await crawl_one_source(
                engine,
                LocalObjectStore(Path(settings.blob_local_dir)),
                load_exclusions(EXCLUSIONS_FILE),
                source,
                user_agent=crawler_user_agent(
                    settings.crawler_user_agent, settings.crawler_contact
                ),
                min_interval_seconds=1 / settings.crawler_rate_per_sec,
                max_bytes=settings.crawler_max_file_mb * BYTES_PER_MB,
                max_urls=args.max_urls,
                max_depth=args.max_depth,
                use_sitemap=args.sitemap,
            )
            print(source.source_id, dict(report.counts), "retired:", report.retired, flush=True)
            for failure in report.failures:
                print("  failed:", failure, flush=True)
    finally:
        await engine.dispose()


# The selector loop is needed on Windows: async psycopg cannot use the default loop.
if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
