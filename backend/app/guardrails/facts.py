"""The dates and numbers a text states, in one shape however they are written (C12)."""

import re
from dataclasses import dataclass
from decimal import Decimal

from app.guardrails.words import (
    MONTH,
    MULTIPLIERS,
    NUMBER_WORDS,
    ORDINAL_WORDS,
    ORDINALS,
    TENS,
    UNITS,
    any_of,
)

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
YEAR = r"(?:19|20)\d\d"
DAY = r"(?<![\d.,])(\d{1,2})(?:st|nd|rd|th)?"
# 2025-11-30; 30.11.2025, 30/11/2025; 30.11.25 (both separators alike, two digits each).
ISO_DATE = re.compile(rf"(?<!\d)({YEAR})-(\d\d)-(\d\d)(?!\d)")
FIGURES_DATE = re.compile(rf"(?<![\d.])(\d{{1,2}})([./-])(\d{{1,2}})\2({YEAR})(?!\d)")
SHORT_DATE = re.compile(r"(?<![\d.])(\d\d)([./-])(\d\d)\2(\d\d)(?![\d.])")
DAY_MONTH = re.compile(rf"{DAY}[\s-]*(?:of\s+)?{MONTH}(?:\.?,?[\s-]*({YEAR})(?!\d))?")
MONTH_DAY = re.compile(rf"{MONTH}\.?\s*{DAY}(?!\d)(?:,?\s*({YEAR})(?!\d))?")
MONTH_YEAR = re.compile(rf"{MONTH},?[\s-]*({YEAR})(?!\d)")
# "2025-26" means both years.
YEAR_SPAN = re.compile(r"(?<!\d)(20)(\d\d)\s*[-–/]\s*(\d\d)(?!\d)")
ON_THE_HOUR = re.compile(r"(?<=\d):00(?!\d)")
NUMBER = re.compile(
    rf"(\d{{1,3}}(?:,\d\d)*,\d{{3}}(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?)(?:\s*({any_of(MULTIPLIERS)}))?",
    re.IGNORECASE,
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
def take_dates(text: str) -> tuple[list[Date], str]:
    dates: list[Date] = []
    for pattern, build in DATES:

        def keep(match: re.Match, build=build) -> str:
            date = build(match)
            if not (1 <= date.month <= 12 and (date.day is None or 1 <= date.day <= 31)):
                return match[0]
            dates.append(date)
            return " "

        text = pattern.sub(keep, text)
    return dates, text


def in_figures(match: re.Match) -> str:
    before, hundred, tens, unit, alone = (group and group.lower() for group in match.groups())
    if hundred:
        return str(100 * UNITS.get(before or "", 1))
    if tens:
        return str(TENS[tens] + UNITS.get(unit or "", 0))
    # "one of them" states no count.
    return match[0] if alone == "one" else str(UNITS[alone])


# The numbers of a text whose dates were taken out.
def numbers_in(text: str) -> set[Decimal]:
    text = YEAR_SPAN.sub(lambda m: f"{m[1]}{m[2]} {m[1]}{m[3]}", text)
    text = NUMBER_WORDS.sub(in_figures, ON_THE_HOUR.sub("", text))
    found = set()
    for figure, unit in NUMBER.findall(text):
        times = MULTIPLIERS.get(unit.lower(), 1)
        found.add(Decimal(figure.replace(",", "")) * times)
    return found


# "in the first semester" supports "1st semester".
def ordinals_in_figures(text: str) -> str:
    return ORDINAL_WORDS.sub(lambda m: str(ORDINALS[m[1].lower()]), text)
