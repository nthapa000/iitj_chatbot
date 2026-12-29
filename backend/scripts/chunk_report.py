"""Chunk statistics: sizes, kinds, chunks per document and the outliers.

python scripts/chunk_report.py [--out ../docs/evidence/chunk-report.md]
"""

import argparse
import asyncio
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import DatabaseSettings

SMALL_TOKENS = 30
LARGE_TOKENS = 500
WORST_COUNT = 10

TOTALS = """
    select count(*) as chunks, count(distinct version_id) as versions,
           percentile_disc(0.1) within group (order by tokens) as p10,
           percentile_disc(0.5) within group (order by tokens) as p50,
           percentile_disc(0.9) within group (order by tokens) as p90,
           percentile_disc(0.99) within group (order by tokens) as p99,
           max(tokens) as largest,
           count(*) filter (where tokens < :small) as small,
           count(*) filter (where tokens > :large) as large,
           pg_size_pretty(pg_total_relation_size('chunks')) as table_size
    from chunks
"""
BY_KIND = """
    select kind, count(*) as chunks, percentile_disc(0.5) within group (order by tokens) as p50
    from chunks group by kind order by chunks desc
"""
PER_DOCUMENT = """
    select percentile_disc(0.5) within group (order by n) as p50,
           percentile_disc(0.9) within group (order by n) as p90,
           percentile_disc(0.99) within group (order by n) as p99
    from (select count(*) as n from chunks group by version_id) counts
"""
MOST_CHUNKS = """
    select v.source_url, d.doc_type, count(*) as chunks
    from chunks c
    join document_versions v on v.version_id = c.version_id
    join documents d on d.doc_id = v.doc_id
    group by 1, 2 order by 3 desc, 1 limit :limit
"""


# Build the markdown report from the database.
async def build_report() -> str:
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    limits = {"small": SMALL_TOKENS, "large": LARGE_TOKENS}
    try:
        async with engine.connect() as connection:
            totals = (await connection.execute(text(TOTALS), limits)).one()
            kinds = (await connection.execute(text(BY_KIND))).all()
            per = (await connection.execute(text(PER_DOCUMENT))).one()
            most = (await connection.execute(text(MOST_CHUNKS), {"limit": WORST_COUNT})).all()
    finally:
        await engine.dispose()
    lines = [
        "# Chunk report",
        "",
        f"{totals.chunks:,} chunks of {totals.versions:,} documents; table size "
        f"{totals.table_size}.",
        "",
        "Tokens per chunk (estimate): "
        f"p10 {totals.p10}, median {totals.p50}, p90 {totals.p90}, p99 {totals.p99}, "
        f"largest {totals.largest}. Under {SMALL_TOKENS}: {totals.small:,}. "
        f"Over {LARGE_TOKENS}: {totals.large:,}.",
        "",
        f"Chunks per document: median {per.p50}, p90 {per.p90}, p99 {per.p99}.",
        "",
        "| kind | chunks | median tokens |",
        "|---|---|---|",
    ]
    lines += [f"| {r.kind} | {r.chunks:,} | {r.p50} |" for r in kinds]
    lines += ["", f"## The {WORST_COUNT} documents with the most chunks", ""]
    lines += [f"- {r.chunks:,} ({r.doc_type}) {r.source_url}" for r in most]
    return "\n".join(lines) + "\n"


# Print the report, or write it to a file.
async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out")
    args = parser.parse_args()
    report = await build_report()
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
