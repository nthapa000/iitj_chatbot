"""The text of a PDF at the place of an OCR block, and whether the numbers of both agree."""

import re
from collections import Counter

from ingestion.parser.pdf_helper import Line
from ingestion.parser.tree import Block

BOX_MARGIN = 0.005  # OCR boxes are a little too small at times; about 4 points on A4
MIN_WORD_SHARE = 0.6  # a line with this share of its words in a block is a line of that block
MIN_WORD_LETTERS = 3  # shorter words and bare numbers are everywhere and prove nothing

TO_PLAIN = str.maketrans("०१२३४५६७८९–—−", "0123456789---")
THOUSANDS_COMMA = re.compile(r"(?<=\d),(?=\d{2,3}(?!\d))")
WORD = re.compile(r"\w+")
WHOLE_VALUE = re.compile(r"\d+(?:[./:-]\d+)+")  # 26/02/2025, 1.5, 10:30: the order matters
MISREAD_NUMBER = re.compile(r"\b\d[\d.,]*[OolIS][\dOolIS.,]*\b")  # "5oo" for 500


# The runs of digits in a text and how often each is there: 1,25,000 is one run.
def digit_counts(text: str) -> Counter[str]:
    return Counter(re.findall(r"[0-9]+", THOUSANDS_COMMA.sub("", text.translate(TO_PLAIN))))


def digit_runs(text: str) -> set[str]:
    return set(digit_counts(text))


# True when every number, date and time of the block is printed in these lines of the PDF.
def numbers_agree(block: Block, lines: list[Line]) -> bool:
    printed = "\n".join(line.text for line in lines)
    counts = digit_counts(block.own_text or block.text)
    # In Hindi a lone 0 is mostly the abbreviation sign, misread.
    if block.lang == "hi":
        del counts["0"]
    if not counts <= digit_counts(printed):
        return False
    printed = "".join(printed.translate(TO_PLAIN).split())
    text = block.text.translate(TO_PLAIN)
    values = WHOLE_VALUE.findall(text) + MISREAD_NUMBER.findall(text)
    return all(value in printed for value in values)


# The lines of each page, so a block is only compared with the pages it is on.
def lines_by_page(lines: list[Line]) -> dict[int, list[Line]]:
    pages: dict[int, list[Line]] = {}
    for line in lines:
        pages.setdefault(line.page, []).append(line)
    return pages


# The lines that are inside no block, page by page. The box of a list covers only its first item,
# so the lines of the other items are here.
def free_lines_by_page(lines: list[Line], blocks: list[Block]) -> dict[int, list[Line]]:
    on_page: dict[int, list[Block]] = {}
    for block in blocks:
        on_page.setdefault(block.page, []).append(block)
    free = [
        line
        for line in lines
        if not any(is_inside(line, block) for block in on_page.get(line.page, []))
    ]
    return lines_by_page(free)


# The lines printed at the place of a block: inside its box, or free and with its words.
def lines_of_block(parts: list[Block], lines: list[Line], free: list[Line]) -> list[Line]:
    with_its_words = set(lines_with_words_of(parts[0].text, free))
    return [
        line
        for line in lines
        if line in with_its_words or any(is_inside(line, part) for part in parts)
    ]


# The lines whose words are mostly in the text; for blocks without a box of their own, such as
# captions.
def lines_with_words_of(text: str, lines: list[Line]) -> list[Line]:
    known = _words(text)
    found = []
    for line in lines:
        words = _words(line.text)
        real_words = [word for word in words & known if len(word) >= MIN_WORD_LETTERS]
        is_real = any(not word.isdigit() for word in real_words)
        if is_real and len(words & known) >= MIN_WORD_SHARE * len(words):
            found.append(line)
    return found


def _words(text: str) -> set[str]:
    return set(WORD.findall(text.lower()))


# The lines that these tables do not hold: outside of their boxes, or inside but missing in the
# cells, because PyMuPDF sometimes sees a whole page as one table and reads only a part of it.
def lines_not_in_tables(lines: list[Line], tables: list[Block]) -> list[Line]:
    words_left = [Counter(WORD.findall(table.text.lower())) for table in tables]
    rest = []
    for line in lines:
        words = Counter(WORD.findall(line.text.lower()))
        for table, left in zip(tables, words_left, strict=True):
            if is_inside(line, table) and words <= left:
                left.subtract(words)
                break
        else:
            rest.append(line)
    return rest


# The centre of the line lies inside the block, on the same page.
def is_inside(line: Line, block: Block) -> bool:
    return line.page == block.page and holds(block.bbox, line.bbox, BOX_MARGIN)


# The centre of one box lies inside the other; a block of the hosted API can have no box.
def holds(outer: list[float] | None, inner: list[float] | None, margin: float = 0.0) -> bool:
    if not outer or not inner:
        return False
    centre_x, centre_y = (inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2
    inside_x = outer[0] - margin <= centre_x <= outer[2] + margin
    return inside_x and outer[1] - margin <= centre_y <= outer[3] + margin
