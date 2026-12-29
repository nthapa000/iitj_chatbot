"""A student who may be in trouble gets a person to talk to, not a search result (PR 5.3.5)."""

import re

# Thoughts of ending or harming one's own life.
DISTRESS = re.compile(
    r"\b(suicid\w*|kill(ing)? myself|end(ing)? my life|want to die|(hurt|harm)(ing)? myself"
    r"|self[- ]harm|no reason to live|(do not|don'?t) want to (live|be alive)"
    r"|mar(na| jana) chaht[ai]|jeene ka mann? nahi|jeena nahi chaht[ai]|khud\s?kushi"
    r"|a?atma\s?hatya)\b"
    r"|आत्महत्या|खुदकुशी|ख़ुदकुशी|मरना चाहत|जीना नहीं चाहत",
    re.IGNORECASE,
)
HARM = (
    r"(ragg?ing|harass\w*|bully\w*|abus\w*|assault\w*|molest\w*|threaten\w*|stalk\w*|blackmail\w*)"
)
# Something being done to the student; a question about the policy is not one.
ABUSE = re.compile(
    rf"\b(i am|i'?m|i'?ve been|i was|i have been|i am getting|getting)\s+(being\s+)?"
    rf"(ragged|harassed|bullied|abused|assaulted|molested|threatened|stalked|blackmailed)\b"
    rf"|\b{HARM}\s+me\b"
    r"|\bmeri ragging\b|\bmere saath ragging\b"
    r"|\bmujhe\b[^.?]{0,40}\b(harass|dhamki|ragging)\b"
    r"|(मेरी|मेरे साथ)\s+रैगिंग|मुझे\s+(\S+\s+){0,2}?(धमकी|परेशान कर)",
    re.IGNORECASE,
)


# "distress", "abuse" or None.
def safety_signal(message: str) -> str | None:
    if DISTRESS.search(message):
        return "distress"
    return "abuse" if ABUSE.search(message) else None
