"""Answer by quoting, without a model.

The public demo has no language model, so it cannot write an answer or judge one. It looks for a
sentence that covers what was asked, and says nothing when no sentence does. A sentence is quoted
only if all of this holds:

- the names in the question occur in the document, and the sentence is not about another one;
- it covers enough of the question's meaningful words, where a word the documents never use counts
  against every sentence;
- it holds the kind of thing asked for: an amount, a date, a duration, a number of something;
- it is a sentence or a filled-in line, not a title, a running header or a page number.

Words are compared by form, by shared meaning (`excerpt_words`, `word_vectors`) and, for typing errors,
by letters. How much each sign counts is fitted on practice questions (`eval/demo/fit.py`) and stored as
plain numbers in `excerpt_weights.json`. The same question about the same files always gets the same quote.
"""
import json
import math
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.services import scope as scoping
from app.services.excerpt_words import (
    CONCEPTS,
    FILLER,
    GENERIC,
    IRREGULAR,
    MEMBERS,
    MONTHS,
    NUMBER_WORDS,
    PHRASES,
    VERBS,
)
from app.services.scope import fold
from app.services.word_vectors import vectors

WEIGHTS = Path(__file__).with_name("excerpt_weights.json")
MIN_COVERAGE = 0.6       # share of the question, by weight, that a follow-up sentence must cover
MIN_TOPIC = 0.5
ANSWER = 0.5             # chance from which a sentence is quoted as the answer
CLOSEST = 0.1            # from here it is only offered as the closest passage
MIN_SUBJECT = 0.6        # how close the sentence must come to at least one word of the subject
UNKNOWN_WEIGHT = 1.2     # a word that occurs in none of the documents
UNKNOWN_VERB = 0.4
CONTEXT = 0.7            # a word found in the title or the line above, not in the sentence
SAME_IDEA = 0.9
TYPING_ERROR = 0.8
MARGIN = 0.06            # closer than this, two sentences fit equally well
MAX_QUOTE = 1200


@dataclass(frozen=True)
class Excerpts:
    """What to quote."""
    quotes: tuple[tuple[int, str], ...] = ()  # (index in the evidence, text)
    status: str = "insufficient_evidence"     # extractive | needs_clarification | insufficient_evidence
    closest: tuple[tuple[int, str], ...] = ()  # when nothing is quoted: worth a look, but it may not answer


# ─── Words ───────────────────────────────────────────────────────────────────
_WORD = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+(?:\d+)?")


_NTH = {word: str(number) for number, words in enumerate((
    "first premiere", "second deuxieme seconde", "third troisieme", "fourth quatrieme", "fifth cinquieme"), 1) for word in words.split()}
_NTH_YEAR = re.compile(rf"\b({'|'.join(_NTH)}) (year|annee)\b")


def _simplify(text: str) -> str:
    text = fold(text)
    for phrase, word in PHRASES.items():
        if phrase in text:
            text = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", word, text)
    return _NTH_YEAR.sub(lambda m: f"{m[2]} {_NTH[m[1]]}", text)  # "the third year" is "Year 3" in a table


def _number(word: str) -> str:
    """95.0 and 95, 1,230 and 1230."""
    word = re.sub(r"[.,](?=\d{3}(?!\d))", "", word).replace(",", ".")
    return word.rstrip("0").rstrip(".") if "." in word else word


def _words(text: str) -> list[str]:
    text = re.sub(r"\b[A-Z][a-z]+(?:[A-Z][a-z]+)+\d*", lambda m: f"{m[0]} {re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', m[0].rstrip('0123456789'))}", text)  # MemTable
    text = re.sub(r"(?<=\d)[ \u202f\u00a0](?=\d{3}(?!\d))", "", _simplify(text))
    return [_number(word) if word[0].isdigit() else word for word in _WORD.findall(text)]


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word[-1] in "sx" and not word.endswith("ss") else word


def _ideas(word: str) -> frozenset[int]:
    for ending in ("", "s", "x", "es", "d", "ed", "ing", "ly"):  # restored, renewing
        base = word[:len(word) - len(ending)]
        if word.endswith(ending) and (not ending or len(base) > 3) and base in CONCEPTS:
            return CONCEPTS[base]
    return CONCEPTS.get(word[:-3] + "e", frozenset()) if word.endswith("ing") and len(word) > 6 else frozenset()


def _is_verb(word: str) -> bool:
    word = IRREGULAR.get(word, word)
    bases = {word, word + "r", word + "er"}  # French "applique", "perd"
    for ending in ("s", "es", "ed", "d", "ing", "ies", "ied", "ent", "e", "ez", "es", "ee", "ees", "t"):
        if word.endswith(ending) and len(word) - len(ending) > 2:
            base = word[:-len(ending)]
            bases |= {base, base + "e", base + "er", base + "r", base + "ir", base + "re", base + "y",
                      base[:-1] if base[-1:] == base[-2:-1] else base}
    return bool(bases & VERBS)


def _trigrams(word: str) -> set[str]:
    padded = f" {word} "
    return {padded[i:i + 3] for i in range(len(padded) - 2)}


_QUARTER = re.compile(r"q[1-4]$")


@lru_cache(maxsize=100_000)
def _likeness(asked: str, word: str) -> float:
    if asked == word or _stem(asked) == _stem(word):
        return 1.0
    if asked[0].isdigit() or word[0].isdigit() or _QUARTER.match(asked) and _QUARTER.match(word):
        return 0.0
    unit = _UNITS.match(asked) or _UNITS.match(word)  # "Monthly fees" are not "fees for 12 months".
    if not unit and asked.endswith("able") == word.endswith("able") and scoping.same_word(asked, word) and min(len(asked), len(word)) > 4:
        return 1.0
    if _ideas(asked) & _ideas(word):
        return SAME_IDEA
    if not unit and min(len(asked), len(word)) > 5 and asked[0] == word[0]:
        first, second = _trigrams(asked), _trigrams(word)
        if 2 * len(first & second) / (len(first) + len(second)) >= 0.6:
            return TYPING_ERROR
    return 0.0


# ─── Sentences ───────────────────────────────────────────────────────────────
_PAGE = re.compile(r"\bpage\s+\d+(?:\s*(?:of|sur|/|de)\s*\d+)?\b")
# Not after "M.", "Dr.", "e.g." or an initial.
_SENTENCE_END = re.compile(r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\bM[rs]\.)(?<!\bDr\.)(?<!\bMrs\.)(?<!\bMme\.)(?<!\be\.g\.)(?<!\bi\.e\.)"
                           r"(?<!\bNo\.)(?<!\bInc\.)(?<!\bLtd\.)(?<!\bCorp\.)(?<!\bCo\.)\s+(?=[^a-z])")


@dataclass
class _Sentence:
    source: int
    document: object
    text: str
    context: str
    intro: str
    order: int
    section: int
    words: list[str] = field(default_factory=list)
    context_words: set[str] = field(default_factory=set)
    intro_words: set[str] = field(default_factory=set)


def _is_heading(line: str, following: str = "") -> bool:
    """A line that names what follows. "Effective date: 15 January" and "- Overtime: 1.5 times" say something themselves."""
    if _CELL.search(line):
        return False
    if re.search(r"[.!?][\"'»)\]]*$", line) and not re.fullmatch(r"\s*\d+(?:\.\d+)*\.?\s*[^.]*", line):
        return False
    label, colon, value = line.partition(":")
    if colon and value.strip():
        # "Dogs: Dunley" above "Dogs are not allowed." names a section of its own.
        return len(line.split()) < 5 and not re.search(r"\d", line) and following.rstrip().endswith(".") and not _is_label(following)
    return not (re.match(r"\s*[-•*|]", line) and re.search(r"\d", line)) and len(line.split()) < 12


_CELL = re.compile(r" \| |\t")


def _is_label(line: str) -> bool:
    return re.match(r"[^.!?]{2,40}: \S", line) is not None


def _sentences(evidence: list[dict]) -> list[_Sentence]:
    pages_with: dict[tuple, set] = {}
    lines_of = []
    for item in evidence:
        # PDF text breaks lines at the margin: join a line that continues in lower case.
        text = re.sub(r"(?<=[^\s.!?:;])[ \t]*\r?\n[ \t]*(?=[a-zà-ÿ])", " ", item["content"])
        lines = [line.strip() for line in re.split(r"[\r\n\f]+", text) if line.strip()]
        lines_of.append(lines)
        for line in lines:
            pages_with.setdefault((item.get("document_id"), fold(line)), set()).add(item.get("page_number"))
    found: list[_Sentence] = []
    seen, section = set(), 0
    for source, (item, lines) in enumerate(zip(evidence, lines_of)):
        document, heading, intro = item.get("document_id"), "", ""
        for line, following in zip(lines, [*lines[1:], ""]):
            if _PAGE.search(fold(line)) and len(line.split()) < 14 or len(pages_with[document, fold(line)]) > 1:
                continue
            if _CELL.search(line) and not re.search(r"\d", line) and _CELL.search(following):
                section += 1
                intro = line  # the column names, which every row below shares
                continue
            if _is_heading(line, following):
                section += 1
                if line.endswith(":"):
                    intro = line
                else:
                    heading, intro = line, ""
                continue
            if not re.match(r"\s*[-•*]", line) and not (_CELL.search(line) and _CELL.search(intro)):
                intro = ""
            for part in _SENTENCE_END.split(line):
                part = part.strip()
                if len(part) > MAX_QUOTE or (document, part) in seen or not re.search(r"[^\W\d_]{2}", part):
                    continue
                if part.endswith(":"):
                    intro = part
                    continue
                seen.add((document, part))
                found.append(_Sentence(source, document, part, heading, intro, len(found), section, _words(part),
                                       set(_words(heading)), set(_words(intro))))
    return found


# ─── Kind of answer ──────────────────────────────────────────────────────────
_UNIT = r"(?:ms|milliseconds?|seconds?|minutes?|hours?|days?|weeks?|months?|years?|secondes?|heures?|jours?|semaines?|mois|ans?|annees?)"
_COUNT = rf"(?:\d[\d.,]*|{'|'.join(NUMBER_WORDS)})"
_DURATION = re.compile(rf"\b{_COUNT}(?:\s+\(\d+\))?\s*(?:[a-z]+ )?{_UNIT}\b|\bone business day\b")
_MONEY = re.compile(r"[$€£]\s?\d|\b\d[\d\s.,]*\s?(?:euros?|eur|dollars?|usd|pounds?|cents?|centimes?|pence|millions?|€|£)(?!\w)|\bfree\b|\bgratuit|\b(?:times|fois) (?:the|le|la)\b")
_PERCENT = re.compile(r"\d\s?%|\bper ?cent\b|\bpour ?cent\b")
_CLOCK = re.compile(r"\b\d{1,2}\s?:\s?\d{2}\b|\b\d{1,2}\s?h(?:\s?\d{2})?\b|\b\d{1,2}\s?[ap]\.?m\b|\b(?:midnight|noon|minuit|midi)\b")
_DATE = re.compile(rf"\b(?:{'|'.join(MONTHS - {'may', 'mars'})})\b|\b(?:19|20)\d\d\b|\b(?:may|mars) \d|\d(?:er)? (?:may|mars)\b|a mars\b"
                   r"|\b\d{1,2}(?:st|nd|rd|th|er)\b|\b(?:first|last|end) of\b|\b(?:mon|tues|wednes|thurs|fri|satur|sun)days?\b"
                   r"|\b(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)s?\b|\ble \d{1,2}\b")
_OFTEN = re.compile(rf"\binterv(?:al|alle)s?\b|\b(?:once|twice|{_COUNT} (?:times|fois)|une fois) (?:a|an|per|each|every|par|chaque|tou)|\b(?:every|each|chaque|tou(?:s|tes) les) "
                    r"|\b(?:daily|weekly|monthly|quarterly|yearly|annually|quotidien|hebdomadaire|mensuel|trimestriel|annuel)")
_SIZE = re.compile(r"\d\s?(?:[kmgt]?b|bits?|bytes?|m2|m²|metres?|meters?|cm|km|kg|tonnes?|cubic|square|litres?)\b")
_NAME = re.compile(r"(?<=[a-zà-ÿ,(] )[A-ZÀ-Ý][a-zà-ÿ]+|[A-ZÀ-Ý][a-zà-ÿ]+ [A-ZÀ-Ý][a-zà-ÿ]+")
# "Who maintains the roof?" "The landlord does."
_ROLE = re.compile(r"\b(?:landlord|tenant|lessor|lessee|owner|customer|client|provider|supplier|contractor|employer|employee|staff|manager|supervisor|"
                   r"director|coordinator|chair|board|council|committee|department|desk|office|team|crew|members?|volunteers?|insurer|"
                   r"policyholder|operator|technician|teacher|doctor|nurse|driver|author|bailleur|locataire|proprietaire|fournisseur|prestataire|"
                   r"employeur|salarie|responsable|directeur|directrice|gardien|equipe|service|mairie|conseil|syndic|membres?|enseignant|medecin)s?\b")
_FIGURE = re.compile(r"\d")

_ASKS = (
    ("count", re.compile(r"\bhow many\b|\bcombien (?:de|d')(?! temps)|\bcombien y a")),
    ("clock", re.compile(r"\bwhat time\b|\bquelle heure\b|\bopeninghours\b|\bhoraires?\b|\bwhat (?:are|is) the .{0,30}\bhours\b")),
    ("speed", re.compile(r"\bhow fast\b|\bwhat speed\b|\bquelle vitesse\b")),
    ("duration", re.compile(r"\bhow long\b|\bhow (?:soon|quickly|far|early)\b|\bhow many (?:minutes|hours|days|weeks|months|years)\b.{0,20}\buntil\b|\bcombien de temps\b|\bquelle (?:est la )?duree\b"
                            r"|\bquel (?:est le )?delai\b")),
    ("date", re.compile(r"^(?:(?:and|until|till|by|since|from) )*when\b|^(?:et )?(?:a partir de |depuis |jusqu'a )?quand\b|\b(?:what|which) (?:date|day|month)\b|\bquel(?:le)? (?:date|jour|mois)\b"
                        r"|\b(?:until|by|since) when\b|\b(?:what|quelles?) (?:is|are|est|sont) (?:the|la|les) (?:\w+ )?(?:dates?|deadline)\b|\bdate limite\b|\ba partir de quand\b")),
    ("percent", re.compile(r"\bpercentages?\b|\bpourcentage\b|\bquel taux\b")),
    ("money", re.compile(r"\bhow much (?:does|do|did|is|are|will|would) .{0,60}\b(?:cost|pay|charge|price|fee|rent|earn)|"
                         r"\b(?:price|prices|cost|costs|fees?|salary|salaries|wages?|rent|loyer|salaire|prix|tarif|frais|cout|coute|coutent|revenue|deposit)\b")),
    ("often", re.compile(r"\bhow often\b|\bhow frequently\b|\ba quelle frequence\b|\btous les combien\b")),
    ("size", re.compile(r"\bhow (?:big|large|tall|wide|heavy|high)\b|\bquelle (?:est la )?(?:taille|surface|superficie)\b")),
    ("figure", re.compile(r"\bhow much\b|\bcombien\b|\bquel (?:est le )?montant\b|\bup to what\b"
                          r"|\b(?:what|which|quels?|quelles?)\b.{0,24}\b(?:maximum|minimum|limit|height|weight|width|length|depth|capacity|speed|temperature|rate|number|"
                          r"ages?|limite|hauteur|poids|largeur|longueur|capacite|vitesse|taux|nombre|numero)\b")),
    ("who", re.compile(r"\bwho\b|\bwhom\b|\bqui (?!est obligatoire)|\bwhose\b")),
)
_CONSEQUENCE = re.compile(r"\bwhat (?:happens|if|are the consequences)\b|\bque (?:se passe|faire|dois)\b|\bqu'arrive\b")
_PRICED = re.compile(r"\b(?:price|prices|cost|costs|fees?|wages?|salary|salaries|loyer|rent|prix|tarif|frais|cout|coute|coutent|salaire)\b")
_ABOUT_MONEY = re.compile(r"\b(?:what|which|how much|quels?|quelles?|combien)\b")


def _kind(clause: str) -> str | None:
    text = _simplify(clause)
    if _CONSEQUENCE.search(text):
        return None  # "What happens if the rent is late?" does not ask for a price.
    for name, pattern in _ASKS:
        if pattern.search(text) and (name != "money" or _ABOUT_MONEY.search(text)):
            return name
    return None


def _holds(kind: str | None, sentence: _Sentence, clause: str) -> bool:
    """Does the sentence hold the kind of thing that was asked for?"""
    text = _simplify(sentence.text)
    if kind == "count":
        if re.search(r"\bhow many times\b|\bcombien de fois\b", _simplify(clause)):
            return re.search(rf"\b(?:once|twice|{_COUNT} (?:times|fois)|une fois)\b", text) is not None
        counted = [word for word in _words(re.split(r"\bhow many\b|\bcombien (?:de |d')?", _simplify(clause))[-1]) if word not in FILLER]
        unit = next((word for word in counted[:2] if _UNITS.match(word)), None)  # "vacation days"
        return not counted or _counts(unit or counted[0], sentence.words, text)
    if kind == "date":
        return any(pattern.search(text) for pattern in (_DATE, _DURATION, _CLOCK)) or bool(
            re.search(r"\b(?:only (?:when|if|after)|during|once|before|until|pendant|avant|lorsque|des que)\b", text))
    if kind == "money":
        # A deposit may be a percentage. A price or a wage is not.
        return bool(_MONEY.search(text) or re.search(r"\b(?:equal to|equivalent|egal[e]? a)\b", text) or _PERCENT.search(text) and not _PRICED.search(_simplify(clause)))
    if kind == "speed":
        return bool(_DURATION.search(text) or _CLOCK.search(text) or re.search(r"\d.{0,20}\b(?:per|a|par) (?:second|hour|minute|seconde|heure)", text))
    if kind == "often":
        return scoping.states_frequency(sentence.text) or _OFTEN.search(text) is not None
    if kind == "size":
        return bool(_SIZE.search(text))
    if kind == "figure":
        text = re.sub(r"\b(?:section|article|clause|page|version|chapter|chapitre) \d+", "", text)
    if kind == "who":
        return bool(_NAME.search(sentence.text) or _ROLE.search(text))
    patterns = {"clock": (_CLOCK,), "duration": (_DURATION, _CLOCK), "percent": (_PERCENT,), "figure": (_FIGURE, _MONEY)}
    return kind is None or any(pattern.search(text) for pattern in patterns[kind])


_UNITS = re.compile(rf"^(?:{_UNIT}|euros?|dollars?|millions?|percent)$")
_REFERENCE = {"section", "article", "page", "version", "clause", "chapter", "level", "annexe", "l"}


def _counts(counted: str, words: list[str], text: str) -> bool:
    """"How many waiters": a number that belongs to waiters, not to a price or to another unit."""
    if _UNITS.match(counted):
        return bool(re.search(rf"\b{_COUNT}(?:\s+\(\d+\))?\s+(?:[^\W\d_]+\s+)?{re.escape(_stem(counted))}", text))
    places = [i for i, word in enumerate(words) if _likeness(counted, word) >= SAME_IDEA]
    for i, word in enumerate(words):
        if not (word[0].isdigit() or word in NUMBER_WORDS) or (i and words[i - 1] in _REFERENCE):
            continue
        after = words[i + 1] if i + 1 < len(words) else ""
        if "." in word or re.search(rf"\w-{re.escape(word)}(?!\d)", text) or _UNITS.match(after) or re.search(rf"[$€£]\s?{re.escape(word)}|{re.escape(word)}(?:\.0+)?\s?%", text):
            continue
        if any(0 < place - i <= 3 for place in places):
            return True
        if any(0 < i - place <= 5 and {"is", "are", "to", "of", "est", "sont"} & set(words[place:i]) for place in places):
            return True
    return False


# ─── Choosing ────────────────────────────────────────────────────────────────
_OVERVIEW = re.compile(
    r"\bsummar(?:y|i[sz]e)\b|\boverview\b|\btl;?dr\b|\bresum(?:e|er|ez)[- ](?:moi|nous|ce|cet|cette|le|la|les)\b|\bresume d(?:u|e ce|e la|e l')|\bde quoi (?:parle|traite|s'agit)\b|\bmain (?:points|ideas?)\b"
    r"|\bkey points\b|\bwhat(?:'s| is| are)? (?:this|the|it|these) ?(?:document|file|text|agreement|contract|report|pdf|page)?s? (?:all )?about\b"
    r"|\bwhat (?:does|do) (?:this|the|these) (?:document|file|text|agreement|contract|report|pdf|page)s? (?:contain|describe)\b|\bquel est (?:le sujet|l'objet)\b")
_TOPIC = re.compile(r"^(?:and )?(?:what|where) does (?:it|the \w+|this \w+) (?:say|mention) (?:about|on|regarding) (.+)$|^(?:tell me|parle-moi) (?:more )?"
                    r"(?:about|de) (.+)$|^(?:please )?(?:explain|describe|explique[rz]?|decri[rs]\w*) (.+)$|^que dit (?:le \w+|il) (?:sur|de|a propos de) (.+)$")
_ITSELF = {"contract", "contrat", "agreement", "accord", "policy", "lease"}
_ASKING = re.compile(r"\b(?:what|which|who|whom|whose|when|where|why|how|is|are|was|were|do|does|did|can|may|must|will|qui|que|quoi|quand|"
                     r"ou|comment|combien|pourquoi|quels?|quelles?|est|sont|peut|peux|doit)\b")
_JOIN = re.compile(r",?\s+(?:and|et)\s+|[?;]\s+(?=\w)")
_POINTS_BACK = re.compile(r"\b(?:it|its|they|their|il|elle|ils|elles)\b")
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def _content(clause: str) -> list[str]:
    words = [word for word in dict.fromkeys(_words(clause)) if word not in FILLER and (len(word) > 1 or word.isdigit())]
    return [word for word in words if not (_UNITS.match(word) and re.search(r"how (?:many|long)|combien", fold(clause)))
            and word not in ("percentage", "pourcentage", "date", "duree", "frequence", "frequency", "often")]


def _clauses(question: str) -> list[str]:
    """ "What is the fee and how long is the warranty?" asks two things. "Parts and labor" is one."""
    parts = [part.strip(" ?.!") for part in _JOIN.split(question.strip()) if part and part.strip(" ?.!")]
    if len(parts) < 2 or any(not _content(part) and not _kind(part) for part in parts):
        return [question.strip(" ?.!")]
    return parts


_RUN = re.compile(r"(?:[A-Z][a-z]+ )+[A-Z][a-z]+")


def _runs(text: str) -> list[re.Match]:
    """Capitalised words in the middle of a sentence. At its start they may be a label: "Net Dollar Retention stood at"."""
    return [run for run in _RUN.finditer(text) if re.search(r"(?:^|\s)[a-z][\w']*,? \(?$", text[:run.start()])]


def _without_runs(text: str) -> str:
    for run in reversed(_runs(text)):
        text = text[:run.start()] + " " + text[run.end():]
    return text


_IMPLIED = {"money": CONCEPTS["price"] | CONCEPTS["pay"], "size": CONCEPTS["size"], "duration": CONCEPTS["duration"]}
_IMPLIED["figure"] = _IMPLIED["money"]
# "Up to 10 items" says "maximum" by itself.
_BOUNDS = ((frozenset("maximum max limit limite plafond".split()),
            re.compile(r"\b(?:up to|at most|no more than|not (?:to )?exceed|capped|limited to|maximum|jusqu'a|au plus|plafonne|limite a)\b")),
           (frozenset("minimum min".split()), re.compile(r"\b(?:at least|no less than|minimum|au moins)\b")))


def _bounds(sentence: _Sentence) -> set[str]:
    text = fold(sentence.text)
    return {word for words, pattern in _BOUNDS if pattern.search(text) for word in words}


class _Reader:
    def __init__(self, question: str, evidence: list[dict], texts: Mapping, names: Mapping):
        self.scope = scoping.resolve(question, texts, names)
        self.sentences = [s for s in _sentences(evidence)
                          if self.scope.covers(s.document) and not self.scope.names_another(f"{s.context} {s.intro} {s.text}")]
        self.vocabulary = {word for text in texts.values() for word in _words(text)}
        self.vocabulary |= {word for name in names.values() for word in _words(re.sub(r"[_\W]+", " ", str(name)))}
        self.titles = {key: self._title(text, str(names.get(key) or "")) for key, text in texts.items()}
        # Words used on their own somewhere, not only inside a name such as "Harrow Street Laboratory".
        self.ordinary = {word for text in texts.values() for word in _words(_without_runs(text))}
        self.headline = {key: set(_words(next((line for line in text.splitlines() if line.strip()), ""))) for key, text in texts.items()}
        self.asks_who = _kind(question) == "who"
        asked = _words(question)
        self.asked_pairs = set(zip(asked, asked[1:]))
        self._weight: dict[str, float] = {}
        self._weights: dict[tuple, dict[str, float]] = {}
        self.first_source: dict[object, int] = {}
        for source, item in sorted(enumerate(evidence), key=lambda pair: pair[1].get("chunk_index") or 0):
            self.first_source.setdefault(item.get("document_id"), source)
        self.spread = Counter(word for sentence in self.sentences for word in {_stem(word) for word in sentence.words})

    @staticmethod
    def _title(text: str, name: str) -> set[str]:
        """Words that say whose document it is: file name, first line, and the names in the opening."""
        first = next((line for line in text.splitlines() if line.strip()), "")
        opening = " ".join(run[0] for run in _runs(text[:260]))
        return set(_words(f"{re.sub(r'[_-]+', ' ', name.rsplit('.', 1)[0])} {first[:120]} {opening}"))

    def missing_name(self) -> bool:
        """A company, product or year the documents never mention."""
        if any(not _ideas(fold(name)) and fold(name) not in FILLER for name in self.scope.unknown):
            return True
        return False

    def terms(self, clause: str) -> list[str]:
        found = _content(clause)
        if _kind(clause) and len(set(found) - {fold(name) for name in self.scope.names}) < 2:
            # "How long does the contract with Tolmar last?": the document itself is the subject.
            found += [word for word in _words(clause) if word in _ITSELF]
        return found

    def weight(self, term: str) -> float:
        if term not in self._weight:
            self._weight[term] = self._find_weight(term)
        return self._weight[term]

    def _find_weight(self, term: str) -> float:
        if term[0].isdigit() and term not in self.vocabulary:
            return 0.3  # "My 11-year-old dog": the file states a limit, not this number. Years are checked apart.
        known = [word for word in self.vocabulary if _likeness(term, word) >= TYPING_ERROR]
        if not known:
            # In "Who won?" the verb is what is asked.
            return UNKNOWN_VERB if _is_verb(term) and not self.asks_who else UNKNOWN_WEIGHT
        size = max(len(self.sentences), 2)
        seen = min(size, max(1, sum(self.spread[stem] for stem in {_stem(word) for word in known})))
        return 0.4 + 0.6 * math.log(size / seen) / math.log(size)

    def weights(self, terms: list[str], document: object, topic: bool = False) -> dict[str, float]:
        """Whose document it is needs no repeating in every clause."""
        key = (tuple(terms), document, topic)
        if key in self._weights:
            return self._weights[key]
        owners = {fold(name) for name in self.scope.names}
        found = {}
        for term in terms:
            weight = self.weight(term) * ((0.1 if topic else 0.5) if term in GENERIC else 1)
            if any(_likeness(term, word) == 1 for word in self.titles.get(document, ())):
                weight *= 0.15 if term in owners else 0.5
            found[term] = weight
        self._weights[key] = found
        return found

    def cover(self, terms: list[str], weights: dict[str, float], sentence: _Sentence, kind: str | None = None,
              topic: bool = False) -> tuple[float, float, set[str]]:
        """(share covered, share covered by the sentence itself, terms covered)."""
        total = sum(weights[term] for term in terms) or 1
        whole = own = 0.0
        met = set()
        asked_pairs = self.asked_pairs
        runs = [_words(run[0]) for run in _runs(sentence.text)]
        named = {word for run in runs if asked_pairs & set(zip(run, run[1:])) for word in run}
        proper = {word for run in runs for word in run} - named - self.ordinary
        implied = _IMPLIED.get(kind or "", frozenset())
        if kind == "clock" and len(_CLOCK.findall(_simplify(sentence.text))) > 1:
            implied = CONCEPTS["openinghours"]  # "Between 9:00 and 17:00"
        elif implied and not _holds("money" if kind == "figure" else kind, sentence, ""):
            implied = frozenset()
        asked_names = {fold(name) for name in self.scope.names}
        bounds = _bounds(sentence)
        halves = {part for word in re.findall(r"\w+-\w+", fold(sentence.text)) for part in word.split("-")
                  if not {_stem(half) for half in word.split("-")} <= {_stem(term) for term in terms}}
        for term in terms:
            inside = 0.0
            for word in sentence.words:
                likeness = _likeness(term, word)
                if likeness and term not in asked_names and (word in proper or word in halves):
                    likeness *= 0.5  # "street" in "Harrow Street Laboratory", "world" in "world-wide"
                inside = max(inside, likeness)
            if _ideas(term) & implied:
                inside = max(inside, SAME_IDEA)  # "$90" says "costs" and "24 m²" says "area" by itself.
            if term in bounds:
                inside = SAME_IDEA
            before = max((_likeness(term, word) for word in sentence.intro_words), default=0)
            inside = max(inside, (CONTEXT if topic else SAME_IDEA) * before)
            around = CONTEXT * max((_likeness(term, word) for word in sentence.context_words), default=0)
            best = max(inside, around)
            whole += weights[term] * best
            own += weights[term] * inside
            if best >= CONTEXT * SAME_IDEA:
                met.add(term)
        return whole / total, own / total, met


def _together(terms: list[str], sentence: _Sentence) -> float:
    """Neighbouring words of the question that are neighbours in the sentence too."""
    pairs = list(zip(terms, terms[1:]))
    close = sum(any(_likeness(a, x) and _likeness(b, y) for i, x in enumerate(sentence.words)
                    for y in sentence.words[max(0, i - 3):i + 4]) for a, b in pairs)
    return close / len(pairs) if pairs else 0.0


_CALENDAR = (_QUARTER, re.compile(rf"(?:{'|'.join(sorted(MONTHS))})$"), re.compile(r"(?:19|20)\d\d$"),
             re.compile(r"(?:mon|tues|wednes|thurs|fri|satur|sun)day$|(?:lun|mar|mercre|jeu|vendre|same)di$|dimanche$"))


def _other_time(terms: list[str], sentence: _Sentence) -> bool:
    """Asked about Q2 or March, and the sentence is about Q4 or June."""
    for kind in _CALENDAR:
        asked = {term for term in terms if kind.match(term)}
        given = {word for word in sentence.words if kind.match(word)}
        if asked and given and not any(_likeness(term, word) for term in asked for word in given):
            return True
    return False


SIGNS = ("share", "own", "soft", "soft_own", "worst", "second_worst", "gist", "holds", "fails", "no_kind", "together",
         "missing", "nowhere", "terms", "subject", "figure", "heading", "bullet", "length", "ahead", "gist_ahead",
         "holds_soft", "very_soft", "worst_known", "unmet_nouns", "literal", "subject_met")


def signs(reader: _Reader, clause: str, terms: list[str], kind: str | None) -> np.ndarray:
    """What can be observed about each sentence as an answer to this clause: one row per sentence."""
    asked = vectors(terms)
    plain = np.array([0.5 if term in GENERIC else 1.0 for term in terms])
    implied = _IMPLIED.get(kind or "", frozenset())
    rows, fits = [], []
    for sentence in reader.sentences:
        by_term = reader.weights(terms, sentence.document)
        weights = np.array([by_term[term] for term in terms])
        total = weights.sum() or 1.0
        share, own, _ = reader.cover(terms, by_term, sentence, kind)
        holds = _holds(kind, sentence, clause)
        other = _other_time(terms, sentence)
        bounds = _bounds(sentence)
        inside = np.array([SAME_IDEA if holds and _ideas(term) & implied or term in bounds else 0.0 for term in terms])
        inside = np.maximum(inside, [max((_likeness(term, word) for word in sentence.words), default=0.0) for term in terms])
        around = np.array([max((_likeness(term, word) for word in sentence.context_words | sentence.intro_words), default=0.0) for term in terms])
        heading = around.max()
        said = vectors([word for word in sentence.words if word not in FILLER and len(word) > 1] or sentence.words[:1])
        inside = np.maximum(inside, (asked @ said.T).max(axis=1))
        above = [word for word in sorted(sentence.context_words | sentence.intro_words) if word not in FILLER]
        if above:
            around = np.maximum(around, (asked @ vectors(above).T).max(axis=1))
        fit = np.maximum(inside, 0.8 * around)
        fits.append(fit)
        ordered = np.sort(fit)
        # In "Who won?" the verb is what is asked.
        other = other or kind == "who" and any(_is_verb(term) and value < 0.5 for term, value in zip(terms, fit))
        subject = max((value for term, value in zip(terms, fit) if term not in GENERIC and not _ideas(term) & implied), default=1.0)
        question, answer = (asked * plain[:, None]).sum(axis=0), said.sum(axis=0)
        gist = float(question @ answer / ((np.linalg.norm(question) * np.linalg.norm(answer)) or 1))
        soft = float(weights @ fit / total)
        rows.append([
            share, own, soft, float(weights @ inside / total), ordered[0], ordered[min(1, len(ordered) - 1)], gist,
            float(kind is not None and holds), float(kind is not None and not holds), float(kind is None),
            _together(terms, sentence), float(weights @ (1 - fit)), 0.0, math.log(len(terms)),
            float(any(_likeness(term, word) for term in terms for word in sentence.words[:5])),
            float(any(term[0].isdigit() and term in sentence.words for term in terms)), heading,
            float(sentence.text[0] in "-•*"), math.log(len(sentence.words) + 1), 0.0, 0.0,
            soft if kind is not None and holds else 0.0, max(0.0, soft - 0.6), max(0.0, ordered[0] - 0.5), 0.0,
            float(any(_likeness(term, word) == 1 for term in terms if term not in GENERIC for word in sentence.words)), 0.0 if other else float(subject)])
    table = np.array(rows)
    if len(table):
        # Words that no sentence comes near, and how far each sentence is ahead of the next best.
        weights = np.array([reader.weight(term) for term in terms])
        nearest = np.max(fits, axis=0)
        table[:, SIGNS.index("nowhere")] = weights @ (1 - nearest)
        table[:, SIGNS.index("unmet_nouns")] = sum(value < 0.5 and term not in GENERIC and not _is_verb(term) for term, value in zip(terms, nearest))
        for document in {sentence.document for sentence in reader.sentences}:
            mine = np.array([sentence.document == document for sentence in reader.sentences])
            for sign, name in (("soft", "ahead"), ("gist", "gist_ahead")):
                column = table[mine, SIGNS.index(sign)]
                best = np.sort(column)[::-1]
                table[mine, SIGNS.index(name)] = column - np.where(column == best[0], best[1] if len(best) > 1 else 0.0, best[0])
    return table


@lru_cache(maxsize=1)
def _fitted() -> dict:
    return json.loads(WEIGHTS.read_text())


def chances(table: np.ndarray, fitted: dict) -> np.ndarray:
    """How likely each sentence is to answer, by the practice questions."""
    def sign(name):
        return table[:, SIGNS.index(name)]
    total = fitted["base"] + (table - np.array(fitted["mean"])) / np.array(fitted["spread"]) @ np.array(fitted["weight"])
    found = 1 / (1 + np.exp(-np.clip(total, -30, 30)))
    # Only the price word fits: "What does an iPhone cost?" is not answered by any other price.
    found = np.where(sign("subject_met") >= MIN_SUBJECT, found, 0.0)
    # Without the kind of thing asked for, or without one word in common while a word is missing from the files,
    # a sentence may be offered as the closest one but is never quoted as the answer.
    doubtful = (sign("fails") > 0) | (sign("literal") == 0) & (sign("unmet_nouns") > 0)
    return np.where(doubtful, np.minimum(found, ANSWER - 0.01), found)


def _on_topic(reader: _Reader, terms: list[str]) -> list[tuple[float, _Sentence, set[str]]]:
    """"What does it say about payment?" is also answered under the heading "Payment"."""
    found = []
    for sentence in reader.sentences:
        share, own, met = reader.cover(terms, reader.weights(terms, sentence.document, True), sentence, None, True)
        if share >= MIN_TOPIC and met:
            subject = any(_likeness(term, word) for term in terms for word in sentence.words[:5])
            bullet = 0.04 if sentence.text[0] in "-•*" else 0
            found.append((share + 0.5 * own + 0.05 * subject - bullet + 0.15 * _together(terms, sentence), sentence, met))
    return sorted(found, key=lambda item: (-item[0], item[1].order))


def _ranked(reader: _Reader, clause: str, terms: list[str], kind: str | None) -> list[tuple[float, _Sentence, set[str]]]:
    """Every sentence with its chance of being the answer, the best first."""
    found = []
    for chance, sentence in zip(chances(signs(reader, clause, terms, kind), _fitted()), reader.sentences):
        if chance >= CLOSEST:
            found.append((float(chance), sentence, reader.cover(terms, reader.weights(terms, sentence.document), sentence, kind)[2]))
    return sorted(found, key=lambda item: (-item[0], item[1].order))


def _overview(reader: _Reader) -> list[_Sentence]:
    """For each document, the first sentence that names its subject and the one after it."""
    chosen = []
    for document in dict.fromkeys(sentence.document for sentence in reader.sentences):
        opening = sorted((s for s in reader.sentences if s.document == document and len(s.words) > 5),
                         key=lambda s: (reader.first_source[document] != s.source, s.order))[:8]
        often = Counter(word for s in reader.sentences if s.document == document for word in set(s.words) if word not in FILLER)
        subject = {word for word in reader.headline.get(document, ()) if word not in FILLER} | {word for word, _ in often.most_common(5)}
        start = next((i for i, s in enumerate(opening) if subject & set(s.words)), 0)
        chosen += opening[start:start + 2]
    return chosen


def select(question: str, evidence: list[dict], texts: Mapping | None = None) -> Excerpts:
    """Choose what to quote from the evidence. `texts` maps each selected document to its full text."""
    names = {item.get("document_id"): item.get("document_name") or "" for item in evidence}
    if texts is None:
        texts = {}
        for item in evidence:
            key = item.get("document_id")
            texts[key] = f"{texts.get(key, '')}\n{item['content']}"
    reader = _Reader(question, evidence, texts, names)
    if not reader.sentences or reader.missing_name():
        return Excerpts()
    asked = _simplify(question).strip(" ?.!")
    if any(year not in reader.vocabulary for year in _YEAR.findall(asked)):
        return Excerpts()

    chosen: list[_Sentence] = []
    near: list[tuple[float, _Sentence]] = []
    unclear = False
    if _OVERVIEW.search(asked) and not _content(_OVERVIEW.sub(" ", asked)):
        chosen = _overview(reader)
    else:
        said_about = _TOPIC.search(asked)
        about = next(filter(None, said_about.groups())) if said_about else None
        if about is None and len(asked.split()) <= 3 and not _ASKING.search(asked):
            about = asked  # "warranty?", "payment terms"
        clauses = [about] if about else _clauses(question)
        before: list[str] = []
        missed = False
        for clause in clauses:
            terms, kind = reader.terms(clause), _kind(clause)
            if before and _POINTS_BACK.search(fold(clause)) and chosen:
                # "...and what does it cover?" goes on about the sentence just found.
                section = [s for s in reader.sentences if s.section == chosen[-1].section and s.document == chosen[-1].document]
                follow = [s for s in section if s not in chosen and terms
                          and reader.cover(terms, reader.weights(terms, s.document), s)[1] >= MIN_COVERAGE]
                if follow:
                    chosen.append(follow[0])
                    continue
            if not terms:
                continue
            if missed and not _ASKING.search(_simplify(clause)):
                continue  # "...between the euro and the dollar": the second half asks nothing by itself.
            offered = _on_topic(reader, terms) if about else _ranked(reader, clause, terms, kind)
            ranked = offered if about else [item for item in offered if item[0] >= ANSWER]
            near += [item[:2] for item in offered[:1]]
            before, missed = terms, not ranked
            if not ranked:
                continue
            picked, ambiguous = _pick(ranked, terms, kind, about is not None)
            unclear = unclear or ambiguous
            chosen += [sentence for sentence in picked if sentence not in chosen]
    if not chosen:
        best = max(near, key=lambda item: item[0], default=None)
        return Excerpts(closest=((best[1].source, best[1].text),) if best else ())
    first: dict[object, int] = {}
    for sentence in chosen:
        first.setdefault(sentence.document, sentence.source)
    ordered = sorted(chosen, key=lambda s: (list(first).index(s.document), s.order))
    return Excerpts(tuple((s.source, s.text) for s in ordered), "needs_clarification" if unclear else "extractive")


def _pick(ranked, terms, kind, topic) -> tuple[list[_Sentence], bool]:
    """The best sentence of every document that answers about as well as the best one overall."""
    best = ranked[0][0]
    picked, unclear = [], False
    for document in dict.fromkeys(sentence.document for _, sentence, _ in sorted(ranked, key=lambda item: item[1].order)):
        own = [item for item in ranked if item[1].document == document]
        score, sentence, met = own[0]
        if score < best - 0.3:
            continue
        picked.append(sentence)
        level = [item for item in own[1:] if item[0] > score - MARGIN]
        if topic:
            picked += [item[1] for item in own[1:2] if item[0] > score - 0.2]
        elif kind in ("money", "figure", "duration", "count", "percent") and len(terms) == 1 and len(level) > 0:
            picked += [item[1] for item in level[:2]]
            unclear = True
        else:
            rest = [item for item in own[1:] if item[2] - met]
            # Items of one list that fit equally well belong together: "To avoid this: - ... - ..."
            siblings = [item for item in level if sentence.intro and item[1].intro == sentence.intro and kind is None]
            picked += [item[1] for item in (rest or siblings)[:1]]
    return picked, unclear


def expand(question: str) -> str:
    """The question with words of the same meaning, so that search finds passages in the other language."""
    words = _words(question)
    extra = {member for word in words if word not in FILLER for idea in _ideas(word) for member in MEMBERS[idea]}
    return " ".join([question, *sorted(extra - set(words))])


def render(excerpts: Excerpts, evidence: list[dict], abstention: str) -> str:
    lines = []
    for index, text in excerpts.quotes:
        page = evidence[index].get("page_number")
        lines.append(f"{text} " + (f"[Source {index + 1}, Page {page}]" if page is not None else f"[Source {index + 1}]"))
    return "\n\n".join(lines) or abstention
