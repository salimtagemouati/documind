"""Fit how much each sign counts, from practice questions, and write backend/app/services/excerpt_weights.json.

    backend/.venv/bin/python eval/demo/fit.py            # leave-one-file-out result, then the weights
    backend/.venv/bin/python eval/demo/fit.py --dry      # the result only

A logistic regression over (question, sentence) pairs. The practice questions are all sets already used, the questions a
local model wrote about 12 more files, and general questions put to files that cannot answer them.
"""
import argparse
import json
import math
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.environ.update(DATABASE_URL="sqlite+aiosqlite:///:memory:", SECRET_KEY="x" * 64, LOG_LEVEL="ERROR")
sys.path.insert(0, str(ROOT / "backend"))
from app.services import excerpt_answers as answers

SETS = [name for name in ("v1", "v2", "v3", "v4", "v5", "fit") if (HERE / "datasets" / name / "dataset.json").exists()]
SOFTNESS = 3.0


def evidence(documents, keys):
    return [{"document_id": key, "document_name": documents[key]["filename"], "content": page, "page_number": number}
            for key in keys for number, page in enumerate(documents[key]["pages"], 1)]


def pairs(question, items):
    """The signs of every sentence, or None when the question is not decided by them."""
    names = {item["document_id"]: item["document_name"] for item in items}
    texts = defaultdict(str)
    for item in items:
        texts[item["document_id"]] += "\n" + item["content"]
    reader = answers._Reader(question, items, texts, names)
    asked = answers._simplify(question).strip(" ?.!")
    clauses = answers._clauses(question)
    if (not reader.sentences or reader.missing_name() or len(clauses) != 1 or answers._TOPIC.search(asked) or answers._OVERVIEW.search(asked)
            or any(year not in reader.vocabulary for year in answers._YEAR.findall(asked))):
        return None
    terms = reader.terms(clauses[0])
    return (reader, answers.signs(reader, clauses[0], terms, answers._kind(clauses[0]))) if terms else None


def practice():
    """(files, expect, signs, 1 for each sentence that answers)."""
    rows, everything = [], {}
    for name in SETS:
        data = json.loads((HERE / "datasets" / name / "dataset.json").read_text())
        documents = {item["id"]: item for item in data["documents"]}
        everything |= documents
        for case in data["cases"]:
            found = pairs(case["question"], evidence(documents, case["documents"])) if case["expect"] != "either" else None
            if not found:
                continue
            reader, table = found
            wanted = [one for group in case["required"] for one in group] if case["expect"] == "answer" else []
            right = np.array([float(any(one in answers.re.sub(r"\s+", " ", s.text) for one in wanted) and s.document != case["wrong"][4:]
                                    and not (case["wrong"] and case["wrong"] in s.text)) for s in reader.sentences])
            if case["expect"] == "answer" and not right.any():
                continue
            rows.append((case["documents"], case["expect"], table, right, name, case["question"]))
    pick = random.Random(7)
    for question in (HERE / "unrelated.txt").read_text().splitlines():
        for key in pick.sample(sorted(everything), 4):
            found = pairs(question, evidence(everything, [key]))
            if found:
                rows.append(([key], "unrelated", found[1], np.zeros(len(found[1])), "unrelated", question))
    return rows


def fit(rows):
    table, right = np.concatenate([row[2] for row in rows]), np.concatenate([row[3] for row in rows])
    mean, spread = table.mean(axis=0), table.std(axis=0) + 1e-6
    scaled = np.column_stack([np.ones(len(table)), (table - mean) / spread])
    weight, pull = np.zeros(scaled.shape[1]), np.eye(scaled.shape[1]) * SOFTNESS
    pull[0, 0] = 0
    for _ in range(25):  # Newton's method
        chance = 1 / (1 + np.exp(-np.clip(scaled @ weight, -30, 30)))
        slope = scaled.T @ (chance - right) + pull @ weight
        weight = weight - np.linalg.solve((scaled * (chance * (1 - chance))[:, None]).T @ scaled + pull, slope)
    return {"base": weight[0], "weight": weight[1:].tolist(), "mean": mean.tolist(), "spread": spread.tolist()}


def left_out(rows):
    """Score each file with weights that never saw a question about it."""
    results = []
    for key in sorted({row[0][0] for row in rows}):
        fitted = fit([row for row in rows if key not in row[0]])
        for row in rows:
            if row[0][0] == key:
                chance = answers.chances(row[2], fitted)
                best = int(chance.argmax())
                results.append((chance[best], bool(row[3][best]), row[1], row[4], row[0], row[5]))
    return results


def show(results):
    counts = {kind: sum(item[2] == kind for item in results) for kind in ("answer", "decline", "unrelated")}
    print("from     right      other sentence   nothing to find   unrelated")
    for level in (0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6):
        over = [item for item in results if item[0] >= level]
        right = sum(item[2] == "answer" and item[1] for item in over)
        other = sum(item[2] == "answer" and not item[1] for item in over)
        print(f"{level:.2f}  {right:4}/{counts['answer']}   {other:8}   {sum(i[2] == 'decline' for i in over):10}/{counts['decline']}"
              f"   {sum(i[2] == 'unrelated' for i in over):8}/{counts['unrelated']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry", action="store_true")
    options = parser.parse_args()
    rows = practice()
    print(f"{len(rows)} questions, {sum(len(row[2]) for row in rows)} sentences. Each file scored with weights fitted without it:")
    results = left_out(rows)
    show(results)
    for name in SETS:
        print(name)
        show([item for item in results if item[3] == name])
    if not options.dry:
        rounded = {key: [round(x, 5) for x in value] if isinstance(value, list) else round(value, 5) for key, value in fit(rows).items()}
        assert all(map(math.isfinite, rounded["weight"]))
        answers.WEIGHTS.write_text(json.dumps({"signs": list(answers.SIGNS), **rounded}, indent=1) + "\n")
