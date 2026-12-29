"""Run the golden set through retrieval and report recall, MRR and nDCG per slice.

make eval s=retrieval split=dev                      meaning search against the baseline
make eval s=retrieval split=dev search=sparse        keyword search
make eval s=retrieval split=dev drafts=1             also unverified cases (plumbing only)
make eval-baseline s=retrieval                       keep this run as the baseline
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import Settings
from app.llm_gateway.public import embed
from app.retrieval.public import live_build, search_dense, search_sparse
from evals.dataset import GOLDEN_DIR, load_cases
from evals.gates import check, load_gates
from evals.report import compare, markdown, passed, summarize
from evals.runner import Search, pick, run
from evals.spans import resolve

EVALS_DIR = Path(__file__).resolve().parents[1] / "evals"
TOP = 30  # what the reranker will see (DESIGN section 13)


# The search to measure, as a function of the question alone.
def searcher(engine: AsyncEngine, kind: str, model: str) -> Search:
    async def search(question: str):
        if kind == "sparse":
            return [hit.chunk_id for hit in await search_sparse(engine, question, TOP)]
        (vector,) = await embed([question])
        return [hit.chunk_id for hit in await search_dense(engine, vector, model, TOP)]

    return search


# Run the cases of the split and return the facts of the run and its rows.
async def evaluate(arguments: argparse.Namespace) -> tuple[dict, list[dict]]:
    settings = Settings()
    cases, problems = load_cases(GOLDEN_DIR)
    if problems:
        sys.exit("\n".join(problems))
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        chosen = pick(cases, arguments.split, arguments.drafts)
        found = await resolve(engine, chosen)
        search = searcher(engine, arguments.search, settings.embed_model)
        rows = await run(chosen, found.chunk_ids, search)
        facts = {"split": arguments.split, "index": await live_build(engine)}
    finally:
        await engine.dispose()
    model = f"{settings.embed_provider}: {settings.embed_model}"
    facts |= {"search": arguments.search, "embedding": model, "drafts": arguments.drafts}
    facts |= {"cases": len(rows), "unresolved": len(found.unresolved)}
    return facts | {"expired": len(found.expired)}, rows


# Write report.md, report.json and one row per case under evals/out/.
def write_outputs(facts: dict, report: dict, text: str, rows: list[dict]) -> Path:
    folder = EVALS_DIR / "out" / f"{datetime.now(UTC):%Y%m%dT%H%M%S}-retrieval"
    folder.mkdir(parents=True)
    (folder / "report.md").write_text(text, encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(facts | report, indent=2), encoding="utf-8")
    lines = "".join(json.dumps(row) + "\n" for row in rows)
    (folder / "results.jsonl").write_text(lines, encoding="utf-8")
    return folder


def main(arguments: argparse.Namespace) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if arguments.split == "test" and not arguments.allow_test:
        sys.exit("the test split is for releases only: pass --allow-test and log the run")
    facts, rows = asyncio.run(evaluate(arguments), loop_factory=asyncio.SelectorEventLoop)
    if not rows:
        sys.exit("no case to run: check some with `make label`, or pass drafts=1 to try it out")
    baseline_file = EVALS_DIR / "baselines" / f"retrieval-{arguments.search}-{arguments.split}.json"
    report = {"summary": summarize(rows), "found": passed(rows)}
    delta = {}
    if baseline_file.exists():
        report["compared"] = compare(json.loads(baseline_file.read_text(encoding="utf-8")), rows)
        delta = report["compared"]["delta"]
    failures = check(load_gates()["retrieval"], report["summary"]["all"], delta)
    text = markdown(facts, report["summary"])
    for failure in failures:
        text += (
            f"\ngate {'FAILED' if failure.enforced else 'missed (report only)'}: {failure.message}"
        )
    if "compared" in report:
        text += f"\n\nagainst the baseline: {json.dumps(report['compared'])}"
    print(text)
    print(f"\nwritten to {write_outputs(facts, report, text, rows)}")
    if arguments.baseline:
        if arguments.drafts:
            sys.exit("a baseline is made from verified cases only")
        baseline_file.parent.mkdir(exist_ok=True)
        baseline_file.write_text(json.dumps(facts | report, indent=2), encoding="utf-8")
        print(f"baseline: {baseline_file}")
    return 1 if any(failure.enforced for failure in failures) else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=["retrieval"], default="retrieval")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--search", choices=["dense", "sparse"], default="dense")
    parser.add_argument("--drafts", action="store_true")
    parser.add_argument("--allow-test", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    sys.exit(main(parser.parse_args()))
