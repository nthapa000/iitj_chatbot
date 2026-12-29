"""The check that a citation's page and box hold the quoted words (PR 6.4.2)."""

import pymupdf
import pytest

from scripts.check_citations import check

QUOTE = "Hostel laundry is collected twice every week by the vendor"


@pytest.fixture
def document():
    with pymupdf.open() as made:
        first = made.new_page(width=600, height=800)
        first.insert_text((50, 100), "A cover page about something else entirely")
        second = made.new_page(width=600, height=800)
        second.insert_text((50, 100), QUOTE)
        made.new_page(width=600, height=800)  # a scanned page has no text
        yield made


def test_the_quoted_words_are_found_on_their_page_and_in_their_box(document) -> None:
    found = check(document, 2, [0.05, 0.08, 0.95, 0.16], QUOTE)

    assert found.page_exists and found.on_page == 1.0 and found.in_box == 1.0


def test_a_wrong_page_or_box_shows(document) -> None:
    wrong_page = check(document, 1, None, QUOTE)
    wrong_box = check(document, 2, [0.05, 0.5, 0.95, 0.6], QUOTE)

    assert wrong_page.on_page < 0.3 and wrong_page.in_box is None
    assert wrong_box.on_page == 1.0 and wrong_box.in_box == 0.0


def test_a_page_that_is_not_there_and_a_page_without_text(document) -> None:
    assert check(document, 9, None, QUOTE).page_exists is False
    scanned = check(document, 3, [0.0, 0.0, 1.0, 1.0], QUOTE)
    assert scanned.page_exists and scanned.on_page is None and scanned.in_box is None


def test_a_passage_running_onto_the_next_page_is_found_across_both(document) -> None:
    found = check(document, 1, None, "A cover page about something else " + QUOTE)

    assert found.on_page < 0.5 and found.with_next == 1.0
