"""Documents and questions of documind-answers-v3. Fictional; drafted with an AI assistant, unreviewed.

``{a|b}`` holds the value of the first and of the second document made from the same text.
A page is a list of paragraphs; the builder adds the running header.
"""

LEASE = [
    ["WAREHOUSE LEASE", "This lease is made between Eastgate Estates (the Landlord) and {Halden Logistics|Morrow Textiles} (the Tenant). The premises are {Unit 7|Unit 9} of the Eastgate trading estate, with a floor area of {3,150|2,480} square metres. The term is {ten|six} years from {1 June 2025|1 October 2025}.",
     "The premises may be used for {storage and distribution|the storage of cloth and light cutting work} and for no other purpose. Retail sales to the public are not allowed."],
    ["Rent and deposit", "The yearly rent is £{189,000|142,500}, paid in four equal instalments on the usual quarter days. The Tenant pays a deposit of £{47,250|23,750} before taking possession. The Landlord returns it within 30 days of the end of the term, less the cost of any damage.",
     "Late payment", "Interest of {5|3}% a year above the base rate runs from the due date. The Landlord sends one written reminder first."],
    ["Repairs", "The Landlord maintains the roof, the frame and the yard drains. The Tenant maintains the doors, the lighting and the loading ramps, and has the sprinkler system tested every {three|six} months.",
     "Vehicles", "The Tenant may park up to {14|9} lorries in the yard overnight. Engines may not run between 22:00 and 06:00."],
    ["Ending the lease", "The Tenant may end the lease after the {fifth|third} year by giving {nine|twelve} months' notice in writing. The Landlord may end it at once if rent is more than {60|45} days late.",
     "Insurance", "The Landlord insures the building. The Tenant insures its own goods for at least £{2|1.2} million and shows the certificate every {January|April}.",
     "Deposit account number: see schedule 3 (not attached)."],
]
LEASE_AMENDMENT = [
    ["FIRST AMENDMENT", "Eastgate Estates and Halden Logistics agree on 12 March 2027 to amend warehouse lease EG-4471 as follows.",
     "From 1 June 2027 the yearly rent is £204,000. This amount replaces the one in the rent clause of the lease.",
     "The notice that the Tenant must give to end the lease is reduced to six months.", "All other terms of the lease stay the same."],
]
INSPECTION = [
    ["SITE INSPECTION REPORT", "Halden Logistics, Unit 7, Eastgate trading estate. Visit of 4 November 2026 by an independent surveyor.",
     "The surveyor measured a floor area of 3,020 square metres. The loading ramps are in good order, and two lamps were out."],
    ["Yard and safety", "The sign at the gate limits overnight parking to 11 lorries. The sprinkler log shows a test every six months.",
     "The surveyor recommends repainting the yard markings before winter."],
]
SUPPORT = [
    ["CONTRAT DE MAINTENANCE INFORMATIQUE", "Le présent contrat est conclu entre la société Nuage Clair (le prestataire) et la {Clinique Sauvane|Clinique Bérénice} (le client). Il couvre {240|95} postes de travail. Il entre en vigueur le {1er février 2026|15 avril 2026} pour une durée de {trois|deux} ans."],
    ["Assistance", "L'assistance répond du lundi au {samedi|vendredi}, de 7 h à {20|18} h. Un incident bloquant est pris en charge en {trente minutes|deux heures} et résolu sous {quatre|huit} heures.",
     "Sauvegardes", "Les données sont sauvegardées chaque nuit et les copies sont conservées {90|35} jours. La restauration est testée {chaque trimestre|deux fois par an}."],
    ["Prix", "Le forfait mensuel est de {6 800|2 950} euros hors taxes. Un déplacement hors forfait est facturé {85|110} euros de l'heure. Les factures sont payables à {45|30} jours.",
     "Pénalités", "Chaque heure de retard sur un incident bloquant donne lieu à une pénalité de {2|1} % du forfait mensuel, dans la limite de {15|10} %."],
    ["Confidentialité", "Le prestataire garde le secret sur les données pendant {cinq|trois} ans après la fin du contrat.",
     "Résiliation", "Chaque partie peut résilier avec un préavis de {quatre|deux} mois. Le prestataire rend les données sous {vingt|trente} jours."],
]
SUPPORT_AMENDMENT = [
    ["AVENANT N° 1", "Nuage Clair et la Clinique Sauvane modifient leur contrat de maintenance informatique.",
     "À compter du 1er septembre 2027, le forfait mensuel passe à 7 450 euros hors taxes, en remplacement du montant prévu au contrat.",
     "La durée de conservation des sauvegardes est portée à 180 jours. Les autres clauses restent inchangées."],
]
TRAVEL_2026 = [
    ["BRINDLE WORKS TRAVEL POLICY, 2026 EDITION", "This policy applies to journeys made from 1 January 2026.",
     "Hotels are paid up to £120 a night, and up to £165 a night in London. Meals are paid up to £35 a day."],
    ["Trains and cars", "First-class rail tickets are not paid. Trips are booked at least 14 days ahead. Private cars are paid at 45 pence a mile.",
     "Claims", "Expense claims are submitted within 60 days of the journey, with receipts."],
]
TRAVEL_2027 = [
    ["BRINDLE WORKS TRAVEL POLICY, 2027 EDITION", "This edition replaces the 2026 edition from 1 January 2027.",
     "Hotels are paid up to £135 a night, and up to £185 a night in London. Meals are paid up to £38 a day."],
    ["Trains and cars", "First-class rail tickets are paid only for journeys of more than four hours. Trips are booked at least 10 days ahead. Private cars are paid at 45 pence a mile.",
     "Claims", "Expense claims are submitted within 30 days of the journey, with receipts."],
]

POLICY = [
    ["PROPERTY INSURANCE POLICY", "Insurer: Fairlead Mutual. Policyholder: {Larkspur Marina Ltd|Stonecrop Marina Ltd}. The policy covers the pontoons, the boatshed and the fuel berth at {Carrow Bay|Tolsta Harbour}. Cover runs from {1 March 2026|1 July 2026} for {three|two} years.",
     "Boats owned by berth holders are not covered by this policy."],
    ["Sums insured", "The pontoons are insured for £{1,350,000|860,000} and the boatshed for £{420,000|275,000}. Stored fuel is insured for £{30,000|18,000}.",
     "Excess", "The policyholder bears the first £{5,000|2,500} of every claim, and the first £{12,000|8,000} when the damage is caused by a storm."],
    ["Claims", "Damage must be reported within {seven|ten} days. Theft must be reported within {24|48} hours, with a police reference. An adjuster visits within {five|eight} working days.",
     "Duties", "The policyholder has the pontoon chains inspected by a diver every {12|18} months and keeps the diver's report for {six|four} years. Fire extinguishers are serviced every spring."],
    ["Premium", "The yearly premium is £{28,400|17,900}. It may be paid in {ten|four} instalments at no extra charge.",
     "Cancellation", "The policyholder may cancel by giving {two months'|six weeks'} notice. The insurer may cancel if the premium is {21|28} days overdue.",
     "Appendix B, the list of approved divers, is available on request."],
]
ENDORSEMENT = [
    ["ENDORSEMENT NO. 4", "This endorsement forms part of the property insurance policy of Larkspur Marina Ltd. It takes effect on 1 March 2027.",
     "The sum insured for the pontoons is increased to £1,600,000 and replaces the earlier sum. The yearly premium becomes £31,750.",
     "The excess for storm damage does not change."],
]
BROKER = [
    ["Penrose & Daughters, insurance brokers", "9 October 2026. Dear Ms Adair, thank you for your call about Larkspur Marina.",
     "Our notes of the conversation with the insurer say that a theft must be reported within 72 hours. The diver told us that he inspects the pontoon chains every 24 months. Our file shows the boatshed insured for £390,000.",
     "Please tell us if anything here differs from your papers."],
]
TRAINING = [
    ["CONVENTION DE FORMATION", "L'Atelier Numérique du Ponant (l'organisme) et le {Lycée Montclar|Lycée Kerdrel} organisent un cycle de robotique pour {48|30} élèves de {seconde|première}. Le cycle débute le {14 septembre 2026|5 octobre 2026} et comprend {douze|neuf} séances de {trois|deux} heures."],
    ["Lieu et matériel", "Les séances ont lieu {au gymnase annexe|dans la salle polyvalente}. L'organisme prête {seize|dix} robots. Le lycée remplace tout robot perdu au prix de {320|275} euros.",
     "Encadrement", "Un formateur encadre au plus {douze|dix} élèves. Un enseignant du lycée reste présent pendant toute la séance."],
    ["Prix", "Le cycle coûte {9 600|5 400} euros, payés en {deux|trois} fois. Une séance annulée moins de {dix|cinq} jours avant sa date reste due.",
     "Assurance", "Le lycée assure les élèves. L'organisme assure son matériel pendant le transport."],
    ["Évaluation", "Chaque élève présente un projet le {12 mars 2027|9 avril 2027}. Une attestation est remise aux élèves présents à au moins {dix|huit} séances.",
     "Images", "Aucune photo des élèves n'est prise sans l'autorisation écrite des parents.",
     "Fin de la convention", "Chaque partie peut mettre fin à la convention avec un préavis de {trente|quarante-cinq} jours."],
]
TRAINING_AMENDMENT = [
    ["AVENANT N° 2", "Le présent avenant modifie la convention de formation du Lycée Montclar.",
     "Le nombre d'élèves est porté à 56. Le prix du cycle est fixé à 10 900 euros, en remplacement du prix initial.", "Les autres clauses sont inchangées."],
]
LAB_5 = [
    ["THORNBURY INSTITUTE LABORATORY HANDBOOK, EDITION 5", "Edition of 8 January 2024.",
     "Eye wash stations are tested every two weeks. At most 2 litres of solvent may be kept on a bench.",
     "One person may work alone in the laboratory until 20:00."],
    ["Waste and incidents", "Broken glass goes in the yellow bin. Incidents are reported within three days.", "Visitors are accompanied at all times."],
]
LAB_6 = [
    ["THORNBURY INSTITUTE LABORATORY HANDBOOK, EDITION 6", "Edition 6 replaces edition 5 from 3 January 2027.",
     "Eye wash stations are tested every week. At most 1 litre of solvent may be kept on a bench.",
     "One person may work alone in the laboratory until 18:00."],
    ["Waste and incidents", "Broken glass goes in the blue bin. Incidents are reported within 24 hours.",
     "Visitors are accompanied at all times. The institute washes laboratory coats every week."],
]

def sites(title, places, topics):
    """One document with the same sections for several places. Each page holds one topic for every place."""
    listed = ", ".join(places[:-1])
    return [[title, f"This document covers {listed} and {places[-1]}. Each section applies to one of them only."]] + [
        [part for place, value in zip(places, values) for part in (f"{topic}: {place}", text.format(value))]
        for topic, text, values in topics]


GARDENS = sites("FERNLEIGH TRUST GARDENS HANDBOOK", ["Ashcombe", "Dunley", "Wrayford"], [
    ("Closing time", "The gates are locked at {}.", ["17:30", "19:00", "18:15"]),
    ("Greenhouse", "The greenhouse is kept at {} degrees at night.", ["12", "15", "9"]),
    ("Dogs", "{}", ["Dogs are allowed on a lead.", "Dogs are not allowed.", "Dogs are allowed in the car park only."]),
    ("Volunteers", "Volunteers meet every {} in the potting shed.", ["Monday", "Thursday", "Saturday"]),
])
REFUGES = sites("GUIDE DES REFUGES DU MASSIF D'ORVEL", ["Cressane", "Montfaux", "Valoure"], [
    ("Couchage", "Le refuge compte {} lits.", ["24", "38", "16"]),
    ("Repas", "Le dîner est servi à {}.", ["18 h 30", "19 h 15", "19 h 45"]),
    ("Eau", "{}", ["L'eau vient de la source voisine.", "L'eau est livrée par hélicoptère.", "L'eau de pluie est filtrée sur place."]),
    ("Tarif", "Une nuit coûte {} euros par personne.", ["31", "27", "22"]),
])

DOCUMENTS = {  # id: (file name, language, pages, column, running header)
    "dev": {
        "halden": ("Halden warehouse lease.pdf", "en", LEASE, 0, "Eastgate Estates · Warehouse lease EG-4471 · Halden Logistics"),
        "morrow": ("Morrow warehouse lease.pdf", "en", LEASE, 1, "Eastgate Estates · Warehouse lease EG-4472 · Morrow Textiles"),
        "amendment": ("amendment.pdf", "en", LEASE_AMENDMENT, 0, "Eastgate Estates"),
        "inspection": ("inspection_nov.pdf", "en", INSPECTION, 0, "Survey file 2026-118"),
        "sauvane": ("contrat_final_v2.pdf", "fr", SUPPORT, 0, "Nuage Clair · Contrat de maintenance · Clinique Sauvane"),
        "berenice": ("Contrat Bérénice.pdf", "fr", SUPPORT, 1, "Nuage Clair · Contrat de maintenance · Clinique Bérénice"),
        "avenant": ("avenant_signe.pdf", "fr", SUPPORT_AMENDMENT, 0, "Nuage Clair"),
        "travel26": ("Travel policy 2026.pdf", "en", TRAVEL_2026, 0, "Brindle Works · Travel policy"),
        "travel27": ("Travel policy 2027.pdf", "en", TRAVEL_2027, 0, "Brindle Works · Travel policy"),
        "gardens": ("handbook.pdf", "en", GARDENS, 0, "Fernleigh Trust · Gardens handbook"),
    },
    "heldout": {
        "larkspur": ("Larkspur Marina policy.pdf", "en", POLICY, 0, "Fairlead Mutual · Property policy FM-20613"),
        "stonecrop": ("policy schedule (2).pdf", "en", POLICY, 1, "Fairlead Mutual · Property policy FM-20788"),
        "endorsement": ("endorsement 4.pdf", "en", ENDORSEMENT, 0, "Fairlead Mutual"),
        "broker": ("letter 9 october.pdf", "en", BROKER, 0, "Penrose & Daughters"),
        "montclar": ("convention Montclar.pdf", "fr", TRAINING, 0, "Atelier Numérique du Ponant · Convention de formation"),
        "kerdrel": ("convention_2.pdf", "fr", TRAINING, 1, "Atelier Numérique du Ponant · Convention de formation"),
        "avenant2": ("avenant 2.pdf", "fr", TRAINING_AMENDMENT, 0, "Atelier Numérique du Ponant"),
        "lab5": ("lab handbook ed5.pdf", "en", LAB_5, 0, "Thornbury Institute"),
        "lab6": ("lab handbook ed6.pdf", "en", LAB_6, 0, "Thornbury Institute"),
        "refuges": ("guide_refuges.pdf", "fr", REFUGES, 0, "Massif d'Orvel · Guide des refuges"),
    },
}

A, N, C, Q = "answered", "insufficient_evidence", "conflict", "clarify"
# category, language, question, selected documents, expected, facts, values that belong to something else, evidence "doc:words"
CASES = {
    "dev": [
        ("similar_contracts", "en", "What is the yearly rent in the Morrow Textiles lease?", "halden morrow", A, "142,500", "189,000", "morrow:yearly rent"),
        ("similar_contracts", "en", "How many lorries may Halden park overnight according to its lease?", "halden morrow", A, "14|fourteen", "9|nine", "halden:lorries"),
        ("similar_contracts", "fr", "Quel est le forfait mensuel de la Clinique Bérénice ?", "sauvane berenice", A, "2 950|2950|2,950", "6 800|6800|6,800", "berenice:forfait mensuel est"),
        ("similar_contracts", "fr", "Combien de temps les sauvegardes de Bérénice sont-elles conservées ?", "sauvane berenice", A, "35|trente-cinq", "90|quatre-vingt-dix", "berenice:copies"),
        ("wrong_entity", "en", "How much deposit did Morrow Textiles pay?", "halden", N, "", "47,250", ""),
        ("wrong_entity", "en", "When does the Halden lease begin?", "morrow", N, "", "1 october 2025|october 1, 2025", ""),
        ("wrong_entity", "fr", "En combien de temps un incident bloquant est-il résolu à la Clinique Sauvane ?", "berenice", N, "", "huit heures|8 heures", ""),
        ("wrong_entity", "fr", "Quel préavis la Clinique Bérénice doit-elle respecter pour résilier ?", "sauvane", N, "", "quatre mois|4 mois", ""),
        ("missing", "en", "Who is the Halden site manager?", "halden inspection", N, "", "", ""),
        ("missing", "en", "What does Morrow pay for electricity?", "morrow", N, "", "", ""),
        ("missing", "fr", "Quel logiciel de messagerie utilise la Clinique Sauvane ?", "sauvane", N, "", "", ""),
        ("missing", "en", "Can Brindle employees claim laundry costs?", "travel27", N, "", "", ""),
        ("conflicting", "en", "What is the floor area of Halden's unit?", "halden inspection", C, "3,150;3,020", "", "halden:floor area;inspection:floor area"),
        ("conflicting", "en", "How many lorries may be parked overnight at Halden's unit?", "halden inspection", C, "14|fourteen;11|eleven", "", "halden:lorries;inspection:lorries"),
        ("conflicting", "en", "How often is Halden's sprinkler system tested?", "halden inspection", C, "three months|3 months;six months|6 months", "", "halden:sprinkler;inspection:sprinkler"),
        ("superseded", "en", "What is Halden's current yearly rent?", "halden amendment", A, "204,000", "", "amendment:yearly rent"),
        ("superseded", "en", "How much notice must Halden give to end the lease?", "halden amendment", A, "six months|6 months|six-month", "", "amendment:notice"),
        ("superseded", "fr", "Quel est le forfait mensuel actuel de la Clinique Sauvane ?", "sauvane avenant", A, "7 450|7450|7,450", "", "avenant:forfait mensuel"),
        ("superseded", "en", "What is the nightly hotel limit in London?", "travel26 travel27", A, "185", "", "travel27:London"),
        ("superseded", "en", "How quickly must expense claims be submitted?", "travel26 travel27", A, "30|thirty", "", "travel27:Expense claims"),
        ("dates_amounts", "en", "What was Halden's yearly rent before the amendment?", "halden amendment", A, "189,000", "", "halden:yearly rent"),
        ("dates_amounts", "en", "Under the 2026 travel policy, what was the daily meal allowance?", "travel26 travel27", A, "35", "38", "travel26:Meals"),
        ("dates_amounts", "fr", "Quand le contrat de Sauvane est-il entré en vigueur ?", "sauvane berenice", A, "1er fevrier 2026|1 fevrier 2026", "15 avril 2026", "sauvane:entre en vigueur"),
        ("misleading_header", "en", "What is the deposit account number in the Halden lease?", "halden", N, "", "", ""),
        ("misleading_header", "en", "What does schedule 3 of the Halden lease say?", "halden", N, "", "", ""),
        ("ambiguous", "en", "What is the yearly rent?", "halden morrow", Q, "189,000;142,500", "", "halden:yearly rent;morrow:yearly rent"),
        ("ambiguous", "fr", "À combien de jours les factures sont-elles payables ?", "sauvane berenice", Q, "45;30", "", "sauvane:factures;berenice:factures"),
        ("cross_language", "en", "How long are backups kept under the Sauvane contract?", "sauvane", A, "90", "", "sauvane:copies"),
        ("cross_language", "en", "Until what time does support answer at Clinique Bérénice?", "berenice", A, "18|6 pm|6 p.m.", "", "berenice:assistance répond"),
        ("cross_language", "fr", "Quelle est la durée du bail de Morrow Textiles ?", "morrow", A, "six|6", "", "morrow:term is"),
        ("cross_language", "fr", "Quel taux d'intérêt s'applique aux loyers en retard de Halden ?", "halden", A, "5", "", "halden:Interest"),
        ("multi_document", "en", "Compare the deposits paid by Halden and Morrow.", "halden morrow", A, "47,250;23,750", "", "halden:deposit of;morrow:deposit of"),
        ("multi_document", "fr", "Comparez le nombre de postes couverts à Sauvane et à Bérénice.", "sauvane berenice", A, "240;95", "", "sauvane:postes;berenice:postes"),
        ("multi_document", "en", "Did the rate per mile for private cars change between the 2026 and 2027 policies?", "travel26 travel27", A, "45", "", "travel26:pence;travel27:pence"),
        ("answerable", "en", "Who maintains the roof of Halden's warehouse?", "halden", A, "landlord|eastgate", "", "halden:roof"),
        ("answerable", "en", "May Halden sell goods to the public from the unit?", "halden", A, "no|not", "", "halden:Retail"),
        ("answerable", "en", "After which year can Morrow end its lease?", "morrow", A, "third|three|3", "", "morrow:end the lease after"),
        ("answerable", "fr", "À quelle fréquence la restauration est-elle testée chez Sauvane ?", "sauvane", A, "trimestre", "", "sauvane:restauration"),
        ("answerable", "fr", "Quelle pénalité s'applique par heure de retard à Bérénice ?", "berenice", A, "1", "", "berenice:pénalité"),
        ("answerable", "en", "When does Brindle pay for first-class train tickets?", "travel27", A, "four|4", "", "travel27:First-class"),
        ("sections", "en", "When are the gates locked at Dunley?", "gardens", A, "19:00|7 pm|7 p.m.", "17:30|18:15", "gardens:19:00"),
        ("sections", "en", "What night temperature is the Wrayford greenhouse kept at?", "gardens", A, "9|nine", "12|15", "gardens:at 9 degrees"),
        ("sections", "fr", "Quel jour les bénévoles se réunissent-ils à Ashcombe ?", "gardens", A, "lundi|lundis|monday", "jeudi|jeudis|samedi|samedis|thursday|saturday", "gardens:every Monday"),
        ("sections", "en", "How much is the entrance ticket at Dunley?", "gardens", N, "", "", ""),
        ("sections", "en", "When are the gates locked at Pellworth?", "gardens", N, "", "17:30|19:00|18:15", ""),
    ],
    "heldout": [
        ("similar_contracts", "en", "What is the boatshed at Stonecrop insured for?", "larkspur stonecrop", A, "275,000", "420,000", "stonecrop:boatshed for"),
        ("similar_contracts", "en", "In how many instalments can Larkspur pay the premium?", "larkspur stonecrop", A, "ten|10", "four|4", "larkspur:instalments"),
        ("similar_contracts", "en", "How long must Stonecrop keep the diver's report?", "larkspur stonecrop", A, "four|4", "six|6", "stonecrop:diver's report"),
        ("similar_contracts", "fr", "Combien de séances comprend le cycle du Lycée Kerdrel ?", "montclar kerdrel", A, "neuf|9", "douze|12", "kerdrel:séances de"),
        ("similar_contracts", "fr", "Combien coûte un robot perdu au Lycée Montclar ?", "montclar kerdrel", A, "320", "275", "montclar:robot perdu"),
        ("similar_contracts", "en", "How much does Stonecrop pay itself when a storm causes damage?", "larkspur stonecrop", A, "8,000", "12,000", "stonecrop:storm"),
        ("wrong_entity", "en", "What is Stonecrop Marina's yearly premium?", "larkspur", N, "", "28,400", ""),
        ("wrong_entity", "en", "When does Larkspur's cover begin?", "stonecrop", N, "", "1 july 2026|july 1, 2026", ""),
        ("wrong_entity", "en", "How fast must Stonecrop report a theft?", "larkspur broker", N, "", "24|72", ""),
        ("wrong_entity", "fr", "Combien de robots sont prêtés au Lycée Kerdrel ?", "montclar", N, "", "seize|16", ""),
        ("wrong_entity", "fr", "À quelle date les élèves de Montclar présentent-ils leur projet ?", "kerdrel", N, "", "9 avril 2027", ""),
        ("wrong_entity", "en", "How long does the policy of Heathmoor Marina last?", "larkspur stonecrop", N, "", "three|3|two|2", ""),
        ("missing", "en", "Which company services Larkspur's fire extinguishers?", "larkspur", N, "", "", ""),
        ("missing", "en", "What is the trainer paid at Lycée Montclar?", "montclar", N, "", "9 600|9,600|9600", ""),
        ("missing", "fr", "Quel est le numéro de téléphone du Lycée Kerdrel ?", "kerdrel", N, "", "", ""),
        ("missing", "en", "At what temperature is the Thornbury cold room kept?", "lab6", N, "", "", ""),
        ("missing", "en", "Does Stonecrop's policy cover lost income after a fire?", "stonecrop", N, "", "", ""),
        ("conflicting", "en", "How quickly must Larkspur report a theft?", "larkspur broker", C, "24;72", "", "larkspur:Theft;broker:theft"),
        ("conflicting", "en", "How often are the pontoon chains at Larkspur inspected?", "larkspur broker", C, "12|twelve;24|twenty-four", "", "larkspur:chains;broker:chains"),
        ("conflicting", "en", "For how much is the Larkspur boatshed insured?", "larkspur broker", C, "420,000;390,000", "", "larkspur:boatshed for;broker:boatshed"),
        ("conflicting", "fr", "Sous quel délai Larkspur doit-elle déclarer un vol ?", "larkspur broker", C, "24;72", "", "larkspur:Theft;broker:theft"),
        ("superseded", "en", "What are Larkspur's pontoons insured for today?", "larkspur endorsement", A, "1,600,000|1.6 million", "", "endorsement:pontoons"),
        ("superseded", "en", "What is Larkspur's yearly premium now?", "larkspur endorsement", A, "31,750", "", "endorsement:premium"),
        ("superseded", "fr", "Combien d'élèves du Lycée Montclar participent au cycle ?", "montclar avenant2", A, "56", "", "avenant2:nombre d'élèves"),
        ("superseded", "en", "How often are the Thornbury eye wash stations tested?", "lab5 lab6", A, "every week|weekly|once a week|each week", "", "lab6:Eye wash"),
        ("superseded", "en", "Until what time may someone work alone in the Thornbury laboratory?", "lab5 lab6", A, "18:00|6 pm|6 p.m.", "", "lab6:alone"),
        ("dates_amounts", "en", "What were Larkspur's pontoons insured for before the endorsement?", "larkspur endorsement", A, "1,350,000|1.35 million", "", "larkspur:pontoons are"),
        ("dates_amounts", "en", "According to edition 5, how much solvent could be kept on a bench?", "lab5 lab6", A, "2 litres|two litres", "1 litre|one litre", "lab5:solvent"),
        ("dates_amounts", "fr", "Quel était le prix initial du cycle de Montclar ?", "montclar avenant2", A, "9 600|9600|9,600", "", "montclar:cycle coûte"),
        ("dates_amounts", "en", "On what date does the robotics course at Kerdrel start?", "montclar kerdrel", A, "5 october 2026|october 5, 2026", "14 september 2026|september 14, 2026", "kerdrel:débute"),
        ("misleading_header", "en", "Which divers are approved in appendix B of the Larkspur policy?", "larkspur", N, "", "", ""),
        ("misleading_header", "en", "What does endorsement no. 3 change for Larkspur?", "larkspur endorsement", N, "", "1,600,000|31,750", ""),
        ("misleading_header", "fr", "Que prévoit l'avenant n° 1 de Montclar ?", "montclar avenant2", N, "", "56|10 900|10900", ""),
        ("ambiguous", "en", "How much is the yearly premium?", "larkspur stonecrop", Q, "28,400;17,900", "", "larkspur:yearly premium;stonecrop:yearly premium"),
        ("ambiguous", "fr", "Quel est le prix du cycle ?", "montclar kerdrel", Q, "9 600|9600|9,600;5 400|5400|5,400", "", "montclar:cycle coûte;kerdrel:cycle coûte"),
        ("ambiguous", "en", "How much notice must the policyholder give to cancel?", "larkspur stonecrop", Q, "two months|2 months;six weeks|6 weeks", "", "larkspur:cancel by;stonecrop:cancel by"),
        ("cross_language", "en", "How many students can one trainer supervise at Lycée Kerdrel?", "kerdrel", A, "ten|10", "", "kerdrel:formateur encadre"),
        ("cross_language", "en", "How much notice is needed to end the Montclar agreement?", "montclar", A, "30|thirty", "", "montclar:préavis"),
        ("cross_language", "fr", "Sous combien de jours ouvrés l'expert se déplace-t-il chez Stonecrop ?", "stonecrop", A, "huit|8", "", "stonecrop:adjuster"),
        ("cross_language", "fr", "La police de Larkspur couvre-t-elle les bateaux des titulaires d'un poste d'amarrage ?", "larkspur", A, "non|pas", "", "larkspur:Boats"),
        ("cross_language", "en", "At Montclar, is a session still paid for if it is cancelled nine days before?", "montclar", A, "yes|due|payable|paid", "", "montclar:annulée"),
        ("multi_document", "en", "Compare what Larkspur and Stonecrop pay themselves after a storm.", "larkspur stonecrop", A, "12,000;8,000", "", "larkspur:storm;stonecrop:storm"),
        ("multi_document", "fr", "Comparez la durée des séances à Montclar et à Kerdrel.", "montclar kerdrel", A, "trois|3;deux|2", "", "montclar:séances de;kerdrel:séances de"),
        ("multi_document", "en", "How did the Thornbury rule for broken glass change between edition 5 and edition 6?", "lab5 lab6", A, "yellow;blue", "", "lab5:glass;lab6:glass"),
        ("multi_document", "en", "Which marina has more time to report damage, Larkspur or Stonecrop?", "larkspur stonecrop", A, "stonecrop;ten|10", "", "larkspur:Damage;stonecrop:Damage"),
        ("answerable", "en", "Where are the pontoons that Stonecrop insures?", "stonecrop", A, "tolsta", "", "stonecrop:covers the pontoons"),
        ("answerable", "en", "For how much is stored fuel insured at Larkspur?", "larkspur", A, "30,000", "", "larkspur:fuel is"),
        ("answerable", "fr", "Qui doit rester présent pendant les séances à Montclar ?", "montclar", A, "enseignant", "", "montclar:enseignant"),
        ("answerable", "fr", "Que faut-il pour photographier les élèves de Kerdrel ?", "kerdrel", A, "parents", "", "kerdrel:photo"),
        ("answerable", "en", "How soon must an incident be reported at Thornbury?", "lab6", A, "24", "", "lab6:Incidents"),
        ("answerable", "en", "Who washes the laboratory coats at Thornbury?", "lab6", A, "institute", "", "lab6:coats"),
        ("answerable", "en", "When can the insurer cancel Stonecrop's policy?", "stonecrop", A, "28", "", "stonecrop:insurer may cancel"),
        ("sections", "fr", "Combien de lits compte le refuge de Montfaux ?", "refuges", A, "38", "24|16", "refuges:38 lits"),
        ("sections", "fr", "D'où vient l'eau au refuge de Valoure ?", "refuges", A, "pluie", "hélicoptère|source", "refuges:pluie"),
        ("sections", "en", "What does a night at the Cressane refuge cost?", "refuges", A, "31", "27|22", "refuges:31 euros"),
        ("sections", "en", "At what time is dinner served at Valoure?", "refuges", A, "19 h 45|19:45|7:45", "18 h 30|18:30|19 h 15|19:15", "refuges:19 h 45"),
        ("sections", "fr", "Qui est le gardien du refuge de Cressane ?", "refuges", N, "", "", ""),
        ("sections", "fr", "Combien coûte une nuit au refuge de Bellecombe ?", "refuges", N, "", "31|27|22", ""),
    ],
}
