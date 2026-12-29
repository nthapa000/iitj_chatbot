"""Look one number up on published lists: code decides and writes the answer (D-096, ADR 0006).

No model and no search: a message that asks for a lookup never leaves this module's path, and its
number is neither logged nor stored.
"""

import asyncio
import logging
import re

from sqlalchemy.exc import SQLAlchemyError

from app.chat.pipeline import Prepared, Reply, conversation_of, reply_language
from app.corpus.public import Listing, find_listed, lists_loaded, number_key
from app.generation.public import say
from app.guardrails.public import guard_input
from app.retrieval.public import Cohort
from app.shared.public import get_engine, person_numbers
from app.understanding.public import Understood, lang_of

SIGNAL = "list_lookup"
TIMEOUT_SECONDS = 3  # the Postgres limit of DESIGN section 13
# A message with a number is a lookup when nearly all its other words are about finding it on
# a list. Words that speak of a list or of being chosen:
LIST_WORDS = frozenset(
    "list lists listed shortlist shortlisted shortlisting selected selection result results "
    "merit waitlist waitlisted waiting qualified interview called naam "
    "चयन चयनित सूची परिणाम शॉर्टलिस्ट शॉर्टलिस्टेड इंटरव्यू नाम".split()
)
# Words that only introduce a number, or make a yes or no question of it.
FILLER = frozenset(
    "a an the is am are was i me my it its this that there here in on of for to or not if "
    "did do does has have had been get got see tell check please pls kindly sir madam maam hi "
    "hello dear number no roll application appl id status short wait ph d phd mtech msc tech "
    "sc btech admission program programme semester wf pt pto "
    "mera meri mere main hai hain kya ka ki ke mein me aaya aya hua hui gaya "
    "मेरा मेरी है हैं क्या का की के में नंबर संख्या रोल आवेदन अनुक्रमांक क्रमांक आईडी हुआ हुई आया "
    "कृपया".split()
)
# Someone who asks how, when or why wants an explanation, not a lookup.
ASKS_MORE = frozenset("how when where why kaise kab kahan kyon kyun कैसे कब कहाँ कहां क्यों".split())
MAX_OTHER_WORDS = 2  # a department, a programme
WORD = re.compile(r"[0-9a-z\u0900-\u0963\u0966-\u097f]+")  # Hindi vowel signs are no breaks
PLACEHOLDER = re.compile(r"\[[A-Z_]+\]")

log = logging.getLogger("askiitj.chat")


# The keys of the numbers a message asks about; none when it is a question about something else.
def numbers_to_look_up(message: str) -> list[str]:
    guarded = guard_input(message)
    keys = list(dict.fromkeys(number_key(number) for number in person_numbers(message)))
    if guarded.signal or not keys:  # a student in trouble comes first
        return []
    return keys if _asks_for_a_list(PLACEHOLDER.sub(" ", guarded.text).lower()) else []


# Whether the words around a number ask to find it, and for nothing else.
def _asks_for_a_list(rest: str) -> bool:
    words = WORD.findall(rest)
    others = [word for word in words if word not in FILLER and word not in LIST_WORDS]
    if ASKS_MORE.intersection(words) or len(others) > MAX_OTHER_WORDS:
        return False
    return not others or bool(LIST_WORDS.intersection(words))


# The lists that hold the number; None when they cannot be read just now.
async def find_on_lists(key: str) -> list[Listing] | None:
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            found = await find_listed(get_engine(), key)
            return found if found or await lists_loaded(get_engine()) else None
    except (SQLAlchemyError, OSError) as error:
        log.error("lists unreadable", extra={"error_type": type(error).__name__})
        return None


# One list as the student reads it: its name, page, date and official address.
def described(listing: Listing, lang: str) -> str:
    link = listing.url
    if link.lower().endswith(".pdf"):
        link += f"#page={listing.page}"
    date = listing.published.strftime("%d %b %Y") if listing.published else say("no_date", lang)
    line = say("list_line", lang, title=listing.title, page=str(listing.page), date=date)
    if listing.status:
        line += say("list_status", lang, status=listing.status)
    if not listing.verified:
        line += say("list_unverified", lang)
    return f"{line}\n{link}"


# The fixed answer. One number at a time, so that nobody works through a list of them.
async def answer_for(keys: list[str], lang: str) -> Reply:
    if len(keys) > 1:
        return Reply("answered", say("one_number", lang))
    found = await find_on_lists(keys[0])
    if found is None:
        return Reply("not_found", say("lists_unreadable", lang))
    if not found:
        return Reply("not_found", say("not_listed", lang))
    lines = "\n\n".join(described(listing, lang) for listing in found)
    return Reply("answered", f"{say('listed', lang)}\n\n{lines}")


# A lookup in the shape every answer has, so that it is streamed and recorded the same way.
async def prepare_lookup(
    keys: list[str], message: str, conversation_id: str | None, lang: str | None, cohort: Cohort
) -> Prepared:
    text = guard_input(message).text  # the number is masked from here on
    written = lang_of(text)
    lang = reply_language(written, lang)
    understood = Understood(text, written, "off_topic", cohort)  # never remembered
    known = (conversation_of(conversation_id), text, understood, lang)
    return Prepared(*known, reply=await answer_for(keys, lang), signal=SIGNAL)
