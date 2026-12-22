"""Parse quality report (`make parse-report`): counts by method and reason, the worst documents.

python scripts/parse_report.py [--out ../docs/evidence/parse-report.md]
"""

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import DatabaseSettings, Settings

WORST_COUNT = 10

BY_STATUS = """
    select coalesce(stage_status -> 'parse' ->> 'status', 'not parsed') as status,
           coalesce(parse_method, '-') as method,
           coalesce(stage_status -> 'parse' ->> 'reason', '') as reason,
           count(*) as versions
    from document_versions
    group by 1, 2, 3 order by 4 desc
"""
WORST = """
    select source_url, parse_method, parse_quality, stage_status -> 'parse' ->> 'parsed_uri' as uri
    from document_versions
    where stage_status -> 'parse' ->> 'status' = 'done'
    order by parse_quality, source_url limit :limit
"""
FLAGGED = """
    select source_url, stage_status -> 'parse' -> 'flags' as flags
    from document_versions
    where jsonb_array_length(coalesce(stage_status -> 'parse' -> 'flags', '[]'::jsonb)) > 0
    order by source_url limit :limit
"""


# Count blocks and tables of one stored tree, to show how much structure a document has.
def tree_size(root: Path, uri: str) -> str:
    tree = json.loads((root / uri).read_text(encoding="utf-8"))
    tables = sum(block["type"] == "table" for block in tree["blocks"])
    return f"{len(tree['blocks'])} blocks, {tables} tables, {tree['pages']} pages"


# Build the markdown report from the database and the stored trees.
async def build_report() -> str:
    root = Path(Settings().blob_local_dir)
    engine = create_async_engine(DatabaseSettings().database_url.get_secret_value())
    try:
        async with engine.connect() as connection:
            statuses = (await connection.execute(text(BY_STATUS))).all()
            worst = (await connection.execute(text(WORST), {"limit": WORST_COUNT})).all()
            flagged = (await connection.execute(text(FLAGGED), {"limit": WORST_COUNT})).all()
    finally:
        await engine.dispose()
    lines = ["# Parse report", "", "| status | method | reason | versions |", "|---|---|---|---|"]
    lines += [f"| {r.status} | {r.method} | {r.reason} | {r.versions} |" for r in statuses]
    lines += ["", f"## The {WORST_COUNT} lowest-quality parsed documents", ""]
    for row in worst:
        lines.append(f"- {row.parse_quality:.2f} {row.parse_method} {row.source_url}")
        lines.append(f"  - {tree_size(root, row.uri)}")
    lines += ["", f"## First {WORST_COUNT} documents with flags", ""]
    lines += [f"- {row.source_url}: {', '.join(row.flags)}" for row in flagged]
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
