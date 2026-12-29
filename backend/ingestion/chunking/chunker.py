"""The chunks of one document: its sections and tables, cut to size and linked (DESIGN 7.1).

A short document is one chunk, a page of questions is cut between them and everything else along
its sections. Tables stay whole where they fit; a table of money also gets one chunk per row.
"""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from itertools import groupby
from uuid import UUID, uuid5

from app.corpus.public import Chunk, ChunkSource
from ingestion.chunking.sections import HEADING_NUMBER, Section, sections_of
from ingestion.chunking.split import MAX_TOKENS, MIN_TOKENS, Unit, estimate_tokens, split_units
from ingestion.chunking.tables import (
    as_lines,
    fee_rows,
    is_data_table,
    question_rows,
    table_pieces,
)
from ingestion.parser.tree import Block, DocumentTree

NAMESPACE = UUID("8f0c4a52-6f0e-4d7e-9b1a-2c5f9a7e4b10")
PARENT_MAX_TOKENS = 1200  # DESIGN section 13
MIN_QUESTIONS = 4  # a page of questions and answers has at least this many
MIN_QUESTION_SHARE = 0.15  # of its blocks; a long report only has a few
NOTICE_TYPES = ("notice", "circular")
# Ends with "?" (some pages add "+" to open the answer) or starts with "Q1".
QUESTION = re.compile(r"(\?\s*\+?\s*$)|^\s*\(?Q\s*\.?\s*\d", re.IGNORECASE)
LETTER_OR_DIGIT = re.compile(r"[^\W_]")


@dataclass
class _Draft:
    """A chunk before it has its id; `table` numbers the table that a row or piece is from."""

    kind: str
    text: str
    path: list[str]
    page: int
    bbox: list[float] | None = None
    table: int | None = None


@dataclass
class _Maker:
    """Collects the drafts of one document."""

    doc_type: str
    about: str  # type and title, to know a fee table when the header does not say it
    drafts: list[_Draft] = field(default_factory=list)
    tables: int = 0

    # One chunk of these lines; it lies on the page of the first.
    def draft(self, kind: str, units: list[Unit], path: list[str]) -> None:
        page = units[0].page
        boxes = [unit.bbox for unit in units if unit.page == page and unit.bbox]
        self.drafts.append(_Draft(kind, "\n".join(units), path, page, _around(boxes)))

    def add(self, kind: str, units: list[Unit], path: list[str]) -> None:
        if units:
            for piece in split_units(units):
                self.draft(kind, piece, path)

    def add_table(self, block: Block, path: list[str], caption: list[Unit]) -> None:
        self.tables += 1
        pieces = table_pieces(block)
        if pieces:
            pieces[0] = "\n".join([*caption, pieces[0]])
        for piece in pieces:
            draft = _Draft("table", piece, path, block.page, block.bbox, self.tables)
            self.drafts.append(draft)
        self.add_rows(block, path)

    def add_rows(self, block: Block, path: list[str]) -> None:
        for row in fee_rows(block, " ".join([self.about, *path])):
            draft = _Draft("table_row", row, path, block.page, block.bbox, self.tables)
            self.drafts.append(draft)


# The box around all boxes.
def _around(boxes: list[list[float]]) -> list[float] | None:
    if not boxes:
        return None
    left, top, right, bottom = zip(*boxes, strict=True)
    return [min(left), min(top), max(right), max(bottom)]


# The lines of a block; a table that is read as text gives one per row.
def _units(block: Block) -> list[Unit]:
    lines = as_lines(block) if block.type == "table" else block.text.split("\n")
    return [
        Unit(line.strip(), block.page, block.bbox) for line in lines if LETTER_OR_DIGIT.search(line)
    ]


# Lines without the ones that only repeat the line before.
def _without_repeats(units: list[Unit]) -> list[Unit]:
    return [unit for index, unit in enumerate(units) if index == 0 or unit != units[index - 1]]


def _is_question(block: Block) -> bool:
    return block.type in ("heading", "para") and bool(QUESTION.search(block.text))


# The whole document as one chunk; a table of money still gets its rows.
def _whole(maker: _Maker, blocks: list[Block], units: list[Unit], path: list[str]) -> None:
    kind = "notice" if maker.doc_type in NOTICE_TYPES else "page"
    maker.add(kind, units, path)
    for block in blocks:
        if block.type == "table" and is_data_table(block):
            maker.tables += 1
            maker.add_rows(block, path)


# One unit per question with its answer, so that a cut never falls between the two.
def _questions(maker: _Maker, blocks: list[Block], path: list[str]) -> None:
    pairs: list[list[Unit]] = [[]]
    for block in blocks:
        if _is_question(block):
            pairs.append([])
        pairs[-1] += _units(block)
    short: list[Unit] = []  # pairs that fit a chunk, to be packed together
    for pair in filter(None, pairs):
        if len(pair) == 1 or estimate_tokens("\n".join(pair)) <= MAX_TOKENS:
            short.append(Unit("\n".join(pair), pair[0].page))
            continue
        maker.add("faq", short, path)
        short = []
        # A long answer is cut, and every piece says which question it answers.
        question = pair[0]
        for piece in split_units(pair[1:], estimate_tokens(question)):
            maker.draft("faq", [question, *piece], path)
    maker.add("faq", short, path)


# Sections that are packed together: those of one course, of one second heading of a web page,
# or unnumbered ones of one part. A numbered clause stays alone.
def _group_key(section: Section, is_web: bool) -> tuple:
    if section.course:
        return ("course", section.course)
    if is_web:
        return ("web", *section.path[:2])
    if section.path and HEADING_NUMBER.match(section.path[-1]):
        return ("clause", id(section))
    return ("part", *section.path[:-1])


def _common_path(sections: list[Section]) -> list[str]:
    path = sections[0].path
    for section in sections[1:]:
        shared = 0
        while shared < min(len(path), len(section.path)) and path[shared] == section.path[shared]:
            shared += 1
        path = path[:shared]
    return path


# The text of a group in reading order; each data table comes between as its own chunks.
def _group(maker: _Maker, sections: list[Section]) -> None:
    path = _common_path(sections)
    units: list[Unit] = []
    for section in sections:
        start = len(units)
        units += [Unit(line, section.blocks[0].page) for line in section.headings]
        for block in section.blocks:
            if block.type == "table" and is_data_table(block):
                # What the section says shortly above a table is its caption.
                caption = units[start:]
                if estimate_tokens("\n".join(caption)) >= MIN_TOKENS:
                    caption = []
                maker.add("clause", _without_repeats(units[: len(units) - len(caption)]), path)
                maker.add_table(block, section.path, caption)
                units, start = [], 0
            else:
                units += _units(block)
    maker.add("clause", _without_repeats(units), path)


# The blocks, with each table of questions turned into one paragraph per row.
def _without_question_tables(blocks: list[Block]) -> list[Block]:
    found = []
    for block in blocks:
        lines = question_rows(block) if block.type == "table" else []
        rows = [Block(type="para", text=line, page=block.page) for line in lines]
        found += rows or [block]
    return found


def _drafts(source: ChunkSource, tree: DocumentTree) -> list[_Draft]:
    maker = _Maker(source.doc_type, f"{source.doc_type} {source.title}")
    blocks = _without_question_tables(tree.blocks)
    units = _without_repeats([unit for block in tree.blocks for unit in _units(block)])
    headings = [block.text.strip() for block in tree.blocks if block.type == "heading"]
    questions = sum(_is_question(block) for block in blocks)
    is_faq = source.doc_type == "faq" or questions >= MIN_QUESTION_SHARE * len(blocks)
    if questions >= MIN_QUESTIONS and is_faq:
        _questions(maker, blocks, headings[:1])
    elif estimate_tokens("\n".join(units)) <= MAX_TOKENS:
        _whole(maker, tree.blocks, units, headings[:1])
    else:
        is_web = tree.method == "html"
        for _, group in groupby(sections_of(tree), key=lambda s: _group_key(s, is_web)):
            _group(maker, list(group))
    return maker.drafts


def _month(value: int) -> str:
    return date(value // 100, value % 100, 1).strftime("%B %Y")


# "For MTech students, regular mode, who joined from July 2022." Empty when it is for everyone.
def _who(applies_to: dict | None) -> str:
    rule = applies_to or {}
    programs, mode = rule.get("programs") or [], rule.get("mode") or []
    start, end = rule.get("enrolled_from"), rule.get("enrolled_to")
    if not (programs or mode or start or end):
        return ""
    who = f"For {' and '.join(programs)} students" if programs else "For students"
    if mode:
        who += f", {' and '.join(mode)} mode"
    if start:
        who += f", who joined from {_month(start)}"
    if end:
        who += f"{' to' if start else ', who joined up to'} {_month(end)}"
    return who + "."


# The line that is indexed with a chunk: what the document is, for whom, and which part.
def _header(source: ChunkSource, path: list[str]) -> str:
    parts = [source.title.rstrip(".") + ".", _who(source.applies_to)]
    if source.published:
        parts.append(f"Published {source.published.strftime('%B %Y')}.")
    if path:
        parts.append(f"Section {' > '.join(path)}.")
    return " ".join(part for part in parts if part)


# The id of the same text at the same place of the same version never changes (DESIGN 9.1).
def _id(version_id: str, ordinal: int, text: str) -> UUID:
    digest = hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()
    return uuid5(NAMESPACE, f"{version_id}:{ordinal}:{digest}")


# Chunks next to each other under the same heading form a bigger passage of up to 1,200 tokens,
# named by its first chunk. A row belongs to its table, or to the page when that is one chunk.
def _parents(drafts: list[_Draft], ids: list[UUID]) -> list[UUID | None]:
    parents: list[UUID | None] = [None] * len(drafts)
    groups, size, key = [], 0, None
    tables: dict[int, int] = {}
    for index, draft in enumerate(drafts):
        if draft.kind == "table_row":
            parents[index] = ids[tables.get(draft.table, 0)]
            continue
        if draft.table is not None:
            tables.setdefault(draft.table, index)
        tokens, heading = estimate_tokens(draft.text), tuple(draft.path[:-1] or draft.path)
        if heading != key or size + tokens > PARENT_MAX_TOKENS:
            groups.append([])
            size, key = 0, heading
        groups[-1].append(index)
        size += tokens
    for group in groups:
        for index in group if len(group) > 1 else []:
            parents[index] = ids[group[0]]
    return parents


# All chunks of a version, in reading order. The tree must come from `tree_for_index`.
def chunk_document(source: ChunkSource, tree: DocumentTree) -> list[Chunk]:
    drafts = _drafts(source, tree)
    ids = [_id(source.version_id, ordinal, draft.text) for ordinal, draft in enumerate(drafts)]
    parents = _parents(drafts, ids)
    reading = [index for index, draft in enumerate(drafts) if draft.kind != "table_row"]
    before = dict(zip(reading[1:], reading, strict=False))
    after = dict(zip(reading, reading[1:], strict=False))
    return [
        Chunk(
            chunk_id=ids[index],
            kind=draft.kind,
            text=draft.text,
            context_header=_header(source, draft.path),
            tokens=estimate_tokens(draft.text),
            section_path=draft.path,
            page=draft.page,
            bbox=draft.bbox,
            prev_id=ids[before[index]] if index in before else None,
            next_id=ids[after[index]] if index in after else None,
            parent_id=parents[index],
        )
        for index, draft in enumerate(drafts)
    ]
