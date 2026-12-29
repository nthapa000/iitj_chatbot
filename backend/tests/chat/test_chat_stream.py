"""The stream of POST /v1/chat (DESIGN section 8.2): its order, ids and errors."""

import pytest
from chat_fakes import read_events

from app.chat import pipeline
from app.chat.events import FinalEvent
from app.llm_gateway.prompts import load_prompt
from app.shared.errors import AppError, ErrorCode

FINAL_FIELDS = {
    "answer_id",
    "status",
    "verified",
    "citations",
    "cohort_used",
    "clarify",
    "office",
    "erp_link",
}


@pytest.fixture(autouse=True)
def answered(found, replies) -> None:
    replies("You need 75% attendance [1].")


# Meta first, then the sources, then the text, then one final event.
def test_stream_is_meta_sources_tokens_final(client) -> None:
    events, response = read_events(client, {"message": "What is the minimum attendance?"})

    names = [name for name, _ in events]
    assert names[:2] == ["meta", "sources"] and names[-1] == "final"
    assert set(names[2:-1]) == {"token"} and len(names) > 4
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert dict(events)["sources"]["items"] == [
        {
            "n": 1,
            "chunk_id": "00000000-0000-0000-0000-000000000001",
            "title": "PG Regulations",
            "page": 14,
            "published": "2023-02-20",
        }
    ]


def test_final_event_matches_the_contract(ask) -> None:
    text, final, _ = ask("What is the minimum attendance?")

    assert text == "You need 75% attendance [1]."
    assert set(final) == FINAL_FIELDS
    FinalEvent(**final)
    assert final["answer_id"].startswith("ans_")


# The request id is the same in the header and in the meta event.
def test_request_id_matches_between_header_and_meta(client) -> None:
    events, response = read_events(client, {"message": "What is the minimum attendance?"})

    assert dict(events)["meta"]["request_id"] == response.headers["X-Request-ID"]


# Only an id the server could have issued is kept: a short one could be guessed by someone else.
def test_only_long_conversation_ids_are_kept(client) -> None:
    def conversation(**body) -> str:
        events, _ = read_events(client, {"message": "hello", **body})
        return dict(events)["meta"]["conversation_id"]

    issued = conversation()

    assert len(issued) == 34 and issued.startswith("c_")
    assert conversation(conversation_id=issued) == issued
    assert conversation(conversation_id="c_abc123") != "c_abc123"


# A failure after the stream started becomes an `error` event, the only way left to tell the UI.
@pytest.mark.parametrize(
    ("failure", "code"),
    [(AppError(ErrorCode.BUDGET_EXCEEDED, "Spent."), "BUDGET_EXCEEDED"), (KeyError(), "INTERNAL")],
)
def test_failure_mid_stream_becomes_an_error_event(client, monkeypatch, failure, code) -> None:
    async def breaks(*args, **kwargs):
        raise failure

    monkeypatch.setattr(pipeline, "write_answer", breaks)

    events, _ = read_events(client, {"message": "What is the minimum attendance?"})

    assert [name for name, _ in events] == ["meta", "sources", "error"]
    error = events[-1][1]["error"]
    assert error["code"] == code and error["request_id"]


# Bad requests are 422 in the standard envelope: empty, too long, unknown language or cohort.
@pytest.mark.parametrize(
    "body",
    [
        {"message": ""},
        {"message": "x" * 1001},
        {"message": "hi", "lang": "fr"},
        {"message": "hi", "cohort": {"program": "LLB"}},
        {"message": "hi", "cohort": {"joined": 2025}},
        {},
    ],
)
def test_bad_requests_are_rejected_with_the_validation_envelope(client, body) -> None:
    response = client.post("/v1/chat", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_the_answer_prompt_is_a_versioned_file() -> None:
    prompt = load_prompt("answer", "answer", 1)

    assert (prompt.tier, prompt.inputs) == ("main", [])
