"""closes_on: the one deadline of a notice, so that a closed one is never shown as open

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


# A new nullable column only, so the deploy is expand-only.
def upgrade() -> None:
    op.execute("alter table document_versions add column closes_on date")
    # The crawler stored the upload month here, which is no date of the document (D-066).
    op.execute("update document_versions set published = null where published is not null")


# Remove the column again.
def downgrade() -> None:
    op.execute("alter table document_versions drop column closes_on")
