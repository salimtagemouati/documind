import csv
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from helpers import build
from pagegold.adapters import (
    AdapterError,
    from_haystack,
    from_langchain,
    from_llamaindex,
    page_refs,
)
from pagegold.data import ValidationError
from pagegold.review import FIELDS, export_packet, kappa, summarize


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.ds = build()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def form(self, name, reviewer, answers):
        path = self.dir / name
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, FIELDS)
            writer.writeheader()
            for case_id, pages in answers.items():
                writer.writerow({"case_id": case_id, "supporting_pages": pages,
                                 "no_supporting_page": "no" if pages else "yes", "reviewer_id": reviewer})
        return path

    def test_blind_export_hides_labels(self):
        export_packet(self.ds, "dev", self.dir / "blind", "blind")
        packet = (self.dir / "blind/packet.md").read_text()
        self.assertNotIn("Proposed pages", packet)
        self.assertIn("### `a:2`", packet)
        with (self.dir / "blind/form.csv").open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual({r["proposed_pages"] for r in rows}, {""})
        export_packet(self.ds, "dev", self.dir / "verify", "verify")
        self.assertIn("a:1; b:1", (self.dir / "verify/form.csv").read_text())

    def test_export_neutralises_spreadsheet_formulas(self):
        from helpers import tiny_dataset
        data = tiny_dataset()
        data["cases"][0]["question"] = "=HYPERLINK(\"http://x\")"
        export_packet(build(data), "dev", self.dir / "f", "blind")
        self.assertIn("'=HYPERLINK", (self.dir / "f/form.csv").read_text())

    def test_summary_flags_disagreements(self):
        a = self.form("a.csv", "r1", {"q1": "a:2", "q2": "a:1; b:1", "n1": ""})
        b = self.form("b.csv", "r2", {"q1": "a:2", "q2": "a:1", "n1": ""})
        report = summarize(self.ds, "dev", [a, b], "blind")
        self.assertEqual(report["confirmed"], 2)
        self.assertEqual([r["id"] for r in report["needs_adjudication"]], ["q2"])
        self.assertEqual(len(report["agreement"]), 3)

    def test_rejects_incomplete_or_duplicate_reviews(self):
        a = self.form("a.csv", "r1", {"q1": "a:2", "q2": "a:1", "n1": ""})
        with self.assertRaises(ValidationError):
            summarize(self.ds, "dev", [a], "blind")
        with self.assertRaises(ValidationError):
            summarize(self.ds, "dev", [a, self.form("b.csv", "r1", {"q1": "a:2", "q2": "a:1", "n1": ""})], "blind")
        bad = self.form("c.csv", "r3", {"q1": "b:1", "q2": "a:1"})
        with self.assertRaises(ValidationError) as ctx:
            summarize(self.ds, "dev", [a, bad], "blind")
        self.assertTrue(any("not a page" in e for e in ctx.exception.errors))
        self.assertTrue(any("not reviewed" in e for e in ctx.exception.errors))

    def test_kappa(self):
        self.assertEqual(kappa([True, False], [True, False]), 1.0)
        self.assertIsNone(kappa([True, True], [True, True]))
        self.assertAlmostEqual(kappa([True, True, False, False], [True, False, True, False]), 0.0)


class AdapterTests(unittest.TestCase):
    def test_langchain_zero_based_pages_and_id_map(self):
        docs = [SimpleNamespace(metadata={"source": "/x/a.pdf", "page": 0}),
                SimpleNamespace(metadata={"source": "/x/a.pdf", "page": 0})]
        self.assertEqual(from_langchain(docs, id_map={"/x/a.pdf": "a"}),
                         [{"document_id": "a", "page": 1}, {"document_id": "a", "page": 1}])

    def test_llamaindex_scores_and_labels(self):
        node = SimpleNamespace(node=SimpleNamespace(metadata={"file_name": "a", "page_label": "2"}), score=0.7)
        self.assertEqual(from_llamaindex([node]), [{"document_id": "a", "page": 2, "score": 0.7}])
        roman = SimpleNamespace(node=SimpleNamespace(metadata={"file_name": "a", "page_label": "iv"}), score=None)
        with self.assertRaises(AdapterError):
            from_llamaindex([roman])

    def test_haystack(self):
        doc = SimpleNamespace(meta={"file_path": "b", "page_number": 1}, score=None)
        self.assertEqual(from_haystack([doc]), [{"document_id": "b", "page": 1}])

    def test_generic_rejects_missing_values(self):
        with self.assertRaises(AdapterError):
            page_refs([{}], lambda x: x.get("d"), lambda x: 1)
        with self.assertRaises(AdapterError):
            page_refs([{"d": "a"}], lambda x: x["d"], lambda x: 0)


if __name__ == "__main__":
    unittest.main()
