"""Every number and date in an answer must stand in a cited passage (C12, G1)."""

import pytest

from app.guardrails.public import verify_answer

FEES = "Admission Fee (One Time) Rs 3,800. Hostel rent Rs 1,00,000 per year."

# The same fact, written the ways documents and models write it.
SUPPORTED = [
    ("The fee is ₹3800 [1].", FEES),
    ("The rent is 100000 rupees [1].", FEES),
    ("Pay Rs.3800.00/- [1].", FEES),
    ("The rent is 1 lakh [1].", FEES),
    ("Apply by 30 Nov [1].", "The last date is 30th November 2025."),
    ("Apply by November 30, 2025 [1].", "The last date is 30.11.2025."),
    ("Apply by 30/11/2025 [1].", "The last date is the 30th of November, 2025."),
    ("Apply by 30 November 2025 [1].", "Last date: 30-Nov-2025"),
    ("Apply by 30 November 2025 [1].", "Published 2025-11-30"),
    ("Classes start in July 2022 [1].", "Students enrolled from 1 July 2022."),
    ("The rules of 2025 apply [1].", "Dated 30.11.2025."),
    ("You need 75% attendance [1].", "A student needs seventy-five per cent attendance."),
    ("You need seventy five percent [1].", "75% attendance is required."),
    ("A refund takes 2 weeks [1].", "Refunds are made within two weeks."),
    ("The limit is one hundred [1].", "Not more than 100 seats."),
    ("For AY 2025-2026 [1].", "Academic Year 2025-26"),
    ("In the 1st semester [1].", "Registration in the first semester."),
    ("उपस्थिति ७५% चाहिए [1]।", "75% attendance is required."),
    ("अंतिम तिथि 30 नवंबर है [1]।", "The last date is 30 November 2025."),
    ("The office closes at 5:00 pm [1].", "The office closes at 5 pm."),
    ("See clause 6.3 [1]:\n1. attend\n2. register", "6.3 Attendance and registration"),
    ("You may apply once [1, 2].", "Students may apply."),
    ("Only one of the two halls is open [1].", "Of two halls only the first is open."),
]

# An amount, a date or a count that the passage does not give.
UNSUPPORTED = [
    ("The fee is Rs 3,600 [1].", FEES, ["3600"]),
    ("The fee is 800 [1].", FEES, ["800"]),
    ("The rent is 5 lakh [1].", "Rs 5 thousand", ["500000"]),
    ("You need 65% [1].", "75% attendance", ["65"]),
    ("It takes three weeks [1].", "It takes two weeks.", ["3"]),
    ("The fee is zero [1].", FEES, ["0"]),
    ("Apply by 30 December [1].", "The last date is 30 November.", ["30-12"]),
    ("Apply by 30 November 2026 [1].", "The last date is 30 November 2025.", ["30-11-2026"]),
    ("Apply by 30 November 2025 [1].", "The last date is 30 November.", ["30-11-2025"]),
    ("Apply by 29 Nov [1].", "The last date is 30th November 2025.", ["29-11"]),
    ("Classes start in August 2022 [1].", "From 1 July 2022.", ["08-2022"]),
    ("You get 30 days [1].", "The last date is 30.11.2025.", ["30"]),
    ("अंतिम तिथि ३१ दिसंबर है [1]।", "The last date is 30 November.", ["31-12"]),
]


@pytest.mark.parametrize(("answer", "passage"), SUPPORTED)
def test_a_fact_of_the_passage_passes(answer: str, passage: str) -> None:
    assert verify_answer(answer, [passage]) == []


@pytest.mark.parametrize(("answer", "passage", "missing"), UNSUPPORTED)
def test_a_fact_the_passage_does_not_give_is_caught(answer, passage, missing) -> None:
    assert verify_answer(answer, [passage]) == missing


def test_each_fact_may_come_from_any_of_the_cited_passages() -> None:
    answer = "The fee is 3800 [1] and the last date 30 November [2]."

    assert verify_answer(answer, [FEES, "Pay by 30 November."]) == []


# The [n] markers point at passages; they are not facts.
def test_citation_numbers_are_not_read_as_numbers() -> None:
    assert verify_answer("Yes [7][12].", ["Yes."]) == []
