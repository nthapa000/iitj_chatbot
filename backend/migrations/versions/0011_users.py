"""users: one row per Google account, with the cohort picked by the student

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


# A new table only, so expand-only (DESIGN section 9.1). It belongs to `identity`. No email is
# stored: the account is known by a hash of Google's id for it (D-092).
def upgrade() -> None:
    op.execute(
        """
        create table users (
            user_id text primary key,
            google_sub_hash text not null unique,
            role text not null default 'student' check (role in ('student', 'admin')),
            program text,
            mode text,
            joined integer,
            cohort_source text check (cohort_source in ('self', 'erp')),
            consent_at timestamptz,
            created_at timestamptz not null default now()
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table users")
