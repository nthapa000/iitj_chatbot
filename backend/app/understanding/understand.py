"""From a chat message to what to search for, whose rules apply, or why not to search (C8)."""

import re
from dataclasses import dataclass, replace

from app.memory.public import Turn
from app.retrieval.public import Cohort
from app.shared.public import today
from app.understanding.cohort import clarify_for, override
from app.understanding.intent import Intent, is_chit_chat, is_personal, rule_intent
from app.understanding.rewrite import Lang, rewrite

HINGLISH = re.compile(
    r"\b(kya|hai|hain|kab|kitna|kitni|kitne|kaise|ka|ki|ke|mera|meri|chahiye|chahie|hota|hoti"
    r"|batao|bataiye|bataye|kripya|aur|mein|liye|wale|walon|nahi|nahin|nhi|kaun|ho|hu|hoon|toh"
    r"|agar|kam|sakta|sakte|sakti|dena|karna|karne|bharna|bharne|lena)\b",
    re.IGNORECASE,
)
# A message like this leans on what was said before.
LEANS_BACK = re.compile(
    r"^\s*(and|also|then|same|what about|how about)\b|\b(it|its|that|this|those|these|they|them)\b",
    re.IGNORECASE,
)
# A question about oneself needs a reader that can tell a record from a rule.
ABOUT_SELF = re.compile(r"\b(i|my|me|mine)\b", re.IGNORECASE)
CLEAR_WORDS = 4
# Intents whose answer can differ by programme or batch.
COHORT_INTENTS = ("rule", "fee", "date")
WORD = re.compile(r"\w{4,}")
# Words too common to show that two questions are about the same thing.
COMMON = {
    "what", "when", "where", "which", "have", "does", "about", "with", "that", "this", "from",
    "there", "they", "their", "will", "your", "much", "many", "asked",
}  # fmt: skip


@dataclass(frozen=True)
class Understood:
    """What the rest of the pipeline works with."""

    standalone: str
    lang: Lang
    intent: Intent
    cohort: Cohort
    clarify: dict | None = None
    new_topic: bool = False  # nothing in common with the chat so far: drop its summary
    fallback: bool = False  # a model was needed and gave nothing: the raw message is used


# The language as far as code can tell it.
def lang_of(message: str) -> Lang:
    if re.search(r"[ऀ-ॿ]", message):
        return "hi"
    return "hi-Latn" if HINGLISH.search(message) else "en"


# A first English question from a student whose batch we know: there is nothing to ask them,
# translate or carry over, so it can be searched as typed.
def is_simple(message: str, turns: list[Turn], summary: str, cohort: Cohort) -> bool:
    if turns or summary or not (cohort.program and cohort.joined):
        return False
    return lang_of(message) == "en"


# A simple question that also stands on its own needs no model (PLAN 5.1.2).
def is_clear(message: str, turns: list[Turn], summary: str, cohort: Cohort) -> bool:
    leans = LEANS_BACK.search(message) or ABOUT_SELF.search(message)
    stands_alone = len(message.split()) >= CLEAR_WORDS and not leans
    return stands_alone and is_simple(message, turns, summary, cohort)


# Whether the question shares no word of substance with the chat so far.
def changes_topic(question: str, turns: list[Turn], summary: str) -> bool:
    before = " ".join([summary, *(turn.question for turn in turns)]).lower()
    words = set(WORD.findall(question.lower())) - COMMON
    return bool(summary and words) and not words & set(WORD.findall(before))


# Greetings and questions about the student's own records end here; the rest is made searchable.
# `quick` searches every simple question as typed (degradation level 1); with `no_model` none is
# rewritten at all (level 4).
async def understand(
    message: str,
    turns: list[Turn],
    summary: str,
    cohort: Cohort,
    quick: bool = False,
    no_model: bool = False,
) -> Understood:
    if is_chit_chat(message):
        return Understood(message, lang_of(message), "chit_chat", cohort)
    if is_personal(message):
        return Understood(message, lang_of(message), "personal", cohort)
    skipped = no_model or (quick and is_simple(message, turns, summary, cohort))
    needed = not skipped and not is_clear(message, turns, summary, cohort)
    read = await rewrite(message, turns, summary) if needed else None
    standalone = read.standalone if read else message
    intent = read.intent if read else rule_intent(message)
    earlier = [turn.question for turn in turns]
    cohort = replace(cohort, **override(message, standalone, earlier))
    ask = read and read.needs_clarification and intent in COHORT_INTENTS
    failed = needed and read is None
    return Understood(
        standalone,
        read.lang if read else lang_of(message),
        intent,
        cohort,
        clarify=clarify_for(cohort, today()) if ask else None,
        # Without the rewrite a follow-up looks like a new subject, so nothing is dropped then.
        new_topic=not (failed or no_model) and changes_topic(standalone, turns, summary),
        fallback=failed,
    )
