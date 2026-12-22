"""Tests for the HTML parser: page body to a document tree, hidden and boilerplate text removed."""

from pathlib import Path

from ingestion.parser.html import parse_html

FIXTURES = Path(__file__).resolve().parents[4] / "data" / "fixtures" / "iitj"


def load(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def texts(tree, block_type: str) -> list[str]:
    return [block.text for block in tree.blocks if block.type == block_type]


def test_vpn_page_gives_headings_paragraphs_and_a_list_in_page_order():
    tree = parse_html(load("vpn_page_excerpt.html"))
    assert tree.method == "html"
    assert tree.quality == 1.0
    kinds = [block.type for block in tree.blocks]
    assert kinds == ["heading", "heading", "para", "para", "list"]
    assert texts(tree, "heading") == ["IIT Jodhpur", "VPN"]
    assert tree.blocks[1].level == 2
    assert texts(tree, "list") == ["Windows System\nLinux/Mac System"]


def test_scripts_styles_nav_footer_comments_and_form_controls_are_dropped():
    tree = parse_html(load("vpn_page_excerpt.html"))
    everything = " ".join(block.text for block in tree.blocks)
    for unwanted in ("var x", "color:red", "Home", "Copyright", "window-vpn.pdf", "English"):
        assert unwanted not in everything


def test_hidden_elements_and_the_login_marker_never_reach_the_tree():
    tree = parse_html(load("vpn_page_excerpt.html"))
    everything = " ".join(block.text for block in tree.blocks)
    assert "Hidden promo" not in everything
    assert "Another hidden block" not in everything
    assert "RedirectToLoginPage" not in everything
    # Three hidden elements: the two hidden divs and the display:none span holding the marker.
    assert "hidden_html:3" in tree.flags


def test_fee_table_keeps_its_header_row_and_rows_in_order():
    tree = parse_html(load("fee_table_excerpt.html"))
    table = next(block for block in tree.blocks if block.type == "table")
    assert table.header_rows == 1
    assert table.rows == [
        ["Fee head", "Amount (Rs.)"],
        ["Tuition fee", "1,25,000"],
        ["Hostel rent", "12,000"],
    ]


def test_text_directly_inside_a_div_becomes_a_paragraph_with_inline_markup_joined():
    tree = parse_html(load("fee_table_excerpt.html"))
    assert texts(tree, "para")[-1] == "Last date of payment: 10 November 2026"


def test_language_is_set_per_block_from_the_script():
    tree = parse_html(load("hindi_page_excerpt.html"))
    assert [block.lang for block in tree.blocks] == ["hi", "hi", "en"]


def test_page_with_no_text_gives_an_empty_tree_with_zero_quality():
    tree = parse_html("<html><body><nav>menu</nav><script>1</script></body></html>")
    assert tree.blocks == []
    assert tree.quality == 0.0


def test_parsing_the_same_html_twice_gives_the_same_tree():
    html = load("fee_table_excerpt.html")
    assert parse_html(html) == parse_html(html)
