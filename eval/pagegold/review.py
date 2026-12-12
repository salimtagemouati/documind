"""Independent human review of evidence labels.

``review-export`` writes a reading packet and a blank CSV form for one split.
In blind mode, the reviewer does not see the proposed evidence and selects
supporting pages from scratch. ``review-summarize`` compares two or more
completed forms with each other and with the dataset's labels. It never edits
the dataset: accepted changes belong in a new dataset version.
"""
from __future__ import annotations

import csv
import json
import sys
from itertools import combinations
from pathlib import Path

from .data import ValidationError, load_dataset

FIELDS = ["case_id", "question", "documents", "proposed_pages", "supporting_pages", "no_supporting_page",
          "confidence", "notes", "reviewer_id"]


def _safe(text: str) -> str:
    """Stop spreadsheet applications from evaluating a cell as a formula."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _ref(page) -> str:
    return f"{page[0]}:{page[1]}"


def export_packet(dataset, split: str, out: Path, mode: str) -> None:
    cases = dataset.split_cases(split)
    out.mkdir(parents=True, exist_ok=True)
    lines = [f"# Evidence review packet: {dataset.version} / {split} ({mode})", "",
             f"Dataset SHA-256 `{dataset.sha256}`.", "",
             "For each question, list every page that by itself, or together with the other listed pages, contains "
             "the information needed to answer it. Leave the list empty and answer `yes` under no_supporting_page "
             "if no page supports an answer. Judge only the page text. Do not consult other reviewers, model output "
             "or the dataset's labels." + (" Proposed pages are shown for verification; reject them freely." if mode == "verify" else ""),
             "", "Write pages as `document_id:page`, separated by `;`.", ""]
    shown_docs: set = set()
    for case in cases:
        lines += [f"## {case['id']}", "", f"**Question:** {case['question']}", "",
                  "**Documents:** " + ", ".join(f"`{d}`" for d in case["document_ids"]), ""]
        if mode == "verify":
            lines += ["**Proposed pages:** " + ("; ".join(_ref(p) for p in sorted(dataset.gold(case))) or "none"), ""]
        shown_docs.update(case["document_ids"])
    lines += ["# Documents", ""]
    for doc_id in sorted(shown_docs):
        doc = dataset.documents[doc_id]
        lines += [f"## `{doc_id}`: {doc.get('title', doc_id)}", ""]
        for page in doc["pages"]:
            lines += [f"### `{doc_id}:{page['page']}`", "", page["text"], ""]
    (out / "packet.md").write_text("\n".join(lines), encoding="utf-8")
    with (out / "form.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        for case in cases:
            writer.writerow({"case_id": _safe(case["id"]), "question": _safe(case["question"]),
                             "documents": _safe(";".join(case["document_ids"])),
                             "proposed_pages": "; ".join(_ref(p) for p in sorted(dataset.gold(case))) if mode == "verify" else "",
                             "supporting_pages": "", "no_supporting_page": "", "confidence": "", "notes": "",
                             "reviewer_id": ""})


def read_form(dataset, split: str, path: Path) -> tuple[str, dict]:
    cases = {case["id"]: case for case in dataset.split_cases(split)}
    errors, decisions, reviewers = [], {}, set()
    with path.open(newline="", encoding="utf-8") as handle:
        for line, row in enumerate(csv.DictReader(handle), 2):
            where = f"{path.name} line {line}"
            key = (row.get("case_id") or "").strip()
            if key not in cases:
                errors.append(f"{where}: unknown case {key!r} for split {split!r}")
                continue
            if key in decisions:
                errors.append(f"{where}: case {key!r} reviewed twice")
                continue
            reviewers.add((row.get("reviewer_id") or "").strip())
            pages = set()
            for token in filter(None, (t.strip() for t in (row.get("supporting_pages") or "").split(";"))):
                doc_id, _, number = token.rpartition(":")
                if doc_id not in cases[key]["document_ids"] or not number.isdigit() or (doc_id, int(number)) not in dataset.pages:
                    errors.append(f"{where}: {token!r} is not a page of this case's documents")
                    continue
                pages.add((doc_id, int(number)))
            none = (row.get("no_supporting_page") or "").strip().lower()
            if none not in ("yes", "no"):
                errors.append(f"{where}: no_supporting_page must be yes or no")
            elif (none == "yes") == bool(pages):
                errors.append(f"{where}: answer no_supporting_page=yes exactly when supporting_pages is empty")
            decisions[key] = pages
    missing = set(cases) - set(decisions)
    if missing:
        errors.append(f"{path.name}: {len(missing)} case(s) not reviewed, e.g. {sorted(missing)[:5]}")
    if len(reviewers) != 1 or "" in reviewers:
        errors.append(f"{path.name}: every row needs the same non-empty reviewer_id")
    if errors:
        raise ValidationError(f"Review form {path} is incomplete", errors)
    return reviewers.pop(), decisions


def kappa(a: list[bool], b: list[bool]) -> float | None:
    """Cohen's kappa for two binary raters; None when chance agreement is 1."""
    n = len(a)
    if n == 0:
        return None
    observed = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    expected = pa * pb + (1 - pa) * (1 - pb)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def summarize(dataset, split: str, forms: list[Path], mode: str) -> dict:
    if len(forms) < 2:
        raise ValidationError("Not enough reviews", ["independent validation needs at least two completed forms"])
    reviews = dict(read_form(dataset, split, path) for path in forms)
    if len(reviews) != len(forms):
        raise ValidationError("Duplicate reviewer", ["each form must come from a different reviewer_id"])
    cases = dataset.split_cases(split)
    universe = [(case["id"], (doc_id, page["page"])) for case in cases for doc_id in case["document_ids"]
                for page in dataset.documents[doc_id]["pages"]]
    labels = {"dataset labels": {case["id"]: dataset.gold(case) for case in cases}, **reviews}

    def vector(name):
        return [page in labels[name][key] for key, page in universe]

    pairs = []
    for x, y in combinations(labels, 2):
        same = sum(labels[x][c["id"]] == labels[y][c["id"]] for c in cases)
        pairs.append({"raters": [x, y], "case_exact_agreement": same / len(cases),
                      "page_kappa": kappa(vector(x), vector(y))})
    rows = []
    for case in cases:
        sets = {name: sorted(_ref(p) for p in reviews[name][case["id"]]) for name in reviews}
        unanimous = len({tuple(v) for v in sets.values()}) == 1
        matches = unanimous and set(next(iter(sets.values()))) == {_ref(p) for p in dataset.gold(case)}
        rows.append({"id": case["id"], "dataset_labels": sorted(_ref(p) for p in dataset.gold(case)),
                     "reviews": sets, "status": "confirmed" if matches else "needs_adjudication"})
    return {"dataset_sha256": dataset.sha256, "split": split, "mode": mode, "reviewers": sorted(reviews),
            "cases": len(cases), "confirmed": sum(r["status"] == "confirmed" for r in rows),
            "needs_adjudication": [r for r in rows if r["status"] != "confirmed"], "agreement": pairs,
            "note": ("Reviewer identity and independence are declared by the people running the review, not verified "
                     "by this tool. Labels change only in a new dataset version.")}


def _export(args) -> int:
    export_packet(load_dataset(args.dataset), args.split, args.out, args.mode)
    print(f"wrote {args.out / 'packet.md'} and {args.out / 'form.csv'}")
    return 0


def _summarize(args) -> int:
    report = summarize(load_dataset(args.dataset), args.split, args.forms, args.mode)
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.json_out:
        args.json_out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


def add_review_commands(sub) -> None:
    e = sub.add_parser("review-export", help="write a human review packet and blank form for one split")
    e.add_argument("--dataset", type=Path, required=True)
    e.add_argument("--split", default="dev")
    e.add_argument("--mode", choices=("blind", "verify"), default="blind",
                   help="blind hides proposed evidence (default); verify shows it")
    e.add_argument("--out", type=Path, required=True, help="output directory")
    e.set_defaults(handler=_export)
    s = sub.add_parser("review-summarize", help="measure agreement between completed review forms")
    s.add_argument("forms", type=Path, nargs="+")
    s.add_argument("--dataset", type=Path, required=True)
    s.add_argument("--split", default="dev")
    s.add_argument("--mode", choices=("blind", "verify"), required=True, help="mode the forms were exported in")
    s.add_argument("--json-out", type=Path)
    s.set_defaults(handler=_summarize)
