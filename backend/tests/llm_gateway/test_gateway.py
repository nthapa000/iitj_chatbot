"""Tests for the gateway with the fake and down providers (PR 1.2.1)."""

import logging

import pytest

from app.llm_gateway import gateway
from app.llm_gateway.models import ChatMessage
from app.llm_gateway.public import complete, embed, rerank, stream
from app.shared.errors import AppError, ErrorCode


# A one-message chat, enough for most tests.
def ask(text: str = "What is the attendance rule?") -> list[ChatMessage]:
    return [ChatMessage(role="user", content=text)]


# The same input must give the same output, and usage must be reported.
async def test_fake_complete_is_deterministic_and_reports_usage() -> None:
    first = await complete(ask())
    second = await complete(ask())

    assert first.text == second.text
    assert first.provider == "fake"
    assert first.tokens_in > 0 and first.tokens_out > 0
    assert first.outcome == "ok"


# Streaming yields tokens that join into the same text as complete().
async def test_stream_tokens_join_into_the_full_reply() -> None:
    tokens = [token async for token in stream(ask())]

    assert len(tokens) > 1
    assert "".join(tokens) == (await complete(ask())).text


# The `down` provider is how every fallback is tested: it must fail the standard way.
async def test_down_provider_raises_upstream_unavailable(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "down")

    with pytest.raises(AppError) as error:
        await complete(ask())

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE


# Streaming from a down provider also fails with the standard error.
async def test_down_provider_fails_a_stream_too(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "down")

    with pytest.raises(AppError) as error:
        [token async for token in stream(ask())]

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE


# PII is masked inside the gateway, before any provider sees the text (G6).
async def test_pii_is_masked_before_the_provider_sees_it() -> None:
    await complete(ask("my roll no is m25csa019, call 9876543210 or mail a.b@gmail.com"))

    seen = gateway.get_provider("fake").calls[-1][0].content
    assert seen == "my roll no is [ROLL_NO], call [PHONE] or mail [EMAIL]"


# Masking must not damage the facts a later verifier checks.
async def test_fee_amounts_and_dates_pass_through_masking_unchanged() -> None:
    text = "The fee is Rs 1,50,000 and classes start on 2026-07-15, attendance 75%."

    await complete(ask(text))

    assert gateway.get_provider("fake").calls[-1][0].content == text


# Tiers pick the model from settings, never from code.
async def test_tier_chooses_the_model_from_settings() -> None:
    main = await complete(ask(), tier="main")
    small = await complete(ask(), tier="small")

    assert (main.model, small.model) == ("fake-main", "fake-small")


# Embeddings are deterministic and have the configured size.
async def test_embed_is_deterministic_and_has_the_configured_dimension(monkeypatch) -> None:
    monkeypatch.setenv("EMBED_DIM", "16")
    gateway.get_settings.cache_clear()

    first = await embed(["hostel fee", "attendance"])
    second = await embed(["hostel fee", "attendance"])

    assert first == second
    assert len(first) == 2 and len(first[0]) == 16
    assert first[0] != first[1]


# Rerank gives a higher score to the passage that shares more words with the query.
async def test_rerank_scores_the_overlapping_passage_higher() -> None:
    scores = await rerank(
        "hostel fee for phd", ["Hostel fee for PhD students is listed here", "Library timings"]
    )

    assert scores[0] > scores[1]


# Every call writes one log line with the fields of AGENTS.md section 3c, and no message text.
async def test_every_call_logs_one_line_without_the_message_text(caplog) -> None:
    caplog.set_level(logging.INFO, logger="askiitj.llm")

    await complete(ask("secret question text"), prompt_name="answer", prompt_version="v1")

    records = [r for r in caplog.records if r.name == "askiitj.llm"]
    assert len(records) == 1
    record = records[0]
    assert (record.prompt_name, record.prompt_version) == ("answer", "v1")
    assert (record.provider, record.model, record.outcome) == ("fake", "fake-main", "ok")
    assert record.tokens_in > 0 and record.cost_usd >= 0 and record.latency_ms >= 0
    assert "secret question text" not in str(record.__dict__)


# A failing call is logged too, with the outcome "error".
async def test_a_failed_call_is_logged_with_outcome_error(monkeypatch, caplog) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "down")
    caplog.set_level(logging.INFO, logger="askiitj.llm")

    with pytest.raises(AppError):
        await complete(ask())

    assert [r.outcome for r in caplog.records if r.name == "askiitj.llm"] == ["error"]


# A typo in a provider name must fail loudly, not fall back silently.
async def test_unknown_provider_name_fails_with_a_clear_message(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gpt-magic")

    with pytest.raises(ValueError, match="gpt-magic"):
        await complete(ask())
