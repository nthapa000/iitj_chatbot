"""Traces go out only when an address is set (DESIGN section 18, PR 8.1)."""

import asyncio
import base64
import threading
import time

import pytest
import requests
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import main
from app.config import Settings
from app.shared import telemetry
from app.shared.telemetry import model_span, model_target, span, stage_target


# Whatever a test switches on is switched off again.
@pytest.fixture(autouse=True)
def switched_off():
    yield
    telemetry.use_exporters()


def test_without_an_address_nothing_is_sent_and_spans_cost_nothing() -> None:
    assert stage_target(Settings()) is None and model_target(Settings()) is None

    with span("understand") as current:
        assert not current.is_recording()


def test_the_stage_traces_go_to_the_collector_with_its_headers(monkeypatch) -> None:
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector:4318/")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_HEADERS", "x-team=a,authorization=Bearer k=v")

    url, headers = stage_target(Settings())

    assert url == "http://collector:4318/v1/traces"
    assert headers == {"x-team": "a", "authorization": "Bearer k=v"}


def test_model_traces_go_to_langfuse_only_with_both_keys(monkeypatch) -> None:
    monkeypatch.setenv("LANGFUSE_HOST", "https://cloud.langfuse.com")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "public-placeholder")
    assert model_target(Settings()) is None

    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "secret-placeholder")
    url, headers = model_target(Settings())

    pair = base64.b64encode(b"public-placeholder:secret-placeholder").decode()
    assert url == "https://cloud.langfuse.com/api/public/otel/v1/traces"
    assert headers["Authorization"] == f"Basic {pair}"


def test_spaces_and_url_codes_are_removed_from_what_was_typed(monkeypatch) -> None:
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector:4318")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_HEADERS", "x-team= a \n,authorization=Basic%20abc,junk")
    monkeypatch.setenv("LANGFUSE_HOST", " https://cloud.langfuse.com ")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", " public-placeholder")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "secret-placeholder\n")

    assert stage_target(Settings())[1] == {"x-team": "a", "authorization": "Basic abc"}
    url, headers = model_target(Settings())
    assert url == "https://cloud.langfuse.com/api/public/otel/v1/traces"
    pair = base64.b64encode(b"public-placeholder:secret-placeholder").decode()
    assert headers["Authorization"] == f"Basic {pair}"


async def test_the_collectors_headers_never_reach_langfuse(monkeypatch) -> None:
    sent: dict[str, dict] = {}

    # Stands in for the network: keep the headers of each request and accept it.
    def accept(adapter, request, **kwargs):
        sent[request.url] = dict(request.headers)
        answer = requests.Response()
        answer.status_code = 200
        return answer

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", accept)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://collector.test")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_HEADERS", "x-collector-key=placeholder")
    monkeypatch.setenv("LANGFUSE_HOST", "http://langfuse.test")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "public-placeholder")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "secret-placeholder")
    telemetry.configure_telemetry()

    with span("understand"), model_span("rewrite"):
        pass
    await telemetry.flush_telemetry()

    collector = sent["http://collector.test/v1/traces"]
    langfuse = sent["http://langfuse.test/api/public/otel/v1/traces"]
    assert collector["x-collector-key"] == "placeholder"
    assert "x-collector-key" not in langfuse
    assert langfuse["authorization"].startswith("Basic ")


class Hung(SpanExporter):
    """A collector that takes the spans and does not answer."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.threads: list[str] = []

    def export(self, spans) -> SpanExportResult:
        self.threads.append(threading.current_thread().name)
        self.release.wait(10)
        return SpanExportResult.SUCCESS


async def test_a_hung_collector_holds_a_request_no_longer_than_the_limit(monkeypatch) -> None:
    monkeypatch.setattr(telemetry, "FLUSH_MILLIS", 100)
    hung = Hung()
    telemetry.use_exporters(stages=hung, processor=BatchSpanProcessor)
    try:
        started = time.monotonic()
        for _ in range(3):
            with span("understand"):
                pass
            await telemetry.flush_telemetry()

        assert time.monotonic() - started < 2
        # One thread of its own, so the loop's threads stay free for other requests.
        assert len(hung.threads) == 1 and hung.threads[0].startswith("telemetry")
        assert await asyncio.wait_for(asyncio.to_thread(int), 1) == 0
    finally:
        hung.release.set()


def test_with_only_langfuse_one_question_is_still_one_trace() -> None:
    models = InMemorySpanExporter()
    telemetry.use_exporters(models=models)

    with span("question"):
        with span("understand"), model_span("rewrite"):
            pass
        with span("llm"), model_span("answer"):
            pass

    first, second = models.get_finished_spans()
    assert first.context.trace_id == second.context.trace_id


async def test_telemetry_starts_with_the_app_and_not_at_import(monkeypatch) -> None:
    started: list[bool] = []
    monkeypatch.setattr(main, "configure_telemetry", lambda: started.append(True))
    app = main.create_app()
    assert not started

    async with app.router.lifespan_context(app):
        assert started == [True]
