"""the search index in Postgres (pgvector) and the audit log

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


# New extension and new tables only, so expand-only (DESIGN sections 9.1 and 9.2, D-072).
def upgrade() -> None:
    op.execute("create extension if not exists vector")
    # One row per build of the index; `live` answers, `building` is being filled.
    op.execute(
        """
        create table index_versions (
            index_version text primary key,
            status text not null check (status in ('building', 'live', 'old')),
            embed_model text not null,
            created_at timestamptz not null default now(),
            retired_at timestamptz
        )
        """
    )
    # At most one live and one building index.
    op.execute(
        "create unique index index_versions_one_idx on index_versions (status) "
        "where status in ('live', 'building')"
    )
    # One row per chunk and index build: the vectors, and the facts that search filters on.
    op.execute(
        """
        create table index_points (
            index_version text not null references index_versions on delete cascade,
            chunk_id uuid not null,
            version_id text not null,
            doc_id text not null,
            doc_type text not null,
            authority smallint not null,
            status text not null,
            lang text,
            programs text[],
            mode text[],
            enrolled_from integer,
            enrolled_to integer,
            published date,
            kind text not null,
            section_path text[],
            page integer,
            title text not null,
            input_sha text not null,
            dense halfvec(1024) not null,
            sparse sparsevec(1000000000) not null,
            terms integer[] not null,
            primary key (index_version, chunk_id)
        )
        """
    )
    op.execute("create index index_points_version_idx on index_points (version_id)")
    op.execute("create index index_points_terms_idx on index_points using gin (terms)")
    op.execute(
        "create index index_points_dense_idx on index_points using hnsw (dense halfvec_cosine_ops)"
    )
    # Who changed what, append-only (the kill switch writes here).
    op.execute(
        """
        create table audit_log (
            id bigint generated always as identity primary key,
            actor text not null,
            action text not null,
            target text not null,
            before jsonb,
            after jsonb,
            at timestamptz not null default now()
        )
        """
    )


# Drop the tables; the extension stays, other tables may use it later.
def downgrade() -> None:
    for table in ("audit_log", "index_points", "index_versions"):
        op.execute(f"drop table {table}")
