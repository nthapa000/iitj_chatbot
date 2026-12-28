"""Tests for the MinerU vs PyMuPDF comparison (PR 2.3.4); content lists are tiny hand-made ones."""

from ingestion.parser.compare import (
    compare_file,
    devanagari_share,
    file_group,
    mineru_text,
    numbers_and_dates,
)
from ingestion.parser.tree import Block, DocumentTree


def pymupdf_tree(blocks: list[Block], pages: int = 1) -> DocumentTree:
    """A small PyMuPDF-style tree for a test."""
    return DocumentTree(blocks=blocks, pages=pages, method="pymupdf", quality=0.7)


def test_numbers_and_dates_ignore_thousand_commas_and_keep_dates() -> None:
    found = numbers_and_dates("Fee is Rs. 1,25,000 due on 30/10/2026 and 5.5% extra")
    assert found == {"125000", "30/10/2026", "5.5"}


def test_mineru_text_skips_headers_footers_and_page_numbers() -> None:
    content = [
        {"type": "header", "text": "IIT Jodhpur", "page_idx": 0},
        {"type": "text", "text": "Fee is 5000", "page_idx": 0},
        {"type": "page_number", "text": "7", "page_idx": 0},
        {"type": "footer", "text": "Page 1", "page_idx": 0},
    ]
    assert mineru_text(content) == "Fee is 5000"


def test_mineru_text_reads_table_cells_from_the_html_body() -> None:
    content = [
        {
            "type": "table",
            "table_body": "<table><tr><td>Tuition</td><td>50,000</td></tr></table>",
            "page_idx": 0,
        }
    ]
    assert "Tuition" in mineru_text(content) and "50,000" in mineru_text(content)


def test_a_number_only_in_mineru_text_is_reported_as_mineru_only() -> None:
    tree = pymupdf_tree([Block(type="para", text="Fee is 5000")])
    content = [{"type": "text", "text": "Fee is 5600", "page_idx": 0}]
    result = compare_file(tree, content)
    assert result.mineru_only_numbers == {"5600"}
    assert result.pymupdf_only_numbers == {"5000"}


def test_counts_of_headings_and_tables_on_both_sides() -> None:
    tree = pymupdf_tree(
        [
            Block(type="heading", level=1, text="Fees"),
            Block(type="table", rows=[["a", "b"]]),
            Block(type="para", text="x"),
        ]
    )
    content = [
        {"type": "text", "text": "Fees", "text_level": 1, "page_idx": 0},
        {"type": "text", "text": "Rules", "text_level": 2, "page_idx": 0},
        {"type": "table", "table_body": "<table><tr><td>a</td></tr></table>", "page_idx": 0},
    ]
    result = compare_file(tree, content)
    assert (result.pymupdf_headings, result.mineru_headings) == (1, 2)
    assert (result.pymupdf_tables, result.mineru_tables) == (1, 1)


def test_pages_with_no_mineru_block_are_counted_as_missing() -> None:
    tree = pymupdf_tree([Block(type="para", text="a")], pages=3)
    content = [{"type": "text", "text": "a", "page_idx": 0}]
    assert compare_file(tree, content).mineru_missing_pages == 2


def test_devanagari_share_is_the_fraction_of_letters_in_devanagari() -> None:
    assert devanagari_share("भारत ab") == 4 / 6
    assert devanagari_share("123 ...") == 0.0


def test_a_text_layer_file_with_most_pages_scanned_is_grouped_as_mostly_scanned() -> None:
    tree = DocumentTree(blocks=[], pages=10, method="pymupdf", quality=0.07)
    assert file_group("yes", "auto", tree) == "mostly_scanned"


def test_file_groups_follow_text_layer_kruti_flag_and_ocr_mode() -> None:
    kruti = DocumentTree(
        blocks=[], pages=1, method="pymupdf", quality=0.7, flags=["legacy_hindi_converted:3"]
    )
    plain = DocumentTree(blocks=[], pages=1, method="pymupdf", quality=0.7)
    assert file_group("yes", "auto", kruti) == "kruti_dev"
    assert file_group("no", "auto", None) == "scan"
    assert file_group("yes", "ocr", plain) == "hindi_text_layer"
    assert file_group("yes", "auto", plain) == "english_text_layer"


def test_a_number_in_a_mineru_footer_is_not_lost_from_the_pymupdf_text() -> None:
    tree = pymupdf_tree([Block(type="para", text="Fee is 5000 Page 7")])
    content = [
        {"type": "text", "text": "Fee is 5000", "page_idx": 0},
        {"type": "page_number", "text": "7", "page_idx": 0},
    ]
    assert compare_file(tree, content).pymupdf_only_numbers == set()


def test_mineru_text_includes_list_items_and_table_captions() -> None:
    content = [
        {"type": "list", "list_items": ["Pay 5000", "Pay 6000"], "page_idx": 0},
        {"type": "table", "table_caption": ["Table 3 fees"], "table_body": "", "page_idx": 0},
    ]
    text = mineru_text(content)
    assert "Pay 5000" in text and "Pay 6000" in text and "Table 3 fees" in text


def test_tables_without_a_body_and_numbers_from_tables_are_counted() -> None:
    tree = pymupdf_tree([Block(type="para", text="Fee is 5000")], pages=2)
    body = "<table><tr><td>7000</td></tr></table>"
    content = [
        {"type": "text", "text": "Fee is 5600", "page_idx": 0},
        {"type": "table", "table_body": body, "page_idx": 0},
        {"type": "table", "table_body": "", "page_idx": 1},
    ]
    result = compare_file(tree, content)
    assert result.mineru_tables_without_body == 1
    assert result.mineru_only_table_numbers == {"7000"}
