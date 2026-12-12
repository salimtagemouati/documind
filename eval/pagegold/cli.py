"""Command-line interface. Exit codes: 0 success, 1 regression gate failed, 2 invalid input."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .data import ValidationError, check_run, load_dataset, load_run
from .metrics import METRICS
from .report import compare_markdown, score_markdown
from .score import check_thresholds, compare_runs, score_run


def _threshold(text: str):
    metric, sep, value = text.partition("=")
    try:
        if not sep or metric not in METRICS or float(value) < 0:
            raise ValueError
        return metric, float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected METRIC=NONNEGATIVE_NUMBER with METRIC in {', '.join(METRICS)}")


def _common(p: argparse.ArgumentParser, runs: bool = True) -> None:
    p.add_argument("--dataset", type=Path, required=True, help="dataset JSON file the run was produced from")
    if runs:
        p.add_argument("-k", type=int, default=5, help="rank cutoff (default 5)")
        p.add_argument("--split", help="split to score (default: the split the run declares, else dev)")
        p.add_argument("--scope", choices=("selected", "corpus"),
                       help="selected: only pages of each case's documents; corpus: any page in the split "
                            "(default: the scope the run declares, else selected)")
        p.add_argument("--allow-heldout", action="store_true",
                       help="permit scoring a non-dev split; use once on a frozen configuration")
        p.add_argument("--format", choices=("json", "markdown"), default="markdown", help="stdout format")
        p.add_argument("--json-out", type=Path, help="also write the JSON report to this file")
        p.add_argument("--markdown-out", type=Path, help="also write the Markdown report to this file")


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="pagegold", description=(
        "Evaluate retrieval as ordered page references against gold evidence pages. "
        "Measures retrieval only, never answer correctness."))
    root.add_argument("--version", action="version", version=f"pagegold {__version__}")
    sub = root.add_subparsers(dest="command", required=True)

    s = sub.add_parser("score", help="score one run")
    s.add_argument("run", type=Path, help="run JSON: dataset_sha256 and rankings per case")
    _common(s)

    c = sub.add_parser("compare", help="compare a baseline run with a candidate run and apply regression gates")
    c.add_argument("baseline", type=Path)
    c.add_argument("candidate", type=Path)
    _common(c)
    c.add_argument("--primary", choices=METRICS, default="ndcg", help="metric for the paired tests (default ndcg)")
    c.add_argument("--max-mean-drop", type=_threshold, action="append", default=[], metavar="METRIC=VALUE",
                   help="fail if the mean of METRIC falls by more than VALUE; repeatable, e.g. recall=0")
    c.add_argument("--max-degraded", type=int, metavar="N", help="fail if more than N cases are degraded or mixed")
    c.add_argument("--fail-on-newly-missing", action="store_true",
                   help="fail if any gold page found by the baseline within K is no longer found")

    v = sub.add_parser("validate", help="validate a dataset, and optionally a run against it")
    v.add_argument("--dataset", type=Path, required=True)
    v.add_argument("--run", type=Path)
    v.add_argument("--split", default="dev")
    v.add_argument("--scope", choices=("selected", "corpus"), default="selected")

    q = sub.add_parser("queries", help="print the retriever-visible view of a split (no gold labels)")
    q.add_argument("--dataset", type=Path, required=True)
    q.add_argument("--split", default="dev")

    from .review import add_review_commands
    add_review_commands(sub)
    return root


def _split(args, run) -> str:
    declared = run.get("split") if isinstance(run, dict) else None
    return args.split or (declared if isinstance(declared, str) else "dev")


def _scope(args, run) -> str:
    declared = run.get("scope") if isinstance(run, dict) else None
    return args.scope or (declared if declared in ("selected", "corpus") else "selected")


def _emit(args, report: dict, markdown: str) -> None:
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.json_out:
        args.json_out.write_text(text, encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.write_text(markdown, encoding="utf-8")
    sys.stdout.write(markdown if args.format == "markdown" else text)


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "score":
            dataset = load_dataset(args.dataset)
            run = load_run(args.run)
            report = score_run(dataset, run, args.k, _split(args, run), args.allow_heldout, _scope(args, run))
            _emit(args, report, score_markdown(report))
            return 0
        if args.command == "compare":
            dataset = load_dataset(args.dataset)
            baseline, candidate = load_run(args.baseline), load_run(args.candidate)
            report = compare_runs(dataset, baseline, candidate, args.k, _split(args, baseline), args.allow_heldout,
                                  args.primary, scope=_scope(args, baseline))
            violations = check_thresholds(report, dict(args.max_mean_drop), args.max_degraded,
                                          args.fail_on_newly_missing)
            report["gate"] = {"max_mean_drop": dict(args.max_mean_drop), "max_degraded": args.max_degraded,
                              "fail_on_newly_missing": args.fail_on_newly_missing,
                              "violations": violations, "passed": not violations}
            _emit(args, report, compare_markdown(report, violations))
            return 1 if violations else 0
        if args.command == "validate":
            dataset = load_dataset(args.dataset)
            print(f"dataset OK: {len(dataset.documents)} documents, {len(dataset.pages)} pages, "
                  f"{len(dataset.cases)} cases, splits {', '.join(dataset.splits())}; sha256 {dataset.sha256}")
            warnings = list(dataset.warnings)
            if args.run:
                _, _, run_warnings = check_run(dataset, load_run(args.run), args.split, args.scope)
                warnings += run_warnings
                print(f"run OK for split {args.split!r}")
            for warning in warnings:
                print(f"warning: {warning}")
            return 0
        if args.command == "queries":
            view = load_dataset(args.dataset).public_view(args.split)
            sys.stdout.write(json.dumps(view, indent=2, ensure_ascii=False) + "\n")
            return 0
        return args.handler(args)
    except ValidationError as exc:
        sys.stderr.write(f"pagegold: {exc}\n")
        return 2
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"pagegold: {exc}\n")
        return 2
