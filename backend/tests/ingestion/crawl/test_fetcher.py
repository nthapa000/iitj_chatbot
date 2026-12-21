"""Tests for the polite fetcher: allow-list, robots.txt, rate limit, backoff and size limits."""

import httpx
import pytest
import respx

from ingestion.crawler.fetcher import FetchFailedError, FetchRefusedError, PoliteFetcher

PAGE = "https://iitj.ac.in/academics/en/regulations"
ROBOTS = "https://iitj.ac.in/robots.txt"
HTML = {"content-type": "text/html; charset=utf-8"}
ERROR_PAGE = "<html><body>Error... page not found</body></html>"


# Build a fetcher whose sleeps are recorded and whose clock never moves.
def make_fetcher(client: httpx.AsyncClient, sleeps: list[float], **overrides) -> PoliteFetcher:
    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    options = {
        "user_agent": "AskIITJ-bot",
        "min_interval_seconds": 1.0,
        "max_bytes": 1000,
        "sleep": fake_sleep,
        "clock": lambda: 0.0,
    }
    options.update(overrides)
    return PoliteFetcher(client, **options)


@pytest.fixture
async def client():
    async with httpx.AsyncClient() as http_client:
        yield http_client


@respx.mock
async def test_page_is_fetched_with_our_user_agent(client):
    respx.get(ROBOTS).respond(404)
    route = respx.get(PAGE).respond(200, headers=HTML, content=b"<html>hello</html>")
    result = await make_fetcher(client, []).fetch(PAGE)
    assert result.status == 200
    assert result.body == b"<html>hello</html>"
    assert route.calls.last.request.headers["user-agent"] == "AskIITJ-bot"


@respx.mock
async def test_url_outside_the_allow_list_is_refused_without_any_request(client):
    with pytest.raises(FetchRefusedError, match="allow-list"):
        await make_fetcher(client, []).fetch("https://example.com/page")
    assert respx.calls.call_count == 0


@respx.mock
async def test_robots_disallow_refuses_the_url(client):
    respx.get(ROBOTS).respond(
        200, headers={"content-type": "text/plain"}, content=b"User-agent: *\nDisallow: /academics/"
    )
    page = respx.get(PAGE).respond(200, headers=HTML, content=b"x")
    with pytest.raises(FetchRefusedError, match="robots"):
        await make_fetcher(client, []).fetch(PAGE)
    assert not page.called


@respx.mock
async def test_html_error_page_at_robots_txt_means_no_rules(client):
    # iitj.ac.in answers /robots.txt with a styled HTML error page and status 200.
    respx.get(ROBOTS).respond(200, headers=HTML, content=ERROR_PAGE.encode())
    respx.get(PAGE).respond(200, headers=HTML, content=b"ok")
    result = await make_fetcher(client, []).fetch(PAGE)
    assert result.status == 200


@respx.mock
async def test_robots_txt_is_fetched_once_per_host(client):
    robots = respx.get(ROBOTS).respond(404)
    respx.get(PAGE).respond(200, headers=HTML, content=b"a")
    respx.get("https://iitj.ac.in/students/en/home").respond(200, headers=HTML, content=b"b")
    fetcher = make_fetcher(client, [])
    await fetcher.fetch(PAGE)
    await fetcher.fetch("https://iitj.ac.in/students/en/home")
    assert robots.call_count == 1


@respx.mock
async def test_second_request_to_the_same_host_waits_one_second(client):
    respx.get(ROBOTS).respond(404)
    respx.get(PAGE).respond(200, headers=HTML, content=b"a")
    sleeps: list[float] = []
    fetcher = make_fetcher(client, sleeps)
    await fetcher.fetch(PAGE)
    await fetcher.fetch(PAGE)
    assert sleeps and all(seconds == pytest.approx(1.0) for seconds in sleeps)


@respx.mock
async def test_429_is_retried_after_waiting_then_succeeds(client):
    respx.get(ROBOTS).respond(404)
    respx.get(PAGE).mock(
        side_effect=[
            httpx.Response(429, headers={"retry-after": "7"}),
            httpx.Response(200, headers=HTML, content=b"ok"),
        ]
    )
    sleeps: list[float] = []
    result = await make_fetcher(client, sleeps).fetch(PAGE)
    assert result.status == 200
    assert 7.0 in sleeps


@respx.mock
async def test_persistent_5xx_fails_after_the_retry_limit(client):
    respx.get(ROBOTS).respond(404)
    page = respx.get(PAGE).respond(503)
    with pytest.raises(FetchFailedError):
        await make_fetcher(client, []).fetch(PAGE)
    assert page.call_count == 4  # first try plus three retries


@respx.mock
async def test_oversize_file_is_refused_from_content_length(client):
    respx.get(ROBOTS).respond(404)
    respx.get(PAGE).respond(200, headers={**HTML, "content-length": "5000"}, content=b"x" * 5000)
    with pytest.raises(FetchRefusedError, match="too large"):
        await make_fetcher(client, []).fetch(PAGE)


@respx.mock
async def test_oversize_body_without_content_length_is_refused(client):
    respx.get(ROBOTS).respond(404)

    async def chunks():
        for _ in range(5):
            yield b"x" * 400

    respx.get(PAGE).mock(return_value=httpx.Response(200, headers=HTML, content=chunks()))
    with pytest.raises(FetchRefusedError, match="too large"):
        await make_fetcher(client, []).fetch(PAGE)


@respx.mock
async def test_unsupported_content_type_is_refused(client):
    respx.get(ROBOTS).respond(404)
    respx.get(PAGE).respond(200, headers={"content-type": "image/png"}, content=b"png")
    with pytest.raises(FetchRefusedError, match="content type"):
        await make_fetcher(client, []).fetch(PAGE)


@respx.mock
async def test_conditional_headers_are_sent_and_304_returns_no_body(client):
    respx.get(ROBOTS).respond(404)
    route = respx.get(PAGE).respond(304)
    result = await make_fetcher(client, []).fetch(
        PAGE, etag='"abc"', last_modified="Wed, 01 Jan 2025 00:00:00 GMT"
    )
    assert result.status == 304
    assert result.body == b""
    sent = route.calls.last.request.headers
    assert sent["if-none-match"] == '"abc"'
    assert sent["if-modified-since"] == "Wed, 01 Jan 2025 00:00:00 GMT"


@respx.mock
async def test_network_error_is_retried_then_succeeds(client):
    respx.get(ROBOTS).respond(404)
    respx.get(PAGE).mock(
        side_effect=[httpx.ConnectError("getaddrinfo failed"), httpx.Response(200, headers=HTML)]
    )
    sleeps: list[float] = []
    result = await make_fetcher(client, sleeps).fetch(PAGE)
    assert result.status == 200
    assert 2.0 in sleeps


@respx.mock
async def test_persistent_network_error_fails_the_url_not_the_crawl(client):
    respx.get(ROBOTS).respond(404)
    page = respx.get(PAGE).mock(side_effect=httpx.ConnectError("getaddrinfo failed"))
    with pytest.raises(FetchFailedError, match="getaddrinfo"):
        await make_fetcher(client, []).fetch(PAGE)
    assert page.call_count == 4  # first try plus three retries


@respx.mock
async def test_404_is_returned_not_raised(client):
    respx.get(ROBOTS).respond(404)
    respx.get(PAGE).respond(404, headers=HTML, content=b"gone")
    result = await make_fetcher(client, []).fetch(PAGE)
    assert result.status == 404
