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
    # PDF text breaks lines at the page margin. Rejoin a sentence that continues in lower case
    # so a quote is not cut in half; headings and list items start their own passage.
    text = re.sub(r"(?<=[^\s.!?:;])[ \t]*\r?\n[ \t]*(?=[a-z])", " ", text)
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


def _terms(text: str) -> set[str]:
    # Keep this normalization local to answer selection, after retrieval.
    return {word.removesuffix("s") if len(word) > 4 and not word.endswith(("ss", "is")) else word
            for word in words(text)}


def matching_excerpts(question: str, chunks: list[dict], abstention: str) -> str:
    """Quote up to two complementary passages per document in evidence order."""
    terms = _terms(question)
    candidates: dict[object, list[tuple[int, str, set[str]]]] = {}
    for index, chunk in enumerate(chunks, 1):
        for passage in passages(chunk["content"]):
            quote = passage[:1200]
            overlap = terms & _terms(quote)
            if overlap:
                candidates.setdefault(chunk.get("document_id"), []).append((index, quote, overlap))

    answers = []
    for passages_in_doc in candidates.values():
        remaining = terms.copy()
        selected = []
        for _ in range(2):
            def score(item):
                _, quote, overlap = item
                return len(overlap & remaining), len(quote.split()) >= _MIN_SENTENCE_WORDS, len(overlap)

            best = max(passages_in_doc, key=score)
            index, quote, overlap = best
            if not overlap & remaining or (selected and len(quote.split()) < _MIN_SENTENCE_WORDS):
                break
            remaining -= overlap
            selected.append(best)
        for index, quote, _ in sorted(selected, key=passages_in_doc.index):
            page = chunks[index - 1].get("page_number")
            citation = f"[Source {index}, Page {page}]" if page is not None else f"[Source {index}]"
            answers.append(f"{quote} {citation}")
    return "\n\n".join(answers) or abstention
