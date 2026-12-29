"""Dates of a document: the day of its letterhead, and the one deadline of a notice.

Only plain cases are read. A date that is missing is better than a wrong one, so when in doubt
the answer is None.
"""

import re
from datetime import date

from ingestion.parser.tree import DocumentTree

LETTERHEAD_LINES = 12
MAX_LETTERHEAD_LINE = 160
FIRST_YEAR, LAST_YEAR = 2008, 2035  # the institute was founded in 2008; other years are misread
MAX_DISTANCE = 70  # characters between "last date" and its date
MAX_DEADLINE_LINE = 2000  # a real deadline stands in a short line; this keeps strange ones fast
SIDE_BY_SIDE = 16  # characters between two dates, enough for "(03:00 PM) | "

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
MONTH = (
    r"(?P<month>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
)
DATE_SHAPES = [
    # 13th October 2025, 1.July 2023; not "1.6.January", which is a misread 16
    rf"(?<![\d./-])(?P<day>\d{{1,2}})\s?(?:st|nd|rd|th)?[\s.,'’-]{{0,3}}{MONTH}[\s.,'’-]{{0,3}}(?P<year>20\d\d)(?!\d)",
    # June 21, 2024
    rf"\b{MONTH}[\s.]{{0,2}}(?P<day>\d{{1,2}})(?:st|nd|rd|th)?[\s,]{{1,3}}(?P<year>20\d\d)(?!\d)",
    # 26.10.2020, 05/03/24
    r"(?<![\d./-])(?P<day>\d{1,2})\s?[./-]\s?(?P<month>\d{1,2})\s?[./-]\s?(?P<year>20\d\d|\d\d)(?!\d)",
]
DATE = [re.compile(shape, re.IGNORECASE) for shape in DATE_SHAPES]
HINDI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

DATE_LABEL = re.compile(r"\bdated?\b|दिनांक|दिनाक|दिनाँक", re.IGNORECASE)
OWN_NUMBER = re.compile(r"\b[i1l]+t[jl]?j?\s?/", re.IGNORECASE)  # IITJ/..., also when misread
# The date of something else: a deadline, an event, or another letter that this one mentions.
OTHER_DATE = re.compile(
    r"\b(last|start|end|closing|cut.?off|completion|event|venue|exam\w*|interview|date of)\b"
    r"|\b(advt|advertisement|reference|order|notification|circular|letter|memorandum)\b.{0,60}dated",
    re.IGNORECASE,
)
DEADLINE = re.compile(
    r"\b(last date|closing date|deadline|end date|apply by|registrations? open till"
    r"|remain active till|extended (up ?to|till|until))\b|अंतिम तिथि",
    re.IGNORECASE,
)


# All dates of a line with their positions, in reading order. Numbers are day, month, year.
def _dates(line: str) -> list[tuple[int, int, date]]:
    line = line.translate(HINDI_DIGITS)
    found = []
    for match in (match for shape in DATE for match in shape.finditer(line)):
        day, month, year = match["day"], match["month"], int(match["year"])
        number = int(month) if month.isdigit() else MONTHS.index(month[:3].lower()) + 1
        try:
            value = date(year + 2000 if year < 100 else year, number, int(day))
        except ValueError:
            continue
        if FIRST_YEAR <= value.year <= LAST_YEAR:
            found.append((match.start(), match.end(), value))
    return sorted(found)


# The date of the letterhead: after "Dated", after the reference number, or alone on its line.
def published_date(tree: DocumentTree) -> date | None:
    blocks = [block for block in tree.blocks if block.page == 1]
    lines = [(block.type, line) for block in blocks for line in block.text.split("\n")]
    for kind, line in lines[:LETTERHEAD_LINES]:
        dates = _dates(line)
        if kind == "table" or not dates or len(line) > MAX_LETTERHEAD_LINE:
            continue
        start, end, value = dates[0]
        own_number = OWN_NUMBER.search(line[:start])
        if OTHER_DATE.search(line) and not own_number:
            continue
        rest = line[:start] + line[end:]
        is_alone = not any(char.isalnum() for char in rest)
        if own_number or DATE_LABEL.search(line[:start]) or is_alone:
            return value
    return None


# The date that belongs to the deadline words at `start` to `end` of a line. In "July 7, 2024:
# Last date for ..." it stands before them; of "existing" and "revised" the last one counts.
def _deadline(line: str, dates: list[tuple[int, int, date]], start: int, end: int) -> date | None:
    before = [
        value for _, stop, value in dates if stop <= start and not line[stop:start].strip(" :-|")
    ]
    after = [found for found in dates if 0 <= found[0] - end <= MAX_DISTANCE]
    if before or not after:
        return before[-1] if before else None
    # A corrigendum has the old and the new date side by side: the new one is the last.
    chosen = after[0]
    for found in after[1:]:
        if found[0] - chosen[1] <= SIDE_BY_SIDE:
            chosen = found
    return chosen[2]


# The deadline of a notice, when it has exactly one.
def closing_date(tree: DocumentTree) -> date | None:
    found = set()
    for line in (line for block in tree.blocks for line in block.text.split("\n")):
        words = list(DEADLINE.finditer(line))
        if words and len(line) > MAX_DEADLINE_LINE:
            return None
        dates = _dates(line) if words else []
        in_line = [_deadline(line, dates, *match.span()) for match in words] if dates else []
        in_line = [value for value in in_line if value]
        found.update(in_line[-1:] if "revised" in line.lower() else in_line)
    return found.pop() if len(found) == 1 else None
