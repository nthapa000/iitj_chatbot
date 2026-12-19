"""The async loop hook in conftest must give pytest-asyncio a mapping on every platform."""

import sys

import pytest

from tests.conftest import pytest_asyncio_loop_factories


# pytest-asyncio rejects None or an empty mapping, so Linux needs an answer too (CI failure).
@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_loop_factories_hook_returns_a_mapping_of_callables(monkeypatch, platform) -> None:
    monkeypatch.setattr(sys, "platform", platform)

    factories = pytest_asyncio_loop_factories(None, None)

    assert factories
    assert all(callable(factory) for factory in factories.values())
