"""Text clean-up after parsing: hyphenated line ends, glued superscripts, spaces, language."""

import re

from ingestion.parser.language import detect_language
from ingestion.parser.tree import Block, DocumentTree

# "regu- lations" is one word split at a line end, but "pre- and post-" is a real hyphen.
# A letter must come before the hyphen: "Rs. 5000- only" and "Clause 6.3- shall" keep their numbers.
HYPHEN_BREAK = re.compile(r"([^\W\d_])- (?!(?:and|or|to)\b)(?=[a-z])")
# "30thOctober" and "1stJuly": the ordinal and the month were glued by a superscript.
GLUED_ORDINAL = re.compile(r"(\d)(st|nd|rd|th)(?=[A-Z][a-z])")


# Clean one run of text: join hyphenated words, split glued ordinals, collapse all whitespace.
# A web page has no line ends, so a hyphen before a space is a real one there.
def normalise_text(text: str, join_hyphens: bool = True) -> str:
    text = " ".join(text.split())
    if join_hyphens:
        text = HYPHEN_BREAK.sub(r"\1", text)
    return GLUED_ORDINAL.sub(r"\1\2 ", text)


# Clean a list: each line separately, so the items stay on their own lines.
def _normalise_lines(text: str, join_hyphens: bool) -> str:
    lines = (normalise_text(line, join_hyphens) for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


# Clean one block; a table's text is rebuilt from its cleaned cells.
def _normalise_block(block: Block, join_hyphens: bool) -> Block:
    if block.type == "table":
        rows = [[normalise_text(cell, join_hyphens) for cell in row] for row in block.rows]
        text = "\n".join(" | ".join(row) for row in rows)
        return block.model_copy(update={"rows": rows, "text": text, "lang": detect_language(text)})
    clean = _normalise_lines if block.type == "list" else normalise_text
    text = clean(block.text, join_hyphens)
    return block.model_copy(update={"text": text, "lang": detect_language(text)})


# Clean every block of a tree; running it twice gives the same tree.
def normalise_tree(tree: DocumentTree) -> DocumentTree:
    join_hyphens = tree.method != "html"
    blocks = [_normalise_block(block, join_hyphens) for block in tree.blocks]
    return tree.model_copy(update={"blocks": blocks})
