"""Check an OCR tree against the PDF's own text, so a misread digit never reaches an answer.

A block with a number the page does not have is replaced by the exact text of the PDF.
"""

import re

from ingestion.parser.mineru import MERGED_TABLE_FLAG
from ingestion.parser.pdf_helper import Line
from ingestion.parser.tree import Block, DocumentTree

OCR_ONLY_QUALITY = 0.9  # the best a scan can score: nothing confirms what the OCR read
OCR_ONLY_FLAG = "ocr_only"
MAX_EMPTY_CELLS = 0.5  # a table with more empty cells than this was not read properly
MIN_NUMERIC_SHARE = 0.8  # a column with this share of plain numbers is a column of numbers
MIN_HIDDEN_CHARS = 3  # shorter hidden pieces are bullets and spaces

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d)")
PLAIN_NUMBER = re.compile(r"^[\d\s,.%/:-]+$")
MISREAD_NUMBER = re.compile(r"^(?=.*\d)(?=.*[OolIS])[\dOolIS,.]+$")  # "6OO" for 600


# The runs of digits in a text: 1,25,000 is one run; layout and spacing do not matter.
def digit_runs(text: str) -> set[str]:
    text = THOUSANDS_COMMA.sub("", text.translate(DEVANAGARI_DIGITS))
    return set(re.findall(r"[0-9]+", text))


# Check the OCR tree of a PDF that has its own text; quality is the share of its numbers we kept.
def check_against_pdf(
    tree: DocumentTree,
    lines: list[Line],
    hidden: list[Line],
    pdf_tables: list[Block],
    furniture: str = "",
) -> DocumentTree:
    page_numbers: dict[int, set[str]] = {}
    for line in lines:
        page_numbers.setdefault(line.page, set()).update(digit_runs(line.text))
    blocks: list[Block] = []
    counts = {"replaced_by_pdf_text": 0, "dropped_number_mismatch": 0}
    for group in _table_groups(tree.blocks):
        pages = {block.page for block in group}
        allowed = set().union(*(page_numbers.get(page, set()) for page in pages))
        trusted = _block_numbers(group[0]) <= allowed and not _has_hidden(group[0], hidden)
        if trusted and len(group) == 1:
            blocks.append(group[0])
            continue
        if _is_hidden_text(group[0], hidden):
            continue
        exact = _exact_blocks(group, lines, pdf_tables)
        # A merged table that reads well is only split when the PDF has it as a table on every page.
        if trusted and not _is_table_on_every_page(exact, pages):
            blocks.append(_joined(group))
        elif exact:
            blocks += exact
            counts["replaced_by_pdf_text"] += 0 if trusted else 1
        elif not any(_inside(line, block) for block in group for line in lines + hidden):
            blocks.append(_with_flag(_joined(group), OCR_ONLY_FLAG))
        else:
            counts["dropped_number_mismatch"] += 1
    flags = [f"{name}:{count}" for name, count in counts.items() if count]
    quality = _kept_numbers(blocks, lines, furniture)
    return tree.model_copy(
        update={"blocks": blocks, "flags": [*tree.flags, *flags], "quality": quality}
    )


# Finish the tree of a scan: nothing can confirm it, so it is marked and never scores full quality.
def finish_without_pdf_text(tree: DocumentTree) -> DocumentTree:
    blocks = [_joined(group) for group in _table_groups(tree.blocks)]
    if not blocks:
        return tree.model_copy(update={"blocks": [], "quality": 0.0})
    read_pages = {block.page for block in tree.blocks}
    broken = sum(block.type == "table" and is_broken_table(block.rows) for block in blocks)
    quality = OCR_ONLY_QUALITY * len(read_pages) / tree.pages * (1 - broken / len(blocks))
    flags = [*tree.flags, OCR_ONLY_FLAG]
    if broken:
        flags.append(f"broken_tables:{broken}")
    return tree.model_copy(update={"blocks": blocks, "flags": flags, "quality": quality})


# True when a table was clearly not read well: uneven rows, mostly empty, or letters in numbers.
def is_broken_table(rows: list[list[str]]) -> bool:
    if len({len(row) for row in rows}) > 1:
        return True
    cells = [cell.strip() for row in rows for cell in row]
    if cells.count("") > MAX_EMPTY_CELLS * len(cells):
        return True
    for column in zip(*rows, strict=True):
        with_digits = [cell.strip() for cell in column if any(char.isdigit() for char in cell)]
        plain = sum(bool(PLAIN_NUMBER.match(cell)) for cell in with_digits)
        misread = any(MISREAD_NUMBER.match(cell) for cell in with_digits)
        if misread and plain >= MIN_NUMERIC_SHARE * len(with_digits):
            return True
    return False


# The numbers of a block to confirm. In Hindi a lone 0 is mostly the abbreviation sign, misread.
def _block_numbers(block: Block) -> set[str]:
    return digit_runs(block.text) - ({"0"} if block.lang == "hi" else set())


# Put a table and the empty tables that MinerU merged into it together; other blocks stand alone.
def _table_groups(blocks: list[Block]) -> list[list[Block]]:
    groups: list[list[Block]] = []
    last_table: list[Block] | None = None
    for block in blocks:
        if MERGED_TABLE_FLAG in block.flags:
            if last_table is not None:
                last_table.append(block)
            continue
        groups.append([block])
        if block.type == "table":
            last_table = groups[-1]
    return groups


# The same content from the PDF itself: its table where there is one, otherwise its lines as text.
# Hindi gets nothing: its PDF text is often broken, and the OCR reads it better.
def _exact_blocks(group: list[Block], lines: list[Line], pdf_tables: list[Block]) -> list[Block]:
    if group[0].lang == "hi":
        return []
    blocks: list[Block] = []
    for part in group:
        tables = [table for table in pdf_tables if _overlaps(table, part)]
        if part.type == "table" and tables:
            blocks += tables
            continue
        text = "\n".join(line.text for line in lines if _inside(line, part))
        if text:
            blocks.append(Block(type="para", text=text, page=part.page, bbox=part.bbox))
    return blocks


def _is_table_on_every_page(blocks: list[Block], pages: set[int]) -> bool:
    return all(block.type == "table" for block in blocks) and {b.page for b in blocks} == pages


# One block for the whole group; it says up to which page the table goes on.
def _joined(group: list[Block]) -> Block:
    last_page = group[-1].page
    if last_page == group[0].page:
        return group[0]
    return _with_flag(group[0], f"continues_to_page:{last_page}")


def _with_flag(block: Block, flag: str) -> Block:
    return block.model_copy(update={"flags": [*block.flags, flag]})


# Hidden text of this page (white or tiny) that the OCR tool copied into the block.
def _has_hidden(block: Block, hidden: list[Line]) -> bool:
    text = _squeezed(block.text)
    for line in hidden:
        piece = _squeezed(line.text)
        if line.page == block.page and len(piece) >= MIN_HIDDEN_CHARS and piece in text:
            return True
    return False


# The whole block is hidden text of the PDF.
def _is_hidden_text(block: Block, hidden: list[Line]) -> bool:
    text = _squeezed(block.text)
    pieces = [_squeezed(line.text) for line in hidden if line.page == block.page]
    return len(text) >= MIN_HIDDEN_CHARS and any(text in piece for piece in pieces)


def _squeezed(text: str) -> str:
    return "".join(text.split()).lower()


# The centre of the line lies inside the block, on the same page.
def _inside(line: Line, block: Block) -> bool:
    return line.page == block.page and _holds(block.bbox, line.bbox)


# Two tables are the same one when the centre of either lies inside the other.
def _overlaps(first: Block, second: Block) -> bool:
    same_place = _holds(first.bbox, second.bbox) or _holds(second.bbox, first.bbox)
    return first.page == second.page and same_place


def _holds(outer: list[float], inner: list[float]) -> bool:
    centre_x, centre_y = (inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2
    return outer[0] <= centre_x <= outer[2] and outer[1] <= centre_y <= outer[3]


# Share of the numbers of the PDF that were read; letterheads and page numbers count as read.
def _kept_numbers(blocks: list[Block], lines: list[Line], furniture: str) -> float:
    expected = set().union(*(digit_runs(line.text) for line in lines))
    if not expected:
        return 1.0
    kept = digit_runs(furniture).union(*(digit_runs(block.text) for block in blocks))
    return len(expected & kept) / len(expected)
