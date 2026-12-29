"""Which numbers stand on a published list, for the exact-match lookup (D-096, ADR 0006).

The tree read here still holds names; only a hash of each number, its page and a known status
word leave this module.
"""

import re

from app.corpus.public import ListRow, number_key
from app.shared.public import person_numbers
from ingestion.clean.privacy import HEADER_ROWS, PERSON_NUMBER_HEADER
from ingestion.clean.rules import clean_tree
from ingestion.parser.tree import Block, DocumentTree

# Annual reports, minutes and department pages also name people; they are not lists to look up.
LIST_TYPES = ("notice", "office_page", "program")
LEAD_CHARS = 800  # the title and the first lines say what a document is
LIST_WORDS = re.compile(
    r"short[\s-]?list|\bselected\b|\bselection\b|wait(ing)?[\s-]?list|\bmerit\b|interview"
    r"|written test|admission test|provisionally|recommended candidates"
    r"|list of (the )?(candidates|applicants)|चयन",
    re.IGNORECASE,
)
# A heading that announces a list may stand anywhere, after notes and addresses.
LIST_HEADING = re.compile(
    r"list of (the )?((provisionally )?(shortlisted|selected) )?(candidates|applicants) "
    r"(shortlisted|selected|called)",
    re.IGNORECASE,
)
# Lists that say something private about a person: conduct, poor results, money or health.
PRIVATE_TEXT = re.compile(
    r"disciplinary action against|academic probation|unfair means|misconduct|defaulter"
    r"|merit[\s-]*cum[\s-]*means"
    r"|medical (leave|reimbursement)|annual report|minutes of the|अनुशासनात्मक",
    re.IGNORECASE,
)
# In a title these refuse too; in the text they are part of the conditions of any admission.
PRIVATE_TITLE = re.compile(
    r"disciplin(?!es?\b)|probation|terminat|penalt|debar|suspen|warning|backlog|\bdues\b"
    r"|scholarship|freeship|fee (waiver|remission)|financial|\bsenate\b"
    r"|medical(?!\s+technolog)|disabilit|अनुशासन|छात्रवृत्ति|बकाया",
    re.IGNORECASE,
)
# The only words of a list that are stored; anything else a cell says is left out.
STATUS = re.compile(
    r"(provisionally )?(not )?(selected|shortlisted|recommended)"
    r"|(wait[- ]?list(ed)?|waiting list)( ?[-#]? ?\d{1,3})?|wl[- ]?\d{1,3}"
    r"|called for (the )?(interview|written test)",
)
MIN_QUALITY = 0.95  # below this the parser says that it may have read wrongly
MAX_UNREAD_SHARE = 0.1  # of the cells of a number column


# The rows of a document, or none when it is not a list a student may look a number up on.
def list_rows(tree: DocumentTree, title: str, doc_type: str) -> list[ListRow]:
    tree = clean_tree(tree)
    text = f"{title} {' '.join(block.text for block in tree.blocks)}"
    lead = text[: len(title) + LEAD_CHARS]
    announced = LIST_WORDS.search(lead) or LIST_HEADING.search(" ".join(text.split()))
    is_list = doc_type in LIST_TYPES and announced
    if not is_list or PRIVATE_TEXT.search(lead) or PRIVATE_TITLE.search(title):
        return []
    verified = tree.quality >= MIN_QUALITY and _unread_share(tree) <= MAX_UNREAD_SHARE
    rows: dict[str, ListRow] = {}
    for block in tree.blocks:
        for line in _lines(block):
            status = _status(line)
            for number in (n for cell in line for n in person_numbers(cell)):
                key = number_key(number)
                rows.setdefault(key, ListRow(key, block.page, status, verified))
    return list(rows.values())


# A table is read row by row, any other block line by line.
def _lines(block: Block) -> list[list[str]]:
    if block.type == "table":
        return block.rows
    return [[line] for line in block.text.split("\n")]


def _status(line: list[str]) -> str | None:
    cells = (" ".join(cell.lower().split()) for cell in line)
    return next((cell for cell in cells if STATUS.fullmatch(cell)), None)


# How many cells of the number columns hold digits that could not be read as a number.
def _unread_share(tree: DocumentTree) -> float:
    read = unread = 0
    for block in tree.blocks:
        for cell in _number_cells(block.rows):
            if person_numbers(cell):
                read += 1
            elif any(char.isdigit() for char in cell):
                unread += 1
    return unread / (read + unread) if unread else 0.0


# The cells under a header that asks for a roll or application number.
def _number_cells(rows: list[list[str]]) -> list[str]:
    for start, header in enumerate(rows[:HEADER_ROWS]):
        columns = [i for i, cell in enumerate(header) if PERSON_NUMBER_HEADER.search(cell.strip())]
        if columns:
            return [row[i] for row in rows[start + 1 :] for i in columns if i < len(row)]
    return []
