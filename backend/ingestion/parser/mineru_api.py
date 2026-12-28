"""Client of the hosted MinerU API: the only code that sends a file to it (ADR 0004).

Only public documents go there. Every failure becomes a reason, and the caller falls back.
"""

import asyncio
import io
import json
import zipfile
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx

API_URL = "https://mineru.net/api/v4"
MODEL = "vlm"  # the model of the first API test (D-037)
REQUEST_TIMEOUT_SECONDS = 60.0  # uploads and downloads of up to 50 MB
POLL_SECONDS = 5.0
# The worker stops a job after 1,800 s, so sending and waiting together stay well below that.
SEND_LIMIT_SECONDS = 300.0
LIMIT_SECONDS = 900.0
MAX_ZIP_BYTES = 300_000_000
MAX_CONTENT_BYTES = 50_000_000
RESULT_SUFFIX = "content_list.json"

# The API answers 200 with its own code in the body; every other code means it is down.
TOKEN_REJECTED, OVER_QUOTA, API_DOWN = "ocr_token_rejected", "ocr_over_quota", "ocr_api_down"
FAILED, FILE_REFUSED = "ocr_failed", "ocr_file_refused"
REASON_OF_CODE = {
    "A0202": TOKEN_REJECTED,
    "A0211": TOKEN_REJECTED,
    "-60018": OVER_QUOTA,
    "-60002": FILE_REFUSED,
    "-60004": FILE_REFUSED,
    "-60005": FILE_REFUSED,
    "-60006": FILE_REFUSED,
}
REASON_OF_STATUS = {401: TOKEN_REJECTED, 403: TOKEN_REJECTED, 429: OVER_QUOTA}


class OcrUnavailableError(Exception):
    """The API gave no usable result; `reason` says why, for the parse status."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class MineruApi:
    """Sends a stored file to the API and fetches the `content_list.json` it produced."""

    def __init__(
        self, token: str, poll_seconds: float = POLL_SECONDS, limit_seconds: float = LIMIT_SECONDS
    ) -> None:
        self._headers = {"Authorization": f"Bearer {token}"}
        self._poll_seconds = poll_seconds
        self._limit_seconds = limit_seconds

    # Upload the bytes and return the id of the request. Never repeated: pages would count twice.
    async def send(self, data: bytes, extension: str, is_scan: bool) -> str:
        async with self._session(SEND_LIMIT_SECONDS) as client:
            return await self._upload(client, data, extension, is_scan)

    # Wait for the result of a request and return it. This only reads, so it can be done again.
    async def fetch(self, batch_id: str) -> bytes:
        async with self._session(self._limit_seconds) as client:
            url = await self._keep_trying(lambda: self._result_url(client, batch_id))
            archive = await self._keep_trying(lambda: self._download(client, url))
        return _content_list(archive)

    # An HTTP client with a time limit; whatever goes wrong inside becomes an OcrUnavailableError.
    @asynccontextmanager
    async def _session(self, limit_seconds: float) -> AsyncIterator[httpx.AsyncClient]:
        try:
            async with (
                asyncio.timeout(limit_seconds),
                httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client,
            ):
                yield client
        except OcrUnavailableError:
            raise
        # Whatever else goes wrong is an API that is down or changed: the file must not be lost.
        except Exception as error:
            raise OcrUnavailableError(API_DOWN) from error

    # Repeat a step that only reads through short outages, until the time limit of the session.
    async def _keep_trying[Result](self, step: Callable[[], Awaitable[Result]]) -> Result:
        while True:
            try:
                return await step()
            except Exception as error:
                if not _is_short_outage(error):
                    raise
            await asyncio.sleep(self._poll_seconds)

    # Ask for an upload address and put the file there; the API starts reading by itself.
    async def _upload(
        self, client: httpx.AsyncClient, data: bytes, extension: str, is_scan: bool
    ) -> str:
        body = {
            "model_version": MODEL,
            "enable_table": True,
            "files": [{"name": f"document.{extension}", "is_ocr": is_scan}],
        }
        answer = await client.post(f"{API_URL}/file-urls/batch", json=body, headers=self._headers)
        created = _data_of(answer)
        upload = await client.put(_https(created["file_urls"][0]), content=data)
        upload.raise_for_status()
        return created["batch_id"]

    # Poll until the file is done and return the address of its result.
    async def _result_url(self, client: httpx.AsyncClient, batch_id: str) -> str:
        url = f"{API_URL}/extract-results/batch/{batch_id}"
        while True:
            answer = await client.get(url, headers=self._headers)
            if REASON_OF_STATUS.get(answer.status_code) != TOKEN_REJECTED:
                answer.raise_for_status()
            item = _data_of(answer)["extract_result"][0]
            if item["state"] == "done":
                return _https(item["full_zip_url"])
            if item["state"] == "failed":
                raise OcrUnavailableError(FAILED)
            await asyncio.sleep(self._poll_seconds)

    # Download the result archive, and stop when it is bigger than any real one.
    async def _download(self, client: httpx.AsyncClient, url: str) -> bytes:
        chunks, size = [], 0
        async with client.stream("GET", url) as answer:
            answer.raise_for_status()
            async for chunk in answer.aiter_bytes():
                size += len(chunk)
                if size > MAX_ZIP_BYTES:
                    raise OcrUnavailableError(FAILED)
                chunks.append(chunk)
        return b"".join(chunks)


# Too many requests, an error on their side, a lost connection or a broken answer: try again.
def _is_short_outage(error: Exception) -> bool:
    if isinstance(error, OcrUnavailableError):
        return error.reason == API_DOWN
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        return status == httpx.codes.TOO_MANY_REQUESTS or error.response.is_server_error
    return isinstance(error, httpx.TransportError | ValueError | LookupError | TypeError)


# The `data` part of an API answer, or the reason why there is none.
def _data_of(answer: httpx.Response) -> dict:
    if answer.status_code != httpx.codes.OK:
        raise OcrUnavailableError(REASON_OF_STATUS.get(answer.status_code, API_DOWN))
    body = answer.json()
    if body["code"] != 0:
        raise OcrUnavailableError(REASON_OF_CODE.get(str(body["code"]), API_DOWN))
    return body["data"]


# Addresses come from the API's answer: only encrypted ones are followed.
def _https(url: str) -> str:
    if not str(url).startswith("https://"):
        raise OcrUnavailableError(FAILED)
    return url


# Take the content list out of the archive, only when it is complete JSON with a list.
def _content_list(archive: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as result:
            entry = next(e for e in result.infolist() if e.filename.endswith(RESULT_SUFFIX))
            # The size a zip claims can be wrong, so never unpack more than the limit.
            with result.open(entry) as packed:
                data = packed.read(MAX_CONTENT_BYTES + 1)
        is_list = len(data) <= MAX_CONTENT_BYTES and isinstance(json.loads(data), list)
    # The archive comes from outside, so it can be broken in any way.
    except Exception as error:
        raise OcrUnavailableError(FAILED) from error
    if not is_list:
        raise OcrUnavailableError(FAILED)
    return data
