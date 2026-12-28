"""The part of `corpus` other code uses: load and store the source allow-list (DESIGN section 6)."""

from app.corpus.index_choice import (
    ParsedVersion,
    get_parsed_version,
    indexable_versions,
    record_clean,
)
from app.corpus.sources import (
    ContactOffice,
    Exclusions,
    SourceEntry,
    check_allowed_url,
    enabled_sources,
    load_contacts,
    load_exclusions,
    load_sources,
    mark_crawled,
    upsert_sources,
)
from app.corpus.url_keys import url_key
from app.corpus.versions import (
    FetchedFile,
    VersionFile,
    get_crawl_state,
    get_version_file,
    record_fetch,
    record_not_found,
    record_parse,
)

__all__ = [
    "ContactOffice",
    "Exclusions",
    "FetchedFile",
    "ParsedVersion",
    "SourceEntry",
    "VersionFile",
    "check_allowed_url",
    "get_crawl_state",
    "get_parsed_version",
    "get_version_file",
    "indexable_versions",
    "load_contacts",
    "load_exclusions",
    "enabled_sources",
    "load_sources",
    "mark_crawled",
    "record_clean",
    "record_fetch",
    "record_not_found",
    "record_parse",
    "upsert_sources",
    "url_key",
]
