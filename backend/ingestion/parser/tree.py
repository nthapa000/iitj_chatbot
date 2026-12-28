"""The document tree (C2 output): every parsed file becomes blocks with structure, page and box."""

from typing import Literal

from pydantic import BaseModel, Field

BlockType = Literal["heading", "para", "table", "list"]


class Block(BaseModel):
    """One piece of a document: a heading, a paragraph, a list or a table."""

    type: BlockType
    level: int | None = None  # heading level, 1 to 6
    text: str = ""  # a list keeps its items on separate lines
    rows: list[list[str]] = Field(default_factory=list)  # table cells, header rows first
    # A table's text with each merged cell once, for the number check; never stored.
    own_text: str = Field(default="", exclude=True)
    header_rows: int = 0  # how many leading rows of a table are headers
    page: int = 1
    bbox: list[float] | None = None  # [x0, y0, x1, y1] as fractions of the page, 0 to 1
    lang: str = "en"  # "en" or "hi"
    flags: list[str] = Field(default_factory=list)


class DocumentTree(BaseModel):
    """All blocks of one file in reading order, with how it was parsed and how good it is."""

    blocks: list[Block]
    pages: int = 1
    method: str  # html, pymupdf, ... (the layout OCR methods come with PR 2.3b)
    quality: float  # 0 to 1; low quality is flagged for review, never silently indexed
    flags: list[str] = Field(default_factory=list)
