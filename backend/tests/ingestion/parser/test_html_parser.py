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


# The admission pages put every item of a list into its own column.
def test_list_items_inside_other_tags_and_loose_text_in_a_list_are_kept_once():
    html = """<ul><div class="row"><div><li>Chemistry</li></div><div><li>Physics
      <ul><li>B.S. in Physics</li></ul></li></div></div>Room 105 <b>today</b><li>  </li></ul>"""
    assert texts(parse_html(html), "list") == ["Chemistry\nPhysics B.S. in Physics\nRoom 105 today"]


def test_a_table_inside_a_list_stays_a_table():
    html = "<ul><li>Fees<table><tr><td>Tuition</td><td>1,000</td></tr></table></li></ul>"
    blocks = parse_html(html).blocks
    assert [block.type for block in blocks] == ["para", "table"]
    assert blocks[1].rows == [["Tuition", "1,000"]]


# The question of a FAQ is the button that opens its answer; other buttons are controls.
def test_a_question_inside_an_accordion_button_is_kept():
    html = """<h2 class="accordion-header"><button class="accordion-button collapsed">How long can
      the programme take?</button></h2><div>6 years.</div><button class="btn">Search</button>"""
    tree = parse_html(html)
    assert [block.text for block in tree.blocks] == ["How long can the programme take?", "6 years."]


def test_site_menus_are_dropped_and_the_page_title_stays():
    html = """<div class="top-bg">Skip to content</div><div id="cssmenu"><ul><li>Contact</li></ul>
      </div><div id="maincontent"><h2>Contact</h2><p>Room 12</p></div>
      <div class="footer-bg">Web Policy</div>"""
    assert [block.text for block in parse_html(html).blocks] == ["Contact", "Room 12"]


# The eligibility table prints the GATE rule once, for two programmes.
def test_a_cell_merged_over_rows_belongs_to_every_row_it_covers():
    html = """<table><tr><th>Degree</th><th>GATE</th><th>CGPA</th></tr>
      <tr><td>B.Tech</td><td rowspan="2">Valid score</td><td>6.0</td></tr>
      <tr><td>M.Sc</td><td>6.5</td></tr><tr><td>MCA</td><td>None</td><td>7.0</td></tr></table>"""
    assert parse_html(html).blocks[0].rows[1:] == [
        ["B.Tech", "Valid score", "6.0"],
        ["M.Sc", "Valid score", "6.5"],
        ["MCA", "None", "7.0"],
    ]


# A curriculum has an empty row under a merged cell; the next rows must not move.
def test_a_merged_cell_ends_after_its_rows_also_when_a_row_is_empty_or_short():
    empty = """<table><tr><td>a</td><td rowspan="2">Overload</td></tr><tr></tr>
      <tr><td>e</td><td>f</td></tr></table>"""
    assert parse_html(empty).blocks[0].rows == [["a", "Overload"], ["e", "f"]]
    short = """<table><tr><td>a</td><td>b</td><td rowspan="2">C</td></tr><tr><td>d</td></tr>
      <tr><td>e</td><td>f</td><td>g</td></tr></table>"""
    assert parse_html(short).blocks[0].rows[2] == ["e", "f", "g"]


# A header is repeated over its columns; a long note over a whole table is written once.
def test_a_cell_merged_over_columns_keeps_the_later_cells_in_their_columns():
    html = """<table><tr><th>Category</th><th colspan="2">Early Bird</th><th>Regular</th></tr>
      <tr><td colspan="4">All fees include GST</td></tr>
      <tr><td colspan="3">Student</td><td>3,500</td></tr></table>"""
    assert parse_html(html).blocks[0].rows == [
        ["Category", "Early Bird", "Early Bird", "Regular"],
        ["All fees include GST", "", "", ""],
        ["Student", "", "", "3,500"],
    ]


def test_a_table_inside_a_cell_is_written_once():
    html = """<table><tr><td>Hostel</td><td><table><tr><td>Rent</td><td>12,000</td></tr></table>
      </td></tr></table>"""
    assert parse_html(html).blocks[0].rows == [["Hostel", "Rent 12,000"]]


def test_icon_names_are_dropped_and_a_line_break_separates_words():
    html = """<p><span class="material-icons">biotech</span> Soft matter</p>
      <span>Bruker<br>Model: D8</span>"""
    assert texts(parse_html(html), "para") == ["Soft matter", "Bruker Model: D8"]
