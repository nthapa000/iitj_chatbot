"""Fill the list table from the documents already stored (D-096). Running it again changes nothing.

The chunk stage does this for new documents; run this once after migration 0014.
python scripts/load_lists.py
"""

import asyncio
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import DatabaseSettings, Settings
from app.corpus.public import get_chunk_source, indexable_versions, replace_list_rows
from ingestion.clean.lists import list_rows
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.tree import DocumentTree


# Read every indexed document; returns how many are lists and how many numbers they hold.
async def load_lists(engine: AsyncEngine, store: LocalObjectStore) -> tuple[int, int]:
    lists = numbers = 0
    for version_id in sorted(await indexable_versions(engine)):
        source = await get_chunk_source(engine, version_id)
        if source is None:
            continue
        tree = DocumentTree.model_validate_json(store.get(source.parsed_uri))
        rows = list_rows(tree, source.title, source.doc_type)
        await replace_list_rows(engine, version_id, rows)
        lists, numbers = lists + bool(rows), numbers + len(rows)
    return lists, numbers


async def main() -> None:
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    lists, numbers = await load_lists(engine, LocalObjectStore(Path(Settings().blob_local_dir)))
    await engine.dispose()
    print(f"{lists} lists, {numbers} numbers")


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
