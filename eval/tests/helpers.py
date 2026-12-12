import json
import sys
from pathlib import Path

EVAL = Path(__file__).resolve().parents[1]
if str(EVAL) not in sys.path:
    sys.path.insert(0, str(EVAL))

from pagegold.data import parse_dataset  # noqa: E402


def tiny_dataset(**overrides):
    data = {
        "version": "tiny-1", "license": "CC0-1.0",
        "documents": [
            {"id": "a", "split": "dev", "pages": [{"page": 1, "text": "Alpha one"}, {"page": 2, "text": "Alpha two"},
                                                   {"page": 3, "text": "Alpha three"}]},
            {"id": "b", "split": "dev", "pages": [{"page": 1, "text": "Beta one"}]},
            {"id": "t", "split": "test", "pages": [{"page": 1, "text": "Test one"}]},
        ],
        "cases": [
            {"id": "q1", "split": "dev", "category": "direct", "question": "alpha two?", "document_ids": ["a"],
             "supporting_evidence": [{"document_id": "a", "page": 2, "quote": "Alpha two"}]},
            {"id": "q2", "split": "dev", "category": "cross", "question": "alpha and beta?", "document_ids": ["a", "b"],
             "supporting_evidence": [{"document_id": "a", "page": 1}, {"document_id": "b", "page": 1}]},
            {"id": "n1", "split": "dev", "category": "unanswerable", "question": "gamma?", "document_ids": ["a"],
             "supporting_evidence": []},
            {"id": "h1", "split": "test", "category": "direct", "question": "test?", "document_ids": ["t"],
             "supporting_evidence": [{"document_id": "t", "page": 1}]},
        ],
    }
    data.update(overrides)
    return data


def build(data=None):
    return parse_dataset(json.dumps(data or tiny_dataset()).encode())


def ref(doc, page, score=None):
    out = {"document_id": doc, "page": page}
    if score is not None:
        out["score"] = score
    return out


def run_for(dataset, rankings, name=None, split=None):
    run = {"dataset_sha256": dataset.sha256, "rankings": rankings}
    if name:
        run["run_metadata"] = {"name": name}
    if split:
        run["split"] = split
    return run
