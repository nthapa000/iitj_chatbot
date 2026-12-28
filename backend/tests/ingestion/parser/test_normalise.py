"""Tests for text normalising: hyphenation, glued superscripts, whitespace, language per block."""

from ingestion.parser.normalise import normalise_text, normalise_tree
from ingestion.parser.tree import Block, DocumentTree


def test_a_word_split_by_a_hyphen_at_a_line_end_is_joined():
    assert normalise_text("The regu- lations apply to all stu- dents.") == (
        "The regulations apply to all students."
    )


def test_a_hyphen_after_a_number_is_kept_so_amounts_and_clauses_stay_exact():
    assert normalise_text("Rs. 5000- only") == "Rs. 5000- only"
    assert normalise_text("Clause 6.3- shall apply") == "Clause 6.3- shall apply"


def test_a_real_hyphen_before_and_or_to_is_kept():
    assert normalise_text("pre- and post-registration") == "pre- and post-registration"


def test_a_superscript_glued_to_the_month_gets_a_space():
    assert normalise_text("Last date is 30thOctober 2026 or 1stJuly.") == (
        "Last date is 30th October 2026 or 1st July."
    )


def test_numbers_with_ordinals_followed_by_a_space_are_unchanged():
    assert normalise_text("on the 30th of October") == "on the 30th of October"


def test_extra_spaces_and_line_breaks_in_a_paragraph_become_single_spaces():
    assert normalise_text("Each   academic\nyear  has two\tsemesters.") == (
        "Each academic year has two semesters."
    )


def test_a_list_keeps_its_line_breaks_but_each_line_is_cleaned():
    tree = DocumentTree(
        blocks=[Block(type="list", text="Windows  System\nLinux/Mac   System")],
        method="html",
        quality=1.0,
    )
    assert normalise_tree(tree).blocks[0].text == "Windows System\nLinux/Mac System"


def test_table_cells_are_cleaned_and_the_table_text_is_rebuilt():
    table = Block(
        type="table",
        rows=[["Fee  head", "Amount"], ["Tuition\nfee", "1,25,000"]],
        header_rows=1,
        text="old",
    )
    cleaned = normalise_tree(DocumentTree(blocks=[table], method="pymupdf", quality=0.7)).blocks[0]
    assert cleaned.rows == [["Fee head", "Amount"], ["Tuition fee", "1,25,000"]]
    assert cleaned.text == "Fee head | Amount\nTuition fee | 1,25,000"


# A web page has no line ends, so its hyphens are real; joining broke an application link.
def test_a_hyphen_of_a_web_page_is_kept():
    link = "For Indian- https://erponline.iitj.ac.in/Admission"
    tree = DocumentTree(blocks=[Block(type="para", text=link)], method="html", quality=1.0)
    assert normalise_tree(tree).blocks[0].text == link


def test_language_is_set_again_for_each_block_after_cleaning():
    tree = DocumentTree(
        blocks=[Block(type="para", text="शैक्षणिक   कैलेंडर"), Block(type="para", text="Calendar")],
        method="html",
        quality=1.0,
    )
    assert [block.lang for block in normalise_tree(tree).blocks] == ["hi", "en"]


def test_normalising_twice_gives_the_same_tree():
    tree = DocumentTree(
        blocks=[Block(type="para", text="30thOctober  regu- lations")],
        method="html",
        quality=1.0,
    )
    once = normalise_tree(tree)
    assert normalise_tree(once) == once
