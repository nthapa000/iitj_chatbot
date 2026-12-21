"""Tests for POST /internal/schedules/{plan}: protected, and it only queues crawl jobs."""

import httpx
import pytest
from sqlalchemy import text

from app.corpus.public import SourceEntry, upsert_sources
from app.main import create_app
from app.shared.public import get_session

SECRET = "test-schedule-secret"
SOURCE = SourceEntry(
    source_id="news",
    base_url="https://iitj.ac.in/office-of-academics/en/",
    office="academics",
    crawl_plan="notices",
    seeds=["view-all-announcements"],
    authority_default=2,
)


@pytest.fixture
async def client(engine, monkeypatch):
    monkeypatch.setenv("SCHEDULE_SECRET", SECRET)
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources cascade"))
    await upsert_sources(engine, [SOURCE])
    app = create_app()

    # Give the route a session on the test database instead of the app's own engine.
    async def test_session():
        from sqlalchemy.ext.asyncio import AsyncSession

        async with AsyncSession(engine) as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as http_client:
        yield http_client


async def count_jobs(engine) -> int:
    async with engine.connect() as connection:
        return (await connection.execute(text("select count(*) from jobs"))).scalar_one()


async def test_right_secret_queues_the_plan_and_says_how_many(client, engine):
    response = await client.post(
        "/internal/schedules/notices", headers={"Authorization": f"Bearer {SECRET}"}
    )
    assert response.status_code == 202
    assert response.json() == {"plan": "notices", "enqueued": 1}
    assert await count_jobs(engine) == 1


async def test_missing_or_wrong_secret_is_401_with_the_error_envelope_and_queues_nothing(
    client, engine
):
    for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": SECRET}):
        response = await client.post("/internal/schedules/notices", headers=headers)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    assert await count_jobs(engine) == 0


async def test_non_ascii_authorization_header_is_401_not_a_server_error(client, engine):
    # A caller can send any bytes; the check must answer 401 with the envelope, never crash.
    response = await client.post(
        "/internal/schedules/notices", headers={"Authorization": "Bearer é".encode()}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    assert await count_jobs(engine) == 0


async def test_unknown_plan_is_a_validation_error(client):
    response = await client.post(
        "/internal/schedules/weekly", headers={"Authorization": f"Bearer {SECRET}"}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
