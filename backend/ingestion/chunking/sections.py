"""The sections of a document: which heading path each block stands under (DESIGN section 7.1).

The OCR gives nearly every heading the same level, so for files the clause number gives the depth.
"""

import re
from dataclasses import dataclass, field

from ingestion.chunking.tables import card_title, is_title_only, is_untitled_card, split_cards
from ingestion.parser.tree import Block, DocumentTree

MAX_PATH_CHARS = 80
MAX_DIVIDER_CHARS = 40  # "Annexure-I" often arrives as a plain line
MIN_CONTENTS_NUMBERS = 9  # a paragraph with this many clause numbers is a list of contents
# A clause number at the start of a heading: "4", "4.1.2". Devanagari digits count as well.
HEADING_NUMBER = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,3})\.?(?=\s|$)")
# In a paragraph only a dotted number followed by words opens a section, not "17.3.2021".
PARAGRAPH_NUMBER = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,3})\.?\s+(?=[A-Z(ऀ-ॿ])")
CLAUSE_NUMBER = re.compile(r"\b\d{1,2}\.\d{1,2}\b")
# Lines after which the numbers start again.
DIVIDER = re.compile(
    r"^((?i:part|schedule|annexure|appendix|chapter)\b|अनुसूची|अध्याय|[A-Z]\.\s+(REGULATIONS|RULES))"
)
JOINING_WORDS = {"or", "and"}
# An entry of a list of contents. Such a list has many, close together.
CONTENTS_ENTRY = re.compile(r"\b\d{1,2}\.\d{1,2}\.?\s+(?=[A-Z(ऀ-ॿ])")
MAX_ENTRY_CHARS = 80
# The line above the people a letter is sent to; their numbered list looks like clauses.
RECEIVERS = re.compile(
    r"^\W*(copy( forwarded)?( for (kind )?information( and (necessary )?action)?)? to"
    r"( the following)?|distribution|प्रतिलिपि|वितरण)\s*([:\-–—]+\s*)?"
    r"(for (kind )?information( and (necessary )?action)?\s*[:\-–—]*\s*)?($|\(?1[.)])",
    re.IGNORECASE,
)
FIRST_LINES = 3  # a letter may open with "Copy to" before it says anything


@dataclass
class Section:
    """The blocks under one heading; `path` is the headings from the top down to it."""

    path: list[str]
    blocks: list[Block] = field(default_factory=list)
    course: int = 0  # which course card the section belongs to; 0 for none
    headings: list[str] = field(default_factory=list)  # heading lines to write above the blocks


# Depth of the dividers, then one more per part of the clause number.
class _Path:
    def __init__(self, levels_are_real: bool) -> None:
        self.levels_are_real = levels_are_real
        self.stack: list[tuple[int, str]] = []
        self.chapter = 0  # the last single number since a divider
        self.numbered = 0  # the depth of the last numbered heading

    # The depth a heading opens, or None when the line is text and no heading.
    def depth_of(self, block: Block) -> int | None:
        line = block.text.strip()
        if block.type != "heading":
            if not self.levels_are_real and len(line) <= MAX_DIVIDER_CHARS and DIVIDER.match(line):
                return 0
            match = None if self.levels_are_real else PARAGRAPH_NUMBER.match(line)
            return match[1].count(".") + 1 if match else None
        if line.rstrip(":.").lower() in JOINING_WORDS:
            return None
        if self.levels_are_real:
            return block.level or 1
        if DIVIDER.match(line):
            return 0
        number = HEADING_NUMBER.match(line)
        if not number:
            return self.numbered + 1
        if "." not in number[1] and int(number[1]) <= self.chapter:
            return None  # an item of a list that the parser took for a heading
        return number[1].count(".") + 1

    # A course card starts over: what follows, up to the next card, is about this course.
    def open_course(self, title: str) -> None:
        self.stack = [(level, text) for level, text in self.stack if level == 0]
        if title:
            self.stack.append((1, title[:MAX_PATH_CHARS].strip()))
        self.numbered, self.chapter = 1, 0

    def open(self, depth: int, line: str) -> None:
        number = HEADING_NUMBER.match(line)
        if depth == 0:
            self.chapter = self.numbered = 0
        elif number:
            self.numbered = depth
            self.chapter = int(number[1].split(".")[0])
        self.stack = [(level, text) for level, text in self.stack if level < depth]
        self.stack.append((depth, line[:MAX_PATH_CHARS].strip()))


def _is_contents(block: Block) -> bool:
    if block.type == "table":
        header = " ".join(block.rows[0]).lower() if block.rows else ""
        return "page" in header and len(CLAUSE_NUMBER.findall(str(block.rows))) >= 5
    entries = len(CONTENTS_ENTRY.findall(block.text))
    return entries >= MIN_CONTENTS_NUMBERS and len(block.text) / entries < MAX_ENTRY_CHARS


# Drop the lists of contents and, in files, of receivers; the rest of the document stays.
def _useful_blocks(blocks: list[Block], is_web: bool) -> list[Block]:
    kept, receivers_page = [], None
    for index, block in enumerate(blocks):
        line = block.text.strip()
        first_line = line.split("\n")[0]
        if not is_web and index >= FIRST_LINES and RECEIVERS.match(first_line):
            receivers_page = block.page
        is_receiver = block.page == receivers_page and not DIVIDER.match(line)
        if not is_receiver and not _is_contents(block):
            kept.append(block)
    return kept


# All sections with their blocks, in reading order. A heading line goes to the first section that
# has text, so that no heading is lost.
def sections_of(tree: DocumentTree) -> list[Section]:
    is_web = tree.method == "html"
    path = _Path(levels_are_real=is_web)
    found = [Section([])]
    course, waiting, previous = 0, [], None
    blocks = [part for block in _useful_blocks(tree.blocks, is_web) for part in split_cards(block)]
    for block in blocks:
        # The rest of a card that a page break cut off has no title and starts no course.
        is_rest = previous is not None and is_title_only(previous)
        previous = block
        if card_title(block) or (is_untitled_card(block) and not is_rest):
            path.open_course(card_title(block))
            course += 1
            found.append(Section([text for _, text in path.stack], course=course))
        line = block.text.strip()
        depth = path.depth_of(block) if block.type in ("heading", "para") else None
        if depth is not None:
            path.open(depth, line)
            course = 0 if depth == 0 else course
            found.append(Section([text for _, text in path.stack], course=course))
        # A paragraph that opens a clause holds its text as well; a divider line is only a name.
        if depth is None or (block.type == "para" and depth > 0):
            found[-1].blocks.append(block)
            found[-1].headings += waiting
            waiting = []
        else:
            waiting.append(line)
    if waiting:  # headings at the very end, with nothing under them
        last = Block(type="para", text="\n".join(waiting), page=tree.blocks[-1].page)
        found[-1].blocks.append(last)
    return [section for section in found if section.blocks]
