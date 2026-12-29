"""Agreement of the judge with a person's labels (EVALS section 7)."""

import json
from dataclasses import dataclass

# DESIGN gates: 85% of verdicts alike and kappa of 0.6.
MIN_AGREED = 0.85
MIN_KAPPA = 0.6
MIN_LABELLED = 50


@dataclass(frozen=True)
class Agreement:
    labelled: int
    agreed: float
    kappa: float

    @property
    def passes(self) -> bool:
        enough = self.labelled >= MIN_LABELLED
        return enough and self.agreed >= MIN_AGREED and self.kappa >= MIN_KAPPA


# Observed agreement and Cohen's kappa of (judge, person) pairs.
def agreement(pairs: list[tuple[bool, bool]]) -> Agreement:
    total = len(pairs)
    agreed = sum(judge == person for judge, person in pairs) / total
    judge_yes = sum(judge for judge, _ in pairs) / total
    person_yes = sum(person for _, person in pairs) / total
    by_chance = judge_yes * person_yes + (1 - judge_yes) * (1 - person_yes)
    kappa = (agreed - by_chance) / (1 - by_chance) if by_chance < 1 else 0.0
    return Agreement(total, round(agreed, 4), round(kappa, 4))


# The pairs of a claims file, `human` filled in by a person; the unlabelled ones are left out.
def labelled_pairs(lines: list[str]) -> list[tuple[bool, bool]]:
    rows = [json.loads(line) for line in lines if line.strip()]
    return [(row["judge"], row["human"]) for row in rows if row["human"] is not None]
