"""whose feedback it is

Revision ID: 0016
Revises: 0015
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


# A rating is kept longer than its answer, so it must name its student itself to be deletable.
# Expand-only (DESIGN section 9.1); ratings given before are filled from their conversations.
def upgrade() -> None:
    op.execute("alter table feedback add column user_id text")
    op.execute(
        """
        update feedback f set user_id = c.user_id
        from messages m join conversations c on c.conversation_id = m.conversation_id
        where m.message_id = f.message_id
        """
    )
    op.execute("create index feedback_user_idx on feedback (user_id)")


def downgrade() -> None:
    op.execute("alter table feedback drop column user_id")
