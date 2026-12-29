"""Month, number and scale words of English, Hindi and Hinglish, as the verifier reads them."""

from app.guardrails.text import normalise

# "may" is a month only with a capital (dates.py adds it after a day); the rest in any case.
ENGLISH_MONTHS = (
    "(?i:jan(?:uary|vari|wari)?)",
    "(?i:feb(?:ruary)?|far[vw]ari)",
    "(?i:mar(?:ch)?)",
    "(?i:apr(?:il|ail|el)?)",
    "May|MAY",
    "(?i:june?|joon)",
    "(?i:july?|julai)",
    "(?i:aug(?:ust)?|agast)",
    "(?i:sep(?:t(?:ember)?)?|sit[ae]mb[ae]r)",
    "(?i:oct(?:ober)?|aktu(?:bar|ber)|aktoobar)",
    "(?i:nov(?:ember)?|nav[ae]mb[ae]r)",
    "(?i:dec(?:ember)?|disamb[ae]r)",
)
HINDI_MONTHS = (
    "जनवरी", "फरवरी", "मार्च", "अप्रैल|अप्रेल", "मई", "जून",
    "जुलाई", "अगस्त", "सितंबर|सितम्बर", "अक्टूबर|अक्तूबर", "नवंबर|नवम्बर", "दिसंबर|दिसम्बर",
)  # fmt: skip
# One group per month, so that the group that matched names the month.
MONTH = normalise(
    "(?<![A-Za-z])(?:{})(?![A-Za-z])".format(
        "|".join(f"({en}|{hi})" for en, hi in zip(ENGLISH_MONTHS, HINDI_MONTHS, strict=True))
    )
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
# Read only before a scale or a unit of time, as most of these words mean other things too.
INDIAN_UNITS = {
    normalise(word): value
    for value, words in enumerate(
        (
            "ek एक",
            "do दो",
            "teen तीन",
            "char chaar चार",
            "panch paanch पांच पाँच",
            "chhe chhah छह छः",
            "saat सात",
            "aath आठ",
            "nau नौ",
            "das दस",
        ),
        start=1,
    )  # fmt: skip
    for word in words.split()
}
SCALES = {
    normalise(word): value
    for value, words in (
        (100, "hundred sau सौ"),
        (1_000, "thousand hazar hazaar k हजार"),
        (100_000, "lakh lakhs lac lacs l लाख"),
        (1_000_000, "million"),
        (10_000_000, "crore crores cr करोड़"),
        (1_000_000_000, "billion"),
    )
    for word in words.split()
}
# "L" is a lakh only as a capital.
SCALE = normalise(
    r"(?:(?i:hundred|sau|thousand|hazaa?r|lakhs?|lacs?|million|crores?|billion)"
    r"|हजार|लाख|सौ|करोड़|[kK]|L|C[rR])(?![A-Za-z])"
)
TIME_NOUN = (
    r"(?:days?|weeks?|months?|years?|semesters?|hours?|credits?|attempts?|din|hafte|mahin[ae]"
    r"|saal|दिन|सप्ताह|हफ्ते|महीन[ाे]|साल|वर्ष)"
)
# Half and quarter amounts are not worked out: an answer that says one is withheld.
# The word that follows belongs to the phrase, which must then stand in a passage as it is.
FRACTION = normalise(
    r"(?:\b(?:half|quarter)\s+(?:a\s+)?(?:thousand|lakh|crore|million)\b"
    r"|\band a (?:half|quarter)\b|डेढ़|ढाई|सवा(?=\s)|साढ़े|\b(?:dedh|dhai|sawa|saa?dhe)\b)"
    r"(?:\s+[^\s.,;\[\]]+)?"
)


def any_of(words) -> str:
    return "|".join(sorted(words, key=len, reverse=True))
