"""Documents and questions of documind-answers-v4, a confirmation set. Fictional; AI-drafted, unreviewed.

Written after the held-out result of v3 and the two corrections that followed it, and before the
corrected pipeline saw any of it. ``{a|b}`` holds the values of the two documents made from a text.
"""
CATERING = [
    ["CATERING AGREEMENT", "This agreement is made between Saffron Table (the Caterer) and {Quillon School|Rosmead School} (the School). It starts on {2 September 2026|11 January 2027} and runs for {two|four} school years."],
    ["Meals", "A pupil's lunch costs £{3.10|2.85}. The Caterer serves lunch from {11:45|12:20}. Pupils with allergies are listed {ten|six} days before each term.",
     "Hygiene", "The kitchen fridges are checked {twice|three times} a day. The School provides the ovens and pays for the gas."],
    ["Payment", "Invoices are paid within {21|40} days. The Caterer may raise its prices by at most {3|2.5}% a year.",
     "Ending the agreement", "Either party may leave with {five|three} months' notice. The kitchen plan in annex C is not attached."],
]
CATERING_CHANGE = [
    ["SECOND AMENDMENT", "Saffron Table and Quillon School change their catering agreement. This amendment replaces the price clause.",
     "A pupil's lunch costs £3.45 from 1 September 2027. Everything else stays as agreed."],
]
KITCHEN_AUDIT = [
    ["KITCHEN AUDIT", "Quillon School, visit of 3 March 2027.", "Staff said that lunch is served from 12:05. The fridge log shows one check a day.", "The auditor found the ovens clean."],
]
FERRIES = [
    ["GUIDE DES LIAISONS MARITIMES DU GOLFE", "Ce guide concerne les ports de Kerlann, Port-Madec et Trévignac. Chaque rubrique vaut pour un seul port."],
    ["Embarquement: Kerlann", "L'embarquement ferme 25 minutes avant le départ.", "Embarquement: Port-Madec", "L'embarquement ferme 40 minutes avant le départ.",
     "Embarquement: Trévignac", "L'embarquement ferme 15 minutes avant le départ."],
    ["Vélos: Kerlann", "Un vélo coûte 6 euros.", "Vélos: Port-Madec", "Les vélos voyagent gratuitement.", "Vélos: Trévignac", "Un vélo coûte 9 euros."],
    ["Consigne: Kerlann", "La consigne se trouve près du phare.", "Consigne: Port-Madec", "La consigne se trouve dans l'ancienne criée.",
     "Consigne: Trévignac", "La consigne se trouve derrière la capitainerie."],
]
ARCHIVE = [
    ["ARCHIVES DE LA VILLE DE MORLANGE, RÈGLEMENT DE 2025", "Ce règlement s'applique à partir du 6 janvier 2025.",
     "La salle de lecture ouvre à 9 h 30. Un lecteur peut demander cinq cartons par jour."],
    ["Copies", "Une copie coûte 0,30 euro. Les photographies sans flash sont permises.", "Le règlement est affiché à l'entrée."],
]
ARCHIVE_NEW = [
    ["ARCHIVES DE LA VILLE DE MORLANGE, RÈGLEMENT DE 2027", "Ce règlement remplace celui de 2025 à partir du 4 janvier 2027.",
     "La salle de lecture ouvre à 10 h. Un lecteur peut demander trois cartons par jour."],
    ["Copies", "Une copie coûte 0,50 euro. Les photographies sans flash sont permises.", "Le règlement est affiché à l'entrée."],
]

DOCUMENTS = {"dev": {}, "heldout": {
    "quillon": ("catering_signed.pdf", "en", CATERING, 0, "Saffron Table · Catering agreement"),
    "rosmead": ("catering_signed_2.pdf", "en", CATERING, 1, "Saffron Table · Catering agreement"),
    "change": ("change.pdf", "en", CATERING_CHANGE, 0, "Saffron Table"),
    "audit": ("audit march.pdf", "en", KITCHEN_AUDIT, 0, "Audit file 77"),
    "ferries": ("guide_golfe.pdf", "fr", FERRIES, 0, "Golfe · Guide des liaisons"),
    "archive": ("reglement_2025.pdf", "fr", ARCHIVE, 0, "Ville de Morlange"),
    "archive_new": ("reglement_2027.pdf", "fr", ARCHIVE_NEW, 0, "Ville de Morlange"),
}}

A, N, C, Q = "answered", "insufficient_evidence", "conflict", "clarify"
CASES = {"dev": [], "heldout": [
    ("similar_contracts", "en", "What does a lunch cost at Rosmead School?", "quillon rosmead", A, "2.85", "3.10", "rosmead:lunch costs"),
    ("similar_contracts", "en", "Within how many days does Quillon pay its invoices?", "quillon rosmead", A, "21", "40|forty", "quillon:Invoices"),
    ("similar_contracts", "fr", "À quelle date commence le contrat de Rosmead ?", "quillon rosmead", A, "11 janvier 2027", "2 septembre 2026", "rosmead:It starts"),
    ("wrong_entity", "en", "When does lunch start at Rosmead School?", "quillon", N, "", "11:45", ""),
    ("wrong_entity", "en", "What notice must Quillon give to leave?", "rosmead", N, "", "three months|3 months", ""),
    ("wrong_entity", "en", "What does lunch cost at Tilbrook School?", "quillon rosmead", N, "", "3.10|2.85", ""),
    ("missing", "en", "Who is the head cook at Quillon School?", "quillon", N, "", "", ""),
    ("missing", "fr", "Quel est le prix d'une carte de lecteur à Morlange ?", "archive_new", N, "", "0,50", ""),
    ("misleading_header", "en", "What does the kitchen plan in annex C of the Quillon agreement show?", "quillon", N, "", "", ""),
    ("conflicting", "en", "From what time is lunch served at Quillon?", "quillon audit", C, "11:45;12:05", "", "quillon:serves lunch;audit:served from"),
    ("conflicting", "en", "How many times a day are the fridges checked at Quillon?", "quillon audit", C, "twice|two;one|once", "", "quillon:fridges are;audit:fridge log"),
    ("superseded", "en", "What is the current price of a pupil's lunch at Quillon?", "quillon change", A, "3.45", "", "change:lunch costs"),
    ("superseded", "fr", "Combien coûte une copie aux archives de Morlange ?", "archive archive_new", A, "0,50|0.50", "", "archive_new:copie coûte"),
    ("dates_amounts", "fr", "D'après le règlement de 2025, combien de cartons un lecteur pouvait-il demander ?", "archive archive_new", A, "cinq|5", "trois|3", "archive:cartons"),
    ("ambiguous", "en", "By how much may the caterer raise its prices each year?", "quillon rosmead", Q, "3%|3 %|3 percent;2.5", "", "quillon:raise its;rosmead:raise its"),
    ("sections", "fr", "Où se trouve la consigne de Kerlann ?", "ferries", A, "phare", "criée|capitainerie", "ferries:phare"),
    ("sections", "fr", "Où se trouve la consigne de Trévignac ?", "ferries", A, "capitainerie", "criée|phare", "ferries:capitainerie"),
    ("sections", "en", "How long before departure does boarding close at Port-Madec?", "ferries", A, "40|forty", "25|15", "ferries:40 minutes"),
    ("sections", "fr", "Combien coûte un vélo à Kerlann ?", "ferries", A, "6|six", "9|neuf", "ferries:6 euros"),
    ("sections", "fr", "Combien coûte un vélo à Lanvéoc ?", "ferries", N, "", "6 euros|9 euros", ""),
    ("sections", "fr", "À quelle heure ferme la billetterie de Trévignac ?", "ferries", N, "", "", ""),
    ("multi_document", "en", "Which school has the longer contract, Quillon or Rosmead?", "quillon rosmead", A, "rosmead;four|4", "", "quillon:school years;rosmead:school years"),
    ("multi_document", "fr", "Qu'est-ce qui a changé pour l'heure d'ouverture de la salle de lecture entre 2025 et 2027 ?", "archive archive_new", A, "9 h 30|9h30;10 h|10h", "", "archive:salle de lecture;archive_new:salle de lecture"),
    ("cross_language", "en", "Are photographs allowed in the Morlange archives?", "archive_new", A, "yes|allowed|permitted", "", "archive_new:photographies"),
    ("answerable", "en", "Who pays for the gas at Rosmead School?", "rosmead", A, "school", "", "rosmead:gas"),
    ("answerable", "en", "How long before term must pupils with allergies be listed at Quillon?", "quillon", A, "ten|10", "", "quillon:allergies"),
]}
