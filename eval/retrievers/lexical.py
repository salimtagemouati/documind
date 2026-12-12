"""Two reference retrievers that need nothing beyond the standard library.

* ``bm25``: Okapi BM25 over word tokens, one page per indexed unit.
* ``chargram``: TF-IDF cosine similarity over character n-grams.

Each retriever sees only the retriever-visible view of a split (documents and
questions); it never reads gold evidence. Ties are broken by document order and
page number so runs are reproducible. These are baselines for exercising the
evaluator, not tuned production systems.

    python3 eval/retrievers/lexical.py bm25 --dataset eval/datasets/v2/dataset.json --split dev --out run.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pagegold.data import load_dataset  # noqa: E402

STOPWORDS = set("""a an and are as at be by does do for from how in is it its of on or the to was were what when where
which who whom why with must may can de des du la le les un une et est à au aux en pour par que qui quel quelle quels
quelles sont dans sur ce cette il elle l d""".split())
WORD = re.compile(r"\w+", re.UNICODE)


def normalize(text: str, fold_accents: bool) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    if fold_accents:
        text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return text


def words(text: str, fold_accents: bool = True, stopwords: bool = False) -> list[str]:
    tokens = WORD.findall(normalize(text, fold_accents))
    return [t for t in tokens if not (stopwords and t in STOPWORDS)]


def chargrams(text: str, low: int, high: int, fold_accents: bool = True) -> list[str]:
    grams = []
    for token in WORD.findall(normalize(text, fold_accents)):
        padded = f" {token} "
        for n in range(low, high + 1):
            grams += [padded[i:i + n] for i in range(max(1, len(padded) - n + 1))]
    return grams


class BM25:
    def __init__(self, units, k1=1.2, b=0.75, fold_accents=True, stopwords=False):
        self.k1, self.b, self.fold, self.stop = k1, b, fold_accents, stopwords
        self.units = units
        self.tf = [Counter(words(text, fold_accents, stopwords)) for _, text in units]
        self.lengths = [sum(tf.values()) for tf in self.tf]
        self.avg = sum(self.lengths) / len(self.lengths)
        df = Counter(term for tf in self.tf for term in tf)
        n = len(units)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def scores(self, query):
        terms = words(query, self.fold, self.stop)
        out = []
        for tf, length in zip(self.tf, self.lengths):
            norm = self.k1 * (1 - self.b + self.b * length / self.avg)
            out.append(sum(self.idf.get(t, 0) * tf[t] * (self.k1 + 1) / (tf[t] + norm) for t in terms if t in tf))
        return out


class CharGram:
    def __init__(self, units, low=3, high=5, fold_accents=True):
        self.low, self.high, self.fold = low, high, fold_accents
        counts = [Counter(chargrams(text, low, high, fold_accents)) for _, text in units]
        n = len(units)
        df = Counter(g for c in counts for g in c)
        self.idf = {g: math.log((n + 1) / (d + 1)) + 1 for g, d in df.items()}
        self.vectors = [self._weigh(c) for c in counts]

    def _weigh(self, counts):
        vec = {g: (1 + math.log(c)) * self.idf.get(g, 0) for g, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {g: v / norm for g, v in vec.items()}

    def scores(self, query):
        q = self._weigh(Counter(chargrams(query, self.low, self.high, self.fold)))
        return [sum(w * vec.get(g, 0) for g, w in q.items()) for vec in self.vectors]


def retrieve(view: dict, method: str, top: int, scope: str = "selected", **options) -> dict:
    units, keys = [], []
    for doc in view["documents"]:
        for page in doc["pages"]:
            units.append((doc["id"], page["text"]))
            keys.append((doc["id"], page["page"]))
    model = BM25(units, **options) if method == "bm25" else CharGram(units, **options)
    order = {key: i for i, key in enumerate(keys)}
    rankings = {}
    for query in view["queries"]:
        scored = [(score, key) for score, key in zip(model.scores(query["question"]), keys)
                  if (scope == "corpus" or key[0] in query["document_ids"]) and score > 0]
        scored.sort(key=lambda item: (-item[0], order[item[1]]))
        rankings[query["id"]] = [{"document_id": d, "page": p, "score": round(s, 6)} for s, (d, p) in scored[:top]]
    return rankings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("method", choices=("bm25", "chargram"))
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--split", default="dev")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scope", choices=("selected", "corpus"), default="selected",
                        help="selected: rank only the query's documents (default); corpus: rank every page in the split")
    parser.add_argument("--top", type=int, default=10, help="results per query (default 10)")
    parser.add_argument("--name", help="run label (default: method name)")
    parser.add_argument("--no-fold-accents", action="store_true")
    parser.add_argument("--stopwords", action="store_true", help="bm25 only: drop a small English/French stopword list")
    parser.add_argument("--k1", type=float, default=1.2)
    parser.add_argument("--b", type=float, default=0.75)
    parser.add_argument("--ngram", default="3-5", help="chargram only: n-gram range, e.g. 3-5")
    args = parser.parse_args(argv)
    view = load_dataset(args.dataset).public_view(args.split)
    if args.method == "bm25":
        options = {"k1": args.k1, "b": args.b, "fold_accents": not args.no_fold_accents, "stopwords": args.stopwords}
    else:
        low, high = (int(x) for x in args.ngram.split("-"))
        options = {"low": low, "high": high, "fold_accents": not args.no_fold_accents}
    rankings = retrieve(view, args.method, args.top, args.scope, **options)
    run = {"dataset_sha256": view["dataset_sha256"], "split": args.split, "scope": args.scope,
           "run_metadata": {"name": args.name or args.method, "retriever": f"eval/retrievers/lexical.py {args.method}",
                            "unit": "page", "top": args.top, "options": options},
           "rankings": rankings}
    args.out.write_text(json.dumps(run, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
