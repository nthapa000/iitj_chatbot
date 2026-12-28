"""PyMuPDF helper pass for every PDF: page count, text layer, hidden text, numbers and dates."""

import re
from dataclasses import dataclass, field

import pymupdf

from ingestion.parser.legacy_hindi import is_legacy_font, kruti_dev_to_unicode
from ingestion.parser.pdf_visibility import (
    PageView,
    raw_lines,
)

MIN_TEXT_CHARS_PER_PAGE = 20  # fewer visible characters than this: the page has no text layer
MIN_LEGACY_SHARE = 0.1  # with less text than this in Kruti Dev, the PDF is not a legacy Hindi one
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
    legacy_share: float = 0.0  # share of the characters that were in Kruti Dev
    hidden_lines: tuple[Line, ...] = ()  # the hidden text itself, to find copies in OCR output
    scanner_lines: tuple[Line, ...] = ()  # what a scanner guessed; never exact, so never in `lines`
    scan_pages: frozenset[int] = frozenset()  # 1-based; a picture of the page, not real text

    @property
    def has_text_layer(self) -> bool:
        return self.text_pages > 0

    # Blank or a few symbols in Kruti Dev do not count: the rest of such a PDF is normal text.
    @property
    def is_legacy_hindi(self) -> bool:
        return self.legacy_share >= MIN_LEGACY_SHARE


@dataclass
class _PageText:
    """The text of one page, sorted by who can read it."""

    lines: list[Line] = field(default_factory=list)
    hidden_lines: list[Line] = field(default_factory=list)
    scanner_lines: list[Line] = field(default_factory=list)
    is_scan: bool = False
    hidden_spans: int = 0
    legacy_spans: int = 0
    legacy_chars: int = 0


# Open a PDF with every page turned the way a reader sees it, so all boxes mean the same.
def open_pdf(data: bytes) -> pymupdf.Document:
    document = pymupdf.open(stream=data, filetype="pdf")
    if not document.needs_pass:
        for page in document:
            if page.rotation:
                page.remove_rotation()
    return document


# Read a PDF once and report its facts; hidden text is flagged and never appears in `lines`.
def read_pdf_facts(data: bytes) -> PdfFacts:
    try:
        document = open_pdf(data)
    except RuntimeError as error:
        raise PdfUnreadableError(str(error)) from error
    if document.needs_pass:
        raise PdfUnreadableError("password protected")
    pages = [_page_text(page) for page in document]
    lines = tuple(line for page in pages for line in page.lines)
    page_chars = [sum(len(line.text) for line in page.lines) for page in pages]
    return PdfFacts(
        pages=len(document),
        text_pages=sum(
            chars >= MIN_TEXT_CHARS_PER_PAGE and not page.is_scan
            for chars, page in zip(page_chars, pages, strict=True)
        ),
        hidden_spans=sum(page.hidden_spans for page in pages),
        lines=lines,
        numbers=tuple(hit for line in lines for hit in _find_numbers(line)),
        legacy_spans=sum(page.legacy_spans for page in pages),
        legacy_share=sum(page.legacy_chars for page in pages) / max(sum(page_chars), 1),
        hidden_lines=tuple(line for page in pages for line in page.hidden_lines),
        scanner_lines=tuple(line for page in pages for line in page.scanner_lines),
        scan_pages=frozenset(number for number, page in enumerate(pages, 1) if page.is_scan),
    )


# The text of a table cell without hidden spans; `extracted` is returned when nothing is hidden or
# torn apart.
def visible_cell_text(view: PageView, cell: tuple, extracted: str, is_torn: bool = False) -> str:
    # Reading a part of the page again is slow, so it is done only where hidden text can be.
    if not is_torn and not any(box.intersects(cell) for box in view.hidden_boxes):
        return extracted
    lines = raw_lines(view.page, pymupdf.Rect(cell))
    if not is_torn and not any(view.hides(span) for line in lines for span in line["spans"]):
        return extracted
    visible = [[span for span in line["spans"] if not view.hides(span)] for line in lines]
    return " ".join(text.strip() for text in (line_text(spans)[0] for spans in visible)).strip()


# Join the spans of one line; spans in a Kruti Dev font become Unicode. Returns text and count.
def line_text(spans: list[dict]) -> tuple[str, int]:
    pieces, converted = [], 0
    for span in spans:
        legacy = is_legacy_font(span.get("font", ""))
        pieces.append(kruti_dev_to_unicode(span["text"]) if legacy else span["text"])
        converted += legacy and bool(span["text"].strip())
    return "".join(pieces), converted


# Sort the text of one page: visible, hidden, or guessed by a scanner.
def _page_text(page: pymupdf.Page) -> _PageText:
    view = PageView(page)
    found = _PageText(is_scan=view.is_scan)
    for raw_line in raw_lines(page):
        guessed = [span for span in raw_line["spans"] if view.is_guess(span)]
        real = [(span, view.hides(span)) for span in raw_line["spans"] if span not in guessed]
        visible = [span for span, is_hidden in real if not is_hidden]
        hidden = [span for span, is_hidden in real if is_hidden]
        legacy = [span["text"].strip() for span in visible if is_legacy_font(span.get("font", ""))]
        found.hidden_spans += len(hidden)
        found.legacy_spans += sum(map(bool, legacy))
        found.legacy_chars += sum(map(len, legacy))
        _add_line(found.lines, page, raw_line, visible)
        _add_line(found.hidden_lines, page, raw_line, hidden)
        _add_line(found.scanner_lines, page, raw_line, guessed)
    return found


# Add these spans of a line with their place on the page; blank text adds nothing.
def _add_line(lines: list[Line], page: pymupdf.Page, raw_line: dict, spans: list[dict]) -> None:
    text = line_text(spans)[0].strip()
    if not text:
        return
    width, height = page.rect.width, page.rect.height
    x0, y0, x1, y1 = raw_line["bbox"]
    bbox = _rounded((x0 / width, y0 / height, x1 / width, y1 / height))
    size = max(span["size"] for span in spans)
    bold = any(span["flags"] & BOLD_FLAG for span in spans)
    lines.append(Line(text, page.number + 1, bbox, size, bold, height))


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
