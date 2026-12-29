"""Dense and hybrid reference retrievers over a local OpenAI-compatible embeddings endpoint.

* ``dense``: cosine similarity of one vector per page.
* ``hybrid``: reciprocal rank fusion (k = 60) of ``dense`` and the frozen BM25 baseline.

Standard library only. Vectors are kept in a cache file with the model identifier and the
dimensions, so a finished run reproduces without a model or a network. A cache belongs to one
model and one query instruction; asking for another one is an error, not a mixture.

    python3 eval/retrievers/dense.py --model MODEL --cache vectors.json --out DIR   # fills the cache
    python3 eval/retrievers/dense.py --cache vectors.json --out DIR                 # offline
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import sys
import urllib.error
import urllib.request
from array import array
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from benchmark import CONFIGS, DATASET, write_summary  # noqa: E402
from lexical import retrieve  # noqa: E402
from pagegold.data import load_dataset  # noqa: E402

RRF_K = 60
BATCH = 16
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# prompts.query in config_sentence_transformers.json of Qwen/Qwen3-Embedding-0.6B; passages take none.
QWEN3_QUERY = "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def encode(vector) -> str:
    values = array("f", vector)
    if sys.byteorder == "big":
        values.byteswap()
    return base64.b64encode(values.tobytes()).decode("ascii")


def decode(text: str) -> list[float]:
    values = array("f", base64.b64decode(text))
    if sys.byteorder == "big":
        values.byteswap()
    norm = math.sqrt(sum(v * v for v in values))
    if not norm or not math.isfinite(norm):
        raise ValueError("zero or non-finite vector")
    return [v / norm for v in values]


def request_vectors(base_url: str, model: str, texts: list[str]) -> list[list[float]]:
    if urlsplit(base_url).hostname not in LOCAL_HOSTS:
        raise SystemExit("dense.py: only a local endpoint is allowed")
    request = urllib.request.Request(
        base_url.rstrip("/") + "/embeddings", headers={"Content-Type": "application/json"},
        data=json.dumps({"model": model, "input": texts, "encoding_format": "float"}).encode("utf-8"))
    # No proxy: the environment must not send the texts anywhere else.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=300) as response:
            body = json.load(response)
    except (urllib.error.URLError, OSError) as exc:
        raise SystemExit(f"dense.py: the embeddings endpoint failed: {exc}") from exc
    if body.get("model", model) != model:
        raise SystemExit(f"dense.py: asked for {model} but {body['model']} answered")
    data = sorted(body["data"], key=lambda item: item["index"])
    if len(data) != len(texts):
        raise SystemExit("dense.py: the endpoint returned the wrong number of vectors")
    return [item["embedding"] for item in data]


def open_cache(path: Path, model: str | None, instruction: str | None, passage: str = "") -> dict:
    """Read or start a cache, refusing one that was made with something else."""
    cache = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if cache is None:
        if not model:
            raise SystemExit("dense.py: the cache does not exist; pass --model to create it")
        if instruction is None:
            instruction = QWEN3_QUERY if "qwen3-embedding" in model.lower() else ""
        cache = {"model": model, "dimensions": None, "query_instruction": instruction, "vectors": {}}
        if passage:
            cache["passage_instruction"] = passage
    if model and model != cache["model"] or instruction is not None and instruction != cache["query_instruction"] \
            or passage and passage != cache.get("passage_instruction", ""):
        raise SystemExit("dense.py: the cache belongs to another model or instruction; use another --cache file")
    return cache


def fill(cache: dict, path: Path, texts: list[str], base_url: str) -> None:
    """Embed only the texts the cache lacks. With a complete cache no model is contacted."""
    missing = [t for t in dict.fromkeys(texts) if digest(t) not in cache["vectors"]]
    for start in range(0, len(missing), BATCH):
        batch = missing[start:start + BATCH]
        for text, vector in zip(batch, request_vectors(base_url, cache["model"], batch)):
            cache["dimensions"] = cache["dimensions"] or len(vector)
            if len(vector) != cache["dimensions"]:
                raise SystemExit("dense.py: the endpoint changed the number of dimensions")
            decode(encode(vector))
            cache["vectors"][digest(text)] = encode(vector)
    if missing:
        cache["vectors"] = dict(sorted(cache["vectors"].items()))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, indent=1) + "\n", encoding="utf-8")


def fuse(*rankings: list[dict]) -> list[dict]:
    """Reciprocal rank fusion. Ties keep the order in which pages are first seen."""
    scores: dict[tuple, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            key = (item["document_id"], item["page"])
            scores[key] = scores.get(key, 0.0) + 1 / (RRF_K + rank)
    return [{"document_id": d, "page": p, "score": round(s, 6)}
            for (d, p), s in sorted(scores.items(), key=lambda item: -item[1])]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--split", default="dev")
    parser.add_argument("--allow-heldout", action="store_true")
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--model", help="identifier from GET /v1/models; not needed with a complete cache")
    parser.add_argument("--query-instruction", help="text placed before each question "
                        "(default: the documented one for Qwen3-Embedding, otherwise none)")
    parser.add_argument("--passage-instruction", default="", help="text placed before each page (default: none)")
    parser.add_argument("--base-url", default="http://localhost:1234/v1")
    parser.add_argument("--name", default="", help="suffix for the run names")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.split != "dev" and not args.allow_heldout:
        raise SystemExit(f"dense.py: split '{args.split}' is held out; pass --allow-heldout to score it once")
    dataset = load_dataset(args.dataset)
    view = dataset.public_view(args.split)
    pages = [(doc["id"], page["page"], page["text"]) for doc in view["documents"] for page in doc["pages"]]
    cache = open_cache(args.cache, args.model, args.query_instruction, args.passage_instruction)
    prefix = cache.get("passage_instruction", "")
    questions = {q["id"]: cache["query_instruction"] + q["question"] for q in view["queries"]}
    fill(cache, args.cache, [prefix + text for _, _, text in pages] + list(questions.values()), args.base_url)
    vector = {key: decode(value) for key, value in cache["vectors"].items()}
    page_vectors = [(doc, page, vector[digest(prefix + text)]) for doc, page, text in pages]
    method, options = CONFIGS["bm25"]
    args.out.mkdir(parents=True, exist_ok=True)
    runs = []
    for scope in ("selected", "corpus"):
        lexical = retrieve(view, method, len(pages), scope, **options)
        dense, hybrid = {}, {}
        for query in view["queries"]:
            asked = vector[digest(questions[query["id"]])]
            scored = [(-sum(a * b for a, b in zip(asked, v)), order, doc, page)
                      for order, (doc, page, v) in enumerate(page_vectors)
                      if scope == "corpus" or doc in query["document_ids"]]
            ranking = [{"document_id": d, "page": p, "score": round(-s, 6)} for s, _, d, p in sorted(scored)]
            dense[query["id"]] = ranking[:args.top]
            hybrid[query["id"]] = fuse(ranking, lexical[query["id"]])[:args.top]
        for name, rankings in (("dense" + args.name, dense), ("hybrid-bm25" + args.name, hybrid)):
            run = {"dataset_sha256": dataset.sha256, "split": args.split, "scope": scope, "run_metadata": {
                "name": name, "retriever": "eval/retrievers/dense.py", "unit": "page", "top": args.top,
                "model": cache["model"], "dimensions": cache["dimensions"], "options": {
                    "query_instruction": cache["query_instruction"], "similarity": "cosine",
                    **({"passage_instruction": prefix} if prefix else {}),
                    **({"fusion": f"RRF k={RRF_K}", "lexical": options} if name.startswith("hybrid") else {})}},
                   "rankings": rankings}
            (args.out / f"{name}.{scope}.json").write_text(
                json.dumps(run, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            runs.append((name, scope, run))
    print(f"Model {cache['model']}, {cache['dimensions']} dimensions")
    write_summary(dataset, runs, args.split, args.allow_heldout, args.out)


if __name__ == "__main__":
    main()
