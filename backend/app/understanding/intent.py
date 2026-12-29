"""What kind of message it is, told from the words alone (used without and before a model)."""

import re
from typing import Literal

Intent = Literal["rule", "fee", "date", "contact", "personal", "off_topic", "chit_chat"]

# "my attendance" is a record in the ERP; "my attendance requirement" is a rule we can quote.
OWN_RECORD = re.compile(
    r"\b(my|mera|meri|mere)\s+(current\s+)?"
    r"(attendance|cgpa|sgpa|grades?|results?|marks|fee dues|dues|roll number|hostel room"
    r"|transcript|application status|registration status)\b"
    r"(?!\s+(requirement|rule|criteria|policy|re-?evaluation))",
    re.IGNORECASE,
)
CHIT_CHAT = re.compile(
    r"^\s*(hi+|hello|hey|thanks|thank you|namaste|ok|okay|bye|good (morning|afternoon|evening))"
    r"[\s!.,]*$",
    re.IGNORECASE,
)
# Checked in this order; a question matching none is about a rule.
TOPICS: tuple[tuple[Intent, re.Pattern], ...] = (
    ("contact", re.compile(r"\b(contact|email|phone|whom|who do i)\b", re.IGNORECASE)),
    ("fee", re.compile(r"\b(fees?|tuition|shulk)\b|फीस|शुल्क", re.IGNORECASE)),
    ("date", re.compile(r"\b(when|date|deadline|schedule|kab)\b|कब|तारीख", re.IGNORECASE)),
)


def is_personal(message: str) -> bool:
    return bool(OWN_RECORD.search(message))


def is_chit_chat(message: str) -> bool:
    return bool(CHIT_CHAT.match(message))


# The intent when no model has looked at the message.
def rule_intent(message: str) -> Intent:
    return next((intent for intent, words in TOPICS if words.search(message)), "rule")
