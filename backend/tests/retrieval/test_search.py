"""The two plain searches over the live index (dense and keyword)."""

from uuid import uuid4

import pytest

from app.retrieval.public import (
    Point,
    VersionFacts,
    search_dense,
    search_sparse,
    start_build,
    writable_builds,
    write_points,
)


# A vector pointing mostly along one axis.
def axis(number: int) -> list[float]:
    return [1.0 if position == number else 0.0 for position in range(1024)]


async def add(engine, index: str, version_id: str, text: str, direction: int):
    point = Point(uuid4(), "clause", None, 1, text, axis(direction))
    facts = VersionFacts(version_id, "doc", "fee", 1, "current", "en", "Title")
    await write_points(engine, index, facts, [point])
    return point.chunk_id


async def test_dense_search_returns_the_nearest_first(engine) -> None:
    (index,) = await writable_builds(engine, "fake-embed")
    near = await add(engine, index, "v1", "hostel fee", 1)
    await add(engine, index, "v2", "library fine", 2)

    hits = await search_dense(engine, axis(1), "fake-embed", limit=2)

    assert [hit.chunk_id for hit in hits][0] == near
    assert hits[0].version_id == "v1" and hits[0].score > hits[1].score


# A rare word decides; a passage without any word of the question is not returned.
async def test_keyword_search_ranks_by_the_rare_word(engine) -> None:
    (index,) = await writable_builds(engine, "fake-embed")
    wanted = await add(engine, index, "v1", "hostel fee for M. Tech.", 1)
    other = await add(engine, index, "v2", "fee for the library", 2)
    await add(engine, index, "v3", "convocation dates", 3)

    hits = await search_sparse(engine, "mtech hostel fee", limit=10)

    assert [hit.chunk_id for hit in hits] == [wanted, other]


async def test_a_hindi_question_finds_a_hindi_passage(engine) -> None:
    (index,) = await writable_builds(engine, "fake-embed")
    wanted = await add(engine, index, "v1", "छात्रावास शुल्क।", 1)

    hits = await search_sparse(engine, "शुल्क कितना है", limit=5)

    assert [hit.chunk_id for hit in hits] == [wanted]


# Only the live build answers, and an empty index or question gives nothing.
async def test_only_the_live_build_is_searched(engine) -> None:
    assert await search_dense(engine, axis(1), "fake-embed", limit=5) == []
    assert await search_sparse(engine, "fee", limit=5) == []
    await writable_builds(engine, "fake-embed")
    new = await start_build(engine, "fake-embed")
    await add(engine, new, "v1", "hostel fee", 1)

    assert await search_dense(engine, axis(1), "fake-embed", limit=5) == []
    assert await search_sparse(engine, "fee", limit=5) == []
    assert await search_sparse(engine, "?!", limit=5) == []


# A question vector of one model says nothing about the vectors of another.
async def test_a_question_of_another_model_is_refused(engine) -> None:
    await writable_builds(engine, "fake-embed")

    with pytest.raises(ValueError, match="fake-embed"):
        await search_dense(engine, axis(1), "other-model", limit=5)
