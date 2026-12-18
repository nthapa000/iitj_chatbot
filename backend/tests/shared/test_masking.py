"""Tests for PII masking. Every number below is invented, never a real student's."""

import pytest

from app.shared.masking import mask


# All the roll number shapes the owner listed, in any letter case and inside a sentence.
@pytest.mark.parametrize("roll_no", ["m25csa019", "b26cm1010", "p26cs0007", "M25CSA019"])
def test_roll_numbers_are_masked(roll_no: str) -> None:
    assert mask(f"my roll no is {roll_no} and fee is pending") == (
        "my roll no is [ROLL_NO] and fee is pending"
    )


# Indian mobile numbers with the usual prefixes and separators.
@pytest.mark.parametrize(
    "phone", ["9876543210", "+91 98765 43210", "+91-9876543210", "09876543210", "98765-43210"]
)
def test_phone_numbers_are_masked(phone: str) -> None:
    assert mask(f"call me on {phone} please") == "call me on [PHONE] please"


# Aadhaar-like numbers: 12 digits, plain or in groups of four.
@pytest.mark.parametrize("aadhaar", ["234567890123", "2345 6789 0123", "2345-6789-0123"])
def test_aadhaar_like_numbers_are_masked(aadhaar: str) -> None:
    assert mask(f"id {aadhaar} attached") == "id [AADHAAR] attached"


# Personal emails go, including an institute address that contains a roll number.
def test_personal_emails_are_masked() -> None:
    assert mask("mail a.student@gmail.com or m25csa019@iitj.ac.in") == "mail [EMAIL] or [EMAIL]"


# Office emails on the allow-list stay, compared without regard to case.
def test_allow_listed_office_email_is_kept() -> None:
    text = "write to Academics@iitj.ac.in or a.student@gmail.com"

    masked = mask(text, allowed_emails={"academics@iitj.ac.in"})

    assert masked == "write to Academics@iitj.ac.in or [EMAIL]"


# Facts the answer needs must survive: course codes, dates, fees, percentages.
@pytest.mark.parametrize(
    "text",
    [
        "CSL7110 is a core course",
        "classes start on 2026-07-15",
        "the fee is Rs 1,50,000 per semester",
        "you need at least 75% attendance",
        "the major exam is 30th November - 6th December 2026",
    ],
)
def test_text_without_pii_is_unchanged(text: str) -> None:
    assert mask(text) == text


# Several kinds in one message are all masked.
def test_several_kinds_in_one_text_are_all_masked() -> None:
    masked = mask("roll p26cs0007, phone 9876543210, mail x@gmail.com")

    assert masked == "roll [ROLL_NO], phone [PHONE], mail [EMAIL]"
