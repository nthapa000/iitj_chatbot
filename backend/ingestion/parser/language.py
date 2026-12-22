"""Which language a block of text is in: Hindi (Devanagari script) or English (Latin script)."""

HINDI_SHARE_THRESHOLD = 0.5  # more than half of the letters in Devanagari means Hindi
DEVANAGARI_FIRST = "\u0900"
DEVANAGARI_LAST = "\u097f"


# "hi" when most letters are Devanagari, otherwise "en" (Hinglish is Latin script, so "en").
def detect_language(text: str) -> str:
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return "en"
    hindi = sum(1 for char in letters if DEVANAGARI_FIRST <= char <= DEVANAGARI_LAST)
    return "hi" if hindi / len(letters) > HINDI_SHARE_THRESHOLD else "en"
