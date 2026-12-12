"""Build documind-retrieval-v2 deterministically.

Run ``python3 eval/datasets/v2/build_dataset.py`` to rewrite ``dataset.json``.
The committed file must equal this script's output byte for byte; a test
checks it. All organisations, people and figures are fictional. Text and
labels were drafted with an AI assistant (Claude) and have not been
independently reviewed.
"""
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent / "dataset.json"
PROVENANCE = "author-supplied: drafted with an AI assistant (Claude) on 2026-12-12; not independently reviewed"


def page(number, text):
    return {"page": number, "text": text}


def doc(doc_id, title, split, language, pages):
    return {"id": doc_id, "title": title, "split": split, "language": language,
            "origin": "fictional, written for this dataset", "pages": pages}


def manual(doc_id, title, split, sites, topics, filler, seed):
    """A long document: one page per (topic, site), with near-duplicate wording across sites."""
    rng = random.Random(seed)
    pages, facts = [], {}
    for name, template, choices in topics:
        values = rng.sample(choices, len(sites))
        for site, value in zip(sites, values):
            number = len(pages) + 1
            rule = template.format(site=site, v=value)
            extra = " ".join(rng.sample(filler, 2))
            pages.append(page(number, f"Section {number}. {name.capitalize()}: {site}. {rule} {extra}"))
            facts[(name, site)] = (number, rule, value)
    return doc(doc_id, title, split, "en", pages), facts


QUARRY_SITES = ["North Pit", "East Pit", "Crusher Plant"]
QUARRY_TOPICS = [
    ("speed limit", "Haul trucks and light vehicles at the {site} must not exceed {v} km/h on haul roads.", [20, 25, 30, 35, 40]),
    ("hearing protection", "Hearing protection is mandatory at the {site} wherever noise exceeds {v} dB(A).", [80, 82, 85, 87]),
    ("hot work", "Hot work permits at the {site} are approved by the {v} and expire at the end of the shift.",
     ["shift supervisor", "maintenance planner", "area manager", "safety officer"]),
    ("first aid", "The {site} first aid station is located at {v} and is staffed during every operating shift.",
     ["the weighbridge office", "the workshop entrance", "the control room", "the north gate"]),
    ("visitors", "Visitors at the {site} must be escorted at all times and may stay at most {v} hours per day.", [2, 4, 6, 8]),
    ("lockout", "Lockout at the {site} requires a personal padlock and {v} tags per isolation point.", ["one", "two", "three"]),
    ("dust monitoring", "Dust levels at the {site} are sampled every {v} days by the environmental team.", [7, 10, 14, 28]),
    ("emergency assembly", "The emergency assembly point for the {site} is {v}.",
     ["the east car park", "the training building", "the old loading bay", "the main gate lawn"]),
    ("blasting", "Blasts at the {site} are announced {v} minutes in advance with three long sirens.", [10, 15, 20, 30]),
    ("night shift", "Night shift at the {site} runs from {v}, and lone working is not permitted.",
     ["18:00 to 06:00", "19:00 to 07:00", "22:00 to 06:00"]),
]
QUARRY_FILLER = ["Supervisors record exceptions to this rule in the site log.",
                 "Contractors follow the same rule as employees.",
                 "The rule is reviewed at the annual safety meeting.",
                 "Breaches are reported to the site manager on the same day.",
                 "Refresher training covers this rule every year."]

WARD_SITES = ["Cardiology Ward", "Orthopaedic Ward", "Maternity Ward"]
WARD_TOPICS = [
    ("visiting hours", "Visiting hours on the {site} are {v}.", ["14:00 to 20:00", "11:00 to 19:00", "15:00 to 21:00", "10:00 to 18:00"]),
    ("visitors per bed", "No more than {v} visitors may be at a bedside on the {site} at the same time.", ["one", "two", "three"]),
    ("hand hygiene", "Hand hygiene on the {site} is audited every {v} weeks by the infection control team.", [2, 4, 6, 8]),
    ("fire assembly", "In a fire, patients and staff from the {site} assemble at {v}.",
     ["the chapel garden", "the outpatient car park", "the main atrium", "the ambulance bay"]),
    ("medication rounds", "Medication rounds on the {site} start at {v}.",
     ["06:00, 12:00 and 18:00", "07:00, 13:00 and 21:00", "08:00, 14:00 and 22:00"]),
    ("discharge", "Patients leaving the {site} should be discharged by {v} on the day of discharge.", ["10:00", "11:00", "noon", "14:00"]),
    ("identification", "Patients on the {site} wear a {v} identification band.", ["white", "blue", "green", "yellow"]),
    ("linen", "Bed linen on the {site} is changed every {v} days, or sooner if soiled.", [1, 2, 3]),
    ("mobile phones", "Mobile phones on the {site} must be on silent and kept at least {v} metres from monitoring equipment.", [1, 2, 3]),
    ("visitor food", "Food brought in by visitors to the {site} must be labelled and stored for no more than {v} hours.", [12, 24, 48]),
]
WARD_FILLER = ["The nurse in charge may make exceptions for end-of-life care.",
               "Agency staff follow the same rule as permanent staff.",
               "The rule is reviewed each year by the clinical governance group.",
               "Concerns about this rule go to the ward manager.",
               "Patients receive a copy of this rule on admission."]


def documents():
    dev = [
        doc("harbor-lease", "Harbor Point Commercial Lease", "dev", "en", [
            page(1, "This lease is between Harbor Point Properties LLC (landlord) and Kestrel Analytics Ltd (tenant) "
                    "for Unit 4B, an office of 2,400 square feet at 18 Quay Street. The term begins on 1 March 2027 "
                    "and runs for 36 months."),
            page(2, "Rent schedule\nLease year | Monthly base rent | Monthly service charge\nYear 1 | $9,600 | $1,150\n"
                    "Year 2 | $9,900 | $1,150\nYear 3 | $10,200 | $1,240\nBase rent is payable on the first business "
                    "day of each month. A late fee of 4% applies to payments received more than 10 days after the due date."),
            page(3, "The tenant pays a security deposit equal to two months of Year 1 base rent. A separate key and "
                    "access-card deposit of $350 is refundable when all cards are returned. Either party may end the "
                    "lease early by giving 120 days of written notice after the first 18 months. The landlord maintains "
                    "the roof and structural walls; the tenant maintains interior fixtures. The lease does not name a "
                    "chief executive for either party."),
        ]),
        doc("harbor-amendment", "First Amendment to the Harbor Point Commercial Lease", "dev", "en", [
            page(1, "This first amendment to the Harbor Point Commercial Lease takes effect on 1 September 2027. It "
                    "prevails over the lease where the two conflict. The Year 2 monthly base rent is reduced to $9,700. "
                    "The tenant may use two additional parking spaces at $95 per space per month."),
            page(2, "All other terms of the lease remain unchanged. Both parties signed this amendment on 14 August 2027. "
                    "Notices under the lease must now be sent to legal@harborpoint.example instead of the postal address."),
        ]),
        doc("northwind-policy", "Northwind Clinics IT Policy, version 3", "dev", "en", [
            page(1, "Passwords must contain at least 14 characters and must be changed every 180 days. Multi-factor "
                    "authentication is required for all remote access."),
            page(2, "Laptops must use full-disk encryption. Lost or stolen devices must be reported to the service desk "
                    "within 24 hours. Personal USB storage devices are prohibited on clinic computers."),
        ]),
        doc("northwind-bulletin", "Northwind Clinics Staff Bulletin, March 2027", "dev", "en", [
            page(1, "Security reminder for all staff: passwords must contain at least 12 characters. Lost devices must "
                    "be reported within 48 hours. This bulletin does not say whether it replaces the IT policy."),
        ]),
        doc("brightline-fleet", "Brightline Couriers Fleet Report 2027", "dev", "en", [
            page(1, "Brightline Couriers operated 42 vans at the end of 2027, up from 37 at the end of 2026. During the "
                    "year the company retired five diesel vans and added ten electric vans."),
            page(2, "Quarterly operating figures\nQuarter | Deliveries | Fuel and charging cost | Average delivery time\n"
                    "Q1 | 61,200 | $48,300 | 41 minutes\nQ2 | 64,850 | $46,900 | 39 minutes\n"
                    "Q3 | 70,400 | $44,100 | 38 minutes\nQ4 | 79,300 | $45,600 | 43 minutes"),
            page(3, "Electric vans averaged $0.06 of maintenance cost per kilometre, against $0.11 for diesel vans. Two "
                    "vans were out of service for more than 30 days. The 2028 plan targets a fleet of 50 vans."),
        ]),
        doc("la-verriere", "Règlement intérieur de l'espace La Verrière", "dev", "fr", [
            page(1, "L'espace La Verrière est ouvert du lundi au vendredi de 7 h 30 à 21 h, et le samedi de 9 h à 17 h. "
                    "Il est fermé le dimanche et les jours fériés. Chaque membre reçoit un badge nominatif."),
            page(2, "Tarifs mensuels\nFormule | Prix HT | Salles de réunion incluses\nNomade | 190 € | 4 heures\n"
                    "Résident | 340 € | 10 heures\nBureau privé (2 postes) | 780 € | 20 heures\n"
                    "Le dépôt de garantie est de 300 € pour toutes les formules."),
            page(3, "La perte d'un badge est facturée 25 €. Les animaux ne sont pas admis, à l'exception des chiens "
                    "d'assistance. Le préavis de résiliation est d'un mois pour les formules Nomade et Résident, et de "
                    "trois mois pour le bureau privé."),
        ]),
    ]
    test = [
        doc("meridian-agreement", "Meridian Cold Storage Agreement", "test", "en", [
            page(1, "This storage agreement is between Coldvault Logistics Ltd (provider) and Pell & Rowe Foods plc "
                    "(customer). Coldvault reserves 640 pallet positions at its Meridian Park facility, kept between "
                    "0 °C and 4 °C. The agreement starts on 1 June 2027 and lasts 24 months."),
            page(2, "Charges schedule\nCharge | Year 1 | Year 2\nStorage per pallet per week | £2.10 | £2.25\n"
                    "Handling in per pallet | £4.50 | £4.80\nHandling out per pallet | £4.50 | £4.80\n"
                    "Invoices are issued monthly and are due within 30 days. Overdue amounts accrue interest at 1.5% per month."),
            page(3, "Coldvault's liability for lost or damaged goods is capped at £250,000 per year. The customer must "
                    "insure the stored goods at full replacement value. After the first 12 months either party may "
                    "terminate with 90 days of written notice. The agreement does not name an insurance broker."),
        ]),
        doc("meridian-variation", "Variation No. 1 to the Meridian Cold Storage Agreement", "test", "en", [
            page(1, "This variation to the Meridian Cold Storage Agreement takes effect on 1 January 2028. Where it "
                    "conflicts with the agreement, the variation prevails. The reserved capacity increases to 800 pallet "
                    "positions. The Year 2 storage charge becomes £2.20 per pallet per week."),
            page(2, "All other terms remain in force. Both parties signed this variation on 3 December 2027. Invoices "
                    "must now be sent to accounts@pellrowe.example."),
        ]),
        doc("ashford-handbook", "Ashford Public Library Staff Handbook", "test", "en", [
            page(1, "Adult members may borrow up to 10 items at a time. Standard loans last 21 days and may be renewed "
                    "twice unless another member has reserved the item."),
            page(2, "Reserved items are held at the counter for 5 days. Lost items are charged at replacement cost plus "
                    "a £3 processing fee. Staff must not waive charges above £20 without a supervisor."),
        ]),
        doc("ashford-notice", "Ashford Public Library Notice to Staff, April 2027", "test", "en", [
            page(1, "Notice to staff: adult members may borrow up to 8 items at a time. Reserved items are held for 7 "
                    "days. This notice does not say whether it replaces the staff handbook."),
        ]),
        doc("hillcrest-solar", "Hillcrest Community Solar Cooperative Annual Report 2027", "test", "en", [
            page(1, "Membership grew from 1,040 to 1,180 households in 2027. The cooperative owns three rooftop arrays "
                    "with a combined capacity of 1.6 MW. Members voted to pay a dividend of 3.2% on share capital."),
            page(2, "Quarterly generation and income\nQuarter | Generation (MWh) | Export income\nQ1 | 214 | £21,400\n"
                    "Q2 | 498 | £46,800\nQ3 | 531 | £49,900\nQ4 | 187 | £18,300\n"
                    "The grid operator pays export income 45 days after each quarter ends."),
            page(3, "Inverter faults caused 11 days of downtime at the school array. Panel cleaning costs £1,900 per "
                    "visit. The board plans to add a battery store with 500 kWh of capacity in 2029."),
        ]),
        doc("tilleuls-charte", "Charte de la Médiathèque des Tilleuls", "test", "fr", [
            page(1, "La médiathèque est ouverte le mardi, le jeudi et le vendredi de 10 h à 19 h, le mercredi et le "
                    "samedi de 9 h 30 à 18 h. Elle est fermée le dimanche et le lundi. L'inscription donne accès aux "
                    "postes informatiques."),
            page(2, "Tarifs d'inscription annuels\nCatégorie | Tarif\nMoins de 18 ans | gratuit\n"
                    "Adulte résidant dans la commune | 15 €\nAdulte hors commune | 28 €\nCollectivité | 40 €\n"
                    "Chaque inscrit peut emprunter jusqu'à 12 documents pour une durée de quatre semaines."),
            page(3, "En cas de retard de plus de 15 jours, le prêt est suspendu jusqu'au retour des documents. Un "
                    "document perdu ou abîmé doit être remplacé ou remboursé à son prix d'achat. Les boissons sont "
                    "interdites dans les salles de lecture, sauf l'eau en bouteille fermée."),
        ]),
    ]
    quarry, quarry_facts = manual("quarry-manual", "Redstone Quarries Site Safety Manual", "dev",
                                  QUARRY_SITES, QUARRY_TOPICS, QUARRY_FILLER, seed=2027)
    wards, ward_facts = manual("ward-handbook", "St Elsworth Hospital Ward Handbook", "test",
                               WARD_SITES, WARD_TOPICS, WARD_FILLER, seed=2028)
    return dev + [quarry] + test + [wards], quarry_facts, ward_facts


def ev(doc_id, number, quote):
    return {"document_id": doc_id, "page": number, "quote": quote}


def fact_ev(doc_id, facts, topic, site):
    number, rule, _ = facts[(topic, site)]
    return ev(doc_id, number, rule)


def case(case_id, split, category, language, question, document_ids, evidence, behavior, answer, tags=()):
    return {"id": case_id, "split": split, "category": category, "tags": list(tags), "language": language,
            "question": question, "document_ids": document_ids, "supporting_evidence": evidence,
            "expected_behavior": behavior, "expected_answer": answer,
            "label_provenance": PROVENANCE, "review_status": "unreviewed"}


def dev_cases(q):
    L, A, N, B, F, V, M = ("harbor-lease", "harbor-amendment", "northwind-policy", "northwind-bulletin",
                           "brightline-fleet", "la-verriere", "quarry-manual")
    def qf(topic, site):
        return fact_ev(M, q, topic, site)
    def qv(topic, site):
        return q[(topic, site)][2]
    s = "dev"
    return [
        case("d-single-01", s, "single_document", "en", "What late fee applies to Harbor Point rent payments?", [L],
             [ev(L, 2, "A late fee of 4% applies to payments received more than 10 days after the due date.")], "answer",
             "4% on payments received more than 10 days late."),
        case("d-single-02", s, "single_document", "en", "How large is Unit 4B?", [L],
             [ev(L, 1, "Unit 4B, an office of 2,400 square feet")], "answer", "2,400 square feet."),
        case("d-single-03", s, "single_document", "en", "Are personal USB storage devices allowed on Northwind clinic computers?", [N],
             [ev(N, 2, "Personal USB storage devices are prohibited on clinic computers.")], "answer", "No, they are prohibited."),
        case("d-single-04", s, "single_document", "en", "What fleet size does Brightline's 2028 plan target?", [F],
             [ev(F, 3, "The 2028 plan targets a fleet of 50 vans.")], "answer", "50 vans."),
        case("d-single-05", s, "single_document", "en", "When did the parties sign the Harbor Point amendment?", [A],
             [ev(A, 2, "Both parties signed this amendment on 14 August 2027.")], "answer", "14 August 2027."),
        case("d-table-01", s, "table", "en", "What was Brightline's fuel and charging cost in Q3?", [F],
             [ev(F, 2, "Q3 | 70,400 | $44,100 | 38 minutes")], "answer", "$44,100."),
        case("d-table-02", s, "table", "fr", "Combien d'heures de salle de réunion la formule Nomade inclut-elle ?", [V],
             [ev(V, 2, "Nomade | 190 € | 4 heures")], "answer", "4 heures par mois.", ["multilingual"]),
        case("d-table-03", s, "table", "en", "What is the monthly service charge in Year 3 of the Harbor Point lease?", [L],
             [ev(L, 2, "Year 3 | $10,200 | $1,240")], "answer", "$1,240."),
        case("d-table-04", s, "table", "en", "In which quarter did Brightline make the most deliveries?", [F],
             [ev(F, 2, "Q4 | 79,300 | $45,600 | 43 minutes")], "answer", "Q4, with 79,300 deliveries."),
        case("d-num-01", s, "numerical", "en", "How many deliveries did Brightline make in the first half of 2027?", [F],
             [ev(F, 2, "Q1 | 61,200 | $48,300 | 41 minutes\nQ2 | 64,850 | $46,900 | 39 minutes")], "answer",
             "126,050 (61,200 + 64,850)."),
        case("d-num-02", s, "numerical", "en", "By how much does the Year 3 base rent exceed the Year 1 base rent under the original lease?", [L],
             [ev(L, 2, "Year 1 | $9,600 | $1,150")], "answer", "$600 per month ($10,200 − $9,600).", ["table"]),
        case("d-num-03", s, "numerical", "en", "How much is the Harbor Point security deposit in dollars?", [L],
             [ev(L, 2, "Year 1 | $9,600 | $1,150"),
              ev(L, 3, "The tenant pays a security deposit equal to two months of Year 1 base rent.")], "answer",
             "$19,200 (two months of $9,600).", ["multi_page"]),
        case("d-num-04", s, "numerical", "fr", "Combien coûtent trois mois de formule Résident hors taxes ?", [V],
             [ev(V, 2, "Résident | 340 € | 10 heures")], "answer", "1 020 € HT (3 × 340 €).", ["multilingual", "table"]),
        case("d-cross-01", s, "cross_document", "en", "What was the Year 2 monthly base rent in the original lease, and what is it after the amendment?", [L, A],
             [ev(L, 2, "Year 2 | $9,900 | $1,150"), ev(A, 1, "The Year 2 monthly base rent is reduced to $9,700.")],
             "answer", "$9,900 originally; $9,700 after the amendment, which prevails."),
        case("d-cross-02", s, "cross_document", "en", "Where must notices now be sent, and how much notice is needed to end the Harbor Point lease early?", [L, A],
             [ev(L, 3, "Either party may end the lease early by giving 120 days of written notice after the first 18 months."),
              ev(A, 2, "Notices under the lease must now be sent to legal@harborpoint.example instead of the postal address.")],
             "answer", "To legal@harborpoint.example; 120 days of written notice, available after the first 18 months."),
        case("d-cross-03", s, "cross_document", "en", "Which Northwind document requires multi-factor authentication for remote access?", [N, B],
             [ev(N, 1, "Multi-factor authentication is required for all remote access.")], "answer",
             "Only the IT policy; the bulletin does not mention it."),
        case("d-conflict-01", s, "contradictory", "en", "What is the minimum password length for Northwind Clinics staff?", [N, B],
             [ev(N, 1, "Passwords must contain at least 14 characters"),
              ev(B, 1, "passwords must contain at least 12 characters")], "report_conflict",
             "The sources conflict: the IT policy says 14 characters and the bulletin says 12, without stating precedence."),
        case("d-conflict-02", s, "contradictory", "en", "How quickly must Northwind staff report a lost device?", [N, B],
             [ev(N, 2, "Lost or stolen devices must be reported to the service desk within 24 hours."),
              ev(B, 1, "Lost devices must be reported within 48 hours.")], "report_conflict",
             "The sources conflict: 24 hours in the IT policy and 48 hours in the bulletin."),
        case("d-ambig-01", s, "ambiguous", "en", "What is the speed limit on the haul roads?", [M],
             [qf("speed limit", site) for site in QUARRY_SITES], "clarify",
             "It depends on the site: " + "; ".join(f"{site} {qv('speed limit', site)} km/h" for site in QUARRY_SITES) + ".",
             ["long_document"]),
        case("d-ambig-02", s, "ambiguous", "en", "Who approves hot work permits?", [M],
             [qf("hot work", site) for site in QUARRY_SITES], "clarify",
             "It depends on the site: " + "; ".join(f"{site}: {qv('hot work', site)}" for site in QUARRY_SITES) + ".",
             ["long_document"]),
        case("d-ambig-03", s, "ambiguous", "en", "What deposit does the Harbor Point tenant pay?", [L],
             [ev(L, 2, "Year 1 | $9,600 | $1,150"),
              ev(L, 3, "A separate key and access-card deposit of $350 is refundable when all cards are returned.")], "clarify",
             "Two deposits: a security deposit of two months of Year 1 base rent ($19,200) and a $350 key and access-card deposit."),
        case("d-none-01", s, "unanswerable", "en", "Who is the chief executive of Kestrel Analytics?", [L], [], "abstain", None),
        case("d-none-02", s, "unanswerable", "en", "What revenue does Brightline expect in 2028?", [F], [], "abstain", None),
        case("d-none-03", s, "unanswerable", "fr", "Quelle est la capacité maximale de la salle de réunion de La Verrière ?", [V], [],
             "abstain", None, ["multilingual"]),
        case("d-none-04", s, "unanswerable", "en", "What noise level requires hearing protection at the West Pit?", [M], [],
             "abstain", None, ["distractor", "long_document"]),
        case("d-long-01", s, "long_document", "en", "What is the haul road speed limit at the East Pit?", [M],
             [qf("speed limit", "East Pit")], "answer", f"{qv('speed limit', 'East Pit')} km/h.", ["distractor"]),
        case("d-long-02", s, "long_document", "en", "Who approves hot work permits at the Crusher Plant?", [M],
             [qf("hot work", "Crusher Plant")], "answer", f"The {qv('hot work', 'Crusher Plant')}.", ["distractor"]),
        case("d-long-03", s, "long_document", "en", "Where is the North Pit first aid station?", [M],
             [qf("first aid", "North Pit")], "answer", f"At {qv('first aid', 'North Pit')}.", ["distractor"]),
        case("d-long-04", s, "long_document", "en", "How many tags per isolation point does lockout at the East Pit require?", [M],
             [qf("lockout", "East Pit")], "answer", f"{qv('lockout', 'East Pit')}, plus a personal padlock.", ["distractor"]),
        case("d-long-05", s, "long_document", "en", "How often are dust levels sampled at the Crusher Plant?", [M],
             [qf("dust monitoring", "Crusher Plant")], "answer", f"Every {qv('dust monitoring', 'Crusher Plant')} days.", ["distractor"]),
        case("d-distract-01", s, "distractor", "en", "How many hours per day may visitors stay at the North Pit?", [M],
             [qf("visitors", "North Pit")], "answer", f"At most {qv('visitors', 'North Pit')} hours.", ["long_document"]),
        case("d-distract-02", s, "distractor", "en", "How many minutes in advance are blasts announced at the East Pit?", [M],
             [qf("blasting", "East Pit")], "answer", f"{qv('blasting', 'East Pit')} minutes.", ["long_document"]),
        case("d-distract-03", s, "distractor", "en", "When does the night shift run at the Crusher Plant?", [M],
             [qf("night shift", "Crusher Plant")], "answer", f"{qv('night shift', 'Crusher Plant')}.", ["long_document"]),
        case("d-distract-04", s, "distractor", "en", "Above what noise level is hearing protection mandatory at the North Pit?", [M],
             [qf("hearing protection", "North Pit")], "answer", f"{qv('hearing protection', 'North Pit')} dB(A).", ["long_document"]),
        case("d-para-01", s, "paraphrase", "en", "How long will Kestrel rent the office for?", [L],
             [ev(L, 1, "The term begins on 1 March 2027 and runs for 36 months.")], "answer", "36 months from 1 March 2027."),
        case("d-para-02", s, "paraphrase", "en", "What penalty does the tenant face for paying rent late?", [L],
             [ev(L, 2, "A late fee of 4% applies to payments received more than 10 days after the due date.")], "answer",
             "A 4% late fee after 10 days."),
        case("d-para-03", s, "paraphrase", "en", "How often must Northwind staff pick a new password?", [N],
             [ev(N, 1, "must be changed every 180 days")], "answer", "Every 180 days."),
        case("d-para-04", s, "paraphrase", "en", "What does it cost Brightline per kilometre to service a battery-powered van?", [F],
             [ev(F, 3, "Electric vans averaged $0.06 of maintenance cost per kilometre")], "answer", "$0.06 per kilometre."),
        case("d-para-05", s, "paraphrase", "en", "Where should people gather during an emergency at the East Pit?", [M],
             [qf("emergency assembly", "East Pit")], "answer", f"At {qv('emergency assembly', 'East Pit')}.",
             ["long_document", "distractor"]),
        case("d-multi-01", s, "multilingual", "fr", "Quels sont les horaires d'ouverture de La Verrière le samedi ?", [V],
             [ev(V, 1, "le samedi de 9 h à 17 h")], "answer", "De 9 h à 17 h."),
        case("d-multi-02", s, "multilingual", "en", "How much does a lost badge cost at La Verrière?", [V],
             [ev(V, 3, "La perte d'un badge est facturée 25 €.")], "answer", "€25.", ["cross_lingual"]),
        case("d-multi-03", s, "multilingual", "fr", "Quel est le dépôt pour les cartes d'accès à Harbor Point ?", [L],
             [ev(L, 3, "A separate key and access-card deposit of $350 is refundable when all cards are returned.")], "answer",
             "350 $, remboursables au retour de toutes les cartes.", ["cross_lingual"]),
        case("d-multi-04", s, "multilingual", "fr", "Les chiens sont-ils autorisés à La Verrière ?", [V],
             [ev(V, 3, "Les animaux ne sont pas admis, à l'exception des chiens d'assistance.")], "answer",
             "Seulement les chiens d'assistance.", ["paraphrase"]),
        case("d-multi-05", s, "multilingual", "en", "What notice period applies to cancelling a private office at La Verrière?", [V],
             [ev(V, 3, "et de trois mois pour le bureau privé")], "answer", "Three months.", ["cross_lingual"]),
    ]


def test_cases(w):
    G, V, H, N, S, T, W = ("meridian-agreement", "meridian-variation", "ashford-handbook", "ashford-notice",
                           "hillcrest-solar", "tilleuls-charte", "ward-handbook")
    def wf(topic, site):
        return fact_ev(W, w, topic, site)
    def wv(topic, site):
        return w[(topic, site)][2]
    s = "test"
    return [
        case("t-single-01", s, "single_document", "en", "Who is the customer under the Meridian storage agreement?", [G],
             [ev(G, 1, "Pell & Rowe Foods plc (customer)")], "answer", "Pell & Rowe Foods plc."),
        case("t-single-02", s, "single_document", "en", "At what temperature range does Coldvault keep the Meridian Park facility?", [G],
             [ev(G, 1, "kept between 0 °C and 4 °C")], "answer", "Between 0 °C and 4 °C."),
        case("t-single-03", s, "single_document", "en", "How long do standard Ashford library loans last?", [H],
             [ev(H, 1, "Standard loans last 21 days")], "answer", "21 days."),
        case("t-single-04", s, "single_document", "en", "What dividend did Hillcrest members vote to pay?", [S],
             [ev(S, 1, "Members voted to pay a dividend of 3.2% on share capital.")], "answer", "3.2% on share capital."),
        case("t-single-05", s, "single_document", "en", "When did the parties sign the Meridian variation?", [V],
             [ev(V, 2, "Both parties signed this variation on 3 December 2027.")], "answer", "3 December 2027."),
        case("t-table-01", s, "table", "en", "What is the Year 2 handling out charge per pallet in the Meridian agreement?", [G],
             [ev(G, 2, "Handling out per pallet | £4.50 | £4.80")], "answer", "£4.80."),
        case("t-table-02", s, "table", "en", "What export income did Hillcrest earn in Q2?", [S],
             [ev(S, 2, "Q2 | 498 | £46,800")], "answer", "£46,800."),
        case("t-table-03", s, "table", "fr", "Quel est le tarif d'inscription pour un adulte hors commune aux Tilleuls ?", [T],
             [ev(T, 2, "Adulte hors commune | 28 €")], "answer", "28 € par an.", ["multilingual"]),
        case("t-table-04", s, "table", "en", "In which quarter did Hillcrest generate the least electricity?", [S],
             [ev(S, 2, "Q4 | 187 | £18,300")], "answer", "Q4, with 187 MWh."),
        case("t-num-01", s, "numerical", "en", "How much electricity did Hillcrest generate in total in 2027?", [S],
             [ev(S, 2, "Q1 | 214 | £21,400\nQ2 | 498 | £46,800\nQ3 | 531 | £49,900\nQ4 | 187 | £18,300")], "answer",
             "1,430 MWh.", ["table"]),
        case("t-num-02", s, "numerical", "en", "By how many households did Hillcrest membership grow in 2027?", [S],
             [ev(S, 1, "Membership grew from 1,040 to 1,180 households in 2027.")], "answer", "140 households."),
        case("t-num-03", s, "numerical", "en", "What is the weekly storage cost in Year 1 if all originally reserved Meridian pallet positions are used?", [G],
             [ev(G, 1, "Coldvault reserves 640 pallet positions"), ev(G, 2, "Storage per pallet per week | £2.10 | £2.25")],
             "answer", "£1,344 per week (640 × £2.10).", ["multi_page", "table"]),
        case("t-num-04", s, "numerical", "fr", "Combien coûtent deux inscriptions annuelles d'adultes hors commune aux Tilleuls ?", [T],
             [ev(T, 2, "Adulte hors commune | 28 €")], "answer", "56 € (2 × 28 €).", ["multilingual", "table"]),
        case("t-cross-01", s, "cross_document", "en", "How many pallet positions did Coldvault originally reserve, and how many after the variation?", [G, V],
             [ev(G, 1, "Coldvault reserves 640 pallet positions"),
              ev(V, 1, "The reserved capacity increases to 800 pallet positions.")], "answer",
             "640 originally; 800 from 1 January 2028."),
        case("t-cross-02", s, "cross_document", "en", "What Year 2 storage charge did the agreement set, and what applies after the variation?", [G, V],
             [ev(G, 2, "Storage per pallet per week | £2.10 | £2.25"),
              ev(V, 1, "The Year 2 storage charge becomes £2.20 per pallet per week.")], "answer",
             "£2.25 in the agreement; £2.20 after the variation, which prevails."),
        case("t-cross-03", s, "cross_document", "en", "Where must Meridian invoices now be sent, and when are they due?", [G, V],
             [ev(G, 2, "Invoices are issued monthly and are due within 30 days."),
              ev(V, 2, "Invoices must now be sent to accounts@pellrowe.example.")], "answer",
             "To accounts@pellrowe.example; due within 30 days."),
        case("t-conflict-01", s, "contradictory", "en", "How many items may an adult Ashford library member borrow at once?", [H, N],
             [ev(H, 1, "Adult members may borrow up to 10 items at a time."),
              ev(N, 1, "adult members may borrow up to 8 items at a time")], "report_conflict",
             "The sources conflict: 10 in the handbook, 8 in the notice, without stated precedence."),
        case("t-conflict-02", s, "contradictory", "en", "How long does Ashford library hold a reserved item?", [H, N],
             [ev(H, 2, "Reserved items are held at the counter for 5 days."),
              ev(N, 1, "Reserved items are held for 7 days.")], "report_conflict",
             "The sources conflict: 5 days in the handbook, 7 days in the notice."),
        case("t-ambig-01", s, "ambiguous", "en", "What are the visiting hours?", [W],
             [wf("visiting hours", site) for site in WARD_SITES], "clarify",
             "It depends on the ward: " + "; ".join(f"{site} {wv('visiting hours', site)}" for site in WARD_SITES) + ".",
             ["long_document"]),
        case("t-ambig-02", s, "ambiguous", "en", "What colour identification band do patients wear?", [W],
             [wf("identification", site) for site in WARD_SITES], "clarify",
             "It depends on the ward: " + "; ".join(f"{site} {wv('identification', site)}" for site in WARD_SITES) + ".",
             ["long_document"]),
        case("t-ambig-03", s, "ambiguous", "en", "How much does Meridian storage cost per pallet per week?", [G, V],
             [ev(G, 2, "Storage per pallet per week | £2.10 | £2.25"),
              ev(V, 1, "The Year 2 storage charge becomes £2.20 per pallet per week.")], "clarify",
             "It depends on the year: £2.10 in Year 1; £2.20 in Year 2 after the variation."),
        case("t-none-01", s, "unanswerable", "en", "Who is Coldvault's insurance broker?", [G], [], "abstain", None),
        case("t-none-02", s, "unanswerable", "en", "What profit did Hillcrest make in 2027?", [S], [], "abstain", None),
        case("t-none-03", s, "unanswerable", "fr", "Combien coûte l'impression d'une page aux Tilleuls ?", [T], [], "abstain", None,
             ["multilingual"]),
        case("t-none-04", s, "unanswerable", "en", "What are the visiting hours on the Paediatric Ward?", [W], [], "abstain", None,
             ["distractor", "long_document"]),
        case("t-long-01", s, "long_document", "en", "How often is hand hygiene audited on the Orthopaedic Ward?", [W],
             [wf("hand hygiene", "Orthopaedic Ward")], "answer", f"Every {wv('hand hygiene', 'Orthopaedic Ward')} weeks.",
             ["distractor"]),
        case("t-long-02", s, "long_document", "en", "When do medication rounds start on the Maternity Ward?", [W],
             [wf("medication rounds", "Maternity Ward")], "answer", f"{wv('medication rounds', 'Maternity Ward')}.", ["distractor"]),
        case("t-long-03", s, "long_document", "en", "By what time should patients be discharged from the Cardiology Ward?", [W],
             [wf("discharge", "Cardiology Ward")], "answer", f"By {wv('discharge', 'Cardiology Ward')}.", ["distractor"]),
        case("t-long-04", s, "long_document", "en", "How often is bed linen changed on the Orthopaedic Ward?", [W],
             [wf("linen", "Orthopaedic Ward")], "answer", f"Every {wv('linen', 'Orthopaedic Ward')} days, or sooner if soiled.",
             ["distractor"]),
        case("t-long-05", s, "long_document", "en", "How far from monitoring equipment must mobile phones be kept on the Cardiology Ward?", [W],
             [wf("mobile phones", "Cardiology Ward")], "answer", f"At least {wv('mobile phones', 'Cardiology Ward')} metres.",
             ["distractor"]),
        case("t-distract-01", s, "distractor", "en", "How many visitors may be at a bedside on the Maternity Ward?", [W],
             [wf("visitors per bed", "Maternity Ward")], "answer", f"No more than {wv('visitors per bed', 'Maternity Ward')}.",
             ["long_document"]),
        case("t-distract-02", s, "distractor", "en", "What are the visiting hours on the Orthopaedic Ward?", [W],
             [wf("visiting hours", "Orthopaedic Ward")], "answer", f"{wv('visiting hours', 'Orthopaedic Ward')}.", ["long_document"]),
        case("t-distract-03", s, "distractor", "en", "For how many hours may visitor food be stored on the Cardiology Ward?", [W],
             [wf("visitor food", "Cardiology Ward")], "answer", f"No more than {wv('visitor food', 'Cardiology Ward')} hours.",
             ["long_document"]),
        case("t-distract-04", s, "distractor", "en", "What colour identification band do patients on the Orthopaedic Ward wear?", [W],
             [wf("identification", "Orthopaedic Ward")], "answer", f"{wv('identification', 'Orthopaedic Ward').capitalize()}.",
             ["long_document"]),
        case("t-para-01", s, "paraphrase", "en", "What is the most Coldvault would pay in a year for spoiled goods?", [G],
             [ev(G, 3, "Coldvault's liability for lost or damaged goods is capped at £250,000 per year.")], "answer", "£250,000."),
        case("t-para-02", s, "paraphrase", "en", "What happens if Pell & Rowe pays a bill late?", [G],
             [ev(G, 2, "Overdue amounts accrue interest at 1.5% per month.")], "answer", "Interest of 1.5% per month."),
        case("t-para-03", s, "paraphrase", "en", "What extra charge is added to the replacement price of a lost library item?", [H],
             [ev(H, 2, "Lost items are charged at replacement cost plus a £3 processing fee.")], "answer", "A £3 processing fee."),
        case("t-para-04", s, "paraphrase", "en", "How much power can Hillcrest's panels produce at most?", [S],
             [ev(S, 1, "three rooftop arrays with a combined capacity of 1.6 MW")], "answer", "1.6 MW combined."),
        case("t-para-05", s, "paraphrase", "en", "Where do people on the Maternity Ward go if the fire alarm sounds?", [W],
             [wf("fire assembly", "Maternity Ward")], "answer", f"To {wv('fire assembly', 'Maternity Ward')}.",
             ["long_document", "distractor"]),
        case("t-multi-01", s, "multilingual", "fr", "Quels jours la médiathèque des Tilleuls est-elle fermée ?", [T],
             [ev(T, 1, "Elle est fermée le dimanche et le lundi.")], "answer", "Le dimanche et le lundi."),
        case("t-multi-02", s, "multilingual", "en", "How many items can a member of the Tilleuls media library borrow?", [T],
             [ev(T, 2, "Chaque inscrit peut emprunter jusqu'à 12 documents pour une durée de quatre semaines.")], "answer",
             "Up to 12 items for four weeks.", ["cross_lingual"]),
        case("t-multi-03", s, "multilingual", "fr", "Combien d'emplacements de palettes Coldvault réserve-t-il au départ ?", [G],
             [ev(G, 1, "Coldvault reserves 640 pallet positions")], "answer", "640 emplacements.", ["cross_lingual"]),
        case("t-multi-04", s, "multilingual", "fr", "Peut-on boire du café dans les salles de lecture des Tilleuls ?", [T],
             [ev(T, 3, "Les boissons sont interdites dans les salles de lecture, sauf l'eau en bouteille fermée.")], "answer",
             "Non, seule l'eau en bouteille fermée est autorisée.", ["paraphrase"]),
        case("t-multi-05", s, "multilingual", "en", "What happens when a Tilleuls loan is more than 15 days late?", [T],
             [ev(T, 3, "En cas de retard de plus de 15 jours, le prêt est suspendu jusqu'au retour des documents.")], "answer",
             "Borrowing is suspended until the items are returned.", ["cross_lingual"]),
    ]


def build():
    docs, quarry_facts, ward_facts = documents()
    return {
        "version": "documind-retrieval-v2",
        "license": "CC0-1.0",
        "description": ("Page-level retrieval benchmark: fictional English and French documents with gold evidence pages. "
                        "Retrieval labels only; expected answers are for separate answer-level evaluation."),
        "provenance": {
            "documents": "Fictional organisations, people and figures written for this dataset. No third-party text.",
            "labels": PROVENANCE,
            "generator": "eval/datasets/v2/build_dataset.py (deterministic; random seeds 2027 and 2028)",
            "review_status": "unreviewed",
        },
        "splits": {"dev": "development: tune and debug here", "test": "held out: score a frozen configuration once"},
        "documents": docs,
        "cases": dev_cases(quarry_facts) + test_cases(ward_facts),
    }


def render():
    return json.dumps(build(), indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT}")
