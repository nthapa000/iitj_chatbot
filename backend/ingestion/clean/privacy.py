"""Remove personal data from a document: student lists lose their rows, the rest is masked."""

import re

from app.corpus.public import url_key
from app.shared.public import ROLL_SHAPE, mask
from ingestion.clean.rules import clean_tree
from ingestion.parser.tree import Block, DocumentTree

HIDDEN_ROWS = "Names and numbers are not shown here; see the official document."
# Students in distress must see the numbers of the counsellors and of the hospitals.
PAGES_WITH_PHONES = {
    f"iitj.ac.in/{page}"
    for language in ("en", "hi")
    for page in (
        f"iswc/{language}/counselling-team",
        f"health-center/{language}/empanelled-hospitals",
    )
}

# A header cell that ends with the number of a person, or names a person. OCR drops spaces.
PERSON_NUMBER_HEADER = re.compile(
    r"\b((roll|app|appl|application|registration|regn?|enrol?lment)[\s.\-]*(ref\.?\s*)?"
    r"(nos?|number|id)|student\s*id)\b[\s.:*]*((\(|/|as per|roll|appl).*)?$"
    r"|आवेदन\s*(संख्या|क्रमांक|आई)|अनुक्रमांक|रोल\s*(नंबर|संख्या|नं)",
    re.IGNORECASE,
)
PERSON_NAME_HEADER = re.compile(
    r"(student|candidate|applicant)\W{0,2}s?\W{0,2}\s*name"
    r"|names?\s*of\s*(the\s*)?(selected\s*|shortlisted\s*)?(student|candidate|applicant)"
    r"|(father|husband)\W{0,2}s?\W{0,2}\s*name"
    r"|(छात्र|विद्यार्थी|अभ्यर्थी|पिता)\s*का\s*नाम",
    re.IGNORECASE,
)
# A longer cell is a sentence, unless the parser glued a whole header row into its first cell.
MAX_HEADER_CHARS = 60
GLUED_HEADER = re.compile(r"\s*(student name|छात्र का नाम)", re.IGNORECASE)
HEADER_ROWS = 2  # the first row can be a title over the whole table
# Companies and patents are no persons, and the institute announces every thesis defence itself.
NOT_A_LIST = re.compile(
    r"dpiit|start-?up|patent|title of (the )?(ph\.?\s?d\.?\s)?thesis|thesis title"
    r"|date of (thesis )?defen[cs]e|thesis defen[cs]e date",
    re.IGNORECASE,
)
# A row that starts or ends with a number is a line of a form or a schedule, not a header.
NUMBER = re.compile(r"\s*\d+\s*(\([a-z]\))?\.?\s*")
# The answer "nobody was selected" stays in a list of persons.
NOBODY = re.compile(
    r"\b(no|none)\b.{0,30}\b(candidates?|one|selected|found|suitable)\b|\bNFS\b", re.I
)
MIN_LIST_ROWS = 3  # so many rows with a number, and half of all rows, make a list without a header
MIN_LIST_NUMBERS = 3  # so many numbers in one paragraph make a list too

PERSON_NUMBER = re.compile(r"\[(ROLL_NO|APPLICATION_NO|STUDENT)\]")
# Two to four capitalised words beside a roll number, or fewer after "Ms." or before a bracket.
# Every repeat is limited, because a document may hold any text and the worker must not hang.
WORD = r"[A-Z](?:[^\W\d]|[.']){0,30}"
ROLL = rf"(?<![A-Za-z0-9])(?i:{ROLL_SHAPE})(?![A-Za-z0-9]|\s?@)"
NAME_AND_ROLL = re.compile(
    rf"(?<![\w.'])(?:(?:Mr|Ms|Mrs|Miss|Dr)\.?\s{{1,3}}{WORD}(?:\s{{1,3}}{WORD}){{0,3}}"
    rf"|{WORD}(?:\s{{1,3}}{WORD}){{1,3}}|{WORD}(?=\s?\())[\s,(:_–-]{{0,5}}"
    rf"(?:Roll\s{{0,3}}(?:No|Number)?\.?\s{{0,3}}[:–-]?\s{{0,3}})?{ROLL}\)?"
    rf"|{ROLL}[\s,:_–-]{{1,5}}{WORD}(?:\s{{1,3}}{WORD}){{1,3}}(?!\w)"
)

# Addresses are written out against robots ("name[at]iitj[dot]ac[dot]in"); students must read them.
AT = re.compile(r"\s{0,3}[\[(]at[\])]\s{0,3}(?=[\w-]{1,60}\s{0,3}(?:\.|[\[(]dot))", re.I)
DOT = re.compile(r"\s{0,3}[\[(]dot[\])]\s{0,3}", re.I)
# OCR reads "@ gmail.com" and loses a letter of the institute's domain.
SPACE_AFTER_AT = re.compile(r"@\s(?=[\w-]{1,60}\.\w)")
MISREAD_DOMAIN = re.compile(r"@((?:[\w-]{1,60}\.){0,3})itj\.ac\.in\b", re.I)


# What the index may hold of a stored tree: no noise and no personal data. Every reader that
# passes text on (chunks, embeddings, models) starts here and not from the stored tree.
def tree_for_index(tree: DocumentTree, url: str) -> DocumentTree:
    return scrub_tree(clean_tree(tree), url)


# The document without personal data; doing it twice gives the same document.
def scrub_tree(tree: DocumentTree, url: str) -> DocumentTree:
    keep_phones = url_key(url) in PAGES_WITH_PHONES
    blocks = [_scrub_block(block, keep_phones) for block in tree.blocks]
    return tree.model_copy(update={"blocks": blocks})


def _scrub_block(block: Block, keep_phones: bool) -> Block:
    if block.type != "table":
        text = _scrub_text(block.text, keep_phones)
        is_list = len(PERSON_NUMBER.findall(text)) >= MIN_LIST_NUMBERS
        return block.model_copy(update={"text": HIDDEN_ROWS if is_list else text})
    rows = [[_scrub_text(cell, keep_phones) for cell in row] for row in block.rows]
    rows = _hide_persons(rows)
    text = "\n".join(" | ".join(row) for row in rows)
    return block.model_copy(update={"rows": rows, "text": text})


def _scrub_text(text: str, keep_phones: bool) -> str:
    text = text.replace("\x00", "")  # some PDFs hold it; Postgres cannot store it
    text = DOT.sub(".", AT.sub("@", text.replace("\\_", "_")))
    text = MISREAD_DOMAIN.sub(r"@\1iitj.ac.in", SPACE_AFTER_AT.sub("@", text))
    return mask(NAME_AND_ROLL.sub("[STUDENT]", text), keep_phones=keep_phones)


# A list of students keeps its header; another table loses only the rows that name a student.
def _hide_persons(rows: list[list[str]]) -> list[list[str]]:
    header = _person_header(rows)
    if header is not None:
        nobody = [row for row in rows[header + 1 :] if _says_nobody(row)]
        is_hidden = len(rows) > header + 1 + len(nobody)
        return [*rows[: header + 1], *nobody, *([[HIDDEN_ROWS]] if is_hidden else [])]
    others = [row for row in rows if not any(PERSON_NUMBER.search(cell) for cell in row)]
    hidden = len(rows) - len(others)
    if hidden == 0:
        return rows
    if hidden >= MIN_LIST_ROWS and hidden * 2 >= len(rows) - HEADER_ROWS:
        return [[HIDDEN_ROWS]]
    return [*others, [HIDDEN_ROWS]]


# The index of the row whose cells say that this is a list of persons.
def _person_header(rows: list[list[str]]) -> int | None:
    for index, row in enumerate(rows[:HEADER_ROWS]):
        if any(NOT_A_LIST.search(cell) for cell in row):
            return None
        if row and not NUMBER.fullmatch(row[0]) and not NUMBER.fullmatch(row[-1]):
            if any(_names_a_person(cell) for cell in row):
                return index
    return None


def _names_a_person(cell: str) -> bool:
    if len(cell) > MAX_HEADER_CHARS:
        return bool(GLUED_HEADER.match(cell))
    return bool(PERSON_NUMBER_HEADER.search(cell) or PERSON_NAME_HEADER.search(cell))


# Every cell says that nobody was selected, or is empty or a number: no person is in the row.
def _says_nobody(row: list[str]) -> bool:
    texts = [cell for cell in row if cell.strip() and not NUMBER.fullmatch(cell)]
    return bool(texts) and all(NOBODY.search(cell) for cell in texts)
