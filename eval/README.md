# pagegold

Evaluate a retriever by the pages it returns. pagegold scores ordered `(document, page)` results against gold evidence pages, compares a baseline run with a candidate run, and fails CI when retrieval regresses. It is pure Python 3.10+ with no dependencies, no model calls and no network access.

It measures **retrieval only**. A retriever that finds every supporting page can still feed a generator that answers wrongly; pagegold never claims otherwise.

Release candidate `0.1.0rc1`, developed inside [DocuMind](../README.md). Not yet published to PyPI.

## Five-minute quickstart

From a clone, nothing to install:

```sh
cd eval
python3 -m pagegold score examples/quickstart/baseline.json --dataset examples/quickstart/dataset.json -k 2
python3 -m pagegold compare examples/quickstart/baseline.json examples/quickstart/candidate.json \
  --dataset examples/quickstart/dataset.json -k 2 --fail-on-newly-missing
echo "exit code: $?"   # 1: the candidate lost a supporting page
```

The comparison prints which questions degraded, which gold pages fell out of the top K and how their ranks moved:

```text
**Gate: FAIL.** Baseline `baseline` → candidate `candidate`.
- 1 gold page(s) newly missing from the top 2: remote
| Case | Status | ΔRecall | ΔRR | ΔnDCG | Newly missing | Newly found | Gold rank changes |
| expenses | degraded | +0.0000 | -0.5000 | -0.3691 | — | — | handbook p2: 1→2 |
| remote | degraded | -0.5000 | +0.0000 | -0.3869 | security p1 | — | security p1: 2→3 |
```

Or install the command from the checkout into a virtual environment: `pip install ./eval`, then use `pagegold` instead of `python3 -m pagegold`.

## Evaluate your own retriever

1. **Get the questions without the answers.** `python3 -m pagegold queries --dataset datasets/v2/dataset.json --split dev > view.json` prints the documents and questions only. Index those documents, and give your retriever nothing else: gold pages, categories and expected answers stay with the evaluator.
2. **Write a run.** For every question, record the ordered pages your system returned:

   ```json
   {"dataset_sha256": "<sha256 of the dataset file>", "split": "dev",
    "run_metadata": {"name": "my-retriever", "chunk_size": 512},
    "rankings": {"d-single-01": [{"document_id": "harbor-lease", "page": 2, "score": 11.3},
                                 {"document_id": "harbor-lease", "page": 1, "score": 4.0}],
                 "d-none-01": []}}
   ```

   Keep duplicates when several chunks come from one page: they occupy ranks but earn credit once. Use `[]` for no results. `score` is optional; when present, pagegold flags ties whose order could change a metric. If you use LangChain, LlamaIndex or Haystack, [`pagegold.adapters`](INTEGRATIONS.md) converts their results.
3. **Score and compare.** `python3 -m pagegold score run.json --dataset datasets/v2/dataset.json -k 3`. Then compare against your previous run with `compare`, and add thresholds to make it a gate.

The full contract is in [FORMAT.md](FORMAT.md); metric definitions and limitations are in [METRICS.md](METRICS.md).

## Commands

| Command | Purpose |
| --- | --- |
| `pagegold score RUN --dataset D [-k 5] [--split S] [--scope selected\|corpus] [--format markdown\|json] [--json-out F] [--markdown-out F] [--allow-heldout]` | Score one run: means, per-category breakdown, per-question ranked and missing pages. |
| `pagegold compare BASE CAND --dataset D [same options] [--primary ndcg] [--max-mean-drop METRIC=X]... [--max-degraded N] [--fail-on-newly-missing]` | Paired comparison and regression gate. |
| `pagegold validate --dataset D [--run R] [--split S] [--scope S]` | Check a dataset, and optionally a run, and list every problem at once. |
| `pagegold queries --dataset D [--split S]` | Print the retriever-visible view of a split. |
| `pagegold review-export` / `review-summarize` | Independent human review of evidence labels; see [REVIEW.md](REVIEW.md). |

* `--split` defaults to the split the run declares, otherwise `dev`. Any other split is treated as held out and is refused without `--allow-heldout`.
* `--scope selected` (default) accepts only pages from each question's `document_ids`, as in per-document chat. `--scope corpus` accepts any page of the split, as in open search.
* Exit codes: `0` success, `1` regression gate failed, `2` invalid input (message on stderr, no traceback).

## Use it in CI

```yaml
- name: Retrieval regression gate
  run: |
    python my_retriever.py --dataset eval/datasets/v2/dataset.json --split dev --out candidate.json
    python -m pagegold compare baseline-run.json candidate.json --dataset eval/datasets/v2/dataset.json -k 3 \
      --max-mean-drop recall=0 --max-mean-drop ndcg=0.01 --fail-on-newly-missing \
      --markdown-out "$GITHUB_STEP_SUMMARY" --json-out retrieval-comparison.json
```

A complete workflow is in [examples/github-actions.yml](examples/github-actions.yml). Commit the baseline run; update it only in a reviewed change that explains each gained and lost case.

## Benchmarks in this repository

| Dataset | Content | Status |
| --- | --- | --- |
| [`datasets/v2`](datasets/v2/README.md) `documind-retrieval-v2` | 14 fictional English and French documents, 88 pages, 88 questions across 11 categories, `dev` and held-out `test` split by document, evidence quotes verified on the page | Labels AI-drafted, **not independently reviewed** |
| [`datasets/v1`](datasets/v1/README.md) `documind-synthetic-v1` | 8 short fictional documents, 64 questions | Frozen; labels author-supplied, not independently reviewed |

### Reproduce the v2 results

```sh
python3 eval/retrievers/benchmark.py --split dev --out eval/results/v2/dev \
  --extra documind-sqlite=eval/results/v2/dev/documind-sqlite.selected.json
# Application pipeline (needs backend requirements):
backend/.venv/bin/python scripts/export_retrieval.py /tmp/app-dev.json --dataset eval/datasets/v2/dataset.json
```

Results, the configuration freeze and the single held-out run are recorded in [EXPERIMENTS.md](EXPERIMENTS.md), including experiments that did not help. Measured on development data at K=3: BM25 nDCG 0.9202, character n-gram TF-IDF 0.9386, DocuMind's SQLite pipeline 0.8543. These are tiny fictional corpora; the numbers exercise the tooling and expose failure modes, not general retrieval quality.

### DocuMind v1 regression check

CI replays the application's v1 rankings and requires them to match the reviewed snapshot byte for byte:

```sh
backend/.venv/bin/python scripts/export_retrieval.py /tmp/documind-pages.json
python3 eval/score_pages.py /tmp/documind-pages.json -k 2
diff -u eval/examples/sqlite-dev.json /tmp/documind-pages.json
```

`score_pages.py` is kept for compatibility and delegates to pagegold with the historical defaults. Its JSON report changed shape in 0.1.0rc1 (see [CHANGELOG](../CHANGELOG.md)).

## Tests

```sh
python3 -m unittest discover -s eval/tests -t eval/tests
```

Includes an exhaustive check of every ranking of length ≤ 5 over a four-page universe (122,850 combinations) against an independent reference formulation, seeded property tests, validation and CLI tests.

## Contributing

Useful contributions, roughly in order of value: independent review of v2 evidence labels ([REVIEW.md](REVIEW.md)); a run from a retriever we have not measured, with its export script; redistributable real-world documents with provenance for a v3; verified framework adapters with an installed-framework test. See [CONTRIBUTING.md](../CONTRIBUTING.md).
