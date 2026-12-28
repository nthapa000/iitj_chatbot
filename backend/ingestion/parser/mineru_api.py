"""Client of the hosted MinerU API: the only code that sends a file to it (ADR 0004).

Only public documents go there. Every failure becomes a reason, and the caller falls back.
"""

import asyncio
import io
import json
import zipfile
import zlib
from collections.abc import Awaitable, Callable
from datetime import date

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.shared.public import today

API_URL = "https://mineru.net/api/v4"
MODEL = "vlm"  # the model of the first API test (D-037)
REQUEST_TIMEOUT_SECONDS = 60.0  # uploads and downloads of up to 50 MB
POLL_SECONDS = 5.0
LIMIT_SECONDS = 900.0  # the worker stops a job after 1,800 s, so give up well before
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

# Count the pages only when they still fit; one statement, so two workers cannot both take the last.
TAKE_PAGES = """
    insert into ocr_usage (day, pages) values (:day, :pages)
    on conflict (day) do update set pages = ocr_usage.pages + excluded.pages
    where ocr_usage.pages + excluded.pages <= :budget
    returning pages
"""


class OcrUnavailableError(Exception):
    """The API gave no usable result; `reason` says why, for the parse status."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# Take pages from today's budget; False when they do not fit any more.
async def take_pages(engine: AsyncEngine, pages: int, budget: int, day: date | None = None) -> bool:
    if pages > budget:
        return False
    values = {"day": day or today(), "pages": pages, "budget": budget}
    async with engine.begin() as connection:
        return (await connection.execute(text(TAKE_PAGES), values)).one_or_none() is not None


class MineruApi:
    """Sends one stored file to the API and returns the `content_list.json` it produced."""

    def __init__(
        self, token: str, poll_seconds: float = POLL_SECONDS, limit_seconds: float = LIMIT_SECONDS
    ) -> None:
        self._headers = {"Authorization": f"Bearer {token}"}
        self._poll_seconds = poll_seconds
        self._limit_seconds = limit_seconds

    # Upload the bytes, wait for the result and return it; any failure is an OcrUnavailableError.
    async def read(self, data: bytes, extension: str, is_scan: bool) -> bytes:
        try:
            async with (
                asyncio.timeout(self._limit_seconds),
                httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client,
            ):
                batch_id = await self._upload(client, data, extension, is_scan)
                url = await self._keep_trying(lambda: self._result_url(client, batch_id))
                archive = await self._keep_trying(lambda: self._download(client, url))
            return _content_list(archive)
        except OcrUnavailableError:
            raise
        # Whatever else goes wrong is an API that is down or changed: the file must not be lost.
        except Exception as error:
            raise OcrUnavailableError(API_DOWN) from error

    # Repeat a step that only reads through short outages, until the time limit of `read`. Sending
    # is never repeated: the pages would be counted twice.
    async def _keep_trying[Result](self, step: Callable[[], Awaitable[Result]]) -> Result:
        while True:
            try:
                return await step()
            except httpx.HTTPError as error:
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
            if _is_busy(answer):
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


# Too many requests, or an error on their side: worth another try.
def _is_busy(answer: httpx.Response) -> bool:
    return answer.status_code == httpx.codes.TOO_MANY_REQUESTS or answer.is_server_error


def _is_short_outage(error: httpx.HTTPError) -> bool:
    if isinstance(error, httpx.HTTPStatusError):
        return _is_busy(error.response)
    return isinstance(error, httpx.TransportError)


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
    if not url.startswith("https://"):
        raise OcrUnavailableError(API_DOWN)
    return url


# Take the content list out of the archive, only when it is complete JSON with a list of blocks.
def _content_list(archive: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as result:
            entry = next(e for e in result.infolist() if e.filename.endswith(RESULT_SUFFIX))
            data = result.read(entry) if entry.file_size <= MAX_CONTENT_BYTES else b""
        blocks = json.loads(data)
    except (zipfile.BadZipFile, zlib.error, StopIteration, ValueError) as error:
        raise OcrUnavailableError(FAILED) from error
    # It is stored once and never changed, so only blocks that the importer can read are kept.
    if not isinstance(blocks, list) or not all(_is_block(block) for block in blocks):
        raise OcrUnavailableError(FAILED)
    return data


def _is_block(block: object) -> bool:
    return isinstance(block, dict) and "type" in block and isinstance(block.get("page_idx"), int)
