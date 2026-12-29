"""The one place every model call passes through: masking, model choice, cost and call log."""

import logging
import time
from collections.abc import AsyncIterator
from functools import lru_cache

from app.config import Settings
from app.llm_gateway import budget
from app.llm_gateway.breaker import Breaker
from app.llm_gateway.models import ChatMessage, Completion, Tier, Usage
from app.llm_gateway.openai_compat import OpenAICompatProvider
from app.llm_gateway.providers import DownProvider, FakeProvider, Provider, unavailable
from app.llm_gateway.rerankers import VENDORS, HostedReranker
from app.llm_gateway.tracing import note_generation, note_rerank
from app.shared.public import AppError, mask, model_span, span

logger = logging.getLogger("askiitj.llm")

# Passages sent to the embedding service in one request.
EMBED_BATCH = 64
# Stand-ins whose calls cost nothing.
FREE_PROVIDERS = ("fake", "down")
# One per role and model (main, fallback), for the life of the process.
breakers: dict[str, Breaker] = {}


# Build the real provider from settings; a missing base URL is a configuration error.
def make_openai_compat() -> OpenAICompatProvider:
    settings = get_settings()
    if not settings.llm_base_url:
        raise ValueError("LLM_PROVIDER=openai_compat needs LLM_BASE_URL (and LLM_API_KEY).")
    return OpenAICompatProvider(
        settings.llm_base_url, settings.llm_api_key.get_secret_value(), settings.llm_timeout_seconds
    )


PROVIDERS = {"fake": FakeProvider, "down": DownProvider, "openai_compat": make_openai_compat}


# Settings are read once per process; tests clear this cache after changing the environment.
@lru_cache
def get_settings() -> Settings:
    return Settings()


# One provider object per name; an unknown name is a configuration error, not a silent fallback.
@lru_cache
def get_provider(name: str) -> Provider:
    if name not in PROVIDERS:
        raise ValueError(f"Unknown model provider '{name}'. Use one of: {', '.join(PROVIDERS)}.")
    return PROVIDERS[name]()


# Model names come from settings (DESIGN section 20), never from code.
def model_for(tier: Tier) -> str:
    settings = get_settings()
    return {
        "main": settings.llm_model,
        "small": settings.llm_model_small,
        "judge": settings.eval_judge_model,
    }[tier]


# Mask personal data in every message before any provider sees it (G6).
def mask_messages(messages: list[ChatMessage]) -> list[ChatMessage]:
    return [ChatMessage(role=m.role, content=mask(m.content)) for m in messages]


# Cost in USD from the token prices in settings.
def cost_of(usage: Usage) -> float:
    settings = get_settings()
    cost = usage.tokens_in * settings.llm_price_in_usd_per_m + usage.tokens_out * (
        settings.llm_price_out_usd_per_m
    )
    return round(cost / 1_000_000, 8)


# Whole milliseconds since `started` (a time.monotonic() value).
def elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


# One log line per call: prompt, model, tokens, cost, latency, outcome. Never the message text.
def log_call(
    *,
    kind: str,
    prompt: tuple[str, str],
    provider: str,
    model: str,
    usage: Usage,
    ms: int,
    outcome: str,
    cost_usd: float | None = None,
) -> None:
    logger.info(
        "model call",
        extra={
            "kind": kind,
            "prompt_name": prompt[0],
            "prompt_version": prompt[1],
            "provider": provider,
            "model": model,
            "tokens_in": usage.tokens_in,
            "tokens_out": usage.tokens_out,
            "cached_tokens": usage.cached_tokens,
            "cost_usd": cost_of(usage) if cost_usd is None else cost_usd,
            "latency_ms": ms,
            "outcome": outcome,
        },
    )


# The fallback chat service has its own address and key.
@lru_cache
def get_fallback_provider(name: str) -> Provider:
    if name != "openai_compat":
        return get_provider(name)
    settings = get_settings()
    if not settings.llm_fallback_base_url:
        raise ValueError("LLM_FALLBACK_PROVIDER=openai_compat needs LLM_FALLBACK_BASE_URL.")
    key = settings.llm_fallback_api_key.get_secret_value()
    url = settings.llm_fallback_base_url
    return OpenAICompatProvider(url, key, settings.llm_timeout_seconds)


# The services to try for a chat call, as (role, provider, model). "fake", the default of
# LLM_FALLBACK_PROVIDER, means there is no fallback.
def chat_routes(tier: Tier) -> list[tuple[str, Provider, str]]:
    settings = get_settings()
    # The judge has its own service and never a fallback, so that one run has one judge.
    if tier == "judge":
        return [("judge", get_provider(settings.eval_judge_provider), model_for(tier))]
    routes = [("main", get_provider(settings.llm_provider), model_for(tier))]
    spare = settings.llm_fallback_provider
    if spare and spare != "fake":
        routes.append(("fallback", get_fallback_provider(spare), settings.llm_fallback_model))
    return routes


# The small and the main model share a service but fail on their own.
def breaker_of(role: str, model: str) -> Breaker:
    return breakers.setdefault(f"{role}:{model}", Breaker())


# Count a call's cost against the day, unless the provider is a stand-in.
async def charge(provider: Provider, usage: Usage) -> None:
    if provider.name not in FREE_PROVIDERS:
        await budget.add(cost_of(usage))


# One service's answer, or None when it cannot give one.
async def attempt(
    route: tuple[str, Provider, str],
    messages: list[ChatMessage],
    prompt: tuple[str, str],
    max_tokens: int,
) -> Completion | None:
    role, provider, model = route
    started = time.monotonic()
    called = {"kind": "chat", "prompt": prompt, "provider": provider.name, "model": model}
    try:
        with span("llm", model=model), model_span("llm") as generation:
            text, usage = await provider.complete(messages, model, max_tokens)
            made = {"prompt": prompt, "model": model, "messages": messages, "output": text}
            note_generation(generation, **made, usage=usage, cost_usd=cost_of(usage))
    except AppError:
        breaker_of(role, model).record(False)
        log_call(**called, usage=Usage(), ms=elapsed_ms(started), outcome="error")
        return None
    breaker_of(role, model).record(True)
    await charge(provider, usage)
    ms = elapsed_ms(started)
    outcome = "fallback" if role == "fallback" else "ok"
    log_call(**called, usage=usage, ms=ms, outcome=outcome)
    return Completion(
        text=text,
        model=model,
        provider=provider.name,
        latency_ms=ms,
        cost_usd=cost_of(usage),
        outcome=outcome,
        **usage.model_dump(),
    )


# Stand-ins cost nothing, so they are not held back by the budget.
async def check_budget(providers: list[Provider]) -> None:
    if any(provider.name not in FREE_PROVIDERS for provider in providers):
        await budget.check(get_settings().llm_daily_budget_usd)


# The share of today's budget that is spent, and whether the main answer model is being left
# alone. Stand-ins cost nothing.
async def chat_health() -> tuple[float, bool]:
    settings = get_settings()
    named = (settings.llm_provider, settings.llm_fallback_provider)
    paid = any(name and name not in FREE_PROVIDERS for name in named)
    limit = settings.llm_daily_budget_usd
    share = 0.0 if not paid else await budget.spent() / limit if limit > 0 else 1.0
    return share, breaker_of("main", model_for("main")).is_open()


# Ask the chat model for a full answer: the main service, else the fallback; `spare_first` turns
# that order round.
async def complete(
    messages: list[ChatMessage],
    *,
    tier: Tier = "main",
    prompt_name: str = "adhoc",
    prompt_version: str = "-",
    max_tokens: int | None = None,
    spare_first: bool = False,
) -> Completion:
    settings = get_settings()
    routes = chat_routes(tier)
    if spare_first:
        routes.reverse()
    await check_budget([provider for _, provider, _ in routes])
    masked = mask_messages(messages)
    for route in routes:
        role, _, model = route
        if not breaker_of(role, model).allows():
            continue
        limit = max_tokens or settings.llm_max_output_tokens
        if found := await attempt(route, masked, (prompt_name, prompt_version), limit):
            return found
    raise unavailable()


# Stream the answer token by token; the call is logged once, when the stream ends.
async def stream(
    messages: list[ChatMessage],
    *,
    tier: Tier = "main",
    prompt_name: str = "adhoc",
    prompt_version: str = "-",
    max_tokens: int | None = None,
) -> AsyncIterator[str]:
    settings = get_settings()
    provider = get_provider(settings.llm_provider)
    model = model_for(tier)
    await check_budget([provider])
    started = time.monotonic()
    usage, outcome = Usage(), "aborted"
    try:
        async for piece in provider.stream(
            mask_messages(messages), model, max_tokens or settings.llm_max_output_tokens
        ):
            if isinstance(piece, Usage):
                usage = piece
            else:
                yield piece
        outcome = "ok"
        await charge(provider, usage)
    except AppError:
        outcome = "error"
        raise
    finally:
        log_call(
            kind="chat",
            prompt=(prompt_name, prompt_version),
            provider=provider.name,
            model=model,
            usage=usage,
            ms=elapsed_ms(started),
            outcome=outcome,
        )


# The embedding service has its own address and key, apart from the chat model's.
@lru_cache
def get_embed_provider(name: str) -> Provider:
    if name != "openai_compat":
        return get_provider(name)
    settings = get_settings()
    if not settings.embed_base_url:
        raise ValueError("EMBED_PROVIDER=openai_compat needs EMBED_BASE_URL (and EMBED_API_KEY).")
    key = settings.embed_api_key.get_secret_value()
    return OpenAICompatProvider(settings.embed_base_url, key, settings.llm_timeout_seconds)


# Turn texts into vectors, masked first and sent a batch at a time.
async def embed(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    provider = get_embed_provider(settings.embed_provider)
    model, dim = settings.embed_model, settings.embed_dim
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH):
        batch = [mask(text) for text in texts[start : start + EMBED_BATCH]]
        started = time.monotonic()
        with span("embed", model=model, texts=len(batch)):
            found, tokens = await provider.embed(batch, model, dim)
        vectors += found
        log_call(
            kind="embed",
            prompt=("embed", "-"),
            provider=provider.name,
            model=model,
            usage=Usage(tokens_in=tokens),
            ms=elapsed_ms(started),
            outcome="ok",
            cost_usd=0.0,
        )
    return vectors


# The reranking service has its own address and key, like the embedding one.
@lru_cache
def get_rerank_provider(name: str):
    if name not in VENDORS:
        return get_provider(name)
    settings = get_settings()
    key = settings.rerank_api_key.get_secret_value()
    if not settings.rerank_base_url or not key:
        raise ValueError(f"RERANK_PROVIDER={name} needs RERANK_BASE_URL and RERANK_API_KEY.")
    return HostedReranker(name, settings.rerank_base_url, key, settings.rerank_model)


# Score passages for a query (masked first). Raises UPSTREAM_UNAVAILABLE; the caller then keeps
# the order it has.
async def rerank(query: str, passages: list[str]) -> list[float]:
    settings = get_settings()
    provider = get_rerank_provider(settings.rerank_provider)
    started = time.monotonic()
    outcome = "fallback"
    try:
        masked, model = mask(query), settings.rerank_model
        with span("rerank", model=model), model_span("rerank") as current:
            scores = await provider.rerank(masked, [mask(passage) for passage in passages])
            note_rerank(current, model, masked, scores)
        outcome = "ok"
        return scores
    finally:
        log_call(
            kind="rerank",
            prompt=("rerank", "-"),
            provider=provider.name,
            model=settings.rerank_model,
            usage=Usage(),
            ms=elapsed_ms(started),
            outcome=outcome,
        )
