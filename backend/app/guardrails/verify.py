"""No amount, date or count may be said that the cited passages do not say (AGENTS 3.2, G1).

Plain code, no model. It errs towards withholding: an answer it cannot match is not shown.
"""

import re
from decimal import Decimal

from app.guardrails.facts import (
    DEVANAGARI_DIGITS,
    Date,
    numbers_in,
    ordinals_in_figures,
    take_dates,
)

# "[2]", "[1, 2]", and the numbers of a list.
MARKERS = re.compile(r"\[\s*\d+(?:\s*,\s*\d+)*\s*\]|^\s*\d{1,2}[.)](?=\s)", re.MULTILINE)


# Everything the sources state: their dates, and their numbers with the years of those dates.
def facts_of_sources(sources: list[str]) -> tuple[list[Date], set[Decimal]]:
    text = "\n".join(sources).translate(DEVANAGARI_DIGITS)
    dates, rest = take_dates(text)
    years = {Decimal(date.year) for date in dates if date.year}
    return dates, numbers_in(ordinals_in_figures(rest)) | years


# The dates and numbers of the answer that no source states, as readable strings; empty is good.
def verify_answer(answer: str, sources: list[str]) -> list[str]:
    stated_dates, stated_numbers = facts_of_sources(sources)
    dates, rest = take_dates(MARKERS.sub(" ", answer.translate(DEVANAGARI_DIGITS)))
    missing = [str(date) for date in dates if not any(s.covers(date) for s in stated_dates)]
    missing += [f"{n.normalize():f}" for n in sorted(numbers_in(rest) - stated_numbers)]
    return missing
