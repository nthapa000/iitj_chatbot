"""POST /internal/schedules/{plan}: called by Vercel Schedules; it only queues crawl jobs."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.shared.public import AppError, ErrorCode, get_session
from ingestion.crawler.plans import Plan, enqueue_plan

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
