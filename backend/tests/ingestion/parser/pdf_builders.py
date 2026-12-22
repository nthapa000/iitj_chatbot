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
