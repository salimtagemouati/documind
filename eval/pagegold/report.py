"""Markdown renderings of score and comparison reports."""
from __future__ import annotations

from .metrics import METRICS

LABELS = {"precision": "Precision", "recall": "Recall", "success": "Success", "complete": "Complete",
          "rr": "MRR", "ndcg": "nDCG"}


def cell(value) -> str:
    """Escape text for a Markdown table cell."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def num(value, signed=False) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.4f}" if signed else f"{value:.4f}"


def pages(refs) -> str:
    return ", ".join(f"{cell(doc)} p{page}" for doc, page in refs) or "—"


def _intro(report: dict, title: str) -> list[str]:
    ds = report["dataset"]
    lines = [f"# {title}", "",
             f"Dataset `{cell(ds['version'])}` · SHA-256 `{ds['sha256']}` · split `{cell(report['split'])}`"
             + (" (held out)" if report["heldout"] else "") + f" · scope `{report['scope']}` · K={report['k']} · pagegold {report['tool_version']}",
             "", f"> {report['notice']}", ""]
    return lines


def score_markdown(report: dict) -> str:
    k = report["k"]
    counts = report["counts"]
    lines = _intro(report, f"Retrieval at K={k}: {cell(report['run']['label'])}")
    lines += [f"{counts['with_gold']} cases with gold evidence; {counts['without_gold']} without. "
              f"{counts['gold_exceeds_k']} case(s) have more gold pages than K, so Recall and Complete cannot reach 1. "
              f"{counts['unstable_ties']} case(s) have tied scores whose order can change a metric.", "",
              "| Metric | Mean |", "| --- | ---: |"]
    lines += [f"| {LABELS[m]}@{k} | {num(report['means'][m])} |" for m in METRICS]
    lines += ["", "## By category", "", "| Category | With gold | Without gold | Recall | MRR | nDCG |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, entry in report["by_category"].items():
        means = entry["means"] or {}
        lines.append(f"| {cell(name)} | {entry['cases_with_gold']} | {entry['cases_without_gold']} | "
                     f"{num(means.get('recall'))} | {num(means.get('rr'))} | {num(means.get('ndcg'))} |")
    lines += ["", "## Cases", "", "| Case | Category | Recall | RR | Ranked pages | Missing gold pages |",
              "| --- | --- | ---: | ---: | --- | --- |"]
    for row in report["cases"]:
        lines.append(f"| {cell(row['id'])} | {cell(row['category'] or '')} | {num(row['recall'])} | {num(row['rr'])} | "
                     f"{pages(row['ranked'])} | {pages(row['missing'])} |")
    if report["without_gold"]:
        lines += ["", "## Cases without gold evidence", "",
                  "Retrieval cannot be scored here. Returned pages show what a generator would have to decline to use.",
                  "", "| Case | Category | Returned within K |", "| --- | --- | ---: |"]
        for row in report["without_gold"]:
            lines.append(f"| {cell(row['id'])} | {cell(row['category'] or '')} | {row['returned_within_k']} |")
    lines += _warnings(report)
    return "\n".join(lines) + "\n"


def _warnings(report: dict) -> list[str]:
    if not report["warnings"]:
        return []
    return ["", "## Warnings", ""] + [f"- {cell(w)}" for w in report["warnings"]]


def compare_markdown(report: dict, violations: list[str] | None = None) -> str:
    k = report["k"]
    s = report["summary"]
    sig = report["significance"]
    lines = _intro(report, f"Retrieval comparison at K={k}")
    verdict = "FAIL" if violations else "PASS"
    lines += [f"**Gate: {verdict}.** Baseline `{cell(report['baseline']['label'])}` → candidate "
              f"`{cell(report['candidate']['label'])}`.", ""]
    if violations:
        lines += [f"- {cell(v)}" for v in violations] + [""]
    lines += [f"{s['improved']} improved, {s['degraded']} degraded, {s['mixed']} mixed, {s['unchanged']} unchanged "
              f"(by Recall, RR and nDCG). {s['ranking_changed']} answerable ranking(s) changed. "
              f"{s['newly_missing_pages']} gold page(s) newly missing and {s['newly_found_pages']} newly found within K.",
              "", "| Metric | Baseline | Candidate | Δ |", "| --- | ---: | ---: | ---: |"]
    for m in METRICS:
        lines.append(f"| {LABELS[m]}@{k} | {num(report['baseline']['means'][m])} | "
                     f"{num(report['candidate']['means'][m])} | {num(report['mean_delta'][m], True)} |")
    ci = sig["bootstrap_ci95_mean_delta"]
    p = sig["sign_test_p"]
    lines += ["", f"Paired {LABELS[sig['metric']]}: {sig['improved']} up, {sig['degraded']} down, {sig['ties']} tied; "
              f"exact sign test p = {num(p) if p is not None else 'n/a'}; bootstrap 95% interval of the mean Δ "
              f"[{num(ci[0], True)}, {num(ci[1], True)}]." if ci else "No paired cases.",
              "Small benchmarks give wide intervals; treat them as a guide, not proof of a general improvement."]
    lines += ["", "## By category", "", "| Category | Cases | Baseline nDCG | Candidate nDCG | Δ |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for name, entry in report["by_category"].items():
        if entry["baseline"] is None:
            continue
        b, c = entry["baseline"]["ndcg"], entry["candidate"]["ndcg"]
        lines.append(f"| {cell(name)} | {entry['cases_with_gold']} | {num(b)} | {num(c)} | {num(c - b, True)} |")
    changed = [c for c in report["cases"] if c["status"] != "unchanged"]
    lines += ["", "## Changed cases", ""]
    if not changed:
        lines.append("No answerable case changed its metrics.")
    else:
        lines += ["| Case | Status | ΔRecall | ΔRR | ΔnDCG | Newly missing | Newly found | Gold rank changes |",
                  "| --- | --- | ---: | ---: | ---: | --- | --- | --- |"]
        for c in sorted(changed, key=lambda c: (c["status"] != "degraded", c["status"] != "mixed", c["id"])):
            moves = "; ".join(f"{cell(r['page'][0])} p{r['page'][1]}: {r['baseline_rank'] or '—'}→{r['candidate_rank'] or '—'}"
                              for r in c["gold_rank_changes"]) or "—"
            d = c["delta"]
            lines.append(f"| {cell(c['id'])} | {c['status']} | {num(d['recall'], True)} | {num(d['rr'], True)} | "
                         f"{num(d['ndcg'], True)} | {pages(c['newly_missing'])} | {pages(c['newly_found'])} | {moves} |")
    neg = [n for n in report["without_gold"]
           if n["baseline_returned_within_k"] != n["candidate_returned_within_k"]]
    if neg:
        lines += ["", "## Cases without gold evidence whose result count changed", "",
                  "| Case | Baseline returned | Candidate returned |", "| --- | ---: | ---: |"]
        lines += [f"| {cell(n['id'])} | {n['baseline_returned_within_k']} | {n['candidate_returned_within_k']} |"
                  for n in neg]
    lines += _warnings(report)
    return "\n".join(lines) + "\n"
