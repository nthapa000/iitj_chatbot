"""PyMuPDF fallback tree for text-layer PDFs: headings, clauses, paragraphs and ruled tables.

Quality is capped, because this is a guess from font sizes; the layout OCR result replaces it.
"""

import re
import statistics

from ingestion.parser.language import detect_language
from ingestion.parser.pdf_helper import Line, open_pdf, read_pdf_facts, visible_cell_text
from ingestion.parser.pdf_visibility import HiddenText
from ingestion.parser.tree import Block, DocumentTree

PYMUPDF_QUALITY_CAP = 0.7
HEADING_SIZE_RATIO = 1.15  # a line this much bigger than the body text is a heading
PARAGRAPH_GAP_FACTOR = 0.8  # a gap above this many line heights starts a new paragraph
TABLE_TOP_MARGIN = 0.3  # a table starting in the top 30% of a page may continue the last one
MAX_HEADING_LEVEL = 6
CLAUSE_START = re.compile(r"^(?:\d+(?:\.\d+)+\.?|\d+\.)\s+\S")


# Build the fallback tree of a PDF that has a text layer.
def parse_pdf_with_pymupdf(data: bytes) -> DocumentTree:
    facts = read_pdf_facts(data)
    tables = _table_blocks(data, {line.page for line in facts.scanner_lines})
    texts = _text_blocks(list(facts.lines), tables)
    blocks = sorted(texts + tables, key=lambda block: (block.page, block.bbox[1], block.bbox[0]))
    flags = [f"hidden_pdf:{facts.hidden_spans}"] if facts.hidden_spans else []
    if facts.legacy_spans:
        flags.append(f"legacy_hindi_converted:{facts.legacy_spans}")
    coverage = facts.text_pages / facts.pages if facts.pages else 0.0
    quality = PYMUPDF_QUALITY_CAP * coverage if blocks else 0.0
    return DocumentTree(
        blocks=blocks, pages=facts.pages, method="pymupdf", quality=quality, flags=flags
    )


# One table block per ruled table; a table that continues on the next page gets the header back.
def _table_blocks(data: bytes, scanned_pages: set[int]) -> list[Block]:
    document = open_pdf(data)
    blocks: list[Block] = []
    for page in document:
        if page.number + 1 in scanned_pages:
            continue
        tables = page.find_tables().tables
        hidden = HiddenText(page)
        for table in tables:
            rows = _visible_rows(table, hidden)
            rows = [row for row in rows if any(cell.strip() for cell in row)]
            if not rows:
                continue
            width, height = page.rect.width, page.rect.height
            x0, y0, x1, y1 = table.bbox
            bbox = [x0 / width, y0 / height, x1 / width, y1 / height]
            block = Block(type="table", rows=rows, header_rows=1, page=page.number + 1, bbox=bbox)
            blocks.append(_with_carried_header(block, blocks[-1] if blocks else None))
    return blocks


# The cell texts of one table, with white and tiny text removed like everywhere else (AGENTS §3).
def _visible_rows(table, hidden: HiddenText) -> list[list[str]]:
    if not hidden.boxes:
        return [[text or "" for text in row] for row in table.extract()]
    rows = []
    for row, extracted in zip(table.rows, table.extract(), strict=True):
        cells = []
        for cell, text in zip(row.cells, extracted, strict=True):
            cells.append(visible_cell_text(hidden, cell, text or "") if cell else (text or ""))
        rows.append(cells)
    return rows


# A table at the top of the next page with the same columns but no header repeats the old header.
def _with_carried_header(table: Block, previous: Block | None) -> Block:
    table.text = "\n".join(" | ".join(row) for row in table.rows)
    table.lang = detect_language(table.text)
    if previous is None or table.page != previous.page + 1:
        return table
    same_columns = len(table.rows[0]) == len(previous.rows[0])
    if not same_columns or table.bbox[1] > TABLE_TOP_MARGIN or table.rows[0] == previous.rows[0]:
        return table
    table.rows = [previous.rows[0], *table.rows]
    table.text = "\n".join(" | ".join(row) for row in table.rows)
    return table


# Headings, clauses and paragraphs from the lines that are not inside a table.
def _text_blocks(lines: list[Line], tables: list[Block]) -> list[Block]:
    lines = [line for line in lines if not _inside_a_table(line, tables)]
    if not lines:
        return []
    body_size = statistics.median(line.size for line in lines)
    heading_sizes = sorted(
        {line.size for line in lines if _is_heading(line, body_size)}, reverse=True
    )
    blocks: list[Block] = []
    group: list[Line] = []
    for line in lines:
        if _is_heading(line, body_size):
            _flush(blocks, group)
            group = []
            level = min(heading_sizes.index(line.size) + 1, MAX_HEADING_LEVEL)
            blocks.append(_block_of([line], "heading", level))
        elif group and _starts_new_paragraph(group[-1], line):
            _flush(blocks, group)
            group = [line]
        else:
            group.append(line)
    _flush(blocks, group)
    return blocks


def _is_heading(line: Line, body_size: float) -> bool:
    return line.size >= body_size * HEADING_SIZE_RATIO


# A new page, a clause number or a big vertical gap starts a new paragraph.
def _starts_new_paragraph(previous: Line, line: Line) -> bool:
    if line.page != previous.page or CLAUSE_START.match(line.text):
        return True
    gap = (line.bbox[1] - previous.bbox[3]) * previous.page_height
    return gap > previous.size * PARAGRAPH_GAP_FACTOR


# Turn the collected lines into one paragraph block and clear the group.
def _flush(blocks: list[Block], group: list[Line]) -> None:
    if group:
        blocks.append(_block_of(group, "para", None))


# The line's centre sits inside a table of the same page: its text belongs to the table.
def _inside_a_table(line: Line, tables: list[Block]) -> bool:
    centre_x = (line.bbox[0] + line.bbox[2]) / 2
    centre_y = (line.bbox[1] + line.bbox[3]) / 2
    for table in tables:
        x0, y0, x1, y1 = table.bbox
        if table.page == line.page and x0 <= centre_x <= x1 and y0 <= centre_y <= y1:
            return True
    return False


# One block from consecutive lines: joined text and the box that contains all of them.
def _block_of(group: list[Line], block_type: str, level: int | None) -> Block:
    text = " ".join(line.text for line in group)
    boxes = [line.bbox for line in group]
    bbox = [
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    ]
    return Block(
        type=block_type,
        level=level,
        text=text,
        page=group[0].page,
        bbox=bbox,
        lang=detect_language(text),
    )
