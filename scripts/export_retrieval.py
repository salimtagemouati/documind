"""Export ranked evidence from the existing SQLite evaluation pipeline."""
import argparse
import json
from pathlib import Path

from evaluate_models import DATASET, app_imports, load_dataset, prepare_contexts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data, checksum = load_dataset(DATASET)
    cases = [case for case in data["cases"] if case["split"] == "dev"]
    docs = {doc["id"]: doc for doc in data["documents"] if doc["split"] == "dev"}
    contexts = prepare_contexts("end-to-end", cases, docs, app_imports())
    rankings = {
        key: [{"document_id": chunk["document_id"], "page": chunk["page_number"]}
              for chunk in result["chunks"]]
        for key, result in contexts.items()
    }
    args.output.write_text(json.dumps({"dataset_sha256": checksum, "rankings": rankings}, indent=2) + "\n")


if __name__ == "__main__":
    main()
