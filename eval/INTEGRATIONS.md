# Integrations

pagegold needs only an ordered list of `{"document_id", "page"}` per question. Anything that can tell you which physical page each result came from can be evaluated. This page separates what has been **measured** in this repository from what is **compatible in principle**.

## Measured

| Implementation | How it differs | Export | Results |
| --- | --- | --- | --- |
| DocuMind application pipeline | Application chunker (800 characters, 100 overlap), SQLite lexical index, per-document retrieval with balancing; chunks mapped back to pages | [`scripts/export_retrieval.py`](../scripts/export_retrieval.py) (needs backend requirements) | v1 snapshot and v2 in [EXPERIMENTS.md](EXPERIMENTS.md) |
| BM25 | Independent word-level Okapi BM25 over whole pages, accent folding | [`retrievers/lexical.py bm25`](retrievers/lexical.py) | v2 dev and test |
| Character n-gram TF-IDF | Sub-word representation, cosine similarity; tolerant of inflection and accents | [`retrievers/lexical.py chargram`](retrievers/lexical.py) | v2 dev and test |

All three ran through the same contract and the same validation without evaluator changes. The two reference retrievers live outside the package and import only `pagegold.data` to obtain the retriever-visible view, so they cannot read labels.

Not measured: dense embedding retrievers, rerankers, DocuMind's PostgreSQL hybrid path, and any third-party framework. Each requires downloading packages or models, which was outside the approved scope for this work.

## Compatible in principle: framework adapters

[`pagegold.adapters`](pagegold/adapters.py) converts framework results without importing the framework:

```python
from pagegold.adapters import from_langchain, from_llamaindex, from_haystack, page_refs

refs = from_langchain(retriever.invoke(question), id_map={"/data/lease.pdf": "harbor-lease"})
refs = from_llamaindex(index.as_retriever(similarity_top_k=5).retrieve(question), id_map=...)
refs = from_haystack(pipeline.run({...})["retriever"]["documents"], id_map=...)
refs = page_refs(my_results, document_id=lambda r: r["doc"], page=lambda r: r["page_no"], page_base=1)
```

| Preset | Reads | Default page base |
| --- | --- | --- |
| `from_langchain` | `doc.metadata["source"]`, `doc.metadata["page"]` | 0 (PyPDF-style loaders number pages from 0) |
| `from_llamaindex` | `node.metadata["file_name"]`, `node.metadata["page_label"]`, `.score` | 1 |
| `from_haystack` | `doc.meta["file_path"]`, `doc.meta["page_number"]`, `.score` | 1 |

These defaults come from commonly documented loader behaviour and are **not verified against installed framework versions**. Metadata keys and page numbering depend on the loader, splitter and version you use; page labels such as `iv` are rejected rather than guessed. Check one result from your own pipeline, pass `document_key`, `page_key` or `page_base` explicitly, and keep `id_map` to translate file paths to dataset IDs. The adapters are unit-tested only with stand-in objects that mimic those attribute shapes.

A contributed integration test that installs a framework, indexes `examples/quickstart` and checks the adapter output would move a preset into the measured table.

## Writing your own export

```python
import json, sys
sys.path.insert(0, "eval")
from pagegold.data import load_dataset, make_run

dataset = load_dataset("eval/datasets/v2/dataset.json")
view = dataset.public_view("dev")            # documents and questions only
index = build_index(view["documents"])        # your system
rankings = {q["id"]: [(hit.doc_id, hit.page, hit.score) for hit in index.search(q["question"], q["document_ids"])]
            for q in view["queries"]}
json.dump(make_run(dataset, rankings, {"name": "mine"}, split="dev", scope="selected"), open("run.json", "w"))
```
