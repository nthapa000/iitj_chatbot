"""Check the golden set: shape, duplicates, personal data, counts and, with --db, its quotes.

make golden-check          the files alone
make golden-check db=1     also look every gold quote up in the corpus of DATABASE_URL
"""

import argparse
import asyncio
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from evals.dataset import GOLDEN_DIR, check_cases, load_cases, split_of
from evals.schema import GoldenCase
from evals.spans import resolve


# Cases per category and split, and how many of them count already.
def summary(cases: list[GoldenCase]) -> str:
    splits = Counter((case.category, split_of(case.case_id)) for case in cases)
    verified = Counter(case.category for case in cases if case.status == "verified")
    lines = [f"{'category':18}{'dev':>5}{'test':>6}{'verified':>10}"]
    for category in sorted({case.category for case in cases}):
        dev, test = splits[category, "dev"], splits[category, "test"]
        lines.append(f"{category:18}{dev:>5}{test:>6}{verified[category]:>10}")
    lines.append(f"{'all':18}{len(cases):>11}{sum(verified.values()):>10}")
    return "\n".join(lines)


# Look the quotes up and say which cases no longer count.
async def check_quotes(cases: list[GoldenCase]) -> int:
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        found = await resolve(engine, cases)
    finally:
        await engine.dispose()
    for case_id, version_id, why in found.unresolved:
        print(f"unresolved {case_id} {version_id}: {why}")
    for case_id in sorted(found.expired):
        print(f"expired {case_id}: its document was replaced or retired")
    resolved = sum(any(passages) for passages in found.gold.values())
    print(f"{resolved} cases resolved, {len(found.unresolved)} quotes unresolved, "
          f"{len(found.expired)} expired")  # fmt: skip
    return len(found.unresolved)


def main(folder: Path, with_database: bool) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cases, problems = load_cases(folder)
    problems += check_cases(cases)
    for problem in problems:
        print(problem)
    print(summary(cases))
    unresolved = 0
    if with_database:
        unresolved = asyncio.run(check_quotes(cases), loop_factory=asyncio.SelectorEventLoop)
    return 1 if problems or unresolved else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=GOLDEN_DIR)
    parser.add_argument("--db", action="store_true")
    arguments = parser.parse_args()
    sys.exit(main(arguments.folder, arguments.db))
