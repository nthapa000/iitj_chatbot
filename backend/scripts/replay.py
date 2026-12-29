"""Show a logged answer and what the same question finds now: `make replay id=ans_...`."""

import argparse
import asyncio
import selectors
import sys

from app.chat.public import replay


async def main(answer_id: str) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    found = await replay(answer_id)
    if found is None:
        sys.exit(f"no logged answer with id {answer_id}")
    print(f"question: {found.question}\nstatus:   {found.status}\nanswer:   {found.answer}")
    print(f"index:    {found.index_then} then, {found.index_now} now")
    for number in range(max(len(found.then), len(found.now))):
        then = found.then[number] if number < len(found.then) else "-"
        now = found.now[number] if number < len(found.now) else "-"
        print(f"  [{number + 1}] {then}  {'same' if then == now else 'now ' + now}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("answer_id")
    # psycopg needs the selector loop on Windows.
    loop = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())  # noqa: E731
    asyncio.run(main(parser.parse_args().answer_id), loop_factory=loop)
