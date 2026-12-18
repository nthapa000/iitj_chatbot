"""Tests for the production guard on dev secrets (review fix, PR 1.1)."""

import pytest
from pydantic import ValidationError

from app.config import DatabaseSettings, Settings
from app.main import create_app


# Remove any secret from the test machine's environment so only the defaults apply.
@pytest.fixture(autouse=True)
def clean_secret_env(monkeypatch) -> None:
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("SCHEDULE_SECRET", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)


# Dev may keep the public default secrets: that is what .env.example is for.
def test_dev_may_use_the_default_secrets() -> None:
    settings = Settings(_env_file=None, app_env="dev")

    assert settings.jwt_secret.get_secret_value() == "dev-only-change-me"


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


# A Vercel deploy that forgets APP_ENV is still production or preview: the guard must hold.
@pytest.mark.parametrize("vercel_env", ["production", "preview"])
def test_vercel_production_and_preview_refuse_default_secrets(vercel_env: str) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, vercel_env=vercel_env)


# `vercel dev` on a laptop reports "development" and may keep the dev secrets.
def test_vercel_development_may_use_the_default_secrets() -> None:
    settings = Settings(_env_file=None, vercel_env="development")

    assert settings.jwt_secret.get_secret_value() == "dev-only-change-me"


# A repr, log line or traceback of Settings must never show a secret (AGENTS.md section 3 rule 12).
def test_secrets_never_appear_in_repr_str_or_dump() -> None:
    secrets = ["s3cret-jwt", "s3cret-qdrant", "p4ssw0rd-db", "s3cret-redis", "s3cret-llm"]
    settings = Settings(
        _env_file=None,
        jwt_secret=secrets[0],
        qdrant_api_key=secrets[1],
        database_url=f"postgresql+psycopg://user:{secrets[2]}@host/db",
        redis_url=f"redis://:{secrets[3]}@host:6379/0",
        llm_api_key=secrets[4],
    )

    shown = repr(settings) + str(settings) + settings.model_dump_json()

    assert not any(secret in shown for secret in secrets)


# The start-up error names the bad secret but must not echo the good one back (logs, tracebacks).
def test_validation_error_does_not_echo_the_real_secrets() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, app_env="prod", jwt_secret="real-jwt-do-not-print")

    assert "SCHEDULE_SECRET" in str(error.value)
    assert "real-jwt-do-not-print" not in str(error.value)


# Migrations need only the database URL: a deploy step must not need app secrets it never uses.
def test_database_settings_load_in_prod_without_app_secrets(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pw@db.example/app")

    settings = DatabaseSettings()

    assert settings.database_url.get_secret_value().endswith("@db.example/app")
