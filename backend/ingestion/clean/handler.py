"""The `clean` stage of the worker: one job decides what one stored version adds to the index."""

import hashlib
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.corpus.public import (
    Exclusions,
    ParsedVersion,
    get_parsed_version,
    load_exclusions,
    record_clean,
)
from ingestion.clean.rules import EXCLUDED, clean_tree, skip_reason
from ingestion.crawler.handler import EXCLUSIONS_FILE
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.tree import DocumentTree

logger = logging.getLogger("askiitj.clean")

NOT_PARSED = "not_parsed"
# A file with less text than this can be a poster or a form, which differ in what we cannot read.
MIN_COMPARABLE_CHARS = 200


# The hash that is equal for documents with the same text, whatever their case and spacing.
def text_hash(tree: DocumentTree, file_sha256: str) -> str:
    content = " ".join(" ".join(block.text for block in tree.blocks).lower().split())
    if tree.method != "html" and len(content) < MIN_COMPARABLE_CHARS:
        content += file_sha256
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


# The text hash and skip reason of a version. Without content there is no text to compare.
def _judge(
    store: LocalObjectStore, version: ParsedVersion, exclusions: Exclusions
) -> tuple[str | None, str | None]:
    if version.parsed_uri is None:
        return None, NOT_PARSED
    tree = clean_tree(DocumentTree.model_validate_json(store.get(version.parsed_uri)))
    reason = skip_reason(version.source_url, tree, exclusions)
    if reason in (None, EXCLUDED):
        return text_hash(tree, version.sha256), reason
    return None, reason


# Build the handler: read the stored tree, judge it, record the result.
def make_clean_handler(
    engine: AsyncEngine, store: LocalObjectStore, exclusions: Exclusions
) -> Callable[[queue.Job], Awaitable[None]]:
    async def handle(job: queue.Job) -> None:
        version = await get_parsed_version(engine, job.version_id or "")
        if version is None:
            raise LookupError(f"unknown version {job.version_id}")
        text_sha256, reason = _judge(store, version, exclusions)
        await record_clean(engine, job.version_id, text_sha256=text_sha256, skip_reason=reason)
        if reason:
            logger.info("not indexed", extra={"version": job.version_id, "reason": reason})

    return handle


# The handler configured from the app settings (what `make worker` registers).
def clean_handler_from_settings(engine: AsyncEngine, settings: Settings):
    store = LocalObjectStore(Path(settings.blob_local_dir))
    return make_clean_handler(engine, store, load_exclusions(EXCLUSIONS_FILE))
