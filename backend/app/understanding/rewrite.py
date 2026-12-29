"""The one model call of understanding: rewrite a chat message into a standalone question."""

from typing import Literal

from pydantic import BaseModel, Field

from app.llm_gateway.public import ChatMessage, load_prompt, parse
from app.memory.public import Turn
from app.shared.public import AppError
from app.understanding.intent import Intent

Lang = Literal["en", "hi", "hi-Latn"]


class RewriteOutput(BaseModel):
    """What the small model returns (DESIGN section 12)."""

    standalone: str = Field(min_length=1, max_length=500)
    lang: Lang = "en"
    intent: Intent
    filters: dict[str, str | int] = {}
    cohort_override: bool = False
    keywords: list[str] = []
    needs_clarification: bool = False


# The model's reading of the message, or None when it gave no usable one.
async def rewrite(message: str, turns: list[Turn], summary: str) -> RewriteOutput | None:
    chat = "\n".join(f"Student: {turn.question}\nAssistant: {turn.answer}" for turn in turns)
    prompt = load_prompt("rewrite", "rewrite", 1)
    content = prompt.render(summary=summary, turns=chat, message=message)
    try:
        result = await parse(
            [ChatMessage(role="user", content=content)],
            RewriteOutput,
            tier=prompt.tier,
            prompt_name="rewrite",
            prompt_version="v1",
        )
    except AppError:
        return None
    return result.value
