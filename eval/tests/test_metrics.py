"""Systematic metric tests: exhaustive enumeration against an independent reference, plus invariants."""
import itertools
import math
import random
import unittest

import helpers  # noqa: F401  (path setup)
from pagegold.metrics import (
    METRICS,
    bootstrap_interval,
    case_metrics,
    credited_ranks,
    sign_test,
    unstable_tie_groups,
)

UNIVERSE = ("p", "q", "r", "s")


def reference(ranked, gold, k):
    """Independent formulation: a gain vector over the truncated list, and an ideal vector by sorting."""
    gains, seen = [], set()
    for item in list(ranked)[:k]:
        gains.append(1 if item in gold and item not in seen else 0)
        seen.add(item)
    found = sum(gains)
    ideal = sorted([1] * len(gold) + [0] * k, reverse=True)[:k]
    disc = [1 / math.log2(i + 2) for i in range(k)]
    first = next((i + 1 for i, g in enumerate(gains) if g), None)
    return {"precision": found / k, "recall": found / len(gold), "success": float(found > 0),
            "complete": float(found == len(gold)), "rr": 1 / first if first else 0.0,
            "ndcg": sum(g * d for g, d in zip(gains, disc)) / sum(g * d for g, d in zip(ideal, disc))}


def all_rankings(max_len):
    for length in range(max_len + 1):
        yield from itertools.product(UNIVERSE, repeat=length)


def gold_sets():
    for size in range(1, len(UNIVERSE) + 1):
        yield from (set(c) for c in itertools.combinations(UNIVERSE, size))


class ExhaustiveTests(unittest.TestCase):
    def test_matches_reference_for_every_small_case(self):
        checked = 0
        for ranked in all_rankings(5):
            for gold in gold_sets():
                for k in range(1, 7):
                    got, want = case_metrics(ranked, gold, k), reference(ranked, gold, k)
                    for name in METRICS:
                        self.assertAlmostEqual(got[name], want[name], places=12,
                                               msg=f"{name} ranked={ranked} gold={gold} k={k}")
                    checked += 1
        self.assertEqual(checked, 1365 * 15 * 6)

    def test_invariants_hold_for_every_small_case(self):
        for ranked in all_rankings(5):
            for gold in gold_sets():
                for k in range(1, 7):
                    m = case_metrics(ranked, gold, k)
                    for name in METRICS:
                        self.assertTrue(0 <= m[name] <= 1, (name, ranked, gold, k))
                    hits = len(credited_ranks(ranked, gold, k))
                    self.assertAlmostEqual(m["precision"] * k, hits)
                    self.assertAlmostEqual(m["recall"] * len(gold), hits)
                    self.assertEqual(m["success"] == 1.0, m["rr"] > 0)
                    # Items after the cutoff never matter.
                    if len(ranked) >= k:
                        self.assertEqual(m, case_metrics(tuple(ranked[:k]) + ("p", "q"), gold, k))
                    # Recall-type metrics are monotone in k.
                    bigger = case_metrics(ranked, gold, k + 1)
                    for name in ("recall", "success", "complete"):
                        self.assertGreaterEqual(bigger[name], m[name])
                    # nDCG is 1 exactly when the first min(k,|G|) positions are distinct gold pages.
                    top = ranked[:min(k, len(gold))]
                    perfect = len(top) == min(k, len(gold)) and len(set(top)) == len(top) and set(top) <= gold
                    self.assertEqual(math.isclose(m["ndcg"], 1.0), perfect, (ranked, gold, k))


class PropertyTests(unittest.TestCase):
    """Seeded random properties over larger universes than the exhaustive test."""

    def setUp(self):
        self.rng = random.Random(20261212)

    def sample(self):
        universe = [f"d{i}" for i in range(self.rng.randint(2, 12))]
        gold = set(self.rng.sample(universe, self.rng.randint(1, len(universe))))
        ranked = [self.rng.choice(universe) for _ in range(self.rng.randint(0, 15))]
        return universe, gold, ranked, self.rng.randint(1, 12)

    def test_duplicate_never_increases_any_metric(self):
        for _ in range(3000):
            _, gold, ranked, k = self.sample()
            if not ranked:
                continue
            i = self.rng.randrange(len(ranked))
            j = self.rng.randint(i + 1, len(ranked))
            duplicated = ranked[:j] + [ranked[i]] + ranked[j:]
            before, after = case_metrics(ranked, gold, k), case_metrics(duplicated, gold, k)
            for name in METRICS:
                self.assertLessEqual(after[name], before[name] + 1e-12)

    def test_promoting_gold_never_hurts_rank_sensitive_metrics(self):
        for _ in range(3000):
            _, gold, ranked, k = self.sample()
            positions = [i for i, item in enumerate(ranked) if item in gold]
            if not positions:
                continue
            i = self.rng.choice(positions)
            j = self.rng.randint(0, i)
            if ranked[j] in gold:
                continue
            swapped = list(ranked)
            swapped[i], swapped[j] = swapped[j], swapped[i]
            before, after = case_metrics(ranked, gold, k), case_metrics(swapped, gold, k)
            for name in METRICS:
                self.assertGreaterEqual(after[name], before[name] - 1e-12, (name, ranked, swapped, gold, k))

    def test_relabelling_non_gold_pages_changes_nothing(self):
        for _ in range(2000):
            universe, gold, ranked, k = self.sample()
            others = [u for u in universe if u not in gold]
            mapping = dict(zip(others, self.rng.sample(others, len(others))))
            relabelled = [mapping.get(item, item) for item in ranked]
            self.assertEqual(case_metrics(ranked, gold, k), case_metrics(relabelled, gold, k))

    def test_perfect_and_empty_rankings(self):
        for _ in range(500):
            _, gold, _, k = self.sample()
            perfect = case_metrics(sorted(gold), gold, k)
            self.assertAlmostEqual(perfect["ndcg"], 1.0)
            self.assertEqual(perfect["rr"], 1.0)
            self.assertAlmostEqual(perfect["recall"], min(k, len(gold)) / len(gold))
            self.assertEqual(set(case_metrics([], gold, k).values()), {0.0})


class EdgeCaseTests(unittest.TestCase):
    def test_rejects_bad_k_and_empty_gold(self):
        for k in (0, -1, 1.0, True, "2"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                case_metrics(["p"], {"p"}, k)
        with self.assertRaises(ValueError):
            case_metrics(["p"], set(), 1)

    def test_documented_example(self):
        m = case_metrics(["a", "a", "b"], {"a", "b"}, 3)
        self.assertEqual(m["precision"], 2 / 3)
        self.assertEqual(m["recall"], 1)
        self.assertAlmostEqual(m["ndcg"], (1 + 0.5) / (1 + 1 / math.log2(3)))

    def test_gold_larger_than_k(self):
        m = case_metrics(["a", "b"], {"a", "b", "c"}, 2)
        self.assertEqual(m["ndcg"], 1.0)
        self.assertAlmostEqual(m["recall"], 2 / 3)
        self.assertEqual(m["complete"], 0.0)


class StatisticsTests(unittest.TestCase):
    def test_sign_test_exact_values(self):
        self.assertIsNone(sign_test(0, 0))
        self.assertAlmostEqual(sign_test(5, 0), 2 / 32)
        self.assertAlmostEqual(sign_test(3, 3), 1.0)
        self.assertAlmostEqual(sign_test(8, 2), 2 * (1 + 10 + 45) / 1024)

    def test_bootstrap_is_deterministic_and_bounded(self):
        deltas = [0.1, -0.2, 0.0, 0.3, 0.05]
        a, b = bootstrap_interval(deltas, seed=7), bootstrap_interval(deltas, seed=7)
        self.assertEqual(a, b)
        self.assertTrue(min(deltas) <= a[0] <= a[1] <= max(deltas))
        self.assertEqual(bootstrap_interval([0.25] * 4), [0.25, 0.25])
        self.assertIsNone(bootstrap_interval([]))


class TieTests(unittest.TestCase):
    def test_tie_across_cutoff_is_unstable(self):
        self.assertEqual(unstable_tie_groups(["x", "g", "y"], [0.9, 0.5, 0.5], {"g"}, 2), [[2, 3]])

    def test_tie_within_k_mixing_gold_is_unstable(self):
        self.assertEqual(unstable_tie_groups(["x", "g", "y"], [0.5, 0.5, 0.1], {"g"}, 3), [[1, 2]])

    def test_harmless_ties_are_ignored(self):
        self.assertEqual(unstable_tie_groups(["x", "y", "g"], [0.5, 0.5, 0.1], {"g"}, 3), [])
        self.assertEqual(unstable_tie_groups(["g", "x", "y"], [0.9, 0.2, 0.2], {"g"}, 1), [])


if __name__ == "__main__":
    unittest.main()
