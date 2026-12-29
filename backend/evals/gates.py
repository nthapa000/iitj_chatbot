"""Reading `gates.yaml` and saying which gates a run misses (EVALS section 6)."""

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel

GATES_FILE = Path(__file__).with_name("gates.yaml")


class Gate(BaseModel):
    """The lowest value a metric may have and how far it may fall under the baseline."""

    minimum: float
    max_drop: float
    enforced: bool


@dataclass(frozen=True)
class Failure:
    """A missed gate; only an enforced one blocks a merge."""

    message: str
    enforced: bool


# The gates of every suite, by metric.
def load_gates() -> dict[str, dict[str, Gate]]:
    suites = yaml.safe_load(GATES_FILE.read_text(encoding="utf-8"))
    return {
        suite: {metric: Gate(**values) for metric, values in gates.items()}
        for suite, gates in suites.items()
    }


# Every gate these overall values, and their change against the baseline, miss.
def check(gates: dict[str, Gate], now: dict, delta: dict) -> list[Failure]:
    failures = []
    for metric, gate in gates.items():
        if now[metric] < gate.minimum:
            message = f"{metric} is {now[metric]:.3f}, under {gate.minimum:.2f}"
            failures.append(Failure(message, gate.enforced))
        if delta.get(metric, 0) < -gate.max_drop:
            message = f"{metric} dropped {-delta[metric] * 100:.1f} points"
            failures.append(Failure(message, gate.enforced))
    return failures
