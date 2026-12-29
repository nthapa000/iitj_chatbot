"""Joining the meaning and keyword lists, and the small boosts (C9, p50 and p52)."""

from dataclasses import replace
from datetime import date, timedelta

from app.retrieval.search import Hit

# The usual RRF constant (DESIGN section 13).
RRF_K = 60
# Added to the fused score. One place near the top is worth about 0.00026 (1/61 - 1/62), so these
# move a passage up about eight places and four places, and never from deep in one list to the top.
# A notice's recency counts for less than a rule's authority, so a new notice never passes a rule
# on boosts alone. Measured on keyword results of the dev drafts (D-082).
AUTHORITY_BOOST = 0.002
RECENT_NOTICE_BOOST = 0.001
RECENT = timedelta(days=90)


# Each list gives 1 / (60 + rank) to its items; the sums, best first. Ties keep first sight.
def rrf(lists: list[list]) -> dict:
    scores: dict = {}
    for ranked in lists:
        for rank, item in enumerate(ranked, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (RRF_K + rank)
    return dict(sorted(scores.items(), key=lambda pair: -pair[1]))


# The boosted score of one passage.
def boosted(candidate: Hit, today: date) -> float:
    score = candidate.score
    if candidate.authority == 1:
        score += AUTHORITY_BOOST
    recent = candidate.published and today - candidate.published <= RECENT
    if candidate.doc_type == "notice" and recent:
        score += RECENT_NOTICE_BOOST
    return score


# The candidates with their boosted scores, best first.
def boost(candidates: list[Hit], today: date) -> list[Hit]:
    scored = [replace(item, score=boosted(item, today)) for item in candidates]
    return sorted(scored, key=lambda item: -item.score)
