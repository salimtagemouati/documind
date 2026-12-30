"""Questions of documind-demo-v6, worded by a local model (drafts.json) and labelled by the author. Unreviewed.

Written after the sixth and last freeze and run once. A draft was removed only when its label was wrong or when the very
same question had been used before. None was reworded.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = ["linden", "saas", "quantum", "apex"]
# What the answer must show, in the order of the drafts. "|" any of these. None: the quoted sentence is no answer.
SHOWS = {
    "linden": ["$90", "within 10 business days", "24 months", "1.5% per month", "one calibration visit each year", "LX-40 spectrometer",
               "60 days", "unapproved modifications", "within one business day"],
    "saas": ["January 15, 2025", "CloudScale Systems Inc.", "99.9%", "credit of monthly fees", "within 30 days of incident",
             "NOT TO EXCEED $500,000", "Wilmington, Delaware", "60 days", "AES-256"],
    "quantum": ["configured to 3", "150ms", "acknowledges the client", "64MB", "Level 0 (L0) to Level 4", "tombstone|Tombstones",
                "MurmurHash3", "within 300ms", "1.2 I/O operations"],
    "apex": ["$142.4 million", "90.0%", "122%", "74.2%", "$24.8 million", "$214.6 million", "$620.0 million", "Key investment priorities",
             "19.0% - 20.5%"],
    "harbor-amendment": ["1 September 2027", "$9,700", "$95", "signed this amendment", "legal@harborpoint", "prevails over the lease",
                         "remain unchanged", "first amendment", "legal@harborpoint"],
    # The manuals repeat each rule for several places, so the snippet names the place.
    "quarry-manual": ["at the North Pit must not exceed 20 km/h", "at the Crusher Plant are approved by the area manager",
                      "at the East Pit are sampled every 7 days", "for the East Pit is the old loading bay",
                      "at the Crusher Plant wherever noise exceeds 80 dB(A)", "at the East Pit runs from 19:00", "at the North Pit requires a personal padlock and two tags",
                      "at the Crusher Plant must be escorted at all times and may stay at most 8 hours", None],
    "ward-handbook": ["on the Cardiology Ward are 15:00 to 21:00", "at a bedside on the Orthopaedic Ward", "on the Maternity Ward start at 08:00",
                      "from the Orthopaedic Ward assemble at the ambulance bay", "on the Cardiology Ward wear a yellow",
                      "on the Orthopaedic Ward is audited every 4 weeks", "leaving the Orthopaedic Ward should be discharged by 14:00",
                      "to the Maternity Ward must be labelled", "on the Cardiology Ward is changed every 3 days"],
    "atlas": ["$12,000", "$800", "first invoice combines", None, "60 days", "does not name a chief executive", None, None,
              "does not name a chief executive"],
    "cedar": ["160 seats", "100 are assigned to engineering", "4 business hours", "90 days", "8 hours", "not a valid reference",
              "the rest are unassigned", "35 to operations", "90 days"],
    "gale": ["$2.4 million", "120 employees", "$48,000", "3 new offices", "$1.8 million", "full-year figures", "does not include taxes", None, None],
    "linden-fr": ["$90", None, "24 months", "within 30 days of issue", "1.5% per month", "one calibration visit", "60 days",
                  "Replacement parts and labor", "LX-40 spectrometer"],
    "apex-fr": ["$142.4 million", "90.0%", "17.4%", "$214.6 million", "122%", "21% to 24%", "zero outstanding long-term debt",
                "Key investment priorities", "22.2%"],
}
ANSWERED_AFTER_ALL = {"saas": [1], "ward-handbook": [0, 1], "quantum": [0, 1], "gale": [0], "linden-fr": [1, 3]}


def _used_before() -> set[str]:
    used = {line.strip().lower() for line in (HERE.parents[1] / "unrelated.txt").read_text().splitlines()}
    for name in ("v1", "v2", "v3", "v4", "v5", "fit"):
        used |= {case["question"].lower() for case in json.loads((HERE.parent / name / "dataset.json").read_text())["cases"]}
    return used


def _documents() -> dict:
    found = {}
    for version in ("v1", "v2"):
        for item in json.loads((HERE.parents[2] / "datasets" / version / "dataset.json").read_text())["documents"]:
            if item["id"] in SHOWS:
                found[item["id"]] = (f"{item['id']}.pdf", "en", [page["text"] for page in item["pages"]])
    return found


def _cases() -> list[tuple]:
    drafts, cases, used = json.loads((HERE / "drafts.json").read_text()), [], _used_before()
    for key, shows in SHOWS.items():
        document, language = key.removesuffix("-fr"), "fr" if key.endswith("-fr") else "en"
        cases += [("french" if language == "fr" else "natural", language, document, item["question"], "answer", show, "", "")
                  for item, show in zip(drafts[key]["answered"], shows, strict=True) if show and item["question"].lower() not in used]
        cases += [("missing", language, document, question, "decline", "", "", "") for index, question in enumerate(drafts[key]["not_answered"])
                  if index not in ANSWERED_AFTER_ALL.get(key, []) and question.lower() not in used]
    files = [key for key in SHOWS if not key.endswith("-fr")]
    general = [question for question in drafts["general"] if question.lower() not in used]
    # Every general question is put to one sample file and to two other files.
    cases += [("unrelated", "fr" if question.startswith(("Qu", "Comment p", "Comment f", "Pourquoi", "Où", "Combien")) else "en", document,
               question, "decline", "", "", "")
              for index, question in enumerate(general)
              for document in (SAMPLES[index % 4], files[4 + index % 6], files[4 + (index + 3) % 6])]
    return cases


DOCUMENTS = {"dev": {}, "heldout": _documents()}
GUIDED = []
CASES = {"dev": [], "heldout": _cases()}
