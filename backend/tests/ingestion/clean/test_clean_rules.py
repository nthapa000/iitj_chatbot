"""Tests for cleaning a parsed page and for the reasons why a document is not indexed."""

from pathlib import Path

import pytest

from app.corpus.public import load_exclusions
from ingestion.clean.rules import clean_tree, skip_reason
from ingestion.parser.html import parse_html
from ingestion.parser.tree import Block, DocumentTree

EXCLUSIONS = load_exclusions(Path(__file__).parents[4] / "data" / "sources" / "exclusions.yaml")
PAGE = "https://iitj.ac.in/health-center/en/services"


def page(*texts: str, method: str = "html") -> DocumentTree:
    blocks = [Block(type="para", text=text) for text in texts]
    return DocumentTree(blocks=blocks, method=method, quality=1.0)


def reason_of(tree: DocumentTree, url: str = PAGE) -> str | None:
    return skip_reason(url, clean_tree(tree), EXCLUSIONS)


def test_lines_that_change_on_every_visit_are_dropped():
    tree = page(
        "Health Center",
        "Last Updated : 16 Dec 2026 - 12:32 PM",
        "Last updated on : 19 Dec 2026",
        "Today: 28",
        "6 2 3 3 2",
        "arrow_downward \ufe0f",
        "Open today: 9 am to 5 pm",
    )
    texts = [block.text for block in clean_tree(tree).blocks]
    assert texts == ["Health Center", "Open today: 9 am to 5 pm"]


# The arrow icon of the site is followed by an invisible character, which is not a paragraph.
def test_the_arrow_at_the_end_of_a_page_leaves_nothing_behind():
    html = """<h2>Fee</h2><p>Due in July</p>
      <span class="material-icons">arrow_downward</span>\ufe0f"""
    assert [block.text for block in clean_tree(parse_html(html)).blocks] == ["Fee", "Due in July"]


def test_one_line_of_a_list_is_dropped_and_tables_and_files_are_left_alone():
    menu = Block(type="list", text="Doctors\nToday: 28")
    table = Block(type="table", text="Today: 28", rows=[["Today: 28"]])
    html = DocumentTree(blocks=[menu, table], method="html", quality=1.0)
    assert [block.text for block in clean_tree(html).blocks] == ["Doctors", "Today: 28"]
    file = page("Today: 28", method="mineru")
    assert clean_tree(file) == file


FIREWALL = "This page can't be displayed. Contact support. The incident ID is: 123."
LABS = "IIT Jodhpur has established good number of teaching and research laboratories"
BOARD = ["School Faculty Board", "Chairperson: Director of the institute", "Head of School"]


@pytest.mark.parametrize(
    ("texts", "reason"),
    [
        ([FIREWALL], "error_page"),
        (["Office", "Something went wrong", "... Go to home page ..."], "error_page"),
        (["Main", "People", "Peoples not found"], "error_page"),
        (["Chemistry", "Download", "Data Not Available"], "error_page"),
        (["Office of Academics", "Facilities & Labs", "Our Labs", LABS], "default_page"),
        (["Office of Academics", "Administration", *BOARD], "default_page"),
        (["Civil Engineering", "Alumni", "Coming soon..."], "no_content"),
        (["Office of Academics", "Fee", "Fee for PG programmes: click here"], "no_content"),
        (["शैक्षणिक कार्यालय", "शुल्क", "शुल्क संरचना के लिए यहाँ क्लिक करें"], "no_content"),
        (
            [
                "Library",
                "Rooms",
                "Contents will be updated soon. Our two labs are on the first floor of block B.",
            ],
            None,
        ),
        (["Sports", "Events", "Lorem ipsum dolor sit amet, consectetur elit"], "error_page"),
        (["Indian Institute of Technology, Jodhpur", "News", "Old news. " * 90], "default_page"),
        ([], "no_content"),
        (["Health Center", "Services", "The Health Center offers many services."], None),
        (
            ["Helpdesk", "What to do", "Something went wrong with the form? Call " + "us " * 200],
            None,
        ),
    ],
)
def test_pages_without_content_say_why(texts, reason):
    assert reason_of(page(*texts)) == reason


# The site shows these two texts under any wrong address, but they are true on their own page.
def test_a_default_text_is_kept_on_its_own_page():
    tree = page("Office", "Facilities & Labs", "Our Labs", LABS)
    assert reason_of(tree, "https://www.iitj.ac.in/ccei/en/Facilities-Labs") is None


# Five annual reports quote the same sentence somewhere in 200,000 characters.
def test_a_document_that_quotes_a_default_text_is_kept():
    report = page("Annual Report", LABS, method="mineru")
    assert reason_of(report, "https://iitj.ac.in/PageImages/Gallery/03-2025/AR-2018-19.pdf") is None
    assert reason_of(page("Office", "Title", LABS, "More about our labs. " * 100)) is None


# Other hosts and files have no title lines, so all their text counts.
def test_a_short_file_or_page_of_another_host_is_kept():
    tree = page("Holiday on 28 May 2026 instead of 27 May", method="mineru")
    assert reason_of(tree, "https://iitj.ac.in/PageImages/Gallery/05-2026/N-134.pdf") is None
    tree = page("Batch starts 1st January 2027 online")
    assert reason_of(tree, "https://onlinedegree.iitj.ac.in/faq") is None


MAIN_SITE_FILES = "https://intranet.iitj.ac.in/correspondences/assets/uploads/main_website/"
CONTENT = ["Office", "Title", "A long enough text that could be indexed."]


@pytest.mark.parametrize(
    "url",
    [
        "https://libraryopac.iitj.ac.in/cgi-bin/koha/opac-detail.pl?biblionumber=1",
        "https://gallery.iitj.ac.in/index.php?album=2024",
        "https://erponline.iitj.ac.in/",
        "https://old.iitj.ac.in/uploaded_docs/rti/x.pdf",
        "https://www.iitj.ac.in/People?dept=physics",
        "https://iitj.ac.in/m/Index/newsevents?lg=en",
        "https://iitj.ac.in/AtoZ?lg=en",
        "https://library.iitj.ac.in/ssp/subjects/databases.php?letter=A",
        "https://ir.iitj.ac.in/statistics/items/1",
        "https://onlinedegree.iitj.ac.in/terms",
        "https://iitj.ac.in/PageImages/Recruitment/10-2025/Syllabus.pdf",
        "https://iitj.ac.in/Recruitment/Details?type=3052&AdvID=29",
        "https://iitj.ac.in/PageImages/Gallery/06-2026/Advt-65-3-638.pdf",
        "https://intranet.iitj.ac.in/correspondences/assets/uploads/1.pdf",
        MAIN_SITE_FILES + "administration/104. Transfer Order.pdf",
        MAIN_SITE_FILES + "dia/SoftwareUserManuals/MATLABInstallationActivationUserManual.pdf",
        "https://iitj.ac.in/PageImages/Gallery/05-2026/RTI-ResponsesApril-2025-March-2026-6.pdf",
    ],
)
def test_addresses_outside_the_index_are_excluded(url):
    assert reason_of(page(*CONTENT), url) == "excluded"


@pytest.mark.parametrize(
    "url",
    [
        "https://iitj.ac.in/m/Index/idrps-idrcs?lg=en",
        "https://library.iitj.ac.in/ssp/subjects/databases.php?letter=All",
        "https://ir.iitj.ac.in/browse/title",
        MAIN_SITE_FILES + "academics/Circular 66_Revised Ph.D. Student Progress.pdf",
        MAIN_SITE_FILES + "registrar/Circular_Guidelines for Booking and Use.pdf",
        MAIN_SITE_FILES + "establishment-nf/Notification_134.pdf",
        "https://iitj.ac.in/PageImages/Gallery/01-2026/Advt-MDes-XR-Design-AY202627-639.pdf",
        "https://intranet.iitj.ac.in/acad_website/intra/2025_onwords/05_UG-CSE.pdf",
        "https://library.iitj.ac.in/databases.php",
        "https://iitj.ac.in/People/List?dept=physics&c=e8e82313",
        "https://iitj.ac.in/admission/en/recruitment-of-students",
    ],
)
def test_useful_addresses_stay(url):
    assert reason_of(page(*CONTENT), url) is None


TENDERS = "https://iitj.ac.in/PageImages/Tenders/06-2026/"


# Food and transport on campus matter to students; equipment and building works do not (D-038).
@pytest.mark.parametrize(
    ("url", "text", "reason"),
    [
        (TENDERS + "Tender-for-running-Mess-Services.pdf", "Notice inviting tender", None),
        (TENDERS + "Corrigendum-1.pdf", "Hiring of buses and cabs for students", None),
        (TENDERS + "UPS-for-12-nos-of-Hostel.pdf", "Notice inviting tender", "excluded"),
        (TENDERS + "Corrigendum-2.pdf", "Businesses must assess the message", "excluded"),
        (PAGE + "/Quotations-from-Banks.pdf", "Notice inviting quotations", None),
        (PAGE + "/a.pdf", "Gross salary of staff for August", "excluded"),
        (PAGE + "/Staff%20Members%20Salary%20Jan-2024.pdf", "Staff members, Jan 2024", "excluded"),
        (PAGE + "/b.pdf", "Rules " * 80 + "The gross salary of parents must be stated", None),
    ],
)
def test_tenders_and_salary_lists_are_excluded_by_topic(url, text, reason):
    assert reason_of(page(text + " of the institute", method="mineru"), url) == reason


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("school-of-liberal-arts/en/phd-scholars", "excluded"),
        ("mathematics/en/msc-students", "excluded"),
        ("iswc/en/student-team", "excluded"),
        ("school-of-design/en/2024-2026", "excluded"),
        ("computer-science-engineering/en/students", None),
        ("office-of-students/en/scholarships", None),
        ("office-of-international-relations/en/international-students", None),
        ("office-of-students/en/information-for-pwd-students", None),
    ],
)
def test_student_directories_are_excluded(path, reason):
    assert reason_of(page(*CONTENT), "https://iitj.ac.in/" + path) == reason


def test_an_old_hindi_report_is_left_out_and_the_english_one_stays():
    report = "https://iitj.ac.in/PageImages/Gallery/03-2025/AR2014-15%20(Hindi).pdf"
    assert reason_of(page(*CONTENT, method="mineru"), report) == "excluded"
    english = report.replace("Hindi", "English")
    assert reason_of(page(*CONTENT, method="mineru"), english) is None
