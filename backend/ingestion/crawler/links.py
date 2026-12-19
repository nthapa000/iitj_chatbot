"""Find the URLs a page or a sitemap points to, keeping only those we may crawl."""

import html
import re
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import urldefrag, urljoin, urlparse

from app.corpus.public import Exclusions, check_allowed_url

# Files that are never documents: styles, scripts, images, media, archives, fonts.
SKIPPED_EXTENSIONS = (
    ".css", ".js", ".ico", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp",
    ".mp3", ".mp4", ".avi", ".mov", ".zip", ".rar", ".woff", ".woff2", ".ttf", ".eot", ".xml",
)  # fmt: skip
SITEMAP_LOC = re.compile(r"<loc>\s*([^<]+?)\s*</loc>")


class LinkCollector(HTMLParser):
    """Collects the href of every anchor tag."""

    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    # Remember the href of each anchor.
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


# True when the URL matches an exclusion pattern (DATASET section 6).
def is_excluded(url: str, exclusions: Exclusions) -> bool:
    return any(re.search(rule.pattern, url) for rule in exclusions.url_patterns)


# True for a URL we may request: https, on the allow-list, not a skipped file type, not excluded.
def is_crawlable(url: str, exclusions: Exclusions) -> bool:
    try:
        check_allowed_url(url)
    except ValueError:
        return False
    suffix = PurePosixPath(urlparse(url).path).suffix.lower()
    return suffix not in SKIPPED_EXTENSIONS and not is_excluded(url, exclusions)


# Absolute, fragment-free, crawlable links of a page, in page order and without repeats.
def extract_links(page_html: str, page_url: str, exclusions: Exclusions) -> list[str]:
    collector = LinkCollector()
    collector.feed(page_html)
    links: list[str] = []
    for href in collector.hrefs:
        url, _ = urldefrag(urljoin(page_url, href.strip()))
        if is_crawlable(url, exclusions) and url not in links:
            links.append(url)
    return links


# The loc URLs of a sitemap file (plain text matching; we never expand XML entities).
def parse_sitemap(xml: str) -> list[str]:
    return [html.unescape(match) for match in SITEMAP_LOC.findall(xml)]
