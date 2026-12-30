"""Run named retriever configurations on one split and summarise them with pagegold.

    python3 eval/retrievers/benchmark.py --split dev --out eval/results/v2/dev
    python3 eval/retrievers/benchmark.py --split dev --out DIR --extra documind-sqlite=PATH_TO_RUN

Writes one run file per configuration and scope plus ``summary.json`` and
``summary.md``. Scoring the held-out split requires ``--allow-heldout``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from lexical import retrieve  # noqa: E402
from pagegold.data import load_dataset, load_run  # noqa: E402
from pagegold.score import score_run  # noqa: E402

DATASET = HERE.parent / "datasets/v2/dataset.json"
CUTOFFS = (1, 3, 5)
# Configurations are frozen here before any held-out run. Experiments are listed in eval/EXPERIMENTS.md.
CONFIGS = {
    "bm25": ("bm25", {"k1": 1.2, "b": 0.75, "fold_accents": True, "stopwords": False}),
    "bm25-stopwords": ("bm25", {"k1": 1.2, "b": 0.75, "fold_accents": True, "stopwords": True}),
    "bm25-no-fold": ("bm25", {"k1": 1.2, "b": 0.75, "fold_accents": False, "stopwords": False}),
    "bm25-b0.3": ("bm25", {"k1": 1.2, "b": 0.3, "fold_accents": True, "stopwords": False}),
    "chargram-3-5": ("chargram", {"low": 3, "high": 5, "fold_accents": True}),
    "chargram-2-4": ("chargram", {"low": 2, "high": 4, "fold_accents": True}),
    "chargram-4-6": ("chargram", {"low": 4, "high": 6, "fold_accents": True}),
}


def write_summary(dataset, runs, split, allow_heldout, out):
    """Score (name, scope, run) triples and write summary.json and summary.md."""
    rows = []
    for name, scope, run in runs:
        for k in CUTOFFS:
            report = score_run(dataset, run, k, split, allow_heldout, scope)
            rows.append({"run": name, "scope": scope, "k": k, "means": report["means"],
                         "by_category": {c: v["means"] and v["means"]["ndcg"] for c, v in report["by_category"].items()}})
    summary = {"dataset_sha256": dataset.sha256, "dataset_version": dataset.version, "split": split, "rows": rows}
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    lines = [f"# {dataset.version} / {split}", "", f"Dataset SHA-256 `{dataset.sha256}`.", "",
             "| Run | Scope | K | Recall | Complete | MRR | nDCG |", "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in rows:
        m = row["means"]
        lines.append(f"| {row['run']} | {row['scope']} | {row['k']} | {m['recall']:.4f} | {m['complete']:.4f} | "
                     f"{m['rr']:.4f} | {m['ndcg']:.4f} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))



def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--split", default="dev")
    parser.add_argument("--allow-heldout", action="store_true")
    parser.add_argument("--configs", nargs="*", default=list(CONFIGS), choices=list(CONFIGS))
    parser.add_argument("--extra", action="append", default=[], metavar="NAME=RUN",
                        help="also score an existing selected-scope run file")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    dataset = load_dataset(args.dataset)
    view = dataset.public_view(args.split)
    args.out.mkdir(parents=True, exist_ok=True)
    runs = []
    for name in args.configs:
        method, options = CONFIGS[name]
        for scope in ("selected", "corpus"):
            run = {"dataset_sha256": dataset.sha256, "split": args.split, "scope": scope,
                   "run_metadata": {"name": name, "retriever": f"eval/retrievers/lexical.py {method}",
                                    "unit": "page", "top": args.top, "options": options},
                   "rankings": retrieve(view, method, args.top, scope, **options)}
            path = args.out / f"{name}.{scope}.json"
            path.write_text(json.dumps(run, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            runs.append((name, scope, run))
    for item in args.extra:
        name, _, path = item.partition("=")
        runs.append((name, "selected", load_run(path)))
    write_summary(dataset, runs, args.split, args.allow_heldout, args.out)


if __name__ == "__main__":
    main()
