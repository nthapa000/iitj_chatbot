"""Rebuild the search index and swap it in, or go back to the one before.

make reindex              build a new index from the chunks, check it, make it live
make reindex rollback=1   make the previous index live again
"""

import argparse
import asyncio
import logging

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from ingestion.indexing.rebuild import rebuild, undo


async def main(rollback: bool) -> None:
    settings = Settings()
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        if not rollback:
            print(f"embedding with {settings.embed_provider}: {settings.embed_model}")
        model = settings.embed_model
        name = await (undo if rollback else rebuild)(engine, model)
        print(f"live index: {name}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rollback", action="store_true")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("askiitj.llm").setLevel(logging.WARNING)
    arguments = parser.parse_args()
    asyncio.run(main(arguments.rollback), loop_factory=asyncio.SelectorEventLoop)
