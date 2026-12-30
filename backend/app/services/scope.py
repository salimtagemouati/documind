"""Whose document is this, and does this sentence say anything?

A clause rarely names the company it binds: the name is on the first page or in the running header.
These helpers work on the full text of the documents selected for a question, which the caller has
already been allowed to query. They use no list of known companies and no model.
"""
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.services.local_excerpts import passages

OPENING_CHARS = 320

FRENCH = set("le la les des du de un une et est sont quel quelle quels quelles que qui quand comment combien "
             "pourquoi dans sur pour avec il elle ce cette ces au aux en par ne pas ou où quoi l d qu".split())
ENGLISH = set("the a an of and is are was were what which who when where how why does do did in on for with "
              "this that these those it to by at from be has have many much".split())
_CALENDAR = set("january february march april may june july august september october november december monday tuesday "
                "wednesday thursday friday saturday sunday janvier fevrier mars avril mai juin juillet aout septembre "
                "octobre novembre decembre lundi mardi mercredi jeudi vendredi samedi dimanche".split())


def fold(text: str) -> str:
    """Lower case without accents, for comparing names and words."""
    text = unicodedata.normalize("NFKD", text.replace("\u2019", "'"))
    return "".join(char for char in text if not unicodedata.combining(char)).casefold()


# ─── Names ───────────────────────────────────────────────────────────────────
_TOKEN = re.compile(r"[^\W_]+(?:-[^\W_]+)*")


def question_names(question: str) -> list[str]:
    """Words the writer capitalised in the middle of a sentence, and reference codes such as EG-4471."""
    found = []
    tokens = list(_TOKEN.finditer(question))
    long_words = [match for match in tokens if len(match[0]) > 3]
    if len(long_words) > 3 and all(match[0][0].isupper() for match in long_words):
        return []  # A title or a shouted question: capitals say nothing.
    for match in tokens:
        word = match[0]
        code = any(char.isdigit() for char in word) and any(char.isalpha() for char in word)
        starts = not re.search(r"\w[^.?!]*$", question[:match.start()])
        possessive = re.match(r"['\u2019]s\b", question[match.end():])
        if (code and word.upper() == word) or (word[0].isupper() and len(word) > 2 and fold(word) not in _CALENDAR
                                               and (not starts or possessive)):
            found.append(word)
    return list(dict.fromkeys(found))


def mentions(folded_text: str, name: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(fold(name))}(?!\w)", folded_text) is not None


@dataclass(frozen=True)
class Scope:
    """Which of the selected documents the question is about."""
    names: tuple[str, ...] = ()
    unknown: tuple[str, ...] = ()  # names that occur in none of the documents
    about: frozenset | None = None  # the documents that mention a name the others lack; None if names do not decide
    openings: Mapping = field(default_factory=dict)
    replacing: frozenset = frozenset()  # documents that open by saying they replace or amend another
    counterparts: frozenset = frozenset()  # names that take the place of the asked one in the same phrases
    compares: bool = False  # the names belong to different documents, as in "compare A and B"

    def covers(self, document: object) -> bool:
        return self.about is None or document in self.about

    def names_another(self, passage: str) -> str | None:
        """The counterpart this passage is about, if it names one and not the subject of the question."""
        words = [fold(word) for word in _TOKEN.findall(passage)]
        if any(fold(name) in words for name in self.names):
            return None
        return next((word for word in _TOKEN.findall(passage) if word[0].isupper() and fold(word) in self.counterparts), None)


_ARTICLES = set("the a an le la les l un une du des au aux".split())


def _counterparts(names: list[str], texts: list[str]) -> frozenset:
    """Names used like the asked one: "Muster point: Easton" beside "Muster point: Garrow".

    A manual for several sites, or a contract with parallel terms for several parties, repeats its
    phrases with another name. Two shared phrases make a counterpart. Words that mostly follow an
    article ("the Tenant") are roles. Capitals at the start of a sentence, and words also written in
    lower case, say nothing.
    """
    phrases: dict[str, set[tuple]] = {}
    after_article: dict[str, list[bool]] = {}
    ordinary: set[str] = set()
    for text in texts:
        before: list[str] = []
        end = 0
        for match in _TOKEN.finditer(text):
            token, word = match[0], fold(match[0])
            opens = not before or re.search(r"[.!?\n]", text[end:match.start()]) is not None
            if opens:
                before = []  # A phrase does not run on from the sentence or heading above it.
            if token[0].islower():
                ordinary.add(word)
            elif not opens and token[0].isupper() and len(token) > 2 and word not in _CALENDAR:
                phrases.setdefault(word, set()).add(tuple(before[-2:]))
                after_article.setdefault(word, []).append(before[-1] in _ARTICLES)
            before = [*before[-1:], word]
            end = match.end()
    proper = {name for name, seen in after_article.items() if 2 * sum(seen) <= len(seen) and name not in ordinary}
    asked = {fold(name) for name in names}
    return frozenset(other for other in proper - asked
                     if any(len(phrases[other] & phrases[name]) >= 2 for name in asked & proper))


# "replaces the 2026 edition", "is amended as follows", "en remplacement du montant prévu".
_REPLACES = re.compile(
    r"\b(?:replac(?:es|ed|ing)|supersed\w+|amend(?:s|ed|ment)?|restated|revised|no longer applies|in place of|endorsement"
    r"|remplac(?:e|ent|ee?s?|ement)|modifi(?:e|ent|ee?s?)|avenant|annule|abroge\w*|porte[es]* a|desormais)\b")


_NOT_REPLACED = re.compile(r"\b(?:not|whether|never|pas|aucun\w*|jamais)\b")


def says_replaced(passage: str) -> bool:
    """True if the text says that it, or a term in it, takes the place of an earlier one."""
    return any(_REPLACES.search(part) and not _NOT_REPLACED.search(part)
               for part in re.split(r"(?<=[.!?])\s+|\n+", fold(passage)))


def resolve(question: str, texts: Mapping, names_of: Mapping | None = None, history: list[dict] | None = None) -> Scope:
    """Match the names in the question with the selected documents. `texts` maps a document to its full text."""
    names = question_names(question)
    for turn in reversed(history or []):
        if names:
            break
        names = question_names(turn["question"])  # "And how much notice?" continues about the same company.
    folded = {key: fold(f"{(names_of or {}).get(key) or ''}\n{text}") for key, text in texts.items()}
    found = {name: frozenset(key for key, text in folded.items() if mentions(text, name)) for name in names}
    deciding = [keys for keys in found.values() if keys and len(keys) < len(texts)]
    return Scope(
        names=tuple(names),
        unknown=tuple(name for name, keys in found.items() if not keys),
        about=frozenset().union(*deciding) if deciding else None,
        counterparts=_counterparts(names, list(texts.values())),
        compares=any(not first & second for first in deciding for second in deciding),
        openings={key: re.sub(r"\s+", " ", text).strip()[:OPENING_CHARS] for key, text in texts.items()},
        # An amendment or a new edition says so at the start. One changed term further on does not
        # make the whole document a replacement.
        replacing=frozenset(key for key, text in texts.items() if says_replaced(text[:600])),
    )


# ─── Sentences ───────────────────────────────────────────────────────────────
_POINTER = re.compile(r"\b(?:see|refer to|voir|cf|se reporter)\b.{0,40}\b(?:section|schedule|annexe?|appendix|clause|"
                      r"article|page|chapitre|chapter|paragraphe?)\b")
_FURNITURE = re.compile(r"\bpage\s+\d+(?:\s*(?:of|sur|/|de)\s*\d+)?\b")


def _shape(passage: str) -> str:
    return re.sub(r"\s+", " ", fold(passage)).strip()


def sentences(items: list[dict]) -> list[tuple[int, str, str]]:
    """(source, heading above it, sentence) for every full sentence of the evidence.

    Page furniture is recognised by form: a page count, a line repeated on other pages of the same
    document, a line that is not a sentence, or a mere pointer to another place.
    """
    split = [passages(item["content"]) for item in items]
    pages_with: dict[tuple, set] = {}
    for item, parts in zip(items, split):
        for part in parts:
            pages_with.setdefault((item.get("document_id"), _shape(part)), set()).add(item.get("page_number"))
    found = []
    for source, (item, parts) in enumerate(zip(items, split), 1):
        heading = ""
        for part in parts:
            shape = _shape(part)
            if _FURNITURE.search(fold(part)) or len(pages_with[item.get("document_id"), shape]) > 1:
                continue
            if not re.search(r"[.!?][\"'»)\]]*$", part) or len(re.findall(r"[^\W\d_]{2,}", part)) < 3:
                heading = part if len(part) < 120 else ""
                continue
            if not _POINTER.search(fold(part)):
                found.append((source, heading, part))
    return found


# ─── Requested attribute ─────────────────────────────────────────────────────
_FILLER = FRENCH | ENGLISH | set("""
can could should would will shall must may might need needs needed there their its his her our your my we you they i
any some all each per about under according after before between into than then also please tell me give say says said
long often soon quickly fast exactly currently current now today document documents file files contract agreement policy
within across compare compared pay pays cost costs apply applies get gets receive receives
doit doivent peut peuvent faut faire fait selon chez sous quelle quels son sa ses leur leurs nous vous je on se si
plus moins entre apres avant depuis actuellement aujourd hui document documents fichier contrat convention sont elles ils
y a t c s n dont comparez comparer paie payer coute coutent applique
""".split())
_ENDINGS = set("s es e ed d ing ion ions ment ments er ers ly y ies ied al ance ence ation ations able "
               "ee ees ez ent ant ants aux r t te tes ts".split()) | {""}
_ASKS_DATE = re.compile(r"^(?:when\b|quand\b)|\b(?:what|which) (?:date|day)\b|\bquel(?:le)? (?:date|jour)\b")
_ASKS_FIGURE = re.compile(r"\b(?:how (?:many|much|long|often|far|large|soon|quickly|fast)|combien|amount|percentage|rate|"
                          r"price|montant|taux|prix|frequence|delai|duree)\b")
_FREQUENCY = re.compile(r"\b(?:one|two|un|une|deux|once|twice|every|each|daily|weekly|monthly|yearly|annually|chaque|"
                        r"tous les|toutes les|quotidien\w*|mensuel\w*|annuel\w*)\b")


def same_word(first: str, second: str) -> bool:
    """insured / insurance, conservées / conservation; not premium / premises."""
    if first == second:
        return True
    shared = 0
    while shared < min(len(first), len(second)) and first[shared] == second[shared]:
        shared += 1
    return shared >= 4 and first[shared:] in _ENDINGS and second[shared:] in _ENDINGS


def requested_terms(question: str, scope: Scope) -> list[str]:
    """The words that say what is asked, without function words and without whose document it is."""
    names = {part for name in scope.names for part in re.findall(r"[^\W_]+", fold(name))}
    return [word for word in dict.fromkeys(re.findall(r"[^\W\d_]+", fold(question)))
            if word not in _FILLER and word not in names and len(word) > 1]


def coverage(terms: list[str], text: str) -> float:
    words = set(re.findall(r"[^\W\d_]+", fold(text)))
    return sum(any(same_word(term, word) for word in words) for term in terms) / len(terms) if terms else 0.0


_EARLIER = re.compile(r"\b(?:before|previous(?:ly)?|formerly|initial(?:ly)?|original(?:ly)?|earlier|avant|auparavant|"
                      r"precede\w*|initiale?(?:ment)?|ancien(?:ne)?|used to)\b")


_SECOND_QUESTION = re.compile(r"\b(?:and|et)\s+(?:what|when|who|how|where|which|quand|qui|combien|quels?|quelles?|ou|"
                              r"comment|pourquoi|why)\b")


def asks_two_things(question: str) -> bool:
    return _SECOND_QUESTION.search(fold(question)) is not None


def asks_earlier(question: str) -> bool:
    return _EARLIER.search(fold(question)) is not None


def asks_date(question: str) -> bool:
    return _ASKS_DATE.search(fold(question).strip()) is not None


def asks_figure(question: str) -> bool:
    return _ASKS_FIGURE.search(fold(question)) is not None


def states_frequency(sentence: str) -> bool:
    return _FREQUENCY.search(fold(sentence)) is not None
