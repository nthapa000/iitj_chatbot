"""The golden files in the repository must always load and pass the checks."""

from evals.dataset import GOLDEN_DIR, check_cases, load_cases


def test_the_golden_set_in_the_repository_is_clean() -> None:
    cases, problems = load_cases(GOLDEN_DIR)

    assert problems + check_cases(cases) == []
