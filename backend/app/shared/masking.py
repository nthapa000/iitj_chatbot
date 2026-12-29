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
# Words between two numbers are no codes: "b26 to 100", "999 on 12 March".
SHORT_WORD = r"(?:to|and|or|of|is|on|in|at|no|for|the|my)(?![a-z])"
# A student may type the parts of a roll number apart: "m25 csa 019".
SPACED_ROLL = (  # short words are no department: "b26 to 100" is a range
    rf"(?:b|m|p|ph)[123]\d(?![ -]?{SHORT_WORD})"
    r"(?:[ -][a-z]{2,4}[ -]?|[a-z]{2,4}[ -])\d{3,5}"
)
ROLL_NO = re.compile(rf"(?<![a-z0-9])(?:{ROLL_SHAPE}|{SPACED_ROLL})(?![a-z0-9])", re.IGNORECASE)
# The portals also write IITJ_SoLA_25_MSc_CS_7, IITJ-Ph.D. SoLA - 7 and IITJ RL PhD CS 7: after
# IITJ comes a year and a letter, or the name of a programme, and the number ends in digits. A
# space counts only before digits or a code, so that the words after a number stay; after
# digits only a close _ / - joins more to it, and a year at the end is no number. Every
# repeat is atomic: a long text must not hang the worker.
IITJ_NO = (
    r"\bIITJ(?:J?(?=\d{2}_?[a-z])|[\s_/.-]{0,2}+"
    r"(?=(?:RL|RA|VS|SoLA|Ph\.?\s?D\.?[\s_-]{0,3}SoLA)(?![a-z])))"
    r"(?:(?>(?<=\d)[_/-]|(?<!\d)\s?[_/.,-]{1,2}\s?|(?<=[a-z.])\s(?=\d|(?:PhD|Ph\.D|SoLA)\b"
    rf"|(?!{SHORT_WORD})[a-z]{{2,5}}[\s_/.-]{{0,3}}\d))?+(?>[a-z]{{1,12}}+|\d{{1,5}}+))"
    r"{1,10}(?<=\d)(?<! 20[2-3]\d)(?![a-z0-9])"
)
# 2025010100123 (also with the serial number of its row in front, or written in groups),
# 25-999-2025010100, 25S99999999 and the forms above, from the admission portals.
APPLICATION_NO = re.compile(
    r"(?<!\d)(?:20\d{11}|\d{1,2}202\d{10})(?!\d)"
    r"|(?<!\d)20[2-9]\d(?:[ -]\d{4}[ -]?\d{5}|\d{4}[ -]\d{5}|[ -]\d{9})(?!\d)"
    r"|(?<![\d-])\d{2}-\d{3}-\d{10}(?!\d)"
    r"|(?<![a-z0-9])\d{2}[a-z]\d{8}(?!\d)"
    rf"|{IITJ_NO}"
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


# The roll and application numbers in a text, as written: what `mask` would hide of them.
def person_numbers(text: str) -> list[str]:
    text = EMAIL.sub(" ", text)
    found = [match.group(0) for match in APPLICATION_NO.finditer(text)]
    rest = APPLICATION_NO.sub(" ", text)
    return found + [match.group(0) for match in ROLL_NO.finditer(rest)]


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
