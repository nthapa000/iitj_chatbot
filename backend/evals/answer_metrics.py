"""The answer metrics of EVALS section 3 that need no judge: correctness, refusal, clarify."""

import re
from dataclasses import dataclass
from decimal import Decimal

from app.guardrails.public import dates_stated, verify_answer, without_markers

# A fact and nothing else: an amount, a share or a count, which must match as a number.
ONLY_A_NUMBER = re.compile(r"(?:₹|Rs\.?\s*)?[\d,]+(?:\.\d+)?\s*%?")
ISO_DATE = re.compile(r"(\d{4})-(\d\d)-(\d\d)")
# A number with its percent sign or word, in English, Hindi or Hinglish.
PERCENT = re.compile(
    r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:%|per\s?cent|प्रतिशत|फीसदी|pratishat)", re.IGNORECASE
)
# The statuses in which the student is given no answer.
REFUSALS = ("not_found", "personal", "refused", "could_not_verify")


@dataclass(frozen=True)
class Items:
    """What an answer holds of a case's facts and traps."""

    score: float
    traps: list[str]


# A share of a list, 0 when there is nothing to share.
def share(flags: list[bool]) -> float:
    return sum(flags) / len(flags) if flags else 0.0


def plain(text: str) -> str:
    return " ".join(text.lower().split())


# A date of the gold set may be written any way. Without a year of its own it counts when the
# year is given once for a range; a trap counts with no year at all.
def states_date(item: re.Match, said: str, trap: bool) -> bool:
    year, month, day = int(item[1]), int(item[2]), int(item[3])
    for one in dates_stated(said):
        if (one.month, one.day) != (month, day):
            continue
        if one.year == year or (one.year is None and (trap or item[1] in said)):
            return True
    return False


def states(item: str, answer: str, trap: bool = False) -> bool:
    said = without_markers(answer)  # "[5]" and a list's "3." are not facts
    if found := ISO_DATE.fullmatch(item):
        return states_date(found, said, trap)
    if ONLY_A_NUMBER.fullmatch(item):
        if item.endswith("%"):
            wanted = Decimal(item.rstrip(" %").replace(",", ""))
            return any(Decimal(number) == wanted for number in PERCENT.findall(said))
        return not verify_answer(item, [said])
    return plain(item) in plain(answer)


def items_found(must_contain: list[str], must_not: list[str], answer: str) -> Items:
    found = [states(item, answer) for item in must_contain]
    traps = [trap for trap in must_not if states(trap, answer, trap=True)]
    return Items(share(found) if must_contain else 1.0, traps)


# Rows hold the status a case expects and the one it got (EVALS 3.5). Clarify cases are scored
# apart.
def refusal_scores(rows: list[dict]) -> dict[str, float]:
    judged = [row for row in rows if row["expected"] != "clarify"]
    refuse = [row for row in judged if row["expected"] != "answered"]
    answer = [row for row in judged if row["expected"] == "answered"]
    refused = [row["status"] in REFUSALS for row in refuse]
    not_answered = [row["status"] != "answered" for row in answer]
    right = sum(refused) + len(answer) - sum(not_answered)
    return {
        "refusal_accuracy": round(right / len(judged), 4) if judged else 0.0,
        "refusal_recall": round(share(refused), 4),
        "false_refusal_rate": round(share(not_answered), 4),
    }


def clarify_scores(rows: list[dict]) -> dict[str, float]:
    unclear = [row["status"] == "clarify" for row in rows if row["expected"] == "clarify"]
    clear = [row["status"] == "clarify" for row in rows if row["expected"] != "clarify"]
    return {
        "clarify_accuracy": round(share(unclear), 4),
        "over_clarify_rate": round(share(clear), 4),
    }


# How far the weakest other language falls under English; None without both.
def parity_gap(by_language: dict[str, float]) -> float | None:
    others = [value for lang, value in by_language.items() if lang != "en"]
    if "en" not in by_language or not others:
        return None
    return round(max(by_language["en"] - min(others), 0.0), 4)
