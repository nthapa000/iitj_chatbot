"""Students asking at once: how long until the first words of an answer, and what gives way.

make load                       50 students for a minute against the API on port 8000
make load users=200 time=3m

Run the API with fake models (no cost) and the guest limits raised, or every student behind one
address is refused: see docs/evidence/load-test.md.
"""

import json
import random
import time

from locust import HttpUser, between, events, task

# A few questions everyone asks, so that the caches are hit as on a deadline day.
COMMON = [
    "What is the minimum attendance requirement for students?",
    "What are the hostel rules for students?",
    "How is the CGPA calculated for students?",
    "What is the last date to pay the semester fee?",
]
COHORTS = [
    {"program": "MTech", "mode": "regular", "joined": 202507},
    {"program": "BTech", "mode": "regular", "joined": 202407},
    {"program": "PhD", "mode": "regular", "joined": 202501},
]
# One question in five is one nobody asked before: it is searched and answered afresh.
NEW_SHARE = 0.2


def question() -> str:
    if random.random() < NEW_SHARE:
        return f"{random.choice(COMMON)} For section {random.randrange(1000)} of the course."
    return random.choice(COMMON)


class Student(HttpUser):
    wait_time = between(1, 5)

    # One question: the whole stream is read, and the first words are timed on their own.
    @task
    def ask(self) -> None:
        body = {"message": question(), "cohort": random.choice(COHORTS)}
        started = time.monotonic()
        with self.client.post("/v1/chat", json=body, stream=True, catch_response=True) as reply:
            if reply.status_code != 200:
                reply.failure(f"status {reply.status_code}")
                return
            status, first = read_stream(reply, started)
        if first is None or status is None:
            reply.failure("the stream ended without words or a final event")
            return
        record("first words", first)
        record(f"ended {status}", (time.monotonic() - started) * 1000)


# The status of the final event, and the milliseconds until the first token.
def read_stream(reply, started: float) -> tuple[str | None, float | None]:
    status, first, event = None, None, ""
    for line in reply.iter_lines(decode_unicode=True):
        if line.startswith("event: "):
            event = line[7:]
            if event == "token" and first is None:
                first = (time.monotonic() - started) * 1000
        elif line.startswith("data: ") and event == "final":
            status = json.loads(line[6:])["status"]
    return status, first


# A measure of our own, shown next to the requests in Locust's table.
def record(name: str, milliseconds: float) -> None:
    events.request.fire(
        request_type="SSE",
        name=name,
        response_time=milliseconds,
        response_length=0,
        exception=None,
        context={},
    )
