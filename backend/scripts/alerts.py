"""Which alerts are firing now: `make alerts`; `make alerts send=1` also sends them."""

import argparse
import asyncio
import selectors
import sys

from app.shared.public import get_engine, tell
from ingestion.public import firing_alerts


async def main(send: bool) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    firing = await firing_alerts(get_engine())
    for alert in firing:
        print(f"{alert.name}: {alert.detail} (runbook {alert.runbook})")
    if not firing:
        print("nothing is firing")
    if send:
        print(f"sent: {await tell(firing)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--send", action="store_true")
    # psycopg needs the selector loop on Windows.
    loop = lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())  # noqa: E731
    asyncio.run(main(parser.parse_args().send), loop_factory=loop)
