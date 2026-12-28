"""Check data/sources/*.yaml and copy the sources into the database (`make sources`)."""

import asyncio
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import DatabaseSettings
from app.corpus.public import load_contacts, load_exclusions, load_sources, upsert_sources

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "sources"


# Validate the three files first (a bad file stops everything), then upsert the sources.
async def main() -> None:
    sources = load_sources(DATA_DIR / "sources.yaml")
    contacts = load_contacts(DATA_DIR / "contacts.yaml")
    exclusions = load_exclusions(DATA_DIR / "exclusions.yaml")
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    try:
        await upsert_sources(engine, sources)
    finally:
        await engine.dispose()
    patterns = len(exclusions.url_patterns) + len(exclusions.index_url_patterns)
    print(
        f"sources: {len(sources)}, contact offices: {len(contacts)}, exclusion patterns: {patterns}"
    )


# The selector loop is needed on Windows: async psycopg cannot use the default loop.
if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
