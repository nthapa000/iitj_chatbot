"""Tables as text: whole rows with their header, and single rows for tables of money.

The parser copies a merged cell into every position it covers, and its `header_rows` is often
wrong, so only plain cases get rows of their own.
"""

import re

from ingestion.chunking.split import estimate_tokens, split_units
from ingestion.parser.tree import Block

LETTER = re.compile(r"[^\W\d_]")
MIN_MERGED_CHARS = 40  # a shorter equal neighbour is a real value, such as two equal fees
MAX_CELL_CHARS = 300  # a longer cell is prose: the table is only there for the layout
MAX_VALUE_CHARS = 150  # the longest cell of a row that can stand alone
# The words in front of the title on a course card, as the parser gives them.
TITLE_LABELS = (
    "title",
    "course title",
    "title department",
    "course title department",
    "title department offered for",
)
# Heads of columns in lists of courses; "Course Title | Description" names no course.
COLUMN_NAMES = (
    "category",
    "code",
    "course code",
    "course no",
    "course number",
    "credit",
    "credits",
    "department",
    "description",
    "number",
    "type",
)
# A row that names a department or a term starts another group, even when it is cut into cells.
GROUP_WORDS = re.compile(r"(department|school|centre|semester)\b", re.IGNORECASE)
CARD_WORDS = re.compile(r"l-t-p|\bltp\b|\bnumber\b|course no", re.IGNORECASE)
CARD_ROWS = 3  # the title stands in one of the first rows
MAX_HEADER_TOKENS = 150  # a longer first row is text, not a header to repeat
MAX_LABEL_CHARS = 80  # a longer line is a note and names no group of rows
SERIAL_NUMBER = re.compile(r"^\d{1,3}\.?$")
QUESTION_LABEL = re.compile(r"^\(?Q\s*\.?\s*\d")  # "(Q1)" or "Q2." in front of a question
# Only fee tables get rows of their own; other lists of amounts stay whole.
FEE = re.compile(r"\bfees?\b|शुल्क", re.IGNORECASE)


# The cells of a row without the copies that merged cells leave behind.
def _cells(row: list[str]) -> list[str]:
    cells = [" ".join(cell.split()) for cell in row]
    filled = [cell for cell in cells if cell]
    if len(filled) > 1 and len(set(filled)) == 1 and LETTER.search(filled[0]):
        return filled[:1]
    kept = []
    for cell in filled:
        if not (kept and cell == kept[-1] and len(cell) >= MIN_MERGED_CHARS):
            kept.append(cell)
    return kept


# The words of a row once each, without the gaps.
def _words(row: list[str]) -> list[str]:
    return list(dict.fromkeys(filter(None, (" ".join(cell.split()) for cell in row))))


# "Title | Signals". A header of columns, such as "Course Title | L-T-P", is none.
def _is_title_row(row: list[str]) -> bool:
    words = _words(row)
    if len(words) < 2 or words[0].lower().rstrip(" :.") not in TITLE_LABELS:
        return False
    value = words[1].lower().rstrip(" :.")
    return value not in COLUMN_NAMES and "l-t-p" not in value and value != "ltp"


# True when the second row names another course: the first is left over from the card before.
def _is_stale(row: list[str], following: list[str]) -> bool:
    are_titles = _is_title_row(row) and _is_title_row(following)
    return are_titles and _words(row)[1] != _words(following)[1]


# Rows without the stale title row of an earlier course card.
def _rows(block: Block) -> list[list[str]]:
    rows = block.rows
    if len(rows) > 1 and _is_stale(rows[0], rows[1]):
        return rows[1:]
    return rows


def _first_rows(block: Block) -> str:
    return " ".join(cell for row in block.rows[: CARD_ROWS * 2] for cell in row)


# The course that a course card table describes, or "" for any other table.
def card_title(block: Block) -> str:
    if block.type != "table" or not CARD_WORDS.search(_first_rows(block)):
        return ""
    titles = (_words(row)[1] for row in _rows(block)[:CARD_ROWS] if _is_title_row(row))
    return next(titles, "")


# One table for every course card that the parser joined into one table.
def split_cards(block: Block) -> list[Block]:
    if block.type != "table" or not CARD_WORDS.search(" ".join(map(" ".join, block.rows))):
        return [block]
    parts: list[list[list[str]]] = [[]]
    title = ""
    for at, row in enumerate(block.rows):
        if at + 1 < len(block.rows) and _is_stale(row, block.rows[at + 1]):
            continue
        starts = CARD_WORDS.search(" ".join(map(" ".join, block.rows[at : at + CARD_ROWS])))
        if _is_title_row(row) and starts and _words(row)[1] != title:
            if title:
                parts.append([])
            title = _words(row)[1]
        parts[-1].append(row)
    if len(parts) == 1:
        return [block]
    return [block.model_copy(update={"rows": rows, "header_rows": 0}) for rows in parts]


# True for a course card that lost its title row: it starts with the department and the hours.
def is_untitled_card(block: Block) -> bool:
    words = _words(block.rows[0]) if block.type == "table" and block.rows else []
    is_first = bool(words) and words[0].lower() == "department"
    return is_first and "l-t-p" in " ".join(words).lower() and not card_title(block)


# True for the top of a course card: its title, without the hours that every whole card states.
def is_title_only(block: Block) -> bool:
    words = " ".join(map(" ".join, block.rows)).lower()
    return bool(card_title(block)) and "l-t-p" not in words


# True for a table of values: not a course card and not a box around running text. A note that
# spans the table does not count.
def is_data_table(block: Block) -> bool:
    rows = [_cells(row) for row in _rows(block)]
    if len(rows) < 2 or max(map(len, rows)) < 2 or card_title(block):
        return False
    values = [row for row in rows if len(row) > 1]
    long_notes = sum(len(row) == 1 and len(row[0]) > MAX_CELL_CHARS for row in rows)
    is_short = all(len(cell) <= MAX_CELL_CHARS for row in values for cell in row)
    return is_short and len(values) >= 2 and len(values) > long_notes


# The rows of a table that lays out questions and answers, one text each; [] for other tables.
def question_rows(block: Block) -> list[str]:
    if sum(bool(row and QUESTION_LABEL.match(row[0].strip())) for row in block.rows) < 2:
        return []
    lines = (" ".join(dict.fromkeys(_cells(row))) for row in block.rows)
    return [line for line in lines if line]


# A row of a table of values: every column keeps its place, so an empty cell stays empty. A label
# that spans the row, such as the name of a group of rows, is written once.
def _line(cells: list[str]) -> str:
    filled = [cell for cell in cells if cell]
    if not filled:
        return ""
    start = cells.index(filled[0])
    is_one_word = len(set(filled)) == 1 and LETTER.search(filled[0])
    # A label starts in one of the first two columns; further right it belongs to a column.
    if is_one_word and start <= (1 if len(filled) > 1 else 0):
        return filled[0]
    kept = [
        "" if index and cell == cells[index - 1] and len(cell) >= MIN_MERGED_CHARS else cell
        for index, cell in enumerate(cells)
    ]
    return " | ".join(kept).rstrip(" |")


# The lines of a table of values, without the columns that are empty everywhere.
def _aligned(rows: list[list[str]]) -> list[str]:
    cells = [[" ".join(cell.split()) for cell in row] for row in rows]
    width = max(map(len, cells), default=0)
    used = [at for at in range(width) if any(at < len(row) and row[at] for row in cells)]
    return [_line([row[at] if at < len(row) else "" for at in used]) for row in cells]


# True when the columns mean something: most rows that say anything fill three of them.
def _is_grid(rows: list[list[str]]) -> bool:
    return sum(sum(bool(cell.strip()) for cell in row) >= 3 for row in rows) >= 2


# One line per row, "" for an empty one. A box or a course card is read without its gaps.
def _row_lines(block: Block) -> list[str]:
    rows = _rows(block)
    if not card_title(block) and (is_data_table(block) or _is_grid(rows)):
        return _aligned(rows)
    return [" | ".join(_cells(row)) for row in rows]


# A repeat that is a copy made by the parser: a label or a long text. Two equal rows of values,
# such as two electives, are two rows.
def is_copy(line: str, previous: str) -> bool:
    return line == previous and ("|" not in line or len(line) > MAX_VALUE_CHARS)


# The lines without empty ones and copies.
def _unique(lines: list[str]) -> list[str]:
    return [
        line for at, line in enumerate(lines) if line and not (at and is_copy(line, lines[at - 1]))
    ]


def as_lines(block: Block) -> list[str]:
    return _unique(_row_lines(block))


# A line that names the rows under it, such as "Semester II".
def _is_label(line: str) -> bool:
    return "|" not in line and len(line) <= MAX_LABEL_CHARS and bool(LETTER.search(line))


# Each later piece starts again with the name of the group of rows it is cut out of. Only whole
# rows are such names, not the sentences that a long cell is cut into.
def _with_labels(pieces: list[list[str]], rows: list[str]) -> list[list[str]]:
    labels = {line for line in rows if _is_label(line)}
    found, label = [], ""
    for piece in pieces:
        lead = [label] if label and piece[0] not in labels else []
        found.append([*lead, *piece])
        for line in piece:
            if line in labels:
                label = line
            elif GROUP_WORDS.search(line.replace(" | ", "")):
                label = ""  # better no name than the name of the group before
    return found


# A table that goes on from the page before has a row of data where a header is expected.
def _has_header(block: Block) -> bool:
    first = block.rows[0][0].strip() if block.rows and block.rows[0] else ""
    return block.header_rows > 0 and not SERIAL_NUMBER.match(first)


# The whole table as one text, or as pieces of whole rows that each start with the header.
def table_pieces(block: Block) -> list[str]:
    lines = _row_lines(block)
    size = block.header_rows if _has_header(block) else 0
    words = dict.fromkeys(" | ".join(lines[:size]).split(" | "))  # without merged copies
    if estimate_tokens(" ".join(words)) > MAX_HEADER_TOKENS:
        size = 0
    header, body = _unique(lines[:size]), _unique(lines[size:])
    if not body:
        header, body = [], header
    room = estimate_tokens("\n".join(header))
    pieces = _with_labels(split_units(body, room), body) if body else []
    return ["\n".join([*header, *piece]) for piece in pieces]


# "Particulars: Admission Fee; Amount: 3,800" for every row of a fee table with a plain header.
# `about` is what surrounds the table: the type and title of the document and the headings.
def fee_rows(block: Block, about: str) -> list[str]:
    if not _has_header(block) or len(block.rows) <= block.header_rows:
        return []
    header = [" ".join(cell.split()) for cell in block.rows[block.header_rows - 1]]
    if not all(header) or len(set(header)) != len(header):
        return []
    if not FEE.search(f"{about} {' '.join(header)}"):
        return []
    rows, group = [], ""
    for row in block.rows[block.header_rows :]:
        cells = _cells(row)
        if len(cells) == 1 and LETTER.search(cells[0]):
            group = f"{cells[0]}. "  # a full-width line names the rows under it
        elif len(row) == len(header) and len(max(cells, key=len, default="")) <= MAX_VALUE_CHARS:
            pairs = zip(header, (" ".join(cell.split()) for cell in row), strict=True)
            rows.append(group + "; ".join(f"{name}: {value}" for name, value in pairs if value))
    return [row for row in rows if row]
