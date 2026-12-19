"""Corpus tables as SQLAlchemy Core objects, added when code first needs them (D-025).

Only `sources` is defined so far; it matches migration 0002.
"""

from sqlalchemy import Boolean, Column, DateTime, Integer, MetaData, Table, Text
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

# Where documents come from: one row per allow-listed source (loaded from sources.yaml).
sources = Table(
    "sources",
    metadata,
    Column("source_id", Text, primary_key=True),
    Column("base_url", Text, nullable=False),
    Column("office", Text, nullable=False),
    Column("crawl_plan", Text, nullable=False),
    Column("seeds", JSONB, nullable=False),
    Column("authority_default", Integer, nullable=False),
    Column("robots_ok", Boolean, nullable=False),
    Column("enabled", Boolean, nullable=False),
    Column("last_crawl_at", DateTime(timezone=True)),
)
