"""The state of the live index changes with every change of its points (D-097)."""

from uuid import uuid4

from app.retrieval.public import (
    Point,
    VersionFacts,
    delete_versions,
    live_state,
    writable_builds,
    write_points,
)

FACTS = VersionFacts("v1", "d1", "office_page", 1, "current", "en", "Hostel")


def point() -> Point:
    return Point(uuid4(), "page", None, 1, "laundry", [1.0] + [0.0] * 1023)


async def test_writing_and_removing_points_change_the_state(engine):
    (index,) = await writable_builds(engine, "fake-embed")
    empty = await live_state(engine)

    await write_points(engine, index, FACTS, [point()])
    written = await live_state(engine)
    await delete_versions(engine, ["v1"])

    assert len({empty, written, await live_state(engine)}) == 3


async def test_removing_nothing_leaves_the_state(engine):
    await writable_builds(engine, "fake-embed")
    before = await live_state(engine)

    await delete_versions(engine, ["unknown"])

    assert await live_state(engine) == before


async def test_without_a_live_index_there_is_no_state(engine):
    assert await live_state(engine) is None
