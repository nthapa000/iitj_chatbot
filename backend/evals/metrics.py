"""The retrieval metrics of EVALS section 2: each compares needed passages with a ranked list.

A needed passage is the set of chunks that hold its quote: any one of them answers it, and an empty
set (no chunk holds the quote any more) can never be found.
"""

from collections.abc import Hashable, Iterable
from math import log2


# Share of the needed passages that are in the top k.
def recall_at(passages: list[set[Hashable]], ranked: list[Hashable], k: int) -> float:
    top = set(ranked[:k])
    return sum(bool(passage & top) for passage in passages) / len(passages)


# Whether at least one needed passage is in the top k.
def hit_at(passages: list[set[Hashable]], ranked: list[Hashable], k: int) -> float:
    return float(recall_at(passages, ranked, k) > 0)


# One over the rank of the first needed passage; 0 when none was returned.
def reciprocal_rank(passages: list[set[Hashable]], ranked: list[Hashable]) -> float:
    wanted = set().union(*passages)
    ranks = (rank for rank, found in enumerate(ranked, start=1) if found in wanted)
    first = next(ranks, None)
    return 1 / first if first else 0.0


# Each passage counts once, at the first rank that holds it; later ranks are worth less.
def dcg(passages: list[set[Hashable]], ranked: list[Hashable], k: int) -> float:
    left, total = list(passages), 0.0
    for rank, item in enumerate(ranked[:k], start=1):
        still_left = [passage for passage in left if item not in passage]
        total += (len(left) - len(still_left)) / log2(rank + 1)
        left = still_left
    return total


# The best ranking there could be: the chunk that holds the most passages still missing, each time.
def best_order(passages: list[set[Hashable]]) -> list[Hashable]:
    left, order = list(passages), []
    while left:
        chunks = set().union(*left)
        order.append(max(chunks, key=lambda item: sum(item in passage for passage in left)))
        left = [passage for passage in left if order[-1] not in passage]
    return order


# Needed passages near the top score more; 1.0 is the perfect order.
def ndcg_at(passages: list[set[Hashable]], ranked: list[Hashable], k: int) -> float:
    # A passage no chunk holds still belongs to the perfect ranking, as a chunk never returned.
    needed = [passage or {object()} for passage in passages]
    return dcg(needed, ranked, k) / dcg(needed, best_order(needed), k)


# The average over cases; an empty slice is 0.
def mean(values: Iterable[float]) -> float:
    items = list(values)
    return sum(items) / len(items) if items else 0.0
