"""Explain the gap between the application's SQLite ranking and BM25, one rule at a time.

The first row re-implements ``_retrieve_sqlite_chunks`` on pages with the standard library; it
must score the same as the committed application run. Each later row switches one rule, first
alone and then cumulatively. Development data only: this is a diagnosis, not a selection.

    python3 eval/retrievers/ablation.py --out eval/results/v2/dev-ablation
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from lexical import normalize  # noqa: E402
from pagegold.data import load_dataset, load_run  # noqa: E402
from pagegold.score import score_run  # noqa: E402

DATASET = HERE.parent / "datasets/v2/dataset.json"
APP_RUN = HERE.parent / "results/v2/dev/documind-sqlite.selected.json"
# Each rule moves one property of the application ranking to what BM25 does.
RULES = {
    "fold": "fold accents and compatibility characters",
    "short": "keep words of one or two characters",
    "idf": "weight words by inverse page frequency instead of equally",
    "tf": "count repeated words, saturated and normalised by page length",
    "merge": "rank the selected documents together instead of one page per document first",
}


def tokens(text, rules):
    return re.findall(r"\w+", normalize(text, True) if "fold" in rules else text.lower())


def rank(view, rules, limit=10):
    pages = [(doc["id"], page["page"], Counter(tokens(page["text"], rules)))
             for doc in view["documents"] for page in doc["pages"]]
    lengths = [sum(tf.values()) for _, _, tf in pages]
    average = sum(lengths) / len(lengths)
    df = Counter(word for _, _, tf in pages for word in tf)
    rankings = {}
    for query in view["queries"]:
        words = tokens(query["question"], rules)
        # The application matches a set of words; BM25 counts a repeated query word twice.
        words = words if "short" in rules else [w for w in words if len(w) > 2] or words
        words = words if "tf" in rules else sorted(set(words))
        found = []
        for order, ((doc, page, tf), length) in enumerate(zip(pages, lengths)):
            if doc not in query["document_ids"]:
                continue
            norm = 1.2 * (0.25 + 0.75 * length / average)
            score = sum((math.log(1 + (len(pages) - df[w] + 0.5) / (df[w] + 0.5)) if "idf" in rules else 1.0)
                        * (tf[w] * 2.2 / (tf[w] + norm) if "tf" in rules else 1.0)
                        for w in words if w in tf)
            if score > 0:
                found.append((-score, order, doc, page))
        if len(query["document_ids"]) > 1 and "merge" not in rules:
            # Application: documents are ranked separately, in request order, then balanced.
            by_doc = [sorted(f for f in found if f[2] == d) for d in query["document_ids"]]
            found = [f[0] for f in by_doc if f] + [x for f in by_doc for x in f[1:]]
        else:
            found.sort()
        rankings[query["id"]] = [{"document_id": d, "page": p} for _, _, d, p in found[:limit]]
    return rankings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("-k", type=int, default=3)
    args = parser.parse_args(argv)
    dataset = load_dataset(DATASET)
    view = dataset.public_view("dev")
    steps = [("application rules", ())]
    steps += [(f"only {name}", (name,)) for name in RULES]
    steps += [("+ " + ", ".join(list(RULES)[:n]), tuple(list(RULES)[:n])) for n in range(2, len(RULES) + 1)]
    runs = [("application (committed run)", load_run(APP_RUN))]
    runs += [(name, {"dataset_sha256": dataset.sha256, "split": "dev", "scope": "selected",
                     "rankings": rank(view, set(rules))}) for name, rules in steps]
    rows, base = [], None
    for name, run in runs:
        report = score_run(dataset, run, args.k, "dev", False, "selected")
        cases = {c["id"]: c["ndcg"] for c in report["cases"]}
        if name == "application rules":
            base = cases
        changed = [] if base is None else [i for i in cases if abs(cases[i] - base[i]) > 1e-9]
        rows.append({"rules": name, "means": report["means"],
                     "better": [i for i in changed if cases[i] > base[i]],
                     "worse": [i for i in changed if cases[i] < base[i]]})
    args.out.mkdir(parents=True, exist_ok=True)
    result = {"dataset_sha256": dataset.sha256, "split": "dev", "scope": "selected", "k": args.k,
              "rules": RULES, "rows": rows}
    (args.out / "ablation.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    lines = [f"# Why BM25 beats the SQLite ranking ({dataset.version}, dev, selected scope, K={args.k})", "",
             "| Rules | Recall | MRR | nDCG | Better than application | Worse |", "| --- | ---: | ---: | ---: | --- | --- |"]
    for row in rows:
        m = row["means"]
        lines.append(f"| {row['rules']} | {m['recall']:.4f} | {m['rr']:.4f} | {m['ndcg']:.4f} | "
                     f"{', '.join(row['better']) or '-'} | {', '.join(row['worse']) or '-'} |")
    (args.out / "ablation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
