"""The monthly partitions of the message log (PR 6.2.5)."""

from sqlalchemy import create_engine, text

ADD = """
    insert into messages (message_id, conversation_id, role, text_masked, created_at)
    values ('ans_early', 'c_1', 'user', 'asked before the migration ran', '2027-01-02+05:30')
"""
WHERE = "select cast(tableoid as regclass)::text from messages where message_id = 'ans_early'"


# The database may be migrated by hand after the first month has begun.
def test_rows_of_a_month_already_logged_move_into_its_partition(
    migrated_database_url: str, migrate
) -> None:
    engine = create_engine(migrated_database_url)
    try:
        migrate("downgrade", "0012")
        with engine.begin() as connection:
            connection.execute(text("delete from messages"))
            connection.execute(text(ADD))
        migrate("upgrade", "head")
        with engine.connect() as connection:
            assert connection.scalar(text(WHERE)) == "messages_y2027m01"
    finally:
        with engine.begin() as connection:
            connection.execute(text("delete from messages"))
        migrate("upgrade", "head")
        engine.dispose()
