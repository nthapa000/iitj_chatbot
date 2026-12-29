"""Sum up the rows of a run, by slice, and compare them with a baseline (PR 3.2.3, 3.2.4)."""

from evals.metrics import mean

METRICS = ("recall@5", "recall@10", "recall@30", "hit@1", "mrr", "ndcg@10")
# A slice with fewer cases swings too much to be trusted (EVALS section 5).
SMALL_SLICE = 30
# A case passes when everything it needs is in the top ten.
PASS_METRIC = "recall@10"


# The mean of every metric over all rows, and per category and per language.
def summarize(rows: list[dict]) -> dict[str, dict]:
    slices = {"all": rows}
    for row in rows:
        slices.setdefault(f"category:{row['category']}", []).append(row)
        slices.setdefault(f"lang:{row['lang']}", []).append(row)
    return {
        name: {"cases": len(part)} | {m: round(mean(row[m] for row in part), 4) for m in METRICS}
        for name, part in sorted(slices.items())
    }


# Which cases passed, to tell later which of them flipped.
def passed(rows: list[dict]) -> dict[str, bool]:
    return {row["case_id"]: row[PASS_METRIC] == 1.0 for row in rows}


# The change of the overall metrics, and the cases that now pass or fail differently.
def compare(baseline: dict, rows: list[dict]) -> dict:
    now, before = summarize(rows)["all"], baseline["summary"]["all"]
    found, was = passed(rows), baseline["found"]
    shared = sorted(found.keys() & was.keys())
    return {
        "delta": {metric: round(now[metric] - before[metric], 4) for metric in METRICS},
        "flipped_to_pass": [case for case in shared if found[case] and not was[case]],
        "flipped_to_fail": [case for case in shared if was[case] and not found[case]],
    }


# The report a person reads.
def markdown(run_facts: dict, summary: dict[str, dict]) -> str:
    lines = [f"# Retrieval, split={run_facts['split']}, index={run_facts['index']}", ""]
    lines += [f"{name}: {value}" for name, value in run_facts.items()]
    if run_facts.get("drafts"):
        lines += ["", "**These include unverified drafts: the numbers prove nothing yet.**"]
    lines += ["", "| slice | cases | " + " | ".join(METRICS) + " |"]
    lines.append("|" + "---|" * (len(METRICS) + 2))
    for name, values in summary.items():
        size = f"{values['cases']}" + (" (small)" if values["cases"] < SMALL_SLICE else "")
        scores = " | ".join(f"{values[metric]:.3f}" for metric in METRICS)
        lines.append(f"| {name} | {size} | {scores} |")
    return "\n".join(lines) + "\n"
