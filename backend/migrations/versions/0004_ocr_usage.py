"""ocr_usage: pages sent to the hosted OCR API per day, for its daily budget (DESIGN section 9.1)

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


# One row per day; the budget check and the count happen in one statement.
def upgrade() -> None:
    op.execute(
        """
        create table ocr_usage (
            day date primary key,
            pages integer not null check (pages >= 0)
        )
        """
    )


# Remove the counter.
def downgrade() -> None:
    op.execute("drop table ocr_usage")
