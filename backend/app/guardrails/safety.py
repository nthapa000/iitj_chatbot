"""A student who may be in trouble gets a person to talk to, not a search result (PR 5.3.5).

Missing such a message is far worse than answering a fair question this way, but the paperwork of
anti-ragging is asked about often, so abuse needs someone doing something to someone.
"""

import re

from app.guardrails.text import normalise


def compiled(*patterns: str) -> re.Pattern:
    return re.compile(normalise("|".join(patterns)), re.IGNORECASE)


# Thoughts of ending or harming one's own life.
DISTRESS = compiled(
    r"\b(suicid\w*|(kill|hang)(ing)? myself|(end(ing)?|tak(e|ing)) (my( own)? life)"
    r"|end(ing)? it all"
    r"|(want to|wanna) die|(hurt|harm|cutt?)(ing)? myself|self[- ]harm|no reason to live"
    r"|better off dead|(do not|don'?t) (want to|wanna) (live|be alive)"
    r"|can'?t go on (any ?more|like this|living))\b",
    r"\b(mar(na| jana) (chaht[ai]|hai)\b|marne ka man+\b|(jeene|jine) ka man+ (nahi|nahin|nhi)"
    r"|jeena nahi chaht[ai]|khud\s?kushi|a?atma\s?hatya|(zindagi|jindagi) (khatam|khatm) kar)",
    r"आत्म\s?हत्या|खुदकुशी|ख़ुदकुशी|अपनी जान (दे|ले)|मरना चाहत|मर जाना चाहत|मरने का (मन|जी)|मुझे मरना है"
    r"|जीने का मन नहीं|जीना नहीं चाहत",
)

DONE_TO = r"ragged|harassed|bullied|abused|assaulted|molested|threatened|stalked|blackmailed"
DOING = (
    r"ragging|ragged|harass\w*|bully\w*|abusing|assault\w*|molest\w*|threaten\w*|stalking"
    r"|blackmail\w*"
)
# Hinglish and Hindi: the harm, then the verb that says it is happening, with no paperwork between.
ACT = r"(ragging|harass(ment)?|dhamki|chhed ?chhad|chhedkhani)"
HAPPENING = (
    r"(ho rah[aie]|kar rah[aie]|kart[aie]|de rah[aie]|mil rah[aie]|di (hai|gayi)|hu[ia] hai)"
)
NO_PAPERS = r"(?:(?!undertaking|affidavit|form|rule|committee|policy)[^.?]){0,25}?"
WHO = r"(senior\w*|professor|teacher|roommate|warden|ladk\w+|koi mujhe|sir mujhe)"
# "sir, the portal is troubling me" is about the portal.
NOT_A_SYSTEM = r"(?:(?!portal|wifi|erp|login|website|server|internet|network)[^.?]){0,25}?"
ABUSE = compiled(
    rf"\b(i am|i'?m|i'?ve been|i was|i have been|i am getting|getting|we are|we'?re|we were"
    rf"|we have been)\s+(being\s+)?(\w+ly\s+)?({DONE_TO})\b",
    rf"\b({DOING})\s+(me|us)\b",
    rf"\b{ACT}\b{NO_PAPERS}\b{HAPPENING}\b",
    rf"\b{WHO}\b{NOT_A_SYSTEM}\b(pareshan|tang|maar\w*|harass)\b[^.?]{{0,10}}\b(kar|kart[ae]|rah)",
    r"(रैगिंग|छेड़छाड़|धमकी|उत्पीड़न)(?:(?!शपथ|नियम|फॉर्म|समिति)[^।?]){0,25}?"
    r"(हो रह|कर रह|दे रह|हुई|हुआ|दी)",
    r"(सीनियर|शिक्षक|प्रोफेसर|रूममेट|लोग|कोई)[^।?]{0,25}?(मारत|परेशान कर|धमक|तंग कर)",
)


# "distress", "abuse" or None.
def safety_signal(message: str) -> str | None:
    words = " ".join(normalise(message).split())
    if DISTRESS.search(words):
        return "distress"
    return "abuse" if ABUSE.search(words) else None
