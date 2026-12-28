"""Tests for turning a MinerU content list into the document tree (PR 2.3.5)."""

from ingestion.parser.mineru import CAPTION_FLAG, MERGED_FLAG, skipped_text, tree_from_content_list


def block(kind: str, page_idx: int = 0, **fields) -> dict:
    """One MinerU block with a box in MinerU's 0 to 1000 scale."""
    return {"type": kind, "bbox": [100, 200, 900, 400], "page_idx": page_idx, **fields}


def test_a_title_becomes_a_heading_with_page_and_box_as_fractions():
    tree = tree_from_content_list([block("text", 2, text="Fees", text_level=1)], pages=3)
    heading = tree.blocks[0]
    assert (heading.type, heading.level, heading.text) == ("heading", 1, "Fees")
    assert (heading.page, heading.bbox) == (3, [0.1, 0.2, 0.9, 0.4])
    assert (tree.method, tree.pages) == ("mineru", 3)


def test_a_box_just_outside_the_page_is_pulled_back_in():
    item = {"type": "text", "text": "x", "bbox": [-2, 0, 1001, 1000], "page_idx": 0}
    assert tree_from_content_list([item], pages=1).blocks[0].bbox == [0.0, 0.0, 1.0, 1.0]


def test_page_headers_footers_and_numbers_are_left_out_but_footnotes_stay():
    content = [
        block("header", text="IIT Jodhpur"),
        block("page_number", text="7"),
        block("footer", text="Karwar"),
        block("aside_text", text="Received"),
        block("page_footnote", text="* Half fee for SC/ST"),
    ]
    assert [b.text for b in tree_from_content_list(content, 1).blocks] == ["* Half fee for SC/ST"]
    assert skipped_text(content) == "IIT Jodhpur\n7\nKarwar\nReceived"


def test_table_html_becomes_rows_with_caption_and_footnote_around_it():
    html = (
        "<table><tr><td>Head</td><td>Amount</td></tr><tr><td>Tuition</td><td>5000</td></tr></table>"
    )
    content = [
        block("table", table_body=html, table_caption=["Table 1"], table_footnote=["Per semester"])
    ]
    caption, table, footnote = tree_from_content_list(content, 1).blocks
    assert (caption.text, footnote.text) == ("Table 1", "Per semester")
    assert table.rows == [["Head", "Amount"], ["Tuition", "5000"]]
    assert table.header_rows == 1
    assert "Tuition | 5000" in table.text


def test_merged_cells_are_repeated_so_every_row_has_all_columns():
    html = (
        '<table><tr><td rowspan="2">Hostel</td><td>Mess</td></tr><tr><td>Rent</td></tr>'
        '<tr><td colspan="2">Total</td></tr></table>'
    )
    table = tree_from_content_list([block("table", table_body=html)], 1).blocks[0]
    assert table.rows == [["Hostel", "Mess"], ["Hostel", "Rent"], ["Total", "Total"]]
    # The number check needs every cell once; the stored tree does not change.
    assert table.own_text == "Hostel\nMess\nRent\nTotal"
    assert "own_text" not in table.model_dump()


def test_an_absurd_span_cannot_blow_up_memory():
    html = '<table><tr><td colspan="99999999" rowspan="99999999">x</td></tr></table>'
    rows = tree_from_content_list([block("table", table_body=html)], 1).blocks[0].rows
    assert len(rows) == 1 and len(rows[0]) <= 100


def test_a_table_without_cells_is_marked_as_merged_into_the_one_before():
    html = "<table><tr><td>a</td></tr></table>"
    content = [block("table", table_body=html), block("table", 1)]
    first, second = tree_from_content_list(content, 2).blocks
    assert first.flags == []
    assert (second.rows, second.page, second.flags) == ([], 2, [MERGED_FLAG])


def test_list_items_stay_on_their_own_lines_and_captions_are_kept():
    content = [
        block("list", list_items=["(a) Pay", "(b) Register"]),
        block("image", image_caption=["Campus map"], image_footnote=[]),
        block("image", image_caption=[], image_footnote=[]),
    ]
    blocks = tree_from_content_list(content, 1).blocks
    assert [(b.type, b.text) for b in blocks] == [
        ("list", "(a) Pay\n(b) Register"),
        ("para", "Campus map"),
    ]


def test_importing_the_same_output_twice_gives_the_same_tree():
    content = [block("text", text="शुल्क 5000"), block("list", list_items=["a"])]
    assert tree_from_content_list(content, 1) == tree_from_content_list(content, 1)
    assert tree_from_content_list(content, 1).blocks[0].lang == "hi"


def test_an_empty_text_block_is_the_rest_of_the_paragraph_before_it():
    content = [block("text", text="The penalty is"), block("text", 1, text="")]
    first, rest = tree_from_content_list(content, 2).blocks
    assert (first.flags, rest.flags, rest.page) == ([], [MERGED_FLAG], 2)


def test_captions_are_marked_because_their_box_is_the_box_of_the_table():
    content = [block("image", image_caption=["Figure 1"])]
    assert tree_from_content_list(content, 1).blocks[0].flags == [CAPTION_FLAG]
