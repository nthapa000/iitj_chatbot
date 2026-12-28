"""Tests for the bulk import of MinerU output: stored once, parse jobs queued, bad rows skipped."""

import csv
import io
import json
import zipfile

import pytest
from sqlalchemy import text

from app.corpus.public import FetchedFile, SourceEntry, record_fetch, upsert_sources
from ingestion.objectstore import LocalObjectStore
from ingestion.parser.ocr_source import OCR_ENGINES
from scripts.import_mineru import import_bulk_output

SOURCE = SourceEntry(
    source_id="academics",
    base_url="https://iitj.ac.in/academics/en/",
    office="academics",
    crawl_plan="pages",
    seeds=["x"],
    authority_default=2,
)
CONTENT = json.dumps([{"type": "text", "text": "Fees", "page_idx": 0, "bbox": [0, 0, 9, 9]}])


# The two archives as they came from the GPU server, for the given files and their raw output.
def bulk_archives(folder, outputs: dict[str, str]) -> tuple[str, str]:
    table = io.StringIO()
    writer = csv.DictWriter(table, fieldnames=["sha256", "out_folder"])
    writer.writeheader()
    with zipfile.ZipFile(folder / "out.zip", "w") as archive:
        for sha, output in outputs.items():
            writer.writerow({"sha256": sha, "out_folder": "auto"})
            archive.writestr(f"out/{sha}/{sha}/auto/{sha}_content_list.json", output)
    with zipfile.ZipFile(folder / "extras.zip", "w") as extras:
        extras.writestr("file_settings.csv", table.getvalue())
    return str(folder / "out.zip"), str(folder / "extras.zip")


@pytest.fixture
async def setup(engine, tmp_path):
    async with engine.begin() as connection:
        await connection.execute(text("truncate sources, jobs cascade"))
    await upsert_sources(engine, [SOURCE])
    return engine, LocalObjectStore(tmp_path / "blob"), tmp_path


# Record the same stored PDF at several URLs, like the crawler does, and return its sha256.
async def crawled_pdf(engine, store, names: list[str]) -> str:
    key = store.put(b"%PDF fake", "pdf")
    sha256 = key.removeprefix("raw/").split(".")[0]
    for name in names:
        file = FetchedFile(
            url=f"https://iitj.ac.in/academics/en/{name}.pdf",
            title=name,
            doc_type="regulation",
            sha256=sha256,
            raw_uri=key,
            published=None,
            etag=None,
            last_modified=None,
        )
        await record_fetch(engine, SOURCE, file)
    return sha256


async def pending_parse_jobs(engine) -> int:
    async with engine.connect() as connection:
        query = "select count(*) from jobs where stage = 'parse' and status = 'ready'"
        return (await connection.execute(text(query))).scalar_one()


async def test_output_is_stored_and_every_url_of_the_file_is_queued(setup):
    engine, store, folder = setup
    sha = await crawled_pdf(engine, store, ["first", "second"])
    counts = await import_bulk_output(engine, store, *bulk_archives(folder, {sha: CONTENT}))
    assert store.get(f"ocr/{sha}.{OCR_ENGINES[0]}.json") == CONTENT.encode()
    assert counts == {"stored": 1, "versions_to_parse": 2, "bad_output": 0}
    assert await pending_parse_jobs(engine) == 2


async def test_importing_twice_changes_nothing(setup):
    engine, store, folder = setup
    sha = await crawled_pdf(engine, store, ["first"])
    archives = bulk_archives(folder, {sha: CONTENT})
    await import_bulk_output(engine, store, *archives)
    await import_bulk_output(engine, store, *archives)
    assert len(list((store.root / "ocr").iterdir())) == 1
    assert await pending_parse_jobs(engine) == 1


async def test_a_damaged_output_is_counted_and_not_stored(setup):
    engine, store, folder = setup
    sha = await crawled_pdf(engine, store, ["first"])
    counts = await import_bulk_output(engine, store, *bulk_archives(folder, {sha: '{"cut'}))
    assert counts == {"stored": 0, "versions_to_parse": 0, "bad_output": 1}
    assert not store.exists(f"ocr/{sha}.{OCR_ENGINES[0]}.json")
