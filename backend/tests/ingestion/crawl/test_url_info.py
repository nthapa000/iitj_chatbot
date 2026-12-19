"""Tests for the URL decoder: upload month, slug and id from a gallery file URL."""

from datetime import date

from ingestion.crawler.url_info import decode_url

BASE = "https://iitj.ac.in/PageImages/Gallery"


def test_gallery_pdf_with_numeric_id_gives_month_slug_and_id():
    url = f"{BASE}/02-2026/RevisedDraftadvertisement11Feb2026-639069505324012724.pdf"
    info = decode_url(url)
    assert info.uploaded == date(2026, 2, 1)
    assert info.slug == "RevisedDraftadvertisement11Feb2026"
    assert info.file_id == "639069505324012724"


def test_gallery_pdf_without_id_keeps_the_whole_name_as_slug():
    info = decode_url(f"{BASE}/03-2025/4_Regulation_PG_2022-onwards_20022023.pdf")
    assert info.uploaded == date(2025, 3, 1)
    assert info.slug == "4_Regulation_PG_2022-onwards_20022023"
    assert info.file_id is None


def test_ordinary_page_has_no_month_or_id():
    info = decode_url("https://iitj.ac.in/academics/en/regulations")
    assert info.uploaded is None
    assert info.slug == "regulations"
    assert info.file_id is None


def test_impossible_month_is_ignored():
    assert decode_url(f"{BASE}/13-2025/file.pdf").uploaded is None
