"""Compare ways to combine BM25 and dense rankings, starting with who wins an exact RRF tie.

Two pages tie exactly when their ranks are swapped (1st and 2nd against 2nd and 1st), so a fixed
rule decides which one is shown first. Use the development split to choose a rule. Needs a vector cache written by ``dense.py``; contacts no model.

    python3 eval/retrievers/fusion.py --dataset DATASET --cache vectors.json --out DIR
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from benchmark import CONFIGS, DATASET  # noqa: E402
from dense import decode, digest  # noqa: E402
from lexical import retrieve  # noqa: E402
from pagegold.data import load_dataset  # noqa: E402
from pagegold.score import score_run  # noqa: E402

DEPTH = 30  # Candidates taken from each ranking.
# name: (RRF constant, weight of the dense ranking, who wins a tie). Weight 1 is plain RRF.
RULES = {
    "rrf, ties to keywords": (60, 1.0, "keyword"),
    "rrf, ties to embeddings": (60, 1.0, "dense"),
    "rrf k=10, ties to embeddings": (10, 1.0, "dense"),
    "rrf, embeddings x2": (60, 2.0, "dense"),
    "rrf, embeddings x3": (60, 3.0, "dense"),
}


BASE = "rrf, ties to keywords"  # What the application does.


def fuse(keyword: list, dense: list, k: int, weight: float, winner: str) -> tuple[list, bool]:
    """Return the fused order and whether an exact tie touches the first three places."""
    ranks = [{key: n for n, key in enumerate(ranking[:DEPTH], 1)} for ranking in (keyword, dense)]
    scores = {key: (1 / (k + ranks[0][key]) if key in ranks[0] else 0)
              + (weight / (k + ranks[1][key]) if key in ranks[1] else 0) for key in {**ranks[0], **ranks[1]}}
    first, second = ranks if winner == "keyword" else ranks[::-1]
    last = DEPTH + 1
    order = sorted(scores, key=lambda key: (-round(scores[key], 12), first.get(key, last), second.get(key, last), key))
    tied = any(abs(scores[a] - scores[b]) < 1e-12 for a, b in list(zip(order, order[1:]))[:3])
    return order, tied


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("-k", type=int, default=3)
    parser.add_argument("--split", default="dev")
    parser.add_argument("--allow-heldout", action="store_true")
    parser.add_argument("--rules", nargs="*", default=list(RULES), choices=list(RULES), metavar="RULE")
    args = parser.parse_args(argv)
    if args.split != "dev" and not args.allow_heldout:
        raise SystemExit(f"fusion.py: split '{args.split}' is held out; pass --allow-heldout to score it once")
    dataset = load_dataset(args.dataset)
    view = dataset.public_view(args.split)
    cache = json.loads(args.cache.read_text(encoding="utf-8"))
    vector = {key: decode(value) for key, value in cache["vectors"].items()}
    prefix = cache.get("passage_instruction", "")
    pages = [(doc["id"], page["page"], vector[digest(prefix + page["text"])])
             for doc in view["documents"] for page in doc["pages"]]
    method, options = CONFIGS["bm25"]
    rows = []
    for scope in ("selected", "corpus"):
        lexical = {key: [(item["document_id"], item["page"]) for item in ranking]
                   for key, ranking in retrieve(view, method, len(pages), scope, **options).items()}
        dense = {}
        for query in view["queries"]:
            asked = vector[digest(cache["query_instruction"] + query["question"])]
            scored = sorted((-sum(a * b for a, b in zip(asked, v)), n) for n, (doc, _, v) in enumerate(pages)
                            if scope == "corpus" or doc in query["document_ids"])
            dense[query["id"]] = [pages[n][:2] for _, n in scored]
        variants = {"keywords only": (lexical, None), "embeddings only": (dense, None)}
        for name, rule in ((name, RULES[name]) for name in dict.fromkeys([BASE, *args.rules])):
            fused = {key: fuse(lexical[key], dense[key], *rule) for key in lexical}
            answerable = [c["id"] for c in dataset.split_cases(args.split) if dataset.gold(c)]
            variants[name] = ({key: order for key, (order, _) in fused.items()},
                              sum(fused[key][1] for key in answerable))
        for name, (rankings, ties) in variants.items():
            run = {"dataset_sha256": dataset.sha256, "split": args.split, "scope": scope, "rankings": {
                key: [{"document_id": d, "page": p} for d, p in order[:10]] for key, order in rankings.items()}}
            report = score_run(dataset, run, args.k, args.split, args.allow_heldout, scope)
            rows.append({"rule": name, "scope": scope, "questions_with_a_tie_in_the_first_places": ties,
                         "means": report["means"], "ndcg_by_category": {
                             c: v["means"] and v["means"]["ndcg"] for c, v in report["by_category"].items()},
                         "ndcg_by_case": {c["id"]: c["ndcg"] for c in report["cases"]}})
    args.out.mkdir(parents=True, exist_ok=True)
    result = {"dataset_sha256": dataset.sha256, "split": args.split, "k": args.k, "model": cache["model"],
              "candidates": DEPTH, "rows": rows}
    (args.out / "fusion.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    lines = [f"# Combining keywords and embeddings ({dataset.version}, {args.split}, K={args.k})", "",
             f"Model `{cache['model']}`. BM25 and one vector per page, {DEPTH} candidates each. The last two columns "
             "compare questions with plain RRF, ties to keywords.", "",
             "| Rule | Scope | Recall | MRR | nDCG | Questions with a tie near the top | Better | Worse |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in rows:
        base = next(r for r in rows if r["scope"] == row["scope"] and r["rule"] == BASE)["ndcg_by_case"]
        change = [row["ndcg_by_case"][key] - base[key] for key in base]
        m, ties = row["means"], row["questions_with_a_tie_in_the_first_places"]
        lines.append(f"| {row['rule']} | {row['scope']} | {m['recall']:.4f} | {m['rr']:.4f} | {m['ndcg']:.4f} | "
                     f"{'-' if ties is None else ties} | {sum(c > 1e-9 for c in change)} | {sum(c < -1e-9 for c in change)} |")
    (args.out / "fusion.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
