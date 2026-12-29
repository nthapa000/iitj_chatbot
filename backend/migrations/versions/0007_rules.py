"""rules: which regulation and amendments a student follows (DESIGN section 9.1, D-067)

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


# A copy of the rules in rule_register.yaml, filled by `make sources`. It also names a rule whose
# document we cannot serve right now, so nobody gets the rules of an older batch instead.
def upgrade() -> None:
    op.execute(
        """
        create table rules (
            rule_id text primary key,
            sha256 text unique,
            page text unique,
            doc_type text not null check (doc_type in ('regulation', 'amendment')),
            title text not null,
            applies_to jsonb not null,
            effective_from date,
            check ((sha256 is null) <> (page is null))
        )
        """
    )


# Remove the table.
def downgrade() -> None:
    op.execute("drop table rules")
