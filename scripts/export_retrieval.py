"""Export ranked evidence from DocuMind's SQLite retrieval pipeline as a pagegold run.

Indexes the split's documents with the application's chunker and lexical
index, then retrieves per selected document with document balancing and the
reranker disabled. The pipeline sees only documents and questions.

    backend/.venv/bin/python scripts/export_retrieval.py out.json
    backend/.venv/bin/python scripts/export_retrieval.py out.json --dataset eval/datasets/v2/dataset.json
"""
import argparse
import json
import sys
from pathlib import Path

from evaluate_models import DATASET, ROOT, app_imports, prepare_contexts

sys.path.insert(0, str(ROOT / "eval"))
from pagegold.data import load_dataset  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--split", default="dev")
    args = parser.parse_args()
    dataset = load_dataset(args.dataset)
    view = dataset.public_view(args.split)
    docs = {doc["id"]: doc for doc in view["documents"]}
    contexts = prepare_contexts("end-to-end", view["queries"], docs, app_imports())
    rankings = {
        key: [{"document_id": chunk["document_id"], "page": chunk["page_number"]} for chunk in result["chunks"]]
        for key, result in contexts.items()
    }
    run = {"dataset_sha256": dataset.sha256, "rankings": rankings}
    if args.dataset.resolve() != DATASET.resolve() or args.split != "dev":
        # The v1 development snapshot keeps its historical shape so CI can diff it byte for byte.
        run = {"dataset_sha256": dataset.sha256, "split": args.split, "scope": "selected",
               "run_metadata": {"name": "documind-sqlite", "retriever": "scripts/export_retrieval.py",
                                "pipeline": "application chunk_text(800, 100), SQLite lexical index, "
                                            "per-document retrieval with balancing, reranker disabled",
                                "unit": "chunk mapped to its page"},
               "rankings": rankings}
    args.output.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
