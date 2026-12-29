"""Tests for reading the numbers of published lists. Every number and name here is invented."""

import pytest

from app.corpus.public import ListRow, number_key
from ingestion.clean.lists import list_rows
from ingestion.parser.tree import Block, DocumentTree

TITLE = "Shortlisted candidates for the Ph.D. interview"
FIRST = "IITJ_SoLA_25_MSc_CSS_999"
SECOND = "IITJ-RL-Ph.D.-CS-999"


def table(*rows: list[str], page: int = 1) -> Block:
    return Block(type="table", rows=[list(row) for row in rows], page=page)


def tree(*blocks: Block, quality: float = 1.0) -> DocumentTree:
    return DocumentTree(blocks=list(blocks), method="mineru", quality=quality)


def listing(*blocks: Block, title: str = TITLE, doc_type: str = "notice", quality: float = 1.0):
    return list_rows(tree(*blocks, quality=quality), title, doc_type)


HEADER = ["S.No.", "Application No.", "Name", "Status"]


def test_each_number_gives_a_row_with_its_page_and_no_name() -> None:
    rows = listing(
        table(HEADER, ["1", FIRST, "Asha Rao", "Selected"], page=2),
        table(["2", SECOND, "Ravi Kumar", "Waitlisted 3"], page=3),  # no header on the next page
    )

    assert rows == [
        ListRow(number_key(FIRST), 2, "selected", True),
        ListRow(number_key(SECOND), 3, "waitlisted 3", True),
    ]
    assert "Asha" not in str(rows) and "999" not in str([row.status for row in rows])


@pytest.mark.parametrize(
    ("cell", "status"),
    [
        ("Not Shortlisted", "not shortlisted"),
        ("WL-2", "wl-2"),
        ("Provisionally  Selected", "provisionally selected"),
        ("Fee pending", None),
        ("Selected, but documents of Asha are missing", None),
    ],
)
def test_only_a_known_status_word_is_kept(cell: str, status: str | None) -> None:
    [row] = listing(table(HEADER, ["1", FIRST, "Asha Rao", cell]))

    assert row.status == status


def test_numbers_in_lines_of_text_count_too() -> None:
    [row] = listing(Block(type="list", text=f"Roll numbers\n{SECOND}", page=4))

    assert (row.key_hash, row.page) == (number_key(SECOND), 4)


def test_a_number_listed_twice_keeps_its_first_place() -> None:
    rows = listing(table(HEADER, ["1", FIRST, "", ""], page=1), table(["2", FIRST], page=2))

    assert [row.page for row in rows] == [1]


@pytest.mark.parametrize(
    "title",
    [
        "Annual Report 2024-25",
        "Minutes of the Senate meeting: students selected for awards",
        "List of students placed on academic probation",
        "Selected students for the merit-cum-means scholarship",
        "Disciplinary action on the list of students",
        "Hostel room allotment",
    ],
)
def test_other_documents_give_no_rows(title: str) -> None:
    assert listing(table(HEADER, ["1", FIRST, "A", ""]), title=title) == []


@pytest.mark.parametrize("doc_type", ["institutional_data", "dept_page", "regulation"])
def test_only_notices_and_pages_of_offices_and_programmes_are_read(doc_type: str) -> None:
    assert listing(table(HEADER, ["1", FIRST, "A", ""]), doc_type=doc_type) == []


def test_the_first_lines_can_say_that_it_is_a_list() -> None:
    lead = Block(type="para", text="List of candidates called for the written test")

    assert listing(lead, table(HEADER, ["1", FIRST, "A", ""]), title="Notice") != []


def test_a_list_that_was_read_badly_is_unverified() -> None:
    [low] = listing(table(HEADER, ["1", FIRST, "A", ""]), quality=0.9)
    unread = listing(table(HEADER, ["1", FIRST, "A", ""], ["2", "IITJ_S0L??", "B", ""]))

    assert low.verified is False and [row.verified for row in unread] == [False]


# Real admission lists say such words in passing; only the title makes them a matter of conduct.
def test_an_admission_list_is_read_whatever_its_conditions_say() -> None:
    conditions = Block(
        type="para",
        text="List of recommended candidates in the discipline of Chemistry. Financial assistance "
        "follows the rules. A candidate with false details will be debarred and terminated.",
    )

    assert listing(conditions, table(HEADER, ["1", FIRST, "A", ""]), title="Ph.D. admission") != []


@pytest.mark.parametrize(
    "title",
    [
        "Students selected for medical treatment support",
        "Shortlisted students with a disability",
        "छात्रवृत्ति के लिए चयन सूची",
    ],
)
def test_lists_about_health_or_money_are_refused(title: str) -> None:
    assert listing(table(HEADER, ["1", FIRST, "A", ""]), title=title) == []


def test_a_department_of_medical_technologies_is_no_matter_of_health() -> None:
    title = "Shortlisted candidates, Ph.D. in Medical Technologies"

    assert listing(table(HEADER, ["1", FIRST, "A", ""]), title=title) != []


# A long note can stand before the heading of the list itself (review of PR 6.5).
def test_a_list_announced_after_a_long_note_is_read() -> None:
    note = Block(type="para", text="Please note the instructions for reporting. " * 30)
    heading = Block(type="heading", text="LIST OF CANDIDATES SHORTLISTED FOR INTERVIEW")

    rows = listing(note, heading, table(HEADER, ["1", FIRST, "A", ""]), title="Ph.D. Admissions")

    assert len(rows) == 1
