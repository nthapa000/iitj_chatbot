"""Hosted rerankers (C10): Cloudflare Workers AI and Jina. One score per passage, in passage order.

Neither is retried: the fused order is a good fallback and a student is waiting.
"""

import logging
from dataclasses import dataclass

import httpx

from app.llm_gateway.providers import unavailable

logger = logging.getLogger("askiitj.llm")

RERANK_TIMEOUT_SECONDS = 3.0  # DESIGN section 13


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
            async with httpx.AsyncClient(timeout=RERANK_TIMEOUT_SECONDS) as client:
                response = await client.post(url, json=body, headers=headers)
            response.raise_for_status()
            scores = sorted(read(response.json()))
            if [index for index, _ in scores] != list(range(len(passages))):
                raise ValueError("not one score for each passage")
            return [float(score) for _, score in scores]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
            logger.warning("rerank call failed", extra={"provider": self.name})
            raise unavailable() from error
