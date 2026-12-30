"""Split text into passages and describe a document without a generation provider."""
import re
from collections import Counter

from app.schemas.schemas import EntityExtractionResult

_STOP = set("""
a an the and or for of in on by with to from at as is be are was were been
has have had do does did can could would should what which who when where
how why long much many this that these those it its about across between
document documents agreement agreements appear please tell me according
""".split())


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
