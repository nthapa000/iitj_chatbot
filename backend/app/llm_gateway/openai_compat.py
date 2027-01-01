"""Chat and embeddings for any OpenAI-compatible API (OpenAI, Groq, Cloudflare) via base URL."""

import json
import logging
from collections.abc import AsyncIterator

import httpx

from app.llm_gateway.models import ChatMessage, Usage
from app.llm_gateway.providers import unavailable

logger = logging.getLogger("askiitj.llm")

RETRIES = 1  # one retry, then give up (AGENTS.md section 3 rule 9)
RETRY_STATUS = {429}  # plus every 5xx; other 4xx will not fix themselves
TEMPERATURE = 0  # factual answers: as little randomness as the vendor allows
RETRYABLE_ERRORS = (httpx.TimeoutException, httpx.TransportError)
# DESIGN section 13: a question is embedded within 3 s; a batch of passages gets longer.
EMBED_QUERY_TIMEOUT_SECONDS = 3.0
EMBED_BATCH_TIMEOUT_SECONDS = 30.0
# These models can return shorter vectors; other vendors may refuse the field.
SHORTENABLE = "text-embedding-3"


# Raised inside the provider to ask the retry loop for another attempt.
class RetryableStatusError(Exception):
    pass


# Read the token counts of a reply; cached tokens are optional, so they default to 0.
def usage_from(data: dict) -> Usage:
    usage = data.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    return Usage(
        tokens_in=usage.get("prompt_tokens") or 0,
        tokens_out=usage.get("completion_tokens") or 0,
        cached_tokens=details.get("cached_tokens") or 0,
    )


# Pull text and usage out of a full reply; anything unexpected means the provider is unusable.
def parse_completion(response: httpx.Response) -> tuple[str, Usage]:
    try:
        data = response.json()
        return data["choices"][0]["message"]["content"] or "", usage_from(data)
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise unavailable() from error


# Vectors in the order of the texts; a reply with another shape, count or size is never stored.
def parse_embeddings(response: httpx.Response, count: int, dim: int) -> tuple[list, int]:
    try:
        data = response.json()
        items = sorted(data["data"], key=lambda item: item["index"])
        vectors = [item["embedding"] for item in items]
        fits = [item["index"] for item in items] == list(range(count))
        if not fits or any(len(vector) != dim for vector in vectors):
            logger.error("embedding reply does not fit", extra={"wanted": count, "dim": dim})
            raise unavailable()
        return vectors, usage_from(data).tokens_in
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise unavailable() from error


# Read one "data: {...}" line of a stream: (token or None, usage or None).
def parse_stream_line(line: str) -> tuple[str | None, Usage | None]:
    data = line.removeprefix("data:").strip()
    if not line.startswith("data:") or data in ("", "[DONE]"):
        return None, None
    try:
        chunk = json.loads(data)
        choices = chunk.get("choices") or []
        token = choices[0].get("delta", {}).get("content") if choices else None
        return token, usage_from(chunk) if chunk.get("usage") else None
    except (ValueError, AttributeError, IndexError, TypeError) as error:
        raise unavailable() from error


# Talks to {base_url}/chat/completions and /embeddings with a bearer key, a timeout and one retry.
class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(self, base_url: str, api_key: str, timeout_seconds: float) -> None:
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._embed_url = base_url.rstrip("/") + "/embeddings"
        headers = {"Authorization": f"Bearer {api_key}"}
        self._client = httpx.AsyncClient(timeout=timeout_seconds, headers=headers)

    # The JSON body of one request.
    def _payload(
        self, messages: list[ChatMessage], model: str, max_tokens: int, stream: bool
    ) -> dict:
        payload = {
            "model": model,
            "messages": [message.model_dump() for message in messages],
            "max_tokens": max_tokens,
            "temperature": TEMPERATURE,
        }
        if stream:
            payload.update(stream=True, stream_options={"include_usage": True})
        return payload

    # Decide from the HTTP status: fine, try again, or give up now (status code only is logged).
    def _check_status(self, status: int) -> None:
        if status in RETRY_STATUS or status >= 500:
            raise RetryableStatusError(status)
        if status >= 400:
            logger.error("model provider rejected the request", extra={"status": status})
            raise unavailable()

    async def complete(
        self, messages: list[ChatMessage], model: str, max_tokens: int
    ) -> tuple[str, Usage]:
        payload = self._payload(messages, model, max_tokens, stream=False)
        for _ in range(RETRIES + 1):
            try:
                response = await self._client.post(self._url, json=payload)
                self._check_status(response.status_code)
                return parse_completion(response)
            except (*RETRYABLE_ERRORS, RetryableStatusError):
                logger.warning("model call failed, may retry", extra={"provider": self.name})
        raise unavailable()

    # One streaming attempt; `sent` gets an item once a token went out (no retry after that).
    async def _stream_once(self, payload: dict, sent: list) -> AsyncIterator[str | Usage]:
        usage = None
        async with self._client.stream("POST", self._url, json=payload) as response:
            self._check_status(response.status_code)
            async for line in response.aiter_lines():
                token, found = parse_stream_line(line)
                usage = found or usage
                if token:
                    sent.append(token)
                    yield token
        if usage:
            yield usage

    # Stream tokens, then usage. A failure before the first token is retried once.
    async def stream(
        self, messages: list[ChatMessage], model: str, max_tokens: int
    ) -> AsyncIterator[str | Usage]:
        payload = self._payload(messages, model, max_tokens, stream=True)
        for _ in range(RETRIES + 1):
            sent: list = []
            try:
                async for piece in self._stream_once(payload, sent):
                    yield piece
                return
            except (*RETRYABLE_ERRORS, RetryableStatusError):
                if sent:
                    raise unavailable() from None
                logger.warning("model stream failed, may retry", extra={"provider": self.name})
        raise unavailable()

    # One batch of texts to vectors, with one retry.
    async def embed(self, texts: list[str], model: str, dim: int) -> tuple[list, int]:
        timeout = EMBED_QUERY_TIMEOUT_SECONDS if len(texts) == 1 else EMBED_BATCH_TIMEOUT_SECONDS
        payload = {"model": model, "input": texts}
        if model.startswith(SHORTENABLE):
            payload["dimensions"] = dim
        for _ in range(RETRIES + 1):
            try:
                response = await self._client.post(self._embed_url, json=payload, timeout=timeout)
                self._check_status(response.status_code)
                return parse_embeddings(response, len(texts), dim)
            except (*RETRYABLE_ERRORS, RetryableStatusError):
                logger.warning("embedding call failed, may retry", extra={"provider": self.name})
        raise unavailable()

    async def rerank(self, query: str, passages: list[str]) -> list[float]:
        message = "openai_compat has no rerank API: set RERANK_PROVIDER to cloudflare or jina."
        raise ValueError(message)
