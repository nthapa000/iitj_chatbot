"""baseline: an empty first revision so alembic_version exists from day one

Revision ID: 0001
Revises:
"""

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


# Nothing to create yet; the first tables arrive with PR 2.1.
def upgrade() -> None:
    pass


# Nothing to undo.
def downgrade() -> None:
    pass
