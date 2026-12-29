"""the text of a withheld answer, kept for review

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


# A nullable column, so expand-only. The review queue is the rows with status could_not_verify.
def upgrade() -> None:
    op.execute("alter table messages add column draft_masked text")


def downgrade() -> None:
    op.execute("alter table messages drop column draft_masked")
