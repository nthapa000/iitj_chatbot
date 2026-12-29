"""Flagged answers are reviewed, and questions without an answer are reported (FR13, PR 9.2)."""

# ruff: noqa: F811 -- the engine fixture is imported and then named by each test
from datetime import timedelta

from sqlalchemy import text
from test_answers_end_to_end import engine  # noqa: F401
from test_history import logged  # noqa: F401

from app.chat import pipeline
from app.chat.history import Feedback, keep_feedback
from app.chat.public import close_flag, open_flags, unanswered
from app.shared.public import today
from scripts import gaps, label, review


async def flagged(engine, answer_id: str = "ans_1", rating: int = -1) -> None:
    await logged(engine, f"c_{answer_id}", answer_id)
    await keep_feedback(engine, "u_1", Feedback(answer_id, rating, reason="outdated"))


async def stored(engine) -> list[tuple]:
    query = "select review_status, reviewer, cast(fixed_chunk_id as text) from feedback"
    async with engine.connect() as connection:
        return [tuple(row) for row in await connection.execute(text(query))]


async def test_only_a_thumbs_down_waits_for_review_until_it_is_marked(engine) -> None:
    await flagged(engine, "ans_1")
    await flagged(engine, "ans_2", rating=1)

    (flag,) = await open_flags(engine)
    assert (flag.answer_id, flag.reason) == ("ans_1", "outdated")

    await close_flag(engine, flag.feedback_id, "correct")
    assert await open_flags(engine) == []


# The whole flow: see the answer, call it wrong, attach the passage, keep a golden case.
async def test_a_wrong_answer_gets_its_source_and_a_golden_case(
    engine, tmp_path, monkeypatch
) -> None:
    await flagged(engine)
    chunk = "11111111-1111-1111-1111-111111111111"

    async def passages(engine, question):
        return [(chunk, "v_1", "The hostel fee is 3900 per semester.")]

    monkeypatch.setattr(review, "show_passages", passages)
    monkeypatch.setattr(label, "GOLDEN_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "get_engine", lambda: engine)
    typed = iter(
        ["w", "1", "How much is the hostel fee?", "", "", "fees,fee", "", "en"]
    )  # verdict, passage, question, quote, must contain, category, cohort, language

    await review.review(engine, lambda _: next(typed))

    assert await stored(engine) == [("wrong", "owner", chunk)]
    saved = (tmp_path / "fees.jsonl").read_text(encoding="utf-8")
    assert '"source":"production"' in saved and '"How much is the hostel fee?"' in saved


async def test_skip_and_quit_leave_the_flag_open(engine, monkeypatch) -> None:
    await flagged(engine)
    monkeypatch.setattr(pipeline, "get_engine", lambda: engine)

    await review.review(engine, lambda _: "s")
    await review.review(engine, lambda _: "q")

    assert len(await open_flags(engine)) == 1


async def test_a_flag_whose_answer_is_gone_is_closed(engine, monkeypatch) -> None:
    await flagged(engine)
    monkeypatch.setattr(pipeline, "get_engine", lambda: engine)
    async with engine.begin() as connection:
        await connection.execute(text("delete from citations"))
        await connection.execute(text("delete from messages"))

    await review.review(engine, lambda _: "q")

    assert (await stored(engine))[0][0] == "gone"


async def test_the_report_counts_what_was_not_found_by_week(engine) -> None:
    await logged(engine, "c_1", "ans_1", question="What is the gym timing?")
    await logged(engine, "c_2", "ans_2", question="Gym fee?")
    await logged(engine, "c_3", "ans_3", question="answered question")
    async with engine.begin() as connection:
        await connection.execute(
            text("update messages set status = 'not_found' where message_id in ('ans_1','ans_2')")
        )
        await connection.execute(text("update messages set rewritten = null"))

    missed = await unanswered(engine, today() - timedelta(weeks=4))
    shown = gaps.report(missed)

    assert len(missed) == 2
    assert "2 without an answer" in shown
    assert "gym (2)" in shown and "answered" not in shown
