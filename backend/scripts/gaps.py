"""What students asked that the bot could not answer, week by week: `make gaps [weeks=4]`.

It prints masked questions of real students: read it, do not commit it.
"""

import argparse
import asyncio
import string
import sys
from collections import Counter
from datetime import timedelta

from sqlalchemy.ext.asyncio import create_async_engine

from app.chat.public import Missed, unanswered
from app.config import Settings
from app.shared.public import today

TOP = 10
# Words that say nothing about the topic, in English and Hinglish.
COMMON = set(
    """the and for are was what when where which who how can could will would does did with from
    about this that there have has get any our your you iit jodhpur iitj please tell give want
    need hai kya kab kaise kahan kitna kitni mera meri liye mein""".split()
)


# The words of a question that may name its topic; each counts once per question.
def topic_words(question: str) -> set[str]:
    words = (word.strip(string.punctuation + "।") for word in question.lower().split())
    return {
        word
        for word in words
        if len(word) >= 3 and word not in COMMON and not any(c.isdigit() for c in word)
    }


# Newest week first: how many went unanswered, and the commonest words with one example each.
def report(missed: list[Missed]) -> str:
    lines = []
    for week in sorted({one.week for one in missed}, reverse=True):
        asked = [one.question for one in missed if one.week == week]
        counts = Counter(word for question in asked for word in topic_words(question))
        lines.append(f"week of {week}: {len(asked)} without an answer")
        for word, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:TOP]:
            example = next(q for q in asked if word in topic_words(q))
            lines.append(f"  {word} ({count}): {example}")
    return "\n".join(lines) or "nothing went unanswered"


async def main(weeks: int) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        print(report(await unanswered(engine, today() - timedelta(weeks=weeks))))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--weeks", type=int, default=4)
    loop = asyncio.SelectorEventLoop  # psycopg needs it on Windows
    asyncio.run(main(parser.parse_args().weeks), loop_factory=loop)
