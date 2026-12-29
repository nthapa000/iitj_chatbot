"""Tests for finding the sections of a document; each case is a shape found in the real files."""

import pytest

from ingestion.chunking.sections import sections_of
from ingestion.parser.tree import Block, DocumentTree


# A tree from short notation: "# text" is a heading (level 2, as the OCR gives), else a paragraph.
def tree(*lines: str, method: str = "mineru", pages: dict[int, int] | None = None) -> DocumentTree:
    blocks = []
    for index, line in enumerate(lines):
        is_heading = line.startswith("# ")
        text = line.removeprefix("# ")
        page = (pages or {}).get(index, 1)
        level = 2 if is_heading else None
        kind = "heading" if is_heading else "para"
        blocks.append(Block(type=kind, level=level, text=text, page=page))
    return DocumentTree(blocks=blocks, method=method, quality=1.0)


# Each section as its path and its text.
def outline(*lines: str, **options) -> list[tuple[list[str], str]]:
    found = sections_of(tree(*lines, **options))
    return [(s.path, " / ".join(block.text for block in s.blocks)) for s in found]


def test_the_number_of_a_heading_gives_its_depth_not_its_level():
    lines = ["# 6 Evaluation", "# 6.2 Grades", "g", "# 6.3 Attendance", "a", "# 7 Fees", "f"]
    assert outline(*lines) == [
        (["6 Evaluation", "6.2 Grades"], "g"),
        (["6 Evaluation", "6.3 Attendance"], "a"),
        (["7 Fees"], "f"),
    ]


def test_a_paragraph_that_starts_with_a_clause_number_opens_a_section():
    lines = ["# 12 Credits", "# 12.4 MTech", "m", "12.5 Academic Credit Requirements for M.Sc."]
    assert outline(*lines)[-1] == (
        ["12 Credits", "12.5 Academic Credit Requirements for M.Sc."],
        "12.5 Academic Credit Requirements for M.Sc.",
    )


def test_a_date_is_no_clause_number():
    lines = ["# 17 Leave", "l", "17.3.2021 was the date of the meeting."]
    assert outline(*lines) == [(["17 Leave"], "l / 17.3.2021 was the date of the meeting.")]


def test_a_single_number_that_goes_back_is_an_item_of_the_list():
    lines = [
        "# 16 Award",
        "# 16.4 Steps",
        "s",
        "# 4. Successful presentation",
        "# 16.5 Degree",
        "d",
    ]
    assert outline(*lines) == [
        (["16 Award", "16.4 Steps"], "s / 4. Successful presentation"),
        (["16 Award", "16.5 Degree"], "d"),
    ]


def test_a_part_or_schedule_lets_the_numbers_start_again():
    lines = ["# 9 Staff", "s", "# SCHEDULE B", "# 1 Meetings", "m"]
    assert outline(*lines)[-1] == (["SCHEDULE B", "1 Meetings"], "m")


def test_the_part_for_undergraduates_stays_in_the_path():
    lines = ["# A. REGULATIONS FOR UNDERGRADUATE PROGRAMMES", "# 15 Leave", "u"]
    assert outline(*lines) == [(["A. REGULATIONS FOR UNDERGRADUATE PROGRAMMES", "15 Leave"], "u")]


def test_or_between_two_alternatives_does_not_cut_the_clause():
    lines = ["# 14.2 Support", "a. CGPA of 8", "# OR", "b. have qualified GATE"]
    assert outline(*lines) == [(["14.2 Support"], "a. CGPA of 8 / OR / b. have qualified GATE")]


def test_a_heading_with_no_number_stays_under_the_last_numbered_one():
    lines = ["# 5 Courses", "# Electives", "e", "# Labs", "l", "# 6 Fees", "f"]
    assert outline(*lines) == [
        (["5 Courses", "Electives"], "e"),
        (["5 Courses", "Labs"], "l"),
        (["6 Fees"], "f"),
    ]


def test_web_pages_keep_their_own_levels():
    assert outline("# Fees", "# Hostel", "h", method="html") == [(["Hostel"], "h")]


def test_the_list_of_contents_is_left_out():
    contents = " ".join(f"{n}.1 Something {n}" for n in range(1, 12))
    assert outline("# Contents", contents, "# 1 Aim", "a") == [(["1 Aim"], "a")]


# The pages after the list often hold the rules that the letter is about.
def test_the_list_of_receivers_is_left_out_up_to_the_end_of_its_page():
    lines = ["No. 5", "Subject: Rules", "The rules are attached.", "Copy to:", "1. Director"]
    found = outline(*lines, "Annexure", "1. Leave", pages={5: 2, 6: 2})
    assert found == [
        ([], "No. 5 / Subject: Rules / The rules are attached."),
        (["Annexure"], "1. Leave"),
    ]


# Course cards head their syllabus with "Contents".
def test_the_syllabus_under_a_contents_heading_is_kept():
    lines = ["# 1 Aim", "a", "# Contents", "Acids and bases: the pKa scale.", "# 2 Books", "b"]
    assert "Acids and bases" in str(outline(*lines))


def test_a_line_about_the_distribution_of_credits_drops_nothing():
    lines = ["No. 5", "Subject: Credits", "Rules.", "Distribution of Credits (M.Tech.)", "24 core"]
    assert "24 core" in str(outline(*lines))


def test_an_abstract_full_of_decimals_is_kept():
    words = "The sample was heated and the measured value rose from the first run to the next one "
    abstract = " ".join(f"{words}{n}.5 Kelvin." for n in range(12))
    assert outline("# 1 Results", abstract) == [(["1 Results"], abstract)]


def test_no_heading_is_lost_and_a_long_one_is_not_cut():
    long = "6.2 Grades are awarded on a scale of ten points and the grade points of a course count"
    lines = ["# 6 Evaluation", f"# {long}", "g", "# 6.3 A heading at the very end"]
    found = [s.headings + [block.text for block in s.blocks] for s in sections_of(tree(*lines))]
    assert found == [["6 Evaluation", long, "g"], ["6.3 A heading at the very end"]]


# Some cards have no title row; they must not stay under the course before them.
def test_a_card_without_a_title_leaves_the_course_before_it():
    blocks = [
        Block(type="table", rows=[["Title", "Signals"], ["L-T-P", "3-0-0"]]),
        Block(type="table", rows=[["Department", "Physics", "L-T-P [C]", "2-0-0"]]),
    ]
    found = sections_of(DocumentTree(blocks=blocks, method="mineru", quality=1.0))
    assert [section.path for section in found] == [["Signals"], []]


def test_a_distribution_of_something_with_a_dash_drops_nothing():
    lines = ["No. 5", "Subject: Maths", "Rules.", "Distribution - Binomial and normal", "Unit 2"]
    assert "Unit 2" in str(outline(*lines))


def card(*rows: list[str]) -> Block:
    return Block(type="table", rows=list(rows))


def paths_of(*blocks: Block) -> list[list[str]]:
    found = sections_of(DocumentTree(blocks=list(blocks), method="mineru", quality=1.0))
    return [section.path for section in found]


def test_a_card_cut_by_a_page_break_keeps_its_course():
    start = card(["Title", "Quantum Information", "Number", "CY652"])
    rest = card(["Department", "Chemistry", "L-T-P [C]", "3-0-0"])
    assert paths_of(start, rest) == [["Quantum Information"]]


def test_a_table_with_several_cards_gives_every_course_its_own_part():
    rows = [
        ["Title", "Mathematics II", "Number", "MAL1"],
        ["L-T-P", "3-0-0", "", ""],
        ["Title", "Electromagnetism", "Number", "PHL1"],
        ["L-T-P", "3-0-0", "", ""],
    ]
    assert paths_of(card(*rows)) == [["Mathematics II"], ["Electromagnetism"]]


@pytest.mark.parametrize(
    "line", ["Copy to – for kind information", "Copy to: for kind information"]
)
def test_a_list_of_receivers_for_information_is_left_out(line):
    lines = ["No. 5", "Subject: Rules", "The rules are attached.", line, "1. Director"]
    assert "Director" not in str(outline(*lines))
