"""The context header (C5): one line that says what a chunk is from, for whom, and which part."""

from datetime import date

from app.corpus.public import ChunkSource

UNNAMED_PROGRAM = "Other"  # the code for programmes that have no name of their own


def _month(value: int) -> str:
    return date(value // 100, value % 100, 1).strftime("%B %Y")


# "PGD and MBA", "PGD, MBA and MTech".
def _listed(names: list[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else names[0]


# "For MTech students, regular mode, who joined from July 2022." Empty when it is for everyone.
def _who(applies_to: dict | None) -> str:
    rule = applies_to or {}
    given, mode = rule.get("programs") or [], rule.get("mode") or []
    programs = [name for name in given if name != UNNAMED_PROGRAM]
    start, end = rule.get("enrolled_from"), rule.get("enrolled_to")
    if not (given or mode or start or end):
        return ""
    who = f"For {_listed(programs)} students" if programs else "For students"
    if given and not programs:
        who = "For students of other programmes"
    if mode:
        who += f", {_listed(mode)} mode"
    if start:
        who += f", who joined from {_month(start)}"
    if end:
        who += f"{' to' if start else ', who joined up to'} {_month(end)}"
    return who + "."


# The line that is indexed with a chunk.
def context_header(source: ChunkSource, path: list[str]) -> str:
    parts = [source.title.rstrip(".") + ".", _who(source.applies_to)]
    if source.published:
        parts.append(f"Published {source.published.strftime('%B %Y')}.")
    if path:
        parts.append(f"Section {' > '.join(path)}.")
    return " ".join(part for part in parts if part)
