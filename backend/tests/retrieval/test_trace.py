"""The trace command: who is asking, as typed on the command line (PR 4.1.4)."""

import pytest

from app.retrieval.public import Cohort
from scripts.trace import parse_cohort


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("MTech,regular,202507", Cohort("MTech", "regular", 202507)),
        ("MTech,,", Cohort("MTech")),
        ("PhD", Cohort("PhD")),
        ("", None),
    ],
)
def test_a_cohort_is_read_from_the_command_line(typed: str, expected: Cohort | None) -> None:
    assert parse_cohort(typed) == expected


# A misspelled programme would silently hide every regulation.
@pytest.mark.parametrize("typed", ["Mtech", "MTech,online", "MTech,regular,2025"])
def test_a_typo_is_refused(typed: str) -> None:
    with pytest.raises(ValueError):
        parse_cohort(typed)
