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
INVISIBLE_TEXT = 3  # PyMuPDF trace type of text that is placed but not drawn
NOT_DRAWN = -1  # before the first turn of the drawing order
# Leave the pictures of the page out: copying them is slow and nothing here uses them.
TEXT_ONLY = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES


# The text lines of a page, or of one part of it, as PyMuPDF gives them.
def raw_lines(page: pymupdf.Page, clip: pymupdf.Rect | None = None) -> list[dict]:
    blocks = page.get_text("dict", clip=clip, flags=TEXT_ONLY)["blocks"]
    return [line for block in blocks for line in block.get("lines", [])]


class PageView:
    """Sorts the text of one page: visible, hidden from the reader, or guessed by a scanner."""

    def __init__(self, page: pymupdf.Page) -> None:
        self.page = page

    # A scan is a picture of the page. Most of its text lies behind the picture or is not drawn at
    # all: a scanner guessed it, with misread digits, so it can confirm nothing.
    @cached_property
    def is_scan(self) -> bool:
        turns = list(self._turns.values())
        on_top = sum(turn > self._scan_turn for turn in turns)
        return self._scan_turn != NOT_DRAWN and on_top < len(turns) - on_top

    # True for the text a scanner guessed; a page number stamped on top of the scan is exact.
    def is_guess(self, span: dict) -> bool:
        return self.is_scan and self._turn_of(span) <= self._scan_turn

    # Every character of the page by the point where it starts, with its turn in the drawing order.
    @cached_property
    def _turns(self) -> dict[tuple[float, float], int]:
        turns: dict[tuple[float, float], int] = {}
        for piece in self.page.get_texttrace():
            is_drawn = piece["opacity"] > 0 and piece["type"] != INVISIBLE_TEXT
            turn = piece["seqno"] if is_drawn else NOT_DRAWN
            for _, _, origin, _ in piece["chars"]:
                point = _point(origin)
                # The see-through copy that makes a shadow does not hide the letters themselves.
                turns[point] = max(turn, turns.get(point, NOT_DRAWN))
        return turns

    def _turn_of(self, span: dict) -> int:
        return self._turns.get(_point(span["origin"]), NOT_DRAWN)

    # The turn of the last picture that fills the page.
    @cached_property
    def _scan_turn(self) -> int:
        enough = SCAN_PICTURE_SHARE * self.page.rect.get_area()
        turns = [
            turn
            for turn, (kind, box) in enumerate(self.page.get_bboxlog())
            if "image" in kind or "imgmask" in kind
            if (pymupdf.Rect(box) & self.page.rect).get_area() >= enough
        ]
        return turns[-1] if turns else NOT_DRAWN

    # Filled boxes that nothing shines through, each with its turn.
    @cached_property
    def _solid_boxes(self) -> list[tuple[int, pymupdf.Rect]]:
        return [
            (drawing["seqno"], item[1])
            for drawing in self.page.get_drawings()
            if drawing["fill"] and drawing["fill_opacity"] == 1
            for item in drawing["items"]
            if item[0] == "re"
        ]

    # True when a box was drawn over the text later and hides it, as in a poster with a corrected
    # date. A box can also be cut off or see-through, which the file does not say plainly; so there
    # must be newer text in its place, or no letters to be seen there.
    def _is_covered(self, span: dict) -> bool:
        left, top, right, bottom = span["bbox"]
        # The box of a span is taller than its letters, so the middle half of it is enough.
        quarter = (bottom - top) / 4
        letters = pymupdf.Rect(left + 1, top + quarter, right - 1, bottom - quarter)
        turn = self._turn_of(span)
        covers = [later for later, box in self._solid_boxes if later > turn and letters in box]
        if turn == NOT_DRAWN or not covers:
            return False
        place = pymupdf.Rect(span["bbox"])
        if any(newer > covers[-1] and point in place for point, newer in self._turns.items()):
            return True
        pixels = self._pixels_in(letters)
        return not pixels or max(pixels) - min(pixels) < MIN_LETTER_CONTRAST

    # White text on a coloured bar (a banner, a table header) is readable, so it is not hidden.
    def hides(self, span: dict) -> bool:
        if span["size"] < MIN_VISIBLE_FONT_SIZE or span["alpha"] == 0:
            return True
        if span["color"] == WHITE_COLOUR:
            return not self._shows_white_letters(span["bbox"])
        return self._is_covered(span)

    @cached_property
    def _spans(self) -> list[dict]:
        return [span for line in raw_lines(self.page) for span in line["spans"]]

    # Every piece of text on the page as the file has it, hidden or not.
    @cached_property
    def span_texts(self) -> list[str]:
        return [span["text"] for span in self._spans]

    # Where the hidden text of the page is; most pages have none.
    @cached_property
    def hidden_boxes(self) -> list[pymupdf.Rect]:
        return [pymupdf.Rect(span["bbox"]) for span in self._spans if self.hides(span)]

    # The page as a grey picture, drawn only when white or covered text needs it.
    @cached_property
    def _picture(self) -> pymupdf.Pixmap:
        return self.page.get_pixmap(dpi=PICTURE_DPI, colorspace=pymupdf.csGRAY)

    # The grey values of the page in this box; none when it lies outside of the page.
    def _pixels_in(self, bbox: tuple) -> list[int]:
        picture, scale = self._picture, PICTURE_DPI / POINTS_PER_INCH
        left, top = (max(math.floor(value * scale), 0) for value in tuple(bbox)[:2])
        right = min(math.ceil(bbox[2] * scale), picture.width)
        bottom = min(math.ceil(bbox[3] * scale), picture.height)
        rows = (row * picture.stride for row in range(top, bottom))
        return [grey for row in rows for grey in picture.samples_mv[row + left : row + right]]

    # True when the box is dark with lighter letters in it. The middle grey is the background,
    # because letters cover less than half; no lighter pixels means the letters are covered.
    def _shows_white_letters(self, bbox: tuple) -> bool:
        pixels = self._pixels_in(bbox)
        if not pixels:
            return False
        background = statistics.median(pixels)
        return background < LIGHT_GREY and max(pixels) >= background + MIN_LETTER_CONTRAST


# A point on the page, rounded so that both ways to read the text give the same one.
def _point(origin: tuple[float, float]) -> tuple[float, float]:
    return round(origin[0], 1), round(origin[1], 1)
