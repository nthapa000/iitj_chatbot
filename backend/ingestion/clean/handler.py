"""The `clean` stage of the worker: one job decides what one stored version adds to the index."""

import hashlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.corpus.public import (
    Exclusions,
    Labels,
    ParsedVersion,
    RegisterEntry,
    english_key,
    find_entry,
    get_parsed_version,
    load_exclusions,
    load_rule_register,
    record_clean,
    url_key,
)
from ingestion.clean.labels import RULES_TYPES, label_document
from ingestion.clean.privacy import scrub_tree
from ingestion.clean.rules import EXCLUDED, clean_tree, skip_reason
from ingestion.crawler.handler import EXCLUSIONS_FILE
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.tree import DocumentTree

logger = logging.getLogger("askiitj.clean")

RULE_REGISTER_FILE = EXCLUSIONS_FILE.with_name("rule_register.yaml")
NOT_PARSED = "not_parsed"
NEEDS_REVIEW = "needs_review"  # a regulation whose students nobody has confirmed yet
RULE_AUTHORITY = 1
# A file with less text than this can be a poster or a form, which differ in what we cannot read.
MIN_COMPARABLE_CHARS = 200


# The hash that is equal for documents with the same text, whatever their case and spacing.
def text_hash(tree: DocumentTree, file_sha256: str) -> str:
    content = " ".join(" ".join(block.text for block in tree.blocks).lower().split())
    if tree.method != "html" and len(content) < MIN_COMPARABLE_CHARS:
        content += file_sha256
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Judgement:
    """What the clean stage found out about one version."""

    text_sha256: str | None = None  # None when there is no text to compare
    skip_reason: str | None = None
    labels: Labels | None = None


# True when the text still has all the words we rely on.
def _has_quotes(entry: RegisterEntry, tree: DocumentTree) -> bool:
    content = " ".join(" ".join(block.text for block in tree.blocks).lower().split())
    return all(quote.lower() in content for quote in entry.quotes)


# True for a new upload of an amendment or calendar of the register: its words elsewhere, so
# nobody has confirmed who it is for. Regulations are found by their type. The words of a policy
# also stand in reports, and a web page can name a calendar only to link to it.
def _is_new_upload(register: list[RegisterEntry], tree: DocumentTree) -> bool:
    types = ("amendment",) if tree.method == "html" else ("amendment", "calendar")
    entries = [entry for entry in register if entry.doc_type in types]
    return any(_has_quotes(entry, tree) for entry in entries)


# The labels of the register in place of the ones the rules found.
def _labels_of_entry(entry: RegisterEntry, labels: Labels) -> Labels:
    return replace(
        labels,
        title=entry.title,
        doc_type=entry.doc_type,
        authority=RULE_AUTHORITY,
        effective_from=entry.effective_from,
        applies_to=entry.applies_to.model_dump(),
    )


# Hash, skip reason and labels of a version. A regulation that is not in the register, or whose
# page has changed, waits for review: without its students it could be shown to the wrong ones.
# The Hindi copy of a page in the register always waits: it can be older than the English page.
def _judge(
    store: LocalObjectStore,
    version: ParsedVersion,
    exclusions: Exclusions,
    register: list[RegisterEntry],
) -> Judgement:
    if version.parsed_uri is None:
        return Judgement(skip_reason=NOT_PARSED)
    url = version.source_url
    tree = clean_tree(DocumentTree.model_validate_json(store.get(version.parsed_uri)))
    reason = skip_reason(url, tree, exclusions)
    if reason:
        has_text = reason == EXCLUDED
        return Judgement(text_hash(tree, version.sha256) if has_text else None, reason)
    labels = label_document(url, scrub_tree(tree, url))
    english = english_key(url)
    entry = find_entry(register, version.sha256, english or url_key(url))
    is_hindi_copy = bool(entry and entry.page and english)
    if entry and not is_hindi_copy and _has_quotes(entry, tree):
        return Judgement(text_hash(tree, version.sha256), labels=_labels_of_entry(entry, labels))
    is_waiting = entry or labels.doc_type in RULES_TYPES or _is_new_upload(register, tree)
    reason = NEEDS_REVIEW if is_waiting else None
    return Judgement(text_hash(tree, version.sha256), reason, labels)


# Build the handler: read the stored tree, judge it, record the result.
def make_clean_handler(
    engine: AsyncEngine,
    store: LocalObjectStore,
    exclusions: Exclusions,
    register: list[RegisterEntry],
) -> Callable[[queue.Job], Awaitable[None]]:
    async def handle(job: queue.Job) -> None:
        version = await get_parsed_version(engine, job.version_id or "")
        if version is None:
            raise LookupError(f"unknown version {job.version_id}")
        found = _judge(store, version, exclusions, register)
        await record_clean(
            engine,
            job.version_id,
            text_sha256=found.text_sha256,
            skip_reason=found.skip_reason,
            labels=found.labels,
        )
        # Also for a skipped version: the chunk stage then removes what it had before.
        await queue.enqueue(engine, "chunk", version_id=job.version_id)
        if found.skip_reason:
            level = logging.WARNING if found.skip_reason == NEEDS_REVIEW else logging.INFO
            extra = {"version": job.version_id, "reason": found.skip_reason}
            logger.log(level, "not indexed", extra=extra)

    return handle


# The handler configured from the app settings (what `make worker` registers).
def clean_handler_from_settings(engine: AsyncEngine, settings: Settings):
    store = LocalObjectStore(Path(settings.blob_local_dir))
    register = load_rule_register(RULE_REGISTER_FILE)
    return make_clean_handler(engine, store, load_exclusions(EXCLUSIONS_FILE), register)
