"""numbers on published lists, as hashes

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


# A new table only, so expand-only (DESIGN section 9.1). It belongs to `corpus` and holds no name
# and no number: a hash of the number, where it stands, and a status word if the list gives one.
def upgrade() -> None:
    op.execute(
        """
        create table list_rows (
            version_id text not null references document_versions (version_id) on delete cascade,
            key_hash text not null,
            page integer not null,
            status text,
            verified boolean not null,
            primary key (key_hash, version_id)
        )
        """
    )
    op.execute("create index list_rows_version on list_rows (version_id)")


def downgrade() -> None:
    op.execute("drop table list_rows")
