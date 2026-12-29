"""Month and number words of English and Hindi, as the verifier reads them."""

import re

# "may" is a month only when written with a capital; the rest in any case.
ENGLISH_MONTHS = (
    "(?i:jan(?:uary)?)",
    "(?i:feb(?:ruary)?)",
    "(?i:mar(?:ch)?)",
    "(?i:apr(?:il)?)",
    "May|MAY",
    "(?i:june?)",
    "(?i:july?)",
    "(?i:aug(?:ust)?)",
    "(?i:sep(?:t(?:ember)?)?)",
    "(?i:oct(?:ober)?)",
    "(?i:nov(?:ember)?)",
    "(?i:dec(?:ember)?)",
)
HINDI_MONTHS = (
    "जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून",
    "जुलाई", "अगस्त", "सितंबर|सितम्बर", "अक्टूबर", "नवंबर|नवम्बर", "दिसंबर|दिसम्बर",
)  # fmt: skip
# One group per month, so that the group that matched names the month.
MONTH = "(?<![A-Za-z])(?:{})(?![A-Za-z])".format(
    "|".join(f"({en}|{hi})" for en, hi in zip(ENGLISH_MONTHS, HINDI_MONTHS, strict=True))
)

UNITS = {
    word: value
    for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen".split()
    )
}
TENS = {
    word: value * 10
    for value, word in enumerate(
        "twenty thirty forty fifty sixty seventy eighty ninety".split(), start=2
    )
}
ORDINALS = {
    word: value
    for value, word in enumerate(
        "first second third fourth fifth sixth seventh eighth ninth tenth".split(), start=1
    )
}
MULTIPLIERS = {
    "thousand": 1_000,
    "हज़ार": 1_000,
    "हजार": 1_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "लाख": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "करोड़": 10_000_000,
}


def any_of(words) -> str:
    return "|".join(sorted(words, key=len, reverse=True))


# "hundred", "two hundred", "seventy-five", "seventy five", "twelve".
NUMBER_WORDS = re.compile(
    rf"\b(?:(?:({any_of(UNITS)}|a)\s+)?(hundred)"
    rf"|({any_of(TENS)})(?:[\s-]+({any_of(list(UNITS)[1:10])}))?"
    rf"|({any_of(UNITS)}))\b",
    re.IGNORECASE,
)
ORDINAL_WORDS = re.compile(rf"\b({any_of(ORDINALS)})\b", re.IGNORECASE)
