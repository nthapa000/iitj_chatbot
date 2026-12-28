"""Turn the output of MinerU (`content_list.json`) into our document tree (ADR 0004)."""

from selectolax.lexbor import LexborHTMLParser
from selectolax.lexbor import LexborNode as Node

from ingestion.parser.language import detect_language
from ingestion.parser.tree import Block, DocumentTree

BOX_SCALE = 1000  # MinerU boxes run from 0 to 1000 on both sides of the page
MAX_HEADING_LEVEL = 6
MAX_SPAN = 100  # a merged cell never covers more than this; a wrong value cannot fill the memory
# Page furniture: repeated on every page, never an answer.
SKIPPED_TYPES = {"header", "footer", "page_number", "aside_text"}
# MinerU moves a table or paragraph that goes on in the next column or page into its first part;
# the other parts stay empty and show where the rest of the text is printed.
MERGED_FLAG = "merged_into_previous_block"
# A caption or footnote has the box of its table or picture, not of its own words.
CAPTION_FLAG = "caption"


# Build the tree of one file from MinerU's blocks, in reading order.
def tree_from_content_list(content: list[dict], pages: int) -> DocumentTree:
    blocks: list[Block] = []
    for item in content:
        if item.get("type") not in SKIPPED_TYPES:
            blocks += _blocks_of(item)
    return DocumentTree(blocks=blocks, pages=pages, method="mineru", quality=1.0)


# The text of the page furniture we leave out, so its numbers do not count as lost.
def skipped_text(content: list[dict]) -> str:
    return "\n".join(item.get("text", "") for item in content if item.get("type") in SKIPPED_TYPES)


# One MinerU block gives its caption, its content and its footnote, each when it has text.
def _blocks_of(item: dict) -> list[Block]:
    kind = item["type"]
    caption = _caption_block(item, item.get(f"{kind}_caption"))
    footnote = _caption_block(item, item.get(f"{kind}_footnote"))
    if kind == "table":
        body = [_table_block(item)]
    elif kind == "list":
        body = _text_block(item, "list", item.get("list_items"))
    elif item.get("text_level"):
        level = min(item["text_level"], MAX_HEADING_LEVEL)
        body = _text_block(item, "heading", item.get("text"), level)
    elif kind == "text" and not (item.get("text") or "").strip():
        body = [Block(type="para", flags=[MERGED_FLAG], **_at(item))]
    else:
        content = item.get("text") or item.get("content") or item.get("code_body")
        body = _text_block(item, "para", content)
    return [*caption, *body, *footnote]


# A text block as a list of one, or an empty list when there is no text.
def _text_block(
    item: dict, block_type: str, content: str | list[str] | None, level: int | None = None
) -> list[Block]:
    text = "\n".join(content) if isinstance(content, list) else (content or "")
    if not text.strip():
        return []
    return [Block(type=block_type, level=level, text=text, lang=detect_language(text), **_at(item))]


# A caption or footnote as a paragraph that is marked, because its box is not its own.
def _caption_block(item: dict, content: list[str] | None) -> list[Block]:
    blocks = _text_block(item, "para", content)
    return [block.model_copy(update={"flags": [CAPTION_FLAG]}) for block in blocks]


# The page (from 1) and the box as fractions of the page; an Office file can have no boxes.
def _at(item: dict) -> dict:
    if not item.get("bbox"):
        return {"page": item["page_idx"] + 1}
    bbox = [min(max(value / BOX_SCALE, 0.0), 1.0) for value in item["bbox"]]
    return {"page": item["page_idx"] + 1, "bbox": bbox}


# A table block from its HTML; one without cells was merged into the table before it.
def _table_block(item: dict) -> Block:
    rows, own_text = _table_rows(item.get("table_body") or "")
    if not rows:
        return Block(type="table", flags=[MERGED_FLAG], **_at(item))
    text = "\n".join(" | ".join(row) for row in rows)
    header_rows = 1 if len(rows) > 1 else 0
    lang = detect_language(text)
    return Block(
        type="table",
        rows=rows,
        own_text=own_text,
        header_rows=header_rows,
        text=text,
        lang=lang,
        **_at(item),
    )


# The cells of an HTML table, where a merged cell is repeated in every row and column it covers,
# and the text with every cell once.
def _table_rows(html: str) -> tuple[list[list[str]], str]:
    rows: list[list[str]] = []
    own_cells: list[str] = []
    from_above: dict[int, tuple[int, str]] = {}  # column -> (rows still covered, text)
    for row in LexborHTMLParser(html).css("tr"):
        cells: list[str] = []
        for cell in row.css("td, th"):
            _take_from_above(cells, from_above)
            text = " ".join(cell.text(separator=" ").split())
            own_cells.append(text)
            for _ in range(_span(cell, "colspan")):
                from_above[len(cells)] = (_span(cell, "rowspan") - 1, text)
                cells.append(text)
        _take_from_above(cells, from_above)
        if any(cells):
            rows.append(cells)
    return rows, "\n".join(own_cells)


# Add the cells that a merged cell in a row above still covers at this position.
def _take_from_above(cells: list[str], from_above: dict[int, tuple[int, str]]) -> None:
    while from_above.get(len(cells), (0, ""))[0] > 0:
        left, text = from_above[len(cells)]
        from_above[len(cells)] = (left - 1, text)
        cells.append(text)


# How many rows or columns a cell covers, from 1 to MAX_SPAN.
def _span(cell: Node, name: str) -> int:
    value = cell.attributes.get(name) or ""
    return min(max(int(value), 1), MAX_SPAN) if value.isdecimal() else 1
