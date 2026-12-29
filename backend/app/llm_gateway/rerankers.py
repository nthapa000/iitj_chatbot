"""Hosted rerankers (C10): Cloudflare Workers AI and Jina. One score per passage, in passage order.

Neither is retried: the fused order is a good fallback and a student is waiting.
"""

import asyncio
import logging
import math
from dataclasses import dataclass

import httpx

from app.llm_gateway.providers import unavailable

logger = logging.getLogger("askiitj.llm")

RERANK_TIMEOUT_SECONDS = 3.0  # DESIGN section 13: for the whole call
# Whatever a vendor or a bad address can raise; all of it means "keep the fused order".
FAILURES = (
    httpx.HTTPError, httpx.InvalidURL, TimeoutError, ValueError, KeyError, TypeError,
    AttributeError, OverflowError, RecursionError,
)  # fmt: skip


# Where one vendor's request goes and what its body looks like.
def cloudflare_request(base_url: str, model: str, query: str, passages: list[str]) -> tuple:
    contexts = [{"text": passage} for passage in passages]
    return f"{base_url}/{model}", {"query": query, "contexts": contexts}


def jina_request(base_url: str, model: str, query: str, passages: list[str]) -> tuple:
    body = {"model": model, "query": query, "documents": passages, "return_documents": False}
    return f"{base_url}/rerank", body


# (passage index, score) pairs of one vendor's reply. Cloudflare wraps REST replies in "result".
def cloudflare_scores(data: dict) -> list[tuple[int, float]]:
    return [(item["id"], item["score"]) for item in data.get("result", data)["response"]]


def jina_scores(data: dict) -> list[tuple[int, float]]:
    return [(item["index"], item["relevance_score"]) for item in data["results"]]


VENDORS = {
    "cloudflare": (cloudflare_request, cloudflare_scores),
    "jina": (jina_request, jina_scores),
}


# One finite score for every passage, in passage order, or an error.
def in_order(pairs: list[tuple[int, float]], count: int) -> list[float]:
    ordered = sorted(pairs)
    if [index for index, _ in ordered] != list(range(count)):
        raise ValueError("not one score for each passage")
    scores = [float(score) for _, score in ordered]
    if not all(math.isfinite(score) for score in scores):
        raise ValueError("a score is not a finite number")
    return scores


# A refused key or model needs a person; a slow vendor passes. The log tells them apart, without
# the address, which can hold an account id.
def log_failure(vendor: str, error: Exception) -> None:
    status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
    level = logging.ERROR if status and 400 <= status < 500 and status != 429 else logging.WARNING
    facts = {"provider": vendor, "error": type(error).__name__, "status": status}
    logger.log(level, "rerank call failed", extra=facts)


@dataclass
class HostedReranker:
    """One vendor's rerank API. Scores are passed on as the vendor gives them."""

    name: str
    base_url: str
    api_key: str
    model: str

    # Every passage must get exactly one score, or none of them is used.
    async def rerank(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        build, read = VENDORS[self.name]
        url, body = build(self.base_url.rstrip("/"), self.model, query, passages)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            # httpx's own timeout is for each step, so a slow reply could take many times as long.
            async with asyncio.timeout(RERANK_TIMEOUT_SECONDS):
                async with httpx.AsyncClient(timeout=RERANK_TIMEOUT_SECONDS) as client:
                    response = await client.post(url, json=body, headers=headers)
            response.raise_for_status()
            return in_order(read(response.json()), len(passages))
        except FAILURES as error:
            log_failure(self.name, error)
            raise unavailable() from error
