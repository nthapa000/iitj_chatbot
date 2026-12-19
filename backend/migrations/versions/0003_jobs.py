"""jobs: the Postgres queue every ingestion stage reads from (DESIGN section 9.1)

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


# Create the jobs table and the index that stops the same pending work being queued twice.
def upgrade() -> None:
    op.execute(
        """
        create table jobs (
            job_id bigint generated always as identity primary key,
            version_id text,
            url text,
            stage text not null
                check (stage in ('crawl', 'parse', 'clean', 'chunk', 'context', 'index')),
            status text not null default 'ready'
                check (status in ('ready', 'running', 'done', 'failed', 'dead')),
            attempts integer not null default 0,
            priority integer not null default 0,
            run_after timestamptz not null default now(),
            error text,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            check (version_id is not null or url is not null)
        )
        """
    )
    # One pending job per stage and target; "failed" means waiting for a retry.
    op.execute(
        """
        create unique index jobs_pending_work_idx
            on jobs (stage, coalesce(version_id, url))
            where status in ('ready', 'running', 'failed')
        """
    )
    # The claim query looks for due jobs by priority and age.
    op.execute(
        """
        create index jobs_claim_idx on jobs (priority desc, run_after, job_id)
            where status in ('ready', 'failed')
        """
    )


# Remove the jobs table (its indexes go with it).
def downgrade() -> None:
    op.execute("drop table jobs")
