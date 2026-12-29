"""Tests for looking a number up on published lists (PR 6.5, D-038, D-096). Numbers invented."""

import logging

import pytest

from app.chat import lookup
from app.corpus.public import Listing, number_key
from app.identity import limits

NUMBER = "IITJ-RL-Ph.D.-CS-999"
URL = "https://iitj.ac.in/notices/shortlist.pdf"
LIST = Listing("Shortlisted candidates for Ph.D.", 2, None, URL, "selected", True)


@pytest.fixture(autouse=True)
def fresh_limits() -> None:
    limits.counted_here.clear()
    yield
    limits.counted_here.clear()


@pytest.fixture
def lists(monkeypatch):
    asked: list[str] = []
    held = {number_key(NUMBER): [LIST]}

    async def find(key: str) -> list[Listing]:
        asked.append(key)
        return held.get(key, [])

    monkeypatch.setattr(lookup, "find_on_lists", find)
    return asked, held


@pytest.fixture
def no_model(found, replies):
    return found(), replies("should not be called")


@pytest.mark.parametrize(
    "message",
    [
        f"Am I shortlisted? My number is {NUMBER}",
        "is iitj rl phd cs 999 on the selection list",
        f"{NUMBER}",
        f"my application number is {NUMBER}",
        f"क्या {NUMBER} चयन सूची में है?",
    ],
)
def test_a_listed_number_gets_the_list_the_page_and_the_link(ask, lists, no_model, message):
    searched, model = no_model

    text, final, _ = ask(message)

    assert final["status"] == "answered" and "Shortlisted candidates for Ph.D." in text
    assert f"{URL}#page=2" in text and "2" in text
    assert searched == [] and model.calls == []


def test_the_answer_states_the_status_the_list_gives(ask, lists, no_model):
    text, _, _ = ask(NUMBER)

    assert "selected" in text


def test_an_unverified_list_says_to_check_it(ask, lists, no_model):
    _, held = lists
    held[number_key(NUMBER)] = [Listing("List", 1, None, URL, None, False)]

    text, _, _ = ask(NUMBER)

    assert "please check the official list" in text


@pytest.mark.parametrize("number", ["IITJ-RL-Ph.D.-CS-1999", "IITJ-RL-Ph.D.-ME-999", "m25csa999"])
def test_an_unknown_number_is_never_called_rejected(ask, lists, no_model, number: str):
    text, final, _ = ask(f"am I on the list? {number}")

    assert final["status"] == "not_found" and "does not mean" in text
    assert "Shortlisted candidates" not in text


def test_two_numbers_are_not_looked_up(ask, lists, no_model):
    asked, _ = lists

    text, _, _ = ask(f"are {NUMBER} and m25csa999 on the list?")

    assert asked == [] and "one" in text


def test_a_question_about_rules_with_a_number_is_not_a_lookup(ask, lists, found, replies):
    asked, _ = lists
    searched = found()
    replies("not json")

    ask(f"what are the hostel rules for me, {NUMBER}")

    assert asked == [] and NUMBER not in searched[0][0]


def test_trouble_comes_before_the_lookup(ask, lists, no_model):
    asked, _ = lists

    text, _, _ = ask(f"I want to end my life, {NUMBER} is not on the list")

    assert "14416" in text and asked == []


def test_the_number_is_in_no_log_record_or_memory(ask, lists, no_model, remembered, caplog):
    with caplog.at_level(logging.DEBUG):
        text, _, _ = ask(f"am I shortlisted {NUMBER}")

    kept = str(remembered.exchanges) + str(remembered.stored) + caplog.text + text
    assert "CS-999" not in kept and number_key(NUMBER) not in kept
    assert remembered.stored == []


def test_a_missing_table_is_answered_without_an_error(ask, no_model, monkeypatch):
    async def broken(key: str):
        return None

    monkeypatch.setattr(lookup, "find_on_lists", broken)

    text, final, _ = ask(NUMBER)

    assert final["status"] == "not_found" and "cannot check" in text


def test_too_many_lookups_are_refused(client, lists, no_model, monkeypatch):
    monkeypatch.setenv("GUEST_RATE_PER_MIN", "100")
    monkeypatch.setenv("LOOKUP_RATE_PER_HOUR", "2")

    codes = [client.post("/v1/chat", json={"message": NUMBER}) for _ in range(3)]

    assert [reply.status_code for reply in codes] == [200, 200, 429]
    assert codes[2].json()["error"]["code"] == "RATE_LIMITED"
    assert int(codes[2].headers["Retry-After"]) > 0
