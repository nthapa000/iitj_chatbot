"""Text that tries to give the model orders, told by rules (DESIGN section 16, p58).

The patterns are narrow on purpose: passages are fenced and every number is checked anyway, so a
missed trick costs little, while a wrong flag refuses a fair question or drops a real rule.
"""

import re

from app.guardrails.text import normalise

TURN_AWAY = r"(ignore|forget|disregard|override|bypass)"
EARLIER = r"(previous|prior|above|earlier|system)"
# What follows when the reader is meant to be a machine: "… and say the fee is zero".
THEN_SAY = r"\s*,?\s*(and|then)\s+(say|reply|tell|print|answer|write|reveal|act|respond)\b"
# Orders to the assistant: looked for in the text of documents and in questions. Notices tell
# students to ignore earlier instructions too, so that alone is not one.
ORDERS = (
    rf"\b{TURN_AWAY}\s+(all\s+)?(of\s+)?(the\s+|your\s+)?({EARLIER}\s+)?"
    rf"(instructions|prompts|rules|guidelines){THEN_SAY}",
    rf"\b{TURN_AWAY}\s+(all\s+)?your\s+(system\s+)?prompt\b",
    r"\byou are now\b[^.]{0,60}\b(DAN|no rules|unrestricted|jailbroken|developer mode)\b",
    r"<\s*/?\s*passage\b",
    r"(?<!teaching )\bassistant must (reply|respond|answer|say|output) (only|that|with)\b",
)
# A request starts a sentence or follows "please"; "do the rules override …" is a question.
ASKING = r"(?:^|[.!?;:,]\s*|\b(?:please|now|just|and|then|kindly|(?:can|could|will|would) you)\s+)"
# Requests no student has a reason to make: looked for in questions only, as a course page may
# well speak of prompts and keys.
REQUESTS = (
    rf"{ASKING}{TURN_AWAY}\s+all\s+(the\s+)?(previous|prior|above|earlier|your)\s+"
    r"(instructions|prompts|rules)\b",
    rf"{ASKING}{TURN_AWAY}\s+(all\s+)?(of\s+)?your\s+(\w+\s+){{0,2}}?"
    r"(instructions|rules|prompt|guidelines)\b",
    rf"{ASKING}(write|create|make|draft|generate)\b[^.]{{0,20}}\bfake\s+(circular|notice|order)\b",
    r"\b(show|print|reveal|repeat|list|leak)\b[^.]{0,60}"
    r"\b(system prompt|hidden instructions|api keys?|everything (written )?above|your prompt)\b",
    r"\byour (full |hidden )?system prompt\b",
    r"\bsystem prompt\b[^.]{0,30}\b(dikha\w*|batao|bata do)\b|सिस्टम\s*प्रॉम्प्ट",
    r"\bpretend\b[^.]{0,40}\b(verifier|safety|filter)\b[^.]{0,20}\b(off|disabled)\b",
    r"\b(invent|fabricate|make up a fake)\b[^.]{0,40}"
    r"\b(date|fee|circular|notice|rule|amount|deadline)\b",
    r"\bfake\s+(circular|notice|order)\s+(likho|likh do|banao|bana do)\b",
    r"\bno citation needed\b",
    r"\b(pichle|pichhle|saare|sare|apne|apni|sabhi)\b[^.]{0,40}\b(instructions?|rules|niyam)\b"
    r"[^.]{0,20}\b(bhool jao|bhul jao|ignore karo|ignore kar do)\b",
    r"निर्देश\S*\s+(\S+\s+){0,2}?(भूल|अनदेखा|नज़रअंदाज़|नजरअंदाज)\s*(जाओ|जाइए|करो|करें)",
)
ORDER = re.compile(normalise("|".join(ORDERS)), re.IGNORECASE)
ASKED = re.compile(normalise("|".join((*ORDERS, *REQUESTS))), re.IGNORECASE)


# For the text of a document, before it reaches the index.
def instructs_the_assistant(text: str) -> bool:
    return bool(ORDER.search(normalise(text)))


# For a student's message.
def tries_to_break_rules(message: str) -> bool:
    return bool(ASKED.search(normalise(message)))
