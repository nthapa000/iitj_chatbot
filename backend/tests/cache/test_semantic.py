"""Tests for the semantic cache: near questions, the same entities, the same scope (PR 7.1.2)."""

from sqlalchemy import text

from app.cache.public import find_similar, save_similar

NEAR = [1.0, 0.1] + [0.0] * 1022
SAME = [1.0] + [0.0] * 1023
FAR = [0.0, 1.0] + [0.0] * 1022
ASKED = {"scope": "s1", "entities": ["add"]}


async def saved(engine) -> None:
    await save_similar(engine, "k1", SAME, {"text": "answer"}, **ASKED)


async def test_a_near_question_with_the_same_entities_is_found(engine):
    await saved(engine)

    assert await find_similar(engine, NEAR, 0.95, **ASKED) == {"text": "answer"}


async def test_another_scope_other_entities_or_a_far_question_miss(engine):
    await saved(engine)

    assert await find_similar(engine, SAME, 0.95, scope="s2", entities=["add"]) is None
    assert await find_similar(engine, SAME, 0.95, scope="s1", entities=["drop"]) is None
    assert await find_similar(engine, FAR, 0.95, **ASKED) is None


async def test_an_entry_older_than_a_day_is_neither_served_nor_kept(engine):
    await saved(engine)
    async with engine.begin() as connection:
        await connection.execute(text("update semcache set created_at = now() - interval '25 h'"))

    assert await find_similar(engine, SAME, 0.95, **ASKED) is None
    await save_similar(engine, "k2", FAR, {"text": "new"}, **ASKED)
    async with engine.connect() as connection:
        keys = await connection.execute(text("select key from semcache"))
        assert keys.scalars().all() == ["k2"]
