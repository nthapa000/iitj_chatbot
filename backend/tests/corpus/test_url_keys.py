"""Tests for the key that tells which addresses are the same page."""

import pytest

from app.corpus.url_keys import english_key, url_key

SITE = "https://iitj.ac.in"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (f"{SITE}/physics/en/overview", "https://www.iitj.ac.in/Physics/en/Overview/"),
        (f"{SITE}/People?dept=Physics", f"{SITE}/people?ln=en&dept=physics"),
        (f"{SITE}/m/Index/news?lg=en&ep=fw", f"{SITE}/m/index/news"),
    ],
)
def test_variants_of_one_address_have_one_key(first, second):
    assert url_key(first) == url_key(second)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (f"{SITE}/a/en/latest-events?dsl=2&dslID=95b2", f"{SITE}/a/en/latest-events"),
        (f"{SITE}/a/en/fees", f"{SITE}/a/hi/fees"),
        ("https://home.iitj.ac.in/~x/A.html", "https://home.iitj.ac.in/~x/a.html"),
        (f"{SITE}/x", "https://library.iitj.ac.in/x"),
    ],
)
def test_different_pages_have_different_keys(first, second):
    assert url_key(first) != url_key(second)


@pytest.mark.parametrize(
    ("hindi", "english"),
    [
        ("https://www.iitj.ac.in/Physics/hi/Overview", f"{SITE}/physics/en/overview"),
        (f"{SITE}/People?dept=ee&ln=hi", f"{SITE}/People?dept=ee"),
        (f"{SITE}/m/Index/news?lg=hi", f"{SITE}/m/Index/news?lg=en"),
        (f"{SITE}/physics/hi", f"{SITE}/physics/en"),
    ],
)
def test_a_hindi_address_leads_to_its_english_page(hindi, english):
    assert english_key(hindi) == url_key(english)


def test_an_english_address_has_no_translation_key():
    assert english_key(f"{SITE}/physics/en/history") is None
