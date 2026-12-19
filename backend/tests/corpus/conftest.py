"""Fixtures for the corpus tests: an async engine on the migrated test database."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


# A fresh async engine with an empty sources table (and what depends on it) for each test.
@pytest.fixture
async def engine(migrated_database_url: str) -> AsyncEngine:
    engine = create_async_engine(migrated_database_url)
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
    yield engine
    await engine.dispose()
