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


# One engine (connection pool) for the whole process, created on first use.
@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(Settings().database_url.get_secret_value(), pool_pre_ping=True)


# FastAPI dependency: give a route its own session and close it afterwards.
async def get_session() -> AsyncIterator[AsyncSession]:
    async with async_sessionmaker(get_engine(), expire_on_commit=False)() as session:
        yield session
