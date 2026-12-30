"""Questions of documind-demo-v4, worded by a local model (drafts.json) and labelled by the author. Unreviewed.

Written after the fourth freeze and run once. No question was reworded. A question was removed only when its label could
not be right: the draft called it unanswered but the file answers it, or the quoted sentence does not answer it.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANSWERS = HERE.parents[2] / "answers/datasets"
FILES = {"v3": ["halden", "gardens", "larkspur", "sauvane", "travel26"], "v4": ["rosmead"], "v5": ["rental", "colonie"]}


def _files() -> dict:
    found = {}
    for version, keys in FILES.items():
        for item in json.loads((ANSWERS / version / "dataset.json").read_text())["documents"]:
            if item["id"] in keys:
                language = "fr" if item["id"] in ("sauvane", "colonie") else "en"
                found[item["id"]] = (item["title"], language, [page["text"] for page in item["pages"]])
    return found


# What the answer must show, in the order of the drafts. None: removed. ";" all of these, "|" any of these.
SHOWS = {
    "linden": ["$90", "24 months", "within 30 days of issue", "1.5% per month", "within one business day", "one calibration visit each year",
               "60 days", "refunded for the unused period", "LX-40 spectrometer"],
    "saas": ["January 15, 2025", "CloudScale Systems Inc.", "99.9%", "50% credit", "within 30 days of incident", "NOT TO EXCEED $500,000",
             None, "Wilmington, Delaware", "60 days"],
    "quantum": ["configured to 3", "Raft algorithm", "linearizability", "acknowledges the client", "64MB", "Level 0 (L0) to Level 4",
                "10 bits per key", "Tombstones are dropped", "256 virtual ranges;within 300ms"],
    "apex": ["$142.4 million", "$128.2 million", "122%", "74.2%", "$24.8 million", "$28.3 million", "$214.6 million", "$620.0 million",
             "Key investment priorities"],
    "halden": ["£189,000", "ten years from 1 June 2025", "£47,250", "maintains the roof;the loading ramps",
               "14 lorries;Engines may not run", "after the fifth year", "within 30 days of the end", "5% a year", "storage and distribution"],
    "sauvane": ["Nuage Clair (le prestataire)", "240 postes", "1er février 2026", "trois ans", "du lundi au samedi", "sous quatre heures",
                "sauvegardées chaque nuit", "6 800 euros", None],
    "travel26": ["£165 a night in London", "14 days ahead", "£35 a day", "45 pence", "within 60 days", "First-class rail tickets",
                 "1 January 2026", "with receipts", "£120 a night"],
    "gardens": ["17:30", "every Thursday", "9 degrees", "Dogs are not allowed", "every Monday in the potting shed", "18:15", "12 degrees",
                "in the car park only", "Ashcombe, Dunley and Wrayford"],
    "larkspur": ["Insurer: Fairlead Mutual", "FM-20613", "1 March 2026", "the pontoons, the boatshed and the fuel berth",
                 "Boats owned by berth holders", "£1,350,000", "£5,000", "£28,400", "every 12 months"],
    "rosmead": ["11 January 2027", "four school years", "£2.85", "12:20", "six days before each term", "three times a day",
                "pays for the gas", "2.5% a year", "within 40 days"],
    "rental": ["9 February 2026", "34 weeks", "£2,180", "£45", "38 miles an hour", "6 tonnes", "every 15 days", "2 metres high",
               "5 years of experience"],
    "colonie": ["740 euros", "8 à 12 ans", "6 au 24 juillet", "60 euros", "21 h 30", "45 minutes", None, "le mercredi", "64 enfants"],
    "linden-fr": ["between Linden Instruments and Harrow Street", "LX-40 spectrometer", "$90", "within 10 business days", "within 30 days of issue",
                  "1.5% per month", "24 months", None, "60 days"],
    "saas-fr": ["January 15, 2025", "CloudScale Systems Inc.", "99.9%", "NOT TO EXCEED $500,000", "Wilmington, Delaware", "60 days",
                "within 30 days of incident", None, "SOC-2 Type II"],
}
# Places in the handbook share their wording, so an answer about another garden is wrong.
WRONG = {("gardens", 0): "19:00", ("gardens", 1): "every Monday", ("gardens", 2): "15 degrees", ("gardens", 3): "Dogs are allowed",
         ("gardens", 4): "every Thursday", ("gardens", 5): "17:30", ("gardens", 6): "15 degrees", ("gardens", 7): "Dogs are not allowed"}
# "Not answered" drafts that the file does answer, at least in part.
ANSWERED_AFTER_ALL = {"linden": [3], "quantum": [0], "halden": [0, 1, 2], "sauvane": [0, 3], "travel26": [1], "larkspur": [1],
                      "rosmead": [0, 2, 3], "rental": [0, 2], "linden-fr": [0, 3]}


def _cases() -> list[tuple]:
    cases = []
    for key, draft in json.loads((HERE / "drafts.json").read_text()).items():
        document = key.removesuffix("-fr")
        language = "fr" if key.endswith("-fr") or document in ("sauvane", "colonie") else "en"
        for index, (item, shows) in enumerate(zip(draft["answered"], SHOWS[key], strict=True)):
            if shows:
                cases.append(("french" if language == "fr" else "natural", language, document, item["question"], "answer", shows, "",
                              WRONG.get((key, index), "")))
        cases += [("missing", language, document, question, "decline", "", "", "")
                  for index, question in enumerate(draft["not_answered"]) if index not in ANSWERED_AFTER_ALL.get(key, [])]
    return cases


DOCUMENTS = {"dev": {}, "heldout": _files()}
GUIDED = []
CASES = {"dev": [], "heldout": _cases()}
