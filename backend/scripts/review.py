"""Go through the answers students turned down (flow F3): `make review`.

For each one: the question, the answer and what the same search finds now. Mark it right or
wrong; for a wrong one, pick the passage that answers and add a golden case.
"""

import asyncio
import sys
from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.chat.public import Flag, close_flag, open_flags, replay
from app.config import Settings
from evals.label import ask_picks, ask_quote
from evals.schema import GoldSpan
from scripts.label import keep_case, show_passages

# The repo is public, so a student's own words never go into the golden set.
ASK_QUESTION = (
    "golden question in your own words, without names or personal details (empty = no case): "
)


# Attach the passage that answers, and keep a golden case; returns that passage's chunk id.
async def attach_source(engine: AsyncEngine, question: str, ask: Callable) -> str | None:
    passages = await show_passages(engine, question)
    picks = ask_picks(len(passages), ask, none_allowed=True)
    if not picks:
        return None
    golden = ask(ASK_QUESTION).strip()
    if golden:
        spans = [
            GoldSpan(version_id=version_id, quote=ask_quote(passage, ask))
            for _, version_id, passage in (passages[number - 1] for number in picks)
        ]
        keep_case(golden, spans, ask, source="production")
    return passages[picks[0] - 1][0]


# One flagged answer; False when the reviewer wants to stop.
async def review_one(engine: AsyncEngine, flag: Flag, ask: Callable) -> bool:
    found = await replay(flag.answer_id)
    if found is None:  # the student deleted it, or it is older than we keep messages
        await close_flag(engine, flag.feedback_id, "gone")
        return True
    print(f"\n{'-' * 70}\n{flag.answer_id}  reason: {flag.reason}  comment: {flag.comment}")
    print(f"Q: {found.question}\nA ({found.status}): {found.answer}")
    print(f"index {found.index_then} then, {found.index_now} now")
    print(f"passages then: {found.then}\npassages now:  {found.now}")
    verdict = ask("the answer was [c]orrect, [w]rong, [s]kip, [q]uit: ")
    if verdict == "c":
        await close_flag(engine, flag.feedback_id, "correct")
    if verdict == "w":
        chunk_id = await attach_source(engine, found.question, ask)
        await close_flag(engine, flag.feedback_id, "wrong", chunk_id)
    return verdict != "q"


async def review(engine: AsyncEngine, ask: Callable[[str], str]) -> None:
    flags = await open_flags(engine)
    print(f"{len(flags)} answers to review")
    for flag in flags:
        if not await review_one(engine, flag, ask):
            return


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        await review(engine, input)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)  # psycopg needs it on Windows
