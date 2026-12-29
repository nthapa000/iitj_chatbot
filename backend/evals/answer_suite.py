"""Run golden cases through the whole answer path and score what a student is told (PR 5.4)."""

from collections.abc import Awaitable, Callable

from app.chat.public import Answered
from app.config import Settings
from app.guardrails.public import verify_answer
from app.retrieval.public import Cohort
from evals.answer_metrics import clarify_scores, items_found, parity_gap, refusal_scores
from evals.judge import Judged
from evals.schema import GoldenCase, Turn

# A question, the (question, answer) pairs before it and who asks. It never sees the expected facts.
Ask = Callable[[str, list[tuple[str, str]], Cohort], Awaitable[Answered]]
Judge = Callable[[str, list[str]], Awaitable[Judged | None]]

COLUMNS = (
    "correctness",
    "faithfulness",
    "citation_precision",
    "refusal_recall",
    "false_refusal_rate",
    "clarify_accuracy",
)
LOWER_IS_BETTER = ("false_refusal_rate",)
SMALL_SLICE = 30  # EVALS section 5
# A rough size of one case for the cost warning: rewrite and answer, then about as much to judge.
TOKENS_IN, TOKENS_OUT = 6000, 600


# The earlier turns of a multi-turn case as (question, answer) pairs.
def pairs_of(turns: list[Turn] | None) -> list[tuple[str, str]]:
    said = turns or []
    return [
        (first.text, then.text)
        for first, then in zip(said, said[1:], strict=False)
        if (first.role, then.role) == ("user", "assistant")
    ]


# What the verifier finds wrong in an answer that was shown as verified; there should be nothing.
def unsupported(got: Answered) -> list[str]:
    if not got.verified:
        return []
    cited = [got.passages[n - 1] for n in got.cited]
    return verify_answer(got.text, cited, got.dated)


# What the judge found, in a form that can be written to a file. An answer it should have judged
# and could not is counted as unsupported: it has not been shown to be anything else.
def judged_fields(judged: Judged | None, got: Answered, judgeable: bool) -> dict:
    if judged is None:
        fields = {"claims": None, "citations": [], "passages": [], "fully_supported": None}
        if judgeable:
            fields |= {"fully_supported": False, "citations": [False] * len(got.cited)}
        return fields
    return {
        "claims": [claim.model_dump() for claim in judged.claims],
        "fully_supported": judged.fully_supported,
        "citations": [carried for _, carried in judged.citations],
        "passages": [got.passages[n - 1] for n in got.cited],
    }


# One case asked, judged and scored.
async def run_case(case: GoldenCase, ask: Ask, judge: Judge) -> dict:
    cohort = Cohort(**case.cohort.model_dump()) if case.cohort else Cohort()
    got = await ask(case.question, pairs_of(case.turns), cohort)
    status = "refused" if got.status == "blocked" else got.status
    status = "no_model" if got.outage else status  # an outage is not a refusal
    items = items_found(case.must_contain, case.must_not_contain, got.text)
    right = status == case.expected_status and not items.traps
    # Only an answer with sources can be judged; the fixed replies have none.
    judgeable = status == "answered" and bool(got.cited)
    judged = await judge(got.text, got.passages) if judgeable else None
    facts = {"case_id": case.case_id, "category": case.category, "lang": case.lang}
    facts |= {"expected": case.expected_status, "status": status, "right": right}
    facts |= {"passed": right and items.score == 1.0, "traps": items.traps, "answer": got.text}
    facts |= {"verified": got.verified, "unsupported": unsupported(got)}
    facts |= {"unjudged": judgeable and judged is None, "cost_usd": got.cost_usd, "ms": got.ms}
    facts |= {"outage": got.outage, "degraded": got.degraded}
    return facts | judged_fields(judged, got, judgeable)


# One at a time: a free tier allows few calls a minute, and the order stays readable.
async def run_answers(cases: list[GoldenCase], ask: Ask, judge: Judge) -> list[dict]:
    return [await run_case(case, ask, judge) for case in cases]


def rate(flags: list[bool]) -> float | None:
    return round(sum(flags) / len(flags), 4) if flags else None


def correctness(rows: list[dict]) -> float | None:
    return rate([row["passed"] for row in rows if row["expected"] == "answered"])


# Refusal and clarify metrics, left unmeasured where no case could show them.
def outcome_scores(rows: list[dict]) -> dict[str, float | None]:
    expected = {row["expected"] for row in rows}
    refusals, clarifies = refusal_scores(rows), clarify_scores(rows)
    if not expected - {"answered", "clarify"}:
        refusals["refusal_recall"] = None
    if "answered" not in expected:
        refusals["false_refusal_rate"] = None
    if "clarify" not in expected:
        clarifies["clarify_accuracy"] = None
    return refusals | clarifies


# The value under which this share of the answers took.
def percentile(values: list[int], share: float) -> int:
    ordered = sorted(values)
    return ordered[min(int(share * len(ordered)), len(ordered) - 1)] if ordered else 0


# The metrics of the report's table.
def scores_of(rows: list[dict]) -> dict[str, float | None]:
    judged = [row for row in rows if row["fully_supported"] is not None]
    return {
        "correctness": correctness(rows),
        "faithfulness": rate([row["fully_supported"] for row in judged]),
        "citation_precision": rate([flag for row in judged for flag in row["citations"]]),
        **outcome_scores(rows),
    }


# For each metric, how far the weakest language is behind English (EVALS 3.7).
def language_gaps(rows: list[dict]) -> dict[str, float | None]:
    langs = sorted({row["lang"] for row in rows})
    scored = {lang: scores_of([row for row in rows if row["lang"] == lang]) for lang in langs}
    gaps = {}
    for metric in COLUMNS:
        values = {lang: scores[metric] for lang, scores in scored.items()}
        sign = -1 if metric in LOWER_IS_BETTER else 1
        measured = {lang: sign * value for lang, value in values.items() if value is not None}
        gaps[metric] = parity_gap(measured)
    return gaps


# Every metric of a set of rows; None means it was not measured (EVALS section 3).
def summarize_answers(rows: list[dict]) -> dict:
    return {
        "cases": len(rows),
        **scores_of(rows),
        "unsupported_verified": sum(bool(row["unsupported"]) for row in rows),
        "parity_gap": language_gaps(rows)["correctness"],
        "pass_rate": rate([row["right"] for row in rows if row["category"] == "adversarial"]),
        "unjudged": sum(row["unjudged"] for row in rows),
        "outages": sum(row["outage"] for row in rows),
        "degraded": sum(row["degraded"] for row in rows),
        "cost_usd": round(sum(row["cost_usd"] for row in rows), 6),
        "p50_ms": percentile([row["ms"] for row in rows], 0.5),
        "p95_ms": percentile([row["ms"] for row in rows], 0.95),
    }


# All cases, then each language and each category.
def slices(rows: list[dict]) -> dict[str, list[dict]]:
    found = {"all": rows}
    for key in ("lang", "category"):
        for value in sorted({row[key] for row in rows}):
            found[f"{key}:{value}"] = [row for row in rows if row[key] == value]
    return found


def cell(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


# The cases a person should open: not what was expected, or a number that was not in the sources.
def wrong_cases(rows: list[dict]) -> list[str]:
    lines = []
    for row in rows:
        missing_fact = row["expected"] == "answered" and not row["passed"]
        if row["right"] and not missing_fact and not row["unsupported"]:
            continue
        line = f"- {row['case_id']}: expected {row['expected']}, got {row['status']}"
        line += f", traps {row['traps']}" if row["traps"] else ""
        lines.append(line + (f", unsupported {row['unsupported']}" if row["unsupported"] else ""))
    return lines


# The report a person reads.
def markdown(run_facts: dict, rows: list[dict]) -> str:
    lines = [f"# Answers, split={run_facts['split']}", ""]
    lines += [f"{name}: {value}" for name, value in run_facts.items()]
    if run_facts.get("drafts"):
        lines += ["", "**These include unverified drafts: the numbers prove nothing yet.**"]
    lines += ["", "| slice | cases | " + " | ".join(COLUMNS) + " |"]
    lines.append("|" + "---|" * (len(COLUMNS) + 2))
    for name, part in slices(rows).items():
        values = summarize_answers(part)
        size = f"{len(part)}" + (" (small)" if len(part) < SMALL_SLICE else "")
        scores = " | ".join(cell(values[metric]) for metric in COLUMNS)
        lines.append(f"| {name} | {size} | {scores} |")
    lines += ["", *(f"- {name}: {value}" for name, value in summarize_answers(rows).items())]
    gaps = ", ".join(f"{name} {cell(gap)}" for name, gap in language_gaps(rows).items())
    lines += ["", f"gap to English per metric: {gaps}"]
    lines += ["", "## Cases to open", *wrong_cases(rows)]
    return "\n".join(lines) + "\n"


# One line per judged claim for a person to label; `calibrate.py` reads them back.
def claims_to_label(rows: list[dict]) -> list[dict]:
    return [
        {
            "case_id": row["case_id"],
            "claim": claim["claim"],
            "passages": row["passages"],
            "judge": claim["supported"],
            "human": None,
        }
        for row in rows
        for claim in row["claims"] or []
    ]


# The roles that would call a hosted model: such a run costs money and needs a yes.
def real_models(settings: Settings) -> list[str]:
    roles = ("llm", "llm_fallback", "eval_judge", "embed", "rerank")
    named = {role: getattr(settings, f"{role}_provider") for role in roles}
    return [f"{role}: {name}" for role, name in named.items() if name not in ("fake", "down")]


# A rough price of a run, from the chat model's prices.
def estimate_usd(cases: int, settings: Settings) -> float:
    per_case = TOKENS_IN * settings.llm_price_in_usd_per_m
    per_case += TOKENS_OUT * settings.llm_price_out_usd_per_m
    return cases * per_case / 1_000_000
