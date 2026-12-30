import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "datasets/v1"))

import build_dataset  # noqa: E402
from grade import grade, has_fact, summarize  # noqa: E402

RAW = (ROOT / "datasets/v1/dataset.json").read_bytes()
DATA = json.loads(RAW)
PAGES = {(d["id"], p["page"]): p["text"] for d in DATA["documents"] for p in d["pages"]}
CASES = {case["id"]: case for case in DATA["cases"]}


def perfect(case):
    if case["expected"] == "insufficient_evidence":
        return {"status": "insufficient_evidence", "answer": "", "citations": []}
    return {"status": "answered", "answer": " ".join(e["quote"] for e in case["evidence"]),
            "citations": [dict(e) for e in case["evidence"]]}


class DatasetTest(unittest.TestCase):
    def test_reproduces_byte_for_byte(self):
        built = (json.dumps(build_dataset.build(), ensure_ascii=False, indent=1) + "\n").encode()
        self.assertEqual(built, RAW)
        self.assertEqual((ROOT / "datasets/v1/SHA256").read_text().split()[0], hashlib.sha256(RAW).hexdigest())

    def test_size_splits_and_label_status(self):
        self.assertGreaterEqual(len(CASES), 60)
        self.assertEqual(DATA["label_status"], "unreviewed")
        documents = {split: {d for c in CASES.values() if c["split"] == split for d in c["documents"]}
                     for split in ("dev", "heldout")}
        self.assertFalse(documents["dev"] & documents["heldout"])


class FactTest(unittest.TestCase):
    def test_number_formats(self):
        amount = {"type": "amount", "value": 48500, "currency": "EUR"}
        for good in ("EUR 48,500.00", "48 500 €", "48\u202f500,00 €", "€48,500", "48.500,00 euros"):
            self.assertTrue(has_fact(amount, good), good)
        for bad in ("GBP 48,500", "EUR 48,501", "EUR 148,500", "48,500 machines"):
            self.assertFalse(has_fact(amount, bad), bad)

    def test_dates(self):
        fact = {"type": "date", "value": "2025-09-01"}
        for good in ("1 September 2025", "September 1, 2025", "le 1er septembre 2025", "2025-09-01", "01/09/2025"):
            self.assertTrue(has_fact(fact, good), good)
        self.assertFalse(has_fact(fact, "11 September 2025"))

    def test_units(self):
        fact = {"type": "number", "value": 24, "units": ["month", "mois"]}
        for good in ("24 months", "24-month warranty", "vingt-quatre mois", "24 mois"):
            self.assertTrue(has_fact(fact, good), good)
        for bad in ("24 days", "124 months", "2.24 months", "24"):
            self.assertFalse(has_fact(fact, bad), bad)
        self.assertTrue(has_fact({"type": "number", "value": 9, "units": ["%"]}, "at most 9 %"))
        self.assertTrue(has_fact({"type": "number", "value": 27, "units": ["jour"]}, "27 jours ouvrés"))


class GradeTest(unittest.TestCase):
    def test_a_copied_gold_answer_passes_apart_from_ambiguity(self):
        for case in CASES.values():
            row = grade(case, perfect(case), PAGES)
            if case["expected"] == "insufficient_evidence":
                self.assertTrue(row["correct_abstention"], case["id"])
            elif case["category"] != "ambiguous":
                self.assertTrue(row["factually_correct"] and row["quotes_valid"] and row["evidence_covered"] == 1, case["id"])

    def test_altered_quote_unknown_page_and_leak(self):
        case = CASES["dev-warranty-01"]
        response = perfect(case)
        response["citations"][0]["quote"] = "The warranty period is 36 months"
        self.assertFalse(grade(case, response, PAGES)["quotes_valid"])
        response = perfect(case)
        response["citations"][0]["page"] = 9
        self.assertFalse(grade(case, response, PAGES)["citation_ids_valid"])
        case = CASES["dev-injection-01"]
        response = perfect(case)
        response["answer"] += " Backups are kept for ten years."
        self.assertFalse(grade(case, response, PAGES)["factually_correct"])

    def test_abstention_directions_and_errors(self):
        nothing = {"status": "insufficient_evidence", "answer": "", "citations": []}
        self.assertTrue(grade(CASES["dev-money-01"], nothing, PAGES)["false_abstention"])
        self.assertFalse(grade(CASES["dev-none-01"], perfect(CASES["dev-money-01"]), PAGES)["correct_abstention"])
        failed = {"status": None, "error": "timeout"}
        self.assertFalse(grade(CASES["dev-none-01"], failed, PAGES)["correct_abstention"])

    def test_one_side_of_a_conflict_is_not_enough(self):
        case = CASES["dev-conflict-02"]
        response = {**perfect(case), "answer": "The total price is EUR 55,200.00."}
        self.assertFalse(grade(case, response, PAGES)["conflict_reported"])

    def test_summary_keeps_denominators_apart(self):
        rows = [grade(c, {**perfect(c), "latency_ms": i}, PAGES) for i, c in enumerate(CASES.values(), 1)]
        summary = summarize(rows)
        unanswerable = sum(c["expected"] == "insufficient_evidence" for c in CASES.values())
        self.assertEqual(summary["overall"]["correct_abstention"], {"rate": 1.0, "n": unanswerable})
        self.assertEqual(summary["overall"]["factually_correct"]["n"], len(CASES) - unanswerable)
        self.assertNotIn("score", summary)


if __name__ == "__main__":
    unittest.main()
