"""Tests for the OpenAI-compatible provider with HTTP mocked by respx (PR 1.2.3)."""

import logging

import httpx
import pytest
import respx

from app.llm_gateway import gateway
from app.llm_gateway.models import ChatMessage
from app.llm_gateway.public import complete, rerank, stream
from app.shared.errors import AppError, ErrorCode

URL = "https://llm.test/v1/chat/completions"
KEY = "sk-test-key-123456"


# Point the gateway at a fake OpenAI-compatible server.
@pytest.fixture(autouse=True)
def openai_env(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.test/v1")
    monkeypatch.setenv("LLM_API_KEY", KEY)
    monkeypatch.setenv("LLM_MODEL", "test-model")


# A mock server that does not insist every route is called.
@pytest.fixture
def server():
    with respx.mock(assert_all_called=False) as router:
        yield router


# A chat-completions JSON reply with optional usage details.
def reply(text="Hello there", prompt=10, completion=4, cached=None) -> httpx.Response:
    usage = {"prompt_tokens": prompt, "completion_tokens": completion}
    if cached is not None:
        usage["prompt_tokens_details"] = {"cached_tokens": cached}
    body = {"choices": [{"message": {"role": "assistant", "content": text}}], "usage": usage}
    return httpx.Response(200, json=body)


def ask(text: str = "What is the fee?") -> list[ChatMessage]:
    return [ChatMessage(role="user", content=text)]


# The request carries the model, the messages and the bearer key; the reply becomes a Completion.
async def test_complete_sends_the_request_and_reads_text_and_usage(server) -> None:
    route = server.post(URL).mock(return_value=reply("Fee is listed.", prompt=12, completion=5))

    result = await complete(ask())

    request = route.calls.last.request
    assert request.headers["authorization"] == f"Bearer {KEY}"
    sent = request.read().decode()
    assert '"model":"test-model"' in sent.replace(" ", "") and "What is the fee?" in sent
    assert (result.text, result.tokens_in, result.tokens_out) == ("Fee is listed.", 12, 5)
    assert result.provider == "openai_compat"


# Cost = tokens times the prices in settings (0.15 in, 0.60 out per million tokens).
async def test_cost_is_computed_from_usage_and_prices(server) -> None:
    server.post(URL).mock(return_value=reply(prompt=1000, completion=500))

    result = await complete(ask())

    assert result.cost_usd == pytest.approx(0.00045)


# Cached prompt tokens are recorded when the vendor reports them, else 0.
async def test_cached_tokens_are_read_when_present_and_default_to_zero(server) -> None:
    server.post(URL).mock(side_effect=[reply(cached=8), reply()])

    with_cache = await complete(ask())
    without = await complete(ask())

    assert (with_cache.cached_tokens, without.cached_tokens) == (8, 0)


# Personal data is masked before it goes over the network.
async def test_masked_text_is_what_goes_over_the_wire(server) -> None:
    route = server.post(URL).mock(return_value=reply())

    await complete(ask("my roll no is m25csa019"))

    sent = route.calls.last.request.read().decode()
    assert "[ROLL_NO]" in sent and "m25csa019" not in sent


# Streaming: content deltas come out as tokens, and the final usage chunk is logged.
async def test_stream_yields_tokens_and_logs_usage(server, caplog) -> None:
    sse = (
        'data: {"choices":[{"delta":{"content":"Hello "}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"world"}}]}\n\n'
        'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":2}}\n\n'
        "data: [DONE]\n\n"
    )
    route = server.post(URL).mock(return_value=httpx.Response(200, text=sse))
    caplog.set_level(logging.INFO, logger="askiitj.llm")

    tokens = [token async for token in stream(ask())]

    assert tokens == ["Hello ", "world"]
    assert '"stream":true' in route.calls.last.request.read().decode().replace(" ", "")
    record = [r for r in caplog.records if r.name == "askiitj.llm"][0]
    assert (record.tokens_in, record.tokens_out, record.outcome) == (10, 2, "ok")


# One timeout is retried once and then succeeds.
async def test_timeout_then_one_retry_then_success(server) -> None:
    route = server.post(URL).mock(side_effect=[httpx.ReadTimeout("slow"), reply("ok now")])

    result = await complete(ask())

    assert result.text == "ok now" and route.call_count == 2


# Two failures in a row give the standard "unavailable" error, after exactly two tries.
async def test_retry_exhausted_raises_upstream_unavailable(server) -> None:
    route = server.post(URL).mock(side_effect=httpx.ReadTimeout("slow"))

    with pytest.raises(AppError) as error:
        await complete(ask())

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE and route.call_count == 2


# Server errors and rate limits are worth one retry.
@pytest.mark.parametrize("status", [500, 503, 429])
async def test_server_errors_and_rate_limits_are_retried_once(server, status) -> None:
    route = server.post(URL).mock(side_effect=[httpx.Response(status), reply("fine")])

    result = await complete(ask())

    assert result.text == "fine" and route.call_count == 2


# A 4xx (wrong key, bad request) will not fix itself: one try only.
async def test_client_errors_are_not_retried(server) -> None:
    route = server.post(URL).mock(return_value=httpx.Response(401, json={"error": "bad key"}))

    with pytest.raises(AppError) as error:
        await complete(ask())

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE and route.call_count == 1


# A reply that is not the expected JSON is treated as the provider being unavailable.
async def test_malformed_reply_is_unavailable(server) -> None:
    server.post(URL).mock(return_value=httpx.Response(200, json={"unexpected": True}))

    with pytest.raises(AppError) as error:
        await complete(ask())

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE


# A failure before the first streamed token is retried like any other call.
async def test_stream_failure_before_the_first_token_is_retried(server) -> None:
    sse = 'data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n'
    route = server.post(URL).mock(
        side_effect=[httpx.ConnectError("refused"), httpx.Response(200, text=sse)]
    )

    tokens = [token async for token in stream(ask())]

    assert tokens == ["hi"] and route.call_count == 2


# The API key must never appear in logs or error text.
async def test_api_key_never_appears_in_logs_or_errors(server, caplog) -> None:
    server.post(URL).mock(return_value=httpx.Response(401, text=f"bad key {KEY}"))
    caplog.set_level(logging.DEBUG)

    with pytest.raises(AppError) as error:
        await complete(ask())

    assert KEY not in str(error.value) and KEY not in caplog.text


# There is no OpenAI rerank API: say which providers there are.
async def test_rerank_with_this_provider_is_not_supported(monkeypatch) -> None:
    monkeypatch.setenv("RERANK_PROVIDER", "openai_compat")
    gateway.get_settings.cache_clear()

    with pytest.raises(ValueError, match="cloudflare or jina"):
        await rerank("hostel fee", ["a passage"])
