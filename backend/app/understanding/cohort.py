"""Whose rules a question is about, by code (a model never decides this; AGENTS 3c).

The student's own words can override their profile; when the answer depends on it and it is not
known, one clarifying question is built here.
"""

import re
from datetime import date

from app.retrieval.public import Cohort

PROGRAMS = {
    "BTech": r"\bb\.?\s?tech\b",
    "BS": r"\bbs (programme|program|students?)\b|\bb\.s\.",
    "MTech": r"\bm\.?\s?tech\b",
    "MSc": r"\bm\.?\s?sc\b",
    "MBA": r"\bm\.?b\.?a\b",
    "MDes": r"\bm\.?\s?des\b",
    "PhD": r"\bph\.?\s?d\b",
    "PGD": r"\bpg diploma\b|\bpgd\b",
}
# "online" alone is usually about paying or applying, so it counts only next to a programme.
MODES = {
    "executive": r"\bexecutive\b|\bonline (programme|program|degree|m\.?tech|mba)\b",
    "regular": r"\bregular\b",
}
JOINED = (
    re.compile(
        r"\b(?:joined|admitted|enrolled|admission|batch)\b[^.?!]{0,20}?"
        r"\b(?P<month>january|jan|july)?\s*(?P<year>20\d\d)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?P<month>january|jan|july)?\s*(?P<year>20\d\d)\s+batch\b", re.IGNORECASE),
)
# The programmes offered when we do not know the student's.
ASKED_PROGRAMS = ("BTech", "MTech", "MSc", "PhD", "MBA", "MDes")
ASKED_YEARS = 5


# The one value whose pattern the text matches; two or none say nothing.
def only_match(patterns: dict[str, str], text: str) -> str | None:
    found = [name for name, words in patterns.items() if re.search(words, text, re.IGNORECASE)]
    return found[0] if len(found) == 1 else None


# The joining month a text names, as YYYYMM; July unless it says January.
def joined_in(text: str) -> int | None:
    found = next((match for pattern in JOINED if (match := pattern.search(text))), None)
    if not found:
        return None
    january = (found["month"] or "").lower().startswith("jan")
    return int(found["year"]) * 100 + (1 if january else 7)


# What the student's words change about who is asking. A programme the rewrite repeats from an
# earlier question counts too, but never one that nobody typed.
def override(message: str, standalone: str, earlier: list[str]) -> dict:
    program = only_match(PROGRAMS, message)
    repeated = only_match(PROGRAMS, standalone)
    if not program and repeated and any(only_match(PROGRAMS, q) == repeated for q in earlier):
        program = repeated
    found = {"program": program, "mode": only_match(MODES, message), "joined": joined_in(message)}
    return {name: value for name, value in found.items() if value is not None}


# One question for what is missing, with answers to tap; None when nothing is missing.
def clarify_for(cohort: Cohort, today: date) -> dict | None:
    if not cohort.program:
        options = [{"label": p, "cohort_patch": {"program": p}} for p in ASKED_PROGRAMS]
        return {"question": "Which programme are you in?", "options": options}
    if cohort.joined:
        return None
    years = range(today.year, today.year - ASKED_YEARS, -1)
    options = [{"label": f"July {y}", "cohort_patch": {"joined": y * 100 + 7}} for y in years]
    before = today.year - ASKED_YEARS
    patch = {"joined": before * 100 + 7}
    options.append({"label": f"July {before} or earlier", "cohort_patch": patch})
    return {"question": "When did you join?", "options": options}
