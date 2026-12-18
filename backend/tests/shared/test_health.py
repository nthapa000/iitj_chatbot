"""Tests for the app factory, settings and the liveness endpoint (PR 1.1.1)."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


# Liveness must answer 200 with no dependency running.
def test_healthz_returns_ok_without_any_dependency() -> None:
    client = TestClient(create_app())

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# Settings come from environment variables, with the dev defaults of .env.example.
def test_settings_read_environment_and_keep_dev_defaults(monkeypatch) -> None:
    monkeypatch.setenv("LLM_MODEL", "model-from-env")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    settings = Settings(_env_file=None)

    assert settings.llm_model == "model-from-env"
    assert settings.app_env == "dev"
    assert settings.llm_provider == "fake"
    assert settings.llm_timeout_seconds == 8


# Each call to the factory gives an independent app (tests rely on this).
def test_create_app_returns_a_new_app_each_call() -> None:
    assert create_app() is not create_app()
