"""HTML parser: the page body becomes a document tree; hidden text and page chrome are dropped."""

import re
from dataclasses import dataclass, field

from selectolax.lexbor import LexborHTMLParser
from selectolax.lexbor import LexborNode as Node

from ingestion.crawler.pages import LOGIN_MARKER
from ingestion.parser.language import detect_language
from ingestion.parser.table_spans import FromAbove, span, take_from_above
from ingestion.parser.tree import Block, DocumentTree

# Never content: scripts and styles, the site menu and footer, and form controls.
SKIPPED_TAGS = {"script", "style", "noscript", "template", "nav", "footer", "svg", "iframe"}
SKIPPED_TAGS |= {"select", "button", "input", "textarea", "head"}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# Tags that start a new block; anything else with no such tag inside is text of the current run.
STRUCTURAL_TAGS = HEADING_TAGS | {"p", "ul", "ol", "table", "div", "section", "article", "main"}
STRUCTURAL_TAGS |= {"header", "aside", "li", "tr", "td", "th", "form", "body"}
STRUCTURAL_SELECTOR = ",".join(sorted(STRUCTURAL_TAGS))
HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.IGNORECASE)
TEXT_NODE = "-text"
# The menus and the footer of iitj.ac.in, on every page (D-061).
MENU_ID, MENU_CLASSES = "cssmenu", {"top-bg", "footer-bg"}
ICON_CLASS = "material-icons"  # the text of such an element is the name of a picture
TABLE_PARTS = ("thead", "tbody", "tfoot")
# Titles over several columns stand in the first rows; further down it is a note, written once.
TITLE_ROWS = 2


@dataclass
class _Walk:
    """The blocks found so far, in reading order."""

    blocks: list[Block] = field(default_factory=list)


# Parse one HTML page into a document tree (page 1; HTML has no boxes).
def parse_html(html: str) -> DocumentTree:
    body = LexborHTMLParser(html).body
    walk = _Walk()
    hidden = 0
    if body is not None:
        hidden = sum(_is_hidden(node) for node in body.css("[hidden], [style]"))
        _walk_children(body, walk)
    flags = [f"hidden_html:{hidden}"] if hidden else []
    quality = 1.0 if walk.blocks else 0.0
    return DocumentTree(blocks=walk.blocks, method="html", quality=quality, flags=flags)


# True for an element the browser would not show.
def _is_hidden(node: Node) -> bool:
    attributes = node.attributes
    return "hidden" in attributes or bool(HIDDEN_STYLE.search(attributes.get("style") or ""))


# Never content; but the question of a FAQ is the button that opens its answer.
def _is_skipped(node: Node) -> bool:
    classes = node.attributes.get("class") or ""
    if node.tag == "button" and "accordion" in classes:
        return False
    names = set(classes.split())
    is_menu = node.attributes.get("id") == MENU_ID or bool(MENU_CLASSES & names)
    return is_menu or ICON_CLASS in names or node.tag in SKIPPED_TAGS or _is_hidden(node)


# An element is inline text when it is not a block tag and has no block tag inside it.
def _is_inline(node: Node) -> bool:
    if node.tag == TEXT_NODE:
        return True
    return node.tag not in STRUCTURAL_TAGS and node.css_first(STRUCTURAL_SELECTOR) is None


# The visible text of a node, joined across inline tags, with hidden parts and the marker removed.
def _text_of(node: Node) -> str:
    if node.tag == TEXT_NODE:
        return node.text(strip=False)
    if node.tag == "br":
        return " "
    if _is_skipped(node):
        return ""
    separator = "" if _is_inline(node) else " "
    parts = [_text_of(child) for child in _children(node)]
    return separator + separator.join(parts) + separator if separator else "".join(parts)


# The direct children of a node, text nodes included.
def _children(node: Node) -> list[Node]:
    children = []
    child = node.child
    while child is not None:
        children.append(child)
        child = child.next
    return children


# Collapse whitespace and cut out the login marker the site hides on every page.
def _clean(text: str) -> str:
    return " ".join(text.replace(LOGIN_MARKER, " ").split())


# Add a block when it has any text; the language comes from the script of the text.
def _add_block(walk: _Walk, block_type: str, text: str, **extra) -> None:
    if text:
        walk.blocks.append(Block(type=block_type, text=text, lang=detect_language(text), **extra))


# Go through the children in order: inline pieces next to each other form one paragraph.
def _walk_children(node: Node, walk: _Walk) -> None:
    run: list[str] = []
    for child in _children(node):
        if child.tag != TEXT_NODE and _is_skipped(child):
            continue
        if _is_inline(child):
            run.append(_text_of(child))
        else:
            _add_block(walk, "para", _clean(" ".join(run)))
            run = []
            _walk_block(child, walk)
    _add_block(walk, "para", _clean(" ".join(run)))


# The items of a list, also when other tags are around them, and loose text between them.
def _list_items(node: Node) -> list[str]:
    items, run = [], []
    for child in _children(node):
        if child.tag != TEXT_NODE and _is_skipped(child):
            continue
        if _is_inline(child):
            run.append(_text_of(child))
            continue
        items.append(" ".join(run))
        run = []
        items += [_text_of(child)] if child.tag == "li" else _list_items(child)
    cleaned = [_clean(item) for item in [*items, " ".join(run)]]
    return [item for item in cleaned if item]


# One structural element: a heading, paragraph, list or table, or a container to look inside.
def _walk_block(node: Node, walk: _Walk) -> None:
    if node.tag in HEADING_TAGS:
        _add_block(walk, "heading", _clean(_text_of(node)), level=int(node.tag[1]))
    elif node.tag == "p":
        _add_block(walk, "para", _clean(_text_of(node)))
    # A list around a table is only layout; the table must keep its rows.
    elif node.tag in ("ul", "ol") and node.css_first("table") is None:
        _add_block(walk, "list", "\n".join(_list_items(node)))
    elif node.tag == "table":
        _add_table(node, walk)
    else:
        _walk_children(node, walk)


# The rows of the table itself; those of a table inside a cell belong to that cell.
def _own_rows(table: Node) -> list[Node]:
    rows = []
    for child in _children(table):
        if child.tag in TABLE_PARTS:
            rows += [row for row in _children(child) if row.tag == "tr"]
        elif child.tag == "tr":
            rows.append(child)
    return rows


# One row with its merged cells filled in, so that every value stands in its own column.
def _row_texts(cells: list[Node], from_above: FromAbove, is_title: bool) -> list[str]:
    texts: list[str] = []
    for cell in cells:
        take_from_above(texts, from_above)
        text = _clean(_text_of(cell))
        for column in range(span(cell, "colspan")):
            value = text if column == 0 or is_title else ""
            from_above[len(texts)] = (span(cell, "rowspan") - 1, value)
            texts.append(value)
    take_from_above(texts, from_above)
    # Merged cells to the right of a short row also end one row earlier.
    for column, (left, text) in from_above.items():
        if column >= len(texts) and left > 0:
            from_above[column] = (left - 1, text)
    return texts


# A table block: the cell text of every row, and how many leading rows are all header cells.
def _add_table(table: Node, walk: _Walk) -> None:
    rows, header_rows, still_header = [], 0, True
    from_above: FromAbove = {}
    for row in _own_rows(table):
        cells = [c for c in _children(row) if c.tag in ("td", "th") and not _is_hidden(c)]
        if not cells:
            _row_texts(cells, from_above, is_title=False)  # merged cells count this row too
            continue
        is_title = len(rows) < TITLE_ROWS and len(cells) > 1
        rows.append(_row_texts(cells, from_above, is_title))
        still_header = still_header and all(cell.tag == "th" for cell in cells)
        header_rows += still_header
    if rows:
        text = "\n".join(" | ".join(row) for row in rows)
        walk.blocks.append(
            Block(
                type="table",
                text=text,
                rows=rows,
                header_rows=header_rows,
                lang=detect_language(text),
            )
        )
