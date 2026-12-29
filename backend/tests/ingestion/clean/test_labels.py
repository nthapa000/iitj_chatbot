"""Tests for the label rules, with addresses and first lines as they are on the website."""

from datetime import date
from time import perf_counter

import pytest

from ingestion.clean.labels import label_document
from ingestion.parser.tree import Block, DocumentTree

SITE = "https://iitj.ac.in"
GALLERY = f"{SITE}/PageImages/Gallery"
INSTITUTE = "Indian Institute of Technology Jodhpur"


# The labels of a file or a web page with these lines.
def labels_of(url: str, *lines: str):
    method = "mineru" if url.lower().endswith(".pdf") else "html"
    blocks = [Block(type="para", text=line) for line in lines]
    return label_document(url, DocumentTree(blocks=blocks, method=method, quality=1.0))


@pytest.mark.parametrize(
    ("url", "lines", "doc_type", "authority"),
    [
        (
            f"{GALLERY}/03-2025/9_Regulations.pdf",
            ["Regulations for M.Tech. Programs", "July 2030"],
            "regulation",
            1,
        ),
        (
            f"{GALLERY}/03-2025/new.pdf",
            [
                "ACADEMIC PROGRAMMES",
                "Rules & Regulations",
                "(For Students enrolled from July 2030)",
            ],
            "regulation",
            1,
        ),
        (
            f"{GALLERY}/06-2026/Academic-Calendar-AY-2026-27-639178076336417495.pdf",
            ["Academic Calendar: Academic Year 2026-27"],
            "calendar",
            1,
        ),
        (
            f"{GALLERY}/06-2025/Summer-Term-Calender-2025-Revised-638852614007519336.pdf",
            [INSTITUTE, "Academic Calendar: Summer Term 2024-25"],
            "calendar",
            1,
        ),
        (
            f"{GALLERY}/07-2026/Fee-structure-for-AY-2026-27-Regular-639186884218584492.pdf",
            ["Fee structure for Academic Year 2026-27"],
            "fee",
            1,
        ),
        (
            f"{SITE}/correspondences/Circular 70.pdf",
            [INSTITUTE, "No. IITJ/OAA/Circular/2026-27/70", "CIRCULAR", "Subject: Make-up exams"],
            "circular",
            1,
        ),
        (
            f"{GALLERY}/11-2025/7.Streamline.PDF",
            ["No. IITJ/R&D/2021-22/07", "CIRCULAR", "Subject: Streamline the Office Process"],
            "circular",
            2,
        ),
        (
            f"{GALLERY}/05-2025/2024-08-01-66ab5dc08b039-1722506688.pdf",
            [
                "No.IITJ/DIR/2024-25/05 Date: 21 June 2024",
                "Office Order",
                "Subject: Constitution of Committee to review the fees structure",
            ],
            "office_order",
            2,
        ),
        (f"{GALLERY}/02-2025/IPR-Policy-638741893294608615.pdf", ["IPR Policy"], "policy", 1),
        (
            f"{GALLERY}/03-2025/2-year-B.Tech-638772039377477445.pdf",
            ["2nd year B.Tech Chemical Engineering Program Structure For AY 2020-21"],
            "program",
            2,
        ),
        (
            "https://intranet.iitj.ac.in/acad_website/intra/4.%20B.Tech%20BB_09102020.pdf",
            ["1. Introduction", "Every life form can be considered as a machine"],
            "program",
            2,
        ),
        (
            f"{SITE}/PageImages/Pages/03-2025/9e3facac-cb16-4c09-857c-7fb7b2ed59d7.pdf",
            [
                "Minutes of Third Meeting",
                "The Senate discussed new regulations for M.Tech. students",
            ],
            "institutional_data",
            4,
        ),
        (
            f"{GALLERY}/03-2025/October-11-12-2023-638767710142699957.pdf",
            ["Conference on Energy", "Registration fee: Indian National: 1000"],
            "dept_page",
            3,
        ),
        (
            f"{GALLERY}/07-2025/NIT-Hostel-638853493157515170.pdf",
            ["Notice Inviting Tender for running Mess Services"],
            "notice",
            2,
        ),
        # "Synthesis" is no thesis.
        (
            f"{GALLERY}/03-2025/Facilities-Asymmetric-Synthesis.pdf",
            ["Asymmetric Synthesis Facilities"],
            "dept_page",
            3,
        ),
        # A brochure that calls for applications is a notice.
        (
            f"{GALLERY}/02-2025/PhD-Admission-Open-July-2025-638760067040486545.pdf",
            ["Department of Chemistry", "Organic Synthesis", "PhD admission is open"],
            "notice",
            2,
        ),
        (
            f"{GALLERY}/12-2026/Brochure-ME-PhD-2026-27-SEM-II.pdf",
            ["The department invites applications for the PhD programme"],
            "notice",
            2,
        ),
        (f"{GALLERY}/03-2025/Newsletter-May.pdf", ["News of May"], "institutional_data", 4),
        # The number of this letter is misread: 0A instead of OA.
        (
            f"{GALLERY}/04-2025/CGPA-Conversion-638797086253041021.pdf",
            ["IITJ/0A/2020-21/11", "TO WHOM IT MAY CONCERN"],
            "policy",
            1,
        ),
        (
            f"{GALLERY}/04-2025/pmrf-general-gudeline-638797.pdf",
            ["General Guidelines for utilisation of the Research Grant"],
            "policy",
            1,
        ),
    ],
)
def test_a_file_gets_its_type_from_its_name_title_and_first_lines(url, lines, doc_type, authority):
    labels = labels_of(url, *lines)
    assert (labels.doc_type, labels.authority) == (doc_type, authority)


@pytest.mark.parametrize(
    ("path", "lines", "doc_type", "authority"),
    [
        (
            "office-of-academics/en/fee-structure",
            ["Office of Academics", "Fee Structure"],
            "fee",
            1,
        ),
        (
            "office-of-academics/en/circulars",
            ["Office of Academics", "Circulars"],
            "office_page",
            2,
        ),
        ("bachelor-of-technology/en/faq", ["Bachelor of Technology", "FAQs"], "faq", 2),
        ("physics/en/phd", ["Physics", "Doctoral Programs"], "program", 3),
        ("physics/en/labs", ["Physics", "Laboratories"], "dept_page", 3),
        ("People/List?dept=physics&c=1", ["Physics", "Head"], "contact", 3),
        ("office-of-students/en/contact", ["Office of Students", "Contact"], "contact", 2),
        ("main/en/nirf-reports", [INSTITUTE, "NIRF Reports"], "institutional_data", 4),
        ("m.tech.-ph.d.-dual-degree/en/faq", ["Dual Degree", "FAQs"], "faq", 2),
        (
            "anti-sexual-harassment-policy/en/policy",
            ["Anti Sexual Harassment", "Policy"],
            "policy",
            1,
        ),
        # A research group, not a rule of its school.
        ("schools/en/tfp", ["School", "Technology Foresight and Policy"], "policy", 3),
        # A teaching centre writes about education policy; that is no rule of the institute.
        (
            "cete/en/education-policy",
            ["Center for Education Technology", "Education Policy"],
            "policy",
            3,
        ),
        # The placement page tells students about scholarships, so it is no report.
        (
            "office-of-students/en/Scholarships-and-Placements",
            ["Office of Students", "Scholarships and Placements"],
            "office_page",
            2,
        ),
    ],
)
def test_a_page_gets_its_type_from_its_address_and_title(path, lines, doc_type, authority):
    labels = labels_of(f"{SITE}/{path}", *lines, "Some text")
    assert (labels.doc_type, labels.authority) == (doc_type, authority)


def test_a_page_of_another_host_is_a_page_of_a_department():
    labels = labels_of("https://icemd.iitj.ac.in/fees", "Conference ICEMD", "Fees")
    assert (labels.doc_type, labels.authority, labels.owner_office) == ("dept_page", 3, None)


@pytest.mark.parametrize(
    ("name", "lines", "title"),
    [
        # The subject line wins, then a file name that says something, then the first lines.
        ("Circular_51", ["CIRCULAR", "Subject: Attendance Policy"], "Attendance Policy"),
        ("Fee-structure_AY-2026-27-639186884218584492", ["Annexure-I"], "Fee structure AY 2026 27"),
        (
            "2024-04-17-661f605b54457-1713332315",
            [INSTITUTE, "No. IITJ/OA/12", "Dated: 1 July 2024", "NOTIFICATION", "Hostel timings"],
            "Hostel timings",
        ),
        (
            "93522780-8325-4083-8772-803700000999",
            [r"$$ \frac{1}{2}", "Minutes of the 28<sup>th</sup> Meeting"],
            "Minutes of the 28th Meeting",
        ),
        ("file", ["42"], "file"),
        ("Circular_52", ["Sub: - One Minor examination"], "One Minor examination"),
        # A hyphen makes another word: this line is about sub-sections.
        (
            "Guidelines-for-the-Project-Report",
            ["Number all sub-sections (starting with the Introduction)"],
            "Guidelines for the Project Report",
        ),
        # The text hides the name of this student, so the file name may not show it.
        (
            "Asha-Example-Thesis-Abstract",
            ["Abstract of the PhD thesis on solar cells", "Submitted by [STUDENT]"],
            "Abstract of the PhD thesis on solar cells",
        ),
    ],
)
def test_the_title_of_a_file_says_what_it_is(name, lines, title):
    assert labels_of(f"{GALLERY}/03-2025/{name}.pdf", *lines).title == title


def test_the_title_of_a_page_names_the_page_and_its_office():
    page = labels_of(f"{SITE}/physics/en/labs", "Physics", "Laboratories", "We have two.")
    assert (page.title, page.owner_office) == ("Laboratories | Physics", "Physics")
    news = f"{SITE}/physics/en/latest-news?dsl=2&dslID=0d5e410f"
    assert (
        labels_of(news, "Physics", "Latest News", "Talk on lasers").title
        == "Talk on lasers | Physics"
    )


def test_a_title_is_short_and_has_no_personal_data():
    long_page = labels_of(f"{SITE}/physics/en/labs", "Physics", "L" * 500, "text")
    assert len(long_page.title) == 200
    assert long_page.title.endswith(" | Physics")
    labels = labels_of(f"{GALLERY}/03-2025/Leave-of-B21CS999-approved.pdf", "Approved")
    assert "B21CS999" not in labels.title


def test_the_office_of_a_file_comes_from_its_letterhead():
    letter = ["No. IITJ/OAA/Circular/2026-27/70", "CIRCULAR", "Subject: Exams"]
    assert labels_of(f"{GALLERY}/a.pdf", *letter).owner_office == "Office of Academics"
    research = labels_of(f"{GALLERY}/a.pdf", "Office of Research & Development", "Notice")
    assert research.owner_office == "Office of Research & Development"
    assert (
        labels_of(f"{GALLERY}/a.pdf", "Notice", "The office of the dean is closed").owner_office
        is None
    )


@pytest.mark.parametrize(
    ("line", "office"),
    [
        ("अनुसंधान एवं विकास कार्यालय / Office of Research & Development", "Research & Development"),
        ("Indian Institute of Technology Jodhpur Office of Hostel Affairs", "Hostel Affairs"),
        ("Talk by a guest from the Department of Physics, IIT Delhi", None),
        ("The keys are kept in the office of the dean", None),
        # One of the receivers of a letter, in the list under "Copy to".
        ("1. Office of Director", None),
    ],
)
def test_a_letterhead_in_one_line_still_names_its_office(line, office):
    found = labels_of(f"{GALLERY}/a.pdf", line, "Notice").owner_office
    assert found == (f"Office of {office}" if office else None)


def test_only_one_notice_has_a_closing_date_not_a_list_of_news():
    last_date = "Last date to apply: 14 July 2025"
    item = f"{SITE}/physics/en/news?dsl=2&dslID=0d5e410f"
    assert labels_of(item, "Physics", "News", last_date).closes_on == date(2025, 7, 14)
    assert labels_of(f"{SITE}/physics/en/news", "Physics", "News", last_date).closes_on is None
    curriculum = f"{GALLERY}/03-2025/MTech-Curriculum.pdf"
    assert labels_of(curriculum, "Curriculum", last_date).closes_on is None


def test_dates_with_raised_letters_are_read():
    lines = ["Date: 30<sup>th</sup> April 2026", "Last date to apply: 21<sup>st</sup> May 2026"]
    labels = labels_of(f"{GALLERY}/05-2026/Advertisement.pdf", *lines)
    assert (labels.published, labels.closes_on) == (date(2026, 4, 30), date(2026, 5, 21))


# The second deadline is far away in the same long line, so "exactly one" cannot be known.
def test_a_very_long_line_gives_no_closing_date():
    line = f"Last date for round 1: 12.10.2026. {'text ' * 500} Last date for round 2: 20.11.2026"
    assert labels_of(f"{GALLERY}/05-2026/Advertisement.pdf", line).closes_on is None


def test_the_upload_month_of_a_file_is_not_its_date():
    assert labels_of(f"{GALLERY}/03-2025/IPR-Policy.pdf", "IPR Policy").published is None


# A document may hold any text, and the worker must not hang on it.
@pytest.mark.parametrize(
    "unit",
    ["-", "i", "notification ", "last date ", "last date 12.10.2026 ", "1.", "subject", "a | "],
)
def test_a_long_strange_line_is_read_fast(unit):
    start = perf_counter()
    labels_of(f"{GALLERY}/03-2025/file.pdf", unit * 20_000, "Notice", "x")
    assert perf_counter() - start < 1
