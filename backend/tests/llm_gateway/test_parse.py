"""Tests for structured output: JSON checked by Pydantic, one retry, then a fallback signal."""

import logging

import pytest
from pydantic import BaseModel

from app.llm_gateway import gateway
from app.llm_gateway.models import ChatMessage
from app.llm_gateway.public import parse
from app.shared.errors import AppError, ErrorCode


class Verdict(BaseModel):
    score: float
    reason: str


GOOD = '{"score": 0.9, "reason": "cited"}'
BAD = '{"score": "high"}'


# Script the fake provider's next replies and return it so a test can inspect the calls.
def script(*replies: str):
    provider = gateway.get_provider("fake")
    provider.replies = list(replies)
    return provider


def ask() -> list[ChatMessage]:
    return [ChatMessage(role="user", content="Rate this answer.")]


# A valid reply is accepted on the first try.
async def test_valid_json_is_accepted_on_the_first_try() -> None:
    script(GOOD)

    result = await parse(ask(), Verdict)

    assert result.outcome == "ok" and result.attempts == 1
    assert result.value == Verdict(score=0.9, reason="cited")


# Models often wrap JSON in a markdown fence; that is still valid output.
async def test_json_inside_a_code_fence_is_accepted() -> None:
    script(f"```json\n{GOOD}\n```")

    result = await parse(ask(), Verdict)

    assert result.outcome == "ok"


# Invalid first, valid second: the retry carries the validation error back to the model.
async def test_invalid_then_valid_succeeds_on_the_retry_with_the_error_sent_back() -> None:
    provider = script(BAD, GOOD)

    result = await parse(ask(), Verdict)

    assert result.outcome == "ok" and result.attempts == 2
    retry_messages = provider.calls[1]
    assert retry_messages[-2].role == "assistant" and retry_messages[-2].content == BAD
    assert "reason" in retry_messages[-1].content


# Invalid twice: no exception, a clear signal so the caller can use its own fallback.
async def test_invalid_twice_returns_a_fallback_signal_and_never_raises() -> None:
    script(BAD, "not json at all")

    result = await parse(ask(), Verdict)

    assert result.value is None
    assert result.outcome == "invalid" and result.attempts == 2


# The final outcome is logged once, so invalid rates can be watched.
async def test_parse_outcome_is_logged(caplog) -> None:
    script(BAD, BAD)
    caplog.set_level(logging.INFO, logger="askiitj.llm")

    await parse(ask(), Verdict, prompt_name="rewrite", prompt_version="v1")

    parse_lines = [r for r in caplog.records if getattr(r, "kind", "") == "parse"]
    assert [(r.prompt_name, r.outcome) for r in parse_lines] == [("rewrite", "invalid")]


# A provider that is down is not "invalid output": the error must reach the caller.
async def test_provider_down_still_raises(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "down")

    with pytest.raises(AppError) as error:
        await parse(ask(), Verdict)

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE
