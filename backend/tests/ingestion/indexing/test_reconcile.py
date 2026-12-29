"""The safety net: whatever a missed job left undone is queued or removed (D-071)."""

from index_helpers import chunk, rows

from app.corpus.public import replace_chunks
from ingestion.indexing.handler import index_one
from ingestion.indexing.reconcile import reconcile

PENDING = "select stage, version_id from jobs order by stage, version_id"


async def test_versions_without_chunks_or_points_get_their_jobs(engine, corpus):
    uncut = await corpus("uncut", None)
    unindexed = await corpus("unindexed", [chunk("one")])

    await reconcile(engine)

    assert await rows(engine, PENDING) == [("chunk", uncut), ("index", unindexed)]


async def test_nothing_is_queued_when_all_is_done(engine, corpus):
    version_id = await corpus("fees", [chunk("one")])
    await index_one(engine, version_id, "fake-embed")
    await corpus("empty", [])  # cut, and nothing came out

    await reconcile(engine)

    assert await rows(engine, PENDING) == []


async def test_chunks_cut_again_are_queued_again(engine, corpus):
    version_id = await corpus("fees", [chunk("one")])
    await index_one(engine, version_id, "fake-embed")
    await replace_chunks(engine, version_id, [chunk("two")])

    await reconcile(engine)

    assert await rows(engine, PENDING) == [("index", version_id)]


async def test_points_of_versions_no_longer_indexed_are_removed(engine, corpus):
    version_id = await corpus("fees", [chunk("one")])
    await index_one(engine, version_id, "fake-embed")
    await rows(engine, "update document_versions set status = 'superseded'")

    await reconcile(engine)

    assert await rows(engine, "select 1 from index_points") == []
