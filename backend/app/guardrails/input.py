"""The first thing that happens to a message: mask it, then decide whether to go on (C12)."""

from dataclasses import dataclass

from app.guardrails.injection import tries_to_break_rules
from app.guardrails.safety import safety_signal
from app.shared.public import mask


@dataclass(frozen=True)
class Guarded:
    """The message as the rest of the pipeline may see it, and why to stop, if at all."""

    text: str
    signal: str | None  # "distress", "abuse" or "injection"


# A student in trouble comes first: that reply must not be lost to another rule.
def guard_input(message: str) -> Guarded:
    text = mask(message)
    signal = safety_signal(text) or ("injection" if tries_to_break_rules(text) else None)
    return Guarded(text, signal)
