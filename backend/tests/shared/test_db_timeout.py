"""A database that does not answer is given up on, not waited for (DESIGN section 13)."""

from app.shared import db


def test_connecting_has_a_timeout(monkeypatch) -> None:
    asked = {}
    monkeypatch.setattr(db, "create_async_engine", lambda url, **given: asked.update(given))

    db.get_engine.__wrapped__()

    assert asked["connect_args"] == {"connect_timeout": 5}
