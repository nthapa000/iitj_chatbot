"""From 30 candidates to the six passages the answer may use (PR 4.2.2)."""

import logging
from uuid import UUID

import pytest

from app.config import Settings
from app.llm_gateway import gateway
from app.retrieval.public import Hit, rerank

QUESTION = "hostel fee semester"


def hit(number: int) -> Hit:
    return Hit(UUID(int=number), "v1", 1 / (60 + number), "fee", 1, None)


# Stands in for the corpus: the document and text of each hit, in the order given.
@pytest.fixture
def stored(monkeypatch):
    def _stored(*passages: tuple[str, str]) -> list[Hit]:
        found = {UUID(int=n): passage for n, passage in enumerate(passages, start=1)}

        async def get_passages(engine, chunk_ids):
            return {chunk_id: found[chunk_id] for chunk_id in chunk_ids if chunk_id in found}

        monkeypatch.setattr("app.retrieval.reranking.get_passages", get_passages)
        return [hit(number) for number in range(1, len(passages) + 1)]

    return _stored


async def test_the_six_best_passages_come_first_to_last(stored) -> None:
    passages = [(f"doc{n}", "hostel") for n in range(8)]
    passages[7] = ("doc7", "hostel fee semester")
    passages[6] = ("doc6", "hostel fee")

    found = await rerank(None, QUESTION, stored(*passages), Settings())

    assert [item.doc_id for item in found.passages][:3] == ["doc7", "doc6", "doc0"]
    assert len(found.passages) == 6 and not found.degraded
    assert found.passages[0].score == 1.0 and found.passages[0].text == "hostel fee semester"


# One long document must not crowd out the others.
async def test_at_most_two_passages_of_one_document(stored) -> None:
    hits = stored(*[("long", "hostel fee semester")] * 5, ("other", "hostel fee"))

    found = await rerank(None, QUESTION, hits, Settings())

    assert [item.doc_id for item in found.passages] == ["long", "long", "other"]


# Nothing good enough means NOT_FOUND, and it is noted without the student's words.
async def test_a_weak_best_passage_means_not_found(stored, caplog) -> None:
    hits = stored(("doc", "library books"), ("doc2", "fee"))
    caplog.set_level(logging.INFO)

    found = await rerank(None, "hostel fee semester refund rules", hits, Settings())

    assert found.passages == [] and not found.degraded
    (record,) = [r for r in caplog.records if r.message == "content gap"]
    assert record.candidates == 2 and record.best_score == pytest.approx(0.2)
    assert "refund" not in caplog.text


# The threshold is for the best passage: once one is good, the next ones come along.
async def test_one_good_passage_keeps_the_others(stored) -> None:
    hits = stored(("a", "hostel fee semester"), ("b", "library"))

    found = await rerank(None, QUESTION, hits, Settings())

    assert [item.doc_id for item in found.passages] == ["a", "b"]


async def test_a_dead_reranker_keeps_the_fused_order(stored, monkeypatch) -> None:
    hits = stored(("a", "library"), ("a", "library"), ("a", "library"), ("b", "hostel fee"))
    monkeypatch.setenv("RERANK_PROVIDER", "down")
    gateway.get_settings.cache_clear()

    found = await rerank(None, QUESTION, hits, Settings())

    assert [item.doc_id for item in found.passages] == ["a", "a", "b"] and found.degraded
    assert {item.score for item in found.passages} == {None}


# A chunk that was cut anew since it was indexed has no text to show, so it is left out.
async def test_no_candidate_or_no_text_means_not_found(stored) -> None:
    stored()

    assert (await rerank(None, QUESTION, [], Settings())).passages == []
    assert (await rerank(None, QUESTION, [hit(9)], Settings())).passages == []
