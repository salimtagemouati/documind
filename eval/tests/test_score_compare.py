import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import EVAL, build, ref, run_for, tiny_dataset
from pagegold.data import load_dataset, load_run
from pagegold.report import cell, compare_markdown, score_markdown
from pagegold.score import check_thresholds, compare_runs, score_run


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.ds = build()

    def test_report_contents(self):
        run = run_for(self.ds, {"q1": [ref("a", 1, 0.5), ref("a", 2, 0.5)], "q2": [ref("a", 1)], "n1": [ref("a", 3)]})
        report = score_run(self.ds, run, 2)
        self.assertEqual(report["counts"], {"cases": 3, "with_gold": 2, "without_gold": 1, "gold_exceeds_k": 0,
                                            "unstable_ties": 1})
        q2 = report["cases"][1]
        self.assertEqual(q2["missing"], [["b", 1]])
        self.assertEqual(q2["gold_ranks"], [{"page": ["a", 1], "rank": 1}, {"page": ["b", 1], "rank": None}])
        self.assertEqual(report["cases"][0]["unstable_ties"], [[1, 2]])
        self.assertEqual(report["without_gold"][0]["returned_within_k"], 1)
        self.assertEqual(report["by_category"]["unanswerable"]["cases_without_gold"], 1)
        self.assertIn("do not measure whether a generated answer is correct", report["notice"])
        markdown = score_markdown(report)
        self.assertIn("| q2 | cross | 0.5000 | 1.0000 | a p1 | b p1 |", markdown)

    def test_markdown_escapes_pipes(self):
        self.assertEqual(cell("a|b\nc"), "a\\|b c")
        data = tiny_dataset()
        data["cases"][0]["id"] = "x|y"
        ds = build(data)
        report = score_run(ds, run_for(ds, {"x|y": [], "q2": [], "n1": []}), 1)
        self.assertIn("| x\\|y |", score_markdown(report))


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.ds = build()
        self.base = run_for(self.ds, {"q1": [ref("a", 2)], "q2": [ref("a", 1), ref("b", 1)], "n1": []}, "base")

    def test_identical_runs_pass_strict_gate(self):
        report = compare_runs(self.ds, self.base, self.base, 2)
        self.assertEqual(report["summary"]["unchanged"], 2)
        self.assertEqual(check_thresholds(report, {"recall": 0, "ndcg": 0}, 0, True), [])
        self.assertIsNone(report["significance"]["sign_test_p"])

    def test_detects_degradation_and_rank_changes(self):
        cand = run_for(self.ds, {"q1": [ref("a", 1), ref("a", 2)], "q2": [ref("a", 1), ref("a", 2), ref("b", 1)],
                                 "n1": [ref("a", 1)]}, "cand")
        report = compare_runs(self.ds, self.base, cand, 2)
        by_id = {c["id"]: c for c in report["cases"]}
        self.assertEqual(by_id["q1"]["status"], "degraded")
        self.assertEqual(by_id["q1"]["gold_rank_changes"], [{"page": ["a", 2], "baseline_rank": 1, "candidate_rank": 2}])
        self.assertEqual(by_id["q2"]["newly_missing"], [["b", 1]])
        self.assertEqual(report["summary"]["newly_missing_pages"], 1)
        self.assertEqual(report["without_gold"][0]["candidate_returned_within_k"], 1)
        self.assertAlmostEqual(report["mean_delta"]["recall"], -0.25)
        violations = check_thresholds(report, {"recall": 0.1}, 0, True)
        self.assertEqual(len(violations), 3)
        self.assertEqual(check_thresholds(report, {"recall": 0.25}), [])
        self.assertIn("**Gate: FAIL.**", compare_markdown(report, violations))

    def test_mixed_status(self):
        data = tiny_dataset()
        data["cases"][1]["supporting_evidence"] = [ref("a", 1), ref("a", 2), ref("b", 1)]
        ds = build(data)
        base = run_for(ds, {"q1": [], "q2": [ref("a", 1), ref("a", 3)], "n1": []})
        cand = run_for(ds, {"q1": [], "q2": [ref("a", 3), ref("a", 2), ref("b", 1)], "n1": []})
        case = compare_runs(ds, base, cand, 3)["cases"][1]
        self.assertEqual(case["status"], "mixed")
        self.assertGreater(case["delta"]["recall"], 0)
        self.assertLess(case["delta"]["rr"], 0)

    def test_runs_must_match(self):
        other = build(tiny_dataset(version="tiny-2"))
        bad = run_for(other, {"q1": [], "q2": [], "n1": []})
        with self.assertRaises(ValueError):
            compare_runs(self.ds, self.base, bad, 2)


class LegacySnapshotTests(unittest.TestCase):
    """The December 2026 published v1 development numbers must keep reproducing."""

    def test_v1_snapshot_reproduces_published_means(self):
        ds = load_dataset(EVAL / "datasets/v1/dataset.json")
        report = score_run(ds, load_run(EVAL / "examples/sqlite-dev.json"), 2)
        rounded = {k: round(v, 4) for k, v in report["means"].items()}
        self.assertEqual(rounded, {"precision": 0.5, "recall": 0.9643, "success": 0.9643, "complete": 0.9643,
                                   "rr": 0.9286, "ndcg": 0.9379})
        self.assertEqual(report["counts"]["with_gold"], 28)
        self.assertEqual([c["id"] for c in report["cases"] if c["missing"]], ["delta-07"])


class CliTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "pagegold", *map(str, args)], cwd=EVAL,
                              capture_output=True, text=True)

    def test_exit_codes_and_outputs(self):
        ds = build()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "d.json").write_bytes(ds.raw)
            base = run_for(ds, {"q1": [ref("a", 2)], "q2": [ref("a", 1), ref("b", 1)], "n1": []})
            cand = run_for(ds, {"q1": [ref("a", 1)], "q2": [ref("a", 1), ref("b", 1)], "n1": []})
            (tmp / "b.json").write_text(json.dumps(base))
            (tmp / "c.json").write_text(json.dumps(cand))
            (tmp / "bad.json").write_text('{"dataset_sha256": "x", "rankings": {}}')
            ok = self.cli("score", tmp / "b.json", "--dataset", tmp / "d.json", "-k", 2, "--format", "json",
                          "--markdown-out", tmp / "r.md")
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertEqual(json.loads(ok.stdout)["means"]["recall"], 1.0)
            self.assertTrue((tmp / "r.md").read_text().startswith("# Retrieval at K=2"))
            gate = self.cli("compare", tmp / "b.json", tmp / "c.json", "--dataset", tmp / "d.json",
                            "--max-mean-drop", "recall=0", "--json-out", tmp / "cmp.json")
            self.assertEqual(gate.returncode, 1, gate.stderr)
            self.assertFalse(json.loads((tmp / "cmp.json").read_text())["gate"]["passed"])
            self.assertEqual(self.cli("compare", tmp / "b.json", tmp / "b.json", "--dataset", tmp / "d.json",
                                      "--max-degraded", 0, "--fail-on-newly-missing").returncode, 0)
            bad = self.cli("score", tmp / "bad.json", "--dataset", tmp / "d.json")
            self.assertEqual(bad.returncode, 2)
            self.assertIn("missing rankings", bad.stderr)
            self.assertNotIn("Traceback", bad.stderr)
            self.assertEqual(self.cli("score", tmp / "nope.json", "--dataset", tmp / "d.json").returncode, 2)
            self.assertEqual(self.cli("compare", tmp / "b.json", tmp / "b.json", "--dataset", tmp / "d.json",
                                      "--max-mean-drop", "recall").returncode, 2)
            valid = self.cli("validate", "--dataset", tmp / "d.json", "--run", tmp / "b.json")
            self.assertEqual(valid.returncode, 0, valid.stderr)
            queries = self.cli("queries", "--dataset", tmp / "d.json")
            self.assertNotIn("supporting_evidence", queries.stdout)

    def test_legacy_script_defaults(self):
        out = subprocess.run([sys.executable, "score_pages.py", "examples/sqlite-dev.json", "-k", "2"], cwd=EVAL,
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertAlmostEqual(json.loads(out.stdout)["means"]["ndcg"], 0.9379, places=4)


if __name__ == "__main__":
    unittest.main()


class ScopeTests(unittest.TestCase):
    def test_corpus_scope_allows_other_documents_in_split_only(self):
        ds = build()
        rankings = {"q1": [ref("b", 1), ref("a", 2)], "q2": [], "n1": []}
        with self.assertRaises(ValueError):
            score_run(ds, run_for(ds, rankings), 2)
        report = score_run(ds, run_for(ds, rankings), 2, scope="corpus")
        self.assertEqual(report["cases"][0]["rr"], 0.5)
        self.assertEqual(report["scope"], "corpus")
        with self.assertRaises(ValueError):
            score_run(ds, run_for(ds, {**rankings, "q1": [ref("t", 1)]}), 2, scope="corpus")

    def test_cli_defaults_to_declared_split_and_scope(self):
        ds = build()
        run = {**run_for(ds, {"h1": [ref("t", 1)]}, split="test"), "scope": "corpus"}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "d.json").write_bytes(ds.raw)
            (tmp / "r.json").write_text(json.dumps(run))
            args = [sys.executable, "-m", "pagegold", "score", str(tmp / "r.json"), "--dataset", str(tmp / "d.json"),
                    "--format", "json"]
            refused = subprocess.run(args, cwd=EVAL, capture_output=True, text=True)
            self.assertEqual(refused.returncode, 2)
            self.assertIn("held out", refused.stderr)
            ok = subprocess.run(args + ["--allow-heldout"], cwd=EVAL, capture_output=True, text=True)
            report = json.loads(ok.stdout)
            self.assertEqual((report["split"], report["scope"]), ("test", "corpus"))


class BenchmarkDatasetTests(unittest.TestCase):
    def test_v2_is_reproducible_and_valid(self):
        import importlib.util
        path = EVAL / "datasets/v2/build_dataset.py"
        spec = importlib.util.spec_from_file_location("build_v2", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        committed = (EVAL / "datasets/v2/dataset.json").read_bytes()
        self.assertEqual(module.render().encode("utf-8"), committed)
        ds = load_dataset(EVAL / "datasets/v2/dataset.json")
        self.assertEqual(ds.sha256, (EVAL / "datasets/v2/SHA256").read_text().split()[0])
        self.assertEqual(ds.warnings, [])
        for split in ("dev", "test"):
            cases = ds.split_cases(split)
            categories = {c["category"] for c in cases}
            self.assertGreaterEqual(len(categories), 11)
            self.assertTrue(all(c["review_status"] == "unreviewed" for c in cases))
            self.assertTrue({"en", "fr"} <= {c["language"] for c in cases})
            self.assertTrue(all(ref.get("quote") for c in cases for ref in c["supporting_evidence"]))

    def test_v3_is_reproducible_and_valid(self):
        import importlib.util
        path = EVAL / "datasets/v3/build_dataset.py"
        spec = importlib.util.spec_from_file_location("build_v3", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.render().encode("utf-8"), (EVAL / "datasets/v3/dataset.json").read_bytes())
        ds = load_dataset(EVAL / "datasets/v3/dataset.json")
        self.assertEqual(ds.sha256, (EVAL / "datasets/v3/SHA256").read_text().split()[0])
        self.assertEqual(ds.warnings, [])
        texts = {key: page["text"] for key, page in ds.pages.items()}
        for split in ("dev", "heldout"):
            cases = ds.split_cases(split)
            self.assertEqual(len(cases), 60)
            self.assertEqual(sum(1 for c in cases if ds.gold(c)), 55)
            self.assertTrue(all(c["review_status"] == "unreviewed" for c in cases))
            for case in cases:
                for ref in case["supporting_evidence"]:
                    holders = [key for key, text in texts.items() if ref["quote"] in text]
                    self.assertEqual(holders, [(ref["document_id"], ref["page"])], case["id"])
        for document in ds.documents.values():
            self.assertGreaterEqual(len(document["pages"]), 10)

    def test_v1_remains_frozen(self):
        raw = (EVAL / "datasets/v1/dataset.json").read_bytes()
        import hashlib
        self.assertEqual(hashlib.sha256(raw).hexdigest(), (EVAL / "datasets/v1/SHA256").read_text().split()[0])
