"""Score one run, or compare a baseline run with a candidate run."""
from __future__ import annotations

from . import __version__
from .data import DEV_SPLIT, Dataset, ValidationError, check_run
from .metrics import (
    METRICS,
    bootstrap_interval,
    case_metrics,
    first_rank,
    mean,
    sign_test,
    unstable_tie_groups,
)

STATUS_METRICS = ("recall", "rr", "ndcg")
NOTICE = ("Page-level retrieval metrics. They do not measure whether a generated answer is correct, "
          "faithful or appropriately abstains.")


def _guard_split(dataset: Dataset, split: str, allow_heldout: bool) -> bool:
    heldout = split != DEV_SPLIT
    if heldout and not allow_heldout:
        raise ValidationError("Held-out split refused", [
            f"split {split!r} is held out. Tune only on {DEV_SPLIT!r}. Score a frozen configuration on "
            f"{split!r} once, with --allow-heldout, and record that run."])
    dataset.split_cases(split)
    return heldout


def _header(dataset: Dataset, split: str, k: int, heldout: bool, scope: str) -> dict:
    return {"tool": "pagegold", "tool_version": __version__,
            "dataset": {"sha256": dataset.sha256, "version": dataset.version, "license": dataset.license},
            "split": split, "heldout": heldout, "scope": scope, "k": k, "notice": NOTICE}


def _label(run, fallback):
    meta = run.get("run_metadata") or {}
    return str(meta.get("name") or fallback)


def evaluate(dataset: Dataset, ranked: dict, scores: dict, split: str, k: int) -> tuple[list, list]:
    rows, negatives = [], []
    for case in dataset.split_cases(split):
        key = case["id"]
        pages = ranked[key]
        gold = dataset.gold(case)
        category = case.get("category")
        if not gold:
            negatives.append({"id": key, "category": category, "returned_pages": len(pages),
                              "returned_within_k": min(len(pages), k)})
            continue
        row = {"id": key, "category": category, **case_metrics(pages, gold, k),
               "gold_pages": len(gold),
               "ranked": [list(p) for p in pages[:k]],
               "missing": [list(p) for p in sorted(gold - set(pages[:k]))],
               "gold_ranks": [{"page": list(p), "rank": first_rank(pages, p)} for p in sorted(gold)]}
        if key in scores:
            row["unstable_ties"] = unstable_tie_groups(pages, scores[key], gold, k)
        rows.append(row)
    return rows, negatives


def _means(rows: list) -> dict:
    return {name: mean([row[name] for row in rows]) for name in METRICS}


def _by_category(rows: list, negatives: list) -> dict:
    out: dict = {}
    for row in rows:
        out.setdefault(row["category"] or "uncategorized", {"rows": [], "without_gold": 0})["rows"].append(row)
    for row in negatives:
        out.setdefault(row["category"] or "uncategorized", {"rows": [], "without_gold": 0})["without_gold"] += 1
    return {name: {"cases_with_gold": len(v["rows"]), "cases_without_gold": v["without_gold"],
                   "means": _means(v["rows"]) if v["rows"] else None}
            for name, v in sorted(out.items())}


def score_run(dataset: Dataset, run: dict, k: int, split: str = DEV_SPLIT, allow_heldout: bool = False,
              scope: str = "selected") -> dict:
    if type(k) is not int or k < 1:
        raise ValidationError("Invalid cutoff", [f"k must be a positive integer, got {k!r}"])
    heldout = _guard_split(dataset, split, allow_heldout)
    ranked, scores, warnings = check_run(dataset, run, split, scope)
    rows, negatives = evaluate(dataset, ranked, scores, split, k)
    report = _header(dataset, split, k, heldout, scope)
    report.update({
        "run": {"label": _label(run, "run"), "metadata": run.get("run_metadata")},
        "counts": {"cases": len(rows) + len(negatives), "with_gold": len(rows), "without_gold": len(negatives),
                   "gold_exceeds_k": sum(row["gold_pages"] > k for row in rows),
                   "unstable_ties": sum(bool(row.get("unstable_ties")) for row in rows)},
        "means": _means(rows),
        "by_category": _by_category(rows, negatives),
        "without_gold_mean_returned_within_k": mean([n["returned_within_k"] for n in negatives]),
        "cases": rows,
        "without_gold": negatives,
        "warnings": dataset.warnings + warnings,
    })
    return report


def _status(before: dict, after: dict) -> str:
    up = any(after[m] > before[m] for m in STATUS_METRICS)
    down = any(after[m] < before[m] for m in STATUS_METRICS)
    return "mixed" if up and down else "improved" if up else "degraded" if down else "unchanged"


def compare_runs(dataset: Dataset, baseline: dict, candidate: dict, k: int, split: str = DEV_SPLIT,
                 allow_heldout: bool = False, primary: str = "ndcg", seed: int = 0, scope: str = "selected") -> dict:
    if primary not in METRICS:
        raise ValidationError("Invalid primary metric", [f"choose one of {', '.join(METRICS)}"])
    base = score_run(dataset, baseline, k, split, allow_heldout, scope)
    cand = score_run(dataset, candidate, k, split, allow_heldout, scope)
    base_ranked, _, _ = check_run(dataset, baseline, split, scope)
    cand_ranked, _, _ = check_run(dataset, candidate, split, scope)
    cand_rows = {row["id"]: row for row in cand["cases"]}
    cases, summary = [], {"improved": 0, "degraded": 0, "mixed": 0, "unchanged": 0,
                          "ranking_changed": 0, "newly_missing_pages": 0, "newly_found_pages": 0}
    for b in base["cases"]:
        c = cand_rows[b["id"]]
        gold = {tuple(r["page"]) for r in b["gold_ranks"]}
        found_b = {tuple(p) for p in b["ranked"]} & gold
        found_c = {tuple(p) for p in c["ranked"]} & gold
        status = _status(b, c)
        changed = base_ranked[b["id"]] != cand_ranked[b["id"]]
        summary[status] += 1
        summary["ranking_changed"] += changed
        summary["newly_missing_pages"] += len(found_b - found_c)
        summary["newly_found_pages"] += len(found_c - found_b)
        rank_changes = [{"page": rb["page"], "baseline_rank": rb["rank"], "candidate_rank": rc["rank"]}
                        for rb, rc in zip(b["gold_ranks"], c["gold_ranks"]) if rb["rank"] != rc["rank"]]
        cases.append({"id": b["id"], "category": b["category"], "status": status, "ranking_changed": changed,
                      "baseline": {m: b[m] for m in METRICS}, "candidate": {m: c[m] for m in METRICS},
                      "delta": {m: c[m] - b[m] for m in METRICS},
                      "newly_missing": [list(p) for p in sorted(found_b - found_c)],
                      "newly_found": [list(p) for p in sorted(found_c - found_b)],
                      "gold_rank_changes": rank_changes,
                      "baseline_ranked": b["ranked"], "candidate_ranked": c["ranked"]})
    cand_neg = {row["id"]: row for row in cand["without_gold"]}
    negatives = []
    for row in base["without_gold"]:
        other = cand_neg[row["id"]]
        negatives.append({"id": row["id"], "category": row["category"],
                          "baseline_returned_within_k": row["returned_within_k"],
                          "candidate_returned_within_k": other["returned_within_k"],
                          "ranking_changed": base_ranked[row["id"]] != cand_ranked[row["id"]]})
    deltas = [case["delta"][primary] for case in cases]
    better = sum(d > 0 for d in deltas)
    worse = sum(d < 0 for d in deltas)
    report = _header(dataset, split, k, base["heldout"], scope)
    report.update({
        "baseline": {"label": _label(baseline, "baseline"), "metadata": baseline.get("run_metadata"),
                     "means": base["means"]},
        "candidate": {"label": _label(candidate, "candidate"), "metadata": candidate.get("run_metadata"),
                      "means": cand["means"]},
        "mean_delta": {m: (cand["means"][m] - base["means"][m]) if base["means"][m] is not None else None
                       for m in METRICS},
        "by_category": {name: {"baseline": entry["means"], "candidate": cand["by_category"][name]["means"],
                               "cases_with_gold": entry["cases_with_gold"]}
                        for name, entry in base["by_category"].items()},
        "summary": summary,
        "significance": {"metric": primary, "improved": better, "degraded": worse, "ties": len(deltas) - better - worse,
                         "sign_test_p": sign_test(better, worse),
                         "bootstrap_ci95_mean_delta": bootstrap_interval(deltas, seed=seed),
                         "bootstrap_resamples": 2000, "bootstrap_seed": seed},
        "cases": cases,
        "without_gold": negatives,
        "warnings": sorted(set(base["warnings"] + cand["warnings"])),
    })
    return report


def check_thresholds(report: dict, max_mean_drop: dict | None = None, max_degraded: int | None = None,
                     fail_on_newly_missing: bool = False) -> list[str]:
    """Return human-readable threshold violations; empty means the gate passes."""
    violations = []
    for metric, allowed in (max_mean_drop or {}).items():
        if metric not in METRICS:
            raise ValidationError("Invalid threshold", [f"unknown metric {metric!r}; choose from {', '.join(METRICS)}"])
        delta = report["mean_delta"][metric]
        if delta is not None and -delta > allowed + 1e-12:
            violations.append(f"mean {metric}@{report['k']} fell by {-delta:.4f} (allowed {allowed:.4f})")
    degraded = report["summary"]["degraded"] + report["summary"]["mixed"]
    if max_degraded is not None and degraded > max_degraded:
        ids = [c["id"] for c in report["cases"] if c["status"] in ("degraded", "mixed")]
        violations.append(f"{degraded} case(s) degraded or mixed (allowed {max_degraded}): {', '.join(ids)}")
    if fail_on_newly_missing and report["summary"]["newly_missing_pages"]:
        ids = [c["id"] for c in report["cases"] if c["newly_missing"]]
        violations.append(f"{report['summary']['newly_missing_pages']} gold page(s) newly missing from the top "
                          f"{report['k']}: {', '.join(ids)}")
    return violations
