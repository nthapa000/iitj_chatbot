"""`make golden-check` fails when something is wrong (PR 3.1.1 and 3.1.4)."""

from scripts import golden_check


def test_an_unresolved_quote_fails_the_check(tmp_path, monkeypatch) -> None:
    async def two_missing(cases):
        return 2

    monkeypatch.setattr(golden_check, "check_quotes", two_missing)

    assert golden_check.main(tmp_path, with_database=True) == 1
    assert golden_check.main(tmp_path, with_database=False) == 0
