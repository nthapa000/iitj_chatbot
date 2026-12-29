"""Keyword vectors in the BM25 manner, for English, Hindi and Hinglish (DESIGN section 9.2).

A passage gets its term weights when it is indexed; a question gets the inverse document frequency
of its terms when it is asked. Both are cut into tokens here, so they always agree.
"""

import hashlib
import math
import re
import unicodedata
from collections import Counter

# Size of the sparse column; a token is hashed to one of these dimensions.
DIMENSIONS = 1_000_000_000
# The usual BM25 constants: how fast repeats stop counting, and how much length matters.
K1 = 1.2
B = 0.75
# Words in an average passage: the median of the 39,112 chunks of 2026-12-29 was 174.
# Fixed, so a passage gets the same weights whatever else is in the index.
AVG_TERMS = 165

# Hindi digits and the other dashes are read as the plain ones; invisible joiners are dropped.
PLAIN = str.maketrans("०१२३४५६७८९\u2010\u2011\u2013", "0123456789---", "\u200c\u200d")
# Text taken from a PDF often repeats a vowel sign or the dot above: "जोोधपुर" is जोधपुर.
REPEATED_SIGN = re.compile(r"([\u0902\u093e-\u094c])\1+")
# Words of a question that say nothing and are in most passages (English, Hinglish, Hindi).
# They stay in the passages; "no", "it" and "may" are left out of this list on purpose.
STOP_WORDS = frozenset(
    """a an and are as at be by can could did do does for from how i if in is me my of on or
    our should that the there these this those to was we were what when where which who will
    with would you your
    aur hai hain ka kab kahan kaise ke ki kitna kitne kitni ko kya liye mein mera mere meri mujhe
    par se
    और का कब कहाँ कहां कितना कितने कितनी की के कैसे को क्या क्यों था थी थे पर में मेरा मेरी मेरे
    मुझे लिए से है हैं""".split()
)
# "M. Tech", "B Tech", "M-Des", "M.Sc" all name a degree: one token each.
DEGREE = re.compile(r"\b([mb])\.?[\s-]*(tech|des|sc)\b")
DOCTORATE = re.compile(r"\bph\.?\s*d\b")
# Other dotted short forms: "m.b.a." and "e.g." lose their dots.
SHORT_FORM = re.compile(r"\b([a-z]{1,2})\.(?=[a-z])")
# The comma in "1,00,000" is not a separator; the one in "1,2,3" is.
THOUSANDS = re.compile(r"(?<=\d),(?=\d{2,3}\b)")
# A number with its parts, or a run of letters and digits. Devanagari vowel signs are not
# "letters" to Python, so their block is named; the danda (U+0964, U+0965) is left out.
TOKEN = re.compile(r"\d+(?:[.\-/:]\d+)+|(?:[^\W_]|[ऀ-ॣॱ-ॿ])+")


# The tokens of a text, in order.
def tokenize(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).casefold().translate(PLAIN)
    text = REPEATED_SIGN.sub(r"\1", text)
    text = DOCTORATE.sub("phd", DEGREE.sub(r"\1\2", text))
    text = THOUSANDS.sub("", SHORT_FORM.sub(r"\1", text))
    return TOKEN.findall(text)


# The dimension of a token: the same in every process and every run.
def term_id(token: str) -> int:
    digest = hashlib.sha1(token.encode(), usedforsecurity=False).digest()
    return int.from_bytes(digest[:8], "big") % DIMENSIONS + 1


# The term weights of a passage: repeats count less and less, long passages a little less.
def passage_weights(text: str) -> dict[int, float]:
    counts = Counter(term_id(token) for token in tokenize(text))
    length = sum(counts.values())
    norm = K1 * (1 - B + B * length / AVG_TERMS)
    return {term: tf * (K1 + 1) / (tf + norm) for term, tf in counts.items()}


# The distinct terms of a question, without the words that would match almost everything.
def query_terms(text: str) -> list[int]:
    words = (token for token in tokenize(text) if token not in STOP_WORDS)
    return list(dict.fromkeys(term_id(token) for token in words))


# How much a term says: more the fewer of the `total` passages hold it (never negative).
def idf(total: int, holding: int) -> float:
    return math.log(1 + (total - holding + 0.5) / (holding + 0.5))


# The text form pgvector reads a sparse vector from.
def sparsevec(weights: dict[int, float]) -> str:
    pairs = ",".join(f"{term}:{round(weight, 4)}" for term, weight in sorted(weights.items()))
    return f"{{{pairs}}}/{DIMENSIONS}"
