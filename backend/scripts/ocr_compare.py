"""Compare MinerU output with our PyMuPDF trees for every PDF and write a markdown report.

Usage (from backend/): uv run python scripts/ocr_compare.py <mineru_out.zip> <mineru_extras.zip> \
    <report.md> [per_file.csv]
The zips are read in place (never extracted); trees come from data/blob/parsed/.
"""

import csv
import io
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

from ingestion.parser.compare import (
    FileComparison,
    compare_file,
    devanagari_share,
    file_group,
    mineru_text,
)
from ingestion.parser.tree import DocumentTree

PARSED_DIR = Path("data/blob/parsed")
WORST_COUNT = 10  # files listed per group in the report


# The PyMuPDF tree of a file, or None when we have none (scans wait for OCR).
def load_tree(sha: str) -> DocumentTree | None:
    path = PARSED_DIR / f"{sha}.pymupdf.json"
    if not path.exists():
        return None
    return DocumentTree.model_validate_json(path.read_text(encoding="utf-8"))


# One row of numbers for a file: the comparison plus the Hindi share of both texts.
def file_row(sha: str, group: str, result: FileComparison, content: list[dict], tree) -> dict:
    row = {"sha": sha[:8], "group": group, **vars(result)}
    row["mineru_only_numbers"] = len(result.mineru_only_numbers)
    row["pymupdf_only_numbers"] = len(result.pymupdf_only_numbers)
    row["mineru_only_table_numbers"] = len(result.mineru_only_table_numbers)
    row["mineru_devanagari"] = round(devanagari_share(mineru_text(content)), 2)
    return row


# Read one file's content list from the zip.
def read_content(archive: zipfile.ZipFile, sha: str, folder: str) -> list[dict]:
    name = f"out/{sha}/{sha}/{folder}/{sha}_content_list.json"
    return json.loads(archive.read(name))


# The report for one group: totals, then the files with the most MinerU-only numbers.
def group_section(group: str, rows: list[dict]) -> list[str]:
    total = lambda key: sum(row[key] for row in rows)  # noqa: E731
    with_extra = [row for row in rows if row["mineru_only_numbers"]]
    lines = [
        f"## {group} ({len(rows)} files)",
        "",
        "| measure | MinerU | PyMuPDF |",
        "|---|---|---|",
    ]
    lines.append(f"| headings | {total('mineru_headings')} | {total('pymupdf_headings')} |")
    lines.append(f"| tables | {total('mineru_tables')} | {total('pymupdf_tables')} |")
    lines.append(f"| characters | {total('mineru_chars')} | {total('pymupdf_chars')} |")
    lines.append(
        f"| numbers only in this reading | {total('mineru_only_numbers')} | "
        f"{total('pymupdf_only_numbers')} |"
    )
    lines += [
        "",
        f"- files with at least one MinerU-only number: {len(with_extra)}",
        f"- MinerU-only numbers that are in a table: {total('mineru_only_table_numbers')}",
        f"- MinerU tables without a body: {total('mineru_tables_without_body')}",
        f"- pages MinerU has no block for: {total('mineru_missing_pages')}",
        "",
    ]
    worst = sorted(rows, key=lambda row: -row["mineru_only_numbers"])[:WORST_COUNT]
    lines += [
        "| file | MinerU-only numbers | PyMuPDF-only numbers | tables M/P | headings M/P |",
        "|---|---|---|---|---|",
    ]
    for row in worst:
        lines.append(
            f"| {row['sha']} | {row['mineru_only_numbers']} | {row['pymupdf_only_numbers']}"
            f" | {row['mineru_tables']}/{row['pymupdf_tables']}"
            f" | {row['mineru_headings']}/{row['pymupdf_headings']} |"
        )
    return lines + [""]


def main(out_zip: str, extras_zip: str, report: str, per_file: str | None) -> None:
    with zipfile.ZipFile(extras_zip) as extras:
        settings = list(csv.DictReader(io.TextIOWrapper(extras.open("file_settings.csv"), "utf-8")))
    rows_by_group = defaultdict(list)
    with zipfile.ZipFile(out_zip) as archive:
        for setting in settings:
            sha = setting["sha256"]
            tree = load_tree(sha)
            content = read_content(archive, sha, setting["out_folder"])
            group = file_group(setting["text_layer"], setting["mode_flag"], tree)
            if tree is None:  # no PyMuPDF tree: compare against an empty one
                tree = DocumentTree(
                    blocks=[], pages=int(setting["pages"]), method="none", quality=0
                )
            result = compare_file(tree, content)
            rows_by_group[group].append(file_row(sha, group, result, content, tree))
    lines = ["# MinerU vs PyMuPDF comparison", "", f"Files: {len(settings)}", ""]
    for group, rows in sorted(rows_by_group.items()):
        lines += group_section(group, rows)
    Path(report).write_text("\n".join(lines), encoding="utf-8")
    if per_file:
        all_rows = [row for rows in rows_by_group.values() for row in rows]
        with open(per_file, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(all_rows[0]))
            writer.writeheader()
            writer.writerows(all_rows)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
