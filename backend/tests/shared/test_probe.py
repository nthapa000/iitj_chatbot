"""The probe of the live site and the availability it adds up to (PR 8.2.2)."""

import http.client

from scripts import probe as probe_script
from scripts.probe import final_status, probe
from scripts.slo import budget_used, by_day


def test_the_status_of_the_final_event_is_read_from_the_stream() -> None:
    stream = 'event: token\ndata: {"text": "a"}\n\nevent: final\ndata: {"status": "answered"}\n\n'

    assert final_status(stream) == "answered"
    assert final_status('event: error\ndata: {"code": "INTERNAL"}\n\n') is None


def test_the_site_is_down_only_after_three_failures_in_a_row() -> None:
    answers = iter(["readyz is 503", "readyz is 503", None])
    assert probe("http://site.test", wait=0, check=lambda base: next(answers)) == 0

    assert probe("http://site.test", wait=0, check=lambda base: "readyz is 503") == 1


def test_a_response_that_is_cut_off_is_a_failed_try_and_not_a_crash(monkeypatch) -> None:
    def cut(request):
        raise http.client.IncompleteRead(b"")

    monkeypatch.setattr(probe_script, "_read", cut)

    assert probe("http://site.test", wait=0) == 1


def test_availability_is_counted_by_day_and_against_the_budget() -> None:
    runs = [{"conclusion": "success", "createdAt": "2026-12-30T01:00:00Z"}] * 999
    runs += [{"conclusion": "failure", "createdAt": "2026-12-31T01:00:00Z"}]
    runs += [{"conclusion": "cancelled", "createdAt": "2026-12-31T02:00:00Z"}]

    assert by_day(runs) == [("2026-12-30", 999, 0), ("2026-12-31", 1, 1)]
    # 99.9% of 1000 checks leaves room for one failure, and there was one.
    assert round(budget_used(runs), 2) == 1.0
