"""Checking golden drafts against their sources, one by one (PR 3.1.2).

A draft counts only after its owner saw the quote and said yes (AGENTS.md section 3d).
"""

import re
from collections.abc import Callable
from datetime import date

from evals.schema import GoldenCase

REVIEWER = "owner"
MONTHS = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
)  # fmt: skip
# "30th November 2026", "05.12.2026" or "05/12/2026", then percentages and amounts of 3+ digits.
WORDED = rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+({'|'.join(MONTHS)}),?\s+(\d{{4}})"
NUMERIC = r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})"
FACT = re.compile(rf"{WORDED}|{NUMERIC}|(\d+(?:\.\d+)?\s?%)|(\d[\d,]{{2,}})", re.IGNORECASE)


# The next free id of a category: "fees-0008" after "fees-0007".
def new_case_id(prefix: str, cases: list[GoldenCase]) -> str:
    numbers = [
        int(case.case_id.rsplit("-", 1)[1])
        for case in cases
        if case.case_id.startswith(f"{prefix}-")
    ]
    return f"{prefix}-{max(numbers, default=0) + 1:04d}"


# One found fact in the form a case holds: an ISO date, "75%" or digits without commas.
def normal_form(found: re.Match) -> str:
    day, month_name, year, number_day, number_month, number_year, percent, amount = found.groups()
    if month_name:
        return f"{year}-{MONTHS.index(month_name.lower()) + 1:02d}-{int(day):02d}"
    if number_day:
        return f"{number_year}-{int(number_month):02d}-{int(number_day):02d}"
    return percent.replace(" ", "") if percent else amount.replace(",", "")


# The amounts, dates and percentages of a passage, as suggestions for must_contain.
def propose_must_contain(passage: str) -> list[str]:
    return list(dict.fromkeys(normal_form(found) for found in FACT.finditer(passage)))


# The case with one correction, checked like any other case.
def changed(case: GoldenCase, **changes) -> GoldenCase:
    return GoldenCase.model_validate(case.model_dump() | changes)


# Ask about one draft until it is decided. Returns the case to keep (None to remove it) and
# whether to stop.
def decide(
    case: GoldenCase, ask: Callable[[str], str], today: date
) -> tuple[GoldenCase | None, bool]:
    while True:
        answer = ask("[y]es, [n]o (remove), [e]dit question, [m]ust contain, [s]kip, [q]uit: ")
        if answer == "y":
            return changed(case, status="verified", reviewer=REVIEWER, verified_at=today), False
        if answer == "n":
            return None, False
        if answer == "e":
            case = changed(case, question=ask("question: "))
        if answer == "m":
            facts = [fact.strip() for fact in ask("must contain (comma separated): ").split(",")]
            case = changed(case, must_contain=[fact for fact in facts if fact])
        if answer in ("s", "q"):
            return case, answer == "q"


# Go through the drafts; `save` gets all cases that remain after every decision.
def review(
    cases: list[GoldenCase],
    ask: Callable[[str], str],
    show: Callable[[GoldenCase], None],
    save: Callable[[list[GoldenCase]], None],
    today: date,
) -> None:
    left = list(cases)
    for case in cases:
        if case.status != "draft":
            continue
        show(case)
        kept, stop = decide(case, ask, today)
        position = left.index(case)
        left[position : position + 1] = [kept] if kept else []
        save(left)
        if stop:
            return
