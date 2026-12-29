"""Build documind-retrieval-v3, a benchmark of long documents, deterministically.

    python3 eval/datasets/v3/build_dataset.py

The committed ``dataset.json`` must equal this script's output byte for byte; a test checks it.
Each section page holds one hand-written rule (the evidence) among generated prose: ordinary
sentences about records and responsibilities, and references to other sections by title. All
organisations, people and figures are fictional.
"""
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import content_dev  # noqa: E402
import content_heldout  # noqa: E402

OUT = HERE / "dataset.json"
PROVENANCE = "author-supplied: drafted with an AI assistant (Claude) on 2026-12-29; not independently reviewed"
PARAGRAPHS, SENTENCES = 4, 4
BEHAVIOUR = {"conflicting": "report_conflict", "unanswerable": "abstain"}

SLOTS = {
    "en": {
        "who": ["The person in charge", "The coordinator", "The site manager", "A nominated deputy", "The administrative team",
                "The quality lead", "The relevant supervisor", "The document controller"],
        "rec": ["the register", "the shared folder", "the central file", "the project journal", "the monthly summary",
                "the document library", "the action list", "the correspondence file"],
        "when": ["as soon as practical", "at the next scheduled meeting", "before the end of the reporting period",
                 "without waiting for a reminder", "once the facts are clear", "during the usual review"],
        "what": ["a change of circumstances", "a question of interpretation", "an exception to normal practice",
                 "a request for clarification", "an incomplete entry", "a difference between two versions", "a recurring difficulty"],
        "how": ["in plain language", "with the names of those present", "with a short explanation", "in the agreed format",
                "together with any supporting papers", "with the date and a signature"],
    },
    "fr": {
        "who": ["La personne responsable", "Le coordinateur", "La direction", "Un suppléant désigné", "L'équipe administrative",
                "La responsable qualité", "Le référent concerné", "Le secrétariat"],
        "rec": ["le registre", "le dossier partagé", "le dossier central", "le journal de suivi", "la synthèse mensuelle",
                "la bibliothèque de documents", "la liste des actions", "le classeur de correspondance"],
        "when": ["dès que possible", "à la prochaine réunion prévue", "avant la fin de la période", "sans attendre de rappel",
                 "une fois les faits établis", "lors de la revue habituelle"],
        "what": ["un changement de situation", "une question d'interprétation", "une exception à la pratique normale",
                 "une demande de précision", "une saisie incomplète", "un écart entre deux versions", "une difficulté répétée"],
        "how": ["en termes simples", "avec le nom des personnes présentes", "avec une courte explication", "dans le format convenu",
                "avec les pièces utiles", "avec la date et une signature"],
    },
}
PROSE = {
    "en": [
        "{who} records {what} in {rec} {when}.", "Where there is {what}, {who_} describes it {how}.",
        "Copies are placed in {rec} {how}, so that later readers can follow the reasoning.",
        "{who} explains {what} to colleagues {when}, and answers their questions.",
        "Nothing in this section removes duties that apply elsewhere in the document.",
        "If {what} affects several teams, {who_} informs each of them {when}.",
        "Headings are included for convenience and do not change the meaning of the text.",
        "{who} keeps {rec} up to date and corrects mistakes {when}.",
        "Any person who notices {what} should mention it {when}, even if it seems minor.",
        "Earlier versions remain available in {rec} for reference.", "Decisions are written down {how} and added to {rec}.",
        "Those concerned receive a copy of the decision and may comment on it {how}.",
        "{who} may ask for further information {how} before reaching a conclusion.",
        "When two rules seem to overlap, {who_} asks for guidance {when}.",
        "This section is read together with the definitions at the beginning of the document.",
        "Training material refers to this section and is updated {when}.",
        "{who} and the other parties cooperate in good faith to resolve {what}.",
        "Practical examples are kept in {rec} and discussed with new colleagues.",
        "A reminder is sent {when} if {rec} has not been completed.",
        "{who} checks that the instructions are understood and notes {what} {how}.",
    ],
    "fr": [
        "{who} note {what} dans {rec} {when}.", "En présence d'{what_}, {who_} en fait la description {how}.",
        "Une copie est versée dans {rec} {how}, afin que chacun puisse suivre le raisonnement.",
        "{who} explique {what} aux collègues {when} et répond à leurs questions.",
        "La présente section ne supprime aucune obligation prévue ailleurs dans le document.",
        "Si {what} concerne plusieurs équipes, {who_} informe chacune d'elles {when}.",
        "Les titres facilitent la lecture et ne modifient pas le sens du texte.",
        "{who} tient à jour {rec} et corrige les erreurs {when}.",
        "Toute personne qui remarque {what} le signale {when}, même si le point paraît mineur.",
        "Les versions précédentes restent disponibles dans {rec}.", "Les décisions sont rédigées {how} et ajoutées dans {rec}.",
        "Les personnes concernées reçoivent une copie de la décision et peuvent la commenter {how}.",
        "{who} peut demander des informations complémentaires {how} avant de conclure.",
        "Lorsque deux règles semblent se recouper, {who_} demande un avis {when}.",
        "Cette section se lit avec les définitions placées au début du document.",
        "Les supports de formation renvoient à cette section et sont actualisés {when}.",
        "{who} et les autres intervenants coopèrent de bonne foi pour régler {what}.",
        "Des exemples pratiques figurent dans {rec} et sont présentés aux nouveaux collègues.",
        "Un rappel est envoyé {when} si {rec} n'est pas complet.",
        "{who} vérifie que les consignes sont comprises et relève {what} {how}.",
    ],
}
WORDS = {
    "en": {"page": "Page {n} of {total}", "contents": "Contents", "see": "See also section {n} ({title}).", "section": "Section",
           "closing": "Signatures and schedules", "end": "Signed copies and schedules are held by each party. The schedules form part of this document."},
    "fr": {"page": "Page {n} sur {total}", "contents": "Sommaire", "see": "Voir aussi la section {n} ({title}).", "section": "Section",
           "closing": "Signatures et annexes", "end": "Chaque partie conserve un exemplaire signé et ses annexes. Les annexes font partie du document."},
}


def prose(rng, language):
    """A paragraph of distinct generic sentences."""
    result = []
    for template in rng.sample(PROSE[language], SENTENCES):
        slots = {name: rng.choice(values) for name, values in SLOTS[language].items()}
        slots["who_"] = slots["who"][0].lower() + slots["who"][1:]
        slots["what_"] = slots["what"]
        result.append(template.format(**slots))
    return " ".join(result)


def choose(template, column, site):
    return re.sub(r"\{([^{}]*\|[^{}]*)\}", lambda m: m[1].split("|")[column], template).replace("{S}", site or "")


def document(entry, split, seed):
    """Cover, contents, one page per section (and site), closing page. Returns the document and its evidence."""
    doc_id, title, language, topics, column, sites, intro = entry
    rng, words = random.Random(seed), WORDS[language]
    sections = [(f"{key}@{site}", f"{name}: {site}", choose(rule, i, site)) for key, name, rule in topics
                for i, site in enumerate(sites)] if sites else [
                    (key, name, choose(rule, column, None)) for key, name, rule in topics]
    entries = [f"{n}. {name}" for n, (_, name, _) in enumerate(sections, 1)]
    contents = [entries[i:i + 42] for i in range(0, len(entries), 42)]
    first = 2 + len(contents)
    total = first + len(sections)
    bodies = [f"{title}\n\n{intro}\n\n{prose(rng, language)}\n\n{prose(rng, language)}"]
    bodies += [words["contents"] + "\n" + "\n".join(part) for part in contents]
    evidence = {}
    for n, (key, name, rule) in enumerate(sections, 1):
        others = rng.sample([m for m in range(1, len(sections) + 1) if m != n], 2)
        paragraphs = [prose(rng, language) for _ in range(PARAGRAPHS)]
        for place, other in zip((1, 3), others):
            paragraphs[place] += " " + words["see"].format(n=other, title=sections[other - 1][1])
        # The rule is not always the first thing on its page.
        paragraphs.insert(rng.randrange(PARAGRAPHS), rule)
        bodies.append(f"{words['section']} {n}. {name}\n\n" + "\n\n".join(paragraphs))
        evidence[key] = (first + n - 1, rule)
    bodies.append(f"{words['closing']}\n\n{words['end']}\n\n{prose(rng, language)}")
    pages = [{"page": n, "text": f"{title}    {words['page'].format(n=n, total=total)}\n\n{body}"}
             for n, body in enumerate(bodies, 1)]
    return {"id": doc_id, "title": title, "split": split, "language": language,
            "origin": "fictional, written and generated for this dataset", "pages": pages}, evidence


def cases(content, split, evidence):
    result = []
    for n, (category, language, question, references, answer, extra) in enumerate(content.QUESTIONS, 1):
        found = []
        for reference in references.split():
            doc_id, key = reference.split(":")
            page, rule = evidence[doc_id][key]
            found.append({"document_id": doc_id, "page": page, "quote": rule})
        selected = list(dict.fromkeys([ref["document_id"] for ref in found] + extra.split()))
        result.append({
            "id": f"{split[0]}{n:02d}-{category.replace('_', '-')}", "split": split, "category": category, "tags": [],
            "language": language, "question": question, "document_ids": sorted(selected), "supporting_evidence": found,
            "expected_behavior": BEHAVIOUR.get(category, "answer"), "expected_answer": answer,
            "label_provenance": PROVENANCE, "review_status": "unreviewed"})
    return result


def build():
    documents, questions = [], []
    for split, content, seed in (("dev", content_dev, 3100), ("heldout", content_heldout, 3200)):
        evidence = {}
        for offset, entry in enumerate(content.DOCUMENTS):
            built, evidence[entry[0]] = document(entry, split, seed + offset)
            documents.append(built)
        questions += cases(content, split, evidence)
    return {
        "version": "documind-retrieval-v3",
        "license": "CC0-1.0",
        "description": "Page-level retrieval in long documents: fictional English and French contracts, guides and manuals.",
        "provenance": {
            "documents": "Fictional. Rules were written for this dataset; the surrounding prose is generated from sentence patterns.",
            "labels": PROVENANCE,
            "generator": "eval/datasets/v3/build_dataset.py (deterministic; random seeds 3100 to 3105 and 3200 to 3205)",
            "review_status": "unreviewed",
        },
        "splits": {"dev": "development: tune and debug here", "heldout": "held out: score a frozen configuration once"},
        "documents": documents,
        "cases": questions,
    }


def render():
    return json.dumps(build(), indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT}")
