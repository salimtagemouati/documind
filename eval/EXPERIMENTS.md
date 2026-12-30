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

## 3. Why the SQLite ranking loses, and retrieval for private mode (development split only)

Run on 2026-12-29 on `documind-retrieval-v2`, split `dev`, 44 cases, 40 with gold pages, selected scope and K=3 unless stated. The `test` split was not read or scored. No comparison below is significant on 40 cases; intervals are bootstrap 95% intervals of the mean ΔnDCG@3.

### 3a. Ablation of the SQLite rules

`python3 eval/retrievers/ablation.py --out eval/results/v2/dev-ablation`. The page-level re-implementation of the application rules scores exactly like the committed application run, and with all rules switched it scores like the frozen BM25. Table with every case ID: [results/v2/dev-ablation/ablation.md](results/v2/dev-ablation/ablation.md).

| Rules | Recall@3 | MRR@3 | nDCG@3 | Better / worse than the application |
| --- | ---: | ---: | ---: | --- |
| Application: share of distinct question words longer than two letters | 0.9500 | 0.8167 | 0.8543 | |
| only accent folding | 0.9500 | 0.8167 | 0.8543 | 0 / 0 |
| only keeping short words | 0.9500 | 0.8042 | 0.8451 | 1 / 3 |
| only inverse page frequency | 0.9500 | 0.8625 | 0.8814 | 5 / 0 |
| only term frequency with length normalization | 0.9500 | 0.8708 | 0.8874 | 5 / 1 |
| only ranking selected documents together | 0.9500 | 0.8167 | 0.8523 | 0 / 1 |
| folding + short words | 0.9750 | 0.8125 | 0.8576 | 2 / 3 |
| folding + short words + inverse page frequency | 1.0000 | 0.8792 | 0.9064 | 6 / 0 |
| the above + term frequency | 1.0000 | 0.9000 | 0.9222 | 8 / 1 |
| all five (equals BM25) | 1.0000 | 0.9000 | 0.9202 | 8 / 2 |

- **Equal word weights are the main cause.** Every matching word counts the same, so "the" and "deposit" are worth as much as each other, many pages tie, and ties go to the earlier page. Weighting by rarity fixes five cases and breaks none.
- **The two missing pages are cross-lingual** (`d-multi-03`, `d-multi-05`), and BM25 finds them by coincidence. After folding, the French "à" equals the English "a", and "la" occurs in the name La Verrière; those are the only words the question and the gold page share. In a three-page document any shared word is enough for the top 3. This is not cross-lingual matching and should not be counted on; it is the case for embeddings. Keeping short words without weighting them makes other cases worse.
- **Balancing documents is not a cause.** Removing it does not help.
- **Character n-grams** beat BM25 in selected scope on `d-multi-01`, `d-multi-03` and `d-single-05` and lose `d-multi-04` (ΔnDCG@3 +0.0185 [−0.0185, +0.0554]). They match parts of words, so related forms and French/English cognates count. In corpus scope the difference is +0.0406 [−0.0092, +0.0906].

### 3b. BM25 inside the SQLite pipeline: proposed, not adopted

One-off run of the unchanged application pipeline with only the ranking function replaced by BM25 (k1=1.2, b=0.75, accent folding, statistics of the selected document). The committed snapshot and `rag_service.py` keep the current SQLite ranking until this is decided.

| Dataset, K | Application | With BM25 | Gained | Lost |
| --- | ---: | ---: | --- | --- |
| v2 dev, nDCG@3 | 0.8543 | 0.9132 | `d-ambig-03`, `d-multi-03`, `d-multi-05`, `d-num-02`, `d-para-02`, `d-para-05`, `d-table-04` | `d-multi-01`, `d-num-01` |
| v2 dev, Recall@3 | 0.9500 | 1.0000 | gold page newly found: `d-multi-03`, `d-multi-05` | none newly missing |
| v1 dev, nDCG@2 | 0.9379 | 0.9730 | `cedar-04`, `delta-04`, `delta-07` | `cedar-03` |

v2 ΔnDCG@3 +0.0589 [+0.0057, +0.1220], sign test p = 0.18. The two newly found pages are the coincidental matches described in 3a, so the credible gain is the better order of the other five cases against two losses.

### 3c. PostgreSQL keyword search

Runs in [results/v2/dev-private](results/v2/dev-private). `documind-private-bm25` reproduces with `backend/.venv/bin/python scripts/check_private_retrieval.py --export-dev eval/results/v2/dev-private` (needs Docker).

| Configuration | Recall@3 | MRR@3 | nDCG@3 | Decision |
| --- | ---: | ---: | ---: | --- |
| `english` + `plainto_tsquery` (keyword half of cloud mode) | 0.1500 | 0.1500 | 0.1500 | Rejected for private mode: every word must occur, so most questions match nothing. Unchanged in cloud mode, where embeddings carry the ranking |
| Bilingual BM25 (`lexical_search.py`) | 1.0000 | 0.8958 | 0.9189 | **Used in private mode** |

Against the SQLite pipeline, bilingual BM25 improves eight cases and degrades `d-multi-04` and `d-num-01` (ΔnDCG@3 +0.0646 [+0.0104, +0.1253]). Against the frozen page-level BM25 it is level: three better, three worse. Stemming and the number, date and elision rules were written from their specification and not tuned on these cases, and this dataset does not show a benefit from them.

### 3d. Dense and hybrid retrieval

Measured on 2026-12-29 through LM Studio 0.4.32 with two models: `text-embedding-qwen3-embedding-0.6b` (Q8_0, 1,024 dimensions, with its documented query instruction) and `text-embedding-nomic-embed-text-v1.5` (768 dimensions, **without** its recommended prefixes, so possibly understated). Runs: [dev-dense](results/v2/dev-dense), [dev-dense-nomic](results/v2/dev-dense-nomic), [dev-private](results/v2/dev-private), [dev-private-nomic](results/v2/dev-private-nomic).

| Configuration, K=3 | Selected: Recall / MRR / nDCG | Corpus: Recall / MRR / nDCG |
| --- | --- | --- |
| Qwen alone (reference) | 0.9875 / 0.8208 / 0.8658 | 0.9250 / 0.7833 / 0.8165 |
| Nomic alone (reference) | 0.9875 / 0.8583 / 0.8887 | 0.8750 / 0.8083 / 0.8176 |
| Qwen + BM25, RRF (reference) | 0.9875 / 0.8250 / 0.8678 | 0.9375 / 0.8167 / 0.8407 |
| Nomic + BM25, RRF (reference) | 0.9875 / 0.8625 / 0.8920 | 0.9125 / 0.8333 / 0.8431 |
| Private application, keywords only | 1.0000 / 0.8958 / 0.9189 | not run |
| Private application, keywords + Qwen | 1.0000 / 0.8958 / 0.9189 | not run |
| Private application, keywords + Nomic | 1.0000 / 0.8958 / 0.9189 | not run |

- **Qwen is not better than Nomic here.** Selected scope: improved `d-multi-05` and `d-para-02`; degraded `d-cross-02`, `d-para-04`, `d-single-05` and `d-table-03`; ΔnDCG@3 −0.0228 [−0.0643, +0.0125], sign test p = 0.69. On the five multilingual cases nDCG is 0.7786 against 0.7524.
- **The application rows are identical for all 40 cases**, although 17 rankings changed. Most documents have two or three pages, so the two searches usually disagree by one swap and RRF gives both pages the same score. The application then keeps the keyword order; the reference retriever keeps the dense order. This dataset cannot show whether embeddings help the application. That needs longer documents and questions sharing no words with their answer.
- Embeddings stay enabled at about 60 ms per question including keyword search. They did not lower the result; that is not evidence of a benefit.

### 3e. Duplicates, overlapping passages, repeated headers: not implemented

The development documents have no duplicate page, no line repeated across pages, and no page long enough to be split into overlapping chunks. A benefit cannot be measured on them, so nothing was added.

## 4. Long documents: documind-retrieval-v3

Dataset SHA-256 `a38bf8ae9fa2fe4df225258305f27cb3ed61f442996e825f8073114a5b005de5`: 12 fictional documents of 11 to 84 pages, 120 questions, labels unreviewed. It was committed (`09de26a`) before any retriever was run on it. See [its README](datasets/v3/README.md).

### 4a. Development (60 questions, 55 with evidence), 2026-12-29

Selected scope, K=3. Every run and the category table: [results/v3/dev/comparison.md](results/v3/dev/comparison.md).

| Configuration | Recall@3 | nDCG@3 | Better / worse than private keywords |
| --- | ---: | ---: | --- |
| SQLite demo | 0.5182 | 0.4495 | 5 / 16 |
| Private application, keywords only | 0.6545 | 0.5534 | reference |
| BM25 (reference) | 0.6545 | 0.5906 | 10 / 7 |
| Character TF-IDF (reference) | 0.6818 | 0.6198 | 12 / 10 |
| Nomic alone, no prefixes | 0.7545 | 0.7091 | 22 / 8 |
| Nomic alone, documented prefixes | 0.7727 | 0.7534 | 20 / 1 |
| Qwen alone | 0.8455 | 0.7860 | 26 / 8 |
| Private application, keywords + Nomic | 0.6909 | 0.6410 | 12 / 1 |
| Private application, keywords + Qwen | 0.7182 | 0.6627 | 14 / 0 |

- **Long documents change the conclusion of 3d.** Embeddings had no effect on two- and three-page documents. Here they help every pipeline, mostly on paraphrases (Qwen alone 0.75, private keywords 0.18) and questions in the other language (0.73 against 0.16).
- **Fusion gives part of that back.** Keywords + Qwen is below Qwen alone in the reference retrievers (0.7121 against 0.7860), because plain RRF lets a poor keyword ranking count as much as a good dense one.
- **Qwen alone is worst where wording matters**: clauses changed by a later document (0.56) and conflicting documents (0.44), against 1.00 and 0.83 for the private application. Those rows have four questions each.
- Tables of contents are a real distractor: Qwen puts one first in 10 of 55 questions, BM25 in 7, the private application with Qwen in 1.
- Nomic's documented prefixes matter (0.7534 against 0.7091). The application does not send them.

### 4b. Who should win an RRF tie?

`retrievers/fusion.py`, BM25 with Qwen, nDCG@3, selected scope:

| Rule | v3 dev, long documents | v2 dev, short documents |
| --- | ---: | ---: |
| Ties to keywords (the application) | 0.7028 | 0.9161 |
| Ties to embeddings | 0.7121 | 0.8678 |
| Embeddings weighted x2 | 0.7461 | 0.8678 |
| Embeddings weighted x3 | 0.7737 | 0.8678 |

An exact tie reaches the first places in 6 of 55 questions on long documents and 19 of 40 on short ones. On long documents the tie rule moves nDCG by 0.01, with two questions better and one worse. On short documents it decides the result, and keywords should win. **Ties therefore stay with keywords.** Weight is the stronger lever, but it helps long documents about as much as it hurts short ones, so it is not adopted on this evidence.

### Freeze record, 2026-12-29, before scoring `heldout`

Configurations, all as run on development and with no change afterwards: SQLite demo; private application with keywords only, with Nomic and with Qwen; `bm25`; `chargram-3-5`; dense and hybrid Qwen; dense and hybrid Nomic, with and without prefixes; and the rules "ties to embeddings" and "embeddings x2" for Qwen and prefixed Nomic. Main measure: nDCG@3, selected scope, with a two-sided sign test.

Expected, and what would contradict it:

1. Private keywords + Qwen beats private keywords only. Contradicted if fewer questions improve than degrade.
2. Qwen alone beats prefixed Nomic alone on questions in the other language.
3. "Embeddings x2" beats plain RRF for both models.

Decision fixed in advance: **the application's ranking does not change in this pull request, whatever the result.** Expectation 3 is known to fail on short documents, so a weight would need a rule for document length, and that needs its own development data. Prefixes for Nomic are not added either, because the owner chose Qwen. The held-out split is spent for these configurations after this run.

### 4c. Held-out split (60 questions, 55 with evidence), scored once, 2026-12-29

Commit `8cb4a28` holds the freeze. Selected scope, K=3. Full table: [results/v3/heldout/comparison.md](results/v3/heldout/comparison.md).

| Configuration | nDCG@3, dev | Recall@3, held-out | nDCG@3, held-out | Better / worse, p (held-out) |
| --- | ---: | ---: | ---: | --- |
| SQLite demo | 0.4495 | 0.5182 | 0.4562 | 5 / 13, 0.10 |
| Private application, keywords only | 0.5534 | 0.6182 | 0.5565 | reference |
| BM25 (reference) | 0.5906 | 0.5727 | 0.5424 | 9 / 6, 0.61 |
| Character TF-IDF (reference) | 0.6198 | 0.6545 | 0.6330 | 11 / 5, 0.21 |
| Nomic alone, no prefixes | 0.7091 | 0.5909 | 0.5772 | 16 / 15, 1.00 |
| Nomic alone, documented prefixes | 0.7534 | 0.7091 | 0.6787 | 22 / 12, 0.12 |
| Qwen alone | 0.7860 | 0.7545 | 0.7028 | 20 / 13, 0.30 |
| BM25 + Nomic with prefixes | 0.7162 | 0.7091 | 0.6712 | 19 / 8, 0.05 |
| BM25 + Qwen | 0.7121 | 0.7273 | 0.6494 | 19 / 7, 0.03 |
| Private application, keywords + Nomic | 0.6410 | 0.6455 | 0.5788 | 11 / 8, 0.65 |
| **Private application, keywords + Qwen (the default)** | 0.6627 | 0.6909 | **0.6233** | 10 / 2, 0.04 |

The p-values are not corrected for ten comparisons. After such a correction none of them would be significant, so read them as direction and size, not as proof.

Against the expectations:

1. **Held.** Qwen embeddings improve the application's search: 10 questions better, 2 worse.
2. **Held, weakly.** On questions in the other language Qwen scores 0.66 and prefixed Nomic 0.47, on seven questions.
3. **Failed for Nomic.** "Embeddings x2" gave Qwen 8 better and 3 worse (0.6715 against 0.6468), but Nomic 4 better and 7 worse (0.6555 against 0.6688). On development it was better for both. It would have been a mistake to adopt it.

Regressions and weak points:

- Almost every configuration with embeddings lost 0.03 to 0.13 from development to held-out. The keyword searches moved less.
- The application with Qwen finds the page in the first three for about 7 in 10 questions. **Paraphrases are still its weakest case: 0.17**, against 0.42 for Qwen alone. Fusion with keywords is what loses them.
- With Qwen, amended clauses fell from 0.83 to 0.73 (four questions).
- Character TF-IDF beat BM25 on both splits. It needs no model.

Ties to embeddings instead of keywords: 3 better, 2 worse with Qwen. Tie-breaking is not what limits long documents.

This split is spent for these configurations. Changing the fusion for long documents needs new development data and a new held-out set.
