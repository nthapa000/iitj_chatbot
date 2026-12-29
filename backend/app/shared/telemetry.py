"""Traces: one span for each stage of a question and of a job (DESIGN section 18, C16).

Two destinations: stage spans go to any OpenTelemetry collector, and model spans (what was asked
and said, masked) only to Langfuse. Nothing is sent unless its address is set, and a span never
holds what a student wrote or the words of an error.
"""

import asyncio
import base64
from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter
from opentelemetry.trace import Span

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


# Send each kind of span to its exporter; called with nothing, it stops both.
def use_exporters(
    stages: SpanExporter | None = None,
    models: SpanExporter | None = None,
    processor: type = SimpleSpanProcessor,
) -> None:
    resource = Resource.create({"service.name": Settings().otel_service_name})
    for name, exporter in (("stages", stages), ("models", models)):
        providers[name] = TracerProvider(resource=resource) if exporter else None
        if exporter:
            providers[name].add_span_processor(processor(exporter))


# Where stage spans go: the collector of OTEL_EXPORTER_OTLP_ENDPOINT, if one is set.
def stage_target(settings: Settings) -> Target | None:
    if not (base := settings.otel_exporter_otlp_endpoint):
        return None
    typed = settings.otel_exporter_otlp_headers.get_secret_value()
    pairs = (item.split("=", 1) for item in typed.split(",") if "=" in item)
    return f"{base.rstrip('/')}/v1/traces", {name.strip(): value for name, value in pairs}


# Where model spans go: Langfuse, only when its address and both keys are set.
def model_target(settings: Settings) -> Target | None:
    host, public = settings.langfuse_host, settings.langfuse_public_key
    secret = settings.langfuse_secret_key.get_secret_value()
    if not (host and public and secret):
        return None
    pair = base64.b64encode(f"{public}:{secret}".encode()).decode()
    headers = {"Authorization": f"Basic {pair}", "x-langfuse-ingestion-version": "4"}
    return f"{host.rstrip('/')}/api/public/otel/v1/traces", headers


# Called once by the API and the worker at start-up. Spans are sent in the background.
def configure_telemetry() -> None:
    settings = Settings()
    exporters = [
        OTLPSpanExporter(endpoint=to[0], headers=to[1], timeout=EXPORT_TIMEOUT_SECONDS)
        if to
        else None
        for to in (stage_target(settings), model_target(settings))
    ]
    use_exporters(*exporters, processor=BatchSpanProcessor)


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


# A serverless instance may be frozen after it has answered, so what is waiting is sent now.
async def flush_telemetry() -> None:
    for provider in providers.values():
        if provider:
            await asyncio.to_thread(provider.force_flush, FLUSH_MILLIS)
