"""Fill the answer caches before a deadline brings many students at once (DESIGN section 14).

make prewarm cohorts="MTech,regular,202507 BTech,regular,202407"
make prewarm cohorts="MTech,regular,202507" paid=1       allow hosted models, which cost money

A kept answer lasts 24 hours and is for that day and that state of the index: run it on the day,
after the night's crawl.
"""

import argparse
import asyncio
import sys
from pathlib import Path
from typing import get_args

from app.chat.public import all_questions, warm_up
from app.config import Settings
from app.corpus.public import Mode, Program
from app.retrieval.public import Cohort
from evals.answer_suite import estimate_usd, real_models


# "MTech,regular,202507"; a part may be left empty. A typo must not pass as "unknown".
def parse_cohort(typed: str) -> Cohort:
    program, mode, joined = ([part.strip() or None for part in typed.split(",")] + [None] * 2)[:3]
    if program and program not in get_args(Program):
        raise argparse.ArgumentTypeError(f"program is one of {', '.join(get_args(Program))}")
    if mode and mode not in get_args(Mode):
        raise argparse.ArgumentTypeError(f"mode is one of {', '.join(get_args(Mode))}")
    if joined and not (len(joined) == 6 and joined.isdigit()):
        raise argparse.ArgumentTypeError("joined is the joining month as YYYYMM")
    return Cohort(program, mode, int(joined) if joined else None)


# Each question in each language for each cohort; a file replaces the suggested questions.
def planned(arguments: argparse.Namespace) -> list[tuple[str, str, Cohort]]:
    asked = []
    for lang in arguments.lang or ["en"]:
        if arguments.questions:
            lines = arguments.questions.read_text(encoding="utf-8").splitlines()
            questions = [line.strip() for line in lines if line.strip()]
        else:
            questions = all_questions(lang)
        for cohort in arguments.cohort or [Cohort()]:
            asked += [(question, lang, cohort) for question in questions]
    return asked


# One at a time: a deadline is hours away, and the model providers have limits.
async def run(asked: list[tuple[str, str, Cohort]]) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    for question, lang, cohort in asked:
        status = await warm_up(question, lang, cohort)
        student = ",".join(str(part or "") for part in (cohort.program, cohort.mode, cohort.joined))
        print(f"{status:30} {lang}  {student:22} {question}")


def main(typed: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cohort", type=parse_cohort, action="append")
    parser.add_argument("--lang", choices=("en", "hi"), action="append")
    parser.add_argument("--questions", type=Path, help="one question a line")
    parser.add_argument("--paid", action="store_true")
    arguments = parser.parse_args(typed)
    asked, settings = planned(arguments), Settings()
    real = [role for role in real_models(settings) if not role.startswith("eval_judge")]
    if real and not arguments.paid:
        cost = estimate_usd(len(asked), settings)
        sys.exit(f"{len(asked)} questions would call {real}, about ${cost:.2f}: pass paid=1")
    # psycopg needs the selector loop on Windows.
    asyncio.run(run(asked), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    main()
