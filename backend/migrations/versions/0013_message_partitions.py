"""monthly partitions of messages for 2027 and 2028

Revision ID: 0013
Revises: 0012
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


# The months of two years, each with its first day in India and the next month's.
def months() -> list[tuple[str, str, str]]:
    found = []
    for year in (2027, 2028):
        for month in range(1, 13):
            after = (year + month // 12, month % 12 + 1)
            start, end = f"{year}-{month:02}-01", f"{after[0]}-{after[1]:02}-01"
            found.append((f"messages_y{year}m{month:02}", start, end))
    return found


# A month cannot be made while the default partition holds rows of it, and this may run after
# January 2027 has begun: those rows are held aside and put back. Rows of other months stay in the
# default partition, so nothing is lost when the months run out (D-093).
def upgrade() -> None:
    made = months()
    first, last = made[0][1], made[-1][2]
    op.execute("lock table messages in access exclusive mode")
    op.execute("create temporary table held (like messages) on commit drop")
    op.execute(
        "with moved as (delete from messages_default "
        f"where created_at >= '{first} 00:00+05:30' and created_at < '{last} 00:00+05:30' "
        "returning *) insert into held select * from moved"
    )
    for name, start, end in made:
        op.execute(
            f"create table {name} partition of messages "
            f"for values from ('{start} 00:00+05:30') to ('{end} 00:00+05:30')"
        )
    op.execute("insert into messages select * from held")
    op.execute("drop table held")


# The rows are moved back to the default partition before a month is dropped.
def downgrade() -> None:
    for name, _, _ in months():
        op.execute(f"alter table messages detach partition {name}")
        op.execute(f"insert into messages select * from {name}")
        op.execute(f"drop table {name}")
