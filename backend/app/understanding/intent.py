"""What kind of message it is, told from the words alone (used without and before a model)."""

import re
from typing import Literal

Intent = Literal["rule", "fee", "date", "contact", "personal", "off_topic", "chit_chat"]

# The student's own record, which lives in the ERP: "my end sem marks", "do I owe".
OWN_RECORD = re.compile(
    r"\b(my|mera|meri|mere)\s+(\w+\s+){0,2}?"
    r"(attendance|cgpa|sgpa|grades?|results?|marks|dues|fee status|pending fees?|roll (no|number)"
    r"|hostel room|transcript|application status|registration status)\b"
    r"|\bdo i owe\b"
    r"|(मेरा|मेरी|मेरे)\s+(\S+\s+){0,2}?(उपस्थिति|परिणाम|अंक|सीजीपीए|बकाया)",
    re.IGNORECASE,
)
# The same words in a question about a rule or a procedure, which the documents answer. A wrong
# "personal" is never searched, so any of these sends the message on.
ASKS_ABOUT_RULES = re.compile(
    r"\b(can|could|may|should|will|shall|eligible|eligibility|below|above|less|kam|if|agar|toh"
    r"|how (to|do|can|is|are)|apply|process|procedure|kaise|when|kab|rules?|criteria|requirement"
    r"|polic\w*|appeal|wrong|fine|penalty|happens|minimum|calculat\w*|deadline|last date"
    r"|re-?evaluation)\b|कैसे|कब|नियम|कम|अगर",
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
    return bool(OWN_RECORD.search(message)) and not ASKS_ABOUT_RULES.search(message)


def is_chit_chat(message: str) -> bool:
    return bool(CHIT_CHAT.match(message))


# The intent when no model has looked at the message.
def rule_intent(message: str) -> Intent:
    return next((intent for intent, words in TOPICS if words.search(message)), "rule")
