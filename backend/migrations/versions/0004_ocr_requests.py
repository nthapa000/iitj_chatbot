"""ocr_requests: files sent to the hosted OCR API, for its daily budget (DESIGN section 9.1)

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


# One row per file: the day it was last sent, its pages, and the API's name for the request.
def upgrade() -> None:
    op.execute(
        """
        create table ocr_requests (
            sha256 text primary key,
            day date not null,
            pages integer not null check (pages >= 0),
            batch_id text
        )
        """
    )


# Remove the table.
def downgrade() -> None:
    op.execute("drop table ocr_requests")
