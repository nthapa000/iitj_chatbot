"""Tests for the date of a letter and the one deadline of a notice."""

from datetime import date

import pytest

from ingestion.clean.dates import closing_date, published_date
from ingestion.parser.tree import Block, DocumentTree


# A file with one paragraph per line; a line with " | " is a row of one table.
def file_of(*lines: str) -> DocumentTree:
    kinds = ["table" if " | " in line else "para" for line in lines]
    blocks = [Block(type=kind, text=line) for kind, line in zip(kinds, lines, strict=True)]
    return DocumentTree(blocks=blocks, method="mineru", quality=1.0)


LETTERHEAD = "Indian Institute of Technology Jodhpur"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Dated: 13th October 2025", date(2025, 10, 13)),
        ("Dated:26.10.2020", date(2020, 10, 26)),
        ("Date: June 21, 2024", date(2024, 6, 21)),
        ("दिनांक/Dated: २९/१०/२०२६", date(2026, 10, 29)),
        ("No. IITJ/REG/2024-25/288 20th February 2025", date(2025, 2, 20)),
        ("No. IITJ/OAA/Circular/2024-25/51 Dated: 08 July 2024", date(2024, 7, 8)),
        ("28 October 2025", date(2025, 10, 28)),
        ("Date: 1.July 2023", date(2023, 7, 1)),
        ("Dated: 05.03.24", date(2024, 3, 5)),
    ],
)
def test_the_date_of_the_letterhead_is_the_published_date(line, expected):
    assert published_date(file_of(LETTERHEAD, line, "Subject: Fees")) == expected


@pytest.mark.parametrize(
    "line",
    [
        "Last date: 14 July 2025",
        "Date of the event: 12 March 2025",
        "Start date 30th October 2026",
        "The seminar takes place on 12 March 2025 in the lecture hall",
        "With reference to Notification No. 12 dated 29 August 2022",
        "Date, Time and venue :- 21st Nov, 2024 at 3:00 PM",
        "Date: 1.6.January 2024",
        "Dated: 32.13.2024",
        "Dated: 17.09.0206",
        "Dated: 9-10 April 2021",
        "Date | 14 July 2025",
        "Enrolled from July 2019 onwards",
    ],
)
def test_another_date_is_not_the_published_date(line):
    assert published_date(file_of(LETTERHEAD, line)) is None


def test_only_the_start_of_the_first_page_is_the_letterhead():
    assert published_date(file_of(*[f"line {n}" for n in range(12)], "Dated: 1 July 2024")) is None
    second_page = file_of(LETTERHEAD, "Dated: 1 July 2024")
    second_page.blocks[1].page = 2
    assert published_date(second_page) is None


# The notice of PLAN 2.4.3: it opens on 30 October, and the rate is valid until 12 November.
def test_the_bank_notice_closes_on_its_end_date():
    notice = file_of(
        "Notice Inviting Quotations from banks for the Investment of Funds",
        "Dated 29.10.2026",
        "Start Date | 30th October 2026\nEnd Date | Up to 03:00 PM on 10th November 2026\n"
        "Quoted Rate of Interest shall be valid for | 12th November 2026",
    )
    assert closing_date(notice) == date(2026, 11, 10)
    assert published_date(notice) == date(2026, 10, 29)


@pytest.mark.parametrize(
    "line",
    [
        "The last date to apply is 14 July 2025.",
        "Last date of receipt of applications: 14.07.2025",
        "Application deadline - July 14, 2025",
        "Apply by 14 July 2025",
        "The last date is extended up to 14 July 2025",
        "आवेदन की अंतिम तिथि 14/07/2025",
        "July 14, 2025: Last date for submitting online applications",
        "Last date of submission of Bids | 25-06-2025 (03:00 PM) | 14-07-2025 (03:00 PM)",
        "Existing deadline | 30 June 2025 | Revised deadline | 14 July 2025",
    ],
)
def test_a_deadline_is_read_from_the_words_around_it(line):
    assert closing_date(file_of("Admission notice", line)) == date(2025, 7, 14)


@pytest.mark.parametrize(
    "lines",
    [
        ["The offer is valid till 14 July 2025"],
        ["Tenure: Up to 31st August 2026"],
        ["Hospitals must accept the new rates on or before 13.10.2025"],
        ["Classes start on 14 July 2025"],
        ["Last date to register: 14 July 2025", "Last date to pay the fee: 18 July 2025"],
        ["Apply before the last date"],
    ],
)
def test_no_deadline_or_more_than_one_gives_none(lines):
    assert closing_date(file_of("Notice", *lines)) is None


def test_the_same_deadline_twice_is_one_deadline():
    assert closing_date(file_of("Last date: 14 July 2025", "Apply by 14.07.2025")) is not None
