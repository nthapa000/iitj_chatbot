"""Reading `gates.yaml` and saying which gates a run misses (EVALS section 6)."""

from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel

GATES_FILE = Path(__file__).with_name("gates.yaml")


class Gate(BaseModel):
    """The bounds of a metric and how far it may fall under the baseline."""

    minimum: float | None = None
    maximum: float | None = None  # for metrics where less is better
    max_drop: float | None = None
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


# What a value and its change against the baseline break.
def missed(metric: str, gate: Gate, value: float, change: float) -> list[str]:
    messages = []
    if gate.minimum is not None and value < gate.minimum:
        messages.append(f"{metric} is {value:.3f}, under {gate.minimum:.2f}")
    if gate.maximum is not None and value > gate.maximum:
        messages.append(f"{metric} is {value:.3f}, over {gate.maximum:.2f}")
    if gate.max_drop is not None and change < -gate.max_drop:
        messages.append(f"{metric} dropped {-change * 100:.1f} points")
    return messages


# Every gate these overall values miss; what was not measured has not passed.
def check(gates: dict[str, Gate], now: dict, delta: dict) -> list[Failure]:
    failures = []
    for metric, gate in gates.items():
        value = now.get(metric)
        messages = [f"{metric} was not measured"]
        if value is not None:
            messages = missed(metric, gate, value, delta.get(metric, 0))
        failures += [Failure(message, gate.enforced) for message in messages]
    return failures
