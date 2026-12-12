import hashlib
import json
import math
import unittest

from score_pages import score


class ScorePagesTests(unittest.TestCase):
    def setUp(self):
        self.one = {"document_id": "a", "page": 1}
        self.two = {"document_id": "a", "page": 2}
        self.data = json.dumps({
            "documents": [{"id": "a", "pages": [{"page": 1}, {"page": 2}]}],
            "cases": [{"id": "q", "split": "dev", "document_ids": ["a"],
                       "supporting_evidence": [self.one, self.two]},
                      {"id": "n", "split": "dev", "document_ids": ["a"], "supporting_evidence": []}],
        }).encode()
        self.run_data = {"dataset_sha256": hashlib.sha256(self.data).hexdigest(),
                         "rankings": {"q": [self.one, self.one, self.two], "n": []}}

    def test_duplicate_page_occupies_rank_without_extra_credit(self):
        report = score(self.data, self.run_data, 3)
        self.assertEqual(report["means"]["precision"], 2/3)
        self.assertEqual(report["means"]["recall"], 1)
        self.assertEqual(report["means"]["rr"], 1)
        self.assertAlmostEqual(report["means"]["ndcg"], 1.5 / (1 + 1/math.log2(3)))
        self.assertEqual(len(report["without_gold_pages"]), 1)

    def test_short_and_empty_rankings(self):
        self.run_data["rankings"]["q"] = [self.two]
        self.assertEqual(score(self.data, self.run_data, 4)["means"]["precision"], 0.25)
        self.run_data["rankings"]["q"] = []
        self.assertEqual(score(self.data, self.run_data, 1)["means"]["ndcg"], 0)

    def test_rejects_incomparable_runs(self):
        for run in (
            {**self.run_data, "dataset_sha256": "other"},
            {**self.run_data, "rankings": {"q": []}},
            {**self.run_data, "rankings": {"q": [{"document_id": "b", "page": 1}], "n": []}},
        ):
            with self.subTest(run=run), self.assertRaises(ValueError):
                score(self.data, run, 1)
