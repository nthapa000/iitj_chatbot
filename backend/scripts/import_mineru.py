"""Import the MinerU output of the bulk GPU run and queue the files for parsing (PLAN 2.3.5).

Usage (from backend/):
    PYTHONPATH=. uv run python scripts/import_mineru.py <mineru_out.zip> <mineru_extras.zip>
The zips are read in place (never extracted). Importing twice changes nothing; `make worker` then
builds the trees.
"""

import asyncio
import csv
import io
import json
import sys
import zipfile
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import DatabaseSettings, Settings
from ingestion.objectstore import LocalObjectStore
from ingestion.public import enqueue

BULK_ENGINE = "mineru-3.4.5"  # the version that ran on the college GPU (ADR 0004)

VERSIONS_OF_FILES = """
    select version_id from document_versions where sha256 = any(:hashes) order by version_id
"""


# The files of the bulk run and the folder MinerU wrote each one to.
def read_settings(extras_zip: str) -> list[dict]:
    with zipfile.ZipFile(extras_zip) as extras:
        return list(csv.DictReader(io.TextIOWrapper(extras.open("file_settings.csv"), "utf-8")))


# True when the output is complete JSON with a list of blocks (an empty list is a blank file).
def is_content_list(data: bytes) -> bool:
    try:
        return isinstance(json.loads(data), list)
    except ValueError:
        return False


# Store every output once; return the sha256 of the files that have one, and the damaged count.
def store_outputs(
    store: LocalObjectStore, out_zip: str, settings: list[dict]
) -> tuple[list[str], int]:
    stored = []
    with zipfile.ZipFile(out_zip) as archive:
        for row in settings:
            sha = row["sha256"]
            data = archive.read(f"out/{sha}/{sha}/{row['out_folder']}/{sha}_content_list.json")
            if is_content_list(data):
                store.put_ocr(data, sha, BULK_ENGINE)
                stored.append(sha)
    return stored, len(settings) - len(stored)


# Import the bulk run: store the outputs and queue a parse job for every version of those files.
async def import_bulk_output(
    engine: AsyncEngine, store: LocalObjectStore, out_zip: str, extras_zip: str
) -> dict[str, int]:
    stored, damaged = store_outputs(store, out_zip, read_settings(extras_zip))
    async with engine.connect() as connection:
        rows = await connection.execute(text(VERSIONS_OF_FILES), {"hashes": stored})
        version_ids = rows.scalars().all()
    for version_id in version_ids:
        await enqueue(engine, "parse", version_id=version_id)
    return {"stored": len(stored), "versions_to_parse": len(version_ids), "bad_output": damaged}


async def main(out_zip: str, extras_zip: str) -> None:
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    store = LocalObjectStore(Path(Settings().blob_local_dir))
    try:
        print(await import_bulk_output(engine, store, out_zip, extras_zip))
    finally:
        await engine.dispose()


# The selector loop is needed on Windows: async psycopg cannot use the default loop.
if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2]), loop_factory=asyncio.SelectorEventLoop)
