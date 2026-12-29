"""Ask the model, and let through only an answer whose citations exist (C11, G9).

The whole reply is read before any of it is shown, so that a withheld answer was never on the
screen (DESIGN section 8.2). The number and date check joins here in PR 5.3.
"""

import re
from dataclasses import dataclass, field, replace

from app.generation.messages import say
from app.llm_gateway.public import ChatMessage, complete
from app.shared.public import AppError, ErrorCode

NOT_FOUND = "NOT_FOUND"
# "[2]" and also "[1, 2]".
CITATION = re.compile(r"\[\s*(\d+(?:\s*,\s*\d+)*)\s*\]")


@dataclass(frozen=True)
class Written:
    """What the student may be shown, and the numbers of the passages to list under it."""

    status: str  # answered, not_found or could_not_verify
    text: str
    cited: list[int]
    # What wrote it, for the message log; nothing when no model answered.
    model: str | None = None
    tokens: dict = field(default_factory=dict)
    cost_usd: float = 0.0


# The passage numbers a text cites, each once, in the order they appear.
def cited_numbers(words: str) -> list[int]:
    groups = CITATION.findall(words)
    return list(dict.fromkeys(int(number) for group in groups for number in group.split(",")))


# Every passage is listed when the text itself cannot be shown.
def withheld(reason: str, lang: str, passages: int) -> Written:
    return Written("could_not_verify", say(reason, lang), list(range(1, passages + 1)))


# An answer from these passages; `passages` says how many the prompt holds.
async def write_answer(messages: list[ChatMessage], passages: int, lang: str) -> Written:
    try:
        reply = await complete(messages, prompt_name="answer", prompt_version="v1")
    except AppError as error:
        if error.code not in (ErrorCode.UPSTREAM_UNAVAILABLE, ErrorCode.BUDGET_EXCEEDED):
            raise
        return withheld("no_model", lang, passages)
    used = {"in": reply.tokens_in, "out": reply.tokens_out, "cached": reply.cached_tokens}
    written = judge(reply.text.strip(), passages, lang)
    return replace(written, model=reply.model, tokens=used, cost_usd=reply.cost_usd)


# What may be shown of a model's reply.
def judge(words: str, passages: int, lang: str) -> Written:
    if words.upper().startswith(NOT_FOUND):
        return Written("not_found", "", [])
    cited = cited_numbers(words)
    if not cited or not all(1 <= number <= passages for number in cited):
        return withheld("unchecked", lang, passages)
    return Written("answered", words, cited)
