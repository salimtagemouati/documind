"""Practice questions for eval/demo/fit.py, worded by a local model (drafts.json) and labelled by the author. Unreviewed.

Never a test set: the weights are fitted on it. Drafts whose label could not be right were removed, none was reworded.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANSWERS = HERE.parents[2] / "answers/datasets"
FILES = {"v3": ["morrow", "kerdrel", "montclar", "stonecrop", "lab5", "refuges", "inspection"], "v4": ["quillon", "ferries", "archive"],
         "v5": ["log", "courrier"]}
FRENCH = {"kerdrel", "montclar", "refuges", "ferries", "archive", "courrier"}
NOT_THE_ANSWER = {"kerdrel": [0], "ferries": [3], "archive": [6, 8]}
ANSWERED_AFTER_ALL = {"morrow": [0, 2, 3], "inspection": [0, 3], "stonecrop": [0, 1, 2, 3], "montclar": [2, 3], "kerdrel": [3], "lab5": [1, 3],
                      "quillon": [2, 3], "log": [1, 2], "courrier": [0]}


def _documents() -> dict:
    return {item["id"]: (item["title"], "fr" if item["id"] in FRENCH else "en", [page["text"] for page in item["pages"]])
            for version, keys in FILES.items()
            for item in json.loads((ANSWERS / version / "dataset.json").read_text())["documents"] if item["id"] in keys}


def _cases(documents: dict) -> list[tuple]:
    cases = []
    for key, draft in json.loads((HERE / "drafts.json").read_text()).items():
        _, language, pages = documents[key]
        kind = "french" if language == "fr" else "natural"
        text = "\n".join(pages)
        for index, item in enumerate(draft["answered"]):
            # The model joined some sentences. The first one is the label.
            shows = item["sentence"].rstrip(".")
            while shows not in text and ". " in shows:
                shows = shows.rsplit(". ", 1)[0]
            if index not in NOT_THE_ANSWER.get(key, []) and shows in text:
                cases.append((kind, language, key, item["question"], "answer", shows.replace(";", ","), "", ""))
        cases += [("missing", language, key, question, "decline", "", "", "")
                  for index, question in enumerate(draft["not_answered"]) if index not in ANSWERED_AFTER_ALL.get(key, [])]
    return cases


DOCUMENTS = {"dev": _documents(), "heldout": {}}
GUIDED = []
CASES = {"dev": _cases(DOCUMENTS["dev"]), "heldout": []}
