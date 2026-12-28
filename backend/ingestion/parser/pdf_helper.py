"""PyMuPDF helper pass for every PDF: page count, text layer, hidden text, numbers and dates."""

import math
import re
import statistics
from dataclasses import dataclass
from functools import cached_property

import pymupdf

from ingestion.parser.legacy_hindi import is_legacy_font, kruti_dev_to_unicode

WHITE_COLOUR = 0xFFFFFF
MIN_VISIBLE_FONT_SIZE = 2.0  # text under 2 pt cannot be read by a person
PICTURE_DPI = 50  # enough to see the colour behind a line of text
POINTS_PER_INCH = 72
LIGHT_GREY = 200  # from 0 black to 255 white; white text on this or lighter cannot be read
MIN_TEXT_CHARS_PER_PAGE = 20  # fewer visible characters than this: the page has no text layer
# Leave the pictures of the page out: copying them is slow and nothing here uses them.
TEXT_ONLY = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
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


class HiddenText:
    """Finds the text of one page that nobody can read: tiny, or white with white behind it."""

    def __init__(self, page: pymupdf.Page) -> None:
        self.page = page
        self._picture: pymupdf.Pixmap | None = None  # drawn only when the page has white text

    # White text on a coloured bar (a banner, a table header) is readable, so it is not hidden.
    def hides(self, span: dict) -> bool:
        if span["size"] < MIN_VISIBLE_FONT_SIZE:
            return True
        return span["color"] == WHITE_COLOUR and self._is_light_behind(span["bbox"])

    # Where the hidden text of the page is; most pages have none.
    @cached_property
    def boxes(self) -> list[pymupdf.Rect]:
        spans = [span for line in _raw_lines(self.page) for span in line["spans"]]
        return [pymupdf.Rect(span["bbox"]) for span in spans if self.hides(span)]

    # The middle grey of the box is the background: letters cover less than half of it.
    def _is_light_behind(self, bbox: tuple) -> bool:
        if self._picture is None:
            self._picture = self.page.get_pixmap(dpi=PICTURE_DPI, colorspace=pymupdf.csGRAY)
        picture, scale = self._picture, PICTURE_DPI / POINTS_PER_INCH
        left, top = (max(math.floor(value * scale), 0) for value in bbox[:2])
        right = min(math.ceil(bbox[2] * scale), picture.width)
        bottom = min(math.ceil(bbox[3] * scale), picture.height)
        pixels = [
            grey
            for row in range(top, bottom)
            for grey in picture.samples_mv[
                row * picture.stride + left : row * picture.stride + right
            ]
        ]
        # No pixels: the text lies outside the page, where nobody can see it.
        return not pixels or statistics.median(pixels) >= LIGHT_GREY


# The text lines of a page, or of one part of it, as PyMuPDF gives them.
def _raw_lines(page: pymupdf.Page, clip: pymupdf.Rect | None = None) -> list[dict]:
    blocks = page.get_text("dict", clip=clip, flags=TEXT_ONLY)["blocks"]
    return [line for block in blocks for line in block.get("lines", [])]


# The text of a table cell without hidden spans; `extracted` is returned when nothing is hidden.
def visible_cell_text(hidden: HiddenText, cell: tuple, extracted: str) -> str:
    # Reading a part of the page again is slow, so it is done only where hidden text can be.
    if not any(box.intersects(cell) for box in hidden.boxes):
        return extracted
    raw_lines = _raw_lines(hidden.page, pymupdf.Rect(cell))
    if not any(hidden.hides(span) for line in raw_lines for span in line["spans"]):
        return extracted
    visible = [[span for span in line["spans"] if not hidden.hides(span)] for line in raw_lines]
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
    hidden_text = HiddenText(page)
    for raw_line in _raw_lines(page):
        spans = [(span, hidden_text.hides(span)) for span in raw_line["spans"]]
        visible = [span for span, is_hidden in spans if not is_hidden]
        hidden += len(spans) - len(visible)
        text, converted = line_text(visible)
        legacy += converted
        text = text.strip()
        x0, y0, x1, y1 = raw_line["bbox"]
        bbox = _rounded((x0 / width, y0 / height, x1 / width, y1 / height))
        unseen = "".join(span["text"] for span, is_hidden in spans if is_hidden).strip()
        if unseen:
            hidden_lines.append(Line(unseen, page.number + 1, bbox, 0, False, height))
        if not text:
            continue
        size = max(span["size"] for span in visible)
        bold = any(span["flags"] & BOLD_FLAG for span in visible)
        lines.append(Line(text, page.number + 1, bbox, size, bold, height))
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
