"""Tests for link extraction, sitemap reading and page checks, using recorded iitj.ac.in files."""

from pathlib import Path

from app.corpus.public import load_exclusions
from ingestion.crawler.links import extract_links, parse_sitemap
from ingestion.crawler.pages import PageProblem, page_problem

DATA = Path(__file__).resolve().parents[4] / "data"
FIXTURES = DATA / "fixtures" / "iitj"
EXCLUSIONS = load_exclusions(DATA / "sources" / "exclusions.yaml")
PAGE_URL = "https://iitj.ac.in/office-of-academics/en/Academic-Regulations"


def links_of_excerpt() -> list[str]:
    html = (FIXTURES / "regulations_excerpt.html").read_text(encoding="utf-8")
    return extract_links(html, PAGE_URL, EXCLUSIONS)


def test_relative_links_become_absolute_and_fragments_are_dropped():
    links = links_of_excerpt()
    assert "https://iitj.ac.in/office-of-academics/en/academics" in links
    assert "https://iitj.ac.in/office-of-academics/en/ug-registration-guidelines" in links
    assert "https://iitj.ac.in/office-of-academics/en/index.html" in links


def test_same_page_with_and_without_fragment_is_listed_once():
    links = links_of_excerpt()
    assert links.count("https://iitj.ac.in/office-of-academics/en/ug-registration-guidelines") == 1


def test_gallery_pdfs_are_followed():
    assert (
        "https://iitj.ac.in/PageImages/Gallery/03-2025/2_Academic_Regulations_Final_03_09_2019.pdf"
        in links_of_excerpt()
    )


def test_other_hosts_mail_javascript_and_plain_http_links_are_dropped():
    links = links_of_excerpt()
    assert not any("facebook" in link or "india.gov.in" in link for link in links)
    assert not any(link.startswith(("mailto:", "javascript:", "http://")) for link in links)


def test_excluded_urls_are_dropped():
    assert not any("office-of-stores-purchase" in link for link in links_of_excerpt())


def test_stylesheets_and_icons_are_dropped():
    assert not any(link.endswith((".css", ".ico")) for link in links_of_excerpt())


def test_sitemap_gives_the_loc_urls():
    xml = (FIXTURES / "sitemap_excerpt.xml").read_text(encoding="utf-8")
    assert parse_sitemap(xml) == [
        "https://iitj.ac.in/main/en/iitj",
        "https://iitj.ac.in/office-of-academics/en/academics",
        "https://iitj.ac.in/Office-Of-Academics/en/Fee-Structure",
        "https://iitj.ac.in/office-of-academics/hi/Academic-Regulations",
    ]


def test_site_error_page_with_status_200_is_a_soft_404():
    html = (FIXTURES / "error_page.html").read_text(encoding="utf-8")
    assert page_problem(html) is PageProblem.SOFT_404


def test_page_with_the_login_marker_is_a_login_redirect():
    html = "<html><title>x</title>###147852369$$$_RedirectToLoginPage_%%%963258741!!!</html>"
    assert page_problem(html) is PageProblem.LOGIN


# Every real page carries the marker in two hidden spans (found in the first crawl), so the
# marker alone must not mean "login redirect": only a page with almost no other text does.
def test_normal_page_with_the_hidden_marker_spans_is_not_a_login_redirect():
    marker = "###147852369$$$_RedirectToLoginPage_%%%963258741!!!"
    body = "<p>" + "Attendance rules for every programme. " * 20 + "</p>"
    html = f'<html><title>Regs</title><span class="d-none">{marker}</span>{body}</html>'
    assert page_problem(html) is None


def test_ordinary_page_has_no_problem():
    html = (FIXTURES / "regulations_excerpt.html").read_text(encoding="utf-8")
    assert page_problem(html) is None
