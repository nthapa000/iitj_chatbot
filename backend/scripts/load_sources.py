"""Check data/sources/*.yaml and copy the sources and rules into the database (`make sources`)."""

import asyncio
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import DatabaseSettings
from app.corpus.public import (
    load_contacts,
    load_exclusions,
    load_rule_register,
    load_sources,
    save_rule_register,
    upsert_sources,
)

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "sources"
# The contacts ship with the code, which reads them for the NOT_FOUND card.
CONTACTS = Path(__file__).resolve().parents[1] / "app" / "generation" / "contacts.yaml"


# Validate all files first (a bad file stops everything), then store the sources and the rules.
async def main() -> None:
    sources = load_sources(DATA_DIR / "sources.yaml")
    contacts = load_contacts(CONTACTS)
    exclusions = load_exclusions(DATA_DIR / "exclusions.yaml")
    register = load_rule_register(DATA_DIR / "rule_register.yaml")
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    try:
        await upsert_sources(engine, sources)
        await save_rule_register(engine, register)
    finally:
        await engine.dispose()
    patterns = len(exclusions.url_patterns) + len(exclusions.index_url_patterns)
    print(
        f"sources: {len(sources)}, contact offices: {len(contacts)}, "
        f"exclusion patterns: {patterns}, register entries: {len(register)}"
    )


# The selector loop is needed on Windows: async psycopg cannot use the default loop.
if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
