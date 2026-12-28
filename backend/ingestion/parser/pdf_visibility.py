"""What a reader can really see on a PDF page: hidden text, and text that a scanner guessed."""

import math
import statistics
from functools import cached_property

import pymupdf

WHITE_COLOUR = 0xFFFFFF
MIN_VISIBLE_FONT_SIZE = 2.0  # text under 2 pt cannot be read by a person
PICTURE_DPI = 100  # enough to see the letters of small text and the colour behind them
POINTS_PER_INCH = 72
LIGHT_GREY = 200  # from 0 black to 255 white; white text on this or lighter cannot be read
MIN_LETTER_CONTRAST = 25  # white letters make some pixels at least this much lighter
SCAN_PICTURE_SHARE = 0.8  # a picture over this share of the page is a scan of the page
MIN_TEXT_CHARS_PER_PAGE = 20  # fewer visible characters than this: the page has no text layer
INVISIBLE_TEXT = 3  # PyMuPDF trace type of text that is placed but not drawn
# Leave the pictures of the page out: copying them is slow and nothing here uses them.
TEXT_ONLY = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES


# The text lines of a page, or of one part of it, as PyMuPDF gives them.
def raw_lines(page: pymupdf.Page, clip: pymupdf.Rect | None = None) -> list[dict]:
    blocks = page.get_text("dict", clip=clip, flags=TEXT_ONLY)["blocks"]
    return [line for block in blocks for line in block.get("lines", [])]


# True when the page is a scan and its text was guessed by the scanner: it lies behind the picture
# or is not drawn at all. Such text has misread digits, so it can confirm nothing.
def is_scanner_text(page: pymupdf.Page) -> bool:
    drawn = page.get_bboxlog()
    page_area = page.rect.get_area()
    scans = [
        order
        for order, (kind, box) in enumerate(drawn)
        if "image" in kind or "imgmask" in kind
        if (pymupdf.Rect(box) & page.rect).get_area() >= SCAN_PICTURE_SHARE * page_area
    ]
    if not scans:
        return False
    on_top = sum(
        len(piece["chars"])
        for piece in page.get_texttrace()
        if piece["seqno"] > scans[-1] and piece["opacity"] > 0 and piece["type"] != INVISIBLE_TEXT
    )
    return on_top < MIN_TEXT_CHARS_PER_PAGE


class HiddenText:
    """Finds the text of one page that nobody can read: tiny, see-through, covered, or white on
    white."""

    def __init__(self, page: pymupdf.Page) -> None:
        self.page = page

    # White text on a coloured bar (a banner, a table header) is readable, so it is not hidden.
    def hides(self, span: dict) -> bool:
        if span["size"] < MIN_VISIBLE_FONT_SIZE or span["alpha"] == 0:
            return True
        return span["color"] == WHITE_COLOUR and not self._shows_white_letters(span["bbox"])

    # Where the hidden text of the page is; most pages have none.
    @cached_property
    def boxes(self) -> list[pymupdf.Rect]:
        spans = [span for line in raw_lines(self.page) for span in line["spans"]]
        return [pymupdf.Rect(span["bbox"]) for span in spans if self.hides(span)]

    # The page as a grey picture, drawn only when the page has white text.
    @cached_property
    def _picture(self) -> pymupdf.Pixmap:
        return self.page.get_pixmap(dpi=PICTURE_DPI, colorspace=pymupdf.csGRAY)

    # True when the box is dark with lighter letters in it. The middle grey is the background,
    # because letters cover less than half; no lighter pixels means the letters are covered.
    def _shows_white_letters(self, bbox: tuple) -> bool:
        picture, scale = self._picture, PICTURE_DPI / POINTS_PER_INCH
        left, top = (max(math.floor(value * scale), 0) for value in bbox[:2])
        right = min(math.ceil(bbox[2] * scale), picture.width)
        bottom = min(math.ceil(bbox[3] * scale), picture.height)
        rows = (row * picture.stride for row in range(top, bottom))
        pixels = [grey for row in rows for grey in picture.samples_mv[row + left : row + right]]
        # No pixels: the text lies outside the page, where nobody can see it.
        if not pixels:
            return False
        background = statistics.median(pixels)
        return background < LIGHT_GREY and max(pixels) >= background + MIN_LETTER_CONTRAST
