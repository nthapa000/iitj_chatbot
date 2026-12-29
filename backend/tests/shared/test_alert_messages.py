"""An alert is logged, sent to the owner's webhook and not repeated for an hour (PR 8.2.1)."""

import logging

import httpx

from app.shared import alerts
from app.shared.alerts import Alert, tell

FIRING = [Alert("dead_jobs", "2 jobs died", "R5")]


# Stands in for the webhook: it keeps what was posted and answers with `status`.
def webhook(monkeypatch, status: int = 200) -> list[str]:
    posted: list[str] = []

    def take(request: httpx.Request) -> httpx.Response:
        posted.append(request.content.decode())
        return httpx.Response(status)

    monkeypatch.setenv("ALERT_WEBHOOK_URL", "https://ntfy.test/placeholder-topic")
    monkeypatch.setattr(alerts, "TRANSPORT", httpx.MockTransport(take))
    monkeypatch.setattr(alerts, "get_redis", lambda: redis)
    redis = Remembered()
    return posted


class Remembered:
    def __init__(self) -> None:
        self.stored: dict[str, str] = {}

    async def get(self, key):
        return self.stored.get(key)

    async def set(self, key, value, ex=None):
        self.stored[key] = value


async def test_an_alert_is_sent_once_with_its_runbook(monkeypatch) -> None:
    posted = webhook(monkeypatch)

    assert await tell(FIRING) == ["dead_jobs"]
    assert await tell(FIRING) == []

    assert posted == ["AskIITJ alert: dead_jobs: 2 jobs died (runbook R5)"]


async def test_a_message_that_did_not_arrive_is_sent_again(monkeypatch, caplog) -> None:
    posted = webhook(monkeypatch, status=500)

    with caplog.at_level(logging.INFO):
        assert await tell(FIRING) == []
        assert await tell(FIRING) == []

    assert len(posted) == 2
    assert "placeholder-topic" not in caplog.text  # the address is the key of the topic


async def test_without_a_webhook_the_alert_is_still_logged(monkeypatch, caplog) -> None:
    with caplog.at_level(logging.ERROR):
        assert await tell(FIRING) == []

    assert [record.alert for record in caplog.records] == ["dead_jobs"]
