"""Which office to name when the documents do not answer (FR4, the NOT_FOUND card of p17)."""

import re
from functools import lru_cache
from pathlib import Path

from app.corpus.public import ContactOffice, load_contacts
from app.retrieval.public import Cohort

CONTACTS = Path(__file__).with_name("contacts.yaml")
STUDENT_LIFE = re.compile(
    r"\b(hostel|mess|scholarship|ragging|conduct|grievance|complaint|club|sports|medical|health)"
    r"|हॉस्टल|छात्रावास",
    re.IGNORECASE,
)
EXECUTIVE = re.compile(r"\b(online|executive|pg diploma|pgd)\b", re.IGNORECASE)
UNDERGRADUATE = ("BTech", "BS")


@lru_cache
def offices() -> dict[str, ContactOffice]:
    return {office.office: office for office in load_contacts(CONTACTS)}


# The office whose topics the question is about; academics when nothing says otherwise.
def office_of(question: str, cohort: Cohort) -> str:
    if STUDENT_LIFE.search(question):
        return "students"
    online = cohort.mode == "executive" or cohort.program == "PGD"
    return "executive-education" if online or EXECUTIVE.search(question) else "academics"


# The card of one office by its name.
def contact_of(office: str) -> dict:
    found = offices()[office]
    return {"name": found.name, "email": found.emails[0].address}


# Name and address for the card; an office with UG and PG addresses gives the student's.
def office_for(question: str, cohort: Cohort) -> dict:
    office = offices()[office_of(question, cohort)]
    wanted = "UG" if cohort.program in UNDERGRADUATE else "PG"
    matching = [email for email in office.emails if email.label.startswith(wanted)]
    email = (matching or office.emails)[0].address if office.emails else None
    return {"name": office.name, "email": email}
