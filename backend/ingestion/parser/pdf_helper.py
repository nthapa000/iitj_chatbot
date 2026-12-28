"""PyMuPDF helper pass for every PDF: page count, text layer, hidden text, numbers and dates."""

import re
from dataclasses import dataclass

import pymupdf

from ingestion.parser.legacy_hindi import is_legacy_font, kruti_dev_to_unicode

WHITE_COLOUR = 0xFFFFFF
MIN_VISIBLE_FONT_SIZE = 2.0  # text under 2 pt cannot be read by a person
MIN_TEXT_CHARS_PER_PAGE = 20  # fewer visible characters than this: the page has no text layer
BOLD_FLAG = 16  # PyMuPDF span flag for bold
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE = re.compile(
    rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS})\w*\s+\d{{4}}|\b\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{2,4}}",
    re.IGNORECASE,
)
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


class PdfUnreadableError(Exception):
    """The bytes are not a PDF we can open (damaged, empty or password protected)."""


@dataclass(frozen=True)
class Line:
    """The visible text of one line, its biggest font size and where it sits on the page."""

    text: str
    page: int  # 1-based
    bbox: tuple[float, float, float, float]  # fractions of the page, 0 to 1
    size: float
    bold: bool
    page_height: float  # in points, to turn a fraction of the page back into points


@dataclass(frozen=True)
class NumberHit:
    """A number or date as written in the text layer, with its page and position."""

    text: str
    page: int
    bbox: tuple[float, float, float, float]


@dataclass(frozen=True)
class PdfFacts:
    """What the helper pass found out about one PDF."""

    pages: int
    text_pages: int  # pages that have a text layer
    hidden_spans: int  # white or tiny text that was left out of `lines`
    lines: tuple[Line, ...]
    numbers: tuple[NumberHit, ...]
    legacy_spans: int = 0  # Kruti Dev spans converted to Unicode Hindi
    hidden_lines: tuple[Line, ...] = ()  # the hidden text itself, to find copies in OCR output

    @property
    def has_text_layer(self) -> bool:
        return self.text_pages > 0


# Read a PDF once and report its facts; hidden text is flagged and never appears in `lines`.
def read_pdf_facts(data: bytes) -> PdfFacts:
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except RuntimeError as error:
        raise PdfUnreadableError(str(error)) from error
    if document.needs_pass:
        raise PdfUnreadableError("password protected")
    lines, hidden_lines, hidden, legacy, text_pages = [], [], 0, 0, 0
    for page in document:
        page_lines, page_hidden, page_legacy, page_hidden_lines = _page_lines(page)
        lines += page_lines
        hidden += page_hidden
        hidden_lines += page_hidden_lines
        legacy += page_legacy
        text_pages += sum(len(line.text) for line in page_lines) >= MIN_TEXT_CHARS_PER_PAGE
    numbers = [hit for line in lines for hit in _find_numbers(line)]
    return PdfFacts(
        len(document), text_pages, hidden, tuple(lines), tuple(numbers), legacy, tuple(hidden_lines)
    )


# White text and text under 2 pt are drawn but nobody can read them: treat them as hidden.
def _is_hidden_span(span: dict) -> bool:
    return span["color"] == WHITE_COLOUR or span["size"] < MIN_VISIBLE_FONT_SIZE


# The text of a table cell without hidden spans; `extracted` is returned when nothing is hidden.
def visible_cell_text(page: pymupdf.Page, cell: tuple, extracted: str) -> str:
    raw_lines = [
        line
        for block in page.get_text("dict", clip=pymupdf.Rect(cell))["blocks"]
        for line in block.get("lines", [])
    ]
    if not any(_is_hidden_span(span) for line in raw_lines for span in line["spans"]):
        return extracted
    visible = [[span for span in line["spans"] if not _is_hidden_span(span)] for line in raw_lines]
    return " ".join(text.strip() for text in (line_text(spans)[0] for spans in visible)).strip()


# Join the spans of one line; spans in a Kruti Dev font become Unicode. Returns text and count.
def line_text(spans: list[dict]) -> tuple[str, int]:
    pieces, converted = [], 0
    for span in spans:
        legacy = is_legacy_font(span.get("font", ""))
        pieces.append(kruti_dev_to_unicode(span["text"]) if legacy else span["text"])
        converted += legacy
    return "".join(pieces), converted


# The visible lines of one page, how many hidden spans were skipped, Kruti spans converted, and
# the hidden lines.
def _page_lines(page: pymupdf.Page) -> tuple[list[Line], int, int, list[Line]]:
    width, height = page.rect.width, page.rect.height
    lines, hidden_lines, hidden, legacy = [], [], 0, 0
    for block in page.get_text("dict")["blocks"]:
        for raw_line in block.get("lines", []):
            spans = raw_line["spans"]
            visible = [span for span in spans if not _is_hidden_span(span)]
            hidden += len(spans) - len(visible)
            text, converted = line_text(visible)
            legacy += converted
            text = text.strip()
            x0, y0, x1, y1 = raw_line["bbox"]
            bbox = (x0 / width, y0 / height, x1 / width, y1 / height)
            hidden_text = "".join(span["text"] for span in spans if _is_hidden_span(span)).strip()
            if hidden_text:
                hidden_lines.append(
                    Line(hidden_text, page.number + 1, _rounded(bbox), 0, False, height)
                )
            if not text:
                continue
            size = max(span["size"] for span in visible)
            bold = any(span["flags"] & BOLD_FLAG for span in visible)
            lines.append(Line(text, page.number + 1, _rounded(bbox), size, bold, height))
    return lines, hidden, legacy, hidden_lines


# Four fractions with 4 decimals: stable in stored JSON and equal across runs.
def _rounded(bbox: tuple[float, ...]) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = (round(value, 4) for value in bbox)
    return (x0, y0, x1, y1)


# Dates first, then the numbers left in the line, each with the position of its line.
def _find_numbers(line: Line) -> list[NumberHit]:
    dates = [match.group() for match in DATE.finditer(line.text)]
    rest = DATE.sub(" ", line.text)
    numbers = [match.group().rstrip(",.") for match in NUMBER.finditer(rest)]
    return [NumberHit(text, line.page, line.bbox) for text in dates + numbers]
