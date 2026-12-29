"""Tests for writing tables as text; the shapes are those of the fee files and curricula."""

from ingestion.chunking.tables import as_lines, fee_rows, table_pieces
from ingestion.parser.tree import Block

FEES = [
    ["SN", "Particulars", "Hosteller (in Rs.)", "Day Scholar (in Rs.)"],
    ["1", "Admission Fee (One Time)", "3,800", "3,800"],
    ["", "A. Semester fees", "A. Semester fees", "A. Semester fees"],
]


def table(rows: list[list[str]], header_rows: int = 1) -> Block:
    return Block(type="table", rows=rows, header_rows=header_rows)


def test_equal_amounts_stay_and_a_row_that_spans_all_columns_is_written_once():
    assert as_lines(table(FEES))[1:] == [
        "1 | Admission Fee (One Time) | 3,800 | 3,800",
        "A. Semester fees",
    ]


# The parser copies a merged cell into every column it covers.
def test_a_long_merged_cell_is_written_once_and_empty_columns_are_dropped():
    prose = "This course introduces the basic ideas of the subject to new students."
    assert as_lines(table([["Content", "", prose, prose]], 0)) == [f"Content | {prose}"]


# The parser leaves the title row of the course before on top of the next course card.
def test_the_title_row_of_an_earlier_course_is_dropped():
    card = [["Title", "Old Course"], ["Title", "New Course"], ["L-T-P", "3-0-0"]]
    assert as_lines(table(card)) == ["Title | New Course", "L-T-P | 3-0-0"]


def test_a_row_of_a_money_table_reads_well_alone():
    assert fee_rows(table(FEES), "fee Fee structure") == [
        "SN: 1; Particulars: Admission Fee (One Time); Hosteller (in Rs.): 3,800; "
        "Day Scholar (in Rs.): 3,800"
    ]


def test_other_tables_and_tables_without_a_header_get_no_rows():
    projects = [["Project", "Amount (Rs.)"], ["Water sensors", "12,00,000"]]
    assert fee_rows(table(projects), "dept_page Research projects") == []
    assert fee_rows(table(FEES, 0), "fee") == []


def test_a_long_table_is_cut_between_rows_and_every_piece_repeats_the_header():
    rows = [["Head", "Amount"], *[[f"Item {n} " + "x " * 40, "100"] for n in range(30)]]
    pieces = table_pieces(table(rows))
    assert len(pieces) > 1
    assert all(piece.startswith("Head | Amount\n") for piece in pieces)
    assert sum(piece.count("Item") for piece in pieces) == 30


# A value must stay under its column when the cell before it is empty.
def test_an_empty_cell_keeps_its_place():
    head = ["Fee", "General", "SC/ST", "PwD", "Never used"]
    rows = [head[:4] + [""], ["Exam fee", "500", "", "250", ""], ["Late fee", "", "", "100", ""]]
    assert as_lines(table(rows)) == [
        "Fee | General | SC/ST | PwD",
        "Exam fee | 500 |  | 250",
        "Late fee |  |  | 100",
    ]


def test_equal_values_in_every_column_are_not_merged():
    rows = [["A", "B", "C"], ["500", "500", "500"]]
    assert as_lines(table(rows))[1] == "500 | 500 | 500"
