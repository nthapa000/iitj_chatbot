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
TITLE_LABELS = ("title", "course title")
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


# Rows without the stale title row of an earlier course card.
def _rows(block: Block) -> list[list[str]]:
    rows = block.rows
    labels = [row[0].strip().lower() for row in rows[:2] if row]
    if len(labels) == 2 and labels[0] == labels[1] and labels[0] in TITLE_LABELS:
        return rows[1:]
    return rows


# The course that a course card table describes, or "" for any other table.
def card_title(block: Block) -> str:
    rows = _rows(block) if block.type == "table" else []
    if not rows or not rows[0] or rows[0][0].strip().lower() not in TITLE_LABELS:
        return ""
    cells = _cells(rows[0])
    return cells[1] if len(cells) > 1 else ""


# True for a table of values: not a course card and not a box around running text.
def is_data_table(block: Block) -> bool:
    rows = [_cells(row) for row in _rows(block)]
    if len(rows) < 2 or max(map(len, rows)) < 2 or card_title(block):
        return False
    return all(len(cell) <= MAX_CELL_CHARS for row in rows for cell in row)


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
    is_one_value = len(set(filled)) == 1 and LETTER.search(filled[0])
    spans_the_row = len(filled) > 1 and cells[start:] == filled
    if is_one_value and (spans_the_row or (len(filled) == 1 and start == 0)):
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


# One line per row, "" for an empty one. A box around running text is read without its gaps.
def _row_lines(block: Block) -> list[str]:
    rows = _rows(block)
    if is_data_table(block):
        return _aligned(rows)
    return [" | ".join(_cells(row)) for row in rows]


# The lines without empty ones and without rows that repeat the one before.
def _unique(lines: list[str]) -> list[str]:
    return [line for at, line in enumerate(lines) if line and (at == 0 or line != lines[at - 1])]


def as_lines(block: Block) -> list[str]:
    return _unique(_row_lines(block))


# The whole table as one text, or as pieces of whole rows that each start with the header.
def table_pieces(block: Block) -> list[str]:
    lines = _row_lines(block)
    header, body = _unique(lines[: block.header_rows]), _unique(lines[block.header_rows :])
    if not body:
        header, body = [], header
    room = estimate_tokens("\n".join(header))
    pieces = split_units(body, room) if body else []
    return ["\n".join([*header, *piece]) for piece in pieces]


# "Particulars: Admission Fee; Amount: 3,800" for every row of a fee table with a plain header.
# `about` is what surrounds the table: the type and title of the document and the headings.
def fee_rows(block: Block, about: str) -> list[str]:
    if block.header_rows < 1 or len(block.rows) <= block.header_rows:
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
