"""Whose a question is: the cohort it is asked for and the conversation it may continue (PR 6.1)."""

import asyncio
import logging

from sqlalchemy.exc import ProgrammingError, SQLAlchemyError

from app.chat import pipeline
from app.chat.log import owner_of
from app.identity.public import User
from app.retrieval.public import Cohort
from app.shared.public import AppError, ErrorCode

LOG_TIMEOUT_SECONDS = 3.0

log = logging.getLogger("askiitj.chat")


# The profile says who the student is; what the request says wins, field by field (a tapped
# clarify option, or a question asked for someone else).
def cohort_of(user: User | None, told: dict) -> Cohort:
    profile = {}
    if user:
        profile = {"program": user.program, "mode": user.mode, "joined": user.joined}
    return Cohort(**profile | told)


# The conversation to go on with, or None for a new one. Another person's conversation does not
# exist for this one (AGENTS 3.10).
async def usable_conversation(given: str | None, user: User | None) -> str | None:
    if not given:
        return None
    try:
        async with asyncio.timeout(LOG_TIMEOUT_SECONDS):
            owner = await owner_of(pipeline.get_engine(), given)
    except ProgrammingError:  # no conversation table yet, so no conversation has an owner
        return given
    except (SQLAlchemyError, OSError) as error:
        log.warning("owner not checked", extra={"error_type": type(error).__name__})
        return None
    if owner and (user is None or user.user_id != owner):
        raise AppError(ErrorCode.NOT_FOUND, "We could not find that conversation.")
    return given
