"""Tests for personal data in documents. Every name and number here is invented."""

import time

import pytest

from ingestion.clean.privacy import HIDDEN_ROWS, scrub_tree, tree_for_index
from ingestion.parser.tree import Block, DocumentTree

PAGE = "https://iitj.ac.in/office-of-academics/en/notices"


def table(*rows: list[str]) -> DocumentTree:
    block = Block(type="table", rows=list(rows), text="", header_rows=1)
    return DocumentTree(blocks=[block], method="mineru", quality=1.0)


def rows_of(*rows: list[str]) -> list[list[str]]:
    return scrub_tree(table(*rows), PAGE).blocks[0].rows


def text_of(text: str, url: str = PAGE) -> str:
    tree = DocumentTree(blocks=[Block(type="para", text=text)], method="html", quality=1.0)
    return scrub_tree(tree, url).blocks[0].text


@pytest.mark.parametrize(
    "header",
    [
        ["S. No", "Appl. No.", "Name of Applicant", "Category"],
        ["Sr.", "Roll Number", "Name", "Dept"],
        ["S.No", "Student Name", "Supervisor", "Title"],
        ["S.No", "Name", "Father's/Husband's Name", "Remark"],
        ["S.No", "Name", "Father's/Husband'sName", "Remark"],
        ["Roll. No.", "Name", "Discipline", "Remark"],
        ["Sl. No. Roll No", "Name", "Department", ""],
        ["S.No", "Appl. No. As per ERP Portal", "Category", "Remark"],
        ["S.No", "Application Ref. No.", "Category", "Remark"],
        ["S.No", "Name of thestudents", "Topic", "Remark"],
        ["S.No", "Student\u2019s Name", "Topic", "Remark"],
        ["S.No", "Name of the selected candidate", "Topic", "Remark"],
        ["S.No", "छात्र का नाम", "विभाग", "टिप्पणी"],
        ["Student Name Student Name (Hindi) Program Department School Supervisor", "", "", ""],
    ],
)
def test_a_list_of_students_keeps_only_its_header(header):
    people = [["1", "x7", "Asha Example", "GEN"], ["2", "x8", "Ravi Sample", "OBC"]]
    assert rows_of(header, *people) == [header, [HIDDEN_ROWS]]


def test_the_header_may_stand_below_a_title_over_the_whole_table():
    title = ["Fifth merit list", "", ""]
    header = ["S. No", "Application No.", "Name"]
    assert rows_of(title, header, ["1", "x7", "Asha Example"]) == [title, header, [HIDDEN_ROWS]]


def test_the_answer_that_nobody_was_selected_stays():
    header = ["S. No", "Application No.", "Name"]
    nobody = ["1", "", "No candidate found suitable"]
    person = ["2", "x8", "Ravi Sample, no candidate selected before"]
    assert rows_of(header, nobody) == [header, nobody]
    assert rows_of(header, nobody, person) == [header, nobody, [HIDDEN_ROWS]]


def test_an_empty_row_is_no_header():
    assert rows_of([], ["Fee", "Amount"]) == [[], ["Fee", "Amount"]]


def test_a_paragraph_with_several_students_is_a_list():
    names = "J08999 Asha Example EE J08998 Ravi Sample CSE J08997 Usha Test ME"
    assert text_of(names) == HIDDEN_ROWS
    assert text_of("यूजी201199991 आशा, यूजी201199992 रवि, यूजी201199993 उषा") == HIDDEN_ROWS


def test_a_table_without_a_header_is_known_by_its_roll_numbers():
    rows = [["1", f"UG20119999{n}", "Asha Example", "EE"] for n in range(1, 5)]
    assert rows_of(*rows) == [[HIDDEN_ROWS]]


# Senate minutes: a decision that applies to everybody stands next to rows about two students.
def test_only_the_rows_of_students_leave_a_table_of_decisions():
    header = ["Item", "Decision"]
    rule = ["18.3", "Preparatory courses count as non-graded"]
    numbers = ["18.4", "316 B.Tech. degrees"]
    student = ["18.5", "Leave of Asha Example (B21CS999) is approved"]
    assert rows_of(header, rule, numbers, student) == [header, rule, numbers, [HIDDEN_ROWS]]


@pytest.mark.parametrize(
    "header",
    [
        ["Name of Venture", "DPIIT/Startup India Registration No"],
        ["Activity", "Registration date"],
        ["Programme", "Number of students"],
        ["7", "Date for email and roll number"],
        ["Slide with name and application number", "1"],
        ["Event: enrolment number issue", "5 July"],
        ["Programme", "Registration number of credits"],
        ["Name of the Student", "Title of Thesis"],
        [
            "Medal",
            "Winner may be any student with a CGPA above 8 who has a roll number on the list",
        ],
    ],
)
def test_other_tables_are_left_alone(header):
    rows = [header, ["Alpha", "12"], ["Beta", "13"]]
    assert rows_of(*rows) == rows


def test_a_written_out_office_address_becomes_readable_and_a_private_one_is_masked():
    assert text_of("office_students[at]iitj[dot]ac[dot]in") == "office_students@iitj.ac.in"
    assert text_of("office\\_academics\\_pg@iitj.ac.in") == "office_academics_pg@iitj.ac.in"
    assert text_of("Ms. Asha Example: p25ph9999@iitj.ac.in") == "Ms. Asha Example: [EMAIL]"
    assert text_of("office@itj.ac.in, asha@ gmail.com") == "office@iitj.ac.in, [EMAIL]"
    assert text_of("Join us (at) 5 pm") == "Join us (at) 5 pm"
    assert text_of("m25che999 [at] iitj [dot] ac [dot] in") == "[EMAIL]"


# A name next to a roll number belongs to a student, also when the number is hidden.
def test_the_name_beside_a_roll_number_is_hidden():
    assert text_of("Leave of Ms. Asha Example (B21CS999) is approved.") == (
        "Leave of [STUDENT] is approved."
    )
    assert text_of("Termination: Ravi K. Sample, Roll No. P18CS999, from July") == (
        "Termination: [STUDENT], from July"
    )
    assert text_of("Asha Example_P18CS999_Request") == "[STUDENT]_Request"
    assert text_of("B21CS999 Asha Example, CSE") == "[STUDENT], CSE"
    assert text_of("Winner: Asha (B21CS999)") == "Winner: [STUDENT]"
    assert text_of("Write m25csa999 on the form") == "Write [ROLL_NO] on the form"


def test_only_the_pages_for_emergencies_keep_their_mobile_numbers():
    text = "Counsellor: +91 98765 43210, help@gmail.com"
    assert text_of(text) == "Counsellor: [PHONE], [EMAIL]"
    page = "https://www.iitj.ac.in/iswc/en/counselling-team"
    assert text_of(text, page) == "Counsellor: +91 98765 43210, [EMAIL]"
    page = "https://iitj.ac.in/health-center/en/empanelled-hospitals"
    assert text_of("Hospital: 9876543210", page) == "Hospital: 9876543210"


def test_the_text_for_the_index_has_no_noise_and_no_personal_data():
    blocks = [Block(type="para", text=text) for text in ("Last Updated: 1 May", "m25csa999")]
    tree = DocumentTree(blocks=blocks, method="html", quality=1.0)
    assert [block.text for block in tree_for_index(tree, PAGE).blocks] == ["[ROLL_NO]"]


# Anybody can write a document, and a slow pattern would stop the whole worker.
@pytest.mark.parametrize(
    "text",
    [
        "Ms. " + "A" * 20_000,
        "Dr. " + "A." * 10_000,
        "Dr. Name" + "_" * 20_000,
        "Aa Aa" + " " * 20_000,
        "Aa " * 7_000,
        "IITJ" + "MS" * 10_000,
        "no " * 7_000,
        "a" * 20_000 + "@" + "a-" * 10_000,
    ],
)
def test_no_text_makes_the_patterns_slow(text):
    start = time.perf_counter()
    text_of(text)
    rows_of([text, "Name"], ["1", text])
    assert time.perf_counter() - start < 1


@pytest.mark.parametrize(
    "rows",
    [
        [["Roll No", "Name"], ["B21CS999", "Asha Example"]],
        [["B21CS999", "Asha"], ["B21CS998", "Ravi"], ["B21CS997", "Usha"]],
        [["Item", "Decision"], ["1", "Leave of B21CS999"], ["2", "Fees"], ["3", "Dates"]],
    ],
)
def test_scrubbing_twice_changes_nothing(rows):
    tree = table(*rows)
    once = scrub_tree(tree, PAGE)
    assert scrub_tree(once, PAGE) == once


# Some PDFs hold the NUL character, which Postgres cannot store.
def test_nul_characters_are_removed_from_text_and_cells():
    blocks = [Block(type="para", text="a\x00b"), Block(type="table", rows=[["c\x00d", "e"]])]
    found = tree_for_index(DocumentTree(blocks=blocks, method="pymupdf", quality=1.0), PAGE).blocks
    assert (found[0].text, found[1].rows) == ("ab", [["cd", "e"]])
