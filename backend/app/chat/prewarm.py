"""Ask a question before students do, so that theirs is answered from the cache (p59)."""

from app.cache.public import read
from app.chat import degrade, pipeline
from app.retrieval.public import Cohort


# One question as a student of this cohort would ask it; nothing is logged or remembered.
async def warm_up(question: str, lang: str, cohort: Cohort) -> str:
    prepared = await pipeline.prepare(question, None, lang, cohort)
    reply = await pipeline.finish(prepared)
    if prepared.cache:
        return "already kept"
    # Only what can be read back counts: a cache that cannot be reached keeps nothing.
    narrow = prepared.level >= degrade.NARROW
    if prepared.asked and await read(prepared.asked.key_at(narrow)):
        return "kept"
    return f"not kept: {reply.status}"
