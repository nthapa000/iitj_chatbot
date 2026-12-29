"""the message log: conversations, messages (by month) and their passages

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


# New tables only, so expand-only (DESIGN section 9.1). The tables belong to `chat`.
def upgrade() -> None:
    op.execute(
        """
        create table conversations (
            conversation_id text primary key,
            user_id text,
            title text,
            summary text,
            created_at timestamptz not null default now(),
            deleted_at timestamptz
        )
        """
    )
    # Only masked text. Partitioned by month for the 180-day retention (p68); the monthly
    # partitions come with that job, until then every row is in the default one (D-088).
    op.execute(
        """
        create table messages (
            message_id text not null,
            conversation_id text not null,
            role text not null check (role in ('user', 'assistant')),
            text_masked text not null,
            rewritten text,
            intent text,
            lang text,
            cohort_used jsonb,
            status text,
            verified boolean,
            index_version text,
            prompt_version text,
            model text,
            latency_ms jsonb,
            tokens jsonb,
            cost_usd numeric(12, 8),
            cache text,
            degrade_level integer,
            created_at timestamptz not null default clock_timestamp(),
            primary key (message_id, created_at)
        ) partition by range (created_at)
        """
    )
    op.execute("create table messages_default partition of messages default")
    op.execute(
        "create index messages_conversation_idx on messages (conversation_id, created_at desc)"
    )
    # The passages an answer was written from, and which of them it cites.
    op.execute(
        """
        create table citations (
            message_id text not null,
            n integer not null,
            chunk_id uuid not null,
            cited boolean not null,
            primary key (message_id, n)
        )
        """
    )


def downgrade() -> None:
    for table in ("citations", "messages", "conversations"):
        op.execute(f"drop table {table}")
