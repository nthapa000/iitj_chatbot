"""Tests for writing tables as text; the shapes are those of the fee files and curricula."""

import pytest

from ingestion.chunking.tables import (
    as_lines,
    card_title,
    fee_rows,
    is_data_table,
    table_pieces,
)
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


# Two programme electives are two rows with the same words.
def test_two_equal_rows_of_values_are_both_kept():
    rows = [["Type", "Course", "Credits"], ["PE", "Elective", "3"], ["PE", "Elective", "3"]]
    assert as_lines(table(rows)) == [
        "Type | Course | Credits",
        "PE | Elective | 3",
        "PE | Elective | 3",
    ]


def test_one_long_cell_does_not_move_the_values_of_a_grid():
    rows = [["Name", "Sanctioned", "Filled"], ["IIT", "", "75"], ["Note", "x " * 200, "1"]]
    assert as_lines(table(rows))[1] == "IIT |  | 75"


def test_a_long_note_under_a_fee_table_does_not_hide_its_rows():
    note = "Note: " + "the fee is revised from time to time " * 9
    rows = [["Particulars", "Amount"], ["Admission Fee", "3,800"], [note, note]]
    assert fee_rows(table(rows), "fee") == ["Particulars: Admission Fee; Amount: 3,800"]


def test_every_later_piece_repeats_the_name_of_its_group_of_rows():
    rows = [["Code", "Course"], ["Semester II", "Semester II"]]
    rows += [[f"C{n}", "Course " + "x " * 40] for n in range(30)]
    pieces = table_pieces(table(rows))
    assert len(pieces) > 1
    assert all(piece.startswith("Code | Course\nSemester II\n") for piece in pieces)


# A table that goes on from the page before starts with data, which is no header.
def test_a_numbered_first_row_is_not_repeated_as_a_header():
    rows = [["7", "Tuition " + "x " * 40] for _ in range(30)]
    pieces = table_pieces(table(rows))
    assert sum(piece.count("Tuition") for piece in pieces) <= 30
    assert fee_rows(table(rows), "fee") == []


@pytest.mark.parametrize(
    "rows",
    [
        [["Course Title", "Distributed Systems"], ["Title", "DSA"], ["L-T-P", "3-0-0"]],
        [["", "Title", "", "DSA", "Number"], ["L-T-P", "", "", "3-0-0", ""]],
        [["Cat", "Course", "LTP"], ["Title", "DSA", "Number"], ["L-T-P", "0-0-2", ""]],
        [["Title Department", "Title Department", "DSA", "Number L-T-P [C]"], ["x", "y", "", ""]],
    ],
)
def test_the_title_of_a_course_card_is_read_in_every_layout(rows):
    assert card_title(table(rows)) == "DSA"


def test_a_list_with_a_title_column_is_no_course_card():
    assert card_title(table([["Title", "Author"], ["A study", "B"]])) == ""


def test_a_box_of_long_paragraphs_is_no_table_of_values():
    prose = "The board was briefed about the plan. " * 20
    box = table([["", prose], ["", prose], ["a", "b"], ["", prose]])
    assert not is_data_table(box)


def test_a_very_long_first_row_is_not_repeated_on_every_piece():
    rows = [["About " + "x " * 700, "y"], *[[f"Row {n} " + "z " * 40, "1"] for n in range(30)]]
    pieces = table_pieces(table(rows))
    assert sum("About" in piece for piece in pieces) == 1


def test_a_header_of_columns_is_no_stale_title_row():
    rows = [["Course Title", "L-T-P", "Department"], ["Title", "Signals", "EE"]]
    assert as_lines(table(rows))[0] == "Course Title | L-T-P | Department"
    assert card_title(table(rows)) == "Signals"


# A short sentence cut out of a long cell is not the name of a group of rows.
def test_a_sentence_of_a_long_cell_is_not_repeated_as_a_label():
    prose = ("x " * 560 + "end. The board noted the report. ") * 3
    pieces = table_pieces(table([["Item", "Decision"], ["1", "a"], ["", prose]]))
    assert len(pieces) > 1
    assert sum(piece.count("The board noted") for piece in pieces) == 3


# The course number stands in the first of two rows that repeat the title.
def test_two_title_rows_of_the_same_course_are_both_kept():
    rows = [["Title", "Heat Transfer", "MEL3XX0"], ["Title", "Heat Transfer", "L-T-P 3-0-0"]]
    assert "MEL3XX0" in " ".join(as_lines(table(rows)))


@pytest.mark.parametrize("name", ["Description", "L-T-P C", "Course No."])
def test_a_name_of_a_column_is_no_course_title(name):
    rows = [["Course Title", name, "Course no."], ["Signals", "3-0-0", "1"]]
    assert card_title(table(rows)) == ""


def test_merged_header_cells_do_not_stop_the_header_from_repeating():
    head = ["Semester wise plan of the whole programme for students"] * 6 + ["Credits"]
    rows = [head, *[[f"Row {n} " + "z " * 40, "1"] for n in range(30)]]
    assert all("Credits" in piece for piece in table_pieces(table(rows)))


# A heading that the parser cut into two cells still ends the group before it.
def test_a_group_name_is_not_carried_past_the_next_group():
    rows = [["Name", "Talk"], ["Electrical Engineering", "Electrical Engineering"]]
    rows += [["Departm", "ent of Humanities"]]
    rows += [[f"Person {n}", "a talk " + "x " * 40] for n in range(30)]
    later = table_pieces(table(rows))[1:]
    assert later and not any("Electrical" in piece for piece in later)
