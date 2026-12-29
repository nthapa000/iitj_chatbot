"""Meaning and keyword search joined, inside the student's rules (PR 4.1)."""

from datetime import date
from uuid import uuid4

import pytest

from app.corpus.public import AppliesTo, Rule, RuleSet
from app.llm_gateway import gateway
from app.retrieval.public import Cohort, Point, VersionFacts, search, writable_builds, write_points

MTECH_2025 = Cohort("MTech", "regular", 202507)


# A vector pointing mostly along one axis.
def axis(number: int) -> list[float]:
    return [1.0 if position == number else 0.0 for position in range(1024)]


@pytest.fixture
async def add(engine):
    (index,) = await writable_builds(engine, "fake-embed")

    async def _add(name: str, passage: str, doc_type: str = "fee", **applies):
        point = Point(uuid4(), "clause", None, 1, passage, axis(len(passage) % 1024))
        facts = VersionFacts(name, name, doc_type, 1, "current", "en", name, **applies)
        await write_points(engine, index, facts, [point])
        return point.chunk_id

    return _add


# Stands in for the rule register: the student follows the regulations named here.
@pytest.fixture
def follows(monkeypatch):
    asked = []

    def _follows(*version_ids: str):
        def rule(version_id: str) -> Rule:
            return Rule(version_id, "Title", "regulation", AppliesTo(), None, version_id)

        async def resolve(engine, program: str, joined: int, today: date) -> RuleSet:
            asked.append((program, joined))
            base = rule(version_ids[0]) if version_ids else None
            return RuleSet(base, [rule(version_id) for version_id in version_ids[1:]])

        monkeypatch.setattr("app.retrieval.hybrid.resolve_rules", resolve)
        return asked

    return _follows


async def versions(engine, cohort: Cohort | None, question: str = "attendance rule") -> set[str]:
    found = await search(engine, question, cohort, "fake-embed")
    return {hit.version_id for hit in found.hits}


# Both regulations name MTech and have started: a filter on the batch alone would return both.
async def test_a_student_gets_only_the_regulation_they_follow(engine, add, follows) -> None:
    asked = follows("reg-2022", "circular-amendment")
    for name, start in (("reg-2019", 201907), ("reg-2022", 202207)):
        await add(name, "attendance rule", "regulation", programs=["MTech"], enrolled_from=start)
    await add("circular-amendment", "attendance rule changed", "amendment")
    await add("handbook", "attendance rule of hostels")

    assert await versions(engine, MTECH_2025) == {"reg-2022", "circular-amendment", "handbook"}
    assert asked == [("MTech", 202507)]


# Without the joining month nobody can say which regulation is theirs, so both stay in.
async def test_an_unknown_batch_is_not_guessed(engine, add, follows) -> None:
    asked = follows()
    for name, start in (("reg-2019", 201907), ("reg-2022", 202207)):
        await add(name, "attendance rule", "regulation", programs=["MTech"], enrolled_from=start)

    assert await versions(engine, Cohort("MTech")) == {"reg-2019", "reg-2022"}
    assert await versions(engine, None) == {"reg-2019", "reg-2022"}
    assert asked == []


async def test_a_program_without_a_regulation_gets_none(engine, add, follows) -> None:
    follows()
    await add("reg-pg", "attendance rule", "regulation", programs=["MTech"])
    await add("handbook", "attendance rule of hostels")

    assert await versions(engine, Cohort("MBA", "regular", 202507)) == {"handbook"}


async def test_what_both_searches_find_comes_first(engine, add) -> None:
    both = await add("v1", "hostel fee")
    await add("v2", "library fine")

    found = await search(engine, "hostel fee", None, "fake-embed", limit=1)

    assert [hit.chunk_id for hit in found.hits] == [both] and not found.degraded
    assert [hit.chunk_id for hit in found.sparse] == [both] and len(found.dense) == 2


# The embedding service being down must not stop an answer (AGENTS 3c).
async def test_keywords_still_answer_when_embedding_is_down(engine, add, monkeypatch) -> None:
    wanted = await add("v1", "hostel fee")
    monkeypatch.setenv("EMBED_PROVIDER", "down")
    gateway.get_settings.cache_clear()
    gateway.get_embed_provider.cache_clear()

    found = await search(engine, "hostel fee", None, "fake-embed")

    assert [hit.chunk_id for hit in found.hits] == [wanted]
    assert found.degraded and found.dense == []


# The answer must be able to name a rule that has no document, or one that is not yet in force.
async def test_the_result_says_which_rules_the_student_follows(engine, add, follows) -> None:
    follows("reg-2022", "circular")
    await add("handbook", "attendance rule of hostels")

    known = await search(engine, "attendance rule", MTECH_2025, "fake-embed")
    unknown = await search(engine, "attendance rule", Cohort("MTech"), "fake-embed")

    assert known.rules.base.version_id == "reg-2022"
    assert [rule.version_id for rule in known.rules.amendments] == ["circular"]
    assert unknown.rules is None
