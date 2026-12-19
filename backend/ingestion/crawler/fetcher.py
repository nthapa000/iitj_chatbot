"""Polite fetcher: allow-list, robots.txt, one request per second per host, backoff, size limits."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.corpus.public import check_allowed_url
from ingestion.crawler.robots import parse_robots

ALLOWED_CONTENT_TYPES = (
    "text/html",
    "text/xml",
    "application/xml",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)
RETRY_STATUSES = (429, 500, 502, 503, 504)
MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 2.0
REQUEST_TIMEOUT_SECONDS = 20.0


class FetchRefusedError(Exception):
    """The URL must not be fetched (allow-list, robots.txt, size or content type)."""


class FetchFailedError(Exception):
    """The site kept answering with errors after every retry."""


@dataclass
class FetchResult:
    """What one fetch returned; `body` is empty for a 304."""

    url: str
    status: int
    body: bytes
    content_type: str
    etag: str | None
    last_modified: str | None


class PoliteFetcher:
    """Fetches allow-listed URLs politely; one instance per crawl run."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        user_agent: str,
        min_interval_seconds: float,
        max_bytes: int,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._user_agent = user_agent
        self._min_interval = min_interval_seconds
        self._max_bytes = max_bytes
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}

    # Fetch one URL after the allow-list and robots.txt checks; 304 and 404 are returned.
    async def fetch(
        self, url: str, *, etag: str | None = None, last_modified: str | None = None
    ) -> FetchResult:
        try:
            check_allowed_url(url)
        except ValueError as error:
            raise FetchRefusedError(f"not on the allow-list: {error}") from error
        rules = await self._rules_for(urlparse(url).netloc)
        if rules is not None and not rules.can_fetch(self._user_agent, url):
            raise FetchRefusedError(f"robots.txt disallows {url}")
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        return await self._get(url, headers, enforce_limits=True)

    # Load (once per host) and return the robots rules; None means everything is allowed.
    async def _rules_for(self, host: str) -> RobotFileParser | None:
        if host not in self._robots:
            result = await self._get(f"https://{host}/robots.txt", {}, enforce_limits=False)
            ok = result.status == 200
            text = result.body.decode("utf-8", errors="replace")
            self._robots[host] = parse_robots(result.content_type, text) if ok else None
        return self._robots[host]

    # GET with the per-host rate limit and backoff on 429 and 5xx.
    async def _get(self, url: str, headers: dict[str, str], *, enforce_limits: bool) -> FetchResult:
        headers = {**headers, "User-Agent": self._user_agent}
        problem = ""
        for attempt in range(MAX_RETRIES + 1):
            await self._wait_for_turn(urlparse(url).netloc)
            retry_after = ""
            try:
                response, body = await self._download(url, headers, enforce_limits)
            except httpx.TransportError as error:
                problem = f"{type(error).__name__}: {error}"
            else:
                if response.status_code not in RETRY_STATUSES:
                    return _to_result(url, response, body)
                problem = f"answered {response.status_code}"
                retry_after = response.headers.get("retry-after", "")
            if attempt < MAX_RETRIES:
                await self._sleep(_retry_delay(retry_after, attempt))
        raise FetchFailedError(f"{url} failed after {MAX_RETRIES} retries ({problem})")

    # Sleep until at least one interval has passed since the last request to this host.
    async def _wait_for_turn(self, host: str) -> None:
        last = self._last_request_at.get(host)
        if last is not None:
            wait = self._min_interval - (self._clock() - last)
            if wait > 0:
                await self._sleep(wait)
        self._last_request_at[host] = self._clock()

    # Stream the response so an oversize body is cut off, and check its content type.
    async def _download(
        self, url: str, headers: dict[str, str], enforce_limits: bool
    ) -> tuple[httpx.Response, bytes]:
        async with self._client.stream(
            "GET", url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            if response.status_code in RETRY_STATUSES or not enforce_limits:
                return response, await response.aread()
            self._check_headers(url, response)
            body = b""
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > self._max_bytes:
                    raise FetchRefusedError(f"{url} is too large (over {self._max_bytes} bytes)")
            return response, body

    # Refuse early on a declared size over the limit or an unsupported content type.
    def _check_headers(self, url: str, response: httpx.Response) -> None:
        declared = int(response.headers.get("content-length", 0) or 0)
        if declared > self._max_bytes:
            raise FetchRefusedError(f"{url} is too large ({declared} bytes)")
        kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if response.status_code == 200 and kind not in ALLOWED_CONTENT_TYPES:
            raise FetchRefusedError(f"{url} has an unsupported content type: {kind or 'none'}")


# Seconds to wait before a retry: the Retry-After value if given, else exponential backoff.
def _retry_delay(retry_after: str, attempt: int) -> float:
    if retry_after.isdigit():
        return float(retry_after)
    return BACKOFF_BASE_SECONDS * 2**attempt


# Turn a finished httpx response into our small result object.
def _to_result(url: str, response: httpx.Response, body: bytes) -> FetchResult:
    return FetchResult(
        url=url,
        status=response.status_code,
        body=body,
        content_type=response.headers.get("content-type", ""),
        etag=response.headers.get("etag"),
        last_modified=response.headers.get("last-modified"),
    )
