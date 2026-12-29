"""Who may ask, what they may continue and how often (PR 6.1.5)."""

import pytest
from chat_fakes import read_events

from app.identity.session import COOKIE
from app.identity.tokens import User, session_token

STUDENT = User("u_1", "student", "MTech", "regular", 202507)
QUESTION = {"message": "What is the minimum attendance?"}
HELD = f"c_{'a' * 32}"


def sign_in(client, user: User = STUDENT) -> None:
    client.cookies.set(COOKIE, session_token(user))


def final_of(client, **body) -> tuple[dict, dict]:
    events, _ = read_events(client, QUESTION | body)
    named = dict(events)
    return named["meta"], named["final"]


def test_a_guest_is_answered_and_the_exchange_has_no_owner(client, found, remembered) -> None:
    _, final = final_of(client)

    assert final["status"] and remembered.exchanges[0].user_id is None


def test_the_sixth_guest_question_in_a_minute_gets_429(client, found) -> None:
    for _ in range(5):
        final_of(client)

    refused = client.post("/v1/chat", json=QUESTION)

    assert refused.status_code == 429 and int(refused.headers["retry-after"]) > 0
    assert refused.json()["error"]["code"] == "RATE_LIMITED"


def test_a_signed_in_student_has_the_higher_limit(client, found) -> None:
    sign_in(client)

    for _ in range(6):
        final_of(client)


def test_the_profile_cohort_is_searched_and_a_tapped_option_overrides_it(client, found) -> None:
    asked = found()  # nothing found: the search itself is what is looked at
    sign_in(client)

    final_of(client)
    final_of(client, cohort={"joined": 202101})

    profile, tapped = (cohort for _, cohort in asked)
    assert (profile.program, profile.joined) == ("MTech", 202507)
    assert (tapped.program, tapped.joined) == ("MTech", 202101)


def test_the_exchange_is_the_students(client, found, remembered) -> None:
    sign_in(client)

    final_of(client)

    assert remembered.exchanges[0].user_id == "u_1"


@pytest.mark.parametrize("who", [None, User("u_2")])
def test_another_students_conversation_is_not_found(client, found, remembered, who) -> None:
    remembered.owners[HELD] = "u_1"
    if who:
        sign_in(client, who)

    refused = client.post("/v1/chat", json=QUESTION | {"conversation_id": HELD})

    assert refused.status_code == 404 and refused.json()["error"]["code"] == "NOT_FOUND"
    assert remembered.stored == []


def test_the_owner_goes_on_with_their_conversation(client, found, remembered) -> None:
    remembered.owners[HELD] = "u_1"
    sign_in(client)

    meta, _ = final_of(client, conversation_id=HELD)

    assert meta["conversation_id"] == HELD


# If nobody can say whose it is, its memory is not used.
def test_an_owner_that_cannot_be_checked_starts_a_new_conversation(
    client, found, remembered
) -> None:
    remembered.broken = True

    meta, _ = final_of(client, conversation_id=HELD)

    assert meta["conversation_id"] != HELD


def test_the_days_tokens_stop_a_student_but_not_a_guest(
    client, found, replies, monkeypatch
) -> None:
    monkeypatch.setenv("LLM_USER_DAILY_TOKENS", "1")
    replies("You need 75% [1].", "You need 75% [1].", "You need 75% [1].")
    sign_in(client)
    final_of(client)

    refused = client.post("/v1/chat", json=QUESTION)

    assert refused.status_code == 429 and refused.json()["error"]["code"] == "BUDGET_EXCEEDED"
    client.cookies.clear()
    final_of(client)


def test_a_tampered_session_is_refused(client, found) -> None:
    client.cookies.set(COOKIE, session_token(STUDENT)[:-2] + "xx")

    assert client.post("/v1/chat", json=QUESTION).status_code == 401
