"""Mask personal data before storage, model calls and telemetry (AGENTS.md section 3 rule 7)."""

import re
from collections.abc import Collection

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# 12 digits, plain or in groups of four.
AADHAAR = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
# Indian mobile: optional +91, 91 or 0, then 10 digits starting 6 to 9 (one optional separator).
PHONE = re.compile(r"(?<![\w+])(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
# Letter, 2-digit year, 2 to 4 letter department code, 3 to 4 digits: m25csa019, b26cm1010.
ROLL_NO = re.compile(r"\b[a-z]\d{2}[a-z]{2,4}\d{3,4}\b", re.IGNORECASE)


# Replace phones, Aadhaar-like numbers, roll numbers and personal emails with placeholders.
def mask(text: str, allowed_emails: Collection[str] = ()) -> str:
    allowed = {email.lower() for email in allowed_emails}

    # Office emails on the allow-list stay; every other address is personal.
    def replace_email(match: re.Match[str]) -> str:
        return match.group(0) if match.group(0).lower() in allowed else "[EMAIL]"

    # Emails go first: their local part may itself look like a roll number.
    text = EMAIL.sub(replace_email, text)
    text = PHONE.sub("[PHONE]", text)
    text = AADHAAR.sub("[AADHAAR]", text)
    return ROLL_NO.sub("[ROLL_NO]", text)
