# Retrieval experiment log

Chronological record of every retrieval experiment run against `documind-retrieval-v2`, including the ones that did not help. Dataset SHA-256 `dcfab1b8c451dd6eab0fcea4fadba220e526eb84117801a37e3f26dd6acf3ad6`. Primary comparison metric: nDCG@3. All runs are deterministic and reproducible from the commands in [README.md](README.md#reproduce-the-v2-results).

## 1. Development split (44 cases, 40 with gold pages)

Run on 2026-12-12 with `python3 eval/retrievers/benchmark.py --split dev --out eval/results/v2/dev --extra documind-sqlite=...`. Full tables: [results/v2/dev/summary.md](results/v2/dev/summary.md).

| Configuration | Scope | Recall@3 | MRR@3 | nDCG@3 | Decision |
| --- | --- | ---: | ---: | ---: | --- |
| BM25 k1=1.2 b=0.75, accent folding | selected | 1.0000 | 0.9000 | 0.9202 | **Frozen as baseline** (textbook defaults) |
| same | corpus | 0.8875 | 0.8500 | 0.8386 | |
| BM25 + English/French stopword list | selected | 0.8875 | 0.8625 | 0.8534 | Rejected: removing stopwords left some pages with no matching term, so they dropped out of the ranking entirely |
| BM25 without accent folding | selected | 0.9750 | 0.8875 | 0.9044 | Rejected: lost a French evidence page |
| BM25 b=0.3 | selected | 1.0000 | 0.9000 | 0.9222 | Not adopted: +0.002 comes from one case; treated as noise |
| Character 3–5-gram TF-IDF | selected | 1.0000 | 0.9125 | 0.9294 | |
| Character 2–4-gram TF-IDF | selected | 1.0000 | 0.9250 | 0.9386 | **Frozen** (best development nDCG@3 in both scopes) |
| same | corpus | 0.9500 | 0.8750 | 0.8792 | |
| Character 4–6-gram TF-IDF | selected | 1.0000 | 0.8875 | 0.9109 | Rejected |
| DocuMind application SQLite pipeline (unchanged) | selected | 0.9500 | 0.8167 | 0.8543 | **Frozen** as the application under test; not tuned |

Observations on development data only:

- **Scoped retrieval saturates.** Most v2 documents have two or three pages, so with `--scope selected` every page-level retriever reaches Recall@5 = 1.0 on short documents. Only the two 30-page manuals and rank-sensitive metrics discriminate. `--scope corpus` was added to the evaluator so the same labels also measure open search over all 44 pages of a split.
- **The application loses cross-lingual evidence.** Compared with BM25 (`pagegold compare`, K=3), the SQLite pipeline newly misses the gold page for `d-multi-03` (French question, English lease) and `d-multi-05` (English question, French rules), and ranks the gold page lower in eight cases (numerical, table, paraphrase). It improves two cases. Paired sign test p = 0.11; bootstrap 95% interval of mean ΔnDCG@3 [−0.131, −0.012]. Forty cases are too few for a general conclusion.
- No configuration was changed after looking at these cases individually other than the parameter sweep above.

### Freeze record

At 2026-12-12T16:58:05Z, before any held-out (`test`) scoring, the following were frozen: `bm25` and `chargram-2-4` as defined in `eval/retrievers/benchmark.py`, and the application pipeline as exported by `scripts/export_retrieval.py`. SHA-256 of `eval/retrievers/lexical.py` `59d707587b8b184d7ad011fa08ccc82da54922f9c79471a94bb2a6edbb59c905`; of `scripts/export_retrieval.py` `57287efe6bdf936b0e0edf28a83448fc5fe0bb9cea8cb351514a29f5f5e58a3a`. The held-out split is scored once with exactly these three; the other configurations are not run on it.

## 2. Held-out split (44 cases, 40 with gold pages), scored once

Run on 2026-12-12 after the freeze above, with `--allow-heldout`. Tables: [results/v2/test/summary.md](results/v2/test/summary.md); paired comparisons: `results/v2/test/compare-*.md`.

| Configuration | Scope | Recall@3 | MRR@3 | nDCG@3 | Development nDCG@3 |
| --- | --- | ---: | ---: | ---: | ---: |
| BM25 | selected | 0.9250 | 0.8875 | 0.8989 | 0.9202 |
| Character 2–4-gram TF-IDF | selected | 0.9875 | 0.9417 | 0.9449 | 0.9386 |
| DocuMind application SQLite pipeline | selected | 0.8750 | 0.8375 | 0.8504 | 0.8543 |
| BM25 | corpus | 0.8750 | 0.8333 | 0.8472 | 0.8386 |
| Character 2–4-gram TF-IDF | corpus | 0.8875 | 0.8625 | 0.8622 | 0.8792 |

Paired comparisons at K=3 (40 answerable cases):

| Baseline → candidate | ΔRecall | ΔnDCG | Improved / degraded | Sign test p | Bootstrap 95% CI of ΔnDCG |
| --- | ---: | ---: | --- | ---: | --- |
| BM25 → application (selected) | −0.0500 | −0.0484 | 0 / 4 | 0.125 | [−0.103, −0.008] |
| BM25 → char 2–4 (selected) | +0.0625 | +0.0460 | 5 / 2 | 0.453 | [−0.007, +0.101] |
| BM25 → char 2–4 (corpus) | +0.0125 | +0.0150 | 3 / 2 | 1.000 | [−0.032, +0.066] |

What held up and what did not:

- **Replicated:** the application pipeline again lost cross-lingual evidence (`t-multi-02`, `t-multi-05`: English questions about the French charter) and again ranked below BM25 overall. The same failure mode on independent documents makes it a credible defect rather than a development artefact. Neither split is large enough for a significance claim.
- **Not established:** character n-grams looked better than BM25 in development and again in the held-out selected scope, but the corpus-scope gain shrank to +0.015 nDCG@3 with an interval spanning zero. Do not cite it as an improvement.
- **BM25 failure modes on held-out data:** vocabulary mismatch (`t-para-02` "pays a bill late" vs "Overdue amounts accrue interest"; `t-para-04` "produce at most" vs "combined capacity") and a numeric question whose table page shares no query terms (`t-num-01`). These return zero matching terms, so BM25 returns no gold page at all, not merely a low rank.
- **Unanswerable questions still retrieve pages** (two to five per question in BM25, selected scope). This is expected for retrieval and is why answer-level abstention must be judged separately.

The held-out split must not now be used to choose between these configurations. A new held-out split is needed for any further tuning claim.
