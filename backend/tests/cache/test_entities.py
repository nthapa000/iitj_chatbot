"""The words that must be the same before one question's answer may serve another (PR 7.1.2)."""

import pytest

from app.cache.public import entities_of


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("how do I add a course", "how do I drop a course"),
        ("fee for MTech", "fee for PhD"),
        ("minimum CGPA 6.2 for placement", "minimum CGPA 6.9 for placement"),
        ("can I register before 5 July", "can I register after 5 July"),
        ("maximum credits in a semester", "minimum credits in a semester"),
        ("hostel fee", "tuition fee"),
        ("is a laptop allowed", "is a laptop not allowed"),
        ("leave rules for girls", "leave rules for boys"),
        ("कोर्स कैसे जोड़ें", "कोर्स कैसे छोड़ें"),
    ],
)
def test_questions_that_differ_in_what_matters_have_other_entities(first: str, second: str) -> None:
    assert entities_of(first) != entities_of(second)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("How do I add a course?", "what is the way to add a course"),
        ("tell me the MTech hostel fee", "MTech hostel fee please"),
    ],
)
def test_the_same_question_in_other_words_has_the_same_entities(first: str, second: str) -> None:
    assert entities_of(first) == entities_of(second)
