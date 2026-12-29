"""The amounts and counts a text states: digits, words, lakhs and crores (C12)."""

import re
from decimal import Decimal
from math import prod

from app.guardrails.words import (
    INDIAN_UNITS,
    ORDINALS,
    SCALE,
    SCALES,
    TENS,
    TIME_NOUN,
    UNITS,
    any_of,
)

# "seventy-five", "twelve"; "one" is read apart, as "one of them" states no count.
NUMBER_WORDS = re.compile(
    rf"\b(?:({any_of(TENS)})(?:[\s-]+({any_of(list(UNITS)[1:10])}))?"
    rf"|({any_of(word for word in UNITS if word != 'one')}))\b",
    re.IGNORECASE,
)
# "one lakh", "one month", "a thousand", "within a week".
ONE = re.compile(
    rf"\b(?:one(?=\s+(?:{SCALE}|{TIME_NOUN}))|an?(?=\s+{SCALE})"
    rf"|(?<=within )an?(?=\s+{TIME_NOUN}))",
    re.IGNORECASE,
)
# "do" is also English ("do semester exchange"), so it needs a scale or a Hinglish noun.
INDIAN = re.compile(
    rf"(?<![\wऀ-ॿ])(?:({any_of(word for word in INDIAN_UNITS if word != 'do')})"
    rf"(?=\s+(?:{SCALE}|{TIME_NOUN}))"
    rf"|(do)(?=\s+(?:{SCALE}|din\b|hafte\b|mahin[ae]\b|saal\b)))",
    re.IGNORECASE,
)
BARE_HUNDRED = re.compile(r"(?<!\d)(?<!\d )\bhundred\b", re.IGNORECASE)
ORDINAL_WORDS = re.compile(rf"\b({any_of(ORDINALS)})\b", re.IGNORECASE)
# "2025-26" and "2025/26" mean both years.
YEAR_SPAN = re.compile(r"(?<!\d)(20)(\d\d)\s*[-–/]\s*(\d\d)(?!\d)")
ON_THE_HOUR = re.compile(r"(?<=\d):00(?!\d)")
# "Rs 5 500" is one amount.
SPACED_RUPEES = re.compile(r"(?:₹|\bRs\.?|\bINR)\s*\d{1,3}(?: \d{3})+(?!\d)")
# "24/7", "30/12": not worked out, but looked for as written.
# Not the tail of a decimal: a DOI such as 10.1007/978 is left to the numbers.
SLASHED = re.compile(r"(?<![\d/.])\d{1,4}(?:/\d{1,4})+(?![\d/])")
# Indian and western grouping, then any scales: "5-lakh", "100 thousand".
AMOUNT = re.compile(
    rf"(\d{{1,3}}(?:,\d{{2,3}})*,\d{{3}}(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?)((?:[ \t-]*{SCALE})*)"
)
ONE_SCALE = re.compile(SCALE)
# What may stand between the parts of "1 lakh and 50 thousand", on one line.
JOINING = re.compile(r"[ \t]*(?:(and|और)[ \t]+)?", re.IGNORECASE)


def words_as_figures(match: re.Match) -> str:
    tens, unit, alone = (group and group.lower() for group in match.groups())
    if tens:
        return str(TENS[tens] + UNITS.get(unit or "", 0))
    return str(UNITS[alone])


# Every way of writing a number brought to digits and scales.
def in_figures(text: str) -> str:
    text = YEAR_SPAN.sub(lambda m: f"{m[1]}{m[2]} {m[1]}{m[3]}", ON_THE_HOUR.sub("", text))
    text = SPACED_RUPEES.sub(lambda m: m[0][:1] + re.sub(r"(?<=\d) (?=\d)", "", m[0][1:]), text)
    text = ONE.sub("1", text)
    text = INDIAN.sub(lambda m: str(INDIAN_UNITS[(m[1] or m[2]).lower()]), text)
    return BARE_HUNDRED.sub("100", NUMBER_WORDS.sub(words_as_figures, text))


def scale_of(words: str) -> int:
    return prod(SCALES.get(word.lower(), 1) for word in ONE_SCALE.findall(words))


# Whether "and 500" or " 50 thousand" goes on with the amount before it, whose scale this was.
def goes_on(joining: re.Match | None, scale: int, value: Decimal, last_scale: int) -> bool:
    if not joining or scale >= last_scale or value >= last_scale:
        return False
    # "2 lakh and 500 is the deposit" are two amounts; "one hundred and fifty" is one.
    return not joining[1] or scale > 1 or last_scale <= 1000


# The numbers of a text in figures; the parts of "2 lakh 50 thousand 5" add up while they shrink.
# With `parts` each part is kept too, as a source may mean them apart.
def amounts(text: str, parts: bool = False) -> set[Decimal]:
    found: list[Decimal] = []
    apart: set[Decimal] = set()
    last_scale, end = 0, 0
    for match in AMOUNT.finditer(text):
        scale = scale_of(match[2])
        value = Decimal(match[1].replace(",", "")) * scale
        apart.add(value)
        if goes_on(JOINING.fullmatch(text, end, match.start()), scale, value, last_scale):
            found[-1] += value
        else:
            found.append(value)
        last_scale, end = scale if match[2] else 0, match.end()
    return set(found) | (apart if parts else set())


# "in the first semester" supports "1st semester".
def ordinals_in_figures(text: str) -> str:
    return ORDINAL_WORDS.sub(lambda m: str(ORDINALS[m[1].lower()]), text)


def slashed(text: str) -> set[str]:
    return {
        "/".join(str(int(part)) for part in found.split("/")) for found in SLASHED.findall(text)
    }
