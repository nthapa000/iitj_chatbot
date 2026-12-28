"""Tests for the hosted MinerU API client: upload, poll, download, and every way it can fail."""

import io
import json
import zipfile

import httpx
import pytest
import respx

from ingestion.parser.mineru_api import MineruApi, OcrUnavailableError

BASE = "https://mineru.net/api/v4"
UPLOAD_URL = "https://upload.example/api-upload/one?signature=x"
ZIP_URL = "https://cdn.example/pdf/one.zip"
CONTENT = [{"type": "text", "text": "Notice", "page_idx": 0, "bbox": [0, 0, 9, 9]}]


def result_zip(name: str = "abc_content_list.json", data: str | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("full.md", "# Notice")
        archive.writestr(name, json.dumps(CONTENT) if data is None else data)
    return buffer.getvalue()


# The answer of the poll endpoint for one file in the given state.
def polled(state: str, **fields) -> httpx.Response:
    item = {"file_name": "a.pdf", "state": state, "err_msg": "", **fields}
    return httpx.Response(200, json={"code": 0, "msg": "ok", "data": {"extract_result": [item]}})


# A healthy API: one test replaces the step it wants to break.
@pytest.fixture
def api_routes():
    with respx.mock(assert_all_called=False) as routes:
        created = {"code": 0, "data": {"batch_id": "b1", "file_urls": [UPLOAD_URL]}}
        routes.post(f"{BASE}/file-urls/batch", name="create").respond(200, json=created)
        routes.put(UPLOAD_URL, name="upload").respond(200)
        routes.get(f"{BASE}/extract-results/batch/b1", name="poll").mock(
            side_effect=[polled("running"), polled("done", full_zip_url=ZIP_URL)]
        )
        routes.get(ZIP_URL, name="download").respond(200, content=result_zip())
        yield routes


def api(**changes) -> MineruApi:
    return MineruApi(token="secret-token", poll_seconds=0, **changes)


# What the caller does with a new file.
async def read(client: MineruApi, is_scan: bool = False) -> bytes:
    return await client.fetch(await client.send(b"%PDF bytes", "pdf", is_scan))


async def test_a_file_is_uploaded_polled_and_its_content_list_returned(api_routes):
    data = await read(api(), is_scan=True)
    assert json.loads(data) == CONTENT
    sent = json.loads(api_routes["create"].calls.last.request.content)
    assert sent["files"][0]["is_ocr"] is True
    assert sent["files"][0]["name"].endswith(".pdf")
    assert api_routes["upload"].calls.last.request.content == b"%PDF bytes"


async def test_the_token_goes_only_to_the_api_itself(api_routes):
    await read(api())
    assert api_routes["create"].calls.last.request.headers["authorization"] == "Bearer secret-token"
    assert "authorization" not in api_routes["upload"].calls.last.request.headers
    assert "authorization" not in api_routes["download"].calls.last.request.headers


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        ("A0211", "ocr_token_rejected"),
        ("A0202", "ocr_token_rejected"),
        (-60018, "ocr_over_quota"),
        (-60007, "ocr_api_down"),
        (-60006, "ocr_file_refused"),
    ],
)
async def test_error_codes_in_the_body_become_a_reason(api_routes, code, reason):
    api_routes["create"].respond(200, json={"code": code, "msg": "no"})
    with pytest.raises(OcrUnavailableError) as error:
        await read(api())
    assert error.value.reason == reason


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (httpx.Response(401), "ocr_token_rejected"),
        (httpx.Response(429), "ocr_over_quota"),
        (httpx.Response(503), "ocr_api_down"),
        (httpx.Response(200, text="<html>maintenance</html>"), "ocr_api_down"),
        (httpx.Response(200, json=["unexpected"]), "ocr_api_down"),
        (httpx.ConnectTimeout("slow"), "ocr_api_down"),
    ],
)
async def test_a_broken_api_becomes_a_reason(api_routes, answer, reason):
    api_routes["create"].mock(side_effect=[answer])
    with pytest.raises(OcrUnavailableError) as error:
        await read(api())
    assert error.value.reason == reason


async def test_a_file_the_api_cannot_read_is_reported(api_routes):
    api_routes["poll"].mock(side_effect=[polled("failed", err_msg="bad file")])
    with pytest.raises(OcrUnavailableError) as error:
        await read(api())
    assert error.value.reason == "ocr_failed"


async def test_waiting_stops_at_the_time_limit(api_routes):
    api_routes["poll"].mock(side_effect=lambda _: polled("pending"))
    with pytest.raises(OcrUnavailableError) as error:
        await read(api(limit_seconds=0.05))
    assert error.value.reason == "ocr_api_down"


@pytest.mark.parametrize(
    "archive",
    [b"not a zip", result_zip(name="other.json"), result_zip(data='{"cut'), result_zip(data="{}")],
)
async def test_a_damaged_result_is_not_stored(api_routes, archive):
    api_routes["download"].respond(200, content=archive)
    with pytest.raises(OcrUnavailableError) as error:
        await read(api())
    assert error.value.reason == "ocr_failed"


async def test_a_result_link_without_https_is_refused(api_routes):
    api_routes["poll"].mock(side_effect=[polled("done", full_zip_url="http://10.0.0.1/x.zip")])
    with pytest.raises(OcrUnavailableError):
        await read(api())


@pytest.mark.parametrize("step", ["poll", "download"])
@pytest.mark.parametrize(
    "outage", [httpx.ConnectTimeout("slow"), httpx.Response(429), httpx.Response(503)]
)
async def test_a_short_outage_while_waiting_does_not_lose_the_paid_result(api_routes, step, outage):
    healthy = {
        "poll": polled("done", full_zip_url=ZIP_URL),
        "download": httpx.Response(200, content=result_zip()),
    }
    api_routes[step].mock(side_effect=[outage, healthy[step]])
    assert json.loads(await read(api())) == CONTENT
    assert api_routes["create"].call_count == 1


@pytest.mark.parametrize("step", ["create", "upload"])
async def test_a_file_is_never_sent_twice(api_routes, step):
    api_routes[step].mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(OcrUnavailableError):
        await read(api())
    assert api_routes[step].call_count == 1


async def test_a_rejected_token_while_polling_stops_at_once(api_routes):
    api_routes["poll"].mock(side_effect=[httpx.Response(401)])
    with pytest.raises(OcrUnavailableError) as error:
        await read(api())
    assert error.value.reason == "ocr_token_rejected"


# A valid zip whose packed bytes are broken raises zlib.error, not BadZipFile.
def damaged_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("abc_content_list.json", json.dumps(CONTENT * 50))
    data = bytearray(buffer.getvalue())
    data[60:75] = b"\xff" * 15
    return bytes(data)


# The same archive, but marked as encrypted in the list of its files.
def locked_zip() -> bytes:
    data = bytearray(result_zip())
    for at in range(len(data)):
        if data[at : at + 4] == b"PK\x01\x02":
            data[at + 8] |= 1
    return bytes(data)


@pytest.mark.parametrize("archive", [damaged_zip(), locked_zip()])
async def test_a_result_we_cannot_use_never_escapes_as_a_crash(api_routes, archive):
    api_routes["download"].respond(200, content=archive)
    with pytest.raises(OcrUnavailableError) as error:
        await read(api())
    assert error.value.reason == "ocr_failed"


async def test_an_unexpected_answer_is_an_unavailable_api_not_a_crash(api_routes):
    api_routes["poll"].mock(side_effect=[polled("done", full_zip_url=None)])
    with pytest.raises(OcrUnavailableError):
        await read(api())


# The API answers 200 with its own code in the body, also when it is only busy.
@pytest.mark.parametrize(
    "outage",
    [
        httpx.Response(200, json={"code": -10001, "msg": "service busy"}),
        httpx.Response(200, text="<html>maintenance</html>"),
        httpx.Response(200, json={"code": 0, "data": {"extract_result": []}}),
    ],
)
async def test_an_outage_told_in_the_body_does_not_lose_the_result(api_routes, outage):
    api_routes["poll"].mock(side_effect=[outage, polled("done", full_zip_url=ZIP_URL)])
    assert json.loads(await read(api())) == CONTENT


async def test_a_zip_that_lies_about_its_size_is_not_unpacked_in_full(api_routes, monkeypatch):
    monkeypatch.setattr("ingestion.parser.mineru_api.MAX_CONTENT_BYTES", 40)
    api_routes["download"].respond(200, content=result_zip())
    with pytest.raises(OcrUnavailableError) as error:
        await read(api())
    assert error.value.reason == "ocr_failed"
