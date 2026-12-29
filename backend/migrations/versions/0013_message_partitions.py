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


# Made ahead, while the default partition holds no row of these months. Rows outside them still go
# to the default one, so nothing is lost when they run out (D-093).
def upgrade() -> None:
    for name, start, end in months():
        op.execute(
            f"create table {name} partition of messages "
            f"for values from ('{start} 00:00+05:30') to ('{end} 00:00+05:30')"
        )


# The rows are moved back to the default partition before a month is dropped.
def downgrade() -> None:
    for name, _, _ in months():
        op.execute(f"alter table messages detach partition {name}")
        op.execute(f"insert into messages select * from {name}")
        op.execute(f"drop table {name}")
