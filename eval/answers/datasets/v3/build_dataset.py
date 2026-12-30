"""Build documind-answers-v3 deterministically.

    python3 eval/answers/datasets/v3/build_dataset.py            # search.json, then dataset.json

``retrieval.json`` holds the same documents and questions in the pagegold format. The application's
own search is recorded on it once per split (see README.md), and the case evidence in
``dataset.json`` is exactly what that search returned: a page it missed is not added back.
"""
import hashlib
import json
import re
from pathlib import Path

from content import CASES, DOCUMENTS

HERE = Path(__file__).resolve().parent
VERSION = "3"
LABELS = "author-supplied: drafted with an AI assistant (Claude) on 2026-12-30; not independently reviewed"
PAGES = {1: 6, 2: 8}  # What the application gives the model for one document and for two.


def fold(text):
    return " ".join(text.split())


def documents(split):
    built = []
    for doc_id, (name, language, pages, column, header) in DOCUMENTS[split].items():
        texts = []
        for number, paragraphs in enumerate(pages, 1):
            of = "sur" if language == "fr" else "of"
            body = "\n\n".join([f"{header} · Page {number} {of} {len(pages)}", *paragraphs])
            texts.append({"page": number, "text": re.sub(
                r"\{([^{}]*\|[^{}]*)\}", lambda match: match[1].split("|")[column], body)})
        built.append({"id": doc_id, "title": name, "split": split, "language": language,
                      "origin": "fictional, written for this dataset", "pages": texts})
    return built


def sentence(pages, words):
    """The one sentence of a document that contains the given words."""
    found = [(page["page"], part) for page in pages for paragraph in page["text"].split("\n\n")
             for part in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Þ£])", paragraph) if words in part]
    if len(found) != 1:
        raise ValueError(f"{words!r} occurs in {len(found)} sentences")
    return found[0]


def build():
    all_documents, cases = [], []
    for split in ("dev", "heldout"):
        built = documents(split)
        pages = {doc["id"]: doc["pages"] for doc in built}
        all_documents += built
        for number, (category, language, question, selected, expected, facts, wrong, gold) in enumerate(CASES[split], 1):
            evidence = []
            for item in filter(None, gold.split(";")):
                doc_id, words = item.split(":", 1)
                page, quote = sentence(pages[doc_id], words)
                evidence.append({"document": doc_id, "page": page, "quote": quote})
            cases.append({
                "id": f"{split[0]}{number:02}-{category.replace('_', '-')}", "split": split, "category": category,
                "question_language": language, "question": question, "documents": selected.split(), "denied_documents": [],
                "expected": expected, "facts": [{"type": "text", "any_of": f.split("|")} for f in facts.split(";") if f],
                "wrong": [{"type": "text", "any_of": wrong.split("|")}] if wrong else [], "forbidden": [], "evidence": evidence})
    return all_documents, cases


def retrieval(all_documents, cases):
    behaviour = {"answered": "answer", "insufficient_evidence": "abstain", "conflict": "report_conflict", "clarify": "clarify"}
    return {"version": f"documind-answers-v{VERSION}-retrieval", "license": "CC0-1.0", "documents": all_documents, "cases": [
        {"id": c["id"], "split": c["split"], "category": c["category"], "tags": [], "language": c["question_language"],
         "question": c["question"], "document_ids": c["documents"], "expected_behavior": behaviour[c["expected"]],
         "supporting_evidence": [{"document_id": e["document"], "page": e["page"], "quote": e["quote"]}
                                 for e in {(e["document"], e["page"]): e for e in c["evidence"]}.values()],
         "label_provenance": LABELS, "review_status": "unreviewed"} for c in cases]}


def main():
    all_documents, cases = build()
    (HERE / "retrieval.json").write_text(json.dumps(retrieval(all_documents, cases), ensure_ascii=False, indent=1) + "\n",
                                         encoding="utf-8")
    for case in cases:
        run = json.loads((HERE / f"search-{case['split']}.json").read_text(encoding="utf-8"))["rankings"][case["id"]]
        found = list(dict.fromkeys((item["document_id"], item["page"]) for item in run))
        case["supplied"] = [list(key) for key in found[:PAGES[len(case["documents"])]]]
    data = json.dumps({"name": "documind-answers", "version": VERSION, "label_status": "unreviewed", "label_origin": LABELS,
                       "documents": all_documents, "cases": cases}, ensure_ascii=False, indent=1) + "\n"
    (HERE / "dataset.json").write_text(data, encoding="utf-8")
    (HERE / "SHA256").write_text(hashlib.sha256(data.encode("utf-8")).hexdigest() + "  dataset.json\n", encoding="utf-8")
    print(f"wrote {HERE / 'dataset.json'}")


if __name__ == "__main__":
    main()
