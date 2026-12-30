"""Words that mean the same in contracts, handbooks, reports and specifications, in English and French.

Used only when DocuMind quotes sentences without a model. Each line is one idea. It is a general
vocabulary, not a list of the demo's questions: add a word only if it means this in any document.
"""
from app.services.scope import fold

# Expressions whose parts mean something else on their own. Applied to accent-free lower-case text.
PHRASES = {
    "chiffre d'affaires": "revenue", "depot de garantie": "deposit", "security deposit": "deposit",
    "mettre fin": "terminate", "met fin": "terminate", "prendre fin": "terminate", "takes effect": "effective",
    "take effect": "effective", "come into force": "effective", "entre-t-il en vigueur": "effective",
    "entre en vigueur": "effective", "entrer en vigueur": "effective", "in advance": "inadvance", "a l'avance": "inadvance",
    "less than": "below", "fewer than": "below", "moins de": "below", "more than": "above", "plus de": "above",
    "free of charge": "free", "no charge": "free", "no extra charge": "free", "without a fee": "free",
    "at no cost": "free", "sans frais": "free", "for free": "free", "bring in": "revenue", "brought in": "revenue",
    "money back": "refund", "hand back": "return", "get back": "return", "next year": "forecast",
    "upcoming fiscal year": "forecast", "annee prochaine": "forecast", "chief executive": "ceo",
    "prior year": "lastyear", "last year": "lastyear", "previous year": "lastyear", "annee derniere": "lastyear",
    "year-over-year": "lastyear", "a compter du": "start", "starting on": "start", "first quarter": "q1",
    "second quarter": "q2", "third quarter": "q3", "fourth quarter": "q4", "premier trimestre": "q1",
    "deuxieme trimestre": "q2", "troisieme trimestre": "q3", "quatrieme trimestre": "q4", "annee precedente": "lastyear", "opening hours": "openinghours",
    "heures d'ouverture": "openinghours", "horaires d'ouverture": "openinghours", "set up": "setup",
    "a month": "monthly", "per month": "monthly", "par mois": "monthly", "a year": "annually", "per year": "annually",
    "par an": "annually", "a day": "daily", "per day": "daily", "par jour": "daily", "a week": "weekly",
    "per week": "weekly", "par semaine": "weekly", "sign up": "register", "show up": "arrive", "turn up": "arrive",
    "goes down": "fail", "go down": "fail", "piece d'identite": "identification",
    "break down": "breakdown",
}

_GROUPS = """
warranty guarantee garantie garantir garantit
end terminate termination cancel cancellation ending stop stopping quit expire expiry expiration arreter leave leaving resilier resiliation annuler annulation rompre rupture quitter partir
notice preavis inadvance notify notification prevenir
price cost fee charge tariff rate cout couter coute tarif prix frais montant
pay payment payable paid payer paiement regler payable verser verse
invoice bill billing facture facturation
late overdue unpaid retard
interest interet interets
refund refunded reimburse reimbursement remboursement rembourser rembourse
return returned restituer restitue restitution rendre
deposit acompte arrhes caution
revenue sales turnover ventes recettes
profit profits profitable profitability earnings income margin margins benefice resultat rentable rentabilite
margin margins marge
gross brut brute
growth grow grew increase increased croissance croitre augmentation
debt dette dettes endettement
cash tresorerie liquidites
forecast guidance outlook projection project projects expect expected prevision previsions prevoir perspectives
quarter quarterly trimestre trimestriel q1 q2 q3 q4
subscription subscribe abonnement membership adhesion
membership member members adhesion adherent cotisation adherer
support helpdesk assistance
answer reply respond response repondre reponse
quickly fast soon quick rapidement vite delay delai
install installation setup prepare ready preparation installer preparer pret
delivery deliver shipping shipped livraison livrer expedition
visit visite
repair fix reparation reparer
part parts component spare piece pieces composant rechange
labor labour
damage damaged broken breakage break casse casser abimer abime degat dommage endommager
modification alteration modifier
cover covered coverage include included includes inclure inclus inclut comprend comprennent compris comprise comprises couvrir couvert couvre
liable liability responsible responsabilite responsable
cap capped maximum limit limitation highest plafond limite maximal
compensation compensate credit credits
compensation damages indemnite indemnify indemnification indemnisation
insure insured insurance covered assurance assurer assure
theft stolen steal vol vole
availability uptime disponibilite available
outage downtime failure fail fails failed panne defaillance echec
restore recovery recover recuperation retablir
backup backups sauvegarde sauvegardes
store stored storage located location hosted replicate replicated stocker stocke heberge replique repliquees
copy copies replica replicas replication copie copies
encrypt encrypted encryption chiffrement chiffre crypte
security secure securite
certification certified certificate certificat certifie
maintenance entretien
law legal governed jurisdiction loi droit
dispute disputes arbitration litige litiges arbitrage
confidential confidentiality confidentialite
party parties between entre
sign signed signature signer
begin start commence commencer effective debut debuter
duration term period last lasts run runs valid validity duree durer dure valable validite
lease tenancy bail
rent rental loyer
tenant lessee locataire
landlord lessor owner bailleur bailleresse proprietaire
furnished meuble
animal animals pet pets dog dogs cat cats animaux chien chat
employee employees staff worker salarie employe personnel
salary wage wages pay salaire remuneration
vacation holiday holidays leave conge conges vacances
sick ill illness sickness malade maladie
break pause
shift shifts equipe
manager supervisor
discount reduction reduced half remise rabais
guest guests visitor visitors invite invites visiteur visiteurs
meeting reunion
electricity power electric electrical electricite courant
elect elected election vote chosen elire
surgery operation operations surgical chirurgie
eligible eligibility join admission qualify older younger age aged admissible eligibilite
renew renewal renews renewed extend extension renouveler renouvellement renouvelle reconduction prolonger
contact reach call phone telephone ring email joindre appeler
address located location adresse
inspect inspection check checks checked control controls controle controler verifier verifie visite
clean cleaning cleaned wash washed rinse nettoyer nettoie nettoyage rincer rince laver
replace replacement replaced exchange remplacer remplacement
repairs repaired breakdown panne defect fault defaut
intervene intervention intervenir intervient respond response
door doors gate porte portes
key keys cle cles clef
team crew staff equipe
train training course formation former
approve approval approved consent permission authorize authorization accord autorisation
transfer assign sublet sublease ceder cession sous-louer
penalty penalties fine fines sanction penalite penalites amende
tax taxes vat tva taxe impot
bonus premium prime
overtime extra supplementary supplementaire supplementaires
remote home teletravail domicile
uniform dress clothing clothes wear tenue vetement vetements porter
smoke smoking fumer tabac
parking park stationnement garer
noise quiet silence bruit
rain weather storm pluie meteo
postpone reschedule rebook reporter
register registration enrol enrollment sign-up inscription inscrire
deadline due echeance limite
goal objective target aim objectif but
result results outcome performance resultats
speed latency throughput vitesse debit
error errors bug bugs erreur erreurs
user users account accounts utilisateur utilisateurs compte
password credentials mot-de-passe
data-loss durability durable
country countries pays
city town ville
school ecole
child children kid kids enfant enfants
lunch dinner breakfast dejeuner diner
water eau
heating chauffage
internet wifi
table tables chair chairs chaise chaises
bring provide provides provided supply supplies fournir fournit
deliverable deliver offer offers
photo photos photograph picture pictures image images photographie
eat eating food foods meal meals manger nourriture repas aliment
book books livre livres ouvrage
film films movie movies video
borrow loan lend emprunter pret preter
lose lost perdre perdu perds perdue
arrive arrival arriver arrivee
attend attendance absent absence assister
expense expenses spending depense depenses
travel trip journey voyage trajet ticket tickets billet billets
receipt receipts justificatif recu
money funds cash argent fonds
bank banque
cost costs expensive cheap charge reduce cher
improve improvement expand expanded expansion better ameliorer amelioration
cause caused drive driven drove reason reasons raison cause
void invalid invalidate null annule nul
lookup search query recherche requete
write writes written ecriture
read reads reading lecture
task tasks role duty duties work job fonction mission taches
greet greets welcome accueillir accueil
allow allows allowed permit permits permitted can authorised autorise autorises permis
fast speed quick bandwidth megabits throughput vitesse rapide
connect connects connected connection activation connexion raccordement
helpline hotline support helpdesk assistance
print prints printing printout impression impressions imprimer
adult adults adulte adultes
minor minors under-age mineur mineurs
identification identity id identite
fee fees free gratuit gratuite
breach violation infringement infringe violate manquement
patent copyright trademark brevet
audit audited auditor auditors
tool tools outil outils
badge card pass carte
locker storage casier
entrance entry access admission acces entree
weekday weekdays weekend weekends week-end
night overnight evening nuit soir
morning matin
insurance insure cover policy assurance
accident injury injured blessure accident
medical medicine doctor doctors medecin medical
fire emergency emergencies urgence urgences incendie
garden outdoor outside jardin exterieur
floor storey level etage
location region zone area lieu
version release edition
topology architecture structure design
scale scalable scalability
consistent consistency coherence
transaction transactions
followers replica replicas
disk storage persistence disque
room rooms salle salles
desk desks bureau bureaux
computer laptop laptops ordinateur
belongings goods possessions affaires biens
move moving demenagement demenager
box boxes carton cartons
mover movers demenageur
boat boats bateau bateaux
trip trips outing sortie sorties
wind vent
lifejacket gilet
mandatory required compulsory obligatoire
forbidden prohibited interdit interdite
allowed permitted accepted welcome autorise accepte
student students etudiant etudiants
annual yearly annually annuel annuelle
monthly mensuel mensuelle
split partition partitioned partitioning divide divided diviser reparti
delete deleted deletion deletions remove removed supprimer suppression
investment invest investir investissement
priority priorities priorite priorites
security safety securite
report signal signaler signalee
customer client clients
provider supplier vendor fournisseur prestataire
equipment device machine instrument apparatus materiel equipement appareil
drink drinks boisson boissons
meal menu repas
waiter waiters serveur serveurs
burn burns brulure
openinghours open closes close closed ferme ouvre ouvert
free gratuit gratuite gratuitement included inclus
size area surface superficie taille dimension
published publication issued dated date publie publiee
below under inferieur
above over exceed exceeds depasse superieur
"""

CONCEPTS: dict[str, frozenset[int]] = {}
for _number, _line in enumerate(filter(None, _GROUPS.splitlines())):
    for _word in _line.split():
        CONCEPTS[_word] = CONCEPTS.get(_word, frozenset()) | {_number}
MEMBERS: dict[int, frozenset[str]] = {}
for _word, _numbers in CONCEPTS.items():
    for _number in _numbers:
        MEMBERS[_number] = MEMBERS.get(_number, frozenset()) | {_word}

# Words that ask, point or link, and say nothing about the subject.
FILLER = frozenset(fold("""
a an the and or but if so than then also too as at by for from in into of off on onto out over per to under until up with
within without about across after against along among around because before between during through toward while
is are was were be been being am do does did done doing have has had having can could may might must shall should will would
i me my mine we us our ours you your yours he him his she her hers it its they them their theirs one ones
this that these those here there other another each every either any some all both same such
what which who whom whose when where why how much many long far often big large small tall high size kind type sort
yes no not only just very more most less least still already now currently today please thanks hello hi
tell give show say says said ask know find explain describe mention mentioned mentions state stated list detail details
happen happens happened get gets got go goes come comes make makes made take takes keep keeps kept let put bring brings
use used uses using want wants need needs needed work works apply applies applied fall falls receive receives
concern concerns regard regarding according concerning compare compared comparison difference differences versus vs
document documents file files text page pages agreement agreements contract contracts report handbook policy
company business firm organisation organization people person someone anyone everybody everyone employer myself yourself ourselves two both anything something nothing everything new old year years cas chose
send sends sent handle handles handled deal dealt treat treated manage managed respect respecter envoyer envoie traiter traite appliquer applique appliquent
quick quickly fast soon early brief thing things way ways example guide manual brochure leaflet booklet exactly number amount amounts figure figures value total time
le la les un une des du de d l au aux en et ou mais donc si ce cet cette ces ca cela son sa ses leur leurs mon ma mes notre nos
votre vos je j tu il elle on nous vous ils elles lui y se s me te m t ne n pas plus moins tres aussi deja encore
est sont etait etaient etre ete a ont avait avoir ai as avons avez fait faire faut falloir peut peuvent peux pouvoir doit doivent
devoir va vont aller qui que qu quoi quel quelle quels quelles quand comment combien pourquoi ou dont
dans sur sous pour par avec sans chez vers entre avant apres pendant depuis jusque jusqu selon partir
dire dis dit donne donner montre montrer explique expliquer indique indiquer parle parler existe temps
document documents fichier fichiers texte contrat contrats accord entreprise societe personne gens
""").split())

# Words that name a kind of thing. They weigh half: a document rarely calls its rule "a rule".
GENERIC = frozenset("""function algorithm method technique process system rule standard deliver offer included include covered cover compris option terms condition conditions clause provision provisions data information rate delai level type management period version model brand name
first last next responsible responsable premier premiere dernier derniere
fonction algorithme methode technique processus systeme regle choix clause modalites donnees norme taux niveau gestion periode modele marque nom""".split())

# Common verbs. When someone rewords a question, the word the document lacks is mostly a verb ("What voids the
# warranty?"). When they ask about something else, it is a noun. So an unknown verb counts for little.
VERBS = frozenset(fold("""
accept achieve act add adjust affect afford agree aim allow announce appear approach arrange arrive assign attach attend
avoid base become begin believe belong book borrow break build buy calculate cause change charge check choose claim collect
combine communicate complete conduct connect consider consist contain contribute control convert cost count create criticise
cut decide decrease define depend design detect determine develop differ disclose discuss drive drop earn enable encourage end
ensure enter establish estimate evaluate exceed exclude exist expect explain express extend face feature feel fill finance
finish fit focus follow force form gain gather grant grow guarantee guide handle help hire hold host identify impact implement
improve increase inform intend introduce involve issue join justify know last lead leave limit link locate look lose lower
maintain manage mark measure meet miss modify monitor motivate move notice obtain occur offer operate order organise organize
own participate pass perform permit place plan post prepare present prevent proceed process produce promise protect prove
provide publish purchase put raise reach realise realize receive recommend record reduce refer reflect reject relate release
rely remain remove replace represent request require reserve resolve respond result retain reveal rise run save schedule
secure seek select sell separate serve set settle share show shut solve specify spend split stand start stay stop submit
succeed suffer supply suppose switch talk target think trigger try turn understand update upgrade vary verify view visit void
wait warn watch wear wish withdraw won write
abandonner accepter acceder acheter afficher aider ajouter appliquer apporter apprendre arriver assurer atteindre attendre
augmenter autoriser baisser changer choisir commencer comprendre compter concerner conclure conserver considerer consulter
contenir continuer creer decider declarer decrire definir demander depasser depenser deposer devenir diminuer disposer durer
effectuer emprunter envoyer etablir eviter exiger exister finir fixer fonctionner fournir gagner garder gerer imposer
informer inscrire interdire intervenir laisser limiter manquer modifier obtenir offrir ouvrir passer perdre permettre porter
poser posseder prendre preparer presenter prevoir produire proposer proteger realiser recevoir reduire refuser remettre
remplacer rendre reserver respecter rester retirer reussir servir signer sortir souhaiter suivre tenir terminer tomber traiter
transmettre trouver utiliser valider vendre venir verifier vouloir
""").split())
IRREGULAR = dict(pair.split(":") for pair in """
became:become began:begin begun:begin bought:buy broke:break broken:break built:build came:come chose:choose chosen:choose
cost:cost drove:drive driven:drive fell:fall fallen:fall felt:feel gave:give given:give grew:grow grown:grow held:hold hit:hit
kept:keep knew:know known:know led:lead left:leave lent:lend lost:lose made:make meant:mean met:meet ran:run rose:rise
risen:rise said:say saw:see seen:see sent:send set:set sold:sell sought:seek spent:spend stood:stand taken:take thought:think
told:tell took:take understood:understand went:go withdrew:withdraw withdrawn:withdraw wore:wear worn:wear written:write
wrote:write""".split())

MONTHS = frozenset("january february march april may june july august september october november december janvier fevrier mars "
                   "avril mai juin juillet aout septembre octobre novembre decembre".split())
NUMBER_WORDS = ("one two three four five six seven eight nine ten eleven twelve fifteen twenty thirty forty fifty sixty ninety "
                "hundred un une deux trois quatre cinq sept huit neuf dix onze douze quinze vingt trente quarante cinquante").split()
