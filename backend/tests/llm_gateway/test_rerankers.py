"""The hosted rerankers, with HTTP mocked by respx (PR 4.2.1).

The reply shapes come from the vendors' pages where those give one. They are confirmed only by the
first real call (D-083).
"""

import asyncio
import json
import logging

import httpx
import pytest
import respx

from app.llm_gateway import gateway
from app.llm_gateway.public import rerank
from app.shared.errors import AppError, ErrorCode

CLOUDFLARE = "https://cf.test/ai/run/@cf/baai/bge-reranker-base"
JINA = "https://jina.test/v1/rerank"
KEY = "rerank-test-key-123456"
PASSAGES = ["library fine", "hostel fee Rs 3800", "convocation"]


def use(monkeypatch, provider: str, base_url: str, model: str) -> None:
    monkeypatch.setenv("RERANK_PROVIDER", provider)
    monkeypatch.setenv("RERANK_BASE_URL", base_url)
    monkeypatch.setenv("RERANK_API_KEY", KEY)
    monkeypatch.setenv("RERANK_MODEL", model)
    gateway.get_settings.cache_clear()
    gateway.get_rerank_provider.cache_clear()


@pytest.fixture(autouse=True)
def fresh_providers() -> None:
    yield
    gateway.get_settings.cache_clear()
    gateway.get_rerank_provider.cache_clear()


@pytest.fixture
def server():
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture
def cloudflare(monkeypatch) -> None:
    use(monkeypatch, "cloudflare", "https://cf.test/ai/run", "@cf/baai/bge-reranker-base")


# Vendors answer best first; the caller needs the scores in the order of its passages.
def cloudflare_reply(*scores: tuple[int, float]) -> httpx.Response:
    found = [{"id": index, "score": score} for index, score in scores]
    return httpx.Response(200, json={"result": {"response": found}, "success": True})


async def test_cloudflare_scores_come_back_in_passage_order(server, cloudflare) -> None:
    route = server.post(CLOUDFLARE).mock(
        return_value=cloudflare_reply((1, 0.9), (0, 0.2), (2, 0.1))
    )

    assert await rerank("hostel fee", PASSAGES) == [0.2, 0.9, 0.1]

    sent = route.calls.last.request
    assert sent.headers["Authorization"] == f"Bearer {KEY}"
    assert json.loads(sent.content) == {
        "query": "hostel fee",
        "contexts": [{"text": passage} for passage in PASSAGES],
    }


async def test_jina_scores_come_back_in_passage_order(server, monkeypatch) -> None:
    use(monkeypatch, "jina", "https://jina.test/v1/", "jina-reranker-v2-base-multilingual")
    results = [{"index": 2, "relevance_score": 0.7}, {"index": 0, "relevance_score": 0.3}]
    results.append({"index": 1, "relevance_score": 0.1})
    route = server.post(JINA).mock(return_value=httpx.Response(200, json={"results": results}))

    assert await rerank("hostel fee", PASSAGES) == [0.3, 0.1, 0.7]

    body = json.loads(route.calls.last.request.content)
    assert body == {
        "model": "jina-reranker-v2-base-multilingual",
        "query": "hostel fee",
        "documents": PASSAGES,
        "return_documents": False,
    }


@pytest.mark.parametrize(
    "reply",
    [
        cloudflare_reply((0, 0.5)),  # two passages without a score
        cloudflare_reply((0, 0.5), (0, 0.4), (1, 0.2)),
        httpx.Response(200, json={"success": False, "result": None}),
        httpx.Response(200, text="<html>busy</html>"),
        httpx.Response(500),
        # Numbers that would upset the sorting or the threshold, or cannot be read at all.
        '{"response": [{"id": 0, "score": NaN}, {"id": 1, "score": 0.9}, {"id": 2, "score": 0}]}',
        '{"response": [{"id": 0, "score": 1e999}, {"id": 1, "score": 0.9}, {"id": 2, "score": 0}]}',
        f'{{"response": [{{"id": 0, "score": {10**400}}}, {{"id": 1, "score": 0.9}}]}}',
        "[" * 200_000,
    ],
)
async def test_a_reply_that_does_not_fit_counts_as_unavailable(server, cloudflare, reply) -> None:
    if isinstance(reply, str):
        reply = httpx.Response(200, text=reply)
    server.post(CLOUDFLARE).mock(return_value=reply)

    with pytest.raises(AppError) as error:
        await rerank("hostel fee", PASSAGES)

    assert error.value.code == ErrorCode.UPSTREAM_UNAVAILABLE


# The fused order is a good fallback, so a slow reranker is not tried twice.
async def test_a_slow_reranker_is_given_up_at_once(server, cloudflare, caplog) -> None:
    route = server.post(CLOUDFLARE).mock(side_effect=httpx.ReadTimeout("slow"))
    caplog.set_level(logging.INFO)

    with pytest.raises(AppError):
        await rerank("hostel fee", PASSAGES)

    assert route.call_count == 1
    assert any(getattr(record, "outcome", None) == "fallback" for record in caplog.records)
    assert KEY not in caplog.text


async def test_personal_data_is_masked_before_it_leaves(server, cloudflare) -> None:
    route = server.post(CLOUDFLARE).mock(return_value=cloudflare_reply((0, 0.5)))

    await rerank("fee for B21CS999", ["call 9876543210"])

    sent = route.calls.last.request.content.decode()
    assert "B21CS999" not in sent and "9876543210" not in sent


async def test_nothing_to_score_makes_no_call(server, cloudflare) -> None:
    assert await rerank("hostel fee", []) == []
    assert server.calls.call_count == 0


async def test_a_missing_address_is_a_configuration_error(monkeypatch) -> None:
    use(monkeypatch, "jina", "", "a-model")

    with pytest.raises(ValueError, match="RERANK_BASE_URL"):
        await rerank("hostel fee", PASSAGES)


# The limit is for the whole call, not for each step of it (DESIGN section 13).
async def test_the_whole_call_has_one_time_limit(server, cloudflare, monkeypatch) -> None:
    async def trickle(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        return cloudflare_reply((0, 0.5), (1, 0.4), (2, 0.3))

    monkeypatch.setattr("app.llm_gateway.rerankers.RERANK_TIMEOUT_SECONDS", 0.05)
    server.post(CLOUDFLARE).mock(side_effect=trickle)

    with pytest.raises(AppError):
        await rerank("hostel fee", PASSAGES)


# A wrong key and a slow vendor need different fixes, so the log tells them apart.
async def test_a_refused_key_is_logged_as_an_error_with_its_status(
    server, cloudflare, caplog
) -> None:
    server.post(CLOUDFLARE).mock(return_value=httpx.Response(401))

    with pytest.raises(AppError):
        await rerank("hostel fee", PASSAGES)

    (record,) = [r for r in caplog.records if r.message == "rerank call failed"]
    assert record.levelno == logging.ERROR and record.status == 401
    assert record.error == "HTTPStatusError" and "cf.test" not in record.getMessage()


async def test_a_broken_address_falls_back_too(monkeypatch) -> None:
    use(monkeypatch, "jina", "https://jina.test:port/v1", "a-model")

    with pytest.raises(AppError):
        await rerank("hostel fee", PASSAGES)
