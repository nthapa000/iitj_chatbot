"""The retrieval metrics of EVALS section 2: each compares gold chunks with a ranked list."""

from collections.abc import Hashable, Iterable
from math import log2


# Share of the needed passages that are in the top k.
def recall_at(gold: set[Hashable], ranked: list[Hashable], k: int) -> float:
    return len(gold & set(ranked[:k])) / len(gold)


# Whether at least one needed passage is in the top k.
def hit_at(gold: set[Hashable], ranked: list[Hashable], k: int) -> float:
    return float(bool(gold & set(ranked[:k])))


# One over the rank of the first needed passage; 0 when none was returned.
def reciprocal_rank(gold: set[Hashable], ranked: list[Hashable]) -> float:
    ranks = (rank for rank, found in enumerate(ranked, start=1) if found in gold)
    first = next(ranks, None)
    return 1 / first if first else 0.0


# Needed passages near the top score more; 1.0 is the perfect order.
def ndcg_at(gold: set[Hashable], ranked: list[Hashable], k: int) -> float:
    found = sum(1 / log2(rank + 1) for rank, item in enumerate(ranked[:k], start=1) if item in gold)
    perfect = sum(1 / log2(rank + 1) for rank in range(1, min(len(gold), k) + 1))
    return found / perfect


# The average over cases; an empty slice is 0.
def mean(values: Iterable[float]) -> float:
    items = list(values)
    return sum(items) / len(items) if items else 0.0
