"""The only part of `generation` other modules may import (C11)."""

from app.generation.answer import (
    CITATION,
    Source,
    Written,
    cited_numbers,
    search_only,
    write_answer,
)
from app.generation.messages import say
from app.generation.office import contact_of, office_for
from app.generation.prompt import build_messages, known_facts, student_line

__all__ = [
    "CITATION",
    "Source",
    "Written",
    "build_messages",
    "cited_numbers",
    "contact_of",
    "known_facts",
    "office_for",
    "say",
    "student_line",
    "search_only",
    "write_answer",
]
