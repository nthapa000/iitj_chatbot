"""Whose rules a question is about, by code (a model never decides this; AGENTS 3c).

The student's own words can override their profile; when the answer depends on it and it is not
known, one clarifying question is built here.
"""

import re
from datetime import date

from app.retrieval.public import Cohort

# Names of programmes as students type them: "B-Tech", "BTechs", "BS MS".
PROGRAMS = {
    "BTech": r"\bb[-.\s]*tech(s)?\b",
    "BS": r"\bbs[-\s]?ms\b|\bbs (programme|program|students?|ka|in)\b|\bb\.s\.",
    "MTech": r"\bm[-.\s]*tech(s)?\b",
    "MSc": r"\bm[-.\s]*sc\b",
    "MBA": r"\bm\.?b\.?a\b",
    "MDes": r"\bm[-.\s]*des\b",
    "PhD": r"\bph\.?\s?d(s)?\b",
    "PGD": r"\bpg diploma\b|\bpgd\b",
}
# "PhD level courses" and "an MSc elective" are about a course, not about who is asking.
NOT_WHO = r"(?!\s*(level|electives?|courses\b))"
# "regular" and "executive" are ordinary words too, so they count only next to what they describe.
STUDY = r"(programme|program|degree|students?|mode|course|m\.?\s?tech|b\.?\s?tech|mba)"
MODES = {
    "executive": rf"\bexecutive\s+{STUDY}\b|\b(m\.?\s?tech|mba)\s+\(?executive\b"
    r"|\bonline (programme|program|degree|m\.?tech|mba)\b",
    "regular": rf"\bregular\s+{STUDY}\b|\b(i am|i'm) (a )?regular\b",
}

# What may stand between "joined" and the year: the institute or the programme.
PLACE = (
    r"(iitj|iit jodhpur|the institute|the programme|programme"
    r"|b\.?\s?tech|m\.?\s?tech|m\.?\s?sc|ph\.?\s?d|mba|m\.?\s?des|bs)"
)
MONTH = r"(?P<month>january|jan|july)?\s*"
YEAR = r"(?P<year>20\d\d)"
# How students say when they joined, the clearest first. A range names the joining year first.
JOINED = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rf"\b{YEAR}\s*[-–]\s*(20)?\d\d\s+batch\b",
        rf"\b(joined|admitted|enrolled|join kiya)\s+((the|a|an)\s+)?({PLACE}\s+){{0,2}}"
        rf"((in|during)\s+)?{MONTH}{YEAR}\b",
        rf"\b{MONTH}{YEAR}\s+(batch|wale)\b",
        rf"\bbatch\s+(is\s+|of\s+)?{MONTH}{YEAR}\b",
        rf"^\s*(?P<month>january|jan|july)\s+{YEAR}\s*[.!]?\s*$",  # a typed reply
    )
)
# The programmes offered when we do not know the student's.
ASKED_PROGRAMS = ("BTech", "BS", "MTech", "MSc", "PhD", "MBA", "MDes", "PGD")
ASKED_YEARS = 4


# The one value whose pattern the text matches; two or none say nothing.
def only_match(patterns: dict[str, str], text: str, after: str = "") -> str | None:
    found = [
        name
        for name, words in patterns.items()
        if re.search(f"(?:{words}){after}", text, re.IGNORECASE)
    ]
    return found[0] if len(found) == 1 else None


# The joining month a text names, as YYYYMM; July unless it says January.
def joined_in(text: str) -> int | None:
    found = next((match for pattern in JOINED if (match := pattern.search(text))), None)
    if not found:
        return None
    january = (found.groupdict().get("month") or "").lower().startswith("jan")
    return int(found["year"]) * 100 + (1 if january else 7)


# What one text says about who is asking.
def said_in(text: str) -> dict:
    return {
        "program": only_match(PROGRAMS, text, NOT_WHO),
        "mode": only_match(MODES, text),
        "joined": joined_in(text),
    }


# What the student's words change about who is asking. What the rewrite repeats from an earlier
# question counts too, but never something nobody typed.
def override(message: str, standalone: str, earlier: list[str]) -> dict:
    said, repeated = said_in(message), said_in(standalone)
    typed_before = [said_in(question) for question in earlier]
    for name, value in repeated.items():
        if said[name] is None and any(before[name] == value for before in typed_before):
            said[name] = value
    return {name: value for name, value in said.items() if value is not None}


# January and July of the last few years that have already come, the newest first.
def joining_months(today: date) -> list[dict]:
    options = []
    for year in range(today.year, today.year - ASKED_YEARS, -1):
        for month, name in ((7, "July"), (1, "January")):
            if (year, month) <= (today.year, today.month):
                patch = {"joined": year * 100 + month}
                options.append({"label": f"{name} {year}", "cohort_patch": patch})
    return options


# One question for what is missing, with answers to tap; None when nothing is missing.
def clarify_for(cohort: Cohort, today: date) -> dict | None:
    if not cohort.program:
        options = [{"label": p, "cohort_patch": {"program": p}} for p in ASKED_PROGRAMS]
        return {"question": "Which programme are you in?", "options": options}
    if cohort.joined:
        return None
    question = "When did you join? If it was earlier, type the month and year."
    return {"question": question, "options": joining_months(today)}
