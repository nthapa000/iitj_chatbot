"""The only part of `llm_gateway` other modules may import (enforced by import-linter)."""

from app.llm_gateway.budget import keep_apart as keep_spend_apart
from app.llm_gateway.budget import spent as spent_today
from app.llm_gateway.gateway import chat_health, complete, embed, rerank, stream
from app.llm_gateway.models import ChatMessage, Completion, Tier
from app.llm_gateway.prompts import Prompt, PromptError, load_prompt
from app.llm_gateway.structured import ParseResult, parse

__all__ = [
    "ChatMessage",
    "Completion",
    "ParseResult",
    "Prompt",
    "PromptError",
    "Tier",
    "chat_health",
    "complete",
    "embed",
    "keep_spend_apart",
    "load_prompt",
    "parse",
    "rerank",
    "spent_today",
    "stream",
]
