"""Alembic environment: runs migrations against DATABASE_URL (sync psycopg is fine here)."""

from alembic import context
from sqlalchemy import create_engine

from app.config import DatabaseSettings

# No models yet: later PRs write their migrations by hand (explicit SQL, reviewable).
target_metadata = None


# Apply the pending migrations inside one transaction.
def run_migrations() -> None:
    engine = create_engine(DatabaseSettings().database_url.get_secret_value())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
