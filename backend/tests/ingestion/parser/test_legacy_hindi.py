"""Tests for the Kruti Dev converter, using strings read from the real crawled PDFs."""

import pytest

from ingestion.parser.legacy_hindi import is_legacy_font, kruti_dev_to_unicode


@pytest.mark.parametrize(
    ("legacy", "unicode_text"),
    [
        # The letterhead on many circulars (deck p27).
        ("Hkkjrh; izkS|ksfxdh laLFkku tks/kiqj", "भारतीय प्रौद्योगिकी संस्थान जोधपुर"),
        ("okf\u2019kZd izfrosnu", "वार्षिक प्रतिवेदन"),
        ("jlk;u \u201ckkL=", "रसायन शास्त्र"),
        ("iz;ksx\u201dkkyk", "प्रयोगशाला"),
        (",ebZ", "एमई"),
        ("lh,lbZ", "सीएसई"),
        ("vkbZlhVh", "आईसीटी"),
        ("dk;Z\xd8e", "कार्यक्रम"),
        ("VsDuksy\u201athl", "टेक्नोलॉजीस"),
        ("m\xeds';", "उद्देश्य"),
        ("lkaL\u2014frd", "सांस्कृतिक"),
        ("\xe7eq[k inkf/kdkjh", "प्रमुख पदाधिकारी"),
        ("\xd8-la-", "क्र-सं-"),
        ("ikB\xee\xd8e", "पाठ्यक्रम"),
        ("ck\xe1 xfrfof/k;ksa", "बाह्य गतिविधियों"),
    ],
)
def test_real_kruti_dev_strings_become_unicode_hindi(legacy, unicode_text):
    assert kruti_dev_to_unicode(legacy) == unicode_text


def test_the_short_i_matra_moves_after_the_consonant_and_reph_moves_before_it():
    # "f" is typed before the letter but shown after it; "Z" is typed after but shown before.
    assert kruti_dev_to_unicode("fo|k") == "विद्या"
    assert kruti_dev_to_unicode("orZeku") == "वर्तमान"


def test_ascii_digits_are_kept_so_numbers_still_match_the_source():
    assert kruti_dev_to_unicode("1-") == "1-"
    assert kruti_dev_to_unicode("65 ij") == "65 पर"


def test_converting_text_with_no_legacy_letters_in_it_is_still_safe():
    assert kruti_dev_to_unicode("") == ""
    assert kruti_dev_to_unicode("   ") == "   "


@pytest.mark.parametrize(
    "font",
    ["ABCDEE+Kruti Dev 010", "KrutiDev010", "SPTCAT+KrutiDev040Bold", "Kruti Dev 016"],
)
def test_kruti_dev_fonts_are_recognised_by_name(font):
    assert is_legacy_font(font) is True


@pytest.mark.parametrize("font", ["Arial", "ABCDEE+Mangal", "TimesNewRomanPSMT", "Noto Sans"])
def test_other_fonts_are_not_legacy_hindi(font):
    assert is_legacy_font(font) is False
