"""Sum up the rows of a run, by slice, and compare them with a baseline (PR 3.2.3, 3.2.4)."""

from evals.metrics import mean

METRICS = ("recall@5", "recall@10", "recall@30", "hit@1", "mrr", "ndcg@10")
# A slice with fewer cases swings too much to be trusted (EVALS section 5).
SMALL_SLICE = 30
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


# The metrics of each case, kept so a later run can be compared on the cases both have.
def scores(rows: list[dict]) -> dict[str, dict[str, float]]:
    return {row["case_id"]: {metric: row[metric] for metric in METRICS} for row in rows}


# Why a change against this baseline would mean nothing, or None.
def incomparable(baseline: dict, facts: dict) -> str | None:
    for key in ("embedding", "drafts"):
        if baseline.get(key) != facts[key]:
            return f"{key} differs: {baseline.get(key)} in the baseline, {facts[key]} now"
    return None


# The change on the cases both runs have, the flips, and what was added or removed.
def against(baseline: dict, facts: dict, rows: list[dict]) -> dict:
    now, before = scores(rows), baseline["scores"]
    shared = sorted(now.keys() & before.keys())
    reason = incomparable(baseline, facts) or (None if shared else "no case is in both runs")
    if reason:
        return {"refused": reason}
    then = {m: mean(before[case][m] for case in shared) for m in METRICS}
    delta = {m: round(mean(now[case][m] for case in shared) - then[m], 4) for m in METRICS}
    # A case passes when everything it needs is in the top ten.
    passes = {case: now[case][PASS_METRIC] == 1.0 for case in shared}
    passed = {case: before[case][PASS_METRIC] == 1.0 for case in shared}
    changes = {
        "delta": delta,
        "flipped_to_pass": [case for case in shared if passes[case] and not passed[case]],
        "flipped_to_fail": [case for case in shared if passed[case] and not passes[case]],
        "added": sorted(now.keys() - before.keys()),
        "removed": sorted(before.keys() - now.keys()),
    }
    if baseline.get("index") != facts["index"]:
        changes["warning"] = f"another index: {baseline.get('index')} then, {facts['index']} now"
    return changes


# Why this run must not become the baseline, or None.
def refusal(facts: dict) -> str | None:
    if facts["drafts"]:
        return "a baseline is made from verified cases only"
    if not facts["filters"]:
        return "a baseline is made with the cohort filters on, as students get them"
    if facts["embedding"].startswith("fake:"):
        return "fake embeddings measure nothing: no baseline from them"
    if facts["unresolved"]:
        return f"{facts['unresolved']} quotes are unresolved: fix them (make golden-check db=1)"
    return None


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
