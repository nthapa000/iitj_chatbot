"""Tests for the corpus tables migration (PR 2.1.1): columns match DESIGN section 9.1."""

from sqlalchemy import create_engine, inspect

# Columns per table, copied from DESIGN section 9.1 (the contract this migration must match).
DESIGN_COLUMNS = {
    "sources": {
        "source_id", "base_url", "office", "crawl_plan", "seeds",
        "authority_default", "robots_ok", "enabled", "last_crawl_at",
    },
    "documents": {
        "doc_id", "source_id", "title", "doc_type", "authority", "owner_office", "canonical_url",
        "url_key", "translation_key",
    },
    "document_versions": {
        "version_id", "doc_id", "sha256", "raw_uri", "source_url", "published", "effective_from",
        "applies_to", "status", "lang", "translation_of", "parse_method", "parse_quality",
        "pages", "stage_status", "fetched_at", "created_at", "text_sha256", "skip_reason",
        "closes_on",
    },
    "version_links": {"from_version", "to_version", "type", "confidence", "confirmed_by"},
    "chunks": {
        "chunk_id", "version_id", "kind", "section_path", "page", "bbox", "context_header",
        "text", "tokens", "prev_id", "next_id", "parent_id", "index_version",
    },
    # DESIGN lists no key for overrides; the migration adds `override_id` to identify a row.
    "list_rows": {"version_id", "key_hash", "page", "status", "verified"},
    "rules": {
        "rule_id", "sha256", "page", "doc_type", "title", "applies_to", "effective_from",
    },
    "retire_overrides": {
        "override_id", "doc_id", "version_id", "action", "by_admin", "reason", "created_at",
    },
}  # fmt: skip


# Read the column names of every corpus table from the migrated test database.
def read_columns(database_url: str) -> dict[str, set[str]]:
    engine = create_engine(database_url)
    inspector = inspect(engine)
    columns = {
        table: {column["name"] for column in inspector.get_columns(table)}
        for table in DESIGN_COLUMNS
        if inspector.has_table(table)
    }
    engine.dispose()
    return columns


# The migration creates each corpus table with exactly the columns of DESIGN section 9.1.
def test_corpus_tables_have_the_columns_of_design_section_9_1(migrated_database_url) -> None:
    assert read_columns(migrated_database_url) == DESIGN_COLUMNS


# Going down to the baseline removes every corpus table, and going up brings them back.
def test_migration_down_removes_the_corpus_tables_and_up_restores_them(
    migrated_database_url, migrate
) -> None:
    migrate("downgrade", "0001")
    assert read_columns(migrated_database_url) == {}

    migrate("upgrade", "head")
    assert read_columns(migrated_database_url) == DESIGN_COLUMNS
