"""feedback on an answer

Revision ID: 0012
Revises: 0011
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


# A new table only, so expand-only (DESIGN section 9.1). It belongs to `chat`. One row per answer:
# a student's later thumb replaces the earlier one.
def upgrade() -> None:
    op.execute(
        """
        create table feedback (
            feedback_id text primary key,
            message_id text not null unique,
            rating smallint not null check (rating in (-1, 1)),
            reason text,
            comment text,
            review_status text,
            reviewer text,
            fixed_chunk_id uuid,
            created_at timestamptz not null default now()
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table feedback")
