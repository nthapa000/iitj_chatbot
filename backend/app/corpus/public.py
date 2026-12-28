"""The part of `corpus` other code uses: load and store the source allow-list (DESIGN section 6)."""

from app.corpus.index_choice import (
    Labels,
    ParsedVersion,
    get_parsed_version,
    indexable_versions,
    record_clean,
)
from app.corpus.rules import (
    AppliesTo,
    RegisterEntry,
    Rule,
    RuleSet,
    find_entry,
    load_rule_register,
    resolve_rules,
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
    "AppliesTo",
    "ContactOffice",
    "Exclusions",
    "FetchedFile",
    "Labels",
    "ParsedVersion",
    "RegisterEntry",
    "Rule",
    "RuleSet",
    "SourceEntry",
    "VersionFile",
    "check_allowed_url",
    "find_entry",
    "get_crawl_state",
    "get_parsed_version",
    "get_version_file",
    "indexable_versions",
    "load_contacts",
    "load_exclusions",
    "enabled_sources",
    "load_rule_register",
    "load_sources",
    "mark_crawled",
    "record_clean",
    "record_fetch",
    "record_not_found",
    "record_parse",
    "resolve_rules",
    "upsert_sources",
    "url_key",
]
