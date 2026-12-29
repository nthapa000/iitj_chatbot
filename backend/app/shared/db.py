"""Async Postgres access: one engine per process and a session per request."""

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import Settings

# Seconds to reach the database. Longer than a query should take: a sleeping Neon database has
# to wake first (D-024). DESIGN section 13.
CONNECT_TIMEOUT_SECONDS = 5


# One engine (connection pool) for the whole process, created on first use.
@lru_cache
def get_engine() -> AsyncEngine:
    url = Settings().database_url.get_secret_value()
    limits = {"connect_timeout": CONNECT_TIMEOUT_SECONDS}
    return create_async_engine(url, pool_pre_ping=True, connect_args=limits)


# FastAPI dependency: give a route its own session and close it afterwards.
async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_sessionmaker(get_engine(), expire_on_commit=False)() as session:
        yield session
