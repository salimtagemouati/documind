"""One table for several runs of one split: means, categories and paired differences.

    python3 eval/retrievers/table.py --dataset DATASET --split dev --out FILE.md NAME=RUN.json ...

The first run is the reference. The p-value is a two-sided exact sign test over the questions
whose nDCG differs; it is not corrected for making several comparisons.
"""
from __future__ import annotations

import argparse
import sys
from math import comb
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from pagegold.data import load_dataset, load_run  # noqa: E402
from pagegold.score import score_run  # noqa: E402


def sign_test(better: int, worse: int) -> float:
    n = better + worse
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(better, worse) + 1)) / 2 ** n) if n else 1.0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--split", default="dev")
    parser.add_argument("--scope", default="selected")
    parser.add_argument("--allow-heldout", action="store_true")
    parser.add_argument("-k", type=int, default=3)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("runs", nargs="+", metavar="NAME=RUN")
    args = parser.parse_args(argv)
    dataset = load_dataset(args.dataset)
    reports = {}
    for item in args.runs:
        name, _, path = item.partition("=")
        reports[name] = score_run(dataset, load_run(path), args.k, args.split, args.allow_heldout, args.scope)
    first = next(iter(reports))
    base = {c["id"]: c["ndcg"] for c in reports[first]["cases"]}
    lines = [f"# {dataset.version}, {args.split}, {args.scope} scope, K={args.k}", "",
             f"{len(base)} questions with evidence. Better and worse count questions against {first}.", "",
             "| Run | Recall | Complete | MRR | nDCG | Better | Worse | Sign test p |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, report in reports.items():
        change = [c["ndcg"] - base[c["id"]] for c in report["cases"]]
        better, worse, m = sum(c > 1e-9 for c in change), sum(c < -1e-9 for c in change), report["means"]
        tail = "- | - | -" if name == first else f"{better} | {worse} | {sign_test(better, worse):.3f}"
        lines.append(f"| {name} | {m['recall']:.4f} | {m['complete']:.4f} | {m['rr']:.4f} | {m['ndcg']:.4f} | {tail} |")
    categories = [c for c, v in reports[first]["by_category"].items() if v["means"]]
    lines += ["", "nDCG by category:", "", "| Run | " + " | ".join(categories) + " |", "| --- |" + " ---: |" * len(categories)]
    lines += [f"| {name} | " + " | ".join(f"{r['by_category'][c]['means']['ndcg']:.2f}" for c in categories) + " |"
              for name, r in reports.items()]
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
