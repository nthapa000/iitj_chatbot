"""Mask personal data before storage, model calls and telemetry (AGENTS.md section 3 rule 7)."""

import re
from collections.abc import Collection

EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+")
# Addresses of the institute are published contacts, except those of students (see below).
INSTITUTE_DOMAIN = "iitj.ac.in"
# 12 digits, plain or in groups of four. Three year columns look the same, so a number that starts
# like a year counts only when the text before it says so.
AADHAAR = re.compile(r"(?<![\d+])\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
YEAR_START = re.compile(r"(19|20)\d\d")
AADHAAR_WORD = re.compile(r"aadhaa?r|\buid\b|आधार", re.IGNORECASE)
WORD_DISTANCE = 60  # characters before the number
# Indian mobile: optional +91, 91 or 0, then 10 digits starting 6 to 9 (one optional separator),
# or +91 and digits in any groups. After 978- or 979- it is the rest of an ISBN, and two numbers
# that both end in 00 are amounts ("60000-70000").
PHONE = re.compile(
    r"(?![6-9]\d\d00[\s-]\d{3}00(?!\d))(?<!978-)(?<!979-)(?<![\w+])(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"
    r"|\(?\+91\)?[\s-]?[6-9](?:[\s-]?\d){9}(?!\d)"
)
# m25csa019, b26cm1010, PH18CS999; the older UG201199999 (also in Hindi, in the letters of an old
# Hindi font, and with spaces); and J08999 of the first years.
ROLL_SHAPE = (
    r"(?:(?:UG|PG|यूजी|पीजी|;?wth|ihth)(?:\s?20[01]\d{6}|20[01]\d{5}|20[01]\d\s\d{5})"
    r"|[a-z]{1,2}\d{2}[a-z]{2,4}\d{3,5}|J[01]\d{4})"
)
ROLL_NO = re.compile(rf"(?<![a-z0-9]){ROLL_SHAPE}(?![a-z0-9])", re.IGNORECASE)
# 2025010100123 (also with the serial number of its row in front), IITJJ25MTechCS_102 and
# IITJ/RA/PhD/CS/101, from the admission portals.
APPLICATION_NO = re.compile(
    r"(?<!\d)(?:20\d{11}|\d{1,2}202\d{10})(?!\d)"
    r"|\bIITJ[A-Z]{0,2}\d{2}(?:MSc|MTech|PhD|MS|MBA)[A-Z]{0,6}_?\d{2,6}\b"
    r"|\bIITJ[/-]R[AL](?:[/-][\w.]{1,8}){1,4}[/-]\d{1,5}\b",
    re.IGNORECASE,
)
# The part before the @ of a student: a roll number, "kumar.12" or only digits.
STUDENT_NAME = re.compile(rf"{ROLL_SHAPE}|.*\.\d+|\d+", re.IGNORECASE)


# Replace phones, Aadhaar-like, roll and application numbers and personal emails by placeholders.
def mask(text: str, allowed_emails: Collection[str] = (), keep_phones: bool = False) -> str:
    allowed = {email.lower() for email in allowed_emails}

    # Contacts of the institute and addresses on the allow-list stay; every other one is personal.
    def replace_email(match: re.Match[str]) -> str:
        email = match.group(0).lower()
        is_contact = email in allowed or _is_institute_contact(email)
        return match.group(0) if is_contact else "[EMAIL]"

    # Emails go first: their local part may itself look like a roll number.
    text = EMAIL.sub(replace_email, text)
    if not keep_phones:
        text = PHONE.sub("[PHONE]", text)
    text = AADHAAR.sub(_replace_aadhaar, text)
    text = APPLICATION_NO.sub("[APPLICATION_NO]", text)
    return ROLL_NO.sub("[ROLL_NO]", text)


# An address of the institute that is not a student's own.
def _is_institute_contact(email: str) -> bool:
    name, _, domain = email.partition("@")
    is_institute = domain == INSTITUTE_DOMAIN or domain.endswith("." + INSTITUTE_DOMAIN)
    return is_institute and STUDENT_NAME.fullmatch(name) is None


def _replace_aadhaar(match: re.Match[str]) -> str:
    before = match.string[max(0, match.start() - WORD_DISTANCE) : match.start()]
    if YEAR_START.match(match.group(0)) and not AADHAAR_WORD.search(before):
        return match.group(0)
    return "[AADHAAR]"
