"""Check an OCR tree against the PDF's own text, so a misread digit never reaches an answer.

A block with a number that is not printed at its place is replaced by the exact text of the PDF.
"""

import re
from collections import Counter
from dataclasses import dataclass

from ingestion.parser.mineru import CAPTION_FLAG, MERGED_FLAG
from ingestion.parser.pdf_helper import Line
from ingestion.parser.pdf_text import (
    digit_runs,
    free_lines_by_page,
    holds,
    lines_by_page,
    lines_not_in_tables,
    lines_of_block,
    lines_with_words_of,
    numbers_agree,
)
from ingestion.parser.tree import Block, DocumentTree

OCR_ONLY_QUALITY = 0.9  # the best a scan can score: nothing confirms what the OCR read
OCR_ONLY_FLAG = "ocr_only"
UNCONFIRMED_FLAG = "numbers_unconfirmed"  # the scanner read another number at this place
MAX_EMPTY_CELLS = 0.5  # a table with more empty cells than this was not read properly
MIN_NUMERIC_SHARE = 0.8  # a column with this share of plain numbers is a column of numbers
MAX_LOOSE_LINES = 0.05  # PDF tables with more than this share of lines beside them are not complete
MIN_HIDDEN_CHARS = 3  # shorter hidden pieces are bullets and spaces

PLAIN_NUMBER = re.compile(r"^[\d\s,.%/:-]+$")
MISREAD_CELL = re.compile(r"^(?=.*\d)(?=.*[OolIS])[\dOolIS,.]+$")  # "6OO" for 600


@dataclass
class _Group:
    """One piece of content: its text is in the first part, the other parts say where it goes on."""

    parts: list[Block]
    pages: set[int]  # where it can be printed; a footnote can be under the last page of a table

    @property
    def is_caption(self) -> bool:
        return CAPTION_FLAG in self.parts[0].flags


# Check the OCR tree of a PDF that has its own text; quality is the share of its numbers we kept.
def check_against_pdf(
    tree: DocumentTree,
    lines: list[Line],
    hidden: list[Line],
    pdf_tables: list[Block],
    furniture: str = "",
) -> DocumentTree:
    blocks: list[Block] = []
    counts: Counter[str] = Counter()
    page_lines, free_lines = lines_by_page(lines), free_lines_by_page(lines, tree.blocks)
    for group in _groups(tree.blocks):
        printed = _printed_lines(group, page_lines, free_lines)
        if _is_hidden_text(group, hidden, printed):
            continue
        checked, outcome = _checked_blocks(group, printed, hidden, pdf_tables)
        blocks += checked
        counts[outcome] += 1
    flags = [
        f"{name}:{counts[name]}"
        for name in ("replaced_by_pdf_text", "dropped_number_mismatch")
        if counts[name]
    ]
    quality = _kept_numbers(blocks, lines, furniture)
    return tree.model_copy(
        update={"blocks": blocks, "flags": [*tree.flags, *flags], "quality": quality}
    )


# What one piece of content becomes, and the name of what happened to it.
def _checked_blocks(
    group: _Group, printed: list[Line], hidden: list[Line], pdf_tables: list[Block]
) -> tuple[list[Block], str]:
    block = group.parts[0]
    has_hidden = _has_hidden(group, hidden, printed)
    if numbers_agree(block, printed) and not has_hidden:
        return _split_over_pages(group, printed, pdf_tables), "kept"
    # Only a box can tell that the block is in a picture, where the PDF has no text to compare.
    if not printed and not has_hidden and block.bbox:
        return [_with_flag(_joined(group), OCR_ONLY_FLAG)], "kept"
    # The PDF text of Hindi is often broken, so it never replaces what the OCR read.
    if not printed or block.lang == "hi":
        return [], "dropped_number_mismatch"
    return _exact_blocks(group, printed, pdf_tables), "replaced_by_pdf_text"


# Finish the tree of a scan: nothing can confirm it, so it is marked and never scores full quality.
# Where the scanner guessed another number, the block says so.
def finish_without_pdf_text(
    tree: DocumentTree, scanner_lines: list[Line] | None = None
) -> DocumentTree:
    blocks = []
    guessed_lines = scanner_lines or []
    page_lines = lines_by_page(guessed_lines)
    free_lines = free_lines_by_page(guessed_lines, tree.blocks)
    for group in _groups(tree.blocks):
        guessed = _printed_lines(group, page_lines, free_lines)
        agrees = not guessed or numbers_agree(group.parts[0], guessed)
        blocks.append(_joined(group) if agrees else _with_flag(_joined(group), UNCONFIRMED_FLAG))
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
        misread = any(MISREAD_CELL.match(cell) for cell in with_digits)
        if misread and plain >= MIN_NUMERIC_SHARE * len(with_digits):
            return True
    return False


# Put a block and the empty parts that MinerU merged into it together. An empty part belongs to the
# last block of its own type; headings and captions are never continued.
def _groups(blocks: list[Block]) -> list[_Group]:
    groups: list[_Group] = []
    last: dict[str, _Group] = {}
    for block in blocks:
        kind = "table" if block.type == "table" else "text"
        if MERGED_FLAG in block.flags:
            if kind in last:
                last[kind].parts.append(block)
                last[kind].pages.add(block.page)
            continue
        # A list can go on on the next page without an empty part that says so.
        pages = {block.page, block.page + 1} if block.type == "list" else {block.page}
        groups.append(_Group([block], pages))
        if block.type != "heading" and not groups[-1].is_caption:
            last[kind] = groups[-1]
    _give_captions_the_pages_of_their_table(groups)
    return groups


# A caption has the box of its table, which tells us on which pages it can be printed.
def _give_captions_the_pages_of_their_table(groups: list[_Group]) -> None:
    tables = {
        (group.parts[0].page, *group.parts[0].bbox): group.pages
        for group in groups
        if group.parts[0].type == "table" and group.parts[0].bbox
    }
    for group in groups:
        if group.is_caption and group.parts[0].bbox:
            place = (group.parts[0].page, *group.parts[0].bbox)
            group.pages |= tables.get(place, set())


# The lines of the PDF where this content is printed.
def _printed_lines(
    group: _Group, page_lines: dict[int, list[Line]], free_lines: dict[int, list[Line]]
) -> list[Line]:
    lines = [line for page in sorted(group.pages) for line in page_lines.get(page, [])]
    if group.is_caption:
        return lines_with_words_of(group.parts[0].text, lines)
    free = [line for page in group.pages for line in free_lines.get(page, [])]
    return lines_of_block(group.parts, lines, free)


# A confirmed block. A table over several pages is split into the tables of the PDF, but only when
# these hold nearly every line; otherwise it stays whole and says how far it goes.
def _split_over_pages(group: _Group, printed: list[Line], pdf_tables: list[Block]) -> list[Block]:
    if len(group.parts) == 1 or group.parts[0].type != "table":
        return [_at_printed_place(_joined(group), group, printed)]
    exact = _exact_blocks(group, printed, pdf_tables)
    loose_lines = sum(len(block.text.split("\n")) for block in exact if block.type != "table")
    table_pages = {block.page for block in exact if block.type == "table"}
    if table_pages == group.pages and loose_lines <= MAX_LOOSE_LINES * len(printed):
        return exact
    return [_joined(group)]


# The same content from the PDF itself, page by page: its tables, and every other line as text.
def _exact_blocks(group: _Group, printed: list[Line], pdf_tables: list[Block]) -> list[Block]:
    first = group.parts[0]
    blocks: list[Block] = []
    for page in sorted({line.page for line in printed}):
        parts = [part for part in group.parts if part.page == page]
        is_table = first.type == "table"
        tables = [t for t in pdf_tables if is_table and any(_overlaps(t, part) for part in parts)]
        blocks += tables
        rest = lines_not_in_tables([line for line in printed if line.page == page], tables)
        if rest:
            block = Block(
                type="heading" if first.type == "heading" else "para",
                level=first.level,
                text="\n".join(line.text for line in rest),
                page=page,
                bbox=_box_around(rest),
                lang=first.lang,
            )
            blocks.append(block)
    return blocks


# A caption or list gets the page and box where it is really printed, because MinerU's box is that
# of the table or of the first item; so a citation shows the right place.
def _at_printed_place(block: Block, group: _Group, printed: list[Line]) -> Block:
    if not printed or not (group.is_caption or block.type == "list"):
        return block
    page, last_page = printed[0].page, printed[-1].page
    box = _box_around([line for line in printed if line.page == page])
    placed = block.model_copy(update={"page": page, "bbox": box})
    is_long = last_page > page and block.type == "list"
    return _with_flag(placed, f"continues_to_page:{last_page}") if is_long else placed


def _box_around(lines: list[Line]) -> list[float]:
    left, top, right, bottom = zip(*(line.bbox for line in lines), strict=True)
    return [min(left), min(top), max(right), max(bottom)]


# One block for the whole group; it says up to which page it goes on.
def _joined(group: _Group) -> Block:
    block, last_page = group.parts[0], group.parts[-1].page
    return block if last_page == block.page else _with_flag(block, f"continues_to_page:{last_page}")


def _with_flag(block: Block, flag: str) -> Block:
    return block.model_copy(update={"flags": [*block.flags, flag]})


# Hidden text of these pages (white, covered or tiny) that the OCR tool copied into the block.
# The shadow of a visible title is hidden too, but the reader can see the same words.
def _has_hidden(group: _Group, hidden: list[Line], printed: list[Line]) -> bool:
    text = _squeezed(group.parts[0].text)
    pieces = [_squeezed(line.text) for line in hidden if line.page in group.pages]
    visible = _squeezed("".join(line.text for line in printed))
    return any(
        len(piece) >= MIN_HIDDEN_CHARS and piece in text and piece not in visible
        for piece in pieces
    )


# The whole block is hidden text of the PDF.
def _is_hidden_text(group: _Group, hidden: list[Line], printed: list[Line]) -> bool:
    text = _squeezed(group.parts[0].text)
    if text in _squeezed("".join(line.text for line in printed)):
        return False
    pieces = [_squeezed(line.text) for line in hidden if line.page in group.pages]
    return len(text) >= MIN_HIDDEN_CHARS and any(text in piece for piece in pieces)


def _squeezed(text: str) -> str:
    return "".join(text.split()).lower()


# Two tables are the same one when the centre of either lies inside the other.
def _overlaps(first: Block, second: Block) -> bool:
    same_place = holds(first.bbox, second.bbox) or holds(second.bbox, first.bbox)
    return first.page == second.page and same_place


# Share of the numbers of the PDF that were read; letterheads and page numbers count as read.
def _kept_numbers(blocks: list[Block], lines: list[Line], furniture: str) -> float:
    expected = set().union(*(digit_runs(line.text) for line in lines))
    if not expected:
        return 1.0
    kept = digit_runs(furniture).union(*(digit_runs(block.text) for block in blocks))
    return len(expected & kept) / len(expected)
