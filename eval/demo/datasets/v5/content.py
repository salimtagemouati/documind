"""Questions of documind-demo-v5, worded by a local model (drafts.json) and labelled by the author. Unreviewed.

Written after the fifth freeze and run once. A draft was removed only when the file answers a question that the model
called unanswered, or when a general question had been used before. None was reworded.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRENCH = {"la-verriere", "tilleuls-charte"}
# What the answer must show, in the order of the drafts. "|" any of these, ";" all of these.
SHOWS = {
    "harbor-lease": ["Harbor Point Properties LLC", "$9,600", "1 March 2027", "two months of Year 1 base rent", "late fee of 4%",
                     "maintains the roof", "$350", "120 days", "$1,240"],
    "northwind-policy": ["14 characters", "180 days", "Multi-factor", "full-disk encryption", "within 24 hours", "are prohibited",
                         "to the service desk", "are prohibited", "Multi-factor"],
    "brightline-fleet": ["42 vans", "70,400", "$45,600", "$0.06", "five diesel vans", "39 minutes", "Two vans", "50 vans", "79,300"],
    "la-verriere": ["du lundi au vendredi", "340 €", "un mois pour les formules Nomade", "300 €", "25 €", "Les animaux ne sont pas admis",
                    "190 €", "780 €", "fermé le dimanche"],
    "meridian-agreement": ["640 pallet", "1 June 2027", "£2.10", "Handling in", "issued monthly", "1.5% per month", "£250,000",
                           "customer must insure", "90 days"],
    "ashford-handbook": ["10 items", "21 days", "renewed twice", "unless another member has reserved", "5 days", "£3 processing fee",
                         "£3 processing fee", "£20", "without a supervisor"],
    "hillcrest-solar": ["1,180 households", "1.6 MW", "3.2%", "£49,900", "45 days", "11 days", "£1,900", "2029", "Q4 | 187"],
    "tilleuls-charte": ["le mardi", "fermée le dimanche", "15 €", "12 documents", "le prêt est suspendu", "remplacé ou remboursé",
                        "Les boissons sont interdites", "postes informatiques", "40 €"],
}
ANSWERED_AFTER_ALL = {"brightline-fleet": [0, 2], "la-verriere": [2], "meridian-agreement": [0], "ashford-handbook": [0], "hillcrest-solar": [0]}
USED_BEFORE = {"Who painted the Mona Lisa?", "When is the next solar eclipse?"}


def _documents() -> dict:
    data = json.loads((HERE.parents[2] / "datasets/v2/dataset.json").read_text())
    return {item["id"]: (f"{item['id']}.pdf", item["language"], [page["text"] for page in item["pages"]])
            for item in data["documents"] if item["id"] in SHOWS}


def _cases() -> list[tuple]:
    drafts, cases = json.loads((HERE / "drafts.json").read_text()), []
    for key, shows in SHOWS.items():
        language = "fr" if key in FRENCH else "en"
        cases += [("french" if language == "fr" else "natural", language, key, item["question"], "answer", show, "", "")
                  for item, show in zip(drafts[key]["answered"], shows, strict=True)]
        cases += [("missing", language, key, question, "decline", "", "", "")
                  for index, question in enumerate(drafts[key]["not_answered"]) if index not in ANSWERED_AFTER_ALL.get(key, [])]
    files = [*SHOWS, "linden", "saas", "quantum", "apex"]
    general = [question for question in drafts["general"] if question not in USED_BEFORE]
    # Every general question is put to three files.
    cases += [("unrelated", "en" if question.isascii() and not question.startswith(("Qui", "Combien", "Quand")) else "fr",
               files[(index + step) % len(files)], question, "decline", "", "", "")
              for index, question in enumerate(general) for step in (0, 4, 8)]
    return cases


DOCUMENTS = {"dev": {}, "heldout": _documents()}
GUIDED = []
CASES = {"dev": [], "heldout": _cases()}
