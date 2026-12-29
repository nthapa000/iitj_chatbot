"""POST /internal/retention: the daily clean-up the scheduler asks for (PR 8.3.1)."""

from test_schedule_route import SECRET, client  # noqa: F401


async def test_only_the_scheduler_may_clean_up(client) -> None:  # noqa: F811
    assert (await client.post("/internal/retention")).status_code == 401


async def test_the_clean_up_says_what_it_removed(client) -> None:  # noqa: F811
    headers = {"Authorization": f"Bearer {SECRET}"}

    response = await client.post("/internal/retention", headers=headers)

    assert response.status_code == 200
    assert set(response.json()) == {
        "citations", "messages", "conversations", "feedback", "audit_log"
    }  # fmt: skip
