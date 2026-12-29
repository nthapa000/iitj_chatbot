"""Run the golden set and report its metrics per slice.

make eval s=retrieval split=dev                      what students get: the two joined (hybrid)
make eval s=retrieval split=dev search=dense         meaning search only (or search=sparse)
make eval s=retrieval split=dev filters=off          without the cohort filters
make eval s=retrieval split=dev drafts=1             also unverified cases (plumbing only)
make eval-baseline s=retrieval                       keep this run as the baseline
make eval s=answer split=dev                         whole answers, checked and judged
make eval s=adversarial split=dev                    injection, personal and off-topic cases
make eval s=answer paid=1                            allow hosted models, which cost money
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.chat.public import answer_once
from app.config import Settings
from app.llm_gateway.public import embed, keep_spend_apart
from app.retrieval.public import (
    Cohort,
    live_build,
    search,
    search_dense,
    search_sparse,
    student_where,
)
from app.shared.public import get_engine
from evals.answer_suite import (
    claims_to_label,
    estimate_usd,
    real_models,
    run_answers,
    summarize_answers,
)
from evals.answer_suite import markdown as answer_markdown
from evals.dataset import GOLDEN_DIR, load_cases
from evals.gates import Failure, check, load_gates
from evals.judge import judge_answer
from evals.report import against, markdown, refusal, scores, summarize
from evals.runner import Search, pick, run
from evals.schema import Cohort as StudentCase
from evals.spans import resolve

EVALS_DIR = Path(__file__).resolve().parents[1] / "evals"
TOP = 30  # what the reranker will see (DESIGN section 13)
SUITES = ("retrieval", "answer", "adversarial")


# The search to measure, as a function of the question and who asks it.
def searcher(engine: AsyncEngine, kind: str, model: str, filtered: bool = True) -> Search:
    async def measured(question: str, student: StudentCase | None):
        cohort = Cohort(**student.model_dump()) if student and filtered else None
        if kind == "hybrid":
            found = await search(engine, question, cohort, model, TOP)
            # Keyword results must never be reported as hybrid ones.
            if found.degraded:
                sys.exit("the embedding service did not answer: no hybrid run")
            return [hit.chunk_id for hit in found.hits]
        where = await student_where(engine, cohort)
        if kind == "sparse":
            return [hit.chunk_id for hit in await search_sparse(engine, question, TOP, where)]
        (vector,) = await embed([question])
        return [hit.chunk_id for hit in await search_dense(engine, vector, model, TOP, where)]

    return measured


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
        measured = searcher(engine, arguments.search, settings.embed_model, arguments.filters)
        rows = await run(chosen, found.gold, measured)
        facts = {"split": arguments.split, "index": await live_build(engine)}
    finally:
        await engine.dispose()
    model = f"{settings.embed_provider}: {settings.embed_model}"
    if arguments.search == "sparse":
        model = "none (keyword search)"
    facts |= {"search": arguments.search, "embedding": model, "drafts": arguments.drafts}
    facts |= {"filters": arguments.filters}
    facts |= {"cases": len(rows), "unresolved": len(found.unresolved)}
    return facts | {"expired": len(found.expired)}, rows


# The cases of an answer suite, or a stop: nothing to run, or a paid run nobody asked for.
def answer_cases(arguments: argparse.Namespace, settings: Settings) -> list:
    cases, problems = load_cases(GOLDEN_DIR)
    if problems:
        sys.exit("\n".join(problems))
    chosen = pick(cases, arguments.split, arguments.drafts)
    if arguments.suite == "adversarial":
        chosen = [case for case in chosen if case.category == "adversarial"]
    if not chosen:
        sys.exit("no case to run: check some with `make label`, or pass drafts=1 to try it out")
    real = real_models(settings)
    if real and not arguments.paid:
        cost = estimate_usd(len(chosen), settings)
        sys.exit(f"{len(chosen)} cases would call {real}, about ${cost:.2f}: pass paid=1")
    return chosen


# Answer the cases as a student would be answered; cases of replaced documents no longer count.
async def evaluate_answers(arguments: argparse.Namespace) -> tuple[dict, list[dict]]:
    settings = Settings()
    chosen = answer_cases(arguments, settings)
    engine = get_engine()
    try:
        expired = (await resolve(engine, chosen)).expired
        chosen = [case for case in chosen if case.case_id not in expired]
        if not chosen:
            sys.exit("every chosen case has expired: label them against the new documents")
        rows = await run_answers(chosen, answer_once, judge_answer)
        facts = {"split": arguments.split, "index": await live_build(engine)}
    finally:
        await engine.dispose()
    facts |= {"model": f"{settings.llm_provider}: {settings.llm_model}"}
    facts |= {"judge": f"{settings.eval_judge_provider}: {settings.eval_judge_model}"}
    facts |= {"embedding": f"{settings.embed_provider}: {settings.embed_model}"}
    facts |= {"drafts": arguments.drafts, "cases": len(rows), "expired": len(expired)}
    return facts, rows


# Why an answer run cannot be the baseline; None when it can.
def answer_refusal(facts: dict, summary: dict) -> str | None:
    if facts["drafts"]:
        return "a baseline is made from verified cases only"
    stand_ins = ("fake:", "down:")
    if any(facts[role].startswith(stand_ins) for role in ("model", "judge", "embedding")):
        return "stand-in models measure nothing: no baseline from them"
    for name in ("outages", "degraded", "unjudged"):
        if summary[name]:
            return f"{name}: {summary[name]} cases, so run it again"
    return None


# Report an answer suite, check its gates and keep the claims a person can label.
async def main_answers(arguments: argparse.Namespace) -> int:
    facts, rows = await evaluate_answers(arguments)
    summary = summarize_answers(rows)
    baseline_file = EVALS_DIR / "baselines" / f"{arguments.suite}-{arguments.split}.json"
    report = {"summary": {"all": summary}}
    failures = check(load_gates()[arguments.suite], summary, {})
    text = answer_markdown(facts, rows)
    for failure in failures:
        label = "FAILED" if failure.enforced else "missed (report only)"
        text += f"\ngate {label}: {failure.message}"
    if baseline_file.exists():
        old = json.loads(baseline_file.read_text(encoding="utf-8"))
        text += f"\n\nbaseline: {json.dumps(old['summary']['all'])}"
    print(text)
    folder = write_outputs(facts, report, text, rows, arguments.suite)
    labels = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in claims_to_label(rows))
    (folder / "claims.jsonl").write_text(labels, encoding="utf-8")
    print(f"\nwritten to {folder}")
    if arguments.baseline:
        keep_baseline(baseline_file, facts, report, answer_refusal(facts, summary))
    return 1 if any(failure.enforced for failure in failures) else 0


# Write report.md, report.json and one row per case under evals/out/.
def write_outputs(
    facts: dict, report: dict, text: str, rows: list[dict], suite: str = "retrieval"
) -> Path:
    folder = EVALS_DIR / "out" / f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{suite}"
    folder.mkdir(parents=True)
    (folder / "report.md").write_text(text, encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(facts | report, indent=2), encoding="utf-8")
    lines = "".join(json.dumps(row) + "\n" for row in rows)
    (folder / "results.jsonl").write_text(lines, encoding="utf-8")
    return folder


# The report a person reads, with the missed gates and the comparison under the table.
def report_text(facts: dict, report: dict, failures: list[Failure]) -> str:
    text = markdown(facts, report["summary"])
    for failure in failures:
        label = "FAILED" if failure.enforced else "missed (report only)"
        text += f"\ngate {label}: {failure.message}"
    compared = report.get("compared", {})
    if "refused" in compared:
        text += f"\n\nnot compared with the baseline, so no drop check: {compared['refused']}"
    elif compared:
        if "warning" in compared:
            text += f"\n\nWARNING, {compared['warning']}"
        text += f"\n\nagainst the baseline: {json.dumps(compared)}"
    return text


# Keep this run as the baseline, saying what it replaces; a meaningless run is refused.
def keep_baseline(baseline_file: Path, facts: dict, report: dict, reason: str | None) -> None:
    if reason:
        sys.exit(reason)
    if baseline_file.exists():
        old = json.loads(baseline_file.read_text(encoding="utf-8"))
        for name, values in (("old", old), ("new", facts | report)):
            print(f"{name}: {values['cases']} cases, {values['summary']['all']}")
    baseline_file.parent.mkdir(exist_ok=True)
    baseline_file.write_text(json.dumps(facts | report, indent=2), encoding="utf-8")
    print(f"baseline: {baseline_file}")


async def main_retrieval(arguments: argparse.Namespace) -> int:
    facts, rows = await evaluate(arguments)
    if not rows:
        sys.exit("no case to run: check some with `make label`, or pass drafts=1 to try it out")
    baseline_file = EVALS_DIR / "baselines" / f"retrieval-{arguments.search}-{arguments.split}.json"
    report = {"summary": summarize(rows), "scores": scores(rows)}
    if baseline_file.exists():
        old = json.loads(baseline_file.read_text(encoding="utf-8"))
        report["compared"] = against(old, facts, rows)
    delta = report.get("compared", {}).get("delta", {})
    failures = check(load_gates()["retrieval"], report["summary"]["all"], delta)
    text = report_text(facts, report, failures)
    print(text)
    print(f"\nwritten to {write_outputs(facts, report, text, rows)}")
    if arguments.baseline:
        keep_baseline(baseline_file, facts, report, refusal(facts))
    return 1 if any(failure.enforced for failure in failures) else 0


# One after the other in one event loop, which the providers' connections belong to.
async def run_suites(each: list[argparse.Namespace]) -> int:
    codes = []
    for one in each:
        run_one = main_retrieval if one.suite == "retrieval" else main_answers
        codes.append(await run_one(one))
    return max(codes)


def main(arguments: argparse.Namespace) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if arguments.split == "test" and not arguments.allow_test:
        sys.exit("the test split is for releases only: pass --allow-test and log the run")
    names = SUITES if arguments.suite == "all" else (arguments.suite,)
    each = [argparse.Namespace(**vars(arguments) | {"suite": name}) for name in names]
    # Asked before anything starts, so that nothing has run when the answer is no.
    for one in each:
        if one.suite != "retrieval":
            answer_cases(one, Settings())
    keep_spend_apart("eval")
    return asyncio.run(run_suites(each), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=[*SUITES, "all"], default="retrieval")
    parser.add_argument("--paid", action="store_true")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--search", choices=["hybrid", "dense", "sparse"], default="hybrid")
    parser.add_argument("--no-filters", dest="filters", action="store_false")
    parser.add_argument("--drafts", action="store_true")
    parser.add_argument("--allow-test", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    sys.exit(main(parser.parse_args()))
