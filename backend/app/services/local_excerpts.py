"""Extract readable passages from local documents without a generation provider."""
import re
from collections import Counter

from app.schemas.schemas import EntityExtractionResult

_STOP = set("""
a an the and or for of in on by with to from at as is be are was were been
has have had do does did can could would should what which who when where
how why long much many this that these those it its about across between
document documents agreement agreements appear please tell me according
""".split())

_MIN_SENTENCE_WORDS = 4


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[^\W_]+", text.casefold()) if w not in _STOP]


def passages(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|[\r\n\f]+", text) if s.strip()]


def analyze_locally(text: str) -> tuple[str, EntityExtractionResult, list[str]]:
    sample = text[:60000]
    summary = "Document excerpt · " + " ".join(passages(sample)[:3])[:1200]
    keywords = Counter(w for w in words(sample) if len(w) > 3 and w.isalpha())
    entities = EntityExtractionResult(
        dates=list(dict.fromkeys(re.findall(r"\b\d{4}-\d\d-\d\d\b", sample)))[:20],
        monetary_values=list(dict.fromkeys(re.findall(r"[$€£]\s?\d[\d,]*(?:\.\d+)?", sample)))[:20],
    )
    return summary, entities, [word for word, _ in keywords.most_common(10)]


def matching_excerpts(question: str, chunks: list[dict], abstention: str) -> str:
    terms = set(words(question))
    # Choose one matching passage per document and retain its original citation.
    # On equal overlap a full sentence beats a short heading such as "Warranty".
    best: dict[object, tuple[tuple[int, bool], str]] = {}
    for index, chunk in enumerate(chunks, 1):
        doc_id = chunk.get("document_id")
        for passage in passages(chunk["content"]):
            overlap = len(terms.intersection(words(passage)))
            score = (overlap, len(passage.split()) >= _MIN_SENTENCE_WORDS)
            if overlap == 0 or score <= best.get(doc_id, ((0, False), ""))[0]:
                continue
            page = chunk.get("page_number")
            citation = f"[Source {index}, Page {page}]" if page is not None else f"[Source {index}]"
            best[doc_id] = (score, f"{passage[:1200]} {citation}")
    return "\n\n".join(answer for _, answer in best.values()) or abstention
