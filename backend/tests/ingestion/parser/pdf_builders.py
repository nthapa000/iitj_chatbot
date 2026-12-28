"""Small PDFs built in code for the parser tests, so no binary fixture is committed."""

import pymupdf

BLACK = (0, 0, 0)
WHITE = (1, 1, 1)
LEFT = 72
TOP = 72
LINE_HEIGHT = 20


# Build a PDF from pages; each page is a list of (text, font size, colour) lines, top to bottom.
def build_pdf(pages: list[list[tuple[str, float, tuple[float, float, float]]]]) -> bytes:
    document = pymupdf.open()
    for lines in pages:
        page = document.new_page()
        for index, (text, size, colour) in enumerate(lines):
            page.insert_text((LEFT, TOP + index * LINE_HEIGHT), text, fontsize=size, color=colour)
    return document.tobytes()


# A PDF made only of a picture, like a scan: pages exist but there is no text layer.
def build_scan_pdf(page_count: int = 1) -> bytes:
    document = pymupdf.open()
    picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 60), False)
    picture.clear_with(200)
    for _ in range(page_count):
        page = document.new_page()
        page.insert_image(pymupdf.Rect(50, 50, 300, 300), pixmap=picture)
    return document.tobytes()


# A page with a white title on a dark blue bar (visible) and, lower, white text on white (hidden).
def build_banner_pdf(title: str, hidden: str) -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 545, 110), color=None, fill=(0, 0.1, 0.4))
    page.insert_text((LEFT, 85), title, fontsize=18, color=WHITE)
    page.insert_text((LEFT, 300), hidden, fontsize=11, color=WHITE)
    page.insert_text((LEFT, 400), "The fee is due in July every year.", fontsize=11, color=BLACK)
    return document.tobytes()


# A scan as scanners save it: a picture of the page over (or under invisible) machine-read text.
def build_scan_with_text_pdf(text: str, invisible: bool = False) -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 80), False)
    picture.clear_with(230)
    if invisible:
        page.insert_image(page.rect, pixmap=picture, keep_proportion=False)
        page.insert_text((LEFT, TOP), text, fontsize=11, render_mode=3)
    else:
        page.insert_text((LEFT, TOP), text, fontsize=11)
        page.insert_image(page.rect, pixmap=picture, keep_proportion=False)
    return document.tobytes()
