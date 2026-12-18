"""Data types shared by the gateway and its callers."""

from typing import Literal

from pydantic import BaseModel

Tier = Literal["main", "small", "judge"]


# One chat message, as every provider expects it.
class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


# Token counts a provider reports for one call (cached tokens are optional, default 0).
class Usage(BaseModel):
    tokens_in: int = 0
    tokens_out: int = 0
    cached_tokens: int = 0


# What `complete()` returns: the text plus everything needed to audit the call.
class Completion(BaseModel):
    text: str
    model: str
    provider: str
    tokens_in: int
    tokens_out: int
    cached_tokens: int = 0
    latency_ms: int
    cost_usd: float
    outcome: str = "ok"
