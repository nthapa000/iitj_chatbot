"""Traces: one span for each stage of a question and of a job (DESIGN section 18, C16).

Two destinations: stage spans go to any OpenTelemetry collector, and model spans (what was asked
and said, masked) only to Langfuse. Nothing is sent unless its address is set, and a span never
holds what a student wrote or the words of an error.
"""

import asyncio
import base64
import os
from collections.abc import Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager

import requests
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from opentelemetry.trace import Span
from opentelemetry.util.re import parse_env_headers

from app.config import Settings
from app.shared.request_id import get_request_id

EXPORT_TIMEOUT_SECONDS = 2
FLUSH_MILLIS = 2000
NOWHERE = trace.NoOpTracerProvider()
# A span that fails keeps the kind of the error only: its message may quote a student.
QUIET = {"record_exception": False, "set_status_on_exception": False}

# Set by `use_exporters`; None means nothing is sent.
providers: dict[str, TracerProvider | None] = {"stages": None, "models": None}
Target = tuple[str, dict[str, str]]
# Sending has one thread of its own: a collector that does not answer must not fill the loop's
# threads, which new Redis, Postgres and model connections need too.
SENDER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="telemetry")
sending: dict[str, Future | None] = {"now": None}


# Send each kind of span to its exporter; called with nothing, it stops both.
def use_exporters(
    stages: SpanExporter | None = None,
    models: SpanExporter | None = None,
    processor: type = SimpleSpanProcessor,
) -> None:
    resource = Resource.create({"service.name": Settings().otel_service_name})
    for name, exporter in (("stages", stages), ("models", models)):
        # Stages are numbered whenever models are traced, so that one question stays one trace.
        traced = exporter or (name == "stages" and models)
        providers[name] = TracerProvider(resource=resource) if traced else None
        if exporter:
            providers[name].add_span_processor(processor(exporter))


# "name=value,name=value" as OpenTelemetry writes headers: spaces and URL codes are removed.
def _header_pairs(typed: str) -> dict[str, str]:
    # The SDK logs an item it cannot read, and it may be a key, so items without "=" go first.
    kept = ",".join(item.strip() for item in typed.split(",") if "=" in item)
    return dict(parse_env_headers(kept, liberal=True))


# Where stage spans go: the collector of OTEL_EXPORTER_OTLP_ENDPOINT, if one is set.
def stage_target(settings: Settings) -> Target | None:
    if not (base := settings.otel_exporter_otlp_endpoint):
        return None
    headers = _header_pairs(settings.otel_exporter_otlp_headers.get_secret_value())
    return f"{base.strip().rstrip('/')}/v1/traces", headers


# Where model spans go: Langfuse, only when its address and both keys are set.
def model_target(settings: Settings) -> Target | None:
    host, public = settings.langfuse_host.strip(), settings.langfuse_public_key.strip()
    secret = settings.langfuse_secret_key.get_secret_value().strip()
    if not (host and public and secret):
        return None
    pair = base64.b64encode(f"{public}:{secret}".encode()).decode()
    headers = {"Authorization": f"Basic {pair}", "x-langfuse-ingestion-version": "4"}
    return f"{host.rstrip('/')}/api/public/otel/v1/traces", headers


class OwnHeadersOnly(requests.Session):
    """The SDK adds OTEL_EXPORTER_OTLP_HEADERS to every exporter. This session takes them off
    again, so that the collector's key never reaches Langfuse."""

    def __init__(self, own: Iterable[str]) -> None:
        super().__init__()
        typed = os.environ.get("OTEL_EXPORTER_OTLP_TRACES_HEADERS") or os.environ.get(
            "OTEL_EXPORTER_OTLP_HEADERS", ""
        )
        self.foreign = set(_header_pairs(typed)) - {name.lower() for name in own}

    def send(self, request: requests.PreparedRequest, **kwargs) -> requests.Response:
        for name in self.foreign:
            request.headers.pop(name, None)
        return super().send(request, **kwargs)


def _exporter(to: Target, session: requests.Session | None = None) -> OTLPSpanExporter:
    url, headers = to
    return OTLPSpanExporter(
        endpoint=url, headers=headers, timeout=EXPORT_TIMEOUT_SECONDS, session=session
    )


# Called once by the API and the worker at start-up. Spans are sent in the background.
def configure_telemetry() -> None:
    settings = Settings()
    stages, models = stage_target(settings), model_target(settings)
    use_exporters(
        _exporter(stages) if stages else None,
        _exporter(models, OwnHeadersOnly(models[1])) if models else None,
        processor=BatchSpanProcessor,
    )


def _tracer(kind: str) -> trace.Tracer:
    return (providers[kind] or NOWHERE).get_tracer("askiitj")


@contextmanager
def _traced(kind: str, name: str, attributes: dict) -> Iterator[Span]:
    with _tracer(kind).start_as_current_span(name, attributes=attributes, **QUIET) as current:
        try:
            yield current
        except BaseException as error:
            current.set_attribute("error_type", type(error).__name__)
            raise


# One stage of the work, under whatever span is current.
def span(name: str, **attributes: str | int) -> Iterator[Span]:
    return _traced("stages", name, {"request_id": get_request_id(), **attributes})


# One call to a model, for Langfuse.
def model_span(name: str) -> Iterator[Span]:
    return _traced("models", name, {"request_id": get_request_id()})


# A span that outlives one block, such as a whole question; the caller ends it.
def start_span(name: str) -> Span:
    return _tracer("stages").start_span(name, attributes={"request_id": get_request_id()})


# Make that span the parent of what is traced inside.
def within(current: Span):
    return trace.use_span(current, end_on_exit=False, **QUIET)


def _send_waiting() -> None:
    for provider in providers.values():
        if provider:
            provider.force_flush()


# A serverless instance may be frozen after it has answered, so what is waiting is sent now.
# The request waits FLUSH_MILLIS at most: the SDK's own flush has no time limit.
async def flush_telemetry() -> None:
    if not any(providers.values()):
        return
    if sending["now"] is None or sending["now"].done():
        sending["now"] = SENDER.submit(_send_waiting)
    await asyncio.wait([asyncio.wrap_future(sending["now"])], timeout=FLUSH_MILLIS / 1000)
