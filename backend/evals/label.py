"""Checking golden drafts against their sources, one by one (PR 3.1.2).

A draft counts only after its owner saw the quote and said yes (AGENTS.md section 3d).
"""

import re
from collections.abc import Callable
from datetime import date
from itertools import zip_longest

from pydantic import ValidationError

from evals.schema import GoldenCase, GoldSpan
from evals.spans import squeeze

REVIEWER = "owner"
# The shortest text that can be a quote (the schema's limit).
SHORTEST_QUOTE = 8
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


# "3900, 2026-11-30" as a list, without empty entries.
def listed(typed: str) -> list[str]:
    return [fact.strip() for fact in typed.split(",") if fact.strip()]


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
        try:
            if answer == "e":
                case = changed(case, question=ask("question: "))
            if answer == "m":
                facts = listed(ask("must contain (comma separated): "))
                case = changed(case, must_contain=facts)
        except ValidationError as error:
            print(f"not changed: {error.errors()[0]['msg']}")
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


# Results of two searches, taken in turns, so that both are seen in the first few.
def interleave(first: list, second: list, top: int) -> list:
    mixed = [item for pair in zip_longest(first, second) for item in pair if item is not None]
    return list(dict.fromkeys(mixed))[:top]


# The numbers of the passages that answer, asked until all of them are listed ones.
def ask_picks(count: int, ask: Callable[[str], str], none_allowed: bool = False) -> list[int]:
    hint = "(1,3; empty = none)" if none_allowed else "(1,3)"
    while True:
        typed = ask(f"\nwhich answer it? {hint}: ").replace(" ", "").split(",")
        if none_allowed and typed == [""]:
            return []
        if all(part.isdigit() and 1 <= int(part) <= count for part in typed):
            return [int(part) for part in typed]


# A quote of the passage, asked until it really is in it; nothing typed means all of it.
def ask_quote(passage: str, ask: Callable[[str], str]) -> str:
    while True:
        quote = ask("quote (copy the sentence; empty = whole passage): ").strip() or passage
        if len(quote) >= SHORTEST_QUOTE and squeeze(quote) in squeeze(passage):
            return quote
        print("that text is not in the passage, or is too short")


# The rest of a new case, asked again when it cannot be scored.
def ask_case(
    question: str,
    spans: list[GoldSpan],
    cases: list[GoldenCase],
    ask: Callable[[str], str],
    today: date,
) -> GoldenCase:
    proposed = propose_must_contain(" ".join(span.quote for span in spans))
    while True:
        facts = ask(f"must contain (comma separated, empty = {proposed}): ")
        labels = ask("category, type: ").replace(" ", "")
        cohort = ask("program, mode, joined YYYYMM (empty = not said): ").replace(" ", "")
        lang = ask("language (en, hi, hinglish): ")
        try:
            category, kind = labels.split(",")
            keys = ("program", "mode", "joined")
            who = dict(zip(keys, cohort.split(","), strict=True)) if cohort else None
            return GoldenCase(
                case_id=new_case_id(category.replace("_", "-"), cases),
                question=question,
                lang=lang,
                cohort=who,
                category=category,
                type=kind,
                expected_status="answered",
                must_contain=listed(facts) or proposed,
                gold_spans=spans,
                status="verified",
                reviewer=REVIEWER,
                verified_at=today,
            )
        except ValueError as error:
            print(f"not saved: {error}")
