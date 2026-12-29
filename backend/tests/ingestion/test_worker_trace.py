"""A job of the worker is one trace (PR 8.1)."""

from types import SimpleNamespace

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.shared import telemetry
from ingestion.jobs import queue, worker


async def test_each_job_is_traced_by_its_stage(monkeypatch) -> None:
    async def done(*args) -> None:
        return None

    async def handle(job) -> None:
        return None

    monkeypatch.setattr(queue, "complete", done)
    exporter = InMemorySpanExporter()
    telemetry.use_exporters(exporter)
    try:
        job = SimpleNamespace(job_id=7, stage="parse")
        await worker.process(None, job, {"parse": handle}, 60, 60)
    finally:
        telemetry.use_exporters()

    (span,) = exporter.get_finished_spans()
    assert (span.name, span.attributes["job_id"]) == ("job.parse", 7)
