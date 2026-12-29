"""The routes Vercel Schedules calls: queue a crawl plan, check the alerts, clean up."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.shared.public import AppError, ErrorCode, get_session, now, tell
from ingestion.crawler.plans import Plan, enqueue_plan
from ingestion.scheduler.alerts import firing_alerts
from ingestion.scheduler.retention import purge_expired

router = APIRouter(prefix="/internal")


# Accept only "Authorization: Bearer <secret>", where the secret is SCHEDULE_SECRET.
# Vercel sends its CRON_SECRET this way, so CRON_SECRET is set to the same value in Vercel.
def require_schedule_secret(authorization: Annotated[str | None, Header()] = None) -> None:
    expected = f"Bearer {Settings().schedule_secret.get_secret_value()}"
    # Compare bytes: compare_digest raises TypeError on a non-ASCII str, and that would be a 500.
    if authorization is None or not hmac.compare_digest(authorization.encode(), expected.encode()):
        raise AppError(ErrorCode.UNAUTHENTICATED, "This route is only for the scheduler.")


# Queue the crawl jobs of one plan and say how many were new.
@router.post("/schedules/{plan}", status_code=202, dependencies=[Depends(require_schedule_secret)])
async def run_schedule(
    plan: Plan, session: Annotated[AsyncSession, Depends(get_session)]
) -> dict[str, str | int]:
    # The session is bound to the app's engine; the queue works with the engine directly.
    queued = await enqueue_plan(session.bind, plan)
    return {"plan": plan, "enqueued": queued}


# Say which alerts are firing, and send the ones the owner has not been told in the last hour.
@router.post("/alerts", dependencies=[Depends(require_schedule_secret)])
async def check_alerts(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, list[str]]:
    firing = await firing_alerts(session.bind)
    return {"firing": [alert.name for alert in firing], "told": await tell(firing)}


# Remove what has passed its time (DESIGN section 17); running it again changes nothing.
@router.post("/retention", dependencies=[Depends(require_schedule_secret)])
async def clean_up(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, int]:
    return await purge_expired(session.bind, now())
