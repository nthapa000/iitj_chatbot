"""Alerts: log them, send them to the owner's webhook and do not repeat them (OPERATIONS 4)."""

import logging
from dataclasses import dataclass

import httpx

from app.config import Settings
from app.shared.redis import get_redis

logger = logging.getLogger("askiitj.alerts")
SEND_TIMEOUT_SECONDS = 5
REPEAT_AFTER_SECONDS = 60 * 60
TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests put a fake network here
# httpx logs every address it calls, and the address of a webhook is its key.
logging.getLogger("httpx").setLevel(logging.WARNING)


@dataclass(frozen=True)
class Alert:
    """One thing that needs the owner, and the runbook that says what to do."""

    name: str
    detail: str
    runbook: str


# Was this alert sent within the hour? Without Redis nobody knows, so it is sent again.
async def _sent_lately(name: str) -> bool:
    try:
        return bool(await get_redis().get(f"ops:alert:{name}"))
    except Exception:
        return False


async def _remember(name: str) -> None:
    try:
        await get_redis().set(f"ops:alert:{name}", "1", ex=REPEAT_AFTER_SECONDS)
    except Exception as error:
        logger.warning("alert not remembered", extra={"error_type": type(error).__name__})


# Post plain text, as ntfy and most webhooks that reach a phone accept it.
async def _send(url: str, alerts: list[Alert]) -> bool:
    lines = [f"AskIITJ alert: {a.name}: {a.detail} (runbook {a.runbook})" for a in alerts]
    try:
        async with httpx.AsyncClient(timeout=SEND_TIMEOUT_SECONDS, transport=TRANSPORT) as client:
            (await client.post(url, content="\n".join(lines))).raise_for_status()
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        # The kind of error only: its message holds the address.
        logger.warning("alert not sent", extra={"error_type": type(error).__name__})
        return False
    return True


# Log every alert that is firing and send the new ones. Returns the names that were sent.
async def tell(alerts: list[Alert]) -> list[str]:
    for alert in alerts:
        found = {"alert": alert.name, "detail": alert.detail, "runbook": alert.runbook}
        logger.error("alert", extra=found)
    url = Settings().alert_webhook_url.get_secret_value()
    if not url:
        return []
    new = [alert for alert in alerts if not await _sent_lately(alert.name)]
    if not (new and await _send(url, new)):
        return []
    for alert in new:
        await _remember(alert.name)
    return [alert.name for alert in new]
