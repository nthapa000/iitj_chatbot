"""What a document is: type, authority, title and office, by ordered rules (DESIGN section 7.3).

The first rule that matches wins. The rules read the address, the title and the first lines, never
the whole text, because a long text mentions everything. Which students a rule is for is never
guessed here: that comes from the rule register (D-058).
"""

import re
from urllib.parse import unquote, urlsplit

from app.corpus.public import Labels
from app.shared.public import mask
from ingestion.clean.dates import closing_date, published_date
from ingestion.crawler.url_info import decode_url
from ingestion.parser.tree import DocumentTree

MAX_TITLE_CHARS = 200
TOP_LINES = 15
MAX_LINE_CHARS = 400  # the start of a line is enough, and it keeps every pattern fast
MAX_KIND_LINE = 70  # a longer line with the word "notification" is a sentence
MIN_TITLE_LETTERS = 6
FULL_TITLE_CHARS = 40
HIDDEN_STUDENT = "[STUDENT]"  # what `privacy` leaves of a name with a roll number
RULES_TYPES = ("regulation", "amendment")  # only the register may put these into the index


# Compile (doc_type, pattern) pairs; the order is the order of the rules.
def _rules(*pairs: tuple[str, str]) -> list[tuple[str, re.Pattern[str]]]:
    return [(doc_type, re.compile(pattern, re.IGNORECASE)) for doc_type, pattern in pairs]


# Web pages: the last part of the address and the page title.
PAGE_RULES = _rules(
    (
        "contact",
        r"\b(contacts?|people|faculty members|staff( members)?|committees?|administration|directory"
        r"|coordinators?|key functionaries)\b|संपर्क|लोग",
    ),
    ("faq", r"\bfaqs?\b|frequently asked|सामान्य प्रश्न"),
    (
        "notice",
        r"news|event|highlight|annou?nc|seminar|spotlight|lecture|workshop|conference"
        r"|समाचार|घोषणा|संगोष्ठी|घटनाक्रम|मुख्य बातें",
    ),
    ("calendar", r"academic cal[ea]nd[ae]r"),
    ("fee", r"\bfees?\b|tuition|शुल्क"),
    ("policy", r"\bpolic(y|ies)\b|code of conduct|\brules\b|guidelines?|नीति|दिशानिर्देश"),
    (
        "institutional_data",
        r"\bnirf\b|annual reports?|\bminutes\b|statistics|placement (report|brochure)"
        r"|final placement|remuneration",
    ),
    (
        "program",
        r"curricul|programs?\b|programmes?\b|courses?\b|\b[bm]\.? ?tech|\bm\.? ?sc|\bph\.? ?d"
        r"|\bmba\b|diploma|\bm\.? ?des|eligibility|admission|registration academic"
        r"|पाठ्यक्रम|प्रवेश|पात्रता",
    ),
)
# Files: the file name and the title, before the kind of letter is looked at ...
FILE_RULES = _rules(
    ("institutional_data", r"\bminutes of\b|कार्यवृत्त"),
    (
        "notice",
        r"short.?list|merit list|(provisionally|finally|recommended) .{0,20}(selected|candidates)"
        r"|selected (candidates|students|applicants)|wait(ing|.?list)|^results?\b"
        r"|\blist of .{0,60}(candidates|applicants|awardees|graduat|students)",
    ),
    ("amendment", r"\bamendments?\b.{0,60}\b(regulations?|polic|academic)"),
    (
        "regulation",
        r"\bregulations? (for|of) .{0,40}(program|student)|academic (rules (and|&) )?regulations?\b"
        r"|programmes \W*rules (and|&) regulations",
    ),
    ("calendar", r"academic cal[ea]nd[ae]r|summer.term.cal[ea]nd[ae]r"),
    ("fee", r"fee.?structure|tuition fee|hostel fee|mess (fee|charges)|refund of fee"),
    (
        "institutional_data",
        r"annual (report|account)|\bnirf\b|ranking framework|placement (report|statistic|brochure)"
        r"|(batch|class) profile|audit report|balance sheet",
    ),
)
# ... and after it.
OTHER_FILE_RULES = _rules(
    (
        "program",
        r"curricul|program(me)? ?structure|course (structure|content|list|booklet|detail)|syllabus"
        r"|electives",
    ),
    ("office_page", r"\bform\b|proforma|application format|user manual|undertaking|configuration"),
    # Before the brochures: some of them call for applications and have a deadline.
    (
        "notice",
        r"\badmission|advertisement|\badvt\b|applications? (are )?invited|\bdeadline\b|last date"
        r"|invit(es?|ing) applications",
    ),
    ("institutional_data", r"newsletter|bro(u)?chure|magazine|khamma|\bthesis|abstract|bulletin"),
)
POLICY = re.compile(
    r"\bpolic(y|ies)\b|guide ?lines?|\brules\b|code of (conduct|ethics)|\bnorms\b|\bsop\b"
    r"|standard operating|handbook|\bact\b|statutes?|scheme|cgpa conversion",
    re.IGNORECASE,
)
GUIDELINES = re.compile(r"^\W*(general )?guide ?lines?\b", re.IGNORECASE)
# The line that says which kind of letter it is, in English or Hindi.
KIND_LINES = _rules(
    ("office_order", r"\boffi?ce order|कार्यालय आदेश|कायालय आदेश"),
    ("circular", r"\bcircular\b|परिपत्र"),
    ("notice", r"\bnotification\b|\bnotice\b|\bcorrigendum\b|office memorandum|अधिसूचना"),
)
TENDER = re.compile(r"/tenders/|\btender\b|quotation|expression of interest", re.IGNORECASE)

# Folders of the institute: uploads, circulars and the curricula of the Office of Academics.
OFFICIAL_FILES = re.compile(r"/(pageimages|correspondences|acad_website)/", re.IGNORECASE)
SENATE_LETTER = re.compile(
    r"\b[i1l]+t[jl]?j?/([O0]AA?|acad\.?)/", re.IGNORECASE
)  # Office of Academics
# Pages of the main site that belong to an office; the others belong to departments and centres.
OFFICE_PATH = re.compile(
    r"^/(office-of|main\b|admission|health|dia\b|institute-repository|correspondence|legal|hindi"
    r"|master-of|bachelor-of|doctor-of|m\.tech|m\.sc|executive|schools\b(?!/en/tfp)|green-cell"
    r"|anti-sexual|iswc|publications|pageimages|lf/|m/)",
    re.IGNORECASE,
)
OFFICE_NAME = re.compile(r"^(office|कार्यालय)\b|\bcell$|कार्यालय$", re.IGNORECASE)
OWNER = re.compile(r"^\W*((office|department|school) of (the )?[A-Z][\w&, ]{3,60})$", re.IGNORECASE)
# Often one line holds the Hindi name, the institute and the office. A department at the end of a
# longer line is mostly the address of a guest, so only offices count here. A numbered line
# is one of the receivers.
OFFICE_AT_END = re.compile(r"^(?!\W*\d+[.)]).*[ /](Office of (?:the )?[A-Z][\w&, ]{3,60})$")

SUBJECT = re.compile(r"^.{0,40}?(?:\bsubject|\bsub|विषय)\s*[:.;][\s:.;-]*(.{6,})", re.IGNORECASE)
# Lines of a letterhead say nothing about the subject.
LETTERHEAD = re.compile(
    r"^\W*(indian institute of technology,? ?jodhpur|iit jodhpur|(file |ref\.? )?no\b.*"
    r"|.{0,30}i+t[jl]/.*|.{0,14}\bdated?\b.{0,40}|page \d+.*|https?:.*|contents"
    r"|.{0,30}office order|.{0,40}notification|.{0,30}circular|.{0,20}notice)?\W*$",
    re.IGNORECASE,
)
RAISED_TEXT = re.compile(r"</?su[bp]>")  # the "th" of "28th"
# File names that are an id or a word every file could have.
EMPTY_NAME = re.compile(
    r"^([0-9a-f]{8} [0-9a-f]{4}.*|\d{4} \d\d \d\d [0-9a-f]{10,}.*|[\d\W]+"
    r"|(event|file|pdf|course|news|doc|sample|advt|notification|corrigendum|office order|seminar)s?"
    r"[\W\d]*(pdf)?)$",
    re.IGNORECASE,
)


# All labels of a scrubbed document, for one that is not in the rule register.
def label_document(url: str, tree: DocumentTree) -> Labels:
    blocks = [b.model_copy(update={"text": RAISED_TEXT.sub("", b.text)}) for b in tree.blocks]
    tree = tree.model_copy(update={"blocks": blocks})
    all_lines = (line for block in tree.blocks for line in block.text.split("\n"))
    lines = [" ".join(line.split())[:MAX_LINE_CHARS] for line in all_lines if line.strip()]
    is_page = tree.method == "html"
    title = _page_title(url, lines) if is_page else _file_title(url, lines)
    doc_type = _page_type(url, title, lines) if is_page else _file_type(url, title, lines)
    is_news = is_page and "?" in url  # one news item; a list of news has the deadlines of many
    return Labels(
        title=mask(title)[:MAX_TITLE_CHARS],
        doc_type=doc_type,
        authority=_authority(url, doc_type, lines),
        owner_office=_owner(url, is_page, lines),
        published=None if is_page else published_date(tree),
        closes_on=closing_date(tree) if doc_type == "notice" and (is_news or not is_page) else None,
    )


# The words of a file or page name: "Fee-structure_2026" becomes "Fee structure 2026".
def _name(url: str) -> str:
    return " ".join(re.sub(r"(?<=[a-z])(?=[A-Z])|[-_+]+", " ", decode_url(url).slug).split())


def _is_main_site(url: str) -> bool:
    return urlsplit(url).netloc.lower().removeprefix("www.") == "iitj.ac.in"


def _letters(line: str) -> int:
    return sum(char.isalpha() for char in line)


# A page of the main site starts with its office and its own title; a news item has a third line.
def _page_title(url: str, lines: list[str]) -> str:
    if not _is_main_site(url) or len(lines) < 2:
        return next((line for line in lines if _letters(line) >= MIN_TITLE_LETTERS), _name(url))
    office, title = lines[:2]
    if "dslid=" in url.lower() and len(lines) > 2:
        title = lines[2]
    return f"{title[: MAX_TITLE_CHARS - len(office) - 3]} | {office}"


# The subject line, else a file name that says something, else the first lines after the letterhead.
def _file_title(url: str, lines: list[str]) -> str:
    # A file name can show the name of a student that the text hides.
    top = [line for line in lines[:TOP_LINES] if HIDDEN_STUDENT not in line]
    names_a_student = len(top) < len(lines[:TOP_LINES])
    subjects = (SUBJECT.match(line) for line in top)
    subject = next((match[1] for match in subjects if match and _letters(match[1]) >= 6), None)
    name = _name(url)
    is_good_name = " " in name and _letters(name) >= MIN_TITLE_LETTERS
    if subject:
        return subject
    if is_good_name and not names_a_student and not EMPTY_NAME.match(name):
        return name
    title = ""
    for line in top:
        is_text = _letters(line) >= MIN_TITLE_LETTERS and "\\" not in line
        if is_text and len(title) < FULL_TITLE_CHARS and not LETTERHEAD.match(line):
            title = f"{title} {line}".strip()
    return title or name


def _first(rules: list[tuple[str, re.Pattern[str]]], words: str) -> str | None:
    return next((doc_type for doc_type, pattern in rules if pattern.search(words)), None)


def _page_type(url: str, title: str, lines: list[str]) -> str:
    if not _is_main_site(url):
        return "dept_page"
    if urlsplit(url).path.lower().startswith("/people"):
        return "contact"
    own_title = title.rsplit(" | ", 1)[0] if "dslid=" not in url.lower() else ""
    found = _first(PAGE_RULES, f"{_name(url)} \n {own_title}")
    return found or ("office_page" if _is_office(url, lines) else "dept_page")


def _is_office(url: str, lines: list[str]) -> bool:
    return bool(OFFICE_PATH.search(urlsplit(url).path) or OFFICE_NAME.search(lines[0]))


# A letter says itself what it is, so that comes before the words that only hint at a topic.
def _file_type(url: str, title: str, lines: list[str]) -> str:
    if TENDER.search(unquote(url)) or TENDER.search(title):
        return "notice"
    words = f"{_name(url)} \n {title} \n {' '.join(lines[:3])[:200]}"
    short_lines = [line for line in lines[:TOP_LINES] if len(line) <= MAX_KIND_LINE]
    kind = _first(KIND_LINES, " \n ".join(short_lines))
    found = _first(FILE_RULES, words) or (kind if kind != "notice" else None)
    if found:
        return found
    is_guideline = any(GUIDELINES.match(line) for line in lines[:3])
    if is_guideline or POLICY.search(f"{_name(url)} \n {title}"):
        if "committee" not in title.lower():
            return "policy"
    if "/acad_website/" in url:
        return "program"
    default = "office_page" if "/correspondences/" in url else "dept_page"
    return kind or _first(OTHER_FILE_RULES, words) or default


# Who wins a conflict: 1 rules of the institute, 2 its offices, 3 departments, 4 statistics.
def _authority(url: str, doc_type: str, lines: list[str]) -> int:
    if doc_type == "institutional_data":
        return 4
    is_file = bool(OFFICIAL_FILES.search(url))
    if doc_type == "dept_page" or not (is_file or (_is_main_site(url) and _is_office(url, lines))):
        return 3
    if doc_type in (*RULES_TYPES, "calendar", "fee", "policy"):
        return 1
    is_senate_circular = doc_type == "circular" and SENATE_LETTER.search(
        " ".join(lines[:TOP_LINES])
    )
    return 1 if is_senate_circular else 2


# The office of a web page is its first line; a file names it in its letterhead, or not at all.
def _owner(url: str, is_page: bool, lines: list[str]) -> str | None:
    if is_page:
        return lines[0][:MAX_TITLE_CHARS] if _is_main_site(url) else None
    if SENATE_LETTER.search(" ".join(lines[:TOP_LINES])):
        return "Office of Academics"
    found = (OWNER.match(line) or OFFICE_AT_END.match(line) for line in lines[:TOP_LINES])
    return next((match[1] for match in found if match), None)
