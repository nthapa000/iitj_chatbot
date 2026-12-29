"""Ask the live site one question, as a student would (OPERATIONS section 5, PR 8.2.2).

It needs only the standard library, so the scheduled GitHub job installs nothing. It exits 1
when three tries in a row fail; GitHub then mails the owner.
"""

import argparse
import http.client
import json
import sys
import time
import urllib.request
from collections.abc import Callable

ATTEMPTS = 3
WAIT_SECONDS = 60
TIMEOUT_SECONDS = 60  # a cold start of the service counts, within reason
QUESTION = "What is the hostel mess fee for this semester?"
# Every status of a working answer (DESIGN section 8.2): the probe asks whether the service
# answers, not what it knows.
STATUSES = {"answered", "not_found", "clarify", "could_not_verify"}


# The status of the stream's `final` event, or None when there is none.
def final_status(stream: str) -> str | None:
    for block in stream.split("\n\n"):
        if block.startswith("event: final"):
            return json.loads(block.split("data: ", 1)[1]).get("status")
    return None


def _read(request: urllib.request.Request) -> str:
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.read().decode("utf-8")


# What is wrong with the site at `base`, or None.
def check(base: str) -> str | None:
    try:
        _read(urllib.request.Request(f"{base}/readyz"))
        body = json.dumps({"message": QUESTION}).encode()
        headers = {"Content-Type": "application/json"}
        stream = _read(urllib.request.Request(f"{base}/v1/chat", data=body, headers=headers))
        status = final_status(stream)
    # A stream cut off half way raises HTTPException or IndexError, not OSError.
    except (OSError, ValueError, IndexError, http.client.HTTPException) as error:
        return f"{type(error).__name__}: {error}"
    return None if status in STATUSES else f"the answer ended with status {status}"


# 0 as soon as one try passes; 1 when all of them fail.
def probe(base: str, wait: float = WAIT_SECONDS, check: Callable[[str], str | None] = check) -> int:
    for attempt in range(1, ATTEMPTS + 1):
        problem = check(base)
        if problem is None:
            print(f"ok on try {attempt}")
            return 0
        print(f"try {attempt}: {problem}")
        if attempt < ATTEMPTS:
            time.sleep(wait)
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", help="for example https://example.org")
    sys.exit(probe(parser.parse_args().base.rstrip("/")))
