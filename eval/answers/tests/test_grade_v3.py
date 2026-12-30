"""Grading of documind-answers-v3: neither relabelling nor refusing may improve a score."""
import hashlib
import json
import unittest
from pathlib import Path

from grade_v3 import grade, summarize

DATASET = Path(__file__).resolve().parents[1] / "datasets/v3/dataset.json"
PAGES = {("a", 1): "The fee is 40 euros.", ("b", 1): "The fee is 55 euros."}


def case(expected="answered", facts=("40",), wrong=("55",), gold=("a",)):
    return {"id": "x", "category": "c", "question_language": "en", "expected": expected,
            "facts": [{"type": "text", "any_of": [f]} for f in facts],
            "wrong": [{"type": "text", "any_of": list(wrong)}] if wrong else [],
            "evidence": [{"document": d, "page": 1, "quote": PAGES[d, 1]} for d in gold]}


def reply(status, answer="", *documents):
    return {"status": status, "answer": answer, "latency_ms": 5,
            "citations": [{"document": d, "page": 1, "quote": PAGES[d, 1]} for d in documents]}


class GradeV3(unittest.TestCase):
    def check(self, case_, response, **expected):
        row = grade(case_, response, PAGES)
        self.assertEqual({key: row[key] for key in expected}, expected)

    def test_a_value_of_another_entity_is_wrong_under_every_label(self):
        for status in ("answered", "extractive_fallback", "conflicting_evidence", "needs_clarification"):
            self.check(case(), reply(status, "It is 40, or 55.", "a", "b"), wrong_entity=True, correct=False, unsupported_answer=True)

    def test_refusing_an_answerable_question_is_counted(self):
        self.check(case(), reply("insufficient_evidence"), false_abstention=True, correct=False, unsupported_answer=None)
        total = summarize([grade(case(), reply("insufficient_evidence"), PAGES)])
        self.assertEqual((total["coverage"], total["answerable_correct"]), ({"count": 0, "n": 1}, {"count": 0, "n": 1}))

    def test_answering_an_unanswerable_question_is_wrong(self):
        nothing = case("insufficient_evidence", (), (), ())
        self.check(nothing, reply("extractive_fallback", "Page 1", "a"), correct=False, extractive_correct=False, correct_abstention=False)
        self.check(nothing, reply("insufficient_evidence"), correct=True, correct_abstention=True)

    def test_conflicts_need_both_versions_and_plain_questions_no_label(self):
        conflict = case("conflict", ("40", "55"), (), ("a", "b"))
        self.check(conflict, reply("conflicting_evidence", "40 and 55", "a", "b"), correct=True, conflict_detected=True,
                   conflict_labelled=True, citation_support=True)
        self.check(conflict, reply("answered", "40", "a"), correct=False, conflict_detected=False, citation_support=False)
        self.check(case(), reply("needs_clarification", "40, which one?", "a"), correct=False)

    def test_an_error_is_never_correct(self):
        self.check(case("insufficient_evidence", (), (), ()), {"status": None, "error": "timeout"}, correct=False)

    def test_the_dataset_matches_its_checksum_and_covers_the_brief(self):
        raw = DATASET.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), DATASET.with_name("SHA256").read_text().split()[0])
        data = json.loads(raw)
        splits = {doc["id"]: doc["split"] for doc in data["documents"]}
        self.assertGreaterEqual(len(data["cases"]), 60)
        for item in data["cases"]:
            self.assertEqual({splits[d] for d in item["documents"]}, {item["split"]})


if __name__ == "__main__":
    unittest.main()
