"""Tests for the production guard on dev secrets (review fix, PR 1.1)."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app


# Remove any secret from the test machine's environment so only the defaults apply.
@pytest.fixture(autouse=True)
def clean_secret_env(monkeypatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("SCHEDULE_SECRET", raising=False)


# Dev may keep the public default secrets: that is what .env.example is for.
def test_dev_may_use_the_default_secrets() -> None:
    settings = Settings(_env_file=None, app_env="dev")

    assert settings.jwt_secret == "dev-only-change-me"


# Outside dev, a default JWT secret means tokens signed with a public string.
def test_non_dev_refuses_the_default_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, app_env="prod", schedule_secret="a-real-schedule-secret")


# Same for the schedule secret that protects /internal/schedules.
def test_non_dev_refuses_the_default_schedule_secret() -> None:
    with pytest.raises(ValidationError, match="SCHEDULE_SECRET"):
        Settings(_env_file=None, app_env="prod", jwt_secret="a-real-jwt-secret")


# With real secrets set, production settings load normally.
def test_non_dev_accepts_real_secrets() -> None:
    settings = Settings(
        _env_file=None, app_env="prod", jwt_secret="a-real-jwt", schedule_secret="a-real-schedule"
    )

    assert settings.app_env == "prod"


# The app must fail at start-up, not later on the first request that reads a secret.
def test_app_refuses_to_start_in_prod_with_default_secrets(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")

    with pytest.raises(ValidationError):
        create_app()
