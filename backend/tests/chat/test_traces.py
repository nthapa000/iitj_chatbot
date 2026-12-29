"""Every stage of an answer is traced, and no trace holds what identifies a student (C16)."""

import json

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.shared import telemetry

# Invented: a roll number ending in 999 and a mobile number.
ROLL, PHONE = "m25csa999", "9876543210"
QUESTION = f"What is the minimum attendance for students like {ROLL}, phone {PHONE}?"
GOOD = "You need 75% attendance [1]."


@pytest.fixture
def traces():
    stages, models = InMemorySpanExporter(), InMemorySpanExporter()
    telemetry.use_exporters(stages, models)
    yield stages, models
    telemetry.use_exporters()


def test_one_question_is_one_trace_with_a_span_per_stage(ask, replies, found, traces) -> None:
    replies("not json", "not json", GOOD)

    _, final, events = ask(QUESTION)

    spans = traces[0].get_finished_spans()
    names = {span.name for span in spans}
    stages = {"question", "guard.input", "understand", "cache", "retrieve", "prompt", "llm"}
    assert stages | {"verify", "save"} <= names, names
    assert len({span.context.trace_id for span in spans}) == 1
    (root,) = [span for span in spans if span.name == "question"]
    assert root.attributes["request_id"] == dict(events)["meta"]["request_id"]
    assert (root.attributes["status"], root.attributes["level"]) == (final["status"], 0)


def test_the_model_trace_says_what_was_asked_and_answered_masked(
    ask, replies, found, traces
) -> None:
    replies("not json", "not json", f"Call {PHONE} or see the rule [1].")

    ask(QUESTION)

    last = traces[1].get_finished_spans()[-1].attributes
    assert last["langfuse.observation.type"] == "generation"
    assert last["langfuse.observation.metadata.prompt_name"] == "answer"
    assert last["langfuse.observation.metadata.prompt_version"] == "v1"
    asked = json.loads(last["langfuse.observation.input"])
    assert "A student needs 75% attendance." in asked[-1]["content"]  # the passage
    assert PHONE not in last["langfuse.observation.output"]
    assert set(json.loads(last["langfuse.observation.usage_details"])) >= {"input", "output"}


def test_no_trace_holds_a_roll_or_phone_number(ask, replies, found, traces) -> None:
    replies("not json", "not json", f"Write to {ROLL}@iitj.ac.in or call {PHONE} [1].")

    ask(QUESTION)

    for exporter in traces:
        for span in exporter.get_finished_spans():
            held = f"{span.name} {dict(span.attributes)} {[e.attributes for e in span.events]}"
            assert ROLL not in held.lower() and PHONE not in held, held


def test_a_stage_that_fails_notes_the_kind_of_error_and_not_its_words(traces) -> None:
    with pytest.raises(ValueError), telemetry.span("understand"):
        raise ValueError(f"could not read {ROLL}")

    (span,) = traces[0].get_finished_spans()
    assert span.attributes["error_type"] == "ValueError"
    assert not span.events and ROLL not in str(span.status.description)
