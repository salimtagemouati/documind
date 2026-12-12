"""Backward-compatible entry point: score a run against the DocuMind v1 development split.

Equivalent to ``python -m pagegold score RUN --dataset datasets/v1/dataset.json``
with the historical defaults (K=1, JSON output). Prefer the pagegold CLI.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pagegold.cli import main as pagegold_main  # noqa: E402

DATASET = Path(__file__).resolve().parent / "datasets/v1/dataset.json"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("-k", type=int, default=1)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    args = parser.parse_args(argv)
    return pagegold_main(["score", str(args.run), "--dataset", str(args.dataset), "-k", str(args.k),
                          "--format", args.format])


if __name__ == "__main__":
    raise SystemExit(main())
