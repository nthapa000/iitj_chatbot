"""One spelling of a text before any rule reads it: keyboards write the same in many ways."""

import re
import unicodedata

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# The dot under a Hindi letter (फ़, ज़), which is typed or left out at will.
NUKTA = "़"
UNSEEN = re.compile("[\u200b-\u200f\u2060\ufeff]")


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace(NUKTA, "")
    text = UNSEEN.sub("", text).replace("’", "'").replace("‘", "'").replace("⁄", "/")
    return text.translate(DEVANAGARI_DIGITS)
