"""The builds of the index: one answers, one may be in the making (PR 2.6.3 and 2.6.5)."""

import pytest
from sqlalchemy import text

from app.retrieval.public import (
    drop_old_builds,
    live_build,
    roll_back,
    start_build,
    swap_builds,
    writable_builds,
)


async def statuses(engine) -> dict[str, str]:
    async with engine.connect() as connection:
        query = text("select index_version, status from index_versions")
        return dict((await connection.execute(query)).all())


# The first writer creates the live index, named after the day.
async def test_the_first_build_is_live(engine) -> None:
    assert await live_build(engine) is None

    names = await writable_builds(engine, "fake-embed")

    assert len(names) == 1 and names[0].startswith("idx_2")
    assert await live_build(engine) == names[0]
    assert await writable_builds(engine, "fake-embed") == names


# Vectors of two models must never meet in one index.
async def test_another_model_cannot_write_into_the_live_index(engine) -> None:
    await writable_builds(engine, "fake-embed")

    with pytest.raises(ValueError, match="reindex"):
        await writable_builds(engine, "other-model")


# While a new index is built, both are written; after the swap the new one answers.
async def test_a_new_build_takes_over_at_the_swap(engine) -> None:
    (old,) = await writable_builds(engine, "fake-embed")

    new = await start_build(engine, "fake-embed")
    assert new != old and await writable_builds(engine, "fake-embed") == [old, new]
    assert await start_build(engine, "fake-embed") == new  # started again: the same build

    await swap_builds(engine)

    assert await statuses(engine) == {old: "old", new: "live"}


# A new model is built next to the live index, which then gets no more writes.
async def test_a_new_model_is_built_beside_the_live_index(engine) -> None:
    await writable_builds(engine, "fake-embed")

    new = await start_build(engine, "other-model")

    assert await writable_builds(engine, "other-model") == [new]


# The swap can be undone, which gives the old index back.
async def test_rolling_back_brings_the_old_index_back(engine) -> None:
    (old,) = await writable_builds(engine, "fake-embed")
    new = await start_build(engine, "fake-embed")
    await swap_builds(engine)

    assert await roll_back(engine, "fake-embed") == old

    assert await statuses(engine) == {old: "live", new: "old"}


async def test_there_is_nothing_to_swap_without_a_new_build(engine) -> None:
    await writable_builds(engine, "fake-embed")

    with pytest.raises(ValueError, match="no build"):
        await swap_builds(engine)
    with pytest.raises(ValueError, match="no old"):
        await roll_back(engine, "fake-embed")


# An old index is kept for a week, then its points go with it.
async def test_old_builds_are_dropped_after_a_week(engine) -> None:
    (old,) = await writable_builds(engine, "fake-embed")
    new = await start_build(engine, "fake-embed")
    await swap_builds(engine)
    assert await drop_old_builds(engine) == []

    async with engine.begin() as connection:
        statement = "update index_versions set retired_at = now() - interval '8 days'"
        await connection.execute(text(statement + " where status = 'old'"))

    assert await drop_old_builds(engine) == [old]
    assert await statuses(engine) == {new: "live"}


# Two builds are what the database has room for: an older one goes before a new one starts.
async def test_a_new_build_drops_the_old_one_first(engine) -> None:
    await writable_builds(engine, "fake-embed")
    live = await start_build(engine, "fake-embed")
    await swap_builds(engine)

    new = await start_build(engine, "fake-embed")

    assert await statuses(engine) == {live: "live", new: "building"}


async def test_rolling_back_to_another_model_is_refused(engine) -> None:
    await writable_builds(engine, "fake-embed")
    new = await start_build(engine, "other-model")
    await swap_builds(engine)

    with pytest.raises(ValueError, match="EMBED_MODEL"):
        await roll_back(engine, "other-model")

    assert await live_build(engine) == new
