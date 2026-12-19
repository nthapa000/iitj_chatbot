"""The test database guard: tests drop and truncate tables, so only *_test databases are allowed."""

import pytest

from tests.conftest import refuse_non_test_database


# A database whose name does not end in _test is refused before anything can be dropped.
@pytest.mark.parametrize("name", ["askiitj", "neondb", "postgres", "askiitj_test_backup"])
def test_a_database_that_is_not_a_test_database_is_refused(name) -> None:
    with pytest.raises(pytest.fail.Exception):
        refuse_non_test_database(name)


# The default test database passes.
def test_the_default_test_database_is_allowed() -> None:
    refuse_non_test_database("askiitj_test")
