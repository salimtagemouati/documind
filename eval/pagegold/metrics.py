"""Binary-relevance ranking metrics over ordered page identities.

Every function here is pure and uses only the standard library. A ranking is
an ordered sequence of hashable page identities (DocuMind uses
``(document_id, page)`` tuples). Gold evidence is a non-empty set of the same
identities. Definitions are documented in ``eval/METRICS.md``.
"""
from __future__ import annotations

import math
from typing import Hashable, Iterable, Sequence

METRICS = ("precision", "recall", "success", "complete", "rr", "ndcg")


def _check_k(k: int) -> None:
    if type(k) is not int or k < 1:
        raise ValueError(f"k must be a positive integer, got {k!r}")


def credited_ranks(ranked: Sequence[Hashable], gold: Iterable[Hashable], k: int) -> list[int]:
    """One-based ranks within the first k positions where a gold page first appears.

    A repeated page still occupies its rank but earns no further credit.
    """
    _check_k(k)
    gold = set(gold)
    seen: set = set()
    ranks = []
    for rank, page in enumerate(ranked[:k], 1):
        if page in gold and page not in seen:
            seen.add(page)
            ranks.append(rank)
    return ranks


def first_rank(ranked: Sequence[Hashable], page: Hashable) -> int | None:
    """One-based rank of the first occurrence of ``page`` in the full list, or None."""
    for rank, candidate in enumerate(ranked, 1):
        if candidate == page:
            return rank
    return None


def case_metrics(ranked: Sequence[Hashable], gold: Iterable[Hashable], k: int) -> dict:
    """All metrics for one case with at least one gold page."""
    gold = set(gold)
    if not gold:
        raise ValueError("Ranking metrics are undefined without gold evidence")
    ranks = credited_ranks(ranked, gold, k)
    dcg = math.fsum(1 / math.log2(rank + 1) for rank in ranks)
    ideal = math.fsum(1 / math.log2(rank + 1) for rank in range(1, min(k, len(gold)) + 1))
    return {
        "precision": len(ranks) / k,
        "recall": len(ranks) / len(gold),
        "success": 1.0 if ranks else 0.0,
        "complete": 1.0 if len(ranks) == len(gold) else 0.0,
        "rr": 1 / ranks[0] if ranks else 0.0,
        "ndcg": dcg / ideal,
    }


def mean(values: Sequence[float]) -> float | None:
    """Exactly rounded arithmetic mean, or None for an empty sequence."""
    values = list(values)
    return math.fsum(values) / len(values) if values else None


def unstable_tie_groups(ranked: Sequence[Hashable], scores: Sequence[float], gold: set, k: int) -> list[list[int]]:
    """Groups of tied scores whose internal order can change a metric at cutoff k.

    A group of adjacent equal scores matters if it straddles the cutoff, or if
    it lies within the first k positions and mixes gold and non-gold pages.
    Ranks are one-based. Order in the submitted list remains authoritative.
    """
    _check_k(k)
    groups = []
    start = 0
    for index in range(1, len(scores) + 1):
        if index == len(scores) or scores[index] != scores[start]:
            if index - start > 1:
                members = list(range(start + 1, index + 1))
                crosses = start < k < index
                inside = index <= k and len({ranked[i - 1] in gold for i in members}) > 1
                if crosses or inside:
                    groups.append([members[0], members[-1]])
            start = index
    return groups


def sign_test(improved: int, degraded: int) -> float | None:
    """Exact two-sided binomial sign test p-value, ignoring unchanged cases."""
    n = improved + degraded
    if n == 0:
        return None
    tail = sum(math.comb(n, i) for i in range(min(improved, degraded) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def bootstrap_interval(deltas: Sequence[float], resamples: int = 2000, seed: int = 0) -> list[float] | None:
    """Percentile 95% interval of the mean paired difference, deterministic for a seed."""
    import random

    deltas = list(deltas)
    if not deltas:
        return None
    rng = random.Random(seed)
    n = len(deltas)
    means = sorted(math.fsum(deltas[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    return [means[int(0.025 * (resamples - 1))], means[int(math.ceil(0.975 * (resamples - 1)))]]
