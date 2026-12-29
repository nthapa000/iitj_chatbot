"""Cut the text of a long section into pieces (DESIGN section 13: ~300 tokens, split above 450).

A unit is a paragraph or one line of a list. Cuts fall between units; only a single paragraph
that is too long is cut between sentences.
"""

import re

TARGET_TOKENS = 300
MAX_TOKENS = 450
MIN_TOKENS = 80
MAX_OVERLAP_TOKENS = 150  # a longer sentence is not repeated in the next piece


class Unit(str):
    """A paragraph or line that knows where it stands, so a chunk can name its page."""

    def __new__(cls, text: str, page: int = 1, bbox: list[float] | None = None) -> "Unit":
        unit = super().__new__(cls, text)
        unit.page, unit.bbox = page, bbox
        return unit


# The line that introduces a list: it ends with a colon, or "following" and a few words.
INTRODUCES = re.compile(r"(:-?|\bfollowing( \w+){0,3}:?)\s*$", re.IGNORECASE)
ALTERNATIVE = re.compile(r"^\s*(or|and)\b", re.IGNORECASE)
LIST_ITEM = re.compile(r"^\s*([•▪●◦*-]|\(?([a-z]{1,4}|\d{1,2})\)|[a-z]\.\s|\d{1,2}\.\s)")
SENTENCE_END = re.compile(r"(?<=[.!?।;])\s+")


# A simple estimate without a tokenizer: 4 Latin or 2 Devanagari characters make a token.
def estimate_tokens(text: str) -> int:
    devanagari = sum("ऀ" <= char <= "ॿ" for char in text)
    return (len(text) - devanagari) // 4 + devanagari // 2


def _size(units: list[str]) -> int:
    return estimate_tokens(" ".join(units))


# A paragraph above the limit becomes its sentences; a single huge sentence is cut by words.
def _sentences(unit: str) -> list[str]:
    parts = []
    for sentence in SENTENCE_END.split(unit):
        while estimate_tokens(sentence) > MAX_TOKENS:
            width = len(sentence) * MAX_TOKENS // estimate_tokens(sentence)
            cut = sentence.rfind(" ", 0, width)
            cut = cut if cut > 0 else width
            parts.append(sentence[:cut])
            sentence = sentence[cut:].strip()
        parts.append(sentence)
    return parts


# What the next piece starts with: the introduction of a list that goes on, or the last sentence.
def _carried(piece: list[str], following: str, from_sentences: bool) -> list[str]:
    if from_sentences:  # overlap one sentence, unless it is a long one
        return [unit for unit in piece[-1:] if estimate_tokens(unit) <= MAX_OVERLAP_TOKENS]
    goes_on = LIST_ITEM.match(following) or ALTERNATIVE.match(following)
    if not (goes_on or (piece and ALTERNATIVE.match(piece[-1]))):  # also right after an "Or"
        return []
    intro = [unit for unit in piece if INTRODUCES.search(unit) and not LIST_ITEM.match(unit)]
    return intro[-1:]


# `room` is what every piece already holds, such as the header of a table.
def split_units(units: list[str], room: int = 0) -> list[list[str]]:
    if _size(units) + room <= MAX_TOKENS:
        return [units]
    is_one_paragraph = len(units) == 1
    units = [part for unit in units for part in _split_long(unit)]
    pieces, piece, new = [], [], 0
    for unit in units:
        # A line that starts in small letters goes on the sentence before it.
        goes_on = unit[:1].islower() and not LIST_ITEM.match(unit)
        is_long = _size(piece) >= TARGET_TOKENS - room and not goes_on
        is_full = is_long or _size([*piece, unit]) > MAX_TOKENS - room
        if new and is_full:
            pieces.append(piece)
            piece, new = _carried(piece, unit, is_one_paragraph), 0
        piece.append(unit)
        new += 1
    if pieces and _size(piece[-new:]) < MIN_TOKENS:
        pieces[-1] += piece[-new:]
    else:
        pieces.append(piece)
    return pieces


def _split_long(unit: str) -> list[str]:
    if estimate_tokens(unit) <= MAX_TOKENS:
        return [unit]
    if not isinstance(unit, Unit):
        return _sentences(unit)
    return [Unit(part, unit.page, unit.bbox) for part in _sentences(unit)]
