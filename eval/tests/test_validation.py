import copy
import json
import unittest

from helpers import build, ref, run_for, tiny_dataset
from pagegold.data import (
    ValidationError,
    check_dataset,
    check_run,
    parse_dataset,
    parse_json,
)
from pagegold.score import score_run


class JsonTests(unittest.TestCase):
    def test_rejects_duplicate_keys_nan_and_bad_encoding(self):
        for raw in (b'{"a": 1, "a": 2}', b'{"a": NaN}', b'{"a": Infinity}', b"\xff\xfe", b"{"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_json(raw)


class DatasetTests(unittest.TestCase):
    def errors(self, mutate):
        data = tiny_dataset()
        mutate(data)
        return check_dataset(data)[0]

    def test_valid_tiny_dataset(self):
        self.assertEqual(check_dataset(tiny_dataset()), ([], []))

    def test_reports_each_structural_problem(self):
        cases = {
            "defined more than once": lambda d: d["documents"].append(copy.deepcopy(d["documents"][0])),
            "repeats page": lambda d: d["documents"][0]["pages"].append({"page": 1, "text": "x"}),
            "positive integer 'page'": lambda d: d["documents"][0]["pages"].append({"page": 0, "text": "x"}),
            "splits must not share documents": lambda d: d["cases"][0]["document_ids"].append("t"),
            "not in its document_ids": lambda d: d["cases"][0]["supporting_evidence"].append(ref("b", 1)),
            "missing page": lambda d: d["cases"][0]["supporting_evidence"].append(ref("a", 9)),
            "more than once": lambda d: d["cases"][1]["supporting_evidence"].append(ref("b", 1)),
            "does not occur on that page": lambda d: d["cases"][0]["supporting_evidence"][0].update(quote="Alpha one"),
            "unknown document": lambda d: d["cases"][0]["document_ids"].append("zzz"),
            "distinct document IDs": lambda d: d["cases"][0]["document_ids"].append("a"),
            "question must be": lambda d: d["cases"][0].update(question=" "),
            "must be a list": lambda d: d["cases"][0].update(supporting_evidence=None),
        }
        for needle, mutate in cases.items():
            with self.subTest(needle=needle):
                self.assertTrue(any(needle in e for e in self.errors(mutate)), self.errors(mutate))

    def test_collects_all_errors_at_once(self):
        def mutate(d):
            d["cases"][0]["document_ids"] = ["zzz"]
            d["cases"][1]["question"] = ""
        data = tiny_dataset()
        mutate(data)
        with self.assertRaises(ValidationError) as ctx:
            parse_dataset(json.dumps(data).encode())
        self.assertGreaterEqual(len(ctx.exception.errors), 3)

    def test_warns_about_cross_split_duplicates(self):
        data = tiny_dataset()
        data["cases"][3]["question"] = "Alpha  TWO?"
        long_text = "A sufficiently long page of text that appears in two different splits."
        data["documents"][1]["pages"][0]["text"] = long_text
        data["documents"][2]["pages"][0]["text"] = long_text
        warnings = check_dataset(data)[1]
        self.assertEqual(len(warnings), 2, warnings)

    def test_public_view_hides_labels(self):
        view = build().public_view("dev")
        text = json.dumps(view)
        for hidden in ("supporting_evidence", "quote", "category", "expected"):
            self.assertNotIn(hidden, text)
        self.assertEqual({d["id"] for d in view["documents"]}, {"a", "b"})


class RunTests(unittest.TestCase):
    def setUp(self):
        self.ds = build()
        self.good = {"q1": [ref("a", 2)], "q2": [ref("a", 1), ref("b", 1)], "n1": []}

    def check(self, rankings, **extra):
        run = run_for(self.ds, rankings)
        run.update(extra)
        return check_run(self.ds, run, "dev")

    def assert_error(self, needle, rankings, **extra):
        with self.assertRaises(ValidationError) as ctx:
            self.check(rankings, **extra)
        self.assertTrue(any(needle in e for e in ctx.exception.errors), ctx.exception.errors)

    def test_valid_run(self):
        ranked, scores, warnings = self.check(self.good)
        self.assertEqual(ranked["q2"], [("a", 1), ("b", 1)])
        self.assertEqual(scores, {})
        self.assertEqual(warnings, [])

    def test_identifier_and_page_errors(self):
        for needle, value in [("one-based integer", ref("a", 1.0)), ("one-based integer", ref("a", True)),
                              ("one-based integer", ref("a", 0)), ("one-based integer", ref("a", "2")),
                              ("must be a string", {"document_id": 3, "page": 1}),
                              ("did not select", ref("b", 1)), ("does not exist", ref("a", 7)),
                              ("must be an object", ["a", 1]), ("score must be a number", ref("a", 1, "high"))]:
            with self.subTest(value=value):
                self.assert_error(needle, {**self.good, "q1": [value]})

    def test_case_set_errors(self):
        self.assert_error("missing rankings", {"q1": [], "q2": []})
        self.assert_error("other split", {**self.good, "h1": []})
        self.assert_error("unknown case IDs", {**self.good, "zzz": []})
        self.assert_error("must be a list", {**self.good, "q1": {"a": 1}})
        self.assert_error("hash to", self.good, dataset_sha256="0" * 64)
        self.assert_error("declares split", self.good, split="test")
        self.assert_error("run_metadata must be an object", self.good, run_metadata=[])

    def test_collects_errors_from_many_positions(self):
        with self.assertRaises(ValidationError) as ctx:
            self.check({"q1": [ref("a", 0), ref("b", 1)], "q2": [ref("z", 1)]})
        self.assertGreaterEqual(len(ctx.exception.errors), 4)

    def test_score_warnings(self):
        _, scores, warnings = self.check({**self.good, "q2": [ref("a", 1, 0.1), ref("b", 1, 0.9)]})
        self.assertIn("q2", scores)
        self.assertTrue(any("descending" in w for w in warnings))
        _, scores, warnings = self.check({**self.good, "q2": [ref("a", 1, 0.9), ref("b", 1)]})
        self.assertNotIn("q2", scores)
        self.assertTrue(any("only some" in w for w in warnings))


class HeldoutTests(unittest.TestCase):
    def test_heldout_requires_explicit_permission(self):
        ds = build()
        run = run_for(ds, {"h1": [ref("t", 1)]})
        with self.assertRaises(ValidationError):
            score_run(ds, run, 1, "test")
        report = score_run(ds, run, 1, "test", allow_heldout=True)
        self.assertTrue(report["heldout"])
        self.assertEqual(report["means"]["recall"], 1.0)

    def test_unknown_split(self):
        ds = build()
        with self.assertRaises(ValidationError):
            score_run(ds, run_for(ds, {}), 1, "nope", allow_heldout=True)


if __name__ == "__main__":
    unittest.main()
