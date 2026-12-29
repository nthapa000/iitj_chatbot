"""Which points may answer a student: the cohort filter (C9, DESIGN section 7.2).

An empty field of a document means "everyone", and an unknown field of a student filters nothing.
"""

from dataclasses import dataclass

# Parts of the condition, each used only when that fact of the student is known.
FOR_PROGRAM = "(coalesce(cardinality(programs), 0) = 0 or :program = any(programs))"
FOR_MODE = "(coalesce(cardinality(mode), 0) = 0 or :mode = any(mode))"
FOR_JOINED = (
    "(enrolled_from is null or enrolled_from <= :joined) "
    "and (enrolled_to is null or enrolled_to >= :joined)"
)
# Regulations of different batches overlap, so only the ones the student follows may pass.
FOLLOWED = (
    "(doc_type not in ('regulation', 'amendment') "
    "or version_id = any(cast(:rule_versions as text[])))"
)
CURRENT = "status = 'current'"


@dataclass(frozen=True)
class Cohort:
    """What is known about who asks; `joined` is YYYYMM."""

    program: str | None = None
    mode: str | None = None
    joined: int | None = None


# The SQL condition for this student and the values it binds. `rule_versions` are the documents of
# the regulation and amendments the student follows; None when that cannot be told.
def student_filter(
    cohort: Cohort | None, rule_versions: list[str] | None = None
) -> tuple[str, dict]:
    parts, values = [CURRENT], {}
    if rule_versions is not None:
        parts.append(FOLLOWED)
        values["rule_versions"] = rule_versions
    known = cohort or Cohort()
    for condition, name in ((FOR_PROGRAM, "program"), (FOR_MODE, "mode"), (FOR_JOINED, "joined")):
        value = getattr(known, name)
        if value is not None:
            parts.append(condition)
            values[name] = value
    return " and ".join(parts), values
