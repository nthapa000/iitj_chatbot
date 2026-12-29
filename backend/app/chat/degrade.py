"""Which features are given up under load (DESIGN section 15, p76): never retrieval or the check.

Each level keeps what the one below gave up. A level is forced with `ops:degrade_level`, or chosen
from what every instance can see: the day's spend and the state of the main answer model.
"""

from app.config import Settings
from app.llm_gateway.public import chat_health
from app.shared.public import forced_level

SKIP_REWRITE = 1  # a first question is searched as typed
NARROW = 2  # fewer passages to rerank, and shorter answers
SPARE_FIRST = 3  # the fallback model is asked before the main one
SEARCH_ONLY = 4  # the sources, and no written answer
NARROW_CANDIDATES = 15
SAVE_SHARE = 0.8  # of the day's budget: from here on, spend less per answer


async def current_level() -> int:
    if (forced := await forced_level()) is not None:
        return forced
    spent, main_is_down = await chat_health()
    if spent >= 1:
        automatic = SEARCH_ONLY
    elif main_is_down:
        automatic = SPARE_FIRST
    elif spent >= SAVE_SHARE:
        automatic = NARROW
    else:
        automatic = 0
    return max(Settings().degrade_level, automatic)
