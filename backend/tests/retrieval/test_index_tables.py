"""The tables of the search index and the audit log (migration 0008, D-072)."""

from sqlalchemy import text

COLUMN_TYPES = """
    select a.attname, format_type(a.atttypid, a.atttypmod)
    from pg_attribute a where a.attrelid = cast(:table as regclass) and a.attnum > 0
"""


# Vectors are stored at half precision, keywords as a sparse vector: that is what fits Neon.
async def test_points_hold_a_half_precision_and_a_sparse_vector(engine) -> None:
    async with engine.connect() as connection:
        rows = await connection.execute(text(COLUMN_TYPES), {"table": "index_points"})
        types = dict(rows.all())

    assert types["dense"] == "halfvec(1024)"
    assert types["sparse"] == "sparsevec(1000000000)"
    assert types["terms"] == "integer[]"


# Two indexes can never both be the one that answers, nor both be in the making.
async def test_there_is_at_most_one_live_and_one_building_index(engine) -> None:
    query = text("select indexdef from pg_indexes where indexname = 'index_versions_one_idx'")
    async with engine.connect() as connection:
        definition = (await connection.execute(query)).scalar_one()

    assert "UNIQUE" in definition
    assert "live" in definition and "building" in definition
