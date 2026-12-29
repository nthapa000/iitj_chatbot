"""Application settings read from environment variables (names match .env.example)."""

from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The local .env sits at the repo root, one level above backend/.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


# The public placeholder from .env.example; it must never run outside dev.
DEV_SECRET = "dev-only-change-me"

# Local Postgres of the docker-compose stack (dev only).
DEV_DATABASE_URL = "postgresql+psycopg://askiitj:askiitj@127.0.0.1:5432/askiitj"


# All settings in one place; defaults are the safe dev values of .env.example.
class Settings(BaseSettings):
    # hide_input_in_errors keeps real secrets out of validation error text.
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True)

    # App
    app_env: str = "dev"
    # Set by Vercel itself (production, preview or development); not part of .env.example.
    vercel_env: str = ""
    cors_origins: str = "http://localhost:5173"
    degrade_level: int = 0

    # Stores. 127.0.0.1, not localhost: on Windows localhost tries IPv6 first and waits 2 s.
    database_url: SecretStr = SecretStr(DEV_DATABASE_URL)
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:6379/0")
    blob_read_write_token: SecretStr = SecretStr("")
    blob_local_dir: str = "./data/blob"

    # Chat model, fallback model and spend limits
    llm_provider: str = "fake"
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "fake-main"
    llm_model_small: str = "fake-small"
    llm_fallback_provider: str = "fake"
    llm_fallback_base_url: str = ""
    llm_fallback_api_key: SecretStr = SecretStr("")
    llm_fallback_model: str = "fake-fallback"
    llm_price_in_usd_per_m: float = 0.15
    llm_price_out_usd_per_m: float = 0.60
    llm_timeout_seconds: int = 8
    llm_max_output_tokens: int = 400
    llm_daily_budget_usd: float = 1
    llm_user_daily_tokens: int = 20000

    # Embeddings, rerank and the eval judge
    embed_provider: str = "fake"
    embed_base_url: str = ""
    embed_api_key: SecretStr = SecretStr("")
    embed_model: str = "fake-embed"
    embed_dim: int = 1024
    rerank_provider: str = "fake"
    rerank_base_url: str = ""
    rerank_api_key: SecretStr = SecretStr("")
    rerank_model: str = "fake-rerank"
    eval_judge_provider: str = "fake"
    eval_judge_model: str = "fake-judge"

    # Retrieval
    retrieval_top_k: int = 30
    rerank_top_n: int = 6
    rerank_min_score: float = 0.3
    rerank_max_per_doc: int = 2
    semcache_threshold: float = 0.95
    semcache_enabled: bool = False  # until E9 has measured the threshold (D-097)

    # Identity and rate limits
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    google_allowed_domain: str = "iitj.ac.in"
    jwt_secret: SecretStr = SecretStr(DEV_SECRET)
    jwt_ttl_minutes: int = 30
    user_rate_per_min: int = 20
    user_rate_per_day: int = 300
    guest_rate_per_min: int = 5
    lookup_rate_per_hour: int = 10  # list lookups of one student or guest (D-096)
    lookup_rate_per_day: int = 30
    lookup_address_rate_per_day: int = 100  # everyone behind one address together

    # Crawler
    crawler_user_agent: str = "AskIITJ-bot"
    crawler_contact: str = ""
    crawler_rate_per_sec: float = 1
    crawler_max_file_mb: int = 50
    schedule_secret: SecretStr = SecretStr(DEV_SECRET)

    # Parsing: the hosted MinerU API; without a token new files wait for the next GPU batch
    mineru_api_token: SecretStr = SecretStr("")
    mineru_daily_pages: int = 1000

    # Telemetry
    otel_service_name: str = "askiitj-api"
    otel_exporter_otlp_endpoint: str = ""
    otel_exporter_otlp_headers: SecretStr = SecretStr("")
    langfuse_host: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")

    # Alerts are posted here, for example an ntfy topic; empty means they are only logged.
    alert_webhook_url: SecretStr = SecretStr("")

    # Refuse to start outside dev while a secret is still the public placeholder.
    # "Outside dev" also covers Vercel production and preview, even if APP_ENV was forgotten.
    @model_validator(mode="after")
    def reject_dev_secrets_outside_dev(self) -> "Settings":
        on_vercel = self.vercel_env in ("production", "preview")
        if self.app_env == "dev" and not on_vercel:
            return self
        for name in ("jwt_secret", "schedule_secret"):
            if getattr(self, name).get_secret_value() == DEV_SECRET:
                raise ValueError(f"{name.upper()} is still the dev default; set a real value")
        return self


# Only the database URL, for migrations: a deploy step must not need the app's other secrets.
class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True)

    database_url: SecretStr = SecretStr(DEV_DATABASE_URL)
