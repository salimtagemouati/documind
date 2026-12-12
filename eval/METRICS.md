# Metric definitions and limitations

For one question, let *R* be the submitted ranking (ordered, possibly with repeated pages), *G* the non-empty set of gold pages and *K* the cutoff. Walk the first *K* positions of *R*; position *i* is a **credited hit** if its page is in *G* and has not appeared earlier in *R*. Let *H* be the set of credited ranks.

| Metric | Definition | Notes |
| --- | --- | --- |
| Precision@K | \|H\| / K | Divides by K even when fewer than K results were returned, so short lists are not rewarded. |
| Recall@K | \|H\| / \|G\| | Cannot reach 1 when \|G\| > K; reports count those questions. |
| Success@K | 1 if \|H\| > 0 else 0 | Also called hit rate. |
| Complete@K | 1 if \|H\| = \|G\| else 0 | All evidence found. Matters for comparisons and contradictions, which need every page. |
| RR@K (mean: MRR) | 1 / min(H), or 0 | Truncated at K. |
| nDCG@K | Σ_{i∈H} 1/log₂(i+1) ÷ Σ_{i=1}^{min(K,\|G\|)} 1/log₂(i+1) | Binary relevance. Equals 1 exactly when the first min(K, \|G\|) positions are distinct gold pages. |

Means are macro-averages over questions with at least one gold page, computed with `math.fsum`. Questions with no gold page are reported separately (number of pages returned within K) because no retrieval metric is defined for them.

**Duplicates** consume a rank and earn nothing: a ranking `[a, a, b]` with gold `{a, b}` scores Precision@3 = 2/3 and nDCG@3 = (1 + 1/2) / (1 + 1/log₂3). Inserting a duplicate never increases any metric (property-tested).

**Ties.** The list order is the ranking. If every result carries a `score`, pagegold reports groups of equal scores that straddle the cutoff, or that mix gold and non-gold pages inside the top K, because a different tie-break could change the result. It does not average over tie permutations.

**Comparisons** pair the same questions. A question is *improved* if no metric among Recall, RR and nDCG fell and one rose, *degraded* in the reverse case, *mixed* if some rose and some fell. Newly missing pages are gold pages inside the baseline's top K and outside the candidate's. The exact two-sided sign test ignores ties; the bootstrap interval resamples questions 2,000 times with a fixed seed (0). With tens of questions, both are wide: they say whether a difference could plausibly be noise, not that a change generalises.

## Verification

* Every metric is checked against an independent reference formulation (gain vector and sorted ideal vector) for all 122,850 combinations of ranking length 0–5 over four pages, every non-empty gold set and K = 1–6.
* Seeded property tests over larger universes: duplicates never help; promoting a gold page never hurts; relabelling non-gold pages changes nothing; perfect rankings score 1; empty rankings score 0.
* The published December 2026 v1 numbers (Precision@2 0.5000, Recall@2 0.9643, MRR@2 0.9286, nDCG@2 0.9379) are a locked regression test.

## Limitations

* **Retrieval is not answer quality.** A question can have every supporting page retrieved and still be answered wrongly, or be answered correctly from memory with no page retrieved. Abstention, faithfulness and citation accuracy need answer-level evaluation.
* **Pages are coarse.** A page label says where evidence is, not which span. Long pages make Precision optimistic. Formats without pages need an adapter that assigns stable physical pages.
* **Binary relevance.** Partial or redundant evidence is not graded. If two pages each fully support an answer, both are gold and Recall expects both; use Success@K when any one suffices.
* **Labels can be incomplete.** In `corpus` scope a page outside a question's `document_ids` may also support an answer without being labelled; it then counts as a miss.
* **Small benchmarks.** The included datasets are tens of questions over short fictional documents. They are suitable for regression detection and debugging, not for ranking retrievers in general.
