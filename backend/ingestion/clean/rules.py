"""Clean one document tree, and say why a document is not worth indexing (DATASET section 6)."""

import re
from urllib.parse import urlsplit

from app.corpus.public import Exclusions, url_key
from ingestion.parser.tree import Block, DocumentTree

EXCLUDED = "excluded"  # the text is fine, but the address does not belong in the index
MAIN_HOST = "iitj.ac.in"
TITLE_LINES = 2  # a page of the main site starts with the name of its office and its own title
MIN_CONTENT_CHARS = 30  # less text than this below the titles says nothing
MAX_ERROR_PAGE_CHARS = 600  # a longer text that quotes an error message is a real page

# Lines that change on every visit or are icons: the date of the office's site, visitor counters.
NOISE = re.compile(
    r"^(last updated\b.*|arrow_downward.*|today\s*:\s*\d+|\d( \d){3,}|[\ufe0e\ufe0f]+)$",
    re.IGNORECASE,
)
# Also the sample text of unfinished pages (English and Hindi) and the login page of the repository.
ERROR_MESSAGES = (
    "this page can't be displayed",
    "something went wrong",
    "peoples not found",
    "loading page...",
    "please log in to dspace",
    "lorem ipsum",
    "लोरेम इप्सम",
)
# A page that only says this, with fewer letters around it than MIN_STUB_LETTERS, has no answer.
STUB = re.compile(r"(please )?click here|यहा[ंँ] क्लिक करें|contents? will be updated? soon|coming soon")
MIN_STUB_LETTERS = 25
NO_DATA = "data not available"
MAX_DEFAULT_PAGE_CHARS = 1500  # they have under 900; annual reports quote the same sentence
# The title of the page that the site shows for a department name it does not know (any more).
UNKNOWN_OFFICE = "Indian Institute of Technology, Jodhpur"
# The site answers some wrong addresses with one of these two pages, which are true only at home.
DEFAULT_PAGES = {
    "iit jodhpur has established good number of teaching": "/ccei/en/facilities-labs",
    "आईआईटी जोधपुर ने अच्छी संख्या में शिक्षण": "/ccei/hi/facilities-labs",
    "school faculty board chairperson: director of the institute": "/ccei/en/administration",
    "स्कूल संकाय बोर्ड अध्यक्ष: संस्थान के निदेशक": "/ccei/hi/administration",
}

# Topics that an address cannot tell. The first text of a file holds its subject.
TENDER_ADDRESS = re.compile(r"/PageImages/Tenders/|//(www\.)?iitj\.ac\.in/tenders\b", re.I)
CAMPUS_LIFE = re.compile(r"(?<![a-z])(mess|canteens?|transport|bus|buses|cabs?|vehicles?)(?![a-z])")
TENDER_SUBJECT_CHARS = 400
SALARY_LIST = re.compile(r"gross (salary|pay)\b|salary of (faculty|staff)|total earnings")
SALARY_TITLE_CHARS = 300


# Drop the noise lines of a web page. Files are left as they are.
def clean_tree(tree: DocumentTree) -> DocumentTree:
    if tree.method != "html":
        return tree
    blocks = [_clean_block(block) for block in tree.blocks]
    return tree.model_copy(update={"blocks": [block for block in blocks if block.text]})


# Tables are never changed: a cell belongs to its row.
def _clean_block(block: Block) -> Block:
    if block.type == "table":
        return block
    lines = [line for line in block.text.split("\n") if not NOISE.match(line.strip())]
    return block.model_copy(update={"text": "\n".join(lines)})


# Why a cleaned document is not indexed, or None. A page without content has no text to compare
# with other pages; an excluded one has, so its other addresses can still be indexed.
def skip_reason(url: str, tree: DocumentTree, exclusions: Exclusions) -> str | None:
    return _missing_content(url, tree) or _exclusion(url, tree, exclusions)


def _missing_content(url: str, tree: DocumentTree) -> str | None:
    lines = [line for block in tree.blocks for line in block.text.split("\n")]
    is_main_page = tree.method == "html" and _host(url) == MAIN_HOST
    if is_main_page and lines and lines[0].strip() == UNKNOWN_OFFICE:
        return "default_page"
    everything = _one_line(lines)
    content = _one_line(lines[TITLE_LINES:]) if is_main_page else everything
    has_error = any(message in everything for message in ERROR_MESSAGES)
    if content == NO_DATA or (has_error and len(everything) < MAX_ERROR_PAGE_CHARS):
        return "error_page"
    if tree.method == "html" and _is_default_page(url, content):
        return "default_page"
    return "no_content" if len(content) < MIN_CONTENT_CHARS or _is_stub(content) else None


def _host(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


# The lines as one lowercase text with single spaces.
def _one_line(lines: list[str]) -> str:
    return " ".join(" ".join(lines).lower().split())


def _is_default_page(url: str, content: str) -> bool:
    if len(content) >= MAX_DEFAULT_PAGE_CHARS:
        return False
    return any(
        text in content and url_key(url) != MAIN_HOST + home for text, home in DEFAULT_PAGES.items()
    )


# Letters are counted, not characters, because Hindi writes its vowels as separate signs.
def _is_stub(content: str) -> bool:
    rest = STUB.sub("", content)
    return rest != content and sum(char.isalpha() for char in rest) < MIN_STUB_LETTERS


def _exclusion(url: str, tree: DocumentTree, exclusions: Exclusions) -> str | None:
    rules = [*exclusions.url_patterns, *exclusions.index_url_patterns]
    is_excluded = any(re.search(rule.pattern, url) for rule in rules)
    return EXCLUDED if is_excluded or _is_other_topic(url, tree) else None


# Tenders that do not touch the daily life of students (D-038), and lists of staff salaries.
def _is_other_topic(url: str, tree: DocumentTree) -> bool:
    start = _one_line([block.text for block in tree.blocks])[:TENDER_SUBJECT_CHARS]
    if TENDER_ADDRESS.search(url):
        return not CAMPUS_LIFE.search(url.rsplit("/", 1)[-1].lower() + " " + start)
    return tree.method != "html" and bool(SALARY_LIST.search(start[:SALARY_TITLE_CHARS]))
