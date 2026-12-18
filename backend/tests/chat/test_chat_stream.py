"""Tests for the stub POST /v1/chat stream (PR 1.2.5). The fake provider answers."""

import json

import pytest
from fastapi.testclient import TestClient

from app.chat import routes
from app.chat.events import FinalEvent
from app.llm_gateway.prompts import load_prompt
from app.llm_gateway.providers import STUB_REPLY
from app.main import create_app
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


# A client that sees server errors as responses, like a real browser would.
@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(), raise_server_exceptions=False)


# Read one streamed response and split it into (event name, parsed data) pairs.
def read_events(client: TestClient, body: dict) -> tuple[list[tuple[str, dict]], object]:
    with client.stream("POST", "/v1/chat", json=body) as response:
        text = "".join(response.iter_text())
    events = []
    for block in filter(None, text.split("\n\n")):
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events, response


# The stream is meta first, then tokens, then one final event (DESIGN section 8.2).
def test_stream_is_meta_then_tokens_then_final(client) -> None:
    events, response = read_events(client, {"message": "What is the hostel fee?"})

    names = [name for name, _ in events]
    assert names[0] == "meta" and names[-1] == "final"
    assert set(names[1:-1]) == {"token"} and len(names) > 3
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"


# The tokens add up to the provider's reply.
def test_tokens_join_into_the_reply(client) -> None:
    events, _ = read_events(client, {"message": "hello"})

    assert "".join(data["text"] for name, data in events if name == "token") == STUB_REPLY


# The final event has exactly the fields of the contract and passes the Pydantic model.
def test_final_event_matches_the_contract(client) -> None:
    events, _ = read_events(client, {"message": "hello"})

    final = dict(events)["final"]
    assert set(final) == FINAL_FIELDS
    FinalEvent(**final)
    assert final["answer_id"].startswith("ans_")


# The stub has no retrieval or verifier: it must never claim to be verified or cited.
def test_stub_answer_is_never_marked_verified_and_has_no_citations(client) -> None:
    events, _ = read_events(client, {"message": "hello"})

    final = dict(events)["final"]
    assert final["verified"] is False and final["citations"] == []
    assert final["status"] == "answered"
    assert final["cohort_used"] == {"program": None, "mode": None, "joined": None}


# The request id is the same in the header and in the meta event.
def test_request_id_matches_between_header_and_meta(client) -> None:
    events, response = read_events(client, {"message": "hello"})

    assert dict(events)["meta"]["request_id"] == response.headers["X-Request-ID"]


# A given conversation id is kept; otherwise a new c_... id is made.
def test_conversation_id_is_kept_or_generated(client) -> None:
    kept, _ = read_events(client, {"message": "hi", "conversation_id": "c_abc123"})
    made, _ = read_events(client, {"message": "hi"})

    assert dict(kept)["meta"]["conversation_id"] == "c_abc123"
    assert dict(made)["meta"]["conversation_id"].startswith("c_")


# A provider that is down before the first token gives the normal 503 envelope.
def test_provider_down_before_streaming_gives_the_error_envelope(client, monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "down")

    response = client.post("/v1/chat", json={"message": "hello"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"


# A failure after tokens have started becomes an `error` event, the only way left to tell the UI.
def test_failure_mid_stream_becomes_an_error_event(client, monkeypatch) -> None:
    async def breaks_after_one_token(*args, **kwargs):
        yield "partial "
        raise AppError(ErrorCode.UPSTREAM_UNAVAILABLE, "The assistant is temporarily unavailable.")

    monkeypatch.setattr(routes, "stream", breaks_after_one_token)

    events, _ = read_events(client, {"message": "hello"})

    assert [name for name, _ in events] == ["meta", "token", "error"]
    error = events[-1][1]["error"]
    assert error["code"] == "UPSTREAM_UNAVAILABLE" and error["request_id"]


# Bad requests are 422 in the standard envelope: empty, too long, unknown language.
@pytest.mark.parametrize(
    "body",
    [{"message": ""}, {"message": "x" * 1001}, {"message": "hi", "lang": "fr"}, {}],
)
def test_bad_requests_are_rejected_with_the_validation_envelope(client, body) -> None:
    response = client.post("/v1/chat", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# The stub's system prompt is a versioned file, not a string in code.
def test_stub_system_prompt_is_a_versioned_file() -> None:
    prompt = load_prompt("chat", "stub", 1)

    assert (prompt.tier, prompt.inputs) == ("main", [])
