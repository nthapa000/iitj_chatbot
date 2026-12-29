"""The dashboards as tables in the terminal: `make metrics days=7`."""

import argparse
import asyncio
import selectors
import sys

from app.chat.public import PANELS, read_panel
from app.shared.public import get_engine


async def main(days: int) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    for name in PANELS:
        rows = await read_panel(get_engine(), name, days)
        print(f"\n== {name}, last {days} days")
        if not rows:
            print("nothing logged")
            continue
        print("  ".join(f"{column:>20}" for column in rows[0]))
        for row in rows:
            print("  ".join(f"{str(value):>20}" for value in row.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    # psycopg needs the selector loop on Windows.
    loop = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())  # noqa: E731
    asyncio.run(main(parser.parse_args().days), loop_factory=loop)
