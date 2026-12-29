"""Shared test setup: no test may depend on the developer's own .env file."""

import asyncio
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from app.cache import store
from app.config import DatabaseSettings, Settings
from app.identity import limits
from app.llm_gateway import budget, gateway
from app.shared import degrade


# Turn the .env file off for every test, so results are the same on every machine.
@pytest.fixture(autouse=True)
def ignore_local_env_file(monkeypatch) -> None:
    for settings_class in (Settings, DatabaseSettings):
        monkeypatch.setitem(settings_class.model_config, "env_file", None)


class NoSpend:
    """Stands in for Redis behind the spend counter: no test may count in a real one."""

    async def get(self, key):
        return None

    async def incrbyfloat(self, key, amount):
        return None

    async def expire(self, key, seconds):
        return None


# The limits then count in this process, as they do when Redis is down.
def no_redis():
    raise ConnectionError("tests use no Redis")


class MemoryRedis:
    """Stands in for Redis behind the answer caches: one empty store for each test."""

    def __init__(self) -> None:
        self.stored: dict[str, str] = {}

    async def get(self, key):
        return self.stored.get(key)

    async def set(self, key, value, ex=None):
        self.stored[key] = value


# No test may read what another one, or the developer's Redis, has cached.
@pytest.fixture(autouse=True)
def cache_redis(monkeypatch) -> MemoryRedis:
    redis = MemoryRedis()
    monkeypatch.setattr(store, "get_redis", lambda: redis)
    monkeypatch.setattr(degrade, "get_redis", lambda: redis)
    return redis


# The gateway caches settings and providers; clear them so each test starts clean.
@pytest.fixture(autouse=True)
def fresh_gateway(monkeypatch):
    for name in (
        "LLM_PROVIDER",
        "LLM_FALLBACK_PROVIDER",
        "LLM_DAILY_BUDGET_USD",
        "EMBED_PROVIDER",
        "RERANK_PROVIDER",
        "EMBED_DIM",
    ):
        monkeypatch.delenv(name, raising=False)
    gateway.get_settings.cache_clear()
    gateway.get_provider.cache_clear()
    gateway.get_embed_provider.cache_clear()
    gateway.get_rerank_provider.cache_clear()
    gateway.get_fallback_provider.cache_clear()
    gateway.breakers.clear()
    budget.spent_here.clear()
    monkeypatch.setattr(budget, "get_redis", NoSpend)
    limits.counted_here.clear()
    monkeypatch.setattr(limits, "get_redis", no_redis)
    yield
    gateway.get_settings.cache_clear()
    gateway.get_provider.cache_clear()
    gateway.get_embed_provider.cache_clear()
    gateway.get_rerank_provider.cache_clear()


# Async psycopg cannot use the default Windows event loop, so async tests use the selector loop.
# On Linux that is the default loop anyway; pytest-asyncio wants a mapping on every platform.
def pytest_asyncio_loop_factories(config, item):
    return {"selector": asyncio.SelectorEventLoop}


# ---- Real Postgres for corpus and ingestion tests (D-025) ----
# SKIP LOCKED and migrations cannot be faked, so these tests use a separate database,
# askiitj_test, on the local container. Start it with `make up`.

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://askiitj:askiitj@127.0.0.1:5432/askiitj_test"


# These tests drop and truncate tables, so they may only run on a database named *_test.
def refuse_non_test_database(database_name: str | None) -> None:
    if not (database_name or "").endswith("_test"):
        pytest.fail(
            f"TEST_DATABASE_URL points at database {database_name!r}; the tests drop its tables, "
            "so its name must end with _test.",
            pytrace=False,
        )


# Create the test database if it is missing and return its URL; fail clearly if Postgres is down.
@pytest.fixture(scope="session")
def database_url() -> str:
    url = make_url(os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL))
    refuse_non_test_database(url.database)
    admin_engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as connection:
            query = text("select 1 from pg_database where datname = :name")
            if connection.execute(query, {"name": url.database}).scalar() is None:
                # A database name cannot be a bound parameter; it comes from our own setting.
                connection.execute(text(f'create database "{url.database}"'))
    except OperationalError:
        pytest.fail("Postgres is not reachable for the corpus and ingestion tests. Run `make up`.")
    finally:
        admin_engine.dispose()
    return url.render_as_string(hide_password=False)


# Return a function that runs "upgrade" or "downgrade" to a revision on the test database.
@pytest.fixture(scope="session")
def migrate(database_url: str):
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))

    def run(action: str, revision: str) -> None:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("DATABASE_URL", database_url)
            getattr(command, action)(config, revision)

    return run


# An empty schema migrated to the newest revision, once per test run.
@pytest.fixture(scope="session")
def migrated_database_url(database_url: str, migrate) -> str:
    engine = create_engine(database_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text("drop schema public cascade"))
        connection.execute(text("create schema public"))
    engine.dispose()
    migrate("upgrade", "head")
    return database_url
