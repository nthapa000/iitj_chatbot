"""corpus tables: sources, documents, document_versions, version_links, chunks, retire_overrides

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


# Create the six corpus tables of DESIGN section 9.1 (new tables only, so expand-only).
def upgrade() -> None:
    # Where documents come from: one row per allow-listed source.
    op.execute(
        """
        create table sources (
            source_id text primary key,
            base_url text not null,
            office text not null,
            crawl_plan text not null check (crawl_plan in ('notices', 'pages', 'full')),
            seeds jsonb not null default '[]',
            authority_default integer not null check (authority_default between 1 and 4),
            robots_ok boolean not null default false,
            enabled boolean not null default true,
            last_crawl_at timestamptz
        )
        """
    )
    # A document is a stable family (for example a regulation); its versions hold the files.
    op.execute(
        """
        create table documents (
            doc_id text primary key,
            source_id text not null references sources (source_id),
            title text not null,
            doc_type text not null check (doc_type in (
                'regulation', 'amendment', 'circular', 'fee', 'calendar', 'office_order',
                'notice', 'office_page', 'program', 'dept_page', 'policy',
                'institutional_data', 'contact', 'faq')),
            authority integer not null check (authority between 1 and 4),
            owner_office text,
            canonical_url text
        )
        """
    )
    # One row per file hash. Rows are never deleted (G3); the same file twice is one version (G4).
    op.execute(
        """
        create table document_versions (
            version_id text primary key,
            doc_id text not null references documents (doc_id),
            sha256 text not null,
            raw_uri text,
            source_url text,
            published date,
            effective_from date,
            applies_to jsonb,
            status text not null default 'current'
                check (status in ('current', 'superseded', 'retired')),
            lang text check (lang in ('en', 'hi', 'hi-Latn')),
            translation_of text,
            parse_method text,
            parse_quality real,
            pages integer,
            stage_status jsonb not null default '{}',
            fetched_at timestamptz,
            created_at timestamptz not null default now(),
            unique (doc_id, sha256)
        )
        """
    )
    # The version graph: which version supersedes, amends or translates which.
    op.execute(
        """
        create table version_links (
            from_version text not null references document_versions (version_id),
            to_version text not null references document_versions (version_id),
            type text not null check (type in ('supersedes', 'amends', 'translation_of')),
            confidence real,
            confirmed_by text,
            primary key (from_version, to_version, type)
        )
        """
    )
    # Chunk ids are deterministic uuid v5 values, so re-running a stage gives the same rows.
    op.execute(
        """
        create table chunks (
            chunk_id uuid primary key,
            version_id text not null references document_versions (version_id),
            kind text not null check (kind in (
                'clause', 'table_row', 'table', 'notice', 'faq', 'page')),
            section_path text[],
            page integer,
            bbox double precision[],
            context_header text,
            text text not null,
            tokens integer,
            prev_id uuid,
            next_id uuid,
            parent_id uuid,
            index_version text
        )
        """
    )
    op.execute("create index chunks_version_id_idx on chunks (version_id)")
    # Kill switch and pin: an admin retires or pins a whole document or one version.
    op.execute(
        """
        create table retire_overrides (
            override_id bigint generated always as identity primary key,
            doc_id text,
            version_id text,
            action text not null check (action in ('pin', 'retire')),
            by_admin text not null,
            reason text,
            created_at timestamptz not null default now(),
            check (doc_id is not null or version_id is not null)
        )
        """
    )


# Drop the tables in the reverse order of their dependencies.
def downgrade() -> None:
    for table in (
        "retire_overrides",
        "chunks",
        "version_links",
        "document_versions",
        "documents",
        "sources",
    ):
        op.execute(f"drop table {table}")
