"""Merged cells of HTML tables: used for web pages and for the tables of the OCR engine."""

from selectolax.lexbor import LexborNode as Node

MAX_SPAN = 100  # a merged cell never covers more than this; a wrong value cannot fill the memory

# column -> (rows that the merged cell still covers, its text)
FromAbove = dict[int, tuple[int, str]]


# Add the cells that a merged cell in a row above still covers at this position.
def take_from_above(cells: list[str], from_above: FromAbove) -> None:
    while from_above.get(len(cells), (0, ""))[0] > 0:
        left, text = from_above[len(cells)]
        from_above[len(cells)] = (left - 1, text)
        cells.append(text)


# How many rows or columns a cell covers, from 1 to MAX_SPAN.
def span(cell: Node, name: str) -> int:
    value = cell.attributes.get(name) or ""
    return min(max(int(value), 1), MAX_SPAN) if value.isdecimal() else 1
