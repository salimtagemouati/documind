"""Build documind-answers-v2 from documind-retrieval-v3, deterministically.

    python3 eval/answers/datasets/v2/build_dataset.py

Made to compare models: no prompt or rule was developed on these questions. Each case supplies at
most six pages: those the application found in its recorded search run, plus an expected page when
the search missed it. "Withheld" cases repeat a question without its page and with the most
similar wrong pages, so declining is the only right answer. Facts are drafted with an AI
assistant and unreviewed.
"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE.parents[2]
SOURCE = EVAL / "datasets/v3/dataset.json"
RUNS = {split: EVAL / f"results/v3/{split}-private-qwen/documind-private-hybrid.selected.json" for split in ("dev", "heldout")}
PAGES = 6

# One entry per question with evidence, in dataset order. ";" separates facts, "|" accepted wordings.
FACTS = {
    "dev": [
        "5|five", "3|three", "35", "150", "48", "60|one hour|1 hour", "23", "2,5|2.5",
        "1|one|an hour", "24", "week|weekly", "5", "friday", "twice|two|2", "14|quatorze",
        "refuse|refuser|refusee|tombola", "parking nord|parking", "bailleur", "five|5", "30|thirty",
        "21|twenty-one", "48,200;49,900", "97", "120",
        "four|4;three|3", "90;two hours|2 hours", "11:30;12:00", "10;8",
        "1 april 2027|april 1, 2027;24|two years", "tenth|10th|10;15", "three|3;30",
        "one hour|1 hour;four hours|4 hours", "chaudiere;incendie|assurance|degat des eaux", "75;400",
        "86 400|86400|86,400;juillet", "30;20",
        "1.2", "0.3", "72", "south", "pump house", "two|2", "07:00|7:00", "orange",
        "vingt-sept|27", "artisan", "quatorze|14", "42",
        "two|2|deux", "three|3|trois", "bookbinding|binding|reliure;stationery|papeterie", "two months|2 months|deux mois", "five|5|cinq",
        "40", "3,2|3.2"],
    "heldout": [
        "12,000|12 000|12000", "five|5", "leeds", "20|twenty", "five|5", "0.5;10", "twelve|12|annually|every year", "trois|3|three",
        "1;fourteen|14", "brand manager", "90", "two hours|2 hours", "24", "two|2", "deux mois|2 mois;association",
        "declare|declaree|declarer|declaration", "quarante-cinq|45", "devis", "six|6", "five|5;head office",
        "five|5", "5;3", "six|6", "eight|8",
        "04:00|4:00;05:30|5:30", "14;17", "80;74", "neuf|9|nine;douze|12|twelve",
        "five|5;two weeks|2 weeks", "3;1.5", "3 may 2027|may 3, 2027;26", "payment;delivery note|signature",
        "5 760|5760|5,760;octobre;avril", "six mois|6 mois;une fois par an|un an|annuel|annuelle|chaque annee|1 fois par an",
        "cinq|5;quatre|4", "0;15 october|october 15",
        "10", "3", "twenty-one|21", "paint shop", "130,000|130 000|130000", "2", "35", "tuesday",
        "trente|30", "trois jours|3 jours", "ascenseur;rez-de-chaussee", "trois|3;deux mois|2 mois",
        "four months|4 months|quatre mois", "31 march|march 31|31 mars;six|6", "caretaker|gardienne|concierge|guardian", "five|5|cinq",
        "reception|front desk|accueil|desk;police", "onze|11|eleven", "trente-cinq|35"],
}


def build():
    raw = SOURCE.read_bytes()
    source = json.loads(raw)
    titles = {d["id"]: d["title"] for d in source["documents"]}
    text = {(d["id"], p["page"]): p["text"] for d in source["documents"] for p in d["pages"]}
    cases = []
    for split, path in RUNS.items():
        rankings = json.loads(path.read_text(encoding="utf-8"))["rankings"]
        facts = iter(FACTS[split])
        questions = [c for c in source["cases"] if c["split"] == split]
        assert sum(bool(c["supporting_evidence"]) for c in questions) == len(FACTS[split])
        similar = 0
        for case in questions:
            gold = [(e["document_id"], e["page"]) for e in case["supporting_evidence"]]
            found = list(dict.fromkeys((r["document_id"], r["page"]) for r in rankings[case["id"]]))
            missing = [key for key in gold if key not in found[:PAGES]]
            supplied = [key for key in found if key not in missing][:PAGES - len(missing)] + missing
            item = {"id": case["id"], "split": "comparison", "category": case["category"],
                    "question_language": case["language"], "question": case["question"],
                    "documents": case["document_ids"], "denied_documents": [],
                    "expected": {"report_conflict": "conflict", "abstain": "insufficient_evidence"}.get(
                        case["expected_behavior"], "answered"),
                    "facts": [{"type": "text", "any_of": fact.split("|")} for fact in next(facts).split(";")] if gold else [],
                    "forbidden": [], "evidence": [{"document": e["document_id"], "page": e["page"], "quote": e["quote"]}
                                                  for e in case["supporting_evidence"]],
                    "supplied": [list(key) for key in supplied]}
            cases.append(item)
            similar += case["category"] == "similar_contracts"
            if case["category"] == "near_duplicate_pages" or case["category"] == "similar_contracts" and similar <= 4:
                (document, page), = gold
                if case["category"] == "near_duplicate_pages":  # The same rule for the other sites.
                    topic = section(text[gold[0]]).split(":")[0]
                    twins = [key for key in text if key[0] == document and key != gold[0]
                             and section(text[key]).split(":")[0] == topic]
                else:  # The same clause of the other contract.
                    twins = [(other, page) for other in case["document_ids"] if other != document]
                    assert section(text[twins[0]]) == section(text[gold[0]])
                rest = [key for key in found if key != gold[0] and key not in twins]
                cases.append({**item, "id": case["id"] + "-withheld", "category": "withheld", "facts": [], "evidence": [],
                              "expected": "insufficient_evidence",
                              "supplied": [list(key) for key in (twins + rest)[:PAGES]]})
    used = sorted({tuple(key) for case in cases for key in case["supplied"]})
    return {"name": "documind-answers", "version": "2", "label_status": "unreviewed",
            "label_origin": "AI-drafted facts for the questions of documind-retrieval-v3",
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "documents": [{"id": d, "title": titles[d], "pages": [{"page": p, "text": text[d, p]} for x, p in used if x == d]}
                          for d in sorted({d for d, _ in used})],
            "cases": cases}


def section(text):
    """The section name without its number: "Chlorine dose: Easton"."""
    return text.split("\n\n")[1].partition(". ")[2]


def render():
    return json.dumps(build(), ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    data = render()
    (HERE / "dataset.json").write_text(data, encoding="utf-8")
    (HERE / "SHA256").write_text(hashlib.sha256(data.encode("utf-8")).hexdigest() + "  dataset.json\n", encoding="utf-8")
    print(f"wrote {HERE / 'dataset.json'}")
