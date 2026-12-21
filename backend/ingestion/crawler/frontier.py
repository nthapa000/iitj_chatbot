"""The crawl frontier: start at the seeds, follow allowed links, report what happened."""

from collections import Counter, deque
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import Exclusions, SourceEntry
from ingestion.crawler.change import CrawlOutcome, CrawlResult, crawl_url
from ingestion.crawler.fetcher import FetchFailedError, FetchRefusedError, PoliteFetcher
from ingestion.crawler.links import extract_links, is_crawlable, parse_sitemap
from ingestion.objectstore import LocalObjectStore

DEFAULT_MAX_URLS = 200
DEFAULT_MAX_DEPTH = 2
FOLLOWED_OUTCOMES = (
    CrawlOutcome.NEW_VERSION,
    CrawlOutcome.UNCHANGED_HASH,
    CrawlOutcome.UNCHANGED_304,
)


@dataclass
class CrawlReport:
    """What one crawl of a source did: counts per outcome, failures and retired URLs."""

    counts: Counter[str] = field(default_factory=Counter)
    failures: list[str] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)


# Walk one source breadth first from its seeds, never past max_urls or max_depth.
async def crawl_source(
    engine: AsyncEngine,
    fetcher: PoliteFetcher,
    store: LocalObjectStore,
    source: SourceEntry,
    exclusions: Exclusions,
    *,
    max_urls: int = DEFAULT_MAX_URLS,
    max_depth: int = DEFAULT_MAX_DEPTH,
    use_sitemap: bool = False,
) -> CrawlReport:
    report = CrawlReport()
    start = [urljoin(source.base_url, seed) for seed in source.seeds]
    if use_sitemap:
        start += await _sitemap_urls(fetcher, source)
    queue = deque((url, 0) for url in dict.fromkeys(start) if is_crawlable(url, exclusions))
    seen = {url for url, _ in queue}
    while queue and sum(report.counts.values()) < max_urls:
        url, depth = queue.popleft()
        result = await _visit(engine, fetcher, store, source, url, report)
        if result is None or result.outcome not in FOLLOWED_OUTCOMES or depth >= max_depth:
            continue
        for link in _links_of(store, result, exclusions):
            if link not in seen:
                seen.add(link)
                queue.append((link, depth + 1))
    return report


# Crawl one URL and note the outcome; a refused or failing URL is reported, not raised.
async def _visit(
    engine: AsyncEngine,
    fetcher: PoliteFetcher,
    store: LocalObjectStore,
    source: SourceEntry,
    url: str,
    report: CrawlReport,
) -> CrawlResult | None:
    try:
        result = await crawl_url(engine, fetcher, store, source, url)
    except FetchRefusedError:
        report.counts["refused"] += 1
        return None
    except FetchFailedError as error:
        report.counts["failed"] += 1
        report.failures.append(f"{url}: {error}")
        return None
    report.counts[result.outcome.value] += 1
    if result.retired:
        report.retired.append(url)
    return result


# Links found in a stored HTML page (also for a 304, by reading the page saved earlier).
def _links_of(store: LocalObjectStore, result: CrawlResult, exclusions: Exclusions) -> list[str]:
    if not result.raw_uri or not result.raw_uri.endswith(".html"):
        return []
    html = store.get(result.raw_uri).decode("utf-8", errors="replace")
    return extract_links(html, result.url, exclusions)


# URLs of the site's sitemap that sit under this source's base URL (compared in lower case).
async def _sitemap_urls(fetcher: PoliteFetcher, source: SourceEntry) -> list[str]:
    parts = urlparse(source.base_url)
    try:
        result = await fetcher.fetch(f"{parts.scheme}://{parts.netloc}/sitemap.xml")
    except (FetchRefusedError, FetchFailedError):
        return []
    if result.status != 200:
        return []
    prefix = source.base_url.lower()
    urls = parse_sitemap(result.body.decode("utf-8", errors="replace"))
    return [url for url in urls if url.lower().startswith(prefix)]
