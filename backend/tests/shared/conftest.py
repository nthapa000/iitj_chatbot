"""Shared test setup: no test may depend on the developer's own .env file."""

import pytest

from app.config import DatabaseSettings, Settings


# Turn the .env file off for every test, so results are the same on every machine.
@pytest.fixture(autouse=True)
def ignore_local_env_file(monkeypatch) -> None:
    for settings_class in (Settings, DatabaseSettings):
        monkeypatch.setitem(settings_class.model_config, "env_file", None)
