"""Writing the points of a version and removing them (PR 2.6.3 and 2.6.4)."""

from uuid import uuid4

from sqlalchemy import text

from app.retrieval.public import (
    Point,
    VersionFacts,
    delete_versions,
    input_sha,
    point_hashes,
    writable_builds,
    write_points,
)


def facts(version_id: str = "doc_a-1", **changes) -> VersionFacts:
    values = {
        "version_id": version_id,
        "doc_id": "doc_a",
        "doc_type": "fee",
        "authority": 1,
        "status": "current",
        "lang": "en",
        "title": "Fee structure",
        "programs": ["MTech"],
        "enrolled_from": 202507,
    }
    return VersionFacts(**values | changes)


def point(text: str, chunk_id=None, dense=True) -> Point:
    vector = [1.0] + [0.0] * 1023 if dense else None
    return Point(chunk_id or uuid4(), "clause", ["Fees"], 1, text, vector)


async def count(engine) -> int:
    async with engine.connect() as connection:
        return (await connection.execute(text("select count(*) from index_points"))).scalar_one()


async def build(engine) -> str:
    return (await writable_builds(engine, "fake-embed"))[0]


# A point keeps the facts search filters on, and a fingerprint of the text it was made from.
async def test_a_point_is_stored_with_the_facts_of_its_version(engine) -> None:
    index, first = await build(engine), point("hostel fee")

    await write_points(engine, index, facts(), [first])

    async with engine.connect() as connection:
        query = "select doc_type, programs, enrolled_from, section_path, terms from index_points"
        row = (await connection.execute(text(query))).one()
    assert (row.doc_type, row.programs, row.enrolled_from) == ("fee", ["MTech"], 202507)
    assert row.section_path == ["Fees"] and len(row.terms) == 2
    assert await point_hashes(engine, index, "doc_a-1") == {first.chunk_id: input_sha("hostel fee")}


# Writing the same points again changes nothing: the job can run twice (G5).
async def test_writing_twice_keeps_the_same_points(engine) -> None:
    index, points = await build(engine), [point("hostel fee"), point("mess fee")]

    await write_points(engine, index, facts(), points)
    await write_points(engine, index, facts(), points)

    assert await count(engine) == 2


# A chunk that is gone loses its point; the other version is not touched.
async def test_points_of_vanished_chunks_are_removed(engine) -> None:
    index, kept, gone = await build(engine), point("hostel fee"), point("mess fee")
    await write_points(engine, index, facts(), [kept, gone])
    await write_points(engine, index, facts("doc_b-1"), [point("library fine")])

    await write_points(engine, index, facts(), [kept])

    assert await point_hashes(engine, index, "doc_a-1") == {kept.chunk_id: input_sha("hostel fee")}
    assert await count(engine) == 2


# Without a new vector the stored one stays, and new facts about the version arrive.
async def test_facts_change_without_a_new_vector(engine) -> None:
    index, first = await build(engine), point("hostel fee")
    await write_points(engine, index, facts(), [first])

    unchanged = point("hostel fee", first.chunk_id, dense=False)
    await write_points(engine, index, facts(programs=None, title="Fees 2026"), [unchanged])

    async with engine.connect() as connection:
        query = "select title, programs, vector_dims(dense) from index_points"
        row = (await connection.execute(text(query))).one()
    assert tuple(row) == ("Fees 2026", None, 1024)


# No chunks left means no points left.
async def test_writing_no_points_empties_the_version(engine) -> None:
    index = await build(engine)
    await write_points(engine, index, facts(), [point("hostel fee")])

    await write_points(engine, index, facts(), [])

    assert await count(engine) == 0


# Removing a version clears it from every build of the index.
async def test_deleting_a_version_clears_every_build(engine) -> None:
    index = await build(engine)
    async with engine.begin() as connection:
        statement = "insert into index_versions (index_version, status, embed_model) "
        await connection.execute(text(statement + "values ('idx_old', 'old', 'fake-embed')"))
    for name in (index, "idx_old"):
        await write_points(engine, name, facts(), [point("hostel fee")])
    await write_points(engine, index, facts("doc_b-1"), [point("library fine")])

    removed = await delete_versions(engine, ["doc_a-1"])

    assert removed == 2 and await count(engine) == 1


# A check that finds nothing new must not rewrite the rows: every rewrite takes room.
async def test_writing_the_same_facts_again_rewrites_no_row(engine) -> None:
    index, points = await build(engine), [point("hostel fee")]
    await write_points(engine, index, facts(), points)
    row = text("select cast(xmin as text) from index_points")
    async with engine.connect() as connection:
        before = (await connection.execute(row)).scalar_one()

    unchanged = [point("hostel fee", points[0].chunk_id, dense=False)]  # text already indexed
    await write_points(engine, index, facts(), unchanged)
    async with engine.connect() as connection:
        assert (await connection.execute(row)).scalar_one() == before

    await write_points(engine, index, facts(title="New title"), unchanged)
    async with engine.connect() as connection:
        assert (await connection.execute(row)).scalar_one() != before
