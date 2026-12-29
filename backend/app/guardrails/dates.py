"""The dates a text states, in one shape however they are written (C12)."""

import re
from dataclasses import dataclass

from app.guardrails.words import MONTH

YEAR = r"(?:19|20)\d\d"
DAY = r"(?<![\d.,])(\d{1,2})(?:st|nd|rd|th)?"
# "Semester 2 January 2025" states no second of January.
NOT_A_COUNT = r"(?<![Ss]emester )(?<![Ss]em )"
# 2025-11-30; 30.11.2025, 30/11/2025; 30.11.25 (both separators alike, two digits each).
ISO_DATE = re.compile(rf"(?<!\d)({YEAR})-(\d\d)-(\d\d)(?!\d)")
FIGURES_DATE = re.compile(rf"(?<![\d.])(\d{{1,2}})([./-])(\d{{1,2}})\2({YEAR})(?!\d)")
SHORT_DATE = re.compile(r"(?<![\d.])(\d\d)([./-])(\d\d)\2(\d\d)(?![\d.])")
DAY_MONTH = re.compile(rf"{NOT_A_COUNT}{DAY}[\s-]*(?:of\s+)?{MONTH}(?:\.?,?[\s-]*({YEAR})(?!\d))?")
MONTH_DAY = re.compile(rf"{MONTH}\.?[\s-]*{DAY}(?!\d)(?:,?\s*({YEAR})(?!\d))?")
MONTH_YEAR = re.compile(rf"{MONTH},?[\s-]*({YEAR})(?!\d)")
# "15 may" and the Hinglish "15 mai" name the month after a day, but not in "below 5 may apply" or
# "clause 4 mai": only where no verb or noun follows.
SMALL_MAY = re.compile(
    r"(\d(?:st|nd|rd|th)?\s+(?:of\s+)?)(?:may|mai)"
    r"(?=\s*(?:$|[.,;:)\[\]|।]|(?:19|20)\d\d|ko\b|tak\b|तक))"
)


@dataclass(frozen=True)
class Date:
    month: int
    day: int | None = None
    year: int | None = None

    # Whether this date, as a source states it, says all that `claim` says.
    def covers(self, claim: "Date") -> bool:
        same_day = claim.day is None or claim.day == self.day
        same_year = claim.year is None or claim.year == self.year
        return self.month == claim.month and same_day and same_year

    def __str__(self) -> str:
        parts = [self.day and f"{self.day:02}", f"{self.month:02}", self.year and str(self.year)]
        return "-".join(part for part in parts if part)


@dataclass(frozen=True)
class Found:
    """A date and the words around it, which tell a deadline from the date of a document."""

    date: Date
    before: str
    after: str


# The month of a match of MONTH, whose twelve groups start at `first`.
def month_of(match: re.Match, first: int) -> int:
    return next(number for number in range(1, 13) if match.group(first + number - 1))


def figures(match: re.Match) -> Date:
    day, month, year = int(match[1]), int(match[3]), int(match[4])
    return Date(month, day, year if year > 99 else 2000 + year)


def day_month(match: re.Match) -> Date:
    year = match[14]
    return Date(month_of(match, 2), int(match[1]), int(year) if year else None)


def month_day(match: re.Match) -> Date:
    year = match[14]
    return Date(month_of(match, 1), int(match[13]), int(year) if year else None)


# The patterns in the order they are tried; a date once read is taken out of the text.
DATES = (
    (ISO_DATE, lambda m: Date(int(m[2]), int(m[3]), int(m[1]))),
    (FIGURES_DATE, figures),
    (SHORT_DATE, figures),
    (DAY_MONTH, day_month),
    (MONTH_DAY, month_day),
    (MONTH_YEAR, lambda m: Date(month_of(m, 1), None, int(m[13]))),
)


# The dates of a text, and the text without them.
def take_dates(text: str) -> tuple[list[Found], str]:
    found: list[Found] = []
    text = SMALL_MAY.sub(r"\1May", text)
    for pattern, build in DATES:

        def keep(match: re.Match, build=build) -> str:
            date = build(match)
            if not (1 <= date.month <= 12 and (date.day is None or 1 <= date.day <= 31)):
                return match[0]
            whole, start, end = match.string, match.start(), match.end()
            found.append(Found(date, whole[max(0, start - 200) : start], whole[end : end + 30]))
            return " "

        text = pattern.sub(keep, text)
    return found, text
