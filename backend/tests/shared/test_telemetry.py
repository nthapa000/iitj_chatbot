"""Traces go out only when an address is set (DESIGN section 18, PR 8.1)."""

import base64

from app.config import Settings
from app.shared.telemetry import model_target, span, stage_target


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
