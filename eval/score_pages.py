"""Score ranked page references against a frozen DocuMind development split."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

DATASET = Path(__file__).resolve().parent / "datasets/v1/dataset.json"


def page_key(ref):
    if (not isinstance(ref, dict) or not isinstance(ref.get("document_id"), str)
            or type(ref.get("page")) is not int or ref["page"] < 1):
        raise ValueError(f"Invalid page reference: {ref!r}")
    return ref["document_id"], ref["page"]


def score(dataset, run, k):
    if k < 1:
        raise ValueError("k must be positive")
    checksum = hashlib.sha256(dataset).hexdigest()
    if run.get("dataset_sha256") != checksum:
        raise ValueError("Dataset SHA-256 mismatch")
    data = json.loads(dataset)
    cases = [case for case in data["cases"] if case["split"] == "dev"]
    rankings = run.get("rankings")
    if not isinstance(rankings, dict) or set(rankings) != {case["id"] for case in cases}:
        raise ValueError("Provide exactly one ranking for every development case")
    pages = {(doc["id"], p["page"]) for doc in data["documents"] for p in doc["pages"]}
    details = []
    negatives = []
    for case in cases:
        key = case["id"]
        if not isinstance(rankings[key], list):
            raise TypeError(f"{key}: expected an ordered list")
        ranked = [page_key(ref) for ref in rankings[key]]
        if any(ref not in pages or ref[0] not in case["document_ids"] for ref in ranked):
            raise ValueError(f"{key}: unknown or out-of-scope page")
        gold = {page_key(ref) for ref in case["supporting_evidence"]}
        if not gold:
            negatives.append({"id": key, "returned_pages": len(ranked)})
            continue
        seen = set()
        hits = []
        for rank, page in enumerate(ranked[:k], 1):
            if page in gold and page not in seen:
                hits.append(rank)
                seen.add(page)
        dcg = sum(1 / math.log2(rank + 1) for rank in hits)
        ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(k, len(gold)) + 1))
        details.append({"id": key, "precision": len(hits) / k, "recall": len(hits) / len(gold),
                        "rr": 1 / hits[0] if hits else 0, "ndcg": dcg / ideal,
                        "ranked": ranked[:k], "missing": sorted(gold - seen)})
    metrics = {name: mean(row[name] for row in details) if details else None
               for name in ("precision", "recall", "rr", "ndcg")}
    return {"dataset_sha256": checksum, "split": "dev", "k": k, "means": metrics,
            "answerable": details, "without_gold_pages": negatives}


def markdown(report):
    k = report["k"]
    lines = [f"# Development retrieval at K={k}", "",
             f"Dataset SHA-256 `{report['dataset_sha256']}`", "",
             (f"{len(report['answerable'])} answerable cases and "
             f"{len(report['without_gold_pages'])} cases without gold evidence."), "",
             "| Metric | Mean |", "| --- | ---: |"]
    for metric, value in report["means"].items():
        label = "MRR" if metric == "rr" else metric
        lines.append(f"| {label}@{k} | {value:.4f} |" if value is not None else f"| {label}@{k} | n/a |")
    lines += ["", "| Case | Ranked pages | Missing gold pages |", "| --- | --- | --- |"]
    for row in report["answerable"]:
        ranked = ", ".join(f"{doc} p{page}" for doc, page in row["ranked"])
        missing = ", ".join(f"{doc} p{page}" for doc, page in row["missing"])
        lines.append(f"| {row['id']} | {ranked or '—'} | {missing or '—'} |")
    lines += ["", "| Case without gold pages | Returned candidates |", "| --- | ---: |"]
    for row in report["without_gold_pages"]:
        lines.append(f"| {row['id']} | {row['returned_pages']} |")
    return "\n".join(lines)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("-k", type=int, default=1)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args()
    try:
        report = score(args.dataset.read_bytes(), json.loads(args.run.read_text(), object_pairs_hook=unique_keys), args.k)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(2, f"Could not score rankings: {exc}\n")
    print(markdown(report) if args.format == "markdown" else json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
