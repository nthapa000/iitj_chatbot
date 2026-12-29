"""From gold quotes to chunk ids, and the cases whose documents have gone (EVALS 4.3 and 4.4)."""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.public import get_index_entry, version_statuses
from evals.schema import GoldenCase


@dataclass
class Resolution:
    """The gold chunks of each case, the quotes not found and the cases that no longer count."""

    gold: dict[str, list[set[UUID]]] = field(default_factory=dict)  # one set per quote of a case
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
        holding: set[UUID] = set()
        entry = entries.get(span.version_id)
        if entry is None:
            known = span.version_id in statuses
            why = "this version is not searched" if known else "no such version"
        else:
            quote = squeeze(span.quote)
            holding = {chunk.chunk_id for chunk in entry.chunks if quote in squeeze(chunk.text)}
            why = "no chunk holds the quote"
        if not holding:
            found.unresolved.append((case.case_id, span.version_id, why))
        # An unfound quote stays as an empty set, so it lowers the score instead of vanishing.
        found.gold.setdefault(case.case_id, []).append(holding)
