"""Compare a MinerU content list with our PyMuPDF tree for one PDF (PR 2.3.4, read only)."""

import re
from dataclasses import dataclass

from selectolax.lexbor import LexborHTMLParser

from ingestion.parser.handler import PDF_QUALITY_FLOOR
from ingestion.parser.language import DEVANAGARI_FIRST, DEVANAGARI_LAST
from ingestion.parser.tree import DocumentTree

# MinerU block types that are page furniture, not content.
FURNITURE_TYPES = {"header", "footer", "page_number", "aside_text", "page_footnote"}
# A number, optionally with commas, dots or slashes inside (1,25,000  5.5  30/10/2026).
NUMBER = re.compile(r"\d+(?:[,./-]\d+)*")


@dataclass
class FileComparison:
    """What differs between the two trees of one PDF."""

    mineru_only_numbers: set[str]
    pymupdf_only_numbers: set[str]
    mineru_headings: int
    pymupdf_headings: int
    mineru_tables: int
    pymupdf_tables: int
    mineru_chars: int
    pymupdf_chars: int
    mineru_missing_pages: int
    mineru_tables_without_body: int
    mineru_only_table_numbers: set[str]


# The file kind used to group the report: how the PDF was made decides how it can be read.
def file_group(text_layer: str, mode_flag: str, tree: DocumentTree | None) -> str:
    if tree and any(flag.startswith("legacy_hindi_converted") for flag in tree.flags):
        return "kruti_dev"
    if text_layer != "yes":
        return "scan"
    if tree and tree.quality <= PDF_QUALITY_FLOOR:
        return "mostly_scanned"
    return "hindi_text_layer" if mode_flag == "ocr" else "english_text_layer"


# Numbers and dates in a text, with thousand commas removed so 1,25,000 equals 125000.
def numbers_and_dates(text: str) -> set[str]:
    found = set()
    for match in NUMBER.findall(text):
        found.add(match.replace(",", "") if "/" not in match else match)
    return found


# Share of Devanagari among the letters and Devanagari signs (vowel signs are not "alpha").
def devanagari_share(text: str) -> float:
    letters = [c for c in text if c.isalpha() or DEVANAGARI_FIRST <= c <= DEVANAGARI_LAST]
    if not letters:
        return 0.0
    return sum(1 for c in letters if DEVANAGARI_FIRST <= c <= DEVANAGARI_LAST) / len(letters)


# The visible text of a table given as an HTML body.
def _table_text(table_body: str) -> str:
    return LexborHTMLParser(table_body).text(separator=" ")


# The content blocks of a MinerU content list (page furniture removed).
def _content_blocks(content: list[dict]) -> list[dict]:
    return [block for block in content if block.get("type") not in FURNITURE_TYPES]


# Block fields that hold text besides "text": lists, captions, footnotes, charts and code.
TEXT_LIST_KEYS = (
    "list_items", "table_caption", "table_footnote", "image_caption", "image_footnote",
    "chart_caption", "chart_footnote", "code_caption", "code_body", "code_footnote",
)  # fmt: skip


# The text of one MinerU block; a table is read from its HTML body.
def _block_text(block: dict) -> str:
    parts = [block.get("text", ""), block.get("content", "")]
    for key in TEXT_LIST_KEYS:
        value = block.get(key, [])
        parts += value if isinstance(value, list) else [value]
    if block.get("type") == "table" and block.get("table_body"):
        parts.append(_table_text(block["table_body"]))
    return "\n".join(part for part in parts if part)


# All content text of a MinerU content list, in order (page furniture left out unless asked).
def mineru_text(content: list[dict], with_furniture: bool = False) -> str:
    blocks = content if with_furniture else _content_blocks(content)
    return "\n".join(text for text in map(_block_text, blocks) if text)


# All text of a PyMuPDF tree, table cells included.
def tree_text(tree: DocumentTree) -> str:
    parts = []
    for block in tree.blocks:
        parts.append(" ".join(cell for row in block.rows for cell in row) or block.text)
    return "\n".join(part for part in parts if part)


# Compare the two readings of one PDF: numbers, headings, tables, text and missing pages.
def compare_file(tree: DocumentTree, content: list[dict]) -> FileComparison:
    mineru = mineru_text(content)
    pymupdf = tree_text(tree)
    mineru_numbers = numbers_and_dates(mineru)
    pymupdf_numbers = numbers_and_dates(pymupdf)
    blocks = _content_blocks(content)
    tables = [block for block in blocks if block.get("type") == "table"]
    pages_with_blocks = {block.get("page_idx", 0) for block in blocks}
    return FileComparison(
        mineru_only_numbers=mineru_numbers - pymupdf_numbers,
        # Page furniture counts here: a footer number is in MinerU's output, not lost.
        pymupdf_only_numbers=pymupdf_numbers - numbers_and_dates(mineru_text(content, True)),
        mineru_headings=sum(1 for b in blocks if b.get("text_level", 0) >= 1),
        pymupdf_headings=sum(1 for b in tree.blocks if b.type == "heading"),
        mineru_tables=len(tables),
        pymupdf_tables=sum(1 for b in tree.blocks if b.type == "table"),
        mineru_chars=len(mineru),
        pymupdf_chars=len(pymupdf),
        mineru_missing_pages=max(tree.pages - len(pages_with_blocks), 0),
        # A table without a body goes on from the page before: MinerU put its rows there.
        mineru_tables_without_body=sum(1 for table in tables if not table.get("table_body")),
        mineru_only_table_numbers=numbers_and_dates(mineru_text(tables)) - pymupdf_numbers,
    )
