"""No amount, date or count may be said that the cited passages do not say (AGENTS 3.2, G1).

Plain code, no model. It errs towards withholding: an answer it cannot match is not shown.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from app.guardrails.dates import Date, Found, take_dates
from app.guardrails.numbers import (
    SLASHED,
    amounts,
    in_figures,
    ordinals_in_figures,
    slashed,
)
from app.guardrails.text import normalise
from app.guardrails.words import FRACTION

# "[2]", "[1, 2]", "[1-3]", and the words that point at a passage or a page; "per page 200
# rupees" is an amount.
POINTERS = re.compile(
    r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]"
    r"|(?<!per )\b(?:passages?|page)\s+\d{1,3}\b(?!\s*(?:rupees|rs\b|₹|/-|रुपय|marks|days?))",
    re.IGNORECASE,
)
# "1." or "1)" at the start of a line, and "(1)" or "1)" within one.
MARKER = re.compile(
    r"(?:^[ \t>#*_-]*(\d{1,2})[.)]|(?<![\w.,])\((\d{1,2})\)|(?<![\w.,(])(\d{1,2})\))(?=[ \t*_]|$)",
    re.MULTILINE,
)
MARKDOWN = re.compile(r"[*_`~|]+")
# Around a date these words make it a deadline, which a document's own date does not support.
DUE_BEFORE = re.compile(
    normalise(
        r"last date|deadline|\bdue\b|clos(?:es?|ing)\b|\btill\b|\buntil\b|\bbefore\b|\bby\s*$"
        r"|no later than|\bpay\w*|submi|अंतिम|आखिरी|\bantim\b|\ba+khri\b"
    ),
    re.IGNORECASE,
)
FRACTIONS = re.compile(FRACTION, re.IGNORECASE)
DUE_AFTER = re.compile(
    normalise(r"^\W{0,3}(?:तक|से पहले|tak\b|se pehle\b|(?:is|was) the (?:last date|deadline))"),
    re.IGNORECASE,
)
# The words that name a document by its date: "the notice dated 30 June", "published in June".
NAMES_A_DOCUMENT = re.compile(
    r"\b(?:dated|notice|circular|published|issued|regulations?)\s*(?:(?:of|on|in)\s+)?\(?\s*$",
    re.IGNORECASE,
)
# Where a sentence ends: a stop before a capital, or a new line that does not follow a colon.
SENTENCE_END = re.compile(r"[.!?।]\s+(?=[A-Z\u0900-\u097F(])|(?<![:\s])[ \t]*\n")
# The passage header gives the publication month of every passage; it is no deadline either.
HEADER_DATE = re.compile(r"\bPublished [A-Z][a-z]+ (?:19|20)\d\d\.")


@dataclass(frozen=True)
class Stated:
    """What some texts state."""

    dates: list[Date]
    numbers: set[Decimal]
    slashed: set[str]


def stated_by(texts: Iterable[str]) -> Stated:
    text = MARKDOWN.sub(" ", normalise("\n".join(texts)))
    found, rest = take_dates(text)
    years = {Decimal(one.date.year) for one in found if one.date.year}
    figures = in_figures(rest)
    numbers = amounts(ordinals_in_figures(figures), parts=True) | years
    return Stated([one.date for one in found], numbers, slashed(text) | slashed(figures))


# Take out "1. 2. 3." and "(1) (2)": only a run that counts from 1 is a list.
def without_list_markers(text: str) -> str:
    runs: list[list[re.Match]] = []
    for match in MARKER.finditer(text):
        number = int(next(group for group in match.groups() if group))
        if number == 1:
            runs.append([match])
        elif runs and number == len(runs[-1]) + 1:
            runs[-1].append(match)
    spans = [match.span() for run in runs if len(run) > 1 for match in run]
    for start, end in sorted(spans, reverse=True):
        text = f"{text[:start]} {text[end:]}"
    return text


def is_deadline(found: Found) -> bool:
    if DUE_AFTER.search(found.after):
        return True
    before = SENTENCE_END.split(found.before)[-1]
    return not NAMES_A_DOCUMENT.search(before) and bool(DUE_BEFORE.search(before))


def date_is_stated(found: Found, passages: Stated, dated: Stated) -> bool:
    known = passages.dates if is_deadline(found) else passages.dates + dated.dates
    return any(date.covers(found.date) for date in known)


# The facts of the answer that nothing states, as readable strings; empty is good. `passages` is
# the text of the cited passages; `dated` is when they were published and what code knows about the
# student, which may be repeated but is never a deadline.
def verify_answer(answer: str, passages: list[str], dated: Iterable[str] = ()) -> list[str]:
    headers = [header for passage in passages for header in HEADER_DATE.findall(passage)]
    said = stated_by(HEADER_DATE.sub(" ", passage) for passage in passages)
    about = stated_by([*dated, *headers])
    text = without_list_markers(POINTERS.sub(" ", normalise(answer)))
    found, rest = take_dates(MARKDOWN.sub(" ", text))
    missing = [str(one.date) for one in found if not date_is_stated(one, said, about)]
    rest = in_figures(rest)
    missing += sorted(slashed(rest) - said.slashed - about.slashed)
    unmatched = amounts(SLASHED.sub(" ", rest)) - said.numbers - about.numbers
    missing += [f"{number.normalize():f}" for number in sorted(unmatched)]
    cited = normalise("\n".join(passages)).lower()
    fractions = FRACTIONS.findall(normalise(answer))
    return missing + [phrase for phrase in fractions if phrase.lower() not in cited]


# A text without what numbers its parts: citation markers, page pointers and list numbers.
def without_markers(text: str) -> str:
    return without_list_markers(POINTERS.sub(" ", normalise(text)))


# The dates a text states, however they are written.
def dates_stated(text: str) -> list[Date]:
    found, _ = take_dates(MARKDOWN.sub(" ", normalise(text)))
    return [one.date for one in found]
