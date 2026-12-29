"""the semantic cache, and a revision number for the live index

Revision ID: 0015
Revises: 0014
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


# Expand-only (DESIGN section 9.1): a new table that belongs to `cache`, and a column with a
# default on `index_versions`. The column counts changes of the points, for the cache keys (D-097).
def upgrade() -> None:
    op.execute(
        """
        create table semcache (
            key text primary key,
            scope text not null,
            vector halfvec(1024) not null,
            entities text[] not null,
            payload jsonb not null,
            created_at timestamptz not null default now()
        )
        """
    )
    op.execute("create index semcache_scope on semcache (scope)")
    op.execute("alter table index_versions add column revision bigint not null default 0")


def downgrade() -> None:
    op.execute("alter table index_versions drop column revision")
    op.execute("drop table semcache")
