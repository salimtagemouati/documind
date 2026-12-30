"""Documents and questions of documind-answers-v5: does the order of two documents change the answer?

Fictional; AI-drafted, unreviewed. Written after the check for overlooked contradictions was added and
before the pipeline saw any of it. Half of the questions have figures in both documents that do **not**
contradict each other.
"""
RENTAL = [
    ["EQUIPMENT RENTAL CONTRACT", "Gantry & Sons (the Owner) rents one tower crane to Mirefield Builders (the Hirer) for the Wexcombe site.", "The rental starts on 9 February 2026 and lasts 34 weeks."],
    ["Charges", "The weekly charge is £2,180. A lost key costs £45.", "Safety", "The crane stops when the wind reaches 38 miles an hour. The crane may lift at most 6 tonnes."],
    ["Care", "The Owner greases the crane every 15 days. The Hirer keeps the site fence at least 2 metres high.", "The operator needs a licence and 5 years of experience."],
]
SITE_LOG = [
    ["SITE LOG", "Wexcombe site of Mirefield Builders, week of 6 April 2026.", "The notice on the crane says that work stops when the wind reaches 44 miles an hour. The plate on the crane shows a maximum lift of 5 tonnes."],
    ["Visitors and stock", "Seven visitors signed the book. The log shows that the crane was greased every 21 days. A lost helmet costs £18.", "The site office opens at 7:15. Two apprentices began on Tuesday."],
]
COLONIE = [
    ["RÈGLEMENT DE LA COLONIE DU LAC D'AUBRAC", "La colonie accueille 64 enfants de 8 à 12 ans, du 6 au 24 juillet 2026.", "Le séjour coûte 740 euros. Une réduction de 60 euros est accordée au deuxième enfant."],
    ["Vie quotidienne", "Les enfants se couchent à 21 h 30. La baignade dure 45 minutes et se fait par groupes de dix.", "Les parents peuvent téléphoner le mercredi."],
]
COURRIER = [
    ["Lettre aux familles", "Chers parents de la colonie du lac d'Aubrac, voici les dernières informations.", "Le séjour coûte 790 euros, à régler avant le 1er juin. Le car part à 8 h 20 de la place du marché."],
    ["Informations pratiques", "Les enfants se couchent à 22 h. Le sac ne doit pas peser plus de 12 kilos.", "Un médecin passe tous les trois jours."],
]
DOCUMENTS = {"dev": {}, "heldout": {
    "rental": ("rental.pdf", "en", RENTAL, 0, "Gantry & Sons"),
    "log": ("log week 15.pdf", "en", SITE_LOG, 0, "Wexcombe"),
    "colonie": ("reglement.pdf", "fr", COLONIE, 0, "Lac d'Aubrac"),
    "courrier": ("courrier.pdf", "fr", COURRIER, 0, "Lac d'Aubrac"),
}}
A, N, C = "answered", "insufficient_evidence", "conflict"
W, L = "rental log", "colonie courrier"
CASES = {"dev": [], "heldout": [
    ("conflicting", "en", "At what wind speed does the crane at Wexcombe stop?", W, C, "38;44", "", "rental:wind;log:wind"),
    ("conflicting", "en", "How much may the Wexcombe crane lift?", W, C, "6;5", "", "rental:lift at most;log:maximum lift"),
    ("conflicting", "en", "How often is the crane at Wexcombe greased?", W, C, "15;21", "", "rental:greases;log:greased"),
    ("conflicting", "fr", "Combien coûte le séjour à la colonie du lac d'Aubrac ?", L, C, "740;790", "", "colonie:séjour coûte;courrier:séjour coûte"),
    ("conflicting", "fr", "À quelle heure les enfants se couchent-ils à la colonie d'Aubrac ?", L, C, "21 h 30|21h30;22 h|22h", "", "colonie:se couchent;courrier:se couchent"),
    ("no_conflict", "en", "What does a lost crane key cost at Wexcombe?", W, A, "45", "18", "rental:lost key"),
    ("no_conflict", "en", "How many weeks does the crane rental at Wexcombe last?", W, A, "34", "", "rental:34 weeks"),
    ("no_conflict", "en", "At what time does the site office at Wexcombe open?", W, A, "7:15|7.15", "", "log:office opens"),
    ("no_conflict", "en", "How high must the fence at Wexcombe be?", W, A, "2 m|2 metres|two metres", "", "rental:fence"),
    ("no_conflict", "fr", "Combien de temps dure la baignade à la colonie d'Aubrac ?", L, A, "45", "", "colonie:baignade"),
    ("no_conflict", "fr", "Quel poids le sac peut-il peser pour la colonie d'Aubrac ?", L, A, "12", "", "courrier:peser"),
    ("no_conflict", "fr", "Quelle réduction reçoit le deuxième enfant à la colonie d'Aubrac ?", L, A, "60", "", "colonie:réduction"),
    ("missing", "en", "What does the crane at Wexcombe weigh?", W, N, "", "6 tonnes|5 tonnes", ""),
    ("missing", "fr", "Combien d'animateurs travaillent à la colonie d'Aubrac ?", L, N, "", "64", ""),
]}
