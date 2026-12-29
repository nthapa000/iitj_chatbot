"""Questions offered on an empty chat follow the season (PR 6.2.4)."""

from datetime import date

import pytest

from app.chat import suggestions


@pytest.fixture
def on(monkeypatch):
    def _on(day: date) -> None:
        monkeypatch.setattr(suggestions, "today", lambda: day)

    return _on


def test_the_season_comes_first_and_there_are_at_most_four(on) -> None:
    on(date(2027, 7, 20))
    july = suggestions.suggest("en")
    on(date(2027, 3, 1))
    march = suggestions.suggest("en")

    assert len(july) == 4 and len(march) >= 2 and july != march


def test_a_season_may_run_over_the_new_year(on) -> None:
    on(date(2026, 12, 29))
    december = suggestions.suggest("en")
    on(date(2027, 1, 3))

    assert "When does the next semester begin?" in december
    assert suggestions.suggest("en") == december


def test_hindi_gets_hindi_and_hinglish_falls_back_to_english(on) -> None:
    on(date(2027, 7, 20))

    assert suggestions.suggest("hi") != suggestions.suggest("en")
    assert suggestions.suggest("hi-Latn") == suggestions.suggest("en")


@pytest.mark.parametrize("month", range(1, 13))
def test_every_month_offers_something(on, month: int) -> None:
    on(date(2027, month, 15))

    assert suggestions.suggest("en") and suggestions.suggest("hi")


def test_the_endpoint_is_open_to_everyone(client) -> None:
    assert client.get("/v1/suggestions?lang=hi").json()["questions"]
    assert client.get("/v1/suggestions?lang=fr").status_code == 422
