"""Tests for PII masking. Every number below is invented, never a real student's."""

import pytest

from app.shared.masking import mask


# All the roll number shapes the owner listed, in any letter case and inside a sentence.
@pytest.mark.parametrize(
    "roll_no", ["m25csa019", "b26cm1010", "p26cs0007", "M25CSA019", "UG201199999", "PH18CS999"]
)
def test_roll_numbers_are_masked(roll_no: str) -> None:
    assert mask(f"my roll no is {roll_no} and fee is pending") == (
        "my roll no is [ROLL_NO] and fee is pending"
    )


# Indian mobile numbers with the usual prefixes and separators.
@pytest.mark.parametrize(
    "phone",
    ["9876543210", "+91 98765 43210", "+91-9876543210", "09876543210", "98765-43210"]
    + ["+91 987 654 3210", "+91 9876 543 210", "(+91) 98765 43210"],
)
def test_phone_numbers_are_masked(phone: str) -> None:
    assert mask(f"call me on {phone} please") == "call me on [PHONE] please"


def test_a_phone_directly_after_a_word_and_a_hyphen_is_masked() -> None:
    assert mask("Mob-9876543210") == "Mob-[PHONE]"


# Application numbers of the admission portals.
@pytest.mark.parametrize("number", ["2025010100123", "IITJJ25MTechCS_102", "IITJ26PhD0042"])
def test_application_numbers_are_masked(number: str) -> None:
    assert mask(f"candidate {number} is selected") == "candidate [APPLICATION_NO] is selected"


# Aadhaar-like numbers: 12 digits, plain or in groups of four.
@pytest.mark.parametrize("aadhaar", ["234567890123", "2345 6789 0123", "2345-6789-0123"])
def test_aadhaar_like_numbers_are_masked(aadhaar: str) -> None:
    assert mask(f"id {aadhaar} attached") == "id [AADHAAR] attached"


# Numbers that start like a year are mostly table columns, so there the word must stand before.
def test_an_aadhaar_that_starts_like_a_year_needs_the_word_before_it() -> None:
    assert mask("My Aadhaar number is 2045 6789 0123") == "My Aadhaar number is [AADHAAR]"


# Personal emails go, including an institute address that contains a roll number.
def test_personal_emails_are_masked() -> None:
    assert mask("mail a.student@gmail.com or m25csa019@iitj.ac.in") == "mail [EMAIL] or [EMAIL]"


# A published address of the institute is a contact, unless its name is that of a student.
def test_institute_emails_are_kept_and_student_ones_are_masked() -> None:
    contacts = "office_academics_pg@iitj.ac.in, office@dia-coe.iitj.ac.in"
    assert mask(contacts) == contacts
    assert mask("kumar.12@iitj.ac.in, x@iitj.ac.in.example.com") == "[EMAIL], [EMAIL]"


# Office emails on the allow-list stay, compared without regard to case.
def test_allow_listed_office_email_is_kept() -> None:
    text = "write to Hostel.Mess@gmail.com or a.student@gmail.com"

    masked = mask(text, allowed_emails={"hostel.mess@gmail.com"})

    assert masked == "write to Hostel.Mess@gmail.com or [EMAIL]"


# Facts the answer needs must survive: course codes, dates, fees, percentages.
@pytest.mark.parametrize(
    "text",
    [
        "CSL7110 is a core course",
        "classes start on 2026-07-15",
        "the fee is Rs 1,50,000 per semester",
        "you need at least 75% attendance",
        "the major exam is 30th November - 6th December 2026",
        "ISBN-13: 978-8123456789 and ISBN 9788123456789",
        "2020 2021 2022 2023",
        "Patent Application No. 202611012345",
        "IFSC Code: CNRB0001234, order IITJ/SPS/I/2025-26/Estate/16, call 0291 280 1234",
    ],
)
def test_text_without_pii_is_unchanged(text: str) -> None:
    assert mask(text) == text


# Several kinds in one message are all masked.
def test_several_kinds_in_one_text_are_all_masked() -> None:
    masked = mask("roll p26cs0007, phone 9876543210, mail x@gmail.com")

    assert masked == "roll [ROLL_NO], phone [PHONE], mail [EMAIL]"


@pytest.mark.parametrize("roll", ["UG201199999", "UG2011 99999", "पीजी 201199999", "J08999"])
def test_older_roll_numbers_are_masked(roll):
    assert mask(f"roll {roll} left") == "roll [ROLL_NO] left"


@pytest.mark.parametrize(
    "number", ["IITJ/RA/PhD/CS/999", "IITJ-RL-Ph.D.-SoLA-999", "992025010199999"]
)
def test_other_forms_of_application_numbers_are_masked(number):
    assert mask(f"candidate {number} is selected") == "candidate [APPLICATION_NO] is selected"


# File names, contract numbers, fees and landlines look a little like personal numbers.
@pytest.mark.parametrize(
    "text",
    [
        "see IITJ_MBA_Fee_2025.pdf and IITJ-PhD-Regulations-2022.pdf",
        "work order IITJ/OIE/2025-26/99",
        "PG 2025 25000 per semester",
        "stipend 60000-70000, hostel fees 65000 75000",
        "call +912912801234",
    ],
)
def test_text_that_looks_like_a_number_of_a_person_stays(text):
    assert mask(text) == text
