"""Tests for the single source of "today" (PR 1.1.5)."""

from datetime import date, datetime, timedelta, timezone

from app.shared import clock


# The clock runs on Asia/Kolkata (UTC+05:30, no daylight saving).
def test_now_is_in_india_standard_time() -> None:
    assert clock.now().utcoffset() == timedelta(hours=5, minutes=30)


# today() is derived from now(), so tests freeze time by patching now() only.
def test_today_comes_from_now_so_tests_can_freeze_it(monkeypatch) -> None:
    frozen = datetime(2026, 7, 15, 9, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    monkeypatch.setattr(clock, "now", lambda: frozen)

    assert clock.today() == date(2026, 7, 15)
