"""The index stage: a version's chunks become points, and running it again is free (PR 2.6.4)."""

from index_helpers import chunk, rows

from app.corpus.public import replace_chunks
from ingestion.indexing import handler
from ingestion.jobs import queue

POINTS = "select version_id, title, doc_type, authority, status from index_points"


def job(version_id: str) -> queue.Job:
    return queue.Job(1, "index", version_id, None, 1)


# Count the texts sent to the embedding service.
def spy_on_embed(monkeypatch) -> list[str]:
    sent: list[str] = []
    real = handler.embed

    async def embed(texts: list[str]):
        sent.extend(texts)
        return await real(texts)

    monkeypatch.setattr(handler, "embed", embed)
    return sent


async def test_chunks_become_points_with_the_header_in_the_indexed_text(
    engine, corpus, monkeypatch
):
    sent = spy_on_embed(monkeypatch)
    version_id = await corpus("fees", [chunk("Tuition is due in July.")])

    await handler.make_index_handler(engine, "fake-embed")(job(version_id))

    assert await rows(engine, POINTS) == [(version_id, "fees", "fee", 1, "current")]
    assert sent == ["Fees.\nTuition is due in July."]
    assert (await rows(engine, "select index_version from chunks"))[0][0].startswith("idx_")


async def test_running_again_keeps_the_points_and_embeds_nothing(engine, corpus, monkeypatch):
    version_id = await corpus("fees", [chunk("one"), chunk("two")])
    index = handler.make_index_handler(engine, "fake-embed")
    await index(job(version_id))
    sent = spy_on_embed(monkeypatch)

    await index(job(version_id))

    assert len(await rows(engine, POINTS)) == 2
    assert sent == []


async def test_only_the_changed_chunk_is_embedded_again(engine, corpus, monkeypatch):
    kept = chunk("one")
    version_id = await corpus("fees", [kept, chunk("two")])
    index = handler.make_index_handler(engine, "fake-embed")
    await index(job(version_id))
    sent = spy_on_embed(monkeypatch)
    await replace_chunks(engine, version_id, [kept, chunk("three")])

    await index(job(version_id))

    assert sent == ["Fees.\nthree"]
    assert len(await rows(engine, POINTS)) == 2


async def test_a_version_that_left_the_corpus_leaves_the_index(engine, corpus):
    version_id = await corpus("fees", [chunk("one")])
    index = handler.make_index_handler(engine, "fake-embed")
    await index(job(version_id))
    await rows(engine, "update document_versions set status = 'retired'")

    await index(job(version_id))

    assert await rows(engine, POINTS) == []


# The kill switch can strike while the vectors are being made; nothing may stay behind.
async def test_a_version_retired_during_the_job_leaves_no_points(engine, corpus, monkeypatch):
    version_id = await corpus("fees", [chunk("one")])
    real = handler.embed

    async def retire_then_embed(texts: list[str]):
        await rows(engine, "update document_versions set status = 'retired'")
        return await real(texts)

    monkeypatch.setattr(handler, "embed", retire_then_embed)

    await handler.make_index_handler(engine, "fake-embed")(job(version_id))

    assert await rows(engine, POINTS) == []
