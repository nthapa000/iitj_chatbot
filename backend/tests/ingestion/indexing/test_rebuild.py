"""Blue-green: build a new index beside the live one, check it, swap, and go back (PR 2.6.5)."""

import pytest
from index_helpers import chunk, rows

from app.corpus.public import replace_chunks
from app.retrieval.public import live_build
from ingestion.indexing import handler
from ingestion.indexing import rebuild as rebuilding
from ingestion.indexing.handler import index_one
from ingestion.indexing.rebuild import rebuild, undo
from ingestion.indexing.reconcile import reconcile

POINTS = "select index_version, count(*) from index_points group by 1 order by 1"


async def test_the_new_build_holds_everything_and_takes_over(engine, corpus):
    version_id = await corpus("fees", [chunk("one"), chunk("two")])
    await index_one(engine, version_id, "fake-embed")
    old = await live_build(engine)

    new = await rebuild(engine, "fake-embed")

    assert new != old and await live_build(engine) == new
    assert await rows(engine, POINTS) == [(old, 2), (new, 2)]
    # forgotten, so that the next check compares every version with the new build
    assert await rows(engine, "select distinct index_version from chunks") == [(None,)]


async def test_a_new_model_gives_a_new_index(engine, corpus):
    version_id = await corpus("fees", [chunk("one")])
    await index_one(engine, version_id, "fake-embed")

    new = await rebuild(engine, "other-model")

    assert await live_build(engine) == new
    query = "select embed_model from index_versions where status = 'live'"
    assert await rows(engine, query) == [("other-model",)]


# A rebuild that stops half way leaves the live index answering, and goes on where it stopped.
async def test_a_failed_rebuild_swaps_nothing_and_can_be_run_again(engine, corpus, monkeypatch):
    for name in ("fees", "hostel"):
        await index_one(engine, await corpus(name, [chunk(name)]), "fake-embed")
    old = await live_build(engine)
    real, calls = handler.embed, []

    async def fail_second(texts: list[str]):
        calls.extend(texts)
        if len(calls) == 2:
            raise RuntimeError("quota used up")
        return await real(texts)

    monkeypatch.setattr(handler, "embed", fail_second)
    with pytest.raises(RuntimeError):
        await rebuild(engine, "other-model")
    assert await live_build(engine) == old

    new = await rebuild(engine, "other-model")

    assert len(calls) == 3  # only the text that failed was asked for again
    assert await rows(engine, POINTS) == [(old, 2), (new, 2)]


async def test_an_empty_build_is_never_swapped_in(engine, corpus):
    with pytest.raises(ValueError, match="nothing"):
        await rebuild(engine, "fake-embed")


async def test_undo_brings_the_old_index_back_and_forgets_the_marks(engine, corpus):
    version_id = await corpus("fees", [chunk("one")])
    await index_one(engine, version_id, "fake-embed")
    old = await live_build(engine)
    await rebuild(engine, "fake-embed")

    assert await undo(engine, "fake-embed") == old

    assert await live_build(engine) == old
    assert await rows(engine, "select distinct index_version from chunks") == [(None,)]


# With no index yet there is nothing to build beside: everything is written once.
async def test_the_first_build_is_written_once(engine, corpus):
    await corpus("fees", [chunk("one"), chunk("two")])

    name = await rebuild(engine, "fake-embed")

    assert await live_build(engine) == name
    assert await rows(engine, POINTS) == [(name, 2)]
    assert await rows(engine, "select distinct index_version from chunks") == [(name,)]


# A rebuild with the same model costs no embedding calls: the stored vectors are copied.
async def test_a_rebuild_copies_the_vectors_it_already_has(engine, corpus, monkeypatch):
    version_id = await corpus("fees", [chunk("one"), chunk("two")])
    await index_one(engine, version_id, "fake-embed")
    sent: list[str] = []

    async def embed(texts: list[str]):
        sent.extend(texts)
        return []

    monkeypatch.setattr(handler, "embed", embed)

    new = await rebuild(engine, "fake-embed")

    assert sent == []
    copies = "select count(distinct cast(dense as text)), count(*) from index_points"
    assert await rows(engine, copies) == [(2, 4)]
    assert await live_build(engine) == new


# The worker may cut a page again while the new build is filled; only the old build hears of it.
async def test_a_page_cut_again_during_a_rebuild_is_indexed_after_the_swap(
    engine, corpus, monkeypatch
):
    version_id = await corpus("fees", [chunk("one")])
    await index_one(engine, version_id, "fake-embed")
    real = rebuilding.check_build

    async def worker_meanwhile(*arguments):
        await replace_chunks(engine, version_id, [chunk("two")])
        await index_one(engine, version_id, "fake-embed")
        await real(*arguments)

    monkeypatch.setattr(rebuilding, "check_build", worker_meanwhile)
    await rebuild(engine, "other-model")
    await reconcile(engine)

    assert await rows(engine, "select stage, version_id from jobs") == [("index", version_id)]


# A shell without the EMBED_* settings must not swap random vectors in.
async def test_fake_vectors_never_replace_a_real_index(engine, corpus):
    await index_one(engine, await corpus("fees", [chunk("one")]), "real-model")
    old = await live_build(engine)

    with pytest.raises(ValueError, match="EMBED_"):
        await rebuild(engine, "fake-embed")

    assert await live_build(engine) == old
