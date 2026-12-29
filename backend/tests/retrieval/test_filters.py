"""Which points a student may be answered from (DESIGN section 7.2, PR 4.1.1)."""

from uuid import uuid4

import pytest
from sqlalchemy import text

from app.retrieval.filters import Cohort, student_filter
from app.retrieval.public import Point, VersionFacts, writable_builds, write_points

GENERIC = {}
MTECH_FROM_2022 = {"programs": ["MTech"], "enrolled_from": 202207}
MTECH_UNTIL_2021 = {"programs": ["MTech"], "enrolled_from": 201907, "enrolled_to": 202201}
EXECUTIVE = {"mode": ["executive"]}
RULES = {"all": GENERIC, "new": MTECH_FROM_2022, "old": MTECH_UNTIL_2021, "exec": EXECUTIVE}


@pytest.fixture
async def indexed(engine):
    (index,) = await writable_builds(engine, "fake-embed")
    for name, applies in RULES.items():
        facts = VersionFacts(name, name, "regulation", 1, "current", "en", name, **applies)
        await write_points(
            engine, index, facts, [Point(uuid4(), "clause", [], 1, name, [1.0] * 1024)]
        )


async def allowed(engine, condition: str, values: dict) -> set[str]:
    query = text(f"select version_id from index_points where {condition}")
    async with engine.connect() as connection:
        return set((await connection.execute(query, values)).scalars())


@pytest.mark.parametrize(
    ("cohort", "expected"),
    [
        (Cohort("MTech", "regular", 202107), {"all", "old"}),
        (Cohort("MTech", "regular", 202507), {"all", "new"}),
        (Cohort("MTech", "executive", 202507), {"all", "new", "exec"}),
        (Cohort("BTech", "regular", 202507), {"all"}),
        (Cohort("MTech", None, None), {"all", "new", "old", "exec"}),  # only the program is known
        (None, {"all", "new", "old", "exec"}),
    ],
)
async def test_a_student_sees_the_rules_of_their_cohort(engine, indexed, cohort, expected) -> None:
    assert await allowed(engine, *student_filter(cohort)) == expected


# Batch ranges overlap: only the rules the student follows may pass, whatever else is for them.
async def test_only_the_followed_rules_pass_once_they_are_known(engine, indexed) -> None:
    cohort = Cohort("MTech", "regular", 202107)

    assert await allowed(engine, *student_filter(cohort, ["all"])) == {"all"}
    assert await allowed(engine, *student_filter(cohort, [])) == set()


async def test_a_replaced_document_never_passes(engine, indexed) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("update index_points set status = 'superseded'"))

    assert await allowed(engine, *student_filter(None)) == set()
