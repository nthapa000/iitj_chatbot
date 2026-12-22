"""Kruti Dev to Unicode. Old Hindi PDFs draw Devanagari shapes with Kruti Dev fonts, so text
extraction returns Latin letters ("Hkkjrh;" for "भारतीय"). We map them back, per span.

The table was checked against strings read from the crawled PDFs (see the tests). ASCII digits are
kept, so numbers in Hindi text still match the source. Letters we do not know stay as they are.
"""

import re

KRUTI_FONT = re.compile(r"kruti", re.IGNORECASE)
REPH = "\ue000"  # placeholder: "Z" is typed after the letter but shown before it
LONGEST_KEY = 3

# Consonants: the "k" forms are the full letter, the plain form is the half letter.
CONSONANTS = {
    "d": "क", "D": "क्", "[k": "ख", "[": "ख्", "x": "ग", "X": "ग्", "?k": "घ", "?": "घ्",
    "³": "ङ", "p": "च", "P": "च्", "N": "छ", "t": "ज", "T": "ज्", ">": "झ", "÷": "झ्",
    "¥": "ञ", "V": "ट", "B": "ठ", "M": "ड", "<": "ढ", ".k": "ण", ".": "ण्", "r": "त",
    "R": "त्", "Fk": "थ", "F": "थ्", "n": "द", "/k": "ध", "/": "ध्", "èk": "ध", "è": "ध्",
    "u": "न", "U": "न्", "i": "प", "I": "प्", "Q": "फ", "¶": "फ्", "c": "ब", "C": "ब्",
    "Hk": "भ", "H": "भ्", "e": "म", "E": "म्", ";": "य", "¸": "य्", "j": "र", "y": "ल",
    "Y": "ल्", "o": "व", "O": "व्", "'k": "श", "'": "श्", '"k': "ष", '"': "ष्",
    "\u201ck": "श", "\u201c": "श्", "\u201dk": "श", "\u201d": "श्", "\u2018k": "श",
    "\u2018": "श्", "\u2019k": "ष", "\u2019": "ष्", "l": "स", "L": "स्", "g": "ह",
}  # fmt: skip
# Conjuncts that have their own key.
CONJUNCTS = {
    "{k": "क्ष", "{": "क्ष्", "K": "ज्ञ", "J": "श्र", "=": "त्र", "«": "त्र्", "|": "द्य",
    "}": "द्व", "ç": "प्र", "Á": "प्र", "Ø": "क्र", "ª": "्र", "z": "्र", "æ": "द्र",
    "Ù": "त्त", "ä": "क्त", "í": "द्द", "Ì": "द्द", "ì": "ड्ड", "Í": "ट्ट", "î": "्य",
    "á": "ह्य", "ã": "ह्म", "ë": "ट्ठ", "é": "न्न", "–": "दृ", "—": "कृ",
}  # fmt: skip
VOWELS = {
    "vkS": "औ", "vks": "ओ", "vk": "आ", "v\u201a": "ऑ", "v": "अ", "bZ": "ई", "b": "इ", "m": "उ",
    "Å": "ऊ", ",s": "ऐ", ",": "ए", "_": "ऋ",
}  # fmt: skip
# Vowel signs and marks; "f" (short i) is moved by `_move_short_i`, "Z" by `_move_reph`.
SIGNS = {
    "ks": "ो", "kS": "ौ", "k": "ा", "h": "ी", "q": "ु", "w": "ू", "s": "े", "S": "ै", "f": "ि",
    "a": "ं", "¡": "ँ", "%": "ः", "`": "ृ", "~": "्", "\u201a": "ॉ", "Z": REPH,
}  # fmt: skip
PUNCTUATION = {
    "¼": "(", "½": ")", "]": ",", "@": "/", "A": "।", "&": "-", "^": "\u2018", "*": "\u2019",
    "Þ": "\u201c", "ß": "\u201d",
}  # fmt: skip
TABLE = {**CONSONANTS, **CONJUNCTS, **VOWELS, **SIGNS, **PUNCTUATION}

CONSONANT = "[\u0915-\u0939\u0958-\u095f]"
CLUSTER = f"(?:{CONSONANT}\u094d)*{CONSONANT}"
VOWEL_SIGNS = "[\u093e-\u094c\u0902\u0901\u0949]"
SHORT_I_BEFORE_CLUSTER = re.compile(f"\u093f({CLUSTER})")
CLUSTER_BEFORE_REPH = re.compile(f"({CLUSTER}{VOWEL_SIGNS}*){REPH}")


# True for a font name like "ABCDEE+Kruti Dev 010" (the only legacy Hindi font family we convert).
def is_legacy_font(font_name: str) -> bool:
    return bool(KRUTI_FONT.search(font_name))


# Convert text typed in a Kruti Dev font into Unicode Devanagari.
def kruti_dev_to_unicode(text: str) -> str:
    return _move_reph(_move_short_i(_map_letters(text)))


# Longest key first, so "Hk" is one letter and "vks" is one vowel; unknown characters stay.
def _map_letters(text: str) -> str:
    result, position = [], 0
    while position < len(text):
        for length in range(LONGEST_KEY, 0, -1):
            piece = text[position : position + length]
            if piece in TABLE:
                result.append(TABLE[piece])
                position += length
                break
        else:
            result.append(text[position])
            position += 1
    return "".join(result)


# The short "i" sign is typed before its letter but belongs after the whole letter cluster.
def _move_short_i(text: str) -> str:
    return SHORT_I_BEFORE_CLUSTER.sub(lambda match: match.group(1) + "\u093f", text)


# Reph (the "r" above a letter) is typed after the letter and its signs, and goes before them.
def _move_reph(text: str) -> str:
    return CLUSTER_BEFORE_REPH.sub(lambda match: "र्" + match.group(1), text)
