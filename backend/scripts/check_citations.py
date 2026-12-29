"""Do the page and box of a citation hold its words? A sample of PDF chunks (PR 6.4.2).

The stored files are only read.
python scripts/check_citations.py [--count 50] [--seed 1] [--out ../docs/evidence/citation-pages.md]
"""

import argparse
import asyncio
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import DatabaseSettings, Settings
from ingestion.objectstore import LocalObjectStore

WORD = re.compile(r"\w{3,}")
DEVANAGARI = re.compile(r"[\u0900-\u097f]")
ENOUGH = 0.8  # the share of a passage's words that counts as found
BOX_MARGIN = 0.01  # of the page, around the stored box
SAMPLE = """
    select cast(c.chunk_id as text) as chunk_id, c.page, c.bbox, c.text, v.raw_uri, v.parse_method
    from chunks c
    join document_versions v on v.version_id = c.version_id
    where v.raw_uri like 'raw/%.pdf' and v.status = 'current' and c.page is not null
    order by md5(cast(c.chunk_id as text) || cast(:seed as text))
    limit :count
"""


@dataclass(frozen=True)
class Found:
    """What the cited page holds of the passage."""

    page_exists: bool
    on_page: float | None = None  # share of its words; None when the page has no text layer
    in_box: float | None = None  # None without a box
    with_next: float | None = None  # on the page and the one after it


def words(written: str) -> set[str]:
    return set(WORD.findall(written.lower()))


# The share of the passage's words that a text holds.
def share(wanted: set[str], written: str) -> float:
    return len(wanted & words(written)) / len(wanted)


# Look for the passage on its page and inside its box (fractions of the page, from the top left).
def check(document: pymupdf.Document, page: int, bbox: list[float] | None, passage: str) -> Found:
    if not 1 <= page <= document.page_count:
        return Found(False)
    sheet = document[page - 1]
    page_text, wanted = sheet.get_text(), words(passage)
    if not wanted or not words(page_text):
        return Found(True)
    after = document[page].get_text() if page < document.page_count else ""
    on_page = share(wanted, page_text)
    with_next = share(wanted, f"{page_text} {after}")
    if not bbox:
        return Found(True, on_page, with_next=with_next)
    width, height = sheet.rect.width, sheet.rect.height
    left, top = bbox[0] - BOX_MARGIN, bbox[1] - BOX_MARGIN
    right, bottom = bbox[2] + BOX_MARGIN, bbox[3] + BOX_MARGIN
    area = pymupdf.Rect(left * width, top * height, right * width, bottom * height)
    return Found(True, on_page, share(wanted, sheet.get_text(clip=area)), with_next)


async def sample(count: int, seed: int) -> list[dict]:
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    try:
        async with engine.connect() as connection:
            found = await connection.execute(text(SAMPLE), {"count": count, "seed": seed})
            return [dict(row) for row in found.mappings()]
    finally:
        await engine.dispose()


# Check every sampled citation against its stored file.
def check_all(rows: list[dict], store: LocalObjectStore) -> list[tuple[dict, Found]]:
    checked = []
    for row in rows:
        with pymupdf.open(stream=store.get(row["raw_uri"]), filetype="pdf") as document:
            checked.append((row, check(document, row["page"], row["bbox"], row["text"])))
    return checked


def percent(value: float | None) -> str:
    return "" if value is None else f"{value:.0%}"


# Whether most of a passage's letters are Hindi: its PDF text layer often spells words otherwise.
def is_hindi(passage: str) -> bool:
    letters = [character for character in passage if character.isalpha()]
    return len(DEVANAGARI.findall(passage)) * 2 > len(letters)


# The report. It names passages by id only: no words and no addresses of documents.
def markdown(checked: list[tuple[dict, Found]], seed: int) -> str:
    there = [found for _, found in checked if found.page_exists]
    with_text = [found for found in there if found.on_page is not None]
    boxed = [found for found in with_text if found.in_box is not None]
    missed = [row for row, f in checked if f.with_next is not None and f.with_next < ENOUGH]
    hindi = sum(is_hindi(row["text"]) for row in missed)
    lines = [
        "# Do citations point at the right page? (PR 6.4.2)",
        "",
        f"A sample of {len(checked)} passages from current PDFs (seed {seed}), each looked up in "
        f"its stored file. Found means at least {ENOUGH:.0%} of the passage's words.",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| The cited page exists | {len(there)} of {len(checked)} |",
        f"| Pages without a text layer (scans, not checkable) | {len(there) - len(with_text)} |",
        f"| Found on the cited page | {sum(f.on_page >= ENOUGH for f in with_text)} "
        f"of {len(with_text)} |",
        f"| Found on the cited page and the next | {sum(f.with_next >= ENOUGH for f in with_text)} "
        f"of {len(with_text)} |",
        f"| Of the {len(missed)} still not found, in Hindi | {hindi} |",
        f"| Found inside the stored box | {sum(f.in_box >= ENOUGH for f in boxed)} "
        f"of {len(boxed)} |",
        "",
        "| Passage | Parsed by | Page | On page | With next | In box |",
        "|---|---|---|---|---|---|",
    ]
    for row, found in checked:
        page = str(row["page"]) if found.page_exists else f"{row['page']} (missing)"
        cells = [row["chunk_id"], row["parse_method"] or "", page]
        cells += [percent(found.on_page), percent(found.with_next), percent(found.in_box)]
        lines.append(f"| {' | '.join(cells)} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    # Psycopg's async mode needs the selector loop on Windows.
    rows = asyncio.run(sample(args.count, args.seed), loop_factory=asyncio.SelectorEventLoop)
    report = markdown(check_all(rows, LocalObjectStore(Path(Settings().blob_local_dir))), args.seed)
    if args.out:
        args.out.write_text(report, encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
