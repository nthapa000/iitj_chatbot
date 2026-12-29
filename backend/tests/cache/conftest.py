"""An async engine on the migrated test database for the semantic cache."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


@pytest.fixture
async def engine(migrated_database_url: str) -> AsyncEngine:
    engine = create_async_engine(migrated_database_url)
    async with engine.begin() as connection:
        await connection.execute(text("truncate semcache"))
    yield engine
    await engine.dispose()
