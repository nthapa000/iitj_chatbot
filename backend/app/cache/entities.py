"""The words that must match before an answer serves a near question (C13, p60).

Every word that is not filler counts, in its order: "add a course" is not "drop a course", and
"MTech to PhD" is not "PhD to MTech". Strict on purpose, until E9 has measured how far it can be
loosened.
"""

import re

WORD = re.compile(r"[0-9a-z\u0900-\u0963\u0966-\u097f]+(?:\.[0-9]+)?")
# Words that change how a question sounds and not what it asks.
FILLER = frozenset(
    "a an the is am are was be do does did i me my you your we it this that there how what which "
    "can could would should will shall may might to of for in on at and please pls plz kindly "
    "tell know get about any way much many need needed sir madam "
    "kya hai hain ka ki ke ko mein me se par kaise mujhe mera batao bataiye bataye karein kare "
    "hota hoti "
    "क्या है हैं के की का को में से पर कैसे मुझे मेरा बताएं बताइए कृपया करें कर होता होती".split()
)


def entities_of(question: str) -> list[str]:
    return [word for word in WORD.findall(question.lower()) if word not in FILLER]
