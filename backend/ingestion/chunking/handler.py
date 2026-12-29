"""The `chunk` stage of the worker: one job cuts one version into the passages to be indexed."""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.corpus.public import (
    Chunk,
    ChunkSource,
    get_chunk_source,
    replace_chunks,
    replace_list_rows,
)
from app.guardrails.public import instructs_the_assistant
from ingestion.chunking.chunker import chunk_document
from ingestion.clean.lists import list_rows
from ingestion.clean.privacy import tree_for_index
from ingestion.jobs import queue
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.tree import DocumentTree

logger = logging.getLogger("askiitj.chunk")


# The chunks of a document, without any that tries to give the model orders (DESIGN section 16).
def safe_chunks(source: ChunkSource, tree: DocumentTree) -> list[Chunk]:
    chunks = chunk_document(source, tree_for_index(tree, source.source_url))
    safe = [c for c in chunks if not instructs_the_assistant(f"{c.context_header}\n{c.text}")]
    if len(safe) < len(chunks):
        left_out = [str(c.chunk_id) for c in chunks if c not in safe]
        logger.warning("chunks left out", extra={"version": source.version_id, "ids": left_out})
    return safe


# Build the handler: a version that belongs in the index gets its chunks, any other one has none.
def make_chunk_handler(
    engine: AsyncEngine, store: LocalObjectStore
) -> Callable[[queue.Job], Awaitable[None]]:
    async def handle(job: queue.Job) -> None:
        source = await get_chunk_source(engine, job.version_id or "")
        chunks, listed = [], []
        if source:
            tree = DocumentTree.model_validate_json(store.get(source.parsed_uri))
            chunks = safe_chunks(source, tree)
            listed = list_rows(tree, source.title, source.doc_type)
        await replace_chunks(engine, job.version_id, chunks, indexable=source is not None)
        # The numbers of a published list are looked up in their own table (D-096).
        await replace_list_rows(engine, job.version_id, listed)
        await queue.enqueue(engine, "index", version_id=job.version_id)
        logger.info("chunked", extra={"version": job.version_id, "chunks": len(chunks)})

    return handle


# The handler configured from the app settings (what `make worker` registers).
def chunk_handler_from_settings(engine: AsyncEngine, settings: Settings):
    return make_chunk_handler(engine, LocalObjectStore(Path(settings.blob_local_dir)))
