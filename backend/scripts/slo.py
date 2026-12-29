"""Availability by day and the error budget used, from the probe's runs (`make slo`)."""

import json
import sys

TARGET = 0.999  # OPERATIONS section 3


# The runs that ran to an end; a cancelled one says nothing about the site.
def _ended(runs: list[dict]) -> list[dict]:
    return [run for run in runs if run["conclusion"] in ("success", "failure")]


# (day, checks, failed) for each day, oldest first.
def by_day(runs: list[dict]) -> list[tuple[str, int, int]]:
    days: dict[str, list[int]] = {}
    for run in _ended(runs):
        counted = days.setdefault(run["createdAt"][:10], [0, 0])
        counted[0] += 1
        counted[1] += run["conclusion"] == "failure"
    return [(day, checks, failed) for day, (checks, failed) in sorted(days.items())]


# 1.0 means every failure the target leaves room for has happened.
def budget_used(runs: list[dict]) -> float:
    ended = _ended(runs)
    failed = sum(run["conclusion"] == "failure" for run in ended)
    return failed / (len(ended) * (1 - TARGET)) if ended else 0.0


def main() -> None:
    runs = json.load(sys.stdin)
    print(f"{'day (UTC)':>12} {'checks':>7} {'failed':>7} {'available':>10}")
    for day, checks, failed in by_day(runs):
        print(f"{day:>12} {checks:>7} {failed:>7} {1 - failed / checks:>10.2%}")
    print(f"error budget used: {budget_used(runs):.0%} (target {TARGET:.1%})")


if __name__ == "__main__":
    main()
