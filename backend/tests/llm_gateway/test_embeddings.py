"""Tests for embeddings over an OpenAI-compatible API, with HTTP mocked by respx (PR 2.6.1)."""

import json
import logging

import httpx
import pytest
import respx

from app.llm_gateway import gateway
from app.llm_gateway.public import embed
from app.shared.errors import AppError, ErrorCode

URL = "https://embed.test/v1/embeddings"
KEY = "embed-test-key-123456"


# Point embeddings at a fake server; the chat model stays on its own settings.
@pytest.fixture(autouse=True)
def embed_env(monkeypatch) -> None:
    monkeypatch.setenv("EMBED_PROVIDER", "openai_compat")
    monkeypatch.setenv("EMBED_BASE_URL", "https://embed.test/v1")
    monkeypatch.setenv("EMBED_API_KEY", KEY)
    monkeypatch.setenv("EMBED_MODEL", "test-embed")
    monkeypatch.setenv("EMBED_DIM", "4")
    gateway.get_embed_provider.cache_clear()
    yield
    gateway.get_embed_provider.cache_clear()


# A mock server that does not insist every route is called.
@pytest.fixture
def server():
    with respx.mock(assert_all_called=False) as router:
        yield router


# One vector per input, listed backwards, so the order must come from "index".
def echo(request: httpx.Request) -> httpx.Response:
    texts = json.loads(request.content)["input"]
    data = [{"index": i, "embedding": [float(len(t)), 0, 0, 1]} for i, t in enumerate(texts)]
    return httpx.Response(200, json={"data": data[::-1], "usage": {"prompt_tokens": 7}})


# The request carries the model, the texts and the key; vectors come back in the order asked.
async def test_embed_sends_the_texts_and_returns_their_vectors_in_order(server) -> None:
    route = server.post(URL).mock(side_effect=echo)

    vectors = await embed(["a", "bbb"])

    request = route.calls.last.request
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content) == {"model": "test-embed", "input": ["a", "bbb"]}
    assert [vector[0] for vector in vectors] == [1.0, 3.0]


# Many texts are sent 64 at a time.
async def test_embed_sends_batches_of_64(server) -> None:
    route = server.post(URL).mock(side_effect=echo)

    vectors = await embed([f"text {n}" for n in range(130)])

    sizes = [len(json.loads(call.request.content)["input"]) for call in route.calls]
    assert sizes == [64, 64, 2]
    assert len(vectors) == 130


# Nothing to embed means no call.
async def test_embed_of_nothing_makes_no_call(server) -> None:
    route = server.post(URL).mock(side_effect=echo)

    assert await embed([]) == []
    assert not route.called


# A busy service is asked once more.
async def test_a_busy_service_is_tried_again_once(server) -> None:
    ok = httpx.Response(200, json={"data": [{"index": 0, "embedding": [1, 0, 0, 0]}]})
    route = server.post(URL).mock(side_effect=[httpx.Response(429), ok])

    assert await embed(["fee"]) == [[1, 0, 0, 0]]
    assert route.call_count == 2


# A failure that stays becomes the standard "unavailable" error.
@pytest.mark.parametrize("status", [401, 429, 503])
async def test_a_failing_service_is_reported_as_unavailable(server, status) -> None:
    server.post(URL).mock(return_value=httpx.Response(status))

    with pytest.raises(AppError) as error:
        await embed(["fee"])

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE


# A reply that cannot be right is never stored: too few vectors, a wrong size, or another shape.
@pytest.mark.parametrize(
    "body",
    [
        {"data": []},
        {"data": [{"index": 0, "embedding": [1, 0]}]},
        {"data": [{"index": 5, "embedding": [1, 0, 0, 0]}]},
        {"result": {"data": [[1, 0, 0, 0]]}},
    ],
)
async def test_a_reply_that_does_not_fit_is_refused(server, body) -> None:
    server.post(URL).mock(return_value=httpx.Response(200, json=body))

    with pytest.raises(AppError):
        await embed(["fee"])


# Personal data is masked before it leaves, and the key never reaches a log.
async def test_texts_are_masked_and_the_key_is_not_logged(server, caplog) -> None:
    route = server.post(URL).mock(side_effect=echo)

    with caplog.at_level(logging.INFO):
        await embed(["call me on 9876543210"])

    assert "9876543210" not in route.calls.last.request.content.decode()
    assert KEY not in caplog.text
    record = next(r for r in caplog.records if getattr(r, "kind", "") == "embed")
    assert (record.model, record.tokens_in, record.outcome) == ("test-embed", 7, "ok")


# Without an address there is nothing to call: say which variable is missing.
async def test_a_missing_address_is_a_configuration_error(monkeypatch) -> None:
    monkeypatch.setenv("EMBED_BASE_URL", "")
    gateway.get_settings.cache_clear()

    with pytest.raises(ValueError, match="EMBED_BASE_URL"):
        await embed(["fee"])


# OpenAI's text-embedding-3 models give 1536 numbers unless asked for the size the index holds.
async def test_a_model_that_can_shorten_is_asked_for_the_index_size(server, monkeypatch) -> None:
    monkeypatch.setenv("EMBED_MODEL", "text-embedding-3-small")
    route = server.post(URL).mock(side_effect=echo)

    await embed(["a"])

    assert json.loads(route.calls.last.request.content)["dimensions"] == 4
