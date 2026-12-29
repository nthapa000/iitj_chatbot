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


# Ways an ordinary correct answer writes what the passage says (review of PR 28).
ALSO_SUPPORTED = [
    ("It takes 1 year [1].", "It takes one year."),
    ("The fine is Rs 1000 [1].", "A fine of one thousand rupees."),
    ("The fee is ₹1,000,000 [1].", "The fee is Rs 10 lakh."),
    ("The fee is Rs 50,000 [1].", "Fee: Rs 50K"),
    ("The total is 1 lakh 50 thousand [1].", "Rs 1,50,000"),
    ("The total is two thousand five hundred [1].", "Rs 2,500"),
    ("It costs between 1 lakh and 2 lakh [1].", "Rs 1 lakh to Rs 2 lakh"),
    ("It is Rs 5 500 [1].", "Rs 5,500"),
    ("पाँच हज़ार रुपये [1]।", "Rs 5,000"),
    ("Steps:\n1. Pay the fee\n2. Register [1]", "Pay, then register."),
    ("**1.** Pay\n**2.** Register [1].", "Pay, then register."),
    ("Do (1) payment and (2) registration [1].", "Pay, then register."),
    ("It is open 24/7 [1].", "The library is open 24/7."),
    ("See page 12 of Passage 1 [1-2].", "Yes."),
    ("अंतिम तिथि 15 अक्तूबर है [1]।", "The last date is 15 October 2025."),
    ("Apply by 15 Aug [1].", "अंतिम तिथि 15 अगस्त है।"),
    ("Registration for Semester 2 January 2025 [1].", "Semester 2, January 2025"),
]
# One source for the inventions below: it holds small numbers that must not carry a big claim.
LATE_FEE = "Late fee Rs 500 applies after 5 days. There are 15 seats and 30 students. 2 halls."
INVENTED = [
    "The fine is one lakh rupees [1].",
    "The fine is one crore [1].",
    "The fine is a lakh [1].",
    "The fine is a thousand rupees [1].",
    "You have one month to pay [1].",
    "Pay within a week [1].",
    "Fine 5 hazaar [1].",
    "Fine 5 hazar [1].",
    "Fine paanch hazaar [1].",
    "Fine Rs 5k [1].",
    "Fine ₹5K [1].",
    "Fine Rs 2L [1].",
    "Fine 5 Cr [1].",
    "Fine Rs 5 million [1].",
    "Fine 9 सौ [1].",
    "Fine पाँच हज़ार [1].",
    "Fine Rs 5 500 [1].",
    "Fine two and a half lakh [1].",
    "Fine dedh lakh [1].",
    "Fine 5 lakh 500 [1].",
    "The credits you need are\n**96.** [1]",
    "Attendance required:\n**75)** [1]",
    "**45.** That is the number of days you get [1].",
    "Apply by **15** August [1].",
    "Apply by *August* 30 [1].",
    "| 15 | August |\n[1]",
    "Apply by 15 agast [1].",
    "Apply by 15 julai [1].",
    "Apply by 15 may [1].",
    "Apply by Jul-15 [1].",
    "अंतिम तिथि 15 फ़रवरी [1]।",
    "अंतिम तिथि 15 अप्रेल [1]।",
    "Apply by 30/12 [1].",
    "Apply by 5/2/25 [1].",
]


@pytest.mark.parametrize(("answer", "passage"), ALSO_SUPPORTED)
def test_another_way_of_writing_a_fact_passes(answer: str, passage: str) -> None:
    assert verify_answer(answer, [passage]) == []


@pytest.mark.parametrize("answer", INVENTED)
def test_an_invention_built_from_small_numbers_is_caught(answer: str) -> None:
    assert verify_answer(answer, [LATE_FEE]) != []


# "Rs 1,000,000" must not be read as 10,000 and 0.
def test_western_commas_are_one_number() -> None:
    assert verify_answer("Fine Rs 1,000,000 [1].", ["Rs 1,000 and Rs 0"]) == ["1000000"]


# A publication date, a joining month or a rule's start date is not a deadline.
@pytest.mark.parametrize(
    ("answer", "dated", "missing"),
    [
        ("Under the rules dated 20 February 2023 you need 75% [1].", "2023-02-20", []),
        (
            "You need 75% [1].\nApplies to: students who joined in July 2025.",
            "joined July 2025",
            [],
        ),
        ("The last date to pay is 30 June 2025 [1].", "2025-06-30", ["30-06-2025"]),
        ("Fees are due in July 2025 [1].", "joined July 2025", ["07-2025"]),
        ("फीस की अंतिम तिथि 30 जून 2025 है [1]।", "2025-06-30", ["30-06-2025"]),
    ],
)
def test_the_date_of_a_document_is_not_a_deadline(answer, dated, missing) -> None:
    assert verify_answer(answer, ["You need 75% attendance. Pay the fee."], [dated]) == missing


# "one hundred and fifty" is one amount, not the 100 and the 50 a passage happens to hold.
@pytest.mark.parametrize("answer", ["one hundred and fifty", "two thousand and fifty"])
def test_a_tail_after_a_scale_belongs_to_the_amount(answer: str) -> None:
    passage = "100 seats, 50 rooms and 2,000 books."

    assert verify_answer(f"There are {answer} [1].", [passage]) != []
    assert verify_answer(f"There are {answer} [1].", ["Exactly 150 or 2,050."]) == []


# A passage copied word for word is the plainest correct answer (taken from real chunks).
@pytest.mark.parametrize(
    "passage",
    [
        "Springer. https://doi.org/10.1007/978-3-031-44312-1",
        "IITJ/R&D/2022-23/08 Date: 10.01.2023",
        "The symposium was a two and a half days' event.",
    ],
)
def test_a_copied_passage_passes(passage: str) -> None:
    assert verify_answer(passage, [passage]) == []


# Words that only look like a number, a month or a fraction (second review of PR 28).
@pytest.mark.parametrize(
    "answer",
    [
        "पढ़ाई जारी रखने के लिए फीस भरें [1]।",
        "A student with CGPA below 5 may not register [1].",
        "Up to 2 may be dropped [1].",
        "Clause 4 mai attendance 75% likhi hai [1].",
        "You can do credit transfer and may do semester exchange [1].",
        "Rs 2 lakh and 500 is the deposit [1].",
        "Rs 8 lakh and 4 instalments [1].",
    ],
)
def test_an_ordinary_word_is_not_read_as_a_fact(answer: str) -> None:
    passage = "Rs 2 lakh. Rs 500. Rs 8 lakh in 4 instalments. CGPA 5, clause 4, 75%, up to 2."

    assert verify_answer(answer, [passage]) == []


def test_a_number_on_the_next_line_does_not_swallow_an_amount() -> None:
    assert verify_answer("The fee is 1 lakh [1].", ["Fee Rs 1 lakh\n50 students"]) == []


STILL_INVENTED = [
    "The last date is 5 May [1].",
    "Fine Rs 5-lakh [1].",
    "Fine 5-thousand [1].",
    "Fine 5 thousands [1].",
    "Fine one hundred thousand [1].",
    "Fine पचास हज़ार [1]।",
    "Fine pachas hazaar [1].",
    "Fine bees hazaar [1].",
    "Pay within सोलह दिन [1]।",
    "Printing costs per page 200 rupees [1].",
]


@pytest.mark.parametrize("answer", STILL_INVENTED)
def test_the_second_round_of_inventions_is_caught(answer: str) -> None:
    passage = "Students with CGPA below 5 may apply. Fine Rs 5, 100 seats, 50 rooms, 15 halls."

    assert verify_answer(answer, [passage]) != []


def test_a_fraction_belongs_to_the_number_before_it() -> None:
    passage = "Three and a half lakh. 2 seats."

    assert verify_answer("The fee is two and a half lakh [1].", [passage]) != []


# The date a document was published, in any of the places it is written, is not a deadline.
@pytest.mark.parametrize(
    "answer",
    [
        "The last date for submitting the online scholarship application form is 30 June 2025.",
        "Last date:\n30 June 2025",
        "Register no later than 30 June 2025.",
        "30 जून 2025 से पहले भरें।",
        "Fees are due in June 2025.",
    ],
)
def test_a_published_date_stays_no_deadline(answer: str) -> None:
    passage = "Fee notice. Published June 2025. Pay the fee."

    assert verify_answer(answer, [passage], ["2025-06-30"]) != []


@pytest.mark.parametrize(
    "answer",
    [
        "As per the Fee Payment Notice dated 30 June 2025, pay the fee.",
        "You must pay it, as per the circular of 30 June 2025.",
        "Fees rose. The notice was published in June 2025.",
    ],
)
def test_naming_a_document_by_its_date_is_allowed(answer: str) -> None:
    passage = "Fee notice. Published June 2025. Pay the fee."

    assert verify_answer(answer, [passage], ["2025-06-30"]) == []
