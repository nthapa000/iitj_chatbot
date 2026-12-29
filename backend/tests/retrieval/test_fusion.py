"""Joining the two ranked lists and the small boosts (PR 4.1.2 and 4.1.3)."""

from datetime import date

from app.retrieval.fusion import boost, rrf
from app.retrieval.public import Hit

TODAY = date(2026, 12, 29)


# Ranks, not scores, are added (p52): A is high in both lists, D in neither.
def test_rank_fusion_orders_by_the_places_in_both_lists() -> None:
    fused = rrf([["A", "B", "C", "D"], ["C", "A", "D", "B"]])

    assert list(fused) == ["A", "C", "B", "D"]
    assert fused["A"] == 1 / 61 + 1 / 62


def test_an_item_of_only_one_list_still_counts() -> None:
    assert list(rrf([["A"], ["B", "A"]])) == ["A", "B"]


def candidate(name: str, score: float, **changes) -> Hit:
    values = {
        "chunk_id": name,
        "version_id": name,
        "doc_type": "regulation",
        "authority": 1,
        "published": None,
    }
    return Hit(score=score, **values | changes)


def test_official_rules_move_up_and_a_new_notice_never_passes_one() -> None:
    rule = candidate("rule", 0.030)
    notice = candidate(
        "notice", 0.030, doc_type="notice", authority=3, published=date(2026, 12, 20)
    )
    stale = candidate("stale", 0.030, doc_type="notice", authority=3, published=date(2025, 1, 1))

    assert [item.chunk_id for item in boost([stale, notice, rule], TODAY)] == [
        "rule",
        "notice",
        "stale",
    ]


def test_a_boost_cannot_lift_a_far_weaker_passage() -> None:
    strong = candidate("strong", 0.032, doc_type="faq", authority=3)
    weak = candidate("weak", 0.016)

    assert [item.chunk_id for item in boost([weak, strong], TODAY)] == ["strong", "weak"]


# The boosts reorder near neighbours; being official must not beat being found far more often.
def test_authority_cannot_carry_a_passage_from_deep_in_a_list_to_the_top() -> None:
    fused = rrf([list(range(1, 31))])
    first = candidate("first", fused[1], doc_type="faq", authority=3)
    deep = candidate("deep", fused[30])

    assert [item.chunk_id for item in boost([deep, first], TODAY)] == ["first", "deep"]
