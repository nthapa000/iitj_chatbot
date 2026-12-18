"""Shared test setup: no test may depend on the developer's own .env file."""

import pytest

from app.config import DatabaseSettings, Settings
from app.llm_gateway import gateway


# Turn the .env file off for every test, so results are the same on every machine.
@pytest.fixture(autouse=True)
def ignore_local_env_file(monkeypatch) -> None:
    for settings_class in (Settings, DatabaseSettings):
        monkeypatch.setitem(settings_class.model_config, "env_file", None)


# The gateway caches settings and providers; clear them so each test starts clean.
@pytest.fixture(autouse=True)
def fresh_gateway(monkeypatch):
    for name in ("LLM_PROVIDER", "EMBED_PROVIDER", "RERANK_PROVIDER", "EMBED_DIM"):
        monkeypatch.delenv(name, raising=False)
    gateway.get_settings.cache_clear()
    gateway.get_provider.cache_clear()
    yield
    gateway.get_settings.cache_clear()
    gateway.get_provider.cache_clear()
