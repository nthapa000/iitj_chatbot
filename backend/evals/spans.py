"""From gold quotes to chunk ids, and the cases whose documents have gone (EVALS 4.3 and 4.4)."""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import get_index_entry, version_statuses
from evals.schema import GoldenCase


@dataclass
class Resolution:
    """The gold chunks of each case, the quotes not found and the cases that no longer count."""

    chunk_ids: dict[str, set[UUID]] = field(default_factory=dict)
    unresolved: list[tuple[str, str, str]] = field(default_factory=list)  # case, version, why
    expired: set[str] = field(default_factory=set)


# Quotes are compared without their line breaks and double spaces.
def squeeze(text: str) -> str:
    return " ".join(text.split())


# Resolve every case against the corpus as it is now.
async def resolve(engine: AsyncEngine, cases: list[GoldenCase]) -> Resolution:
    wanted = {span.version_id for case in cases for span in case.gold_spans}
    named = wanted | {version for case in cases for version in case.expires_with}
    statuses = await version_statuses(engine, sorted(named))
    entries = {}
    for version_id in sorted(wanted):
        if statuses.get(version_id) == "current":
            entries[version_id] = await get_index_entry(engine, version_id)
    found = Resolution()
    for case in cases:
        add_case(found, case, statuses, entries)
    return found


# One case: expired when any of its documents was replaced or retired.
def add_case(found: Resolution, case: GoldenCase, statuses: dict, entries: dict) -> None:
    used = [span.version_id for span in case.gold_spans] + case.expires_with
    if any(statuses.get(version) in ("superseded", "retired") for version in used):
        found.expired.add(case.case_id)
        return
    for span in case.gold_spans:
        entry = entries.get(span.version_id)
        if entry is None:
            known = span.version_id in statuses
            why = "this version is not searched" if known else "no such version"
            found.unresolved.append((case.case_id, span.version_id, why))
            continue
        quote = squeeze(span.quote)
        holding = {chunk.chunk_id for chunk in entry.chunks if quote in squeeze(chunk.text)}
        if not holding:
            why = "no chunk holds the quote"
            found.unresolved.append((case.case_id, span.version_id, why))
            continue
        found.chunk_ids.setdefault(case.case_id, set()).update(holding)
