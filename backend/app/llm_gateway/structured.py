"""Structured output: ask for JSON, check it with Pydantic, retry once, then signal fallback."""

import re
import time
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.llm_gateway.gateway import complete, elapsed_ms, log_call
from app.llm_gateway.models import ChatMessage, Tier, Usage

FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)
RETRY_PROMPT = (
    "Your reply was not valid for the required JSON format: {problem}. "
    "Reply again with only the corrected JSON."
)
ATTEMPTS = 2  # the first try plus one retry (AGENTS.md section 3c)


# The outcome of parse(): the value if valid, else None and outcome "invalid" (use the fallback).
@dataclass
class ParseResult[T: BaseModel]:
    value: T | None
    outcome: Literal["ok", "invalid"]
    attempts: int


# Models often wrap JSON in a markdown fence; remove it before parsing.
def strip_fence(text: str) -> str:
    match = FENCE.match(text.strip())
    return match.group(1) if match else text.strip()


# Short, readable list of what is wrong, e.g. "reason: Field required".
def describe(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, e['loc'])) or 'reply'}: {e['msg']}" for e in error.errors()
    )


# Ask the model for JSON matching `schema`; never raises for bad output, only for a dead provider.
async def parse[T: BaseModel](
    messages: list[ChatMessage],
    schema: type[T],
    *,
    tier: Tier = "main",
    prompt_name: str = "adhoc",
    prompt_version: str = "-",
) -> ParseResult[T]:
    started = time.monotonic()
    conversation = list(messages)
    result = ParseResult[T](value=None, outcome="invalid", attempts=ATTEMPTS)
    for attempt in range(1, ATTEMPTS + 1):
        completion = await complete(
            conversation, tier=tier, prompt_name=prompt_name, prompt_version=prompt_version
        )
        try:
            value = schema.model_validate_json(strip_fence(completion.text))
        except ValidationError as error:
            retry = RETRY_PROMPT.format(problem=describe(error))
            conversation += [
                ChatMessage(role="assistant", content=completion.text),
                ChatMessage(role="user", content=retry),
            ]
            continue
        result = ParseResult[T](value=value, outcome="ok", attempts=attempt)
        break
    log_call(
        kind="parse",
        prompt=(prompt_name, prompt_version),
        provider=completion.provider,
        model=completion.model,
        usage=Usage(),
        ms=elapsed_ms(started),
        outcome=result.outcome,
    )
    return result
