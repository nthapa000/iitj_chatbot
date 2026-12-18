"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
"""
from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}


# Apply this change. Migrations are expand-only: add first, remove in a later PR.
def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


# Undo this change (local development only).
def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
