"""Ask the model, and let through only an answer that can be checked (C11, G1, G9).

The whole reply is read before any of it is shown, so that a withheld answer was never on the
screen (DESIGN section 8.2). Its citations must exist, and every number and date in it must stand
in a cited passage or in what code itself told the model.
"""

import logging
import re
from dataclasses import dataclass, field, replace

from app.generation.messages import say
from app.guardrails.public import verify_answer
from app.llm_gateway.public import ChatMessage, complete
from app.shared.public import AppError, ErrorCode, span

log = logging.getLogger("askiitj.chat")

NOT_FOUND = "NOT_FOUND"
# "[2]", "[1, 2]" and "[1-3]".
CITATION = re.compile(r"\[\s*(\d+(?:\s*[,–-]\s*\d+)*)\s*\]")
LONGEST_RANGE = 20  # a prompt never holds more passages


@dataclass(frozen=True)
class Source:
    """What one passage of the prompt states: its words, and when its document was published."""

    text: str
    published: str = ""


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
    verified: bool = False
    draft: str | None = None  # a withheld reply, for review only


# The passage numbers a text cites, each once, in the order they appear.
def cited_numbers(words: str) -> list[int]:
    parts = (part for group in CITATION.findall(words) for part in group.split(","))
    return list(dict.fromkeys(number for part in parts for number in numbers_of(part)))


# "2" is one passage, "1-3" three of them.
def numbers_of(part: str) -> list[int]:
    ends = [int(end) for end in re.findall(r"\d+", part)]
    first, last = ends[0], ends[-1]
    if 0 <= last - first < LONGEST_RANGE:
        return list(range(first, last + 1))
    return ends


# Every passage is listed when the text itself cannot be shown.
def withheld(reason: str, lang: str, passages: int, draft: str | None = None) -> Written:
    everything = list(range(1, passages + 1))
    return Written("could_not_verify", say(reason, lang), everything, draft=draft)


# No model is asked: the passages are listed and nothing is written (degradation level 4).
def search_only(lang: str, passages: int) -> Written:
    return withheld("no_model", lang, passages)


# An answer from the passages of the prompt: `sources` is what each one states, in their order,
# and `given` what code knows about the student and their rules.
async def write_answer(
    messages: list[ChatMessage],
    sources: list[Source],
    given: str,
    lang: str,
    spare_first: bool = False,
) -> Written:
    call = {"prompt_name": "answer", "prompt_version": "v1", "spare_first": spare_first}
    try:
        reply = await complete(messages, **call)
    except AppError as error:
        if error.code not in (ErrorCode.UPSTREAM_UNAVAILABLE, ErrorCode.BUDGET_EXCEEDED):
            raise
        return withheld("no_model", lang, len(sources))
    used = {"in": reply.tokens_in, "out": reply.tokens_out, "cached": reply.cached_tokens}
    with span("verify"):
        written = judge(reply.text.strip(), sources, given, lang)
    return replace(written, model=reply.model, tokens=used, cost_usd=reply.cost_usd)


# What may be shown of a model's reply.
def judge(words: str, sources: list[Source], given: str, lang: str) -> Written:
    if words.upper().startswith(NOT_FOUND):
        return Written("not_found", "", [])
    cited = cited_numbers(words)
    if not cited or not all(1 <= number <= len(sources) for number in cited):
        return withheld("unchecked", lang, len(sources), words)
    used = [sources[number - 1] for number in cited]
    dated = [*(source.published for source in used), given]
    missing = verify_answer(words, [source.text for source in used], dated)
    if missing:
        # Numbers and dates only, never the text.
        log.info("unverified answer", extra={"unsupported": missing})
        return withheld("unchecked", lang, len(sources), words)
    return Written("answered", words, cited, verified=True)
