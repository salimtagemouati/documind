"""Build documind-demo-fit: checks every label against the text, then writes dataset.json and SHA256.

`samples.json` is a frozen copy of the four sample files of the public demo.
"""
import hashlib
import json
import re
from pathlib import Path

from content import CASES, DOCUMENTS, GUIDED

HERE = Path(__file__).resolve().parent


def flat(text):
    return re.sub(r"\s+", " ", text)


def main():
    samples = json.loads((HERE / "samples.json").read_text())
    documents = [{"id": key, "split": "sample", **value} for key, value in samples.items()]
    for split, items in DOCUMENTS.items():
        documents += [{"id": key, "split": split, "filename": name, "language": language, "pages": pages}
                      for key, (name, language, pages) in items.items()]
    text = {item["id"]: flat("\n".join(item["pages"])) for item in documents}
    home = {item["id"]: item["split"] for item in documents}
    cases, seen = [], set()
    for split, items in (("guided", GUIDED), *CASES.items()):
        for number, (category, language, docs, question, expect, required, also, wrong) in enumerate(items, 1):
            docs = docs.split()
            groups = [group.split("|") for group in required.split(";") if group]
            assert all(home[doc] in ("sample", split) for doc in docs), (split, question)
            assert (question, tuple(docs)) not in seen, question
            seen.add((question, tuple(docs)))
            assert bool(groups) == (expect != "decline"), question
            for snippet in [*(one for group in groups for one in group), *filter(None, also.split("|"))]:
                assert any(snippet in text[doc] for doc in docs), (question, snippet)
            assert wrong[4:] in home if wrong.startswith("doc:") else any(wrong in text[doc] for doc in docs), (question, wrong)
            cases.append({"id": f"{split[0]}{number:02d}-{category}", "split": split, "category": category,
                          "language": language, "documents": docs, "question": question, "expect": expect,
                          "required": groups, "also": [one for one in also.split("|") if one], "wrong": wrong})
    body = json.dumps({"name": "documind-demo-fit", "labels": "AI-drafted, unreviewed", "documents": documents,
                       "cases": cases}, ensure_ascii=False, indent=1) + "\n"
    (HERE / "dataset.json").write_text(body)
    (HERE / "SHA256").write_text(hashlib.sha256(body.encode()).hexdigest() + "  dataset.json\n")


if __name__ == "__main__":
    main()
